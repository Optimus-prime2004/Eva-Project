"""Whose voice it is: a filter against other people in the room, not a lock.

A voice can be recorded and played back, and a good imitation can pass. So this never verifies the
owner, approves nothing and opens nothing. It only leaves other voices unanswered. Whatever can't
be checked counts as a stranger's.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol

from eva.core.voice.ports import RATE, VoiceError

type Print = tuple[float, ...]  # what a voice sounds like, as numbers. The words are not in it

SAMPLES = 5  # sentences the owner reads
SHORTEST_SAMPLE = 2.0  # seconds of speech in each
SENTENCES = (  # ordinary words, in both languages the owner may speak to Eva
    "Hey Eva, please open my calendar and read today's plan to me.",
    "Eva, naalaiku kaalaila ombadhu manikku oru reminder vai.",
    "Turn the volume down a little, and play the next song.",
    "Enna work ellam pending-ah irukku nu konjam sollu Eva.",
    "That's all for now, thank you. I'll talk to you again later.",
)
# How alike a voice must be, from the owner's setting. Measured in benchmarks/run_owner.py.
LEVELS = {1: 0.30, 2: 0.35, 3: 0.40, 4: 0.45, 5: 0.50}
_FITS = 0.35  # a sample less like the others than this isn't the same voice, or not clear
_SHORT = 1.0  # seconds; less than this says little about a voice
_EASIER = 0.10  # for a short sentence, once the owner was recognised in this conversation
_LEAST = 0.30


class SpeakerModel(Protocol):
    @property
    def name(self) -> str:
        """Prints of different models can't be compared."""
        ...

    def print_of(self, pcm: bytes, canceled: Callable[[], bool]) -> Print:
        """Raises VoiceError."""
        ...


@dataclass(frozen=True)
class VoiceProfile:
    model: str
    prints: tuple[Print, ...]


def unit(values: Sequence[float]) -> Print:
    size = math.sqrt(sum(v * v for v in values))
    return tuple(v / size for v in values) if size > 0 else tuple(values)


def likeness(prints: Sequence[Print], one: Print) -> float:
    """-1 to 1. Damaged or foreign numbers are like nobody."""
    if not prints or any(len(p) != len(one) for p in prints):
        return -1.0
    middle = unit([sum(column) for column in zip(*prints, strict=True)])
    found = sum(a * b for a, b in zip(middle, unit(one), strict=True))
    return found if math.isfinite(found) else -1.0


def fits(prints: Sequence[Print], one: Print) -> bool:
    """Whether a new sample is the voice of the samples before it."""
    return not prints or likeness(prints, one) >= _FITS


PART = 8 * 2 * RATE  # bytes


def seconds(pcm: bytes) -> float:
    return len(pcm) / 2 / RATE


def parts(pcm: bytes) -> list[bytes]:
    """Pieces of up to eight seconds: more tells a voice no better. The last one is a whole piece
    too, so that no short rest is judged by itself."""
    if len(pcm) <= PART:
        return [pcm]
    starts = [*range(0, len(pcm) - PART, PART), len(pcm) - PART]
    return [pcm[start : start + PART] for start in starts]


class OwnerFilter:
    """Made for the owner's profile, or without one: then it knows nobody."""

    def __init__(
        self, model: SpeakerModel | None, profile: VoiceProfile | None, level: int = 3
    ) -> None:
        self._model, self._profile = model, profile
        self._level = LEVELS.get(level, LEVELS[5])

    @property
    def works(self) -> bool:
        return (
            self._model is not None
            and self._profile is not None
            and self._profile.model == self._model.name
        )

    def is_owner(self, pcm: bytes, canceled: Callable[[], bool], *, known: bool = False) -> bool:
        """``known``: the owner was recognised in this conversation already. Takes a moment, so it
        runs on a worker thread."""
        if self._model is None or self._profile is None or not self.works:
            return False
        wanted = self._level
        if known and seconds(pcm) < _SHORT:
            wanted = max(_LEAST, wanted - _EASIER)
        for part in parts(pcm):  # all of them: somebody else may go on where the owner stopped
            try:
                one = self._model.print_of(part, canceled)
            except VoiceError:
                return False
            if likeness(self._profile.prints, one) < wanted:
                return False
        return True
