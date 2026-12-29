"""Eva on the desktop while you talk with it: the core, what was heard, what Eva says, and what it
waits for. It appears when a conversation starts and goes away when it ends, and it never takes the
keyboard from the program you are using.

It can't approve anything. When something needs your approval it says so and leads to the approval
window, which is a window of its own.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRect, Qt
from PySide6.QtGui import (
    QCloseEvent,
    QColor,
    QCursor,
    QGuiApplication,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QRadialGradient,
)
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from eva.core.voice.session import Stage
from eva.desktop.ui.captions import Captions
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.floating import CODE
from eva.desktop.ui.orb import Orb, OrbState
from eva.desktop.ui.replies import blocks
from eva.desktop.ui.voice_desk import Caption
from eva.desktop.ui.widgets import IconButton, button, ink, label, wrapped

CORE = {"compact": 128, "large": 280, "full": 420}
CARD = {"compact": 300, "large": 440, "full": 640}
ORDER = ("compact", "large", "full")
NEXT_NAME = {
    "compact": "Make it larger",
    "large": "Fill the screen",
    "full": "Make it small",
}
FADE_MS = 240
SHOWN = 220  # characters; the whole answer is in the window
WAITING = "This needs your approval, in the approval window."


class HandsOverlay(QWidget):
    def __init__(self, controller: DesktopController, on_review: Callable[[], None]) -> None:
        super().__init__(None, self._flags(on_top=controller.setting("hands.on_top") is not False))
        self._controller, self._on_review = controller, on_review
        self._from: QPoint | None = None
        self._at = QPoint()  # the middle of the upper edge; it grows and shrinks around it
        self._leaving = False
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        demo = " (demo)" if controller.demo else ""
        self.setWindowTitle(f"Talking with Eva{demo}")
        self.setAccessibleName(f"Talking with Eva{demo}")
        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(FADE_MS)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade.finished.connect(self._faded)

        self.core = Orb(CORE["large"], reduce_motion=controller.reduce_motion)
        self.card = QFrame()
        self.card.setObjectName("Floating")
        self.state_label = label("", role="heading")
        self.state_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.state_label.setAccessibleDescription("Eva status")
        self.heard = wrapped("", role="small")
        self.heard.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.heard.setAccessibleDescription("You said")
        self.captions = Captions()
        self.answer = wrapped("")
        self.answer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.answer.setAccessibleDescription("Eva said")
        self.task = wrapped("", tone="warning")
        self.task.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.task.setAccessibleDescription("What Eva waits for")
        self.review_button = button("Show the approval window", kind="primary")
        self.deny_button = button("Deny", name="Deny what is waiting")
        self.review_button.clicked.connect(on_review)
        self.deny_button.clicked.connect(self._deny)
        self.waiting = QWidget()
        decide = QHBoxLayout(self.waiting)
        decide.setContentsMargins(0, 0, 0, 0)
        decide.addStretch(1)
        decide.addWidget(self.deny_button)
        decide.addWidget(self.review_button)
        decide.addStretch(1)

        self.stop_button = IconButton("stop", "Stop")
        self.mute_button = IconButton("speaker", "Mute Eva")
        self.size_button = IconButton("full_screen", NEXT_NAME["large"])
        self.mic_button = IconButton("microphone", "Switch the microphone off completely")
        self.end_button = IconButton("close", "End the conversation (Esc)")
        self.stop_button.clicked.connect(controller.stop_all)
        self.mute_button.clicked.connect(controller.toggle_mute)
        self.size_button.clicked.connect(self._next_size)
        self.mic_button.clicked.connect(controller.microphone_off)
        self.end_button.clicked.connect(controller.hands.end)
        actions = QHBoxLayout()
        actions.setSpacing(2)
        actions.addStretch(1)
        for widget in (
            self.stop_button, self.mute_button, self.size_button, self.mic_button, self.end_button,
        ):  # fmt: skip
            actions.addWidget(widget)
        actions.addStretch(1)

        inside = QVBoxLayout(self.card)
        inside.setContentsMargins(18, 12, 18, 10)
        inside.setSpacing(6)
        for part in (
            self.state_label, self.heard, self.captions, self.answer, self.task, self.waiting,
        ):  # fmt: skip
            inside.addWidget(part)
        inside.addLayout(actions)
        self._box = QVBoxLayout(self)
        self._box.setContentsMargins(8, 8, 8, 8)
        self._box.setSpacing(4)
        self._box.addStretch(1)
        self._box.addWidget(self.core, 0, Qt.AlignmentFlag.AlignHCenter)
        self._box.addWidget(self.card, 0, Qt.AlignmentFlag.AlignHCenter)
        self._box.addStretch(1)

        controller.hands.stage_changed.connect(self._stage)
        controller.hands.said.connect(self._said)
        controller.presence_changed.connect(self._presence)
        controller.voice.caption.connect(self._caption)
        controller.voice.sound.connect(self.core.set_sound)
        controller.conversation_changed.connect(self._show_answer)
        controller.answer_changed.connect(self._show_answer)
        controller.approvals_changed.connect(self._sync)
        controller.controls_changed.connect(self._sync)
        controller.settings_changed.connect(self._setting_changed)
        controller.motion_changed.connect(
            lambda: self.core.set_reduce_motion(controller.reduce_motion)
        )
        self._presence(controller.presence)
        self._forget()

    @staticmethod
    def _flags(*, on_top: bool) -> Qt.WindowType:
        flags = Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
        flags |= Qt.WindowType.NoDropShadowWindowHint
        return flags | Qt.WindowType.WindowStaysOnTopHint if on_top else flags

    # -- coming and going -------------------------------------------------------------------------

    def _stage(self, _stage: Stage) -> None:
        if self._controller.hands.active:
            if not self.isVisible() or self._leaving:
                self._appear()
            self._sync()
        elif self._controller.locked or self._controller.paused:
            self._fade.stop()
            self._gone()
        elif self.isVisible() and not self._leaving:
            self._leave()

    def _appear(self) -> None:
        fresh = not self.isVisible()
        self._leaving = False
        self._fade.stop()
        if fresh:
            self._forget()
        self._arrange(place=True)
        if self._controller.reduce_motion:
            self.setWindowOpacity(1.0)
            self.show()
            return
        if fresh:
            self.setWindowOpacity(0.0)
        self.show()
        self._fade.setStartValue(self.windowOpacity())
        self._fade.setEndValue(1.0)
        self._fade.start()
        self.core.wake()

    def _leave(self) -> None:
        self._leaving = True
        if self._controller.reduce_motion:
            self._gone()
            return
        self._fade.stop()
        self._fade.setStartValue(self.windowOpacity())
        self._fade.setEndValue(0.0)
        self._fade.start()

    def _faded(self) -> None:
        if self._leaving:
            self._gone()

    def _gone(self) -> None:
        self._leaving = False
        self.hide()
        self._forget()

    def _forget(self) -> None:
        for part in (self.heard, self.answer):
            part.setText("")
            part.hide()
        self.captions.show_caption(None)

    # -- size and place ---------------------------------------------------------------------------

    @property
    def size_name(self) -> str:
        """The chosen size, but never the whole screen while the approval window is needed."""
        chosen = str(self._controller.setting("hands.size"))
        chosen = chosen if chosen in ORDER else "large"
        return "large" if chosen == "full" and self._controller.awaiting_approval else chosen

    def _next_size(self) -> None:
        now = str(self._controller.setting("hands.size"))
        after = ORDER[(ORDER.index(now) + 1) % len(ORDER)] if now in ORDER else "large"
        self._controller.set_setting("hands.size", after)

    def _screen(self) -> QRect:
        """The screen it belongs on: where the owner put it, else the one with the mouse."""
        at = self._remembered()
        screen = QGuiApplication.screenAt(at if at is not None else QCursor.pos())
        screen = screen or QGuiApplication.primaryScreen()
        if screen is None:
            return QRect(0, 0, 1280, 720)
        return screen.geometry() if self.size_name == "full" else screen.availableGeometry()

    def _remembered(self) -> QPoint | None:
        """The middle of its upper edge, if that is still on a screen."""
        saved = self._controller.setting("hands.pos")
        if isinstance(saved, list) and len(saved) == 2:
            x, y = saved
            if isinstance(x, int) and isinstance(y, int):
                at = QPoint(x, y)
                if QGuiApplication.screenAt(at) is not None:
                    return at
        return None

    def _arrange(self, *, place: bool) -> None:
        name, area = self.size_name, self._screen()
        self.core.set_size(max(72, min(CORE[name], round(area.height() * 0.45))))
        self.card.setFixedWidth(min(CARD[name], area.width() - 32))
        if name == "full":
            self.setMinimumSize(0, 0)
            self.setGeometry(area)
            return
        self._box.activate()
        size = self.sizeHint().boundedTo(area.size())
        self.resize(size)
        at = self._remembered()
        if place:
            below = QPoint(area.center().x(), area.bottom() - size.height() - 24)
            self._at = at if at is not None else below
        middle, top = self._at.x(), self._at.y()
        self.move(
            max(area.left(), min(middle - size.width() // 2, area.right() - size.width() + 1)),
            max(area.top(), min(top, area.bottom() - size.height() + 1)),
        )

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton and self.size_name != "full":
            self._from = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self._from is not None:
            self.move(event.globalPosition().toPoint() - self._from)

    def mouseReleaseEvent(self, _event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self._from is None:
            return
        self._from = None
        box = self.geometry()
        self._at = QPoint(box.center().x(), box.top())
        self._controller.set_setting("hands.pos", [self._at.x(), self._at.y()])

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        if event.key() == Qt.Key.Key_Escape:
            self._controller.hands.end()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt override
        """Alt+F4 ends the conversation; the window itself is used again."""
        event.ignore()
        self._controller.hands.end()

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        back = ink("bg")
        if self.size_name == "full":
            back.setAlpha(226)
            painter.fillRect(self.rect(), back)
        else:
            # A soft shade that keeps the core readable on a bright desktop, and takes the mouse.
            disc = self.core.geometry()
            shade = QRadialGradient(disc.center(), disc.width() / 2)
            for at, alpha in ((0.0, 210), (0.7, 170), (1.0, 1)):
                shade.setColorAt(at, QColor(back.red(), back.green(), back.blue(), alpha))
            painter.setBrush(shade)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(disc)
        painter.end()

    # -- what it shows ----------------------------------------------------------------------------

    def _presence(self, state: OrbState) -> None:
        self.core.set_state(state)
        self.state_label.setText(state.label)

    def _hides(self) -> bool:
        c = self._controller
        return c.locked or c.paused or c.private

    def _said(self, who: str, words: str) -> None:
        if not words:
            self._forget()
        elif who == "you":
            self._show(self.heard, "" if self._hides() else f"“{_short(words)}”")
            self._show(self.answer, "")
        elif not self._controller.voice.speaking:
            self._show(self.answer, _short(words))
        self._fit()

    def _caption(self, now: object) -> None:
        self.captions.show_caption(now if isinstance(now, Caption) else None)
        if self.captions.text():
            self.answer.hide()
        elif self.answer.text():
            self.answer.show()
        self._fit()

    def _show_answer(self, *_: object) -> None:
        c = self._controller
        if self._hides():
            self._forget()
            self._fit()
            return
        if not c.hands.active:
            return
        last = c.messages[-1] if c.messages else None
        text = c.answer or (last.plain if last is not None and last.author == "eva" else "")
        parts = (part if kind is None else CODE for kind, part in blocks(text))
        self._show(self.answer, _short(" ".join(parts)))
        if self.captions.text():
            self.answer.hide()
        self._fit()

    @staticmethod
    def _show(part: QLabel, text: str) -> None:
        part.setText(text)
        part.setVisible(bool(text))

    def _sync(self) -> None:
        c = self._controller
        waiting = c.awaiting_approval
        self.task.setText(WAITING if waiting else "")
        self.task.setVisible(waiting)
        self.waiting.setVisible(waiting)
        self.mute_button.set_icon_name("speaker_off" if c.muted else "speaker")
        self.mute_button.setToolTip("Let Eva be heard again" if c.muted else "Mute Eva")
        self.mute_button.setAccessibleName(self.mute_button.toolTip())
        self.size_button.setToolTip(NEXT_NAME.get(str(c.setting("hands.size")), "Change the size"))
        self.size_button.setAccessibleName(self.size_button.toolTip())
        self._fit()

    def _fit(self) -> None:
        if self.isVisible():
            self._arrange(place=False)
            self.update()

    def _deny(self) -> None:
        self._controller.refuse_pending()

    def _setting_changed(self, key: str) -> None:
        if key in ("*", "hands.on_top"):
            visible = self.isVisible()
            self.setWindowFlags(
                self._flags(on_top=self._controller.setting("hands.on_top") is not False)
            )
            if visible:
                self.show()
        if key in ("*", "hands.size", "hands.pos"):
            self._sync()
            if self.isVisible():
                self._arrange(place=True)


def _short(text: str) -> str:
    line = " ".join(text.split())
    return line if len(line) <= SHOWN else line[:SHOWN].rstrip() + "..."
