"""Privacy and security: what protects your data, what Eva can use, how long it keeps things,
and how to delete them. Every deletion asks first."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from eva.core.application import (
    RETENTION_CHOICES,
    CapabilityState,
    ClearReport,
    IdentityState,
    RetentionPreview,
    RetentionResult,
)
from eva.desktop.ui.controller import LOCKED_PROBLEM, DesktopController
from eva.desktop.ui.dialogs import Confirmation, ask_confirmation
from eva.desktop.ui.pages.layout import PageColumn
from eva.desktop.ui.widgets import (
    Banner,
    IconButton,
    IconLabel,
    Panel,
    SettingRow,
    Toggle,
    button,
    clear_layout,
    full_height_figures,
    label,
    restyle,
    wrapped,
)

LOCK_TEXT = (
    "Hides Eva's content and refuses private actions until you unlock. Eva also locks when Windows "
    "locks, switches user or goes to sleep."
)
LOCK_BEFORE_SETUP = (
    "Hides Eva's content and refuses private actions. Only setting up Windows Hello ends it, so "
    "don't lock Eva if you can't do that on this PC."
)
COPIES_TEXT = (
    "The earlier version of Eva opens this copy without Windows Hello. Eva deletes it after 7 days."
)
DELETE_COPIES = Confirmation(
    "Delete the copy from before the upgrade?",
    "You can't go back to the earlier version of Eva with your data afterwards. Your reminders and "
    "settings in this version stay. This cannot be undone.",
    "Delete the copy",
)
HELLO_LIMITS = (
    "Windows Hello stops someone at your unlocked PC from approving, unlocking or resuming in "
    "Eva. It can't stop a harmful program that already runs under your Windows account: Windows "
    "opens Eva's encryption key for that program without asking for Hello."
)
DEMO_NOTE = "Demo: synthetic data only, no real authentication. Anyone can approve and unlock."
HELLO_STATE = {
    IdentityState.DEMO: ("Demo", "warning"),
    IdentityState.NOT_SET_UP: ("Not set up", "warning"),
    IdentityState.UNFINISHED: ("On", "success"),
    IdentityState.READY: ("On", "success"),
    IdentityState.DAMAGED: ("Needs recovery", "error"),
}
STATE_TEXT = {
    CapabilityState.ON: "On",
    CapabilityState.DEMO: "Demo",
    CapabilityState.OFF: "Off",
    CapabilityState.UNAVAILABLE: "Not available in this build",
}
STATE_TONE = {
    CapabilityState.ON: "success",
    CapabilityState.DEMO: "warning",
    CapabilityState.OFF: None,
    CapabilityState.UNAVAILABLE: None,
}
INTRO = (
    "Everything Eva keeps stays on this PC. If you switch on an AI model, Eva talks to it on this "
    "PC only. A web search or a WhatsApp chat leaves this PC through your browser, and only after "
    "you approve it."
)
PROTECTIONS = (
    ("shield_check", "Approval before action",
     "Eva asks in its own window before it does anything. Each approval works once, for exactly "
     "what it showed, and expires after two minutes.", "Required", "success"),
    ("key", "Encryption on this PC",
     "Reminders, request details, your name, what Eva remembers and your workspaces are encrypted "
     "with a key that your Windows account protects.", "On", "success"),
    ("no_network", "Internet",
     "Eva doesn't connect to it unless you let it look things up online, under Settings. Then it "
     "asks one public service, only when you ask for something like the weather. Web pages open "
     "in your browser, after you approve the exact address.",
     "Your choice", None),
    ("microphone", "Microphone",
     "Off until you switch it on. The wake phrase and two claps need it open in the background; "
     "both are off until you choose them under Settings, Hands-free. Sound is handled on this PC, "
     "never saved, and the microphone closes when Eva pauses or locks, or Windows does.",
     "Your choice", None),
    ("history", "Conversation",
     "Kept only until you close Eva or start a new conversation. It is never saved.",
     "This session", None),
)  # fmt: skip
RETENTION_LABELS = {
    "reminders_done": ("Shown reminders", "Reminders that were shown and dismissed"),
    "reminders_canceled": ("Canceled reminders", "Reminders you canceled"),
    "requests_closed": ("Closed requests", "Requests that expired, were denied or canceled"),
    "requests_completed": ("Completed requests", "Requests you approved that finished"),
    "activity": ("Activity history", "The record of what happened and when"),
}
PREVIEW_NAMES = {
    "reminders_done": ("shown reminder", "shown reminders"),
    "reminders_canceled": ("canceled reminder", "canceled reminders"),
    "requests_closed": ("closed request", "closed requests"),
    "requests_completed": ("completed request", "completed requests"),
    "activity": ("activity entry", "activity entries"),
}
DELETE_REMINDERS = Confirmation(
    "Delete reminder history?",
    "Shown and canceled reminders and finished requests are removed. Scheduled reminders "
    "stay. This cannot be undone.",
    "Delete reminder history",
)
CLEAR_PERSONAL = Confirmation(
    "Clear personal data?",
    "Eva removes every reminder and request, your name, what it remembers, its workspaces (not the "
    "folders themselves), the activity history and the copies "
    "kept from before upgrades. Your settings, such as the theme and shortcut, stay, and so "
    "does the encryption key, so Eva keeps working. This cannot be undone.",
    "Clear personal data",
    typed_word="clear",
)
LOCKDOWN = Confirmation(
    "Start Lockdown?",
    "Eva locks now, cancels every request that waits and switches quick ask off. It stays that "
    "way, also after a restart, until you end it on the lock screen. Reminders still arrive, "
    "without their text.",
    "Start Lockdown",
)
LOCKDOWN_BEFORE_SETUP = replace(
    LOCKDOWN,
    text="Eva locks now and switches quick ask off, also after a restart. Windows Hello is not set "
    "up yet, and only setting up Windows Hello ends it, so don't start it if you can't do that on "
    "this PC.",
)
FACTORY_RESET = Confirmation(
    "Factory reset Eva?",
    "Eva will close, then remove everything it keeps in its data folder: your reminders, "
    "requests, name and activity history, all settings, the encryption key, the logs and the "
    "backups kept from before upgrades. Other files in that folder are left alone. The next "
    "time you start Eva, it sets up again like a new install. This cannot be undone.",
    "Reset and close Eva",
    typed_word="reset",
)
LOCKED_RESULT = LOCKED_PROBLEM
# What each step of Clear personal data covers, in words. "verify" has its own sentence: the
# check can also fail because it could not read the data.
CLEAR_PARTS = {
    "requests": "requests waiting for approval",
    "records": "reminders, requests, your name and activity history",
    "compact": "old copies inside the database file",
    "backups": "copies kept from before upgrades",
}
HELD_RESULT = "Clean-up is on hold until you confirm the date, so nothing was removed."


def clear_result_text(report: ClearReport) -> str:
    if report.complete:
        return "Personal data cleared."
    parts = "; ".join(CLEAR_PARTS[name] for name in report.failed if name != "verify")
    if not parts:
        return (
            "Eva could not confirm that all personal data was removed. Try again. If this keeps "
            "happening, use Factory reset."
        )
    return (
        f"Some personal data was not removed: {parts}. Close other programs that may be "
        "using Eva's data folder, then try again."
    )


def preview_text(preview: RetentionPreview | None) -> str:
    if preview is None:
        return ""
    parts = [
        f"{count} {PREVIEW_NAMES[key][count != 1]}"
        for key, count in preview.counts.items()
        if count
    ]
    if not parts:
        return "Nothing is old enough to remove right now."
    return "Cleaning up now would remove " + ", ".join(parts) + "."


def days_text(days: int) -> str:
    if days % 365 == 0:
        return "1 year" if days == 365 else f"{days // 365} years"
    return f"{days} days"


class PrivacyPage(QWidget):
    setup_requested = Signal()
    code_requested = Signal()

    def __init__(self, controller: DesktopController) -> None:
        super().__init__()
        self._controller = controller
        self.ask: Callable[[Confirmation], bool] = lambda c: ask_confirmation(self, c)
        page = PageColumn(self)
        page.add(wrapped(INTRO, role="muted"))

        page.section("Checking that it is you")
        owner = Panel()
        self.hello_button = button("Set up Windows Hello")
        self.hello_button.clicked.connect(self._hello)
        self.hello_state = label("")
        self.hello_row = SettingRow("Windows Hello", "", _pair(self.hello_state, self.hello_button))
        owner.add_row(self.hello_row)
        self.code_button = button("Replace code")
        self.code_button.clicked.connect(self.code_requested)
        self.code_state = label("")
        self.code_row = SettingRow("Recovery code", "", _pair(self.code_state, self.code_button))
        owner.add_row(self.code_row)
        self.copies_button = button("Delete the copy", kind="danger")
        self.copies_button.clicked.connect(self._delete_copies)
        self.copies_row = SettingRow(
            "Copy from before the upgrade", COPIES_TEXT, self.copies_button
        )
        owner.add_row(self.copies_row)
        page.add(owner)
        self.owner_result = wrapped("", tone="error")
        self.owner_result.setAccessibleDescription("Windows Hello result")
        self.owner_result.hide()
        page.add(self.owner_result)
        page.add(wrapped(DEMO_NOTE if controller.demo else HELLO_LIMITS, role="small"))

        page.section("Protections")
        protections = Panel()
        for icon_name, title, detail, state, tone in PROTECTIONS:
            protections.add_row(_status_row(icon_name, title, detail, state, tone))
        page.add(protections)

        page.section("What Eva can use")
        capabilities = QWidget()
        self._capabilities = QVBoxLayout(capabilities)
        self._capabilities.setContentsMargins(0, 0, 0, 0)
        page.add(capabilities)

        page.section("Controls")
        controls = Panel()
        self.pause_button = button("Pause everything", kind="warning")
        self.lock_button = button("Lock Eva", name="Lock Eva")
        self.pause_button.clicked.connect(controller.toggle_pause)
        self.lock_button.clicked.connect(controller.lock)
        controls.add_row(
            SettingRow(
                "Pause everything",
                "Cancels every request waiting for approval, blocks new ones and hides reminder "
                "text until you resume.",
                self.pause_button,
            )
        )
        self.lock_row = controls.add_row(SettingRow("Lock", LOCK_TEXT, self.lock_button))
        self.private_toggle = Toggle("Private mode")
        self.private_toggle.toggled.connect(self._private)
        controls.add_row(
            SettingRow(
                "Private mode",
                "Starts a new conversation, and leaves reminder text out of notices and your name "
                "out of the greeting, for when others can see your screen. What you type stays on "
                "Home, and Reminders still shows everything.",
                self.private_toggle,
            )
        )
        self.lockdown_button = button("Start Lockdown", kind="warning")
        self.lockdown_button.clicked.connect(self._lockdown)
        controls.add_row(
            SettingRow(
                "Lockdown",
                "Locks Eva, cancels everything that waits and switches quick ask off, also after a "
                "restart, until you end it.",
                self.lockdown_button,
            )
        )
        page.add(controls)

        page.section("Automatic clean-up")
        self.hold_banner = Banner("warning", title="Automatic clean-up is on hold")
        self.confirm_clock_button = button("The date is right", kind="primary")
        self.confirm_clock_button.setAccessibleName("Confirm the date is right and clean up")
        self.confirm_clock_button.clicked.connect(self._confirm_clock)
        self.hold_banner.add_action(self.confirm_clock_button)
        page.add(self.hold_banner)
        retention = Panel()
        self.retention_boxes: dict[str, QComboBox] = {}
        for key, (choices, _default) in RETENTION_CHOICES.items():
            title, detail = RETENTION_LABELS[key]
            box = QComboBox()
            full_height_figures(box)
            box.setAccessibleName(f"Keep {title.lower()} for")
            for days in choices:
                box.addItem(days_text(days), days)
            box.currentIndexChanged.connect(lambda _i, k=key, b=box: self._retention(k, b))
            self.retention_boxes[key] = box
            retention.add_row(SettingRow(title, detail, box))
        retention.add_row(
            SettingRow(
                "Scheduled reminders",
                "Kept until they are shown or you cancel them. Never removed by clean-up.",
                label("Kept", role="small"),
            )
        )
        page.add(retention)
        preview_row = QWidget()
        preview_box = QHBoxLayout(preview_row)
        preview_box.setContentsMargins(4, 0, 0, 0)
        self.preview_label = wrapped("", role="small")
        self.preview_label.setAccessibleDescription("Clean-up preview")
        self.clean_button = button("Clean up now", name="Clean up old data now")
        self.clean_button.clicked.connect(self._clean_now)
        preview_box.addWidget(self.preview_label, 1)
        preview_box.addWidget(self.clean_button)
        page.add(preview_row)

        page.section("Delete data")
        deletion = Panel()
        self.delete_reminders_button = IconButton(
            "trash", "Delete reminder history", text="Delete", kind="danger", role="error"
        )
        self.delete_reminders_button.setAccessibleName("Delete reminder history")
        self.delete_reminders_button.clicked.connect(self._delete_reminders)
        self.clear_button = IconButton(
            "trash", "Clear personal data", text="Clear", kind="danger", role="error"
        )
        self.clear_button.setAccessibleName("Clear personal data")
        self.clear_button.clicked.connect(self._clear_personal)
        self.factory_reset_button = IconButton(
            "trash", "Factory reset Eva", text="Reset Eva", kind="danger", role="error"
        )
        self.factory_reset_button.setAccessibleName("Factory reset Eva")
        self.factory_reset_button.clicked.connect(self._factory_reset)
        deletion.add_row(
            SettingRow(
                "Reminder history",
                "Shown and canceled reminders and finished requests. Scheduled reminders stay.",
                self.delete_reminders_button,
            )
        )
        deletion.add_row(
            SettingRow(
                "Personal data",
                "Reminders, requests, your name, the activity history and the copies kept from "
                "before upgrades. Your settings stay.",
                self.clear_button,
            )
        )
        deletion.add_row(
            SettingRow(
                "Factory reset",
                "Everything Eva keeps, including its settings and encryption key. Eva closes "
                "and starts like a new install next time.",
                self.factory_reset_button,
            )
        )
        page.add(deletion)
        self.result_label = wrapped("", role="small")
        self.result_label.setAccessibleDescription("Deletion result")
        page.add(self.result_label)
        page.finish()

        controller.controls_changed.connect(self._sync)
        controller.identity_changed.connect(self._sync_owner)
        controller.asking_changed.connect(self._asking)
        controller.retention_changed.connect(self.refresh)
        controller.reminders_changed.connect(self.refresh)
        controller.activity_changed.connect(self.refresh)
        controller.settings_changed.connect(self._settings_changed)
        self._sync()
        self._sync_owner()
        self.refresh()

    # -- refresh ----------------------------------------------------------------------------

    def refresh(self) -> None:
        self._load_periods()
        self._show_copies()  # clean-up removes them too
        self.preview_label.setText(preview_text(self._controller.retention_preview()))
        status = self._controller.retention_status()
        self.hold_banner.setVisible(status.held)
        if status.held:
            if status.reason == "clock_jump":
                text = (
                    "The PC's clock jumped forward while Eva was running. Check the date and "
                    "time in Windows; if they are right, confirm so clean-up can continue."
                )
            else:
                text = (
                    f"The clock is {status.gap_days} days past Eva's last clean-up. If Eva was "
                    "closed that long and the date is right, confirm so clean-up can continue. "
                    "If the date is wrong, correct it in Windows first."
                )
            self.hold_banner.set_text(text)

    def _load_periods(self) -> None:
        for key, box in self.retention_boxes.items():
            value = self._controller.setting(f"retention.{key}")
            days = value if isinstance(value, int) else RETENTION_CHOICES[key][1]
            box.blockSignals(True)
            box.setCurrentIndex(max(0, box.findData(days)))
            box.blockSignals(False)

    def _settings_changed(self, key: str) -> None:
        if key == "*" or key.startswith("retention."):
            self.refresh()

    def _sync(self) -> None:
        paused = self._controller.paused
        self.pause_button.setText("Resume" if paused else "Pause everything")
        self.pause_button.setAccessibleName("Resume Eva" if paused else "Pause everything")
        self.private_toggle.blockSignals(True)
        self.private_toggle.setChecked(self._controller.private)
        self.private_toggle.blockSignals(False)
        self.private_toggle.update()

    def _sync_owner(self) -> None:
        state, since = self._controller.identity, self._controller.core.owner_since
        text, tone = HELLO_STATE[state]
        _show_state(self.hello_state, text, tone)
        if state is IdentityState.DEMO:
            detail = "Not used in a demo folder. A normal folder asks for it before every approval."
        elif state is IdentityState.NOT_SET_UP:
            detail = "Until it is set up, Eva keeps your reminders and history closed."
        else:
            zone = ZoneInfo(self._controller.core.zone)
            when = "" if since is None else f" Set up on {_day(since.astimezone(zone))}."
            detail = f"Asked before every approval, unlock and security change.{when}"
        self.hello_row.detail_label.setText(detail)
        self.hello_row.detail_label.show()
        self.hello_button.setVisible(state is not IdentityState.DEMO)
        self.hello_button.setText(
            "Set up Windows Hello" if state is IdentityState.NOT_SET_UP else "Set up again"
        )
        ready = state is IdentityState.READY
        _show_state(self.code_state, "On" if ready else "None", "success" if ready else "warning")
        self.code_row.detail_label.setText(
            "The only way back to your data if Windows Hello stops working. Keep it on paper."
        )
        self.code_row.detail_label.show()
        self.code_row.setVisible(state in (IdentityState.READY, IdentityState.UNFINISHED))
        self.code_button.setText("Replace code" if ready else "Create code")
        self._show_copies()
        self.lock_row.detail_label.setText(
            LOCK_BEFORE_SETUP if state is IdentityState.NOT_SET_UP else LOCK_TEXT
        )
        clear_layout(self._capabilities)
        panel = Panel()
        for capability in self._controller.capabilities():
            shown, colour = STATE_TEXT[capability.state], STATE_TONE[capability.state]
            panel.add_row(_status_row(None, capability.name, capability.detail, shown, colour))
        self._capabilities.addWidget(panel)
        for widget in (self.delete_reminders_button, self.clear_button, self.factory_reset_button):
            widget.setEnabled(state is not IdentityState.NOT_SET_UP)
        self.clean_button.setEnabled(state is not IdentityState.NOT_SET_UP)
        for box in self.retention_boxes.values():
            box.setEnabled(state is not IdentityState.NOT_SET_UP)

    def _show_copies(self) -> None:
        open_folder = self._controller.identity in (IdentityState.READY, IdentityState.UNFINISHED)
        self.copies_row.setVisible(open_folder and self._controller.upgrade_copies() > 0)

    def _delete_copies(self) -> None:
        if not self.ask(DELETE_COPIES):
            return
        self._say_owner(
            ""
            if self._controller.delete_upgrade_copies()
            else "Eva could not delete it. Close other programs that use Eva's data folder, then "
            "try again."
        )

    def _asking(self, asking: bool) -> None:
        self.hello_button.setEnabled(not asking)
        self.code_button.setEnabled(not asking)

    # -- actions ----------------------------------------------------------------------------

    def _hello(self) -> None:
        self._say_owner("")
        if self._controller.needs_setup:
            self.setup_requested.emit()
            return

        def allowed(result: bool | None, problem: str) -> None:
            self._say_owner(problem)
            if result:
                self.setup_requested.emit()

        self._controller.allow_enrolment(allowed)

    def _say_owner(self, text: str) -> None:
        self.owner_result.setText(text)
        self.owner_result.setVisible(bool(text))

    def _private(self, on: bool) -> None:
        def changed(_result: None, problem: str) -> None:
            if problem:
                self._sync()  # still on
                self.result_label.setText(problem)
                self._say_owner(problem)

        self._controller.set_private(on, changed)
        self._sync()  # until Windows Hello has confirmed it, the switch shows how things are

    def _lockdown(self) -> None:
        if self.ask(LOCKDOWN_BEFORE_SETUP if self._controller.needs_setup else LOCKDOWN):
            self._controller.start_lockdown()

    def _retention(self, key: str, box: QComboBox) -> None:
        def saved(_result: bool | None, problem: str) -> None:
            self._load_periods()  # a shorter period counts only once it is confirmed
            self.preview_label.setText(preview_text(self._controller.retention_preview()))
            self.result_label.setText(problem)

        self._controller.set_setting(f"retention.{key}", box.currentData(), saved)

    def _clean_now(self) -> None:
        preview = self._controller.retention_preview()
        if preview is None:
            self.result_label.setText(LOCKED_RESULT)
            return
        if not preview.total:
            self.result_label.setText("Nothing to remove.")
            return
        confirm = Confirmation(
            "Clean up old data now?", preview_text(preview) + " This cannot be undone.", "Clean up"
        )
        if not self.ask(confirm):
            return
        self._report(self._controller.run_retention(), LOCKED_RESULT)

    def _confirm_clock(self) -> None:
        confirm = Confirmation(
            "Is today's date right?",
            "Eva will accept the current date and remove data older than your clean-up periods. "
            "If the date is wrong, cancel and correct it in Windows first.",
            "The date is right",
        )
        if not self.ask(confirm):
            return
        self._controller.confirm_clock(self._report)

    def _report(self, result: RetentionResult | None, problem: str) -> None:
        if result is None or result.held:
            self.result_label.setText(problem if result is None else HELD_RESULT)
            return
        total = sum(result.removed.values())
        self.result_label.setText(
            f"Removed {total} old {'item' if total == 1 else 'items'}."
            if total
            else "Nothing to remove."
        )
        self.refresh()

    def _delete_reminders(self) -> None:
        if not self.ask(DELETE_REMINDERS):
            return
        self._controller.delete_reminder_history(self._deleted)

    def _deleted(self, removed: int | None, problem: str) -> None:
        if removed is None:
            self.result_label.setText(problem)
            return
        self.result_label.setText(f"Deleted {removed} {'item' if removed == 1 else 'items'}.")

    def _clear_personal(self) -> None:
        if not self.ask(CLEAR_PERSONAL):
            return
        self._controller.clear_personal_data(self._cleared)

    def _cleared(self, report: ClearReport | None, problem: str) -> None:
        self.result_label.setText(problem if report is None else clear_result_text(report))

    def _factory_reset(self) -> None:
        if self.ask(FACTORY_RESET):
            self._controller.request_factory_reset(
                lambda _result, problem: self.result_label.setText(problem)
            )


def _pair(state: QLabel, control: QWidget) -> QWidget:
    holder = QWidget()
    row = QHBoxLayout(holder)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(12)
    row.addWidget(state)
    row.addWidget(control)
    return holder


def _show_state(shown: QLabel, text: str, tone: str) -> None:
    shown.setText(text)
    shown.setProperty("tone", tone)
    restyle(shown)


def _day(when: datetime) -> str:
    return f"{when.day} {when:%b %Y}"


def _status_row(
    icon_name: str | None, title: str, detail: str, state: str, tone: str | None
) -> QWidget:
    row = QWidget()
    box = QHBoxLayout(row)
    box.setContentsMargins(16, 12, 16, 12)
    box.setSpacing(12)
    if icon_name:
        box.addWidget(IconLabel(icon_name, role="accent_text"), 0, Qt.AlignmentFlag.AlignTop)
    text = QVBoxLayout()
    text.setSpacing(2)
    text.addWidget(wrapped(title))
    text.addWidget(wrapped(detail, role="small"))
    box.addLayout(text, 1)
    value = label(state, role="small") if tone is None else label(state, tone=tone)
    value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    box.addWidget(value, 0, Qt.AlignmentFlag.AlignVCenter)
    return row
