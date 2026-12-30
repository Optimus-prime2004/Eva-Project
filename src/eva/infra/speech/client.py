"""Eva's own speech engines, each in a process that Eva starts and can end at any moment.

They are used only where scripts/get_speech.py put them: Eva never fetches anything itself. The
process gets the sound or the sentence, the models' folder, and nothing else; see host.py.
"""

from __future__ import annotations

import json
import logging
import math
import mmap
import os
import re
import struct
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from eva.core.voice import (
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
from eva.core.voice.grammar import Net, meaning, net_of
from eva.core.voice.heard import as_typed, sounds_tamil
from eva.core.voice.letters import in_tamil_letters
from eva.core.voice.near import best, is_tanglish_request
from eva.core.voice.sounds import Look, Spoken, spoken
from eva.infra.speech.graph import Graph, pieces, told
from eva.infra.windows.together import end_with_eva

_log = logging.getLogger("eva.speech")
HOST = Path(__file__).with_name("host.py")
IDLE = 90.0  # seconds without use until the memory is given back
_LONGEST = 90.0  # seconds for one answer
_NEEDED = {
    "whisper-small": "small-encoder.int8.onnx", "indicconformer-ta": "model.int8.onnx",
    "kokoro": "words.txt", "piper-ta": "eva-ta.onnx",
}  # fmt: skip


def speech_home() -> Path | None:
    """The folder scripts/get_speech.py filled, or None: then Eva uses what Windows has."""
    named = os.environ.get("EVA_SPEECH_DIR")
    home = Path(named) if named else Path(__file__).resolve().parents[4].parent / "eva-speech"
    complete = python_of(home).is_file() and all(
        (home / "models" / folder / file).is_file() for folder, file in _NEEDED.items()
    )
    return home if complete else None


def python_of(home: Path) -> Path:
    return home / "venv" / "Scripts" / "python.exe"


class Host:
    """One speech process. Started when needed, ended when idle, canceled or closed."""

    def __init__(self, home: Path, idle: float = IDLE, grace: float = 0.0) -> None:
        """``grace``: how long something canceled may still take. Loading a voice again takes
        longer than the end of a sentence nobody will hear."""
        self.grace = grace
        self._home = home
        self._idle = idle
        self._turn = threading.Lock()  # one question at a time
        self._guard = threading.Lock()  # around _process
        self._process: subprocess.Popen[bytes] | None = None
        self._timer: threading.Timer | None = None
        self._closed = False
        self.started = 0  # how many processes there have been: a new one knows nothing yet

    @property
    def running(self) -> bool:
        with self._guard:
            return self._process is not None and self._process.poll() is None

    def ask(
        self,
        message: dict[str, Any],
        sound: bytes,
        canceled: Callable[[], bool],
        longest: float | None = None,
    ) -> tuple[dict[str, Any], bytes]:
        """``longest``: seconds after which it is taken for stalled and ended."""
        with self._turn:
            if canceled():
                raise VoiceError(VoiceProblem.CANCELED)
            process = self._start()
            found: list[tuple[dict[str, Any], bytes]] = []

            def talk() -> None:
                with suppress(OSError, ValueError, struct.error):  # it ended: by us or by itself
                    found.append(_exchange(process, message, sound))

            talking = threading.Thread(target=talk, name="eva-speech-pipe", daemon=True)
            talking.start()
            end = time.monotonic() + (_LONGEST if longest is None else longest)
            while talking.is_alive():
                if canceled() or time.monotonic() > end:
                    was_canceled = canceled()
                    talking.join(self.grace if was_canceled else 0)
                    if was_canceled and not talking.is_alive() and found:
                        self._rest()
                        raise VoiceError(VoiceProblem.CANCELED)
                    self.stop()
                    talking.join(5)
                    raise VoiceError(VoiceProblem.CANCELED if was_canceled else VoiceProblem.FAILED)
                talking.join(0.03)
            self._rest()
        if not found:
            self.stop()
            raise VoiceError(VoiceProblem.CANCELED if canceled() else VoiceProblem.FAILED)
        answer, made = found[0]
        if not answer.get("ok"):
            _log.warning("speech.problem", extra={"kind": str(answer.get("problem"))[:40]})
            raise VoiceError(VoiceProblem.FAILED)
        return answer, made

    def _start(self) -> subprocess.Popen[bytes]:
        with self._guard:
            if self._closed:
                raise VoiceError(VoiceProblem.CANCELED)
            if self._timer is not None:
                self._timer.cancel()
            if self._process is not None and self._process.poll() is None:
                return self._process
            root = os.environ.get("SYSTEMROOT", r"C:\Windows")
            try:
                self._process = subprocess.Popen(  # noqa: S603 - our own file, by its full path
                    [
                        str(python_of(self._home)),
                        "-I", str(HOST), str(self._home / "models"),
                    ],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    cwd=self._home,
                    env={"SYSTEMROOT": root, "PATH": str(Path(root) / "System32")},
                    creationflags=0x08000000 | 0x00004000,  # no window; below normal priority
                )  # fmt: skip
            except OSError:
                raise VoiceError(VoiceProblem.NO_ENGINE) from None
            self.started += 1
            end_with_eva(self._process.pid)
            return self._process

    def _rest(self) -> None:
        with self._guard:
            if self._closed or self._process is None or math.isinf(self._idle):
                return
            if self._timer is not None:
                self._timer.cancel()
            process = self._process
            self._timer = threading.Timer(self._idle, lambda: self._unused(process))
            self._timer.daemon = True
            self._timer.start()

    def _unused(self, process: subprocess.Popen[bytes]) -> None:
        if self._turn.acquire(blocking=False):  # otherwise it is in use after all
            try:
                if self._process is process:
                    self.stop()
            finally:
                self._turn.release()

    def stop(self) -> None:
        """End it now, whatever it is doing. Its memory goes with it."""
        with self._guard:
            process, self._process = self._process, None
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
        if process is None:
            return
        process.kill()
        try:
            process.wait(5)
        except subprocess.TimeoutExpired:
            _log.warning("speech.still_running")
        for pipe in (process.stdin, process.stdout):
            if pipe is not None:
                with suppress(OSError):
                    pipe.close()

    def close(self) -> None:
        with self._guard:
            self._closed = True
        self.stop()


def _exchange(
    process: subprocess.Popen[bytes], message: dict[str, Any], sound: bytes
) -> tuple[dict[str, Any], bytes]:
    if process.stdin is None or process.stdout is None:
        raise ValueError
    body = json.dumps({**message, "bytes": len(sound)}).encode()
    process.stdin.write(struct.pack("<I", len(body)) + body + sound)
    process.stdin.flush()
    size = struct.unpack("<I", process.stdout.read(4))[0]
    if size > 1_000_000:
        raise ValueError
    answer = json.loads(process.stdout.read(size))
    length = int(answer["bytes"])
    made = process.stdout.read(length) if 0 <= length <= 100_000_000 else b""
    if len(made) != length:
        raise ValueError
    return answer, made


# -- speaking -------------------------------------------------------------------------------------


class WordList:
    """Looks a word up in the sorted list without reading the list into memory."""

    def __init__(self, path: Path) -> None:
        with path.open("rb") as file:
            self._data = mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ)

    def __call__(self, word: str) -> str | None:
        wanted = word.encode()
        low, high = 0, len(self._data)
        while low < high:
            start = self._data.rfind(b"\n", 0, (low + high) // 2) + 1
            end = self._data.find(b"\n", start)
            here, _, said = self._data[start:end].partition(b" ")
            if here == wanted:
                return said.decode()
            if here < wanted:
                low = end + 1
            else:
                high = start
        return None


ENGLISH_VOICES = (
    ("af_heart", "Heart", "en-US"),
    ("af_bella", "Bella", "en-US"),
    ("bf_emma", "Emma", "en-GB"),
)
TAMIL_VOICE = Voice("eva:ta", "Tamil (Rasa)", "ta-IN", True, natural=True, tanglish=True)


class EvaVoices:
    """Implements TextToSpeech with the voices in the speech folder."""

    def __init__(self, home: Path) -> None:
        self._words: Look = WordList(home / "models" / "kokoro" / "words.txt")
        self.host = Host(home, grace=1.5)

    def voices(self) -> list[Voice]:
        english = [
            Voice(f"eva:{key}", name, where, True, natural=True)
            for key, name, where in ENGLISH_VOICES
        ]
        return [*english, TAMIL_VOICE]

    def say(
        self, text: str, voice: str, speed: int, canceled: Callable[[], bool] = lambda: False
    ) -> Speech:
        tamil = voice == TAMIL_VOICE.id
        made = spoken(text, self._words, tamil=tamil)
        if not made.parts:
            return Speech(b"", RATE)
        answer, pcm = self.host.ask(
            {
                "do": "say",
                "engine": "piper-ta" if tamil else "kokoro",
                "voice": voice.removeprefix("eva:"),
                "speed": 1 + max(-5, min(5, speed)) * 0.07,
                "sounds": made.sounds,
            },
            b"",
            canceled,
        )
        rate = int(answer["rate"])
        return Speech(pcm, rate, _word_times(made, len(pcm) / 2 / rate))


def _word_times(made: Spoken, seconds: float) -> tuple[Word, ...]:
    """When each word is said. The voices don't tell, so this spreads the time over the sounds;
    it is close enough to follow a caption, not to cut the sound."""
    total = sum(length for _, length in made.parts) or 1
    words, at = [], 0
    for said, length in made.parts:
        words.append(Word(seconds * at / total, said.start, said.length))
        at += length
    return tuple(words)


class AllVoices:
    """Eva's voices and those of Windows, as one."""

    def __init__(self, own: EvaVoices, windows: TextToSpeech) -> None:
        self._own, self._windows = own, windows

    def voices(self) -> list[Voice]:
        return [*self._own.voices(), *self._windows.voices()]

    def say(
        self, text: str, voice: str, speed: int, canceled: Callable[[], bool] = lambda: False
    ) -> Speech:
        engine = self._own if voice.startswith("eva:") else self._windows
        return engine.say(text, voice, speed, canceled)

    def release(self) -> None:
        self._own.host.stop()


# -- hearing --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Expected:
    programs: tuple[str, ...]
    net: Net
    names: dict[int, str]  # the pieces, by their number
    graph: bytes

    def meaning(self, labels: list[int]) -> str | None:
        return meaning(told(labels, self.names, self.net))


class EvaRecogniser:
    """Implements SpeechToText: IndicConformer for Tamil and Tanglish, Whisper for English."""

    name = "Whisper Small and IndicConformer"
    languages = ("English", "Tamil", "Tanglish")

    def __init__(self, home: Path) -> None:
        self.host = Host(home)
        self._tokens = home / "models" / "indicconformer-ta" / "tokens.txt"
        self._words = home / "models" / "kokoro" / "words.txt"
        self._programs: tuple[str, ...] | None = None  # None: nobody said, so no graph
        self._ready: _Expected | None = None
        self._given = 0  # the process that has the graph

    def expect(self, programs: tuple[str, ...]) -> None:
        self._programs = programs

    def _expect(self, canceled: Callable[[], bool]) -> _Expected | None:
        """The graph for these programs, in the process that listens. Made once for each set of
        programs; a new process is given it again."""
        programs = self._programs
        if programs is None:
            return None
        if self._ready is None or self._ready.programs != programs:
            look = WordList(self._words)
            net = net_of(programs, lambda word: in_tamil_letters(word, look))
            labels = pieces(self._tokens.read_text(encoding="utf-8"))
            graph = Graph(labels).build(net)
            self._ready = _Expected(programs, net, {i: t for t, i in labels.items()}, graph)
            self._given = 0
        if not (self._given and self._given == self.host.started and self.host.running):
            place = tempfile.NamedTemporaryFile(prefix="eva-", suffix=".fst", delete=False)  # noqa: SIM115
            try:
                with place:
                    place.write(self._ready.graph)
                self.host.ask({"do": "expect", "graph": place.name}, b"", canceled)
            finally:
                Path(place.name).unlink(missing_ok=True)
            self._given = self.host.started
        return self._ready

    def hear(self, pcm: bytes, canceled: Callable[[], bool], language: str = "auto") -> Heard:
        seconds = len(pcm) / 2 / RATE

        known = None if language == "english" else self._expect(canceled)
        labels: list[int] = []

        def ask(engine: str, spoken_in: str = "") -> tuple[str, str]:
            question = {"do": "hear", "engine": engine, "language": spoken_in}
            answer, _ = self.host.ask(question, pcm, canceled)
            if engine == "tamil":
                labels.extend(answer.get("labels", ()))
            # With a graph the engine also writes down the pauses between the sounds.
            text = str(answer["text"]).replace("<blk>", "")
            return tidy(text), str(answer.get("language", ""))

        if language == "english":
            text, _ = ask("whisper", "en")
        else:
            tamil, _ = ask("tamil")
            # Its text is there in a moment and usually tells. If not, Whisper names the language:
            # it is right about English, and Tamil it takes for all sorts of languages.
            meant = known.meaning(labels) if known is not None and labels else None

            def reading(english: Callable[[], str]) -> str:
                if meant is None:
                    return best(tamil, english)
                return meant or as_typed(tamil)  # "": a refusal, or nothing to guess at

            if language != "auto" or sounds_tamil(tamil) or is_tanglish_request(tamil):
                text = reading(lambda: ask("whisper", "en")[0])
            else:
                english, found = ask("whisper")
                text = english if found == "en" and english else reading(lambda: english)
        return Heard(text, plausible(text, seconds))

    def prepare(self, language: str, canceled: Callable[[], bool]) -> None:
        wanted = {"english": (("whisper", "en"),), "auto": (("tamil", ""), ("whisper", ""))}
        if language != "english":
            self._expect(canceled)
        for engine, spoken_in in wanted.get(language, (("tamil", ""),)):
            question = {"do": "load", "engine": engine, "language": spoken_in}
            self.host.ask(question, b"", canceled)

    def release(self) -> None:
        self.host.stop()


# What Whisper writes for noise and silence, from the subtitles it was trained on.
_NOTHING = re.compile(
    r"[\[(*♪].*[\])*♪]|(?:thank you|thanks for watching|please subscribe|you|bye)\W*", re.I
)


def tidy(text: str) -> str:
    text = " ".join(text.split())
    return "" if _NOTHING.fullmatch(text) else text


def plausible(text: str, seconds: float) -> float:
    """The engines give no usable score, and theirs couldn't be compared. So: is this as much text
    as somebody can say in this time, without the loops a recogniser falls into?"""
    words = text.casefold().split()
    if not words:
        return 0.0
    loops = len(words) >= 6 and len(set(words)) * 3 <= len(words)
    pace = len(text) / max(seconds, 0.3)
    return 0.3 if loops or not 2 <= pace <= 32 else 0.8


def _shapes(ears: EvaRecogniser, mouth: AllVoices) -> tuple[SpeechToText, TextToSpeech]:
    return ears, mouth  # mypy checks the shapes
