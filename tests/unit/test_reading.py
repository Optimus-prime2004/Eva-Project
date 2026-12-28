"""How Eva reads things aloud: numbers, times, dates and technical words, in both languages."""

from __future__ import annotations

import pytest

from eva.core.voice.reading import english_number, ordinal, read_out, tamil_number
from eva.core.voice.sounds import is_tamil, latin_sounds, spoken

WORDS = {"hello": "həlˈO", "code": "kˈOd", "git": "ɡˈɪt", "hub": "hˈʌb", "check": "ʧˈɛk",
         "server": "sˈɜɹvəɹ", "java": "ʤˈɑvə", "script": "skɹˈɪpt"}  # fmt: skip


def _said(text: str, tamil: bool = False) -> str:
    return " ".join(s.words for s in read_out(text, tamil=tamil))


@pytest.mark.parametrize(
    ("written", "read"),
    [
        ("at 5:30 pm", "at five thirty PM"),
        ("17:05", "seventeen oh five"),
        ("9 a.m.", "nine AM"),
        ("2026-12-28", "December twenty eighth, twenty twenty six"),
        ("28/12/2026", "December twenty eighth, twenty twenty six"),
        ("March 3rd", "March third"),
        ("3 May 2007", "May third, two thousand and seven"),
        ("₹1,250.50", "one thousand two hundred and fifty point five zero rupees"),
        ("$1", "one dollar"),
        ("8 GB at 99.5%", "eight gigabytes at ninety nine point five percent"),
        ("in 1998", "in nineteen ninety eight"),
        ("the 21st", "the twenty first"),
        ("-4", "minus four"),
        ("99/99/2026", "ninety nine ninety nine two thousand and twenty six"),
    ],
)
def test_english(written: str, read: str) -> None:
    assert _said(written) == read


@pytest.mark.parametrize(
    ("written", "read"),
    [
        ("5:30 pm", "மாலை ஐந்து முப்பது"),
        ("காலை 9:00", "காலை ஒன்பது"),
        ("28/12/2026", "டிசம்பர் இருபத்தி எட்டு, இரண்டாயிரத்து இருபத்தி ஆறு"),
        ("₹500", "ஐநூறு ரூபாய்"),
        ("50%", "ஐம்பது சதவீதம்"),
    ],
)
def test_tamil(written: str, read: str) -> None:
    assert _said(written, tamil=True) == read


def test_numbers() -> None:
    assert [tamil_number(n) for n in (0, 11, 45, 100, 101, 999, 1000, 5000, 20000, 150000)] == [
        "பூஜ்ஜியம்", "பதினொன்று", "நாற்பத்தி ஐந்து", "நூறு", "நூற்றி ஒன்று",
        "தொள்ளாயிரத்து தொண்ணூற்றி ஒன்பது", "ஆயிரம்", "ஐயாயிரம்", "இருபதாயிரம்",
        "ஒரு லட்சத்து ஐம்பதாயிரம்",
    ]  # fmt: skip
    assert english_number(1_000_001) == "one million and one"
    assert [ordinal(n) for n in (1, 12, 20, 33)] == ["first", "twelfth", "twentieth",
                                                     "thirty third"]  # fmt: skip
    for n in (*range(2000), *range(2000, 10**9, 7_654_321)):  # none fails, none is empty
        assert english_number(n) and tamil_number(n)


def test_places_in_the_text_are_kept() -> None:
    text = "Meet at 5:30 pm, ok?"
    found = read_out(text, tamil=False)
    assert [text[s.start : s.start + s.length] for s in found] == ["Meet", "at", "5:30 pm", "ok"]
    assert [s.pause for s in found] == ["", "", ",", "?"]


def test_every_piece_has_its_share_of_the_sounds() -> None:
    made = spoken("Hello, code-ah check pannu 5 mani", WORDS.get, tamil=True)
    assert sum(length for _, length in made.parts) + 1 == len(made.sounds)  # and the full stop
    assert "koːɖaː" in made.sounds.replace("ˈ", "")  # one word, not two
    assert "pʌɳɳu" in made.sounds.replace("ˈ", "")


def test_tamil_words_stay_whole() -> None:
    made = spoken("இன்று உங்களுக்கு", WORDS.get, tamil=True)
    assert made.sounds == "ˈindru ˈuŋɡʌɭukku."


def test_words_no_list_has() -> None:
    def english(text: str) -> str:
        return spoken(text, WORDS.get, tamil=False).sounds

    assert english("GitHub") == "ɡˈɪt hˈʌb."
    assert english("JavaScript") == "ʤˈɑvə skɹˈɪpt."
    assert english("XYZ") == "ˈɛks wˈI zˈi."
    assert english("server's") == "sˈɜɹvəɹz."
    assert english("Meenakshi") == "mˈinʌkʃi."
    assert english("...") == ""
    assert latin_sounds("vaazhthukkal") == "vˈaːɻtukkʌl"


def test_which_voice_a_sentence_gets() -> None:
    assert is_tamil("இன்று வேலை") and is_tamil("Code-ah check pannalaama?")
    assert not is_tamil("Check the code, please.")


@pytest.mark.parametrize(
    "text", ["", " ", "\n", "🙂", "9" * 400, "a" * 5000, "'", "1,,,2", "1:2:3"]
)
@pytest.mark.parametrize("tamil", [True, False])
def test_nothing_breaks_it(text: str, tamil: bool) -> None:
    spoken(text, WORDS.get, tamil=tamil)
