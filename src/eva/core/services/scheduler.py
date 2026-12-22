"""Reminder scheduler: each reminder is delivered exactly once.

Delivery writes an occurrence row (unique per reminder and due time) and moves the reminder out
of SCHEDULED in the same transaction, so repeated ticks, a restart or a second process cannot
show it twice. Reminders that fell due while Eva was not running are reported as missed.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from eva.core.clock import Clock
from eva.core.domain.models import Lateness, Occurrence, Reminder, ReminderState
from eva.core.ids import new_id
from eva.core.ports import Store, Tx
from eva.core.services.activity import ActivityRecorder

# Delivered more than this after the due time (sleep, a busy PC, a clock jump) is labelled late.
LATE_AFTER = timedelta(seconds=60)

_OUTCOME = {Lateness.ON_TIME: "delivered", Lateness.LATE: "late", Lateness.MISSED: "missed"}


@dataclass(frozen=True)
class Delivered:
    occurrence_id: str
    reminder_id: str
    title: str
    due_at_utc: datetime
    zone: str
    lateness: Lateness
    hidden: bool = False  # title withheld while Eva is locked or paused


@dataclass(frozen=True)
class StartupReport:
    missed: list[Delivered]
    undismissed: list[Delivered]


class ReminderScheduler:
    def __init__(self, store: Store, clock: Clock, recorder: ActivityRecorder) -> None:
        self._store = store
        self._clock = clock
        self._recorder = recorder

    def startup(self) -> StartupReport:
        """Run once before the first tick: earlier cards, then reminders due while closed."""
        now = self._clock.now()
        with self._store.transaction() as tx:
            undismissed = [_card(o, r) for o, r in tx.undismissed_occurrences()]
            missed = [
                card
                for reminder in tx.due_reminders(now)
                if (card := self._deliver(tx, reminder, now, Lateness.MISSED)) is not None
            ]
        return StartupReport(missed, undismissed)

    def tick(self) -> list[Delivered]:
        now = self._clock.now()
        with self._store.transaction() as tx:
            delivered: list[Delivered] = []
            for reminder in tx.due_reminders(now):
                late = now - reminder.due_at_utc > LATE_AFTER
                card = self._deliver(tx, reminder, now, Lateness.LATE if late else Lateness.ON_TIME)
                if card is not None:
                    delivered.append(card)
        return delivered

    def undismissed(self) -> list[Delivered]:
        """Cards delivered earlier and not yet dismissed, oldest first."""
        with self._store.transaction() as tx:
            return [_card(o, r) for o, r in tx.undismissed_occurrences()]

    def dismiss(self, occurrence_id: str) -> bool:
        with self._store.transaction() as tx:
            return tx.dismiss_occurrence(occurrence_id, self._clock.now())

    def _deliver(
        self, tx: Tx, reminder: Reminder, now: datetime, lateness: Lateness
    ) -> Delivered | None:
        target = ReminderState.MISSED if lateness is Lateness.MISSED else ReminderState.DELIVERED
        occurrence = Occurrence(new_id(), reminder.id, reminder.due_at_utc, now, lateness)
        inserted = tx.insert_occurrence(occurrence)
        moved = tx.set_reminder_state(reminder.id, ReminderState.SCHEDULED, target, now)
        if not (inserted and moved):
            # Already delivered by an earlier run whose state change was lost: never repeat.
            return None
        self._recorder.record(tx, now, "reminder", outcome=_OUTCOME[lateness])
        return _card(occurrence, reminder)


def _card(occurrence: Occurrence, reminder: Reminder) -> Delivered:
    return Delivered(
        occurrence.id,
        reminder.id,
        reminder.title,
        reminder.due_at_utc,
        reminder.zone,
        occurrence.lateness,
    )
