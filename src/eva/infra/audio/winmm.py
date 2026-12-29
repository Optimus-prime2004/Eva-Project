"""Playing and recording sound through Windows, with nothing between Eva and Windows' own API.

- ``record`` opens the microphone, and closes it before it returns. It asks ``allowed`` before it
  opens and again for every piece of sound, so a lock, a pause or Stop closes it within a moment.
- Recorded sound exists only in memory, and is overwritten when the caller is done with it.
"""

from __future__ import annotations

import ctypes
import time
from collections.abc import Callable
from ctypes import byref, c_size_t, c_uint, c_void_p, sizeof
from typing import Any, Protocol

from eva.core.voice.ports import RATE, VoiceError, VoiceProblem

_DEFAULT = 0xFFFFFFFF  # the device Windows uses
_DONE = 1
_PIECE_SECONDS = 0.05
MAX_SECONDS = 30.0
_BAD_DEVICE, _ALLOCATED, _NO_DRIVER = 2, 4, 6


class WaveFormat(ctypes.Structure):
    _pack_ = 1
    _layout_ = "ms"
    _fields_ = (
        ("tag", ctypes.c_ushort),
        ("channels", ctypes.c_ushort),
        ("rate", c_uint),
        ("bytes_a_second", c_uint),
        ("align", ctypes.c_ushort),
        ("bits", ctypes.c_ushort),
        ("extra", ctypes.c_ushort),
    )


class Header(ctypes.Structure):
    _fields_ = (
        ("data", c_void_p),
        ("length", c_uint),
        ("recorded", c_uint),
        ("user", c_size_t),
        ("flags", c_uint),
        ("loops", c_uint),
        ("next", c_void_p),
        ("reserved", c_size_t),
    )


class _Caps(ctypes.Structure):
    _fields_ = (
        ("maker", ctypes.c_ushort),
        ("product", ctypes.c_ushort),
        ("driver", c_uint),
        ("name", ctypes.c_wchar * 32),
        ("formats", c_uint),
        ("channels", ctypes.c_ushort),
        ("reserved", ctypes.c_ushort),
        ("support", c_uint),
    )


class Api(Protocol):
    """The part of winmm.dll that is used; tests pass their own, so none opens a microphone."""

    def __getattr__(self, name: str) -> Any: ...


def _winmm() -> Any:
    dll = ctypes.WinDLL("winmm")
    for direction in ("waveIn", "waveOut"):
        getattr(dll, f"{direction}GetDevCapsW").argtypes = [c_size_t, c_void_p, c_uint]
        getattr(dll, f"{direction}Open").argtypes = [
            c_void_p, c_uint, c_void_p, c_size_t, c_size_t, c_uint,
        ]  # fmt: skip
        for call in ("PrepareHeader", "UnprepareHeader"):
            getattr(dll, direction + call).argtypes = [c_void_p, c_void_p, c_uint]
        for call in ("Reset", "Close"):
            getattr(dll, direction + call).argtypes = [c_void_p]
    dll.waveOutWrite.argtypes = [c_void_p, c_void_p, c_uint]
    dll.waveInAddBuffer.argtypes = [c_void_p, c_void_p, c_uint]
    dll.waveInStart.argtypes = [c_void_p]
    return dll


def _format(rate: int, channels: int) -> WaveFormat:
    align = 2 * channels
    return WaveFormat(1, channels, rate, rate * align, align, 16, 0)


def _names(api: Any, direction: str) -> list[str]:
    found = []
    for number in range(int(getattr(api, f"{direction}GetNumDevs")())):
        caps = _Caps()
        if getattr(api, f"{direction}GetDevCapsW")(number, byref(caps), sizeof(caps)) == 0:
            found.append(str(caps.name))
    return found


def _number(names: list[str], wanted: str) -> int:
    """The chosen device, or the one Windows uses when it is gone."""
    return names.index(wanted) if wanted in names else _DEFAULT


class Speakers:
    def __init__(self, api: Api | None = None) -> None:
        self._api: Any = api or _winmm()

    def devices(self) -> list[str]:
        return _names(self._api, "waveOut")

    def play(
        self,
        pcm: bytes,
        rate: int,
        *,
        channels: int = 1,
        device: str = "",
        stopped: Callable[[], bool] = lambda: False,
        at: Callable[[float], None] = lambda _seconds: None,
    ) -> bool:
        """Play it and return when it has ended. False when it was stopped, or can't be heard.
        ``at`` is told how far it is, about 30 times a second."""
        if not pcm:
            return True
        api, handle = self._api, c_void_p()
        wave = _format(rate, channels)
        number = _number(self.devices(), device)
        if api.waveOutOpen(byref(handle), number, byref(wave), 0, 0, 0) != 0:
            return False
        room = ctypes.create_string_buffer(pcm, len(pcm))
        header = Header(ctypes.cast(room, c_void_p).value, len(pcm))
        size = sizeof(Header)
        whole = False
        try:
            if api.waveOutPrepareHeader(handle, byref(header), size) != 0:
                return False
            began = time.monotonic()
            if api.waveOutWrite(handle, byref(header), size) == 0:
                end = began + len(pcm) / wave.bytes_a_second + 2
                while not stopped() and time.monotonic() < end:
                    if header.flags & _DONE:
                        whole = True
                        break
                    at(time.monotonic() - began)
                    time.sleep(1 / 30)
        finally:
            api.waveOutReset(handle)
            api.waveOutUnprepareHeader(handle, byref(header), size)
            api.waveOutClose(handle)
        return whole


class Microphone:
    def __init__(self, api: Api | None = None) -> None:
        self._api: Any = api or _winmm()

    def devices(self) -> list[str]:
        """Their names. Asking for them doesn't open any."""
        return _names(self._api, "waveIn")

    def record(
        self,
        allowed: Callable[[], bool],
        held: Callable[[], bool],
        heard: Callable[[bytes], None] = lambda _pcm: None,
        *,
        device: str = "",
        opened: Callable[[], None] = lambda: None,
        most: float = MAX_SECONDS,
    ) -> bytearray:
        """What was said while ``held``. Nothing is kept when ``allowed`` turns false. ``opened``
        is called once the microphone listens; it never opens when Talk was already let go."""
        if not allowed():
            raise VoiceError(VoiceProblem.NOT_ALLOWED)
        if not held():
            raise VoiceError(VoiceProblem.NOTHING_HEARD)
        said = bytearray()
        end = time.monotonic() + most

        def piece(pcm: bytes) -> None:
            said.extend(pcm)
            heard(pcm)

        try:
            self._run(allowed, lambda: held() and time.monotonic() < end, piece, device, opened)
        except BaseException:
            forget(said)
            raise
        return said

    def listen(
        self,
        allowed: Callable[[], bool],
        heard: Callable[[bytes], None],
        *,
        device: str = "",
        opened: Callable[[], None] = lambda: None,
    ) -> None:
        """Hand over every 50 ms of sound for as long as ``allowed``. Keeps nothing itself."""
        if not allowed():
            raise VoiceError(VoiceProblem.NOT_ALLOWED)
        self._run(allowed, lambda: True, heard, device, opened)

    def _run(
        self,
        allowed: Callable[[], bool],
        goes_on: Callable[[], bool],
        heard: Callable[[bytes], None],
        device: str,
        opened: Callable[[], None],
    ) -> None:
        api, handle = self._api, c_void_p()
        names = self.devices()
        if not names:
            raise VoiceError(VoiceProblem.NO_DEVICE)
        wave = _format(RATE, 1)
        result = api.waveInOpen(byref(handle), _number(names, device), byref(wave), 0, 0, 0)
        if result != 0:
            missing = result in (_BAD_DEVICE, _NO_DRIVER)
            raise VoiceError(VoiceProblem.NO_DEVICE if missing else VoiceProblem.BLOCKED)
        size, room = sizeof(Header), int(RATE * _PIECE_SECONDS) * 2
        rooms = [ctypes.create_string_buffer(room) for _ in range(6)]
        headers = [Header(ctypes.cast(r, c_void_p).value, room) for r in rooms]
        try:
            for header in headers:
                if (
                    api.waveInPrepareHeader(handle, byref(header), size) != 0
                    or api.waveInAddBuffer(handle, byref(header), size) != 0
                ):
                    raise VoiceError(VoiceProblem.FAILED)
            if api.waveInStart(handle) != 0:
                raise VoiceError(VoiceProblem.BLOCKED)
            opened()
            turn, last = 0, time.monotonic()
            while goes_on():
                if not allowed():
                    raise VoiceError(VoiceProblem.NOT_ALLOWED)
                header = headers[turn]
                if not header.flags & _DONE:
                    if time.monotonic() - last > 3:  # it was unplugged
                        raise VoiceError(VoiceProblem.NO_DEVICE)
                    time.sleep(0.01)
                    continue
                piece = rooms[turn].raw[: header.recorded]
                heard(piece)
                header.flags &= ~_DONE
                if api.waveInAddBuffer(handle, byref(header), size) != 0:
                    raise VoiceError(VoiceProblem.NO_DEVICE)
                turn, last = (turn + 1) % len(headers), time.monotonic()
            if not allowed():
                raise VoiceError(VoiceProblem.NOT_ALLOWED)
        finally:
            api.waveInReset(handle)
            for header, buffer in zip(headers, rooms, strict=True):
                api.waveInUnprepareHeader(handle, byref(header), size)
                ctypes.memset(buffer, 0, room)
            api.waveInClose(handle)


def forget(sound: bytearray) -> None:
    """Overwrite a recording. Python may have made copies; those are never written to a disk."""
    sound[:] = bytes(len(sound))
