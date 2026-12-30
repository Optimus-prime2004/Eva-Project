"""Eva's speech processes. The first tests use a stand-in process; the last need the engines that
scripts/get_speech.py fetches, and only computer-made sound. No microphone, no speakers."""

from __future__ from difflib import SequenceMatcher
import annotations

import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from eva.core.voice import RATE, VoiceError, VoiceProblem
from eva.infra.speech import client
from eva.infra.speech.client import EvaRecogniser, EvaVoices, Host, WordList, plausible, speech_home

STAND_IN = """
import json, os, struct, sys, time
def read():
    head = sys.stdin.buffer.read(4)
    if len(head) < 4: raise SystemExit
    m = json.loads(sys.stdin.buffer.read(struct.unpack("<I", head)[0]))
    return m, sys.stdin.buffer.read(m["bytes"])
while True:
    m, sound = read()
    if m["do"] == "slow": time.sleep(30)
    if m["do"] == "nearly": time.sleep(0.8)
    if m["do"] == "die": os._exit(3)
    if m["do"] == "junk":
        sys.stdout.buffer.write(b"\\xff" * 64); sys.stdout.buffer.flush(); continue
    said = dict(ok=m["do"] != "bad", env=sorted(os.environ), args=sys.argv[1:], bytes=len(sound))
    body = json.dumps(said).encode()
    sys.stdout.buffer.write(struct.pack("<I", len(body)) + body + sound); sys.stdout.buffer.flush()
"""


@pytest.fixture
def host(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Host]:
    stand_in = tmp_path / "stand_in.py"
    stand_in.write_text(STAND_IN)
    monkeypatch.setattr(client, "HOST", stand_in)
    monkeypatch.setattr(client, "python_of", lambda _home: Path(sys.executable))
    monkeypatch.setenv("EVA_SECRET_THING", "x")
    made = Host(tmp_path, idle=0.3)
    yield made
    made.close()


def _no() -> bool:
    return False


def test_sound_goes_there_and_back(host: Host) -> None:
    answer, sound = host.ask({"do": "echo"}, b"\x01\x02" * 100_000, _no)
    assert sound == b"\x01\x02" * 100_000
    assert not any(name.startswith(("EVA", "USER", "PYTHON")) for name in answer["env"])
    assert len(answer["args"]) == 1  # the models' folder


def test_cancel_ends_the_process_at_once(host: Host) -> None:
    stop = threading.Event()
    threading.Timer(0.3, stop.set).start()
    began = time.monotonic()
    with pytest.raises(VoiceError) as problem:
        host.ask({"do": "slow"}, b"", stop.is_set)
    assert problem.value.problem is VoiceProblem.CANCELED
    assert time.monotonic() - began < 5 and not host.running
    assert host.ask({"do": "echo"}, b"ab", _no)[1] == b"ab"  # and the next one works


def test_a_canceled_sentence_that_is_nearly_made_keeps_the_voice_loaded(host: Host) -> None:
    host.grace = 3.0
    host.ask({"do": "echo"}, b"", _no)
    before = host._process
    stop = threading.Event()
    threading.Timer(0.2, stop.set).start()
    with pytest.raises(VoiceError) as problem:
        host.ask({"do": "nearly"}, b"", stop.is_set)
    assert problem.value.problem is VoiceProblem.CANCELED
    assert host.running and host._process is before
    assert host.ask({"do": "echo"}, b"ab", _no)[1] == b"ab"  # not the canceled one's answer


def test_one_that_takes_longer_is_ended(host: Host) -> None:
    host.grace = 0.3
    began = time.monotonic()
    with pytest.raises(VoiceError):
        host.ask({"do": "slow"}, b"", lambda: time.monotonic() - began > 0.2)
    assert time.monotonic() - began < 5 and not host.running


def test_a_lock_ends_it_without_waiting(host: Host) -> None:
    host.grace = 20.0
    stop = threading.Event()
    threading.Timer(0.3, lambda: (stop.set(), host.stop())).start()
    began = time.monotonic()
    with pytest.raises(VoiceError):
        host.ask({"do": "slow"}, b"", stop.is_set)
    assert time.monotonic() - began < 5 and not host.running


def test_stop_from_another_thread(host: Host) -> None:
    threading.Timer(0.3, host.stop).start()
    with pytest.raises(VoiceError):
        host.ask({"do": "slow"}, b"", _no)
    assert not host.running


@pytest.mark.parametrize("what", ["die", "junk", "bad"])
def test_a_broken_engine_is_a_problem_not_a_crash(host: Host, what: str) -> None:
    with pytest.raises(VoiceError) as problem:
        host.ask({"do": what}, b"", _no)
    assert problem.value.problem is VoiceProblem.FAILED
    assert host.ask({"do": "echo"}, b"ab", _no)[1] == b"ab"


def test_an_idle_engine_gives_its_memory_back(host: Host) -> None:
    host.ask({"do": "echo"}, b"", _no)
    assert host.running
    end = time.monotonic() + 5
    while host.running and time.monotonic() < end:
        time.sleep(0.05)
    assert not host.running


def test_closed_stays_closed(host: Host) -> None:
    host.close()
    with pytest.raises(VoiceError):
        host.ask({"do": "echo"}, b"", _no)
    assert not host.running


def test_the_word_list(tmp_path: Path) -> None:
    words = sorted(f"w{i}" for i in range(500))
    (tmp_path / "w").write_bytes(b"".join(f"{w} s{w}\n".encode() for w in words))
    look = WordList(tmp_path / "w")
    assert all(look(w) == f"s{w}" for w in words)
    assert [look(w) for w in ("", "a", "w", "w0 ", "zz", "w4999", "அ")] == [None] * 7


def test_plausible() -> None:
    assert plausible("turn on the lights", 1.5) > 0.6
    assert plausible("the the the the the the the the", 3) < 0.6
    assert plausible("ok", 8) < 0.6 and plausible("", 1) == 0
    assert plausible("much more than anybody can say in such a short time", 0.4) < 0.6


# -- the real engines ------------------------------------------------------------------------------

HOME = speech_home()
needs_engines = pytest.mark.skipif(HOME is None, reason="scripts/get_speech.py has not been run")


def _to_16k(pcm: bytes, rate: int) -> bytes:
    from array import array

    values = array("h", pcm)
    step = rate / RATE
    return array("h", [values[int(i * step)] for i in range(int(len(values) / step))]).tobytes()


@needs_engines
def test_eva_hears_what_eva_says() -> None:
    assert HOME is not None
    voices, ears = EvaVoices(HOME), EvaRecogniser(HOME)
    try:
        for voice, language, text, words in (
            ("eva:af_heart", "english", "Remind me to call the bank at 5:30.", ("call", "bank")),
            ("eva:ta", "tamil", "இன்று உங்களுக்கு இரண்டு வேலைகள் இருக்கின்றன.", ("இரண்டு", "வேலை")),
        ):
            made = voices.say(text, voice, 0)
            assert made.seconds > 1 and made.words[0].at == 0
            assert [w.at for w in made.words] == sorted(w.at for w in made.words)
            heard = ears.hear(_to_16k(made.pcm, made.rate), _no, language)
            # The Tamil voice is a little different each time, and 1 in 20 loses a letter.
            close = SequenceMatcher(None, text.casefold(), heard.text.casefold()).ratio()
            assert close > 0.85 and words[-1 if language == "english" else 0] in heard.text, heard.text
            assert heard.confidence > 0.6
    finally:
        voices.host.close()
        ears.host.close()
