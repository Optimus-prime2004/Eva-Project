"""Settings for what Eva may do on this PC: the programs it may open, and reading the screen."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, Qt
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QVBoxLayout, QWidget

from eva.core.application import App
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.pages.layout import PageColumn
from eva.desktop.ui.widgets import (
    ElidedLabel,
    Panel,
    SettingRow,
    Toggle,
    button,
    clear_layout,
    label,
    plain_tooltip,
    wrapped,
)

INSTALLED = (
    "Eva also knows {count} programs that Windows lists as installed. Say or type "
    "“open” and the name. Command windows, languages like Python and uninstallers are left out."
)
PROGRAMS = (
    "Eva can open these when you ask, each time after your approval. It passes nothing to a "
    "program and can't use it for you. Adding one needs Windows Hello."
)
QUICK_TEXT = (
    "Volume, brightness, media keys, minimising or switching windows, and showing a page of "
    "Windows settings happen as soon as you ask, also by voice, so anyone Eva hears can use them. "
    "Closing a program, opening one and opening web pages always wait for your approval. Switching "
    "this on needs Windows Hello."
)
WEB = (
    "Eva can open a website or a search in your browser. You see the exact address first, and it "
    "opens only when you approve. Eva never signs in, clicks or fills in anything there."
)
SCREEN = (
    "Adds a button beside the message box. You pick a window or a part of the screen each time, "
    "and Esc cancels. Windows' own reader takes the text out on this PC, in English; the picture "
    "is never kept. No message and no AI can start it."
)


class ToolSettings(QObject):
    def __init__(self, page: PageColumn, controller: DesktopController) -> None:
        super().__init__()
        self._controller, self._tools = controller, controller.tools
        self.pick: Callable[[], str] = lambda: QFileDialog.getOpenFileName(
            None, "Choose a program Eva may open", "", "Programs (*.exe)"
        )[0]
        page.section("Programs Eva can open")
        page.add(wrapped(PROGRAMS, role="small"))
        holder = QWidget()
        self._rows = QVBoxLayout(holder)
        self._rows.setContentsMargins(0, 0, 0, 0)
        page.add(holder)
        self.status = wrapped("", tone="error")
        self.status.hide()
        page.add(self.status)
        self.add_button = button("Add a program")
        self.add_button.clicked.connect(self._add)
        page.box.addWidget(self.add_button, 0, Qt.AlignmentFlag.AlignLeft)
        page.section("Controlling this PC and the web")
        controls = Panel()
        self.quick = Toggle("Do small PC controls without asking each time")
        self.quick.toggled.connect(self._quick)
        controls.add_row(SettingRow("Small controls without asking", QUICK_TEXT, self.quick))
        page.add(controls)
        page.add(wrapped(WEB, role="small"))
        page.section("Reading the screen")
        panel = Panel()
        self.screen = Toggle("Let me pick a part of the screen for Eva to read")
        self.screen.toggled.connect(self._screen)
        panel.add_row(SettingRow("Read a part I pick", SCREEN, self.screen))
        page.add(panel)
        self._tools.programs_changed.connect(self.load)
        controller.settings_changed.connect(self._changed)

    def _changed(self, key: str) -> None:
        if key in ("*", "screen.on", "pc.quick"):
            self.load()

    def load(self) -> None:
        clear_layout(self._rows)
        programs = self._tools.programs()
        self.add_button.setVisible(programs is not None)
        if programs is None:
            self._rows.addWidget(label("Closed until Eva is set up, unlocked and resumed.",
                                       role="small"))  # fmt: skip
        elif programs:
            panel = Panel()
            for app in programs:
                panel.add_row(self._row(app))
            self._rows.addWidget(panel)
            if count := self._tools.installed_programs():
                self._rows.addWidget(wrapped(INSTALLED.format(count=count), role="small"))
        self.quick.blockSignals(True)
        self.quick.setChecked(self._controller.setting("pc.quick") is True)
        self.quick.blockSignals(False)
        self.screen.blockSignals(True)
        self.screen.setChecked(self._controller.setting("screen.on") is True)
        self.screen.setEnabled(self._tools.screen.available)
        self.screen.blockSignals(False)

    def _row(self, app: App) -> QWidget:
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(16, 6, 8, 6)
        row.addWidget(label(app.name))
        where = ElidedLabel(app.program)
        where.setProperty("role", "small")
        where.setToolTip(plain_tooltip(app.program))
        row.addWidget(where, 1)
        start = button("Open", name=f"Ask to open {app.name}", kind="ghost")
        start.clicked.connect(lambda: self._tools.open_program(app.id))
        row.addWidget(start)
        if app.own:
            remove = button("Remove", name=f"Remove {app.name} from the list", kind="ghost")
            remove.clicked.connect(lambda: self._tools.remove_program(app.id))
            row.addWidget(remove)
        return holder

    def _say(self, text: str) -> None:
        self.status.setText(text)
        self.status.setVisible(bool(text))

    def _add(self) -> None:
        if path := self.pick():
            self._tools.add_program(path, lambda _app, problem: self._say(problem))

    def _quick(self, on: bool) -> None:
        self._set("pc.quick", on)

    def _screen(self, on: bool) -> None:
        self._set("screen.on", on)

    def _set(self, key: str, on: bool) -> None:
        def done(_result: object, problem: str) -> None:
            self._say(problem)
            self.load()

        self._controller.set_setting(key, on, done)
