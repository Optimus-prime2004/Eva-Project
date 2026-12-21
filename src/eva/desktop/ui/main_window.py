"""Main window (ARCHITECTURE.md §9.4): header, rail, page, and the always-visible right panel."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent, QResizeEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QGridLayout,
    QHBoxLayout,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from eva.core.application import RequestView
from eva.desktop.ui.approval_window import ApprovalWindow
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.fonts import FontFamilies
from eva.desktop.ui.overlay import Overlay
from eva.desktop.ui.pages.activity import ActivityPage
from eva.desktop.ui.pages.approvals import ApprovalsPage
from eva.desktop.ui.pages.home import ConversationPage
from eva.desktop.ui.pages.privacy import PrivacyPage
from eva.desktop.ui.pages.reminders import RemindersPage
from eva.desktop.ui.pages.settings import SettingsPage
from eva.desktop.ui.presence import PresenceMark, PresenceState
from eva.desktop.ui.reminder_popup import ReminderPopup
from eva.desktop.ui.widgets import button, clear_layout, clock_text, label, wrapped

RIGHT_PANEL_MIN_WIDTH = 960
# The strip names every input Eva could use and its real state in this build.
USE_STRIP = (
    ("Microphone", "Off"),
    ("Camera", "Off"),
    ("Screen", "Off"),
    ("Files", "Off"),
    ("Cloud AI", "Off"),
    ("Remote access", "Off"),
    ("Chat history", "This session only"),
)


class MainWindow(QMainWindow):
    def __init__(
        self, controller: DesktopController, fonts: FontFamilies, *, data_folder: str = ""
    ) -> None:
        super().__init__()
        self._controller = controller
        self._fonts = fonts
        self._approvals: dict[str, ApprovalWindow] = {}
        self._hide_on_close = False
        self.setWindowTitle("Eva")
        self.setMinimumSize(640, 560)

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_header())
        self._pause_bar = QWidget()
        self._pause_bar.setObjectName("PauseBar")
        self._pause_bar.setFixedHeight(3)
        outer.addWidget(self._pause_bar)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.home = ConversationPage(controller)
        self.approvals_page = ApprovalsPage(controller, self.review)
        self.reminders_page = RemindersPage(controller)
        self.activity_page = ActivityPage(controller)
        self.privacy_page = PrivacyPage(controller)
        self.settings_page = SettingsPage(controller, data_folder)
        self._lock_page = self._build_lock_page()
        self._stack = QStackedWidget()
        self._pages: list[QWidget] = [
            self.home, self.approvals_page, self.reminders_page, self.activity_page,
            self.privacy_page, self.settings_page,
        ]  # fmt: skip
        for page in (*self._pages, self._lock_page):
            self._stack.addWidget(page)
        self._rail = self._build_rail()
        self.right_panel = self._build_right_panel()
        body.addWidget(self._rail)
        body.addWidget(self._stack, 1)
        body.addWidget(self.right_panel)
        outer.addLayout(body, 1)

        self.overlay = Overlay(controller, self.bring_to_front)
        self.reminder_popup = ReminderPopup(controller)

        controller.presence_changed.connect(self._presence)
        controller.controls_changed.connect(self._sync_controls)
        controller.approvals_changed.connect(self._refresh_approvals)
        controller.reminders_changed.connect(self._refresh_coming_up)
        controller.ticked.connect(self._refresh_approval_windows)
        controller.approval_requested.connect(self.review)
        self.settings_page.motion_changed.connect(self._motion_changed)
        self._sync_controls()
        self._refresh_approvals()
        self._refresh_coming_up()

    # -- construction ---------------------------------------------------------------------

    def _build_header(self) -> QWidget:
        header = QWidget()
        header.setObjectName("Header")
        header.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QHBoxLayout(header)
        layout.setContentsMargins(20, 10, 16, 10)
        layout.setSpacing(12)
        self.presence_mark = PresenceMark(30, reduce_motion=self._controller.reduce_motion)
        wordmark = label("Eva")
        wordmark.setObjectName("Wordmark")
        self.presence_label = label(self._controller.presence.label)
        self.presence_label.setObjectName("PresenceLabel")
        self.presence_label.setAccessibleName("Eva status")
        self.lock_button = button("Lock", name="Lock Eva", kind="ghost")
        self.pause_button = button("Pause everything", kind="danger")
        self.lock_button.clicked.connect(self._controller.lock)
        self.pause_button.clicked.connect(self._controller.toggle_pause)
        layout.addWidget(self.presence_mark)
        layout.addWidget(wordmark)
        layout.addWidget(self.presence_label)
        layout.addStretch(1)
        layout.addWidget(self.lock_button)
        layout.addWidget(self.pause_button)
        return header

    def _build_rail(self) -> QWidget:
        rail = QWidget()
        rail.setObjectName("Rail")
        rail.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        rail.setFixedWidth(184)
        layout = QVBoxLayout(rail)
        layout.setContentsMargins(0, 16, 0, 16)
        layout.setSpacing(2)
        self._rail_group = QButtonGroup(self)
        self._rail_group.setExclusive(True)
        self._rail_buttons: list[QPushButton] = []
        for index, name in enumerate(
            ("Home", "Approvals", "Reminders", "Activity", "Privacy", "Settings")
        ):
            item = button(name, name=name)
            item.setProperty("rail", True)
            item.setCheckable(True)
            item.clicked.connect(lambda _=False, i=index: self._stack.setCurrentIndex(i))
            self._rail_group.addButton(item, index)
            self._rail_buttons.append(item)
            layout.addWidget(item)
        self._rail_buttons[0].setChecked(True)
        layout.addStretch(1)
        return rail

    def _build_right_panel(self) -> QWidget:
        panel = QWidget()
        panel.setObjectName("RightPanel")
        panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        panel.setFixedWidth(300)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)
        layout.addWidget(label("Waiting for you", section=True))
        self._waiting = QVBoxLayout()
        self._waiting.setSpacing(6)
        layout.addLayout(self._waiting)
        layout.addSpacing(12)
        layout.addWidget(label("Coming up", section=True))
        self._coming = QVBoxLayout()
        self._coming.setSpacing(6)
        layout.addLayout(self._coming)
        layout.addSpacing(12)
        layout.addWidget(label("What Eva can use", section=True))
        grid = QGridLayout()
        grid.setVerticalSpacing(6)
        for row, (name, state) in enumerate(USE_STRIP):
            grid.addWidget(label(name, muted=True), row, 0)
            value = label(state, state="off")
            value.setAlignment(Qt.AlignmentFlag.AlignRight)
            grid.addWidget(value, row, 1)
        layout.addLayout(grid)
        layout.addStretch(1)
        return panel

    def _build_lock_page(self) -> QWidget:
        page = QWidget()
        page.setProperty("paper", True)
        page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        # A fixed-width column between stretches: a word-wrapped label given an alignment gets
        # its one-line size hint and is clipped, so the column carries the width instead.
        column = QWidget()
        column.setFixedWidth(460)
        inner = QVBoxLayout(column)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(14)
        headline = label("Eva is locked", headline=True)
        headline.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        note = wrapped(
            "Conversation and private panels are hidden. In this build anyone at this PC can "
            "unlock; Windows Hello unlock comes in milestone E1.",
            muted=True,
        )
        note.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.unlock_button = button("Unlock", name="Unlock Eva", kind="primary")
        self.unlock_button.clicked.connect(self._controller.unlock)
        inner.addWidget(headline)
        inner.addWidget(note)
        inner.addWidget(self.unlock_button, 0, Qt.AlignmentFlag.AlignHCenter)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(column)
        row.addStretch(1)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(48, 48, 48, 48)
        layout.addStretch(1)
        layout.addLayout(row)
        layout.addStretch(2)
        return page

    # -- public ---------------------------------------------------------------------------

    def pages(self) -> list[QWidget]:
        return list(self._pages)

    def show_page(self, page: QWidget) -> None:
        index = self._pages.index(page)
        self._stack.setCurrentIndex(index)
        self._rail_buttons[index].setChecked(True)

    def approval_windows(self) -> list[ApprovalWindow]:
        return [w for w in self._approvals.values() if w.isVisible()]

    def review(self, request_id: str) -> None:
        if self._controller.locked:
            return
        view = self._controller.request_view(request_id)
        if view is None:
            return
        window = self._approvals.get(request_id)
        if window is None:
            window = ApprovalWindow(view, self._fonts.mono, self._approve, self._deny)
            self._approvals[request_id] = window
        window.refresh(view)
        window.present()

    def bring_to_front(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def is_content_hidden(self) -> bool:
        return self._stack.currentWidget() is self._lock_page and not self.right_panel.isVisible()

    def set_hide_on_close(self, hide: bool) -> None:
        self._hide_on_close = hide

    def close_all_popups(self) -> None:
        self.overlay.hide()
        self.reminder_popup.hide()
        for window in self._approvals.values():
            window.hide()
            window.deleteLater()
        self._approvals.clear()

    # -- reactions --------------------------------------------------------------------------

    def _approve(self, request_id: str, digest: bytes) -> None:
        self._controller.approve(request_id, digest)

    def _deny(self, request_id: str) -> None:
        self._controller.deny(request_id)

    def _presence(self, state: PresenceState) -> None:
        self.presence_mark.set_state(state)
        self.presence_label.setText(state.label)

    def _motion_changed(self) -> None:
        value = self._controller.core.settings.get("ui.reduce_motion")
        reduce = self._controller.reduce_motion if value is None else bool(value)
        self._controller.reduce_motion = reduce
        self.presence_mark.set_reduce_motion(reduce)
        self.overlay.mark.set_reduce_motion(reduce)

    def _sync_controls(self) -> None:
        paused, locked = self._controller.paused, self._controller.locked
        self.pause_button.setText("Resume" if paused else "Pause everything")
        self.pause_button.setAccessibleName("Resume Eva" if paused else "Pause everything")
        self._pause_bar.setVisible(paused)
        self.lock_button.setVisible(not locked)
        self._rail.setVisible(not locked)
        if locked:
            self._stack.setCurrentWidget(self._lock_page)
            for window in self._approvals.values():
                window.hide()
            self.overlay.hide()
        elif self._stack.currentWidget() is self._lock_page:
            self._stack.setCurrentIndex(max(self._rail_group.checkedId(), 0))
        self._apply_responsive(self.width())
        self._refresh_approval_windows()

    def _refresh_approvals(self) -> None:
        views = [] if self._controller.locked else self._controller.pending()
        count = len(views)
        approvals = self._rail_buttons[1]
        approvals.setText(f"Approvals  {count}" if count else "Approvals")
        approvals.setAccessibleName(f"Approvals, {count} waiting" if count else "Approvals")
        clear_layout(self._waiting)
        if not views:
            self._waiting.addWidget(label("Nothing right now", muted=True))
        for view in views[:3]:
            self._waiting.addWidget(self._waiting_row(view))
        self._refresh_approval_windows()

    def _waiting_row(self, view: RequestView) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        rows = dict(view.rows)
        text = rows.get("Reminder", view.title)
        details = QVBoxLayout()
        details.addWidget(wrapped(text))
        details.addWidget(label(f"Expires in {clock_text(view.seconds_left)}", muted=True))
        review = button("Review", name=f"Review request {view.display_id}", kind="ghost")
        review.clicked.connect(lambda _=False, rid=view.id: self.review(rid))
        layout.addLayout(details, 1)
        layout.addWidget(review)
        return row

    def _refresh_coming_up(self) -> None:
        clear_layout(self._coming)
        upcoming = [r for r in self._controller.reminders() if r.state.value == "scheduled"][:3]
        if not upcoming:
            self._coming.addWidget(label("No reminders", muted=True))
        for reminder in upcoming:
            self._coming.addWidget(wrapped(reminder.title))
            self._coming.addWidget(label(reminder.when_text, muted=True))

    def _refresh_approval_windows(self) -> None:
        for request_id, window in list(self._approvals.items()):
            view = self._controller.request_view(request_id)
            window.refresh(view)
            if not window.isVisible() and (view is None or view.seconds_left == 0):
                window.deleteLater()
                del self._approvals[request_id]
        if self._controller.pending() and not self._controller.locked:
            self._refresh_waiting_countdowns()

    def _refresh_waiting_countdowns(self) -> None:
        views = self._controller.pending()
        for index in range(self._waiting.count()):
            item = self._waiting.itemAt(index)
            row = item.widget() if item is not None else None
            if row is None or index >= len(views):
                continue
            labels = row.findChildren(type(self.presence_label))
            if len(labels) >= 2:
                labels[1].setText(f"Expires in {clock_text(views[index].seconds_left)}")

    def _apply_responsive(self, width: int) -> None:
        self.right_panel.setVisible(width >= RIGHT_PANEL_MIN_WIDTH and not self._controller.locked)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._apply_responsive(event.size().width())

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt override
        if self._hide_on_close:
            event.ignore()
            self.hide()
            return
        self.close_all_popups()
        super().closeEvent(event)
