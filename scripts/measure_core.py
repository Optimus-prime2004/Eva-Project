"""Measure how smoothly Eva's core moves in the real window, and what that costs.

    .venv\\Scripts\\python.exe scripts\\measure_core.py [seconds for each state, 6 by default]

Opens Eva's window on made-up data in a temporary folder, puts the core into one state after the
other and counts the pictures drawn and the processor time used. No model, microphone or sound.
"""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from PySide6.QtCore import QEvent, QEventLoop, QObject, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from tests.helpers import make_env  # noqa: E402

from eva.core.application import EvaCore  # noqa: E402
from eva.core.clock import SystemClock  # noqa: E402
from eva.desktop.ui.controller import DesktopController  # noqa: E402
from eva.desktop.ui.core3d.renderer import Renderer  # noqa: E402
from eva.desktop.ui.fonts import load_fonts  # noqa: E402
from eva.desktop.ui.main_window import MainWindow  # noqa: E402
from eva.desktop.ui.orb import OrbState  # noqa: E402
from eva.desktop.ui.theme import install_theme  # noqa: E402


class _Paints(QObject):
    count = 0

    def eventFilter(self, _watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt override
        self.count += event.type() == QEvent.Type.Paint
        return False


def wait(seconds: float) -> None:
    loop = QEventLoop()
    QTimer.singleShot(round(seconds * 1000), loop.quit)
    loop.exec()


def main(argv: list[str]) -> int:
    seconds = float(argv[1]) if len(argv) > 1 else 6.0
    app = QApplication(argv[:1])
    install_theme(app, load_fonts(), mode="dark")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        env = make_env(Path(folder))
        core = EvaCore.create(env.store, SystemClock(), env.keyring.audit_mac, "Asia/Kolkata")
        controller = DesktopController(core, reduce_motion=False)
        window = MainWindow(controller)
        controller.startup()
        window.resize(1280, 800)
        window.show()
        orb, paints = window.home.hero_orb, _Paints()
        orb.installEventFilter(paints)
        wait(2)
        if not orb.is_solid():
            raise SystemExit("no OpenGL 3.3: the core is drawn flat here")
        print(f"core {orb.width()} px at {orb.devicePixelRatioF():.2f}, quality 'auto'")
        print(f"{'state':<12}{'pictures/s':>12}{'% of one core':>15}")

        def measure(name: str, length: float) -> None:
            paints.count, used, began = 0, time.process_time(), time.perf_counter()
            wait(length)
            passed = time.perf_counter() - began
            share = 100 * (time.process_time() - used) / passed
            print(f"{name:<12}{paints.count / passed:>12.1f}{share:>15.1f}")

        orb.wake(2.0)
        measure("start-up", 1.9)
        for state in (OrbState.PROCESSING, OrbState.LISTENING, OrbState.SPEAKING):
            orb.set_state(state)
            wait(1.5)  # the change itself runs at 60
            orb.set_sound([0.3, 0.6, 0.9, 0.5])
            measure(state.label.split()[0].lower(), seconds)
        orb.set_state(OrbState.READY)
        wait(8)
        measure("ready", seconds)
        window.showMinimized()
        orb.set_state(OrbState.PROCESSING)
        wait(1)
        measure("minimised", seconds)
        controller.shutdown()
        window.close_all_popups()
        window.close()
        env.store.close()
    Renderer.close_shared()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
