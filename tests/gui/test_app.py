"""Composition root: the real wiring with a fake key protector, and the single-instance exit."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from eva.app import compose
from eva.core.clock import ManualClock
from eva.desktop.ui.instance import acquire_instance_lock
from eva.infra.paths import ensure_layout
from tests.helpers import T0, ZONE, FakeProtector

ROOT = Path(__file__).resolve().parents[2]


def test_compose_builds_a_working_app(qtbot: QtBot, tmp_path: Path) -> None:
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    layout = ensure_layout(tmp_path / "Eva")
    composition = compose(
        app, layout, protector=FakeProtector(), clock=ManualClock(T0), zone=ZONE,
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
        "c = compose(app, ensure_layout(Path(sys.argv[1])), protector=FakeProtector(),\n"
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
