"""Settings: appearance, your name, the quick-ask shortcut, where data lives, what this is."""

from __future__ import annotations

import os
from collections.abc import Mapping

from PySide6.QtCore import Signal
from PySide6.QtGui import QHideEvent, QShowEvent
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QWidget

from eva import BUILD_LABEL, __version__
from eva.core.application import DISPLAY_NAME_MAX, HOTKEY_CHOICES, valid_hotkey
from eva.desktop.ui.controller import SETUP_PROBLEM, DesktopController
from eva.desktop.ui.pages.layout import PageColumn
from eva.desktop.ui.pages.settings_ai import AssistantSettings
from eva.desktop.ui.pages.settings_briefing import BriefingSettings, MailSettings
from eva.desktop.ui.pages.settings_hands import ConversationSettings
from eva.desktop.ui.pages.settings_online import OnlineSettings
from eva.desktop.ui.pages.settings_tools import ToolSettings
from eva.desktop.ui.pages.shortcut import ShortcutRecorder
from eva.desktop.ui.widgets import (
    Panel,
    PathField,
    SegmentedControl,
    SettingRow,
    Toggle,
    button,
    full_height_figures,
    label,
    wrapped,
)

MOTION_CHOICES = (("Follow Windows", None), ("Reduce motion", True), ("Allow motion", False))
THEME_OPTIONS = (
    ("dark", "Arc Blue"),
    ("violet", "Royal Violet"),
    ("light", "Arctic"),
    ("system", "Match Windows"),
)
THEME_ICONS = {"dark": "moon", "violet": "moon", "light": "sun", "system": "monitor"}
TEXT_SIZES = (("90", "Small"), ("100", "Default"), ("112", "Large"), ("125", "Larger"))
NAME_HELP = (
    "Optional. Eva uses it only to greet you. It is stored encrypted on this PC and never "
    "leaves it."
)
NAME_ERROR = f"Use letters, spaces, hyphens, apostrophes or full stops, up to {DISPLAY_NAME_MAX}."


class SettingsPage(QWidget):
    hotkey_changed = Signal(str)
    motion_changed = Signal()
    theme_changed = Signal(str)
    text_scale_changed = Signal(int)
    on_top_changed = Signal(bool)
    reset_position = Signal()
    onboarding_requested = Signal()

    def __init__(self, controller: DesktopController, data_folder: str) -> None:
        super().__init__()
        self._controller = controller
        page = PageColumn(self)

        page.section("Appearance")
        appearance = Panel()
        self.theme_control = SegmentedControl(THEME_OPTIONS, icons=THEME_ICONS)
        self.theme_control.setAccessibleName("Theme")
        self.theme_control.selected.connect(self._theme)
        appearance.add_row(
            SettingRow(
                "Theme", "Match Windows follows your Windows colour mode.", self.theme_control
            )
        )
        self.text_size_control = SegmentedControl(TEXT_SIZES)
        self.text_size_control.setAccessibleName("Text size")
        self.text_size_control.selected.connect(self._text_size)
        appearance.add_row(SettingRow("Text size", "", self.text_size_control))
        self.motion = QComboBox()
        full_height_figures(self.motion)
        self.motion.setAccessibleName("Motion")
        for text, _ in MOTION_CHOICES:
            self.motion.addItem(text)
        self.motion.currentIndexChanged.connect(self._motion_changed)
        appearance.add_row(
            SettingRow("Motion", "Reduce motion keeps Eva's orb and windows still.", self.motion)
        )
        page.add(appearance)

        self._page = page
        self.assistant = AssistantSettings(page, controller)
        self.hands = ConversationSettings(page, controller)
        self.hands.load()
        self.tools = ToolSettings(page, controller)
        self.tools.load()
        self.online = OnlineSettings(page, controller)
        self.briefing = BriefingSettings(page, controller)
        self.mail = MailSettings(page)
        self.online.load()

        page.section("Your name")
        personal = Panel()
        self.name_input = QLineEdit()
        self.name_input.setAccessibleName("Preferred name")
        self.name_input.setPlaceholderText("Not set")
        self.name_input.setMaxLength(DISPLAY_NAME_MAX)
        self.name_input.returnPressed.connect(self._save_name)
        self.name_save_button = button("Save", name="Save name")
        self.name_save_button.clicked.connect(self._save_name)
        name_box = QWidget()
        name_row = QHBoxLayout(name_box)
        name_row.setContentsMargins(0, 0, 0, 0)
        name_row.addWidget(self.name_input, 1)
        name_row.addWidget(self.name_save_button)
        name_box.setMinimumWidth(280)
        personal.add_row(SettingRow("Preferred name", NAME_HELP, name_box))
        page.add(personal)
        self.name_status = label("", role="small")
        self.name_status.setAccessibleDescription("Name status")
        self.name_status.setVisible(False)  # takes no room until there is something to say
        page.add(self.name_status)

        page.section("Quick ask")
        quick = Panel()
        self.hotkey = QComboBox()
        full_height_figures(self.hotkey)
        self.hotkey.setAccessibleName("Global shortcut")
        self.hotkey.currentTextChanged.connect(self._hotkey_picked)
        self.record_button = ShortcutRecorder("Record a new quick-ask shortcut")
        self.record_button.recorded.connect(self._hotkey_recorded)
        keys = QWidget()
        keys_row = QHBoxLayout(keys)
        keys_row.setContentsMargins(0, 0, 0, 0)
        keys_row.addWidget(self.hotkey)
        keys_row.addWidget(self.record_button)
        quick.add_row(
            SettingRow(
                "Shortcut",
                "Opens quick ask from anywhere in Windows. Use two or more of Ctrl, Alt, Shift "
                "and Win with a letter, digit, F1 to F12 or Space.",
                keys,
            )
        )
        self.hotkey_status = wrapped("Not registered in this session.", role="small")
        self.hotkey_status.setAccessibleDescription("Shortcut status")
        quick.add_row(_padded(self.hotkey_status))
        self.on_top_toggle = Toggle("Keep quick ask above other windows")
        self.on_top_toggle.toggled.connect(self._on_top)
        quick.add_row(SettingRow("Keep above other windows", "", self.on_top_toggle))
        self.reset_position_button = button("Reset position", name="Reset quick ask position")
        self.reset_position_button.clicked.connect(self._reset_position)
        quick.add_row(
            SettingRow(
                "Position",
                "Drag quick ask by its handle; Eva remembers where you put it.",
                self.reset_position_button,
            )
        )
        page.add(quick)

        page.section("Welcome tour")
        tour = Panel()
        self.tour_button = button("Show the tour", name="Show the welcome tour again")
        self.tour_button.clicked.connect(self.onboarding_requested)
        tour.add_row(
            SettingRow("Welcome tour", "See the first-run introduction again.", self.tour_button)
        )
        page.add(tour)

        page.section("About")
        about = Panel()
        folder = PathField(display_path(data_folder))
        folder.setAccessibleName("Data folder")
        about.add_row(SettingRow("Data folder", "Eva's encrypted database, key and logs.", folder))
        about.add_row(
            SettingRow(
                "Android app",
                "Android release unavailable. There is no verified signed release yet.",
            )
        )
        about.add_row(SettingRow("Version", f"Eva {__version__}, {BUILD_LABEL}"))
        page.add(about)
        page.finish()
        controller.settings_changed.connect(self._settings_changed)
        self.load()

    # -- loading ----------------------------------------------------------------------------

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        self.assistant.look()
        self.hands.load()

    def hideEvent(self, event: QHideEvent) -> None:  # noqa: N802 - Qt override
        super().hideEvent(event)
        self.hands.leave()

    def show_voice(self) -> None:
        """Scroll to where the microphone is switched on."""
        self._page.scroll.ensureWidgetVisible(self.assistant.voice_heading, 0, 0)
        bar = self._page.scroll.verticalScrollBar()
        bar.setValue(self.assistant.voice_heading.y())
        self.assistant.microphone.setFocus()

    def load(self) -> None:
        c = self._controller
        self.assistant.load()
        self.hands.load()
        self.tools.load()
        theme = c.setting("ui.theme")
        self.theme_control.set_value(theme if isinstance(theme, str) else "system")
        scale = c.setting("ui.text_scale")
        self.text_size_control.set_value(str(scale if isinstance(scale, int) else 100))
        motion = c.setting("ui.reduce_motion")
        values: list[object] = [v for _, v in MOTION_CHOICES]
        self.motion.blockSignals(True)
        self.motion.setCurrentIndex(values.index(motion) if motion in values else 0)
        self.motion.blockSignals(False)
        self.name_input.setText(c.display_name() or "")
        hotkey = c.setting("ui.hotkey")
        self._fill_hotkeys(hotkey if isinstance(hotkey, str) else HOTKEY_CHOICES[0])
        on_top = c.setting("ui.quick_ask_on_top")
        self.on_top_toggle.blockSignals(True)
        self.on_top_toggle.setChecked(on_top is not False)
        self.on_top_toggle.blockSignals(False)

    def _fill_hotkeys(self, current: str) -> None:
        self.hotkey.blockSignals(True)
        self.hotkey.clear()
        choices = list(HOTKEY_CHOICES)
        if current not in choices:
            choices.append(current)
        self.hotkey.addItems(choices)
        self.hotkey.setCurrentText(current)
        self.hotkey.blockSignals(False)

    def _settings_changed(self, key: str) -> None:
        if key == "*":
            self.load()

    def set_hotkey_status(self, text: str) -> None:
        self.hotkey_status.setText(text)

    # -- changes ----------------------------------------------------------------------------

    def _theme(self, mode: str) -> None:
        if self._controller.set_setting("ui.theme", mode):
            self.theme_changed.emit(mode)

    def _text_size(self, value: str) -> None:
        if self._controller.set_setting("ui.text_scale", int(value)):
            self.text_scale_changed.emit(int(value))

    def _motion_changed(self, index: int) -> None:
        if self._controller.set_setting("ui.reduce_motion", MOTION_CHOICES[index][1]):
            self.motion_changed.emit()

    def forget(self) -> None:
        """Drop what was typed but not saved."""
        self.name_status.setVisible(False)
        self.name_input.setText(self._controller.display_name() or "")

    def _save_name(self) -> None:
        text = self.name_input.text().strip()
        if self._controller.set_display_name(text or None):
            self.name_status.setText("Saved." if text else "Name removed.")
        else:
            self.name_status.setText(SETUP_PROBLEM if self._controller.needs_setup else NAME_ERROR)
        self.name_status.setVisible(True)

    def _hotkey_picked(self, text: str) -> None:
        if text and self._controller.set_setting("ui.hotkey", text):
            self.hotkey_changed.emit(text)

    def _hotkey_recorded(self, text: str) -> None:
        if not valid_hotkey(text):
            self.set_hotkey_status(
                f"{text} can't be used. Hold two or more of Ctrl, Alt, Shift and Win, then "
                "press a letter, digit, F1 to F12 or Space."
            )
            return
        if self._controller.set_setting("ui.hotkey", text):
            self._fill_hotkeys(text)
            self.hotkey_changed.emit(text)

    def _on_top(self, on: bool) -> None:
        if self._controller.set_setting("ui.quick_ask_on_top", on):
            self.on_top_changed.emit(on)

    def _reset_position(self) -> None:
        if self._controller.set_setting("ui.quick_ask_pos", None):
            self.reset_position.emit()


def _padded(widget: QWidget) -> QWidget:
    holder = QWidget()
    row = QHBoxLayout(holder)
    row.setContentsMargins(16, 4, 16, 10)
    row.addWidget(widget)
    return holder


def display_path(path: str, env: Mapping[str, str] | None = None) -> str:
    """The data folder as Explorer accepts it, without the Windows account name, so a
    screenshot or screen share of Settings doesn't reveal it."""
    env = os.environ if env is None else env
    for variable in ("LOCALAPPDATA", "USERPROFILE"):
        base = env.get(variable, "").rstrip("\\")
        if not base:
            continue
        lowered, prefix = path.lower(), base.lower()
        if lowered == prefix or lowered.startswith(prefix + "\\"):
            return f"%{variable}%" + path[len(base) :]
    return path
