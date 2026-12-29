"""When somebody starts and stops speaking, without a button: from how loud it is, against how loud
the room is. What was said is kept in memory only until it is taken."""

from __future__ import annotations

import math
from array import array
from collections import deque
from enum import StrEnum

from eva.core.voice.ports import RATE
from eva.core.voice.sound import FRAME, samples

_STEP = FRAME / RATE
_AHEAD = 20  # frames kept from before the first word: 0.4 s
_ENOUGH = 7  # voiced frames of the last ten that make a start; a click has fewer
_LEAST = 130.0  # quieter is never speech
_USUAL = 120.0  # a room nobody has listened to yet


class Event(StrEnum):
    STARTED = "started"
    ENDED = "ended"  # take() has the sentence
    NOTHING = "nothing"  # nobody spoke in time


def _loudness(part: array[int]) -> float:
    middle = sum(part) / FRAME
    return math.sqrt(max(0.0, math.sumprod(part, part) / FRAME - middle * middle))


class Room:
    """How loud it is when nobody speaks: the quieter part of the last two seconds. Kept from one
    turn to the next, or words that come at once would be taken for the room itself."""

    def __init__(self, usual: float = _USUAL) -> None:
        self._levels: deque[float] = deque([usual] * 5, maxlen=100)

    @property
    def level(self) -> float:
        heard = sorted(self._levels)
        return heard[len(heard) // 5]

    def add(self, loudness: float) -> None:
        self._levels.append(loudness)

    def feed(self, pcm: bytes) -> None:
        """While nobody's turn it is. A rough measure is enough: one frame of each piece."""
        part = samples(pcm)[:FRAME]
        if len(part) == FRAME:
            self.add(_loudness(part))


class TurnTaker:
    def __init__(
        self,
        silence: float = 0.9,
        wait: float = 7.0,
        most: float = 28.0,
        room: Room | None = None,
    ) -> None:
        """``silence`` ends a sentence, ``wait`` is how long nobody may speak, ``most`` how long a
        sentence may be. All in seconds."""
        self._silence, self._wait, self._most = silence, wait, most
        self._rest: array[int] = array("h")
        self._ahead: deque[array[int]] = deque(maxlen=_AHEAD)
        self._said: array[int] = array("h")
        self._voiced: deque[bool] = deque(maxlen=10)
        self._room = room
        self._speaking = self._over = False
        self._frames = self._quiet = 0
        self._loudest = 0.0

    def feed(self, pcm: bytes) -> Event | None:
        self._rest.extend(samples(pcm))
        size = len(self._rest) // FRAME * FRAME
        event = None
        for start in range(0, size, FRAME):
            if self._over:
                break
            event = self._frame(self._rest[start : start + FRAME]) or event
        del self._rest[:size]
        return event

    def _frame(self, part: array[int]) -> Event | None:
        self._frames += 1
        loud = _loudness(part)
        if self._room is None:
            self._room = Room(loud)
        voiced = loud > max(_LEAST, self._room.level * 2.2, self._loudest * 0.08)
        self._room.add(loud)
        self._voiced.append(voiced)
        if not self._speaking:
            self._ahead.append(part)
            if sum(self._voiced) >= _ENOUGH:
                self._speaking, self._frames = True, 0
                for piece in self._ahead:
                    self._said.extend(piece)
                self._ahead.clear()
                return Event.STARTED
            if self._frames * _STEP >= self._wait and not any(self._voiced):
                self._over = True
                return Event.NOTHING
            return None
        self._said.extend(part)
        # Slowly down again, so that one loud word doesn't make the rest count as silence.
        self._loudest = max(loud, self._loudest * 0.995)
        self._quiet = 0 if sum(self._voiced) >= 3 else self._quiet + 1
        if self._quiet * _STEP >= self._silence - 0.14 or self._frames * _STEP >= self._most:
            self._over = True
            return Event.ENDED
        return None

    def take(self) -> bytes:
        """What was said, once. It is forgotten here."""
        said = self._said.tobytes()
        self.forget()
        return said

    def forget(self) -> None:
        for sound in (self._said, self._rest, *self._ahead):
            sound[:] = array("h", bytes(len(sound) * 2))
        self._said, self._rest = array("h"), array("h")
        self._ahead.clear()
