"""What Eva needs from speech engines, and the values that cross. All run on worker threads."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

RATE = 16_000  # samples a second, one channel, 16 bits: what recognisers expect


class VoiceProblem(StrEnum):
    NO_DEVICE = "no_device"
    BLOCKED = "blocked"  # Windows' own microphone setting
    NOT_ALLOWED = "not_allowed"  # the owner's switch, or Eva is locked or paused
    NO_ENGINE = "no_engine"
    NO_VOICE = "no_voice"
    NOTHING_HEARD = "nothing_heard"
    CANCELED = "canceled"
    FAILED = "failed"


class VoiceError(Exception):
    def __init__(self, problem: VoiceProblem) -> None:
        super().__init__(problem.value)
        self.problem = problem


@dataclass(frozen=True)
class Heard:
    """What a recogniser made of a recording. ``confidence``: 0 to 1, its own estimate."""

    text: str
    confidence: float


class SpeechToText(Protocol):
    @property
    def name(self) -> str: ...
    @property
    def languages(self) -> tuple[str, ...]:
        """Languages it understands, such as ("en",). Never more than it really does."""
        ...

    def hear(self, pcm: bytes, canceled: Callable[[], bool], language: str = "auto") -> Heard:
        """``language``: "auto", or what the owner says they speak: "english", "tamil" or
        "tanglish". The words as they were said, never a translation."""
        ...

    def prepare(self, language: str, canceled: Callable[[], bool]) -> None:
        """Load what the next ``hear`` will need, so that it answers sooner. May do nothing."""
        ...

    def expect(self, programs: tuple[str, ...]) -> None:
        """The names of the programs on this PC: what "open ..." is likely to be about. Quick; it
        may be ignored."""
        ...

    def release(self) -> None: ...


@dataclass(frozen=True)
class Voice:
    id: str
    name: str
    language: str  # "en-IN"
    female: bool
    natural: bool = False  # a trained voice, not the one that comes with Windows
    tanglish: bool = False  # can read Tamil in English letters, and English words in Tamil


@dataclass(frozen=True)
class Word:
    """Where a word starts, in the sound and in the text."""

    at: float  # seconds
    start: int
    length: int


@dataclass(frozen=True)
class Speech:
    pcm: bytes
    rate: int
    words: tuple[Word, ...] = ()

    @property
    def seconds(self) -> float:
        return len(self.pcm) / 2 / self.rate


class TextToSpeech(Protocol):
    def voices(self) -> list[Voice]: ...
    def say(
        self, text: str, voice: str, speed: int, canceled: Callable[[], bool] = lambda: False
    ) -> Speech:
        """``speed``: -5 slow to 5 fast. ``canceled`` is asked again and again while it is made."""
        ...

    def release(self) -> None:
        """Stop what is being made, and give the memory back."""
        ...


class ActivationDetector(Protocol):
    """A wake phrase or two claps, listened for only while the owner has that switched on. It may
    only start a conversation, exactly like pressing a key; it can't identify anyone or approve
    anything, and keeps no sound."""

    def feed(self, pcm: bytes) -> bool: ...
    def reset(self) -> None:
        """Forget what was heard so far."""
        ...


class WakePhrases(ActivationDetector, Protocol):
    """A small model made for a few phrases. It has memory of its own to give back."""

    def close(self) -> None: ...


PROBLEM_TEXT: dict[VoiceProblem, str] = {
    VoiceProblem.NO_DEVICE: "I can't find a microphone. Connect one, or choose it in Settings.",
    VoiceProblem.BLOCKED: (
        "Windows didn't let me use the microphone. Allow desktop apps in Windows Settings, under "
        "Privacy & security, Microphone."
    ),
    VoiceProblem.NOT_ALLOWED: "The microphone is off. You can switch it on in Settings.",
    VoiceProblem.NO_ENGINE: "This PC has no speech recognition that Eva can use. Please type.",
    VoiceProblem.NO_VOICE: "This PC has no voice for that language, so I only show the text.",
    VoiceProblem.NOTHING_HEARD: "I didn't hear anything. Hold Talk while you speak.",
    VoiceProblem.CANCELED: "Stopped.",
    VoiceProblem.FAILED: "That didn't work. Try again, or type it.",
}
