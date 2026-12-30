"""The top bar: where you are, Eva's state, what stays local, theme, pause and lock."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QResizeEvent
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QWidget

from eva.desktop.ui.icons import icon
from eva.desktop.ui.orb import Orb, OrbState
from eva.desktop.ui.widgets import (
    Chip,
    ElidedLabel,
    IconButton,
    ink,
    label,
    on_theme_change,
    popup_menu,
    restyle,
)

THEME_CHOICES = (
    ("dark", "Arc Blue", "moon"),
    ("violet", "Royal Violet", "moon"),
    ("light", "Arctic", "sun"),
    ("system", "Match Windows", "monitor"),
)
LOCAL_TIP = (
    "Eva understands requests with rules that run on this PC. "
    "Nothing you type is sent to an AI service."
)
MODEL_TIP = (
    "Answers come from {model}, an AI model on this PC. Only a web search you approve leaves "
    "this PC."
)
NETWORK_TIP = (
    "Eva doesn't connect to the internet unless you let it look things up online, in Settings. An "
    "AI model runs on this PC. Web pages you approve open in your browser."
)
OFFLINE = ("No internet", NETWORK_TIP)
ONLINE = (
    "Online by request",
    "Eva may ask one public service at a time, and only when you ask for something like the "
    "weather or the news. You can switch this off in Settings, Online.",
)
MIC_OFF = ("Mic off", "The microphone is off. You can switch on push to talk in Settings.")
MIC_READY = ("Push to talk", "The microphone is open only while you hold Talk.")
MIC_WAITING = (
    "Mic open, waiting",
    "The microphone is open and listens only for the ways to wake Eva that you chose. Nothing is "
    "kept or sent anywhere. Switch it off in Settings, or lock or pause Eva.",
)
MIC_OPEN = ("Listening", "The microphone is open now, and Eva listens to what you say.")
SCREEN_READY = (
    "Screen by choice",
    "Eva can read only the part of the screen you pick, when you pick it.",
)
SCREEN_ACTIVE = (
    "Reading the screen",
    "You are picking a part of the screen, or Eva is reading it.",
)
HEIGHT = 60
SHORT = 42  # in a short window the page needs the room more


class TopBar(QWidget):
    theme_requested = Signal(str)
    full_screen_requested = Signal()

    def __init__(self, *, reduce_motion: bool) -> None:
        super().__init__()
        self.setObjectName("TopBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(HEIGHT)
        row = self._row = QHBoxLayout(self)
        row.setContentsMargins(24, 0, 16, 0)
        row.setSpacing(12)

        self.title_label = label("Home", role="pageTitle")
        self.title_label.setAccessibleDescription("Page")
        self.orb = Orb(28, reduce_motion=reduce_motion)
        self.orb.setToolTip(f"Eva status: {OrbState.READY.label}")
        self.status_label = ElidedLabel(OrbState.READY.label)
        self.status_label.setProperty("role", "small")
        self.status_label.setAccessibleDescription("Eva status")
        row.addWidget(self.title_label)
        self._title_gap = row.count()
        row.addSpacing(8)
        row.addWidget(self.orb)
        row.addWidget(self.status_label)
        row.addStretch(1)

        self.local_chip = Chip("chip", "On this PC", LOCAL_TIP)
        self.network_chip = Chip("no_network", *OFFLINE)
        self.microphone_chip = Chip("microphone", *MIC_OFF)
        row.addWidget(self.local_chip)
        row.addWidget(self.network_chip)
        row.addWidget(self.microphone_chip)
        self.screen_chip = Chip("pick", *SCREEN_READY)
        self._screen = False
        row.addWidget(self.screen_chip)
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
        self.full_screen_button = IconButton("full_screen", "Full screen (F11)")
        self.full_screen_button.clicked.connect(self.full_screen_requested)
        row.addWidget(self.full_screen_button)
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

    def set_short(self, short: bool) -> None:
        self.setFixedHeight(SHORT if short else HEIGHT)

    def chips(self) -> list[Chip]:
        """Those that say something now: the screen has none until it is allowed."""
        chips = [self.local_chip, self.network_chip, self.microphone_chip]
        return [*chips, self.screen_chip] if self._screen else chips

    def set_model(self, model: str | None) -> None:
        """Who answers: Eva's own rules, or the model the owner chose."""
        tip = LOCAL_TIP if model is None else MODEL_TIP.format(model=model)
        self.local_chip.set_words("On this PC", tip)

    def set_microphone(self, *, allowed: bool, listening: bool, waiting: bool = False) -> None:
        words = MIC_READY if allowed else MIC_OFF
        self.microphone_chip.set_words(
            *(MIC_OPEN if listening else MIC_WAITING if waiting else words)
        )
        self.fit()

    def set_online(self, allowed: bool) -> None:
        self.network_chip.set_words(*(ONLINE if allowed else OFFLINE))
        self.network_chip.icon.set_icon("network" if allowed else "no_network")
        self.fit()

    def set_screen(self, *, allowed: bool, active: bool) -> None:
        self._screen = allowed or active
        self.screen_chip.setVisible(self._screen)
        self.screen_chip.set_words(*(SCREEN_ACTIVE if active else SCREEN_READY))
        self.fit()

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
        colour = ink("text_muted")
        for action in self._actions.values():
            action.setIcon(icon(str(action.data()), colour))
        self._menu.popup(self.theme_button.mapToGlobal(self.theme_button.rect().bottomLeft()))

    def set_title(self, title: str) -> None:
        self.title_label.setText(title)
        self.fit()  # a longer title may need the short forms

    def set_state(self, state: OrbState) -> None:
        self.orb.set_state(state)
        self.orb.setToolTip(f"Eva status: {state.label}")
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
        """The fullest form that fits the bar; see set_compact for what goes first."""
        for level in range(6):
            self.set_compact(level)
            self._row.invalidate()
            if self._row.sizeHint().width() <= self.width():
                return

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self.fit()

    def set_compact(self, level: int) -> None:
        """0 at full width; 1 hides chip words; 2 shortens Pause and makes Lock an icon; 3 hides
        the page title (the sidebar still marks the page) and full screen (F11 works); 4 hides the
        privacy chips (the Privacy page says the same); 5 hides the theme button (Settings has
        it). The status
        word, Pause and Lock stay at every width, so the state never shows by colour alone."""
        self._compact = level
        for chip in self.chips():
            chip.set_compact(level >= 1)
            chip.setVisible(level < 4)
        self.lock_button.setText("" if level >= 2 else "Lock")
        self.title_label.setVisible(level < 3)
        gap = self._row.itemAt(self._title_gap)
        spacer = gap.spacerItem() if gap is not None else None
        if spacer is not None:
            spacer.changeSize(8 if level < 3 else 0, 0)
        self.theme_button.setVisible(level < 5 and not self._locked)
        self.full_screen_button.setVisible(level < 3)
        self._row.setContentsMargins(24 if level < 3 else 12, 0, 16 if level < 3 else 12, 0)
        self._label_pause()

    def _label_pause(self) -> None:
        short = self._compact >= 2
        if self._paused:
            self.pause_button.setText("Resume")
        else:
            self.pause_button.setText("Pause" if short else "Pause everything")
