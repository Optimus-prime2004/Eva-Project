"""Main window (E0.1 §4): sidebar, top bar, notices, the current page, and the lock screen."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent, QResizeEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QMainWindow,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from eva.core.application import DEFAULT_HOTKEY
from eva.desktop.ui.approval_window import ApprovalWindow
from eva.desktop.ui.brand import app_icon
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.onboarding import OnboardingDialog
from eva.desktop.ui.orb import Orb, OrbState
from eva.desktop.ui.overlay import Overlay
from eva.desktop.ui.pages.activity import ActivityPage
from eva.desktop.ui.pages.home import ConversationPage
from eva.desktop.ui.pages.privacy import PrivacyPage
from eva.desktop.ui.pages.reminders import RemindersPage
from eva.desktop.ui.pages.settings import SettingsPage
from eva.desktop.ui.reminder_popup import ReminderPopup
from eva.desktop.ui.sidebar import NAV, Sidebar
from eva.desktop.ui.theme import ThemeManager
from eva.desktop.ui.topbar import TopBar
from eva.desktop.ui.widgets import Banner, button, label, scrolled, wrapped

AUTO_COLLAPSE_WIDTH = 900  # below this the sidebar shows icons only
MIN_WIDTH, MIN_HEIGHT = 480, 296
LOCK_ORB_HEIGHT = 420  # the lock page drops its large orb when shorter than this
SHORT_HEIGHT = 420  # below this there is room for one brief notice, not for several long ones
LOCK_COLUMN = 440
LOCK_MARGIN = 24
TITLES = tuple(name for _icon, name in NAV)
LOCK_TEXT = (
    "Your conversation, reminders and activity are hidden, and Eva refuses private actions "
    "until you unlock."
)
LOCK_DEMO = (
    "Local demo: anyone at this PC can unlock. Windows Hello unlock arrives in milestone E1."
)


class MainWindow(QMainWindow):
    def __init__(
        self,
        controller: DesktopController,
        *,
        data_folder: str = "",
    ) -> None:
        super().__init__()
        self._controller = controller
        self._approvals: dict[str, ApprovalWindow] = {}
        self._hide_on_close = False
        self._onboarding: OnboardingDialog | None = None
        self.setWindowTitle("Eva")
        self.setWindowIcon(app_icon())
        # 1366x768 at 200 % leaves about 683 x 336 for a window, title bar included.
        self.setMinimumSize(MIN_WIDTH, MIN_HEIGHT)
        shortcut = controller.setting("ui.hotkey")
        shortcut = shortcut if isinstance(shortcut, str) else DEFAULT_HOTKEY

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.sidebar = Sidebar(shortcut)
        outer.addWidget(self.sidebar)

        column = QWidget()
        column.setObjectName("Canvas")
        column.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        main = QVBoxLayout(column)
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)
        self.topbar = TopBar(reduce_motion=controller.reduce_motion)
        main.addWidget(self.topbar)
        main.addWidget(self._build_notices())

        self.home = ConversationPage(controller)
        self.reminders_page = RemindersPage(controller)
        self.activity_page = ActivityPage(controller)
        self.privacy_page = PrivacyPage(controller)
        self.settings_page = SettingsPage(controller, data_folder)
        self._lock_page = self._build_lock_page()
        self._stack = QStackedWidget()
        self._pages: list[QWidget] = [
            self.home, self.reminders_page, self.activity_page, self.privacy_page,
            self.settings_page,
        ]  # fmt: skip
        for page in (*self._pages, self._lock_page):
            self._stack.addWidget(page)
        main.addWidget(self._stack, 1)
        outer.addWidget(column, 1)

        # Separate top-level windows (an owned window would hide whenever this one is
        # minimized), so they are deleted with this window explicitly.
        self.overlay = Overlay(controller, self.bring_to_front)
        self.reminder_popup = ReminderPopup(controller, self.bring_to_front)
        self.destroyed.connect(self.overlay.deleteLater)
        self.destroyed.connect(self.reminder_popup.deleteLater)

        # Names the E0 tests and the tray use.
        self.presence_label = self.topbar.status_label
        self.presence_mark = self.topbar.orb
        self.pause_button = self.topbar.pause_button
        self.lock_button = self.topbar.lock_button

        self._wire()
        collapsed = controller.setting("ui.sidebar_collapsed")
        self._user_collapsed = collapsed is True
        theme = controller.setting("ui.theme")
        self.topbar.set_theme_mode(theme if isinstance(theme, str) else "system")
        self.topbar.set_state(controller.presence)
        self._sync_controls()
        self._refresh_retention()
        self.home.input.setFocus()  # takes effect when the window is shown

    # -- construction ---------------------------------------------------------------------

    def _wire(self) -> None:
        c = self._controller
        sidebar, topbar, settings = self.sidebar, self.topbar, self.settings_page
        sidebar.navigate.connect(lambda i: self.show_page(self._pages[i]))
        sidebar.new_conversation.connect(self._new_conversation)
        sidebar.quick_ask.connect(self.overlay.toggle)
        sidebar.collapse_toggled.connect(self._collapse_toggled)
        topbar.theme_requested.connect(self._theme_requested)
        topbar.pause_button.clicked.connect(c.toggle_pause)
        topbar.lock_button.clicked.connect(c.lock)
        self.unlock_button.clicked.connect(c.unlock)
        self.home.review_requested.connect(self.review)
        self.reminders_page.write_requested.connect(self._write)
        settings.theme_changed.connect(self._apply_theme)
        settings.text_scale_changed.connect(self._apply_text_scale)
        settings.motion_changed.connect(c.refresh_motion)
        c.motion_changed.connect(self._motion_changed)
        settings.on_top_changed.connect(self.overlay.set_on_top)
        settings.reset_position.connect(self.overlay.reset_position)
        settings.hotkey_changed.connect(sidebar.set_shortcut)
        settings.onboarding_requested.connect(self.show_onboarding)
        c.presence_changed.connect(topbar.set_state)
        c.controls_changed.connect(self._sync_controls)
        c.approvals_changed.connect(self._refresh_approval_windows)
        c.ticked.connect(self._refresh_approval_windows)
        c.approval_requested.connect(self.review)
        c.error_reported.connect(self.show_error_notice)
        c.retention_changed.connect(self._refresh_retention)
        c.settings_changed.connect(self._setting_changed)
        c.data_deleted.connect(self._data_deleted)

    def _build_notices(self) -> QWidget:
        holder = QWidget()
        box = QVBoxLayout(holder)
        box.setContentsMargins(24, 0, 24, 0)
        box.setSpacing(8)
        self.paused_banner = Banner(
            "warning",
            "New requests are blocked and reminder text is hidden until you resume.",
            title="Eva is paused",
        )
        resume = self.paused_banner.add_action(button("Resume", name="Resume Eva", kind="primary"))
        resume.clicked.connect(self._controller.toggle_pause)
        self.retention_banner = Banner(
            "warning",
            "Your PC's clock moved ahead since Eva last cleaned up. Check it, then confirm in "
            "Privacy and security.",
            title="Automatic clean-up is on hold",
        )
        review = self.retention_banner.add_action(button("Review", name="Review clean-up"))
        review.clicked.connect(lambda: self.show_page(self.privacy_page))
        self.error_banner = Banner(
            "error",
            "Eva wrote it to its log without any of your text. If it keeps happening, restart Eva.",
            title="Something went wrong inside Eva",
        )
        dismiss = self.error_banner.add_action(button("Dismiss", name="Dismiss the error notice"))
        dismiss.clicked.connect(self._dismiss_error)
        for banner in (self.paused_banner, self.retention_banner, self.error_banner):
            banner.hide()
            box.addWidget(banner)
        self._noticed = {self.error_banner: False, self.paused_banner: False,
                         self.retention_banner: False}  # fmt: skip
        holder.setContentsMargins(0, 0, 0, 0)
        self._notices = holder
        return holder

    def _build_lock_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("LockPage")
        # A fixed-width column between stretches: a word-wrapped label given an alignment gets
        # its one-line size hint and is clipped, so the column carries the width instead.
        column = QWidget()
        column.setFixedWidth(LOCK_COLUMN)
        self._lock_column = column
        inner = QVBoxLayout(column)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(12)
        self.lock_orb = Orb(104, reduce_motion=True)
        self.lock_orb.set_state(OrbState.LOCKED)
        inner.addWidget(self.lock_orb, 0, Qt.AlignmentFlag.AlignHCenter)
        self.lock_headline = label("Eva is locked", role="title")
        self.lock_headline.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        inner.addWidget(self.lock_headline)
        note = wrapped(LOCK_TEXT, role="muted")
        note.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        inner.addWidget(note)
        demo = wrapped(LOCK_DEMO, tone="warning")
        demo.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        inner.addWidget(demo)
        inner.addSpacing(6)
        self.unlock_button = button("Unlock (local demo)", name="Unlock Eva", kind="primary")
        self.unlock_button.setMinimumWidth(200)
        inner.addWidget(self.unlock_button, 0, Qt.AlignmentFlag.AlignHCenter)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(column)
        row.addStretch(1)
        content = QWidget()
        layout = QVBoxLayout(content)
        self._lock_layout = layout
        layout.setContentsMargins(LOCK_MARGIN, 8, LOCK_MARGIN, 8)
        layout.addStretch(1)
        layout.addLayout(row)
        layout.addStretch(2)
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrolled(content, "LockScroll"))
        return page

    # -- public ---------------------------------------------------------------------------

    def pages(self) -> list[QWidget]:
        return list(self._pages)

    def show_page(self, page: QWidget) -> None:
        if self._controller.locked:
            return
        index = self._pages.index(page)
        self._stack.setCurrentIndex(index)
        self.sidebar.set_current(index)
        self.topbar.set_title(TITLES[index])
        self._controller.touch()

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
            window = ApprovalWindow(view, self._approve, self._deny, self._closed)
            self._approvals[request_id] = window
        window.refresh(view)
        window.present()

    def bring_to_front(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def is_content_hidden(self) -> bool:
        return self._stack.currentWidget() is self._lock_page and not self.sidebar.isVisible()

    def set_hide_on_close(self, hide: bool) -> None:
        self._hide_on_close = hide

    def close_all_popups(self) -> None:
        self.overlay.hide()
        self.reminder_popup.hide()
        if self._onboarding is not None:
            self._onboarding.done(0)
            self._onboarding = None
        for window in self._approvals.values():
            window.hide()
            window.deleteLater()
        self._approvals.clear()

    def show_error_notice(self) -> None:
        self._notify(self.error_banner, True)

    def _dismiss_error(self) -> None:
        self._notify(self.error_banner, False)

    def maybe_onboard(self) -> OnboardingDialog | None:
        """The welcome tour, the first time Eva runs (and after all data is deleted)."""
        if self._controller.locked or self._controller.setting("ui.onboarded") is True:
            return None
        return self.show_onboarding()

    def show_onboarding(self) -> OnboardingDialog | None:
        if self._controller.locked:
            return None
        if self._onboarding is not None and self._onboarding.isVisible():
            return self._onboarding
        shortcut = self._controller.setting("ui.hotkey")
        dialog = OnboardingDialog(
            self._controller, shortcut if isinstance(shortcut, str) else DEFAULT_HOTKEY, self
        )
        dialog.theme_chosen.connect(self._apply_theme)
        dialog.finished_tour.connect(self._after_onboarding)
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        dialog.show()
        self._onboarding = dialog
        return dialog

    # -- reactions --------------------------------------------------------------------------

    def _approve(self, request_id: str, digest: bytes) -> None:
        self._controller.approve(request_id, digest)

    def _deny(self, request_id: str) -> None:
        self._controller.deny(request_id)

    def _closed(self, request_id: str) -> None:
        self._controller.cancel_request(request_id)

    def _data_deleted(self) -> None:
        QTimer.singleShot(0, self, self.maybe_onboard)  # once the delete has settled

    def _new_conversation(self) -> None:
        self._controller.new_conversation()
        self.show_page(self.home)
        self.home.input.setFocus()

    def _write(self, text: str) -> None:
        self.show_page(self.home)
        self.home.suggest(text)

    def _after_onboarding(self) -> None:
        self._controller.refresh_motion()
        self.home.refresh_greeting()
        self.settings_page.load()

    def _theme_requested(self, mode: str) -> None:
        if self._controller.set_setting("ui.theme", mode):
            self._apply_theme(mode)

    def _apply_theme(self, mode: str) -> None:
        manager = ThemeManager.instance()
        if manager is not None:
            manager.apply(mode)
        self.topbar.set_theme_mode(mode)
        self.settings_page.theme_control.set_value(mode)

    def _apply_text_scale(self, scale: int) -> None:
        manager = ThemeManager.instance()
        if manager is not None:
            manager.apply(text_scale=scale)

    def _motion_changed(self) -> None:
        for orb in (self.topbar.orb, self.home.hero_orb, self.overlay.mark):
            orb.set_reduce_motion(self._controller.reduce_motion)

    def _collapse_toggled(self, collapsed: bool) -> None:
        self._user_collapsed = collapsed
        self._controller.set_setting("ui.sidebar_collapsed", collapsed)

    def _setting_changed(self, key: str) -> None:
        if key != "*":
            return
        # Everything was reset (delete all data): follow the defaults again.
        theme = self._controller.setting("ui.theme")
        scale = self._controller.setting("ui.text_scale")
        mode = theme if isinstance(theme, str) else "system"
        manager = ThemeManager.instance()
        if manager is not None:
            manager.apply(mode, text_scale=scale if isinstance(scale, int) else 100)
        self.topbar.set_theme_mode(mode)
        self._user_collapsed = self._controller.setting("ui.sidebar_collapsed") is True
        self._apply_responsive(self.width())
        self.overlay.set_on_top(self._controller.setting("ui.quick_ask_on_top") is not False)
        self._controller.refresh_motion()
        hotkey = self._controller.setting("ui.hotkey")
        if isinstance(hotkey, str):
            self.settings_page.hotkey_changed.emit(hotkey)

    def _sync_controls(self) -> None:
        paused, locked = self._controller.paused, self._controller.locked
        self.topbar.set_paused(paused)
        self.topbar.set_locked(locked)
        self._notify(self.paused_banner, paused and not locked)
        self.sidebar.setVisible(not locked)
        if paused and not locked:  # pausing canceled them; their details leave the screen too
            for request_id in list(self._approvals):
                self._close_approval(request_id)
        if locked:
            self._stack.setCurrentWidget(self._lock_page)
            self.topbar.set_title("Locked")
            for window in self._approvals.values():
                window.hide()
            self.overlay.hide()
            if self._onboarding is not None:
                self._onboarding.hide()
        elif self._stack.currentWidget() is self._lock_page:
            index = max(0, [b.isChecked() for b in self.sidebar.nav_buttons()].index(True))
            self._stack.setCurrentIndex(index)
            self.topbar.set_title(TITLES[index])
            self.home.refresh_greeting()
            self.settings_page.load()
            self.privacy_page.refresh()
        self._refresh_retention()
        self._apply_responsive(self.width())
        self._refresh_approval_windows()
        self._fit_lock_page()

    def _refresh_retention(self) -> None:
        held = not self._controller.locked and self._controller.retention_status().held
        self._notify(self.retention_banner, held)

    def _refresh_approval_windows(self) -> None:
        for request_id, window in list(self._approvals.items()):
            view = self._controller.request_view(request_id)
            if view is None and not self._controller.locked:
                self._close_approval(request_id)  # deleted with Eva's data
                continue
            window.refresh(view)
            if not window.isVisible() and (view is None or view.seconds_left == 0):
                window.deleteLater()
                del self._approvals[request_id]

    def _close_approval(self, request_id: str) -> None:
        window = self._approvals.pop(request_id)
        window.hide()  # hide, not close: closing would cancel, and the request is settled
        window.deleteLater()

    def _apply_responsive(self, width: int) -> None:
        self.sidebar.set_collapsed(self._user_collapsed or width < AUTO_COLLAPSE_WIDTH)

    def _notify(self, banner: Banner, wanted: bool) -> None:
        self._noticed[banner] = wanted
        self._lay_out_notices()

    def _lay_out_notices(self) -> None:
        """Every notice in full when there is room. A short window shows one at a time, the most
        pressing first, as a title with its buttons; on the lock screen Unlock has the room."""
        short = self.height() < SHORT_HEIGHT
        room = 0 if short and self._controller.locked else 1 if short else len(self._noticed)
        for banner, wanted in self._noticed.items():
            show = wanted and room > 0
            room -= show
            banner.set_brief(short)
            banner.setVisible(show)
        gap = 0 if not any(not b.isHidden() for b in self._noticed) else 6 if short else 12
        self._notices.setContentsMargins(0, gap, 0, gap // 2)

    def _fit_lock_page(self) -> None:
        """Unlock stays on show without scrolling. A short window gives up the large orb first,
        then the headline: the top bar says "Locked" too. The demo notice always stays."""
        self._lock_column.setFixedWidth(min(LOCK_COLUMN, self.width() - 2 * LOCK_MARGIN))
        self.lock_orb.setVisible(self.height() >= LOCK_ORB_HEIGHT)
        self.lock_headline.setVisible(True)
        needed = self._lock_layout.totalHeightForWidth(self.width())
        self.lock_headline.setVisible(needed <= self.height() - self.topbar.sizeHint().height())

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._apply_responsive(event.size().width())
        self._lay_out_notices()
        self._fit_lock_page()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt override
        if self._hide_on_close:
            event.ignore()
            self.hide()
            return
        self.close_all_popups()
        super().closeEvent(event)
