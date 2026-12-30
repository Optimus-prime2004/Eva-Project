"""The daily briefing: three languages, only the owner's parts, the weather only online."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from eva.core.application import EvaCore, Kind, Live
from eva.core.clock import ManualClock
from tests.helpers import T0, ZONE, make_env


@pytest.fixture
def core(tmp_path: Path) -> EvaCore:
    env = make_env(tmp_path)
    core = EvaCore.create(
        env.store, ManualClock(T0), env.keyring.audit_mac, ZONE,
        system=lambda: "Processor: 5% busy.\nBattery: 64%, plugged in.",
    )  # fmt: skip
    core.planner.add(Kind.TASK, "Buy milk")
    core.planner.add(Kind.EVENT, "Dentist", T0 + timedelta(hours=2))
    core.planner.add(Kind.EVENT, "Train to Salem", T0 + timedelta(days=1))
    return core


def say(core: EvaCore, text: str) -> str:
    return core.submit_text(text).reply_text


def test_the_day_with_focus_time_and_battery(core: EvaCore) -> None:
    core.focus.start(25, T0)
    assert say(core, "daily briefing").splitlines() == [
        "1 calendar entry still today:", "- 1:30 PM Dentist", "1 open task:", "- Buy milk",
        "Focus time: 25 min left.", "Battery: 64%, plugged in.",
    ]  # fmt: skip


def test_it_answers_in_the_language_it_was_asked_in(core: EvaCore) -> None:
    assert "Innaiku innum 1 calendar entry irukku:" in say(core, "innaiku enna velai iruku")
    assert "முடிக்காத 1 வேலை:" in say(core, "இன்னைக்கு என்ன வேலை இருக்கு?")


def test_tomorrow_alone_and_as_a_follow_up(core: EvaCore) -> None:
    assert "Train" not in say(core, "what about tomorrow")  # nothing was asked before it
    wanted = "1 calendar entry tomorrow:\n- 11:30 AM Train to Salem"
    assert say(core, "what's on tomorrow?") == wanted
    say(core, "what's my day")
    assert say(core, "what about tomorrow?") == wanted


def test_only_the_parts_the_owner_wants(core: EvaCore) -> None:
    core.settings.set("brief.parts", ["tasks"])
    assert say(core, "brief me") == "1 open task:\n- Buy milk"
    with pytest.raises(ValueError, match="brief"):
        core.settings.set("brief.parts", ["passwords"])


def test_the_weather_only_when_it_and_online_are_on(core: EvaCore) -> None:
    core.settings.set("brief.parts", ["tasks", "weather"])
    core.settings.set_place("Chennai")
    assert core.submit_text("brief me").look is None  # online is off
    core.settings.set("live.on", True)
    look = core.submit_text("brief me").look
    assert look is not None and (look.kind, look.words, look.briefing) == (
        "weather",
        "Chennai",
        True,
    )
    found = Live("Chennai: 29°C.", "Open-Meteo", "https://open-meteo.com/", T0, "")
    turn = core.looked_up(look, found)
    assert turn is not None and turn.label is not None and turn.label.startswith("Live, ")
    assert turn.reply_text == "Chennai: 29°C.\n1 open task:\n- Buy milk"
    assert core.submit_text("brief me").reply_text.startswith("Chennai: 29°C.")  # still fresh


def test_without_an_answer_the_briefing_comes_all_the_same(core: EvaCore) -> None:
    core.settings.set("brief.parts", ["tasks", "weather"])
    core.settings.set_place("Chennai")
    core.settings.set("live.on", True)
    look = core.submit_text("brief me").look
    assert look is not None
    turn = core.looked_up(look, None, "No answer.")
    assert turn is not None and turn.reply_text == "1 open task:\n- Buy milk"


def test_private_mode_hides_what_and_asks_nobody(core: EvaCore) -> None:
    core.settings.set("brief.parts", ["calendar", "tasks", "weather"])
    core.settings.set("live.on", True)
    core.settings.set_place("Chennai")
    core.set_private(True)
    turn = core.submit_text("brief me")
    assert (
        turn.look is None and "Dentist" not in turn.reply_text and "1 open task" in turn.reply_text
    )
