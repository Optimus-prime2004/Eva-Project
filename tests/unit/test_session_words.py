"""What somebody says to the conversation itself, not to Eva's abilities."""

from __future__ import annotations

import pytest

from eva.core.voice.session import Said, heard


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("That's all.", Said.DONE),
        ("that is all, thanks", Said.DONE),
        ("Sleep Eva.", Said.DONE),
        ("Eva, go to sleep", Said.DONE),
        ("okay thank you eva that's all", Said.DONE),
        ("thank you", Said.DONE),
        ("bye eva", Said.DONE),
        ("podhum eva", Said.DONE),
        ("avlo dhaan", Said.DONE),
        ("அவ்வளவு தான்", Said.DONE),
        ("போதும்", Said.DONE),
        ("Stop listening completely.", Said.OFF),
        ("eva stop listening", Said.OFF),
        ("turn off the microphone", Said.OFF),
        ("mic off pannu", Said.OFF),
        ("மைக் ஆஃப் பண்ணு", Said.OFF),
        ("Stop.", Said.STOP),
        ("eva stop", Said.STOP),
        ("cancel", Said.STOP),
        ("cancel that", Said.STOP),
        ("niruthu", Said.STOP),
        ("நிறுத்து", Said.STOP),
        ("yes", Said.YES),
        ("aama", Said.YES),
        ("no", Said.NO),
        ("vendam", Said.NO),
        ("open chrome", Said.REQUEST),
        ("remind me to stop the oven at 5 pm", Said.REQUEST),
        ("cancel the 5 pm reminder", Said.REQUEST),
        ("stop the music", Said.REQUEST),
        ("how long should a baby sleep", Said.REQUEST),
        ("what does that's all folks mean", Said.REQUEST),
        ("thank you letter for my teacher", Said.REQUEST),
        ("", Said.NAME),
        ("hey eva", Said.NAME),
        ("Eva.", Said.NAME),
        ("eva turn on", Said.NAME),
        ("ஈவா", Said.NAME),
    ],
)
def test_what_was_said(text: str, kind: Said) -> None:
    assert heard(text)[0] is kind


def test_the_name_is_taken_off_a_request() -> None:
    assert heard("Hey Eva, open Chrome.")[1] == "open Chrome."
    assert heard("eva chrome open pannu")[1] == "chrome open pannu"
    assert heard("ஈவா, டைம் என்ன")[1] == "டைம் என்ன"
    assert heard("evaluate this expression")[1] == "evaluate this expression"
