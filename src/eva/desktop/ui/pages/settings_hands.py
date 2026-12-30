"""Settings for talking with Eva hands-free. Listening in the background is off until the owner
switches it on, and this is where Eva says what that means."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QHBoxLayout, QWidget

from eva.core.application import OWNER_LEVEL, OWNER_ONLY, valid_hotkey
from eva.core.voice.claps import Clap, suggest
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.dialogs import Confirmation, ask_confirmation
from eva.desktop.ui.pages.layout import PageColumn
from eva.desktop.ui.pages.settings_ai import Bound
from eva.desktop.ui.pages.shortcut import ShortcutRecorder
from eva.desktop.ui.widgets import Panel, SettingRow, Toggle, button, wrapped

INTRO = (
    "Talk with Eva without the mouse or keyboard. It can never approve, unlock or resume anything "
    "by voice or by clapping."
)
ALWAYS = (
    "The wake phrase and two claps need the microphone to stay open while Eva waits. Eva checks "
    "the sound on this PC, a twentieth of a second at a time, and then drops it: nothing is "
    "recorded or sent. The microphone closes when you switch these off, pause or lock Eva, when "
    "Windows locks, and when Eva closes."
)
NO_WAKE = "Not available: the small model that listens for the name isn't on this PC."
NO_OWNER = "Not available: the model that tells voices apart isn't on this PC."
ONLY_ME = (
    "Eva doesn't answer other voices. Anybody can still say stop. A recording of you can pass, so "
    "this approves nothing: that stays with Windows Hello."
)
NO_PROFILE = "Eva doesn't know your voice yet."
FORGET_VOICE = Confirmation(
    "Delete your voice profile?",
    "Eva forgets what your voice sounds like, and answers every voice again.",
    "Delete voice profile",
)
WAKE = (
    "Say “Hey Eva”, “Hello Eva”, “Eva, turn on” or “Eva, wake up”. Experimental: names that sound "
    "alike, such as “Ava”, can wake Eva too. Waking only starts listening."
)
NEEDS_MIC = "Switch on the microphone under Voice first."
TRY = "Clap twice, three or four times over. Eva shows what it hears and starts nothing."
START = "Eva starts in the notification area. It starts locked, and listens only after you unlock."


class ConversationSettings(QObject):
    talk_key_changed = Signal(str)

    def __init__(self, page: PageColumn, controller: DesktopController) -> None:
        super().__init__()
        self._controller = controller
        self.ask: Callable[[Confirmation], bool] = lambda question: ask_confirmation(
            self.teach.window(), question
        )
        self._claps: list[Clap] = []
        self.wake_rows: list[SettingRow] = []
        self._status = wrapped("", tone="error")
        self._status.hide()
        self._bound = b = Bound(controller, self._say)
        self.heading = page.section("Talk hands-free")
        page.add(wrapped(INTRO, role="small"))
        page.add(self._status)
        self._keys(page, b)
        page.add(wrapped(ALWAYS, role="small"))
        self._waking(page, b)
        self._talking(page, b)
        self._look(page, b)
        controller.settings_changed.connect(self._changed)
        controller.hands.clap_heard.connect(self._clapped)
        controller.controls_changed.connect(self._stop_trying)

    # -- the parts --------------------------------------------------------------------------------

    def _keys(self, page: PageColumn, b: Bound) -> None:
        panel = Panel()
        self.recorder = ShortcutRecorder("Record a new shortcut for talking with Eva")
        self.recorder.recorded.connect(self._recorded)
        row = panel.add_row(SettingRow("Shortcut", " ", self.recorder))
        self.talk_key = row.detail_label
        self.talk_key.setText("Not registered in this session.")
        self.autostart = Toggle("Start Eva with Windows")
        self.autostart.toggled.connect(self._autostart)
        self._start_row = panel.add_row(SettingRow("Start with Windows", START, self.autostart))
        page.add(panel)

    def _waking(self, page: PageColumn, b: Bound) -> None:
        panel = Panel()
        self.wake = b.toggle("hands.wake", "Wake Eva with its name")
        self.wake_row = panel.add_row(SettingRow("Wake phrase", WAKE, self.wake))
        for title, detail, control in (
            ("Wake phrase sensitivity", "Higher wakes more easily, also when nobody called.",
             b.slide("hands.wake_level", "Wake phrase sensitivity", 1, 5)),
            ("Rest after waking", "The phrase counts for nothing during this time.",
             b.slide("hands.wake_rest", "Rest after waking", 0, 10, " s")),
        ):  # fmt: skip
            self.wake_rows.append(panel.add_row(SettingRow(title, detail, control)))
        self.clap = b.toggle("hands.clap", "Wake Eva with two claps")
        self.clap_row = panel.add_row(SettingRow("Two claps", " ", self.clap))
        panel.add_row(
            SettingRow(
                "Clap sensitivity",
                "Higher hears softer claps, and more of what isn't one.",
                b.slide("hands.clap_level", "Clap sensitivity", 1, 5),
            )
        )
        panel.add_row(
            SettingRow(
                "Longest time between the claps",
                "",
                b.slide("hands.clap_gap", "Longest time between the claps", 300, 1200, " ms"),
            )
        )
        sounds = (("minimal", "Minimal"), ("cinematic", "Cinematic"),
                  ("professional", "Professional"), ("off", "None"))  # fmt: skip
        panel.add_row(
            SettingRow("Sound when Eva wakes", "",
                       b.choice("hands.wake_sound", "Sound when Eva wakes", sounds))
        )  # fmt: skip
        tries = QWidget()
        row = QHBoxLayout(tries)
        row.setContentsMargins(0, 0, 0, 0)
        self.try_button = button("Try it", name="Try your claps")
        self.try_button.setCheckable(True)
        self.use_button = button("Use these", name="Use settings that fit your claps")
        self.use_button.setEnabled(False)
        self.try_button.toggled.connect(self._try)
        self.use_button.clicked.connect(self._use)
        row.addWidget(self.try_button)
        row.addWidget(self.use_button)
        self.tried = panel.add_row(SettingRow("Try your claps", TRY, tries)).detail_label
        page.add(panel)
        self._only_me(page, b)

    def _only_me(self, page: PageColumn, b: Bound) -> None:
        panel = Panel()
        self.owner = b.toggle(OWNER_ONLY, "Only answer my voice")
        self.owner_row = panel.add_row(SettingRow("Only my voice", ONLY_ME, self.owner))
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        self.teach = button("Set up", name="Teach Eva your voice")
        self.forget = button("Delete", name="Delete your voice profile")
        self.teach.clicked.connect(self._teach)
        self.forget.clicked.connect(self._forget)
        row.addWidget(self.teach)
        row.addWidget(self.forget)
        self.profile_row = panel.add_row(SettingRow("Your voice profile", NO_PROFILE, holder))
        self.strict_row = panel.add_row(
            SettingRow(
                "How strict", "Higher lets fewer other voices in, but may miss you more often.",
                b.slide(OWNER_LEVEL, "How strict the voice check is", 1, 5),
            )
        )  # fmt: skip
        page.add(panel)

    def _teach(self) -> None:
        from eva.desktop.ui.voice_dialog import VoiceDialog  # it needs these pages itself

        dialog = VoiceDialog(self._controller, self.teach.window())
        dialog.finished.connect(dialog.deleteLater)
        dialog.finished.connect(lambda _code: self.load())
        dialog.open()

    def _forget(self) -> None:
        if self.ask(FORGET_VOICE):
            self._controller.delete_voice(lambda _done, problem: self._say(problem))

    def _talking(self, page: PageColumn, b: Bound) -> None:
        panel = Panel()
        for title, detail, control in (
            ("Keep listening after an answer", "Go on talking without waking Eva again. Say "
             "“that's all” to end it.",
             b.toggle("hands.follow", "Keep listening after an answer")),
            ("Wait for the next sentence", "",
             b.slide("hands.window", "Wait for the next sentence", 4, 30, " s")),
            ("A pause that ends a sentence", "",
             b.slide("hands.silence", "A pause that ends a sentence", 500, 2500, " ms")),
            ("Answer aloud", "Never in Private mode, or while Eva is muted.",
             b.toggle("hands.speak", "Answer aloud")),
            ("I use headphones", "Then you can interrupt Eva by talking. With speakers it would "
             "hear itself, so use the wake phrase, the shortcut or Stop.",
             b.toggle("hands.headphones", "I use headphones")),
        ):  # fmt: skip
            panel.add_row(SettingRow(title, detail, control))
        page.add(panel)

    def _look(self, page: PageColumn, b: Bound) -> None:
        panel = Panel()
        sizes = (("compact", "Compact"), ("large", "Large"), ("full", "Full screen"))
        panel.add_row(
            SettingRow("Size on the desktop", "", b.choice("hands.size", "Size on the desktop",
                                                          sizes))
        )  # fmt: skip
        panel.add_row(
            SettingRow(
                "Keep above other windows",
                "",
                b.toggle("hands.on_top", "Keep Eva above other windows while talking"),
            )
        )
        back = button("Reset position", name="Reset where Eva appears while talking")
        back.clicked.connect(lambda: b.save("hands.pos", None))
        panel.add_row(SettingRow("Position", "Drag Eva to where it should appear.", back))
        page.add(panel)

    # -- keeping up -------------------------------------------------------------------------------

    def load(self) -> None:
        self._bound.load()
        c = self._controller
        allowed = c.voice.settings.microphone
        self.wake.setEnabled(c.hands.can_wake)
        for row in self.wake_rows:
            row.setVisible(c.hands.can_wake)
        missing = "" if allowed else f" {NEEDS_MIC}"
        self.wake_row.detail_label.setText(WAKE + missing if c.hands.can_wake else NO_WAKE)
        self.clap_row.detail_label.setText(f"Clap twice, not too fast.{missing}")
        self.try_button.setEnabled(allowed)
        made = c.voice_made()
        self.owner.setEnabled(c.can_know_voice and (made is not None or self.owner.isChecked()))
        self.owner_row.detail_label.setText(ONLY_ME if c.can_know_voice else NO_OWNER)
        self.profile_row.setVisible(c.can_know_voice)
        self.strict_row.setVisible(c.can_know_voice)
        self.teach.setEnabled(allowed)
        self.teach.setText("Make again" if made else "Set up")
        self.forget.setVisible(made is not None)
        self.profile_row.detail_label.setText(
            f"Made {c.when_text(made)}." if made else NO_PROFILE + missing
        )
        self._start_row.setVisible(c.autostart is not None)
        self.autostart.blockSignals(True)
        self.autostart.setChecked(c.autostart is not None and c.autostart.is_on())
        self.autostart.blockSignals(False)

    def _changed(self, key: str) -> None:
        if key == "*" or key.startswith(("hands.", "voice.")):
            self.load()

    def _say(self, text: str) -> None:
        self._status.setText(text)
        self._status.setVisible(bool(text))

    def set_talk_key_status(self, text: str) -> None:
        self.talk_key.setText(text)

    def _recorded(self, text: str) -> None:
        if not valid_hotkey(text) or text == self._controller.setting("ui.hotkey"):
            self.set_talk_key_status(
                f"{text} can't be used. Hold two or more of Ctrl, Alt, Shift and Win, then press a "
                "letter, digit, F1 to F12 or Space that quick ask doesn't use."
            )
        elif self._controller.set_setting("hands.hotkey", text):
            self.talk_key_changed.emit(text)

    def _autostart(self, on: bool) -> None:
        starts = self._controller.autostart
        if starts is not None and not starts.set(on):
            self._say("Windows didn't accept that change.")
        self.load()

    # -- trying the claps -------------------------------------------------------------------------

    def _try(self, on: bool) -> None:
        self._claps.clear()
        self.use_button.setEnabled(False)
        going = self._controller.hands.try_claps(on)
        self.try_button.setText("Stop trying" if going else "Try it")
        self.tried.setText("Listening for claps..." if going else TRY)
        if on and not going:
            self._stop_trying()

    def _stop_trying(self) -> None:
        if self.try_button.isChecked() and not self._controller.voice.may_listen:
            self.try_button.setChecked(False)

    def leave(self) -> None:
        """The page is no longer on show: the microphone isn't kept open for it."""
        self.try_button.setChecked(False)

    def _clapped(self, clap: Clap) -> None:
        self._claps.append(clap)
        count = len(self._claps)
        more = "" if count >= 4 else " Clap a little more."
        self.tried.setText(f"Heard {count} clap{'s' if count != 1 else ''}.{more}")
        self.use_button.setEnabled(count >= 4)

    def _use(self) -> None:
        found = suggest(self._claps)
        self.try_button.setChecked(False)
        if found is None:
            return
        self._bound.save("hands.clap_level", found.sensitivity)
        self._bound.save("hands.clap_gap", round(found.longest_gap * 1000))
        self.tried.setText("Saved the settings that fit your claps.")
