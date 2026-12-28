"""Opening programs and changing files: only from a list or a folder the owner opened, only as
approved, and only once. No real program is started and no real folder is used."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from eva.core.application import EvaCore, open_folder
from eva.core.assistant.conversation import Turn
from eva.core.clock import ManualClock
from eva.core.domain.models import ActionProposal, Origin
from eva.core.domain.states import RequestState
from eva.core.policy.decisions import Deny
from eva.core.services.apps import App, AppError, add_app
from eva.core.services.workspaces import FolderError
from eva.infra.windows.apps import WindowsApps
from eva.infra.workspace import LocalFolders
from tests.helpers import T0, ZONE, make_env


class FakeLauncher:
    """A list with two made-up programs."""

    def __init__(self) -> None:
        self.started: list[str] = []
        self.version = "1"
        self.fails = False

    def built_in(self) -> list[App]:
        return [App("calculator", "Calculator", r"C:\made-up\calc.exe", ("calc",))]

    def check(self, path: str) -> tuple[str, str]:
        if "cmd" in path:
            raise AppError("no")
        return path, "Paint"

    def fingerprint(self, program: str) -> str | None:
        return self.version

    def start(self, program: str) -> None:
        if self.fails:
            raise OSError
        self.started.append(program)


type Made = tuple[EvaCore, FakeLauncher, Path]


@pytest.fixture
def made(tmp_path: Path) -> Made:
    (tmp_path / "e").mkdir()
    env = make_env(tmp_path / "e")
    launcher = FakeLauncher()
    core = EvaCore.create(
        env.store,
        ManualClock(T0),
        env.keyring.audit_mac,
        ZONE,
        folders=LocalFolders(),
        launcher=launcher,
    )
    folder = tmp_path / "project"
    folder.mkdir()
    return core, launcher, folder


def _approve(core: EvaCore, turn: Turn) -> str:
    assert turn.request is not None, turn.reply_text
    return core.approve(turn.request.id, turn.request.content_digest).code


# -- programs --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "said", ["open calculator", "Eva, please open the calc app", "calculator open pannu",
             "calculator-ah thira"],
)  # fmt: skip
def test_a_program_starts_only_after_approval_and_once(made: Made, said: str) -> None:
    core, launcher, _ = made
    turn = core.submit_text(said)
    assert turn.request is not None and launcher.started == []
    assert _approve(core, turn) == "completed"
    assert launcher.started == [r"C:\made-up\calc.exe"]
    assert _approve(core, turn) != "completed"
    assert len(launcher.started) == 1


@pytest.mark.parametrize(
    "said", ["open cmd /c del *", "open powershell", "run format c", "open https://example.com",
             "open calculator && notepad", "start calc.exe -x"],
)  # fmt: skip
def test_nothing_that_is_not_on_the_list_can_be_asked_for(made: Made, said: str) -> None:
    core, launcher, _ = made
    assert core.submit_text(said).request is None
    assert launcher.started == [] and core.pending() == []


def test_a_program_that_was_replaced_does_not_start(made: Made) -> None:
    core, launcher, _ = made
    turn = core.submit_text("open calculator")
    launcher.version = "2"
    assert _approve(core, turn) == "resource_changed"
    assert launcher.started == []


@pytest.mark.parametrize(
    "params",
    [
        {"app_id": "calculator", "name": "Calculator", "program": r"C:\Windows\System32\cmd.exe"},
        {"app_id": "calculator", "name": "Calculator", "program": r"C:\made-up\calc.exe /x"},
        {"app_id": "other", "name": "Calculator", "program": r"C:\made-up\calc.exe"},
        {"app_id": "calculator", "name": "Calculator"},
        {"app_id": "calculator", "name": "Calculator", "program": r"\\server\calc.exe"},
    ],
)
def test_a_made_up_request_for_a_program_is_refused(made: Made, params: dict[str, str]) -> None:
    core, launcher, _ = made
    turn = core._commands.propose(ActionProposal("app.open", 1, dict(params)))
    assert turn.request is None and launcher.started == []


def test_pause_lock_and_a_failing_start(made: Made) -> None:
    core, launcher, _ = made
    turn = core.submit_text("open calculator")
    core.pause()
    assert _approve(core, turn) != "completed"
    assert core.submit_text("open calculator").request is None
    core.resume()
    launcher.fails = True
    assert _approve(core, core.submit_text("open calculator")) == "execution_error"
    core.lock()
    assert core.submit_text("open calculator").request is None
    assert launcher.started == []


def test_a_program_can_be_added_and_removed(made: Made) -> None:
    core, launcher, _ = made
    app = core.apps.add(core.apps.check(r"C:\made-up\paint.exe"))
    turn = core.submit_text("open paint")
    assert _approve(core, turn) == "completed" and launcher.started == [app.program]
    waiting = core.submit_text("open paint")
    assert core.apps.remove(app.id)
    assert _approve(core, waiting) == "resource_changed"
    assert core.submit_text("open paint").request is None
    with pytest.raises(AppError):
        core.apps.check(r"C:\Windows\cmd.exe")
    assert add_app("a") != add_app("b")


def test_the_real_list_refuses_shells_scripts_and_downloads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TEMP", str(tmp_path))
    ran: list[object] = []
    apps = WindowsApps(browser=lambda: None, run=lambda *a, **k: ran.append((a, k)))
    names = {a.id for a in apps.built_in()}
    assert {"notepad", "explorer"} <= names
    system = Path(os.environ["SYSTEMROOT"]) / "System32"
    for path in ("cmd.exe", "WindowsPowerShell/v1.0/powershell.exe", "mshta.exe", "rundll32.exe",
                 "regsvr32.exe", "regedt32.exe", "../regedit.exe", "cmstp.exe", "odbcconf.exe",
                 "drivers/etc/hosts"):  # fmt: skip
        with pytest.raises(AppError):
            apps.check(str(system / path))
    temporary = tmp_path / "x.exe"
    temporary.write_bytes(b"MZ")
    with pytest.raises(AppError):
        apps.check(str(temporary))
    with pytest.raises(AppError):
        apps.check(r"\\server\share\x.exe")
    notepad = next(a for a in apps.built_in() if a.id == "notepad")
    assert apps.fingerprint(notepad.program) == apps.fingerprint(notepad.program) is not None
    apps.start(notepad.program)
    ((args, kwargs),) = ran  # type: ignore[misc]
    assert args[0] == [notepad.program] and "shell" not in kwargs
    assert not any(k.startswith(("EVA_", "PYTHON")) for k in kwargs["env"])


# -- changing files --------------------------------------------------------------------------------


def _open(core: EvaCore, folder: Path, name: str, text: bytes) -> str:
    (folder / name).write_bytes(text)
    return core.workspaces.add(core.workspaces.check(str(folder))).id


def test_a_change_is_shown_whole_made_once_and_undone(made: Made) -> None:
    core, _, folder = made
    ws = _open(core, folder, "a.py", b"\xef\xbb\xbfx = 1\r\ny = 2\r\n")
    _, old = core.workspaces.exact(ws, "a.py")
    turn = core.request_file_change(ws, "a.py", old, "x = 1\ny = 3\n")
    assert turn.request is not None
    shown = dict(turn.request.preview.rows)
    assert "-y = 2" in shown["Lines"] and "+y = 3" in shown["Lines"]
    assert (folder / "a.py").read_bytes() == b"\xef\xbb\xbfx = 1\r\ny = 2\r\n"
    assert _approve(core, turn) == "completed"
    assert (folder / "a.py").read_bytes() == b"\xef\xbb\xbfx = 1\r\ny = 3\r\n"
    assert [p.name for p in folder.iterdir()] == ["a.py"]
    (change,) = core.file_changes(ws)
    assert _approve(core, core.request_undo(change.id)) == "completed"
    assert (folder / "a.py").read_bytes() == b"\xef\xbb\xbfx = 1\r\ny = 2\r\n"
    assert "File change done" in [e.summary for e in core.activity()]


def test_a_file_that_changed_meanwhile_is_left_alone(made: Made) -> None:
    core, _, folder = made
    ws = _open(core, folder, "a.py", b"x = 1\n")
    turn = core.request_file_change(ws, "a.py", "x = 1\n", "x = 2\n")
    (folder / "a.py").write_bytes(b"x = 9\n")
    assert _approve(core, turn) == "resource_changed"
    assert (folder / "a.py").read_bytes() == b"x = 9\n"
    assert core.request_file_change(ws, "a.py", "x = 1\n", "x = 2\n").request is None


def test_changes_eva_refuses(made: Made) -> None:
    core, _, folder = made
    ws = _open(core, folder, "a.py", b"x = 1\n")
    (folder.parent / "outside.py").write_bytes(b"x = 1\n")
    for path, old, new in (
        ("../outside.py", "x = 1\n", "x = 2\n"),
        ("a.py:b.py", "x = 1\n", "x = 2\n"),
        ("a.py", "x = 1\n", "x = 1\n"),
        ("a.py", "x = 1\n", "x = '\u202e2'\n"),
        ("a.py", "x = 1\n", "x = 2\x0bimport os\n"),
        ("a.py", "x = 1\n", "".join(f"y{i} = 1\n" for i in range(500))),
        ("a.py", "x = 1\n", "z" * 70_000),
    ):
        assert core.request_file_change(ws, path, old, new).request is None, path
    (folder / "key.py").write_bytes(b"password = 'hunter2abc'\n")
    (folder / "mixed.py").write_bytes(b"a\r\nb\nc\r")
    (folder / "old.py").write_bytes("é".encode("latin-1"))
    for name in ("key.py", "mixed.py", "old.py"):
        with pytest.raises(FolderError):
            core.workspaces.exact(ws, name)
    turn = core.request_file_change(ws, "a.py", "x = 1\n", "x = 2\n")
    core.remove_workspace(ws)
    assert _approve(core, turn) == "resource_changed"
    assert (folder / "a.py").read_bytes() == b"x = 1\n"


def test_no_message_can_ask_for_a_file_change(made: Made) -> None:
    core, _, folder = made
    ws = _open(core, folder, "a.py", b"x = 1\n")
    params = {"workspace_id": ws, "folder": str(folder), "path": "a.py", "old": "x = 1\n",
              "new": "x = 2\n"}  # fmt: skip
    turn = core._commands.propose(ActionProposal("file.change", 1, params), Origin.LOCAL_VOICE)
    assert turn.request is None


def test_a_crash_after_writing_is_told_apart(made: Made, monkeypatch: pytest.MonkeyPatch) -> None:
    """The file is written, then the database fails: Eva must not say that nothing happened."""
    core, _, folder = made
    ws = _open(core, folder, "a.py", b"x = 1\n")
    turn = core.request_file_change(ws, "a.py", "x = 1\n", "x = 2\n")
    real, calls = core._recorder.record, [0]

    def fails(*args: object, **kwargs: object) -> int:
        if kwargs.get("outcome") == "completed":
            calls[0] += 1
            raise OSError("disk full")
        return real(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(core._recorder, "record", fails)
    assert _approve(core, turn) == "outcome_unknown" and calls == [1]
    assert turn.request is not None
    view = core.request_view(turn.request.id)
    assert view is not None and view.state is RequestState.FAILED


def test_denied_prefixes_still_hold(made: Made) -> None:
    core, _, _ = made
    for name in ("file.delete", "file.create", "app.install", "app.close", "screen.read"):
        outcome = core._approvals.submit(ActionProposal(name, 1, {}), core.context(), "s")
        assert isinstance(outcome, Deny)
    assert open_folder("a") != open_folder("b")
