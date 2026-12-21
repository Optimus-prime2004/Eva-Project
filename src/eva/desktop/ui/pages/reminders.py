"""Reminders: what is coming up and what already happened. Canceling is itself approved."""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from eva.core.application import ReminderView
from eva.core.domain.models import ReminderState
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.widgets import button, label, rule, wrapped

EMPTY_TEXT = "No reminders yet. Try: remind me to stretch in 10 minutes."
PAST_STATE = {
    ReminderState.DELIVERED: "Shown",
    ReminderState.MISSED: "Missed while Eva was closed",
    ReminderState.CANCELED: "Canceled",
}


class RemindersPage(QWidget):
    def __init__(self, controller: DesktopController) -> None:
        super().__init__()
        self._controller = controller
        self._titles: list[str] = []
        self._body = QWidget()
        self._rows = QVBoxLayout(self._body)
        self._rows.setContentsMargins(0, 0, 8, 0)
        self._rows.setSpacing(10)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self._body)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 24, 32, 24)
        layout.setSpacing(12)
        layout.addWidget(label("Reminders", pageTitle=True))
        layout.addWidget(
            wrapped("Reminders show in Eva on this PC while Eva is running.", muted=True)
        )
        layout.addWidget(scroll, 1)
        controller.reminders_changed.connect(self.refresh)
        controller.approvals_changed.connect(self.refresh)
        self.refresh()

    def upcoming_titles(self) -> list[str]:
        return list(self._titles)

    def refresh(self) -> None:
        while self._rows.count():
            item = self._rows.takeAt(0)
            if item is not None and (widget := item.widget()) is not None:
                widget.deleteLater()
        reminders = self._controller.reminders()
        upcoming = [r for r in reminders if r.state is ReminderState.SCHEDULED]
        past = [r for r in reminders if r.state is not ReminderState.SCHEDULED]
        self._titles = [r.title for r in upcoming]
        if not reminders:
            self._rows.addWidget(label(EMPTY_TEXT, muted=True))
        if upcoming:
            self._rows.addWidget(label("Coming up", section=True))
            for reminder in upcoming:
                self._rows.addWidget(self._upcoming_row(reminder))
        if past:
            self._rows.addWidget(rule())
            self._rows.addWidget(label("Earlier", section=True))
            for reminder in past[:50]:
                self._rows.addWidget(self._past_row(reminder))
        self._rows.addStretch(1)

    def _upcoming_row(self, reminder: ReminderView) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        text = QVBoxLayout()
        text.addWidget(wrapped(reminder.title))
        text.addWidget(label(reminder.when_text, muted=True))
        cancel = button("Cancel", name=f"Cancel reminder {reminder.title}", kind="ghost")
        cancel.clicked.connect(
            lambda _=False, rid=reminder.id: self._controller.request_cancel_reminder(rid)
        )
        layout.addLayout(text, 1)
        layout.addWidget(cancel)
        return row

    def _past_row(self, reminder: ReminderView) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        text = QVBoxLayout()
        text.addWidget(wrapped(reminder.title, muted=True))
        text.addWidget(label(reminder.when_text, muted=True))
        layout.addLayout(text, 1)
        layout.addWidget(label(PAST_STATE.get(reminder.state, ""), muted=True))
        return row
