"""Main window (E0.1 §4): sidebar, top bar, notices, the current page, and the lock screen."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import (
    QCloseEvent,
    QKeyEvent,
    QKeySequence,
    QResizeEvent,
    QShortcut,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QMainWindow,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from eva.core.application import DEFAULT_HOTKEY, ApproveOutcome, Compose, IdentityState
from eva.core.domain.states import RequestState
from eva.desktop.ui.approval_window import NOT_VERIFIED_TEXT, ApprovalWindow
from eva.desktop.ui.brand import app_icon
from eva.desktop.ui.compose_dialog import ComposeDialog
from eva.desktop.ui.controller import NOT_VERIFIED, DesktopController, failure_text
from eva.desktop.ui.core3d.core import START_SECONDS
from eva.desktop.ui.dialogs import Confirmation, ask_confirmation, take_back_questions
from eva.desktop.ui.floating import FloatingAssistant
from eva.desktop.ui.hands_overlay import HandsOverlay
from eva.desktop.ui.identity_dialogs import FRESH_START, RecoveryDialog, SetupDialog, Step
from eva.desktop.ui.onboarding import OnboardingDialog
from eva.desktop.ui.overlay import Overlay
from eva.desktop.ui.pages.activity import ActivityPage
from eva.desktop.ui.pages.contacts import ContactsPage
from eva.desktop.ui.pages.home import ConversationPage
from eva.desktop.ui.pages.lock import LockPage
from eva.desktop.ui.pages.memory import MemoryPage
from eva.desktop.ui.pages.planner import PlannerPage
from eva.desktop.ui.pages.privacy import PrivacyPage
from eva.desktop.ui.pages.reminders import RemindersPage
from eva.desktop.ui.pages.settings import SettingsPage
from eva.desktop.ui.pages.workspaces import SidePanel, WorkspacesPage
from eva.desktop.ui.reminder_popup import ReminderPopup
from eva.desktop.ui.sidebar import NAV, Sidebar
from eva.desktop.ui.theme import ThemeManager
from eva.desktop.ui.topbar import TopBar
from eva.desktop.ui.widgets import Banner, button, wrapped

AUTO_COLLAPSE_WIDTH = 900  # below this the sidebar shows icons only
PANEL_WIDTH = 1080  # from this width the workspace layout has room for its panel
MIN_WIDTH, MIN_HEIGHT = 480, 296
SHORT_HEIGHT = 420  # below this there is room for one brief notice, not for several long ones
TITLES = tuple(name for _icon, name in NAV)
SETUP_NOTICE = (
    "Set up Windows Hello to use reminders",
    "Eva is in restricted setup mode: until it can check that it is you, private data stays closed "
    "and nothing is created.",
)
CODE_NOTICE = (
    "You have no recovery code yet",
    "Without one, a PIN reset or a new PC would leave your data closed for good.",
)
RECOVERY_LEAD = (
    "The right code lets you set up Windows Hello again. By itself it does not unlock Eva or "
    "approve anything. After five wrong codes you have to wait between tries."
)
NO_CODE_LEAD = (
    "Try Windows Hello again first. If Windows no longer has Eva's key, for example after a PIN "
    "reset, Eva can't open this data again, because there is no recovery code for it. Eva can set "
    "the data aside, without deleting it, and start fresh."
)
COPIES_NOTICE = (
    " Eva also keeps a copy of your data from before the upgrade for 7 days. The earlier version "
    "opens it without Windows Hello; you can delete it in Privacy and security."
)
LOCK_HINT = "Lock Eva"
LOCK_BEFORE_SETUP = "Lock Eva. Only setting up Windows Hello ends it."
PAUSED_TEXT = "New requests are blocked and reminder text is hidden until you resume."
PRIVATE_TEXT = (
    "Reminder text stays out of notices. What you type stays on Home until you start a new "
    "conversation."
)
DEMO_TEXT = "Demo: synthetic data only, no real authentication."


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
        self._tour_waits = False
        self._was_maximized = False
        self._identity_dialog: SetupDialog | RecoveryDialog | None = None
        controller.prompt_window = self._prompt_window
        self.ask: Callable[[Confirmation], bool] = lambda c: ask_confirmation(self, c)
        self.setWindowTitle("Eva (demo)" if controller.demo else "Eva")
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
        self.demo_strip = wrapped(DEMO_TEXT)
        self.demo_strip.setObjectName("DemoStrip")
        self.demo_strip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if not controller.demo:  # showing it here, before it has a parent, would flash a window
            self.demo_strip.hide()
        main.addWidget(self.demo_strip)
        self.topbar = TopBar(reduce_motion=controller.reduce_motion)
        main.addWidget(self.topbar)
        main.addWidget(self._build_notices())

        self.home = ConversationPage(controller)
        self.reminders_page = RemindersPage(controller)
        self.planner_page = PlannerPage(controller)
        self.contacts_page = ContactsPage(controller)
        self.compose: ComposeDialog | None = None
        self.memory_page = MemoryPage(controller)
        self.workspaces_page = WorkspacesPage(controller)
        self.activity_page = ActivityPage(controller)
        self.privacy_page = PrivacyPage(controller)
        self.settings_page = SettingsPage(controller, data_folder)
        self._lock_page = self.lock_page = LockPage(controller)
        self._stack = QStackedWidget()
        self._pages: list[QWidget] = [
            self.home, self.reminders_page, self.planner_page, self.contacts_page,
            self.memory_page, self.workspaces_page, self.activity_page, self.privacy_page,
            self.settings_page,
        ]  # fmt: skip
        for page in (*self._pages, self._lock_page):
            self._stack.addWidget(page)
        self.side_panel = SidePanel(controller)
        self.side_panel.hide()
        middle = QHBoxLayout()
        middle.setSpacing(0)
        middle.addWidget(self._stack, 1)
        middle.addWidget(self.side_panel)
        main.addLayout(middle, 1)
        outer.addWidget(column, 1)

        # Separate top-level windows (an owned window would hide whenever this one is
        # minimized), so they are deleted with this window explicitly.
        self.overlay = Overlay(controller, self.bring_to_front)
        self.reminder_popup = ReminderPopup(controller, self.bring_to_front)
        self.floating = FloatingAssistant(controller, self.bring_to_front, self.show_voice_settings)
        self.hands = HandsOverlay(controller, self._review_waiting)
        self.destroyed.connect(self.hands.deleteLater)
        self.destroyed.connect(self.overlay.deleteLater)
        self.destroyed.connect(self.reminder_popup.deleteLater)
        self.destroyed.connect(self.floating.deleteLater)

        # Names the E0 tests and the tray use.
        self.presence_label = self.topbar.status_label
        self.presence_mark = self.topbar.orb
        self.pause_button = self.topbar.pause_button
        self.lock_button = self.topbar.lock_button
        self.unlock_button = self.lock_page.unlock_button

        self._wire()
        collapsed = controller.setting("ui.sidebar_collapsed")
        self._user_collapsed = collapsed is True
        theme = controller.setting("ui.theme")
        self.topbar.set_theme_mode(theme if isinstance(theme, str) else "system")
        self.topbar.set_state(controller.presence)
        self._show_senses()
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
        c.resume_refused.connect(self.paused_banner.set_text)
        topbar.lock_button.clicked.connect(c.lock)
        self.lock_page.unlock_requested.connect(self.unlock)
        self.lock_page.setup_requested.connect(self.show_setup)
        self.lock_page.recovery_requested.connect(self.show_recovery)
        self.lock_page.fresh_start_requested.connect(self.show_no_way_back)
        self.reminders_page.setup_requested.connect(self.show_setup)
        self.privacy_page.setup_requested.connect(self.show_setup)
        self.privacy_page.code_requested.connect(self.show_recovery_code)
        self.home.review_requested.connect(self.review)
        self.side_panel.review_requested.connect(self.review)
        self.home.voice_setup_requested.connect(self.show_voice_settings)
        self.overlay.talk_button.set_up.connect(self.show_voice_settings)
        self.memory_page.setup_requested.connect(self.show_setup)
        self.planner_page.setup_requested.connect(self.show_setup)
        self.contacts_page.setup_requested.connect(self.show_setup)
        for page in (self.contacts_page, self.home):
            page.compose_requested.connect(self.write_message)
        for signal in (c.controls_changed, c.conversation_reset, c.data_deleted, c.owner_left):
            signal.connect(self._close_message)
        self.home.opened_file.connect(self._ask_about_file)
        c.tools.busy_changed.connect(self._show_senses)
        self.workspaces_page.view.setup_requested.connect(self.show_setup)
        for view in (self.workspaces_page.view, self.side_panel.view):
            view.ask_requested.connect(self._ask_about_file)
        topbar.full_screen_requested.connect(self.toggle_full_screen)
        QShortcut(QKeySequence("F11"), self, self.toggle_full_screen)
        c.check_words.connect(self._check_words)
        c.voice.listening_changed.connect(lambda _on: self._show_senses())
        c.hands.stage_changed.connect(lambda _stage: self._show_senses())
        c.hands.microphone_changed.connect(lambda _on: self._show_senses())
        self.floating.converse_requested.connect(self.converse)
        self._stack.currentChanged.connect(lambda _i: self._show_panel())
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
        c.owner_left.connect(self._owner_left)
        c.approvals_changed.connect(self._refresh_approval_windows)
        c.ticked.connect(self._refresh_approval_windows)
        c.approval_requested.connect(self.review)
        c.error_reported.connect(self.show_error_notice)
        c.retention_changed.connect(self._refresh_retention)
        c.settings_changed.connect(self._setting_changed)
        c.data_deleted.connect(self._data_deleted)
        c.identity_changed.connect(self._refresh_identity)
        c.asking_changed.connect(self._asking)

    def _build_notices(self) -> QWidget:
        holder = QWidget()
        box = QVBoxLayout(holder)
        box.setContentsMargins(24, 0, 24, 0)
        box.setSpacing(8)
        self.paused_banner = Banner(
            "warning",
            PAUSED_TEXT,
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
        self.asking_banner = Banner(
            "info",
            "If you don't see it, look behind this window or in the taskbar.",
            title="Answer the Windows Hello prompt",
        )
        self.identity_banner = Banner("info")
        self.identity_button = self.identity_banner.add_action(button("Set up", kind="primary"))
        self.identity_button.clicked.connect(self._set_up)
        self.private_banner = Banner(
            "info",
            PRIVATE_TEXT,
            title="Private mode is on",
        )
        leave = self.private_banner.add_action(button("Turn off", name="Turn Private mode off"))
        leave.clicked.connect(lambda: self._controller.set_private(False, self._left_private))
        # The most pressing first: a short window shows only one.
        self._noticed = dict.fromkeys(
            (
                self.error_banner,
                self.asking_banner,
                self.paused_banner,
                self.identity_banner,
                self.retention_banner,
                self.private_banner,
            ),
            False,
        )
        for banner in self._noticed:
            banner.hide()
            box.addWidget(banner)
        holder.setContentsMargins(0, 0, 0, 0)
        self._notices = holder
        return holder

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

    def open_up(self) -> None:
        """Eva has just started: its core assembles, once. Everything already works meanwhile, and
        a key or a click ends the show."""
        self.home.hero_orb.wake(START_SECONDS)
        self._controller.voice.chime("startup")
        app = QApplication.instance()
        if app is not None and self.home.hero_orb.waking:
            app.installEventFilter(self)
            QTimer.singleShot(round(START_SECONDS * 1000), self, self._opened)

    def _opened(self) -> None:
        self.home.hero_orb.skip()
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt override
        if event.type() in (QEvent.Type.KeyPress, QEvent.Type.MouseButtonPress):
            self._opened()
        return False  # what was pressed still counts

    def toggle_full_screen(self) -> None:
        if self.isFullScreen():
            self._leave_full_screen()
        else:
            self._was_maximized = self.isMaximized()
            self.showFullScreen()

    def _leave_full_screen(self) -> None:
        if self.isFullScreen():
            if self._was_maximized:
                self.showMaximized()
            else:
                self.showNormal()

    def show_voice_settings(self) -> None:
        self.bring_to_front()
        self.show_page(self.settings_page)
        QTimer.singleShot(0, self, self.settings_page.show_voice)

    def _ask_about_file(self) -> None:
        self.show_page(self.home)
        self.home.input.setFocus()

    def _check_words(self, text: str) -> None:
        """What Eva heard, and isn't sure of, goes where the owner is typing."""
        if not self.overlay.isVisible() and not (self.isVisible() and self.isActiveWindow()):
            self.overlay.toggle()
        if self.overlay.isVisible():
            self.overlay.check_words(text)
            return
        self.show_page(self.home)
        self.home.check_words(text)

    def _show_senses(self) -> None:
        """What answers, and whether the microphone can be opened or is open."""
        c = self._controller
        model = c.setting("ai.model") if c.setting("ai.provider") != "off" else None
        self.topbar.set_model(model if isinstance(model, str) and model else None)
        self.topbar.set_microphone(
            allowed=c.voice.settings.microphone,
            listening=c.voice.listening or (c.hands.microphone_open and c.hands.active),
            waiting=c.hands.microphone_open,
        )
        self.topbar.set_online(c.setting("live.on") is True)
        self.topbar.set_screen(allowed=c.tools.may_read_screen, active=c.tools.screen.active)

    def converse(self) -> None:
        """Talk with Eva hands-free. Without a microphone it shows where to switch it on."""
        c = self._controller
        if c.locked or c.paused:
            self.bring_to_front()
        elif not c.voice.may_listen:
            self.bring_to_front()
            self.show_voice_settings()
        else:
            c.converse()

    def _review_waiting(self) -> None:
        for view in self._controller.pending():
            self.review(view.id)
            return

    def _show_panel(self) -> None:
        self.side_panel.setVisible(
            self._controller.setting("ui.layout") == "workspace"
            and self._stack.currentWidget() is self.home
            and self.width() >= PANEL_WIDTH
        )

    def bring_to_front(self) -> None:
        if self.isMinimized() or not self.isVisible():
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def is_content_hidden(self) -> bool:
        return self._stack.currentWidget() is self._lock_page and not self.sidebar.isVisible()

    def set_hide_on_close(self, hide: bool) -> None:
        self._hide_on_close = hide

    # -- the owner --------------------------------------------------------------------------

    def _prompt_window(self) -> int:
        """The window a Windows Hello prompt belongs to: the one the owner is using."""
        active = QApplication.activeWindow()
        return int((active or self).winId())

    def unlock(self) -> None:
        self.bring_to_front()
        if self._controller.identity in (IdentityState.NOT_SET_UP, IdentityState.DAMAGED):
            return  # the lock screen offers the only way there is
        self._controller.unlock(lambda _result, problem: self.lock_page.say(problem))

    def pause_or_resume(self) -> None:
        """From the tray. Resuming asks Windows Hello, which shows its prompt reliably only for a
        window in front, and the answer is told here."""
        if self._controller.paused:
            self.bring_to_front()
        self._controller.toggle_pause()

    def show_setup(self) -> SetupDialog:
        return self._open_setup(Step.HELLO)

    def show_recovery_code(self) -> SetupDialog:
        return self._open_setup(Step.CODE)

    def _set_up(self) -> None:
        self._open_setup(Step.HELLO if self._controller.needs_setup else Step.CODE)

    def _open_setup(self, start: Step) -> SetupDialog:
        dialog = SetupDialog(self._controller, self, start=start)
        self._present(dialog)
        return dialog

    def show_recovery(self) -> RecoveryDialog:
        dialog = RecoveryDialog(
            self,
            lead=RECOVERY_LEAD,
            check=self._controller.use_recovery_code,
            wait=self._controller.recovery_wait,
            hide_from_capture=self._controller.hide_from_capture,
        )
        dialog.set_watched(self._controller.watched)
        dialog.accepted.connect(lambda: QTimer.singleShot(0, self, self.show_setup))
        dialog.fresh_start.connect(self._fresh_start)
        self._present(dialog)
        return dialog

    def show_no_way_back(self) -> RecoveryDialog:
        """Windows Hello is lost and there is no code: only a fresh start is left."""
        dialog = RecoveryDialog(self, lead=NO_CODE_LEAD, check=None, title="Start fresh?")
        dialog.fresh_start.connect(self._fresh_start)
        self._present(dialog)
        return dialog

    def _present(self, dialog: SetupDialog | RecoveryDialog) -> None:
        if self._identity_dialog is not None:
            self._identity_dialog.done(0)
        self._identity_dialog = dialog
        dialog.finished.connect(lambda _code: self._dialog_done(dialog))
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        dialog.show()

    def _dialog_done(self, dialog: SetupDialog | RecoveryDialog) -> None:
        if self._identity_dialog is dialog:
            self._identity_dialog = None
        dialog.deleteLater()

    def _fresh_start(self) -> None:
        if self.ask(FRESH_START):
            self._controller.request_fresh_start()

    def _refresh_identity(self) -> None:
        state, locked = self._controller.identity, self._controller.locked
        if state is IdentityState.NOT_SET_UP:
            title, text = SETUP_NOTICE
            self.identity_button.setText("Set up Windows Hello")
        else:
            title, text = CODE_NOTICE
            if state is IdentityState.UNFINISHED and self._controller.upgrade_copies():
                text += COPIES_NOTICE
            self.identity_button.setText("Create a recovery code")
        self.identity_banner.set_title(title)
        self.identity_banner.set_text(text)
        wanted = state in (IdentityState.NOT_SET_UP, IdentityState.UNFINISHED)
        self._notify(self.identity_banner, wanted and not locked)
        hint = LOCK_BEFORE_SETUP if state is IdentityState.NOT_SET_UP else LOCK_HINT
        for lock in (self.topbar.lock_button, self.overlay.lock_button):
            lock.setToolTip(hint)
        self._notify(self.private_banner, self._controller.private and not locked)

    def _asking(self, asking: bool) -> None:
        self._notify(self.asking_banner, asking)

    def _left_private(self, _result: None, problem: str) -> None:
        self.private_banner.set_text(problem or PRIVATE_TEXT)

    def close_all_popups(self) -> None:
        if self._identity_dialog is not None:
            self._identity_dialog.done(0)
        self.overlay.hide()
        self.reminder_popup.hide()
        self.floating.hide()
        self.hands.hide()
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

    def _missed_tour(self) -> None:
        """Eva was locked when the tour was due: at its first start, say."""
        self._tour_waits = not self.isVisible()  # in the tray: when the window opens
        if self.isVisible() and self._identity_dialog is None:
            self.maybe_onboard()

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
        dialog.finished_tour.connect(lambda: QTimer.singleShot(0, self, self._offer_setup))
        dialog.show()
        self._onboarding = dialog
        return dialog

    def offer_start_up_help(self) -> None:
        """Once the window is up: the tour the first time, then setting up Windows Hello."""
        if self.maybe_onboard() is None:
            self._offer_setup()

    def _offer_setup(self) -> None:
        """Also right after the recovery code opened the data at start-up: the code allows it."""
        if self._controller.core.may_enrol and not self._controller.demo and self.isVisible():
            self.show_setup()

    # -- reactions --------------------------------------------------------------------------

    def _approve(self, request_id: str, digest: bytes) -> str:
        def settled(outcome: ApproveOutcome) -> None:
            window = self._approvals.get(request_id)
            if window is None:
                return
            if outcome.ok:
                window.hide()
            elif outcome.code == NOT_VERIFIED:
                window.explain(NOT_VERIFIED_TEXT)
            else:  # Windows Hello said yes, but the request could not run any more
                window.explain(failure_text(outcome.code))

        return self._controller.approve(request_id, digest, settled).code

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
        cores = (
            *self.home.cores(),
            self.overlay.mark,
            self.floating.core,
            self.lock_page.orb,
            self.hands.core,
        )
        for orb in (self.topbar.orb, *cores):
            orb.set_reduce_motion(self._controller.reduce_motion)

    def _collapse_toggled(self, collapsed: bool) -> None:
        self._user_collapsed = collapsed
        self._controller.set_setting("ui.sidebar_collapsed", collapsed)

    def _setting_changed(self, key: str) -> None:
        self._show_senses()
        self._show_panel()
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
        if not paused:
            self.paused_banner.set_text(PAUSED_TEXT)  # without an earlier refusal
        self._notify(self.paused_banner, paused and not locked)
        self.sidebar.setVisible(not locked)
        if paused and not locked:  # pausing canceled them; their details leave the screen too
            for request_id in list(self._approvals):
                self._close_approval(request_id)
        if isinstance(self._identity_dialog, RecoveryDialog):
            self._identity_dialog.set_watched(self._controller.watched)
        if locked:
            take_back_questions()  # one left open would also block the way to unlock
            self._stack.setCurrentWidget(self._lock_page)
            self.topbar.set_title("Locked")
            for window in self._approvals.values():
                window.hide()
            self.overlay.hide()
            if self._onboarding is not None:
                self._onboarding.hide()
            if self._controller.lockdown and self._identity_dialog is not None:
                self._identity_dialog.done(0)
            if isinstance(self._identity_dialog, RecoveryDialog):
                self._identity_dialog.forget()
        elif self._stack.currentWidget() is self._lock_page:
            index = max(0, [b.isChecked() for b in self.sidebar.nav_buttons()].index(True))
            self._stack.setCurrentIndex(index)
            self.topbar.set_title(TITLES[index])
            self.home.refresh_greeting()
            self.settings_page.load()
            self.privacy_page.refresh()
            QTimer.singleShot(0, self, self._missed_tour)
        self._refresh_retention()
        self._refresh_identity()
        self._apply_responsive(self.width())
        self._refresh_approval_windows()
        self._fit_lock_page()

    def write_message(self, draft: Compose) -> None:
        """Open the window a message is written in. One at a time."""
        self._close_message()
        self._controller.drop_question()
        self.compose = ComposeDialog(self, self._controller, draft)
        self.compose.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.compose.finished.connect(self._message_closed)
        self.compose.show()

    def _message_closed(self) -> None:
        self.compose = None

    def _close_message(self) -> None:
        """Paused, locked, private, a new conversation: what was being written goes."""
        if self.compose is not None:
            self.compose.reject()

    def _owner_left(self) -> None:
        """Windows locked, slept or switched user. An owner's lock hides the rest; before there is
        an owner, what was open or typed goes, and the way to set up is what is left."""
        take_back_questions()
        if not self._controller.needs_setup:
            return
        self.overlay.hide()
        self.settings_page.forget()
        self.memory_page.forget()
        self.planner_page.forget()
        self.contacts_page.forget()
        if not self._controller.locked:
            self.show_page(self.home)

    def _refresh_retention(self) -> None:
        held = (
            not (self._controller.locked or self._controller.needs_setup)
            and self._controller.retention_status().held
        )
        self._notify(self.retention_banner, held)

    def _refresh_approval_windows(self) -> None:
        for request_id, window in list(self._approvals.items()):
            view = self._controller.request_view(request_id)
            if view is None and not self._controller.locked:
                self._close_approval(request_id)  # deleted with Eva's data
                continue
            if view is not None and view.state is RequestState.DENIED:
                self._close_approval(request_id)  # the owner's own no, here or spoken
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
        self._show_panel()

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
        above = self.topbar.height()
        if not self.demo_strip.isHidden():
            above += self.demo_strip.heightForWidth(self.width())
        self.lock_page.fit(self.width(), self.height(), above)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._apply_responsive(event.size().width())
        self.topbar.set_short(self.height() < SHORT_HEIGHT)
        self._lay_out_notices()
        self._fit_lock_page()

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        if self._tour_waits:
            QTimer.singleShot(0, self, self._missed_tour)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        # Not a shortcut: that would take Escape away from Eva's other windows.
        if event.key() == Qt.Key.Key_Escape and self.isFullScreen():
            self._leave_full_screen()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt override
        if self._hide_on_close:
            event.ignore()
            self.hide()
            return
        self.close_all_popups()
        super().closeEvent(event)
