"""Taking several requests out of one sentence, and leaving every other sentence whole."""

from __future__ import annotations

import pytest

from eva.core.assistant.steps import DO, ERROR, PROJECT, Step, error, project, split

KNOWN = {
    "open vs code", "vs code open pannu", "mute the sound", "minimise chrome", "open notepad",
    "remind me to call dad at 5 pm", "chrome திற", "search youtube for cats",
}  # fmt: skip


def known(part: str) -> Step | None:
    return Step(DO, part, acts=True) if part.casefold() in KNOWN else None


def texts(said: str) -> list[str]:
    return [s.text for s in split(said, known)]


def test_the_owners_example() -> None:
    steps = split("Open VS Code, find my Python project and explain the latest error.", known)
    assert [s.kind for s in steps] == [DO, PROJECT, ERROR]
    assert steps[1].language == "python"


@pytest.mark.parametrize(
    ("said", "parts"),
    [
        ("open VS Code and then mute the sound", ["open VS Code", "mute the sound"]),
        ("open notepad, mute the sound, minimise chrome",
         ["open notepad", "mute the sound", "minimise chrome"]),
        ("VS Code open panni mute the sound", ["VS Code open pannu", "mute the sound"]),
        ("Eva, open notepad and remind me to call dad at 5 pm",
         ["open notepad", "remind me to call dad at 5 pm"]),
        ("open notepad appuram search youtube for cats",
         ["open notepad", "search youtube for cats"]),
    ],
)  # fmt: skip
def test_known_requests_are_taken_apart(said: str, parts: list[str]) -> None:
    assert texts(said) == parts


@pytest.mark.parametrize(
    "said",
    [
        "open notepad", "I open notepad and feel happy", "bread and butter",
        "open notepad and delete everything", "mute the sound and, and",
        "open notepad, open notepad, open notepad, open notepad, open notepad, open notepad",
        "tell me about cats and dogs, then sing", "",
    ],
)  # fmt: skip
def test_a_sentence_with_anything_unknown_stays_whole(said: str) -> None:
    assert split(said, known) == ()


def test_projects_and_errors() -> None:
    found = project("find my python shop project")
    assert found is not None and (found.language, found.name) == ("python", "shop")
    assert project("find my keys") is None
    steps = error("explain the latest error in my Python project")
    assert steps is not None and [s.kind for s in steps] == [PROJECT, ERROR]
    assert error("explain errors in Python to me") is None
    assert error("what is an error budget") is None
