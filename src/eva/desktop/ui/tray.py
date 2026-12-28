"""System tray icon and menu. Notifications never include private text."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from eva.desktop.ui.brand import app_icon
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.orb import OrbState

REMINDER_NOTICE = "A reminder is due. Open Eva to see it."
FOCUS_NOTICE = "Your focus time is over."


class EvaTray(QSystemTrayIcon):
    def __init__(
        self,
        controller: DesktopController,
        on_open: Callable[[], None],
        on_quick_ask: Callable[[], None],
        on_quit: Callable[[], None],
        on_unlock: Callable[[], None] | None = None,
        on_pause: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(app_icon())
        self._controller = controller
        self._on_unlock = on_unlock or controller.unlock
        self._menu = QMenu()
        self._open = QAction("Open Eva", self._menu)
        self._ask = QAction("Quick ask", self._menu)
        self._pause = QAction("Pause everything", self._menu)
        self._lock = QAction("Lock", self._menu)
        self._quit = QAction("Quit Eva", self._menu)
        self._open.triggered.connect(on_open)
        self._ask.triggered.connect(on_quick_ask)
        self._pause.triggered.connect(on_pause or controller.toggle_pause)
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
            self._on_unlock()
        else:
            self._controller.lock()

    def _presence(self, state: OrbState) -> None:
        demo = " (demo)" if self._controller.demo else ""
        self.setToolTip(f"Eva{demo}: {state.label}")
        # Locked shows the resting icon: the tray is visible to anyone at the PC.
        closed = state in (OrbState.LOCKED, OrbState.LOCKDOWN)
        self.setIcon(app_icon(OrbState.READY if closed else state))

    def _sync(self) -> None:
        paused, locked = self._controller.paused, self._controller.locked
        self._pause.setText("Resume" if paused else "Pause everything")
        self._pause.setVisible(not (paused and locked))  # resuming needs an unlock first
        self._ask.setVisible(not self._controller.lockdown)
        lock = "Lock until Windows Hello is set up" if self._controller.needs_setup else "Lock"
        self._lock.setText("Unlock" if locked else lock)

    def notify_focus(self) -> None:
        self.showMessage("Eva", FOCUS_NOTICE, QSystemTrayIcon.MessageIcon.Information, 8000)

    def notify_reminder(self) -> None:
        self.showMessage("Eva", REMINDER_NOTICE, QSystemTrayIcon.MessageIcon.Information, 8000)
