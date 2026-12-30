"""Composition root: builds the store, core and desktop UI, then runs the Qt event loop."""

from __future__ import annotations

import logging
import platform
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from types import TracebackType

from PySide6.QtCore import (
    QCoreApplication,
    QLockFile,
    QObject,
    QTimer,
    QtMsgType,
    Signal,
    qInstallMessageHandler,
    qVersion,
)
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QSystemTrayIcon, QWidget

from eva import __version__
from eva.core.application import CodeCheck, EvaCore, OwnerVerifier
from eva.core.clock import Clock, SystemClock
from eva.desktop.ui.ai_desk import LocalModel
from eva.desktop.ui.brand import app_icon
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.core3d.renderer import Renderer
from eva.desktop.ui.dialogs import ask_confirmation, take_back_questions
from eva.desktop.ui.fonts import load_fonts
from eva.desktop.ui.identity_dialogs import FRESH_START, RecoveryDialog
from eva.desktop.ui.instance import LeftoverLockError, acquire_instance_lock
from eva.desktop.ui.main_window import MainWindow
from eva.desktop.ui.screen_desk import QtGrabber, ScreenDesk
from eva.desktop.ui.theme import install_theme
from eva.desktop.ui.tools_desk import Ask
from eva.desktop.ui.tray import EvaTray
from eva.desktop.ui.voice_desk import VoiceKit
from eva.infra.ai.ollama import OllamaModel
from eva.infra.live import ask_online
from eva.infra.logging_setup import close_logging, configure_logging, log_event
from eva.infra.paths import DataLayout, DemoFolderError, data_dir, ensure_layout
from eva.infra.security.keyring import (
    KeyMismatchError,
    KeyMissingError,
    KeyProtector,
    KeyRing,
    KeyUnavailableError,
)
from eva.infra.security.recovery import (
    AttemptLimiter,
    FileRecoveryVault,
    recovery_file,
    restore_key,
    settle_key_change,
    try_code,
)
from eva.infra.speech.client import AllVoices, EvaRecogniser, EvaVoices, speech_home
from eva.infra.speech.speakers import speaker_prints
from eva.infra.speech.wake import wake_phrases
from eva.infra.storage.fresh_start import FreshStartReport, put_back, set_aside
from eva.infra.storage.migrator import MigrationError
from eva.infra.storage.reset import ResetReport, factory_reset
from eva.infra.storage.store import (
    FolderKindError,
    SqliteStore,
    open_store,
    stored_key_check,
)
from eva.infra.windows.apps import WindowsApps
from eva.infra.windows.autostart import Autostart, start_command
from eva.infra.windows.control import WindowsControls
from eva.infra.windows.ocr import WindowsReader
from eva.infra.windows.system import describe_pc, window_areas
from eva.infra.workspace import LocalFolders

HOTKEY_ID = 0xE7A1
HANDS_HOTKEY_ID = 0xE7A2
WATCH_AGAIN_MS = 30_000  # Windows can refuse for a while just after the owner signs in
NO_HOTKEY = -1  # an event filter that is not there for a shortcut
# The event loop ends with this only when the owner confirmed a factory reset. Nothing else
# remembers the request, so an exit that never happened can't erase data at a later Quit.
RESET_EXIT = 0x5E7
FRESH_EXIT = 0xF5E  # the same, for setting the data folder aside
DEMO_FLAG = "--demo"
SECOND_INSTANCE_TEXT = "Eva is already running. Look for it in the system tray."
KEY_ERROR_TEXT = (
    "Eva can't unlock its encryption key with this Windows account, so it can't open your data. "
    "This happens on another Windows account or PC, or after Windows was installed again. "
    "Nothing was changed or deleted."
)
KEY_MISSING_TEXT = (
    "Eva can't find its encryption key (in the keys folder inside its data folder), so it can't "
    "open your data. Eva has not created a new key and has not changed or deleted anything."
)
KEY_MISMATCH_TEXT = (
    "Eva's encryption key does not belong to its database, so Eva can't open your data. Nothing "
    "was changed or deleted."
)
WITH_CODE_TEXT = " Your recovery code opens it."
WITHOUT_CODE_TEXT = (
    " There is no recovery code for this data. If you have a backup of the keys folder, or the "
    "Windows account that set up Eva, use that. Otherwise Eva can set this data aside, without "
    "deleting it, and start fresh."
)
DEMO_ON_NORMAL_TEXT = (
    "This folder holds normal Eva data, so it can't be used for a demo. Nothing in it was changed. "
    "Start the demo without choosing a folder, or choose an empty one."
)
NORMAL_ON_DEMO_TEXT = (
    "This is a demo folder. It holds synthetic data and has no real authentication, so Eva opens "
    "it only as a demo. Start Eva with -Demo, or choose another folder. Nothing was changed."
)
FRESH_STUCK_TEXT = (
    "An earlier fresh start did not finish, and Eva could not put every file back. Nothing was "
    "deleted: your data is partly in this folder and partly in the folder next to it whose name "
    'has "-old-" in it. Close other programs that use these files, then start Eva again. If there '
    "is no such folder, nothing was moved: delete the note fresh-start.txt from Eva's data folder "
    "and start Eva."
)
MIGRATION_ERROR_TEXT = (
    "Eva's database was changed or comes from a newer version, so Eva won't open it. "
    "Nothing was changed. A backup is kept in the backups folder."
)


def start_error_text(root: Path) -> str:
    return (
        "Eva could not start because of a problem with its data or with Windows. Nothing was "
        "deleted. Restart your PC and start Eva again. If this keeps happening, make a copy of "
        f"Eva's data folder before you change anything in it. Folder: {root}"
    )


def leftover_lock_text(root: Path) -> str:
    return (
        "Eva did not start, because it can't tell whether another Eva is using its data. If you "
        "see Eva in the system tray, use that one. If not, a file was left behind: delete "
        "eva.lock from Eva's data folder, then start Eva again. Nothing was changed. "
        f"Folder: {root}"
    )


def fresh_start_notice(report: FreshStartReport, root: Path) -> str:
    if report.target is not None:
        return (
            f"Your old data is now in {report.target}. Nothing was deleted. Start Eva again to "
            "set it up as new."
        )
    if report.split:
        return f"{FRESH_STUCK_TEXT} Folder: {root}"
    return (
        f"Eva could not move {report.stuck}, so it left everything where it was. Close other "
        f"programs that use Eva's data folder, then try again. Folder: {root}"
    )


def factory_reset_notice(report: ResetReport, root: Path) -> str:
    """What Eva says after removing its files: done, or exactly what stayed and where."""
    if report.complete:
        return (
            f"Eva was reset. Its data, settings and encryption key were removed from {root}. "
            "Start Eva again to set it up as new."
        )
    lines = ["Eva closed, but the factory reset did not finish."]
    if report.failed:
        lines.append("These files could not be removed: " + ", ".join(report.failed) + ".")
    if report.kept:
        lines.append(
            "Kept on purpose: " + ", ".join(report.kept) + " (the encryption key stays while "
            "the database is still there, so the database is not left unreadable)."
        )
    lines.append(
        "Close any program that may be using these files, then start Eva and reset it "
        f"again, or delete them yourself. Folder: {root}"
    )
    return " ".join(lines)


_QT_LEVELS = {
    QtMsgType.QtDebugMsg: logging.DEBUG,
    QtMsgType.QtInfoMsg: logging.INFO,
    QtMsgType.QtWarningMsg: logging.WARNING,
    QtMsgType.QtCriticalMsg: logging.ERROR,
    QtMsgType.QtFatalMsg: logging.CRITICAL,
}


def _qt_message(mode: QtMsgType, _context: object, _message: str) -> None:
    # Qt's text can include widget text, so only the fact and the level are logged.
    logging.getLogger("eva.qt").log(_QT_LEVELS.get(mode, logging.WARNING), "qt.message")


def leave() -> None:
    """Stop Eva for certain. app.quit() asks every window to close first, and with a tray the
    main window hides instead, which can veto it: Eva would stay up after the owner chose Quit
    or a factory reset."""
    QCoreApplication.exit(0)


def leave_to_reset() -> None:
    """Stop Eva for certain; run_app removes its files once the database and log are closed."""
    QCoreApplication.exit(RESET_EXIT)


def leave_to_start_fresh() -> None:
    QCoreApplication.exit(FRESH_EXIT)


@dataclass
class Composition:
    store: SqliteStore
    core: EvaCore
    controller: DesktopController
    window: MainWindow
    tray: EvaTray | None = None
    hotkey: object | None = None
    shutdown_hooks: list[Callable[[], None]] = field(default_factory=list)
    quit: Callable[[], None] = leave

    def shutdown(self, *, goodbye: bool = False) -> None:
        """Every step runs even when an earlier one fails: above all the database must close,
        or a factory reset could not remove it."""
        steps: list[Callable[[], object]] = [
            self.window.close_all_popups,
            self.window.hide,
            lambda: self.controller.shutdown(goodbye=goodbye),
            *reversed(self.shutdown_hooks),
        ]
        if self.tray is not None:
            steps.append(self.tray.hide)
        steps.append(self.store.close)
        for step in steps:
            try:
                step()
            except Exception:
                logging.getLogger("eva.app").exception("app.shutdown_step_failed")


def compose(
    app: QApplication,
    layout: DataLayout,
    *,
    protector: KeyProtector,
    clock: Clock,
    zone: str,
    reduce_motion: bool | Callable[[], bool] = False,
    high_contrast: bool = False,
    use_tray: bool = True,
    use_hotkey: bool = True,
    demo: bool = False,
    hello: OwnerVerifier | None = None,
    limiter: AttemptLimiter | None = None,
    examples: bool = False,
    model: LocalModel | None = None,
    kit: VoiceKit | None = None,
    screen: ScreenDesk | None = None,
    online: Ask | None = None,
) -> Composition:
    # A change of the data key that was cut short is finished or undone before a key is read.
    settle_key_change(layout.keys, stored_key_check(layout.database), protector)
    keyring = KeyRing.load_or_create(
        layout.keys, protector, require_existing=layout.database.exists()
    )
    store = open_store(layout.database, keyring, backup_dir=layout.backups, demo=demo)
    limiter = limiter or AttemptLimiter(layout.keys, clock)
    vault = FileRecoveryVault(store, keyring, layout.keys, protector, limiter)
    core = EvaCore.create(
        store, clock, keyring.audit_mac, zone, vault=vault,
        folders=LocalFolders(lambda: [layout.root]), system=lambda: describe_pc(layout.root),
        launcher=WindowsApps(), controls=WindowsControls(),
    )  # fmt: skip
    if examples:  # now: Eva may be locked as soon as Windows has been asked about its lock screen
        seed_demo(core)
    fonts = load_fonts()
    mode, scale = core.settings.get("ui.theme"), core.settings.get("ui.text_scale")
    install_theme(
        app,
        fonts,
        high_contrast=high_contrast,
        mode=mode if isinstance(mode, str) else "system",
        text_scale=scale if isinstance(scale, int) else 100,
    )
    controller = DesktopController(
        core,
        reduce_motion=reduce_motion,
        hello=hello,
        model=model,
        kit=kit,
        screen=screen,
        online=online,
    )
    window = MainWindow(controller, data_folder=str(layout.root))
    composition = Composition(store, core, controller, window)
    composition.shutdown_hooks.append(Renderer.close_shared)
    controller.factory_reset_requested.connect(leave_to_reset)
    controller.fresh_start_requested.connect(leave_to_start_fresh)

    if use_tray and QSystemTrayIcon.isSystemTrayAvailable():
        tray = EvaTray(
            controller, window.bring_to_front, window.overlay.toggle, leave, window.unlock,
            window.pause_or_resume, window.converse,
        )  # fmt: skip
        tray.show()
        window.set_hide_on_close(True)
        controller.reminder_delivered.connect(
            lambda _cards: tray.notify_reminder() if not window.isVisible() else None
        )
        controller.tools.focus_over.connect(
            lambda: tray.notify_focus() if not window.isVisible() else None
        )
        composition.tray = tray
    else:
        # Nothing could reopen a closed window, so closing it quits rather than hiding Eva.
        app.setQuitOnLastWindowClosed(True)

    if use_hotkey and sys.platform == "win32":
        _wire_hotkey(app, composition)
    return composition


def _watch_session(
    app: QApplication,
    window: QWidget,
    left: Callable[[], None],
    watched: Callable[[bool], None],
) -> Callable[[], None]:
    """Call ``left`` when Windows locks, switches user or goes to sleep; ``window`` gets Windows'
    messages. Returns how to stop. Windows can refuse to report its lock screen (never sleep):
    ``watched`` then gets False, and True once it agrees, because Eva keeps asking."""
    from eva.infra.windows.hotkey import HotkeyEventFilter
    from eva.infra.windows.session import (
        WM_POWERBROADCAST,
        WM_WTSSESSION_CHANGE,
        SessionWatch,
        is_leaving,
    )

    def told(message: int) -> Callable[[int], None]:
        # Now, not after the message returns: nothing may be on show when they come back.
        return lambda reason: left() if is_leaving(message, reason) else None

    event_filter = HotkeyEventFilter(
        NO_HOTKEY,
        lambda: None,
        on_message={m: told(m) for m in (WM_WTSSESSION_CHANGE, WM_POWERBROADCAST)},
    )
    app.installNativeEventFilter(event_filter)
    handle = int(window.winId())
    session: SessionWatch | None = None

    def agreed() -> bool:
        nonlocal session
        try:
            session = session or SessionWatch()
            return session.start(handle)
        except OSError, AttributeError:  # that part of Windows isn't there: as good as a refusal
            return False

    again = QTimer(window)
    again.setInterval(WATCH_AGAIN_MS)

    def ask_again() -> None:
        if agreed():
            again.stop()
            watched(True)

    again.timeout.connect(ask_again)
    if not agreed():
        log_event("session.not_watched")
        again.start()  # first: telling the owner may fail
        watched(False)

    def stop() -> None:
        again.stop()
        if session is not None:
            session.stop()
        app.removeNativeEventFilter(event_filter)

    return stop


def _wire_hotkey(app: QApplication, composition: Composition) -> None:
    """Everything Windows tells Eva's window: the shortcut, a changed setting or clock, and that
    it locked, switched user or went to sleep."""
    from eva.infra.windows.hotkey import (
        WM_SETTINGCHANGE,
        WM_TIMECHANGE,
        GlobalHotkey,
        HotkeyEventFilter,
    )
    from eva.infra.windows.system import hide_from_capture

    window, controller = composition.window, composition.controller
    hotkey = GlobalHotkey(HOTKEY_ID)
    event_filter = HotkeyEventFilter(
        HOTKEY_ID,
        window.overlay.toggle,
        on_message={
            # Windows is waiting for the message to return, so the work happens just after.
            WM_SETTINGCHANGE: lambda _: QTimer.singleShot(0, controller, controller.refresh_motion),
            WM_TIMECHANGE: lambda _: controller.tick_soon(),
        },
    )
    app.installNativeEventFilter(event_filter)
    controller.hide_from_capture = hide_from_capture

    def watched(yes: bool) -> None:
        try:
            controller.set_watched(yes)
        except Exception:  # a full disk, say: Eva is locked all the same, and the page says why
            log_event("session.not_recorded")

    stop_watching = _watch_session(app, window, controller.lock_with_windows, watched)

    def apply(text: str) -> None:
        if hotkey.register(int(window.winId()), text):
            window.settings_page.set_hotkey_status(
                f"Registered with Windows. Press {text} to open quick ask."
            )
            log_event("hotkey.registered", hotkey=text)
        else:
            window.settings_page.set_hotkey_status(
                f"Windows refused {text}. Another app may be using it. Choose another shortcut."
            )
            log_event("hotkey.refused", hotkey=text)

    talk_key = GlobalHotkey(HANDS_HOTKEY_ID)
    talk_filter = HotkeyEventFilter(HANDS_HOTKEY_ID, window.converse)
    app.installNativeEventFilter(talk_filter)
    talking = window.settings_page.hands

    def apply_talk(text: str) -> None:
        done = talk_key.register(int(window.winId()), text)
        talking.set_talk_key_status(
            f"Press {text} to talk with Eva, and again to end it."
            if done
            else f"Windows refused {text}. Another app may be using it. Choose another shortcut."
        )
        log_event("hotkey.registered" if done else "hotkey.refused", hotkey=text)

    talk_choice = composition.core.settings.get("hands.hotkey")
    apply_talk(talk_choice if isinstance(talk_choice, str) else "")
    talking.talk_key_changed.connect(apply_talk)
    composition.shutdown_hooks.append(talk_key.unregister)
    composition.shutdown_hooks.append(lambda: app.removeNativeEventFilter(talk_filter))

    choice = composition.core.settings.get("ui.hotkey")
    apply(choice if isinstance(choice, str) else "")
    window.settings_page.hotkey_changed.connect(apply)
    composition.hotkey = hotkey
    composition.shutdown_hooks.append(hotkey.unregister)
    composition.shutdown_hooks.append(stop_watching)
    composition.shutdown_hooks.append(lambda: app.removeNativeEventFilter(event_filter))


DEMO_REMINDERS = (
    "remind me to water the plants in 2 minutes",
    "remind me to call the library in 3 hours",
    "remind me to send the sample report tomorrow at 9 am",
)


def seed_demo(core: EvaCore) -> None:
    """Made-up reminders for a new demo folder, made the way an owner would make them."""
    for text in DEMO_REMINDERS:
        request = core.submit_text(text).request
        if request is not None:
            core.approve(request.id, request.content_digest)
    core.new_conversation()


class ErrorNotifier(QObject):
    """Tells the window that an unexpected error happened, after the log hook has recorded
    it. The window shows a short notice; the error's own text is never displayed."""

    raised = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._previous = sys.excepthook

    def _hook(
        self, kind: type[BaseException], error: BaseException, tb: TracebackType | None
    ) -> None:
        self._previous(kind, error, tb)
        self.raised.emit()

    def uninstall(self) -> None:
        if sys.excepthook == self._hook:
            sys.excepthook = self._previous


def install_error_notifier() -> ErrorNotifier:
    notifier = ErrorNotifier()
    sys.excepthook = notifier._hook
    return notifier


def _notice(text: str, *, auto_close_ms: int | None = None) -> None:
    box = QMessageBox(QMessageBox.Icon.Information, "Eva", text)
    if auto_close_ms is not None:
        QTimer.singleShot(auto_close_ms, box.close)
    box.exec()


def run_app(argv: list[str]) -> int:
    app = QApplication(argv)
    app.setApplicationName("Eva")
    app.setApplicationDisplayName("Eva")
    app.setWindowIcon(app_icon())
    app.setQuitOnLastWindowClosed(False)
    demo = DEMO_FLAG in argv
    if demo:  # Windows adds this to the title of every window, confirmations included
        app.setApplicationDisplayName("Eva (demo)")
    try:
        layout = DataLayout(data_dir(demo=demo))
    except DemoFolderError:
        _notice(DEMO_ON_NORMAL_TEXT)
        return 5
    # The lock comes before everything else in the data folder and goes after everything else.
    # A second Eva must not even open the log: Windows would then refuse to delete it.
    try:
        lock: QLockFile | None = acquire_instance_lock(layout.instance_lock)
    except LeftoverLockError:
        _notice(leftover_lock_text(layout.root))
        return 1
    except OSError:  # the data folder itself can't be used
        _notice(start_error_text(layout.root))
        return 4
    if lock is None:
        _notice(SECOND_INSTANCE_TEXT, auto_close_ms=5000)
        return 1
    notice = ""
    credentials: list[str] = []  # the owner's Windows Hello key, for a reset to remove
    try:
        if not _undo_fresh_start(layout):
            notice, code = f"{FRESH_STUCK_TEXT} Folder: {layout.root}", 6
        else:
            code = _run_logged(app, layout, argv, credentials)
        # From here the database and the log are closed, and no other Eva can start until unlock.
        if code == RESET_EXIT:
            report = _reset_files(layout)
            _starts_with_windows(layout, demo=DEMO_FLAG in argv).set(False)
            if report.complete and credentials:
                _forget_credentials(credentials)
            code, notice = 0, factory_reset_notice(report, layout.root)
        elif code == FRESH_EXIT:
            code, notice = 0, _set_aside(layout)
    finally:
        lock.unlock()  # also deletes the lock file, which only its holder may do
    if notice:  # after the unlock, because this tells the owner to start Eva again
        _notice(notice)
    return code


def _undo_fresh_start(layout: DataLayout) -> bool:
    """A fresh start that was cut short never goes on by itself: what had moved goes back."""
    try:
        return put_back(layout)
    except OSError:
        return False


def _set_aside(layout: DataLayout) -> str:
    try:
        report = set_aside(layout, datetime.now())
    except OSError:  # no folder could be made beside this one; nothing has moved
        report = FreshStartReport(None, "the data folder")
    return fresh_start_notice(report, layout.root)


def _starts_with_windows(layout: DataLayout, *, demo: bool) -> Autostart:
    name = "Eva demo" if demo else "Eva"
    return Autostart(name, start_command(layout.root, demo=demo))


def _forget_credentials(names: list[str]) -> None:
    from eva.infra.windows.hello import HelloVerifier

    verifier = HelloVerifier()
    for name in names:
        verifier.forget(name)


def _run_logged(
    app: QApplication, layout: DataLayout, argv: list[str], credentials: list[str]
) -> int:
    try:
        ensure_layout(layout.root)
        handler = configure_logging(layout.logs, capture_warnings=True, capture_unhandled=True)
    except OSError:  # there is no log to write to, so the notice is the only report
        _notice(start_error_text(layout.root))
        return 4
    qInstallMessageHandler(_qt_message)
    notifier = install_error_notifier()
    try:
        return _run_locked(app, layout, argv, notifier, credentials)
    finally:
        notifier.uninstall()
        close_logging(handler)


def _reset_files(layout: DataLayout) -> ResetReport:
    """Whatever goes wrong, the owner hears that the reset did not finish."""
    try:
        return factory_reset(layout)
    except Exception:  # the log is closed and may be gone, so the notice is the only report
        return ResetReport((), ("some of Eva's files",), ())


def _start_failed(layout: DataLayout) -> int:
    """Under pythonw there is no console: without this Eva would just not appear. Only the
    error's type and code location are logged."""
    logging.getLogger("eva.app").exception("app.start_failed")
    _notice(start_error_text(layout.root))
    return 4


_KEY_PROBLEMS: tuple[tuple[type[KeyUnavailableError], str, str], ...] = (
    (KeyMissingError, "app.key_missing", KEY_MISSING_TEXT),
    (KeyMismatchError, "app.key_mismatch", KEY_MISMATCH_TEXT),
    (KeyUnavailableError, "app.key_unavailable", KEY_ERROR_TEXT),
)


def _voice_kit() -> VoiceKit:
    """Eva's own speech engines when they are there, else what comes with Windows."""
    from eva.infra.audio.sapi import WindowsRecogniser, WindowsVoices
    from eva.infra.audio.winmm import Microphone, Speakers

    home = speech_home()
    if home is None:
        return VoiceKit(Speakers(), Microphone(), WindowsVoices(), WindowsRecogniser())
    voices = AllVoices(EvaVoices(home), WindowsVoices())
    recogniser = EvaRecogniser(home)
    return VoiceKit(
        Speakers(), Microphone(), voices, recogniser, wake_phrases(home),
        speaker_prints(home, recogniser.host),
    )  # fmt: skip


def _open_or_recover(
    app: QApplication,
    build: Callable[[AttemptLimiter], Composition],
    layout: DataLayout,
    protector: KeyProtector,
    clock: Clock,
) -> Composition | int:
    """Open Eva's data, or, when its key can't be used, ask for the recovery code. Returns an
    exit code when the owner closes Eva or chooses a fresh start instead."""
    limiter = AttemptLimiter(layout.keys, clock)
    code = ""
    while True:
        try:
            composition = build(limiter)
        except KeyUnavailableError as problem:
            event, text = next((e, t) for kind, e, t in _KEY_PROBLEMS if isinstance(problem, kind))
            log_event(event)
            answer = _ask_for_code(app, layout, protector, limiter, clock, text)
            if isinstance(answer, int):
                return answer
            code = answer
        else:
            if code:  # the same code lets the owner set up Windows Hello on this PC
                composition.controller.use_recovery_code(code)
            return composition


def _ask_for_code(
    app: QApplication,
    layout: DataLayout,
    protector: KeyProtector,
    limiter: AttemptLimiter,
    clock: Clock,
    text: str,
) -> str | int:
    from eva.infra.windows.system import hide_from_capture

    path = recovery_file(layout.keys, stored_key_check(layout.database))

    def check(code: str) -> CodeCheck:
        result, dek = try_code(code, path, limiter)
        if result.ok:
            restore_key(layout.keys, dek, protector, clock.now())
            log_event("app.key_recovered")
        return result

    dialog = RecoveryDialog(
        None,
        title="Eva can't open your data",
        lead=text + (WITH_CODE_TEXT if path else WITHOUT_CODE_TEXT),
        check=check if path else None,
        wait=limiter.wait_seconds,
        hide_from_capture=hide_from_capture,
    )

    def fresh() -> None:
        if ask_confirmation(dialog, FRESH_START):
            dialog.done(FRESH_EXIT)

    dialog.fresh_start.connect(fresh)

    def left() -> None:  # there is no owner to lock for yet, so what was typed just goes
        dialog.forget()
        take_back_questions()

    stop_watching = _watch_session(app, dialog, left, dialog.set_watched)
    try:
        chosen = dialog.exec()
        if chosen == FRESH_EXIT:
            return FRESH_EXIT
        return dialog.code if chosen == QDialog.DialogCode.Accepted else 2
    finally:
        stop_watching()
        dialog.deleteLater()


def _run_locked(
    app: QApplication,
    layout: DataLayout,
    argv: list[str],
    notifier: ErrorNotifier,
    credentials: list[str],
) -> int:
    from eva.infra.security.dpapi import DpapiKeyProtector
    from eva.infra.windows.hello import HelloVerifier
    from eva.infra.windows.system import animations_enabled, high_contrast_enabled, system_zone

    demo = DEMO_FLAG in argv
    protector, clock = DpapiKeyProtector(), SystemClock()
    install_theme(app, load_fonts(), high_contrast=high_contrast_enabled())  # for a key dialog
    new = not layout.database.exists()

    def build(limiter: AttemptLimiter) -> Composition:
        return compose(
            app,
            layout,
            protector=protector,
            clock=clock,
            zone=system_zone(),
            reduce_motion=lambda: not animations_enabled(),
            high_contrast=high_contrast_enabled(),
            demo=demo,
            hello=None if demo else HelloVerifier(),
            limiter=limiter,
            examples=demo and new,
            model=OllamaModel(),
            kit=_voice_kit(),
            screen=ScreenDesk(WindowsReader(), QtGrabber(window_areas)),
            online=ask_online,
        )

    try:
        opened = _open_or_recover(app, build, layout, protector, clock)
    except FolderKindError:
        log_event("app.wrong_folder_kind")
        _notice(DEMO_ON_NORMAL_TEXT if demo else NORMAL_ON_DEMO_TEXT)
        return 5
    except MigrationError:
        log_event("app.migration_refused")
        _notice(MIGRATION_ERROR_TEXT)
        return 3
    except Exception:
        return _start_failed(layout)
    if isinstance(opened, int):
        return opened
    composition = opened

    log_event(
        "app.started",
        version=__version__,
        platform="windows",
        python_version=platform.python_version(),
        qt_version=qVersion(),
    )
    notifier.raised.connect(composition.controller.report_error)
    try:
        composition.controller.startup()
    except Exception:
        code = _start_failed(layout)
        composition.shutdown()
        return code
    composition.controller.start_timer()
    composition.controller.autostart = _starts_with_windows(layout, demo=demo)
    if "--minimized" in argv and composition.tray is not None:
        composition.window.hide()
    else:
        composition.window.show()
        composition.window.open_up()
        QTimer.singleShot(0, composition.window.offer_start_up_help)
    code = 0
    try:
        code = app.exec()
    finally:
        name = composition.core.credential_name
        if name is not None:
            credentials.append(name)
        composition.shutdown(goodbye=code == 0)
        log_event(
            {RESET_EXIT: "app.factory_reset", FRESH_EXIT: "app.fresh_start"}.get(
                code, "app.stopped"
            )
        )
    return code
