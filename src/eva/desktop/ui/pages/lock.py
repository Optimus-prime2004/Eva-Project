"""The lock screen: what is hidden, and the one way in that this folder has."""

from __future__ import annotations

from dataclasses import dataclass, replace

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
    second: str = ""  # the other way, for when the first no longer works


WAYS = {
    IdentityState.DEMO: _Way(
        "Eva is locked",
        HIDDEN,
        "Demo: synthetic data only, no real authentication. Anyone at this PC can unlock it.",
        "warning",
        "Unlock (demo)",
    ),
    IdentityState.NOT_SET_UP: _Way(
        "Eva is locked",
        HIDDEN,
        "Windows Hello is not set up for Eva yet. Setting it up also unlocks Eva.",
        None,
        "Set up Windows Hello",
    ),
    IdentityState.UNFINISHED: _Way(
        "Eva is locked",
        HIDDEN,
        "Windows asks for your PIN, fingerprint or face.",
        None,
        "Unlock with Windows Hello",
        "Windows Hello no longer works",
    ),
    IdentityState.READY: _Way(
        "Eva is locked",
        HIDDEN,
        "Windows asks for your PIN, fingerprint or face.",
        None,
        "Unlock with Windows Hello",
        "Use recovery code",
    ),
    IdentityState.DAMAGED: _Way(
        "Eva can't check that it is you",
        "Its record of your Windows Hello is missing or was changed outside Eva. Your data is "
        "still there, and Eva has not changed it.",
        "Your recovery code lets you set up Windows Hello again.",
        "warning",
        "Use recovery code",
    ),
}
UNWATCHED_NOTE = (
    "Windows isn't telling Eva when it locks, so Eva stays locked to protect your data."
)
UNWATCHED_DETAIL = (
    "Eva asks again every 30 seconds.{way} If this lasts more than a few minutes, restart your PC."
)
UNWATCHED_WAY = {
    IdentityState.NOT_SET_UP: " You can still set up Windows Hello.",
    IdentityState.UNFINISHED: " Windows Hello is set up and opens Eva once Windows answers.",
    IdentityState.READY: " Windows Hello opens Eva once Windows answers.",
    IdentityState.DAMAGED: " You can still use your recovery code.",
}
NO_CODE_DETAIL = (
    "There is no recovery code for this data, so Eva can't check that you are its owner any more. "
    "It can set the data aside, without deleting it, and start fresh."
)


class LockPage(QWidget):
    unlock_requested = Signal()
    setup_requested = Signal()
    recovery_requested = Signal()
    fresh_start_requested = Signal()  # neither Windows Hello nor a code is left

    def __init__(self, controller: DesktopController) -> None:
        super().__init__()
        self._controller = controller
        self._room = (0, 0, 0)
        self._asks = False  # a Windows Hello prompt is open
        self._watched = True  # what the page last showed
        self.setObjectName("LockPage")
        # A fixed-width column between stretches: a word-wrapped label given an alignment gets
        # its one-line size hint and is clipped, so the column carries the width instead.
        self.column = QWidget()
        self.column.setFixedWidth(COLUMN)
        inner = QVBoxLayout(self.column)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(12)
        middle = Qt.AlignmentFlag.AlignHCenter
        self.orb = Orb(132, reduce_motion=controller.reduce_motion)
        self.orb.set_state(OrbState.LOCKED)
        inner.addWidget(self.orb, 0, middle)
        self.headline = wrapped("", role="title")
        self.note = wrapped("", role="muted")
        self.detail = wrapped("")
        self.status = wrapped("", tone="error")
        self.status.setAccessibleDescription("Unlock result")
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
        self.recovery_button.clicked.connect(self._other_way)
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
        way = self._way()
        lockdown = self._controller.lockdown
        self.orb.set_state(OrbState.LOCKDOWN if lockdown else OrbState.LOCKED)
        self.headline.setText("Lockdown is on" if lockdown else way.headline)
        self.note.setText(f"{way.note} {LOCKDOWN}" if lockdown else way.note)
        self.detail.setText(way.detail)
        self.detail.setProperty("tone", way.tone)
        self.detail.setProperty("role", None if way.tone else "small")
        self.detail.style().polish(self.detail)
        self._enable()
        self.unlock_button.setText(way.action)
        self.unlock_button.setAccessibleName(way.action)
        self.recovery_button.setText(way.second)
        self.recovery_button.setAccessibleName(way.second)
        self.recovery_button.setVisible(bool(way.second))
        if not self._controller.locked or self._watched is not self._controller.watched:
            self.say("")  # what it said is no longer so
        self._watched = self._controller.watched
        self._refit()

    def _way(self) -> _Way:
        state = self._controller.identity
        if state is IdentityState.DAMAGED and not self._controller.has_recovery_code:
            return replace(WAYS[state], detail=NO_CODE_DETAIL, action="Start fresh")
        if not self._controller.watched:
            return replace(
                WAYS[state],
                headline="Eva is locked for your safety",
                note=UNWATCHED_NOTE,
                detail=UNWATCHED_DETAIL.format(
                    way=UNWATCHED_WAY.get(state, " You can unlock it once Windows answers.")
                ),
                tone="warning",
            )
        return WAYS[state]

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

    def _enable(self) -> None:
        # While Windows doesn't report its lock screen, unlocking is refused, so there is no
        # button for it. The other ways through this button, setting up and recovering, stay.
        unlocks = self._controller.identity not in (IdentityState.NOT_SET_UP, IdentityState.DAMAGED)
        self.unlock_button.setVisible(self._controller.watched or not unlocks)
        self.unlock_button.setEnabled(not self._asks)
        self.recovery_button.setEnabled(not self._asks)

    def _asking(self, asking: bool) -> None:
        self._asks = asking
        self._enable()
        if asking:
            self.say("")

    def _unlock(self) -> None:
        self.say("")
        state = self._controller.identity
        if state is IdentityState.NOT_SET_UP:
            self.setup_requested.emit()
        elif state is IdentityState.DAMAGED:
            self._other_way()
        else:
            self.unlock_requested.emit()

    def _other_way(self) -> None:
        if self._controller.has_recovery_code:
            self.recovery_requested.emit()
        else:
            self.fresh_start_requested.emit()
