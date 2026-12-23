"""Reminder card: a small floating notice when a reminder is due, shown until dismissed. It says
plainly if it is late, and shows no reminder text while Eva is locked or paused."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QKeyEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from eva.core.application import Delivered
from eva.core.domain.models import Lateness
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.widgets import IconLabel, button, label, shadow, wrapped

LATENESS_TEXT = {
    Lateness.ON_TIME: "",
    Lateness.LATE: "Shown late. Eva was asleep or busy at the due time.",
    Lateness.MISSED: "Missed. Eva was not running at the due time.",
}
LOCKED_TITLE = "A reminder is due"
LOCKED_BODY = "Unlock Eva to see it."
PAUSED_BODY = "Resume Eva to see it."
SETUP_BODY = "Set up Windows Hello in Eva to see it."
PRIVATE_BODY = "Private mode is on. Open Reminders in Eva to read it."
MARGIN = 20  # room for the shadow around the card


def due_text(due_utc: datetime, zone: str) -> str:
    local = due_utc.astimezone(ZoneInfo(zone))
    hour = local.hour % 12 or 12
    return (
        f"Due {local.day} {local:%b}, {hour}:{local.minute:02d} "
        f"{'AM' if local.hour < 12 else 'PM'} ({zone})"
    )


class ReminderPopup(QWidget):
    def __init__(
        self, controller: DesktopController, on_open: Callable[[], None] | None = None
    ) -> None:
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self._controller = controller
        self._on_open = on_open
        self._queue: list[Delivered] = []
        self._masked = False
        self._put_away = False  # closed with Esc before its text could be read
        self.setWindowTitle("Eva reminder (demo)" if controller.demo else "Eva reminder")
        self.setAccessibleName("Eva reminder")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(400 + 2 * MARGIN)

        self.card = QFrame()
        self.card.setObjectName("Floating")
        shadow(self.card, blur=40, offset=10)
        self.heading = label("Reminder (demo)" if controller.demo else "Reminder", tone="accent")
        self.heading.setStyleSheet("font-weight: 600;")
        self.count_label = label("", role="caption")
        self.title_label = wrapped("", role="heading")
        self.title_label.setAccessibleDescription("Reminder")
        self.when_label = wrapped("", role="small")
        self.late_label = wrapped("", tone="warning")
        self.dismiss_button = button("Dismiss", name="Dismiss reminder", kind="primary")
        self.dismiss_button.clicked.connect(self._dismiss)
        self.open_button = button("Open Eva", name="Open Eva window", kind="ghost")
        self.open_button.clicked.connect(self._open)

        top = QHBoxLayout()
        top.setSpacing(10)
        top.addWidget(IconLabel("bell", role="accent_text", size=18))
        top.addWidget(self.heading, 1)
        top.addWidget(self.count_label)
        footer = QHBoxLayout()
        footer.addStretch(1)
        footer.addWidget(self.open_button)
        footer.addWidget(self.dismiss_button)
        inner = QVBoxLayout(self.card)
        inner.setContentsMargins(20, 16, 20, 16)
        inner.setSpacing(6)
        inner.addLayout(top)
        inner.addSpacing(2)
        inner.addWidget(self.title_label)
        inner.addWidget(self.when_label)
        inner.addWidget(self.late_label)
        inner.addSpacing(6)
        inner.addLayout(footer)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        outer.addWidget(self.card)

        controller.reminder_delivered.connect(self.add)
        for signal in (
            controller.controls_changed,
            controller.reminders_changed,
            controller.data_deleted,
            controller.identity_changed,
        ):
            signal.connect(self._resync)

    def add(self, cards: list[Delivered]) -> None:
        known = {c.occurrence_id for c in self._queue}
        self._queue.extend(c for c in cards if c.occurrence_id not in known)
        if self._queue:
            self._render()
            self._put_away = False
            self._place()
            self.show()
            self.raise_()

    def _resync(self) -> None:
        """Show the queued cards as the core has them now: masked while locked or paused, and
        gone once their reminder was dismissed or deleted. The core decides what may show."""
        if self._queue:
            fresh = {c.occurrence_id: c for c in self._controller.undismissed_cards()}
            self._queue = [fresh[c.occurrence_id] for c in self._queue if c.occurrence_id in fresh]
        was_masked = self._masked
        self._render()
        if self._queue and was_masked and not self._masked and self._put_away:
            self.show()
            self._place()

    def _render(self) -> None:
        if not self._queue:
            self.hide()
            return
        current = self._queue[0]
        self._masked = self._controller.locked or current.hidden
        if self._masked:
            self.title_label.setText(LOCKED_TITLE)
            self.when_label.setText(self._reason())
            self.late_label.setVisible(False)
        else:
            self.title_label.setText(current.title)
            self.when_label.setText(due_text(current.due_at_utc, current.zone))
            text = LATENESS_TEXT[current.lateness]
            self.late_label.setText(text)
            self.late_label.setVisible(bool(text))
        # A reminder nobody could read yet must not be dismissed. In Private mode the owner can
        # read it on the Reminders page.
        readable = not self._masked or self._reason() == PRIVATE_BODY
        self.dismiss_button.setEnabled(readable)
        self.count_label.setText(f"1 of {len(self._queue)}" if len(self._queue) > 1 else "")
        if self.isVisible():
            self._place()  # its size follows its text

    def _reason(self) -> str:
        if self._controller.locked:
            return LOCKED_BODY
        if self._controller.needs_setup:
            return SETUP_BODY
        return PAUSED_BODY if self._controller.paused else PRIVATE_BODY

    def _dismiss(self) -> None:
        if not self._queue:
            self.hide()
            return
        current = self._queue.pop(0)
        self._controller.dismiss(current.occurrence_id)
        self._render()

    def _open(self) -> None:
        if self._on_open is not None:
            self._on_open()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        if event.key() == Qt.Key.Key_Escape:
            self._put_away = self._masked
            self.hide()  # out of the way; the reminder stays undismissed
            return
        super().keyPressEvent(event)

    def _place(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        inner, outer = self.card.layout(), self.layout()
        if inner is not None and outer is not None:
            # Inside out, so the new text counts now rather than after the next event. Not
            # adjustSize(): it measures the text at a wider width than the card has.
            inner.activate()
            outer.activate()
            self.resize(self.width(), outer.totalHeightForWidth(self.width()))
        self.move(area.right() - self.width() - 8, area.bottom() - self.height() - 8)
