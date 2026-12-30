"""Runs the core's jobs on a local model: one at a time, streamed, and stoppable at once."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Protocol

from PySide6.QtCore import QObject, Signal

from eva.core.application import Job, ModelError, ModelInfo, ModelProblem, Reply
from eva.core.application import LanguageModel as Model
from eva.desktop.ui.worker import Worker

type Finished = Callable[[Job, Reply | None, ModelProblem | None], None]
_EVERY = 0.06  # seconds between two updates of an answer that is being written


class LocalModel(Model, Protocol):
    """A model server on this PC that Eva can start and stop."""

    @property
    def installed(self) -> bool: ...
    def running(self) -> bool: ...
    def start(self) -> None: ...
    def close(self) -> None: ...


class AiDesk(QObject):
    writing = Signal(str)  # the answer so far
    note = Signal(str)  # what the wait is for
    changed = Signal()  # the list of models, or whether the server runs

    def __init__(self, model: LocalModel | None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._model = model
        self._worker = Worker("eva-model", self)
        self._stop = threading.Event()
        self._current: Job | None = None
        self._used: str | None = None
        self._dropped: Callable[[], None] | None = None
        self._closed = False
        self.models: list[ModelInfo] = []
        self.running = False
        self.checked = False

    @property
    def installed(self) -> bool:
        return self._model is not None and self._model.installed

    @property
    def busy(self) -> bool:
        return self._current is not None

    def run(
        self,
        job: Job,
        finished: Finished,
        dropped: Callable[[], None] | None = None,
        *,
        quiet: bool = False,
    ) -> None:
        """``dropped``: it was stopped, or something else took its place. ``quiet``: nothing of it
        belongs into the conversation."""
        self.cancel()
        self._dropped = dropped
        model = self._model
        if model is None:
            finished(job, None, ModelProblem.NOT_INSTALLED)
            return
        stop = self._stop = threading.Event()
        self._current = job
        self._used = job.model  # from now on, so that a lock during the first answer unloads it
        so_far: list[str] = []
        shown = 0.0

        def piece(text: str) -> None:
            nonlocal shown
            so_far.append(text)
            now = time.monotonic()
            if not quiet and now - shown >= _EVERY:
                shown = now
                whole = "".join(so_far)
                self._worker.post(lambda: self._write(job, whole))

        def work() -> Reply:
            if stop.is_set():
                raise ModelError(ModelProblem.CANCELED)
            if not model.running():
                if stop.is_set():
                    raise ModelError(ModelProblem.CANCELED)
                self._worker.post(lambda: self._tell(job, "Starting the local AI..."))
                model.start()
            self._worker.post(lambda: self._tell(job, ""))
            return model.chat(job.model, job.ask, piece, stop.is_set)

        def done(reply: Reply | None, problem: Exception | None) -> None:
            if self._current is not job:
                return  # canceled, and perhaps already followed by another
            self._current = None
            if problem is None:
                self.running = True
                finished(job, reply, None)
                return
            if isinstance(problem, ModelError):
                finished(job, None, problem.problem)
                return
            finished(job, None, ModelProblem.FAILED)
            raise problem  # for the log

        self._worker.submit(work, done)

    def _write(self, job: Job, text: str) -> None:
        if self._current is job:
            self.writing.emit(text)

    def _tell(self, job: Job, text: str) -> None:
        if self._current is job:
            self.note.emit(text)

    def cancel(self) -> bool:
        """Nothing more of the current answer is shown, from this moment on."""
        busy, self._current = self._current is not None, None
        self._stop.set()
        dropped, self._dropped = self._dropped, None
        if busy and dropped is not None:
            dropped()
        return busy

    def release(self) -> None:
        """Give the model's memory back: Eva was locked."""
        self.cancel()
        name, model = self._used, self._model
        self._used = None
        if name is not None and model is not None:
            self._worker.submit(lambda: model.release(name))

    def refresh(self, *, start: bool = False) -> None:
        """Look which models there are. ``start``: start the server when it doesn't run."""
        model = self._model
        if model is None:
            return

        def look() -> tuple[bool, list[ModelInfo]]:
            if not model.running():
                if not start:
                    return False, []
                model.start()
            return True, model.models()

        def seen(found: tuple[bool, list[ModelInfo]] | None, _problem: Exception | None) -> None:
            self.running, self.models = found or (False, [])
            self.checked = True
            self.changed.emit()

        self._worker.submit(look, seen)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self.cancel()
        self._worker.close()
        if self._model is not None:
            self._model.close()  # only a server that Eva started
