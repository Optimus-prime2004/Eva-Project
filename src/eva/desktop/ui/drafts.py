"""Unsent text held out of sight while Eva is paused or locked."""

from __future__ import annotations

from typing import Protocol


class TextField(Protocol):
    def text(self) -> str: ...
    def setText(self, text: str) -> None: ...  # noqa: N802 - Qt naming


class HeldDraft:
    """Moves a field's unsent text into memory and back. Text typed while held is kept too:
    it follows the held text, joined by ``separator``."""

    def __init__(self, field: TextField, separator: str) -> None:
        self._field = field
        self._separator = separator
        self._held: str | None = None

    @property
    def held(self) -> bool:
        return self._held is not None

    def hold(self) -> None:
        typed = self._field.text()
        if not typed:
            return
        self._held = typed if self._held is None else self._held + self._separator + typed
        self._field.setText("")  # not clear(): that can be undone with Ctrl+Z

    def release(self) -> None:
        if self._held is None:
            return
        typed = self._field.text()
        self._field.setText(self._held + self._separator + typed if typed else self._held)
        self._held = None

    def drop(self) -> None:
        self._held = None
