"""Windows Hello through Windows' own credential API (KeyCredentialManager).

Windows keeps the private key and draws the prompt itself: Eva never sees a PIN, fingerprint or
face, only a status and a signature, which the core then checks. What was measured before this
was built, and what follows from it (docs/dependency-compatibility.md, task A1):

- The first signature straight after creating a credential comes without a prompt. ``create`` uses
  it up on a throwaway message, so it can never count as the owner's consent.
- Eva can't take a prompt back. While one is open every other request answers BUSY, and the core
  decides by its own clock whether a late answer still counts.
"""

from __future__ import annotations

import ctypes
import logging
import secrets
import threading
from collections.abc import Callable
from ctypes import wintypes
from typing import Protocol

from PySide6.QtCore import QObject, Qt, Signal

from eva.core.ports import HelloReply, HelloStatus

NTE_BAD_KEYSET = -2146893802
NTE_NO_KEY = -2146893811
AVAILABLE_WAIT = 3.0  # seconds; Windows answers in a few milliseconds

_STATUS = {
    0: HelloStatus.OK,
    1: HelloStatus.FAILED,
    2: HelloStatus.NOT_FOUND,
    3: HelloStatus.CANCELED,
    4: HelloStatus.CANCELED,  # the owner chose "password", which Eva does not accept
    5: HelloStatus.FAILED,
    6: HelloStatus.BLOCKED,
    7: HelloStatus.UNAVAILABLE,
}


class HelloApi(Protocol):
    """The blocking Windows calls. They run on a thread of their own."""

    def supported(self) -> bool: ...
    def create(self, name: str, window: int) -> tuple[int, bytes]: ...
    def sign(self, name: str, message: bytes, window: int) -> tuple[int, bytes]: ...
    def delete(self, name: str) -> None: ...


class WindowsHelloApi:
    """Imported only when it is used: a demo folder never loads the Windows classes."""

    def supported(self) -> bool:
        from winrt.windows.security.credentials import KeyCredentialManager

        return bool(KeyCredentialManager.is_supported_async().get())

    def create(self, name: str, window: int) -> tuple[int, bytes]:
        from winrt.windows.security.credentials import (
            KeyCredentialCreationOption,
            KeyCredentialManager,
        )
        from winrt.windows.ui import WindowId

        option = KeyCredentialCreationOption.FAIL_IF_EXISTS
        result = KeyCredentialManager.request_create_for_window_async(
            WindowId(window), name, option
        ).get()
        if int(result.status) != 0:
            return int(result.status), b""
        return 0, bytes(result.credential.retrieve_public_key())

    def sign(self, name: str, message: bytes, window: int) -> tuple[int, bytes]:
        from winrt.windows.security.credentials import KeyCredentialManager
        from winrt.windows.ui import WindowId

        opened = KeyCredentialManager.open_async(name).get()
        if int(opened.status) != 0:
            return int(opened.status), b""
        result = opened.credential.request_sign_for_window_async(WindowId(window), message).get()
        return int(result.status), bytes(result.result) if int(result.status) == 0 else b""

    def delete(self, name: str) -> None:
        from winrt.windows.security.credentials import KeyCredentialManager

        try:
            KeyCredentialManager.delete_async(name).get()
        except OSError as error:
            if error.winerror not in (NTE_BAD_KEYSET, NTE_NO_KEY):  # it is gone already
                raise


class _Topmost:
    """An approval window stays above others, which would cover the Windows prompt. While the
    prompt is open it is an ordinary window."""

    _GWL_EXSTYLE, _WS_EX_TOPMOST = -20, 0x8
    _TOPMOST, _NOTOPMOST = -1, -2
    _KEEP = 0x1 | 0x2 | 0x10  # size, position, and don't activate

    def __init__(self, window: int) -> None:
        self._window = wintypes.HWND(window)
        self._user32 = ctypes.WinDLL("user32")
        self._user32.GetWindowLongW.argtypes = (wintypes.HWND, ctypes.c_int)
        self._user32.SetWindowPos.argtypes = (
            wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wintypes.UINT,
        )  # fmt: skip
        style = self._user32.GetWindowLongW(self._window, self._GWL_EXSTYLE) if window else 0
        self._was = bool(style & self._WS_EX_TOPMOST)
        self._place(self._NOTOPMOST)

    def restore(self) -> None:
        self._place(self._TOPMOST)

    def _place(self, after: int) -> None:
        if self._was:
            self._user32.SetWindowPos(self._window, wintypes.HWND(after), 0, 0, 0, 0, self._KEEP)


class HelloVerifier(QObject):
    """Implements the core's OwnerVerifier port."""

    _answered = Signal(object)

    def __init__(self, api: HelloApi | None = None) -> None:
        super().__init__()
        self._api: HelloApi = api or WindowsHelloApi()
        self._done: Callable[[HelloReply], None] | None = None
        self._topmost: _Topmost | None = None
        self._answered.connect(self._deliver, Qt.ConnectionType.QueuedConnection)

    @property
    def busy(self) -> bool:
        return self._done is not None

    def available(self) -> bool:
        """Whether Windows Hello is set up. Asked on another thread, because Windows refuses to
        block the thread that runs the windows."""
        answer: list[bool] = []

        def ask() -> None:
            try:
                answer.append(self._api.supported())
            except Exception:
                logging.getLogger("eva.hello").warning("hello.unavailable")

        thread = threading.Thread(target=ask, daemon=True)
        thread.start()
        thread.join(AVAILABLE_WAIT)
        return answer == [True]

    def create(self, name: str, window: int, done: Callable[[HelloReply], None]) -> None:
        def work() -> HelloReply:
            status, public_key = self._api.create(name, window)
            if status != 0:
                return HelloReply(_STATUS.get(status, HelloStatus.FAILED))
            status, _signature = self._api.sign(name, secrets.token_bytes(32), window)
            if status != 0:
                self._api.delete(name)
                return HelloReply(_STATUS.get(status, HelloStatus.FAILED))
            return HelloReply(HelloStatus.OK, public_key)

        self._start(work, window, done)

    def sign(
        self, name: str, message: bytes, window: int, done: Callable[[HelloReply], None]
    ) -> None:
        def work() -> HelloReply:
            status, signature = self._api.sign(name, message, window)
            return HelloReply(_STATUS.get(status, HelloStatus.FAILED), signature)

        self._start(work, window, done)

    def forget(self, name: str) -> None:
        """Remove a credential nothing uses any more. Failing leaves one that opens nothing."""

        def remove() -> None:
            try:
                self._api.delete(name)
            except Exception:
                logging.getLogger("eva.hello").warning("hello.forget_failed")

        thread = threading.Thread(target=remove, daemon=True)
        thread.start()
        thread.join(AVAILABLE_WAIT)

    def _start(
        self, work: Callable[[], HelloReply], window: int, done: Callable[[HelloReply], None]
    ) -> None:
        if self.busy:
            done(HelloReply(HelloStatus.BUSY))
            return
        self._done = done
        self._topmost = _Topmost(window)

        def run() -> None:
            try:
                reply = work()
            except Exception:  # only the kind of error is logged, never what was signed
                logging.getLogger("eva.hello").exception("hello.failed")
                reply = HelloReply(HelloStatus.FAILED)
            self._answered.emit(reply)

        threading.Thread(target=run, daemon=True).start()

    def _deliver(self, reply: HelloReply) -> None:
        done, self._done = self._done, None
        if self._topmost is not None:
            self._topmost.restore()
            self._topmost = None
        if done is not None:
            done(reply)
