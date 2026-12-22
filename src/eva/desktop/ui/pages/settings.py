"""Settings: motion, the global shortcut, where data lives, and what this build is."""

from __future__ import annotations

import os
from collections.abc import Mapping

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QGridLayout, QVBoxLayout, QWidget

from eva import BUILD_LABEL, __version__
from eva.core.application import HOTKEY_CHOICES
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.widgets import full_height_figures, label, rule, wrapped

MOTION_CHOICES = (("Follow Windows", None), ("Reduce motion", True), ("Allow motion", False))


class SettingsPage(QWidget):
    hotkey_changed = Signal(str)
    motion_changed = Signal()

    def __init__(self, controller: DesktopController, data_folder: str) -> None:
        super().__init__()
        self._controller = controller
        settings = controller.core.settings

        self.motion = QComboBox()
        full_height_figures(self.motion)
        self.motion.setAccessibleName("Motion")
        for text, _ in MOTION_CHOICES:
            self.motion.addItem(text)
        current_motion = settings.get("ui.reduce_motion")
        values: list[object] = [v for _, v in MOTION_CHOICES]
        self.motion.setCurrentIndex(values.index(current_motion) if current_motion in values else 0)
        self.motion.currentIndexChanged.connect(self._motion_changed)

        self.hotkey = QComboBox()
        full_height_figures(self.hotkey)
        self.hotkey.setAccessibleName("Global shortcut")
        self.hotkey.addItems(list(HOTKEY_CHOICES))
        current_hotkey = settings.get("ui.hotkey")
        if isinstance(current_hotkey, str) and current_hotkey in HOTKEY_CHOICES:
            self.hotkey.setCurrentText(current_hotkey)
        self.hotkey.currentTextChanged.connect(self._hotkey_changed)
        self.hotkey_status = label("Not registered in this session.", role="small")

        grid = QGridLayout()
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(12)
        grid.addWidget(label("Motion"), 0, 0)
        grid.addWidget(self.motion, 0, 1)
        grid.addWidget(label("Global shortcut"), 1, 0)
        grid.addWidget(self.hotkey, 1, 1)
        grid.addWidget(self.hotkey_status, 2, 1)
        grid.setColumnStretch(2, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 24, 32, 24)
        layout.setSpacing(14)
        layout.addWidget(label("Settings", role="pageTitle"))
        layout.addLayout(grid)
        layout.addWidget(
            wrapped("The shortcut opens the quick-ask bar from anywhere in Windows.", role="small")
        )
        layout.addWidget(rule())
        layout.addWidget(label("Data folder", role="section"))
        folder = label(display_path(data_folder), role="mono")
        folder.setAccessibleName("Data folder")
        layout.addWidget(folder)
        layout.addWidget(rule())
        layout.addWidget(label("Android app", role="section"))
        layout.addWidget(
            wrapped(
                "Android release unavailable. There is no verified signed release yet.",
                role="small",
            )
        )
        layout.addWidget(rule())
        layout.addWidget(label("About", role="section"))
        layout.addWidget(label(f"Eva {__version__}, {BUILD_LABEL}", role="small"))
        layout.addStretch(1)

    def set_hotkey_status(self, text: str) -> None:
        self.hotkey_status.setText(text)

    def _motion_changed(self, index: int) -> None:
        self._controller.core.settings.set("ui.reduce_motion", MOTION_CHOICES[index][1])
        self.motion_changed.emit()

    def _hotkey_changed(self, text: str) -> None:
        self._controller.core.settings.set("ui.hotkey", text)
        self.hotkey_changed.emit(text)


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
