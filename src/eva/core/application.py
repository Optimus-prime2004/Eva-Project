"""EvaCore: the single entry point the desktop UI uses. It wires the core services together.

The UI never touches the store, the policy engine or the services directly.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from eva.core.ai.job import Job
from eva.core.ai.language import Language
from eva.core.ai.model import (
    PROBLEM_TEXT,
    LanguageModel,
    ModelError,
    ModelInfo,
    ModelProblem,
    Reply,
)
from eva.core.ai.secrets import redact
from eva.core.ai.writing import Help
from eva.core.assistant.assistant import ATTACHMENT_CHARS, Assistant, SystemReport
from eva.core.assistant.briefing import PARTS as BRIEFING_PARTS
from eva.core.assistant.conversation import CommandService, Compose, Turn
from eva.core.assistant.errands import Errands
from eva.core.assistant.finding import Find, matching
from eva.core.assistant.interpreter import (
    MAX_INPUT,
    ControlKind,
    RuleInterpreter,
    message_length,
)
from eva.core.assistant.phrases import in_one_script, refusing
from eva.core.assistant.planning import Save, planned
from eva.core.assistant.plans import PlanAnswers
from eva.core.assistant.samples import HELP_CLOSING, HELP_COMMANDS, HELP_INTRO, HELP_TEXT
from eva.core.audit.events import ChainResult, MacFn
from eva.core.capabilities import Capability, CapabilityState, capabilities
from eva.core.clock import Clock
from eva.core.domain.models import (
    ActionProposal,
    ActionRequest,
    JsonValue,
    Origin,
    ReminderState,
)
from eva.core.domain.states import RequestState
from eva.core.ids import display_id, new_id
from eva.core.live.asking import Look
from eva.core.live.service import LiveService, told_text
from eva.core.live.sources import Live, LiveError
from eva.core.mail.accounts import mail_accounts
from eva.core.people.contacts import (
    COUNTRY,
    Contact,
    ContactError,
    ContactService,
    email,
    from_file,
    phone,
)
from eva.core.policy.decisions import Deny, PolicyContext
from eva.core.policy.engine import PolicyEngine
from eva.core.policy.files import LINES
from eva.core.policy.preview import format_when
from eva.core.policy.registry import default_registry
from eva.core.policy.web import ADDRESS
from eva.core.ports import (
    CodeCheck,
    HelloReply,
    HelloStatus,
    OwnerVerifier,
    RecoveryVault,
    Store,
    Tx,
)
from eva.core.services.activity import (
    ActivityEntry,
    ActivityRecorder,
    ActivityService,
    reseal_activity,
)
from eva.core.services.approvals import ApprovalResult, ApprovalService
from eva.core.services.apps import (
    App,
    AppError,
    AppOpenExecutor,
    AppService,
    Launcher,
    add_app,
)
from eva.core.services.controls import ControlState, LockedError
from eva.core.services.execution import ExecutionService, ReconcileReport, default_executors
from eva.core.services.file_changes import FileChangeExecutor
from eva.core.services.focus import FocusTimer
from eva.core.services.identity import (
    CLEAR_PERSONAL,
    CONFIRM_CLOCK,
    DELETE_HISTORY,
    DELETE_REMINDERS,
    ENROL_AGAIN,
    FACTORY_RESET,
    LEAVE_LOCKDOWN,
    LEAVE_PRIVATE,
    NEW_RECOVERY_CODE,
    RESUME,
    UNLOCK,
    Challenge,
    IdentityService,
    IdentityState,
    NotVerifiedError,
    Proof,
    Protected,
    Purpose,
    approval_of,
    reseal_identity,
    setting_change,
)
from eva.core.services.memory import Memory, MemoryRefusedError, MemoryService
from eva.core.services.pc import (
    MailExecutor,
    PcControls,
    PcExecutor,
    PcProblem,
    PcService,
    WebExecutor,
    done_text,
)
from eva.core.services.planner import Item, Kind, PlannerError, PlannerService
from eva.core.services.retention import (
    RetentionPreview,
    RetentionResult,
    RetentionService,
    RetentionStatus,
)
from eva.core.services.scheduler import Delivered, ReminderScheduler
from eva.core.services.settings import (
    BRIEFING,
    CLAP,
    DEFAULT_HOTKEY,
    DISPLAY_NAME_MAX,
    HOTKEY_CHOICES,
    LIVE,
    MICROPHONE,
    OWNER_LEVEL,
    OWNER_ONLY,
    QUICK,
    RETENTION_CHOICES,
    SCREEN,
    SOUND_EVENTS,
    TEXT_SCALES,
    THEMES,
    WAKE,
    SettingError,
    SettingsService,
    valid_hotkey,
)
from eva.core.services.voice_profile import (
    DELETE_VOICE,
    VoiceProfileService,
    save_voice,
    switch_off,
)
from eva.core.services.workspaces import (
    SCREEN_ID,
    SCREEN_NAME,
    Attachment,
    FileEntry,
    FolderError,
    FolderReader,
    Match,
    Workspace,
    WorkspaceService,
    open_folder,
)
from eva.core.timeutil import utc_iso
from eva.core.voice.guess import commands, nearest
from eva.core.voice.near import known

DEVICE_KEY = "device.id"
CODE_CHANGE_KEY = "identity.code_change_untold"
_SETTLED = frozenset(
    {
        RequestState.COMPLETED,
        RequestState.DENIED,
        RequestState.EXPIRED,
        RequestState.CANCELED,
        RequestState.FAILED,
        RequestState.UNKNOWN,
    }
)
DEMO_APPROVAL_LABEL = "Demo: synthetic data only, no real authentication. Anyone can approve this."
HELLO_APPROVAL_LABEL = (
    "Windows Hello. Windows asks for your PIN, fingerprint or face, for this request only."
)
LOCKED_REPLY = "Eva is locked. Open Eva and choose Unlock to continue."


class SetupNeededError(LockedError):
    """Nobody can be verified yet: private data stays closed until Windows Hello is set up."""


def reseal(tx: Tx, old: MacFn, new: MacFn) -> None:
    """Everything the core seals, carried over to a new data key."""
    reseal_identity(tx, old, new)
    reseal_activity(tx, old, new)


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
    approval_label: str = HELLO_APPROVAL_LABEL
    demo: bool = False
    said: str = ""  # what to say once it is done, for a control of this PC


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
class FileChange:
    """A file Eva changed after an approval: its request, which file, and when."""

    id: str
    path: str
    at: datetime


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
        self,
        store: Store,
        clock: Clock,
        audit_mac: MacFn,
        zone: str,
        device_id: str,
        vault: RecoveryVault | None = None,
        folders: FolderReader | None = None,
        system: SystemReport | None = None,
        launcher: Launcher | None = None,
        controls: PcControls | None = None,
    ) -> None:
        ZoneInfo(zone)  # an unknown zone fails here, not at the first reminder
        self._store = store
        self._clock = clock
        self._zone = zone
        self._device_id = device_id
        policy = PolicyEngine(default_registry())
        recorder = ActivityRecorder(audit_mac, device_id)
        self._apps = AppService(
            store, clock, recorder, launcher, self._require_visible, self._authorize
        )
        executors = default_executors()
        executors["app.open"] = AppOpenExecutor(self._apps, launcher)
        self._pc = PcService(
            store, clock, recorder, controls, launcher, self._apps,
            lambda: self._settings.get(QUICK) is True,
        )  # fmt: skip
        executors["pc.control"] = PcExecutor(self._pc)
        executors["web.open"] = executors["message.open_chat"] = WebExecutor(self._pc)
        executors["mail.compose"] = MailExecutor(self._pc)
        executors["file.change"] = FileChangeExecutor(folders)
        self._recorder = recorder
        self._vault = vault
        self._identity = IdentityService(store, clock, audit_mac, recorder, device_id, vault)
        self._setup_opens = True
        self._approvals = ApprovalService(
            store, clock, policy, recorder, device_id, executors, demo=self._identity.demo
        )
        self._execution = ExecutionService(
            store, clock, policy, recorder, executors, authentic=self._identity.authentic
        )
        self._scheduler = ReminderScheduler(store, clock, recorder)
        self._activity = ActivityService(store, clock, recorder, audit_mac)
        self._retention_day: date | None = None
        # A new process has not verified anyone, so an Eva with an owner starts locked.
        self._controls = ControlState(store, clock, recorder, start_locked=self._has_owner())
        self._settings = SettingsService(
            store,
            self._controls.require_unlocked,
            self._require_open,
            lambda key, value, proof: self._authorize(setting_change(key, value), proof),
            lambda tx, action: recorder.record(tx, clock.now(), "security", action_type=action),
        )
        self._retention = RetentionService(store, clock, recorder, self._activity, self._settings)
        self._commands = CommandService(
            RuleInterpreter(), self._approvals, self.context, self._on_control
        )
        self._memory = MemoryService(store, clock, recorder, self._require_visible)
        self._contacts = ContactService(store, clock, recorder, self._require_visible)
        self._workspaces = WorkspaceService(
            store, clock, recorder, folders, self._require_visible, self._authorize
        )
        self._voice_profile = VoiceProfileService(
            store, clock, recorder, self._require_open, self._authorize
        )
        self._planner = PlannerService(store, clock, recorder, self._require_visible)
        self._focus = FocusTimer()
        self._errands = Errands(
            self._commands, self._contacts, self._apps, lambda: COUNTRY, self._pc, self.context,
            lambda: self._controls.private,
        )  # fmt: skip
        self._live = LiveService(
            lambda: self._settings.get(LIVE) is True,
            lambda: self._controls.private,
            self._contacts.all,
            self._settings.place,
        )
        self._assistant = Assistant(
            self._commands,
            self._memory,
            self.context,
            self._settings.get,
            self.display_name,
            lambda: self._controls.private,
            PlanAnswers(self._planner, self._focus, self._still_due, self._missed),
            self._apps,
            self._pc,
            self._errands,
            self._live,
            system,
        )

    @classmethod
    def create(
        cls,
        store: Store,
        clock: Clock,
        audit_mac: MacFn,
        zone: str,
        device_name: str = "This PC",
        vault: RecoveryVault | None = None,
        folders: FolderReader | None = None,
        system: SystemReport | None = None,
        launcher: Launcher | None = None,
        controls: PcControls | None = None,
    ) -> EvaCore:
        device_id = _ensure_device(store, clock, device_name)
        return cls(
            store, clock, audit_mac, zone, device_id, vault, folders, system, launcher, controls
        )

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
    def voice_profile(self) -> VoiceProfileService:
        return self._voice_profile

    @property
    def awaiting_answer(self) -> bool:
        return self._commands.awaiting_answer

    @property
    def session_id(self) -> str:
        return self._commands.session_id

    def new_conversation(self, *, temporary: bool = False) -> None:
        """Start a new conversation: forget any unanswered question and what was said, and take a
        new session id. Requests already waiting for approval belong to their windows and stay
        pending. A temporary one neither uses nor saves memories."""
        self._assistant.new_session(temporary=temporary)

    def context(self) -> PolicyContext:
        return PolicyContext(
            Origin.LOCAL_UI, self._controls.paused, self._controls.locked, self._clock.now(),
            self._zone, needs_setup=self.needs_setup,
        )  # fmt: skip

    def capabilities(self) -> tuple[Capability, ...]:
        return capabilities(
            demo=self.demo,
            verified=self.identity is IdentityState.READY,
            model=self._assistant.model,
            microphone=self._settings.get(MICROPHONE) is True,
            screen=self._settings.get(SCREEN) is True,
            programs=self._apps.available and self._pc.available,
            quick=self._settings.get(QUICK) is True,
            wake=self._wakes_by(),
            workspaces=self._workspaces.available,
        )

    def _wakes_by(self) -> str:
        on = (self._settings.get(WAKE) is True, self._settings.get(CLAP) is True)
        if self._settings.get(MICROPHONE) is not True:
            return ""
        return " and ".join(
            n for n, is_on in zip(("wake phrase", "two claps"), on, strict=True) if is_on
        )

    # -- the owner ------------------------------------------------------------------------------

    @property
    def demo(self) -> bool:
        return self._identity.demo

    @property
    def identity(self) -> IdentityState:
        return self._identity.state

    @property
    def needs_setup(self) -> bool:
        return self._identity.state is IdentityState.NOT_SET_UP

    @property
    def credential_name(self) -> str | None:
        """The name Windows knows the owner's credential by."""
        found = self._identity.credential
        return None if found is None else found.name

    @property
    def owner_since(self) -> datetime | None:
        found = self._identity.credential
        return None if found is None else found.created_at

    @property
    def may_enrol(self) -> bool:
        return self._identity.may_enrol

    def _has_owner(self) -> bool:
        return self._identity.state not in (IdentityState.DEMO, IdentityState.NOT_SET_UP)

    def _require_open(self) -> None:
        """Private data and changes: refused while locked, and until there is an owner."""
        self._controls.require_unlocked()
        if self.needs_setup:
            raise SetupNeededError

    def _require_watched(self) -> None:
        if not self._controls.watched:
            raise NotVerifiedError("unwatched")

    def _authorize(self, action: Protected, proof: Proof | None) -> None:
        self._require_watched()
        if not self._identity.demo:
            self._identity.verify(proof, action)

    def needs_proof(self, action: Protected) -> bool:
        """Whether Eva has to ask the owner for this. Never true for Pause, Stop, Lock or Deny:
        they are not Protected actions at all."""
        if self._identity.demo:
            return False
        if action.subject == "setting" and isinstance(action.detail, dict):
            key = action.detail.get("key")
            return isinstance(key, str) and self._settings.is_sensitive(
                key, action.detail.get("value")
            )
        return True

    def ask_owner(self, action: Protected) -> Challenge:
        """What Windows should sign for this action. Raises NotVerifiedError if nobody can be
        verified, or if the request is no longer the one the owner was shown."""
        self._require_watched()
        if action.purpose is not Purpose.APPROVE:
            return self._identity.ask(action)
        request = self._approvals.get(action.request_id)
        if request is None or action.detail != request.content_digest.hex():
            raise NotVerifiedError("not_verified")
        left = self._approvals.seconds_left(request)
        if left <= 0:
            raise NotVerifiedError("expired")
        return self._identity.ask(action, lifetime=timedelta(seconds=left))

    def unlock_action(self) -> Protected:
        return LEAVE_LOCKDOWN if self._controls.lockdown else UNLOCK

    def end_enrolment(self) -> None:
        """The set-up window closed: being verified for it ends too."""
        self._identity.end_enrolment()

    def allow_enrolment(self, proof: Proof | None) -> None:
        """Set Windows Hello up again, with the present one. The recovery code is the other way."""
        self._require_open()
        self._identity.verify(proof, ENROL_AGAIN)
        self._identity.allow_enrolment()

    def begin_enrolment(self) -> None:
        """A set-up begun while Windows doesn't report its lock screen opens nothing, also when
        Windows agrees before it is done. A refusal ends one that was begun before it."""
        self._identity.begin_enrolment()  # first: refused, it changes nothing
        self._setup_opens = self.watched

    def enrolment_challenge(self, public_key: bytes) -> Challenge:
        return self._identity.enrolment_challenge(public_key)

    def finish_enrolment(self, name: str, public_key: bytes, proof: Proof) -> str | None:
        """Store the owner's new credential, and open Eva: its signature just verified them
        (except as ``begin_enrolment`` says).
        Returns the name of the one it replaced, so Windows can forget it."""
        replaced = self.credential_name
        try:
            self._identity.finish_enrolment(
                name,
                public_key,
                proof,
                self._controls.write_open if self._setup_opens else lambda _tx: None,
            )
        except NotVerifiedError:
            raise
        except Exception:  # what is stored decides, also when a commit worked but reported an error
            self._identity.cancel_all()
            self._identity.refresh()
            if self.credential_name != name:
                raise
        if self._setup_opens:
            self._controls.opened()
        else:
            self._controls.keep_locked()
        return replaced

    # -- the recovery code ----------------------------------------------------------------------

    def new_recovery_code(self) -> str:
        """A code to show the owner. It opens nothing until it has been confirmed."""
        self._require_open()
        return self._need_vault().new_code()

    def recovery_code_copied(self, typed: str, code: str) -> bool:
        return self._need_vault().same(typed, code)

    @property
    def has_recovery_code(self) -> bool:
        return self._vault is not None and self._vault.exists()

    def confirm_recovery_code(self, code: str, proof: Proof | None = None) -> None:
        """The owner copied the code correctly, and is verified for this: also for the first one,
        because whoever holds a code and a copy of the folder can read the data. A code that
        replaces another changes the data key too."""
        self._require_open()
        vault = self._need_vault()
        self._identity.verify(proof, NEW_RECOVERY_CODE)
        now = self._clock.now()
        if self._identity.state is IdentityState.UNFINISHED:
            saved = False
            try:
                with self._store.transaction() as tx:
                    self._recorder.record(tx, now, "security", action_type="identity.code_created")
                    vault.save(code)  # last: if it can't be saved, it was not created either
                    saved = True
            except Exception:
                if saved:
                    vault.withdraw()  # reported as failed, so it must not work either
                self._identity.refresh()
                raise
            self._identity.code_saved()
        else:

            def change(tx: Tx, old: MacFn, new: MacFn) -> None:
                """In the one transaction that ends the old code, so it can't go unrecorded."""
                reseal(tx, old, new)
                tx.set_setting(CODE_CHANGE_KEY, True)
                recorder = ActivityRecorder(new, self._device_id)
                recorder.record(tx, now, "security", action_type="identity.code_replaced")

            vault.replace(code, change)
            # Made with the old key; the owner is told beforehand, and again if one stays.
            _attempt(self._remove_backups)
            _attempt(self._identity.refresh)  # the new code counts, whatever reading it says

    @property
    def code_change_untold(self) -> bool:
        """The code was replaced, but Eva stopped before it could say so."""
        with self._store.transaction() as tx:
            return tx.get_setting(CODE_CHANGE_KEY) is True

    def code_change_told(self) -> None:
        with self._store.transaction() as tx:
            tx.set_setting(CODE_CHANGE_KEY, False)

    def use_recovery_code(self, code: str) -> CodeCheck:
        """The right code lets the owner set up Windows Hello again. By itself it opens nothing,
        approves nothing and unlocks nothing."""
        if self.demo or self._vault is None:
            return CodeCheck(False)
        result = self._vault.check(code)
        if result.ok:
            self._identity.allow_enrolment()
            self._record_security("identity.code_used")
        return result

    def recovery_wait(self) -> int:
        return 0 if self._vault is None else self._vault.wait_seconds()

    def take_recovery_warnings(self) -> int:
        """How many wrong codes were entered since the owner last heard; each is recorded."""
        self._require_open()
        count = 0 if self._vault is None else self._vault.unreported_failures()
        if count and self._vault is not None:
            for _ in range(min(count, 20)):
                self._record_security("identity.code_wrong")
            self._vault.mark_reported()
        return count

    def _need_vault(self) -> RecoveryVault:
        if self._vault is None or self.demo:
            raise NotVerifiedError("no_recovery")
        return self._vault

    def _record_security(self, action: str) -> None:
        with self._store.transaction() as tx:
            self._recorder.record(tx, self._clock.now(), "security", action_type=action)

    def upgrade_copies(self) -> int:
        """Copies from before an upgrade. One made by E0 can be opened by E0 without Hello."""
        return self._store.backup_count()

    def delete_upgrade_copies(self) -> bool:
        self._require_open()
        self._store.delete_backups()
        return self._store.backup_count() == 0

    # -- lifecycle ----------------------------------------------------------------------------

    def startup(self) -> AppStartup:
        self._activity.check_end()
        if self.code_change_untold:  # Eva stopped before these were deleted
            _attempt(self._remove_backups)
        reconciled = self._execution.reconcile_on_startup()
        _attempt(self._forget_lost_changes)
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
        if (left := self._focus.left(self._clock.now())) is not None:
            times.append(self._clock.now() + left)
        return min(times, default=None)

    def undismissed_cards(self) -> list[Delivered]:
        """Reminder cards still on screen, with their text withheld while locked or paused."""
        return self._mask(self._scheduler.undismissed())

    def _private_hidden(self) -> bool:
        c = self._controls
        return c.locked or c.paused or c.private or self.needs_setup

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
        self._require_open()
        return self._retention.preview()

    def run_retention(
        self, *, confirm_clock: bool = False, proof: Proof | None = None
    ) -> RetentionResult:
        """Clean up now, which removes only what is due anyway. confirm_clock records that the
        owner checked the PC's clock: it overrides a protection, so it needs their proof."""
        self._require_open()
        if confirm_clock:
            self._authorize(CONFIRM_CLOCK, proof)
        return self._retention.run(confirm_clock=confirm_clock)

    def delete_reminder_history(self, proof: Proof | None = None) -> int:
        """Delete reminders that are no longer scheduled, and requests nothing needs any more.
        Scheduled reminders and open requests stay. Returns the number of reminders removed."""
        self._require_open()
        self._authorize(DELETE_REMINDERS, proof)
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

    def clear_personal_data(self, proof: Proof | None = None) -> ClearReport:
        """Remove everything personal: reminders, requests, the display name, the activity
        history (one "Personal data cleared" entry starts the new one) and the copies taken
        before upgrades; then read back what is left. The database part is one transaction,
        every step is retried, and the report is complete only if the read-back finds nothing
        personal. Kept: the encryption key, the owner's credential and recovery code, device id,
        lock and pause state, clock mark and app preferences."""
        self._require_open()
        self._authorize(CLEAR_PERSONAL, proof)
        self._assistant.new_session()
        self._live.forget()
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
            switch_off(tx)  # without its voice profile the filter would answer nobody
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

    def begin_factory_reset(self, proof: Proof | None = None) -> None:
        """Refuse while locked; otherwise cancel everything waiting, so nothing runs while Eva
        closes for a factory reset (the files themselves are removed after shutdown)."""
        self._require_open()
        self._authorize(FACTORY_RESET, proof)
        self._assistant.new_session()
        self._approvals.cancel_all_pending("data_deleted")

    # -- personal settings ----------------------------------------------------------------------

    def display_name(self) -> str | None:
        return self._settings.display_name()

    def set_display_name(self, name: str | None) -> None:
        self._settings.set_display_name(name)

    # -- conversation and requests ------------------------------------------------------------

    def submit_text(self, text: str, origin: Origin = Origin.LOCAL_UI) -> Turn:
        """A typed or spoken message. A Turn with a ``job`` has no answer yet: run the job with a
        model on another thread, then hand the result to ``finish_job`` or ``fail_job``."""
        if self._controls.locked:
            return Turn(LOCKED_REPLY)
        return self._assistant.submit(text, origin)

    def meant(self, words: str) -> Callable[[], str] | None:
        """What to ask the owner about words nobody would say, by their sound: "open Excel". Only
        a question: nothing is done with it here. None for all that Eva understands. Otherwise
        something to run on another thread, because it compares with every program; "" is none."""
        if self.locked or self.paused or self.private or self.awaiting_answer:
            return None
        if refusing(in_one_script(words)):
            return None
        if known(words):
            name = self._apps.asked_for(words)  # "open சேல்": nothing here is called that
            if name is None or self._apps.named(name) is not None or self._apps.like(name):
                return None
        names = self._apps.names()
        return lambda: nearest(words, commands(names)) or ""

    def finish_job(self, job: Job, reply: Reply) -> Turn | None:
        """None when it no longer counts: Eva was paused, locked or stopped, or moved on."""
        return self._assistant.finish(job, reply.text, complete=reply.complete)

    def help_write(self, wanted: Help, text: str, language: Language) -> Job | str:
        self._require_visible()
        return self._assistant.help_write(wanted, text, language)

    def written(self, job: Job, reply: Reply) -> str | None:
        return self._assistant.written(job, reply.text)

    def request_message(self, number: str, text: str) -> Turn:
        """From the message window: open a WhatsApp chat with this, once it is approved. The name
        shown is the one saved for exactly this number."""
        self._require_visible()
        number = phone(number)
        who = [c.name for c in self._contacts.all() if number in {n for _, n in c.phones}]
        return self._errands.chat(who[0] if len(who) == 1 else number, number, text.strip())

    def request_mail(self, to: list[str], subject: str, body: str, files: tuple[str, ...]) -> Turn:
        self._require_visible()
        return self._errands.mail([email(a) for a in to], subject, body.strip(), files=files)

    def drop_question(self) -> None:
        """What Eva asked last is answered in a window instead."""
        self._commands.reset()

    def fail_job(self, job: Job, problem: ModelProblem) -> Turn | None:
        return self._assistant.fail(job, problem)

    def looked_up(self, wanted: Look, found: Live | None, problem: str = "") -> Turn | None:
        """An online look-up is over. None: it no longer counts."""
        return self._assistant.looked(wanted, found, problem)

    def request_source(self, link: str) -> Turn:
        """From a button: open the page an answer is from in the browser, once approved."""
        self._require_visible()
        browser = self._apps.browser("")
        if browser is None:
            return Turn("I can't find a web browser on this PC.")
        try:
            return self._request(self._pc.page(ADDRESS, link, browser))
        except PcProblem as refused:
            return Turn(str(refused))

    def place(self) -> str:
        """The owner's usual place, or ""."""
        return self._settings.place()

    def set_place(self, place: str) -> None:
        self._settings.set_place(place)
        self._live.forget()

    def job_counts(self, job: Job) -> bool:
        return self._assistant.current(job)

    def next_job(self) -> Job | None:
        """Housekeeping after an answer. Nothing of it is shown."""
        return self._assistant.housekeeping()

    @property
    def max_input(self) -> int:
        return self._assistant.max_input

    @property
    def model(self) -> str | None:
        return self._assistant.model

    @property
    def temporary(self) -> bool:
        return self._assistant.temporary

    # -- memory and workspaces ------------------------------------------------------------------

    def _require_visible(self) -> None:
        """Private text: closed while locked, until there is an owner, and while paused."""
        self._require_open()
        if self._controls.paused:
            raise LockedError

    @property
    def memory(self) -> MemoryService:
        return self._memory

    def save_memory(self, text: str, project: str = "") -> Memory:
        """The owner pressed Save. Private and temporary conversations save nothing. ``project``
        is the workspace the memory was offered for: it is saved there, whatever is open now."""
        if self._controls.private or self.temporary:
            raise MemoryRefusedError(
                "Nothing is saved in Private mode or a temporary conversation."
            )
        if project and project not in {w.id for w in self._workspaces.all()}:
            raise MemoryRefusedError("That workspace is closed to Eva, so nothing was saved.")
        return self._memory.add(text, project)

    @property
    def errands(self) -> Errands:
        return self._errands

    @property
    def contacts(self) -> ContactService:
        return self._contacts

    @property
    def planner(self) -> PlannerService:
        return self._planner

    @property
    def focus(self) -> FocusTimer:
        return self._focus

    @property
    def apps(self) -> AppService:
        return self._apps

    def _still_due(self) -> list[tuple[str, datetime]]:
        self._require_open()
        with self._store.transaction() as tx:
            items = tx.reminders_in_states([ReminderState.SCHEDULED])
        return sorted(((r.title, r.due_at_utc) for r in items), key=lambda pair: pair[1])

    def _missed(self) -> list[tuple[str, datetime]]:
        """Those of the last day that came while Eva wasn't running."""
        self._require_open()
        since = self._clock.now() - timedelta(days=1)
        with self._store.transaction() as tx:
            items = tx.reminders_in_states([ReminderState.MISSED])
        return sorted(
            ((r.title, r.due_at_utc) for r in items if r.due_at_utc >= since), key=lambda p: p[1]
        )

    def request_reminder(self, text: str, due: datetime) -> Turn:
        """From a button: a calendar entry's reminder, or an old one again. It still needs the
        owner's approval."""
        params: dict[str, JsonValue] = {
            "text": text, "due_at_utc": utc_iso(due), "zone": self._zone,
        }  # fmt: skip
        return self._request(ActionProposal("reminder.create", 1, params))

    def request_app(self, app_id: str) -> Turn:
        """From a button: open one program on the list, once it is approved."""
        self._require_visible()
        app = next((a for a in self._apps.all() if a.id == app_id), None)
        if app is None:
            return Turn("That program isn't on Eva's list any more.")
        return self._request(self._apps.proposal(app))

    def _request(self, proposal: ActionProposal) -> Turn:
        return Turn(LOCKED_REPLY) if self._controls.locked else self._commands.propose(proposal)

    # -- changing a workspace file --------------------------------------------------------------

    def request_file_change(self, workspace_id: str, path: str, old: str, new: str) -> Turn:
        """``old`` is the text the owner compared with. The approval shows every changed line."""
        self._require_visible()
        root = next((w.root for w in self._workspaces.all() if w.id == workspace_id), None)
        if root is None:
            return Turn("Eva has no access to that folder any more.")
        params: dict[str, JsonValue] = {
            "workspace_id": workspace_id, "folder": root, "path": path, "old": old, "new": new,
        }  # fmt: skip
        return self._request(ActionProposal("file.change", 1, params))

    def file_changes(self, workspace_id: str) -> list[FileChange]:
        """Changes that can still be undone, newest first: the last one of each file."""
        self._require_visible()
        with self._store.transaction() as tx:
            done = tx.requests_in_states([RequestState.COMPLETED])
        found: dict[str, FileChange] = {}
        for request in sorted(done, key=lambda r: r.closed_at or r.created_at, reverse=True):
            p = request.params
            if request.action_type == "file.change" and p["workspace_id"] == workspace_id:
                path = str(p["path"])
                change = FileChange(request.id, path, request.closed_at or request.created_at)
                found.setdefault(path, change)
        return list(found.values())

    def request_undo(self, change_id: str) -> Turn:
        """Put back what an approved change replaced. That is a change too, with its own approval;
        if the file was changed since, it is refused."""
        self._require_visible()
        request = self._approvals.get(change_id)
        if (
            request is None
            or request.action_type != "file.change"
            or request.state is not RequestState.COMPLETED
        ):
            return Turn("That change can't be undone any more.")
        p = request.params
        return self.request_file_change(
            str(p["workspace_id"]), str(p["path"]), str(p["new"]), str(p["old"])
        )

    @property
    def workspaces(self) -> WorkspaceService:
        return self._workspaces

    def remove_workspace(self, workspace_id: str) -> bool:
        attached = self._assistant.attached
        if attached is not None and attached.workspace_id == workspace_id:
            self._assistant.new_session()  # what was said may quote its files
        self._memory.delete_project(workspace_id)
        removed = self._workspaces.remove(workspace_id)
        if removed:
            self._forget_changes(workspace_id)
        return removed

    def _forget_changes(self, workspace_id: str) -> None:
        """A change can't be undone in a folder Eva may not use, so the texts of its files that
        were kept for that go too. Changes still waiting are canceled first."""
        ours = [s for s in RequestState if s is not RequestState.EXECUTING]
        with self._store.transaction() as tx:
            found = [
                r
                for r in tx.requests_in_states(ours)
                if r.action_type == "file.change" and r.params["workspace_id"] == workspace_id
            ]
        for request in found:
            self._approvals.cancel(request.id, "workspace_removed")
        with self._store.transaction() as tx:
            for request in found:
                tx.delete_request(request.id)

    def _forget_lost_changes(self) -> None:
        """A change that was still running when its workspace was removed."""
        ended = [s for s in RequestState if s is not RequestState.EXECUTING]
        with self._store.transaction() as tx:
            known = {w.id for w in WorkspaceService.read_all(tx)}
            for request in tx.requests_in_states(ended):
                if request.action_type == "file.change" and (
                    request.params["workspace_id"] not in known
                ):
                    tx.delete_request(request.id)

    def attach_file(self, workspace_id: str, path: str) -> Attachment:
        """The owner picked a file: the next messages are about it."""
        attachment = self._workspaces.attach(workspace_id, path, ATTACHMENT_CHARS)
        self._assistant.interrupt()
        self._assistant.attach(attachment)
        return attachment

    def file_opener(
        self, workspace_id: str, path: str, canceled: Callable[[], bool] = lambda: False
    ) -> Callable[[], Attachment]:
        """The same in two steps, for a file that takes a while: read it on another thread..."""
        return self._workspaces.opener(workspace_id, path, ATTACHMENT_CHARS, canceled)

    def error_finder(
        self, workspace_id: str, canceled: Callable[[], bool]
    ) -> Callable[[], tuple[float, str] | None]:
        return self._workspaces.latest_error(workspace_id, canceled)

    def file_opened(self, attachment: Attachment) -> None:
        """...and then use it, if its folder is still open to Eva."""
        self._workspaces.attached(attachment)
        self._assistant.interrupt()
        self._assistant.attach(attachment)

    def attach_screen(self, text: str) -> Attachment | None:
        """The owner picked a part of the screen and this stood in it: the next messages are about
        it. The picture is gone already, and the text stays in memory only. None: no text."""
        self._require_visible()
        if self._settings.get(SCREEN) is not True:
            raise SettingError("the screen is switched off")
        clean, removed = redact(text[: ATTACHMENT_CHARS * 4])
        if not clean.strip():
            return None
        short = clean[:ATTACHMENT_CHARS]
        attachment = Attachment(SCREEN_ID, SCREEN_NAME, short, removed, len(clean) > len(short))
        with self._store.transaction() as tx:
            self._recorder.record(tx, self._clock.now(), "security", action_type="screen.read")
        self._assistant.interrupt()
        self._assistant.attach(attachment)
        return attachment

    def read_event(self, text: str) -> Save | None:
        """A calendar entry typed as one line, like "dentist tomorrow at 5 pm"."""
        plan = planned(f"schedule {text}", self._clock.now(), self._zone)
        return plan if isinstance(plan, Save) and plan.at is not None else None

    def detach_file(self) -> None:
        self._assistant.attach(None)

    @property
    def attached(self) -> Attachment | None:
        return self._assistant.attached

    def pending(self) -> list[RequestView]:
        self._require_open()
        return [self._view(r) for r in self._approvals.pending()]

    def request_view(self, request_id: str) -> RequestView | None:
        self._require_open()
        request = self._approvals.get(request_id)
        return None if request is None else self._view(request)

    def approve(
        self, request_id: str, digest_seen: bytes, proof: Proof | None = None
    ) -> ApproveOutcome:
        ctx = self.context()
        evidence: bytes | None = None
        if not self.demo:
            try:
                evidence = self._identity.verify(proof, approval_of(request_id, digest_seen))
            except NotVerifiedError as refused:
                return ApproveOutcome(False, refused.code)
        decided = self._approvals.approve(request_id, digest_seen, ctx, evidence=evidence)
        if not decided.ok:
            return ApproveOutcome(False, decided.code)
        result = self._execution.execute(request_id, ctx)
        ok = result.state is RequestState.COMPLETED
        code = "completed" if ok else (result.error_code or result.state.value)
        return ApproveOutcome(ok, code, result.state, result.receipt_id)

    def deny(self, request_id: str) -> ApprovalResult:
        self._identity.cancel_request(request_id)
        return self._approvals.deny(request_id)

    def cancel_request(self, request_id: str, code: str = "closed") -> bool:
        """Cancel a request still waiting for approval (its window was closed). Allowed while
        locked: it only reduces what Eva may do."""
        self._identity.cancel_request(request_id)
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
        return self._commands.propose(ActionProposal("reminder.cancel", 1, params))

    # -- reminders ----------------------------------------------------------------------------

    def reminders(self) -> list[ReminderView]:
        self._require_open()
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
        self._require_open()
        return self._scheduler.dismiss(occurrence_id)

    # -- activity -----------------------------------------------------------------------------

    def activity(self, limit: int = 200) -> list[ActivityEntry]:
        self._require_open()
        return self._activity.entries(limit)

    def verify_history(self) -> ChainResult:
        self._require_open()
        return self._activity.verify()

    def delete_history(self, proof: Proof | None = None) -> int:
        self._require_open()
        self._authorize(DELETE_HISTORY, proof)
        return self._activity.delete_all()

    # -- controls -----------------------------------------------------------------------------

    def pause(self) -> int:
        """Block new requests and cancel everything waiting. Persists across restarts."""
        return self._take_away(lambda: self._controls.set_paused(True), "paused")

    def _take_away(self, switch: Callable[[], None], reason: str) -> int:
        """Pause, Lock and Lockdown: what waits is canceled even if the switch can't be saved."""
        self._identity.cancel_all()
        self._commands.reset()
        self._assistant.interrupt()
        try:
            switch()
        finally:
            canceled = self._approvals.cancel_all_pending(reason)
        return canceled

    def resume(self, proof: Proof | None = None) -> None:
        self._require_open()
        self._authorize(RESUME, proof)
        self._controls.set_paused(False)

    def lock(self, *, by_windows: bool = False) -> int:
        """``by_windows``: Windows locked, switched user or went to sleep. An Eva that is locked
        already only drops what was waiting, however often Windows says so. So does one without
        an owner: nothing private is open in it, and on a PC without Windows Hello nothing could
        ever end that lock."""

        def switch() -> None:
            if not (by_windows and (self._controls.locked or self.needs_setup)):
                self._controls.set_locked(True, by_windows=by_windows)

        return self._take_away(switch, "locked")

    @property
    def watched(self) -> bool:
        return self._controls.watched

    def set_watched(self, watched: bool) -> None:
        """Whether Windows tells Eva when it locks. While it doesn't, Eva can't close itself behind
        the owner, so it is locked and nothing can open it. Pause, Stop, Lock, Deny, setting up and
        the recovery code still work. When Windows agrees again Eva stays locked until the owner is
        verified; without an owner it goes back to restricted setup mode."""
        if watched == self.watched:
            return
        self._controls.set_watched(watched, lock=not self.needs_setup)  # first: this can't fail
        if watched:  # what a full disk kept from being canceled goes before anyone can open Eva
            self._approvals.cancel_all_pending("locked")
        else:
            self._take_away(lambda: None, "locked")
        self._record_security("session.watched" if watched else "session.not_watched")

    def unlock(self, proof: Proof | None = None) -> None:
        action = self.unlock_action()
        self._authorize(action, proof)
        if action is LEAVE_LOCKDOWN:
            self._controls.set_lockdown(False)
        else:
            self._controls.set_locked(False)

    @property
    def private(self) -> bool:
        return self._controls.private

    @property
    def lockdown(self) -> bool:
        return self._controls.lockdown

    def set_private(self, on: bool, proof: Proof | None = None) -> None:
        if not on:
            self._require_open()
            self._authorize(LEAVE_PRIVATE, proof)
        self._commands.reset()  # a question Eva still waits on may name something private
        self._controls.set_private(on)

    def start_lockdown(self) -> int:
        return self._take_away(lambda: self._controls.set_lockdown(True), "locked")

    def stop(self) -> int:
        self._identity.cancel_all()
        self._commands.reset()
        self._assistant.interrupt()
        return self._approvals.cancel_all_pending("owner_stop")

    def _on_control(self, kind: ControlKind) -> str:
        if kind is ControlKind.PAUSE:
            canceled = self.pause()
            extra = f" {_requests(canceled)} canceled." if canceled else ""
            return f"Eva is paused. New requests are blocked.{extra} Use Resume to continue."
        if kind is ControlKind.LOCK:
            self.lock()
            return "Eva is locked."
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
            approval_label=DEMO_APPROVAL_LABEL if self.demo else HELLO_APPROVAL_LABEL,
            demo=self.demo,
            said=done_text(request.params) if request.action_type == "pc.control" else "",
        )


def _requests(count: int) -> str:
    return "1 request" if count == 1 else f"{count} requests"


# Re-exported for the desktop UI, which may not import eva.core.services or eva.core.policy.
__all__ = [
    "BRIEFING",
    "BRIEFING_PARTS",
    "CLEAR_PERSONAL",
    "CONFIRM_CLOCK",
    "DEFAULT_HOTKEY",
    "DELETE_HISTORY",
    "DELETE_REMINDERS",
    "DELETE_VOICE",
    "DISPLAY_NAME_MAX",
    "ENROL_AGAIN",
    "FACTORY_RESET",
    "HELP_CLOSING",
    "HELP_COMMANDS",
    "HELP_INTRO",
    "HELP_TEXT",
    "HOTKEY_CHOICES",
    "LEAVE_PRIVATE",
    "LINES",
    "MAX_INPUT",
    "MICROPHONE",
    "NEW_RECOVERY_CODE",
    "OWNER_LEVEL",
    "OWNER_ONLY",
    "PROBLEM_TEXT",
    "RESUME",
    "RETENTION_CHOICES",
    "SCREEN",
    "SCREEN_ID",
    "SCREEN_NAME",
    "SOUND_EVENTS",
    "TEXT_SCALES",
    "THEMES",
    "ActivityEntry",
    "App",
    "AppError",
    "AppStartup",
    "ApproveOutcome",
    "Attachment",
    "Capability",
    "CapabilityState",
    "ChainResult",
    "ClearReport",
    "ClearStep",
    "CodeCheck",
    "Compose",
    "Contact",
    "ContactError",
    "ControlKind",
    "Delivered",
    "Deny",
    "EvaCore",
    "FileChange",
    "FileEntry",
    "Find",
    "FolderError",
    "HelloReply",
    "HelloStatus",
    "Help",
    "IdentityState",
    "Item",
    "Job",
    "Kind",
    "Language",
    "LanguageModel",
    "Launcher",
    "Live",
    "LiveError",
    "LockedError",
    "Look",
    "Match",
    "Memory",
    "MemoryRefusedError",
    "ModelError",
    "ModelInfo",
    "ModelProblem",
    "NotVerifiedError",
    "OwnerVerifier",
    "PlannerError",
    "Proof",
    "Protected",
    "Purpose",
    "ReminderView",
    "Reply",
    "RequestView",
    "RetentionPreview",
    "RetentionResult",
    "RetentionStatus",
    "Save",
    "SettingError",
    "SetupNeededError",
    "TickReport",
    "Turn",
    "Workspace",
    "add_app",
    "approval_of",
    "format_when",
    "from_file",
    "mail_accounts",
    "matching",
    "message_length",
    "open_folder",
    "save_voice",
    "setting_change",
    "told_text",
    "valid_hotkey",
]
