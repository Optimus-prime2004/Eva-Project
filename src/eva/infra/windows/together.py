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


_PROCESS_MEMORY = 0x0100

_job: int | None = None


def _windows() -> ctypes.WinDLL:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = (
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
    )  # fmt: skip
    kernel.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    return kernel


def _new_job(kernel: ctypes.WinDLL, limits: _Limits) -> int | None:
    job: int | None = kernel.CreateJobObjectW(None, None)
    if job and kernel.SetInformationJobObject(
        job, _EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits)
    ):
        return job
    _log.warning("windows.no_job")
    if job:
        kernel.CloseHandle(job)
    return None


def _put_in(kernel: ctypes.WinDLL, job: int, pid: int) -> bool:
    handle = kernel.OpenProcess(0x0101, False, pid)  # set quota, terminate
    done = bool(handle and kernel.AssignProcessToJobObject(job, handle))
    if handle:
        kernel.CloseHandle(handle)
    if not done:  # Eva still ends it when she closes, but not when she is killed
        _log.warning("windows.not_in_job")
    return done


def end_with_eva(pid: int, memory: int = 0) -> bool:
    """Whether Windows will end program ``pid`` and what it starts when this process ends.
    ``memory``: how many bytes the program may use, if there is a limit."""
    global _job
    if os.name != "nt":
        return False
    kernel = _windows()
    if _job is None:
        _job = _new_job(kernel, _Limits(flags=_KILL_ON_CLOSE))
    if _job is None or not _put_in(kernel, _job, pid):
        return False
    if memory:
        limits = _Limits(flags=_PROCESS_MEMORY)
        limits.memory[0] = memory
        own = _new_job(kernel, limits)
        if own is None:
            return False
        try:
            return _put_in(kernel, own, pid)
        finally:
            kernel.CloseHandle(own)  # the limit lasts as long as the program
    return True
