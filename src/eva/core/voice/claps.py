"""Two claps, heard without a model: cheap enough to run all the time.

A clap jumps up within 5 ms, is bright, and is gone a moment later. Two of them count only with
quiet before, between and after, so typing, applause, music and talk don't activate Eva. It only
ever starts listening: a clap can't tell who somebody is, and approves nothing.
"""

from __future__ import annotations

import itertools
import math
from array import array
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from eva.core.voice.ports import RATE
from eva.core.voice.sound import samples

HOP = RATE // 200  # 5 ms
_STEP = HOP / RATE
_BODY = 14  # hops a clap is judged over: 70 ms
_BEFORE = 4  # hops that must be much quieter than the jump
_SHORTEST_GAP = 0.12  # closer together is an echo
_CALM = 0.28  # seconds of quiet before the first and after the second
_ROOM = 200  # hops: one second


@dataclass(frozen=True)
class ClapSettings:
    sensitivity: int = 3  # 1 only loud claps, 5 also soft ones
    longest_gap: float = 0.7  # seconds between the two
    cooldown: float = 2.0


@dataclass(frozen=True)
class Clap:
    at: float  # seconds since the detector started
    peak: float  # its loudest 5 ms


_LEAST = {1: 3400.0, 2: 2200.0, 3: 1400.0, 4: 900.0, 5: 550.0}  # loudness of the loudest 5 ms


class ClapDetector:
    """Implements ActivationDetector."""

    def __init__(self, settings: ClapSettings | None = None) -> None:
        self.settings = settings or ClapSettings()
        self.on_clap: Callable[[Clap], object] = lambda _clap: None  # for calibration
        self._now = 0  # hops
        self._rest: array[int] = array("h")
        self._room: deque[float] = deque(maxlen=_ROOM)
        self.reset()

    def reset(self) -> None:
        """Forget what was heard, but not how loud the room is. While Eva speaks nothing is fed."""
        self._recent: deque[float] = deque([0.0] * _BEFORE, maxlen=_BEFORE)
        self._body: list[float] = []
        self._sound: array[int] = array("h")
        self._claps: list[Clap] = []
        self._noisy = -math.inf  # when something loud that is no clap was last heard
        self._quiet_until = -math.inf
        del self._rest[:]

    def feed(self, pcm: bytes) -> bool:
        self._rest.extend(samples(pcm))
        size = len(self._rest) // HOP * HOP
        found = False
        for start in range(0, size, HOP):
            found = self._hop(self._rest[start : start + HOP]) or found
        del self._rest[:size]
        return found

    @property
    def _time(self) -> float:
        return self._now * _STEP

    def _hop(self, part: array[int]) -> bool:
        self._now += 1
        loud = math.sqrt(math.sumprod(part, part) / HOP)
        floor = self._floor()
        least = max(_LEAST[self.settings.sensitivity], floor * 5)
        if self._body:
            self._body.append(loud)
            self._sound.extend(part)
            if len(self._body) == _BODY:
                self._judge(floor)
        elif loud > least and loud > 4 * max(self._recent):
            self._body, self._sound = [loud], array("h", part)
        else:
            self._room.append(loud)
            if loud > max(least * 0.4, floor * 4):
                self._noisy = self._time
        self._recent.append(loud)
        return self._two()

    def _floor(self) -> float:
        """How loud the room is: its quieter part over the last second."""
        if self._now % 20 == 1 or not hasattr(self, "_known"):
            heard = sorted(self._room)
            self._known = heard[len(heard) // 3] if heard else 0.0
        return self._known

    def _judge(self, floor: float) -> None:
        body, sound = self._body, self._sound
        self._body, self._sound = [], array("h")
        peak = max(body)
        early = body.index(peak) <= 2
        tail = sum(body[9:]) / len(body[9:])
        gone = tail < max(peak * 0.2, floor * 2)
        energy = math.sumprod(sound, sound) or 1
        # 1 for a dull thump, 0 for a hiss: how much each sample is like the one before.
        dull = math.sumprod(sound[1:], sound[:-1]) / energy
        if early and gone and dull < 0.9:
            clap = Clap(self._time - _BODY * _STEP, peak)
            self._claps.append(clap)
            self.on_clap(clap)
        else:
            self._noisy = self._time

    def _two(self) -> bool:
        now, claps = self._time, self._claps
        if not claps or self._body:
            return False
        calm = now - claps[-1].at
        if calm < _CALM + _BODY * _STEP:
            return False
        if len(claps) == 1 and calm < self.settings.longest_gap + _BODY * _STEP:
            return False  # the second may still come
        if len(claps) == 2 and calm < (claps[1].at - claps[0].at) * 1.3 + _BODY * _STEP:
            return False  # and here a third, in the same rhythm: applause
        self._claps = []
        if len(claps) != 2 or claps[0].at < self._quiet_until:
            return False
        first, second = claps
        gap = second.at - first.at
        alike = min(first.peak, second.peak) > 0.25 * max(first.peak, second.peak)
        quiet = self._noisy < first.at - _CALM
        if _SHORTEST_GAP <= gap <= self.settings.longest_gap and alike and quiet:
            self._quiet_until = now + self.settings.cooldown
            return True
        return False


def suggest(claps: Sequence[Clap]) -> ClapSettings | None:
    """Settings that fit the claps somebody made to try it. None: too few to say."""
    if len(claps) < 2:
        return None
    softest = min(clap.peak for clap in claps)
    fitting = [level for level, least in _LEAST.items() if least < softest * 0.6]
    gaps = [b.at - a.at for a, b in itertools.pairwise(claps) if b.at - a.at <= 1.2]
    longest = max(gaps, default=0.5) * 1.35
    return ClapSettings(min(fitting, default=5), round(min(1.2, max(0.4, longest)), 2))
