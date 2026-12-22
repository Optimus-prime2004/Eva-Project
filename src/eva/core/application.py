"""EvaCore: the single entry point the desktop UI uses. It wires the core services together.

The UI never touches the store, the policy engine or the services directly.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime
from zoneinfo import ZoneInfo

from eva.core.assistant.conversation import SUBMITTED_REPLY, CommandService, Turn
from eva.core.assistant.interpreter import (
    MAX_INPUT,
    ControlKind,
    RuleInterpreter,
    message_length,
)
from eva.core.assistant.samples import HELP_CLOSING, HELP_COMMANDS, HELP_INTRO, HELP_TEXT
from eva.core.audit.events import ChainResult, MacFn
from eva.core.capabilities import E0_CAPABILITIES, Capability, CapabilityState
from eva.core.clock import Clock
from eva.core.domain.models import ActionProposal, ActionRequest, Origin, ReminderState
from eva.core.domain.states import RequestState
from eva.core.ids import display_id, new_id
from eva.core.policy.decisions import Clarify, Deny, PolicyContext
from eva.core.policy.engine import PolicyEngine
from eva.core.policy.preview import format_when
from eva.core.policy.registry import default_registry
from eva.core.ports import Store
from eva.core.services.activity import ActivityEntry, ActivityRecorder, ActivityService
from eva.core.services.approvals import ApprovalResult, ApprovalService, Submitted
from eva.core.services.controls import ControlState, LockedError
from eva.core.services.execution import ExecutionService, ReconcileReport, default_executors
from eva.core.services.retention import (
    RetentionPreview,
    RetentionResult,
    RetentionService,
    RetentionStatus,
)
from eva.core.services.scheduler import Delivered, ReminderScheduler
from eva.core.services.settings import (
    DEFAULT_HOTKEY,
    DISPLAY_NAME_MAX,
    HOTKEY_CHOICES,
    RETENTION_CHOICES,
    TEXT_SCALES,
    THEMES,
    SettingError,
    SettingsService,
    valid_hotkey,
)
from eva.core.timeutil import utc_iso

DEVICE_KEY = "device.id"
_SETTLED = frozenset(
    {
        RequestState.COMPLETED,
        RequestState.DENIED,
        RequestState.EXPIRED,
        RequestState.CANCELED,
        RequestState.FAILED,
    }
)
DEMO_APPROVAL_LABEL = (
    "Demo confirmation. Device verification with Windows Hello comes in milestone E1."
)
LOCKED_REPLY = "Eva is locked. Open Eva and choose Unlock to continue."


@dataclass(frozen=True)
class RequestView:
    id: str
    display_id: str
    action_type: str
    title: str
    rows: tuple[tuple[str, str], ...]
    note: str | None
    digest: bytes
    state: RequestState
    expires_at: datetime
    seconds_left: int
    lifetime_seconds: int  # from creation to expiry, for showing how much time is left
    approval_label: str = DEMO_APPROVAL_LABEL


@dataclass(frozen=True)
class ApproveOutcome:
    ok: bool
    code: str
    state: RequestState | None = None
    receipt_id: str | None = None


@dataclass(frozen=True)
class ReminderView:
    id: str
    title: str
    due_at_utc: datetime
    zone: str
    when_text: str
    state: ReminderState
    hidden: bool = False  # title withheld while Eva is paused


@dataclass(frozen=True)
class TickReport:
    delivered: list[Delivered]
    expired: int
    clock_canceled: int


@dataclass(frozen=True)
class AppStartup:
    reconciled: ReconcileReport
    missed: list[Delivered]
    undismissed: list[Delivered]


# Each step of Clear personal data is idempotent, so a failed attempt is simply tried again.
CLEAR_ATTEMPTS = 3


@dataclass(frozen=True)
class ClearStep:
    """One part of Clear personal data: requests (none left waiting), records (the database,
    in one transaction), compact (empty the write-ahead log), backups, verify (read back)."""

    name: str
    ok: bool


@dataclass(frozen=True)
class ClearReport:
    steps: tuple[ClearStep, ...]

    @property
    def complete(self) -> bool:
        """True only when every step worked and the read-back found nothing personal left."""
        return all(step.ok for step in self.steps)

    @property
    def failed(self) -> tuple[str, ...]:
        return tuple(step.name for step in self.steps if not step.ok)


def _attempt(step: Callable[[], object]) -> bool:
    """Run an idempotent step up to CLEAR_ATTEMPTS times; a step fails by raising or by
    returning False."""
    for _ in range(CLEAR_ATTEMPTS):
        try:
            if step() is not False:
                return True
        except Exception:  # noqa: S112 - reported by name in the ClearReport
            continue
    return False


def _ensure_device(store: Store, clock: Clock, device_name: str) -> str:
    with store.transaction() as tx:
        stored = tx.get_setting(DEVICE_KEY)
        if isinstance(stored, str) and tx.device_exists(stored):
            return stored
        device_id = new_id()
        tx.insert_device(device_id, "desktop", device_name, clock.now())
        tx.set_setting(DEVICE_KEY, device_id)
        return device_id


class EvaCore:
    def __init__(
        self, store: Store, clock: Clock, audit_mac: MacFn, zone: str, device_id: str
    ) -> None:
        ZoneInfo(zone)  # an unknown zone fails here, not at the first reminder
        self._store = store
        self._clock = clock
        self._zone = zone
        self._device_id = device_id
        policy = PolicyEngine(default_registry())
        executors = default_executors()
        recorder = ActivityRecorder(audit_mac, device_id)
        self._recorder = recorder
        self._approvals = ApprovalService(store, clock, policy, recorder, device_id, executors)
        self._execution = ExecutionService(store, clock, policy, recorder, executors)
        self._scheduler = ReminderScheduler(store, clock, recorder)
        self._activity = ActivityService(store, clock, recorder, audit_mac)
        self._retention_day: date | None = None
        self._controls = ControlState(store, clock, recorder)
        self._settings = SettingsService(store, self._controls.require_unlocked)
        self._retention = RetentionService(store, clock, recorder, self._activity, self._settings)
        self._commands = CommandService(
            RuleInterpreter(), self._approvals, self.context, self._on_control
        )

    @classmethod
    def create(
        cls, store: Store, clock: Clock, audit_mac: MacFn, zone: str, device_name: str = "This PC"
    ) -> EvaCore:
        return cls(store, clock, audit_mac, zone, _ensure_device(store, clock, device_name))

    # -- state --------------------------------------------------------------------------------

    @property
    def device_id(self) -> str:
        return self._device_id

    @property
    def zone(self) -> str:
        return self._zone

    @property
    def paused(self) -> bool:
        return self._controls.paused

    @property
    def locked(self) -> bool:
        return self._controls.locked

    @property
    def settings(self) -> SettingsService:
        return self._settings

    @property
    def awaiting_answer(self) -> bool:
        return self._commands.awaiting_answer

    @property
    def session_id(self) -> str:
        return self._commands.session_id

    def new_conversation(self) -> None:
        """Start a new conversation: forget any unanswered question and take a new session id.
        Requests already waiting for approval belong to their windows and stay pending."""
        self._commands.new_session()

    def context(self) -> PolicyContext:
        return PolicyContext(
            Origin.LOCAL_UI, self._controls.paused, self._controls.locked, self._clock.now(),
            self._zone,
        )  # fmt: skip

    def capabilities(self) -> tuple[Capability, ...]:
        return E0_CAPABILITIES

    # -- lifecycle ----------------------------------------------------------------------------

    def startup(self) -> AppStartup:
        reconciled = self._execution.reconcile_on_startup()
        report = self._scheduler.startup()
        self._retention_check()
        return AppStartup(reconciled, self._mask(report.missed), self._mask(report.undismissed))

    def tick(self) -> TickReport:
        clock_canceled = self._approvals.check_clock()
        expired = self._approvals.expire_due()
        delivered = self._scheduler.tick()
        self._retention_check()
        return TickReport(self._mask(delivered), expired, clock_canceled)

    def now(self) -> datetime:
        return self._clock.now()

    def next_wakeup(self) -> datetime | None:
        """When Eva next has something to do: the earliest approval expiry or reminder due
        time. Holds no personal text, so it is available while locked."""
        with self._store.transaction() as tx:
            pending = tx.requests_in_states([RequestState.PENDING_APPROVAL])
            reminders = tx.reminder_lifecycles()
        times = [r.expires_at for r in pending]
        times += [r.due_at_utc for r in reminders if r.state is ReminderState.SCHEDULED]
        return min(times, default=None)

    def undismissed_cards(self) -> list[Delivered]:
        """Reminder cards still on screen, with their text withheld while locked or paused."""
        return self._mask(self._scheduler.undismissed())

    def _private_hidden(self) -> bool:
        return self._controls.locked or self._controls.paused

    def _mask(self, cards: list[Delivered]) -> list[Delivered]:
        if not self._private_hidden():
            return cards
        return [replace(card, title="", hidden=True) for card in cards]

    def _retention_check(self) -> None:
        """Run automatic clean-up at startup and then once per UTC day while running. The
        clock guard may hold it; holding keeps data, it never deletes."""
        now = self._clock.now()
        if self._retention_day != now.date():
            self._retention_day = now.date()
            self._retention.run()

    # -- retention and local data -------------------------------------------------------------

    def retention_status(self) -> RetentionStatus:
        return self._retention.status()

    def retention_preview(self) -> RetentionPreview:
        self._controls.require_unlocked()
        return self._retention.preview()

    def run_retention(self, *, confirm_clock: bool = False) -> RetentionResult:
        """Clean up now. confirm_clock records that the owner checked the PC's clock."""
        self._controls.require_unlocked()
        return self._retention.run(confirm_clock=confirm_clock)

    def delete_reminder_history(self) -> int:
        """Delete reminders that are no longer scheduled, and requests nothing needs any more.
        Scheduled reminders and open requests stay. Returns the number of reminders removed."""
        self._controls.require_unlocked()
        now = self._clock.now()
        with self._store.transaction() as tx:
            reminders = tx.reminder_lifecycles()
            kept = {r.source_request_id for r in reminders if r.state is ReminderState.SCHEDULED}
            gone = [r.id for r in reminders if r.state is not ReminderState.SCHEDULED]
            for reminder_id in gone:
                tx.delete_reminder(reminder_id)
            for request in tx.request_lifecycles():
                if request.id not in kept and request.state in _SETTLED:
                    tx.delete_request(request.id)
            self._recorder.record(tx, now, "security", action_type="data.delete_reminders")
        return len(gone)

    def clear_personal_data(self) -> ClearReport:
        """Remove everything personal: reminders, requests, the display name, the activity
        history (one "Personal data cleared" entry starts the new one) and the copies taken
        before upgrades; then read back what is left. The database part is one transaction,
        every step is retried, and the report is complete only if the read-back finds nothing
        personal. Kept: the encryption key, device id, lock and pause state, clock mark and
        app preferences."""
        self._controls.require_unlocked()
        self._commands.new_session()
        canceled = _attempt(self._cancel_for_clear)
        cleared = _attempt(self._clear_records)  # removes every request, canceled or not
        steps = (
            ClearStep("requests", canceled or cleared),
            ClearStep("records", cleared),
            ClearStep("compact", _attempt(self._store.compact)),
            ClearStep("backups", _attempt(self._remove_backups)),
        )
        return ClearReport((*steps, ClearStep("verify", self._nothing_personal_left())))

    def _cancel_for_clear(self) -> None:
        self._approvals.cancel_all_pending("data_deleted")

    def _clear_records(self) -> None:
        now = self._clock.now()
        with self._store.transaction() as tx:
            tx.delete_personal_records()
            self._activity.clear_in(tx, now, "data.clear_personal")

    def _remove_backups(self) -> bool:
        self._store.delete_backups()
        return self._store.backup_count() == 0

    def _nothing_personal_left(self) -> bool:
        try:
            with self._store.transaction() as tx:
                counts = tx.personal_data_counts()
            left = self._store.backup_count()
        except Exception:
            return False
        expected = {"reminders": 0, "requests": 0, "private_settings": 0, "activity": 1}
        return counts == expected and left == 0

    def begin_factory_reset(self) -> None:
        """Refuse while locked; otherwise cancel everything waiting, so nothing runs while Eva
        closes for a factory reset (the files themselves are removed after shutdown)."""
        self._controls.require_unlocked()
        self._commands.new_session()
        self._approvals.cancel_all_pending("data_deleted")

    # -- personal settings ----------------------------------------------------------------------

    def display_name(self) -> str | None:
        return self._settings.display_name()

    def set_display_name(self, name: str | None) -> None:
        self._settings.set_display_name(name)

    # -- conversation and requests ------------------------------------------------------------

    def submit_text(self, text: str) -> Turn:
        if self._controls.locked:
            return Turn(LOCKED_REPLY)
        return self._commands.handle(text)

    def pending(self) -> list[RequestView]:
        self._controls.require_unlocked()
        return [self._view(r) for r in self._approvals.pending()]

    def request_view(self, request_id: str) -> RequestView | None:
        self._controls.require_unlocked()
        request = self._approvals.get(request_id)
        return None if request is None else self._view(request)

    def approve(self, request_id: str, digest_seen: bytes) -> ApproveOutcome:
        ctx = self.context()
        decided = self._approvals.approve(request_id, digest_seen, ctx)
        if not decided.ok:
            return ApproveOutcome(False, decided.code)
        result = self._execution.execute(request_id, ctx)
        ok = result.state is RequestState.COMPLETED
        code = "completed" if ok else (result.error_code or result.state.value)
        return ApproveOutcome(ok, code, result.state, result.receipt_id)

    def deny(self, request_id: str) -> ApprovalResult:
        return self._approvals.deny(request_id)

    def cancel_request(self, request_id: str, code: str = "closed") -> bool:
        """Cancel a request still waiting for approval (its window was closed). Allowed while
        locked: it only reduces what Eva may do."""
        request = self._approvals.get(request_id)
        if request is None or request.state is not RequestState.PENDING_APPROVAL:
            return False
        return self._approvals.cancel(request_id, code)

    def request_cancel_reminder(self, reminder_id: str) -> Turn:
        if self._controls.locked:
            return Turn(LOCKED_REPLY)
        with self._store.transaction() as tx:
            reminder = tx.get_reminder(reminder_id)
        if reminder is None or reminder.state is not ReminderState.SCHEDULED:
            return Turn("That reminder is not scheduled any more.")
        params = {
            "reminder_id": reminder.id,
            "title": reminder.title,
            "due_at_utc": utc_iso(reminder.due_at_utc),
            "zone": reminder.zone,
        }
        proposal = ActionProposal("reminder.cancel", 1, params)
        outcome = self._approvals.submit(proposal, self.context(), self._commands.session_id)
        if isinstance(outcome, Submitted):
            return Turn(SUBMITTED_REPLY, request=outcome.request)
        return Turn(outcome.question if isinstance(outcome, Clarify) else outcome.message)

    # -- reminders ----------------------------------------------------------------------------

    def reminders(self) -> list[ReminderView]:
        self._controls.require_unlocked()
        hidden = self._controls.paused
        now = self._clock.now()
        with self._store.transaction() as tx:
            items = tx.reminders_in_states(list(ReminderState))
        upcoming = sorted(
            (r for r in items if r.state is ReminderState.SCHEDULED), key=lambda r: r.due_at_utc
        )
        past = sorted(
            (r for r in items if r.state is not ReminderState.SCHEDULED),
            key=lambda r: r.due_at_utc,
            reverse=True,
        )
        return [
            ReminderView(
                id=r.id,
                title="" if hidden else r.title,
                due_at_utc=r.due_at_utc,
                zone=r.zone,
                when_text=format_when(r.due_at_utc, r.zone, now),
                state=r.state,
                hidden=hidden,
            )
            for r in (*upcoming, *past)
        ]

    def dismiss(self, occurrence_id: str) -> bool:
        self._controls.require_unlocked()
        return self._scheduler.dismiss(occurrence_id)

    # -- activity -----------------------------------------------------------------------------

    def activity(self, limit: int = 200) -> list[ActivityEntry]:
        self._controls.require_unlocked()
        return self._activity.entries(limit)

    def verify_history(self) -> ChainResult:
        self._controls.require_unlocked()
        return self._activity.verify()

    def delete_history(self) -> int:
        self._controls.require_unlocked()
        return self._activity.delete_all()

    # -- controls -----------------------------------------------------------------------------

    def pause(self) -> int:
        """Block new requests and cancel everything waiting. Persists across restarts."""
        self._controls.set_paused(True)
        self._commands.reset()
        return self._approvals.cancel_all_pending("paused")

    def resume(self) -> None:
        self._controls.require_unlocked()
        self._controls.set_paused(False)

    def lock(self) -> int:
        self._controls.set_locked(True)
        self._commands.reset()
        return self._approvals.cancel_all_pending("locked")

    def unlock(self) -> None:
        self._controls.set_locked(False)

    def stop(self) -> int:
        self._commands.reset()
        return self._approvals.cancel_all_pending("owner_stop")

    def _on_control(self, kind: ControlKind) -> str:
        if kind is ControlKind.PAUSE:
            canceled = self.pause()
            extra = f" {_requests(canceled)} canceled." if canceled else ""
            return f"Eva is paused. New requests are blocked.{extra} Use Resume to continue."
        canceled = self.stop()
        if canceled == 0:
            return "Stopped. Nothing was waiting for approval."
        return f"Stopped. {_requests(canceled)} canceled."

    # -- helpers ------------------------------------------------------------------------------

    def _view(self, request: ActionRequest) -> RequestView:
        return RequestView(
            id=request.id,
            display_id=display_id(request.id),
            action_type=request.action_type,
            title=request.preview.title,
            rows=request.preview.rows,
            note=request.preview.note,
            digest=request.content_digest,
            state=request.state,
            expires_at=request.expires_at,
            seconds_left=self._approvals.seconds_left(request),
            lifetime_seconds=round((request.expires_at - request.created_at).total_seconds()),
        )


def _requests(count: int) -> str:
    return "1 request" if count == 1 else f"{count} requests"


# Re-exported for the desktop UI, which may not import eva.core.services or eva.core.policy.
__all__ = [
    "DEFAULT_HOTKEY",
    "DISPLAY_NAME_MAX",
    "HELP_CLOSING",
    "HELP_COMMANDS",
    "HELP_INTRO",
    "HELP_TEXT",
    "HOTKEY_CHOICES",
    "MAX_INPUT",
    "RETENTION_CHOICES",
    "TEXT_SCALES",
    "THEMES",
    "ActivityEntry",
    "AppStartup",
    "ApproveOutcome",
    "Capability",
    "CapabilityState",
    "ChainResult",
    "ClearReport",
    "ClearStep",
    "ControlKind",
    "Delivered",
    "Deny",
    "EvaCore",
    "LockedError",
    "ReminderView",
    "RequestView",
    "RetentionPreview",
    "RetentionResult",
    "RetentionStatus",
    "SettingError",
    "TickReport",
    "Turn",
    "message_length",
    "valid_hotkey",
]
