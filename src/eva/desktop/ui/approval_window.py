"""Approval window: a separate top-level paper surface (ARCHITECTURE.md §9.6).

Every line comes from the request's typed preview fields. Deny has the initial focus, and
Approve once arms only after one second, so a double-click or a key press already in flight
cannot approve. When the request expires or is canceled the window greys out and says so.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent, QFont, QShowEvent
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from eva.core.application import RequestView
from eva.core.domain.states import RequestState
from eva.desktop.ui.widgets import button, clock_text, label, restyle, rule, wrapped

ARM_DELAY_MS = 1000

CLOSED_TEXT = {
    RequestState.EXPIRED: "This request expired. Nothing was changed.",
    RequestState.CANCELED: "This request was canceled. Nothing was changed.",
    RequestState.DENIED: "You denied this request. Nothing was changed.",
    RequestState.AUTHORIZED: "Approved once.",
    RequestState.COMPLETED: "Approved once. Done.",
    RequestState.FAILED: "This request could not be completed. Nothing was changed.",
}


class ApprovalWindow(QWidget):
    def __init__(
        self,
        view: RequestView,
        mono_family: str,
        on_approve: Callable[[str, bytes], None],
        on_deny: Callable[[str], None],
    ) -> None:
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self._view = view
        self._on_approve = on_approve
        self._on_deny = on_deny
        self._decided = False
        self.setObjectName("ApprovalWindow")
        self.setProperty("paper", True)
        self.setProperty("closed", False)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setWindowTitle("Eva approval")
        self.setAccessibleName("Eva approval")
        self.setMinimumWidth(520)

        self.title_label = label(view.title, role="title")
        self.title_label.setAccessibleName("Request")
        self._grid = QGridLayout()
        self._grid.setHorizontalSpacing(24)
        self._grid.setVerticalSpacing(8)
        self._row_values: list[tuple[str, str]] = []
        for index, (name, value) in enumerate(view.rows):
            self._add_row(index, name, value)
        mono = QFont(mono_family)
        mono.setPixelSize(13)
        self.request_label = label(view.display_id, role="mono")
        self.request_label.setFont(mono)
        self.request_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        row = len(view.rows)
        self._grid.addWidget(label("Request", role="field"), row, 0, Qt.AlignmentFlag.AlignTop)
        self._grid.addWidget(self.request_label, row, 1)

        self.countdown_label = label("", role="small")
        self.status_label = label("", status=True)
        self.status_label.setVisible(False)
        demo = wrapped(view.approval_label, role="small")

        self.deny_button = button("Deny", name="Deny this request")
        self.approve_button = button(
            "Approve once", name="Approve this request once", kind="primary"
        )
        self.approve_button.setEnabled(False)
        self.deny_button.setAutoDefault(True)
        self.approve_button.setAutoDefault(True)
        self.deny_button.clicked.connect(self._deny)
        self.approve_button.clicked.connect(self._approve)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.deny_button)
        buttons.addWidget(self.approve_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        layout.addWidget(self.title_label)
        layout.addWidget(rule())
        layout.addLayout(self._grid)
        layout.addWidget(rule())
        layout.addWidget(self.countdown_label)
        layout.addWidget(self.status_label)
        layout.addWidget(demo)
        layout.addLayout(buttons)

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
        name_label = label(name, role="field")
        value_label = wrapped(value)
        value_label.setAccessibleName(name)
        self._grid.addWidget(name_label, index, 0, Qt.AlignmentFlag.AlignTop)
        self._grid.addWidget(value_label, index, 1)
        self._row_values.append((name, value))

    def present(self) -> None:
        """Show, raise and focus Deny. Approve once arms ARM_DELAY_MS after every show."""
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

    def _show_closed(self, state: RequestState) -> None:
        self._arm_timer.stop()
        self.approve_button.setEnabled(False)
        self.countdown_label.setText("")
        text = CLOSED_TEXT.get(state, CLOSED_TEXT[RequestState.EXPIRED])
        if state is RequestState.PENDING_APPROVAL:  # out of time but not yet swept
            text = CLOSED_TEXT[RequestState.EXPIRED]
        self.status_label.setText(text)
        self.status_label.setVisible(True)
        self.deny_button.setText("Close")
        self.deny_button.setAccessibleName("Close this window")
        if self.property("closed") is not True:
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
        if self.property("closed") is True:
            self.hide()
            return
        if self._decided:
            return
        self._decided = True
        self.approve_button.setEnabled(False)
        self._on_deny(self._view.id)
        self.hide()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt override
        # Closing without deciding leaves the request waiting until it expires.
        self._arm_timer.stop()
        self.approve_button.setEnabled(False)
        super().closeEvent(event)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        if self.property("closed") is not True and not self._decided:
            self.approve_button.setEnabled(False)
            self._arm_timer.start(ARM_DELAY_MS)
