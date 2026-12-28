"""Before and after, line by line. Every changed line starts with + or -, so nothing depends on
colour."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QShowEvent,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextDocument,
)
from PySide6.QtWidgets import QDialog, QHBoxLayout, QPlainTextEdit, QVBoxLayout, QWidget

from eva.desktop.ui.brand import app_icon
from eva.desktop.ui.widgets import button, fit_window, ink, wrapped

SHOWN_LINES = 14


class _Colours(QSyntaxHighlighter):
    def __init__(self, document: QTextDocument) -> None:
        super().__init__(document)

    def highlightBlock(self, text: str) -> None:  # noqa: N802 - Qt override
        role = {"+": "success", "-": "error", "@": "text_muted"}.get(text[:1])
        if role is not None:
            look = QTextCharFormat()
            look.setForeground(QColor(ink(role)))
            self.setFormat(0, len(text), look)


class DiffView(QPlainTextEdit):
    def __init__(self, lines: str) -> None:
        super().__init__(lines)
        self.setReadOnly(True)
        self.setProperty("role", "codeView")
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setTabChangesFocus(True)
        self.setAccessibleName("Changed lines. A plus is added, a minus is taken out.")
        self._colours = _Colours(self.document())
        self.ensurePolished()
        shown = max(3, min(SHOWN_LINES, lines.count("\n") + 1))
        self.setFixedHeight(shown * self.fontMetrics().lineSpacing() + 26)


class ChangeDialog(QDialog):
    """Compare first. The button only asks for an approval; nothing is written from here."""

    def __init__(
        self, parent: QWidget | None, path: str, summary: str, lines: str, ask: Callable[[], None]
    ) -> None:
        super().__init__(parent)
        self._ask = ask
        self._fitted = False
        self.setWindowTitle("Compare with the file")
        self.setWindowIcon(app_icon())
        self.setMinimumWidth(460)
        self.resize(760, 520)
        self.setModal(True)
        box = QVBoxLayout(self)
        box.setContentsMargins(24, 22, 24, 20)
        box.setSpacing(12)
        box.addWidget(wrapped(path, role="heading"))
        box.addWidget(
            wrapped(
                f"{summary}. Check it: the AI can be wrong. Eva changes the file only after you "
                "approve these exact lines, and you can undo it.",
                role="muted",
            )
        )
        self.view = DiffView(lines)
        self.view.setMinimumHeight(120)
        self.view.setMaximumHeight(16_777_215)
        box.addWidget(self.view, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        self.close_button = button("Close", name="Close and change nothing")
        self.close_button.clicked.connect(self.reject)
        self.ask_button = button("Ask to change the file", kind="primary")
        self.ask_button.clicked.connect(self._request)
        self.ask_button.setAutoDefault(False)
        self.close_button.setDefault(True)
        row.addWidget(self.close_button)
        row.addWidget(self.ask_button)
        box.addLayout(row)

    def _request(self) -> None:
        self.accept()
        self._ask()

    def fit_to(self, area: QRect) -> None:
        fit_window(self, area, self.size())

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        if not self._fitted:
            self._fitted = True
            screen = self.screen() or QGuiApplication.primaryScreen()
            if screen is not None:
                self.fit_to(screen.availableGeometry())
        self.close_button.setFocus(Qt.FocusReason.OtherFocusReason)
