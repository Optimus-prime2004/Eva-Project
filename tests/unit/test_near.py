"""Reading what a recogniser nearly wrote: only when the exact words mean nothing to Eva's rules."""

from __future__ import annotations

import pytest

from eva.core.voice.near import best, by_sound, is_tanglish_request, known, latin, loosely


@pytest.mark.parametrize(
    ("tamil", "english"),
    [("க்ரோம்", "chrome"), ("கால்குலேட்டர்", "calculator"), ("ஸ்பாட்டிஃபை", "spotify"),
     ("எக்ஸெல்", "excel"), ("ஆன்டிகிராவிட்டி", "antigravity"), ("நோட்பேட்", "notepad"),
     ("வேர்ட்", "word"), ("ஃபைல் எக்ஸ்ப்ளோரர்", "file explorer")],
)  # fmt: skip
def test_a_word_sounds_the_same_in_both_scripts(tamil: str, english: str) -> None:
    assert by_sound(tamil) == by_sound(english)


@pytest.mark.parametrize(
    ("heard", "read"),
    [
        ("டேண்டிஸ்ட்கக்கு call பண்ண remind பண்ணு", "dentist க்கு call பண்ண remind பண்ணு"),
        ("ஃபைலிக்ஸ் ப்ளோரர் open பண்ணு", "file explorer open பண்ணு"),
        # everyday Tamil stays Tamil
        ("இன்னைக்கு வானிலை எப்படி இருக்கு", "இன்னைக்கு வானிலை எப்படி இருக்கு"),
        ("அம்மா எங்கே போனாங்க", "அம்மா எங்கே போனாங்க"),
    ],
)
def test_loosely(heard: str, read: str) -> None:
    assert loosely(heard) == read


@pytest.mark.parametrize(
    ("heard", "read"),
    [
        ("Chrome Open Fan New", "Chrome Open pannu"),
        ("Nalaiku Kalaila 7 Maniku walking poga remind Panu",
         "naalaiku kaalaila 7 manikku walking poga remind pannu"),
        ("Browser are open panu.", "Browser are open pannu"),
        ("Tell them that tomorrow is a three hour talk.",
         "Tell them that tomorrow is a three hour talk"),
    ],
)  # fmt: skip
def test_latin(heard: str, read: str) -> None:
    assert latin(heard) == read


@pytest.mark.parametrize(
    "text",
    ["chrome open pannu",
     "remind me to call mom at 5 pm",
     "ennoda tasks kaattu", "volume 40 percent",
     "நாளைக்கு காலை 7 மணிக்கு walking போக remind பண்ணு", "search youtube for songs",
     "ippo time enna"],
)  # fmt: skip
def test_commands_are_known(text: str) -> None:
    assert known(text)


@pytest.mark.parametrize(
    "text",
    ["I called the dentist at 4 o'clock and reminded him.", "I opened the calculator.", "",
     "வானம் ஏன் நீலமா இருக்கு", "Tomorrow morning at 5 am"],
)  # fmt: skip
def test_talk_and_translations_are_not_commands(text: str) -> None:
    assert not known(text)


def test_exact_words_come_first() -> None:
    asked: list[str] = []

    def english() -> str:
        asked.append("english")
        return "Open calculator"

    assert best("கால்குலேட்டர் ஓபன் பண்ணு", english) == "calculator open பண்ணு"
    assert asked == []  # the second recogniser isn't asked when the first will do


def test_a_word_is_put_right_in_a_request_that_is_known_anyway() -> None:
    heard = "மாலை நான்கு மணிக்கு டேண்டிஸ்ட்கக்கு கால் பண்ண ரெமைண்ட் பண்ணு"
    assert best(heard, lambda: "") == "மாலை 4 மணிக்கு dentist க்கு call பண்ண remind பண்ணு"


@pytest.mark.parametrize("said", ["வானம் ஏன் நீலமா இருக்கு", "உனக்கு என்ன பிடிக்கும் சொல்லு", "மழை வருமா"])
def test_talk_in_tamil_never_waits_for_the_second_recogniser(said: str) -> None:
    def english() -> str:
        raise AssertionError("asked")

    assert best(said, english) == said


def test_the_second_recogniser_only_counts_when_it_gives_a_command() -> None:
    heard = "ஈவா லோ பேன்யூ"
    assert best(heard, lambda: "Chrome Open Fan New") == "Chrome Open pannu"
    assert best(heard, lambda: "I like this very much") == "ஈவா லோ பண்ணு"


@pytest.mark.parametrize("guess", ["Stop", "Pause everything", "Eva lock", "lock pannu", "resume"])
def test_a_guess_never_becomes_a_control(guess: str) -> None:
    assert best("ஏதோ ஒன்னு பண்ணு", lambda: guess) == "ஏதோ ஒன்னு பண்ணு"


def test_numbers_must_have_been_heard_by_both() -> None:
    """The second recogniser makes numbers up. One it alone heard is never used."""
    heard = "ஏதோ பண்ணு"
    assert best(heard, lambda: "remind me to pay the bill at 5 pm") == heard
    assert best("ஐந்து மணிக்கு ஏதோ பண்ணு", lambda: "remind me to eat at 5 pm") != heard


@pytest.mark.parametrize(
    ("tamil", "sure"),
    [("கால்குலேட்டர் ஓபன் பண்ணு", True), ("யூடியூப் ஓபன் பண்ணு", True), ("ஓபன் கால்குலேட்டர்", False),
     ("வாட் இஸ் த டைம்", False), ("வானம் நீலமா இருக்கு", False)],
)  # fmt: skip
def test_a_plain_tanglish_request_needs_no_second_look(tamil: str, sure: bool) -> None:
    assert is_tanglish_request(tamil) is sure
