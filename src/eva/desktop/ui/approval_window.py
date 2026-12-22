"""Approval window: Eva's trusted surface (ARCHITECTURE.md §9.6, E0.1 §6).

A separate top-level window that only Eva opens; chat text is plain and can never draw its
trust band. Every line comes from the request's digest-bound preview. Deny has the initial
focus, and Approve once arms only after one second, so a double-click or a key press already
in flight cannot approve. Closing the window, or pressing Esc, cancels the request, and the
window says so. When the request expires or is canceled the window greys out and says why.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QCloseEvent, QFont, QGuiApplication, QKeyEvent, QShowEvent
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from eva.core.application import RequestView
from eva.core.domain.states import RequestState
from eva.desktop.ui.brand import app_icon
from eva.desktop.ui.widgets import IconLabel, button, clock_text, label, restyle, rule, wrapped

ARM_DELAY_MS = 1000
TITLE_BAR = 40  # room for the window's title bar before Windows has measured it
CLOSE_NOTE = "Closing this window cancels the request."
CLOSED_TEXT = {
    RequestState.EXPIRED: "This request expired. Nothing was changed.",
    RequestState.CANCELED: "This request was canceled. Nothing was changed.",
    RequestState.DENIED: "You denied this request. Nothing was changed.",
    RequestState.AUTHORIZED: "Approved once.",
    RequestState.COMPLETED: "Approved once. Done.",
    RequestState.FAILED: "This request could not be completed. Nothing was changed.",
}
EXACT_ROWS = frozenset({"Reminder"})  # shown verbatim, in a mono box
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
}


class ApprovalWindow(QWidget):
    def __init__(
        self,
        view: RequestView,
        mono_family: str,
        on_approve: Callable[[str, bytes], None],
        on_deny: Callable[[str], None],
        on_close: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self._view = view
        self._on_approve = on_approve
        self._on_deny = on_deny
        self._on_close = on_close
        self._decided = False
        self._mono = mono_family
        self.setObjectName("ApprovalWindow")
        self.setProperty("trusted", True)
        self.setProperty("closed", False)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setWindowTitle("Eva approval")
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
        self.countdown_label.setAccessibleName("Time left")
        band.addWidget(self.countdown_label)

        self.title_label = label(view.title, role="title")
        self.title_label.setAccessibleName("Request")
        lead = wrapped(
            "Eva will do this only if you approve it here. Nothing typed in the chat can "
            "approve a request.",
            role="muted",
        )

        self._grid = QGridLayout()
        self._grid.setHorizontalSpacing(14)
        self._grid.setVerticalSpacing(10)
        self._grid.setColumnStretch(2, 1)
        self._row_values: list[tuple[str, str]] = []
        for index, (name, value) in enumerate(view.rows):
            self._add_row(index, name, value)
        row = len(view.rows)
        self._grid.addWidget(IconLabel("key", size=18), row, 0, Qt.AlignmentFlag.AlignTop)
        self._grid.addWidget(label("Verification", role="field"), row, 1, Qt.AlignmentFlag.AlignTop)
        self.verification_label = wrapped(view.approval_label, tone="warning")
        self.verification_label.setAccessibleName("Verification")
        self._grid.addWidget(self.verification_label, row, 2)
        mono = QFont(mono_family)
        mono.setPixelSize(13)
        self.request_label = label(view.display_id, role="mono")
        self.request_label.setFont(mono)
        self.request_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.request_label.setAccessibleName("Request number")
        self._grid.addWidget(IconLabel("info", size=18), row + 1, 0, Qt.AlignmentFlag.AlignTop)
        self._grid.addWidget(label("Request", role="field"), row + 1, 1, Qt.AlignmentFlag.AlignTop)
        self._grid.addWidget(self.request_label, row + 1, 2)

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
        body = QVBoxLayout(details)
        body.setContentsMargins(24, 20, 24, 8)
        body.setSpacing(12)
        body.addWidget(self.title_label)
        body.addWidget(lead)
        body.addSpacing(4)
        body.addLayout(self._grid)
        body.addWidget(self.status_label)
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
        return list(self._row_values)

    def _add_row(self, index: int, name: str, value: str) -> None:
        icon_name = ROW_ICONS.get(name, "info")
        self._grid.addWidget(IconLabel(icon_name, size=18), index, 0, Qt.AlignmentFlag.AlignTop)
        self._grid.addWidget(label(name, role="field"), index, 1, Qt.AlignmentFlag.AlignTop)
        if name in EXACT_ROWS:
            box = QFrame()
            box.setProperty("exact", True)
            inner = QVBoxLayout(box)
            inner.setContentsMargins(12, 8, 12, 8)
            value_label = wrapped(value)
            font = QFont(self._mono)
            font.setPixelSize(14)
            value_label.setFont(font)
            value_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            value_label.setAccessibleName(f"{name}, exact text")
            inner.addWidget(value_label)
            self._grid.addWidget(box, index, 2)
        else:
            value_label = wrapped(value)
            value_label.setAccessibleName(name)
            self._grid.addWidget(value_label, index, 2)
        self._row_values.append((name, value))

    def fit_to(self, area: QRect) -> None:
        """Fit inside ``area`` (a screen's free area): as tall as the details need, no taller
        than the area allows (the details then scroll), and wholly inside it. Centred the
        first time; afterwards it stays where it is, pulled back inside if it strays out."""
        frame = self.frameGeometry().height() - self.geometry().height()
        if frame <= 0 and not self.isVisible():
            frame = TITLE_BAR  # Windows adds the title bar when the window is first shown
        limit = max(240, area.height() - frame)
        self.setMaximumHeight(limit)
        self.resize(self.width(), min(self.sizeHint().height(), limit))
        outer_width, outer_height = self.frameGeometry().width(), self.height() + frame
        if self.testAttribute(Qt.WidgetAttribute.WA_Moved):
            start = self.frameGeometry().topLeft()
        else:
            start = area.center() - QPoint(outer_width // 2, outer_height // 2)
        x = max(area.left(), min(start.x(), area.right() + 1 - outer_width))
        y = max(area.top(), min(start.y(), area.bottom() + 1 - outer_height))
        self.move(x, y)

    def present(self) -> None:
        """Show, raise and focus Deny. Approve once arms ARM_DELAY_MS after every show."""
        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen is not None:
            self.fit_to(screen.availableGeometry())
        self.show()
        self.raise_()
        self.activateWindow()
        self.deny_button.setFocus(Qt.FocusReason.OtherFocusReason)

    def _arm(self) -> None:
        if not self._decided and self._view.state is RequestState.PENDING_APPROVAL:
            self.approve_button.setEnabled(True)

    def refresh(self, view: RequestView | None) -> None:
        if view is None:
            return
        self._view = view
        if view.state is RequestState.PENDING_APPROVAL and view.seconds_left > 0:
            self.countdown_label.setText(f"Expires in {clock_text(view.seconds_left)}")
            return
        self._show_closed(view.state)

    def _is_closed(self) -> bool:
        return self.property("closed") is True

    def _show_closed(self, state: RequestState) -> None:
        self._arm_timer.stop()
        self.approve_button.setEnabled(False)
        self.countdown_label.setText("")
        text = CLOSED_TEXT.get(state, CLOSED_TEXT[RequestState.EXPIRED])
        if state is RequestState.PENDING_APPROVAL:  # out of time but not yet swept
            text = CLOSED_TEXT[RequestState.EXPIRED]
        self.status_label.setText(text)
        self.status_label.setVisible(True)
        self.close_note.setVisible(False)
        self.deny_button.setText("Close")
        self.deny_button.setAccessibleName("Close this window")
        if not self._is_closed():
            self.setProperty("closed", True)
            restyle(self)

    def _approve(self) -> None:
        if self._decided or not self.approve_button.isEnabled():
            return
        self._decided = True
        self.approve_button.setEnabled(False)
        self.deny_button.setEnabled(False)
        self._on_approve(self._view.id, self._view.digest)
        self.hide()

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
