"""Stand-ins for a model, a microphone, speakers, a recogniser and voices. Nothing here opens a
device, and nothing runs outside this process."""

from __future__ import annotations

import math
import random
import threading
import time
from array import array
from collections.abc import Callable
from dataclasses import dataclass, field
from queue import Empty, SimpleQueue

from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QImage

from eva.core.application import LanguageModel as _Model
from eva.core.application import ModelError, ModelInfo, ModelProblem, Reply
from eva.core.voice import RATE, Heard, Speech, Voice, VoiceError, VoiceProblem, Word
from eva.desktop.ui.voice_desk import VoiceKit

QUIET = bytes(1600)  # 50 ms
LOUD = b"\x00\x20\x00\xe0" * 40  # a square wave


@dataclass
class FakeModel:
    """Answers with ``says`` at once, or only after ``go`` when ``waits``."""

    says: str = "Paris is the capital of France."
    waits: bool = False
    fails: ModelProblem | None = None
    up: bool = True
    installed: bool = True
    local: bool = True
    asked: list[str] = field(default_factory=list)
    released: list[str] = field(default_factory=list)
    stopped: int = 0
    started: int = 0
    go: threading.Event = field(default_factory=threading.Event)

    def running(self) -> bool:
        return self.up

    def start(self) -> None:
        self.started += 1
        self.up = True

    def close(self) -> None:
        self.go.set()

    def models(self) -> list[ModelInfo]:
        return [ModelInfo("fake:1b", 1_000_000_000)]

    def chat(
        self, model: str, ask: object, on_text: Callable[[str], None], canceled: Callable[[], bool]
    ) -> Reply:
        self.asked.append(str(getattr(ask, "messages", ask)))
        if getattr(ask, "schema", None) is not None:
            return Reply('{"kind": "conversation"}')
        on_text(self.says[:5])
        until = time.monotonic() + 5
        while self.waits and not self.go.wait(0.005) and time.monotonic() < until:
            if canceled():
                self.stopped += 1
                raise ModelError(ModelProblem.CANCELED)
        if self.fails is not None:
            raise ModelError(self.fails)
        on_text(self.says[5:])
        return Reply(self.says)

    def release(self, model: str) -> None:
        self.released.append(model)


def _is_a_model(model: FakeModel) -> _Model:
    return model  # mypy checks the shape


@dataclass
class FakeSpeakers:
    """Plays in no time, or until stopped when ``waits``."""

    waits: bool = False
    played: list[bytes] = field(default_factory=list)
    cut: int = 0

    def devices(self) -> list[str]:
        return ["Test speakers"]

    def play(
        self,
        pcm: bytes,
        rate: int,
        *,
        channels: int = 1,
        device: str = "",
        stopped: Callable[[], bool] = lambda: False,
        at: Callable[[float], None] = lambda _s: None,
    ) -> bool:
        if stopped():
            return False
        self.played.append(pcm)
        at(0.0)
        until = time.monotonic() + 5
        while self.waits and time.monotonic() < until:
            if stopped():
                self.cut += 1
                return False
            time.sleep(0.005)
        return True


@dataclass
class FakeMicrophone:
    opened: int = 0
    open_now: bool = False
    last: bytearray = field(default_factory=bytearray)

    def devices(self) -> list[str]:
        return ["Test microphone"]

    def record(
        self,
        allowed: Callable[[], bool],
        held: Callable[[], bool],
        heard: Callable[[bytes], None] = lambda _p: None,
        *,
        device: str = "",
        opened: Callable[[], None] = lambda: None,
    ) -> bytearray:
        if not held():
            raise VoiceError(VoiceProblem.NOTHING_HEARD)
        self.opened += 1
        self.open_now = True
        opened()
        try:
            while held():
                if not allowed():
                    raise VoiceError(VoiceProblem.CANCELED)
                heard(LOUD)
                time.sleep(0.005)
        finally:
            self.open_now = False
        self.last = bytearray(LOUD * (RATE // 80))
        return self.last

    line: SimpleQueue[bytes] = field(default_factory=SimpleQueue)
    lines: int = 0  # how often it was opened to stay open

    def listen(
        self,
        allowed: Callable[[], bool],
        heard: Callable[[bytes], None],
        *,
        device: str = "",
        opened: Callable[[], None] = lambda: None,
    ) -> None:
        """Hands over what a test puts in ``line``, else quiet. Runs faster than real time."""
        if not allowed():
            raise VoiceError(VoiceProblem.NOT_ALLOWED)
        self.lines += 1
        self.open_now = True
        opened()
        try:
            while allowed():
                try:
                    heard(self.line.get_nowait())
                except Empty:
                    heard(QUIET)
                    time.sleep(0.01)
        finally:
            self.open_now = False
        raise VoiceError(VoiceProblem.NOT_ALLOWED)

    def hears(self, pcm: bytes) -> None:
        for at in range(0, len(pcm), len(QUIET)):
            self.line.put(pcm[at : at + len(QUIET)])


@dataclass
class FakeRecogniser:
    text: str = "help"
    confidence: float = 0.9
    name: str = "a test recogniser"
    languages: tuple[str, ...] = ("English",)
    asked: list[str] = field(default_factory=list)

    def hear(self, pcm: bytes, canceled: Callable[[], bool], language: str = "auto") -> Heard:
        self.asked.append(language)
        text = self.next.pop(0) if self.next else self.text
        return Heard(text, self.confidence)

    next: list[str] = field(default_factory=list)  # what it hears, one after another
    prepared: int = 0

    def expect(self, programs: tuple[str, ...]) -> None:
        self.programs = programs

    def prepare(self, language: str, canceled: Callable[[], bool]) -> None:
        self.prepared += not canceled()

    released: int = 0

    def release(self) -> None:
        self.released += 1


@dataclass
class FakeVoices:
    said: list[str] = field(default_factory=list)
    asked: list[str] = field(default_factory=list)
    released: int = 0

    def release(self) -> None:
        self.released += 1

    def voices(self) -> list[Voice]:
        return [Voice("test-voice", "Test", "en-IN", True)]

    hold: threading.Event | None = None  # a sentence that takes long, until it is stopped
    stopped: bool = False

    def say(
        self, text: str, voice: str, speed: int, canceled: Callable[[], bool] = lambda: False
    ) -> Speech:
        self.said.append(text)
        self.asked.append(voice)
        while self.hold is not None and not self.hold.wait(0.01):
            if canceled():
                self.stopped = True
                raise VoiceError(VoiceProblem.CANCELED)
        return Speech(LOUD * 200, RATE, (Word(0.0, 0, len(text.split()[0])),))


SPEECH = LOUD * (RATE // 100)  # 0.8 s


def _claps() -> bytes:
    whole = array("h", bytes(2 * RATE * 2))
    rng = random.Random(3)
    for at in (0.6, 1.0):
        for n in range(800):
            value = int(rng.uniform(-1, 1) * 15_000 * math.exp(-n / 130))
            whole[int(at * RATE) + n] = value
    return whole.tobytes()


CLAPS = _claps()


@dataclass
class FakeWake:
    """Wakes on the pieces that are exactly ``WAKE_SOUND``."""

    fed: int = 0
    closed: int = 0

    def feed(self, pcm: bytes) -> bool:
        self.fed += 1
        return pcm == WAKE_SOUND

    def reset(self) -> None:
        pass

    def close(self) -> None:
        self.closed += 1


WAKE_SOUND = b"\x01\x00" * 800


@dataclass
class FakeSpeaker:
    """``voice``: who is talking now. Each number is a voice of its own."""

    voice: int = 0
    name: str = "test-speakers"
    broken: bool = False
    asked: int = 0

    def print_of(self, pcm: bytes, canceled: Callable[[], bool]) -> tuple[float, ...]:
        self.asked += 1
        if self.broken:
            raise VoiceError(VoiceProblem.FAILED)
        return tuple(1.0 if n == self.voice else 0.0 for n in range(64))


@dataclass
class Room:
    speakers: FakeSpeakers = field(default_factory=FakeSpeakers)
    microphone: FakeMicrophone = field(default_factory=FakeMicrophone)
    recogniser: FakeRecogniser = field(default_factory=FakeRecogniser)
    voices: FakeVoices = field(default_factory=FakeVoices)
    wake: FakeWake | None = None
    speaker: FakeSpeaker | None = None

    @property
    def kit(self) -> VoiceKit:
        wake = self.wake
        make = None if wake is None else lambda _canceled, _level, _rest: wake
        return VoiceKit(
            self.speakers, self.microphone, self.voices, self.recogniser, make, self.speaker
        )

    def say(self, words: str) -> None:
        """Somebody says this into the room. The recogniser will hear exactly these words."""
        self.recogniser.next.append(words)
        self.microphone.hears(SPEECH + QUIET * 60)

    def clap_twice(self) -> None:
        self.microphone.hears(CLAPS)


@dataclass
class FakeReader:
    """In place of Windows' reader."""

    says: str = "ValueError: bad size"
    waits: bool = False
    seen: list[tuple[int, int]] = field(default_factory=list)
    stopped: int = 0
    available: bool = True

    def read(self, gray: bytes, width: int, height: int, canceled: Callable[[], bool]) -> str:
        self.seen.append((width, height))
        end = time.monotonic() + 5
        while self.waits and time.monotonic() < end:
            if canceled():
                self.stopped += 1
                raise OSError("canceled")
            time.sleep(0.005)
        return self.says


@dataclass
class FakeGrabber:
    """One made-up window; the pictures are blank."""

    grabbed: list[QRect] = field(default_factory=list)

    def windows(self) -> list[QRect]:
        return [QRect(100, 100, 300, 200)]

    def grab(self, area: QRect) -> QImage:
        self.grabbed.append(area)
        image = QImage(area.size(), QImage.Format.Format_RGB32)
        image.fill(QColor("white"))
        return image
