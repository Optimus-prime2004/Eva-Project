"""Programs Eva starts for itself end with Eva, even when Eva is killed: Windows closes the job
they are in when the last handle to it goes."""

from __future__ import annotations

import ctypes
import logging
import os
from ctypes import wintypes

_log = logging.getLogger("eva.windows")
_KILL_ON_CLOSE = 0x2000
_EXTENDED_LIMITS = 9


class _Limits(ctypes.Structure):
    _fields_ = (
        ("times", ctypes.c_int64 * 2),
        ("flags", wintypes.DWORD),
        ("working_set", ctypes.c_size_t * 2),
        ("processes", wintypes.DWORD),
        ("affinity", ctypes.c_size_t),
        ("priority", wintypes.DWORD),
        ("scheduling", wintypes.DWORD),
        ("io", ctypes.c_uint64 * 6),
        ("memory", ctypes.c_size_t * 4),
    )


_job: int | None = None


def end_with_eva(pid: int) -> bool:
    """Whether Windows will end program ``pid`` and what it starts when this process ends."""
    global _job
    if os.name != "nt":
        return False
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = (
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
    )  # fmt: skip
    kernel.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    if _job is None:
        job = kernel.CreateJobObjectW(None, None)
        limits = _Limits(flags=_KILL_ON_CLOSE)
        if not job or not kernel.SetInformationJobObject(
            job, _EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits)
        ):
            _log.warning("windows.no_job")
            return False
        _job = job
    handle = kernel.OpenProcess(0x0101, False, pid)  # set quota, terminate
    if not handle:
        return False
    try:
        return bool(kernel.AssignProcessToJobObject(_job, handle))
    finally:
        kernel.CloseHandle(handle)
