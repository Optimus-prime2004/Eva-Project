"""Processor time and private memory of this process and those it started. Windows' own counters."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes as w

_kernel = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel.CreateToolhelp32Snapshot.restype = _kernel.OpenProcess.restype = w.HANDLE
_kernel.CloseHandle.argtypes = [w.HANDLE]


class _Entry(ctypes.Structure):
    _fields_ = (
        ("size", w.DWORD), ("use", w.DWORD), ("pid", w.DWORD), ("heap", ctypes.c_size_t),
        ("module", w.DWORD), ("threads", w.DWORD), ("parent", w.DWORD), ("base", w.LONG),
        ("flags", w.DWORD), ("name", w.WCHAR * 260),
    )  # fmt: skip


class _Memory(ctypes.Structure):
    _fields_ = (
        ("size", w.DWORD), ("faults", w.DWORD), ("peak", ctypes.c_size_t),
        ("working", ctypes.c_size_t), *((f"quota{i}", ctypes.c_size_t) for i in range(4)),
        ("pagefile", ctypes.c_size_t), ("peak_pagefile", ctypes.c_size_t),
        ("private", ctypes.c_size_t),
    )  # fmt: skip


_kernel.Process32FirstW.argtypes = _kernel.Process32NextW.argtypes = [
    w.HANDLE, ctypes.POINTER(_Entry),
]  # fmt: skip
_kernel.GetProcessTimes.argtypes = [w.HANDLE, *[ctypes.POINTER(w.FILETIME)] * 4]
_kernel.K32GetProcessMemoryInfo.argtypes = [w.HANDLE, ctypes.POINTER(_Memory), w.DWORD]


def family() -> set[int]:
    """This process and everything below it."""
    parents: dict[int, int] = {}
    snapshot, entry = _kernel.CreateToolhelp32Snapshot(2, 0), _Entry()
    entry.size = ctypes.sizeof(entry)
    more = _kernel.Process32FirstW(snapshot, ctypes.byref(entry))
    while more:
        parents[entry.pid] = entry.parent
        more = _kernel.Process32NextW(snapshot, ctypes.byref(entry))
    _kernel.CloseHandle(snapshot)
    found = {os.getpid()}
    while added := {p for p, parent in parents.items() if parent in found} - found:
        found |= added
    return found


def usage() -> dict[int, tuple[float, float]]:
    """Per process: seconds of processor time so far, private memory in MB."""
    result: dict[int, tuple[float, float]] = {}
    for pid in family():
        handle = _kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            continue
        times, memory = [w.FILETIME() for _ in range(4)], _Memory()
        _kernel.GetProcessTimes(handle, *(ctypes.byref(t) for t in times))
        _kernel.K32GetProcessMemoryInfo(handle, ctypes.byref(memory), ctypes.sizeof(memory))
        _kernel.CloseHandle(handle)
        spent = sum(t.dwHighDateTime << 32 | t.dwLowDateTime for t in times[2:]) / 1e7
        result[pid] = spent, memory.private / 2**20
    return result
