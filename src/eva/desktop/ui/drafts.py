"""Unsent text: held out of sight while Eva is paused or locked and offered back afterwards,
and what a message that is too long says."""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from PySide6.QtWidgets import QFrame, QHBoxLayout

from eva.desktop.ui.widgets import ElidedLabel, IconButton, button


def limit_text(length: int, most: int) -> str:
    """Shown while a message is too long to send. The text itself is never cut."""
    return f"{length:,} of {most:,} characters. Shorten it to send."


class TextField(Protocol):
    def text(self) -> str: ...
    def setText(self, text: str) -> None: ...  # noqa: N802 - Qt naming


class HeldDraft:
    """Moves a field's unsent text into memory and back. Texts written at different times are
    never joined: the latest one returns to the field, and earlier ones stay on offer until the
    owner takes them back or discards them. Nothing here ever sends a text."""

    def __init__(self, field: TextField) -> None:
        self._field = field
        self._holding = False
        self._state = (False, False)
        self._kept: list[str] = []  # oldest first
        self.changed: Callable[[], None] = lambda: None

    @property
    def held(self) -> bool:
        """Text is out of sight now and returns on Resume or Unlock."""
        return self._holding and bool(self._kept)

    @property
    def offered(self) -> tuple[str, ...]:
        """Texts the owner can take back now; none while Eva is paused or locked."""
        return () if self._holding else tuple(self._kept)

    def follow(self, *, paused: bool, locked: bool) -> None:
        """Hold or release when Eva is paused, locked, resumed or unlocked. Any other change of
        controls, such as Stop, leaves text that is being typed alone."""
        if (paused, locked) == self._state:
            return
        self._state = (paused, locked)
        if paused or locked:
            self.hold()
        else:
            self.release()

    def hold(self) -> None:
        self._holding = True
        self._keep(len(self._kept))
        self._field.setText("")  # not clear(): that can be undone with Ctrl+Z
        self.changed()

    def release(self) -> None:
        if not self._holding:
            return
        self._holding = False
        if self._kept and not self._field.text():
            self._field.setText(self._kept.pop())
        self.changed()

    def use(self) -> None:
        """Swap: the offered text goes into the field and what was there is offered instead."""
        if not self.offered:
            return
        chosen = self._kept.pop()
        self._keep(0)
        self._field.setText(chosen)
        self.changed()

    def offer(self, text: str) -> None:
        """Text that isn't the owner's typing: into an empty field, else beside what is there."""
        if self._field.text():
            if text in self._kept:
                self._kept.remove(text)
            self._kept.append(text)
        else:
            self._field.setText(text)
        self.changed()

    def discard(self) -> None:
        if self.offered:
            self._kept.pop()
            self.changed()

    def drop(self) -> None:
        self._kept.clear()
        self.changed()

    def _keep(self, index: int) -> None:
        typed = self._field.text()
        if not typed:
            return
        if typed in self._kept:  # the same text twice is one text
            self._kept.remove(typed)
        self._kept.insert(index, typed)


class SavedTextBar(QFrame):
    """Offers the text set aside by a pause or a lock: use it, or discard it."""

    def __init__(self, draft: HeldDraft, on_used: Callable[[], None]) -> None:
        super().__init__()
        self._draft = draft
        self._room = True
        self.setProperty("banner", "info")
        self.setAccessibleName("Unsent text from earlier")
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 4, 6, 4)
        row.setSpacing(6)
        self.text_label = ElidedLabel()
        self.use_button = button("Use this", name="Put the earlier text in the message box")
        self.discard_button = IconButton("close", "Discard the earlier text")
        self.use_button.clicked.connect(draft.use)
        self.use_button.clicked.connect(on_used)
        self.discard_button.clicked.connect(draft.discard)
        row.addWidget(self.text_label, 1)
        row.addWidget(self.use_button)
        row.addWidget(self.discard_button)
        self.hide()

    def set_room(self, room: bool) -> None:
        """A very small window may have no room for this just now; the text itself is kept."""
        if room != self._room:
            self._room = room
            self.sync()

    def sync(self) -> None:
        offered = self._draft.offered
        if not offered:
            self.text_label.setText("")
        else:
            count = f" ({len(offered)})" if len(offered) > 1 else ""
            self.text_label.setText(f"Also unsent{count}: {' '.join(offered[-1].split())}")
        self.setVisible(bool(offered) and self._room)
