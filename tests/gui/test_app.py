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
