"""Eva's own sounds: three sets of the same twelve moments, made for Eva."""

from __future__ import annotations

import wave
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

_FOLDER = Path(__file__).parent / "assets" / "sounds"
# The setting's name for a moment, its file, and what the owner reads.
SOUNDS: dict[str, tuple[str, str]] = {
    "startup": ("startup", "Eva starts"),
    "activate": ("activate", "Quick ask or the floating assistant opens"),
    "listen": ("listen", "Listening starts"),
    "listened": ("heard", "Listening ends"),
    "recognised": ("recognised", "Your words were understood"),
    "confirm": ("confirm", "Something needs your approval"),
    "success": ("done", "Something was done"),
    "error": ("failed", "Something went wrong"),
    "reminder": ("reminder", "A reminder is due"),
    "lock": ("lock", "Eva locks"),
    "unlock": ("unlock", "Eva unlocks"),
    "shutdown": ("shutdown", "Eva closes"),
}


class Clip(NamedTuple):
    pcm: bytes
    rate: int
    channels: int


@lru_cache(maxsize=16)
def clip(name: str, event: str) -> Clip:
    path = _FOLDER / name / f"{SOUNDS[event][0]}.wav"
    with wave.open(str(path), "rb") as file:
        return Clip(file.readframes(file.getnframes()), file.getframerate(), file.getnchannels())
