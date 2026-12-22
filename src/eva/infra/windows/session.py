"""Notices when Windows locks, switches to another user, disconnects or goes to sleep."""

from __future__ import annotations

import ctypes
from ctypes import wintypes

WM_WTSSESSION_CHANGE = 0x02B1
WM_POWERBROADCAST = 0x0218
NOTIFY_FOR_THIS_SESSION = 0

# Console disconnect is what another user signing in through "Switch user" looks like.
_LEAVING = frozenset({
    0x2,  # WTS_CONSOLE_DISCONNECT
    0x4,  # WTS_REMOTE_DISCONNECT
    0x6,  # WTS_SESSION_LOGOFF
    0x7,  # WTS_SESSION_LOCK
})  # fmt: skip
# Both ends of sleep: a PC can be cut off before it has told every program that it sleeps.
_SLEEPING = frozenset({
    0x04,  # PBT_APMSUSPEND
    0x07,  # PBT_APMRESUMESUSPEND
    0x12,  # PBT_APMRESUMEAUTOMATIC
})  # fmt: skip


def is_leaving(message: int, reason: int) -> bool:
    """Whether this window message means the owner may no longer be at the PC."""
    if message == WM_WTSSESSION_CHANGE:
        return reason in _LEAVING
    return message == WM_POWERBROADCAST and reason in _SLEEPING


class SessionWatch:
    """Asks Windows to send its session messages to one of Eva's windows. Sleep messages come
    without asking."""

    def __init__(self) -> None:
        self._dll = ctypes.WinDLL("wtsapi32", use_last_error=True)
        self._dll.WTSRegisterSessionNotification.argtypes = (wintypes.HWND, wintypes.DWORD)
        self._dll.WTSRegisterSessionNotification.restype = wintypes.BOOL
        self._dll.WTSUnRegisterSessionNotification.argtypes = (wintypes.HWND,)
        self._window = 0

    def start(self, window: int) -> bool:
        """False if Windows refuses; the caller must say so."""
        ok = self._dll.WTSRegisterSessionNotification(
            wintypes.HWND(window), NOTIFY_FOR_THIS_SESSION
        )
        self._window = window if ok else 0
        return bool(ok)

    def stop(self) -> None:
        if self._window:
            self._dll.WTSUnRegisterSessionNotification(wintypes.HWND(self._window))
            self._window = 0
