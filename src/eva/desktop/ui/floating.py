"""The floating assistant: Eva's core on the desktop, small and out of the way.

Drag it anywhere; near a screen edge it snaps there. A click, Enter or Space opens a card beside it
with what Eva says and the quick controls. While Eva is locked it shows only that, and in Lockdown
it is gone.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QGuiApplication, QKeyEvent, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QVBoxLayout, QWidget

from eva.desktop.ui.captions import Captions, TalkButton
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.orb import Orb, OrbState
from eva.desktop.ui.replies import blocks
from eva.desktop.ui.widgets import IconButton, ink, label, wrapped

CARD_WIDTH = 300
SNAP = 28  # px from a screen edge
EDGE = 6
CODE = "(code in Eva's window)"
SAID = 160  # characters of an answer; the rest is in the window


class _Grip(QWidget):
    """The core itself: drag to move, click to open or close the card."""

    clicked = Signal()
    dropped = Signal()

    def __init__(self, core: Orb) -> None:
        super().__init__()
        self._from: QPoint | None = None
        self._start = QPoint()
        self._moved = False
        self.microphone_open = False
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Eva")
        box = QVBoxLayout(self)
        box.setContentsMargins(4, 4, 4, 4)
        box.addWidget(core)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            self._start = event.globalPosition().toPoint()
            self._from = self._start - self.window().pos()
            self._moved = False

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self._from is None:
            return
        at = event.globalPosition().toPoint()
        if (at - self._start).manhattanLength() >= QApplication.startDragDistance():
            self._moved = True
        if self._moved:
            self.window().move(at - self._from)

    def mouseReleaseEvent(self, _event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self._from is None:
            return
        self._from = None
        (self.dropped if self._moved else self.clicked).emit()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
            return
        super().keyPressEvent(event)

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        around = self.rect().adjusted(2, 2, -2, -2)
        # Barely there, and what makes the whole disc take the mouse on a see-through window.
        backing = ink("bg")
        backing.setAlpha(150)
        painter.setBrush(backing)
        painter.setPen(QPen(ink("focus"), 2) if self.hasFocus() else Qt.PenStyle.NoPen)
        painter.drawEllipse(around)
        if self.microphone_open:  # always to be seen while Eva can hear
            size = max(10, self.width() // 9)
            painter.setBrush(ink("success"))
            painter.setPen(QPen(ink("bg"), 2))
            painter.drawEllipse(self.width() - size - 6, 6, size, size)
        painter.end()


class FloatingAssistant(QWidget):
    converse_requested = Signal()

    def __init__(
        self,
        controller: DesktopController,
        on_open: Callable[[], None],
        on_voice_setup: Callable[[], None],
    ) -> None:
        super().__init__(
            None, self._flags(on_top=controller.setting("ui.floating_on_top") is not False)
        )
        self._controller = controller
        self._on_open = on_open
        self._on_left = False  # the card's side
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowTitle("Eva floating assistant" + (" (demo)" if controller.demo else ""))
        self.setAccessibleName("Eva floating assistant")

        self.core = Orb(self._size(), reduce_motion=controller.reduce_motion)
        self.core.set_state(controller.presence)
        self.grip = _Grip(self.core)
        self.grip.clicked.connect(self.toggle_card)
        self.grip.dropped.connect(self._dropped)

        self.card = QFrame()
        self.card.setObjectName("Floating")
        self.card.setFixedWidth(CARD_WIDTH)
        self.state_label = label("", role="heading")
        self.state_label.setAccessibleDescription("Eva status")
        self.said = wrapped("", role="small")
        self.said.setAccessibleDescription("Eva said")
        self.captions = Captions()
        self.talk_button = TalkButton(controller)
        self.talk_button.set_up.connect(on_voice_setup)
        self.converse_button = IconButton("sparkle", "Talk with Eva hands-free")
        self.converse_button.clicked.connect(self.converse_requested)
        self.mute_button = IconButton("speaker", "Mute Eva")
        self.stop_button = IconButton("stop", "Stop")
        self.pause_button = IconButton("pause", "Pause everything", role="warning")
        self.open_button = IconButton("open", "Open the Eva window")
        self.hide_button = IconButton("close", "Hide the floating assistant")
        self.mute_button.clicked.connect(controller.toggle_mute)
        self.stop_button.clicked.connect(controller.stop)
        self.pause_button.clicked.connect(self._pause)
        self.open_button.clicked.connect(on_open)
        self.hide_button.clicked.connect(lambda: controller.set_setting("ui.floating", False))
        actions = QHBoxLayout()
        actions.setSpacing(2)
        self._owner_only = (
            self.talk_button, self.converse_button, self.mute_button, self.stop_button,
            self.hide_button,
        )  # fmt: skip
        for widget in (
            self.talk_button, self.converse_button, self.mute_button, self.stop_button,
            self.pause_button,
            self.open_button, self.hide_button,
        ):  # fmt: skip
            actions.addWidget(widget)
        actions.addStretch(1)
        inside = QVBoxLayout(self.card)
        inside.setContentsMargins(16, 12, 12, 10)
        inside.setSpacing(6)
        inside.addWidget(self.state_label)
        inside.addWidget(self.said)
        inside.addWidget(self.captions)
        inside.addLayout(actions)
        self.card.hide()

        self._row = QHBoxLayout(self)
        self._row.setContentsMargins(0, 0, 0, 0)
        self._row.setSpacing(6)
        self._row.addWidget(self.grip, 0, Qt.AlignmentFlag.AlignVCenter)
        self._row.addWidget(self.card, 0, Qt.AlignmentFlag.AlignVCenter)
        self._row.setSizeConstraint(QHBoxLayout.SizeConstraint.SetFixedSize)

        controller.presence_changed.connect(self._presence)
        controller.controls_changed.connect(self.sync)
        controller.settings_changed.connect(self._setting_changed)
        controller.conversation_changed.connect(self._show_said)
        controller.answer_changed.connect(self._show_said)
        controller.identity_changed.connect(self.sync)
        controller.voice.caption.connect(self.captions.show_caption)
        controller.voice.sound.connect(self.core.set_sound)
        controller.hands.microphone_changed.connect(self._microphone)
        self._microphone(controller.hands.microphone_open)
        self._presence(controller.presence)

    @staticmethod
    def _flags(*, on_top: bool) -> Qt.WindowType:
        flags = Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
        flags |= Qt.WindowType.NoDropShadowWindowHint
        return flags | Qt.WindowType.WindowStaysOnTopHint if on_top else flags

    def _size(self) -> int:
        size = self._controller.setting("ui.floating_size")
        return size if isinstance(size, int) else 96

    # -- showing ----------------------------------------------------------------------------------

    def sync(self) -> None:
        """On the desktop when the owner wants it there, and never in Lockdown."""
        c = self._controller
        wanted = c.setting("ui.floating") is True and not c.lockdown
        opacity = c.setting("ui.floating_opacity")
        self.setWindowOpacity(opacity / 100 if isinstance(opacity, int) else 1.0)
        for widget in self._owner_only:
            if widget not in (self.talk_button, self.converse_button):
                widget.setVisible(not c.locked)
        for widget in (self.talk_button, self.converse_button):
            widget.setVisible(not c.locked and c.voice.can_listen)
        self.pause_button.setVisible(not (c.locked and c.paused))
        self.pause_button.set_icon_name("play" if c.paused else "pause")
        self.pause_button.setToolTip("Resume Eva" if c.paused else "Pause everything")
        self.pause_button.setAccessibleName(self.pause_button.toolTip())
        muted = c.muted
        self.mute_button.set_icon_name("speaker_off" if muted else "speaker")
        self.mute_button.setToolTip("Let Eva be heard again" if muted else "Mute Eva")
        self.mute_button.setAccessibleName(self.mute_button.toolTip())
        self._show_said()
        if wanted and not self.isVisible():
            self.adjustSize()
            self.move(self._remembered() or self._default_position())
            self.show()
            self.core.wake()
        elif not wanted and self.isVisible():
            self.hide()

    def toggle_card(self) -> None:
        """Open or close the card. The core itself stays where it is."""
        opening = self.card.isHidden()
        at = self.grip.mapToGlobal(QPoint(0, 0))
        area = self._area(at)
        if opening:
            self._on_left = at.x() + self.grip.width() + CARD_WIDTH + 6 > area.right()
            self._row.setDirection(
                QHBoxLayout.Direction.RightToLeft
                if self._on_left
                else QHBoxLayout.Direction.LeftToRight
            )
        self.card.setVisible(opening)
        self._row.activate()
        self.adjustSize()
        self.move(self.pos() + at - self.grip.mapToGlobal(QPoint(0, 0)))
        self._keep_on_screen()
        if opening:
            self._controller.voice.chime("activate")

    def _area(self, at: QPoint) -> QRect:
        screen = QGuiApplication.screenAt(at) or QGuiApplication.primaryScreen()
        return screen.availableGeometry() if screen is not None else QRect(0, 0, 1280, 720)

    def _keep_on_screen(self) -> None:
        area, box = self._area(self.geometry().center()), self.geometry()
        self.move(
            max(area.left(), min(box.x(), area.right() - box.width() + 1)),
            max(area.top(), min(box.y(), area.bottom() - box.height() + 1)),
        )

    def _default_position(self) -> QPoint:
        area = self._area(QPoint(0, 0))
        return QPoint(area.right() - self.width() - 24, area.bottom() - self.height() - 24)

    def _remembered(self) -> QPoint | None:
        saved = self._controller.setting("ui.floating_pos")
        if not (isinstance(saved, list) and len(saved) == 2):
            return None
        x, y = saved
        if not (isinstance(x, int) and isinstance(y, int)):
            return None
        middle = QPoint(x + self.width() // 2, y + self.height() // 2)
        on_screen = any(s.availableGeometry().contains(middle) for s in QGuiApplication.screens())
        return QPoint(x, y) if on_screen else None

    def _dropped(self) -> None:
        box = self.geometry()
        area = self._area(box.center())
        x, y = box.x(), box.y()
        if x - area.left() < SNAP:
            x = area.left() + EDGE
        elif area.right() - box.right() < SNAP:
            x = area.right() - box.width() - EDGE
        if y - area.top() < SNAP:
            y = area.top() + EDGE
        elif area.bottom() - box.bottom() < SNAP:
            y = area.bottom() - box.height() - EDGE
        self.move(x, y)
        self._keep_on_screen()
        at = self.grip.mapToGlobal(QPoint(0, 0))
        self._controller.set_setting("ui.floating_pos", [at.x(), at.y()])

    # -- following --------------------------------------------------------------------------------

    def _presence(self, state: OrbState) -> None:
        self.core.set_state(state)
        self.state_label.setText(state.label)
        self.grip.setAccessibleDescription(f"{state.label}. Press Enter for the controls.")
        self.sync()

    def _microphone(self, is_open: bool) -> None:
        self.grip.microphone_open = is_open
        self.grip.setToolTip("The microphone is open" if is_open else "")
        self.grip.update()

    def _show_said(self, *_: object) -> None:
        """The answer being written, or the last one. Nothing while locked, paused or private."""
        c = self._controller
        text = c.answer or next((m.plain for m in reversed(c.messages) if m.author == "eva"), "")
        if c.locked or c.paused or c.private:
            text = ""
        parts = (part if kind is None else CODE for kind, part in blocks(text))
        short = " ".join(" ".join(parts).split())
        self.said.setText(short if len(short) <= SAID else short[:SAID].rstrip() + "...")
        self.said.setVisible(bool(text) and not c.voice.speaking)

    def _pause(self) -> None:
        if self._controller.paused:
            self._on_open()  # Windows Hello shows its prompt reliably only for a window in front
        self._controller.toggle_pause()

    def _setting_changed(self, key: str) -> None:
        if key == "*" or key == "ui.floating_size":
            self.core.set_size(self._size())
        if key in ("*", "ui.floating_on_top"):
            visible = self.isVisible()
            on_top = self._controller.setting("ui.floating_on_top") is not False
            self.setWindowFlags(self._flags(on_top=on_top))
            if visible:
                self.show()
        if key in ("*", "ui.floating_pos") and self._controller.setting("ui.floating_pos") is None:
            self.move(self._default_position())
        if key == "*" or key.startswith(("ui.floating", "voice.", "sound.")):
            self.sync()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        if event.key() == Qt.Key.Key_Escape and not self.card.isHidden():
            self.toggle_card()
            return
        super().keyPressEvent(event)
