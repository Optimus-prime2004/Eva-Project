"""Approvals inbox: every request waiting for a decision, with its expiry."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from eva.core.application import RequestView
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.widgets import button, card, clock_text, label, wrapped

EMPTY_TEXT = "Nothing is waiting for your approval."


class ApprovalsPage(QWidget):
    def __init__(self, controller: DesktopController, on_review: Callable[[str], None]) -> None:
        super().__init__()
        self._controller = controller
        self._on_review = on_review
        self._ids: list[str] = []
        self._countdowns: dict[str, QLabel] = {}

        self._list = QWidget()
        self._rows = QVBoxLayout(self._list)
        self._rows.setContentsMargins(0, 0, 8, 0)
        self._rows.setSpacing(12)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self._list)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 24, 32, 24)
        layout.setSpacing(12)
        layout.addWidget(label("Approvals", pageTitle=True))
        layout.addWidget(
            wrapped("Each request runs only if you approve it in its approval window.", muted=True)
        )
        layout.addWidget(scroll, 1)

        controller.approvals_changed.connect(self.refresh)
        controller.ticked.connect(self._tick)
        self.refresh()

    def refresh(self) -> None:
        views = self._controller.pending()
        if [v.id for v in views] == self._ids:
            self._update_countdowns(views)
            return
        while self._rows.count():
            item = self._rows.takeAt(0)
            if item is not None and (widget := item.widget()) is not None:
                widget.deleteLater()
        self._countdowns.clear()
        self._ids = [v.id for v in views]
        if not views:
            self._rows.addWidget(label(EMPTY_TEXT, muted=True))
        for view in views:
            self._rows.addWidget(self._card(view))
        self._rows.addStretch(1)

    def _tick(self) -> None:
        if self._ids:
            self.refresh()

    def _update_countdowns(self, views: list[RequestView]) -> None:
        for view in views:
            countdown = self._countdowns.get(view.id)
            if countdown is not None:
                countdown.setText(f"Expires in {clock_text(view.seconds_left)}")

    def _card(self, view: RequestView) -> QWidget:
        frame = card()
        grid = QGridLayout()
        grid.setHorizontalSpacing(20)
        rows = [r for r in view.rows if r[0] in ("Reminder", "When", "Effect", "Requested from")]
        for index, (name, value) in enumerate(rows):
            grid.addWidget(label(name, muted=True), index, 0)
            grid.addWidget(wrapped(value), index, 1)
        countdown = label(f"Expires in {clock_text(view.seconds_left)}", muted=True)
        self._countdowns[view.id] = countdown
        review = button("Review", name=f"Review request {view.display_id}", kind="primary")
        review.clicked.connect(lambda _=False, rid=view.id: self._on_review(rid))
        footer = QHBoxLayout()
        footer.addWidget(countdown, 1)
        footer.addWidget(label(view.display_id, mono=True))
        footer.addWidget(review)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)
        layout.addWidget(label(view.title, section=True))
        layout.addLayout(grid)
        layout.addLayout(footer)
        return frame
