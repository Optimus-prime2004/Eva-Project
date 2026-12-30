"""Settings for looking things up online: the switch, who is asked what, and the usual place."""

from __future__ import annotations

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QWidget

from eva.core.application import told_text
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.pages.layout import PageColumn
from eva.desktop.ui.pages.settings_ai import Bound
from eva.desktop.ui.widgets import Panel, SettingRow, button, wrapped

INTRO = (
    "Everything else in Eva stays on this PC. This lets it ask one public service at a time when "
    "you ask for the weather, exchange rates, headlines, a Wikipedia article or a page you name."
)
SWITCH = (
    "Needs Windows Hello to switch on. Eva never sends your messages, contacts, notes or files, "
    "asks nothing in Private mode, in a temporary conversation or with a workspace open, and shows "
    "where each answer is from."
)
PLACE = (
    "Used for “what's the weather?” without a place, and then told to Open-Meteo. Kept encrypted. "
    "Leave it empty to be asked each time."
)
FREE = (
    "The weather service is free for personal use only. Selling Eva would need a paid plan there."
)


class OnlineSettings(QObject):
    def __init__(self, page: PageColumn, controller: DesktopController) -> None:
        super().__init__()
        self._controller = controller
        self._status = wrapped("", role="small")
        self._status.hide()
        self._bound = Bound(controller, self._say)
        page.section("Online")
        page.add(wrapped(INTRO, role="small"))
        page.add(self._status)
        panel = Panel()
        self.toggle = self._bound.toggle("live.on", "Let Eva look things up online")
        panel.add_row(SettingRow("Look things up online", SWITCH, self.toggle))
        self.place = QLineEdit()
        self.place.setAccessibleName("Your usual place")
        self.place.setPlaceholderText("For example: Chennai")
        self.place.returnPressed.connect(self._save_place)
        save = button("Save", name="Save your usual place")
        save.clicked.connect(self._save_place)
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.place, 1)
        row.addWidget(save)
        box.setMinimumWidth(280)
        panel.add_row(SettingRow("Your usual place", PLACE, box))
        page.add(panel)
        asked = "\n".join(f"{what}: {who} is told {told}." for what, who, told in told_text())
        page.add(wrapped(asked, role="small"))
        page.add(wrapped(FREE, role="small"))
        controller.settings_changed.connect(self._changed)
        controller.controls_changed.connect(self.load)
        controller.data_deleted.connect(self.load)

    def load(self) -> None:
        self._bound.load()
        place = self._controller.place()
        self.place.setEnabled(place is not None)  # None: closed while Eva is locked
        self.place.setText(place or "")

    def _changed(self, key: str) -> None:
        if key in ("*", "live.on"):
            self._bound.load()

    def _save_place(self) -> None:
        self._say(self._controller.set_place(self.place.text()))

    def _say(self, text: str) -> None:
        self._status.setText(text)
        self._status.setVisible(bool(text))
