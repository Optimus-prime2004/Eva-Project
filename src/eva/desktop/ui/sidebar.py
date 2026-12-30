"""The left sidebar: Eva's mark, a new conversation, the places, and quick ask.

Collapsed, it keeps only icons; every icon still has its name as tooltip and accessible name.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QPaintEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from eva.desktop.ui import theme
from eva.desktop.ui.brand import mark_pixmap, word_pixmap
from eva.desktop.ui.widgets import IconButton, ink, label

NAV = (
    ("home", "Home"),
    ("bell", "Reminders"),
    ("calendar", "Planner"),
    ("person", "Contacts"),
    ("bookmark", "Memory"),
    ("folder", "Workspaces"),
    ("activity", "Activity"),
    ("shield", "Privacy and security"),
    ("settings", "Settings"),
)
EXPANDED_WIDTH = 236
COLLAPSED_WIDTH = 68


class NavButton(IconButton):
    """A sidebar row. The current page also gets a bar at its edge, and says so to a screen
    reader, so it is never marked by colour alone."""

    def __init__(self, icon_name: str, name: str) -> None:
        super().__init__(icon_name, name, text=name, kind="nav", checked_role="accent_text")
        self.setCheckable(True)
        self.setAccessibleName(name)
        self.toggled.connect(self._mark)

    def _mark(self, current: bool) -> None:
        self.setAccessibleDescription("Current page" if current else "")

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        super().paintEvent(event)
        if not self.isChecked():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(ink("accent_text"))
        height = self.height() * 0.45
        painter.drawRoundedRect(QRectF(3, (self.height() - height) / 2, 3, height), 1.5, 1.5)
        painter.end()


class Sidebar(QWidget):
    navigate = Signal(int)
    new_conversation = Signal()
    quick_ask = Signal()
    collapse_toggled = Signal(bool)  # only for the owner's own clicks

    def __init__(self, shortcut: str) -> None:
        super().__init__()
        self.setObjectName("Sidebar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._collapsed = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 14, 12, 14)
        layout.setSpacing(4)

        brand = QHBoxLayout()
        brand.setContentsMargins(6, 0, 0, 0)
        brand.setSpacing(10)
        self.mark = QLabel()
        self.mark.setTextFormat(Qt.TextFormat.PlainText)
        self.mark.setFixedSize(28, 28)
        self.wordmark = QLabel()
        self.wordmark.setAccessibleName("Eva")
        self.toggle_button = IconButton("sidebar", "Collapse the sidebar")
        self.toggle_button.clicked.connect(self._toggle)
        brand.addWidget(self.mark)
        brand.addWidget(self.wordmark, 1)
        brand.addWidget(self.toggle_button)
        layout.addLayout(brand)
        layout.addSpacing(10)

        self.new_conversation_button = IconButton(
            "compose", "Start a new conversation", text="New conversation", kind="secondary"
        )
        self.new_conversation_button.setAccessibleName("New conversation")
        self.new_conversation_button.clicked.connect(self.new_conversation)
        layout.addWidget(self.new_conversation_button)
        layout.addSpacing(10)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._nav: list[QPushButton] = []
        self._names: list[str] = []
        places = QWidget()
        rows = QVBoxLayout(places)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(4)
        for index, (icon_name, name) in enumerate(NAV):
            item = NavButton(icon_name, name)
            item.clicked.connect(lambda _=False, i=index: self.navigate.emit(i))
            self._group.addButton(item, index)
            self._nav.append(item)
            self._names.append(name)
            rows.addWidget(item)
        rows.addStretch(1)
        self._nav[0].setChecked(True)
        self._places = QScrollArea()  # a short window scrolls them instead of squeezing them
        self._places.setWidgetResizable(True)
        self._places.setFrameShape(QFrame.Shape.NoFrame)
        self._places.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._places.setMinimumHeight(1)
        self._places.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._places.setWidget(places)
        layout.addWidget(self._places, 1)

        self.quick_ask_button = IconButton(
            "keyboard", f"Open quick ask ({shortcut})", text="Quick ask", kind="nav"
        )
        self.quick_ask_button.setAccessibleName("Open quick ask")
        self.quick_ask_button.clicked.connect(self.quick_ask)
        self.shortcut_label = label(shortcut, role="caption")
        self.shortcut_label.setContentsMargins(14, 0, 0, 0)
        layout.addWidget(self.quick_ask_button)
        layout.addWidget(self.shortcut_label)

        self._paint_mark()
        manager = theme.ThemeManager.instance()
        if manager is not None:
            manager.changed.connect(self._paint_mark)
        self._apply_width()

    def nav_buttons(self) -> list[QPushButton]:
        return list(self._nav)

    def set_current(self, index: int) -> None:
        self._nav[index].setChecked(True)
        self._places.ensureWidgetVisible(self._nav[index], 0, 4)

    def is_collapsed(self) -> bool:
        return self._collapsed

    def set_collapsed(self, collapsed: bool) -> None:
        if collapsed == self._collapsed:
            return
        self._collapsed = collapsed
        self._apply_width()

    def set_shortcut(self, shortcut: str) -> None:
        self.shortcut_label.setText(shortcut)
        self.quick_ask_button.setToolTip(f"Open quick ask ({shortcut})")

    def _toggle(self) -> None:
        self.set_collapsed(not self._collapsed)
        self.collapse_toggled.emit(self._collapsed)

    def _apply_width(self) -> None:
        collapsed = self._collapsed
        self.setFixedWidth(COLLAPSED_WIDTH if collapsed else EXPANDED_WIDTH)
        self.wordmark.setVisible(not collapsed)
        self.mark.setVisible(not collapsed)
        self.shortcut_label.setVisible(not collapsed)
        for item, name in zip(self._nav, self._names, strict=True):
            item.setText("" if collapsed else name)
        self.new_conversation_button.setText("" if collapsed else "New conversation")
        self.quick_ask_button.setText("" if collapsed else "Quick ask")
        self.toggle_button.set_icon_name("chevron_right" if collapsed else "sidebar")
        self.toggle_button.setToolTip("Expand the sidebar" if collapsed else "Collapse the sidebar")
        self.toggle_button.setAccessibleName(self.toggle_button.toolTip())

    def _paint_mark(self) -> None:
        ratio = self.devicePixelRatioF() or 1.0
        self.mark.setPixmap(mark_pixmap(28, dpr=ratio))
        self.wordmark.setPixmap(word_pixmap(15, dpr=ratio))
