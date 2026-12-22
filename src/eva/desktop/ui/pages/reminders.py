"""Reminders: what is coming up and what already happened. Canceling is itself approved."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from eva.core.application import ReminderView
from eva.core.domain.models import ReminderState
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.pages.layout import PageColumn
from eva.desktop.ui.widgets import (
    EmptyState,
    IconLabel,
    Panel,
    button,
    clear_layout,
    label,
    wrapped,
)

INTRO = (
    "Reminders appear in Eva on this PC while Eva is running. "
    "Canceling one asks for your approval first."
)
EMPTY_TITLE = "No reminders yet"
EMPTY_BODY = 'Ask Eva in the conversation, for example "remind me to stretch in 10 minutes".'
SETUP_TITLE = "Set up Windows Hello first"
SETUP_BODY = (
    "Eva shows and creates reminders once it can check that it is you. Any reminders you already "
    "have are safe, and they still arrive on time."
)
HIDDEN_TITLE = "Hidden while Eva is paused"
PAST_STATE = {
    ReminderState.DELIVERED: ("Shown", "check"),
    ReminderState.MISSED: ("Missed while Eva was closed", "alert"),
    ReminderState.CANCELED: ("Canceled", "close"),
}


class RemindersPage(QWidget):
    write_requested = Signal(str)
    setup_requested = Signal()

    def __init__(self, controller: DesktopController) -> None:
        super().__init__()
        self._controller = controller
        self._titles: list[str] = []
        self._page = PageColumn(self)
        self._page.add(wrapped(INTRO, role="muted"))
        self._body = QWidget()
        self._rows = QVBoxLayout(self._body)
        self._rows.setContentsMargins(0, 8, 0, 0)
        self._rows.setSpacing(10)
        self._page.add(self._body)
        self._page.finish()
        controller.reminders_changed.connect(self.refresh)
        controller.approvals_changed.connect(self.refresh)
        controller.controls_changed.connect(self.refresh)
        controller.identity_changed.connect(self.refresh)
        self.refresh()

    def upcoming_titles(self) -> list[str]:
        return list(self._titles)

    def refresh(self) -> None:
        clear_layout(self._rows)
        reminders = self._controller.reminders()
        upcoming = [r for r in reminders if r.state is ReminderState.SCHEDULED]
        past = [r for r in reminders if r.state is not ReminderState.SCHEDULED]
        self._titles = [r.title for r in upcoming]
        if self._controller.needs_setup:
            empty = EmptyState("shield_check", SETUP_TITLE, SETUP_BODY)
            set_up = button("Set up Windows Hello", kind="primary")
            set_up.clicked.connect(self.setup_requested)
            empty.add_action(set_up)
            self._rows.addWidget(empty)
            return
        if not reminders:
            empty = EmptyState("bell", EMPTY_TITLE, EMPTY_BODY)
            write = button("Write a reminder", kind="primary")
            write.clicked.connect(lambda: self.write_requested.emit("remind me to "))
            empty.add_action(write)
            self._rows.addWidget(empty)
            return
        if upcoming:
            self._rows.addWidget(label("Coming up", role="section"))
            panel = Panel()
            for reminder in upcoming:
                panel.add_row(self._upcoming_row(reminder))
            self._rows.addWidget(panel)
        if past:
            self._rows.addSpacing(8)
            self._rows.addWidget(label("Earlier", role="section"))
            panel = Panel()
            for reminder in past[:50]:
                panel.add_row(self._past_row(reminder))
            self._rows.addWidget(panel)

    def _title(self, reminder: ReminderView, *, role: str | None = None) -> QWidget:
        if reminder.hidden:
            return label(HIDDEN_TITLE, role="small")
        return wrapped(reminder.title, role=role) if role else wrapped(reminder.title)

    def _upcoming_row(self, reminder: ReminderView) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(16, 10, 10, 10)
        layout.setSpacing(12)
        layout.addWidget(IconLabel("bell", role="accent_text"), 0, Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(self._title(reminder))
        text.addWidget(label(reminder.when_text, role="small"))
        layout.addLayout(text, 1)
        name = "this reminder" if reminder.hidden else f"reminder {reminder.title}"
        cancel = button("Cancel", name=f"Cancel {name}", kind="ghost")
        cancel.setEnabled(not reminder.hidden)
        cancel.clicked.connect(
            lambda _=False, rid=reminder.id: self._controller.request_cancel_reminder(rid)
        )
        layout.addWidget(cancel, 0, Qt.AlignmentFlag.AlignVCenter)
        return row

    def _past_row(self, reminder: ReminderView) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(12)
        state_text, icon_name = PAST_STATE.get(reminder.state, ("", "info"))
        layout.addWidget(IconLabel(icon_name), 0, Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(self._title(reminder))
        text.addWidget(label(reminder.when_text, role="small"))
        layout.addLayout(text, 1)
        layout.addWidget(label(state_text, role="small"), 0, Qt.AlignmentFlag.AlignVCenter)
        return row
