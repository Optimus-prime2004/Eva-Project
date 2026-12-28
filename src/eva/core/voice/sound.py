"""Working on recorded sound: levels, noise, and where somebody speaks. 16-bit samples, no Qt, no
device, nothing stored."""

from __future__ import annotations

import math
from array import array

from eva.core.voice.ports import RATE

FRAME = RATE // 50  # 20 ms
QUIET = 60.0  # a level nobody speaks at
_MARGIN = 2.5  # speech is this much louder than the room
_PAD = 10  # frames kept around speech: soft beginnings and endings
BANDS = 32
_WINDOW = 256
_LOWEST, _HIGHEST = 110.0, 4800.0  # Hz
_SHORTEST = 6  # frames; anything shorter is a click


def samples(pcm: bytes) -> array[int]:
    values = array("h")
    values.frombytes(pcm[: len(pcm) // 2 * 2])
    return values


def loudness(values: array[int]) -> float:
    return math.sqrt(sum(v * v for v in values) / len(values)) if values else 0.0


def level(pcm: bytes) -> float:
    """How loud, from 0 to 1, for a meter. Follows the ear, not the voltage."""
    loud = loudness(samples(pcm))
    return min(1.0, max(0.0, (20 * math.log10(loud / 32768 + 1e-6) + 55) / 45))


class Spectrum:
    """How loud each part of a voice is, low notes first, so the core's bars show the sound itself.
    Made for one rate; ``at`` takes about half a millisecond."""

    def __init__(self, rate: int) -> None:
        self._skip = max(1, round(rate / 11_000))  # nothing above 5 kHz is shown
        rate_now = rate / self._skip
        window = [0.5 - 0.5 * math.cos(2 * math.pi * n / _WINDOW) for n in range(_WINDOW)]
        self._waves = []
        for i in range(BANDS):
            turn = 2 * math.pi * _LOWEST * (_HIGHEST / _LOWEST) ** (i / (BANDS - 1)) / rate_now
            self._waves.append(
                (
                    [w * math.cos(turn * n) for n, w in enumerate(window)],
                    [w * math.sin(turn * n) for n, w in enumerate(window)],
                )
            )

    @property
    def size(self) -> int:
        """How many samples ``at`` looks at."""
        return _WINDOW * self._skip

    def at(self, pcm: bytes, sample: int = 0) -> list[float]:
        """Each band from 0 to 1, at ``sample``."""
        start = max(0, sample) * 2
        values = samples(pcm[start : start + self.size * 2])
        part = [
            sum(values[i : i + self._skip]) / self._skip for i in range(0, len(values), self._skip)
        ]
        part += [0.0] * (_WINDOW - len(part))
        found = []
        for i, (cosine, sine) in enumerate(self._waves):
            size = math.hypot(math.sumprod(part, cosine), math.sumprod(part, sine)) / _WINDOW * 4
            loud = 20 * math.log10(size / 32768 + 1e-6) + i * 0.35  # high notes carry less
            found.append(min(1.0, max(0.0, (loud + 62) / 42)))
        return found


def scaled(pcm: bytes, volume: int) -> bytes:
    """``volume``: 0 to 100, as a person hears it."""
    if volume >= 100:
        return pcm
    factor = (max(0, volume) / 100) ** 2
    return array("h", [int(v * factor) for v in samples(pcm)]).tobytes()


def without_hum(values: array[int]) -> array[int]:
    """Takes out a constant offset and what lies below a voice, such as a fan or mains hum."""
    keep = 1 - 2 * math.pi * 80 / RATE
    out, before, last = array("h"), 0.0, 0.0
    for value in values:
        last = keep * (last + value - before)
        before = value
        out.append(max(-32768, min(32767, int(last))))
    return out


def speech_only(pcm: bytes) -> bytes:
    """The part of a recording from the first word to the last, cleaned and at an even level.
    Empty when nobody spoke. The room's own noise, measured from the quietest part, decides what
    counts as speech."""
    values = without_hum(samples(pcm))
    loud = [loudness(values[i : i + FRAME]) for i in range(0, len(values) - FRAME + 1, FRAME)]
    if not loud:
        return b""
    room = sorted(loud)[len(loud) // 10]
    # Somebody who talks from start to end leaves no quiet part: don't mistake them for the room.
    limit = max(QUIET, min(room * _MARGIN, max(loud) * 0.3))
    spoken = [i for i, value in enumerate(loud) if value > limit]
    longest = run = 0
    for i, value in enumerate(loud):
        run = run + 1 if value > limit else 0
        longest = max(longest, run)
        if longest >= _SHORTEST:
            break
        del i
    if longest < _SHORTEST:
        return b""
    first, last = max(0, spoken[0] - _PAD), min(len(loud), spoken[-1] + 1 + _PAD)
    part = values[first * FRAME : last * FRAME]
    peak = max(max(part), -min(part), 1)
    gain = min(8.0, 23_000 / peak)
    return array("h", [max(-32768, min(32767, int(v * gain))) for v in part]).tobytes()
