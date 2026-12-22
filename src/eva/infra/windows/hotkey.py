"""Global shortcut through RegisterHotKey. If Windows refuses it, the caller is told; nothing
fails silently (ARCHITECTURE.md §9.5)."""

from __future__ import annotations

import ctypes
from collections.abc import Callable, Mapping
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QByteArray

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_SETTINGCHANGE = 0x001A  # a Windows setting changed, such as Animation effects
WM_TIMECHANGE = 0x001E  # the PC's clock was set

_MODIFIERS = {"ctrl": MOD_CONTROL, "alt": MOD_ALT, "shift": MOD_SHIFT, "win": MOD_WIN}
_KEYS: dict[str, int] = {
    "space": 0x20,
    **{chr(c).lower(): c for c in range(ord("A"), ord("Z") + 1)},
    **{str(d): 0x30 + d for d in range(10)},
    **{f"f{n}": 0x6F + n for n in range(1, 13)},
}
_MSG_TYPES = (b"windows_generic_MSG", b"windows_dispatcher_MSG")


def parse_hotkey(text: str) -> tuple[int, int]:
    """ "Win+Alt+E" -> (modifier flags, virtual-key code). Needs at least one modifier."""
    parts = [p.strip().lower() for p in text.split("+")]
    if len(parts) < 2 or not all(parts):
        raise ValueError(f"not a shortcut: {text!r}")
    *mods, key = parts
    if key not in _KEYS or any(m not in _MODIFIERS for m in mods) or len(set(mods)) != len(mods):
        raise ValueError(f"unsupported shortcut: {text!r}")
    flags = MOD_NOREPEAT
    for mod in mods:
        flags |= _MODIFIERS[mod]
    return flags, _KEYS[key]


def _user32() -> ctypes.WinDLL:
    dll = ctypes.WinDLL("user32", use_last_error=True)
    dll.RegisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT)
    dll.RegisterHotKey.restype = wintypes.BOOL
    dll.UnregisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int)
    dll.UnregisterHotKey.restype = wintypes.BOOL
    return dll


class GlobalHotkey:
    def __init__(self, hotkey_id: int) -> None:
        self._id = hotkey_id
        self._hwnd = 0
        self._registered: str | None = None
        self._user32 = _user32()

    @property
    def hotkey_id(self) -> int:
        return self._id

    @property
    def registered(self) -> str | None:
        return self._registered

    def register(self, hwnd: int, text: str) -> bool:
        """Register text for hwnd (0 means the calling thread). False if Windows refuses."""
        flags, vk = parse_hotkey(text)
        self.unregister()
        ok = bool(self._user32.RegisterHotKey(wintypes.HWND(hwnd or None), self._id, flags, vk))
        if ok:
            self._hwnd = hwnd
            self._registered = text
        return ok

    def unregister(self) -> None:
        if self._registered is not None:
            self._user32.UnregisterHotKey(wintypes.HWND(self._hwnd or None), self._id)
            self._registered = None


class HotkeyEventFilter(QAbstractNativeEventFilter):
    """Calls back for the shortcut, and for any other window message in ``on_message``. One
    filter does both, because Qt runs it for every message Eva's windows get."""

    def __init__(
        self,
        hotkey_id: int,
        on_hotkey: Callable[[], None],
        *,
        on_message: Mapping[int, Callable[[int], None]] | None = None,
    ) -> None:
        """Each ``on_message`` handler gets the message's wParam."""
        super().__init__()
        self._id = hotkey_id
        self._on_hotkey = on_hotkey
        self._on_message = dict(on_message or {})

    def nativeEventFilter(  # noqa: N802 - Qt override
        self,
        eventType: QByteArray | bytes | bytearray | memoryview,  # noqa: N803 - Qt's name
        message: int,
    ) -> tuple[bool, int]:
        kind = eventType.data() if isinstance(eventType, QByteArray) else bytes(eventType)
        address = int(message)  # Qt's pointer object is false in a condition even when set
        if kind in _MSG_TYPES and address:
            msg = wintypes.MSG.from_address(address)
            if msg.message == WM_HOTKEY and msg.wParam == self._id:
                self._on_hotkey()
                return True, 0
            handler = self._on_message.get(msg.message)
            if handler is not None:
                handler(int(msg.wParam))  # seen, not swallowed: Qt follows these too
        return False, 0
