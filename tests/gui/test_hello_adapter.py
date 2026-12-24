"""The Windows Hello adapter with stand-ins for the calls that would show a prompt, and the
Windows messages that lock Eva. No test here can make Windows ask for anything."""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import threading
from collections.abc import Iterator
from ctypes import wintypes
from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot

from eva.core.application import HelloReply, HelloStatus
from eva.infra.windows.hello import HelloVerifier
from eva.infra.windows.session import (
    WM_POWERBROADCAST,
    WM_WTSSESSION_CHANGE,
    SessionWatch,
    is_leaving,
)
from tests.helpers import close_all_stores
from tests.owner import owned

ROOT = Path(__file__).resolve().parents[2]


class FakeApi:
    """The blocking calls. ``gate`` holds a signature back like a prompt nobody answers."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.signed: list[bytes] = []
        self.threads: set[int] = set()
        self.create_status = 0
        self.sign_status = 0
        self.error: Exception | None = None
        self.gate = threading.Event()
        self.gate.set()

    def _note(self, call: str, name: str) -> None:
        self.calls.append((call, name))
        self.threads.add(threading.get_ident())

    def supported(self) -> bool:
        if self.error:
            raise self.error
        return True

    def create(self, name: str, window: int) -> tuple[int, bytes]:
        self._note("create", name)
        return self.create_status, b"public key" if self.create_status == 0 else b""

    def sign(self, name: str, message: bytes, window: int) -> tuple[int, bytes]:
        self._note("sign", name)
        self.gate.wait(10)
        if self.error:
            raise self.error
        self.signed.append(message)
        return self.sign_status, b"signature" if self.sign_status == 0 else b""

    def delete(self, name: str) -> None:
        self._note("delete", name)


@pytest.fixture
def api() -> Iterator[FakeApi]:
    fake = FakeApi()
    yield fake
    fake.gate.set()


def test_the_free_signature_after_creating_a_credential_is_used_up(
    api: FakeApi, qtbot: QtBot
) -> None:
    # Windows gives the first signature without asking. Left over, it would pass for consent.
    replies: list[HelloReply] = []
    verifier = HelloVerifier(api)
    verifier.create("Eva.Test", 0, replies.append)
    qtbot.waitUntil(lambda: bool(replies), timeout=3000)
    assert api.calls == [("create", "Eva.Test"), ("sign", "Eva.Test")]
    assert len(api.signed[0]) == 32
    assert replies == [HelloReply(HelloStatus.OK, b"public key")]


def test_a_credential_that_cannot_use_up_that_signature_is_deleted(
    api: FakeApi, qtbot: QtBot
) -> None:
    api.sign_status = 3
    replies: list[HelloReply] = []
    verifier = HelloVerifier(api)
    verifier.create("Eva.Test", 0, replies.append)
    qtbot.waitUntil(lambda: bool(replies), timeout=3000)
    assert api.calls[-1] == ("delete", "Eva.Test")
    assert replies == [HelloReply(HelloStatus.CANCELED)]


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (0, HelloStatus.OK),
        (1, HelloStatus.FAILED),
        (2, HelloStatus.NOT_FOUND),
        (3, HelloStatus.CANCELED),
        (4, HelloStatus.CANCELED),  # "use a password instead" is not an answer Eva takes
        (6, HelloStatus.BLOCKED),
        (99, HelloStatus.FAILED),  # a status a later Windows might add is never a yes
    ],
)
def test_only_success_is_a_yes(
    api: FakeApi, qtbot: QtBot, status: int, expected: HelloStatus
) -> None:
    api.sign_status = status
    replies: list[HelloReply] = []
    verifier = HelloVerifier(api)
    verifier.sign("Eva.Test", b"message", 0, replies.append)
    qtbot.waitUntil(lambda: bool(replies), timeout=3000)
    assert replies[0].status is expected
    assert bool(replies[0].data) is (status == 0)


def test_one_prompt_at_a_time_and_the_window_thread_never_waits(api: FakeApi, qtbot: QtBot) -> None:
    api.gate.clear()
    replies: list[tuple[str, HelloStatus, int]] = []

    def note(which: str) -> object:
        return lambda r: replies.append((which, r.status, threading.get_ident()))

    verifier = HelloVerifier(api)
    verifier.sign("Eva.Test", b"first", 0, note("first"))  # type: ignore[arg-type]
    assert verifier.busy and replies == []
    verifier.sign("Eva.Test", b"second", 0, note("second"))  # type: ignore[arg-type]
    here = threading.get_ident()
    assert replies == [("second", HelloStatus.BUSY, here)]
    api.gate.set()
    qtbot.waitUntil(lambda: len(replies) == 2, timeout=3000)
    assert replies[1] == ("first", HelloStatus.OK, here)  # delivered where the windows live
    assert not verifier.busy and api.signed == [b"first"]
    assert here not in api.threads


def test_a_crash_inside_windows_is_a_failure_not_a_yes(
    api: FakeApi, qtbot: QtBot, caplog: pytest.LogCaptureFixture
) -> None:
    api.error = OSError(5, "nope")
    replies: list[HelloReply] = []
    verifier = HelloVerifier(api)
    assert verifier.available() is False
    verifier.sign("Eva.Test", b"ZX-MARKER-7731", 0, replies.append)
    qtbot.waitUntil(lambda: bool(replies), timeout=3000)
    assert replies == [HelloReply(HelloStatus.FAILED)] and not verifier.busy
    assert "ZX-MARKER-7731" not in caplog.text


@pytest.mark.skipif(sys.platform != "win32", reason="Windows windows")
def test_an_always_on_top_window_makes_way_for_the_prompt(api: FakeApi, qtbot: QtBot) -> None:
    user32 = ctypes.WinDLL("user32")
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.DestroyWindow.argtypes = (wintypes.HWND,)
    user32.GetWindowLongW.argtypes = (wintypes.HWND, ctypes.c_int)
    window = user32.CreateWindowExW(0x8, "STATIC", "", 0, 0, 0, 1, 1, None, None, None, None)
    assert window  # never shown

    def on_top() -> bool:
        return bool(user32.GetWindowLongW(window, -20) & 0x8)

    try:
        assert on_top()
        api.gate.clear()
        replies: list[HelloReply] = []
        verifier = HelloVerifier(api)
        verifier.sign("Eva.Test", b"m", window, replies.append)
        assert not on_top()
        api.gate.set()
        qtbot.waitUntil(lambda: bool(replies), timeout=3000)
        assert on_top()
    finally:
        user32.DestroyWindow(window)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Hello")
def test_forgetting_a_credential_that_is_not_there_is_fine() -> None:
    # A real, silent call: this name was never created, so Windows has nothing to delete or ask.
    # In a process of its own, because pytest reports the error Windows raises inside the call.
    code = (
        "import threading\n"
        "from eva.infra.windows.hello import WindowsHelloApi\n"
        "fine = []\n"
        "def work():\n"
        "    WindowsHelloApi().delete('Eva.Test.NeverCreated')\n"
        "    fine.append(True)\n"
        "thread = threading.Thread(target=work)\n"
        "thread.start()\n"
        "thread.join(10)\n"
        "print(fine)\n"
    )
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    result = subprocess.run(
        [sys.executable, "-c", code], env=env, capture_output=True, timeout=30, check=False
    )
    assert result.stdout.decode().strip() == "[True]", result.stderr[-1000:]


# -- Windows locks, switches user, sleeps -------------------------------------------------------


@pytest.mark.parametrize(
    ("message", "reason", "leaving"),
    [
        (WM_WTSSESSION_CHANGE, 0x7, True),  # locked
        (WM_WTSSESSION_CHANGE, 0x2, True),  # another user at the screen
        (WM_WTSSESSION_CHANGE, 0x4, True),  # remote session gone
        (WM_WTSSESSION_CHANGE, 0x8, False),  # unlocked: Eva stays as it is
        (WM_WTSSESSION_CHANGE, 0x5, False),  # signed in
        (WM_POWERBROADCAST, 0x4, True),  # going to sleep
        (WM_POWERBROADCAST, 0x12, True),  # woke up, in case the first one never came
        (WM_POWERBROADCAST, 0xA, False),  # battery level changed
        (0x7, 0x7, False),
    ],
)
def test_which_messages_mean_the_owner_may_have_left(
    message: int, reason: int, leaving: bool
) -> None:
    assert is_leaving(message, reason) is leaving


@pytest.mark.skipif(sys.platform != "win32", reason="Windows sessions")
def test_a_refused_session_watch_says_so() -> None:
    watch = SessionWatch()
    assert watch.start(0) is False
    watch.stop()


SESSION = """
import ctypes, json, sys, time
from pathlib import Path
from PySide6.QtWidgets import QApplication
from eva.app import compose
from eva.core.clock import ManualClock
from eva.infra.paths import ensure_layout
from eva.infra.windows.hotkey import GlobalHotkey
from eva.infra.windows.session import SessionWatch
from tests.helpers import T0, ZONE, FakeProtector
GlobalHotkey.register = lambda *_a: False  # never take the owner's shortcut
seen, started, answers = {}, [], []
agree = [sys.argv[2] == "normal"]
real = SessionWatch.start
def start(self, window):
    started.append(real(self, window))
    answers.append(started[-1] and agree[0])
    return answers[-1]
SessionWatch.start = start
BROKEN = {"missing": OSError, "too old": AttributeError}  # not there; there without the function
if sys.argv[2] in BROKEN:
    def none(_self):
        answers.append(False)
        raise BROKEN[sys.argv[2]]("wtsapi32")
    SessionWatch.__init__ = none
import eva.app
eva.app.WATCH_AGAIN_MS = 30
if sys.argv[2] == "unsaved":
    def full(_core, _action):
        raise OSError("disk full")
    eva.app.EvaCore._record_security = full
app = QApplication([])
c = compose(app, ensure_layout(Path(sys.argv[1])), protector=FakeProtector(), demo=True,
            clock=ManualClock(T0), zone=ZONE, use_tray=False, reduce_motion=lambda: True,
            examples=True)
c.window.show()
c.controller.startup()
app.processEvents()
page = c.window.lock_page
def look():
    return [c.controller.locked, page.isVisible(), page.unlock_button.isVisible(),
            "telling Eva" in page.note.text()]
first = look()
c.controller.unlock()  # what the owner would try
first.append(c.controller.locked)
agree[0] = sys.argv[2] not in ("refused", *BROKEN)
end = time.monotonic() + (0 if sys.argv[2] == "normal" else 0.5)
while time.monotonic() < end:
    app.processEvents()
then = look()
c.controller.unlock()
seen["examples"] = 0 if c.controller.locked else len(c.controller.reminders())
def tell(number, reason):
    # Only to this window, and nothing about the PC changes. SendMessage returns after Eva acted.
    ctypes.windll.user32.SendMessageW(ctypes.c_void_p(int(c.window.winId())), number, reason, 0)
for name, number, reason in (("windows lock", 0x2B1, 0x7), ("sleep", 0x218, 0x4),
                             ("unlock", 0x2B1, 0x8)):
    c.controller.send("remind me to stretch in 10 minutes")
    before = len(c.controller.pending())
    tell(number, reason)
    seen[name] = [before, c.controller.locked, c.window.is_content_hidden(),
                  len(c.window.approval_windows())]
    if c.controller.locked:
        c.controller.unlock()
        seen[name].append(len(c.controller.pending()))
seen["registered"], seen["at first"], seen["answers"] = started, first, answers
seen["then"] = then
seen["lock text"] = c.window.privacy_page.lock_row.detail_label.text()
c.shutdown()
print(json.dumps(seen))
"""


def _child(script: str, *args: str) -> dict[str, object]:
    env = {k: v for k, v in os.environ.items() if k != "QT_QPA_PLATFORM"}
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "src"), str(ROOT)])
    result = subprocess.run(
        [sys.executable, "-c", script, *args], env=env, capture_output=True, timeout=60,
        check=False,
    )  # fmt: skip
    assert result.returncode == 0, result.stderr[-2000:]
    found: dict[str, object] = json.loads(result.stdout.decode().strip().splitlines()[-1])
    return found


def _session(tmp_path: Path, how: str) -> dict[str, object]:
    return _child(SESSION, str(tmp_path / "Eva"), how)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows messages")
def test_eva_locks_when_windows_locks_or_sleeps(tmp_path: Path) -> None:
    seen = _session(tmp_path, "normal")
    # One request waited; then locked, hidden, no approval window left, and it was canceled.
    assert seen["windows lock"] == [1, True, True, 0, 0]
    assert seen["sleep"] == [1, True, True, 0, 0]
    assert seen["unlock"] == [1, False, False, 1]  # Windows unlocking changes nothing
    assert seen["registered"] == [True]
    assert "when Windows locks" in str(seen["lock text"])


@pytest.mark.skipif(sys.platform != "win32", reason="Windows messages")
@pytest.mark.parametrize("how", ["refused", "missing", "too old"])
def test_eva_stays_closed_while_windows_will_not_report_its_lock_screen(
    tmp_path: Path, how: str
) -> None:
    seen = _session(tmp_path, how)
    # Locked, the lock page on show, no unlocking, and why; and trying it changes nothing.
    assert seen["at first"] == [True, True, False, True, True]
    assert seen["then"] == [True, True, False, True]
    assert seen["windows lock"][1] is True  # type: ignore[index]
    assert isinstance(seen["answers"], list)
    assert len(seen["answers"]) > 2 and True not in seen["answers"]  # it kept asking


@pytest.mark.skipif(sys.platform != "win32", reason="Windows messages")
@pytest.mark.parametrize("how", ["late", "unsaved"])  # refused; and the disk is full too
def test_eva_keeps_asking_until_windows_reports_its_lock_screen(tmp_path: Path, how: str) -> None:
    seen = _session(tmp_path, how)
    assert seen["at first"] == [True, True, False, True, True]
    # Windows agreed: the reason is gone and unlocking works, but Eva did not open by itself.
    assert seen["then"] == [True, True, True, False]
    answers = seen["answers"]
    assert isinstance(answers, list)
    assert not answers[0] and answers.count(True) == 1 and answers[-1]  # none after a yes
    assert "when Windows locks" in str(seen["lock text"])
    assert seen["windows lock"] == [1, True, True, 0, 0]
    assert seen["examples"] == 3  # a new demo folder has them all the same


OWNERLESS = """
import ctypes, json, sys
from pathlib import Path
from PySide6.QtWidgets import QApplication
from eva.app import compose
from eva.core.clock import ManualClock
from eva.infra.paths import ensure_layout
from eva.infra.windows.hotkey import GlobalHotkey
from tests.helpers import T0, ZONE, FakeProtector
from tests.owner import FakeHello
GlobalHotkey.register = lambda *_a: False  # never take the owner's shortcut
app = QApplication([])
hello = FakeHello()
def begin():
    c = compose(app, ensure_layout(Path(sys.argv[1])), protector=FakeProtector(), hello=hello,
                clock=ManualClock(T0), zone=ZONE, use_tray=False, reduce_motion=lambda: True)
    c.window.show()
    c.controller.startup()
    app.processEvents()
    return c
def tell(c, number, reason):
    ctypes.windll.user32.SendMessageW(ctypes.c_void_p(int(c.window.winId())), number, reason, 0)
LEAVE = {"lock": (0x2B1, 0x7), "switch user": (0x2B1, 0x2), "sleep": (0x218, 0x4)}
BACK = [(0x2B1, 0x8), (0x2B1, 0x1), (0x2B1, 0x5), (0x218, 0x12), (0x218, 0x7)]
c, seen = begin(), {"before": {}, "after": {}}
for name, what in LEAVE.items():
    c.controller.send("remind me about the clinic")
    c.window.home.input.setText("the clinic")
    tell(c, *what)
    seen["before"][name] = [c.controller.locked, c.controller.needs_setup,
                            len(c.controller.messages), c.window.home.input.text()]
c.controller.enrol(lambda *_a: None)
for name, what in LEAVE.items():
    c.controller.unlock()
    was = c.controller.locked
    tell(c, *what)  # what Windows says on return can lock too, so look before that
    seen["after"][name] = [was, c.controller.locked, c.window.is_content_hidden()]
    for back in BACK:
        tell(c, *back)
        seen["after"][name][1] &= c.controller.locked
c.controller.unlock()
c.shutdown()
c = begin()
seen["restarted"] = c.controller.locked
c.shutdown()
print(json.dumps(seen))
"""

AT_START = """
import ctypes, json, sys, time
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
import eva.app as appmod
from eva.core.clock import ManualClock
from eva.desktop.ui.dialogs import ConfirmDialog
from eva.desktop.ui.identity_dialogs import RecoveryDialog
from eva.infra.paths import ensure_layout
from eva.infra.security.recovery import AttemptLimiter
from tests.helpers import T0, FakeProtector
from eva.infra.windows.session import SessionWatch
real, answers, watches = SessionWatch.start, [], []
def start(self, window):
    watches.append(self)
    # "late": Windows refuses at first, as it can just after the owner signs in.
    answers.append(real(self, window) and
                   (sys.argv[2] == "normal" or (sys.argv[2] == "late" and bool(answers))))
    return answers[-1]
SessionWatch.start = start
appmod.WATCH_AGAIN_MS = 30
app = QApplication([])
appmod.install_theme(app, appmod.load_fonts())
layout, clock = ensure_layout(Path(sys.argv[1])), ManualClock(T0)
seen = {}
def one(kind):
    return next(w for w in app.topLevelWidgets() if isinstance(w, kind) and w.isVisible())
def tell(reason):
    window = int(one(RecoveryDialog).winId())
    ctypes.windll.user32.SendMessageW(ctypes.c_void_p(window), 0x2B1, reason, 0)
def leave():
    dialog = one(RecoveryDialog)
    seen.setdefault("warned at first", dialog.unwatched_label.isVisible())
    if sys.argv[2] == "late" and len(answers) < 2:
        QTimer.singleShot(20, leave)  # Windows has not been asked again yet
        return
    seen["warned"] = [dialog.unwatched_label.isVisible(), dialog.input.isEnabled()]
    dialog.input.setText("ABCDE-12345")
    tell(0x8)
    seen["still typing"] = dialog.input.text()
    tell(0x7)
    seen["typed"], seen["open"] = dialog.input.text(), dialog.isVisible()
    QTimer.singleShot(200, ask)
    dialog.fresh_button.click()  # returns once its question is answered
    seen["chosen"] = dialog.isVisible()
    dialog.reject()
def ask():
    question = one(ConfirmDialog)
    question.word_input.setText("fresh")
    tell(0x7)
    if question.isVisible():
        question.accept()
QTimer.singleShot(200, leave)
seen["result"] = appmod._ask_for_code(app, layout, FakeProtector(),
                                      AttemptLimiter(layout.keys, clock), clock, "Synthetic.")
seen["asked"], end = list(answers), time.monotonic() + 0.2
while time.monotonic() < end:
    app.processEvents()
seen["still watching"] = any(watch._window for watch in watches)
seen["asked later"] = len(answers) - len(seen["asked"])
print(json.dumps(seen))
"""


@pytest.mark.skipif(sys.platform != "win32", reason="Windows messages")
def test_without_an_owner_eva_returns_to_setup_and_with_one_it_locks(tmp_path: Path) -> None:
    seen = _child(OWNERLESS, str(tmp_path / "Eva"))
    ways = ("lock", "switch user", "sleep")
    assert seen["before"] == {way: [False, True, 0, ""] for way in ways}
    # Open before; locked after it, and still locked after everything Windows says on return.
    assert seen["after"] == {way: [False, True, True] for way in ways}
    assert seen["restarted"] is True


@pytest.mark.skipif(sys.platform != "win32", reason="Windows messages")
@pytest.mark.parametrize("how", ["normal", "late"])
def test_a_code_typed_at_start_up_does_not_wait_through_a_windows_lock(
    tmp_path: Path, how: str
) -> None:
    root = tmp_path / "Eva"
    root.mkdir()
    owned(root)
    close_all_stores()
    seen = _child(AT_START, str(root), how)
    assert seen["still watching"] is False
    assert seen["warned"] == [False, True]  # "late": Windows agreed before this
    assert seen["asked"] == ([True] if how == "normal" else [False, True])
    assert seen["still typing"] == "ABCDE-12345"
    assert seen["typed"] == "" and seen["open"] is True
    assert seen["chosen"] is True and seen["result"] == 2  # the question was taken back


@pytest.mark.skipif(sys.platform != "win32", reason="Windows messages")
def test_eva_stops_asking_windows_when_the_recovery_window_closes(tmp_path: Path) -> None:
    root = tmp_path / "Eva"
    root.mkdir()
    owned(root)
    close_all_stores()
    seen = _child(AT_START, str(root), "refused")
    asked = seen["asked"]
    assert isinstance(asked, list) and len(asked) > 1 and not any(asked)
    assert seen["warned"] == [True, True]  # says so, and the way back stays open
    assert seen["asked later"] == 0
