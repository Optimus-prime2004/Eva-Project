"""Windows settings Eva follows: animation effects, high contrast, and the time zone."""

from __future__ import annotations

import contextlib
import ctypes
import re
import shutil
from ctypes import wintypes
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from PySide6.QtCore import QTimeZone

SPI_GETHIGHCONTRAST = 0x0042
SPI_GETCLIENTAREAANIMATION = 0x1042
HCF_HIGHCONTRASTON = 0x0001
WDA_EXCLUDEFROMCAPTURE = 0x11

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


def describe_pc(folder: Path) -> str:
    """Memory, battery and disk space, in words. Nothing that identifies this PC."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    lines = []
    memory = _Memory()
    memory.dwLength = ctypes.sizeof(_Memory)
    if kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
        free, total = memory.ullAvailPhys / 2**30, memory.ullTotalPhys / 2**30
        lines.append(f"Memory: {free:.1f} GB free of {total:.1f} GB.")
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
