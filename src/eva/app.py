"""Composition root: builds the store, core and desktop UI, then runs the Qt event loop."""

from __future__ import annotations

import logging
import platform
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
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
from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

from eva import __version__
from eva.core.application import EvaCore
from eva.core.clock import Clock, SystemClock
from eva.desktop.ui.brand import app_icon
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.fonts import load_fonts
from eva.desktop.ui.instance import LeftoverLockError, acquire_instance_lock
from eva.desktop.ui.main_window import MainWindow
from eva.desktop.ui.theme import install_theme
from eva.desktop.ui.tray import EvaTray
from eva.infra.logging_setup import close_logging, configure_logging, log_event
from eva.infra.paths import DataLayout, data_dir, ensure_layout
from eva.infra.security.keyring import (
    KeyMismatchError,
    KeyMissingError,
    KeyProtector,
    KeyRing,
    KeyUnavailableError,
)
from eva.infra.storage.migrator import MigrationError
from eva.infra.storage.reset import ResetReport, factory_reset
from eva.infra.storage.store import SqliteStore, open_store

HOTKEY_ID = 0xE7A1
# The event loop ends with this only when the owner confirmed a factory reset. Nothing else
# remembers the request, so an exit that never happened can't erase data at a later Quit.
RESET_EXIT = 0x5E7
SECOND_INSTANCE_TEXT = "Eva is already running. Look for it in the system tray."
KEY_ERROR_TEXT = (
    "Eva can't unlock its encryption key with this Windows account, so it won't open its "
    "data. This happens when Eva's data folder was copied from another Windows account or PC. "
    "Nothing was changed or deleted. Sign in with the Windows account that set up Eva, or "
    "move Eva's data folder somewhere else to start over."
)
KEY_MISSING_TEXT = (
    "Eva can't find its encryption key (the keys folder inside Eva's data folder), so it "
    "can't open your data. Eva has not created a new key and has not changed or deleted "
    "anything. To recover, restore the keys folder from a backup. To start over instead, move "
    "Eva's data folder somewhere else and start Eva again."
)
KEY_MISMATCH_TEXT = (
    "Eva's encryption key does not belong to its database, so Eva won't open it. Nothing was "
    "changed or deleted. Restore the keys folder that was saved with this database, or move "
    "Eva's data folder somewhere else to start over."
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

    def shutdown(self) -> None:
        """Every step runs even when an earlier one fails: above all the database must close,
        or a factory reset could not remove it."""
        steps: list[Callable[[], object]] = [
            self.controller.shutdown,
            *reversed(self.shutdown_hooks),
            self.window.close_all_popups,
            self.window.hide,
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
) -> Composition:
    keyring = KeyRing.load_or_create(
        layout.keys, protector, require_existing=layout.database.exists()
    )
    store = open_store(layout.database, keyring, backup_dir=layout.backups)
    core = EvaCore.create(store, clock, keyring.audit_mac, zone)
    fonts = load_fonts()
    mode, scale = core.settings.get("ui.theme"), core.settings.get("ui.text_scale")
    install_theme(
        app,
        fonts,
        high_contrast=high_contrast,
        mode=mode if isinstance(mode, str) else "system",
        text_scale=scale if isinstance(scale, int) else 100,
    )
    controller = DesktopController(core, reduce_motion=reduce_motion)
    window = MainWindow(controller, data_folder=str(layout.root))
    composition = Composition(store, core, controller, window)
    controller.factory_reset_requested.connect(leave_to_reset)

    if use_tray and QSystemTrayIcon.isSystemTrayAvailable():
        tray = EvaTray(controller, window.bring_to_front, window.overlay.toggle, leave)
        tray.show()
        window.set_hide_on_close(True)
        controller.reminder_delivered.connect(
            lambda _cards: tray.notify_reminder() if not window.isVisible() else None
        )
        composition.tray = tray
    else:
        # Nothing could reopen a closed window, so closing it quits rather than hiding Eva.
        app.setQuitOnLastWindowClosed(True)

    if use_hotkey and sys.platform == "win32":
        _wire_hotkey(app, composition)
    return composition


def _wire_hotkey(app: QApplication, composition: Composition) -> None:
    from eva.infra.windows.hotkey import (
        WM_SETTINGCHANGE,
        WM_TIMECHANGE,
        GlobalHotkey,
        HotkeyEventFilter,
    )

    window, controller = composition.window, composition.controller
    hotkey = GlobalHotkey(HOTKEY_ID)
    event_filter = HotkeyEventFilter(
        HOTKEY_ID,
        window.overlay.toggle,
        on_message={
            # Windows is waiting for the message to return, so the work happens just after.
            WM_SETTINGCHANGE: lambda: QTimer.singleShot(0, controller, controller.refresh_motion),
            WM_TIMECHANGE: controller.tick_soon,
        },
    )
    app.installNativeEventFilter(event_filter)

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

    choice = composition.core.settings.get("ui.hotkey")
    apply(choice if isinstance(choice, str) else "")
    window.settings_page.hotkey_changed.connect(apply)
    composition.hotkey = hotkey
    composition.shutdown_hooks.append(hotkey.unregister)
    composition.shutdown_hooks.append(lambda: app.removeNativeEventFilter(event_filter))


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
    layout = DataLayout(data_dir())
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
    report: ResetReport | None = None
    try:
        code = _run_logged(app, layout, argv)
        if code == RESET_EXIT:
            # The database and the log are closed, and no other Eva can start until unlock.
            code, report = 0, _reset_files(layout)
    finally:
        lock.unlock()  # also deletes the lock file, which only its holder may do
    if report is not None:  # after the unlock, because this tells the owner to start Eva again
        _notice(factory_reset_notice(report, layout.root))
    return code


def _run_logged(app: QApplication, layout: DataLayout, argv: list[str]) -> int:
    try:
        ensure_layout(layout.root)
        handler = configure_logging(layout.logs, capture_warnings=True, capture_unhandled=True)
    except OSError:  # there is no log to write to, so the notice is the only report
        _notice(start_error_text(layout.root))
        return 4
    qInstallMessageHandler(_qt_message)
    notifier = install_error_notifier()
    try:
        return _run_locked(app, layout, argv, notifier)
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


def _run_locked(
    app: QApplication,
    layout: DataLayout,
    argv: list[str],
    notifier: ErrorNotifier,
) -> int:
    from eva.infra.security.dpapi import DpapiKeyProtector
    from eva.infra.windows.system import animations_enabled, high_contrast_enabled, system_zone

    try:
        composition = compose(
            app,
            layout,
            protector=DpapiKeyProtector(),
            clock=SystemClock(),
            zone=system_zone(),
            reduce_motion=lambda: not animations_enabled(),
            high_contrast=high_contrast_enabled(),
        )
    except KeyMissingError:
        log_event("app.key_missing")
        _notice(KEY_MISSING_TEXT)
        return 2
    except KeyMismatchError:
        log_event("app.key_mismatch")
        _notice(KEY_MISMATCH_TEXT)
        return 2
    except KeyUnavailableError:
        log_event("app.key_unavailable")
        _notice(KEY_ERROR_TEXT)
        return 2
    except MigrationError:
        log_event("app.migration_refused")
        _notice(MIGRATION_ERROR_TEXT)
        return 3
    except Exception:
        return _start_failed(layout)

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
    if "--minimized" in argv and composition.tray is not None:
        composition.window.hide()
    else:
        composition.window.show()
        QTimer.singleShot(0, composition.window.maybe_onboard)
    code = 0
    try:
        code = app.exec()
    finally:
        composition.shutdown()
        log_event("app.factory_reset" if code == RESET_EXIT else "app.stopped")
    return code
