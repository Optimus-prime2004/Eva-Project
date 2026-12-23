"""Composition root: the real wiring with a fake key protector, and the single-instance exit."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QSystemTrayIcon
from pytestqt.qtbot import QtBot

from eva.app import compose, factory_reset_notice
from eva.core.clock import ManualClock
from eva.desktop.ui.instance import acquire_instance_lock
from eva.desktop.ui.main_window import MainWindow
from eva.infra.logging_setup import LOG_FILE, close_logging, configure_logging
from eva.infra.paths import ensure_layout
from eva.infra.storage.reset import ResetReport
from tests.helpers import MARKER, T0, ZONE, FakeProtector, make_env

ROOT = Path(__file__).resolve().parents[2]


def test_compose_builds_a_working_app(qtbot: QtBot, tmp_path: Path) -> None:
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    layout = ensure_layout(tmp_path / "Eva")
    composition = compose(
        app, layout, protector=FakeProtector(), demo=True, clock=ManualClock(T0), zone=ZONE,
        use_tray=False, use_hotkey=False,
    )  # fmt: skip
    qtbot.addWidget(composition.window)
    try:
        composition.controller.startup()
        composition.controller.send("remind me to stretch in 10 minutes")
        assert len(composition.core.pending()) == 1
        assert layout.database.exists() and any(layout.keys.iterdir())
    finally:
        composition.shutdown()


def test_the_trays_resume_goes_through_the_window(
    qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Windows shows its prompt reliably only for a window in front, so the tray must not skip it.
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    asked: list[bool] = []
    monkeypatch.setattr(MainWindow, "pause_or_resume", lambda _self: asked.append(True))
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", lambda: True)
    monkeypatch.setattr(QSystemTrayIcon, "show", lambda _self: None)
    composition = compose(
        app, ensure_layout(tmp_path / "Eva"), protector=FakeProtector(), demo=True,
        clock=ManualClock(T0), zone=ZONE, use_hotkey=False,
    )  # fmt: skip
    qtbot.addWidget(composition.window)
    try:
        assert composition.tray is not None
        composition.tray._pause.trigger()
        assert asked == [True]
    finally:
        composition.shutdown()


def test_without_a_tray_closing_the_window_quits(tmp_path: Path) -> None:
    # With no tray icon to reopen it from, a closed window must not leave Eva running unseen.
    child = (
        "import sys\n"
        "from pathlib import Path\n"
        "from PySide6.QtCore import QTimer\n"
        "from PySide6.QtWidgets import QApplication\n"
        "from eva.app import compose\n"
        "from eva.core.clock import ManualClock\n"
        "from eva.infra.paths import ensure_layout\n"
        "from tests.helpers import T0, ZONE, FakeProtector\n"
        "app = QApplication([])\n"
        "app.setQuitOnLastWindowClosed(False)  # as run_app does\n"
        "c = compose(app, ensure_layout(Path(sys.argv[1])), protector=FakeProtector(), demo=True,\n"
        "            clock=ManualClock(T0), zone=ZONE, use_tray=False, use_hotkey=False)\n"
        "c.window.show()\n"
        "QTimer.singleShot(300, c.window.close)\n"
        "QTimer.singleShot(8000, lambda: app.exit(7))  # still running: the bug\n"
        "code = app.exec()\n"
        "c.shutdown()\n"
        "sys.exit(code)\n"
    )
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen",
           "PYTHONPATH": os.pathsep.join([str(ROOT / "src"), str(ROOT)])}  # fmt: skip
    result = subprocess.run(
        [sys.executable, "-c", child, str(tmp_path / "Eva")], env=env, capture_output=True,
        timeout=60, check=False,
    )  # fmt: skip
    assert result.returncode == 0, (result.returncode, result.stderr[-2000:])


@pytest.mark.qt_no_exception_capture
def test_error_in_a_qt_callback_is_logged_without_its_text(qtbot: QtBot, tmp_path: Path) -> None:
    # Eva runs under pythonw, which has no console: an error in a timer or click handler
    # must reach eva.log (type and frames only) instead of vanishing.
    previous = sys.excepthook
    handler = configure_logging(tmp_path / "logs", capture_unhandled=True)
    try:

        def failing_tick() -> None:
            raise RuntimeError(f"bank details {MARKER}")

        QTimer.singleShot(0, failing_tick)
        qtbot.wait(50)
    finally:
        close_logging(handler)
    text = (tmp_path / "logs" / LOG_FILE).read_text(encoding="utf-8")
    events = [json.loads(line) for line in text.splitlines()]
    assert [e["event"] for e in events] == ["app.unhandled_error"]
    assert events[0]["error_type"] == "RuntimeError"
    assert any("failing_tick" in frame for frame in events[0]["trace"])
    assert MARKER not in text and "bank" not in text
    assert sys.excepthook is previous  # close_logging puts the old hook back


def test_deleted_key_folder_is_reported_not_regenerated(qtbot: QtBot, tmp_path: Path) -> None:
    import shutil

    from eva.app import KEY_MISSING_TEXT
    from eva.infra.security.keyring import KeyMissingError

    app = QApplication.instance()
    assert isinstance(app, QApplication)
    layout = ensure_layout(tmp_path / "Eva")
    first = compose(
        app, layout, protector=FakeProtector(), demo=True, clock=ManualClock(T0), zone=ZONE,
        use_tray=False, use_hotkey=False,
    )  # fmt: skip
    first.shutdown()
    first.window.deleteLater()
    shutil.rmtree(layout.keys)
    layout.keys.mkdir()
    with pytest.raises(KeyMissingError):
        compose(
            app, layout, protector=FakeProtector(), demo=True, clock=ManualClock(T0), zone=ZONE,
            use_tray=False, use_hotkey=False,
        )  # fmt: skip
    assert list(layout.keys.iterdir()) == []
    assert "has not created a new key" in KEY_MISSING_TEXT


@pytest.mark.qt_no_exception_capture
def test_unexpected_error_raises_the_notifier(qtbot: QtBot, tmp_path: Path) -> None:
    from eva.app import install_error_notifier

    handler = configure_logging(tmp_path / "logs", capture_unhandled=True)
    notifier = install_error_notifier()
    try:

        def failing() -> None:
            raise RuntimeError(f"details {MARKER}")

        with qtbot.waitSignal(notifier.raised, timeout=2000):
            QTimer.singleShot(0, failing)
    finally:
        notifier.uninstall()
        close_logging(handler)
    assert MARKER not in (tmp_path / "logs" / LOG_FILE).read_text(encoding="utf-8")


def test_second_instance_exits(tmp_path: Path) -> None:
    layout = ensure_layout(tmp_path / "Eva")
    held = acquire_instance_lock(layout.instance_lock)
    assert held is not None
    env = {**os.environ, "EVA_DATA_DIR": str(layout.root), "QT_QPA_PLATFORM": "offscreen",
           "PYTHONPATH": str(ROOT / "src")}  # fmt: skip
    started = time.monotonic()
    try:
        result = subprocess.run(
            [sys.executable, "-m", "eva"], env=env, capture_output=True, timeout=60, check=False
        )
    finally:
        held.unlock()
    assert result.returncode == 1
    assert time.monotonic() - started < 30
    assert not layout.database.exists()  # it never opened the data


def test_lock_left_by_a_crashed_eva_is_taken(tmp_path: Path) -> None:
    lock_path = tmp_path / "Eva" / "eva.lock"
    child = (
        "import os, sys\n"
        "from pathlib import Path\n"
        "from eva.desktop.ui.instance import acquire_instance_lock\n"
        "assert acquire_instance_lock(Path(sys.argv[1])) is not None\n"
        "os._exit(9)  # crash while holding the lock\n"
    )
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    result = subprocess.run(
        [sys.executable, "-c", child, str(lock_path)], env=env, capture_output=True, timeout=60,
        check=False,
    )  # fmt: skip
    assert result.returncode == 9, result.stderr
    # Whether or not the file outlives the crash, the next launch must start.
    lock = acquire_instance_lock(lock_path)
    assert lock is not None
    lock.unlock()


def test_fresh_app_table_keeps_full_height_figures(tmp_path: Path) -> None:
    """In a fresh process Windows fills its per-class fonts after the theme is applied, so
    item views lost the figure setting (only visible with EVA_GUI_REAL=1). Runs on the same
    Qt platform as the rest of the GUI tests."""
    child = (
        "import sys\n"
        "from pathlib import Path\n"
        "from PySide6.QtGui import QFont\n"
        "from PySide6.QtWidgets import QApplication\n"
        "from eva.app import compose\n"
        "from eva.core.clock import ManualClock\n"
        "from eva.infra.paths import ensure_layout\n"
        "from tests.helpers import T0, ZONE, FakeProtector\n"
        "app = QApplication([])\n"
        "c = compose(app, ensure_layout(Path(sys.argv[1])), protector=FakeProtector(), demo=True,\n"
        "            clock=ManualClock(T0), zone=ZONE, use_tray=False, use_hotkey=False)\n"
        "c.window.show()\n"
        "app.processEvents()\n"
        "table = c.window.activity_page.table\n"
        "tag = QFont.Tag('tnum')\n"
        "print(table.font().featureValue(tag), table.viewport().font().featureValue(tag))\n"
        "c.shutdown()\n"
    )
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(ROOT / "src"), str(ROOT)])}
    result = subprocess.run(
        [sys.executable, "-c", child, str(tmp_path / "Eva")], env=env, capture_output=True,
        text=True, timeout=60, check=False,
    )  # fmt: skip
    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == ["1", "1"]


def test_factory_reset_closes_eva_then_removes_its_files(tmp_path: Path) -> None:
    # The whole flow through run_app, in a temporary data folder: ask for the reset, Eva quits,
    # closes its database and log, then removes its files and says so.
    child = (
        "import json, sys\n"
        "from PySide6.QtCore import QTimer\n"
        "import eva.app as appmod\n"
        "import eva.infra.security.dpapi as dpapi\n"
        "from tests.helpers import FakeProtector\n"
        "dpapi.DpapiKeyProtector = FakeProtector\n"
        "notices = []\n"
        "appmod._notice = lambda text, **_k: notices.append(text)\n"
        "appmod.seed_demo = lambda _core: None\n"
        "appmod._wire_hotkey = lambda *_a: None  # never take the owner's shortcut\n"
        "real_compose = appmod.compose\n"
        "def compose(*a, **k):\n"
        "    c = real_compose(*a, **k)\n"
        "    c.window.offer_start_up_help = lambda: None\n"
        "    def go():\n"
        "        c.controller.send('remind me to stretch in 10 minutes')\n"
        "        c.controller.request_factory_reset()\n"
        "    QTimer.singleShot(300, go)\n"
        "    QTimer.singleShot(15000, lambda: appmod.QApplication.exit(7))\n"
        "    return c\n"
        "appmod.compose = compose\n"
        "code = appmod.run_app(['eva', '--demo'])\n"
        "print(json.dumps({'code': code, 'notices': notices}))\n"
    )
    root = tmp_path / "Eva"
    root.mkdir()
    (root / "notes.txt").write_bytes(b"not Eva's")
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "EVA_DATA_DIR": str(root),
           "PYTHONPATH": os.pathsep.join([str(ROOT / "src"), str(ROOT)])}  # fmt: skip
    result = subprocess.run(
        [sys.executable, "-c", child], env=env, capture_output=True, timeout=90, check=False,
    )  # fmt: skip
    assert result.returncode == 0, result.stderr[-2000:]
    outcome = json.loads(result.stdout.decode().strip().splitlines()[-1])
    assert outcome["code"] == 0
    assert len(outcome["notices"]) == 1 and "Eva was reset" in outcome["notices"][0]
    assert sorted(p.name for p in root.iterdir()) == ["notes.txt"]


def test_factory_reset_notice_names_what_stayed(tmp_path: Path) -> None:
    root = tmp_path / "Eva"
    done = factory_reset_notice(ResetReport(("eva.db",), (), ()), root)
    assert "Eva was reset" in done and "start eva again" in done.lower()
    partial = factory_reset_notice(ResetReport((), ("eva.db", "logs/eva.log"), ("keys",)), root)
    assert "Eva was reset" not in partial
    assert "eva.db" in partial and "logs/eva.log" in partial and "keys" in partial
    assert str(root) in partial


RUN_WITH_TRAY = """
import json, os, sys
from datetime import timedelta
from PySide6.QtCore import QTimer
import eva.app as appmod
import eva.infra.security.dpapi as dpapi
from eva.core.clock import SystemClock
from tests.helpers import FakeProtector
opened, how = sys.argv[1], sys.argv[2]
class Shifted(SystemClock):
    off = timedelta()
    def now(self):
        return super().now() + self.off
dpapi.DpapiKeyProtector = FakeProtector
appmod.SystemClock = Shifted
notices, seen = [], {}
appmod._notice = lambda text, **_k: notices.append(text)
appmod.seed_demo = lambda _core: None
appmod._wire_hotkey = lambda *_a: None
real_compose = appmod.compose
def compose(*a, **k):
    c = real_compose(*a, **k)
    c.window.offer_start_up_help = lambda: None
    c.window.set_hide_on_close(True)  # what a real tray icon turns on
    def go():
        c.controller.send("remind me to stretch in 10 minutes")
        approval = c.window.approval_windows()[0]
        if opened == "card":
            c.controller.approve(approval.request_id, approval._view.digest)
            approval.hide()
            Shifted.off = timedelta(minutes=10, seconds=5)
            c.controller.tick()
        elif opened == "quick ask":
            c.window.overlay.toggle()
        QTimer.singleShot(200, leave)
    def leave():
        seen["windows"] = sum(w.isVisible() for w in appmod.QApplication.topLevelWidgets())
        c.controller.request_factory_reset() if how == "reset" else c.quit()
    QTimer.singleShot(200, go)
    QTimer.singleShot(6000, lambda: appmod.QApplication.exit(7))  # still running: the bug
    return c
appmod.compose = compose
code = appmod.run_app(["eva", "--demo"])
left = sum(w.isVisible() for w in appmod.QApplication.topLevelWidgets())
print(json.dumps({"code": code, "notices": notices, "left": left, **seen}))
"""


def _run_child(child: str, root: Path, *args: str) -> dict[str, Any]:
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "EVA_DATA_DIR": str(root),
           "PYTHONPATH": os.pathsep.join([str(ROOT / "src"), str(ROOT)])}  # fmt: skip
    result = subprocess.run(
        [sys.executable, "-c", child, *args], env=env, capture_output=True, timeout=90,
        check=False,
    )  # fmt: skip
    assert result.returncode == 0, result.stderr[-2000:]
    outcome: dict[str, Any] = json.loads(result.stdout.decode().strip().splitlines()[-1])
    return outcome


@pytest.mark.parametrize("how", ["reset", "quit"])
@pytest.mark.parametrize("opened", ["card", "approval", "quick ask"])
def test_leaving_always_works_while_other_windows_are_open(
    tmp_path: Path, opened: str, how: str
) -> None:
    # With a tray the main window hides instead of closing, which can veto a polite quit. A
    # reset that never ran would then erase whatever was added before some later quit.
    root = tmp_path / "Eva"
    outcome = _run_child(RUN_WITH_TRAY, root, opened, how)
    assert outcome["windows"] >= 2
    assert outcome["code"] == 0
    assert outcome["left"] == 0
    assert (root / "eva.db").exists() is (how == "quit")
    assert len(outcome["notices"]) == (1 if how == "reset" else 0)


BAD_START = """
import json, sys
import eva.app as appmod
import eva.infra.security.dpapi as dpapi
from tests.helpers import FakeProtector
dpapi.DpapiKeyProtector = FakeProtector
notices = []
appmod._notice = lambda text, **_k: notices.append(text)
appmod.seed_demo = lambda _core: None
appmod._wire_hotkey = lambda *_a: None
if sys.argv[1] == "startup":
    def fail(self):
        raise ValueError("ZX-MARKER-7731")
    appmod.DesktopController.startup = fail
code = appmod.run_app(["eva", "--demo"])
print(json.dumps({"code": code, "notices": notices}))
"""


@pytest.mark.parametrize("problem", ["database", "startup"])
def test_a_failed_start_says_so_and_deletes_nothing(tmp_path: Path, problem: str) -> None:
    root = tmp_path / "Eva"
    env = make_env(ensure_layout(root).root)
    env.store.close()
    if problem == "database":
        (root / "eva.db").write_bytes(b"garbage" * 2000)
    before = (root / "eva.db").read_bytes()
    outcome = _run_child(BAD_START, root, problem)
    assert outcome["code"] == 4
    assert len(outcome["notices"]) == 1
    assert "Nothing was deleted" in outcome["notices"][0] and str(root) in outcome["notices"][0]
    log = (root / "logs" / LOG_FILE).read_text(encoding="utf-8")
    assert "app.start_failed" in log and MARKER not in log
    if problem == "database":
        assert (root / "eva.db").read_bytes() == before


@pytest.mark.parametrize("problem", ["log is a folder", "logs is a file", "data folder is a file"])
def test_a_start_that_fails_before_the_database_says_so(tmp_path: Path, problem: str) -> None:
    root = tmp_path / "Eva"
    if problem == "log is a folder":  # as when another program holds eva.log: it can't be opened
        (root / "logs" / LOG_FILE).mkdir(parents=True)
    elif problem == "logs is a file":
        root.mkdir()
        (root / "logs").write_bytes(b"x")
    else:
        root.write_bytes(b"x")
    outcome = _run_child(BAD_START, root, "none")
    assert outcome["code"] == 4
    assert len(outcome["notices"]) == 1 and str(root) in outcome["notices"][0]
    assert not (root / "eva.lock").exists() and not (root / "eva.db").exists()


@pytest.mark.parametrize("left", ["empty", "another PC name", "folder"])
def test_a_leftover_lock_is_not_called_a_running_eva(tmp_path: Path, left: str) -> None:
    root = tmp_path / "Eva"
    root.mkdir()
    lock = root / "eva.lock"
    if left == "folder":
        lock.mkdir()
    else:
        text = "" if left == "empty" else f"999999\neva\nOLD-PC-NAME\n{'0' * 32}\n{'0' * 32}\n"
        lock.write_text(text, encoding="utf-8")
    outcome = _run_child(BAD_START, root, "none")
    assert outcome["code"] == 1
    (notice,) = outcome["notices"]
    assert "eva.lock" in notice and str(root) in notice and "is already running." not in notice
    assert lock.exists() and not (root / "eva.db").exists()  # Eva never removes it itself


def test_a_folder_eva_may_not_write_to_is_not_called_a_leftover_lock(tmp_path: Path) -> None:
    root = tmp_path / "Eva"
    root.mkdir()
    everyone = "*S-1-1-0"
    icacls = str(Path(os.environ["SYSTEMROOT"]) / "System32" / "icacls.exe")
    subprocess.run([icacls, str(root), "/deny", f"{everyone}:(WD,AD)"], check=True,
                   capture_output=True)  # fmt: skip
    try:
        outcome = _run_child(BAD_START, root, "none")
    finally:
        subprocess.run([icacls, str(root), "/remove:d", everyone], check=True,
                       capture_output=True)  # fmt: skip
    assert outcome["code"] == 4
    (notice,) = outcome["notices"]
    assert "eva.lock" not in notice and str(root) in notice  # there is no such file to delete


def test_a_lock_that_goes_away_at_once_is_taken(tmp_path: Path) -> None:
    lock_path = tmp_path / "eva.lock"
    lock_path.write_bytes(b"")  # another Eva is just leaving
    leaving = threading.Timer(0.05, lock_path.unlink)
    leaving.start()
    lock = acquire_instance_lock(lock_path)
    leaving.join()
    assert lock is not None
    lock.unlock()


FOLLOW_WINDOWS = """
import ctypes, json, sys, time
from datetime import timedelta
from pathlib import Path
from PySide6.QtWidgets import QApplication
from eva.app import HOTKEY_ID, compose
from eva.core.clock import ManualClock
from eva.infra.paths import ensure_layout
from eva.infra.windows.hotkey import WM_HOTKEY, WM_SETTINGCHANGE, WM_TIMECHANGE, GlobalHotkey
from tests.helpers import T0, ZONE, FakeProtector
GlobalHotkey.register = lambda *_a: False  # never take the owner's shortcut
windows = {"still": False}
app, clock = QApplication([]), ManualClock(T0)
c = compose(app, ensure_layout(Path(sys.argv[1])), protector=FakeProtector(), demo=True,
            clock=clock, zone=ZONE, use_tray=False, reduce_motion=lambda: windows["still"])
c.window.show()
c.controller.startup()
c.controller.start_timer()
app.processEvents()
def tell(number, wparam=0, how="SendMessageW"):
    # Only to this window: the PC's own settings and keyboard are never touched.
    getattr(ctypes.windll.user32, how)(ctypes.c_void_p(int(c.window.winId())), number, wparam, 0)
    end = time.monotonic() + 0.3  # far less than the 30 seconds between idle ticks
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)
tell(WM_HOTKEY, HOTKEY_ID, "PostMessageW")  # as Windows delivers it when the keys are pressed
seen = {"quick ask": c.window.overlay.isVisible(), "before": c.window.home.hero_orb._reduce_motion}
windows["still"] = True
tell(WM_SETTINGCHANGE)
seen["after"] = c.window.home.hero_orb._reduce_motion
clock.set_wall(clock.now() + timedelta(days=9))
seen["hold before"] = c.window.retention_banner.isVisibleTo(c.window)
tell(WM_TIMECHANGE)
seen["hold after"] = c.window.retention_banner.isVisibleTo(c.window)
c.shutdown()
print(json.dumps(seen))
"""


@pytest.mark.skipif(sys.platform != "win32", reason="Windows messages")
def test_eva_acts_on_real_windows_messages(tmp_path: Path) -> None:
    # The shortcut, Animation effects and a clock change, through Qt's own message delivery: Qt
    # passes a pointer object that is false in a condition, and the shortcut never worked. Needs
    # a real window, so this one always runs on the real desktop platform.
    env = {k: v for k, v in os.environ.items() if k != "QT_QPA_PLATFORM"}
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "src"), str(ROOT)])
    result = subprocess.run(
        [sys.executable, "-c", FOLLOW_WINDOWS, str(tmp_path / "Eva")], env=env,
        capture_output=True, timeout=60, check=False,
    )  # fmt: skip
    assert result.returncode == 0, result.stderr[-2000:]
    seen = json.loads(result.stdout.decode().strip().splitlines()[-1])
    assert seen == {
        "quick ask": True,
        "before": False,
        "after": True,
        "hold before": False,
        "hold after": True,
    }
