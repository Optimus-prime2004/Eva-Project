"""Approval window: Eva's trusted surface (ARCHITECTURE.md §9.6, E0.1 §6).

A separate top-level window that only Eva opens; chat text is plain and can never draw its
trust band. Every line comes from the request's digest-bound preview. Deny has the initial
focus, and Approve once arms only after one second, so a double-click or a key press already
in flight cannot approve. Closing the window, or pressing Esc, cancels the request, and the
window says so. When the request expires or is canceled the window greys out and says why.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QRect, QSize, Qt, QTimer
from PySide6.QtGui import (
    QCloseEvent,
    QGuiApplication,
    QKeyEvent,
    QPainter,
    QPaintEvent,
    QResizeEvent,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from eva.core.application import LINES, HelloStatus, RequestView
from eva.core.domain.states import RequestState
from eva.desktop.ui.brand import app_icon
from eva.desktop.ui.controller import BUSY, NOT_VERIFIED, WAITING, problem_text
from eva.desktop.ui.diff_view import DiffView
from eva.desktop.ui.widgets import (
    IconLabel,
    button,
    clock_text,
    fit_window,
    ink,
    label,
    on_theme_change,
    restyle,
    rule,
    wrapped,
)

ARM_DELAY_MS = 1000
MIN_HEIGHT = 240
QWIDGETSIZE_MAX = 16777215
CLOSE_NOTE = "Closing this window cancels the request."
CLOSED_TEXT = {
    RequestState.EXPIRED: "This request expired. Nothing was changed.",
    RequestState.CANCELED: "This request was canceled. Nothing was changed.",
    RequestState.DENIED: "You denied this request. Nothing was changed.",
    RequestState.AUTHORIZED: "Approved once.",
    RequestState.COMPLETED: "Approved once. Done.",
    RequestState.FAILED: "This request could not be completed. Home says why.",
}
EXACT_ROWS = frozenset({"Reminder", "File"})  # shown verbatim, in the mono face
# What approving does:
PRIMARY_ROWS = frozenset({"Reminder", "When", "Effect", "Program", "File", LINES})
URGENT_SECONDS = 30
ASKING_TEXT = (
    "Answer the Windows Hello prompt to approve this request. It may be behind this window. "
    "Deny still works, and the time limit still counts."
)
NOT_VERIFIED_TEXT = (
    "Windows Hello did not confirm that it was you, so this request was canceled. Nothing was "
    "changed."
)
ROW_ICONS = {
    "Reminder": "bell",
    "When": "clock",
    "Target": "chip",
    "Repeats": "refresh",
    "Where it shows": "monitor",
    "Effect": "alert",
    "Data shared": "shield",
    "Cost": "info",
    "Requested from": "keyboard",
    "Workspace": "folder",
    "Change": "file",
    "Passed to it": "send",
}


class ExpiryBar(QWidget):
    """How much of the request's time is left, under the trust band. The words beside the clock
    say the same, so nothing depends on seeing the bar or its colour."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(3)
        self._left, self._whole = 1, 1
        on_theme_change(self, self.update)

    def show_left(self, left: int, whole: int) -> None:
        if (left, whole) != (self._left, self._whole):
            self._left, self._whole = left, max(1, whole)
            self.update()

    def fraction(self) -> float:
        return max(0.0, min(1.0, self._left / self._whole))

    def urgent(self) -> bool:
        return self._left <= URGENT_SECONDS

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.fillRect(self.rect(), ink("border"))
        filled = round(self.width() * self.fraction())
        painter.fillRect(0, 0, filled, self.height(), ink("warning" if self.urgent() else "trust"))
        painter.end()


class ApprovalWindow(QWidget):
    def __init__(
        self,
        view: RequestView,
        on_approve: Callable[[str, bytes], object],
        on_deny: Callable[[str], None],
        on_close: Callable[[str], None] | None = None,
    ) -> None:
        """``on_approve`` returns WAITING while Windows Hello asks, BUSY when it can't ask yet,
        or anything else once the request is settled."""
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self._view = view
        self._on_approve = on_approve
        self._on_deny = on_deny
        self._on_close = on_close
        self._digest = view.digest  # of the details shown; approving always sends this one
        self._decided = False
        self._asking = False  # Windows Hello is asking about this request
        self.setObjectName("ApprovalWindow")
        self.setProperty("trusted", True)
        self.setProperty("closed", False)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setWindowTitle("Eva approval (demo)" if view.demo else "Eva approval")
        self.setWindowIcon(app_icon())
        self.setAccessibleName("Eva approval")
        self.setMinimumWidth(560)

        # Trust band: says whose window this is. Chat surfaces never use this vocabulary.
        self.trust_band = QWidget()
        self.trust_band.setObjectName("TrustBand")
        self.trust_band.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        band = QHBoxLayout(self.trust_band)
        band.setContentsMargins(24, 12, 20, 12)
        band.setSpacing(10)
        band.addWidget(IconLabel("shield_check", role="trust", size=20))
        band.addWidget(label("Eva security check", role="trust"))
        band.addStretch(1)
        band.addWidget(IconLabel("clock", role="text_muted", size=16))
        self.countdown_label = label("", role="small")
        self.countdown_label.setAccessibleDescription("Time left")
        band.addWidget(self.countdown_label)

        self.expiry_bar = ExpiryBar()

        self.title_label = label(view.title, role="title")
        self.title_label.setAccessibleDescription("Request")
        lead = wrapped(
            "Eva will do this only if you approve it here. Nothing typed in the chat can "
            "approve a request.",
            role="muted",
        )

        # What will happen comes first and largest; everything else about the request follows,
        # quieter but complete.
        self._values: dict[str, QLabel] = {}
        self.lines: DiffView | None = None  # every changed line of a file
        self._primary = [name for name, _ in view.rows if name in PRIMARY_ROWS]
        first = QFrame()
        first.setProperty("exact", True)
        self._first = QVBoxLayout(first)
        self._first.setContentsMargins(16, 14, 16, 14)
        self._first.setSpacing(10)
        self._grid = QGridLayout()
        self._grid.setHorizontalSpacing(12)
        self._grid.setVerticalSpacing(8)
        self._grid.setColumnStretch(2, 1)
        for name, value in view.rows:
            if name in PRIMARY_ROWS:
                self._add_primary(name, value)
            else:
                self._add_detail(ROW_ICONS.get(name, "info"), name, wrapped(value, role="detail"))
        self.request_label = label(view.display_id, role="mono")
        self.request_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.request_label.setAccessibleDescription("Request number")
        self._add_detail("info", "Request", self.request_label)

        # How this approval is verified, on a band of its own; a demo says it verifies nothing.
        self.verification = QFrame()
        self.verification.setProperty("banner", "warning" if view.demo else "info")
        notice = QHBoxLayout(self.verification)
        notice.setContentsMargins(14, 10, 14, 10)
        notice.setSpacing(12)
        notice.addWidget(
            IconLabel("key", role="warning" if view.demo else "trust", size=18),
            0,
            Qt.AlignmentFlag.AlignTop,
        )
        self.verification_label = wrapped(view.approval_label, role="detail")
        self.verification_label.setAccessibleDescription("Verification")
        notice.addWidget(self.verification_label, 1)

        self.status_label = wrapped("", status=True)
        self.status_label.setVisible(False)
        self.close_note = label(CLOSE_NOTE, role="small")

        self.deny_button = button("Deny", name="Deny this request")
        self.approve_button = button(
            "Approve once", name="Approve this request once", kind="primary"
        )
        self.approve_button.setEnabled(False)
        self.deny_button.setAutoDefault(True)
        self.approve_button.setAutoDefault(True)
        self.deny_button.setMinimumWidth(110)
        self.approve_button.setMinimumWidth(140)
        self.deny_button.clicked.connect(self._deny)
        self.approve_button.clicked.connect(self._approve)
        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        buttons.addWidget(self.close_note, 1)
        buttons.addWidget(self.deny_button)
        buttons.addWidget(self.approve_button)

        # The details scroll when the screen is too short for them; the trust band and the
        # Deny and Approve row never leave the window.
        details = QWidget()
        details.setObjectName("ApprovalDetails")
        body = self._details = QVBoxLayout(details)
        body.setContentsMargins(24, 20, 24, 8)
        body.setSpacing(12)
        body.addWidget(self.title_label)
        body.addWidget(self.status_label)
        body.addWidget(first)
        body.addWidget(lead)
        body.addLayout(self._grid)
        body.addSpacing(2)
        body.addWidget(self.verification)
        body.addStretch(1)
        self.details_scroll = QScrollArea()
        self.details_scroll.setObjectName("ApprovalScroll")
        self.details_scroll.setWidget(details)
        self.details_scroll.setWidgetResizable(True)
        self.details_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.details_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.details_scroll.setSizeAdjustPolicy(
            QAbstractScrollArea.SizeAdjustPolicy.AdjustToContents
        )
        self.details_scroll.viewport().setAutoFillBackground(False)
        self.details_scroll.setStyleSheet(
            "#ApprovalScroll, #ApprovalDetails, #qt_scrollarea_viewport "
            "{ background: transparent; }"
        )
        footer = QVBoxLayout()
        footer.setContentsMargins(24, 4, 24, 20)
        footer.setSpacing(12)
        footer.addWidget(rule())
        footer.addLayout(buttons)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.trust_band)
        layout.addWidget(self.expiry_bar)
        layout.addWidget(self.details_scroll, 1)
        layout.addLayout(footer)

        self.setTabOrder(self.deny_button, self.approve_button)
        self._arm_timer = QTimer(self)
        self._arm_timer.setSingleShot(True)
        self._arm_timer.timeout.connect(self._arm)
        self.refresh(view)

    @property
    def request_id(self) -> str:
        return self._view.id

    def shown_rows(self) -> list[tuple[str, str]]:
        """Every detail as shown, in the order the core sent them."""
        return [
            (name, self.lines.toPlainText())
            if name == LINES and self.lines is not None
            else (name, self._values[name].text())
            for name, _ in self._view.rows
        ]

    def primary_names(self) -> list[str]:
        return list(self._primary)

    def value_label(self, name: str) -> QLabel:
        return self._values[name]

    def _add_primary(self, name: str, value: str) -> None:
        row = QVBoxLayout()
        row.setSpacing(2)
        row.addWidget(label(name, role="field"))
        if name == LINES:
            self.lines = DiffView(value)
            row.addWidget(self.lines)
            self._first.addLayout(row)
            return
        shown = wrapped(value, role="exact" if name in EXACT_ROWS else "value")
        exact = ", exact text" if name in EXACT_ROWS else ""
        shown.setAccessibleDescription(f"{name}{exact}")
        shown.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        row.addWidget(shown)
        self._first.addLayout(row)
        self._values[name] = shown

    def _add_detail(self, icon_name: str, name: str, value: QLabel) -> None:
        row, middle = self._grid.rowCount(), Qt.AlignmentFlag.AlignVCenter
        self._grid.addWidget(IconLabel(icon_name, size=16), row, 0, middle)
        self._grid.addWidget(label(name, role="field"), row, 1, middle)
        self._grid.addWidget(value, row, 2)
        if not value.accessibleDescription():
            value.setAccessibleDescription(name)
        self._values[name] = value

    def fit_to(self, area: QRect) -> None:
        """Fit inside ``area`` (a screen's free area): as tall as the details need, no taller
        than the area allows (the details then scroll), and wholly inside it. Centred the
        first time; afterwards it stays where it is, pulled back inside if it strays out."""
        self.setMaximumHeight(QWIDGETSIZE_MAX)  # a limit from an earlier, shorter screen
        want = QSize(self.width(), self._around() + self._needed())
        self.setMaximumHeight(fit_window(self, area, want, floor=MIN_HEIGHT))
        self._settle_scrollbar()

    def _around(self) -> int:
        """The height of everything but the details."""
        return self.sizeHint().height() - self.details_scroll.sizeHint().height()

    def _needed(self) -> int:
        """The details' height at the window's full width. The scroll area's own hint is for a
        narrower column."""
        return self._details.totalHeightForWidth(self.width())

    def _settle_scrollbar(self) -> None:
        # Left to itself, Qt keeps a scrollbar that appeared at an earlier size: its width wraps
        # the text, which then needs the scrollbar. So it is allowed only when there is no room.
        fits = self.height() - self._around() >= self._needed()
        policy = Qt.ScrollBarPolicy
        self.details_scroll.setVerticalScrollBarPolicy(
            policy.ScrollBarAlwaysOff if fits else policy.ScrollBarAsNeeded
        )

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._settle_scrollbar()

    def _fit_screen(self) -> None:
        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen is not None:
            self.fit_to(screen.availableGeometry())

    def present(self) -> None:
        """Show, raise and focus Deny. Approve once arms ARM_DELAY_MS after every show."""
        if self.isMinimized():
            self.showNormal()
        self._fit_screen()
        self.show()
        self.raise_()
        self.activateWindow()
        self.deny_button.setFocus(Qt.FocusReason.OtherFocusReason)

    def _arm(self) -> None:
        waiting = self._view.state is RequestState.PENDING_APPROVAL
        if waiting and not self._decided and not self._asking:
            self.approve_button.setEnabled(True)

    def refresh(self, view: RequestView | None) -> None:
        if view is None:
            return
        self._view = view
        if view.state is RequestState.PENDING_APPROVAL and view.seconds_left > 0:
            self.countdown_label.setText(f"Expires in {clock_text(view.seconds_left)}")
            self.expiry_bar.show_left(view.seconds_left, view.lifetime_seconds)
            return
        self._show_closed(view.state)

    def _is_closed(self) -> bool:
        return self.property("closed") is True

    def _show_closed(self, state: RequestState) -> None:
        self._arm_timer.stop()
        self.approve_button.setEnabled(False)
        self.countdown_label.setText("")
        self.expiry_bar.show_left(0, 1)
        self._asking = False
        text = CLOSED_TEXT.get(state, CLOSED_TEXT[RequestState.EXPIRED])
        if state is RequestState.PENDING_APPROVAL:  # out of time but not yet swept
            text = CLOSED_TEXT[RequestState.EXPIRED]
        if not self._is_closed():  # a later refresh keeps a reason given by explain()
            self.explain(text)
        self.close_note.setVisible(False)
        self.deny_button.setText("Close")
        self.deny_button.setAccessibleName("Close this window")
        if not self._is_closed():
            self.setProperty("closed", True)
            restyle(self)
            self._fit_screen()  # the outcome line needs room of its own

    def _approve(self) -> None:
        if self._decided or not self.approve_button.isEnabled():
            return
        self._decided = True
        self.approve_button.setEnabled(False)
        self.deny_button.setEnabled(False)
        try:
            answer = self._on_approve(self._view.id, self._digest)
        except Exception:
            # Nothing was approved: closing or denying must still cancel the request.
            self._decided = False
            self.deny_button.setEnabled(True)
            raise
        if answer == NOT_VERIFIED:  # closed, with the reason on show
            self._decided = False
            self.deny_button.setEnabled(True)
            self.explain(NOT_VERIFIED_TEXT)
            return
        if answer not in (WAITING, BUSY):
            self.hide()
            return
        # Not decided yet: denying, closing and the time limit work as before.
        self._decided = False
        self._asking = answer == WAITING
        self.deny_button.setEnabled(True)
        self.approve_button.setEnabled(not self._asking)
        self.explain(ASKING_TEXT if self._asking else problem_text(HelloStatus.BUSY))
        self._fit_screen()

    def explain(self, text: str) -> None:
        self.status_label.setText(text)
        self.status_label.setVisible(True)

    def _deny(self) -> None:
        if self._is_closed():
            self.hide()
            return
        if self._decided:
            return
        self._decided = True
        self.approve_button.setEnabled(False)
        self._on_deny(self._view.id)
        self.hide()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        if event.key() == Qt.Key.Key_Escape:
            self.close()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt override
        # Closing without deciding cancels: an approval window never lingers half-decided.
        self._arm_timer.stop()
        self.approve_button.setEnabled(False)
        if not self._decided and not self._is_closed() and self._on_close is not None:
            self._decided = True
            self._on_close(self._view.id)
        super().closeEvent(event)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        if not self._is_closed() and not self._decided:
            self.approve_button.setEnabled(False)
            self._arm_timer.start(ARM_DELAY_MS)
