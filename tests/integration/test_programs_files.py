"""Opening programs and changing files: only from a list or a folder the owner opened, only as
approved, and only once. No real program is started and no real folder is used."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from eva.core.ai.job import JobKind
from eva.core.application import EvaCore, open_folder
from eva.core.assistant.conversation import Turn
from eva.core.clock import ManualClock
from eva.core.domain.models import ActionProposal, Origin
from eva.core.domain.states import RequestState
from eva.core.policy.decisions import Deny
from eva.core.policy.message import is_chat_address
from eva.core.policy.web import typed_address
from eva.core.services.apps import App, AppError, add_app
from eva.core.services.workspaces import FolderError, UnfinishedError
from eva.infra.windows.apps import WindowsApps
from eva.infra.workspace import LocalFolders
from tests.helpers import T0, ZONE, make_env


class FakeLauncher:
    """A list with two made-up programs."""

    def __init__(self) -> None:
        self.started: list[str] = []
        self.version = "1"
        self.fails = False

    def installed(self) -> list[App]:
        return getattr(self, "found", [])

    def look(self) -> None: ...

    def open_page(self, browser: str, url: str) -> None:
        assert typed_address(url) == url or is_chat_address(url)  # as the real one
        self.pages = [*getattr(self, "pages", []), (browser, url)]

    def open_mail(self, url: str) -> None:
        self.mails = [*getattr(self, "mails", []), url]

    def open_settings(self, page: str) -> None:
        self.settings = page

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
    assert _approve(core, turn) == "not_found"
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
    assert (folder / "a.py").read_bytes() == b"x = 2\n"
    monkeypatch.undo()
    core.startup()  # as at the next start: the file shows how it ended
    assert _state(core, turn) is RequestState.COMPLETED
    assert [c.path for c in core.file_changes(ws)] == ["a.py"]


def _state(core: EvaCore, turn: Turn) -> RequestState:
    assert turn.request is not None
    view = core.request_view(turn.request.id)
    assert view is not None
    return view.state


class Killed(BaseException):
    """Eva ends here, without a chance to tidy up."""


@pytest.mark.parametrize("written", [True, False])
def test_a_change_cut_short_by_a_crash_is_settled_at_the_next_start(
    made: Made, monkeypatch: pytest.MonkeyPatch, written: bool
) -> None:
    core, _, folder = made
    ws = _open(core, folder, "a.py", b"x = 1\n")
    turn = core.request_file_change(ws, "a.py", "x = 1\n", "x = 2\n")
    real = LocalFolders.write

    def dies(self: LocalFolders, *args: str) -> None:
        if written:
            real(self, *args)
        raise Killed

    monkeypatch.setattr(LocalFolders, "write", dies)
    with pytest.raises(Killed):
        _approve(core, turn)
    monkeypatch.undo()
    assert _state(core, turn) is RequestState.EXECUTING
    core.startup()
    if written:
        assert _state(core, turn) is RequestState.COMPLETED
        change = core.file_changes(ws)[0]
        assert _approve(core, core.request_undo(change.id)) == "completed"
        assert (folder / "a.py").read_bytes() == b"x = 1\n"
    else:
        assert _state(core, turn) is RequestState.UNKNOWN and core.file_changes(ws) == []


def test_a_program_start_cut_short_is_not_called_failed(
    made: Made, monkeypatch: pytest.MonkeyPatch
) -> None:
    core, launcher, _ = made

    def dies(_program: str) -> None:
        raise Killed

    monkeypatch.setattr(launcher, "start", dies)
    turn = core.submit_text("open calculator")
    with pytest.raises(Killed):
        _approve(core, turn)
    core.startup()
    assert _state(core, turn) is RequestState.UNKNOWN


def test_a_start_that_plainly_failed_is_called_failed(made: Made) -> None:
    core, launcher, _ = made
    launcher.fails = True
    turn = core.submit_text("open calculator")
    assert _approve(core, turn) == "execution_error"
    assert _state(core, turn) is RequestState.FAILED


@pytest.mark.parametrize(
    ("left", "kept"),
    [("both", b"x = 1\n"), ("backup only", b"x = 1\n"), ("new only", b"x = 2\n")],
)
def test_a_replace_that_fails_halfway_never_loses_the_file(
    made: Made, monkeypatch: pytest.MonkeyPatch, left: str, kept: bytes
) -> None:
    """Windows can fail after the old file was moved away (errors 1176 and 1177)."""
    _, _, folder = made
    (folder / "a.py").write_bytes(b"x = 1\n")

    def halfway(file: Path, new: Path, backup: Path) -> None:
        if left == "backup only":
            file.rename(backup)
        elif left == "new only":
            file.unlink()
        raise OSError

    monkeypatch.setattr("eva.infra.workspace._swap", halfway)
    with pytest.raises(FolderError) as told:
        LocalFolders().write(str(folder), "a.py", "x = 1\n", "x = 2\n")
    files = {f.name: f.read_bytes() for f in folder.iterdir()}
    if left == "new only":
        (name,) = files
        assert files[name] == kept and name in str(told.value)
    else:
        assert files == {"a.py": kept} and "as it was" in str(told.value)


def test_denied_prefixes_still_hold(made: Made) -> None:
    core, _, _ = made
    for name in ("file.delete", "file.create", "app.install", "app.close", "screen.read"):
        outcome = core._approvals.submit(ActionProposal(name, 1, {}), core.context(), "s")
        assert isinstance(outcome, Deny)
    assert open_folder("a") != open_folder("b")


def test_removing_a_folder_removes_the_texts_kept_for_undo(made: Made) -> None:
    core, _, folder = made
    ws = _open(core, folder, "a.py", b"x = 1\n")
    change = core.request_file_change(ws, "a.py", "x = 1\n", "x = 2\n")
    assert _approve(core, change) == "completed"
    waiting = core.request_file_change(ws, "a.py", "x = 2\n", "x = 3\n")
    program = core.submit_text("open calculator")
    assert waiting.request is not None and program.request is not None
    core.remove_workspace(ws)
    with core._store.transaction() as tx:
        assert [r.id for r in tx.request_lifecycles()] == [program.request.id]  # nothing else goes
    assert [r.id for r in core.pending()] == [program.request.id]
    assert (folder / "a.py").read_bytes() == b"x = 2\n"


def test_a_file_too_long_to_change_is_refused_before_it_is_compared(made: Made) -> None:
    core, _, folder = made
    ws = _open(core, folder, "a.py", b"x\n" * 40_000)
    with pytest.raises(FolderError, match="too long"):
        core.workspaces.exact(ws, "a.py")


def test_a_replace_left_halfway_is_not_called_unchanged(
    made: Made, monkeypatch: pytest.MonkeyPatch
) -> None:
    core, _, folder = made
    ws = _open(core, folder, "a.py", b"x = 1\n")
    turn = core.request_file_change(ws, "a.py", "x = 1\n", "x = 2\n")

    def halfway(self: LocalFolders, *args: str) -> None:
        raise UnfinishedError("its text is in another file")

    monkeypatch.setattr(LocalFolders, "write", halfway)
    assert _approve(core, turn) == "file_unfinished"
    assert _state(core, turn) is RequestState.EXECUTING  # the next start looks what became of it


def test_a_typed_lock_is_in_the_history_once(made: Made) -> None:
    core, _, _ = made
    assert core.submit_text("lock").control is not None and core.locked
    with core._store.transaction() as tx:
        locks = [e for e in tx.activity_rows() if e.event.action_type == "control.lock"]
    assert len(locks) == 1


def test_a_half_made_change_in_a_removed_workspace_goes_at_the_next_start(
    made: Made, monkeypatch: pytest.MonkeyPatch
) -> None:
    core, _, folder = made
    ws = _open(core, folder, "a.py", b"x = 1\n")
    turn = core.request_file_change(ws, "a.py", "x = 1\n", "x = 'EAGLE'\n")

    def halfway(self: LocalFolders, *args: str) -> None:
        raise UnfinishedError("its text is in another file")

    monkeypatch.setattr(LocalFolders, "write", halfway)
    _approve(core, turn)
    core.remove_workspace(ws)
    core.startup()
    with core._store.transaction() as tx:
        assert tx.request_lifecycles() == []


@pytest.mark.parametrize(
    "said",
    [
        "don't remind me to call mom, dad and sis at 5 pm",
        "don't remind me at 5 pm, remind me at 6 pm",
        "no need to remind me at 5 pm, set an alarm",
        "don't open calculator, it crashes",
        "calculator open panna vendam, crash aagudhu",
        "don't add a task to buy milk, I have some",
    ],
)
@pytest.mark.parametrize("model", ["", "small:1b"])
def test_nothing_that_was_refused_is_offered(made: Made, said: str, model: str) -> None:
    core, _, _ = made
    if model:
        core.settings.set("ai.provider", "ollama")
        core.settings.set("ai.model", model)
    turn = core.submit_text(said)
    assert turn.request is None and turn.plan is None and core.pending() == []
    assert turn.job is None or turn.job.kind is JobKind.CHAT  # talk can't offer anything


@pytest.mark.parametrize(
    "said",
    ["enakku calculator venum", "naan calculator use pannanum", "calculator ah konjam open pannen",
     "kanakku podanum, calculator open pannu", "bill calculate pannanum, calculator open pannu"],
)  # fmt: skip
def test_a_program_in_loose_words_still_waits_for_approval(made: Made, said: str) -> None:
    core, launcher, _ = made
    turn = core.submit_text(said)
    assert turn.request is not None and turn.request.params["app_id"] == "calculator"
    assert launcher.started == []


@pytest.mark.parametrize(
    "said", ["enakku tea venum", "naan bus use pannanum", "calculator open pannadha", "veedu venum"]
)
def test_other_wishes_open_nothing(made: Made, said: str) -> None:
    core, launcher, _ = made
    assert core.submit_text(said).request is None
    assert launcher.started == []
