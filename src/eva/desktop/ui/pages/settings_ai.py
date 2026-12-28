"""The parts of Settings about the assistant itself: its core, the floating assistant, local AI,
voice and sounds. Every control is bound to one setting and says what is off or missing."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import QObject, Qt
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QSlider, QVBoxLayout, QWidget

from eva.core.ai.model import BEST_MEASURED
from eva.core.domain.models import JsonValue
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.pages.layout import PageColumn
from eva.desktop.ui.widgets import (
    IconButton,
    Panel,
    SegmentedControl,
    SettingRow,
    Toggle,
    button,
    full_height_figures,
    label,
    rule,
    wrapped,
)

LANGUAGES = (
    ("auto", "Like my message"),
    ("english", "English"),
    ("tamil", "Tamil"),
    ("tanglish", "Tanglish"),
)
AI_INTRO = (
    "Optional. A model on this PC answers questions and understands more ways of asking. What you "
    "type goes only to that model, never to the internet. Eva's own rules still decide what is "
    "allowed, and you still approve every action."
)
AI_MISSING = "Ollama isn't installed on this PC. Eva works without it, with its own rules."
AI_STOPPED = "The local AI isn't running. Eva starts it when you send a message."
VOICE_INTRO = (
    "The microphone is off until you switch it on here with Windows Hello, and then it is open "
    "only while you hold Talk. Speech is understood on this PC, and no recording is kept. A voice "
    "can never approve, unlock or resume anything."
)
PLACEHOLDER_VOICE = (
    "These are Windows' own voices, for now. None is Eva's final voice, and Windows has no Tamil "
    "voice on this PC unless you add one, so Tamil replies are shown but not spoken."
)
EVA_VOICES = (
    "Automatic reads English with Heart, and Tamil and Tanglish with the Tamil voice. The voices "
    "are made on this PC and nothing is sent anywhere. Try each one: none is final."
)
SPOKEN = (
    ("auto", "Automatic"),
    ("english", "English"),
    ("tamil", "Tamil"),
    ("tanglish", "Tanglish"),
)
HELLO = "Hello, I'm Eva. This is how your replies will sound."
HELLO_TAMIL = "வணக்கம், நான் ஈவா. என் பதில்கள் இப்படித்தான் கேட்கும்."
EVENTS = (
    ("startup", "Eva starts"), ("activate", "Quick ask opens"), ("listen", "Listening starts"),
    ("listened", "Listening ends"), ("recognised", "Words understood"),
    ("confirm", "Approval needed"), ("success", "Done"), ("error", "Something failed"),
    ("reminder", "A reminder"), ("lock", "Lock"), ("unlock", "Unlock"), ("shutdown", "Eva closes"),
)  # fmt: skip
WINDOWS_DEVICE = "The one Windows uses"


class Bound(QObject):
    """Ties controls to settings: they show what is saved, and save what the owner picks."""

    def __init__(self, controller: DesktopController, say: Callable[[str], None]) -> None:
        super().__init__()
        self._controller = controller
        self._say = say
        self._loaders: list[Callable[[], None]] = []

    def load(self) -> None:
        for loader in self._loaders:
            loader()

    def save(self, key: str, value: JsonValue) -> None:
        def told(_done: bool | None, problem: str) -> None:
            self._say(problem)
            if problem:
                self.load()  # the control goes back to what is saved

        if self._controller.setting(key) != value:
            self._controller.set_setting(key, value, told)

    def toggle(self, key: str, name: str) -> Toggle:
        control = Toggle(name)

        def load() -> None:
            control.blockSignals(True)
            control.setChecked(self._controller.setting(key) is True)
            control.blockSignals(False)

        control.toggled.connect(lambda on: self.save(key, on))
        self._loaders.append(load)
        return control

    def choice(self, key: str, name: str, options: Sequence[tuple[str, str]]) -> SegmentedControl:
        control = SegmentedControl(options)
        control.setAccessibleName(name)
        control.selected.connect(lambda value: self.save(key, value))
        self._loaders.append(lambda: control.set_value(str(self._controller.setting(key))))
        return control

    def pick(self, key: str, name: str, options: Callable[[], list[tuple[str, str]]]) -> QComboBox:
        """A list whose options can change while Eva runs: devices, voices and models."""
        control = QComboBox()
        full_height_figures(control)
        control.setAccessibleName(name)
        control.setMinimumWidth(220)
        control.setMaximumWidth(300)

        def load() -> None:
            now = str(self._controller.setting(key))
            found = options()
            if now and now not in [value for value, _ in found]:
                found.append((now, f"{now} (not found)"))
            control.blockSignals(True)
            control.clear()
            for value, text in found:
                control.addItem(text, value)
            control.setCurrentIndex(max(0, control.findData(now)))
            control.blockSignals(False)

        control.activated.connect(lambda _i: self.save(key, str(control.currentData())))
        self._loaders.append(load)
        return control

    def slide(self, key: str, name: str, low: int, high: int, unit: str = "") -> QWidget:
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        control = QSlider(Qt.Orientation.Horizontal)
        control.setRange(low, high)
        control.setPageStep(max(1, (high - low) // 10))
        control.setAccessibleName(name)
        control.setFixedWidth(180)
        value = label("", role="small")
        value.setMinimumWidth(44)
        value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        def load() -> None:
            now = self._controller.setting(key)
            control.blockSignals(True)
            control.setValue(now if isinstance(now, int) else low)
            control.blockSignals(False)
            value.setText(f"{control.value()}{unit}")

        def moved(now: int) -> None:
            value.setText(f"{now}{unit}")
            if not control.isSliderDown():
                self.save(key, now)

        control.valueChanged.connect(moved)
        control.sliderReleased.connect(lambda: self.save(key, control.value()))
        self._loaders.append(load)
        row.addWidget(control)
        row.addWidget(value)
        holder.setAccessibleName(name)
        return holder


class AssistantSettings(QObject):
    def __init__(self, page: PageColumn, controller: DesktopController) -> None:
        super().__init__()
        self._controller = controller
        self._status = wrapped("", tone="error")
        self._status.hide()
        self._bound = b = Bound(controller, self._say)
        self._core(page, b)
        self._floating(page, b)
        self._ai(page, b)
        self.voice_heading = page.section("Voice")
        page.add(self._status)
        self._voice(page, b)
        self._sounds(page, b)
        controller.ai.changed.connect(self.load)
        controller.voice.voices_found.connect(self.load)
        controller.settings_changed.connect(self._changed)

    def load(self) -> None:
        self._bound.load()
        c = self._controller
        on = c.setting("ai.provider") == "ollama"
        if not c.ai.installed:
            text = AI_MISSING
        elif not on:
            text = "Off. Eva uses only its own rules."
        elif c.ai.checked and not c.ai.running:
            text = AI_STOPPED
        elif not c.setting("ai.model"):
            text = "Choose a model to start."
        else:
            text = "On. Answers come from the model below, on this PC."
        self.ai_status.setText(text)
        self.ai_toggle.setEnabled(c.ai.installed or on)
        for row in self._ai_rows:
            row.setVisible(on)
        languages = ", ".join(c.voice.languages)
        self.heard.setText(
            f"Understands {languages}, with {c.voice.recogniser}."
            if languages
            else "There is no speech recognition on this PC that Eva can use yet."
        )
        self.voice_row.detail_label.setText(EVA_VOICES if c.voice.natural else PLACEHOLDER_VOICE)
        muted = c.setting("sound.muted")
        off = muted if isinstance(muted, list) else []
        for event, box in self._events.items():
            box.blockSignals(True)
            box.setChecked(event not in off)
            box.blockSignals(False)

    def look(self) -> None:
        """Settings is on show: look which models and voices there are."""
        if self._controller.setting("ai.provider") == "ollama":
            self._controller.ai.refresh()
        self._controller.voice.find_voices()
        self.load()

    def _changed(self, key: str) -> None:
        if key == "*" or key.startswith(("ai.", "voice.", "sound.", "core.", "ui.")):
            self.load()

    def _say(self, text: str) -> None:
        self._status.setText(text)
        self._status.setVisible(bool(text))

    # -- sections ---------------------------------------------------------------------------------

    def _core(self, page: PageColumn, b: Bound) -> None:
        page.section("Eva's core")
        panel = Panel()
        layouts = b.choice(
            "ui.layout", "Home layout", (("centre", "Control centre"), ("workspace", "Workspace"))
        )
        panel.add_row(
            SettingRow(
                "Home layout",
                "Control centre puts Eva's core first. Workspace shows files and tasks beside the "
                "conversation when the window is wide enough.",
                layouts,
            )
        )
        quality = b.pick("core.quality", "Animation quality", lambda: [
            ("auto", "Automatic"), ("high", "High"), ("medium", "Medium"), ("low", "Low"),
            ("still", "Still"),
        ])  # fmt: skip
        panel.add_row(SettingRow("Quality", "Automatic lowers it when this PC is slow.", quality))
        panel.add_row(SettingRow("Glow", "", b.slide("core.glow", "Glow", 0, 150, "%")))
        panel.add_row(
            SettingRow(
                "Save battery",
                "Draws the core 15 times a second at most.",
                b.toggle("core.saver", "Save battery"),
            )
        )
        page.add(panel)

    def _floating(self, page: PageColumn, b: Bound) -> None:
        page.section("Floating assistant")
        panel = Panel()
        panel.add_row(
            SettingRow(
                "Show it on the desktop",
                "Drag it anywhere. Click it for quick controls.",
                b.toggle("ui.floating", "Show the floating assistant"),
            )
        )
        size = SegmentedControl((("72", "Small"), ("96", "Medium"), ("128", "Large")))
        size.setAccessibleName("Floating assistant size")
        size.selected.connect(lambda v: b.save("ui.floating_size", int(v)))
        b._loaders.append(lambda: size.set_value(str(self._controller.setting("ui.floating_size"))))
        panel.add_row(SettingRow("Size", "", size))
        panel.add_row(
            SettingRow(
                "Visibility",
                "",
                b.slide("ui.floating_opacity", "Floating visibility", 40, 100, "%"),
            )
        )
        panel.add_row(
            SettingRow(
                "Keep above other windows",
                "",
                b.toggle("ui.floating_on_top", "Keep the floating assistant above"),
            )
        )
        back = button("Reset position", name="Reset the floating assistant's position")
        back.clicked.connect(lambda: b.save("ui.floating_pos", None))
        panel.add_row(SettingRow("Position", "", back))
        page.add(panel)

    def _ai(self, page: PageColumn, b: Bound) -> None:
        page.section("AI on this PC")
        page.add(wrapped(AI_INTRO, role="small"))
        panel = Panel()
        self.ai_toggle = Toggle("Use an AI model on this PC")
        self.ai_toggle.toggled.connect(self._ai_switched)

        def load() -> None:
            self.ai_toggle.blockSignals(True)
            self.ai_toggle.setChecked(self._controller.setting("ai.provider") == "ollama")
            self.ai_toggle.blockSignals(False)

        b._loaders.append(load)
        row = panel.add_row(SettingRow("Local AI (Ollama)", " ", self.ai_toggle))
        self.ai_status = row.detail_label
        self.model = b.pick("ai.model", "Model", self._models)
        # Rows of one box, so that hiding them leaves no stray lines in the panel.
        more = QWidget()
        box = QVBoxLayout(more)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addWidget(rule())
        lengths = (("short", "Short"), ("normal", "Normal"), ("detailed", "Detailed"))
        for title, detail, control in (
            ("Model", "Installed models that run on this PC.", self.model),
            ("Reply in", "", b.pick("ai.language", "Reply language", lambda: list(LANGUAGES))),
            ("Length", "", b.choice("ai.length", "Reply length", lengths)),
            ("Style", "", b.choice("ai.style", "Reply style",
                                   (("friendly", "Friendly"), ("professional", "Professional")))),
            ("Use what Eva remembers", "Gives your saved facts to the model.",
             b.toggle("ai.use_memory", "Use what Eva remembers")),
            ("Think longer about code", "Slower, for writing and fixing code. For anything else, "
             "ask Eva to think carefully.", b.toggle("ai.think", "Think longer about code")),
            ("Keep the model ready", "Longer answers sooner; shorter frees memory sooner.",
             self._kept_ready(b)),
        ):  # fmt: skip
            box.addWidget(SettingRow(title, detail, control))
        self._ai_rows = [more]
        more.hide()
        panel.add_part(more)
        page.add(panel)

    def _kept_ready(self, b: Bound) -> SegmentedControl:
        control = SegmentedControl(
            (("0", "Never"), ("1", "1 min"), ("5", "5 min"), ("15", "15 min"), ("30", "30 min"))
        )
        control.setAccessibleName("How long the model stays ready")
        control.selected.connect(lambda v: b.save("ai.keep_minutes", int(v)))
        b._loaders.append(
            lambda: control.set_value(str(self._controller.setting("ai.keep_minutes")))
        )
        return control

    def _models(self) -> list[tuple[str, str]]:
        found = []
        for m in self._controller.ai.models:
            best = ", recommended" if m.name == BEST_MEASURED else ""
            found.append((m.name, f"{m.name} ({m.size_bytes / 1e9:.1f} GB{best})"))
        return [("", "Choose a model"), *found]

    def _ai_switched(self, on: bool) -> None:
        self._bound.save("ai.provider", "ollama" if on else "off")
        if on:
            self._controller.ai.refresh(start=True)

    def _voice(self, page: PageColumn, b: Bound) -> None:
        voice = self._controller.voice
        page.add(wrapped(VOICE_INTRO, role="small"))
        panel = Panel()
        self.microphone = b.toggle("voice.microphone", "Allow push to talk")
        self.microphone.setEnabled(voice.can_listen)
        heard = panel.add_row(SettingRow("Push to talk", " ", self.microphone))
        self.heard = heard.detail_label
        panel.add_row(
            SettingRow("Microphone", "", b.pick("voice.input", "Microphone", self._inputs))
        )
        panel.add_row(
            SettingRow(
                "You speak",
                "Automatic listens for the language. Choosing one is surer.",
                b.pick("voice.language", "The language you speak", lambda: list(SPOKEN)),
            )
        )
        speak = b.toggle("voice.speak", "Speak replies")
        panel.add_row(
            SettingRow("Speak replies", "Never in Private mode, while paused or locked.", speak)
        )
        picker = QWidget()
        row = QHBoxLayout(picker)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(b.pick("voice.name", "Voice", self._voices))
        self.preview = button("Preview", name="Hear this voice")
        self.preview.clicked.connect(self._hear)
        row.addWidget(self.preview)
        self.voice_row = panel.add_row(SettingRow("Voice", PLACEHOLDER_VOICE, picker))
        panel.add_row(SettingRow("Speed", "", b.slide("voice.speed", "Voice speed", -5, 5)))
        panel.add_row(
            SettingRow("Volume", "", b.slide("voice.volume", "Voice volume", 0, 100, "%"))
        )
        panel.add_row(
            SettingRow("Play through", "", b.pick("voice.output", "Speakers", self._outputs))
        )
        page.add(panel)

    def _inputs(self) -> list[tuple[str, str]]:
        return [("", WINDOWS_DEVICE), *((n, n) for n in self._controller.voice.inputs())]

    def _outputs(self) -> list[tuple[str, str]]:
        return [("", WINDOWS_DEVICE), *((n, n) for n in self._controller.voice.outputs())]

    def _voices(self) -> list[tuple[str, str]]:
        voices = self._controller.voice.voices
        return [("", "Automatic"), *((v.id, f"{v.name} ({v.language})") for v in voices)]

    def _hear(self) -> None:
        voice = self._controller.voice
        chosen = next((v for v in voice.voices if v.id == voice.settings.voice), None)
        tamil = chosen is not None and chosen.language.startswith("ta")
        voice.speak(HELLO_TAMIL if tamil else HELLO, trial=True)

    def _sounds(self, page: PageColumn, b: Bound) -> None:
        page.section("Sounds")
        panel = Panel()
        panel.add_row(SettingRow("Eva's sounds", "", b.toggle("sound.on", "Eva's sounds")))
        panel.add_row(
            SettingRow("Volume", "", b.slide("sound.volume", "Sound volume", 0, 100, "%"))
        )
        sets = (
            ("minimal", "Minimal"),
            ("cinematic", "Cinematic"),
            ("professional", "Professional"),
        )
        panel.add_row(
            SettingRow("Everyday sounds", "", b.choice("sound.set", "Everyday sounds", sets))
        )
        panel.add_row(
            SettingRow("Start-up sound", "", b.choice("sound.start_set", "Start-up sound", sets))
        )
        self._events: dict[str, Toggle] = {}
        for event, name in EVENTS:
            holder = QWidget()
            row = QHBoxLayout(holder)
            row.setContentsMargins(16, 2, 16, 2)
            box = Toggle(f"Sound: {name}")
            box.toggled.connect(lambda on, e=event: self._mute(e, on))
            play = IconButton("play", f"Hear it: {name}")
            play.clicked.connect(
                lambda _=False, e=event: self._controller.voice.chime(e, preview=True)
            )
            row.addWidget(label(name), 1)
            row.addWidget(play)
            row.addWidget(box)
            self._events[event] = box
            panel.add_row(holder)
        page.add(panel)

    def _mute(self, event: str, on: bool) -> None:
        saved = self._controller.setting("sound.muted")
        muted = [m for m in (saved if isinstance(saved, list) else []) if m != event]
        self._bound.save("sound.muted", muted if on else [*muted, event])
