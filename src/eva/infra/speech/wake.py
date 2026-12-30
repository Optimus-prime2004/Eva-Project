"""Listening for "Hey Eva" and three more phrases with a small model made only for that.

It runs in a speech process of its own, so it never waits for a sentence that is being made out.
Silence is not sent there at all: only sound that stands out from the room is, with the half
second before it. The sound stays in memory, and nothing is transcribed.

Without the model on this PC ``wake_phrases`` is None. It is loaded on a thread of its own: until
it is ready the microphone's thread goes on, and claps and words are still noticed.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path

from eva.core.voice import VoiceError
from eva.core.voice.sound import loudness, samples
from eva.infra.speech.client import Host

_log = logging.getLogger("eva.speech")
FILES = ("encoder.int8.onnx", "decoder.onnx", "joiner.int8.onnx", "tokens.txt", "keywords.txt")
FOLDER = "wake"
_BEFORE = 10  # pieces of 50 ms kept from before the sound began
_SEND = 4  # pieces looked at together
_AFTER = 24  # quiet pieces until it stops looking
_LEAST = 90.0  # quieter than this is silence in any room
_LONGEST = 2.0  # seconds one look may take. It takes a few hundredths
_LOADING = 15.0  # the same, when its process has to start first
_AGAIN = 10.0  # seconds until a detector that broke is tried again
# How readily it wakes, from the owner's setting: what a phrase is worth against other sounds, and
# how sure the model must be. Measured in benchmarks/run_wake.py.
LEVELS = {1: (1.0, 0.35), 2: (1.0, 0.25), 3: (1.5, 0.2), 4: (2.0, 0.15), 5: (2.5, 0.1)}
REST = 1.0  # seconds after waking in which the same phrase counts for nothing


class WakeWords:
    """Implements WakePhrases. It runs on the microphone's own thread, and nothing may keep that
    from closing: ``canceled`` ends whatever it waits for."""

    def __init__(
        self,
        host: Host,
        clock: Callable[[], float] = time.monotonic,
        canceled: Callable[[], bool] = lambda: False,
        level: int = 3,
        rest: float = REST,
    ) -> None:
        self._host, self._clock, self._canceled = host, clock, canceled
        self._how = LEVELS[level]
        self._rest = rest
        self._resting_until = -math.inf
        self._closed = False
        self._recent: deque[bytes] = deque(maxlen=_BEFORE)
        self._new = 0  # pieces not looked at yet
        self._floor = _LEAST
        self._left = 0  # pieces until it stops looking
        self._begun = False
        self._broken_until = 0.0
        self._loading: threading.Thread | None = None
        self._load()  # now, and not at the first word

    def _load(self) -> None:
        self._loading = threading.Thread(target=self._start, name="eva-wake-loading", daemon=True)
        self._loading.start()

    def _start(self) -> None:
        try:
            self._ask(b"", new=True, longest=_LOADING)
        except VoiceError:
            self._broke()

    def _ask(self, sound: bytes, *, new: bool, longest: float) -> bool:
        worth, sure = self._how
        question = {"do": "wake", "new": new, "worth": worth, "sure": sure}
        answer, _ = self._host.ask(
            question, sound, lambda: self._closed or self._canceled(), longest
        )
        return bool(answer.get("name"))

    def _broke(self) -> None:
        if not (self._closed or self._canceled()):
            _log.warning("speech.wake_failed")
            self._broken_until = self._clock() + _AGAIN

    @property
    def ready(self) -> bool:
        """Whether it can be asked now. A process that ended is started again, on the side."""
        if self._loading is not None and self._loading.is_alive():
            return False
        if self._clock() < self._broken_until:
            return False
        if not self._host.running:
            self._begun = False
            self._load()
            return False
        return True

    def feed(self, pcm: bytes) -> bool:
        loud = loudness(samples(pcm))
        if loud > max(_LEAST, 2.5 * self._floor):
            self._left = _AFTER
        else:
            self._floor += 0.05 * (loud - self._floor)
            self._left = max(0, self._left - 1)
        self._recent.append(pcm)
        if not self._left:
            self._begun, self._new = False, 0
            return False
        self._new += 1
        if self._begun and self._new < _SEND:
            return False
        # At the start the half second before the sound goes along, afterwards only what is new.
        pieces = list(self._recent)
        sound = b"".join(pieces if not self._begun else pieces[-self._new :])
        self._new = 0
        return self._look(sound)

    def _look(self, sound: bytes) -> bool:
        if not self.ready:
            return False
        try:
            woke = self._ask(sound, new=not self._begun, longest=_LONGEST)
        except VoiceError:
            self._broke()
            return False
        self._begun = True
        if not woke:
            return False
        self.reset()
        now = self._clock()
        again, self._resting_until = now < self._resting_until, now + self._rest
        return not again

    def reset(self) -> None:
        self._recent.clear()
        self._new, self._left, self._begun = 0, 0, False

    def close(self) -> None:
        self._closed = True
        self._host.close()


def wake_phrases(home: Path) -> Callable[[Callable[[], bool], int, float], WakeWords] | None:
    """How to make the detector, or None while its model isn't on this PC."""
    if not all((home / "models" / FOLDER / name).is_file() for name in FILES):
        return None
    return lambda canceled, level, rest: WakeWords(
        Host(home, idle=math.inf), canceled=canceled, level=level, rest=rest
    )
