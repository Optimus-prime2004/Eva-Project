"""Activity: what happened, never what was said. The history can be verified and deleted."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.widgets import PlainTextDelegate, button, full_height_figures, label, wrapped

COLUMNS = ("Time", "What happened", "Receipt", "Detail")
FITTED = (0, 2, 3)
# ResizeToContents leaves ~6 px of slack; at 125% scaling glyphs round wider and get elided.
CELL_SLACK = 28


class ActivityPage(QWidget):
    def __init__(self, controller: DesktopController) -> None:
        super().__init__()
        self._controller = controller
        self.verify_button = button("Verify history", name="Verify activity history")
        self.delete_button = button("Delete history", name="Delete activity history", kind="danger")
        self.verify_label = label("", role="small")
        self.verify_button.clicked.connect(self.verify)
        self.delete_button.clicked.connect(self._confirm_delete)

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(list(COLUMNS))
        self.table.setAccessibleName("Activity history")
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setShowGrid(False)
        self.table.setItemDelegate(PlainTextDelegate(self.table))
        full_height_figures(self.table)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for column in FITTED:
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)

        actions = QHBoxLayout()
        actions.addWidget(self.verify_button)
        actions.addWidget(self.delete_button)
        actions.addWidget(self.verify_label, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 24, 32, 24)
        layout.setSpacing(12)
        layout.addWidget(label("Activity", role="pageTitle"))
        layout.addWidget(
            wrapped(
                "Eva records what happened and when, never what was said. Each entry is "
                "chained to the one before it, so changes can be detected.",
                role="small",
            )
        )
        layout.addLayout(actions)
        layout.addWidget(self.table, 1)
        controller.activity_changed.connect(self.refresh)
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
        if result.ok:
            entries = "entry" if result.count == 1 else "entries"
            self.verify_label.setText(f"History verified: {result.count} {entries} intact.")
        else:
            self.verify_label.setText(
                f"History check failed at entry {(result.broken_at or 0) + 1}. "
                "The activity file was changed outside Eva."
            )

    def _confirm_delete(self) -> None:
        answer = QMessageBox.question(
            self,
            "Delete history",
            "Delete all activity history? Reminders are not affected. This cannot be undone.",
            QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Yes,
            QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Yes:
            removed = self._controller.delete_history()
            self.verify_label.setText(f"Deleted {removed} entries.")


def _when(ts: datetime, zone: ZoneInfo) -> str:
    local = ts.astimezone(zone)
    hour = local.hour % 12 or 12
    return f"{local.day} {local:%b}, {hour}:{local.minute:02d} {'AM' if local.hour < 12 else 'PM'}"
