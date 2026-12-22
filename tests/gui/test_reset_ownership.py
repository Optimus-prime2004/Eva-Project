"""Factory reset and the single-instance lock: one process owns the data folder from before the
log opens until the last file is gone. Each test runs Eva in real, separate processes on a
temporary folder with a fake key protector, no tray and no global shortcut."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from eva.desktop.ui.instance import acquire_instance_lock
from tests.helpers import MARKER

ROOT = Path(__file__).resolve().parents[2]

# argv: what to do once Eva is up ("quit", "reset"), then an optional way for it to go wrong.
EVA = """
import json, os, pathlib, subprocess, sys
from PySide6.QtCore import QTimer
import eva.app as appmod
import eva.infra.security.dpapi as dpapi
from tests.helpers import FakeProtector
action, trouble = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ""
dpapi.DpapiKeyProtector = FakeProtector
out = {"notices": [], "started": False, "others": []}
root = pathlib.Path(os.environ["EVA_DATA_DIR"])
def lock_is_free():
    from eva.desktop.ui.instance import acquire_instance_lock
    lock = acquire_instance_lock(root / "eva.lock")
    if lock is not None:
        lock.unlock()
    return lock is not None
def notice(text, **_k):
    out["notices"].append(text)
    out["free_at_notice"] = lock_is_free()
appmod._notice = notice
appmod.seed_demo = lambda _core: None
appmod._wire_hotkey = lambda *_a: None  # never take the owner's shortcut
appmod.QSystemTrayIcon.isSystemTrayAvailable = staticmethod(lambda: False)
real_compose, real_reset = appmod.compose, appmod.factory_reset
def compose(*a, **k):
    c = real_compose(*a, **k)
    c.window.offer_start_up_help = lambda: None
    out["started"] = True
    out["reminders"] = [r.title for r in c.core.reminders()]
    def add():
        turn = c.controller.send("remind me to call ZX-MARKER-7731 in 10 minutes")
        view = c.controller.request_view(turn.request.id)
        c.controller.approve(view.id, view.digest)
    def go():
        if action == "reset":
            add()
        if trouble == "exit lost":
            real, appmod.QCoreApplication = appmod.QCoreApplication, type(
                "Stub", (), {"exit": staticmethod(lambda _code=0: None)})
            c.controller.request_factory_reset()
            appmod.QCoreApplication = real
            c.quit()
        elif trouble == "shutdown fails":
            def fail():
                raise RuntimeError("hook")
            c.shutdown_hooks.append(fail)
            c.controller.request_factory_reset()
        elif action == "reset":
            c.controller.request_factory_reset()
        else:
            c.quit()
    QTimer.singleShot(100, go)
    QTimer.singleShot(20000, lambda: appmod.QApplication.exit(7))
    return c
appmod.compose = compose
def another_eva():
    done = subprocess.run([sys.executable, "-c", os.environ["EVA_CHILD"], "quit"],
                          capture_output=True, timeout=60)
    out["others"].append(json.loads(done.stdout.decode().strip().splitlines()[-1]))
    out["others"][-1]["left"] = sorted(p.name for p in root.iterdir())
def reset(layout, *a, **k):
    if trouble == "second start":
        another_eva()
        report = real_reset(layout, *a, **k)
        another_eva()
        return report
    if trouble.startswith("killed at "):
        name, real_unlink = trouble[len("killed at "):], pathlib.Path.unlink
        def unlink(self, missing_ok=False):
            if self.name == name:
                os._exit(9)
            real_unlink(self, missing_ok=missing_ok)
        pathlib.Path.unlink = unlink
    if trouble == "reset raises":
        raise RuntimeError("ZX-MARKER-7731")
    return real_reset(layout, *a, **k)
appmod.factory_reset = reset
out["code"] = appmod.run_app(["eva", "--demo"])
print(json.dumps(out))
"""


def run_eva(root: Path, *args: str, code: int = 0) -> dict[str, Any]:
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "EVA_DATA_DIR": str(root),
           "EVA_CHILD": EVA,
           "PYTHONPATH": os.pathsep.join([str(ROOT / "src"), str(ROOT)])}  # fmt: skip
    result = subprocess.run(
        [sys.executable, "-c", EVA, *args], env=env, capture_output=True, timeout=120, check=False
    )
    assert result.returncode == code, result.stderr[-2000:]
    if code:
        return {}
    outcome: dict[str, Any] = json.loads(result.stdout.decode().strip().splitlines()[-1])
    return outcome


def test_no_other_eva_can_start_while_a_reset_runs(tmp_path: Path) -> None:
    root = tmp_path / "Eva"
    outcome = run_eva(root, "reset", "second start")
    assert [other["code"] for other in outcome["others"]] == [1, 1]  # before and after removal
    assert not any(other["started"] for other in outcome["others"])
    # The refused Eva left nothing behind in the folder that had just been emptied.
    assert outcome["others"][1]["left"] == ["eva.lock"]
    assert outcome["code"] == 0 and "Eva was reset" in outcome["notices"][0]
    assert list(root.iterdir()) == []


def test_a_second_eva_touches_nothing_in_the_data_folder(tmp_path: Path) -> None:
    # Opening the log first would keep eva.log from being removed by a reset under way.
    root = tmp_path / "Eva"
    held = acquire_instance_lock(root / "eva.lock")
    assert held is not None
    try:
        outcome = run_eva(root, "quit")
        assert outcome["code"] == 1 and not outcome["started"]
        assert "already running" in outcome["notices"][0]
        assert [p.name for p in root.iterdir()] == ["eva.lock"]  # and the lock is untouched
    finally:
        held.unlock()


def test_eva_starts_as_new_after_a_successful_reset(tmp_path: Path) -> None:
    root = tmp_path / "Eva"
    run_eva(root, "quit")
    old_key = (root / "keys" / "dek.v1.bin").read_bytes()
    outcome = run_eva(root, "reset")
    assert "Eva was reset" in outcome["notices"][0]
    assert outcome["free_at_notice"]  # "Start Eva again" has to work while the notice shows
    again = run_eva(root, "quit")
    assert again["started"] and again["reminders"] == [] and again["notices"] == []
    assert (root / "keys" / "dek.v1.bin").read_bytes() != old_key


def test_a_locked_file_is_reported_and_the_reset_never_resumes_by_itself(tmp_path: Path) -> None:
    root = tmp_path / "Eva"
    run_eva(root, "quit")
    with (root / "eva.db").open("rb"):  # another program: Windows refuses to delete it
        outcome = run_eva(root, "reset")
    text = outcome["notices"][0]
    assert "did not finish" in text and "eva.db" in text and "keys" in text
    assert outcome["free_at_notice"] and not (root / "eva.lock").exists()
    for _ in range(2):  # later starts and quits: no reset without a new confirmation
        later = run_eva(root, "quit")
        assert later["reminders"] == [f"Call {MARKER}"] and later["notices"] == []
    assert (root / "eva.db").exists()


@pytest.mark.parametrize(
    ("stage", "data_left"), [("eva.db", True), ("dek.v1.bin", False), ("eva.log", False)]
)
def test_eva_starts_after_a_reset_that_was_killed(
    tmp_path: Path, stage: str, data_left: bool
) -> None:
    root = tmp_path / "Eva"
    run_eva(root, "reset", f"killed at {stage}", code=9)
    assert (root / "eva.db").exists() is data_left
    for _ in range(2):
        later = run_eva(root, "quit")
        assert later["code"] == 0 and later["started"] and later["notices"] == []
        assert later["reminders"] == ([f"Call {MARKER}"] if data_left else [])


def test_a_reset_whose_exit_was_lost_is_not_kept_for_a_later_quit(tmp_path: Path) -> None:
    root = tmp_path / "Eva"
    outcome = run_eva(root, "reset", "exit lost")
    assert outcome["notices"] == [] and (root / "eva.db").exists()


def test_a_reset_that_breaks_says_so_and_releases_the_folder(tmp_path: Path) -> None:
    root = tmp_path / "Eva"
    outcome = run_eva(root, "reset", "reset raises")
    assert outcome["code"] == 0
    assert "did not finish" in outcome["notices"][0] and MARKER not in outcome["notices"][0]
    assert outcome["free_at_notice"]


def test_a_shutdown_problem_does_not_keep_the_database_open(tmp_path: Path) -> None:
    root = tmp_path / "Eva"
    outcome = run_eva(root, "reset", "shutdown fails")
    assert outcome["code"] == 0 and "Eva was reset" in outcome["notices"][0]
    assert list(root.iterdir()) == []
