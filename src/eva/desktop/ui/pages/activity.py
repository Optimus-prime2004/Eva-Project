"""Activity: what happened, never what was said. The history can be verified and deleted."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.dialogs import Confirmation, ask_confirmation
from eva.desktop.ui.pages.layout import PAGE_WIDTH
from eva.desktop.ui.widgets import (
    EmptyState,
    IconButton,
    PlainTextDelegate,
    full_height_figures,
    label,
    wrapped,
)

COLUMNS = ("Time", "What happened", "Receipt", "Detail")
FITTED = (0, 2, 3)
# ResizeToContents leaves ~6 px of slack; at 125% scaling glyphs round wider and get elided.
CELL_SLACK = 28
INTRO = (
    "Eva records what happened and when, never what was said. Each entry is chained to the "
    "one before it, so a change made outside Eva can be detected."
)
EMPTY = (
    "No activity yet",
    "When Eva creates, cancels or shows a reminder, or you pause or lock it, a line appears here.",
)
SETUP = (
    "Set up Windows Hello first",
    "Eva shows its history once it can check that it is you. It is already being kept.",
)
LOCKED_TEXT = "Unlock Eva to see or change its history."
DELETE = Confirmation(
    "Delete activity history?",
    "Every activity entry on this PC is removed. Reminders are not affected. "
    "This cannot be undone.",
    "Delete history",
)


class ActivityPage(QWidget):
    def __init__(self, controller: DesktopController) -> None:
        super().__init__()
        self._controller = controller
        self.ask: Callable[[Confirmation], bool] = lambda c: ask_confirmation(self, c)
        self.verify_button = IconButton(
            "shield_check", "Verify activity history", text="Verify history", kind="secondary"
        )
        self.verify_button.setAccessibleName("Verify activity history")
        self.delete_button = IconButton(
            "trash", "Delete activity history", text="Delete history", kind="danger", role="error"
        )
        self.delete_button.setAccessibleName("Delete activity history")
        self.verify_label = label("", role="small")
        self.verify_label.setAccessibleDescription("Verification result")
        self.verify_button.clicked.connect(self.verify)
        self.delete_button.clicked.connect(self._confirm_delete)

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(list(COLUMNS))
        self.table.setAccessibleName("Activity history")
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setShowGrid(False)
        self.table.setItemDelegate(PlainTextDelegate(self.table))
        full_height_figures(self.table)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        for column in FITTED:
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
        self.empty = EmptyState("activity", *EMPTY)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addWidget(self.verify_button)
        actions.addWidget(self.delete_button)
        actions.addSpacing(8)
        actions.addWidget(self.verify_label, 1)

        # The table scrolls itself, so the page is a centred column without a scroll area,
        # as wide as every other page's.
        body = QWidget()
        body.setMaximumWidth(PAGE_WIDTH)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(32, 24, 32, 24)
        layout.setSpacing(14)
        layout.addWidget(wrapped(INTRO, role="muted"))
        layout.addLayout(actions)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.empty, 1)
        centred = QHBoxLayout(self)
        centred.setContentsMargins(0, 0, 0, 0)
        centred.addStretch(1)
        centred.addWidget(body, 100)
        centred.addStretch(1)
        controller.activity_changed.connect(self.refresh)
        controller.identity_changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        entries = self._controller.activity()
        zone = ZoneInfo(self._controller.core.zone)
        self.table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            detail = entry.error_code or ""
            values = (_when(entry.ts, zone), entry.summary, entry.receipt_id or "", detail)
            for column, value in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(value))
        self.table.setVisible(bool(entries))
        title, body = SETUP if self._controller.needs_setup else EMPTY
        self.empty.title_label.setText(title)
        self.empty.body_label.setText(body)
        self.empty.setVisible(not entries)
        self.delete_button.setEnabled(bool(entries))
        self.verify_button.setEnabled(not self._controller.needs_setup)
        self._fit_columns()

    def _fit_columns(self) -> None:
        self.table.ensurePolished()
        metrics = self.table.fontMetrics()
        for column in FITTED:
            texts = [COLUMNS[column]]
            for row in range(self.table.rowCount()):
                item = self.table.item(row, column)
                if item is not None:
                    texts.append(item.text())
            width = max(metrics.horizontalAdvance(text) for text in texts) + CELL_SLACK
            self.table.setColumnWidth(column, width)

    def verify(self) -> None:
        result = self._controller.verify_history()
        if result is None:
            self.verify_label.setText(LOCKED_TEXT)
            self.verify_label.setProperty("tone", None)
        elif result.ok:
            entries = "entry" if result.count == 1 else "entries"
            self.verify_label.setText(f"History verified: {result.count} {entries} intact.")
            self.verify_label.setProperty("tone", "success")
        else:
            self.verify_label.setText(
                f"History check failed at entry {(result.broken_at or 0) + 1}. "
                "The activity file was changed outside Eva."
            )
            self.verify_label.setProperty("tone", "error")
        self.verify_label.style().unpolish(self.verify_label)
        self.verify_label.style().polish(self.verify_label)

    def _confirm_delete(self) -> None:
        if not self.ask(DELETE):
            return
        self.verify_label.setProperty("tone", None)
        self._controller.delete_history(self._deleted)

    def _deleted(self, removed: int | None, problem: str) -> None:
        if removed is None:
            self.verify_label.setText(LOCKED_TEXT if self._controller.locked else problem)
            return
        self.verify_label.setText(f"Deleted {removed} {'entry' if removed == 1 else 'entries'}.")


def _when(ts: datetime, zone: ZoneInfo) -> str:
    if ts.year == 9999:  # an entry that can't be read has no time either
        return "Unknown"
    local = ts.astimezone(zone)
    hour = local.hour % 12 or 12
    return f"{local.day} {local:%b}, {hour}:{local.minute:02d} {'AM' if local.hour < 12 else 'PM'}"
