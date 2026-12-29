"""Recording a global shortcut: click, then press it."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QPushButton

_KEY_NAMES = {
    Qt.Key.Key_Space: "Space",
    **{getattr(Qt.Key, f"Key_F{n}"): f"F{n}" for n in range(1, 13)},
}


def shortcut_text(event: QKeyEvent) -> str | None:
    """The shortcut a key press spells, as Eva writes it, or None for a lone modifier."""
    key = Qt.Key(event.key())
    if Qt.Key.Key_A <= key <= Qt.Key.Key_Z or Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
        name = chr(int(key))
    elif key in _KEY_NAMES:
        name = _KEY_NAMES[key]
    else:
        return None
    mods = event.modifiers()
    parts = [
        text
        for flag, text in (
            (Qt.KeyboardModifier.ControlModifier, "Ctrl"),
            (Qt.KeyboardModifier.AltModifier, "Alt"),
            (Qt.KeyboardModifier.ShiftModifier, "Shift"),
            (Qt.KeyboardModifier.MetaModifier, "Win"),
        )
        if mods & flag
    ]
    order = {"Win": 0, "Ctrl": 1, "Alt": 2, "Shift": 3}
    return "+".join([*sorted(parts, key=order.__getitem__), name])


class ShortcutRecorder(QPushButton):
    """Click, then press the new shortcut. Esc cancels."""

    recorded = Signal(str)

    def __init__(self, name: str) -> None:
        super().__init__("Record a shortcut")
        self.setAccessibleName(name)
        self.setCheckable(True)
        self.setMinimumHeight(40)
        self.toggled.connect(self._toggled)

    def _toggled(self, on: bool) -> None:
        self.setText("Press the new shortcut, or Esc" if on else "Record a shortcut")
        if on:
            self.setFocus()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        if not self.isChecked():
            super().keyPressEvent(event)
            return
        if event.key() == Qt.Key.Key_Escape:
            self.setChecked(False)
            return
        text = shortcut_text(event)
        if text is None:
            return  # still holding modifiers
        self.setChecked(False)
        self.recorded.emit(text)
