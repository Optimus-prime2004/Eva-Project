"""Reminder card: shown when a reminder is due, until dismissed. Says plainly if it is late."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from eva.core.application import Delivered
from eva.core.domain.models import Lateness
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.widgets import button, label, wrapped

LATENESS_TEXT = {
    Lateness.ON_TIME: "",
    Lateness.LATE: "Shown late. Eva was asleep or busy at the due time.",
    Lateness.MISSED: "Missed. Eva was not running at the due time.",
}
LOCKED_TITLE = "A reminder is due"
LOCKED_BODY = "Unlock Eva to see it."


def due_text(due_utc: datetime, zone: str) -> str:
    local = due_utc.astimezone(ZoneInfo(zone))
    hour = local.hour % 12 or 12
    return (
        f"Due {local.day} {local:%b}, {hour}:{local.minute:02d} "
        f"{'AM' if local.hour < 12 else 'PM'} ({zone})"
    )


class ReminderPopup(QWidget):
    def __init__(self, controller: DesktopController) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self._controller = controller
        self._queue: list[Delivered] = []
        self.setWindowTitle("Eva reminder")
        self.setAccessibleName("Eva reminder")
        self.setProperty("paper", True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(380)

        self.heading = label("Reminder", role="small")
        self.title_label = wrapped("", role="title")
        self.title_label.setAccessibleName("Reminder")
        self.when_label = label("", role="small")
        self.late_label = wrapped("", status=True)
        self.count_label = label("", role="small")
        self.dismiss_button = button("Dismiss", name="Dismiss reminder", kind="primary")
        self.dismiss_button.clicked.connect(self._dismiss)

        footer = QHBoxLayout()
        footer.addWidget(self.count_label, 1)
        footer.addWidget(self.dismiss_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(8)
        layout.addWidget(self.heading)
        layout.addWidget(self.title_label)
        layout.addWidget(self.when_label)
        layout.addWidget(self.late_label)
        layout.addLayout(footer)
        controller.reminder_delivered.connect(self.add)
        controller.controls_changed.connect(self._render)

    def add(self, cards: list[Delivered]) -> None:
        known = {c.occurrence_id for c in self._queue}
        self._queue.extend(c for c in cards if c.occurrence_id not in known)
        if self._queue:
            self._render()
            self._place()
            self.show()
            self.raise_()

    def _render(self) -> None:
        if not self._queue:
            self.hide()
            return
        current = self._queue[0]
        if self._controller.locked:
            self.title_label.setText(LOCKED_TITLE)
            self.when_label.setText(LOCKED_BODY)
            self.late_label.setVisible(False)
        else:
            self.title_label.setText(current.title)
            self.when_label.setText(due_text(current.due_at_utc, current.zone))
            text = LATENESS_TEXT[current.lateness]
            self.late_label.setText(text)
            self.late_label.setVisible(bool(text))
        self.count_label.setText(f"1 of {len(self._queue)}" if len(self._queue) > 1 else "")

    def _dismiss(self) -> None:
        if not self._queue:
            self.hide()
            return
        current = self._queue.pop(0)
        self._controller.dismiss(current.occurrence_id)
        self._render()

    def _place(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        self.adjustSize()
        self.move(area.right() - self.width() - 24, area.bottom() - self.height() - 24)
