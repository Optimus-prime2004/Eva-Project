"""Speech and sound. No test opens a microphone: recording runs against a made-up one, and
recognition against speech that Windows itself makes."""

from __future__ import annotations

import ctypes
import math
import random
from array import array
from collections.abc import Callable
from typing import Any

import pytest

from eva.core.voice.ports import RATE, Voice, VoiceError, VoiceProblem
from eva.core.voice.sound import BANDS, Spectrum, level, samples, scaled, speech_only
from eva.core.voice.spoken import HIDDEN, pick_voice, pieces, speakable
from eva.infra.audio.sapi import WindowsRecogniser, WindowsVoices
from eva.infra.audio.winmm import Header, Microphone, Speakers, forget


def tone(seconds: float, loud: int) -> array[int]:
    return array("h", [loud if (i // 40) % 2 else -loud for i in range(int(RATE * seconds))])


def room(seconds: float, loud: int, seed: int = 1) -> array[int]:
    noise = random.Random(seed)  # noqa: S311 - made-up room noise
    return array("h", [int(noise.gauss(0, loud)) for _ in range(int(RATE * seconds))])


# -- sound -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("noise", [0, 40, 300])
def test_only_the_spoken_part_is_kept(noise: int) -> None:
    sound = room(1, noise) + tone(0.6, 3000) + room(1.5, noise, 2)
    part = speech_only(sound.tobytes())
    assert 0.6 <= len(part) / 2 / RATE <= 1.2
    assert max(samples(part)) > 9000  # and at a level a recogniser can use


def test_a_quiet_room_and_a_click_are_not_speech() -> None:
    assert speech_only(b"") == b""
    assert speech_only(room(2, 20).tobytes()) == b""
    assert speech_only((room(1, 5) + tone(0.03, 20000) + room(1, 5)).tobytes()) == b""


def test_somebody_who_talks_from_start_to_end_is_heard() -> None:
    assert speech_only(tone(1, 4000).tobytes())


def test_levels_follow_the_sound() -> None:
    assert level(bytes(800)) == 0
    assert 0 < level(tone(0.1, 300).tobytes()) < level(tone(0.1, 9000).tobytes()) <= 1
    assert max(samples(scaled(tone(0.1, 1000).tobytes(), 50))) == 250
    assert not any(samples(scaled(tone(0.1, 1000).tobytes(), 0)))


@pytest.mark.parametrize("rate", [RATE, 22_050, 24_000])
def test_the_bars_show_which_notes_are_heard(rate: int) -> None:
    spectrum = Spectrum(rate)

    def note(hertz: float) -> list[float]:
        wave = (int(9000 * math.sin(2 * math.pi * hertz * n / rate)) for n in range(rate // 4))
        return spectrum.at(array("h", wave).tobytes(), rate // 10)

    low, high = note(200), note(3000)
    assert len(low) == len(high) == BANDS
    assert low.index(max(low)) < 10 < 24 < high.index(max(high)) + 1
    assert all(0 <= value <= 1 for value in (*low, *high))
    assert spectrum.at(bytes(4000)) == [0.0] * BANDS
    assert len(spectrum.at(b"", 99_999)) == BANDS  # past the end: silence


# -- what is said aloud ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "secret",
    [
        "password: hunter2222",
        "the code is 48213-90317-44120",
        "sk-abcdefghijklmnopqrstuvwxyz123456",
        "https://example.test/reset?x=1",
        "card 4111 1111 1111 1111",
        "ABCD1234EFGH5678",
    ],
)
def test_secrets_are_never_spoken(secret: str) -> None:
    said = speakable(f"Here you are. {secret}")
    for part in ("hunter", "48213", "abcdef", "example", "4111", "ABCD"):
        assert part not in said
    assert HIDDEN in said


def test_an_answer_is_read_like_a_person_would() -> None:
    assert speakable("**Hello** there.\n- one\n- two") == "Hello there.\none\ntwo"
    assert "print" not in speakable("Try this:\n```\nprint(1)\n```")
    long = speakable("A sentence. " * 200)
    assert len(long) < 800 and long.endswith(HIDDEN)
    assert pieces("One. Two!\nThree") == ["One.", "Two!", "Three"]
    assert all(len(p) <= 220 for p in pieces("word " * 200))


def test_a_voice_must_speak_the_language() -> None:
    heera = Voice("h", "Heera", "en-IN", True)
    zira = Voice("z", "Zira", "en-US", True)
    ravi = Voice("r", "Ravi", "en-IN", False)
    voices = [ravi, zira, heera]
    assert pick_voice(voices, "", "Hello") is heera
    assert pick_voice(voices, "Zira", "Hello") is zira
    assert pick_voice(voices, "Zira", "வணக்கம்") is None


# -- a made-up sound card --------------------------------------------------------------------------


class Card:
    """winmm.dll as far as Eva uses it. Fills a buffer each time one is offered."""

    def __init__(self, *, devices: int = 1, open_result: int = 0) -> None:
        self.count = devices
        self.open_result = open_result
        self.calls: list[str] = []
        self.silent = False

    def __getattr__(self, name: str) -> Callable[..., int]:
        def call(*args: Any) -> int:
            self.calls.append(name)
            if name.endswith("GetNumDevs"):
                return self.count
            if name.endswith("Open"):
                return self.open_result
            if name in ("waveInAddBuffer", "waveOutWrite") and not self.silent:
                header = ctypes.cast(args[1], ctypes.POINTER(Header)).contents
                if name == "waveInAddBuffer":
                    ctypes.memset(header.data, 7, header.length)
                    header.recorded = header.length
                header.flags |= 1
            return 0

        return call


def turns(count: int) -> Callable[[], bool]:
    left = iter(range(count))
    return lambda: next(left, None) is not None


def test_recording_lasts_as_long_as_the_button_is_held() -> None:
    card, heard = Card(), list[bytes]()
    said = Microphone(card).record(lambda: True, turns(6), heard.append)
    assert len(said) == 5 * 1600 == sum(map(len, heard))
    assert card.calls[-1] == "waveInClose"
    forget(said)
    assert not any(said)


def test_a_microphone_that_is_not_allowed_is_never_opened() -> None:
    card = Card()
    with pytest.raises(VoiceError) as refused:
        Microphone(card).record(lambda: False, lambda: True)
    assert refused.value.problem is VoiceProblem.NOT_ALLOWED
    assert card.calls == []


def test_losing_permission_closes_it_and_drops_the_sound() -> None:
    card = Card()
    with pytest.raises(VoiceError) as refused:
        Microphone(card).record(turns(3), lambda: True)
    assert refused.value.problem is VoiceProblem.NOT_ALLOWED
    assert card.calls[-1] == "waveInClose"


@pytest.mark.parametrize(
    ("card", "problem"),
    [
        (Card(devices=0), VoiceProblem.NO_DEVICE),
        (Card(open_result=2), VoiceProblem.NO_DEVICE),
        (Card(open_result=1), VoiceProblem.BLOCKED),
    ],
)
def test_recording_problems(card: Card, problem: VoiceProblem) -> None:
    with pytest.raises(VoiceError) as raised:
        Microphone(card).record(lambda: True, lambda: True)
    assert raised.value.problem is problem


def test_a_recording_has_a_limit() -> None:
    said = Microphone(Card()).record(lambda: True, lambda: True, most=0.2)
    assert said


def test_playing_ends_and_can_be_stopped() -> None:
    card = Card()
    assert Speakers(card).play(bytes(100), RATE)
    assert card.calls[-1] == "waveOutClose"
    card.silent = True
    assert not Speakers(card).play(bytes(RATE * 20), RATE, stopped=lambda: True)
    assert not Speakers(Card(open_result=2)).play(bytes(100), RATE)


# -- Windows' own engines --------------------------------------------------------------------------


def at_16k(pcm: bytes, rate: int) -> bytes:
    values = samples(pcm)
    count = int(len(values) * RATE / rate)
    return array("h", [values[int(i * rate / RATE)] for i in range(count)]).tobytes()


def test_a_windows_voice_speaks_with_word_times() -> None:
    engine = WindowsVoices()
    voice = pick_voice(engine.voices(), "", "Hello")
    if voice is None:
        pytest.skip("this PC has no English voice")
    text = "Good evening. <b>How</b> can I help?"
    speech = engine.say(text, voice.id, 0)
    assert speech.seconds > 1
    assert [text[w.start : w.start + w.length] for w in speech.words][:2] == ["Good", "evening"]
    assert [w.at for w in speech.words] == sorted(w.at for w in speech.words)
    assert engine.say(text, voice.id, 5).seconds < speech.seconds


def test_the_windows_recogniser_reads_made_up_speech() -> None:
    engine, voices = WindowsRecogniser(), WindowsVoices()
    zira = next((v for v in voices.voices() if v.name == "Zira"), None)
    if not engine.languages or zira is None:
        pytest.skip("this PC has no English recogniser or voice")
    speech = voices.say("Open notepad please", zira.id, 0)
    sound = at_16k(speech.pcm, speech.rate)
    heard = engine.hear(sound, lambda: False)
    assert "notepad" in heard.text.casefold()
    assert 0 < heard.confidence <= 1
    with pytest.raises(VoiceError) as stopped:
        engine.hear(sound, lambda: True)
    assert stopped.value.problem is VoiceProblem.CANCELED
