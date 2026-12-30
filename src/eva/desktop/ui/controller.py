"""DesktopController: the one object the views talk to. It calls EvaCore and emits Qt signals.

Views never call the core directly, and the controller never builds widgets.

Whatever needs the owner goes through ``with_owner``: it asks the core what to sign, asks
Windows Hello, and hands the answer back to the core, which decides. The answer comes later, so
those methods report through ``done(result, problem)``: a result, or None and what to tell the
owner. In a demo folder nothing is asked, and the result is also returned at once.
"""

from __future__ import annotations

import math
import secrets
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from PySide6.QtCore import QObject, Qt, QTimer, Signal

from eva.core.application import (
    CLEAR_PERSONAL,
    CONFIRM_CLOCK,
    DELETE_HISTORY,
    DELETE_REMINDERS,
    DELETE_VOICE,
    ENROL_AGAIN,
    FACTORY_RESET,
    LEAVE_PRIVATE,
    NEW_RECOVERY_CODE,
    OWNER_LEVEL,
    OWNER_ONLY,
    RESUME,
    SCREEN_ID,
    ActivityEntry,
    ApproveOutcome,
    Attachment,
    Capability,
    ChainResult,
    ClearReport,
    CodeCheck,
    Compose,
    ControlKind,
    Delivered,
    EvaCore,
    FileEntry,
    FolderError,
    HelloReply,
    HelloStatus,
    IdentityState,
    Job,
    LockedError,
    Memory,
    MemoryRefusedError,
    ModelProblem,
    NotVerifiedError,
    OwnerVerifier,
    Proof,
    Protected,
    ReminderView,
    Reply,
    RequestView,
    RetentionPreview,
    RetentionResult,
    RetentionStatus,
    Save,
    SettingError,
    SetupNeededError,
    Turn,
    Workspace,
    approval_of,
    format_when,
    open_folder,
    save_voice,
    setting_change,
)
from eva.core.domain.models import JsonValue, Origin
from eva.core.domain.states import RequestState
from eva.core.voice.claps import ClapSettings
from eva.core.voice.owner import OwnerFilter, Print, VoiceProfile
from eva.core.voice.session import Stage
from eva.core.voice.spoken import DONE
from eva.desktop.ui.ai_desk import AiDesk, LocalModel
from eva.desktop.ui.file_desk import FileDesk
from eva.desktop.ui.hands_free import HandsFree, HandsSettings
from eva.desktop.ui.orb import Look, Orb, OrbState
from eva.desktop.ui.screen_desk import ScreenDesk
from eva.desktop.ui.steps import StepRunner
from eva.desktop.ui.tools_desk import Ask, Found, ToolsDesk
from eva.desktop.ui.voice_desk import VoiceDesk, VoiceKit, VoiceSettings

FAST_TICK_MS = 1000  # while a request waits: countdowns and clock checks
IDLE_TICK_MS = 30_000  # otherwise; a precise wake-up covers the next reminder
SUCCESS_SETTLE_MS = 1500  # how long Done shows before Eva returns to Ready
ERROR_SETTLE_MS = 4000
IDLE_AFTER_MS = 120_000  # Ready dims to Idle after two quiet minutes

_FAILURE_TEXT = {
    "expired": "That request expired before it was approved. Nothing was changed.",
    "digest_mismatch": (
        "The request changed after it was shown, so it was canceled. Nothing was changed."
    ),
    "paused": "Eva is paused. Resume to approve requests.",
    "locked": "Eva is locked. Unlock it to approve requests.",
    "already_decided": "That request was already decided.",
    "not_pending": "That request is no longer waiting for approval.",
    "due_time_passed": (
        "The reminder time passed before approval, so nothing was created. "
        "Ask again with a new time."
    ),
    "resource_changed": "What it was about changed after you were asked, so nothing was done.",
    "outcome_unknown": (
        "That was started, but Eva can't tell how it ended. Look for yourself before you ask again."
    ),
    "file_unfinished": (
        "Windows didn't finish replacing that file. Its text is safe in a file beside it, in the "
        "same folder, whose name ends in .eva-old or .eva-tmp. Rename that file to get it back."
    ),
    "execution_error": "Something went wrong while doing that. Nothing was changed.",
    "not_verified": "Eva could not verify that it was you, so nothing was changed.",
    "not_confirmed": "Windows was asked, but it didn't happen as far as I can see.",
    "verification_expired": (
        "The Windows Hello answer came after the request expired. Nothing was changed."
    ),
    "setup_needed": "Set up Windows Hello before you approve requests.",
}  # fmt: skip

LOCKED_PROBLEM = "Eva is locked, so nothing was changed. Unlock it and try again."
SETUP_PROBLEM = "Set up Windows Hello first, so Eva can check that it is you."
# Why nothing happened, by the core's or Windows' answer. Each says what to do next.
_PROBLEMS = {
    "not_verified": "Eva could not verify that it was you, so nothing was changed. Try again.",
    "verification_expired": (
        "Windows Hello was answered too late, so nothing was changed. Try again."
    ),
    "expired": "That request expired. Nothing was changed.",
    "setup_needed": SETUP_PROBLEM,
    "recovery_needed": (
        "Eva's record of your Windows Hello is missing or was changed. Use your recovery code to "
        "set it up again."
    ),
    "bad_key": "This PC's Windows Hello uses a key that Eva can't check. Nothing was changed.",
    "no_recovery": "A demo folder has no recovery code.",
    "unwatched": (
        "Windows isn't telling Eva when it locks, so Eva stays locked for your safety. It keeps "
        "asking Windows and can be unlocked as soon as Windows answers."
    ),
    "enrol_expired": (
        "That took too long, so Eva has to check again that it is you. Close this window and "
        "start again."
    ),
    "enrol_ended": "Eva has to check again that it is you. Close this window and start again.",
    "enrol_interrupted": "Setting up was interrupted, so nothing was changed. Start again.",
    HelloStatus.CANCELED: "Windows Hello was canceled, so nothing was changed.",
    HelloStatus.NOT_FOUND: (
        "Windows no longer has the Hello key that Eva uses. This happens after a PIN reset or on "
        "another PC. Lock Eva, then use your recovery code to set up Windows Hello again."
    ),
    HelloStatus.UNAVAILABLE: (
        "Windows Hello is not available. Check Settings > Accounts > Sign-in options in Windows."
    ),
    HelloStatus.BLOCKED: (
        "Windows has blocked Hello for now, usually after several wrong PINs. Lock Windows, sign "
        "in with your PIN, and try again."
    ),
    HelloStatus.BUSY: (
        "Answer or cancel the Windows Hello prompt that is still open, then try again."
    ),
    HelloStatus.FAILED: "Windows Hello reported a problem, so nothing was changed. Try again.",
}
NO_CODE_PROBLEM = (
    "Windows no longer has the Hello key that Eva uses. This happens after a PIN reset or on "
    "another PC. There is no recovery code for this data either, so what is left is to start "
    "fresh: Eva's lock screen offers it."
)
FAILED_PROBLEM = "Something went wrong inside Eva, so this may not be done. Check, then try again."
REPLACED_NOTICE = (
    "Your new recovery code works now, and the old one no longer opens anything. If you don't "
    "have the new one on paper, replace it again in Privacy and security."
)
COPIES_LEFT = (
    " Eva could not delete a copy of your data from before an upgrade, and the old code may still "
    "open it. Delete it in Privacy and security."
)
MEMORY_SAVED = "Saved. You can change or delete it under Memory."
MEMORY_CLOSED = "Eva can't save that now. Unlock and resume it first."
WAITING = "waiting"  # approve(): Windows Hello is asking; the answer comes through ``done``
BUSY = "busy"  # approve(): another prompt is open; the request still waits
NOT_VERIFIED = "not_verified"  # approve(): no yes from Windows Hello; the request is canceled

type Done[T] = Callable[[T | None, str], None]


def _ignore(_result: object, _problem: str) -> None:
    pass


def problem_text(code: str) -> str:
    return _PROBLEMS.get(code, _PROBLEMS["not_verified"])


def failure_text(code: str) -> str:
    """Why an approval that was given did not end in the action."""
    return _FAILURE_TEXT.get(code, "That request could not be completed.")


ANSWER_STOPPED = "I stopped my last answer, because you opened a file."


@dataclass(frozen=True)
class ChatMessage:
    author: str  # "you" or "eva"
    text: str
    label: str | None = None
    done: bool = False  # Eva carried out something you approved
    memory: str | None = None  # a fact Eva saves only when the owner presses Save
    project: str = ""  # the workspace it would be saved for
    plan: Save | None = None  # a note, task or calendar entry, saved the same way
    found: tuple[Found, ...] = ()
    file: tuple[str, str] | None = None  # workspace and path of the file an answer was about
    link: str = ""  # the page an answer was looked up on
    compose: Compose | None = None  # a message that can be changed in a window of its own

    @property
    def plain(self) -> str:
        """For places without buttons."""
        return "\n".join([self.text, *(f.path for f in self.found)])


class DesktopController(QObject):
    conversation_changed = Signal()
    conversation_reset = Signal()  # a new conversation: unsent text goes too
    factory_reset_requested = Signal()  # the app closes, then removes Eva's files
    approvals_changed = Signal()
    reminders_changed = Signal()
    activity_changed = Signal()
    controls_changed = Signal()
    presence_changed = Signal(object)
    reminder_delivered = Signal(list)
    approval_requested = Signal(str)
    error_reported = Signal()
    settings_changed = Signal(str)  # the key that changed
    data_deleted = Signal()
    motion_changed = Signal()  # reduce_motion has a new value
    retention_changed = Signal()
    ticked = Signal()
    identity_changed = Signal()  # Windows Hello or the recovery code was set up or replaced
    asking_changed = Signal(bool)  # a Windows Hello prompt is open
    fresh_start_requested = Signal()  # the app closes, then sets its data folder aside
    resume_refused = Signal(str)  # why Eva is still paused
    answer_changed = Signal(str)  # what a model has written so far; "" when there is nothing
    note_changed = Signal(str)  # what a wait is for
    check_words = Signal(str)  # Eva isn't sure what it heard: the owner checks it before sending
    voice_problem = Signal(str)
    memory_changed = Signal()
    workspace_changed = Signal()
    owner_left = Signal()  # the owner left, or Eva can't know: drop whatever is open

    def __init__(
        self,
        core: EvaCore,
        *,
        reduce_motion: bool | Callable[[], bool],
        hello: OwnerVerifier | None = None,
        model: LocalModel | None = None,
        kit: VoiceKit | None = None,
        screen: ScreenDesk | None = None,
        online: Ask | None = None,
    ) -> None:
        """``reduce_motion`` is what Windows asks for: a value, or a way to read it again. The
        owner's own choice in Settings comes first."""
        super().__init__()
        self._core = core
        self._hello = hello
        self.prompt_window: Callable[[], int] = lambda: 0  # which window a prompt belongs to
        self.hide_from_capture: Callable[[int], object] = lambda _window: None
        self.autostart: StartsWithWindows | None = None  # None: not on this PC, or in a test
        self._windows_reduces = reduce_motion if callable(reduce_motion) else lambda: reduce_motion
        self.reduce_motion = self._motion_wanted()
        self.messages: list[ChatMessage] = []
        self.answer = ""  # what a model has written so far
        self.note = ""
        self._before_mute = (False, True, True)  # speech, sounds, speech in a conversation
        self.ai = AiDesk(model, self)
        self.ai.writing.connect(self._writing)
        self.ai.note.connect(self.show_note)
        self.files = FileDesk(self)
        self.tools = ToolsDesk(self, core, screen or ScreenDesk(None, None), online)
        self.tools.busy_changed.connect(self._refresh_presence)
        self.ticked.connect(self.tools.tick)
        self.voice = VoiceDesk(kit or VoiceKit(), self)
        self.voice.listening_changed.connect(self._listening)
        self.voice.interrupted.connect(self.interrupted)
        self.voice.speaking_changed.connect(lambda _on: self._refresh_presence())
        self.voice.understood.connect(self._understood)
        self.voice.problem.connect(self.voice_problem)
        self.hands = HandsFree(self.voice, self, self)
        self.hands.stage_changed.connect(self._hands_stage)
        self.steps = StepRunner(self)
        self.hands.problem.connect(self.voice_problem)
        self.settings_changed.connect(self._follow_settings)
        self._presence = OrbState.READY
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.tick)
        self._running = False
        self._closed = False
        self._failures = 0  # ticks failed in a row
        self._held = False
        for signal in (self.approvals_changed, self.reminders_changed, self.controls_changed):
            signal.connect(self._reschedule)
        self._settle = QTimer(self)
        self._settle.setSingleShot(True)
        self._settle.setInterval(SUCCESS_SETTLE_MS)
        self._settle.timeout.connect(self._refresh_presence)
        self.idle_timer = QTimer(self)
        self.idle_timer.setSingleShot(True)
        self.idle_timer.setTimerType(Qt.TimerType.VeryCoarseTimer)
        self.idle_timer.setInterval(IDLE_AFTER_MS)
        self.idle_timer.timeout.connect(self._go_idle)
        self._follow_settings("*")

    # -- lifecycle ------------------------------------------------------------------------

    def startup(self) -> None:
        report = self._core.startup()
        self._refresh_presence()
        if not (self._core.locked or self._core.paused):
            self.tools.look_for_programs()
        self._sync_hold()  # now, not at the first tick up to 30 seconds later
        cards = [*report.undismissed, *report.missed]
        if cards:
            self.reminder_delivered.emit(cards)

    def start_timer(self) -> None:
        self._running = True
        self._reschedule()

    def tick_soon(self) -> None:
        """The PC's clock was set: look at reminders, expiries and clean-up now."""
        if self._running:
            self._timer.setTimerType(Qt.TimerType.PreciseTimer)
            self._timer.start(0)

    def shutdown(self, *, goodbye: bool = False) -> None:
        """Stop every timer and every worker; call before the store closes."""
        self._running = False
        self._closed = True
        self._timer.stop()
        self._settle.stop()
        self.idle_timer.stop()
        self.steps.cancel()  # before the voice ends: the next step waits for that
        self.hands.close()
        self.voice.close(goodbye=goodbye)
        self.ai.close()
        self.files.close()
        self.tools.close()

    def next_interval_ms(self) -> int:
        return self._schedule()[0]

    def timer_type(self) -> Qt.TimerType:
        return self._schedule()[1]

    def timer_interval(self) -> int:
        return self._timer.interval()

    def _schedule(self) -> tuple[int, Qt.TimerType]:
        if self.pending():
            return FAST_TICK_MS, Qt.TimerType.CoarseTimer
        wake = self._core.next_wakeup()
        if wake is None:
            return IDLE_TICK_MS, Qt.TimerType.VeryCoarseTimer
        until = math.ceil((wake - self._core.now()).total_seconds() * 1000)
        if until >= IDLE_TICK_MS:
            return IDLE_TICK_MS, Qt.TimerType.VeryCoarseTimer
        return max(0, until), Qt.TimerType.PreciseTimer

    def _reschedule(self) -> None:
        if not self._running:
            return
        try:
            interval, kind = self._schedule()
        except Exception:
            # Keep ticking even when the schedule can't be read; the error still surfaces.
            self._timer.setTimerType(Qt.TimerType.CoarseTimer)
            self._timer.start(FAST_TICK_MS)
            raise
        if self._failures:
            # Whatever failed (a full disk, a damaged row) is still due: without a wait that
            # grows, the next tick would follow at once and fail again, at full speed.
            wait = min(FAST_TICK_MS * 2 ** min(self._failures - 1, 10), IDLE_TICK_MS)
            interval, kind = max(interval, wait), Qt.TimerType.CoarseTimer
        self._timer.setTimerType(kind)
        self._timer.start(interval)

    def tick(self) -> None:
        # The timer is single-shot: re-arm it even if this tick fails, or reminders and
        # expiries would stop until something else changed.
        try:
            self._tick()
        except Exception:
            self._failures += 1
            raise
        else:
            self._failures = 0
        finally:
            self._reschedule()

    def _tick(self) -> None:
        report = self._core.tick()
        if report.expired or report.clock_canceled:
            self.approvals_changed.emit()
            self.activity_changed.emit()
            self._refresh_presence()
        if report.delivered:
            self.reminders_changed.emit()
            self.activity_changed.emit()
            self.reminder_delivered.emit(list(report.delivered))
            if not self._core.paused:
                self.voice.chime("reminder")
        self._sync_hold()
        self.ticked.emit()

    def _sync_hold(self) -> None:
        held = self._core.retention_status().held
        if held != self._held:
            self._held = held
            self.retention_changed.emit()

    # -- motion ---------------------------------------------------------------------------

    def _motion_wanted(self) -> bool:
        choice = self._core.settings.get("ui.reduce_motion")
        return self._windows_reduces() if choice is None else bool(choice)

    def refresh_motion(self) -> None:
        """The owner's choice or the Windows setting may have changed."""
        if self._closed:  # asked for just before Eva closed its database
            return
        reduce = self._motion_wanted()
        if reduce != self.reduce_motion:
            self.reduce_motion = reduce
            self.motion_changed.emit()

    # -- the owner ------------------------------------------------------------------------

    def _ask(
        self, action: Protected, got: Callable[[Proof], None], failed: Callable[[str], None]
    ) -> None:
        """Ask Windows Hello about exactly this action. One of the two is called, once."""
        name = self._core.credential_name
        if self._hello is None:
            failed(HelloStatus.UNAVAILABLE)
            return
        if self._hello.busy:  # before a challenge is made: the open prompt may be for one
            failed(HelloStatus.BUSY)
            return
        try:
            challenge = self._core.ask_owner(action)
        except NotVerifiedError as refused:
            failed(refused.code)
            return

        def answered(reply: HelloReply) -> None:
            if self._closed:
                return  # Eva is shutting down; the database may be closed
            self.asking_changed.emit(False)
            if reply.status is HelloStatus.OK:
                got(Proof(challenge.id, reply.data))
            else:
                failed(reply.status)

        self.asking_changed.emit(True)
        self._hello.sign(name or "", challenge.message, self.prompt_window(), answered)

    def with_owner[T](
        self,
        action: Protected,
        work: Callable[[Proof | None], T],
        done: Done[T],
        *,
        while_locked: bool = False,
    ) -> T | None:
        def answered(proof: Proof) -> None:
            carry_out(proof)

        def carry_out(proof: Proof | None) -> T | None:
            try:
                result = work(proof)
            except SettingError:
                done(None, "Eva does not accept that value.")
            except SetupNeededError:
                done(None, SETUP_PROBLEM)
            except LockedError:
                done(None, LOCKED_PROBLEM)
            except NotVerifiedError as refused:
                done(None, self._problem(refused.code))
            except Exception:  # whoever asked must not wait for ever; the log gets the error
                done(None, FAILED_PROBLEM)
                raise
            else:
                done(result, "")
                return result
            return None

        if not self._core.needs_proof(action):
            return carry_out(None)
        if self._core.locked and not while_locked:  # don't ask for a PIN that can't help
            done(None, LOCKED_PROBLEM)
            return None
        self._ask(action, answered, lambda code: done(None, self._problem(code)))
        return None

    def _problem(self, code: str) -> str:
        if code == HelloStatus.NOT_FOUND and not self._core.has_recovery_code:
            return NO_CODE_PROBLEM
        return problem_text(code)

    @property
    def asking(self) -> bool:
        return self._hello is not None and self._hello.busy

    @property
    def demo(self) -> bool:
        return self._core.demo

    @property
    def identity(self) -> IdentityState:
        return self._core.identity

    @property
    def needs_setup(self) -> bool:
        return self._core.needs_setup

    def hello_available(self) -> bool:
        return self._hello is not None and self._hello.available()

    def enrol(self, done: Done[bool]) -> None:
        """Make a new Windows Hello credential for Eva and check that it signs. Windows asks
        twice: once to create it, once to prove it works. Only then does it replace the old."""
        hello = self._hello
        if hello is None or hello.busy:
            done(None, problem_text(HelloStatus.UNAVAILABLE if hello is None else HelloStatus.BUSY))
            return
        try:
            self._core.begin_enrolment()
        except NotVerifiedError as refused:
            done(None, problem_text(refused.code))
            return
        name = f"Eva.Owner.{secrets.token_hex(8)}"

        def failed(code: str) -> None:
            hello.forget(name)
            self.asking_changed.emit(False)
            done(None, problem_text(code))

        def created(reply: HelloReply) -> None:
            if self._closed:
                hello.forget(name)
                return
            if reply.status is not HelloStatus.OK:
                failed(reply.status)
                return
            try:
                challenge = self._core.enrolment_challenge(reply.data)
            except NotVerifiedError as refused:
                failed(refused.code)
                return

            def signed(answer: HelloReply) -> None:
                if self._closed:
                    hello.forget(name)
                    return
                if answer.status is not HelloStatus.OK:
                    failed(answer.status)
                    return
                try:
                    proof = Proof(challenge.id, answer.data)
                    old = self._core.finish_enrolment(name, reply.data, proof)
                except NotVerifiedError as refused:
                    failed(refused.code)
                    return
                except Exception:
                    # It may be saved all the same. Forgetting the key could then close the
                    # owner's data for good; a key that Eva doesn't use does no harm.
                    self.asking_changed.emit(False)
                    done(None, FAILED_PROBLEM)
                    raise
                if old is not None:
                    hello.forget(old)
                self.asking_changed.emit(False)
                done(True, "")  # first: what follows can fail, and the window must not wait on it
                self._after_unlock()

            hello.sign(name, challenge.message, self.prompt_window(), signed)

        self.asking_changed.emit(True)
        hello.create(name, self.prompt_window(), created)

    def allow_enrolment(self, done: Done[bool]) -> None:
        def allow(proof: Proof | None) -> bool:
            self._core.allow_enrolment(proof)
            return True

        self.with_owner(ENROL_AGAIN, allow, done)

    def end_enrolment(self) -> None:
        self._core.end_enrolment()

    @property
    def has_recovery_code(self) -> bool:
        return self._core.has_recovery_code

    def new_recovery_code(self) -> str | None:
        try:
            return self._core.new_recovery_code()
        except LockedError, NotVerifiedError:
            return None

    def recovery_code_copied(self, typed: str, code: str) -> bool:
        return self._core.recovery_code_copied(typed, code)

    def confirm_recovery_code(self, code: str, done: Done[bool]) -> None:
        """Needs Windows Hello, also for the first code."""

        def confirm(proof: Proof | None) -> bool:
            self._core.confirm_recovery_code(code, proof)
            self.identity_changed.emit()
            self.activity_changed.emit()
            return True

        self.with_owner(NEW_RECOVERY_CODE, confirm, done)

    def code_change_told(self) -> None:
        if self._core.code_change_untold:
            self._core.code_change_told()

    def tell_code_change(self) -> None:
        """A replaced code whose window could not say so any more: say it here."""
        if self._core.code_change_untold:
            self.say(REPLACED_NOTICE + (COPIES_LEFT if self._core.upgrade_copies() else ""))
            self._core.code_change_told()

    def use_recovery_code(self, code: str) -> CodeCheck:
        return self._core.use_recovery_code(code)

    def recovery_wait(self) -> int:
        return self._core.recovery_wait()

    def upgrade_copies(self) -> int:
        return self._core.upgrade_copies()

    def delete_upgrade_copies(self) -> bool:
        try:
            return self._core.delete_upgrade_copies()
        except LockedError:
            return False
        finally:
            self.identity_changed.emit()  # Home and Privacy mention them

    def request_fresh_start(self) -> None:
        """Cancel everything waiting, then ask the app to close and set its folder aside. This
        needs no proof, for an owner who has none left: it opens and deletes nothing."""
        self._core.stop()
        self._after_control()
        self.fresh_start_requested.emit()

    # -- state ----------------------------------------------------------------------------

    @property
    def presence(self) -> OrbState:
        return self._presence

    @property
    def paused(self) -> bool:
        return self._core.paused

    @property
    def locked(self) -> bool:
        return self._core.locked

    @property
    def core(self) -> EvaCore:
        return self._core

    def _set_presence(self, state: OrbState) -> None:
        if state is OrbState.READY:
            self.idle_timer.start()
        else:
            self.idle_timer.stop()
        if state is not self._presence:
            self._presence = state
            self.presence_changed.emit(state)

    def _go_idle(self) -> None:
        if self._presence is OrbState.READY:
            self._set_presence(OrbState.IDLE)

    def touch(self) -> None:
        """The owner is back (typing, clicking): an idle orb returns to Ready."""
        if self._presence is OrbState.IDLE:
            self._set_presence(OrbState.READY)
        elif self._presence is OrbState.READY:
            self.idle_timer.start()

    def report_error(self) -> None:
        """An unexpected error was logged: show the error state for a moment."""
        self._set_presence(OrbState.ERROR)
        self._settle.start(ERROR_SETTLE_MS)
        self.voice.chime("error")
        self.error_reported.emit()

    def _refresh_presence(self) -> None:
        if self._closed:
            return
        if self._core.locked:
            self._set_presence(OrbState.LOCKDOWN if self._core.lockdown else OrbState.LOCKED)
        elif self._core.paused:
            self._set_presence(OrbState.PAUSED)
        elif self.voice.listening or self.hands.stage is Stage.LISTENING:
            self._set_presence(OrbState.LISTENING)
        elif self.ai.busy or self.tools.busy:
            self._set_presence(OrbState.PROCESSING)
        elif self.voice.speaking:
            self._set_presence(OrbState.SPEAKING)
        elif self.pending():
            self._set_presence(OrbState.WAITING)
        else:
            self._set_presence(OrbState.READY)

    # -- conversation ---------------------------------------------------------------------

    def send(self, text: str, origin: Origin = Origin.LOCAL_UI) -> Turn | None:
        text = text.strip()
        if not text:
            return None
        self.interrupted()  # what was still to come or to be said about the steps before is shown
        self.hands.moved_on()
        self._drop_answer()  # a new message replaces the one still being answered
        self.voice.hush()
        self.messages.append(ChatMessage("you", text))
        self._set_presence(OrbState.PROCESSING)
        try:
            turn = self._core.submit_text(text, origin)
        except Exception:  # "pause" may have worked without being saved: show how things are
            self.conversation_changed.emit()
            self._after_control()
            raise
        if turn.steps:
            self.conversation_changed.emit()
            self.steps.start(turn.steps, origin)
            self._refresh_presence()
            return turn
        self.take(turn)
        return turn

    def take(self, turn: Turn, *, by_model: bool = False) -> None:
        """Show what came of a message, or let a model go on with it."""
        if turn.control is ControlKind.LOCK:
            self._silence()  # the core is locked already: the rest of what the Lock button does
            self._after_control()
            self.voice.chime("lock")
            return
        if turn.job is not None:
            self.conversation_changed.emit()
            self.ai.run(turn.job, self._model_done)
            self._refresh_presence()
            return
        if turn.forget:
            self.messages.clear()
            self.conversation_changed.emit()
        if turn.find is not None:
            self.conversation_changed.emit()
            self.tools.find(turn.find)
            return
        if turn.look is not None:
            self.conversation_changed.emit()
            self.tools.look_up(turn.look)
            return
        about = self.attached if by_model else None
        self.messages.append(
            ChatMessage(
                "eva",
                turn.reply_text,
                turn.label,
                memory=turn.memory,
                project=turn.project,
                plan=turn.plan,
                link=turn.link,
                compose=turn.compose,
                file=None
                if about is None or about.workspace_id == SCREEN_ID
                else (about.workspace_id, about.name),
            )
        )
        self.conversation_changed.emit()
        self.tools.focus_changed.emit()  # "focus for 25 minutes" may have been the message
        if turn.forget:
            self.workspace_changed.emit()
        if turn.control is not None:
            self._follow_controls()
            self.controls_changed.emit()
            self.approvals_changed.emit()
            self.activity_changed.emit()
        if turn.did or turn.failed:
            self.activity_changed.emit()
        if turn.request is not None:
            self.approvals_changed.emit()
            self.activity_changed.emit()
            self.voice.chime("confirm")
            self.approval_requested.emit(turn.request.id)
        self._aloud(turn.reply_text)
        self._refresh_presence()

    def _model_done(self, job: Job, reply: Reply | None, problem: ModelProblem | None) -> None:
        self._clear_answer()
        if reply is not None:
            turn = self._core.finish_job(job, reply)
        else:
            turn = self._core.fail_job(job, problem or ModelProblem.FAILED)
        if turn is not None:
            self.take(turn, by_model=True)
        self._refresh_presence()
        if turn is None or turn.job is None:
            self.steps.answered(reply is not None and turn is not None)
            self._tidy()

    def _tidy(self) -> None:
        """While nobody waits: a long conversation is shortened for the model."""
        job = self._core.next_job()
        if job is not None:
            self.ai.run(job, lambda j, reply, _p: self._tidied(j, reply))

    def _tidied(self, job: Job, reply: Reply | None) -> None:
        self._clear_answer()
        if reply is not None:
            self._core.finish_job(job, reply)
        self._refresh_presence()

    def _writing(self, text: str) -> None:
        self.answer = text
        self.answer_changed.emit(text)

    def show_note(self, text: str) -> None:
        self.note = text
        self.note_changed.emit(text)

    def _clear_answer(self) -> None:
        if self.answer:
            self._writing("")
        if self.note:
            self.show_note("")

    def helped(self) -> None:
        """The model is done with a text that isn't part of the conversation."""
        self._clear_answer()
        self._refresh_presence()

    def drop_question(self) -> None:
        self._core.drop_question()

    def _drop_answer(self) -> None:
        self.ai.cancel()
        self.tools.stop_finding()
        self._clear_answer()
        self.steps.dropped()

    def _aloud(self, text: str) -> None:
        """Say a reply, if the owner wants that or talks with Eva. In Private mode nothing is
        said."""
        if not self._core.private and not self.paused and not self.locked:
            self.voice.speak(text, trial=self.hands.active and self.hands.speaks)
        self.hands.follow()

    def new_conversation(self, *, temporary: bool = False) -> None:
        """Start again: the core forgets any unanswered question and starts a new session, and
        the screen clears. Requests already waiting for approval stay in their windows."""
        self.steps.cancel()
        self.hands.moved_on()
        self._drop_answer()
        self.tools.cancel()
        self.voice.hush()
        self._core.new_conversation(temporary=temporary)
        self.messages.clear()
        self.conversation_changed.emit()
        self.conversation_reset.emit()
        self.workspace_changed.emit()
        self.touch()

    @property
    def temporary(self) -> bool:
        return self._core.temporary

    # -- voice ------------------------------------------------------------------------------------

    def talk(self) -> bool:
        """Talk is held down."""
        if self.voice.kit.recogniser is not None:
            self.voice.kit.recogniser.expect(self.programs())
        return self.voice.listen()

    def _listening(self, on: bool) -> None:
        self.voice.chime("listen" if on else "listened")
        self._refresh_presence()

    def _understood(self, text: str, sure: bool) -> None:
        """Spoken words are a request like typed ones. They can never approve anything."""
        if not sure:
            self.check_words.emit(text)
            return
        self.voice.chime("recognised")
        self.send(text, Origin.LOCAL_VOICE)

    # What a conversation by voice needs (hands_free.Assistant).

    def hear(self, words: str) -> None:
        self.voice.chime("recognised")
        self.send(words, Origin.LOCAL_VOICE)

    def meant(self, words: str) -> Callable[[], str] | None:
        return self._core.meant(words)

    def programs(self) -> tuple[str, ...]:
        try:
            return () if self.locked else self._core.apps.names()
        except LockedError:
            return ()

    def converse(self) -> bool:
        """Start talking with Eva without the mouse or keyboard, or end it."""
        if self.hands.active:
            self.hands.end()
            return True
        return self.hands.activate()

    def stop_all(self) -> None:
        busy = self.busy or self.voice.speaking or bool(self.pending())
        self._silence()
        canceled = self._core.stop()
        if busy:
            done = f" {_requests(canceled)} canceled." if canceled else ""
            self.say(f"Stopped.{done}")
        self._after_control()

    def interrupted(self) -> None:
        """The owner breaks in while Eva speaks: shown, not said, because now they talk."""
        if where := self.steps.interrupt():
            self.messages.append(ChatMessage("eva", where))
            self.conversation_changed.emit()

    def refuse_pending(self) -> bool:
        waiting = self.pending()
        for view in waiting:
            self.deny(view.id)
        return bool(waiting)

    def microphone_off(self) -> None:
        self.set_setting("voice.microphone", False)

    @property
    def busy(self) -> bool:
        """Something is under way that isn't the owner's turn: an answer, a search, more steps."""
        steps = self.steps.running and not self.pending()
        return self.ai.busy or self.tools.busy or steps

    @property
    def awaiting_answer(self) -> bool:
        return self._core.awaiting_answer

    @property
    def awaiting_approval(self) -> bool:
        return bool(self.pending())

    @property
    def name_aloud(self) -> str:
        return "" if self._core.private else self.display_name() or ""

    @property
    def silent(self) -> bool:
        return self.muted or self._core.private

    def _hands_stage(self, stage: Stage) -> None:
        self._make_greeting_ready()
        self._refresh_presence()

    def _make_greeting_ready(self) -> None:
        waits = self.hands.stage is Stage.STANDBY
        if waits and not self.voice.speaking and self.hands.speaks:
            self.voice.make_ready([self.hands.greeting(), "Alright.", DONE])

    def _follow_controls(self) -> None:
        """Lock, Pause and Stop reach what can be heard, recorded or written before all else."""
        is_open = not (self._core.locked or self._core.paused)
        if not is_open:
            self.files.forget()
        self._set_owner_filter()  # first: nothing may be heard without it
        self.voice.set_open(is_open)
        if is_open:
            self.hands.sync()
            self.tools.look_for_programs()
        else:
            self.steps.cancel()
            self.hands.forget()
            self.tools.cancel()
            self._drop_answer()

    # -- the owner's voice ----------------------------------------------------------------------

    def _set_owner_filter(self) -> None:
        """Without a profile that can be read, the filter knows nobody rather than everybody."""
        if self.setting(OWNER_ONLY) is not True:
            self.voice.only = None
            return
        level = self.setting(OWNER_LEVEL)
        profile = None
        with suppress(LockedError, SetupNeededError):
            profile = self._core.voice_profile.profile()
        self.voice.only = OwnerFilter(
            self.voice.kit.speaker, profile, level if isinstance(level, int) else 5
        )

    @property
    def can_know_voice(self) -> bool:
        return self.voice.kit.speaker is not None

    def voice_made(self) -> datetime | None:
        """When the voice profile was made; None without one, or while Eva is closed."""
        try:
            return self._core.voice_profile.made()
        except LockedError, SetupNeededError:
            return None

    def save_voice(self, prints: tuple[Print, ...], done: Done[bool] = _ignore) -> None:
        """Keep the profile and answer only this voice from now on."""
        speaker = self.voice.kit.speaker
        if speaker is None:
            done(None, FAILED_PROBLEM)
            return
        profile = VoiceProfile(speaker.name, prints)

        def save(proof: Proof | None) -> bool:
            self._core.voice_profile.save(profile, proof)
            self._core.settings.set(OWNER_ONLY, True)
            self.settings_changed.emit(OWNER_ONLY)
            return True

        self.with_owner(save_voice(profile), save, done)

    def delete_voice(self, done: Done[bool] = _ignore) -> None:
        def delete(proof: Proof | None) -> bool:
            self._core.voice_profile.delete(proof)
            self.settings_changed.emit(OWNER_ONLY)
            return True

        self.with_owner(DELETE_VOICE, delete, done)

    def _silence(self) -> None:
        self.voice.silence()
        self.steps.cancel()
        self.tools.cancel()
        self._drop_answer()

    def _follow_settings(self, key: str) -> None:
        if key == "*" or key.startswith("core."):
            quality, glow = self.setting("core.quality"), self.setting("core.glow")
            Orb.set_look(
                Look(
                    quality if isinstance(quality, str) else "auto",
                    glow / 100 if isinstance(glow, int) else 1.0,
                    self.setting("core.saver") is True,
                )
            )
        if key == "*" or key.startswith(OWNER_ONLY):
            self._set_owner_filter()
        if key == "*" or key.startswith(("voice.", "sound.")):
            self.voice.configure(self._voice_settings())
            self.voice.set_open(not (self._core.locked or self._core.paused))
        if key == "*" or key.startswith(("voice.", "hands.")):
            self.hands.configure(self._hands_settings())
        if key == "*" or key.startswith((OWNER_ONLY, "voice.", "hands.", "profile.")):
            self._make_greeting_ready()
        if key == "ai.provider" and self.setting(key) == "off":
            self._drop_answer()
            self.ai.release()
            self.hands.follow()

    @property
    def muted(self) -> bool:
        """Nothing of Eva can be heard. In a conversation by voice it answers aloud by itself, so
        having only the other speech and the sounds off isn't that."""
        aloud = self.setting("hands.speak") is True and self.setting("voice.microphone") is True
        return not (aloud or any(self.setting(k) is True for k in ("voice.speak", "sound.on")))

    def toggle_mute(self) -> None:
        """Speech and sounds off, or back to how they were."""
        if self.muted:
            speak, sounds, aloud = self._before_mute
        else:
            self._before_mute = (
                self.setting("voice.speak") is True,
                self.setting("sound.on") is True,
                self.setting("hands.speak") is True,
            )
            speak = sounds = aloud = False
            self.voice.silence()
        self.set_setting("voice.speak", speak)
        self.set_setting("sound.on", sounds)
        self.set_setting("hands.speak", aloud)

    def _hands_settings(self) -> HandsSettings:
        def on(key: str) -> bool:
            return self.setting(f"hands.{key}") is True

        def number(key: str) -> int:
            value = self.setting(f"hands.{key}")
            return value if isinstance(value, int) else 0

        return HandsSettings(
            wake=on("wake"),
            clap=on("clap"),
            follow=on("follow"),
            speak=on("speak"),
            headphones=on("headphones"),
            silence=number("silence") / 1000,
            window=float(number("window")),
            claps=ClapSettings(number("clap_level"), number("clap_gap") / 1000),
            wake_level=number("wake_level"),
            wake_rest=float(number("wake_rest")),
            wake_sound=str(self.setting("hands.wake_sound")),
        )

    def _voice_settings(self) -> VoiceSettings:
        def text(key: str) -> str:
            value = self.setting(key)
            return value if isinstance(value, str) else ""

        def number(key: str) -> int:
            value = self.setting(key)
            return value if isinstance(value, int) else 0

        muted = self.setting("sound.muted")
        return VoiceSettings(
            microphone=self.setting("voice.microphone") is True,
            input=text("voice.input"),
            output=text("voice.output"),
            speak=self.setting("voice.speak") is True,
            voice=text("voice.name"),
            speed=number("voice.speed"),
            volume=number("voice.volume"),
            sounds=self.setting("sound.on") is True,
            sound_volume=number("sound.volume"),
            sound_set=text("sound.set"),
            start_set=text("sound.start_set"),
            language=text("voice.language"),
            muted=tuple(str(m) for m in muted) if isinstance(muted, list) else (),
        )

    # -- memory and workspaces ------------------------------------------------------------------

    def memories(self) -> list[Memory] | None:
        """None while they are closed: locked, paused or not set up."""
        try:
            return self._core.memory.all()
        except LockedError:
            return None

    def remember(self, text: str, project: str = "") -> tuple[bool, str]:
        """The owner pressed Save. What happened, in words. ``project``: the workspace it was
        offered for."""
        return self._change_memory(lambda: self._core.save_memory(text, project))

    def edit_memory(self, memory_id: str, text: str) -> tuple[bool, str]:
        return self._change_memory(lambda: self._core.memory.edit(memory_id, text))

    def _change_memory(self, change: Callable[[], object]) -> tuple[bool, str]:
        try:
            change()
        except SetupNeededError:
            return False, SETUP_PROBLEM
        except LockedError:
            return False, MEMORY_CLOSED
        except MemoryRefusedError as refused:
            return False, str(refused)
        self.memory_changed.emit()
        self.activity_changed.emit()
        return True, MEMORY_SAVED

    def delete_memory(self, memory_id: str | None) -> bool:
        """One, or all of them for None."""
        memory = self._core.memory
        try:
            if memory_id is None:
                memory.delete_all()
            else:
                memory.delete(memory_id)
        except LockedError:
            return False
        self.memory_changed.emit()
        self.activity_changed.emit()
        return True

    def workspaces(self) -> list[Workspace]:
        try:
            return self._core.workspaces.all()
        except LockedError:
            return []

    def add_workspace(self, path: str, done: Done[Workspace]) -> None:
        """Let Eva read one folder. Windows Hello names that folder."""
        try:
            root = self._core.workspaces.check(path)
        except FolderError as refused:
            done(None, str(refused))
            return
        except SetupNeededError:
            done(None, SETUP_PROBLEM)
            return
        except LockedError:
            done(None, LOCKED_PROBLEM)
            return
        refusal: list[str] = []

        def add(proof: Proof | None) -> Workspace | None:
            try:
                return self._core.workspaces.add(root, proof)
            except FolderError as refused:
                refusal.append(str(refused))
                return None

        def added(workspace: Workspace | None, problem: str) -> None:
            self.workspace_changed.emit()
            self.activity_changed.emit()
            done(workspace, refusal[0] if refusal else problem)

        self.with_owner(open_folder(root), add, added)

    def remove_workspace(self, workspace_id: str) -> bool:
        try:
            removed = self._core.remove_workspace(workspace_id)
        except LockedError:
            return False
        self.workspace_changed.emit()
        self.approvals_changed.emit()  # changes to its files went with it
        self.memory_changed.emit()
        self.activity_changed.emit()
        return removed

    def workspace_files(
        self, workspace_id: str, *, again: bool = False
    ) -> tuple[list[FileEntry], str] | None:
        """The files Eva may read, or why there are none. None while a thread is still looking;
        ``files.changed`` follows. ``again``: they may have changed since."""
        try:
            look = self._core.workspaces.look(workspace_id)
        except FolderError as refused:
            return [], str(refused)
        except LockedError:
            return [], LOCKED_PROBLEM
        found = self.files.found(workspace_id)
        if found is None or again:
            self.files.look(workspace_id, look)
        return found

    def attach(
        self, workspace_id: str, path: str, done: Callable[[str], None] = lambda _problem: None
    ) -> None:
        """The next messages are about this file, once a thread has read it. ``done`` gets why
        not, or ""."""

        def opened(attachment: Attachment | None, problem: str) -> None:
            if attachment is not None:
                try:
                    self._core.file_opened(attachment)
                except FolderError as refused:
                    problem = str(refused)
                except LockedError:
                    problem = LOCKED_PROBLEM
                else:
                    self.opened("")
            done(problem)

        self.tools.open_file(workspace_id, path, opened)

    def opened(self, said: str) -> None:
        """A file, or the text of a part of the screen, is what messages are about from now on."""
        busy = self.ai.busy
        self._drop_answer()
        if busy:
            self.say(ANSWER_STOPPED)
        if said:
            self.say(said)
        self.hands.follow()
        self._refresh_presence()
        self.workspace_changed.emit()
        self.activity_changed.emit()

    def detach(self) -> None:
        self._core.detach_file()
        self.workspace_changed.emit()

    @property
    def attached(self) -> Attachment | None:
        return None if self._core.locked or self._core.paused else self._core.attached

    def say(self, text: str, *, done: bool = False, found: tuple[Found, ...] = ()) -> None:
        self.messages.append(ChatMessage("eva", text, done=done, found=found))
        self.conversation_changed.emit()
        if self.hands.active:  # a conversation by voice hears how it went
            text = text.removeprefix("Approved once. ")
            self._aloud(f"{DONE} {text}" if done and not text.startswith(DONE) else text)

    # -- approvals ------------------------------------------------------------------------

    # While locked the core refuses private reads; views then show nothing private.
    def pending(self) -> list[RequestView]:
        try:
            return self._core.pending()
        except LockedError:
            return []

    def request_view(self, request_id: str) -> RequestView | None:
        try:
            return self._core.request_view(request_id)
        except LockedError:
            return None

    def approve(
        self,
        request_id: str,
        digest: bytes,
        done: Callable[[ApproveOutcome], None] = lambda _outcome: None,
    ) -> ApproveOutcome:
        """Approve one request. When Windows Hello has to ask first, the outcome is WAITING and
        the final one comes through ``done``; BUSY means nothing was asked and it still waits."""
        view = self.request_view(request_id)
        action = approval_of(request_id, digest)
        can_ask = not (self._core.locked or self._core.paused or self._core.needs_setup)
        if not (can_ask and self._core.needs_proof(action)):
            return self._decided(view, self._core.approve(request_id, digest))
        if self.asking:
            return ApproveOutcome(False, BUSY)
        settled: list[ApproveOutcome] = []  # Windows could not even ask: no need to wait
        waiting = False

        def finish(outcome: ApproveOutcome) -> None:
            if waiting:
                done(outcome)
            else:
                settled.append(outcome)

        def got(proof: Proof) -> None:
            if not self._still_pending(request_id):
                return  # denied, canceled or expired while Windows was asking
            finish(self._decided(view, self._core.approve(request_id, digest, proof)))

        def failed(code: str) -> None:
            if not self._still_pending(request_id):
                return
            self._core.cancel_request(request_id, "not_verified")
            self._refused(f"{self._problem(code)} The request was canceled.")
            finish(ApproveOutcome(False, NOT_VERIFIED))

        self._ask(action, got, failed)
        if settled:
            return settled[0]
        waiting = True
        return ApproveOutcome(False, WAITING)

    def _still_pending(self, request_id: str) -> bool:
        view = self.request_view(request_id)
        return view is not None and view.state is RequestState.PENDING_APPROVAL

    def _decided(self, view: RequestView | None, outcome: ApproveOutcome) -> ApproveOutcome:
        self._set_presence(OrbState.PROCESSING)
        if outcome.ok:
            self.say(_approved_text(view), done=True)
            self._set_presence(OrbState.SUCCESS)
            self._settle.start(SUCCESS_SETTLE_MS)
            self.voice.chime("success")
            self._approvals_moved()
        else:
            self._refused(failure_text(outcome.code))
        return outcome

    def _refused(self, text: str) -> None:
        self.say(text)
        self._set_presence(OrbState.ERROR)
        self._settle.start(ERROR_SETTLE_MS)
        self.voice.chime("error")
        self._approvals_moved()

    def _approvals_moved(self) -> None:
        self.approvals_changed.emit()
        self.reminders_changed.emit()
        self.activity_changed.emit()

    def cancel_request(self, request_id: str) -> bool:
        """The approval window was closed without a decision: cancel the request."""
        if not self._core.cancel_request(request_id, "closed"):
            return False
        self.say(
            "You closed the approval window, so the request was canceled. Nothing was changed."
        )
        self.approvals_changed.emit()
        self.activity_changed.emit()
        self._refresh_presence()
        return True

    def deny(self, request_id: str) -> bool:
        result = self._core.deny(request_id)
        if result.ok:
            self.say("Denied. Nothing was changed.")
        elif result.code == "expired":
            self.say("That request had already expired. Nothing was changed.")
        self.approvals_changed.emit()
        self.activity_changed.emit()
        self._refresh_presence()
        return result.ok

    # -- reminders ------------------------------------------------------------------------

    def reminders(self) -> list[ReminderView]:
        try:
            return self._core.reminders()
        except LockedError:
            return []

    def request_cancel_reminder(self, reminder_id: str) -> None:
        turn = self._core.request_cancel_reminder(reminder_id)
        self.say(turn.reply_text)
        self.approvals_changed.emit()
        self.activity_changed.emit()
        if turn.request is not None:
            self.approval_requested.emit(turn.request.id)
        self._refresh_presence()

    def dismiss(self, occurrence_id: str) -> None:
        try:
            self._core.dismiss(occurrence_id)
        except LockedError:
            return

    def undismissed_cards(self) -> list[Delivered]:
        return self._core.undismissed_cards()

    # -- activity, privacy, settings -------------------------------------------------------

    def activity(self, limit: int = 200) -> list[ActivityEntry]:
        try:
            return self._core.activity(limit)
        except LockedError:
            return []

    def verify_history(self) -> ChainResult | None:
        """None while locked."""
        try:
            return self._core.verify_history()
        except LockedError:
            return None

    def delete_history(self, done: Done[int] = _ignore) -> int | None:
        def delete(proof: Proof | None) -> int:
            removed = self._core.delete_history(proof)
            self.activity_changed.emit()
            return removed

        return self.with_owner(DELETE_HISTORY, delete, done)

    def capabilities(self) -> tuple[Capability, ...]:
        return self._core.capabilities()

    def setting(self, key: str) -> JsonValue:
        return self._core.settings.get(key)

    def set_setting(self, key: str, value: JsonValue, done: Done[bool] = _ignore) -> bool:
        """Save a preference. False while locked, for a value Eva does not accept, or while
        Windows Hello is still asking (then ``done`` reports)."""

        def save(proof: Proof | None) -> bool:
            self._core.settings.set(key, value, proof)
            self.settings_changed.emit(key)
            if key.startswith("retention."):
                self.retention_changed.emit()
            return True

        try:
            return bool(self.with_owner(setting_change(key, value), save, done))
        except SettingError:
            done(None, "Eva does not accept that value.")
            return False

    def now(self) -> datetime:
        return self._core.now()

    def when_text(self, at: datetime) -> str:
        """A moment in the owner's words, like "today at 5:00 PM"."""
        return format_when(at, self._core.zone, self._core.now())

    def display_name(self) -> str | None:
        try:
            return self._core.display_name()
        except LockedError:
            return None

    def set_display_name(self, name: str | None) -> bool:
        try:
            self._core.set_display_name(name)
        except LockedError, SettingError:
            return False
        self.settings_changed.emit("profile.display_name")
        return True

    def place(self) -> str | None:
        """The owner's usual place, for the weather. None while it is closed."""
        try:
            return self._core.place()
        except LockedError:
            return None

    def set_place(self, place: str) -> str:
        """What happened, in words."""
        try:
            self._core.set_place(place)
        except LockedError:
            return "Unlock and resume Eva first."
        except SettingError as refused:
            return str(refused)
        return "Saved." if place.strip() else "Removed."

    # -- retention and deletion ------------------------------------------------------------

    def retention_status(self) -> RetentionStatus:
        return self._core.retention_status()

    def retention_preview(self) -> RetentionPreview | None:
        try:
            return self._core.retention_preview()
        except LockedError:
            return None

    def run_retention(self) -> RetentionResult | None:
        """Clean up what is due anyway. None while locked."""
        try:
            result = self._core.run_retention()
        except LockedError:
            return None
        self._after_data_change()
        return result

    def confirm_clock(self, done: Done[RetentionResult] = _ignore) -> RetentionResult | None:
        def confirm(proof: Proof | None) -> RetentionResult:
            result = self._core.run_retention(confirm_clock=True, proof=proof)
            self._after_data_change()
            return result

        return self.with_owner(CONFIRM_CLOCK, confirm, done)

    def delete_reminder_history(self, done: Done[int] = _ignore) -> int | None:
        def delete(proof: Proof | None) -> int:
            removed = self._core.delete_reminder_history(proof)
            self._after_data_change()
            return removed

        return self.with_owner(DELETE_REMINDERS, delete, done)

    def clear_personal_data(self, done: Done[ClearReport] = _ignore) -> ClearReport | None:
        """Screens are cleared even after a partial failure: whatever went must not stay on
        display."""

        def clear(proof: Proof | None) -> ClearReport:
            report = self._core.clear_personal_data(proof)
            self.messages.clear()
            self.conversation_changed.emit()
            self.conversation_reset.emit()
            self._after_data_change()
            self.data_deleted.emit()
            self.settings_changed.emit("*")
            self.memory_changed.emit()
            self.workspace_changed.emit()
            return report

        return self.with_owner(CLEAR_PERSONAL, clear, done)

    def request_factory_reset(self, done: Done[bool] = _ignore) -> bool:
        """Cancel everything waiting and ask the app to close and remove Eva's files."""

        def begin(proof: Proof | None) -> bool:
            self._core.begin_factory_reset(proof)
            self._after_data_change()
            self.factory_reset_requested.emit()
            return True

        return bool(self.with_owner(FACTORY_RESET, begin, done))

    def _after_data_change(self) -> None:
        self.reminders_changed.emit()
        self.approvals_changed.emit()
        self.activity_changed.emit()
        self.retention_changed.emit()
        self._refresh_presence()

    # -- controls -------------------------------------------------------------------------

    def toggle_pause(self) -> None:
        if self._core.paused:
            self.with_owner(RESUME, self._core.resume, self._resumed)
            return
        self._silence()
        try:
            canceled = self._core.pause()
        except Exception:
            self._after_control()  # paused all the same, only not saved
            raise
        suffix = (
            f" {canceled} pending request{'s' if canceled != 1 else ''} canceled."
            if canceled
            else ""
        )
        self.say(f"Eva is paused. New requests are blocked.{suffix}")
        self._after_control()

    def _resumed(self, _result: None, problem: str) -> None:
        if self._core.paused:
            text = "Eva is locked. Unlock it, then resume." if self.locked else problem
            self.say(text)
            self.resume_refused.emit(text)
            return
        self.say("Eva resumed. New requests are allowed again.")
        self._after_control()

    def stop(self) -> None:
        busy = self.ai.busy or self.voice.speaking or self.voice.listening
        self._silence()
        canceled = self._core.stop()
        self.say(
            ("Stopped." if busy else "Stopped. Nothing was waiting for approval.")
            if not canceled
            else f"Stopped. {canceled} request{'s' if canceled != 1 else ''} canceled."
        )
        self._after_control()

    def lock(self) -> None:
        self._silence()
        try:
            self._core.lock()
        finally:  # locked even if that could not be saved, so the screen follows
            self._after_control()
        self.voice.chime("lock")

    def lock_with_windows(self) -> None:
        """Windows locked, switched user or went to sleep. With an owner Eva locks. Before there is
        one it goes back to restricted setup mode: a lock could only be ended by setting up
        Windows Hello, and nothing private is open. Either way nothing typed or said stays on
        show, also when the core has trouble."""
        if self._closed:
            return
        self._silence()
        try:
            self._core.lock(by_windows=True)
        finally:
            self._drop_open()
            self._after_control()

    @property
    def watched(self) -> bool:
        return self._core.watched

    def set_watched(self, watched: bool) -> None:
        """Windows refuses to report its lock screen, or does it again. The screen always follows
        the core, also when the change could not be written to the history."""
        if self._closed:
            return
        if not watched:
            self._silence()
        try:
            self._core.set_watched(watched)
        finally:
            if not watched:
                self._drop_open()
            self._after_control()

    def _drop_open(self) -> None:
        if self.needs_setup:  # also behind a lock the owner chose: set-up would show it again
            self.new_conversation()
        self.owner_left.emit()

    def unlock(self, done: Done[None] = _ignore) -> None:
        def unlock(proof: Proof | None) -> None:
            self._core.unlock(proof)
            self._after_unlock()
            self.voice.chime("unlock")

        self.with_owner(self._core.unlock_action(), unlock, done, while_locked=True)

    def _after_unlock(self) -> None:
        self.identity_changed.emit()
        self._after_control()
        if self.locked:  # set up while Windows doesn't report its lock screen
            return
        self.tell_code_change()
        wrong = self._core.take_recovery_warnings()
        if wrong:
            times = (
                "A wrong recovery code was" if wrong == 1 else f"{wrong} wrong recovery codes were"
            )
            self.say(
                f"{times} entered since you last unlocked Eva. If that wasn't you, someone else "
                "has been at this PC. Your data stayed closed."
            )
            self.activity_changed.emit()

    @property
    def private(self) -> bool:
        return self._core.private

    @property
    def lockdown(self) -> bool:
        return self._core.lockdown

    def set_private(self, on: bool, done: Done[None] = _ignore) -> None:
        def change(proof: Proof | None) -> None:
            self._silence()
            try:
                self._core.set_private(on, proof)
            finally:
                if on:  # what was said so far may name reminders
                    self.new_conversation()
                self._after_control()
                self.reminders_changed.emit()
                self.settings_changed.emit("profile.display_name")

        if on:  # never needs the owner: it only hides more
            change(None)
            done(None, "")
            return
        self.with_owner(LEAVE_PRIVATE, change, done)

    def start_lockdown(self) -> None:
        self._silence()
        try:
            self._core.start_lockdown()
        finally:
            self._after_control()

    def _after_control(self) -> None:
        self._follow_controls()
        if self._core.locked:
            self.ai.release()
        self.controls_changed.emit()
        self.approvals_changed.emit()
        self.activity_changed.emit()
        self._refresh_presence()


class StartsWithWindows(Protocol):
    def is_on(self) -> bool: ...
    def set(self, on: bool) -> bool: ...


def _requests(count: int) -> str:
    return f"{count} request{'s' if count != 1 else ''}"


def _approved_text(view: RequestView | None) -> str:
    if view is None:
        return "Approved once. Done."
    rows = dict(view.rows)
    if view.action_type == "reminder.create":
        return f"Approved once. Reminder set for {rows.get('When', 'the chosen time')}."
    if view.action_type == "reminder.cancel":
        return "Approved once. The reminder was canceled."
    if view.action_type == "app.open":
        return f"Approved once. {rows.get('Program', 'The program')} is starting."
    if view.action_type == "web.open":
        site, browser = rows.get("Website", "The page"), rows.get("Browser", "your browser")
        if words := rows.get("Search for"):
            return f"Approved once. Searching {site} for {words} in {browser}."
        return f"Approved once. {site} is opening in {browser}."
    if view.action_type == "pc.control":
        return f"Approved once. {view.said}" if view.said else "Approved once. Done."
    if view.action_type == "file.change":
        name = rows.get("File", "The file")
        return f"Approved once. {name} was changed. You can undo it under Workspaces."
    return "Approved once. Done."
