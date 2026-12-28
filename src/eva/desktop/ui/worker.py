"""Work that may take a while, off the UI thread, with its results handed back on it.

The core and its database belong to the UI thread. A worker only gets plain values and returns
plain values; whoever asked decides whether the result still counts.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from queue import SimpleQueue

from PySide6.QtCore import QObject, Qt, Signal

_log = logging.getLogger("eva.worker")


class Worker(QObject):
    """One thread that does one thing after another. Started with its first task."""

    _posted = Signal(object)

    def __init__(self, name: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._name = name
        self._tasks: SimpleQueue[Callable[[], None] | None] = SimpleQueue()
        self._thread: threading.Thread | None = None
        self._closed = False
        self._posted.connect(self._deliver, Qt.ConnectionType.QueuedConnection)

    def submit[T](
        self,
        work: Callable[[], T],
        done: Callable[[T | None, Exception | None], None] = lambda _result, _problem: None,
    ) -> None:
        """Run ``work`` on the thread, then ``done`` with its result or its error on this one."""
        if self._closed:
            return

        def task() -> None:
            try:
                result = work()
            except Exception as problem:
                error = problem  # Python forgets ``problem`` when this block ends
                self.post(lambda: done(None, error))
            else:
                self.post(lambda: done(result, None))

        self._tasks.put(task)
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name=self._name, daemon=True)
            self._thread.start()

    def post(self, call: Callable[[], None]) -> None:
        """From the thread: run ``call`` on the UI thread soon. Dropped once closed."""
        if self._closed:
            return
        try:
            self._posted.emit(call)
        except RuntimeError:  # Qt deleted this object while the thread was still busy
            self._closed = True

    def close(self, wait_seconds: float = 2.0) -> bool:
        """End the thread after what it is doing. Results are dropped from now on."""
        self._closed = True
        if self._thread is None:
            return True
        self._tasks.put(None)
        self._thread.join(wait_seconds)
        return not self._thread.is_alive()

    def _run(self) -> None:
        while (task := self._tasks.get()) is not None:
            if self._closed:
                continue
            try:
                task()
            except Exception:
                _log.exception("worker.failed")

    def _deliver(self, call: Callable[[], None]) -> None:
        if not self._closed:
            call()
