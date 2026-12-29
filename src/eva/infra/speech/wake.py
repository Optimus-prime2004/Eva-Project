"""Listening for "Hey Eva", "Hello Eva" and "Eva, turn on" with a small model made only for that.

It runs in a speech process of its own, so it never waits for a sentence that is being made out.
Silence is not sent there at all: only sound that stands out from the room is, with the half
second before it. The sound stays in memory, and nothing is transcribed.

The model isn't on this PC until the owner approves it; until then ``wake_phrases`` is None.
"""

from __future__ import annotations

import logging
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


class WakeWords:
    """Implements WakePhrases. It runs on the microphone's own thread, and nothing may keep that
    from closing: ``canceled`` ends whatever it waits for."""

    def __init__(
        self,
        host: Host,
        clock: Callable[[], float] = time.monotonic,
        canceled: Callable[[], bool] = lambda: False,
    ) -> None:
        self._host, self._clock, self._canceled = host, clock, canceled
        self._recent: deque[bytes] = deque(maxlen=_BEFORE)
        self._new = 0  # pieces not looked at yet
        self._floor = _LEAST
        self._left = 0  # pieces until it stops looking
        self._begun = False
        self._broken_until = 0.0
        host.ask({"do": "wake", "new": True}, b"", canceled)  # loads it: not at the first word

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
        if self._clock() < self._broken_until:
            return False
        try:
            answer, _ = self._host.ask(
                {"do": "wake", "new": not self._begun},
                sound,
                self._canceled,
                _LONGEST if self._host.running else _LOADING,
            )
        except VoiceError:
            if self._canceled():
                return False
            _log.warning("speech.wake_failed")
            self._broken_until = self._clock() + _AGAIN
            return False
        self._begun = True
        if not answer.get("name"):
            return False
        self.reset()
        return True

    def reset(self) -> None:
        self._recent.clear()
        self._new, self._left, self._begun = 0, 0, False

    def close(self) -> None:
        self._host.close()


def wake_phrases(home: Path) -> Callable[[Callable[[], bool]], WakeWords] | None:
    """How to make the detector, or None while its model isn't on this PC."""
    if not all((home / "models" / FOLDER / name).is_file() for name in FILES):
        return None
    return lambda canceled: WakeWords(Host(home, idle=float("inf")), canceled=canceled)
