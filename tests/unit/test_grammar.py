"""What the Tamil recogniser is told to listen for, and what comes of its answer. No model here."""

from __future__ import annotations

import pytest

from eva.core.voice.grammar import Net, meaning, net_of
from eva.core.voice.letters import in_tamil_letters
from eva.infra.speech.graph import LABELS, Graph, pieces, told

SOUNDS = {"chrome": "kɹˈOm", "excel": "ɪksˈɛl", "open": "ˈOpən", "zoom": "zˈum"}
PROGRAMS = ("Google Chrome", "Microsoft Excel", "Notepad")


def look(word: str) -> str | None:
    return SOUNDS.get(word)


@pytest.fixture(scope="module")
def net() -> Net:
    return net_of(PROGRAMS, lambda word: in_tamil_letters(word, look))


def number(net: Net, wanted: str) -> str:
    """The pattern with this meaning."""
    from eva.core.voice.grammar import _PATTERNS

    return str(next(i for i, (_, says) in enumerate(_PATTERNS) if says == wanted))


def test_english_words_are_spelled_as_the_recogniser_hears_them() -> None:
    assert "க்ரோம்" in in_tamil_letters("chrome", look)
    assert "ஓபன்" in in_tamil_letters("open", look)
    assert in_tamil_letters("பண்ணு", look) == ("பண்ணு",)  # Tamil stays as it is written
    assert len(in_tamil_letters("excel", look)) <= 16


def test_the_programs_on_this_pc_are_listened_for(net: Net) -> None:
    apps = {value for name, value in net.labels if name == "app"}
    assert apps == {"Google Chrome", "Microsoft Excel", "Notepad"}


def test_a_command_is_told_in_words_evas_rules_read(net: Net) -> None:
    said = number(net, "open {app}")
    assert meaning([("app", "Google Chrome"), ("pattern", said)]) == "open Google Chrome"
    volume = number(net, "set the volume to {percent}")
    assert meaning([("percent", "40"), ("pattern", volume)]) == "set the volume to 40"


def test_what_was_not_understood_is_never_filled_in(net: Net) -> None:
    volume = number(net, "set the volume to {percent}")
    assert meaning([("text", "ஏதோ"), ("pattern", volume)]) is None  # no number was heard
    assert meaning([("text", "ஏதோ")]) is None  # no command at all
    app = number(net, "open {app}")
    assert meaning([("text", "செல்லம்"), ("pattern", app)]) == "open செல்லம்"  # Eva will ask


def test_refusals_and_whats_too_important_are_not_guessed() -> None:
    from eva.core.voice.grammar import _PATTERNS

    for i, (pattern, says) in enumerate(_PATTERNS):
        if "வேண்டாம்" in pattern or "நிறுத்து|" in pattern[:30]:
            assert says == "", pattern
            assert meaning([("pattern", str(i))]) == ""


def test_a_reminder_keeps_its_day_and_time(net: Net) -> None:
    said = number(net, "{day} {part} {hour}{minute} மணிக்கு {words} remind பண்ணு")
    found = [
        ("day", "நாளைக்கு"), ("part", "காலையில்"), ("hour", "9"), ("text", "மீட்டிங்"),
        ("pattern", said),
    ]  # fmt: skip
    assert meaning(found) == "நாளைக்கு காலையில் 9 மணிக்கு மீட்டிங் remind பண்ணு"
    without = [f for f in found if f[0] != "hour"]
    assert meaning(without) is None


TOKENS = pieces("▁ஓ 0\nப 1\nன் 2\n▁ப 3\nண் 4\nணு 5\n<blk> 6\n<unk> 7\n")


def test_the_answer_of_the_engine_becomes_labels_and_text() -> None:
    small = Net()
    small.label("app", "Notepad")
    names = {i: t for t, i in TOKENS.items()}
    assert told([1, 2, 3, LABELS, 4, 5], names, small) == [
        ("text", "ஓபன்"), ("app", "Notepad"), ("text", "பண்"),
    ]  # fmt: skip
    assert told([LABELS + 99], names, small) == []  # nothing the grammar has


def test_the_graph_is_what_the_engine_reads() -> None:
    import struct

    small = Net()
    small.join(Net.START, Net.END, "word", ("ஓபன்",))
    data = Graph(TOKENS).build(small)
    assert struct.unpack_from("<i", data)[0] == 2125659606
    states = struct.unpack_from("<q", data, 4 + 10 + 12 + 8 + 8 + 8)[0]
    assert states > 2
    assert Graph(TOKENS).build(small) == data
