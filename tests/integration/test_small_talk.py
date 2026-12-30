"""The few things people say to an assistant all day, answered at once and without a model."""

from __future__ import annotations

from pathlib import Path

import pytest

from eva.core.application import EvaCore
from eva.core.clock import ManualClock
from eva.core.services.planner import Kind
from tests.helpers import T0, ZONE, make_env

# As infra/windows/system.py writes it.
REPORT = (
    "Processor: 7% busy.\nMemory: 3.1 GB free of 11.7 GB.\nGraphics: Card A, Card B.\n"
    "Battery: 64%, plugged in.\nDisk: 9 GB free of 200 GB."
)


@pytest.fixture
def core(tmp_path: Path) -> EvaCore:
    env = make_env(tmp_path)
    return EvaCore.create(
        env.store,
        ManualClock(T0),
        env.keyring.audit_mac,
        ZONE,
        system=lambda: REPORT,
    )


@pytest.mark.parametrize(
    "said",
    ["Eva, are you there?", "are you there", "Eva", "hey eva", "iruka Eva?", "Eva irukiya",
     "ஈவா இருக்கியா?", "ஈவா", "can you hear me?", "you there?"],
)  # fmt: skip
def test_eva_says_that_it_is_there(core: EvaCore, said: str) -> None:
    core.set_display_name("Asha")
    turn = core.submit_text(said)
    assert turn.reply_text == "Yes, Asha. I'm here."
    assert turn.request is None


def test_without_a_name_none_is_made_up(core: EvaCore) -> None:
    assert core.submit_text("are you there?").reply_text == "Yes, I'm here."


def test_private_mode_keeps_the_name_out(core: EvaCore) -> None:
    core.set_display_name("Asha")
    core.set_private(True)
    assert core.submit_text("are you there?").reply_text == "Yes, I'm here."


@pytest.mark.parametrize("said", ["thank you Eva", "thanks", "nandri Eva", "நன்றி", "super Eva"])
def test_thanks_gets_a_short_answer(core: EvaCore, said: str) -> None:
    assert core.submit_text(said).reply_text == "You're welcome."


@pytest.mark.parametrize("said", ["who are you?", "Eva, who are you", "nee yaaru", "நீ யாரு?"])
def test_eva_says_who_it_is(core: EvaCore, said: str) -> None:
    assert core.submit_text(said).reply_text.startswith("I'm Eva")


@pytest.mark.parametrize(
    "said",
    ["are you there a way to do this in python", "thank you letter to my teacher",
     "who are you going to vote for", "hello world in python", "Eva Peron"],
)  # fmt: skip
def test_longer_sentences_are_not_small_talk(core: EvaCore, said: str) -> None:
    reply = core.submit_text(said).reply_text
    assert reply not in ("Yes, I'm here.", "You're welcome.") and not reply.startswith("I'm Eva")


@pytest.mark.parametrize(
    "said",
    ["Enna work pending ah irukku?", "what work is pending", "what's pending", "pending work enna",
     "enna velai pending irukku", "what do I have to do", "do I have any pending tasks?",
     "என்ன வேலை பாக்கி இருக்கு?", "how many tasks do I have"],
)  # fmt: skip
def test_pending_work_is_counted_first(core: EvaCore, said: str) -> None:
    assert core.submit_text(said).reply_text == "You have no pending tasks."
    core.planner.add(Kind.TASK, "Buy milk", None)
    assert core.submit_text(said).reply_text == "You have one pending task:\n- Buy milk"
    core.planner.add(Kind.TASK, "Pay the bill", None)
    core.planner.add(Kind.TASK, "Water plants", None)
    reply = core.submit_text(said).reply_text
    assert reply.startswith("You have three pending tasks:\n- ") and "- Pay the bill" in reply


@pytest.mark.parametrize(
    ("said", "told"),
    [("cpu usage", "Processor: 7% busy."), ("how busy is the cpu", "Processor: 7% busy."),
     ("how much ram is free", "Memory: 3.1 GB free of 11.7 GB."),
     ("how much memory is free?", "Memory: 3.1 GB free of 11.7 GB."),
     ("gpu info", "Graphics: Card A, Card B."),
     ("which gpu do i have", "Graphics: Card A, Card B."),
     ("graphics card info", "Graphics: Card A, Card B."),
     ("battery evlo iruku", "Your battery is at 64%, plugged in.")],
)  # fmt: skip
def test_the_pc_is_described(core: EvaCore, said: str, told: str) -> None:
    assert core.submit_text(said).reply_text == told


@pytest.mark.parametrize("said", ["what is a gpu", "how does a cpu work", "explain ram"])
def test_a_question_about_the_thing_itself_is_talk(core: EvaCore, said: str) -> None:
    reply = core.submit_text(said).reply_text
    assert not any(line in reply for line in REPORT.splitlines())


@pytest.mark.parametrize(
    "said",
    ["restart the computer", "shut down the pc", "shutdown pannu", "log off", "laptop off pannu"],
)
def test_turning_the_pc_off_is_not_offered(core: EvaCore, said: str) -> None:
    turn = core.submit_text(said)
    assert turn.request is None and "can't turn this PC off" in turn.reply_text
