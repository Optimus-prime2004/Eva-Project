"""The top bar: where you are, Eva's state, what stays local, theme, pause and lock."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QResizeEvent
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QWidget

from eva.desktop.ui.icons import icon
from eva.desktop.ui.orb import Orb, OrbState
from eva.desktop.ui.theme import active_tokens
from eva.desktop.ui.widgets import (
    Chip,
    IconButton,
    label,
    on_theme_change,
    popup_menu,
    restyle,
)

THEME_CHOICES = (
    ("dark", "Dark", "moon"),
    ("light", "Light", "sun"),
    ("system", "Match Windows", "monitor"),
)
LOCAL_TIP = (
    "Eva understands requests with rules that run on this PC. "
    "Nothing you type is sent to an AI service."
)
NETWORK_TIP = (
    "This version of Eva has no network code. It cannot send or receive anything over the internet."
)
HEIGHT = 60


class TopBar(QWidget):
    theme_requested = Signal(str)

    def __init__(self, *, reduce_motion: bool) -> None:
        super().__init__()
        self.setObjectName("TopBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(HEIGHT)
        row = self._row = QHBoxLayout(self)
        row.setContentsMargins(24, 0, 16, 0)
        row.setSpacing(12)

        self.title_label = label("Home", role="pageTitle")
        self.title_label.setAccessibleName("Page")
        self.orb = Orb(28, reduce_motion=reduce_motion)
        self.status_label = label(OrbState.READY.label, role="small")
        self.status_label.setAccessibleName("Eva status")
        row.addWidget(self.title_label)
        row.addSpacing(8)
        row.addWidget(self.orb)
        row.addWidget(self.status_label)
        row.addStretch(1)

        self.local_chip = Chip("chip", "On this PC", LOCAL_TIP)
        self.network_chip = Chip("no_network", "No network", NETWORK_TIP)
        row.addWidget(self.local_chip)
        row.addWidget(self.network_chip)
        row.addSpacing(4)

        self.theme_button = IconButton("monitor", "Theme")
        self._menu = popup_menu(self.theme_button)
        self._actions: dict[str, QAction] = {}
        group = QActionGroup(self._menu)
        for mode, text, icon_name in THEME_CHOICES:
            action = QAction(text, self._menu)
            action.setCheckable(True)
            action.setData(icon_name)
            action.triggered.connect(lambda _=False, m=mode: self.choose_theme(m))
            group.addAction(action)
            self._menu.addAction(action)
            self._actions[mode] = action
        self.theme_button.clicked.connect(self._open_menu)
        self.pause_button = IconButton(
            "pause", "Pause everything", text="Pause everything", kind="warning", role="warning"
        )
        self.lock_button = IconButton("lock", "Lock Eva", text="Lock", kind="ghost")
        self.lock_button.setAccessibleName("Lock Eva")
        row.addWidget(self.theme_button)
        row.addWidget(self.pause_button)
        row.addWidget(self.lock_button)
        self._paused = False
        self._locked = False
        self._compact = 0
        # The bar takes the width the window gives it and fits its contents to that, so its
        # own minimum never pushes the window wider.
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        on_theme_change(self, self.fit)  # text size and fonts change what fits

    def chips(self) -> list[Chip]:
        return [self.local_chip, self.network_chip]

    def choose_theme(self, mode: str) -> None:
        self.theme_requested.emit(mode)

    def set_theme_mode(self, mode: str) -> None:
        for name, _text, icon_name in THEME_CHOICES:
            if name == mode:
                self.theme_button.set_icon_name(icon_name)
                self._actions[name].setChecked(True)
        self.theme_button.setToolTip(f"Theme: {dict((m, t) for m, t, _ in THEME_CHOICES)[mode]}")
        self.theme_button.setAccessibleName("Theme")

    def _open_menu(self) -> None:
        colour = active_tokens().text_muted
        for action in self._actions.values():
            action.setIcon(icon(str(action.data()), colour))
        self._menu.popup(self.theme_button.mapToGlobal(self.theme_button.rect().bottomLeft()))

    def set_state(self, state: OrbState) -> None:
        self.orb.set_state(state)
        self.status_label.setText(state.label)
        self.fit()

    def set_paused(self, paused: bool) -> None:
        self._paused = paused
        self._show_pause()
        button = self.pause_button
        button.setProperty("kind", "primary" if paused else "warning")
        button.set_icon_name("play" if paused else "pause", "on_accent" if paused else "warning")
        button.setAccessibleName("Resume Eva" if paused else "Pause everything")
        button.setToolTip(
            "Resume Eva"
            if paused
            else "Pause everything: cancel waiting requests and block new ones"
        )
        self._label_pause()
        restyle(button)
        self.fit()

    def set_locked(self, locked: bool) -> None:
        self._locked = locked
        self._show_pause()
        self.lock_button.setVisible(not locked)
        self.theme_button.setVisible(not locked)  # a theme change is a settings change
        self.fit()

    def _show_pause(self) -> None:
        # Pausing is allowed while locked; resuming is not, so Resume is not offered then.
        self.pause_button.setVisible(not (self._paused and self._locked))

    def fit(self) -> None:
        """The fullest form that fits the bar: chip words go first, then the status words and
        the long pause and lock labels, only when there is no room for them."""
        for level in (0, 1, 2):
            self.set_compact(level)
            self._row.invalidate()
            if self._row.sizeHint().width() <= self.width():
                return

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self.fit()

    def set_compact(self, level: int) -> None:
        """0 at full width; 1 hides chip words; 2 also shortens pause and lock to icons."""
        self._compact = level
        for chip in self.chips():
            chip.set_compact(level >= 1)
        self.status_label.setVisible(level < 2)
        self.lock_button.setText("" if level >= 2 else "Lock")
        self._label_pause()

    def _label_pause(self) -> None:
        short = self._compact >= 2
        if self._paused:
            self.pause_button.setText("Resume")
        else:
            self.pause_button.setText("Pause" if short else "Pause everything")
