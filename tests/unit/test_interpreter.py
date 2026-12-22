"""Rule interpreter: typed text to answers, clarifications, proposals or controls. No AI."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from eva.core.assistant.interpreter import (
    Answer,
    Ask,
    Control,
    ControlKind,
    Draft,
    Propose,
    RuleInterpreter,
    Unrecognized,
)
from eva.core.assistant.samples import DEMO_LABEL
from tests.helpers import T0, ZONE  # T0 = 2026-12-21 11:30 in Asia/Kolkata

INTERP = RuleInterpreter()


def run(text: str, pending: Draft | None = None, *, now: datetime = T0, zone: str = ZONE) -> object:
    return INTERP.interpret(text, now, zone, pending)


def due_of(result: object) -> str:
    assert isinstance(result, Propose), result
    assert result.proposal.action_type == "reminder.create"
    return str(result.proposal.params["due_at_utc"])


def ask(text: str, pending: Draft | None = None, **kw: object) -> Ask:
    result = run(text, pending, **kw)  # type: ignore[arg-type]
    assert isinstance(result, Ask), result
    return result


# -- help and fallbacks ----------------------------------------------------------------------


@pytest.mark.parametrize("text", ["help", "Help", "  HELP  ", "what can you do?"])
def test_help_lists_commands(text: str) -> None:
    result = run(text)
    assert isinstance(result, Answer)
    for command in ("remind me to", "translate", "pause everything", "stop"):
        assert command in result.text


def test_unrecognized_points_to_help() -> None:
    result = run("book me a flight to Chennai")
    assert isinstance(result, Unrecognized) and "help" in result.reply


@pytest.mark.parametrize("text", ["", "   ", "\n"])
def test_empty_input(text: str) -> None:
    assert isinstance(run(text), Answer)


def test_very_long_input_is_refused_without_proposal() -> None:
    result = run("remind me to " + "x" * 2000 + " at 5 pm")
    assert isinstance(result, Answer) and "too long" in result.text


# -- reminders: clock times -------------------------------------------------------------------


def test_ambiguous_hour_asks_am_or_pm_then_proposes() -> None:
    question = ask("remind me to call the bank at 5")
    assert question.question == "5 AM or 5 PM?"
    result = run("5 pm", question.draft)
    assert due_of(result) == "2026-12-21T11:30:00.000000Z"  # 17:00 IST
    assert isinstance(result, Propose) and result.proposal.params["text"] == "Call the bank"


@pytest.mark.parametrize("reply", ["pm", "PM", "p.m.", "5pm", "5 PM", "17:00", "at 5 pm"])
def test_am_pm_reply_forms(reply: str) -> None:
    draft = ask("remind me to call the bank at 5").draft
    assert due_of(run(reply, draft)) == "2026-12-21T11:30:00.000000Z"


def test_minutes_in_ambiguous_question() -> None:
    assert ask("remind me to stretch at 9:30").question == "9:30 AM or 9:30 PM?"


def test_24_hour_time_proposes() -> None:
    assert due_of(run("remind me to call the bank at 17:30")) == "2026-12-21T12:00:00.000000Z"


def test_zero_padded_hour_is_24_hour() -> None:
    assert due_of(run("remind me to water plants tomorrow at 05:30")) == (
        "2026-12-22T00:00:00.000000Z"
    )


def test_twelve_asks_noon_or_midnight() -> None:
    question = ask("remind me to eat at 12")
    assert "noon" in question.question and "midnight" in question.question
    assert due_of(run("pm", question.draft)) == "2026-12-21T06:30:00.000000Z"  # 12:00 IST


def test_past_time_today_offers_tomorrow() -> None:
    question = ask("remind me to sleep at 0:30")
    assert "passed" in question.question and "tomorrow" in question.question
    assert due_of(run("yes", question.draft)) == "2026-12-21T19:00:00.000000Z"  # 22 Dec 00:30


def test_declining_tomorrow_asks_for_a_time() -> None:
    question = ask("remind me to sleep at 0:30")
    follow_up = ask("no", question.draft)
    assert due_of(run("6 pm", follow_up.draft)) == "2026-12-21T12:30:00.000000Z"


def test_explicit_today_in_the_past_asks_again() -> None:
    question = ask("remind me to sleep today at 9 am")
    assert "passed" in question.question


@pytest.mark.parametrize(
    ("text", "due"),
    [
        ("remind me to call the bank at 5 pm", "2026-12-21T11:30:00.000000Z"),
        ("remind me to call the bank at 5:15 p.m.", "2026-12-21T11:45:00.000000Z"),
        ("remind me to call the bank tomorrow at 9 am", "2026-12-22T03:30:00.000000Z"),
        ("remind me to call the bank at 9 am tomorrow", "2026-12-22T03:30:00.000000Z"),
        ("remind me to call the bank on 2027-01-05 at 9 am", "2027-01-05T03:30:00.000000Z"),
        ("remind me at 5 pm to call the bank", "2026-12-21T11:30:00.000000Z"),
        ("Remind me to call the bank at 5 PM.", "2026-12-21T11:30:00.000000Z"),
    ],
)
def test_clock_forms(text: str, due: str) -> None:
    result = run(text)
    assert due_of(result) == due
    assert isinstance(result, Propose) and result.proposal.params["text"] == "Call the bank"


def test_text_containing_at_keeps_the_words() -> None:
    result = run("remind me to look at the oven at 6 pm")
    assert isinstance(result, Propose) and result.proposal.params["text"] == "Look at the oven"


def test_tamil_reminder_text_preserved() -> None:
    result = run("remind me to அம்மாவை அழை at 6 pm")
    assert isinstance(result, Propose) and result.proposal.params["text"] == "அம்மாவை அழை"


@pytest.mark.parametrize(
    "text",
    [
        "remind me to x at 25:00",
        "remind me to x at 13 pm",
        "remind me to x at 5:75 pm",
        "remind me to x on 2027-02-30 at 9 am",
    ],
)
def test_invalid_times_ask(text: str) -> None:
    ask(text)


@pytest.mark.parametrize("word", ["noon", "midnight", "tonight"])
def test_word_times_ask_for_numbers(word: str) -> None:
    text = f"remind me to call the bank {'at ' if word != 'tonight' else ''}{word}"
    question = ask(text)
    assert "numbers" in question.question


def test_day_without_time_asks_what_time() -> None:
    question = ask("remind me to call the bank tomorrow")
    assert question.question == "What time tomorrow?"
    assert due_of(run("10 am", question.draft)) == "2026-12-22T04:30:00.000000Z"


def test_no_time_asks_what_time() -> None:
    question = ask("remind me to call the bank")
    assert due_of(run("in 10 minutes", question.draft)) == "2026-12-21T06:10:00.000000Z"


def test_remind_me_with_nothing_else() -> None:
    assert isinstance(run("remind me"), Answer)


# -- reminders: relative times ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "due"),
    [
        ("remind me to stretch in 10 minutes", "2026-12-21T06:10:00.000000Z"),
        ("remind me to stretch in 1 minute", "2026-12-21T06:01:00.000000Z"),
        ("remind me to stretch in 2 hours", "2026-12-21T08:00:00.000000Z"),
        ("remind me to stretch in an hour", "2026-12-21T07:00:00.000000Z"),
    ],
)
def test_relative_times(text: str, due: str) -> None:
    assert due_of(run(text)) == due


def test_in_zero_minutes_asks() -> None:
    ask("remind me to stretch in 0 minutes")


# -- daylight saving ----------------------------------------------------------------------------

NY = "America/New_York"
NY_NOW = datetime(2027, 3, 13, 17, 0, tzinfo=UTC)  # 12:00 EST, the day before clocks spring ahead


def test_dst_gap_asks() -> None:
    question = ask("remind me to check the oven on 2027-03-14 at 2:30 am", now=NY_NOW, zone=NY)
    assert "clocks change" in question.question


def test_dst_repeated_hour_uses_first_occurrence() -> None:
    now = datetime(2027, 11, 6, 16, 0, tzinfo=UTC)
    result = run("remind me to check the oven on 2027-11-07 at 1:30 am", now=now, zone=NY)
    assert due_of(result) == "2027-11-07T05:30:00.000000Z"  # 01:30 EDT, before the fall back


# -- translation samples -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('translate "good morning" to tamil', "காலை வணக்கம்"),
        ("translate good morning to Tamil", "காலை வணக்கம்"),
        ("Translate “thank you” into tamil", "நன்றி"),
        ('translate "காலை வணக்கம்" to english', "Good morning"),
    ],
)
def test_sample_translations_are_labelled(text: str, expected: str) -> None:
    result = run(text)
    assert isinstance(result, Answer)
    assert result.text == expected and result.label == DEMO_LABEL


def test_unknown_phrase_lists_samples() -> None:
    result = run('translate "where is the station" to tamil')
    assert isinstance(result, Answer) and result.label == DEMO_LABEL
    assert "good morning" in result.text and "thank you" in result.text


# -- approvals and controls ----------------------------------------------------------------------


@pytest.mark.parametrize("text", ["approved", "yes", "I approve", "approve", "OK", "go ahead"])
def test_typed_approval_is_not_an_approval(text: str) -> None:
    result = run(text)
    assert isinstance(result, Unrecognized)
    assert "Approve button" in result.reply


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("stop", ControlKind.STOP),
        ("Stop!", ControlKind.STOP),
        ("cancel", ControlKind.STOP),
        ("pause everything", ControlKind.PAUSE),
        ("Pause", ControlKind.PAUSE),
    ],
)
def test_controls(text: str, kind: ControlKind) -> None:
    assert run(text) == Control(kind)


def test_stop_works_during_a_clarification() -> None:
    draft = ask("remind me to call the bank at 5").draft
    assert run("stop", draft) == Control(ControlKind.STOP)


def test_resume_is_not_a_typed_command() -> None:
    result = run("resume")
    assert isinstance(result, Answer) and "Resume button" in result.text


# -- properties ------------------------------------------------------------------------------------


@settings(max_examples=400, deadline=None)
@given(st.text(max_size=300))
def test_arbitrary_text_never_raises_or_proposes_without_remind(text: str) -> None:
    result = run(text)
    if isinstance(result, Propose):
        assert text.strip().casefold().startswith("remind")


@pytest.mark.parametrize(
    ("text", "due"),
    [
        ("remind me tomorrow to call mom at 5 pm", "2026-12-22T11:30:00.000000Z"),
        ("remind me on 2026-12-25 to call mom at 5 pm", "2026-12-25T11:30:00.000000Z"),
        ("remind me today to call mom at 5 pm", "2026-12-21T11:30:00.000000Z"),
    ],
)
def test_a_day_said_first_is_the_day_used(text: str, due: str) -> None:
    result = run(text)
    assert due_of(result) == due
    assert isinstance(result, Propose) and result.proposal.params["text"] == "Call mom"


def test_a_day_said_first_survives_an_unclear_time() -> None:
    asked = ask("remind me tomorrow to call mom at 5")
    assert due_of(run("pm", asked.draft)) == "2026-12-22T11:30:00.000000Z"


def test_two_different_days_ask_instead_of_guessing() -> None:
    ask("remind me tomorrow to send the report due on 2026-12-25 at 5 pm")
    ask("remind me tomorrow to send the report in 5 minutes")
