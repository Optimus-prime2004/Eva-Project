"""Local data retention (Q7) with a guard against wrong system clocks (L11).

Each category has an owner-adjustable period. Active reminders, cards still on screen and
requests a reminder still needs are never removed. Activity history is trimmed by its oldest
prefix with a MAC-tagged anchor, so it keeps verifying.

The clock guard: a forward step the monotonic clock witnessed while Eva ran is real. At
startup, a wall clock HOLD_AHEAD (7 days) or more past the last run that cleaned up, or a jump
against the monotonic clock while running, holds automatic clean-up until the owner confirms
the clock is right. Holding only keeps data longer; it never deletes anything.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from eva.core.clock import Clock
from eva.core.domain.models import ReminderLifecycle, ReminderState, RequestLifecycle
from eva.core.domain.states import RequestState
from eva.core.ports import Store
from eva.core.services.activity import ActivityRecorder, ActivityService
from eva.core.services.settings import SettingsService
from eva.core.timeutil import parse_utc_iso, utc_iso

HIGH_WATER_KEY = "clock.high_water"
HOLD_AHEAD = timedelta(days=7)
JUMP_TOLERANCE = timedelta(hours=1)
# A copy taken before an upgrade is for undoing a failed upgrade; kept longer, it would
# hold records that clean-up already removed. Seven days is the shortest period.
BACKUP_KEEP = timedelta(days=7)

_CLOSED_REQUESTS = frozenset(
    {
        RequestState.EXPIRED,
        RequestState.DENIED,
        RequestState.CANCELED,
        RequestState.FAILED,
        RequestState.UNKNOWN,
    }
)


class Category(StrEnum):
    REMINDERS_DONE = "reminders_done"  # shown or missed, card dismissed
    REMINDERS_CANCELED = "reminders_canceled"
    REQUESTS_CLOSED = "requests_closed"  # expired, denied, canceled, failed
    REQUESTS_COMPLETED = "requests_completed"
    ACTIVITY = "activity"


def _zero() -> dict[str, int]:
    return {c.value: 0 for c in Category}


@dataclass(frozen=True)
class RetentionPreview:
    counts: dict[str, int]

    @property
    def total(self) -> int:
        return sum(self.counts.values())


@dataclass(frozen=True)
class RetentionResult:
    removed: dict[str, int]
    held: bool = False
    reason: str | None = None  # "clock_ahead" or "clock_jump" when held


@dataclass(frozen=True)
class RetentionStatus:
    held: bool
    reason: str | None = None
    gap_days: int = 0


@dataclass(frozen=True)
class _Plan:
    reminders: dict[Category, list[str]]
    requests: dict[Category, list[str]]
    activity: int


class RetentionService:
    def __init__(
        self,
        store: Store,
        clock: Clock,
        recorder: ActivityRecorder,
        activity: ActivityService,
        settings: SettingsService,
    ) -> None:
        self._store = store
        self._clock = clock
        self._recorder = recorder
        self._activity = activity
        self._settings = settings
        self._hw_mono: float | None = None  # monotonic time of the last accepted high-water mark
        self._status = RetentionStatus(False)

    # -- what would go ----------------------------------------------------------------------

    def periods(self) -> dict[Category, timedelta]:
        out: dict[Category, timedelta] = {}
        for category in Category:
            days = self._settings.get(f"retention.{category.value}")
            out[category] = timedelta(days=days if isinstance(days, int) else 0)
        return out

    def preview(self) -> RetentionPreview:
        plan = self._plan(self._clock.now())
        counts = _zero()
        for category, ids in (*plan.reminders.items(), *plan.requests.items()):
            counts[category.value] = len(ids)
        counts[Category.ACTIVITY.value] = plan.activity
        return RetentionPreview(counts)

    def _plan(self, now: datetime) -> _Plan:
        periods = self.periods()
        with self._store.transaction() as tx:
            reminders = tx.reminder_lifecycles()
            requests = tx.request_lifecycles()
        going: dict[Category, list[str]] = {
            Category.REMINDERS_DONE: [],
            Category.REMINDERS_CANCELED: [],
        }
        kept_sources: set[str] = set()
        for reminder in reminders:
            category = _reminder_category(reminder, now, periods)
            if category is None:
                kept_sources.add(reminder.source_request_id)
            else:
                going[category].append(reminder.id)
        # A request goes only when no remaining reminder needs it; reminders removed in the
        # same run release theirs.
        closed: list[str] = []
        completed: list[str] = []
        for request in requests:
            if request.id in kept_sources:
                continue
            category = _request_category(request, now, periods)
            if category is Category.REQUESTS_CLOSED:
                closed.append(request.id)
            elif category is Category.REQUESTS_COMPLETED:
                completed.append(request.id)
        activity = self._activity.count_older_than(now - periods[Category.ACTIVITY])
        return _Plan(
            going,
            {Category.REQUESTS_CLOSED: closed, Category.REQUESTS_COMPLETED: completed},
            activity,
        )

    # -- clock guard --------------------------------------------------------------------------

    def status(self) -> RetentionStatus:
        return self._status

    def _check_clock(self, now: datetime, mono: float) -> RetentionStatus:
        if self._status.held:  # stays held until the owner confirms
            return self._status
        with self._store.transaction() as tx:
            stored = tx.get_setting(HIGH_WATER_KEY)
        high_water = parse_utc_iso(stored) if isinstance(stored, str) else None
        if high_water is None:
            return RetentionStatus(False)
        if self._hw_mono is not None:
            expected = high_water + timedelta(seconds=mono - self._hw_mono)
            if now > expected + JUMP_TOLERANCE:
                return RetentionStatus(True, "clock_jump", (now - expected).days)
            return RetentionStatus(False)
        if now >= high_water + HOLD_AHEAD:  # 7 days or more
            return RetentionStatus(True, "clock_ahead", (now - high_water).days)
        return RetentionStatus(False)

    def _accept_clock(self, now: datetime, mono: float) -> None:
        with self._store.transaction() as tx:
            stored = tx.get_setting(HIGH_WATER_KEY)
            previous = parse_utc_iso(stored) if isinstance(stored, str) else None
            mark = now if previous is None or now > previous else previous
            tx.set_setting(HIGH_WATER_KEY, utc_iso(mark))
        # After a backward step the mark stays ahead of the wall clock; offset the baseline so
        # the expected time continues from the wall clock, not from the mark.
        self._hw_mono = mono + max(0.0, (mark - now).total_seconds())
        self._status = RetentionStatus(False)

    # -- running ------------------------------------------------------------------------------

    def run(self, *, confirm_clock: bool = False) -> RetentionResult:
        now, mono = self._clock.now(), self._clock.monotonic()
        if confirm_clock:
            self._status = RetentionStatus(False)
            self._hw_mono = None
            self._accept_clock(now, mono)
        else:
            status = self._check_clock(now, mono)
            if status.held:
                self._status = status
                return RetentionResult(_zero(), True, status.reason)
            self._accept_clock(now, mono)
        plan = self._plan(now)
        removed = _zero()
        with self._store.transaction() as tx:
            for category, ids in plan.reminders.items():
                for reminder_id in ids:
                    tx.delete_reminder(reminder_id)
                removed[category.value] = len(ids)
            for category, ids in plan.requests.items():
                for request_id in ids:
                    tx.delete_request(request_id)
                removed[category.value] = len(ids)
            if any(removed.values()):
                self._recorder.record(tx, now, "security", action_type="data.retention")
        removed[Category.ACTIVITY.value] = self._activity.apply_retention(
            now, self.periods()[Category.ACTIVITY]
        )
        self._store.delete_backups(older_than=now - BACKUP_KEEP)
        return RetentionResult(removed)


def _reminder_category(
    reminder: ReminderLifecycle, now: datetime, periods: dict[Category, timedelta]
) -> Category | None:
    if reminder.state in (ReminderState.DELIVERED, ReminderState.MISSED):
        since = reminder.last_delivered_at or reminder.due_at_utc
        # A card still waiting for the owner keeps its reminder.
        old = not reminder.undismissed and now - since >= periods[Category.REMINDERS_DONE]
        return Category.REMINDERS_DONE if old else None
    if reminder.state is ReminderState.CANCELED and reminder.canceled_at is not None:
        old = now - reminder.canceled_at >= periods[Category.REMINDERS_CANCELED]
        return Category.REMINDERS_CANCELED if old else None
    return None


def _request_category(
    request: RequestLifecycle, now: datetime, periods: dict[Category, timedelta]
) -> Category | None:
    age = now - (request.closed_at or request.created_at)
    if request.state in _CLOSED_REQUESTS and age >= periods[Category.REQUESTS_CLOSED]:
        return Category.REQUESTS_CLOSED
    if request.state is RequestState.COMPLETED and age >= periods[Category.REQUESTS_COMPLETED]:
        return Category.REQUESTS_COMPLETED
    return None
