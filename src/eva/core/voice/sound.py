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


def envelope(pcm: bytes, rate: int, step: float = 1 / 30) -> list[float]:
    """The level for each ``step`` seconds, so a picture can move with the sound."""
    size = max(2, int(rate * step)) * 2
    return [level(pcm[i : i + size]) for i in range(0, len(pcm), size)]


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
