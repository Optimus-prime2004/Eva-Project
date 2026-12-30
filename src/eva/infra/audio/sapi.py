"""Windows' own voices and speech recogniser (SAPI 5). They run on this PC and need no download.

The voices are placeholders: clear, but not Eva's final voice. The recogniser understands only
English, and roughly. It learns nothing from what it hears: adaptation is switched off.
"""

from __future__ import annotations

import ctypes
import locale
import time
import winreg
from collections.abc import Callable
from ctypes import byref, c_int, c_long, c_uint, c_ulonglong, c_void_p, c_wchar_p

from eva.core.voice.ports import (
    RATE,
    Heard,
    Speech,
    Voice,
    VoiceError,
    VoiceProblem,
    Word,
)
from eva.infra.audio.com import ComError, Guid, Scope, Unknown, com, contents, free

_VOICES = (
    r"SOFTWARE\Microsoft\Speech_OneCore\Voices\Tokens",
    r"SOFTWARE\Microsoft\Speech\Voices\Tokens",
)
_RECOGNISERS = r"SOFTWARE\Microsoft\Speech\Recognizers\Tokens"
_MACHINE = "HKEY_LOCAL_MACHINE\\"
_TOKEN = ("EF411752-3736-4CB4-9C8C-8EF4CCB58EFE", "14056589-E16C-11D2-BB90-00C04F8EE6C0")
_VOICE = ("96749377-3391-11D2-9EE3-00C04F797396", "6C44DF74-72B9-4992-A1EC-EF996E0422D4")
_STREAM = ("715D9C59-4442-11D2-9605-00C04F8EE628", "12E3CCA9-7518-44C5-A5E7-BA5A79CB929E")
_RECOGNISER = ("41B89B6B-9399-11D2-9623-00C04F8EE628", "C2B5F241-DAA0-4507-9E16-5A1EAA2B7A5C")
_WAVE = "C31ADBAE-527F-4FF5-A230-F62BB61FF70C"
_VOICE_RATE = 22_050
_WORD, _END, _RESULT = 5, 34, 38
_ALWAYS = (1 << 30) | (1 << 33)
_PLAIN = 16  # the text is text: a "<" in it is never markup
_WAIT = 20.0


class _Format(ctypes.Structure):
    _pack_ = 1
    _layout_ = "ms"
    _fields_ = (
        ("tag", ctypes.c_ushort),
        ("channels", ctypes.c_ushort),
        ("rate", c_uint),
        ("bytes_a_second", c_uint),
        ("align", ctypes.c_ushort),
        ("bits", ctypes.c_ushort),
        ("extra", ctypes.c_ushort),
    )


class _Event(ctypes.Structure):
    _fields_ = (
        ("id", ctypes.c_ushort),
        ("kind", ctypes.c_ushort),
        ("stream", c_uint),
        ("offset", c_ulonglong),
        ("w", ctypes.c_size_t),
        ("l", ctypes.c_ssize_t),
    )


class _Rule(ctypes.Structure):
    _fields_ = (
        ("name", c_void_p),
        ("id", c_uint),
        ("first", c_uint),
        ("count", c_uint),
        ("next", c_void_p),
        ("child", c_void_p),
        ("engine", ctypes.c_float),
        ("confidence", ctypes.c_byte),
    )


class _Phrase(ctypes.Structure):
    _fields_ = (
        ("size", c_uint),
        ("language", ctypes.c_ushort),
        ("reserved", ctypes.c_ushort),
        ("grammar", c_ulonglong),
        ("start", c_ulonglong),
        ("position", c_ulonglong),
        ("audio_size", c_uint),
        ("kept_size", c_uint),
        ("audio_time", c_uint),
        ("rule", _Rule),
    )


def _wave_stream(scope: Scope, memory: Unknown, rate: int) -> Unknown:
    stream = scope.create(*_STREAM)
    wave = _Format(1, 1, rate, rate * 2, 2, 16, 0)
    stream.call(
        15, [c_void_p, c_void_p, c_void_p], memory.pointer, byref(Guid.of(_WAVE)), byref(wave)
    )
    return stream


def _token(scope: Scope, path: str) -> Unknown:
    token = scope.create(*_TOKEN)
    token.call(15, [c_wchar_p, c_wchar_p, c_int], None, path, 0)
    return token


def _events(source: Unknown, wanted: int) -> None:
    source.call(10, [c_ulonglong, c_ulonglong], wanted | _ALWAYS, wanted | _ALWAYS)


def _next_events(source: Unknown, most: int) -> list[_Event]:
    room, count = (_Event * most)(), c_uint()
    source.call(11, [c_uint, c_void_p, c_void_p], most, room, byref(count))
    return list(room[: count.value])


def _keys(path: str) -> list[str]:
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
            return [winreg.EnumKey(key, i) for i in range(winreg.QueryInfoKey(key)[0])]
    except OSError:
        return []


def _attributes(path: str) -> dict[str, str]:
    found: dict[str, str] = {}
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path + r"\Attributes") as key:
            for i in range(winreg.QueryInfoKey(key)[1]):
                name, value, _kind = winreg.EnumValue(key, i)
                found[name] = str(value)
    except OSError:
        pass
    return found


def _language(attributes: dict[str, str]) -> str:
    try:
        number = int(attributes.get("Language", "").split(";")[0], 16)
    except ValueError:
        return ""
    return locale.windows_locale.get(number, "").replace("_", "-")


class WindowsVoices:
    """Implements TextToSpeech."""

    def voices(self) -> list[Voice]:
        found: dict[str, Voice] = {}
        for folder in _VOICES:
            for key in _keys(folder):
                facts = _attributes(f"{folder}\\{key}")
                name = facts.get("Name", key).replace("Microsoft ", "").replace(" Desktop", "")
                voice = Voice(
                    f"{_MACHINE}{folder}\\{key}",
                    name,
                    _language(facts),
                    facts.get("Gender", "").casefold() == "female",
                )
                found.setdefault(name, voice)  # the newer kind comes first
        return list(found.values())

    def release(self) -> None:
        pass  # nothing stays between two calls

    def say(
        self, text: str, voice: str, speed: int, canceled: Callable[[], bool] = lambda: False
    ) -> Speech:
        try:
            with com() as scope:
                speaker = scope.create(*_VOICE)
                speaker.call(18, [c_void_p], _token(scope, voice).pointer)
                memory = scope.memory()
                _events(speaker, 1 << _WORD)
                stream = _wave_stream(scope, memory, _VOICE_RATE)
                speaker.call(13, [c_void_p, c_int], stream.pointer, 0)
                speaker.call(28, [c_long], max(-10, min(10, speed)))
                speaker.call(20, [c_wchar_p, c_uint, c_void_p], text, _PLAIN, None)
                words = tuple(
                    Word(e.offset / 2 / _VOICE_RATE, int(e.l), int(e.w))
                    for e in _next_events(speaker, 1000)
                    if e.id == _WORD
                )
                return Speech(contents(memory), _VOICE_RATE, words)
        except ComError:
            raise VoiceError(VoiceProblem.FAILED) from None


class WindowsRecogniser:
    """Implements SpeechToText with the recogniser that comes with English Windows."""

    name = "Windows speech recognition"

    def __init__(self) -> None:
        self._path = next(
            (
                f"{_MACHINE}{_RECOGNISERS}\\{key}"
                for key in _keys(_RECOGNISERS)
                if _language(_attributes(f"{_RECOGNISERS}\\{key}")).startswith("en")
            ),
            None,
        )

    @property
    def languages(self) -> tuple[str, ...]:
        return () if self._path is None else ("en",)

    def expect(self, programs: tuple[str, ...]) -> None:
        """Windows' recogniser isn't told."""

    def prepare(self, language: str, canceled: Callable[[], bool]) -> None:
        pass

    def release(self) -> None:
        pass  # it is made for each recording and gone after it

    def hear(self, pcm: bytes, canceled: Callable[[], bool], language: str = "auto") -> Heard:
        if self._path is None:
            raise VoiceError(VoiceProblem.NO_ENGINE)
        try:
            with com() as scope:
                return self._hear(scope, self._path, pcm, canceled)
        except ComError:
            raise VoiceError(VoiceProblem.FAILED) from None

    def _hear(self, scope: Scope, path: str, pcm: bytes, canceled: Callable[[], bool]) -> Heard:
        recogniser = scope.create(*_RECOGNISER)
        recogniser.call(7, [c_void_p], _token(scope, path).pointer)
        recogniser.call(3, [c_wchar_p, c_long], "AdaptationOn", 0)
        recogniser.call(3, [c_wchar_p, c_long], "PersistedBackgroundAdaptation", 0)
        sound = scope.memory(pcm + bytes(RATE))  # half a second of quiet ends the last word
        stream = _wave_stream(scope, sound, RATE)
        recogniser.call(9, [c_void_p, c_int], stream.pointer, 1)
        context = scope.got(recogniser, 12, [])
        _events(context, 1 << _RESULT | 1 << _END)
        context.call(7, [])  # signal an event instead of calling back
        grammar = scope.got(context, 14, [c_ulonglong], 1)
        grammar.call(20, [c_wchar_p, c_uint], None, 0)
        grammar.call(22, [c_uint], 1)
        said: list[tuple[str, float]] = []
        end = time.monotonic() + _WAIT
        try:
            while time.monotonic() < end:
                if canceled():
                    raise VoiceError(VoiceProblem.CANCELED)
                context.call(8, [c_uint], 100)
                for event in _next_events(context, 20):
                    if event.id == _RESULT:
                        said.append(_read(Unknown(c_void_p(event.l))))
                    elif event.id == _END:
                        return _joined(said)
            raise VoiceError(VoiceProblem.FAILED)
        finally:
            grammar.call(22, [c_uint], 0)


def _read(result: Unknown) -> tuple[str, float]:
    try:
        text, phrase = c_void_p(), c_void_p()
        whole = 0xFFFFFFFF
        result.call(
            5, [c_uint, c_uint, c_int, c_void_p, c_void_p], whole, whole, 1, byref(text), None
        )
        result.call(3, [c_void_p], byref(phrase))
        try:
            rule = ctypes.cast(phrase, ctypes.POINTER(_Phrase)).contents.rule
            return ctypes.wstring_at(text.value or 0), float(rule.engine)
        finally:
            free(text.value)
            free(phrase.value)
    finally:
        result.release()


def _joined(said: list[tuple[str, float]]) -> Heard:
    words = " ".join(text.strip() for text, _ in said if text.strip())
    if not words:
        raise VoiceError(VoiceProblem.NOTHING_HEARD)
    sure = sum(len(text) * value for text, value in said) / sum(len(text) for text, _ in said)
    return Heard(words, min(1.0, max(0.0, sure)))
