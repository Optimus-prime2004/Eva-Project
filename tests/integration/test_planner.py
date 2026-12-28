"""Notes, tasks and calendar entries: kept encrypted, saved only when the owner says so."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from eva.core.application import EvaCore, LockedError
from eva.core.clock import ManualClock
from eva.core.services.planner import Kind, PlannerError
from tests.helpers import T0, ZONE, Env, make_env


@pytest.fixture
def env(tmp_path: Path) -> Env:
    return make_env(tmp_path)


@pytest.fixture
def clock() -> ManualClock:
    return ManualClock(T0)


@pytest.fixture
def core(env: Env, clock: ManualClock) -> EvaCore:
    return EvaCore.create(env.store, clock, env.keyring.audit_mac, ZONE)


def test_asking_saves_nothing_until_the_owner_does(core: EvaCore) -> None:
    turn = core.submit_text("add buy milk to my to-do list")
    assert turn.plan is not None and turn.plan.text == "Buy milk"
    assert core.planner.all(Kind.TASK) == []
    item = core.planner.add(turn.plan.kind, turn.plan.text, turn.plan.at)
    assert [i.text for i in core.planner.all(Kind.TASK)] == ["Buy milk"]
    assert item.done_at is None


def test_edit_finish_reopen_and_delete(core: EvaCore) -> None:
    item = core.planner.add(Kind.TASK, "Buy milk")
    assert core.planner.edit(item.id, "Buy oat milk")
    assert core.planner.set_done(item.id, True)
    assert core.planner.all(Kind.TASK)[0].done_at == T0
    assert core.planner.set_done(item.id, False)
    assert core.planner.all(Kind.TASK)[0].done_at is None
    assert core.planner.delete(item.id)
    assert not core.planner.delete(item.id)
    assert core.planner.all(Kind.TASK) == []


def test_finishing_by_name_needs_exactly_one_match(core: EvaCore) -> None:
    core.planner.add(Kind.TASK, "Call the bank")
    core.planner.add(Kind.TASK, "Call the plumber")
    assert "2" in core.submit_text("mark call as done").reply_text
    assert all(i.done_at is None for i in core.planner.all(Kind.TASK))
    core.submit_text("mark call the bank as done")
    assert [i.text for i in core.planner.all(Kind.TASK) if i.done_at] == ["Call the bank"]
    assert "can't find" in core.submit_text("mark buy bread as done").reply_text


def test_secrets_and_unsafe_text_are_refused(core: EvaCore) -> None:
    with pytest.raises(PlannerError, match="password"):
        core.planner.add(Kind.NOTE, "my password is abcd1234")
    with pytest.raises(PlannerError, match="shown safely"):
        core.planner.add(Kind.NOTE, "pay \u202e001")
    with pytest.raises(PlannerError, match="empty"):
        core.planner.add(Kind.NOTE, "  \n ")
    with pytest.raises(PlannerError, match="longer"):
        core.planner.add(Kind.NOTE, "x" * 4001)
    assert core.submit_text("take a note: my password is abcd1234").plan is None
    note = core.planner.add(Kind.NOTE, "Shopping\n- rice\n- dal")
    assert note.text == "Shopping\n- rice\n- dal"


def test_locked_paused_and_private(core: EvaCore) -> None:
    core.planner.add(Kind.TASK, "Buy milk")
    core.set_private(True)
    assert "Buy milk" not in core.submit_text("show my tasks").reply_text
    core.set_private(False)
    core.pause()
    assert "Buy milk" not in core.submit_text("show my tasks").reply_text
    with pytest.raises(LockedError):
        core.planner.all(Kind.TASK)
    core.resume()
    core.lock()
    with pytest.raises(LockedError):
        core.planner.all(Kind.TASK)
    with pytest.raises(LockedError):
        core.planner.add(Kind.TASK, "x")


def test_nothing_readable_on_the_disk_and_clearing_removes_it(core: EvaCore, env: Env) -> None:
    core.planner.add(Kind.NOTE, "zebra-crossing-note")
    raw = b"".join(p.read_bytes() for p in env.data_dir.rglob("*") if p.is_file())
    assert b"zebra-crossing" not in raw
    actions = [entry.action_type for entry in core.activity()]
    assert "planner.saved" in actions
    assert core.clear_personal_data().complete
    assert core.planner.all(Kind.NOTE) == []


def test_briefing_names_todays_things(core: EvaCore, clock: ManualClock) -> None:
    core.planner.add(Kind.TASK, "Buy milk")
    core.planner.add(Kind.EVENT, "Dentist", T0 + timedelta(hours=2))
    core.planner.add(Kind.EVENT, "Next week", T0 + timedelta(days=7))
    said = core.submit_text("daily briefing").reply_text
    assert "Dentist" in said and "Buy milk" in said and "Next week" not in said
    core.set_private(True)
    hidden = core.submit_text("daily briefing").reply_text
    assert "Dentist" not in hidden and "Buy milk" not in hidden and "1" in hidden


def test_an_event_can_become_a_reminder_only_through_approval(core: EvaCore) -> None:
    event = core.planner.add(Kind.EVENT, "Dentist", T0 + timedelta(hours=2))
    turn = core.request_reminder(event.text, T0 + timedelta(hours=1))
    assert turn.request is not None and core.reminders() == []
