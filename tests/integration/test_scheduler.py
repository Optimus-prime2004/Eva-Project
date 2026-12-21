"""Reminder scheduler: exactly-once delivery, lateness labels, missed reminders, restarts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from eva.core.clock import ManualClock
from eva.core.domain.models import Lateness, Occurrence, Reminder, ReminderState
from eva.core.domain.states import RequestState
from eva.core.ids import new_id
from eva.core.services.activity import ActivityRecorder
from eva.core.services.scheduler import ReminderScheduler
from tests.helpers import MARKER, T0, ZONE, Env, make_env, make_request, reopen

DEVICE = "D" * 26


@dataclass
class Sch:
    env: Env
    clock: ManualClock
    scheduler: ReminderScheduler


def scheduler_for(env: Env, clock: ManualClock) -> Sch:
    recorder = ActivityRecorder(env.keyring.audit_mac, DEVICE)
    return Sch(env, clock, ReminderScheduler(env.store, clock, recorder))


@pytest.fixture
def sch(tmp_path: Path) -> Sch:
    return scheduler_for(make_env(tmp_path), ManualClock(T0))


def add_reminder(env: Env, title: str, due: datetime) -> str:
    request = make_request(DEVICE, text=title, state=RequestState.COMPLETED)
    reminder_id = new_id()
    with env.store.transaction() as tx:
        if not tx.device_exists(DEVICE):
            tx.insert_device(DEVICE, "desktop", "This PC", T0)
        tx.insert_request(request)
        tx.insert_reminder(
            Reminder(reminder_id, request.id, title, due, ZONE, ReminderState.SCHEDULED, T0)
        )
    return reminder_id


def reminder_state(env: Env, reminder_id: str) -> ReminderState:
    with env.store.transaction() as tx:
        reminder = tx.get_reminder(reminder_id)
    assert reminder is not None
    return reminder.state


def occurrence_count(env: Env) -> int:
    row = env.store.connection.execute("SELECT COUNT(*) FROM reminder_occurrences").fetchone()
    return int(row[0])


def test_fires_once_at_due_time(sch: Sch) -> None:
    due = T0 + timedelta(minutes=10)
    rid = add_reminder(sch.env, "Call the bank", due)
    assert sch.scheduler.tick() == []
    sch.clock.advance(599)
    assert sch.scheduler.tick() == []
    sch.clock.advance(1)
    (delivered,) = sch.scheduler.tick()
    assert (delivered.reminder_id, delivered.title, delivered.due_at_utc, delivered.zone) == (
        rid, "Call the bank", due, ZONE)  # fmt: skip
    assert delivered.lateness is Lateness.ON_TIME
    assert sch.scheduler.tick() == []
    sch.clock.advance(3600)
    assert sch.scheduler.tick() == []
    assert reminder_state(sch.env, rid) is ReminderState.DELIVERED
    assert occurrence_count(sch.env) == 1


def test_fresh_store_on_same_file_never_redelivers(tmp_path: Path) -> None:
    env, clock = make_env(tmp_path), ManualClock(T0)
    add_reminder(env, "Water plants", T0 + timedelta(minutes=1))
    clock.advance(60)
    assert len(scheduler_for(env, clock).scheduler.tick()) == 1
    env2 = reopen(env)
    again = scheduler_for(env2, clock)
    assert again.scheduler.startup().missed == []
    assert again.scheduler.tick() == []
    assert occurrence_count(env2) == 1


def test_existing_occurrence_is_never_duplicated(sch: Sch) -> None:
    due = T0 + timedelta(minutes=1)
    rid = add_reminder(sch.env, "Feed cat", due)
    with sch.env.store.transaction() as tx:  # occurrence written, state change lost
        tx.insert_occurrence(Occurrence(new_id(), rid, due, due, Lateness.ON_TIME))
    sch.clock.advance(60)
    assert sch.scheduler.tick() == []
    assert reminder_state(sch.env, rid) is ReminderState.DELIVERED
    assert occurrence_count(sch.env) == 1


@pytest.mark.parametrize(("late_by", "label"), [(60, Lateness.ON_TIME), (61, Lateness.LATE)])
def test_late_delivery_labelled(sch: Sch, late_by: int, label: Lateness) -> None:
    add_reminder(sch.env, "Pay rent", T0 + timedelta(minutes=1))
    sch.clock.advance(60 + late_by)  # e.g. the PC slept through the due time
    (delivered,) = sch.scheduler.tick()
    assert delivered.lateness is label


def test_due_while_closed_is_missed_once(tmp_path: Path) -> None:
    env, clock = make_env(tmp_path), ManualClock(T0)
    rid = add_reminder(env, "Call the bank", T0 + timedelta(minutes=1))
    clock.advance(3600)  # Eva was not running at the due time
    first = scheduler_for(env, clock)
    report = first.scheduler.startup()
    (missed,) = report.missed
    assert missed.reminder_id == rid and missed.lateness is Lateness.MISSED
    assert report.undismissed == []
    assert reminder_state(env, rid) is ReminderState.MISSED
    assert first.scheduler.tick() == []

    second = scheduler_for(reopen(env), clock)
    report2 = second.scheduler.startup()
    assert report2.missed == []
    assert [d.reminder_id for d in report2.undismissed] == [rid]
    assert occurrence_count(second.env) == 1


def test_undismissed_card_returned_after_restart(tmp_path: Path) -> None:
    env, clock = make_env(tmp_path), ManualClock(T0)
    add_reminder(env, "Lock door", T0 + timedelta(minutes=1))
    clock.advance(60)
    (delivered,) = scheduler_for(env, clock).scheduler.tick()

    restarted = scheduler_for(reopen(env), clock)
    (card,) = restarted.scheduler.startup().undismissed
    assert card.occurrence_id == delivered.occurrence_id and card.lateness is Lateness.ON_TIME
    assert restarted.scheduler.dismiss(card.occurrence_id)
    assert not restarted.scheduler.dismiss(card.occurrence_id)
    assert scheduler_for(reopen(restarted.env), clock).scheduler.startup().undismissed == []


def test_canceled_reminder_never_fires(sch: Sch) -> None:
    rid = add_reminder(sch.env, "Old plan", T0 + timedelta(minutes=1))
    with sch.env.store.transaction() as tx:
        assert tx.set_reminder_state(rid, ReminderState.SCHEDULED, ReminderState.CANCELED, T0)
    sch.clock.advance(3600)
    assert sch.scheduler.startup().missed == []
    assert sch.scheduler.tick() == []
    assert occurrence_count(sch.env) == 0


def test_delivery_is_recorded_without_text(sch: Sch) -> None:
    add_reminder(sch.env, f"Secret {MARKER}", T0 + timedelta(minutes=1))
    sch.clock.advance(60)
    sch.scheduler.tick()
    with sch.env.store.transaction() as tx:
        rows = tx.activity_rows()
    assert MARKER not in repr(rows)
    assert (rows[-1].event.category, rows[-1].event.outcome) == ("reminder", "delivered")


def test_reminders_due_together_all_fire(sch: Sch) -> None:
    for title in ("One", "Two", "Three"):
        add_reminder(sch.env, title, T0 + timedelta(minutes=1))
    sch.clock.advance(60)
    assert sorted(d.title for d in sch.scheduler.tick()) == ["One", "Three", "Two"]
