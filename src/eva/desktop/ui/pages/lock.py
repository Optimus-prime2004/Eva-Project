"""The lock screen: what is hidden, and the one way in that this folder has."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from eva.core.application import IdentityState
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.orb import Orb, OrbState
from eva.desktop.ui.widgets import button, scrolled, wrapped

ORB_HEIGHT = 420  # a window shorter than this drops the large orb
COLUMN = 440
MARGIN = 24
HIDDEN = (
    "Your conversation, reminders and activity are hidden, and Eva refuses private actions "
    "until you unlock."
)
LOCKDOWN = "Quick ask is off too. Ending Lockdown needs Windows Hello, and it unlocks Eva."


@dataclass(frozen=True)
class _Way:
    headline: str
    note: str
    detail: str
    tone: str | None
    action: str
    recovery: bool  # whether a recovery code could help


WAYS = {
    IdentityState.DEMO: _Way(
        "Eva is locked",
        HIDDEN,
        "Demo: synthetic data only, no real authentication. Anyone at this PC can unlock it.",
        "warning",
        "Unlock (demo)",
        False,
    ),
    IdentityState.NOT_SET_UP: _Way(
        "Eva is locked",
        HIDDEN,
        "Windows Hello is not set up for Eva yet. Setting it up also unlocks Eva.",
        None,
        "Set up Windows Hello",
        False,
    ),
    IdentityState.UNFINISHED: _Way(
        "Eva is locked",
        HIDDEN,
        "Windows asks for your PIN, fingerprint or face.",
        None,
        "Unlock with Windows Hello",
        False,
    ),
    IdentityState.READY: _Way(
        "Eva is locked",
        HIDDEN,
        "Windows asks for your PIN, fingerprint or face.",
        None,
        "Unlock with Windows Hello",
        True,
    ),
    IdentityState.DAMAGED: _Way(
        "Eva can't check that it is you",
        "Its record of your Windows Hello is missing or was changed outside Eva. Your data is "
        "still there, and Eva has not changed it.",
        "Your recovery code lets you set up Windows Hello again.",
        "warning",
        "Use recovery code",
        True,
    ),
}


class LockPage(QWidget):
    unlock_requested = Signal()
    setup_requested = Signal()
    recovery_requested = Signal()

    def __init__(self, controller: DesktopController) -> None:
        super().__init__()
        self._controller = controller
        self._room = (0, 0, 0)
        self.setObjectName("LockPage")
        # A fixed-width column between stretches: a word-wrapped label given an alignment gets
        # its one-line size hint and is clipped, so the column carries the width instead.
        self.column = QWidget()
        self.column.setFixedWidth(COLUMN)
        inner = QVBoxLayout(self.column)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(12)
        middle = Qt.AlignmentFlag.AlignHCenter
        self.orb = Orb(104, reduce_motion=True)
        self.orb.set_state(OrbState.LOCKED)
        inner.addWidget(self.orb, 0, middle)
        self.headline = wrapped("", role="title")
        self.note = wrapped("", role="muted")
        self.detail = wrapped("")
        self.status = wrapped("", tone="error")
        self.status.setAccessibleName("Unlock result")
        self.status.hide()
        for text in (self.headline, self.note, self.detail, self.status):
            text.setAlignment(middle)
            inner.addWidget(text)
        inner.addSpacing(6)
        self.unlock_button = button("", kind="primary")
        self.unlock_button.setMinimumWidth(220)
        self.unlock_button.clicked.connect(self._unlock)
        inner.addWidget(self.unlock_button, 0, middle)
        self.recovery_button = button("Use recovery code", kind="ghost")
        self.recovery_button.clicked.connect(self.recovery_requested)
        inner.addWidget(self.recovery_button, 0, middle)

        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.column)
        row.addStretch(1)
        content = QWidget()
        self._layout = QVBoxLayout(content)
        self._layout.setContentsMargins(MARGIN, 8, MARGIN, 8)
        self._layout.addStretch(1)
        self._layout.addLayout(row)
        self._layout.addStretch(2)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrolled(content, "LockScroll"))
        controller.controls_changed.connect(self.sync)
        controller.identity_changed.connect(self.sync)
        controller.asking_changed.connect(self._asking)
        self.sync()

    def sync(self) -> None:
        way = WAYS[self._controller.identity]
        lockdown = self._controller.lockdown
        self.headline.setText("Lockdown is on" if lockdown else way.headline)
        self.note.setText(f"{way.note} {LOCKDOWN}" if lockdown else way.note)
        self.detail.setText(way.detail)
        self.detail.setProperty("tone", way.tone)
        self.detail.setProperty("role", None if way.tone else "small")
        self.detail.style().polish(self.detail)
        self.unlock_button.setText(way.action)
        self.unlock_button.setAccessibleName(way.action)
        self.recovery_button.setVisible(
            way.recovery and self._controller.identity is IdentityState.READY
        )
        if not self._controller.locked:
            self.say("")
        self._refit()

    def say(self, problem: str) -> None:
        self.status.setText(problem)
        self.status.setVisible(bool(problem))
        self._refit()

    def fit(self, width: int, height: int, above: int) -> None:
        """The way in stays on show without scrolling. A short window gives up the large orb
        first, then the headline: the top bar says "Locked" too. The detail always stays.
        ``width`` and ``height`` are the window's; ``above`` is what the bars over it take."""
        self._room = (width, height, above)
        self._refit()

    def _refit(self) -> None:
        width, height, above = self._room
        if not width:
            return  # not laid out yet
        self.column.setFixedWidth(min(COLUMN, width - 2 * MARGIN))
        self.orb.setVisible(height >= ORB_HEIGHT)
        self.headline.setVisible(True)
        self.headline.setVisible(self._layout.totalHeightForWidth(width) <= height - above)

    def _asking(self, asking: bool) -> None:
        self.unlock_button.setEnabled(not asking)
        self.recovery_button.setEnabled(not asking)
        if asking:
            self.say("")

    def _unlock(self) -> None:
        self.say("")
        state = self._controller.identity
        if state is IdentityState.NOT_SET_UP:
            self.setup_requested.emit()
        elif state is IdentityState.DAMAGED:
            self.recovery_requested.emit()
        else:
            self.unlock_requested.emit()
