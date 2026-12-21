"""Small widget helpers so every control gets a target size, an accessible name and plain text."""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QLabel,
    QLayout,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
)

from eva.desktop.ui.theme import FIGURES, TARGET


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


def rule() -> QWidget:
    """A 1 px divider. Not a QFrame line: under a style sheet those grow to 5 px."""
    line = QWidget()
    line.setProperty("rule", True)
    line.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    line.setFixedHeight(1)
    return line


def clear_layout(layout: QLayout) -> None:
    """Empty a layout now. Removed widgets are hidden at once: deleteLater alone leaves them
    painted over the new rows until the event loop gets round to deleting them."""
    while layout.count():
        item = layout.takeAt(0)
        if item is None:
            continue
        if (widget := item.widget()) is not None:
            widget.hide()
            widget.deleteLater()
        elif (child := item.layout()) is not None:
            clear_layout(child)
            child.deleteLater()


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


def full_height_figures(widget: QWidget) -> None:
    """Set the figure feature on the widget itself. Windows gives item views, headers and
    combo lists their own class fonts after the theme is applied, so they don't inherit it
    from the application font; an explicit setting reaches the widget and its children."""
    font = widget.font()
    font.setFeature(FIGURES, 1)
    widget.setFont(font)


def clock_text(seconds: int) -> str:
    seconds = max(0, seconds)
    return f"{seconds // 60}:{seconds % 60:02d}"


class PlainTextDelegate(QStyledItemDelegate):
    """Paints cell text with QPainter.drawText, as labels do. On Windows the item-view text
    path drops font features, so cells lost the full-height figures every label has."""

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        text, opt.text = opt.text, ""
        widget = opt.widget
        style = widget.style() if widget is not None else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, widget)
        rect = style.subElementRect(QStyle.SubElement.SE_ItemViewItemText, opt, widget)
        rect = rect.adjusted(4, 0, -4, 0)
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        role = opt.palette.ColorRole.HighlightedText if selected else opt.palette.ColorRole.Text
        painter.save()
        painter.setFont(opt.font)
        painter.setPen(opt.palette.color(role))
        elided = opt.fontMetrics.elidedText(text, Qt.TextElideMode.ElideRight, rect.width())
        flags = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        painter.drawText(rect, int(flags), elided)
        painter.restore()
