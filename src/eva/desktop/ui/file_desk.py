"""Looking through workspace folders on a thread of its own, so a big or slow folder never holds up
the window, and with it Stop, Pause and Lock. What was found is kept in memory until Eva is locked,
paused or closed."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, Signal

from eva.core.application import FileEntry, FolderError
from eva.desktop.ui.worker import Worker

FAILED = "Eva couldn't look through that folder."
type Look = Callable[[], list[FileEntry]]


class FileDesk(QObject):
    changed = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._worker = Worker("eva-files", self)
        self._found: dict[str, tuple[list[FileEntry], str]] = {}
        self._looking: set[str] = set()
        self._round = 0

    def found(self, workspace_id: str) -> tuple[list[FileEntry], str] | None:
        """The files and any problem, or None while nobody has looked yet."""
        return self._found.get(workspace_id)

    def look(self, workspace_id: str, look: Look) -> None:
        """Look again. What was found before stays until then."""
        if workspace_id in self._looking:
            return
        self._looking.add(workspace_id)
        now = self._round

        def done(files: list[FileEntry] | None, problem: Exception | None) -> None:
            if self._round != now:
                return  # locked, paused or removed meanwhile
            self._looking.discard(workspace_id)
            said = str(problem) if isinstance(problem, FolderError) else FAILED if problem else ""
            before, self._found[workspace_id] = self.found(workspace_id), (files or [], said)
            if before != self._found[workspace_id]:
                self.changed.emit()

        self._worker.submit(look, done)

    def forget(self) -> None:
        self._round += 1
        self._looking.clear()
        self._found.clear()

    def close(self) -> None:
        self._worker.close()
