"""The owner teaches Eva their voice: they agree, read five sentences, and confirm.

Nothing is recorded before they agree, and only while they hold the reading open themselves. The
sound is turned into numbers and forgotten; the numbers are kept only after the owner confirms.
"""

from __future__ import annotations

from PySide6.QtGui import QHideEvent
from PySide6.QtWidgets import QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from eva.core.voice.owner import SAMPLES, SENTENCES, SHORTEST_SAMPLE, Print, fits
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.identity_dialogs import FittedDialog, _step_page
from eva.desktop.ui.onboarding import point_row
from eva.desktop.ui.widgets import Panel, SettingRow, Toggle, button, scrolled, wrapped

POINTS = (
    (
        "microphone",
        "You read five sentences",
        "Eva listens only between Start and Done. Sit where you usually do, and speak as usual.",
    ),
    (
        "shield_check",
        "It stays on this PC",
        "Eva keeps numbers that describe your voice, encrypted, and not the recordings. You can "
        "delete them at any time.",
    ),
    (
        "alert",
        "It is a filter, not a lock",
        "A recording of you or a similar voice can pass. So it never approves or unlocks "
        "anything: that stays with Windows Hello.",
    ),
)
AGREE = "I agree that Eva makes a profile of my voice and keeps it on this PC."
READ = "Read this aloud"
TOO_SHORT = "That was short. Please read the whole sentence."
NOT_ALIKE = "That didn't sound like the sentences before. Please read it again, alone and close by."
DONE = (
    "Your voice profile is ready. When you save it, Eva answers only your voice. If Eva often "
    "doesn't recognise you, make the check less strict, or make the profile again."
)


class VoiceDialog(FittedDialog):
    """Its result is what the controller saved; a lock, a pause or closing it leaves nothing."""

    def __init__(self, controller: DesktopController, parent: QWidget | None) -> None:
        super().__init__(parent, "Teach Eva your voice")
        self._controller = controller
        self._prints: list[Print] = []
        self._reading = self._busy = False
        self._stack = QStackedWidget()
        for page, name in (
            (self._agree_page(), "AgreeStep"),
            (self._read_page(), "ReadStep"),
            (self._save_page(), "SaveStep"),
        ):
            self._stack.addWidget(scrolled(page, name))
        self.status = wrapped("", role="small")
        self.status.setAccessibleDescription("Voice profile status")
        self.cancel = button("Cancel", kind="ghost")
        self.main = button("Continue", kind="primary")
        self.main.setDefault(True)
        self.main.setEnabled(False)
        self.cancel.clicked.connect(self.reject)
        self.main.clicked.connect(self._main)
        footer = QHBoxLayout()
        footer.addStretch(1)
        footer.addWidget(self.cancel)
        footer.addWidget(self.main)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 22)
        layout.setSpacing(14)
        layout.addWidget(self._stack, 1)
        layout.addWidget(self.status)
        layout.addLayout(footer)
        controller.controls_changed.connect(self.reject)  # Lock and Pause close it
        controller.voice.sampling = True  # reading "Hey Eva" aloud mustn't wake it

    def _agree_page(self) -> QWidget:
        page, box = _step_page("microphone", "Answer only my voice")
        for point in POINTS:
            box.addWidget(point_row(*point))
        self.agree = Toggle(AGREE)
        self.agree.toggled.connect(lambda on: self.main.setEnabled(on))
        panel = Panel()
        panel.add_row(SettingRow(AGREE, "", self.agree))
        box.addWidget(panel)
        box.addStretch(1)
        return page

    def _read_page(self) -> QWidget:
        page, box = _step_page("microphone", READ)
        self.count = wrapped("", role="small")
        self.sentence = wrapped("", role="title")
        box.addWidget(self.count)
        box.addWidget(self.sentence)
        box.addStretch(1)
        return page

    def _save_page(self) -> QWidget:
        page, box = _step_page("shield_check", "Ready")
        box.addWidget(wrapped(DONE))
        box.addStretch(1)
        return page

    # -- steps --------------------------------------------------------------------------------

    def _main(self) -> None:
        page = self._stack.currentIndex()
        if page == 0:
            self._stack.setCurrentIndex(1)
            self._next()
        elif page == 1:
            self._read()
        else:
            self._save()

    def _next(self) -> None:
        at = len(self._prints)
        if at == SAMPLES:
            self._stack.setCurrentIndex(2)
            self.main.setText("Save my voice profile")
            return
        self.count.setText(f"Sentence {at + 1} of {SAMPLES}")
        self.sentence.setText(SENTENCES[at])
        self.main.setText("Start")

    def _read(self) -> None:
        voice = self._controller.voice
        if self._reading:
            self._reading, self._busy = False, True
            self.main.setText("Start")
            self.main.setEnabled(False)
            self.status.setText("One moment…")
            voice.release()
            return
        if voice.sample(self._heard):
            self._reading = True
            self.main.setText("Done")
            self.status.setText("Eva is listening. Read the sentence, then choose Done.")
        else:
            self.status.setText("The microphone is off, so Eva can't listen.")

    def _heard(self, found: tuple[Print, float] | None, problem: str) -> None:
        self._reading = self._busy = False
        self.main.setEnabled(True)
        self.main.setText("Start")
        if found is None:
            self.status.setText(problem)
            return
        one, length = found
        if length < SHORTEST_SAMPLE:
            self.status.setText(TOO_SHORT)
        elif not fits(self._prints, one):
            self.status.setText(NOT_ALIKE)
        else:
            self.status.setText("")
            self._prints.append(one)
            self._next()

    def _save(self) -> None:
        def saved(ok: bool | None, problem: str) -> None:
            self.main.setEnabled(True)
            if ok:
                self.accept()
            else:
                self.status.setText(problem)

        self.main.setEnabled(False)
        self._controller.save_voice(tuple(self._prints), saved)

    def hideEvent(self, event: QHideEvent) -> None:  # noqa: N802 - Qt override
        super().hideEvent(event)
        self._controller.voice.stop_sample()
        self._prints.clear()
