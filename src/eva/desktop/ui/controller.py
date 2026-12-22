"""DesktopController: the one object the views talk to. It calls EvaCore and emits Qt signals.

Views never call the core directly, and the controller never builds widgets.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QObject, Qt, QTimer, Signal

from eva.core.application import (
    ActivityEntry,
    ApproveOutcome,
    Capability,
    ChainResult,
    ClearReport,
    Delivered,
    EvaCore,
    LockedError,
    ReminderView,
    RequestView,
    RetentionPreview,
    RetentionResult,
    RetentionStatus,
    SettingError,
    Turn,
)
from eva.core.domain.models import JsonValue
from eva.desktop.ui.orb import OrbState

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
    "resource_changed": "The reminder changed before the cancel ran, so nothing was canceled.",
    "execution_error": "Something went wrong while doing that. Nothing was changed.",
}  # fmt: skip


@dataclass(frozen=True)
class ChatMessage:
    author: str  # "you" or "eva"
    text: str
    label: str | None = None
    done: bool = False  # Eva carried out something you approved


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

    def __init__(self, core: EvaCore, *, reduce_motion: bool | Callable[[], bool]) -> None:
        """``reduce_motion`` is what Windows asks for: a value, or a way to read it again. The
        owner's own choice in Settings comes first."""
        super().__init__()
        self._core = core
        self._windows_reduces = reduce_motion if callable(reduce_motion) else lambda: reduce_motion
        self.reduce_motion = self._motion_wanted()
        self.messages: list[ChatMessage] = []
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

    # -- lifecycle ------------------------------------------------------------------------

    def startup(self) -> None:
        report = self._core.startup()
        self._refresh_presence()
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

    def shutdown(self) -> None:
        """Stop every timer; call before the store closes."""
        self._running = False
        self._closed = True
        self._timer.stop()
        self._settle.stop()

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
        self.error_reported.emit()

    def _refresh_presence(self) -> None:
        if self._core.locked:
            self._set_presence(OrbState.LOCKED)
        elif self._core.paused:
            self._set_presence(OrbState.PAUSED)
        elif self.pending():
            self._set_presence(OrbState.WAITING)
        else:
            self._set_presence(OrbState.READY)

    # -- conversation ---------------------------------------------------------------------

    def send(self, text: str) -> Turn | None:
        text = text.strip()
        if not text:
            return None
        self.messages.append(ChatMessage("you", text))
        self._set_presence(OrbState.PROCESSING)
        turn = self._core.submit_text(text)
        self.messages.append(ChatMessage("eva", turn.reply_text, turn.label))
        self.conversation_changed.emit()
        if turn.control is not None:
            self.controls_changed.emit()
            self.approvals_changed.emit()
            self.activity_changed.emit()
        if turn.request is not None:
            self.approvals_changed.emit()
            self.activity_changed.emit()
            self.approval_requested.emit(turn.request.id)
        self._refresh_presence()
        return turn

    def new_conversation(self) -> None:
        """Start again: the core forgets any unanswered question and starts a new session, and
        the screen clears. Requests already waiting for approval stay in their windows."""
        self._core.new_conversation()
        self.messages.clear()
        self.conversation_changed.emit()
        self.conversation_reset.emit()
        self.touch()

    def _say(self, text: str, *, done: bool = False) -> None:
        self.messages.append(ChatMessage("eva", text, done=done))
        self.conversation_changed.emit()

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

    def approve(self, request_id: str, digest: bytes) -> ApproveOutcome:
        self._set_presence(OrbState.PROCESSING)
        view = self.request_view(request_id)
        outcome = self._core.approve(request_id, digest)
        if outcome.ok:
            self._say(_approved_text(view), done=True)
            self._set_presence(OrbState.SUCCESS)
            self._settle.start(SUCCESS_SETTLE_MS)
        else:
            self._say(_FAILURE_TEXT.get(outcome.code, "That request could not be completed."))
            self._set_presence(OrbState.ERROR)
            self._settle.start(ERROR_SETTLE_MS)
        self.approvals_changed.emit()
        self.reminders_changed.emit()
        self.activity_changed.emit()
        return outcome

    def cancel_request(self, request_id: str) -> bool:
        """The approval window was closed without a decision: cancel the request."""
        if not self._core.cancel_request(request_id, "closed"):
            return False
        self._say(
            "You closed the approval window, so the request was canceled. Nothing was changed."
        )
        self.approvals_changed.emit()
        self.activity_changed.emit()
        self._refresh_presence()
        return True

    def deny(self, request_id: str) -> bool:
        result = self._core.deny(request_id)
        if result.ok:
            self._say("Denied. Nothing was changed.")
        elif result.code == "expired":
            self._say("That request had already expired. Nothing was changed.")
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
        self._say(turn.reply_text)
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

    def delete_history(self) -> int | None:
        """None while locked: nothing was deleted."""
        try:
            removed = self._core.delete_history()
        except LockedError:
            return None
        self.activity_changed.emit()
        return removed

    def capabilities(self) -> tuple[Capability, ...]:
        return self._core.capabilities()

    def setting(self, key: str) -> JsonValue:
        return self._core.settings.get(key)

    def set_setting(self, key: str, value: JsonValue) -> bool:
        """Save a preference. False while locked or for a value Eva does not accept."""
        try:
            self._core.settings.set(key, value)
        except LockedError, SettingError:
            return False
        self.settings_changed.emit(key)
        if key.startswith("retention."):
            self.retention_changed.emit()
        return True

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

    # -- retention and deletion ------------------------------------------------------------

    def retention_status(self) -> RetentionStatus:
        return self._core.retention_status()

    def retention_preview(self) -> RetentionPreview | None:
        try:
            return self._core.retention_preview()
        except LockedError:
            return None

    def run_retention(self, *, confirm_clock: bool = False) -> RetentionResult | None:
        try:
            result = self._core.run_retention(confirm_clock=confirm_clock)
        except LockedError:
            return None
        self._after_data_change()
        return result

    def delete_reminder_history(self) -> int | None:
        """None while locked: nothing was deleted."""
        try:
            removed = self._core.delete_reminder_history()
        except LockedError:
            return None
        self._after_data_change()
        return removed

    def clear_personal_data(self) -> ClearReport | None:
        """None while locked. Screens are cleared even after a partial failure: whatever went
        must not stay on display."""
        try:
            report = self._core.clear_personal_data()
        except LockedError:
            return None
        self.messages.clear()
        self.conversation_changed.emit()
        self.conversation_reset.emit()
        self._after_data_change()
        self.data_deleted.emit()
        self.settings_changed.emit("*")
        return report

    def request_factory_reset(self) -> bool:
        """Cancel everything waiting and ask the app to close and remove Eva's files.
        False while locked."""
        try:
            self._core.begin_factory_reset()
        except LockedError:
            return False
        self._after_data_change()
        self.factory_reset_requested.emit()
        return True

    def _after_data_change(self) -> None:
        self.reminders_changed.emit()
        self.approvals_changed.emit()
        self.activity_changed.emit()
        self.retention_changed.emit()
        self._refresh_presence()

    # -- controls -------------------------------------------------------------------------

    def toggle_pause(self) -> None:
        if self._core.paused:
            try:
                self._core.resume()
            except LockedError:
                self._say("Eva is locked. Unlock it, then resume.")
                return
            self._say("Eva resumed. New requests are allowed again.")
        else:
            canceled = self._core.pause()
            suffix = (
                f" {canceled} pending request{'s' if canceled != 1 else ''} canceled."
                if canceled
                else ""
            )
            self._say(f"Eva is paused. New requests are blocked.{suffix}")
        self._after_control()

    def stop(self) -> None:
        canceled = self._core.stop()
        self._say(
            "Stopped. Nothing was waiting for approval."
            if not canceled
            else f"Stopped. {canceled} request{'s' if canceled != 1 else ''} canceled."
        )
        self._after_control()

    def lock(self) -> None:
        self._core.lock()
        self._after_control()

    def unlock(self) -> None:
        self._core.unlock()
        self._after_control()

    def _after_control(self) -> None:
        self.controls_changed.emit()
        self.approvals_changed.emit()
        self.activity_changed.emit()
        self._refresh_presence()


def _approved_text(view: RequestView | None) -> str:
    if view is None:
        return "Approved once. Done."
    rows = dict(view.rows)
    if view.action_type == "reminder.create":
        return f"Approved once. Reminder set for {rows.get('When', 'the chosen time')}."
    if view.action_type == "reminder.cancel":
        return "Approved once. The reminder was canceled."
    return "Approved once. Done."
