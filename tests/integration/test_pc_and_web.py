"""Controlling the PC and opening pages, on a pretend PC. What these tests are about: nothing
happens without the approval, or without the owner's lasting permission for small things, and what
Eva reports is what she could check."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

import pytest

from eva.core.application import EvaCore
from eva.core.assistant.conversation import Turn
from eva.core.clock import ManualClock
from eva.core.domain.models import ActionProposal, Origin
from eva.core.domain.states import RequestState
from eva.core.policy.web import typed_address
from eva.core.services.apps import App
from tests.helpers import T0, ZONE, make_env
from tests.integration.test_programs_files import FakeLauncher

CHROME = r"C:\Made up\chrome.exe"
EDGE = r"C:\Made up\msedge.exe"
WORD = r"C:\Made up\word.exe"


@dataclass
class FakePc:
    loud: int | None = 40
    quiet: bool = False
    light: int | None = 70
    obeys: bool = True
    open: dict[str, int] = field(default_factory=lambda: {CHROME: 2})
    log: list[tuple[str, object]] = field(default_factory=list)

    def volume(self) -> int | None:
        return self.loud

    def set_volume(self, value: int) -> None:
        self.log.append(("volume", value))
        self.loud = value if self.obeys else self.loud

    def muted(self) -> bool | None:
        return None if self.loud is None else self.quiet

    def set_muted(self, on: bool) -> None:
        self.log.append(("mute", on))
        self.quiet = on if self.obeys else self.quiet

    def brightness(self) -> int | None:
        return self.light

    def set_brightness(self, value: int) -> None:
        self.log.append(("brightness", value))
        self.light = value if self.obeys else self.light

    def press(self, key: str) -> None:
        self.log.append(("press", key))

    def windows(self, program: str) -> int:
        return self.open.get(program, 0)

    def window(self, program: str, what: str) -> bool:
        self.log.append((what, program))
        return self.obeys

    def minimise_all(self) -> bool:
        self.log.append(("minimise_all", ""))
        return self.obeys


@dataclass
class World:
    core: EvaCore
    pc: FakePc
    launcher: FakeLauncher
    clock: ManualClock

    def approve(self, turn: Turn) -> str:
        assert turn.request is not None, turn.reply_text
        return self.core.approve(turn.request.id, turn.request.content_digest).code


@pytest.fixture
def world(tmp_path: Path) -> World:
    env = make_env(tmp_path)
    pc, launcher, clock = FakePc(), FakeLauncher(), ManualClock(T0)
    launcher.found = [
        App("sys-0000000000000001", "Google Chrome", CHROME),
        App("sys-0000000000000002", "Microsoft Edge", EDGE),
        App("sys-0000000000000003", "Microsoft Word", WORD),
    ]
    core = EvaCore.create(
        env.store, clock, env.keyring.audit_mac, ZONE, launcher=launcher, controls=pc
    )
    return World(core, pc, launcher, clock)


# -- small controls --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("said", "title", "done"),
    [
        ("volume up", "Set the volume to 50%?", ("volume", 50)),
        ("volume konjam kammi pannu", "Set the volume to 30%?", ("volume", 30)),
        ("வால்யூம் கூட்டு", "Set the volume to 50%?", ("volume", 50)),
        ("set the volume to 15 percent", "Set the volume to 15%?", ("volume", 15)),
        ("mute the sound", "Mute the sound?", ("mute", True)),
        ("brightness 40 ku vai", "Set the brightness to 40%?", ("brightness", 40)),
        ("next song podu", "Go to the next track?", ("press", "next")),
        ("minimize chrome", "Minimise Google Chrome?", ("minimise", CHROME)),
        ("switch to chrome", "Switch to Google Chrome?", ("switch", CHROME)),
        ("chrome close pannu", "Close Google Chrome?", ("close", CHROME)),
        ("minimise all windows", "Minimise all windows?", ("minimise_all", "")),
    ],
)
def test_a_control_waits_for_approval_and_says_exactly_what(
    world: World, said: str, title: str, done: tuple[str, object]
) -> None:
    turn = world.core.submit_text(said)
    assert turn.request is not None, turn.reply_text
    assert turn.request.preview.title == title
    assert turn.reply_text.startswith(f"Shall I {title[0].lower()}{title[1:]}")
    assert world.pc.log == []
    assert world.approve(turn) == "completed"
    assert world.pc.log[0] == done


def test_saying_no_changes_nothing(world: World) -> None:
    turn = world.core.submit_text("volume up")
    assert turn.request is not None
    world.core.deny(turn.request.id)
    assert world.pc.log == []
    assert world.approve(turn) != "completed"
    assert world.core.submit_text("don't mute the sound").request is None
    assert world.pc.log == []


def test_what_windows_did_not_do_isnt_called_done(world: World) -> None:
    turn = world.core.submit_text("volume up")
    world.pc.obeys = False
    assert world.approve(turn) == "not_confirmed"


def test_what_isnt_there_is_said_and_not_offered(world: World) -> None:
    world.pc.loud = world.pc.light = None
    for said in ("volume up", "mute", "increase the brightness", "close microsoft word"):
        turn = world.core.submit_text(said)
        assert turn.request is None and turn.reply_text, said
    assert "no open window" in turn.reply_text
    world.pc.loud = 100
    assert "already 100%" in world.core.submit_text("volume up").reply_text


def test_a_window_closed_meanwhile_isnt_touched(world: World) -> None:
    turn = world.core.submit_text("close chrome")
    world.pc.open.clear()
    assert world.approve(turn) == "resource_changed"
    assert world.pc.log == []


@pytest.mark.parametrize("said", ["close the door", "switch to tamil", "volume 500", "hide my sin"])
def test_other_talk_isnt_taken_for_a_control(world: World, said: str) -> None:
    assert world.core.submit_text(said).request is None


# -- the owner's lasting permission ----------------------------------------------------------------


def test_small_controls_run_at_once_only_when_that_is_switched_on(world: World) -> None:
    core, pc = world.core, world.pc
    assert core.settings.get("pc.quick") is False
    core.settings.set("pc.quick", True)
    turn = core.submit_text("volume up", Origin.LOCAL_VOICE)
    assert turn.request is None and turn.did
    assert turn.reply_text == "The volume is 50% now."
    assert pc.loud == 50
    pc.obeys = False
    assert "didn't" in core.submit_text("volume up").reply_text
    said = [e.summary for e in core.activity()]
    assert any("Control of this PC" in line for line in said)


@pytest.mark.parametrize(
    "said",
    ["volume kuraikadha", "volume yethudha", "mute edukadha", "next song vendam",
     "screen 2 la podu", "volume koraikanuma", "paattu niruthiten", "satham adhigama irukku",
     "konjam volume yethu", "mute pannen", "volume decrease pannen", "next song pannen"],
)  # fmt: skip
def test_loose_words_never_act_at_once(world: World, said: str) -> None:
    world.core.settings.set("pc.quick", True)
    turn = world.core.submit_text(said)
    assert not turn.did and world.pc.log == [] and world.pc.loud == 40


def test_closing_and_web_pages_always_ask(world: World) -> None:
    world.core.settings.set("pc.quick", True)
    for said in ("close chrome", "open youtube", "open word"):
        turn = world.core.submit_text(said)
        assert turn.request is not None and not turn.did, said
        world.core.deny(turn.request.id)
    assert world.pc.log == [] and world.launcher.started == []


@pytest.mark.parametrize("closed", ["pause", "lock"])
def test_nothing_runs_while_paused_or_locked(world: World, closed: str) -> None:
    world.core.settings.set("pc.quick", True)
    getattr(world.core, closed)()
    for said in ("volume up", "mute", "open youtube", "minimise all windows"):
        turn = world.core.submit_text(said)
        assert turn.request is None and not turn.did
    assert world.pc.log == []


def test_a_no_in_the_sentence_is_asked_about_even_then(world: World) -> None:
    world.core.settings.set("pc.quick", True)
    turn = world.core.submit_text("I can't hear, no, volume up")
    assert not turn.did and world.pc.log == []


# -- web pages -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("said", "browser", "url"),
    [
        ("open youtube", CHROME, "https://www.youtube.com/"),
        ("search google for python tutorials", CHROME,
         "https://www.google.com/search?q=python%20tutorials"),
        ("Eva, Chrome open panni YouTube la machine learning tutorials search pannu.", CHROME,
         "https://www.youtube.com/results?search_query=machine%20learning%20tutorials"),
        ("open youtube in edge", EDGE, "https://www.youtube.com/"),
        ("open python docs", CHROME, "https://docs.python.org/3/"),
        ("open example.org/news", CHROME, "https://example.org/news"),
        ("search for a&b=c #1", CHROME, "https://www.google.com/search?q=a%26b%3Dc%20%231"),
        ("யூடியூபில் சமையல் தேடு", CHROME, None),
    ],
)  # fmt: skip
def test_a_page_opens_after_approval_with_one_address(
    world: World, said: str, browser: str, url: str | None
) -> None:
    turn = world.core.submit_text(said)
    assert turn.request is not None, turn.reply_text
    assert getattr(world.launcher, "pages", []) == []
    assert dict(turn.request.preview.rows)["Leaves this PC"]
    assert world.approve(turn) == "completed"
    ((used, opened),) = world.launcher.pages
    assert used == browser
    assert opened == url or url is None
    assert opened.isascii() and " " not in opened


def test_a_search_goes_on_in_the_browser_just_opened(world: World) -> None:
    first = world.core.submit_text("open edge")
    assert world.approve(first) == "completed"
    turn = world.core.submit_text("Search for Python tutorials.")
    assert turn.request is not None and turn.request.params["program"] == EDGE
    assert dict(turn.request.preview.rows)["Search for"] == "Python tutorials"
    world.core.deny(turn.request.id)
    world.clock.advance(timedelta(minutes=11).total_seconds())
    later = world.core.submit_text("Search for Python tutorials.")
    assert later.request is not None and later.request.params["program"] == CHROME


def test_a_secret_never_goes_into_a_search(world: World) -> None:
    turn = world.core.submit_text("search google for my password is hunter2-Blue!")
    assert turn.request is None and "won't send" in turn.reply_text


@pytest.mark.parametrize(
    "typed",
    [
        "http://127.0.0.1", "https://localhost", "https://user:pw@example.org", "file:///C:/x.html",
        "javascript:alert(1)", "https://example.org:8080", "https://xn--ggle-0nda.com",
        "https://router.local", "https://exa mple.org", "https://gооgle.com", "readme.txt",
        "--new-window", "https://example.org/\"--x", "10.0.0.1",
    ],
)  # fmt: skip
def test_addresses_that_arent_plain_public_pages(typed: str) -> None:
    assert typed_address(typed) is None


def test_http_becomes_https() -> None:
    assert typed_address("http://example.org/a?b=1#c") == "https://example.org/a?b=1#c"


@pytest.mark.parametrize(
    "change",
    [
        {"url": "https://evil.example.org/"}, {"site": "nowhere"}, {"program": "cmd.exe"},
        {"program": r"C:\Windows\System32\cmd.exe /c calc.exe"}, {"words": "other"}, {"more": "1"},
    ],
)  # fmt: skip
def test_the_address_has_to_be_the_one_eva_builds(world: World, change: dict[str, str]) -> None:
    params = {
        "site": "google", "words": "cats", "url": "https://www.google.com/search?q=cats",
        "browser": "Google Chrome", "program": CHROME,
    }  # fmt: skip
    core = world.core
    ok = core._commands.propose(ActionProposal("web.open", 1, params))
    assert ok.request is not None
    core.deny(ok.request.id)
    assert (
        core._commands.propose(ActionProposal("web.open", 1, {**params, **change})).request is None
    )


def test_only_a_known_browser_gets_an_address(world: World) -> None:
    params = {
        "site": "google", "words": "", "url": "https://www.google.com/", "browser": "Word",
        "program": WORD,
    }  # fmt: skip
    turn = world.core._commands.propose(ActionProposal("web.open", 1, params))
    assert turn.request is None and world.core.pending() == []


def test_a_browser_replaced_meanwhile_gets_nothing(world: World) -> None:
    turn = world.core.submit_text("open youtube")
    world.launcher.version = "2"
    assert world.approve(turn) == "resource_changed"
    assert getattr(world.launcher, "pages", []) == []


def test_a_spoken_request_can_be_approved_in_the_window(world: World) -> None:
    turn = world.core.submit_text("open youtube", Origin.LOCAL_VOICE)
    assert turn.request is not None and turn.request.state is RequestState.PENDING_APPROVAL
    assert world.approve(turn) == "completed"
