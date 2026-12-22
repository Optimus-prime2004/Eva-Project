"""GUI fixtures: a real EvaCore on a temporary encrypted store, driven by a manual clock."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from eva.core.application import EvaCore
from eva.core.clock import ManualClock
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.fonts import FontFamilies, load_fonts
from eva.desktop.ui.main_window import MainWindow
from eva.desktop.ui.theme import install_theme
from tests.helpers import T0, ZONE, Env, make_env


@dataclass
class Ui:
    env: Env
    clock: ManualClock
    core: EvaCore
    controller: DesktopController
    window: MainWindow
    fonts: FontFamilies

    def say(self, qtbot: QtBot, text: str) -> None:
        field = self.window.home.input
        field.setText(text)
        qtbot.keyClick(field, "\r")


@pytest.fixture
def ui(qtbot: QtBot, tmp_path: Path) -> Iterator[Ui]:
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    fonts = load_fonts()
    install_theme(app, fonts, mode="dark")
    env, clock = make_env(tmp_path), ManualClock(T0)
    core = EvaCore.create(env.store, clock, env.keyring.audit_mac, ZONE)
    controller = DesktopController(core, reduce_motion=True)
    window = MainWindow(controller, fonts)
    qtbot.addWidget(window)
    window.resize(1280, 820)
    window.show()
    controller.startup()
    yield Ui(env, clock, core, controller, window, fonts)
    controller.shutdown()
    window.close_all_popups()
    # Delete the window now. Left to pytest-qt it outlived the test (about 470 widgets each),
    # and every later stylesheet change re-polished all of them.
    window.close()
    window.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
