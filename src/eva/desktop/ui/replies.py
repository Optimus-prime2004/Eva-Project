"""Eva's replies as readable blocks: paragraphs, code, and Eva's own command list as rows that can
be chosen. Always plain text. Only the fixed help reply becomes rows: a reply that quotes
someone's words stays text whatever it looks like, so chat can never grow a button."""

from __future__ import annotations

import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication, QResizeEvent
from PySide6.QtWidgets import (
    QBoxLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from eva.core.application import HELP_CLOSING, HELP_COMMANDS, HELP_INTRO, HELP_TEXT
from eva.desktop.ui.widgets import button, clear_layout, label, wrapped

NOTES_BESIDE = 560  # px: from this width a note sits beside its command, below it when narrower
CODE_LINES = 18  # a longer piece of code scrolls
_FENCE = re.compile(r"^```([\w+#.-]*)[^\n]*\n(.*?)(?:^```[ \t]*$|\Z)", re.MULTILINE | re.DOTALL)
_WHAT = re.compile(r"^remind me to (.+?) (?:in|at|on|tomorrow)\b", re.IGNORECASE)


def editable_part(command: str) -> tuple[int, int] | None:
    """Where the words to change sit in an example command: start and length."""
    found = _WHAT.match(command)
    return (found.start(1), len(found.group(1))) if found else None


class _CommandList(QFrame):
    chosen = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setProperty("commands", True)
        box = QVBoxLayout(self)
        box.setContentsMargins(4, 4, 4, 4)
        box.setSpacing(0)
        self._noted: list[tuple[QBoxLayout, QLabel]] = []
        for command, note in HELP_COMMANDS:
            row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
            row.setContentsMargins(0, 0, 12, 0)
            row.setSpacing(0)
            choose = button(command, name=f"Use this command: {command}", kind="command")
            choose.setToolTip("Put this in the message box")
            choose.setCursor(Qt.CursorShape.PointingHandCursor)
            choose.clicked.connect(lambda _=False, c=command: self.chosen.emit(c))
            row.addWidget(choose, 1)
            if note:
                text = wrapped(note, role="small")
                text.setContentsMargins(12, 0, 0, 0)
                row.addWidget(text)
                self._noted.append((row, text))
            box.addLayout(row)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        beside = event.size().width() >= NOTES_BESIDE
        for row, note in self._noted:
            note.setWordWrap(not beside)
            note.setContentsMargins(12, 0, 0, 0 if beside else 8)
            row.setDirection(
                QBoxLayout.Direction.LeftToRight if beside else QBoxLayout.Direction.TopToBottom
            )


def blocks(text: str) -> list[tuple[str | None, str]]:
    """The paragraphs and the pieces of code of a reply, in order. A paragraph has no language."""
    found: list[tuple[str | None, str]] = []

    def prose(part: str) -> None:
        found.extend((None, p.strip("\n")) for p in re.split(r"\n{2,}", part) if p.strip())

    end = 0
    for code in _FENCE.finditer(text):
        prose(text[end : code.start()])
        found.append((code.group(1), code.group(2).rstrip()))
        end = code.end()
    prose(text[end:])
    return found


class CodeBlock(QFrame):
    """Code to read and copy. Eva never runs it."""

    compare_requested = Signal(str)

    def __init__(self, language: str, code: str, *, compare: bool = False) -> None:
        super().__init__()
        self.setProperty("commands", True)
        self._code = code
        box = QVBoxLayout(self)
        box.setContentsMargins(4, 4, 4, 4)
        box.setSpacing(0)
        head = QHBoxLayout()
        head.setContentsMargins(10, 0, 0, 0)
        head.addWidget(label(language or "Code", role="small"), 1)
        self.copy_button = button("Copy", name="Copy this code", kind="ghost")
        self.copy_button.clicked.connect(self._copy)
        if compare:  # the answer was about a file: what would change in it?
            self.compare_button = button(
                "Compare", name="Compare this code with the file", kind="ghost"
            )
            self.compare_button.clicked.connect(lambda: self.compare_requested.emit(code))
            head.addWidget(self.compare_button)
        head.addWidget(self.copy_button)
        box.addLayout(head)
        self.view = QPlainTextEdit(code)
        self.view.setReadOnly(True)
        self.view.setProperty("role", "codeView")
        self.view.setFrameShape(QFrame.Shape.NoFrame)
        self.view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.view.setAccessibleName("Code from Eva")
        self.view.setTabChangesFocus(True)
        self.view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.view.ensurePolished()
        lines = min(CODE_LINES, code.count("\n") + 1)
        self.view.setFixedHeight(lines * self.view.fontMetrics().lineSpacing() + 22)
        box.addWidget(self.view)

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText(self._code)
        self.copy_button.setText("Copied")


class ReplyView(QWidget):
    command_chosen = Signal(str)
    compare_requested = Signal(str)

    def __init__(self, text: str = "", *, name: str = "Eva said", compare: bool = False) -> None:
        """``compare``: offer to compare its code with the file it is about."""
        super().__init__()
        self._compare = compare
        self._name = name
        self._text = ""
        self._box = QVBoxLayout(self)
        self._box.setContentsMargins(0, 0, 0, 0)
        self._box.setSpacing(10)
        self.setText(text)

    def text(self) -> str:
        return self._text

    def clear(self) -> None:
        self.setText("")

    def setText(self, text: str) -> None:  # noqa: N802 - mirrors QLabel for callers
        self._text = text
        clear_layout(self._box)
        if text == HELP_TEXT:
            self._add_paragraph(HELP_INTRO)
            commands = _CommandList()
            commands.chosen.connect(self.command_chosen)
            self._box.addWidget(commands)
            self._add_paragraph(HELP_CLOSING)
            return
        for language, block in blocks(text):
            if language is None:
                self._add_paragraph(block)
            else:
                code = CodeBlock(language, block, compare=self._compare)
                code.compare_requested.connect(self.compare_requested)
                self._box.addWidget(code)

    def _add_paragraph(self, text: str) -> None:
        paragraph = wrapped(text)
        paragraph.setTextFormat(Qt.TextFormat.PlainText)
        paragraph.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        paragraph.setAccessibleDescription(self._name)
        self._box.addWidget(paragraph)
