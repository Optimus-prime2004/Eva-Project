"""Just enough COM to use Windows' speech engines. Every object is released in reverse order."""

from __future__ import annotations

import ctypes
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from ctypes import byref, c_int, c_long, c_longlong, c_size_t, c_uint, c_ulonglong, c_void_p

_ole32 = ctypes.WinDLL("ole32")
_kernel32 = ctypes.WinDLL("kernel32")
_ole32.CoCreateInstance.argtypes = [c_void_p, c_void_p, c_uint, c_void_p, c_void_p]
_ole32.CoCreateInstance.restype = c_long
_ole32.CreateStreamOnHGlobal.argtypes = [c_void_p, c_int, c_void_p]
_ole32.CreateStreamOnHGlobal.restype = c_long
_ole32.GetHGlobalFromStream.argtypes = [c_void_p, c_void_p]
_ole32.GetHGlobalFromStream.restype = c_long
_ole32.CoTaskMemFree.argtypes = [c_void_p]
_kernel32.GlobalLock.argtypes = [c_void_p]
_kernel32.GlobalLock.restype = c_void_p
_kernel32.GlobalUnlock.argtypes = [c_void_p]


class Guid(ctypes.Structure):
    _fields_ = (("bytes", ctypes.c_ubyte * 16),)

    @classmethod
    def of(cls, text: str) -> Guid:
        return cls((ctypes.c_ubyte * 16)(*uuid.UUID(text).bytes_le))


class ComError(OSError):
    pass


class Unknown:
    """A COM object: methods are called by their place in its table."""

    def __init__(self, pointer: c_void_p) -> None:
        self.pointer = pointer

    def call(self, index: int, types: list[type], *values: object) -> int:
        table = ctypes.cast(self.pointer, ctypes.POINTER(ctypes.POINTER(c_void_p)))[0]
        method = ctypes.WINFUNCTYPE(c_long, c_void_p, *types)(table[index])
        result = int(method(self.pointer, *values))
        if result < 0:
            raise ComError(result & 0xFFFFFFFF, f"method {index}")
        return result

    def release(self) -> None:
        if self.pointer:
            table = ctypes.cast(self.pointer, ctypes.POINTER(ctypes.POINTER(c_void_p)))[0]
            ctypes.WINFUNCTYPE(c_uint, c_void_p)(table[2])(self.pointer)
            self.pointer = c_void_p()


class Scope:
    """Objects made in here are released when it ends."""

    def __init__(self) -> None:
        self._made: list[Unknown] = []

    def keep(self, pointer: c_void_p) -> Unknown:
        made = Unknown(pointer)
        self._made.append(made)
        return made

    def create(self, class_id: str, interface: str) -> Unknown:
        pointer = c_void_p()
        result = _ole32.CoCreateInstance(
            byref(Guid.of(class_id)), None, 1, byref(Guid.of(interface)), byref(pointer)
        )
        if result != 0:
            raise ComError(result & 0xFFFFFFFF, "create")
        return self.keep(pointer)

    def got(self, source: Unknown, index: int, types: list[type], *values: object) -> Unknown:
        """An object that a method hands out through its last parameter."""
        pointer = c_void_p()
        source.call(index, [*types, c_void_p], *values, byref(pointer))
        return self.keep(pointer)

    def memory(self, data: bytes = b"") -> Unknown:
        """A stream in memory. Nothing touches the disk."""
        pointer = c_void_p()
        if _ole32.CreateStreamOnHGlobal(None, 1, byref(pointer)) != 0:
            raise ComError(0, "stream")
        stream = self.keep(pointer)
        if data:
            stream.call(4, [ctypes.c_char_p, c_uint, c_void_p], data, len(data), None)
            stream.call(5, [c_longlong, c_uint, c_void_p], 0, 0, None)
        return stream

    def close(self) -> None:
        while self._made:
            self._made.pop().release()


def contents(stream: Unknown) -> bytes:
    end, handle = c_ulonglong(), c_void_p()
    stream.call(5, [c_longlong, c_uint, c_void_p], 0, 2, byref(end))
    if end.value == 0:
        return b""
    if _ole32.GetHGlobalFromStream(stream.pointer, byref(handle)) != 0:
        raise ComError(0, "stream")
    address = _kernel32.GlobalLock(handle)
    try:
        return ctypes.string_at(address, c_size_t(end.value).value)
    finally:
        _kernel32.GlobalUnlock(handle)


def free(pointer: int | None) -> None:
    _ole32.CoTaskMemFree(pointer)


@contextmanager
def com() -> Iterator[Scope]:
    """COM on this thread, for as long as the block runs."""
    started = _ole32.CoInitializeEx(None, 0) in (0, 1)
    scope = Scope()
    try:
        yield scope
    finally:
        scope.close()
        if started:
            _ole32.CoUninitialize()
