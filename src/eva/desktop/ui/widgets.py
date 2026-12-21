"""Small widget helpers so every control gets a target size, an accessible name and plain text."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QWidget

from eva.desktop.ui.theme import TARGET


def button(text: str, *, name: str | None = None, kind: str | None = None) -> QPushButton:
    widget = QPushButton(text)
    widget.setAccessibleName(name or text)
    widget.setMinimumHeight(TARGET)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if kind:
        widget.setProperty("kind", kind)
    return widget


def label(text: str = "", **properties: object) -> QLabel:
    """A label that never interprets markup."""
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    for key, value in properties.items():
        widget.setProperty(key, value)
    return widget


def wrapped(text: str = "", **properties: object) -> QLabel:
    widget = label(text, **properties)
    widget.setWordWrap(True)
    return widget


def rule() -> QFrame:
    line = QFrame()
    line.setFrameShape(QFrame.Shape.HLine)
    line.setProperty("rule", True)
    line.setFixedHeight(1)
    return line


def card() -> QFrame:
    frame = QFrame()
    frame.setProperty("card", True)
    return frame


def restyle(widget: QWidget) -> None:
    """Re-apply the style sheet after a dynamic property change."""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    for child in widget.findChildren(QWidget):
        style.unpolish(child)
        style.polish(child)


def clock_text(seconds: int) -> str:
    seconds = max(0, seconds)
    return f"{seconds // 60}:{seconds % 60:02d}"
