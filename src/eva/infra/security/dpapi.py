"""Windows DPAPI (current-user scope) through ctypes. Protects the installation data key."""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

ENTROPY = b"eva:v1:dek"
CRYPTPROTECT_UI_FORBIDDEN = 0x01


class _Blob(ctypes.Structure):
    _fields_ = (("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char)))


def _blob_from(data: bytes) -> tuple[_Blob, ctypes.Array[ctypes.c_char]]:
    buf = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


class DpapiKeyProtector:
    def __init__(self) -> None:
        if sys.platform != "win32":
            raise OSError("DPAPI is only available on Windows")
        self._crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel32.LocalFree.argtypes = (wintypes.HLOCAL,)
        self._kernel32.LocalFree.restype = wintypes.HLOCAL

    def _call(self, fn_name: str, data: bytes) -> bytes:
        fn = getattr(self._crypt32, fn_name)
        data_in, _keep_in = _blob_from(data)
        entropy, _keep_ent = _blob_from(ENTROPY)
        out = _Blob()
        ok = fn(
            ctypes.byref(data_in),
            None,
            ctypes.byref(entropy),
            None,
            None,
            CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(out),
        )
        if not ok:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            self._kernel32.LocalFree(ctypes.cast(out.pbData, wintypes.HLOCAL))

    def protect(self, data: bytes) -> bytes:
        return self._call("CryptProtectData", data)

    def unprotect(self, blob: bytes) -> bytes:
        return self._call("CryptUnprotectData", blob)
