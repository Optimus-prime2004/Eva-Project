"""Starting Eva for real, in a process of its own, on folders that need more than opening:
the key is gone, a fresh start, and demo and normal folders mixed up."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.helpers import close_all_stores, make_env
from tests.owner import owned

ROOT = Path(__file__).resolve().parents[2]
CHILD = """
import json, sys
from PySide6.QtCore import QTimer
import eva.app as appmod
import eva.infra.security.dpapi as dpapi
import eva.infra.windows.hello as hello
import eva.infra.windows.system as system
from eva.desktop.ui.identity_dialogs import RecoveryDialog, SetupDialog
from tests.helpers import FakeProtector
from tests.owner import FakeHello
flag, how, code = sys.argv[1:4]
dpapi.DpapiKeyProtector = FakeProtector
system.hide_from_capture = lambda window: out["hidden"].append(window)
hello.HelloVerifier = FakeHello  # no start here can reach Windows Hello
appmod.ask_confirmation = lambda _parent, c: c.typed_word == "fresh"
appmod._wire_hotkey = lambda *_a: None  # never take the owner's shortcut
out = {"notices": [], "lead": "", "seen": {}, "hidden": []}
appmod._notice = lambda text, **_k: out["notices"].append(text)

def dialogs(kind):
    found = appmod.QApplication.topLevelWidgets()
    return [w for w in found if isinstance(w, kind) and w.isVisible()]

real_compose = appmod.compose
def compose(*args, **kwargs):
    c = real_compose(*args, **{**kwargs, "use_tray": False})
    def look():
        out["seen"] = {"locked": c.controller.locked, "setup": len(dialogs(SetupDialog)),
                       "reminders": 0 if c.controller.locked else len(c.core.reminders()),
                       "title": c.window.windowTitle(), "demo": c.controller.demo,
                       "app": appmod.QApplication.applicationDisplayName()}
        for d in dialogs(SetupDialog):
            d.main_button.click()
            out["seen"]["after setup"] = [c.controller.locked, len(c.core.reminders())]
        appmod.QApplication.exit(0)
    QTimer.singleShot(400, look)
    return c
appmod.compose = compose

def answer():
    for d in dialogs(RecoveryDialog):
        out["lead"] = " ".join(x.text() for x in d.findChildren(appmod.QObject)
                               if x.metaObject().className() == "WrappedLabel")
        out["can type"] = not d.input.isHidden()
        if how == "code":
            d.input.setText(code)
            d.continue_button.click()
        elif how == "fresh":
            d.fresh_button.click()
        else:
            d.reject()
        return
    QTimer.singleShot(50, answer)
real_ask = appmod._ask_for_code
def ask(*args):
    QTimer.singleShot(50, answer)
    return real_ask(*args)
appmod._ask_for_code = ask
out["code"] = appmod.run_app(["eva"] + ([flag] if flag != "-" else []))
print(json.dumps(out))
"""


def _start(root: Path, flag: str = "-", how: str = "none", code: str = "") -> dict[str, Any]:
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "EVA_DATA_DIR": str(root),
           "PYTHONPATH": os.pathsep.join([str(ROOT / "src"), str(ROOT)])}  # fmt: skip
    result = subprocess.run(
        [sys.executable, "-c", CHILD, flag, how, code], env=env, capture_output=True, timeout=60,
        check=False,
    )  # fmt: skip
    assert result.returncode == 0, result.stderr[-3000:]
    found: dict[str, Any] = json.loads(result.stdout.decode().strip().splitlines()[-1])
    return found


def _files(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in root.rglob("*")
        if p.is_file() and "logs" not in p.parts and p.name != "eva.lock"
    }


def _normal_folder(tmp_path: Path) -> tuple[Path, str]:
    """A normal folder with an owner, a recovery code and one reminder, closed."""
    from eva.core.application import approval_of

    root = tmp_path / "Eva"
    root.mkdir()
    own = owned(root)
    request = own.core.submit_text("remind me to call the bank in 10 minutes").request
    assert request is not None
    action = approval_of(request.id, request.content_digest)
    assert own.core.approve(request.id, request.content_digest, own.proof(action)).ok
    close_all_stores()
    return root, own.code


def _lose_key(root: Path) -> None:
    for path in (root / "keys").glob("dek*"):
        path.unlink()


def test_a_normal_folder_with_an_owner_starts_locked(tmp_path: Path) -> None:
    root, _code = _normal_folder(tmp_path)
    out = _start(root)
    assert out["code"] == 0 and out["notices"] == []
    assert out["seen"]["locked"] is True and out["seen"]["setup"] == 0
    assert out["seen"]["title"] == "Eva" and out["seen"]["app"] == "Eva"


@pytest.mark.parametrize("loss", ["missing", "another Windows account"])
def test_the_recovery_code_opens_data_whose_key_is_gone(tmp_path: Path, loss: str) -> None:
    root, code = _normal_folder(tmp_path)
    if loss == "missing":
        _lose_key(root)
    else:
        (key,) = (root / "keys").glob("dek*")
        key.write_bytes(b"sealed for someone else")
    out = _start(root, how="code", code=code)
    assert "recovery code opens it" in out["lead"]
    assert len(out["hidden"]) == 1  # the window it is typed into stays out of screenshots
    # Still locked: the code only lets them set up Windows Hello again, and that is offered.
    assert out["seen"]["locked"] is True and out["seen"]["setup"] == 1
    assert out["seen"]["after setup"] == [False, 1]


def test_a_wrong_code_and_closing_change_nothing(tmp_path: Path) -> None:
    root, _code = _normal_folder(tmp_path)
    _lose_key(root)
    before = _files(root)
    out = _start(root, how="close")
    assert out["code"] == 2 and out["seen"] == {}
    assert _files(root) == before


def test_without_a_code_there_is_only_a_fresh_start(tmp_path: Path) -> None:
    root, _code = _normal_folder(tmp_path)
    _lose_key(root)
    for path in (root / "keys").glob("recovery*"):
        path.unlink()
    before = _files(root)
    out = _start(root, how="fresh")
    assert out["can type"] is False and "no recovery code for this data" in out["lead"]
    (aside,) = (p for p in tmp_path.iterdir() if p.name.startswith("Eva-old-"))
    assert _files(aside) == before  # moved whole, nothing deleted
    assert out["code"] == 0 and str(aside) in out["notices"][0]
    assert not (root / "eva.db").exists() and not (root / "eva.lock").exists()


def test_a_demo_start_refuses_a_normal_folder_and_changes_nothing(tmp_path: Path) -> None:
    root, _code = _normal_folder(tmp_path)
    before = _files(root)
    out = _start(root, flag="--demo")
    assert out["code"] == 5 and "normal Eva data" in out["notices"][0]
    assert _files(root) == before


def test_a_normal_start_refuses_a_demo_folder(tmp_path: Path) -> None:
    root = tmp_path / "Eva"
    root.mkdir()
    make_env(root)
    close_all_stores()
    before = _files(root)
    out = _start(root)
    assert out["code"] == 5 and "demo folder" in out["notices"][0]
    assert _files(root) == before


def test_a_new_demo_folder_says_what_it_is_and_has_made_up_reminders(tmp_path: Path) -> None:
    out = _start(tmp_path / "Eva", flag="--demo")
    assert out["seen"]["demo"] is True and "demo" in out["seen"]["title"]
    assert out["seen"]["reminders"] == 3
    # Windows adds this name to the title of every window, confirmations and the tour included.
    assert out["seen"]["app"] == "Eva (demo)"
    assert _start(tmp_path / "Eva", flag="--demo")["seen"]["reminders"] == 3  # only once


def test_an_empty_fresh_start_note_does_not_stop_eva(tmp_path: Path) -> None:
    root, _code = _normal_folder(tmp_path)
    (root / "fresh-start.txt").write_text("")
    out = _start(root)
    assert out["code"] == 0 and out["notices"] == []
    assert not (root / "fresh-start.txt").exists()


def test_a_fresh_start_note_eva_cannot_use_is_named(tmp_path: Path) -> None:
    root, _code = _normal_folder(tmp_path)
    (root / "fresh-start.txt").write_text("somewhere else")
    out = _start(root)
    assert out["code"] == 6 and "fresh-start.txt" in out["notices"][0]
