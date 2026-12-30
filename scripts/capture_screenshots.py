"""Render Eva's own windows to PNG files with QWidget.grab() (no screen capture), using
synthetic data in a throwaway data folder, on the real Windows platform.

    .venv\\Scripts\\python.exe scripts\\capture_screenshots.py C:\\empty-folder [theme]
    .venv\\Scripts\\python.exe scripts\\capture_screenshots.py C:\\path\\to\\empty-folder --scaling

The first form walks through every screen and writes docs/screenshots/e1b/{dark,light,violet}/
(dark is Arc Blue, light is Arctic; Royal Violet has the assistant's screens only). With a theme
it does that one, so the three can run side by side. The second renders the main and approval
windows at 100, 125, 150, 175 and 200 % for 1366x768, 1920x1080 and 2560x1440 screens and checks the
layout of each. The folder must be empty or missing and must not be Eva's real data folder.
Every step checks what it expects; the script exits non-zero if any check fails. Windows Hello
is the tests' software stand-in: this script never shows a Windows prompt. So are the AI model,
the microphone and the voice in the assistant's screens: the answers there are made up.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from PySide6.QtCore import QCoreApplication, QPoint, QRect, Qt  # noqa: E402
from PySide6.QtGui import QColor, QPainter, QPixmap, QRegion  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QAbstractButton,
    QApplication,
    QLabel,
    QScrollArea,
    QWidget,
)
from tests.gui.fakes import CLAPS, FakeGrabber, FakeModel, FakeReader, Room  # noqa: E402
from tests.owner import FakeHello  # noqa: E402

from eva.app import KEY_MISSING_TEXT, WITH_CODE_TEXT, Composition, compose, seed_demo  # noqa: E402
from eva.core.application import CodeCheck, Compose, Contact, HelloStatus, Kind, Live  # noqa: E402
from eva.core.clock import ManualClock  # noqa: E402
from eva.core.voice.session import Stage  # noqa: E402
from eva.desktop.ui.core3d.core import CoreModel  # noqa: E402
from eva.desktop.ui.core3d.renderer import QUALITIES, Renderer  # noqa: E402
from eva.desktop.ui.dialogs import ConfirmDialog  # noqa: E402
from eva.desktop.ui.diff_view import ChangeDialog  # noqa: E402
from eva.desktop.ui.identity_dialogs import RecoveryDialog, SetupDialog, Step  # noqa: E402
from eva.desktop.ui.main_window import MainWindow  # noqa: E402
from eva.desktop.ui.onboarding import OnboardingDialog  # noqa: E402
from eva.desktop.ui.pages.privacy import FACTORY_RESET  # noqa: E402
from eva.desktop.ui.screen_desk import ScreenDesk  # noqa: E402
from eva.desktop.ui.theme import ThemeManager, active_tokens  # noqa: E402
from eva.desktop.ui.tokens import THEMES  # noqa: E402
from eva.desktop.ui.voice_dialog import VoiceDialog  # noqa: E402
from eva.infra.paths import data_dir, ensure_layout  # noqa: E402
from eva.infra.security.dpapi import DpapiKeyProtector  # noqa: E402

OUT = ROOT / "docs" / "screenshots" / "e1b"
START = datetime(2026, 12, 21, 3, 0, tzinfo=UTC)  # 08:30 in Asia/Kolkata
ZONE = "Asia/Kolkata"
SYNTHETIC_NAME = "Asha"  # a made-up name for the greeting
ANSWER = """This adds up the prices:

```python
def total(items):
    return sum(i.price for i in items)
```

It returns 0 for an empty list."""
CODE = """def total(prices):
    result = 0
    for price in prices:
        result = price
    return result
"""
FIXED = CODE.replace("result = price", "result += price")
SCREEN_TEXT = """Traceback (most recent call last):
  File "prices.py", line 4, in total
TypeError: bad price"""
SCALES = (1.0, 1.25, 1.5, 1.75, 2.0)
SCREENS = ((1366, 768), (1920, 1080), (2560, 1440))
TASKBAR = 48  # Windows 11 taskbar height in logical pixels, at every scale
FRAME = 32  # a window's title bar and border
CHECKS: list[str] = []


def pump(seconds: float = 0.15) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        time.sleep(0.01)


def check(ok: bool, what: str) -> None:
    if not ok:
        raise SystemExit(f"walkthrough check failed: {what}")
    CHECKS.append(what)
    print(f"ok: {what}")


def _write(pixmap: QPixmap, folder: Path, name: str) -> None:
    if not pixmap.save(str(folder / name), "PNG"):
        raise SystemExit(f"could not write {name}")
    print(f"saved {folder.relative_to(ROOT).as_posix()}/{name}")


def save(widget: QWidget, folder: Path, name: str) -> None:
    pump()
    _write(widget.grab(), folder, name)


def save_floating(widget: QWidget, folder: Path, name: str) -> None:
    """A translucent floating window, drawn over the theme's background (as on a desktop)."""
    _save_over(widget, active_tokens().bg_alt, folder, name)


def _save_over(widget: QWidget, backdrop: str, folder: Path, name: str) -> None:
    pump()
    ratio = widget.devicePixelRatioF()
    pixmap = QPixmap(round(widget.width() * ratio), round(widget.height() * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(QColor(backdrop))
    widget.render(pixmap, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
    _write(pixmap, folder, name)


def save_full_page(page: QWidget, folder: Path, name: str) -> None:
    """A scrolling page's whole content, not just the part in view."""
    scroll = page.findChild(QScrollArea)
    content = scroll.widget() if scroll is not None else None
    # The content itself is see-through; the window behind it gives the background.
    _save_over(content if content is not None else page, active_tokens().bg, folder, name)


def say(c: Composition, text: str) -> None:
    home = c.window.home
    home.input.setText(text)
    home.send_button.click()
    pump()


def approve_next(c: Composition) -> None:
    approval = c.window.approval_windows()[-1]
    pump(1.2)
    approval.approve_button.click()
    pump()


def open_composition(
    app: QApplication,
    data: Path,
    clock: ManualClock,
    hello: FakeHello | None,
    model: FakeModel | None = None,
    room: Room | None = None,
) -> Composition:
    """A normal folder with the stand-in for Windows Hello, or, without one, a demo folder."""
    return compose(
        app, ensure_layout(data), protector=DpapiKeyProtector(), clock=clock, zone=ZONE,
        reduce_motion=True, use_tray=False, use_hotkey=False, hello=hello, demo=hello is None,
        model=model, kit=room.kit if room else None,
        screen=ScreenDesk(FakeReader(SCREEN_TEXT), FakeGrabber()),
    )  # fmt: skip


def set_up(c: Composition) -> SetupDialog:
    """Windows Hello and the recovery code, up to the last page."""
    dialog = c.window.show_setup()
    dialog.main_button.click()
    code = dialog.code_label.text()
    dialog.main_button.click()
    dialog.copy_input.setText(code)
    dialog.main_button.click()
    return dialog


# -- the walkthrough --------------------------------------------------------------------------


def walkthrough(app: QApplication, data: Path, mode: str) -> None:
    folder = OUT / mode
    folder.mkdir(parents=True, exist_ok=True)
    model, room = FakeModel(says=ANSWER), Room()
    c = open_composition(
        app, data.with_name(f"{mode}-ai"), ManualClock(START), FakeHello(), model, room
    )
    try:
        files = data.with_name(f"{mode}-files")
        _walk_assistant(c, model, room, files, folder, mode)
        _walk_tools(c, model, files, folder, mode)
        _walk_people(c, folder, mode)
        _walk_hands(c, room, folder, mode)
    finally:
        c.shutdown()
    if mode == "violet":
        return
    clock = ManualClock(START)
    hello = FakeHello()
    c = open_composition(app, data, clock, hello)
    try:
        _walk(c, clock, hello, folder, mode)
    finally:
        c.shutdown()
    demo = open_composition(app, data.with_name(f"{mode}-demo"), ManualClock(START), None)
    try:
        _walk_demo(demo, folder, mode)
    finally:
        demo.shutdown()


def choose_theme(window: MainWindow, mode: str) -> None:
    """As the theme menu does it: saved, and shown."""
    window._theme_requested(mode)
    check(active_tokens() is THEMES[mode], f"[{mode}] the theme shows")


def wait_for(what: Callable[[], bool], name: str) -> None:
    end = time.monotonic() + 5
    while not what() and time.monotonic() < end:
        pump(0.02)
    check(what(), name)


def _core_sheet(folder: Path) -> None:
    """Every state of the core, and the start-up from the gyroscope to the reactor."""
    renderer, side, columns = Renderer.shared(), 260, 6
    if renderer is None:
        raise SystemExit("no OpenGL 3.3: the core can't be drawn")
    colours = active_tokens().core
    states = ("ready", "listening", "thinking", "speaking", "approval",
              "success", "error", "paused", "locked", "lockdown")  # fmt: skip
    shots = [(state, 0.0) for state in states] + [
        (f"start-up {at:.1f} s", at) for at in (0.2, 0.5, 0.8, 1.1, 1.5, 1.9)
    ]
    rows = -(-len(shots) // columns)
    sheet = QPixmap(side * columns, (side + 30) * rows)
    sheet.fill(QColor(active_tokens().bg))
    painter = QPainter(sheet)
    painter.setPen(QColor(active_tokens().text))
    for index, (name, at) in enumerate(shots):
        model = CoreModel()
        model.set("ready" if at else name)
        model.sound = [0.7]
        if at:
            model.wake(2.0)
        for _ in range(round((at or 1.6) * 60)):
            model.step(1 / 60, colours)
        picture = model.draw(renderer, side, QUALITIES["high"], colours, 1.0)
        if picture is None:
            raise SystemExit(f"the core did not draw {name}")
        x, y = index % columns * side, index // columns * (side + 30)
        painter.drawImage(QRect(x, y, side, side), picture)
        painter.drawText(QRect(x, y + side, side, 24), Qt.AlignmentFlag.AlignHCenter, name)
    painter.end()
    _write(sheet, folder, "60-core-states.png")


def _walk_assistant(
    c: Composition, model: FakeModel, room: Room, files: Path, folder: Path, mode: str
) -> None:
    """The AI model, voice, memory, workspaces and the floating assistant."""
    window, controller, home = c.window, c.controller, c.window.home
    choose_theme(window, mode)
    controller.set_setting("ui.onboarded", True)
    window.resize(1366, 860)
    window.show()
    controller.startup()
    pump(0.4)
    set_up(c).close()
    controller.set_display_name(SYNTHETIC_NAME)
    save(window, folder, "50-home.png")
    home.temporary_button.click()
    check(controller.temporary, f"[{mode}] a temporary conversation can be chosen")
    save(window, folder, "51-home-temporary.png")
    home.temporary_button.click()

    controller.set_setting("ai.provider", "ollama")
    controller.set_setting("ai.model", "fake:1b")
    say(c, "Write a function that adds up the prices")
    wait_for(lambda: controller.messages[-1].text == ANSWER, f"[{mode}] the model's answer shows")
    save(window, folder, "52-conversation.png")
    model.waits = True
    say(c, "and what is it for?")
    wait_for(lambda: controller.answer != "", f"[{mode}] an answer shows while it is written")
    save(window, folder, "53-thinking.png")
    controller.stop()
    model.waits = False
    say(c, "call Ravi")
    check("can't make calls" in controller.messages[-1].text, f"[{mode}] says what it can't do")
    controller.new_conversation()

    check(room.microphone.opened == 0, f"[{mode}] the microphone stays shut")
    controller.set_setting("voice.microphone", True)
    home.talk_button.pressed.emit()
    wait_for(lambda: controller.voice.listening, f"[{mode}] holding Talk listens")
    pump(0.4)
    save(window, folder, "54-listening.png")
    controller.stop()
    home.talk_button.released.emit()
    controller.set_setting("voice.speak", True)
    room.speakers.waits = True
    say(c, "what time is it?")
    wait_for(lambda: controller.voice.speaking, f"[{mode}] replies are spoken once allowed")
    wait_for(lambda: home.captions.text() != "", f"[{mode}] with captions")
    save(window, folder, "55-speaking.png")
    controller.stop()
    check(not controller.voice.speaking, f"[{mode}] Stop ends the speech")
    controller.set_setting("voice.speak", False)

    controller.remember("I prefer short answers")
    controller.remember("I work in Chennai")
    window.show_page(window.memory_page)
    save(window, folder, "56-memory.png")
    files.mkdir()
    (files / "plan.md").write_text("# Plan\nLaunch in March.\n", encoding="utf-8")
    (files / "prices.py").write_text("TOKEN = 'sk-made-up'\nprices = [3, 4]\n", encoding="utf-8")
    controller.add_workspace(str(files), lambda _workspace, _problem: None)
    (workspace,) = controller.workspaces()
    window.show_page(window.workspaces_page)
    save(window, folder, "57-workspaces.png")
    controller.attach(workspace.id, "plan.md")
    wait_for(lambda: controller.attached is not None, f"[{mode}] a file is attached")
    window.show_page(home)
    controller.set_setting("ui.layout", "workspace")
    say(c, "Write a function that adds up the prices")
    wait_for(lambda: controller.messages[-1].text == ANSWER, f"[{mode}] answers beside the panel")
    save(window, folder, "58-workspace-layout.png")
    controller.set_setting("ui.layout", "centre")
    controller.set_setting("ui.floating", True)
    window.floating.toggle_card()
    check(window.floating.isVisible(), f"[{mode}] the floating assistant shows")
    save_floating(window.floating, folder, "59-floating.png")
    controller.set_setting("ui.floating", False)
    _core_sheet(folder)
    window.show_page(window.settings_page)
    save_full_page(window.settings_page, folder, "61-settings-full.png")


def _walk_tools(c: Composition, model: FakeModel, files: Path, folder: Path, mode: str) -> None:
    """The planner, a program, files found and changed, and text from a made-up screen."""
    window, controller, home = c.window, c.controller, c.window.home
    window.resize(1366, 860)
    controller.new_conversation()
    controller.detach()
    for text in ("Buy a birthday card", "Send the March report"):
        controller.tools.add(Kind.TASK, text)
    controller.tools.set_done(c.core.planner.all(Kind.TASK)[0].id, True)
    controller.tools.add(Kind.EVENT, "dentist tomorrow at 5 pm")
    controller.tools.add(Kind.NOTE, "The parcel is at the front desk until Friday.")
    controller.tools.start_focus(25)
    window.show_page(window.planner_page)
    save(window, folder, "62-planner.png")
    window.show_page(home)
    say(c, "add a task to water the plants")
    say(c, "what is my day like?")
    say(c, "find prices.py")
    wait_for(lambda: bool(controller.messages[-1].found), f"[{mode}] a file is found")
    save(window, folder, "63-planner-and-files-in-chat.png")
    say(c, "open calculator")
    approval = window.approval_windows()[-1]
    save(approval, folder, "64-approval-program.png")
    approval.deny_button.click()  # nothing is started here
    controller.new_conversation()
    (files / "prices.py").write_text(CODE, encoding="utf-8", newline="\n")
    (workspace,) = controller.workspaces()
    controller.attach(workspace.id, "prices.py")
    wait_for(lambda: controller.attached is not None, f"[{mode}] a code file is attached")
    model.says = (
        f"The loop keeps only the last price. It has to add them up:\n\n```python\n{FIXED}```"
    )
    say(c, "why is the total wrong?")
    wait_for(lambda: controller.messages[-1].text == model.says, f"[{mode}] the code is explained")
    save(window, folder, "65-code-help.png")
    change = controller.tools.prepare(FIXED, workspace.id, "prices.py")
    if isinstance(change, str):
        raise SystemExit(change)
    compare = ChangeDialog(
        window, change.path, change.summary, change.lines,
        lambda: controller.tools.ask_change(change),
    )  # fmt: skip
    compare.show()
    save(compare, folder, "66-compare.png")
    compare.ask_button.click()
    approval = window.approval_windows()[-1]
    save(approval, folder, "67-approval-file-change.png")
    approve_next(c)
    check((files / "prices.py").read_text() == FIXED, f"[{mode}] an approved change is written")
    window.show_page(window.workspaces_page)
    save_full_page(window.workspaces_page, folder, "68-undo.png")
    window.show_page(home)
    controller.new_conversation()
    controller.set_setting("screen.on", True)
    home.screen_button.click()
    picker = controller.tools.screen.picker
    check(picker is not None, f"[{mode}] the owner picks a part of the screen")
    if picker is not None:
        picker.picked.emit(QRect(0, 0, 300, 200))
        picker.hide()
    wait_for(lambda: controller.attached is not None, f"[{mode}] its text is read")
    model.says = "`total` was given a price that isn't a number. Check what is in `prices`."
    say(c, "what does this error mean?")
    wait_for(lambda: controller.messages[-1].author == "eva", f"[{mode}] an error is explained")
    save(window, folder, "69-screen-text.png")


def _walk_people(c: Composition, folder: Path, mode: str) -> None:
    """Contacts, a message, a booking and the day, with made-up people and a made-up service."""
    window, controller, home = c.window, c.controller, c.window.home
    controller.new_conversation()
    controller.detach()
    controller.tools._online = lambda _asked, now, _canceled: Live(  # nothing goes out
        "Chennai: 29°C, light rain. Tomorrow 24 to 30°C.", "Open-Meteo",
        "https://open-meteo.com/", now, "Weather data by Open-Meteo.com (CC BY 4.0)",
    )  # fmt: skip
    for person in (
        Contact("Priya Raman", (("mobile", "98765 00001"), ("work", "044 0000 0002")),
                ("priya@example.com",), ("Pri", "பிரியா"), "sister"),
        Contact("Arun Kumar", (("mobile", "98765 00003"),)),
        Contact("மீனா சுந்தரம்", (), ("meena@example.com",), (), "doctor"),
    ):  # fmt: skip
        c.core.contacts.save(person)
    window.show_page(window.contacts_page)
    window.contacts_page.refresh()
    pump(0.3)
    save(window, folder, "74-contacts.png")
    window.show_page(home)
    say(c, "send a WhatsApp message to my sister saying the train is late, start without me")
    approval = window.approval_windows()[-1]
    save(approval, folder, "75-approval-message.png")
    approval.deny_button.click()  # nothing is opened here
    window.write_message(
        Compose("email", "Priya Raman", "priya@example.com", "The trip",
                "Hi Priya,\n\nHere is the plan for the trip. Tell me what you think.")
    )  # fmt: skip
    if window.compose is None:
        raise SystemExit("no message window")
    pump(0.3)
    save(window.compose, folder, "76-message-window.png")
    window.compose.close()
    controller.new_conversation()
    say(c, "book a train from Chennai to Madurai tomorrow")
    say(c, "two")
    say(c, "morning, under 1500")
    window.approval_windows()[-1].deny_button.click()
    say(c, "compare these offers: Express A 820 7h 30m; Express B 1240 6h 10m; Night bus 650 9h")
    save(window, folder, "77-booking.png")
    controller.new_conversation()
    controller.set_setting("live.on", True)
    c.core.settings.set_place("Chennai")
    controller.set_setting(
        "brief.parts", ["calendar", "reminders", "overdue", "tasks", "focus", "battery", "weather"]
    )
    say(c, "brief me")
    wait_for(lambda: "29°C" in controller.messages[-1].text, f"[{mode}] the day with the weather")
    say(c, "TypeError: Cannot read properties of undefined (reading 'map')")
    save(window, folder, "78-briefing-and-error.png")
    controller.set_setting("live.on", False)
    voice = VoiceDialog(controller, window)
    voice.show()
    pump(0.3)
    save(voice, folder, "79-teach-my-voice.png")
    voice.reject()  # nobody's voice is recorded


def _walk_hands(c: Composition, room: Room, folder: Path, mode: str) -> None:
    """A conversation without the window: on stand-ins for the microphone and the voices."""
    window, controller = c.window, c.controller
    hands, overlay = controller.hands, window.hands
    controller.new_conversation()
    controller.detach()
    room.speakers.waits = False
    controller.set_setting("voice.microphone", True)
    controller.set_setting("hands.clap", True)
    controller.set_setting("hands.follow", True)
    wait_for(lambda: hands.stage is Stage.STANDBY, f"[{mode}] Eva waits for two claps")
    window.show_page(window.settings_page)
    save_full_page(window.settings_page, folder, "70-settings-hands-free.png")
    window.hide()

    def listens() -> bool:
        return hands.stage is Stage.LISTENING and not controller.voice.hears_itself()

    room.microphone.hears(CLAPS)
    wait_for(listens, f"[{mode}] two claps start a conversation")
    pump(1.5)
    check(overlay.isVisible() and not window.isVisible(), f"[{mode}] only the Reactor shows")
    save_floating(overlay, folder, "71-hands-free-listening.png")
    room.say("open calculator")
    wait_for(lambda: hands.stage is Stage.APPROVAL, f"[{mode}] a spoken request asks for approval")
    pump(0.3)
    save_floating(overlay, folder, "72-hands-free-approval.png")
    room.say("no")  # nothing is started here
    wait_for(listens, f"[{mode}] a spoken no denies it, and Eva goes on listening")
    room.speakers.waits = True
    room.say("what is my day like?")
    wait_for(lambda: hands.stage is Stage.SPEAKING, f"[{mode}] the answer is spoken")
    pump(0.4)
    save_floating(overlay, folder, "73-hands-free-speaking.png")
    room.speakers.waits = False
    controller.stop_all()
    controller.set_setting("voice.microphone", False)
    check(not hands.microphone_open, f"[{mode}] switching the microphone off closes it")
    window.show()


def _walk_demo(c: Composition, folder: Path, mode: str) -> None:
    window, controller = c.window, c.controller
    seed_demo(c.core)
    choose_theme(window, mode)
    controller.set_setting("ui.onboarded", True)
    window.resize(1280, 800)
    window.show()
    controller.startup()
    pump(0.4)
    check(window.demo_strip.isVisible(), f"[{mode}] a demo folder says it is one")
    save(window, folder, "30-demo-home.png")
    say(c, "remind me to stretch in 5 minutes")
    save(window.approval_windows()[0], folder, "31-demo-approval.png")
    window.lock_button.click()
    save(window, folder, "32-demo-locked.png")
    window.unlock_button.click()


def _walk_setup(c: Composition, folder: Path, mode: str) -> None:
    window = c.window
    check(isinstance(window._identity_dialog, SetupDialog), f"[{mode}] setup follows the tour")
    window.close_all_popups()
    save(window, folder, "04-home-before-setup.png")
    window.show_page(window.reminders_page)
    save(window, folder, "05-reminders-before-setup.png")
    window.show_page(window.home)
    dialog = window.show_setup()
    save(dialog, folder, "06-setup-hello.png")
    dialog.main_button.click()
    check(dialog.step() is Step.CODE, f"[{mode}] the recovery code follows Windows Hello")
    save(dialog, folder, "07-setup-code.png")
    code = dialog.code_label.text()
    dialog.main_button.click()
    save(dialog, folder, "08-setup-copy.png")
    dialog.copy_input.setText(code)
    dialog.main_button.click()
    check(dialog.step() is Step.DONE, f"[{mode}] setup ends")
    save(dialog, folder, "09-setup-done.png")
    dialog.main_button.click()
    c.controller.set_display_name(SYNTHETIC_NAME)
    pump()


def _walk_identity(
    c: Composition, clock: ManualClock, hello: FakeHello, folder: Path, mode: str
) -> None:
    window, controller = c.window, c.controller
    window.show_page(window.home)
    controller.new_conversation()
    controller.set_private(True)
    pump()
    check(window.private_banner.isVisible(), f"[{mode}] Private mode says it is on")
    save(window, folder, "33-private-mode.png")
    window.show_page(window.privacy_page)
    save(window, folder, "34-privacy-private-mode.png")
    controller.set_private(False)
    controller.start_lockdown()
    save(window, folder, "35-lockdown.png")
    hello.answer = HelloStatus.CANCELED
    window.unlock_button.click()
    check(controller.locked, f"[{mode}] a canceled prompt unlocks nothing")
    save(window, folder, "36-unlock-canceled.png")
    dialog = window.show_recovery()
    save(dialog, folder, "37-recovery.png")
    for _ in range(5):
        dialog.input.setText("AAAAA-AAAAA-AAAAA-AAAAA-AAAAAA")
        dialog.continue_button.click()
    check(not dialog.continue_button.isEnabled(), f"[{mode}] five wrong codes make it wait")
    save(dialog, folder, "38-recovery-wait.png")
    dialog.reject()
    hello.answer = HelloStatus.OK
    window.unlock_button.click()
    check(not controller.locked, f"[{mode}] Windows Hello ends Lockdown")
    window.show_page(window.home)
    check("wrong recovery codes" in controller.messages[-1].text, f"[{mode}] wrong codes told")
    save(window, folder, "39-wrong-codes-reported.png")
    lost = RecoveryDialog(
        None,
        title="Eva can't open your data",
        lead=KEY_MISSING_TEXT + WITH_CODE_TEXT,
        check=lambda _code: CodeCheck(False),
    )
    lost.show()
    save(lost, folder, "40-key-missing.png")
    lost.set_watched(False)
    save(lost, folder, "42-key-missing-not-watched.png")
    lost.close()
    controller.set_watched(False)
    check(controller.locked, f"[{mode}] Eva locks when Windows won't say when it locks")
    save(window, folder, "41-not-watched.png")
    controller.set_watched(True)
    check(controller.locked, f"[{mode}] and does not open by itself afterwards")
    window.unlock_button.click()
    check(not controller.locked, f"[{mode}] Windows Hello opens it again")


def _walk(c: Composition, clock: ManualClock, hello: FakeHello, folder: Path, mode: str) -> None:
    window, controller = c.window, c.controller
    manager = ThemeManager.instance()
    if manager is None:
        raise SystemExit("no theme manager")
    controller.set_setting("ui.theme", mode)
    manager.apply(mode)
    window.resize(1280, 800)
    window.show()
    controller.startup()
    pump(0.5)

    tour = window.maybe_onboard()
    check(tour is not None, f"[{mode}] the welcome tour opens on first run")
    if tour is None:
        return
    save(tour, folder, "01-welcome-1.png")
    tour.next_button.click()
    save(tour, folder, "02-welcome-2.png")
    tour.next_button.click()
    save(tour, folder, "03-welcome-3.png")
    tour.next_button.click()
    pump()
    _walk_setup(c, folder, mode)
    check(window.maybe_onboard() is None, f"[{mode}] the tour does not open twice")

    check(window.home.greeting_label.text().endswith(SYNTHETIC_NAME), f"[{mode}] greeting")
    save(window, folder, "10-home.png")
    window.show_page(window.reminders_page)
    save(window, folder, "11-reminders-empty.png")
    window.show_page(window.home)

    say(c, "what can you do?")
    say(c, "remind me to call the plumber at 5 pm")
    approvals = window.approval_windows()
    check(len(approvals) == 1, f"[{mode}] a reminder request opens one approval window")
    approval = approvals[0]
    check(not approval.approve_button.isEnabled(), f"[{mode}] Approve starts disabled")
    check(approval.focusWidget() is approval.deny_button, f"[{mode}] Deny has the focus")
    check(window.home.pending_strip.isVisible(), f"[{mode}] the waiting request is shown")
    save(window, folder, "12-home-waiting.png")
    pump(1.2)
    check(approval.approve_button.isEnabled(), f"[{mode}] Approve arms after one second")
    save(approval, folder, "13-approval.png")
    hello.hold = True
    approval.approve_button.click()
    check(not c.core.reminders(), f"[{mode}] nothing is created while Windows Hello asks")
    save(approval, folder, "14-approval-hello.png")
    hello.answer_now()
    hello.hold = False
    pump()
    check(controller.messages[-1].text.startswith("Approved once."), f"[{mode}] approved once")
    save(window, folder, "15-conversation.png")

    say(c, "remind me to stretch in 2 minutes")
    approve_next(c)
    clock.advance(125)
    controller.tick()
    pump()
    check(window.reminder_popup.isVisible(), f"[{mode}] a due reminder opens its card")
    check(window.reminder_popup.title_label.text() == "Stretch", f"[{mode}] card shows it")
    save_floating(window.reminder_popup, folder, "16-reminder-card.png")
    window.reminder_popup.dismiss_button.click()

    window.show_page(window.reminders_page)
    check(window.reminders_page.upcoming_titles() == ["Call the plumber"], f"[{mode}] listed")
    save(window, folder, "17-reminders.png")
    window.show_page(window.activity_page)
    window.activity_page.verify_button.click()
    check(
        window.activity_page.verify_label.text().startswith("History verified"),
        f"[{mode}] activity history verifies",
    )
    save(window, folder, "18-activity.png")
    window.show_page(window.privacy_page)
    save(window, folder, "19-privacy.png")
    save_full_page(window.privacy_page, folder, "19-privacy-full.png")
    window.show_page(window.settings_page)
    save(window, folder, "20-settings.png")
    save_full_page(window.settings_page, folder, "20-settings-full.png")

    dialog = ConfirmDialog(window, FACTORY_RESET)
    dialog.show()
    check(not dialog.confirm_button.isEnabled(), f"[{mode}] delete-all waits for the word")
    save(dialog, folder, "21-factory-reset.png")
    dialog.reject()

    window.show_page(window.home)
    window.overlay.toggle()
    pump(0.3)
    window.overlay.input.setText("help")
    window.overlay.send_button.click()
    pump()
    check(window.overlay.reply_label.text() != "", f"[{mode}] quick ask answers")
    save_floating(window.overlay, folder, "22-quick-ask.png")
    window.overlay.hide()

    window.pause_button.click()
    say(c, "remind me to stretch in 5 minutes")
    check(window.paused_banner.isVisible(), f"[{mode}] the paused notice shows")
    check(not window.approval_windows(), f"[{mode}] paused Eva opens no approval window")
    save(window, folder, "23-paused.png")
    window.pause_button.click()

    window.lock_button.click()
    check(window.is_content_hidden(), f"[{mode}] lock hides every page")
    save(window, folder, "24-locked.png")
    window.unlock_button.click()

    controller.report_error()
    pump()
    check(window.error_banner.isVisible(), f"[{mode}] an unexpected error shows a notice")
    save(window, folder, "25-error-notice.png")
    next(b for b in window.error_banner.findChildren(QAbstractButton)).click()
    check(not window.error_banner.isVisible(), f"[{mode}] the notice can be dismissed")
    pump(4.3)  # the error look settles back to Ready after four seconds

    window.resize(600, 680)
    pump(0.3)
    check(window.sidebar.is_collapsed(), f"[{mode}] the sidebar folds to icons below 900 px")
    save(window, folder, "26-narrow.png")
    window.resize(1280, 800)

    _walk_identity(c, clock, hello, folder, mode)

    # A clock that jumps a year ahead puts clean-up on hold instead of deleting history.
    clock.set_wall(START + timedelta(days=400))
    controller.tick()
    pump()
    check(window.retention_banner.isVisible(), f"[{mode}] a clock jump holds clean-up")
    window.show_page(window.privacy_page)
    save(window, folder, "27-clean-up-on-hold.png")


# -- the scaling matrix -----------------------------------------------------------------------


def logical_size(screen: tuple[int, int], scale: float) -> tuple[int, int]:
    """The work area: the screen less the taskbar, in logical pixels."""
    return round(screen[0] / scale), round(screen[1] / scale) - TASKBAR


def clipped_texts(root: QWidget) -> list[str]:
    """Visible one-line labels and buttons narrower than their text needs."""
    found = []
    for widget in root.findChildren(QWidget):
        if not isinstance(widget, QLabel | QAbstractButton) or not widget.isVisible():
            continue
        if not widget.text() or (isinstance(widget, QLabel) and widget.wordWrap()):
            continue
        if widget.width() + 1 < widget.sizeHint().width():
            found.append(widget.text())
    return found


def inside(widget: QWidget, top: QWidget) -> bool:
    corner = widget.mapTo(top, QPoint(widget.width(), widget.height()))
    return widget.isVisible() and corner.x() <= top.width() and corner.y() <= top.height()


def _welcome(window: MainWindow, c: Composition) -> tuple[Any, list[QWidget]]:
    dialog = OnboardingDialog(c.controller, "Win+Alt+E", window)
    return dialog, [dialog.next_button, dialog.skip_button]


def _confirm(window: MainWindow) -> tuple[Any, list[QWidget]]:
    dialog = ConfirmDialog(window, FACTORY_RESET)
    return dialog, [dialog.cancel_button, dialog.confirm_button]


def _code(window: MainWindow, c: Composition) -> tuple[Any, list[QWidget]]:
    dialog = SetupDialog(c.controller, window, start=Step.CODE)
    return dialog, [dialog.main_button, dialog.second_button]


def _recovery(window: MainWindow) -> tuple[Any, list[QWidget]]:
    dialog = RecoveryDialog(
        window, lead=KEY_MISSING_TEXT + WITH_CODE_TEXT, check=lambda _code: CodeCheck(False)
    )
    dialog.set_watched(False)  # with its warning: the most it ever has to show
    return dialog, [dialog.fresh_button, dialog.cancel_button, dialog.continue_button]


def scaling_child(app: QApplication, data: Path, screen: tuple[int, int], scale: float) -> int:
    width, height = logical_size(screen, scale)
    tag = f"{screen[0]}x{screen[1]}-{round(scale * 100)}"
    folder = OUT / "scaling"
    folder.mkdir(parents=True, exist_ok=True)
    c = open_composition(app, data, ManualClock(START), FakeHello())
    result: dict[str, object] = {
        "screen": tag,
        "logical": f"{width}x{height}",
        "platform": app.platformName(),
    }
    problems: list[str] = []
    window = c.window
    minimum = window.minimumSize()
    client = height - FRAME  # what a maximised window has inside its title bar
    result["minimum"] = f"{minimum.width()}x{minimum.height()}"
    result["supported"] = width >= minimum.width() and client >= minimum.height()
    try:
        c.controller.set_setting("ui.onboarded", True)
        window.resize(width, client)
        window.show()
        c.controller.startup()
        pump(0.4)
        set_up(c).close()
        say(c, "remind me to call the plumber at 5 pm")
        pump(0.3)
        result["scale"] = window.devicePixelRatioF()
        result["window"] = f"{window.width()}x{window.height()}"
        if abs(window.devicePixelRatioF() - scale) > 0.01:
            problems.append(f"device pixel ratio {window.devicePixelRatioF()}")
        if result["supported"] and (window.width(), window.height()) != (width, client):
            problems.append(f"window is {window.width()}x{window.height()}")
        home = window.home
        for name, widget in (
            ("composer", home.composer),
            ("send button", home.send_button),
            ("review button", home.pending_strip.review_button),
            ("pause button", window.pause_button),
            ("lock button", window.lock_button),
            ("status word", window.topbar.status_label),
        ):
            if not inside(widget, window):
                problems.append(f"{name} outside the window")
        if window.sidebar.is_collapsed() != (window.width() < 900):
            problems.append("sidebar fold does not match the width")
        problems += [f"clipped: {text}" for text in clipped_texts(window)]
        save(window, folder, f"{tag}-home.png")
        approval = window.approval_windows()[0]
        approval.fit_to(QRect(0, 0, width, height))  # the emulated screen, not this PC's
        pump(1.2)
        result["approval"] = f"{approval.width()}x{approval.height()}"
        if approval.frameGeometry().height() > height:
            problems.append(f"approval window taller than the screen ({approval.height()})")
        for name, widget in (("Approve", approval.approve_button), ("Deny", approval.deny_button)):
            if not inside(widget, approval):
                problems.append(f"{name} outside the approval window")
        problems += [f"approval clipped: {text}" for text in clipped_texts(approval)]
        save(approval, folder, f"{tag}-approval.png")
        window.show_page(window.settings_page)
        pump()
        problems += [f"settings clipped: {text}" for text in clipped_texts(window)]
        save(window, folder, f"{tag}-settings.png")
        c.controller.toggle_pause()
        pump()
        if window.pause_button.text() != "Resume" or not inside(window.pause_button, window):
            problems.append("Resume outside the window")
        problems += [f"paused clipped: {text}" for text in clipped_texts(window)]
        c.controller.toggle_pause()
        c.controller.lock()
        pump()
        if not inside(window.unlock_button, window):
            problems.append("Unlock outside the window")
        problems += [f"locked clipped: {text}" for text in clipped_texts(window)]
        save(window, folder, f"{tag}-locked.png")
        c.controller.set_watched(False)
        pump()
        page = window.lock_page
        for name, widget in (
            ("warning", page.detail),
            ("recovery button", page.recovery_button),
            ("pause button", window.pause_button),
        ):
            if not inside(widget, window):
                problems.append(f"not watched: {name} outside the window")
        problems += [f"not watched clipped: {text}" for text in clipped_texts(window)]
        save(window, folder, f"{tag}-not-watched.png")
        c.controller.set_watched(True)
        c.controller.unlock()
        for name, dialog, buttons in (
            ("welcome", *_welcome(window, c)),
            ("factory reset", *_confirm(window)),
            ("recovery code", *_code(window, c)),
            ("recovery", *_recovery(window)),
        ):
            dialog.show()
            pump(0.1)
            dialog.fit_to(QRect(0, 0, width, height))
            pump(0.2)
            if dialog.frameGeometry().height() > height or dialog.width() > width:
                problems.append(f"{name} dialog larger than the screen")
            if not all(inside(b, dialog) for b in buttons):
                problems.append(f"{name} buttons outside the dialog")
            problems += [f"{name} clipped: {text}" for text in clipped_texts(dialog)]
            save(dialog, folder, f"{tag}-{name.replace(' ', '-')}.png")
            dialog.close()
    finally:
        c.shutdown()
    result["problems"] = problems
    print("RESULT " + json.dumps(result))
    return 1 if problems and result["supported"] else 0


def physical_screen() -> tuple[int, int]:
    """This PC's primary screen in physical pixels."""
    import ctypes

    user32 = ctypes.windll.user32
    user32.SetProcessDPIAware()
    return int(user32.GetSystemMetrics(0)), int(user32.GetSystemMetrics(1))


def _render(data: Path, screen: tuple[int, int], scale: float, larger: bool) -> dict[str, Any]:
    env = dict(os.environ, QT_ENABLE_HIGHDPI_SCALING="0", QT_SCALE_FACTOR=str(scale))
    if larger:
        env["QT_QPA_PLATFORM"] = "offscreen"
    size = f"{screen[0]}x{screen[1]}"
    folder = data / f"{size}-{round(scale * 100)}"
    done = subprocess.run(
        [sys.executable, __file__, str(folder), "--child", size, str(scale)],
        env=env, capture_output=True, text=True, check=False, timeout=180,
    )  # fmt: skip
    lines = [ln for ln in done.stdout.splitlines() if ln.startswith("RESULT ")]
    if not lines:
        raise SystemExit(f"no result for {screen} at {scale}\n{done.stdout}\n{done.stderr}"[-3000:])
    row: dict[str, Any] = json.loads(lines[-1].removeprefix("RESULT "))
    row["failed"] = done.returncode != 0
    return row


def scaling_matrix(data: Path) -> int:
    here = physical_screen()
    print(f"this PC's screen: {here[0]}x{here[1]}")

    def render(case: tuple[tuple[int, int], float]) -> dict[str, Any]:
        screen, scale = case
        # Windows keeps a window within the screen, so a larger screen is rendered offscreen.
        return _render(data, screen, scale, screen[0] > here[0] or screen[1] > here[1])

    with ThreadPoolExecutor(4) as pool:  # each size is a process of its own
        rows = list(pool.map(render, [(screen, scale) for screen in SCREENS for scale in SCALES]))
    failed = sum(row.pop("failed") for row in rows)
    for row in rows:
        if not row["supported"]:
            verdict = f"smaller than Eva's minimum window ({row['minimum']}): not supported"
        else:
            verdict = "ok" if not row["problems"] else "; ".join(row["problems"])
        print(f"{row['screen']:>15}  {row['platform']:>9}  {row['logical']:>10}  {verdict}")
    (OUT / "scaling" / "results.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    return 1 if failed else 0


# -- entry ------------------------------------------------------------------------------------


def _scratch(path: str) -> Path:
    data = Path(path).resolve()
    real = data_dir({k: v for k, v in os.environ.items() if k != "EVA_DATA_DIR"}).resolve()
    if data == real or real in data.parents:
        raise SystemExit("refusing to use Eva's real data folder")
    if data.exists() and any(data.iterdir()):
        raise SystemExit("data folder must be empty or missing")
    return data


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    data = _scratch(argv[1])
    if argv[2:3] == ["--scaling"]:
        return scaling_matrix(data)
    app = QApplication(sys.argv[:1])
    print(f"Qt platform: {app.platformName()}")
    if argv[2:3] == ["--child"]:
        width, height = (int(n) for n in argv[3].split("x"))
        return scaling_child(app, data, (width, height), float(argv[4]))
    for mode in argv[2:3] or ("dark", "light", "violet"):
        walkthrough(app, data / mode, mode)
    print(f"{len(CHECKS)} checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
