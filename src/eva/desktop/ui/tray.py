"""System tray icon and menu. Notifications never include private text."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.presence import PresenceState, kolam_pixmap

REMINDER_NOTICE = "A reminder is due. Open Eva to see it."
APPROVAL_NOTICE = "Review a request in Eva."


class EvaTray(QSystemTrayIcon):
    def __init__(
        self,
        controller: DesktopController,
        on_open: Callable[[], None],
        on_quick_ask: Callable[[], None],
        on_quit: Callable[[], None],
    ) -> None:
        super().__init__(QIcon(kolam_pixmap(64)))
        self._controller = controller
        self._menu = QMenu()
        self._open = QAction("Open Eva", self._menu)
        self._ask = QAction("Quick ask", self._menu)
        self._pause = QAction("Pause everything", self._menu)
        self._lock = QAction("Lock", self._menu)
        self._quit = QAction("Quit Eva", self._menu)
        self._open.triggered.connect(on_open)
        self._ask.triggered.connect(on_quick_ask)
        self._pause.triggered.connect(controller.toggle_pause)
        self._lock.triggered.connect(self._toggle_lock)
        self._quit.triggered.connect(on_quit)
        for action in (self._open, self._ask):
            self._menu.addAction(action)
        self._menu.addSeparator()
        self._menu.addAction(self._pause)
        self._menu.addAction(self._lock)
        self._menu.addSeparator()
        self._menu.addAction(self._quit)
        self.setContextMenu(self._menu)
        self.activated.connect(self._activated(on_open))
        controller.presence_changed.connect(self._presence)
        controller.controls_changed.connect(self._sync)
        self._presence(controller.presence)
        self._sync()

    @staticmethod
    def _activated(
        on_open: Callable[[], None],
    ) -> Callable[[QSystemTrayIcon.ActivationReason], None]:
        def handler(reason: QSystemTrayIcon.ActivationReason) -> None:
            if reason == QSystemTrayIcon.ActivationReason.Trigger:
                on_open()

        return handler

    def _toggle_lock(self) -> None:
        if self._controller.locked:
            self._controller.unlock()
        else:
            self._controller.lock()

    def _presence(self, state: PresenceState) -> None:
        self.setToolTip(f"Eva: {state.label}")
        self.setIcon(
            QIcon(
                kolam_pixmap(
                    64, state if state is not PresenceState.LOCKED else PresenceState.READY
                )
            )
        )

    def _sync(self) -> None:
        self._pause.setText("Resume" if self._controller.paused else "Pause everything")
        self._lock.setText("Unlock" if self._controller.locked else "Lock")

    def notify_reminder(self) -> None:
        self.showMessage("Eva", REMINDER_NOTICE, QSystemTrayIcon.MessageIcon.Information, 8000)

    def notify_approval(self) -> None:
        self.showMessage("Eva", APPROVAL_NOTICE, QSystemTrayIcon.MessageIcon.Information, 8000)
