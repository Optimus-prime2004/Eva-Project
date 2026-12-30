"""Windows' own side, looked at but not changed: levels are only read or set to what they are, and
the only windows touched are the test's own."""

from __future__ import annotations

import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from eva.core.policy.message import chat_address
from eva.core.policy.pc import PAGES
from eva.core.services.apps import AppError
from eva.infra.windows import control
from eva.infra.windows.apps import WindowsApps
from eva.infra.windows.control import WindowsControls

WINDOW = """
import ctypes, sys, time
from ctypes import wintypes
u = ctypes.WinDLL("user32")
u.CreateWindowExW.restype = wintypes.HWND
u.CreateWindowExW.argtypes = (wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    *[ctypes.c_int] * 4, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p)
w = u.CreateWindowExW(0x08000000, "Static", "made up", 0x10CF0000, 40, 40, 240, 120,
    None, None, None, None)
print("ready", flush=True)
m = wintypes.MSG()
end = time.time() + 20
while time.time() < end and u.IsWindow(w):
    while u.PeekMessageW(ctypes.byref(m), None, 0, 0, 1):
        u.DispatchMessageW(ctypes.byref(m))
    time.sleep(0.01)
print("gone", flush=True)
"""


@pytest.fixture
def program(tmp_path: Path) -> Iterator[tuple[str, subprocess.Popen[str]]]:
    """A window of a program of the test's own."""
    base = Path(sys.base_prefix) / "python.exe"
    run = subprocess.Popen([str(base), "-c", WINDOW], stdout=subprocess.PIPE, text=True)
    assert run.stdout is not None and run.stdout.readline().strip() == "ready"
    yield str(base), run
    run.kill()
    run.wait()
    run.stdout.close()


def test_windows_are_found_by_their_program_and_minimised_and_closed(
    program: tuple[str, subprocess.Popen[str]],
) -> None:
    path, _run = program
    controls = WindowsControls()
    if controls.windows(path) != 1:
        pytest.skip("another Python window is open, and it isn't this test's to touch")
    assert controls.windows(r"C:\Nowhere\none.exe") == 0
    assert controls.window(path, "minimise")
    assert controls.window(path, "restore")
    assert controls.window(path, "close")
    end = time.monotonic() + 5
    while controls.windows(path) and time.monotonic() < end:
        time.sleep(0.02)
    assert controls.windows(path) == 0
    assert not controls.window(path, "close")


class Windows:
    """A made-up user32: three windows, of which only some listen."""

    def __init__(self, listen: set[int], gone: set[int] | None = None) -> None:
        self.listen, self.small, self.gone = listen, set[int](), gone or set()

    def IsIconic(self, window: int) -> bool:
        return window in self.small

    def IsWindow(self, window: int) -> bool:
        return window not in self.gone

    def ShowWindowAsync(self, window: int, _how: int) -> None:
        self.small |= {window} & self.listen


@pytest.mark.parametrize(
    ("made", "well"),
    [(Windows({1, 2, 3}), True), (Windows({1, 2}), False), (Windows({1, 2}, gone={3}), True)],
)
def test_all_windows_means_every_one(
    monkeypatch: pytest.MonkeyPatch, made: Windows, well: bool
) -> None:
    monkeypatch.setattr(control, "_user32", made)
    monkeypatch.setattr(control, "_app_windows", lambda: [1, 2, 3])
    assert WindowsControls().minimise_all() is well


@pytest.mark.parametrize(
    ("real", "belongs"),
    [
        (r"C:\Windows\System32\notepad.exe", True),
        (r"C:\Windows\notepad.exe", True),
        (r"C:\Program Files\WindowsApps\Microsoft.WindowsNotepad_1\Notepad\Notepad.exe", True),
        (r"D:\Tools\Other\notepad.exe", False),
        (r"C:\Program Files\WindowsAppsX\notepad.exe", False),
    ],
)
def test_another_program_with_the_name_of_windows_own_is_left_alone(
    monkeypatch: pytest.MonkeyPatch, real: str, belongs: bool
) -> None:
    monkeypatch.setenv("SYSTEMROOT", r"C:\Windows")
    monkeypatch.setenv("PROGRAMFILES", r"C:\Program Files")
    monkeypatch.setattr(control, "_process", lambda _window: 5)
    monkeypatch.setattr(control, "_identity", lambda _pid: (real, ""))
    assert control._belongs(1, r"C:\Windows\System32\notepad.exe") is belongs


def test_levels_can_be_read_and_set_to_what_they_are() -> None:
    controls = WindowsControls()
    volume, muted = controls.volume(), controls.muted()
    if volume is None or muted is None:
        pytest.skip("no speaker")
    assert 0 <= volume <= 100
    controls.set_muted(muted)
    assert controls.muted() is muted
    light = controls.brightness()
    assert light is None or 0 <= light <= 100


def test_what_is_passed_to_a_program_has_a_fixed_form(tmp_path: Path) -> None:
    runs: list[list[str]] = []
    browser = tmp_path.parent / "made-up-browser.exe"
    apps = WindowsApps(browser=lambda: None, run=lambda c, **_k: runs.append(c), sources=[])
    apps.open_settings("bluetooth")
    assert runs[0][1] == "ms-settings:bluetooth" and runs[0][0].endswith("explorer.exe")
    for page in ("bluetooth&x", "../x", "about:blank"):
        assert page not in PAGES
        with pytest.raises(AppError):
            apps.open_settings(page)
    browser.write_bytes(b"MZ")
    with pytest.raises(AppError):  # not a browser, and in a temporary folder
        apps.open_page(str(browser), "https://example.org/")
    edge = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
    if edge.is_file():
        apps.open_page(str(edge), "https://example.org/")
        assert runs[-1][1:] == ["https://example.org/"]
        long = chat_address("+919876500001", "நாளைக்கு பத்து மணிக்கு " * 20)
        assert long is not None and len(long) > 3000
        apps.open_page(str(edge), long)
        assert runs[-1][1:] == [long]
        for url in ("--headless", "file:///C:/", "http://example.org/", "https://example.org/ -x"):
            with pytest.raises(AppError):
                apps.open_page(str(edge), url)
    assert len(runs) <= 3
