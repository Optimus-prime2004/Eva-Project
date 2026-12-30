"""Eva's reusable controls. Every control gets a 40 px target, an accessible name, plain text
and a visible focus ring; custom-painted ones repaint when the theme changes."""

from __future__ import annotations

import html
import math
import re
from collections.abc import Callable, Sequence
from typing import ClassVar

from PySide6.QtCore import (
    QEvent,
    QMargins,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QPainter,
    QPaintEvent,
    QPalette,
    QPen,
    QPixmap,
    QTextLayout,
    QTextOption,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractScrollArea,
    QApplication,
    QButtonGroup,
    QFrame,
    QGraphicsBlurEffect,
    QGraphicsScene,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLayoutItem,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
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


class _ThemeHook(QObject):
    """Runs ``slot`` when the theme changes, for as long as ``owner`` exists. The theme manager
    outlives every window; a hook owned by the widget is disconnected when Qt deletes it."""

    def __init__(self, owner: QObject, slot: Callable[[], None]) -> None:
        super().__init__(owner)
        self._slot = slot
        manager = theme.ThemeManager.instance()
        if manager is not None:
            manager.changed.connect(self._fire)

    def _fire(self) -> None:
        self._slot()


def on_theme_change(owner: QObject, slot: Callable[[], None]) -> None:
    _ThemeHook(owner, slot)


def tone_colour(tokens: Tokens, role: str) -> str:
    colour = getattr(tokens, role)
    if not isinstance(colour, str):
        raise TypeError(f"{role} is not a colour token")
    return colour


# Under Windows high contrast a custom-painted part takes the system colour that plays the
# same part: accents become the selection colour, everything else the window text.
_SYSTEM_ROLES = {
    "accent": QPalette.ColorRole.Highlight,
    "accent_text": QPalette.ColorRole.Highlight,
    "accent_strong": QPalette.ColorRole.Highlight,
    "accent_hover": QPalette.ColorRole.Highlight,
    "cyan": QPalette.ColorRole.Highlight,
    "cyan_text": QPalette.ColorRole.Highlight,
    "focus": QPalette.ColorRole.Highlight,
    "on_accent": QPalette.ColorRole.HighlightedText,
}


class CodeView(QPlainTextEdit):
    """Code to read, tall enough for ``lines`` of it: a scroll bar means that there are more."""

    def __init__(self, text: str, lines: int, name: str) -> None:
        super().__init__(text)
        self._lines = lines
        self.setReadOnly(True)
        self.setProperty("role", "codeView")
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setTabChangesFocus(True)
        self.setAccessibleName(name)
        self._fit()

    def event(self, event: QEvent) -> bool:
        done = super().event(event)
        # Its font and frame are only known once the style sheet has reached it.
        if event.type() in (QEvent.Type.Polish, QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._fit()
        return done

    def _fit(self) -> None:
        inside = self.contentsMargins()
        around = inside.top() + inside.bottom() + 2 * self.document().documentMargin()
        bar = self.horizontalScrollBar().sizeHint().height()
        height = math.ceil(self._lines * self.fontMetrics().lineSpacing() + around + bar) + 4
        if height != self.maximumHeight():
            self.setFixedHeight(height)


def ink(role: str) -> QColor:
    """The colour for token ``role`` in custom painting: the theme's, or the system's under
    Windows high contrast."""
    if not theme.high_contrast_active():
        return QColor(tone_colour(theme.active_tokens(), role))
    palette = QApplication.palette()
    if role == "text_faint":
        return palette.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText)
    return palette.color(_SYSTEM_ROLES.get(role, QPalette.ColorRole.WindowText))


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
        # Qt leaves 4 px between icon and text; a wider icon box, with the icon centred in it,
        # gives the pair room.
        self.setIconSize(QSize(icon_size + (8 if text else 0), icon_size))
        self.setMinimumHeight(TARGET)
        if not text:
            self.setFixedSize(TARGET, TARGET)
        self._retint()
        on_theme_change(self, self._retint)

    def set_icon_name(self, name: str, role: str | None = None) -> None:
        self._icon_name = name
        self._role = role or self._role
        self._retint()

    def _retint(self) -> None:
        # Disabled, every button's icon takes the theme's faint text colour: a white icon on a
        # primary button would vanish on the light theme's white disabled background.
        shape = icon(self._icon_name, ink(self._role), disabled=ink("text_faint"))
        if self._checked_role:
            from PySide6.QtGui import QIcon

            on = icon(self._icon_name, ink(self._checked_role))
            for size in (16, 20, 24, 32, 40):
                shape.addPixmap(on.pixmap(size, size), QIcon.Mode.Normal, QIcon.State.On)
        self.setIcon(shape)


class IconLabel(QLabel):
    """A decorative icon in a label; screen readers skip it (the text beside it speaks)."""

    def __init__(self, name: str, *, role: str = "text_muted", size: int = 20) -> None:
        super().__init__()
        self._icon_name, self._role, self._px = name, role, size
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setFixedSize(size, size)
        self.setAccessibleName("")
        self._retint()
        on_theme_change(self, self._retint)

    def set_icon(self, name: str, role: str | None = None) -> None:
        self._icon_name = name
        self._role = role or self._role
        self._retint()

    def _retint(self) -> None:
        ratio = self.devicePixelRatioF() or 1.0
        shape = icon(self._icon_name, ink(self._role))
        self.setPixmap(shape.pixmap(QSize(self._px, self._px), ratio))


class PathField(QLineEdit):
    """A file path shown whole. A label can't wrap a path (it has no spaces) and would cut it
    off; this read-only field scrolls instead, and selecting it copies the real path."""

    def __init__(self, path: str) -> None:
        super().__init__(path)
        self.setReadOnly(True)
        self.setFrame(False)
        self.setProperty("role", "path")
        self.setToolTip(path)
        self.setCursorPosition(0)  # show where the path starts

    WIDEST = 360  # beyond this the path scrolls, so the row's description keeps its room

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        width = self.fontMetrics().horizontalAdvance(self.text()) + 16
        return QSize(min(width, self.WIDEST), super().sizeHint().height())

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(120, super().minimumSizeHint().height())


def label(text: str = "", **properties: object) -> QLabel:
    """A label that never interprets markup."""
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    for key, value in properties.items():
        widget.setProperty(key, value)
    return widget


BREAK_WIDTH = 240  # px: a word wider than this (a link, say) may be broken to fit


class WrappedLabel(QLabel):
    """Word-wrapped plain text that also breaks a word too long for its line. A plain QLabel
    lets such a word run past the edge, unseen: in the approval window that would hide part of
    what is being approved. Nothing is added to the text itself."""

    def __init__(self, text: str = "") -> None:
        super().__init__(text)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self._measured: tuple[str, QFont, int, int] | None = None

    def _longest_word(self) -> int:
        """Asked for many times while a window is laid out, so it's measured once per text."""
        self.ensurePolished()  # the style sheet sets the font: measure with it, not before it
        text, font, dpi = self.text(), self.font(), self.logicalDpiX()
        if self._measured is None or self._measured[:3] != (text, font, dpi):
            metrics = self.fontMetrics()
            widest = max(
                (metrics.horizontalAdvance(w) for w in re.split(r"[ \t\n]+", text)), default=0
            )
            self._measured = text, font, dpi, widest
        return self._measured[3]

    def _lay_out(self, width: int) -> tuple[list[QTextLayout], float]:
        """One layout per line of the text, placed one below another, and their full height."""
        option = QTextOption(self.alignment())
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        layouts, y = [], 0.0
        for part in self.text().split("\n"):
            layout = QTextLayout(part, self.font())
            layout.setTextOption(option)
            layout.beginLayout()
            while (line := layout.createLine()).isValid():
                line.setLineWidth(max(1, width))
                line.setPosition(QPointF(0, y))
                y += line.height()
            layout.endLayout()
            layouts.append(layout)
        return layouts, y

    def _side_margins(self) -> tuple[int, int]:
        edges, inner = self.contentsMargins(), 2 * self.margin()
        return edges.left() + edges.right() + inner, edges.top() + edges.bottom() + inner

    def heightForWidth(self, width: int) -> int:  # noqa: N802 - Qt override
        across, down = self._side_margins()
        if self._longest_word() <= width - across:
            return super().heightForWidth(width)
        return math.ceil(self._lay_out(width - across)[1]) + down

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt override
        hint = super().minimumSizeHint()
        return QSize(min(hint.width(), BREAK_WIDTH), hint.height())

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        hint = super().sizeHint()
        if self._longest_word() <= BREAK_WIDTH:
            return hint
        width = min(hint.width(), 2 * BREAK_WIDTH)
        return QSize(width, self.heightForWidth(width))

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        area = self.contentsRect().marginsRemoved(QMargins(*(self.margin(),) * 4))
        if self._longest_word() <= area.width():
            super().paintEvent(event)
            return
        painter = QPainter(self)
        self.drawFrame(painter)
        painter.setPen(self.palette().color(self.foregroundRole()))
        for layout in self._lay_out(area.width())[0]:
            layout.draw(painter, QPointF(area.topLeft()))
        painter.end()


def plain_tooltip(text: str) -> str:
    """Qt reads a tooltip that looks like HTML as HTML, and would then load the images it
    names, even from another computer. Escaped, any text shows as it is, and long text wraps."""
    if not text:
        return ""
    return f"<div style='white-space: pre-wrap'>{html.escape(text)}</div>"


class ElidedLabel(QLabel):
    """One line that ends in "…" when it has no room; the tooltip holds all of it."""

    def __init__(self, text: str = "") -> None:
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setText(text)

    def setText(self, text: str) -> None:  # noqa: N802 - Qt override
        super().setText(text)
        self.setToolTip(plain_tooltip(text))
        self.setAccessibleDescription(text)  # or screen readers get the tooltip's markup

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(self.fontMetrics().horizontalAdvance("…") * 3, super().sizeHint().height())

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        area = self.contentsRect()
        text = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, area.width())
        painter = QPainter(self)
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.drawText(area, int(self.alignment() | Qt.AlignmentFlag.AlignVCenter), text)
        painter.end()


def wrapped(text: str = "", **properties: object) -> QLabel:
    widget = WrappedLabel(text)
    for key, value in properties.items():
        widget.setProperty(key, value)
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

    def add_row[W: QWidget](self, widget: W) -> W:
        if self._layout.count():
            self._layout.addWidget(rule())
        self._layout.addWidget(widget)
        return widget

    def add_part(self, widget: QWidget) -> None:
        """Rows that come and go together, with their own lines between them."""
        self._layout.addWidget(widget)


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
        if not detail:  # hide() only: showing a widget before it has a parent makes it a
            self.detail_label.hide()  # window of its own, which flashes on the desktop
        text.addWidget(self.detail_label)
        row.addLayout(text, 1)
        if control is not None:
            row.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
            if isinstance(control, QLabel):  # a name would replace what the label says
                control.setAccessibleDescription(title)
            elif not control.accessibleName():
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


_SHADOW_CACHE: dict[tuple[int, int, int, int, int, int], QPixmap] = {}
_SHADOW_CACHE_SIZE = 24
_shadow_count = 0


def shadow_images_made() -> int:
    """How many shadow images have been blurred so far (a test hook for the cache)."""
    return _shadow_count


def _shadow_image(size: QSize, radius: int, blur: int, colour: QColor, ratio: float) -> QPixmap:
    """A soft shadow for a rounded rectangle of ``size``, padded by ``blur`` on every side.
    Blurred once per size, colour and scale, then reused."""
    global _shadow_count  # the module-level cache counts what it makes
    key = (size.width(), size.height(), radius, blur, colour.rgba(), round(ratio * 100))
    cached = _SHADOW_CACHE.get(key)
    if cached is not None:
        return cached
    pad = round(blur * ratio)
    width, height = round(size.width() * ratio), round(size.height() * ratio)
    shape = QPixmap(width + 2 * pad, height + 2 * pad)
    shape.fill(Qt.GlobalColor.transparent)
    painter = QPainter(shape)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(colour)
    painter.drawRoundedRect(QRectF(pad, pad, width, height), radius * ratio, radius * ratio)
    painter.end()
    scene = QGraphicsScene()
    item = scene.addPixmap(shape)
    blur_effect = QGraphicsBlurEffect()
    blur_effect.setBlurRadius(blur * ratio)
    blur_effect.setBlurHints(QGraphicsBlurEffect.BlurHint.QualityHint)
    item.setGraphicsEffect(blur_effect)
    image = QPixmap(shape.size())
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    scene.render(painter, QRectF(image.rect()), QRectF(shape.rect()))
    painter.end()
    image.setDevicePixelRatio(ratio)
    if len(_SHADOW_CACHE) >= _SHADOW_CACHE_SIZE:
        _SHADOW_CACHE.pop(next(iter(_SHADOW_CACHE)))
    _SHADOW_CACHE[key] = image
    _shadow_count += 1
    return image


class _ShadowUnderlay(QWidget):
    """Sits just under a surface, in the same parent, and paints its shadow from the cache.

    Not a QGraphicsDropShadowEffect: an effect re-blurs the whole surface whenever anything
    inside it repaints, so a blinking caret kept a core about 1 % busy while Eva sat idle.
    """

    def __init__(self, target: QWidget, blur: int, offset: int) -> None:
        super().__init__(target.parentWidget())
        self._target = target
        self._blur = blur
        self._offset = offset
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.hide()
        target.installEventFilter(self)
        target.destroyed.connect(self.deleteLater)
        on_theme_change(self, self._restyled)
        self._follow()

    def _restyled(self) -> None:
        self._follow()  # high contrast hides it
        self.update()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt override
        if watched is self._target:
            if event.type() == QEvent.Type.ParentChange:
                self.setParent(self._target.parentWidget())
                self._follow()
            elif event.type() in (
                QEvent.Type.Move,
                QEvent.Type.Resize,
                QEvent.Type.Show,
                QEvent.Type.Hide,
                QEvent.Type.ZOrderChange,
            ):
                self._follow()
        return False

    def _follow(self) -> None:
        target, parent = self._target, self.parentWidget()
        if parent is None:  # never a window of its own
            self.hide()
            return
        pad = self._blur
        self.setGeometry(target.geometry().adjusted(-pad, -pad, pad, pad))
        # Windows high contrast draws no depth: surfaces keep their system borders instead.
        self.setVisible(target.isVisibleTo(parent) and not theme.high_contrast_active())
        self.stackUnder(target)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        tokens = theme.active_tokens()
        image = _shadow_image(
            self._target.size(),
            tokens.radius.large,
            self._blur,
            QColor(tokens.shadow),
            self.devicePixelRatioF(),
        )
        painter = QPainter(self)
        painter.drawPixmap(QPoint(0, self._offset), image)
        painter.end()


def shadow(widget: QWidget, *, blur: int = 36, offset: int = 10) -> None:
    """A soft shadow under a floating surface, coloured by the theme. It joins the surface's
    parent when the surface is placed, and follows it as it moves, resizes, shows and hides."""
    widget.setProperty("shadowUnderlay", _ShadowUnderlay(widget, blur, offset))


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
        on_theme_change(self, self.update)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(52, TARGET)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QRectF(5, (self.height() - 24) / 2, 42, 24)
        on, enabled = self.isChecked(), self.isEnabled()
        if self.hasFocus():
            painter.setPen(QPen(ink("focus"), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(track.adjusted(-3, -3, 3, 3), 15, 15)
        if on:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(ink("accent_strong" if enabled else "text_faint"))
        else:
            painter.setPen(QPen(ink("control_border" if enabled else "text_faint"), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(track.adjusted(0.75, 0.75, -0.75, -0.75), 11.25, 11.25)
        knob = 16 if on else 12
        x = track.right() - 4 - knob if on else track.left() + 6
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(ink("on_accent" if on else "text_muted"))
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

    def set_words(self, text: str, tooltip: str) -> None:
        self.text_label.setText(text)
        self.setToolTip(tooltip)
        self.setAccessibleName(f"{text}. {tooltip}")

    def set_compact(self, compact: bool) -> None:
        self.text_label.setVisible(not compact)
        self.updateGeometry()  # or the row around it measures the old width until later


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
        if not title:  # hide() only, as in SettingRow
            self.title_label.hide()
        text_box.addWidget(self.title_label)
        self.text_label = wrapped(text)
        text_box.addWidget(self.text_label)
        row.addLayout(text_box, 1)
        self.action_row = QHBoxLayout()
        self.action_row.setSpacing(8)
        row.addLayout(self.action_row)
        self._brief = False
        self.set_text(text)

    def add_action(self, widget: QPushButton) -> QPushButton:
        self.action_row.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)
        return widget

    def set_title(self, title: str) -> None:
        self.title_label.setText(title)
        self.title_label.setVisible(bool(title))
        self.setAccessibleName(title)

    def set_text(self, text: str) -> None:
        self.text_label.setText(text)
        self.setAccessibleDescription(text)
        self.setToolTip(text if self._brief else "")

    def set_brief(self, brief: bool) -> None:
        """Title and actions only, for a window too short for the whole notice."""
        if brief != self._brief:
            self._brief = brief
            self.text_label.setVisible(not brief)
            self.set_text(self.text_label.text())


class EmptyState(QWidget):
    """What a page shows before it has anything: an icon, a line, and what to do next."""

    def __init__(self, icon_name: str, title: str, body: str) -> None:
        super().__init__()
        # The column carries the width: a wrapped label given an alignment of its own gets its
        # one-line size and is cut.
        column = QWidget()
        column.setMaximumWidth(520)
        across = QHBoxLayout(self)
        across.setContentsMargins(24, 40, 24, 40)
        across.addStretch(1)
        across.addWidget(column, 100)
        across.addStretch(1)
        box = QVBoxLayout(column)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(8)
        halo = QFrame()
        halo.setProperty("halo", True)
        halo.setFixedSize(72, 72)
        ring = QVBoxLayout(halo)
        ring.setContentsMargins(0, 0, 0, 0)
        self.icon = IconLabel(icon_name, role="accent_text", size=30)
        ring.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignCenter)
        box.addWidget(halo, 0, Qt.AlignmentFlag.AlignHCenter)
        box.addSpacing(8)
        self.title_label = wrapped(title, role="heading")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        box.addWidget(self.title_label)
        self.body_label = wrapped(body, role="muted")
        self.body_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        box.addWidget(self.body_label)
        self.action_row = QHBoxLayout()
        self.action_row.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        box.addSpacing(8)
        box.addLayout(self.action_row)

    def add_action(self, widget: QPushButton) -> QPushButton:
        self.action_row.addWidget(widget)
        return widget


class FlowLayout(QLayout):
    """Lays items left to right and wraps them, so suggestion chips fit any width."""

    def __init__(
        self, parent: QWidget | None = None, spacing: int = 8, *, centred: bool = True
    ) -> None:
        super().__init__(parent)
        self._centred = centred
        self._items: list[QLayoutItem] = []
        self._gap = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item: QLayoutItem) -> None:  # noqa: N802 - Qt override
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:  # noqa: N802 - Qt override
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int) -> QLayoutItem | None:  # noqa: N802 - Qt override
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self) -> Qt.Orientation:  # noqa: N802 - Qt override
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802 - Qt override
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802 - Qt override
        return self._arrange(QRect(0, 0, width, 0), move=False)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802 - Qt override
        super().setGeometry(rect)
        self._arrange(rect, move=True)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802 - Qt override
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        return size

    def _arrange(self, rect: QRect, *, move: bool) -> int:
        lines: list[list[QLayoutItem]] = [[]]
        used = 0
        for item in self._items:
            if item.isEmpty():  # hidden
                continue
            width = item.sizeHint().width()
            if lines[-1] and used + self._gap + width > rect.width():
                lines.append([])
                used = 0
            used += (self._gap if lines[-1] else 0) + width
            lines[-1].append(item)
        y = rect.y()
        for line in lines:
            if not line:
                continue
            total = sum(i.sizeHint().width() for i in line) + self._gap * (len(line) - 1)
            x = rect.x() + (max(0, (rect.width() - total) // 2) if self._centred else 0)
            height = max(i.sizeHint().height() for i in line)
            for item in line:
                if move:
                    item.setGeometry(QRect(QPoint(x, y), item.sizeHint()))
                x += item.sizeHint().width() + self._gap
            y += height + self._gap
        return max(0, y - rect.y() - self._gap)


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


TITLE_BAR = 40  # room for a window's title bar before Windows has measured it


def fit_window(window: QWidget, area: QRect, want: QSize, *, floor: int = 200) -> int:
    """Size ``window`` to ``want``, no larger than ``area`` (a screen's free area) allows, and
    place it wholly inside: centred the first time, pulled back inside if it strays out later.
    Returns the tallest the window may be there. Content that does not fit must scroll."""
    frame = window.frameGeometry().height() - window.geometry().height()
    if frame <= 0:
        frame = TITLE_BAR  # not measured yet: Windows adds the title bar once it is shown
    side = max(0, window.frameGeometry().width() - window.geometry().width())
    limit = max(floor, area.height() - frame)
    width = max(window.minimumWidth(), min(want.width(), area.width() - side))
    window.resize(width, max(window.minimumHeight(), min(want.height(), limit)))
    outer_width, outer_height = window.width() + side, window.height() + frame
    if window.testAttribute(Qt.WidgetAttribute.WA_Moved):
        start = window.frameGeometry().topLeft()
    else:
        start = area.center() - QPoint(outer_width // 2, outer_height // 2)
    x = max(area.left(), min(start.x(), area.right() + 1 - outer_width))
    y = max(area.top(), min(start.y(), area.bottom() + 1 - outer_height))
    window.move(x, y)
    return limit


def scrolled(content: QWidget, name: str) -> QScrollArea:
    """``content`` in a frameless vertical scroll area that grows with it and shows a
    scrollbar only when there is no room: for windows that must fit short screens."""
    content.setObjectName(f"{name}Content")
    area = QScrollArea()
    area.setObjectName(name)
    area.setWidget(content)
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setSizeAdjustPolicy(QAbstractScrollArea.SizeAdjustPolicy.AdjustToContents)
    area.viewport().setAutoFillBackground(False)
    area.setStyleSheet(
        f"#{name}, #{name}Content, #{name} > #qt_scrollarea_viewport {{ background: transparent; }}"
    )
    return area
