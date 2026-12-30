"""Short sentences that lean on the one before, as people say them in a conversation."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

import pytest

from eva.core.application import App, EvaCore
from eva.core.assistant.followups import more_or_less, only_asked
from eva.core.clock import ManualClock
from eva.core.voice.session import Said, heard
from tests.helpers import T0, ZONE, make_env
from tests.integration.test_pc_and_web import FakePc
from tests.integration.test_programs_files import FakeLauncher

REPORT = (
    "Processor: 12% busy.\nMemory: 3.1 GB free of 12.0 GB.\nBattery: 64%, plugged in.\nDisk: 9 GB."
)

type Ask = Callable[[str], str]


@pytest.fixture
def core(tmp_path: Path) -> EvaCore:
    env = make_env(tmp_path)
    return EvaCore.create(
        env.store, ManualClock(T0), env.keyring.audit_mac, ZONE,
        system=lambda: REPORT, launcher=FakeLauncher(), controls=FakePc(),
    )  # fmt: skip


@pytest.fixture
def ask(core: EvaCore) -> Ask:
    return lambda text: core.submit_text(text).reply_text


@pytest.mark.parametrize(
    "text",
    [
        "What's my battery percentage?", "is it charging?", "how much charge is left",
        "Ennoda laptop battery evlo irukku?", "is my laptop plugged in", "பேட்டரி எவ்வளவு இருக்கு",
    ],
)  # fmt: skip
def test_only_the_battery_is_told(ask: Ask, text: str) -> None:
    assert ask(text) == "Your battery is at 64%, plugged in."


def test_only_what_was_asked_is_told() -> None:
    assert only_asked("how much memory is free", REPORT) == "Memory: 3.1 GB free of 12.0 GB."
    assert only_asked("system status", REPORT) == REPORT
    assert only_asked("battery?", "Disk: 9 GB.") == "I can't read the battery on this PC."


@pytest.mark.parametrize(
    ("first", "then", "wanted"),
    [
        ("increase the volume", "a little more", "volume"),
        ("set the brightness to 40%", "more", "brightness"),
        ("set the brightness to 40%", "konjam kammi pannu", "brightness"),
        ("set the brightness to 40%", "make it louder", "volume"),
        ("what time is it", "turn it up a bit", "volume"),
    ],
)
def test_more_is_about_what_was_changed_last(
    core: EvaCore, first: str, then: str, wanted: str
) -> None:
    core.submit_text(first)
    turn = core.submit_text(then)
    assert turn.request is not None and wanted in turn.request.preview.title


@pytest.mark.parametrize("text", ["more", "a little", "tell me more", "less is more", "lower case"])
def test_without_anything_before_it_more_changes_nothing(core: EvaCore, text: str) -> None:
    assert core.submit_text(text).request is None
    assert more_or_less(text, "") is None


def test_a_new_conversation_forgets_what_was_changed(core: EvaCore) -> None:
    core.submit_text("increase the volume")
    core.new_conversation()
    assert core.submit_text("more").request is None


@pytest.mark.parametrize(
    "text",
    ["What did you say?", "repeat that", "I didn't catch that", "enna sonna", "thirumba sollu"],
)
def test_eva_says_it_once_more(ask: Ask, text: str) -> None:
    answer = ask("what's my battery percentage")
    assert ask(text) == answer == ask(text)


def test_nothing_is_repeated_after_a_new_conversation_or_while_paused(core: EvaCore) -> None:
    answer = core.submit_text("what's my battery percentage").reply_text
    core.pause()
    assert core.submit_text("repeat that").reply_text != answer
    core.resume(None)
    core.new_conversation()
    assert core.submit_text("repeat that").reply_text != answer


@pytest.mark.parametrize(
    "text", ["Vendam, adha cancel pannu", "no, cancel it", "adha cancel pannu", "vendam stop pannu"]
)
def test_a_second_thought_cancels_what_waits(core: EvaCore, text: str) -> None:
    core.submit_text("open calculator")
    assert len(core.pending()) == 1
    core.submit_text(text)
    assert core.pending() == []
    assert heard(text)[0] is Said.STOP


@pytest.mark.parametrize(
    "text", ["cancel my dentist reminder", "stop the music", "cancel pannu nu type pannu"]
)
def test_a_request_that_starts_like_one_is_no_stop(text: str) -> None:
    assert heard(text)[0] is Said.REQUEST


@pytest.mark.parametrize(
    "text", ["VS Code la en kadaisi project open pannu", "open my last project in VS Code"]
)
def test_a_project_is_not_claimed_to_be_opened(core: EvaCore, text: str) -> None:
    code = App("code", "VS Code", r"C:\made-up\Code.exe", ("vs code",))
    core.apps._launcher.found = [code]
    core.apps.look()
    turn = core.submit_text(text)
    assert turn.request is not None and turn.request.preview.title == "Open VS Code?"
    assert "not choose a project" in turn.reply_text


@pytest.mark.parametrize("between", ["what time is it?", None])
def test_more_means_a_level_only_right_after_it(tmp_path: Path, between: str | None) -> None:
    clock = ManualClock(T0)
    env = make_env(tmp_path)
    core = EvaCore.create(env.store, clock, env.keyring.audit_mac, ZONE, controls=FakePc())
    assert core.submit_text("volume up").request is not None
    assert core.submit_text("more").request is not None
    if between is None:
        clock.advance(45 * 60)
    else:
        core.submit_text(between)
    assert core.submit_text("more").request is None


def test_thousands_of_empty_lines_take_no_time(core: EvaCore) -> None:
    start = time.perf_counter()
    core.submit_text("remind me" + "\n" * 20_000 + "to buy milk at 5 pm")
    core.submit_text("remind me" + " \t" * 20_000 + "to buy milk at 5 pm")
    assert time.perf_counter() - start < 1.5
