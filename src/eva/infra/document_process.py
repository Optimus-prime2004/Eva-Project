"""Reading PDF and Word files in a process of its own.

A file can be made so that reading it takes minutes or fills the memory, and Python code can't be
stopped from another thread. So documents.py runs apart from Eva, gets only the file's bytes, and
is ended when it takes too long, when the owner stops it, or when the last file is read.
"""

from __future__ import annotations

import os
import struct
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from types import TracebackType
from typing import Self

from eva.infra.documents import BROKEN, DocumentError
from eva.infra.windows.together import end_with_eva

SECONDS = 10.0  # for one file
TOO_LONG = "That file takes too long to read, so Eva stopped."
_MOST = 8_000_000  # bytes of an answer
_MEMORY = 600_000_000


class DocumentReader:
    def __init__(self, seconds: float = SECONDS, program: str | None = None) -> None:
        """``program``: other code to run instead, for tests."""
        code = ["-c", program] if program else [str(Path(__file__).with_name("documents.py"))]
        # The real Python: in a virtual environment sys.executable only starts another one.
        self._command = [getattr(sys, "_base_executable", sys.executable), "-I", "-S", *code]
        self._seconds = seconds
        self._process: subprocess.Popen[bytes] | None = None

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self, kind: type[BaseException] | None, value: BaseException | None,
        trace: TracebackType | None,
    ) -> None:  # fmt: skip
        self.close()

    @property
    def running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def read(self, kind: str, data: bytes, canceled: Callable[[], bool]) -> str:
        """The text of a ".docx" or ".pdf". Raises DocumentError, whose message is for the owner."""
        process = self._start()
        found: list[tuple[bytes, bytes]] = []
        sign = b"w" if kind == ".docx" else b"p"

        def talk() -> None:
            with suppress(OSError, ValueError, struct.error):  # it ended: by us or by itself
                found.append(_exchange(process, sign, data))

        talking = threading.Thread(target=talk, name="eva-document-pipe", daemon=True)
        talking.start()
        end = time.monotonic() + self._seconds
        while talking.is_alive():
            if (stopped := canceled()) or time.monotonic() > end:
                self.close()
                talking.join(5)
                raise DocumentError("Stopped." if stopped else TOO_LONG)
            talking.join(0.02)
        if not found:
            self.close()
            raise DocumentError(BROKEN)
        answer, body = found[0]
        text = body.decode("utf-8", "replace")
        if answer != b"t":
            raise DocumentError(text)
        return text

    def _start(self) -> subprocess.Popen[bytes]:
        if self._process is not None and self._process.poll() is None:
            return self._process
        root = os.environ.get("SYSTEMROOT", r"C:\Windows")
        try:
            self._process = subprocess.Popen(  # noqa: S603 - our own file, by its full path
                self._command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env={"SYSTEMROOT": root},
                # No window; below normal priority.
                creationflags=0x08000000 | 0x00004000 if os.name == "nt" else 0,
            )
        except OSError:
            raise DocumentError(BROKEN) from None
        end_with_eva(self._process.pid, memory=_MEMORY)
        return self._process

    def close(self) -> None:
        process, self._process = self._process, None
        if process is None:
            return
        process.kill()
        with suppress(subprocess.TimeoutExpired):
            process.wait(5)
        for pipe in (process.stdin, process.stdout):
            if pipe is not None:
                with suppress(OSError):
                    pipe.close()


def _exchange(process: subprocess.Popen[bytes], sign: bytes, data: bytes) -> tuple[bytes, bytes]:
    if process.stdin is None or process.stdout is None:
        raise ValueError
    process.stdin.write(struct.pack("<cI", sign, len(data)) + data)
    process.stdin.flush()
    answer, size = struct.unpack("<cI", process.stdout.read(5))
    if size > _MOST:
        raise ValueError
    body = process.stdout.read(size)
    if len(body) != size:
        raise ValueError
    return answer, body
