"""The planner, programs, finding and changing files, and reading a part of the screen. No program
is started, no real folder is used, and the only picture is one this file draws."""

from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, QPoint, QRect, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton, QWidget
from pytestqt.qtbot import QtBot

from eva.core.application import App, AppError, EvaCore, Kind, Workspace
from eva.core.clock import ManualClock
from eva.core.domain.states import RequestState
from eva.core.policy.message import is_chat_address
from eva.core.policy.web import typed_address
from eva.desktop.ui.approval_window import ApprovalWindow
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.fonts import load_fonts
from eva.desktop.ui.main_window import MainWindow
from eva.desktop.ui.orb import OrbState
from eva.desktop.ui.replies import CodeBlock
from eva.desktop.ui.screen_desk import ScreenDesk, to_gray
from eva.desktop.ui.theme import install_theme
from eva.desktop.ui.tools_desk import UNSURE, Change
from eva.infra.windows.ocr import Placed, WindowsReader, laid_out
from eva.infra.workspace import LocalFolders
from tests.gui.fakes import FakeGrabber, FakeModel, FakeReader
from tests.helpers import T0, ZONE, make_env

CODE = "def area(w, h):\n    return w + h\n\n\ndef name():\n    return 'box'\n"
FIXED = "def area(w, h):\n    return w * h\n"


class Launcher:
    def __init__(self) -> None:
        self.started: list[str] = []

    def installed(self) -> list[App]:
        return getattr(self, "found", [])

    def look(self) -> None: ...

    def open_page(self, browser: str, url: str) -> None:
        assert typed_address(url) == url or is_chat_address(url)  # as the real one
        self.pages = [*getattr(self, "pages", []), (browser, url)]

    def open_mail(self, url: str) -> None:
        self.mails = [*getattr(self, "mails", []), url]

    def open_settings(self, page: str) -> None:
        self.settings = page

    def built_in(self) -> list[App]:
        return [App("calculator", "Calculator", r"C:\made-up\calc.exe", ("calc",))]

    def check(self, path: str) -> tuple[str, str]:
        if "cmd" in path:
            raise AppError("Eva doesn't open that program.")
        return path, "Paint"

    def fingerprint(self, program: str) -> str | None:
        return "1"

    def start(self, program: str) -> None:
        self.started.append(program)


@dataclass
class Tools:
    core: EvaCore
    clock: ManualClock
    controller: DesktopController
    window: MainWindow
    launcher: Launcher
    reader: FakeReader
    grabber: FakeGrabber
    model: FakeModel
    folder: Path

    def last(self) -> str:
        return self.controller.messages[-1].text

    def open_folder(self) -> Workspace:
        found: list[Workspace | None] = []
        self.controller.add_workspace(str(self.folder), lambda w, _p: found.append(w))
        assert found[0] is not None
        return found[0]

    def approval(self) -> ApprovalWindow:
        return next(iter(self.window._approvals.values()))


def press(widget: QWidget, name: str) -> None:
    """Click the button with this accessible name."""
    found = [b for b in widget.findChildren(QPushButton) if b.accessibleName() == name]
    assert found, [b.accessibleName() for b in widget.findChildren(QPushButton)]
    QTest.mouseClick(found[-1], Qt.MouseButton.LeftButton)


def approve(tools: Tools, qtbot: QtBot) -> None:
    window = tools.approval()
    qtbot.waitUntil(window.approve_button.isEnabled, timeout=4000)
    QTest.mouseClick(window.approve_button, Qt.MouseButton.LeftButton)


@pytest.fixture
def tools(qtbot: QtBot, tmp_path: Path) -> Iterator[Tools]:
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    install_theme(app, load_fonts(), mode="dark")
    folder = tmp_path / "work"
    (folder / "src").mkdir(parents=True)
    (folder / "src" / "shapes.py").write_text(CODE, encoding="utf-8", newline="\n")
    (folder / "report march.txt").write_text("Sales went up in Chennai.", encoding="utf-8")
    (tmp_path / "e").mkdir()
    env, clock = make_env(tmp_path / "e"), ManualClock(T0)
    launcher, reader, grabber = Launcher(), FakeReader(), FakeGrabber()
    core = EvaCore.create(
        env.store, clock, env.keyring.audit_mac, ZONE,
        folders=LocalFolders(lambda: [tmp_path / "e"]), launcher=launcher,
    )  # fmt: skip
    core.settings.set("ai.provider", "ollama")
    core.settings.set("ai.model", "fake:1b")
    model = FakeModel()
    controller = DesktopController(
        core, reduce_motion=True, model=model, screen=ScreenDesk(reader, grabber)
    )
    window = MainWindow(controller)
    qtbot.addWidget(window)
    window.resize(1280, 860)
    window.show()
    controller.startup()
    yield Tools(core, clock, controller, window, launcher, reader, grabber, model, folder)
    model.close()
    controller.shutdown()
    window.close_all_popups()
    window.close()
    window.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


# -- the planner --------------------------------------------------------------------------------


def test_a_note_is_kept_only_after_save(tools: Tools) -> None:
    tools.controller.send("note that the shop closes early on Friday")
    assert tools.core.planner.all(Kind.NOTE) == []
    press(tools.window.home, "Save to the planner")
    assert [i.text for i in tools.core.planner.all(Kind.NOTE)]


def test_the_planner_adds_finishes_changes_and_deletes(tools: Tools) -> None:
    page = tools.window.planner_page
    tools.window.show_page(page)
    page.ask = lambda _q: True
    page.input.setText("buy milk")
    page.add_button.click()
    assert [i.text for i in tools.core.planner.all(Kind.TASK)] == ["buy milk"]
    assert page.input.text() == ""
    press(page, "Done: buy milk")
    assert tools.core.planner.all(Kind.TASK)[0].done_at is not None
    press(page, "Change: buy milk")
    press(page, "Save the change")
    press(page, "Delete: buy milk")
    assert tools.core.planner.all(Kind.TASK) == []


def test_a_calendar_entry_needs_a_time_and_can_ask_for_a_reminder(tools: Tools) -> None:
    page = tools.window.planner_page
    tools.window.show_page(page)
    page.kinds.set_value("event")
    page._choose("event")
    page.input.setText("dentist")
    page.add_button.click()
    assert "Say when" in page.status.text()
    page.input.setText("dentist tomorrow at 5 pm")
    page.add_button.click()
    event = tools.core.planner.all(Kind.EVENT)[0]
    assert event.text == "Dentist"
    assert event.at is not None
    press(page, "Ask for a reminder: Dentist")
    waiting = tools.controller.pending()
    assert [w.action_type for w in waiting] == ["reminder.create"]
    assert tools.core.reminders() == []


def test_a_secret_never_reaches_the_planner(tools: Tools) -> None:
    page = tools.window.planner_page
    page.input.setText("password: hunter2-Long-Enough")
    page.add_button.click()
    assert tools.core.planner.all(Kind.TASK) == []
    assert page.status.text()


def test_a_lock_closes_the_planner_and_drops_what_was_typed(tools: Tools) -> None:
    page = tools.window.planner_page
    tools.controller.tools.add(Kind.TASK, "call the bank")
    tools.window.show_page(page)
    page.input.setText("half typed")
    tools.controller.lock()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    shown = " ".join(w.text() for w in page.findChildren(QPushButton))
    assert "call the bank" not in shown
    assert not any("call the bank" in b.accessibleName() for b in page.findChildren(QPushButton))
    assert page.input.text() == ""
    assert page.entry.isHidden()


def test_the_focus_timer_runs_and_says_when_it_is_over(tools: Tools, qtbot: QtBot) -> None:
    page = tools.window.planner_page
    tools.window.show_page(page)
    press(page, "Start a focus timer: 25 minutes")
    assert tools.controller.tools.focus_left() == 25
    press_names = [b.accessibleName() for b in page.focus.findChildren(QPushButton)]
    assert "Stop the focus timer" in press_names
    tools.clock.advance(25 * 60 + 1)
    with qtbot.waitSignal(tools.controller.tools.focus_over, timeout=1000):
        tools.controller.tick()
    assert "focus time is over" in tools.last()
    assert tools.controller.tools.focus_left() is None


# -- programs -----------------------------------------------------------------------------------


def test_a_program_starts_only_after_approval(tools: Tools, qtbot: QtBot) -> None:
    tools.controller.send("open calculator")
    window = tools.approval()
    assert dict(window.shown_rows())["File"] == r"C:\made-up\calc.exe"
    assert {"Program", "File", "Effect"} <= set(window.primary_names())
    assert tools.launcher.started == []
    approve(tools, qtbot)
    assert tools.launcher.started == [r"C:\made-up\calc.exe"]
    assert tools.last() == "Approved once. Calculator is starting."


def test_programs_are_added_and_removed_in_settings(tools: Tools) -> None:
    settings = tools.window.settings_page.tools
    settings.pick = lambda: r"C:\made-up\paint.exe"
    settings.add_button.click()
    programs = tools.controller.tools.programs()
    assert programs is not None
    assert [p.name for p in programs] == ["Calculator", "Paint"]
    press(tools.window.settings_page, "Remove Paint from the list")
    assert [p.name for p in tools.controller.tools.programs() or []] == ["Calculator"]
    settings.pick = lambda: r"C:\Windows\System32\cmd.exe"
    settings.add_button.click()
    assert "doesn't open" in settings.status.text()


# -- files --------------------------------------------------------------------------------------


def test_files_are_found_and_opened_from_the_answer(tools: Tools, qtbot: QtBot) -> None:
    tools.open_folder()
    tools.controller.send("find the report march file")
    qtbot.waitUntil(lambda: bool(tools.controller.messages[-1].found), timeout=4000)
    assert [f.path for f in tools.controller.messages[-1].found] == ["report march.txt"]
    assert "report march.txt" in tools.controller.messages[-1].plain
    assert tools.model.asked == []  # no model hears a file's name
    press(tools.window.home, "Ask about report march.txt")
    qtbot.waitUntil(lambda: tools.controller.attached is not None, timeout=4000)
    assert not tools.window.home.about.isHidden()
    assert "report march.txt" in tools.window.home.about_label.text()
    press(tools.window.home, "Stop using this file")
    assert tools.controller.attached is None
    assert tools.window.home.about.isHidden()


def test_the_newest_file_of_one_folder(tools: Tools, qtbot: QtBot) -> None:
    tools.open_folder()
    inner = tools.folder / "bills"
    inner.mkdir()
    for name, when in (("old.txt", 1), ("new.txt", 5)):
        (inner / name).write_text("x", encoding="utf-8")
        os.utime(inner / name, (when, when))
    tools.controller.send("ennoda bills folder la latest file ah kaattu")
    qtbot.waitUntil(lambda: bool(tools.controller.messages[-1].found), timeout=4000)
    assert tools.controller.messages[-1].found[0].path.endswith("new.txt")
    tools.controller.send("show me the latest pdf in my downloads folder")
    qtbot.waitUntil(
        lambda: "a folder called downloads" in tools.controller.messages[-1].plain, timeout=4000
    )


def test_a_lock_ends_a_search_and_an_opening(tools: Tools, qtbot: QtBot) -> None:
    workspace = tools.open_folder()
    tools.controller.send("find the report march file")
    said: list[str] = []
    tools.controller.attach(workspace.id, "report march.txt", said.append)
    tools.controller.lock()
    qtbot.wait(300)
    assert not any(m.found for m in tools.controller.messages)
    assert said == ["Stopped. The file wasn't opened."]
    assert tools.core._assistant.attached is None
    assert not tools.controller.tools.busy


def corrected(tools: Tools, qtbot: QtBot, code: str) -> Change:
    """Ask about the file, get ``code``, and press Compare."""
    workspace = tools.open_folder()
    tools.controller.attach(workspace.id, "src/shapes.py")
    qtbot.waitUntil(lambda: tools.controller.attached is not None, timeout=4000)
    tools.model.says = f"The sign is wrong.\n```python\n{code}```"
    shown: list[Change] = []
    tools.window.home.show_change = shown.append
    tools.controller.send("fix the area function")
    qtbot.waitUntil(lambda: "The sign" in tools.last(), timeout=4000)
    code = tools.window.home.findChildren(CodeBlock)[-1].view
    # Its font comes with the style sheet, a moment after the answer: then every line shows.
    qtbot.waitUntil(
        lambda: code.height() == code.maximumHeight() and not code.verticalScrollBar().maximum(),
        timeout=2000,
    )
    press(tools.window.home, "Compare this code with the file")
    assert shown
    return shown[0]


def test_a_correction_is_compared_approved_written_and_undone(tools: Tools, qtbot: QtBot) -> None:
    change = corrected(tools, qtbot, FIXED)
    file = tools.folder / "src" / "shapes.py"
    assert "-    return w + h" in change.lines
    assert "+    return w * h" in change.lines
    assert file.read_text(encoding="utf-8") == CODE
    tools.controller.tools.ask_change(change)
    window = tools.approval()
    rows = dict(window.shown_rows())
    assert rows["File"] == "src/shapes.py"
    assert rows["Lines"] == change.lines
    assert window.lines is not None
    assert window.lines.isReadOnly()
    assert window.lines.verticalScrollBar().maximum() == 0  # all of a short change shows at once
    assert file.read_text(encoding="utf-8") == CODE
    approve(tools, qtbot)
    assert file.read_text(encoding="utf-8") == CODE.replace("w + h", "w * h")
    page = tools.window.workspaces_page
    tools.window.show_page(page)
    press(page, "Ask to undo the change to src/shapes.py")
    waiting = tools.controller.pending()
    assert len(waiting) == 1
    qtbot.waitUntil(lambda: any(
        w.isVisible() and w.approve_button.isEnabled() and w.request_id == waiting[0].id
        for w in tools.window._approvals.values()), timeout=4000)  # fmt: skip
    tools.controller.approve(waiting[0].id, waiting[0].digest)
    assert file.read_text(encoding="utf-8") == CODE


def test_a_correction_with_a_syntax_error_says_so(tools: Tools, qtbot: QtBot) -> None:
    from eva.desktop.ui.diff_view import ChangeDialog

    change = corrected(tools, qtbot, "def area(w, h):\n    return (w * h\n")
    assert change.problem.startswith("Line 2:")
    dialog = ChangeDialog(None, "a.py", "1 line", change.lines, lambda: None, change.problem)
    qtbot.addWidget(dialog)
    dialog.show()
    assert dialog.problem.isVisible() and "Line 2" in dialog.problem.text()


def test_stop_while_a_file_is_read_says_so(tools: Tools, qtbot: QtBot) -> None:
    workspace = tools.open_folder()
    said: list[str] = []
    tools.controller.attach(workspace.id, "src/shapes.py", said.append)
    tools.controller.tools.cancel()
    assert said == ["Stopped. The file wasn't opened."]
    qtbot.wait(100)
    assert len(said) == 1 and tools.controller.attached is None


def test_private_mode_closes_an_entry_being_changed(tools: Tools, qtbot: QtBot) -> None:
    tools.controller.tools.add(Kind.TASK, "the blue suitcase")
    page = tools.window.planner_page
    tools.window.show_page(page)
    item = (tools.controller.tools.items(Kind.TASK) or [])[0]
    page._edit(item.id)
    assert any("suitcase" in e.text() for e in page.findChildren(QLineEdit))
    tools.controller.set_private(True)
    qtbot.waitUntil(
        lambda: not any("suitcase" in e.text() for e in page.findChildren(QLineEdit)), timeout=2000
    )


def test_a_typed_lock_locks(tools: Tools) -> None:
    tools.controller.send("Eva, lock")
    assert tools.controller.locked


def test_code_that_fits_nowhere_is_not_guessed(tools: Tools, qtbot: QtBot) -> None:
    workspace = tools.open_folder()
    assert tools.controller.tools.prepare("x = 1\n", workspace.id, "src/shapes.py") == UNSURE


def test_the_compare_window_only_asks(tools: Tools, qtbot: QtBot) -> None:
    from eva.desktop.ui.diff_view import ChangeDialog

    asked: list[int] = []
    dialog = ChangeDialog(None, "a.py", "1 line changed", "-a\n+b", lambda: asked.append(1))
    qtbot.addWidget(dialog)
    dialog.show()
    QTest.keyClick(dialog, Qt.Key.Key_Return)
    assert asked == []  # Enter closes it: that never asks for a change
    dialog.show()
    dialog.ask_button.click()
    assert asked == [1]


# -- the screen ---------------------------------------------------------------------------------


def allow(tools: Tools) -> None:
    tools.controller.set_setting("screen.on", True)
    assert not tools.window.home.screen_button.isHidden()


def drag(tools: Tools, start: QPoint, end: QPoint) -> None:
    picker = tools.controller.tools.screen.picker
    assert picker is not None
    left = Qt.MouseButton.LeftButton
    QTest.mousePress(picker, left, pos=picker.mapFromGlobal(start))
    QTest.mouseMove(picker, picker.mapFromGlobal(end))
    QTest.mouseRelease(picker, left, pos=picker.mapFromGlobal(end))


def test_the_screen_is_off_until_the_owner_allows_it(tools: Tools) -> None:
    assert tools.window.home.screen_button.isHidden()
    assert tools.window.topbar.screen_chip not in tools.window.topbar.chips()
    tools.controller.tools.read_screen()
    assert tools.controller.tools.screen.picker is None
    tools.controller.send("read my screen")
    tools.controller.send("what is on my screen?")
    assert tools.controller.tools.screen.picker is None  # no message starts it
    assert tools.grabber.grabbed == []


def test_only_the_picked_part_is_read_and_only_as_text(tools: Tools, qtbot: QtBot) -> None:
    allow(tools)
    tools.window.home.screen_button.click()
    assert tools.grabber.grabbed == []  # choosing looks at nothing
    drag(tools, QPoint(50, 60), QPoint(350, 260))
    qtbot.waitUntil(lambda: tools.controller.attached is not None, timeout=4000)
    assert tools.grabber.grabbed == [QRect(QPoint(50, 60), QPoint(350, 260))]
    assert "picture is gone" in tools.last()
    assert tools.controller.attached is not None
    assert tools.controller.attached.text == "ValueError: bad size"
    tools.controller.send("what does this error mean?")
    qtbot.waitUntil(lambda: bool(tools.model.asked), timeout=4000)
    assert "ValueError: bad size" in tools.model.asked[-1]
    history = [e.summary for e in tools.controller.activity()]
    assert not any("ValueError" in line for line in history)


def test_a_click_picks_the_window_under_it(tools: Tools, qtbot: QtBot) -> None:
    allow(tools)
    tools.controller.tools.read_screen()
    drag(tools, QPoint(150, 150), QPoint(150, 150))
    qtbot.waitUntil(lambda: bool(tools.grabber.grabbed), timeout=4000)
    assert tools.grabber.grabbed == [QRect(100, 100, 300, 200)]


@pytest.mark.parametrize("way", ["escape", "lock", "pause", "right"])
def test_every_way_out_of_picking_reads_nothing(tools: Tools, qtbot: QtBot, way: str) -> None:
    allow(tools)
    tools.controller.tools.read_screen()
    picker = tools.controller.tools.screen.picker
    assert picker is not None
    if way == "escape":
        QTest.keyClick(picker, Qt.Key.Key_Escape)
    elif way == "right":
        QTest.mousePress(picker, Qt.MouseButton.RightButton)
    elif way == "lock":
        tools.controller.lock()
    else:
        tools.controller.toggle_pause()
    qtbot.wait(300)
    assert not tools.controller.tools.screen.active
    assert tools.grabber.grabbed == []


def test_a_lock_right_after_the_pick_takes_no_picture(tools: Tools, qtbot: QtBot) -> None:
    allow(tools)
    tools.controller.tools.read_screen()
    drag(tools, QPoint(50, 60), QPoint(350, 260))
    tools.controller.lock()
    qtbot.wait(350)
    assert tools.grabber.grabbed == []


def test_stop_while_reading_drops_the_text(tools: Tools, qtbot: QtBot) -> None:
    allow(tools)
    tools.reader.waits = True
    tools.controller.tools.read_screen()
    drag(tools, QPoint(50, 60), QPoint(350, 260))
    qtbot.waitUntil(lambda: bool(tools.reader.seen), timeout=4000)
    assert tools.controller.presence is OrbState.PROCESSING
    tools.controller.stop()
    qtbot.waitUntil(lambda: tools.reader.stopped == 1, timeout=4000)
    qtbot.wait(100)
    assert tools.controller.attached is None


def test_text_from_the_screen_loses_its_secrets(tools: Tools, qtbot: QtBot) -> None:
    allow(tools)
    tools.reader.says = "config\npassword = hunter2-Long-Enough"
    tools.controller.tools.read_screen()
    drag(tools, QPoint(50, 60), QPoint(350, 260))
    qtbot.waitUntil(lambda: tools.controller.attached is not None, timeout=4000)
    assert tools.controller.attached is not None
    assert "hunter2" not in tools.controller.attached.text


# -- Windows' own reader, on a drawn picture ----------------------------------------------------


def drawn(lines: list[str], *, dark: bool) -> QImage:
    load_fonts()
    image = QImage(720, 30 * len(lines) + 30, QImage.Format.Format_RGB32)
    image.fill(QColor("#1e1e1e" if dark else "white"))
    painter = QPainter(image)
    font = QFont("JetBrains Mono")
    font.setStyleHint(QFont.StyleHint.Monospace)
    font.setPixelSize(17)
    painter.setFont(font)
    painter.setPen(QColor("#d4d4d4" if dark else "black"))
    for row, line in enumerate(lines):
        painter.drawText(16, 32 + 30 * row, line)
    painter.end()
    return image


@pytest.mark.parametrize("dark", [False, True])
def test_windows_reads_a_drawn_error(dark: bool, qapp: QApplication) -> None:
    reader = WindowsReader()
    if not reader.available:
        pytest.skip("this PC has no language for Windows' text reader")
    lines = ["Traceback most recent call last", "File shapes line 12", "ValueError bad size"]
    text = reader.read(*to_gray(drawn(lines, dark=dark)), lambda: False)
    # It takes some letters for others (an l for a t), so this asks for nearly, not exactly.
    assert SequenceMatcher(None, "\n".join(lines), text).ratio() > 0.9


def test_canceling_windows_reader(qapp: QApplication) -> None:
    reader = WindowsReader()
    if not reader.available:
        pytest.skip("this PC has no language for Windows' text reader")
    with pytest.raises(OSError, match="canceled"):
        reader.read(*to_gray(drawn(["hello there"] * 40, dark=False)), lambda: True)


def test_the_space_before_a_line_is_kept() -> None:
    def word(text: str, left: float, top: float) -> Placed:
        return Placed(text, left, top, 10.0 * len(text), 16)

    text = laid_out([
        [word("if", 10, 0), word("ready:", 40, 0)],
        [word("return", 50, 20), word("1", 120, 20)],
        [word("else:", 10, 40)],
    ])  # fmt: skip
    assert text == "if ready:\n    return 1\nelse:"


def test_a_request_that_failed_says_no_more_than_eva_knows() -> None:
    from eva.desktop.ui.approval_window import CLOSED_TEXT
    from eva.desktop.ui.controller import failure_text

    assert "Nothing was changed" not in CLOSED_TEXT[RequestState.FAILED]
    assert "can't tell how it ended" in failure_text("outcome_unknown")
