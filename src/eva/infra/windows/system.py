"""Windows settings Eva follows: animation effects, high contrast, and the time zone."""

from __future__ import annotations

import contextlib
import ctypes
import re
import shutil
import time
import winreg
from ctypes import wintypes
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from PySide6.QtCore import QTimeZone

SPI_GETHIGHCONTRAST = 0x0042
SPI_GETCLIENTAREAANIMATION = 0x1042
HCF_HIGHCONTRASTON = 0x0001
WDA_EXCLUDEFROMCAPTURE = 0x11
DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14

# Older IANA names that Windows-to-IANA mappings still return.
_ALIASES = {
    "Asia/Calcutta": "Asia/Kolkata",
    "Asia/Katmandu": "Asia/Kathmandu",
    "Asia/Saigon": "Asia/Ho_Chi_Minh",
    "Asia/Rangoon": "Asia/Yangon",
    "Europe/Kiev": "Europe/Kyiv",
    "America/Buenos_Aires": "America/Argentina/Buenos_Aires",
    "Pacific/Truk": "Pacific/Chuuk",
}
_ZONE_RE = re.compile(r"[A-Za-z_]+(?:/[A-Za-z0-9_+\-]+){0,2}")


class _HighContrast(ctypes.Structure):
    _fields_ = (
        ("cbSize", wintypes.UINT),
        ("dwFlags", wintypes.DWORD),
        ("lpszDefaultScheme", wintypes.LPWSTR),
    )


def _spi() -> ctypes._NamedFuncPointer:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    func = user32.SystemParametersInfoW
    func.argtypes = (wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT)
    func.restype = wintypes.BOOL
    return func


def animations_enabled() -> bool:
    """Windows "Animation effects". If it can't be read, assume motion is allowed."""
    value = wintypes.BOOL(True)
    if not _spi()(SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(value), 0):
        return True
    return bool(value.value)


def high_contrast_enabled() -> bool:
    info = _HighContrast()
    info.cbSize = ctypes.sizeof(_HighContrast)
    if not _spi()(SPI_GETHIGHCONTRAST, info.cbSize, ctypes.byref(info), 0):
        return False
    return bool(info.dwFlags & HCF_HIGHCONTRASTON)


class _Memory(ctypes.Structure):
    _fields_ = (
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        *((name, ctypes.c_uint64) for name in (
            "ullTotalPhys", "ullAvailPhys", "ullTotalPageFile", "ullAvailPageFile",
            "ullTotalVirtual", "ullAvailVirtual", "ullAvailExtendedVirtual",
        )),
    )  # fmt: skip


class _Power(ctypes.Structure):
    _fields_ = (
        ("ACLineStatus", ctypes.c_ubyte),
        ("BatteryFlag", ctypes.c_ubyte),
        ("BatteryLifePercent", ctypes.c_ubyte),
        ("SystemStatusFlag", ctypes.c_ubyte),
        ("BatteryLifeTime", wintypes.DWORD),
        ("BatteryFullLifeTime", wintypes.DWORD),
    )


_CARDS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"


def _busy(kernel32: ctypes.WinDLL) -> int | None:
    """How busy all processors were together during a tenth of a second, in percent."""

    def times() -> tuple[int, int] | None:
        idle, kernel, user = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
        if not kernel32.GetSystemTimes(*(ctypes.byref(t) for t in (idle, kernel, user))):
            return None
        rest, system, own = (
            (t.dwHighDateTime << 32) + t.dwLowDateTime for t in (idle, kernel, user)
        )
        return rest, system + own  # Windows counts the idle time as part of the system's

    before = times()
    time.sleep(0.1)
    after = times()
    if before is None or after is None or after[1] <= before[1]:
        return None
    return round(100 * (1 - (after[0] - before[0]) / (after[1] - before[1])))


def _graphics() -> list[str]:
    """The graphics cards by name, with their own memory where they have it."""
    found: list[str] = []
    with contextlib.suppress(OSError), winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _CARDS) as cards:
        for number in range(winreg.QueryInfoKey(cards)[0]):
            with (
                contextlib.suppress(OSError),
                winreg.OpenKey(cards, winreg.EnumKey(cards, number)) as card,
            ):
                name = str(winreg.QueryValueEx(card, "DriverDesc")[0])
                size = 0
                with contextlib.suppress(OSError):
                    size = int(winreg.QueryValueEx(card, "HardwareInformation.qwMemorySize")[0])
                found.append(f"{name} ({size / 2**30:.0f} GB)" if size else name)
    return found


def describe_pc(folder: Path) -> str:
    """Processor, memory, graphics, battery and disk, in words. Nothing that identifies this PC."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    lines = []
    if (busy := _busy(kernel32)) is not None:
        lines.append(f"Processor: {max(0, min(100, busy))}% busy.")
    memory = _Memory()
    memory.dwLength = ctypes.sizeof(_Memory)
    if kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
        free, total = memory.ullAvailPhys / 2**30, memory.ullTotalPhys / 2**30
        lines.append(f"Memory: {free:.1f} GB free of {total:.1f} GB.")
    if cards := _graphics():
        lines.append(f"Graphics: {', '.join(cards)}.")
    power = _Power()
    unknown = 255
    if kernel32.GetSystemPowerStatus(ctypes.byref(power)) and power.BatteryLifePercent != unknown:
        plugged = "plugged in" if power.ACLineStatus == 1 else "on battery"
        lines.append(f"Battery: {power.BatteryLifePercent}%, {plugged}.")
    with contextlib.suppress(OSError):
        disk = shutil.disk_usage(folder)
        lines.append(f"Disk: {disk.free / 2**30:.0f} GB free of {disk.total / 2**30:.0f} GB.")
    return "\n".join(lines) or "I can't read that on this PC."


def hide_from_capture(window: int) -> bool:
    """Leave a window out of screenshots, screen sharing and Windows Recall. For the recovery
    code; the owner still sees it on the screen."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.SetWindowDisplayAffinity.argtypes = (wintypes.HWND, wintypes.DWORD)
    user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
    return bool(user32.SetWindowDisplayAffinity(wintypes.HWND(window), WDA_EXCLUDEFROMCAPTURE))


def window_areas() -> list[tuple[int, int, int, int]]:
    """Left, top, width and height of every window on show, the one in front first. Only where
    they are: no titles, and nothing of what is in them."""
    user32, dwm = ctypes.WinDLL("user32"), ctypes.WinDLL("dwmapi")
    found: list[tuple[int, int, int, int]] = []
    kind = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def look(window: int, _extra: int) -> bool:
        handle, hidden, area = wintypes.HWND(window), wintypes.DWORD(), wintypes.RECT()
        if not user32.IsWindowVisible(handle) or user32.IsIconic(handle):
            return True
        dwm.DwmGetWindowAttribute(handle, DWMWA_CLOAKED, ctypes.byref(hidden), 4)
        failed = dwm.DwmGetWindowAttribute(
            handle, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(area), ctypes.sizeof(area)
        )
        width, height = area.right - area.left, area.bottom - area.top
        if not hidden.value and not failed and width > 0 and height > 0:
            found.append((area.left, area.top, width, height))
        return True

    user32.EnumWindows(kind(look), 0)
    return found


def normalise_zone(raw: str) -> str:
    name = _ALIASES.get(raw, raw)
    if not _ZONE_RE.fullmatch(name):
        return "UTC"
    try:
        ZoneInfo(name)
    except ZoneInfoNotFoundError, ValueError:
        return "UTC"
    return name


def system_zone() -> str:
    """The Windows time zone as an IANA name (Qt maps it), or UTC if it can't be resolved."""
    raw = bytes(QTimeZone.systemTimeZoneId().data()).decode("ascii", "replace")
    return normalise_zone(raw)
