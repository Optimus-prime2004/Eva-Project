"""Confirmation before anything that deletes data. Cancel is the default; the most
destructive actions also need a typed word, so a stray Enter or click cannot delete."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from eva.desktop.ui.brand import app_icon
from eva.desktop.ui.widgets import IconLabel, button, label, wrapped


@dataclass(frozen=True)
class Confirmation:
    title: str
    text: str
    action: str  # the confirm button's words, e.g. "Delete history"
    typed_word: str | None = None


class ConfirmDialog(QDialog):
    def __init__(self, parent: QWidget | None, confirmation: Confirmation) -> None:
        super().__init__(parent)
        self._word = confirmation.typed_word
        self.setWindowTitle(confirmation.title)
        self.setWindowIcon(app_icon())
        self.setAccessibleName(confirmation.title)
        self.setModal(True)
        self.setMinimumWidth(440)

        heading = QHBoxLayout()
        heading.setSpacing(12)
        heading.addWidget(IconLabel("alert", role="error", size=22), 0, Qt.AlignmentFlag.AlignTop)
        title = wrapped(confirmation.title, role="heading")
        heading.addWidget(title, 1)

        self.cancel_button = button("Cancel", name="Cancel and keep everything")
        self.confirm_button = button(confirmation.action, kind="danger")
        self.cancel_button.setDefault(True)
        self.cancel_button.setAutoDefault(True)
        self.confirm_button.setAutoDefault(False)
        self.cancel_button.clicked.connect(self.reject)
        self.confirm_button.clicked.connect(self._confirm)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)
        layout.addLayout(heading)
        layout.addWidget(wrapped(confirmation.text, role="muted"))
        self.word_input = QLineEdit()
        self.word_input.setAccessibleName(f"Type {self._word} to confirm")
        if self._word:
            layout.addWidget(label(f'Type "{self._word}" to confirm.', role="small"))
            self.word_input.setPlaceholderText(self._word)
            self.word_input.textChanged.connect(self._sync)
            layout.addWidget(self.word_input)
        else:
            self.word_input.hide()
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.confirm_button)
        layout.addSpacing(4)
        layout.addLayout(buttons)
        self._sync()
        self.cancel_button.setFocus(Qt.FocusReason.OtherFocusReason)

    def _sync(self) -> None:
        ready = not self._word or self.word_input.text().strip().lower() == self._word
        self.confirm_button.setEnabled(ready)

    def _confirm(self) -> None:
        if self.confirm_button.isEnabled():
            self.accept()

    def showEvent(self, event: object) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)  # type: ignore[arg-type]
        self.cancel_button.setFocus(Qt.FocusReason.OtherFocusReason)


def ask_confirmation(parent: QWidget | None, confirmation: Confirmation) -> bool:
    dialog = ConfirmDialog(parent, confirmation)
    try:
        return dialog.exec() == QDialog.DialogCode.Accepted
    finally:
        dialog.deleteLater()
