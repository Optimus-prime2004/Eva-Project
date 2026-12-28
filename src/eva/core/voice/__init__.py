"""Hearing and speaking, without any device: ports, plain values and rules."""

from eva.core.voice.ports import (
    PROBLEM_TEXT,
    RATE,
    Heard,
    Speech,
    SpeechToText,
    TextToSpeech,
    Voice,
    VoiceError,
    VoiceProblem,
    Word,
)
from eva.core.voice.sound import envelope, level, scaled, speech_only
from eva.core.voice.spoken import first_short, language_code, pick_voice, pieces, speakable

__all__ = [
    "PROBLEM_TEXT",
    "RATE",
    "Heard",
    "Speech",
    "SpeechToText",
    "TextToSpeech",
    "Voice",
    "VoiceError",
    "VoiceProblem",
    "Word",
    "envelope",
    "first_short",
    "language_code",
    "level",
    "pick_voice",
    "pieces",
    "scaled",
    "speakable",
    "speech_only",
]
