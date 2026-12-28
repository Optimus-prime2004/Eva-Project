"""What the owner says about notes, tasks, the calendar and the focus timer. Rules only."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from eva.core.assistant.interpreter import Propose, RuleInterpreter
from eva.core.assistant.planning import (
    Agenda,
    Finish,
    Focus,
    FocusEnd,
    NeedTime,
    Save,
    Show,
    planned,
)
from eva.core.services.focus import FocusTimer
from eva.core.services.planner import Kind

NOW = datetime(2026, 12, 21, 6, 0, tzinfo=UTC)  # Monday, 11:30 in India
ZONE = "Asia/Kolkata"


@pytest.mark.parametrize(
    ("text", "kind", "saved"),
    [
        ("add buy milk to my to-do list", Kind.TASK, "Buy milk"),
        ("Eva, please add call the bank to my tasks", Kind.TASK, "Call the bank"),
        ("new task: renew the passport", Kind.TASK, "Renew the passport"),
        ("todo water the plants", Kind.TASK, "Water the plants"),
        ("paal vaanganum nu task list la add pannu", Kind.TASK, "Paal vaanganum"),
        ("பால் வாங்கணும் பணி பட்டியலில் சேர்", Kind.TASK, "பால் வாங்கணும்"),
        ("take a note: the gate code changed on Friday", Kind.NOTE, "The gate code changed on Friday"),
        ("note down that the shop opens at ten", Kind.NOTE, "The shop opens at ten"),
        ("shop pathu manikku thirakkum nu note pannu", Kind.NOTE, "Shop pathu manikku thirakkum"),
        ("கடை பத்து மணிக்கு திறக்கும் என்று குறிப்பு எடு", Kind.NOTE, "கடை பத்து மணிக்கு திறக்கும்"),
    ],
)  # fmt: skip
def test_things_to_save(text: str, kind: Kind, saved: str) -> None:
    assert planned(text, NOW, ZONE) == Save(kind, saved)


def test_a_calendar_entry_needs_a_time() -> None:
    found = planned("schedule a meeting with Ravi tomorrow at 3 pm", NOW, ZONE)
    assert found == Save(Kind.EVENT, "Meeting with Ravi", datetime(2026, 12, 22, 9, 30, tzinfo=UTC))
    friday = planned("add dentist on friday at 10 am to my calendar", NOW, ZONE)
    assert friday == Save(Kind.EVENT, "Dentist", datetime(2026, 12, 25, 4, 30, tzinfo=UTC))
    assert planned("schedule a meeting with Ravi", NOW, ZONE) == NeedTime("Meeting with Ravi")
    assert planned("schedule a meeting with Ravi tomorrow", NOW, ZONE) == NeedTime(
        "Meeting with Ravi"
    )


@pytest.mark.parametrize(
    ("text", "wanted"),
    [
        ("show my tasks", Show(Kind.TASK)),
        ("what's on my to-do list?", Show(Kind.TASK)),
        ("task enna iruku", Show(Kind.TASK)),
        ("list my notes", Show(Kind.NOTE)),
        ("find my notes about the gate", Show(Kind.NOTE, "the gate")),
        ("show my calendar", Show(Kind.EVENT)),
        ("mark buy milk as done", Finish("buy milk")),
        ("I finished the task water the plants", Finish("water the plants")),
        ("start a 25 minute focus timer", Focus(25)),
        ("focus for 1 hour", Focus(60)),
        ("start a focus timer", Focus(25)),
        ("stop the focus timer", FocusEnd()),
        ("what's my day like?", Agenda()),
        ("daily briefing", Agenda()),
        ("innaiku enna velai iruku", Agenda()),
        ("இன்னைக்கு என்ன வேலை இருக்கு?", Agenda()),
    ],
)
def test_things_to_do(text: str, wanted: object) -> None:
    assert planned(text, NOW, ZONE) == wanted


@pytest.mark.parametrize(
    "text",
    [
        "how do I write a good note?",
        "what is a to-do list?",
        "why do people take notes",
        "explain the calendar in Python",
        "remind me to call mum at 5 pm",
        "don't add milk to my tasks",
        "do not start the focus timer",
        "hello",
        "focus is important",
    ],
)
def test_what_is_not_a_request(text: str) -> None:
    assert planned(text, NOW, ZONE) is None


@pytest.mark.parametrize(
    ("text", "day"),
    [
        ("remind me to pay rent on friday at 9 am", date(2026, 12, 25)),
        ("remind me to pay rent on monday at 3 pm", date(2026, 12, 21)),
        ("remind me on sunday at 9 am to pay rent", date(2026, 12, 27)),
        ("remind me to pay rent next monday at 9 am", date(2026, 12, 28)),
    ],
)
def test_reminders_understand_weekdays(text: str, day: date) -> None:
    found = RuleInterpreter().interpret(text, NOW, ZONE, None)
    assert isinstance(found, Propose)
    due = datetime.fromisoformat(str(found.proposal.params["due_at_utc"]))
    assert due.astimezone(ZoneInfo(ZONE)).date() == day
    assert found.proposal.params["text"] == "Pay rent"


def test_the_focus_timer_counts_down_and_ends_once() -> None:
    timer = FocusTimer()
    assert timer.left(NOW) is None and not timer.ended(NOW)
    timer.start(25, NOW)
    assert timer.left(NOW + timedelta(minutes=5)) == timedelta(minutes=20)
    assert not timer.ended(NOW + timedelta(minutes=24, seconds=59))
    assert timer.ended(NOW + timedelta(minutes=25))
    assert not timer.ended(NOW + timedelta(minutes=26)), "it ends once"
    assert timer.left(NOW + timedelta(minutes=26)) is None
    timer.start(5, NOW)
    timer.stop()
    assert not timer.ended(NOW + timedelta(hours=1))
    with pytest.raises(ValueError, match="1 to 180"):
        timer.start(0, NOW)
