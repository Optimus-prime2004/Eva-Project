"""What the Tamil recogniser writes, as somebody would type it."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from eva.core.assistant.phrases import in_one_script
from eva.core.voice.grammar import _PATTERNS
from eva.core.voice.heard import as_typed, sounds_tamil
from eva.infra.speech.client import EvaRecogniser
from eva.infra.speech.graph import LABELS


@pytest.mark.parametrize(
    ("heard", "typed"),
    [
        ("மாலை நான்கு மணிக்கு கால் பண்ண ரெமைண்ட் பண்ணு", "மாலை 4 மணிக்கு call பண்ண remind பண்ணு"),
        ("காலை ஒன்பது நாற்பத்தி ஐந்து மணிக்கு", "காலை 9:45 மணிக்கு"),
        ("மாலை ஐந்து முப்பது மணிக்கு", "மாலை 5:30 மணிக்கு"),
        ("நாளைக்கு காலை பத்துக்கு", "நாளைக்கு காலை 10 மணிக்கு"),
        ("இருபத்தி ஐந்து நிமிடம்", "25 நிமிடம்"),
        ("ஃபைல் ஓபன் பண்ண", "file open பண்ணு"),
        ("மீட்டிங்கு நோட் பண்ணு", "meeting க்கு note பண்ணு"),
        ("காலில ஒன்பது நாற்பத்தி ஐந்துக்கு", "காலைல 9:45 மணிக்கு"),
        ("நாளைக்கு காலை பத்துக்கோ", "நாளைக்கு காலை 10 மணிக்கு"),
        ("மாலை ஐந்து முப்பது பிரியா வராங்க", "மாலை 5:30 மணிக்கு பிரியா வராங்க"),
        ("முட்டை டூலிஸ்ட்ல போடு", "முட்டை to-do list ல போடு"),
        ("இருபத்தி ஐந்து மினட்ஸ் ஃபோகஸ் டைமை ஸ்டார்ட் பண்ணு", "25 minutes focus timer start பண்ணு"),
        ("நோட் பண்ண பார்சல் இருக்கு", "note பண்ணு பார்சல் இருக்கு"),
        ("டயர் மாத்தணும்னு நோட் பண்ணே", "டயர் மாத்தணும்னு note பண்ணு"),
        ("காலை இரண்டு மாத்திரை சாப்பிட", "காலை இரண்டு மாத்திரை சாப்பிட"),
        # numbers that are no time, and words that only look English, stay as they were said
        ("மூன்று யோசனைகள் கொடு", "மூன்று யோசனைகள் கொடு"),
        ("கால் வலிக்குது", "கால் வலிக்குது"),
        ("ஒரு ஜோக் சொல்லு", "ஒரு ஜோக் சொல்லு"),
        ("இரண்டு பேர் வந்தாங்க", "இரண்டு பேர் வந்தாங்க"),
        ("", ""),
    ],
)
def test_as_typed(heard: str, typed: str) -> None:
    assert as_typed(heard) == typed


@pytest.mark.parametrize("junk", ["்்்", "ாாா பண்ணு", "இருபத்தி", "ஒன்பது நாற்பத்தி", "மணிக்கு"])
def test_broken_words_are_no_problem(junk: str) -> None:
    as_typed(junk)


def test_tamil_and_english_are_told_apart_by_what_the_tamil_model_wrote() -> None:
    assert sounds_tamil("மாலை நான்கு மணிக்கு பல் மருத்துவரை அழைக்க நினைவூட்டு")
    assert sounds_tamil("இந்த code என்ன")
    # one Tamil-looking word in five: English in a short text, Tamil only in a longer one
    five = "ஹாஸ்போ இன்பன் அதர்ஸ் ஹஸ் மணிக்கு"
    assert not sounds_tamil(five)
    assert sounds_tamil(f"{five} {five}")
    assert not sounds_tamil("த ஹாஸ்போ ஹஸ் இன்பன் செ பேம் அதர்ஸ் ஹாஸ்போ இன்ஃபஷன் ஆப் அதர்ஸ்")
    assert not sounds_tamil("இந்த மக்குஹபஜன்சஸ்ப்ப")  # two words say too little
    assert not sounds_tamil("")


@pytest.mark.parametrize(
    ("typed", "read"),
    [
        ("calculator open பண்ணு", "calculator open pannu"),
        ("bread வாங்கணும் list ல போடு", "bread வாங்கணும் list la podu"),
        ("காலையில் கால் பண்ணு", "காலையில் கால் பண்ணு"),
        ("open", "open"),
    ],
)
def test_two_scripts_in_one_request(typed: str, read: str) -> None:
    assert in_one_script(typed) == read


class Ears:
    """The speech process, played."""

    def __init__(self, tamil: str, whisper: str = "", found: str = "en") -> None:
        self.tamil, self.whisper, self.found = tamil, whisper, found
        self.asked: list[tuple[str, str]] = []

    def ask(
        self, message: dict[str, Any], sound: bytes, canceled: Callable[[], bool]
    ) -> tuple[dict[str, Any], bytes]:
        engine, language = str(message["engine"]), str(message["language"])
        self.asked.append((engine, language))
        if engine == "tamil":
            return {"text": self.tamil, "language": ""}, b""
        return {"text": self.whisper, "language": language or self.found}, b""


def hear(ears: Ears, language: str = "auto") -> str:
    recogniser = EvaRecogniser(Path("nowhere"))
    recogniser.host = ears  # type: ignore[assignment]
    return recogniser.hear(b"\0\0" * 48_000, lambda: False, language).text


def test_clear_tamil_never_waits_for_whisper() -> None:
    ears = Ears("நாளை காலை பத்து மணிக்கு பில் அனுப்ப நினைவூட்டு")
    assert hear(ears) == "நாளை காலை 10 மணிக்கு பில் அனுப்ப நினைவூட்டு"
    assert ears.asked == [("tamil", "")]


def test_english_comes_from_whisper() -> None:
    ears = Ears("மைண்ட் மீ கவடன்ஸ்ட் பிம்", "Remind me to call the dentist at 4 p.m.")
    assert hear(ears) == "Remind me to call the dentist at 4 p.m."
    assert ears.asked == [("tamil", ""), ("whisper", "")]


@pytest.mark.parametrize("found", ["ta", "ml", "ms"])
def test_short_tamil_that_whisper_takes_for_another_language_stays_tamil(found: str) -> None:
    assert hear(Ears("கால்குலேட்டர் ஓபன் பண்ணு", "???", found)) == "calculator open பண்ணு"


def test_a_chosen_language_is_used() -> None:
    for language, engine in (("tamil", "tamil"), ("tanglish", "tamil"), ("english", "whisper")):
        ears = Ears("என்ன வேலை இருக்கு", "What is there to do?")
        hear(ears, language)
        assert [name for name, _ in ears.asked] == [engine], language
    assert ears.asked == [("whisper", "en")]


@pytest.mark.parametrize(
    ("heard", "typed"),
    [
        ("ஸ்டாப்", "stop"),
        ("லாக்", "lock"),
        ("பாஸ்", "pause"),
        ("ஈவா ஸ்டாப்", "stop"),
        ("ஸ்டாப் ஸ்டாப்", "stop"),
        ("ஸ்டாப் பண்ணு", "stop பண்ணு"),
        ("போஸ்ட் பண்ணு", "போஸ்ட் பண்ணு"),
        ("பஸ்", "பஸ்"),
        ("லக்", "லக்"),
        ("பஸ் பண்ணு", "பஸ் பண்ணு"),
    ],
)
def test_a_control_said_alone_works(heard: str, typed: str) -> None:
    assert as_typed(heard) == typed


def test_a_range_or_a_count_is_no_time() -> None:
    assert ":" not in as_typed("பத்து பதினைந்து நிமிடத்தில் ரிமைண்ட் பண்ணு")
    assert ":" not in as_typed("பத்து பதினைந்து மணி நேரம் ஆகும்")
    assert as_typed("இரவு பத்து முப்பது பேருக்கு சாப்பாடு") == "இரவு பத்து முப்பது பேருக்கு சாப்பாடு"
    assert as_typed("மாலை ஐந்து முப்பதுக்கு") == "மாலை 5:30 மணிக்கு"
    assert as_typed("காலை ஒன்பது நாற்பத்தி ஐந்து மணிக்கு") == "காலை 9:45 மணிக்கு"


# -- with the programs on this PC known -----------------------------------------------------------


class Host(Ears):
    """The speech process with a graph: it answers with the grammar's labels."""

    def __init__(self, home: Path, tamil: str, found: list[tuple[str, str]], whisper: str = "",
                 language: str = "ta") -> None:  # fmt: skip
        super().__init__(tamil, whisper, language)
        self.meant, self.started, self.running, self.graphs = found, 0, False, []
        self.recogniser = EvaRecogniser(home)
        self.recogniser.host = self  # type: ignore[assignment]

    def ask(self, message, sound, canceled):  # type: ignore[no-untyped-def]
        if not self.running:
            self.running, self.started = True, self.started + 1
        if message["do"] == "expect":
            graph = Path(message["graph"])
            self.graphs.append((graph, graph.stat().st_size))
            return {}, b""
        answer, made = super().ask(message, sound, canceled)
        if message["engine"] == "tamil":
            net = self.recogniser._ready.net  # type: ignore[union-attr]
            ids = [LABELS + net.labels.index(f) for f in self.meant if f in net.labels]
            answer["labels"] = ids
        return answer, made

    def hear(self, language: str = "auto") -> str:
        return self.recogniser.hear(b"\0\0" * 48_000, lambda: False, language).text


@pytest.fixture
def home(tmp_path: Path) -> Path:
    for folder, name, text in (
        ("indicconformer-ta", "tokens.txt", "▁ஓ 0\nப 1\nன் 2\n<blk> 3\n<unk> 4\n"),
        ("kokoro", "words.txt", "chrome kɹˈOm\nopen ˈOpən\n"),
    ):
        (tmp_path / "models" / folder).mkdir(parents=True)
        (tmp_path / "models" / folder / name).write_text(text, encoding="utf-8", newline="\n")
    return tmp_path


OPEN = ("pattern", "0")


def test_a_command_with_a_program_is_understood(home: Path) -> None:
    host = Host(home, "க்ரோம் ஓபன் பண்ணு", [("app", "Google Chrome"), OPEN])
    host.recogniser.expect(("Google Chrome", "Notepad"))
    assert host.hear() == "open Google Chrome"
    assert host.asked == [("tamil", "")]


def test_the_graph_is_given_once_to_each_process_and_leaves_no_file(home: Path) -> None:
    host = Host(home, "க்ரோம் ஓபன் பண்ணு", [("app", "Google Chrome"), OPEN])
    host.recogniser.expect(("Google Chrome",))
    host.hear()
    host.hear()
    assert len(host.graphs) == 1
    host.running = False  # it was unused for a while and ended
    host.hear()
    host.recogniser.expect(("Google Chrome", "Notepad"))
    host.hear()
    assert len(host.graphs) == 3
    assert all(size and not file.exists() for file, size in host.graphs)


def test_english_is_still_whispers(home: Path) -> None:
    host = Host(home, "ஒப் க்ரோம்", [("app", "Google Chrome"), OPEN], "Open Chrome.", "en")
    host.recogniser.expect(("Google Chrome",))
    assert host.hear() == "Open Chrome."
    assert host.hear("english") == "Open Chrome."


def test_a_refusal_stays_as_it_was_heard(home: Path) -> None:
    refusal = next(i for i, (p, says) in enumerate(_PATTERNS) if not says and "{app}" in p)
    host = Host(home, "க்ரோம் வேண்டாம்", [("app", "Google Chrome"), ("pattern", str(refusal))])
    host.recogniser.expect(("Google Chrome",))
    assert "வேண்டாம்" in host.hear("tanglish")
