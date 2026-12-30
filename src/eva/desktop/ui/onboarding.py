"""First-launch welcome: what Eva is, a few choices, and how to stay in control.

Nothing personal is collected unless the owner types it: the name field starts empty and says
exactly where the name goes.
"""

from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QGuiApplication, QShowEvent
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLineEdit, QStackedWidget, QVBoxLayout, QWidget

from eva.core.application import DISPLAY_NAME_MAX
from eva.desktop.ui.brand import app_icon
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.orb import Orb, OrbState
from eva.desktop.ui.pages.settings import THEME_ICONS
from eva.desktop.ui.pages.settings import THEME_OPTIONS as THEMES
from eva.desktop.ui.widgets import (
    IconLabel,
    SegmentedControl,
    Toggle,
    button,
    fit_window,
    label,
    scrolled,
    wrapped,
)

PREFERRED = QSize(560, 520)  # its size wherever the screen has room

WELCOME_POINTS = (
    (
        "chip",
        "Runs on this PC",
        "Requests are understood on this computer. Eva looks nothing up online until you switch "
        "that on. An AI model on this PC is optional, and off until you choose one.",
    ),
    (
        "shield_check",
        "Asks before it acts",
        "Each action opens Eva's own approval window. You approve it once, or deny it.",
    ),
    (
        "microphone",
        "Listens only when you allow it",
        "The microphone is off until you switch it on in Settings. Eva never uses the camera, and "
        "reads only the files, or the part of the screen, that you choose.",
    ),
)
CONTROL_POINTS = (
    (
        "pause",
        "Pause everything",
        "Cancels waiting requests, blocks new ones and hides reminder text until you resume.",
    ),
    (
        "lock",
        "Lock",
        "Hides Eva's content and refuses private actions. Once Windows Hello is set up, Eva also "
        "locks when Windows locks or goes to sleep.",
    ),
    (
        "trash",
        "Your data, your call",
        "Privacy and security shows what Eva keeps, for how long, and lets you delete it.",
    ),
)
SHORTCUT_TEXT = "Opens a small box from anywhere in Windows. You can change it in Settings."
NAME_NOTE = (
    "Optional. Eva uses it only to greet you, keeps it encrypted on this PC and never sends it "
    "anywhere. Leave it blank to skip."
)


NAME_LATER = "You can add your name in Settings once Windows Hello is set up."


def point_row(icon_name: str, title: str, text: str) -> QWidget:
    row = QWidget()
    box = QHBoxLayout(row)
    box.setContentsMargins(0, 0, 0, 0)
    box.setSpacing(12)
    box.addWidget(IconLabel(icon_name, role="accent_text", size=22), 0, Qt.AlignmentFlag.AlignTop)
    words = QVBoxLayout()
    words.setSpacing(2)
    words.addWidget(wrapped(title))
    words.addWidget(wrapped(text, role="small"))
    box.addLayout(words, 1)
    return row


class OnboardingDialog(QDialog):
    theme_chosen = Signal(str)
    finished_tour = Signal()

    def __init__(
        self, controller: DesktopController, shortcut: str, parent: QWidget | None
    ) -> None:
        super().__init__(parent)
        self._controller = controller
        self.setWindowTitle("Welcome to Eva")
        self.setWindowIcon(app_icon())
        self.setAccessibleName("Welcome to Eva")
        self.setMinimumWidth(460)
        self._fitted = False

        # Each step scrolls above a fixed footer, so Next and Skip stay on a short screen.
        self._stack = QStackedWidget()
        self._stack.addWidget(scrolled(self._welcome(), "WelcomeStep"))
        self._stack.addWidget(scrolled(self._yours(), "YoursStep"))
        self._stack.addWidget(scrolled(self._control(shortcut), "ControlStep"))

        self.step_label = label("", role="caption")
        self.skip_button = button("Skip", name="Skip the welcome tour", kind="ghost")
        self.back_button = button("Back", name="Previous step")
        self.next_button = button("Next", name="Next step", kind="primary")
        self.skip_button.clicked.connect(self._skip)
        self.back_button.clicked.connect(lambda: self._go(self.step() - 1))
        self.next_button.clicked.connect(self._next)
        self.next_button.setDefault(True)
        footer = QHBoxLayout()
        footer.addWidget(self.step_label, 1)
        footer.addWidget(self.skip_button)
        footer.addWidget(self.back_button)
        footer.addWidget(self.next_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 22)
        layout.setSpacing(16)
        layout.addWidget(self._stack, 1)
        layout.addLayout(footer)
        self._go(0)

    def fit_to(self, area: QRect) -> None:
        fit_window(self, area, self.sizeHint().expandedTo(PREFERRED))

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        if not self._fitted:
            self._fitted = True
            screen = self.screen() or QGuiApplication.primaryScreen()
            if screen is not None:
                self.fit_to(screen.availableGeometry())

    # -- steps ----------------------------------------------------------------------------

    def _welcome(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setSpacing(14)
        orb = Orb(96, reduce_motion=True)
        orb.set_state(OrbState.READY)
        box.addWidget(orb, 0, Qt.AlignmentFlag.AlignHCenter)
        title = label("Meet Eva", role="title")
        title.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        box.addWidget(title)
        lead = wrapped("A private assistant that lives on this PC.", role="muted")
        lead.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        box.addWidget(lead)
        box.addSpacing(8)
        for point in WELCOME_POINTS:
            box.addWidget(point_row(*point))
        box.addStretch(1)
        return page

    def _yours(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setSpacing(12)
        box.addWidget(label("Make it yours", role="title"))
        box.addWidget(label("Theme", role="section"))
        self.theme_control = SegmentedControl(THEMES, icons=THEME_ICONS)
        self.theme_control.setAccessibleName("Theme")
        current = self._controller.setting("ui.theme")
        self.theme_control.set_value(current if isinstance(current, str) else "system")
        self.theme_control.selected.connect(self._theme)
        box.addWidget(self.theme_control)
        box.addSpacing(6)
        # The name is private data, so it can be saved only once there is an owner.
        asks_name = not self._controller.needs_setup
        name_heading = label("What should Eva call you?", role="section")
        box.addWidget(name_heading)
        self.name_input = QLineEdit()
        self.name_input.setAccessibleName("Preferred name (optional)")
        self.name_input.setPlaceholderText("Optional")
        self.name_input.setMaxLength(DISPLAY_NAME_MAX)
        box.addWidget(self.name_input)
        name_note = wrapped(NAME_NOTE if asks_name else NAME_LATER, role="small")
        box.addWidget(name_note)
        self.name_input.setVisible(asks_name)
        self.name_error = label("", tone="error")
        self.name_error.setVisible(False)
        box.addWidget(self.name_error)
        box.addSpacing(6)
        motion = QHBoxLayout()
        self.motion_toggle = Toggle("Reduce motion")
        motion.addWidget(wrapped("Reduce motion: keep the orb and windows still."), 1)
        motion.addWidget(self.motion_toggle)
        box.addLayout(motion)
        box.addStretch(1)
        return page

    def _control(self, shortcut: str) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setSpacing(14)
        box.addWidget(label("You stay in control", role="title"))
        box.addWidget(point_row("keyboard", f"Quick ask: {shortcut}", SHORTCUT_TEXT))
        for point in CONTROL_POINTS:
            box.addWidget(point_row(*point))
        box.addStretch(1)
        return page

    # -- navigation -----------------------------------------------------------------------

    def step(self) -> int:
        return self._stack.currentIndex()

    def step_count(self) -> int:
        return self._stack.count()

    def _go(self, index: int) -> None:
        index = max(0, min(index, self.step_count() - 1))
        self._stack.setCurrentIndex(index)
        last = index == self.step_count() - 1
        self.back_button.setVisible(index > 0)
        self.next_button.setText("Start using Eva" if last else "Next")
        self.next_button.setAccessibleName("Finish the welcome tour" if last else "Next step")
        self.step_label.setText(f"Step {index + 1} of {self.step_count()}")

    def _next(self) -> None:
        if self.step() < self.step_count() - 1:
            self._go(self.step() + 1)
            return
        self._finish()

    def _theme(self, mode: str) -> None:
        if self._controller.set_setting("ui.theme", mode):
            self.theme_chosen.emit(mode)

    def _finish(self) -> None:
        name = self.name_input.text().strip()
        if name and not self._controller.set_display_name(name):
            self.name_error.setText("Use letters, spaces, hyphens or apostrophes only.")
            self.name_error.setVisible(True)
            self._go(1)
            return
        if self.motion_toggle.isChecked():
            self._controller.set_setting("ui.reduce_motion", True)
        self._done()

    def _skip(self) -> None:
        self._done()

    def _done(self) -> None:
        self._controller.set_setting("ui.onboarded", True)
        self.finished_tour.emit()
        self.accept()
