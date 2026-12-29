"""Finding installed programs, on shortcuts and lists made for the test, and asking for them by
name. The real Start menu isn't read here."""

from __future__ import annotations

from ctypes import c_int, c_wchar_p
from pathlib import Path

import pytest

from eva.core.domain.states import RequestState
from eva.core.services.apps import App, AppError
from eva.infra.audio.com import com
from eva.infra.windows import installed
from eva.infra.windows.apps import WindowsApps
from tests.integration.test_programs_files import Made, made  # noqa: F401

# ruff: noqa: F811 - the fixture is shared

CLOCK = "store:Example.Clock_8wekyb3d8bbwe!App"


def shortcut(where: Path, target: Path, arguments: str = "") -> None:
    where.parent.mkdir(parents=True, exist_ok=True)
    with com() as scope:
        link = scope.create(installed._SHELL_LINK, installed._ISHELL_LINK)
        link.call(20, [c_wchar_p], str(target))
        link.call(11, [c_wchar_p], arguments)
        installed._as(scope, link, installed._IPERSIST_FILE).call(
            6, [c_wchar_p, c_int], str(where), 1
        )


def program(folder: Path, name: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    made = folder / f"{name}.exe"
    made.write_bytes(b"MZ made up")
    return made


def test_shortcuts_with_something_passed_to_the_program_are_left_out(tmp_path: Path) -> None:
    menu, tool = tmp_path / "menu", program(tmp_path / "apps", "Tool")
    shortcut(menu / "Tool.lnk", tool)
    shortcut(menu / "deep" / "Tool in Tamil மொழி.lnk", tool)
    shortcut(menu / "Tool for a file.lnk", tool, '"C:\\secret.txt"')
    shortcut(menu / "Read me.lnk", tmp_path / "readme.txt")
    (menu / "Broken.lnk").write_bytes(b"not a shortcut")
    found = dict(installed.shortcuts([menu, tmp_path / "missing"]))
    assert set(found) == {"Tool", "Tool in Tamil மொழி"}
    assert Path(found["Tool"]) == tool


def looked(*entries: tuple[str, str], version: str | None = "1.0") -> WindowsApps:
    apps = WindowsApps(
        browser=lambda: None,
        sources=[lambda: entries],
        start_store=lambda _app: 7,
        store_version=lambda _app: version,
    )
    apps.look()
    return apps


def test_what_can_run_commands_or_removes_programs_is_never_listed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TEMP", str(tmp_path / "temp"))
    good = program(tmp_path / "apps", "Painter")
    apps = looked(
        ("Painter", str(good)),
        ("Painter again", str(good)),
        ("Uninstall Painter", str(program(tmp_path / "apps", "unins000"))),
        ("Painter Setup", str(program(tmp_path / "apps", "helper"))),
        ("Shell", str(program(tmp_path / "apps", "powershell"))),
        ("Snake", str(program(tmp_path / "apps", "python3.14"))),
        ("Just downloaded", str(program(tmp_path / "temp", "Game"))),
        ("Gone", str(tmp_path / "apps" / "gone.exe")),
        ("On the network", r"\\server\share\tool.exe"),
        ("Clock", CLOCK),
        ("Terminal", "store:Microsoft.WindowsTerminal_8wekyb3d8bbwe!App"),
        ("Linux", "store:CanonicalGroupLimited.Ubuntu_79rhkp1fndgsc!ubuntu"),
        ("Not an id", "store:whatever; calc"),
    )
    assert [a.name for a in apps.installed()] == ["Clock", "Painter"]


def test_a_list_that_cant_be_read_doesnt_hide_the_others() -> None:
    def broken() -> list[tuple[str, str]]:
        raise OSError

    apps = WindowsApps(browser=lambda: None, sources=[broken, lambda: [("Clock", CLOCK)]])
    apps.look()
    assert [a.name for a in apps.installed()] == ["Clock"]


def test_a_store_app_starts_only_if_windows_says_so() -> None:
    started: list[str] = []
    apps = WindowsApps(
        browser=lambda: None, sources=[], start_store=lambda app: started.append(app) or 0,
        store_version=lambda _app: None,
    )  # fmt: skip
    with pytest.raises(AppError):
        apps.start(CLOCK)
    assert started == [CLOCK.removeprefix("store:")]
    assert apps.fingerprint(CLOCK) is None  # not installed
    with pytest.raises(AppError):
        apps.start("store:Microsoft.WindowsTerminal_8wekyb3d8bbwe!App")
    assert looked(version="1").fingerprint(CLOCK) != looked(version="2").fingerprint(CLOCK)


# -- asked for by name -----------------------------------------------------------------------------


def listed(*names: str) -> list[App]:
    return [App(f"sys-{i:016x}", n, rf"C:\Apps\{i}\tool.exe") for i, n in enumerate(names)]


@pytest.mark.parametrize(
    ("said", "name"),
    [
        ("open word", "Microsoft Word"),
        ("Open Antigravity.", "Antigravity IDE"),
        ("WhatsApp open pannu", "WhatsApp"),
        ("வாட்ஸ்அப் ஓபன் பண்ணு", "WhatsApp"),
        ("launch photoshop", "Adobe Photoshop 2026"),
        ("start spotify", "Spotify"),
    ],
)
def test_installed_programs_are_asked_for_by_name(made: Made, said: str, name: str) -> None:
    core, launcher, _ = made
    launcher.found = listed(
        "Microsoft Word", "Antigravity IDE", "WhatsApp", "Adobe Photoshop 2026", "Spotify"
    )
    turn = core.submit_text(said)
    assert turn.request is not None, turn.reply_text
    assert turn.request.params["name"] == name


def test_nearly_the_name_is_asked_about_first(made: Made) -> None:
    core, launcher, _ = made
    launcher.found = listed("Spotify", "Paint Studio")
    turn = core.submit_text("open spotifi")
    assert turn.request is None
    assert turn.reply_text == "Did you mean Spotify? Say yes or no."
    request = core.submit_text("yes").request
    assert request is not None
    assert request.state is RequestState.PENDING_APPROVAL
    core.deny(request.id)
    core.submit_text("open spotifi")
    assert core.submit_text("no").request is None


def test_several_that_fit_are_named_and_none_is_picked(made: Made) -> None:
    core, launcher, _ = made
    launcher.found = listed("Paint Studio", "Paint Studio Pro")
    turn = core.submit_text("open paint stud")
    assert turn.request is None
    assert "Paint Studio, Paint Studio Pro" in turn.reply_text


def test_an_unknown_program_isnt_guessed(made: Made) -> None:
    core, launcher, _ = made
    launcher.found = listed("Spotify")
    turn = core.submit_text("open zebra")
    assert turn.request is None
    assert "can't find that program" in turn.reply_text


def test_one_that_was_removed_meanwhile_doesnt_start(made: Made) -> None:
    core, launcher, _ = made
    launcher.found = listed("Spotify")
    request = core.submit_text("open spotify").request
    assert request is not None
    launcher.found = []
    outcome = core.approve(request.id, request.content_digest)
    assert not outcome.ok
    assert launcher.started == []
