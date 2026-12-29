"""Which command a misheard sentence was, by its sound. It is only ever asked about, never done."""

from __future__ import annotations

import time

import pytest
from hypothesis import given
from hypothesis import strategies as st

from eva.core.voice.guess import commands, distance, nearest, sound

PROGRAMS = ("Google Chrome", "Spotify", "Microsoft Word", "Microsoft Excel", "Calculator",
            "Notepad", "Antigravity IDE", "VS Code", "File Explorer", "WhatsApp")  # fmt: skip


@pytest.mark.parametrize(
    ("tamil", "latin"),
    [("ஓபன் பண்ணு", "open pannu"), ("கால்குலேட்டர்", "calculator"), ("சத்தம்", "sattam")],
)
def test_the_same_words_sound_nearly_the_same_in_both_scripts(tamil: str, latin: str) -> None:
    assert distance(sound(tamil), sound(latin)) < 0.2


@pytest.mark.parametrize(
    ("heard", "meant"),
    [
        ("ஈவா ஸ்போட்டிபாய open பண்ணு", "open Spotify"),
        ("எக்ஸெல் ஆ open பண்ணு", "open Microsoft Excel"),
        ("note பேஜ் open பண்ணி குடு", "open Notepad"),
        ("சத்தத்தைக் குட்டு", "volume up"),
        ("கொஞ்சம் வால்யூம் ஜாஸ்தி பண்ணு", "volume up"),
        ("எல்லா விண்டுவையும் சிறுத்தாக்கு", "minimise all windows"),
        ("என்ன ஒர்க் பெயிண்டிங் இருக்கு", "what work is pending"),
    ],
)
def test_nearest(heard: str, meant: str) -> None:
    assert nearest(heard, commands(PROGRAMS)) == meant


@pytest.mark.parametrize(
    "talk",
    ["வானம் ஏன் நீலமா இருக்கு", "உனக்கு என்ன பிடிக்கும்", "எப்படி இருக்க", "நல்லா தூங்க என்ன பண்ணலாம்",
     "how are you", "tell me a joke", "what is the capital of France", "", "ம்"],
)  # fmt: skip
def test_talk_is_nobodys_command(talk: str) -> None:
    assert nearest(talk, commands(PROGRAMS)) is None


def test_the_same_ending_makes_no_two_names_alike() -> None:
    assert nearest("கால்குலேட்டா open பண்ணு", commands(())) is None  # not "open google"


def test_two_programs_that_sound_alike_are_not_told_apart() -> None:
    assert nearest("நோட்பேட் open பண்ணு", commands(("Notepad", "Note Pad"))) is None


@pytest.mark.parametrize(
    "said",
    ["chrome ah close pannu", "க்ரோம close பண்ணு", "Eva lock pannu", "ellathaiyum pause pannu",
     "amma ku whatsapp pannu", "Suresh ku phone pannu", "notepad ah minimise pannu"],
)  # fmt: skip
def test_closing_locking_and_sending_are_not_taken_for_something_else(said: str) -> None:
    assert nearest(said, commands(PROGRAMS)) is None


def test_it_takes_no_noticeable_time_with_many_programs() -> None:
    many = tuple(f"Program number {n} for making things" for n in range(200))
    known = commands((*PROGRAMS, *many))
    begun = time.perf_counter()
    nearest("எக்ஸெல் ஆ open பண்ணு", known)
    assert time.perf_counter() - begun < 0.25


def test_nothing_that_steers_eva_is_ever_guessed() -> None:
    meant = {c.text for c in commands(PROGRAMS)}
    assert not meant & {"stop", "pause", "lock", "resume", "approve", "stop listening"}
    assert not any(text.startswith(("close", "delete", "cancel")) for text in meant)


@given(st.text("aeiourkspmnltvy", max_size=14), st.text("aeiourkspmnltvy", max_size=14))
def test_the_short_cuts_change_no_result(a: str, b: str) -> None:
    whole = distance(a, b)
    cut = distance(a, b, 0.35)
    assert cut == whole or (cut == 1.0 and whole > 0.35)
