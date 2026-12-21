"""Quick-ask bar (ARCHITECTURE.md §9.5), opened from the tray or the global shortcut."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QKeyEvent
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.presence import PresenceMark, PresenceState
from eva.desktop.ui.widgets import button, label, wrapped


class Overlay(QWidget):
    def __init__(self, controller: DesktopController, on_open: Callable[[], None]) -> None:
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self._controller = controller
        self.setObjectName("Root")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAccessibleName("Eva quick ask")
        self.setFixedWidth(640)

        self.mark = PresenceMark(24, reduce_motion=controller.reduce_motion)
        self.state_label = label(controller.presence.label, muted=True)
        self.stop_button = button("Stop", name="Stop pending requests", kind="ghost")
        self.lock_button = button("Lock", name="Lock Eva", kind="ghost")
        self.open_button = button("Open", name="Open Eva window", kind="ghost")
        self.pause_button = button("Pause everything", kind="danger")
        self.stop_button.clicked.connect(controller.stop)
        self.pause_button.clicked.connect(controller.toggle_pause)
        self.lock_button.clicked.connect(self._lock)
        self._on_open = on_open
        self.open_button.clicked.connect(self._open)

        self.input = QLineEdit()
        self.input.setPlaceholderText("Ask Eva")
        self.input.setAccessibleName("Quick message to Eva")
        self.input.setMaxLength(1000)
        self.input.returnPressed.connect(self._send)
        self.send_button = button("Send", name="Send quick message", kind="primary")
        self.send_button.clicked.connect(self._send)
        self.reply_label = wrapped("", muted=True)
        self.reply_label.setAccessibleName("Eva's reply")

        top = QHBoxLayout()
        top.addWidget(self.mark)
        top.addWidget(self.state_label, 1)
        top.addWidget(self.stop_button)
        top.addWidget(self.lock_button)
        top.addWidget(self.open_button)
        top.addWidget(self.pause_button)
        entry = QHBoxLayout()
        entry.addWidget(self.input, 1)
        entry.addWidget(self.send_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 14)
        layout.setSpacing(10)
        layout.addLayout(top)
        layout.addLayout(entry)
        layout.addWidget(self.reply_label)
        controller.presence_changed.connect(self._presence)
        controller.controls_changed.connect(self._sync_pause)
        self._sync_pause()

    def toggle(self) -> None:
        if self.isVisible():
            self.hide()
            return
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            self.adjustSize()
            self.move(area.center().x() - self.width() // 2, area.top() + area.height() // 5)
        self.show()
        self.raise_()
        self.activateWindow()
        self.input.setFocus()

    def _presence(self, state: PresenceState) -> None:
        self.mark.set_state(state)
        self.state_label.setText(state.label)

    def _sync_pause(self) -> None:
        paused = self._controller.paused
        self.pause_button.setText("Resume" if paused else "Pause everything")
        self.pause_button.setAccessibleName("Resume Eva" if paused else "Pause everything")

    def _send(self) -> None:
        text = self.input.text()
        if not text.strip():
            return
        self.input.clear()
        turn = self._controller.send(text)
        if turn is not None:
            self.reply_label.setText(turn.reply_text)

    def _open(self) -> None:
        self.hide()
        self._on_open()

    def _lock(self) -> None:
        self.hide()
        self._controller.lock()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            return
        super().keyPressEvent(event)
