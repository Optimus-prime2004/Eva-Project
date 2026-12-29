"""Start with Windows, on a registry key of the test's own. The real Run key is never touched."""

from __future__ import annotations

import subprocess
import sys
import uuid
import winreg
from collections.abc import Iterator
from pathlib import Path

import pytest

from eva.infra.windows.autostart import LONGEST, Autostart, start_command


@pytest.fixture
def key() -> Iterator[str]:
    name = rf"Software\EvaTest-{uuid.uuid4().hex}"
    winreg.CreateKey(winreg.HKEY_CURRENT_USER, name).Close()
    yield name
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, name)


def test_it_is_off_until_asked_for_and_leaves_nothing_behind(key: str) -> None:
    eva = Autostart("Eva", "eva.exe --minimized", key)
    assert not eva.is_on()
    assert eva.set(True)
    assert eva.is_on()
    assert eva.set(False)
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as opened:
        assert winreg.QueryInfoKey(opened)[1] == 0


def test_another_folders_entry_isnt_ours_and_isnt_removed(key: str) -> None:
    assert Autostart("Eva", "eva.exe --data-dir A", key).set(True)
    mine = Autostart("Eva", "eva.exe --data-dir B", key)
    assert not mine.is_on()
    assert mine.set(False)
    assert Autostart("Eva", "eva.exe --data-dir A", key).is_on()


def test_a_command_windows_would_ignore_is_refused(key: str) -> None:
    eva = Autostart("Eva", "x" * (LONGEST + 1), key)
    assert not eva.set(True)
    assert not eva.is_on()


def test_the_command_starts_this_eva_in_the_tray(tmp_path: Path) -> None:
    folder = tmp_path / "with space"
    command = start_command(folder, demo=True)
    assert "pythonw.exe" in command
    assert '--minimized --demo --data-dir "' in command
    script = Path(__file__).parents[2] / "scripts" / "start.pyw"
    assert str(script) in command
    # The script finds Eva and passes the rest on, without starting it.
    code = (
        "import runpy, sys, types, os\n"
        "eva = types.ModuleType('eva'); app = types.ModuleType('eva.app')\n"
        "app.run_app = lambda argv: print(argv[1:], os.environ['EVA_DATA_DIR']) or 0\n"
        "sys.modules['eva'] = eva; sys.modules['eva.app'] = app\n"
        "sys.argv = sys.argv[1:]\n"
        "runpy.run_path(sys.argv[0], run_name='__main__')\n"
    )
    run = subprocess.run(
        [sys.executable, "-c", code, str(script), "--minimized", "--data-dir", str(folder)],
        capture_output=True, text=True, timeout=30, check=False,
    )  # fmt: skip
    assert run.stdout.strip() == f"['--minimized'] {folder}", run.stderr
