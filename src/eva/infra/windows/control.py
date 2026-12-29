"""Volume, screen brightness, media keys and windows, through Windows' own interfaces.

Windows are found by the program they belong to. Their titles are never read: a title can hold the
name of a private document or page.
"""

from __future__ import annotations

import ctypes
import os
import time
from collections.abc import Callable
from ctypes import byref, c_float, c_int, c_uint, c_void_p, wintypes
from pathlib import PureWindowsPath

from eva.infra.audio.com import ComError, Guid, Scope, Unknown, com
from eva.infra.windows.installed import STORE

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_dwm = ctypes.WinDLL("dwmapi")
_EACH = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

_user32.EnumWindows.argtypes = (_EACH, wintypes.LPARAM)
_user32.EnumChildWindows.argtypes = (wintypes.HWND, _EACH, wintypes.LPARAM)
for _ask in (_user32.IsWindowVisible, _user32.IsIconic, _user32.IsWindow):
    _ask.argtypes = (wintypes.HWND,)
_user32.GetWindow.argtypes = (wintypes.HWND, wintypes.UINT)
_user32.GetWindow.restype = wintypes.HWND
_user32.GetWindowLongW.argtypes = (wintypes.HWND, c_int)
_user32.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, c_int)
_user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
_user32.ShowWindowAsync.argtypes = (wintypes.HWND, c_int)
_user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
_user32.GetForegroundWindow.restype = wintypes.HWND
_user32.SwitchToThisWindow.argtypes = (wintypes.HWND, wintypes.BOOL)
_user32.SwitchToThisWindow.restype = None
_user32.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
_user32.keybd_event.argtypes = (ctypes.c_ubyte, ctypes.c_ubyte, wintypes.DWORD, ctypes.c_size_t)
_user32.keybd_event.restype = None
_dwm.DwmGetWindowAttribute.argtypes = (wintypes.HWND, wintypes.DWORD, c_void_p, wintypes.DWORD)
_kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
_kernel32.OpenProcess.restype = wintypes.HANDLE
_kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
_kernel32.QueryFullProcessImageNameW.argtypes = (
    wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD),
)  # fmt: skip
_kernel32.GetApplicationUserModelId.argtypes = (
    wintypes.HANDLE, ctypes.POINTER(wintypes.UINT), wintypes.LPWSTR,
)  # fmt: skip
_kernel32.CreateFileW.argtypes = (
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, c_void_p, wintypes.DWORD, wintypes.DWORD,
    wintypes.HANDLE,
)  # fmt: skip
_kernel32.CreateFileW.restype = wintypes.HANDLE
_kernel32.DeviceIoControl.argtypes = (
    wintypes.HANDLE, wintypes.DWORD, c_void_p, wintypes.DWORD, c_void_p, wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD), c_void_p,
)  # fmt: skip

_OWNER, _EXSTYLE, _TOOL = 4, -20, 0x80
_MINIMISE, _RESTORE, _CLOSE = 6, 9, 0x0010
_CLOAKED = 14
_NOT_WINDOWS = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}
_FRAME = "applicationframehost.exe"  # holds the windows of older Store apps
_CALLED = {"calc.exe": "calculatorapp.exe"}  # what the small starter program really opens
_KEYS = {"next": 0xB0, "previous": 0xB1, "play_pause": 0xB3}

_DEVICES = "BCDE0395-E52F-467C-8E3D-C4579291692E"
_IDEVICES = "A95664D2-9614-4F35-A746-DE8DB63617E6"
_IVOLUME = "5CDF2C82-841E-4546-9722-0CF74078229A"
_READ_LIGHT, _SET_LIGHT = 0x230498, 0x23049C


class WindowsControls:
    # -- sound --------------------------------------------------------------------------------

    def _speaker[T](self, use: Callable[[Unknown], T]) -> T:
        with com() as scope:
            return use(_endpoint(scope))

    def volume(self) -> int | None:
        def read(speaker: Unknown) -> int:
            level = c_float()
            speaker.call(9, [c_void_p], byref(level))
            return round(level.value * 100)

        try:
            return self._speaker(read)
        except ComError:
            return None

    def set_volume(self, value: int) -> None:
        self._speaker(lambda s: s.call(7, [c_float, c_void_p], value / 100, None))

    def muted(self) -> bool | None:
        def read(speaker: Unknown) -> bool:
            on = wintypes.BOOL()
            speaker.call(15, [c_void_p], byref(on))
            return bool(on.value)

        try:
            return self._speaker(read)
        except ComError:
            return None

    def set_muted(self, on: bool) -> None:
        self._speaker(lambda s: s.call(14, [wintypes.BOOL, c_void_p], on, None))

    # -- the built-in screen ----------------------------------------------------------------------

    def _light(self, code: int, data: ctypes.Array[ctypes.c_ubyte], *, send: bool) -> bool:
        handle = _kernel32.CreateFileW(r"\\.\LCD", 0x80000000, 3, None, 3, 0, None)
        if handle in (None, wintypes.HANDLE(-1).value):
            return False
        done = wintypes.DWORD()
        try:
            given = (data, len(data), None, 0) if send else (None, 0, data, len(data))
            return bool(_kernel32.DeviceIoControl(handle, code, *given, byref(done), None))
        finally:
            _kernel32.CloseHandle(handle)

    def brightness(self) -> int | None:
        data = (ctypes.c_ubyte * 3)()  # which of the two holds, plugged in, on battery
        if not self._light(_READ_LIGHT, data, send=False):
            return None
        return int(data[2] if data[0] == 1 else data[1])

    def set_brightness(self, value: int) -> None:
        self._light(_SET_LIGHT, (ctypes.c_ubyte * 3)(3, value, value), send=True)

    # -- media keys -------------------------------------------------------------------------------

    def press(self, key: str) -> None:
        code = _KEYS[key]
        _user32.keybd_event(code, 0, 1, 0)
        _user32.keybd_event(code, 0, 1 | 2, 0)

    # -- windows ----------------------------------------------------------------------------------

    def windows(self, program: str) -> int:
        return len(self._of(program))

    def _of(self, program: str) -> list[int]:
        """The program's windows, the one in front first."""
        return [w for w in _app_windows() if _belongs(w, program)]

    def window(self, program: str, what: str) -> bool:
        found = self._of(program)
        if not found:
            return False
        if what == "close":
            return all([_user32.PostMessageW(w, _CLOSE, 0, 0) for w in found])
        if what == "minimise":
            for w in found:
                _user32.ShowWindowAsync(w, _MINIMISE)
            return _soon(lambda: all(_user32.IsIconic(w) for w in found))
        small = [w for w in found if _user32.IsIconic(w)]
        one = small[0] if what == "restore" and small else found[0]
        if _user32.IsIconic(one):
            _user32.ShowWindowAsync(one, _RESTORE)
            if not _soon(lambda: not _user32.IsIconic(one)):
                return False
        if _user32.GetForegroundWindow() != one:
            _user32.SetForegroundWindow(one)
            if not _soon(lambda: _user32.GetForegroundWindow() == one, 0.15):
                _user32.SwitchToThisWindow(one, True)
        return what == "restore" or _soon(lambda: _user32.GetForegroundWindow() == one)

    def minimise_all(self) -> bool:
        found = [w for w in _app_windows() if not _user32.IsIconic(w)]
        for w in found:
            _user32.ShowWindowAsync(w, _MINIMISE)
        # A program that runs as administrator doesn't listen to Eva: then it isn't all of them.
        return _soon(lambda: all(_user32.IsIconic(w) or not _user32.IsWindow(w) for w in found))


def _endpoint(scope: Scope) -> Unknown:
    devices = scope.create(_DEVICES, _IDEVICES)
    device = scope.got(devices, 4, [c_int, c_int], 0, 1)
    return scope.got(device, 3, [c_void_p, c_uint, c_void_p], byref(Guid.of(_IVOLUME)), 1, None)


def _soon(held: Callable[[], bool], within: float = 0.6) -> bool:
    end = time.monotonic() + within
    while not held():
        if time.monotonic() > end:
            return False
        time.sleep(0.01)
    return True


def _app_windows() -> list[int]:
    """What the taskbar would show, without Eva's own windows and the desktop itself."""
    found: list[int] = []

    def look(window: int, _extra: int) -> bool:
        hidden = wintypes.DWORD()
        _dwm.DwmGetWindowAttribute(window, _CLOAKED, byref(hidden), 4)
        name = ctypes.create_unicode_buffer(64)
        _user32.GetClassNameW(window, name, 64)
        if (
            _user32.IsWindowVisible(window)
            and not _user32.GetWindow(window, _OWNER)
            and not _user32.GetWindowLongW(window, _EXSTYLE) & _TOOL
            and not hidden.value
            and name.value not in _NOT_WINDOWS
            and _process(window) != os.getpid()
        ):
            found.append(window)
        return True

    _user32.EnumWindows(_EACH(look), 0)
    return found


def _process(window: int) -> int:
    pid = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(window, byref(pid))
    return pid.value


def _belongs(window: int, program: str) -> bool:
    pid = _process(window)
    path, app = _identity(pid)
    if PureWindowsPath(path).name.casefold() == _FRAME:
        inside: list[int] = []

        def look(child: int, _extra: int) -> bool:
            if (other := _process(child)) != pid:
                inside.append(other)
            return True

        _user32.EnumChildWindows(window, _EACH(look), 0)
        if not inside:
            return False
        path, app = _identity(inside[0])
    if program.startswith(STORE):
        return app.casefold() == program.removeprefix(STORE).casefold()
    if path.casefold() == program.casefold():
        return True
    # Windows' own small starters open a Store app of the same or a known name.
    asked, real = PureWindowsPath(program), PureWindowsPath(path)
    own = PureWindowsPath(os.environ.get("SYSTEMROOT", r"C:\Windows"))
    if not asked.is_relative_to(own):
        return False
    name, stands = asked.name.casefold(), real.name.casefold()
    store = PureWindowsPath(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "WindowsApps"
    # Only Windows itself and the Store can put a file there, so the name says what it is.
    return (real.is_relative_to(own) and stands == name) or (
        real.is_relative_to(store) and stands in (name, _CALLED.get(name))
    )


def _identity(pid: int) -> tuple[str, str]:
    """The program's file, and its id if it is a Store app."""
    handle = _kernel32.OpenProcess(0x1000, False, pid)
    if not handle:
        return "", ""
    try:
        size, path = wintypes.DWORD(1024), ctypes.create_unicode_buffer(1024)
        if not _kernel32.QueryFullProcessImageNameW(handle, 0, path, byref(size)):
            return "", ""
        length, app = wintypes.UINT(200), ctypes.create_unicode_buffer(200)
        store = _kernel32.GetApplicationUserModelId(handle, byref(length), app) == 0
        return path.value, app.value if store else ""
    finally:
        _kernel32.CloseHandle(handle)
