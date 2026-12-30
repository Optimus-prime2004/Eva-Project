"""The wake-phrase detector's own work: what of the room's sound it looks at, and when. How well the
model hears is measured in benchmarks/run_wake.py."""

from __future__ import annotations

import array
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from eva.core.voice import VoiceError, VoiceProblem
from eva.infra.speech import client, wake
from eva.infra.speech.client import Host
from eva.infra.speech.wake import FILES, FOLDER, WakeWords, wake_phrases

PIECE = 800  # samples in 50 ms


def tone(loud: int) -> bytes:
    return array.array("h", [loud, -loud] * (PIECE // 2)).tobytes()


class FakeHost(Host):
    def __init__(self) -> None:
        self.asked: list[tuple[bool, int]] = []
        self.name = ""
        self.breaks = self.ended = False
        self.up = True
        self.limits: list[float | None] = []
        self.told: list[dict[str, Any]] = []

    @property
    def running(self) -> bool:
        return self.up

    def ask(
        self,
        message: dict[str, Any],
        sound: bytes,
        canceled: Callable[[], bool],
        longest: float | None = None,
    ) -> tuple[dict[str, Any], bytes]:
        self.up = True
        self.limits.append(longest)
        self.told.append(message)
        if self.breaks:
            raise VoiceError(VoiceProblem.FAILED)
        self.asked.append((message["new"], len(sound) // len(tone(1))))
        return {"ok": True, "name": self.name}, b""

    def close(self) -> None:
        self.ended = True


@pytest.fixture
def host() -> FakeHost:
    return FakeHost()


def ready(words: WakeWords) -> WakeWords:
    """Its model is loaded on the side."""
    end = time.monotonic() + 5
    while not words.ready and time.monotonic() < end:
        time.sleep(0.005)
    return words


def test_silence_is_never_looked_at(host: FakeHost) -> None:
    words = ready(WakeWords(host))
    host.asked.clear()
    assert not any(words.feed(tone(20)) for _ in range(400))
    assert host.asked == []


def test_a_sound_is_looked_at_with_what_came_before_it_and_once_only(host: FakeHost) -> None:
    words = ready(WakeWords(host))
    host.asked.clear()
    for _ in range(40):
        words.feed(tone(20))
    for _ in range(12):
        words.feed(tone(3000))
    for _ in range(60):
        words.feed(tone(20))
    first, *rest = host.asked
    assert first == (True, 10)  # half a second, the new piece among them
    assert rest and all(not new and pieces == 4 for new, pieces in rest)
    looked = sum(pieces for _, pieces in host.asked)
    assert looked <= 12 + 24 + 9  # it stops soon after the sound
    count = len(host.asked)
    words.feed(tone(3000))
    assert host.asked[count][0] is True  # the next sound starts afresh


def test_a_steady_noise_stops_counting_as_a_sound(host: FakeHost) -> None:
    words = ready(WakeWords(host))
    for loud in range(60, 200, 2):
        for _ in range(5):
            words.feed(tone(loud))
    host.asked.clear()
    for _ in range(100):
        words.feed(tone(200))
    assert host.asked == []


def test_the_phrase_wakes_once(host: FakeHost) -> None:
    words = ready(WakeWords(host))
    host.name = "hey_eva"
    assert words.feed(tone(3000))
    host.name = ""
    assert not words.feed(tone(20))


def test_a_detector_that_broke_is_left_alone_for_a_while(host: FakeHost) -> None:
    now = [0.0]
    words = ready(WakeWords(host, lambda: now[0]))
    host.breaks = True
    assert not words.feed(tone(3000))
    host.breaks, host.name = False, "hey_eva"
    words.reset()
    assert not words.feed(tone(3000))
    now[0] = 11
    words.reset()
    assert words.feed(tone(3000))
    words.close()
    assert host.ended


def test_without_its_model_there_is_no_detector(tmp_path: Path) -> None:
    assert wake_phrases(tmp_path) is None
    folder = tmp_path / "models" / FOLDER
    folder.mkdir(parents=True)
    for name in FILES:
        (folder / name).write_bytes(b"x")
    assert wake_phrases(tmp_path) is not None


def test_a_stalled_detector_never_keeps_the_microphone_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It works on the microphone's thread: a lock must get through while it waits."""
    stand_in = tmp_path / "stand_in.py"
    stand_in.write_text(
        "import json, struct, sys, time\n"
        "i, o = sys.stdin.buffer, sys.stdout.buffer\n"
        "for n in range(9):\n"
        "    m = json.loads(i.read(struct.unpack('<I', i.read(4))[0])); i.read(m['bytes'])\n"
        "    if n: time.sleep(60)\n"
        "    b = json.dumps({'ok': True, 'bytes': 0}).encode()\n"
        "    o.write(struct.pack('<I', len(b)) + b); o.flush()\n"
    )
    monkeypatch.setattr(client, "HOST", stand_in)
    monkeypatch.setattr(client, "python_of", lambda _home: Path(sys.executable))
    monkeypatch.setattr(wake, "_LONGEST", 60.0)
    locked = threading.Event()
    real = Host(tmp_path, idle=float("inf"))
    words = ready(WakeWords(real, canceled=locked.is_set))
    threading.Timer(0.3, locked.set).start()
    began = time.monotonic()
    assert not words.feed(tone(3000))
    assert time.monotonic() - began < 3 and not real.running

    locked.clear()  # and without a lock it is given up after a while
    monkeypatch.setattr(wake, "_LONGEST", 0.3)
    again = ready(WakeWords(Host(tmp_path, idle=float("inf")), canceled=locked.is_set))
    began = time.monotonic()
    assert not again.feed(tone(3000))
    assert time.monotonic() - began < 3
    again.close()


def test_a_new_process_is_loaded_on_the_side(host: FakeHost) -> None:
    """The microphone's thread goes on meanwhile: claps and words are still noticed."""
    words = ready(WakeWords(host))
    assert host.limits == [wake._LOADING]
    words.feed(tone(3000))
    assert host.limits[-1] == wake._LONGEST
    host.up, host.name = False, "HEY_EVA"  # it stalled and was ended
    words.reset()
    assert not words.feed(tone(3000))  # nothing waits for it
    ready(words)
    assert host.limits[-1] == wake._LOADING
    words.reset()
    assert words.feed(tone(3000))


def test_loading_never_holds_up_the_microphone(host: FakeHost) -> None:
    go = threading.Event()
    ask = host.ask
    host.ask = lambda *a: (go.wait(5), ask(*a))[1]  # type: ignore[method-assign]
    began = time.monotonic()
    words = WakeWords(host)
    assert not any(words.feed(tone(3000)) for _ in range(20))
    assert time.monotonic() - began < 1
    go.set()


@pytest.mark.parametrize("level", [1, 3, 5])
def test_the_owner_sets_how_readily_it_wakes(host: FakeHost, level: int) -> None:
    words = ready(WakeWords(host, level=level))
    words.feed(tone(3000))
    assert (host.told[-1]["worth"], host.told[-1]["sure"]) == wake.LEVELS[level]
    worth, sure = zip(*(wake.LEVELS[n] for n in range(1, 6)), strict=True)
    assert list(worth) == sorted(worth) and list(sure) == sorted(sure, reverse=True)


def test_it_rests_after_waking(host: FakeHost) -> None:
    now = [0.0]
    words = ready(WakeWords(host, lambda: now[0], rest=2.0))
    host.name = "HEY_EVA"
    assert words.feed(tone(3000))
    now[0] = 1.0
    assert not words.feed(tone(3000))  # still within the two seconds
    now[0] = 9.0
    assert words.feed(tone(3000))
