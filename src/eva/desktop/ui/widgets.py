"""Eva's reusable controls. Every control gets a 40 px target, an accessible name, plain text
and a visible focus ring; custom-painted ones repaint when the theme changes."""

from __future__ import annotations

from collections.abc import Sequence
from typing import ClassVar

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QButtonGroup,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLayout,
    QMenu,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)

from eva.desktop.ui import theme
from eva.desktop.ui.icons import icon
from eva.desktop.ui.theme import FIGURES, TARGET
from eva.desktop.ui.tokens import Tokens


def _on_theme_change(slot: object) -> None:
    manager = theme.ThemeManager.instance()
    if manager is not None:
        manager.changed.connect(slot)


def tone_colour(tokens: Tokens, role: str) -> str:
    colour = getattr(tokens, role)
    if not isinstance(colour, str):
        raise TypeError(f"{role} is not a colour token")
    return colour


def button(text: str, *, name: str | None = None, kind: str | None = None) -> QPushButton:
    widget = QPushButton(text)
    widget.setAccessibleName(name or text)
    widget.setMinimumHeight(TARGET)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if kind:
        widget.setProperty("kind", kind)
    return widget


class IconButton(QPushButton):
    """A button with a theme-coloured icon, with or without text. ``role`` names the token the
    icon takes; a checked button shows its icon in ``checked_role``."""

    def __init__(
        self,
        name: str,
        tooltip: str,
        *,
        text: str = "",
        kind: str = "icon",
        role: str = "text_muted",
        checked_role: str | None = None,
        icon_size: int = 20,
    ) -> None:
        super().__init__(text)
        self._icon_name = name
        self._role = role
        self._checked_role = checked_role
        self.setProperty("kind", kind)
        self.setToolTip(tooltip)
        self.setAccessibleName(text or tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setIconSize(QSize(icon_size, icon_size))
        self.setMinimumHeight(TARGET)
        if not text:
            self.setFixedSize(TARGET, TARGET)
        self._retint()
        _on_theme_change(self._retint)

    def set_icon_name(self, name: str, role: str | None = None) -> None:
        self._icon_name = name
        self._role = role or self._role
        self._retint()

    def _retint(self) -> None:
        tokens = theme.active_tokens()
        shape = icon(self._icon_name, tone_colour(tokens, self._role))
        if self._checked_role:
            from PySide6.QtGui import QIcon

            on = icon(self._icon_name, tone_colour(tokens, self._checked_role))
            for size in (16, 20, 24, 32, 40):
                shape.addPixmap(on.pixmap(size, size), QIcon.Mode.Normal, QIcon.State.On)
        self.setIcon(shape)


class IconLabel(QLabel):
    """A decorative icon in a label; screen readers skip it (the text beside it speaks)."""

    def __init__(self, name: str, *, role: str = "text_muted", size: int = 20) -> None:
        super().__init__()
        self._icon_name, self._role, self._px = name, role, size
        self.setFixedSize(size, size)
        self.setAccessibleName("")
        self._retint()
        _on_theme_change(self._retint)

    def set_icon(self, name: str, role: str | None = None) -> None:
        self._icon_name = name
        self._role = role or self._role
        self._retint()

    def _retint(self) -> None:
        colour = tone_colour(theme.active_tokens(), self._role)
        ratio = self.devicePixelRatioF() or 1.0
        self.setPixmap(icon(self._icon_name, colour).pixmap(QSize(self._px, self._px), ratio))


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


def panel() -> QFrame:
    frame = QFrame()
    frame.setProperty("panel", True)
    return frame


card = panel  # E0 name


class Panel(QFrame):
    """A raised group of rows separated by hairlines, like a section of Windows Settings."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("panel", True)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)

    def add_row(self, widget: QWidget) -> QWidget:
        if self._layout.count():
            self._layout.addWidget(rule())
        self._layout.addWidget(widget)
        return widget


class SettingRow(QWidget):
    """A title and an explanation on the left, the control on the right."""

    def __init__(self, title: str, detail: str = "", control: QWidget | None = None) -> None:
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 12, 16, 12)
        row.setSpacing(16)
        text = QVBoxLayout()
        text.setSpacing(2)
        self.title_label = wrapped(title)
        text.addWidget(self.title_label)
        self.detail_label = wrapped(detail, role="small")
        self.detail_label.setVisible(bool(detail))
        text.addWidget(self.detail_label)
        row.addLayout(text, 1)
        if control is not None:
            row.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
            if not control.accessibleName():
                control.setAccessibleName(title)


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


def shadow(widget: QWidget, *, blur: int = 36, offset: int = 10) -> None:
    """A soft shadow under a floating surface, coloured by the theme."""
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, offset)

    def tint() -> None:
        effect.setColor(QColor(theme.active_tokens().shadow))

    tint()
    _on_theme_change(tint)
    widget.setGraphicsEffect(effect)


def popup_menu(parent: QWidget) -> QMenu:
    menu = QMenu(parent)
    menu.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
    menu.setWindowFlag(Qt.WindowType.NoDropShadowWindowHint, True)
    menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
    return menu


class Toggle(QAbstractButton):
    """An on/off switch. Space toggles it; the label is its accessible name."""

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setAccessibleName(text)
        self.setToolTip(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedSize(52, TARGET)
        _on_theme_change(self.update)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(52, TARGET)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        t = theme.active_tokens()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QRectF(5, (self.height() - 24) / 2, 42, 24)
        on, enabled = self.isChecked(), self.isEnabled()
        if self.hasFocus():
            painter.setPen(QPen(QColor(t.focus), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(track.adjusted(-3, -3, 3, 3), 15, 15)
        if on:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(t.accent_strong if enabled else t.text_faint))
        else:
            painter.setPen(QPen(QColor(t.control_border if enabled else t.text_faint), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(track.adjusted(0.75, 0.75, -0.75, -0.75), 11.25, 11.25)
        knob = 16 if on else 12
        x = track.right() - 4 - knob if on else track.left() + 6
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(t.on_accent if on else t.text_muted))
        painter.drawEllipse(QRectF(x, track.center().y() - knob / 2, knob, knob))
        painter.end()


class SegmentedControl(QFrame):
    """Pick one of a few options. ``selected`` fires only for the owner's own choice."""

    selected = Signal(str)

    def __init__(
        self, options: Sequence[tuple[str, str]], *, icons: dict[str, str] | None = None
    ) -> None:
        super().__init__()
        self.setProperty("segmented", True)
        row = QHBoxLayout(self)
        row.setContentsMargins(3, 3, 3, 3)
        row.setSpacing(2)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: dict[str, QPushButton] = {}
        for value, text in options:
            if icons and value in icons:
                widget: QPushButton = IconButton(
                    icons[value], text, text=text, kind="segment", checked_role="text"
                )
                widget.setFixedSize(QSize(16777215, TARGET - 8))
                widget.setMinimumWidth(0)
            else:
                widget = QPushButton(text)
                widget.setAccessibleName(text)
                widget.setCursor(Qt.CursorShape.PointingHandCursor)
            widget.setProperty("segment", True)
            widget.setCheckable(True)
            widget.setMinimumHeight(TARGET - 8)
            widget.clicked.connect(lambda _=False, v=value: self.selected.emit(v))
            self._group.addButton(widget)
            self._buttons[value] = widget
            row.addWidget(widget)

    def button(self, value: str) -> QPushButton:
        return self._buttons[value]

    def value(self) -> str | None:
        for value, widget in self._buttons.items():
            if widget.isChecked():
                return value
        return None

    def set_value(self, value: str) -> None:
        if value in self._buttons:
            self._buttons[value].setChecked(True)


class Chip(QFrame):
    """A small status pill: an icon and a few words, with a tooltip that explains."""

    def __init__(self, icon_name: str, text: str, tooltip: str, *, role: str = "cyan_text") -> None:
        super().__init__()
        self.setProperty("chip", True)
        self.setToolTip(tooltip)
        self.setAccessibleName(f"{text}. {tooltip}")
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 3, 10, 3)
        row.setSpacing(6)
        self.icon = IconLabel(icon_name, role=role, size=14)
        row.addWidget(self.icon)
        self.text_label = label(text)
        row.addWidget(self.text_label)
        self.setFixedHeight(28)

    def set_compact(self, compact: bool) -> None:
        self.text_label.setVisible(not compact)


class Banner(QFrame):
    """A full-width notice: info, warning, error or success, with optional actions."""

    _ICONS: ClassVar = {"info": "info", "warning": "alert", "error": "alert", "success": "check"}
    _ROLES: ClassVar = {
        "info": "accent_text",
        "warning": "warning",
        "error": "error",
        "success": "success",
    }

    def __init__(self, tone: str, text: str = "", *, title: str = "") -> None:
        super().__init__()
        self.setProperty("banner", tone)
        self.setAccessibleName(title or text)
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 10, 10, 10)
        row.setSpacing(12)
        self.icon = IconLabel(self._ICONS[tone], role=self._ROLES[tone], size=18)
        row.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        text_box = QVBoxLayout()
        text_box.setSpacing(2)
        self.title_label = wrapped(title, tone=tone if tone != "info" else "accent")
        self.title_label.setStyleSheet("font-weight: 600;")
        self.title_label.setVisible(bool(title))
        text_box.addWidget(self.title_label)
        self.text_label = wrapped(text)
        text_box.addWidget(self.text_label)
        row.addLayout(text_box, 1)
        self.action_row = QHBoxLayout()
        self.action_row.setSpacing(8)
        row.addLayout(self.action_row)

    def add_action(self, widget: QPushButton) -> QPushButton:
        self.action_row.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)
        return widget

    def set_text(self, text: str) -> None:
        self.text_label.setText(text)


class EmptyState(QWidget):
    """What a page shows before it has anything: an icon, a line, and what to do next."""

    def __init__(self, icon_name: str, title: str, body: str) -> None:
        super().__init__()
        box = QVBoxLayout(self)
        box.setContentsMargins(24, 32, 24, 32)
        box.setSpacing(8)
        box.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.icon = IconLabel(icon_name, role="accent_text", size=32)
        box.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignHCenter)
        box.addSpacing(4)
        self.title_label = wrapped(title, role="heading")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        box.addWidget(self.title_label)
        self.body_label = wrapped(body, role="muted")
        self.body_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.body_label.setMaximumWidth(420)
        box.addWidget(self.body_label, 0, Qt.AlignmentFlag.AlignHCenter)
        self.action_row = QHBoxLayout()
        self.action_row.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        box.addSpacing(8)
        box.addLayout(self.action_row)

    def add_action(self, widget: QPushButton) -> QPushButton:
        self.action_row.addWidget(widget)
        return widget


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
