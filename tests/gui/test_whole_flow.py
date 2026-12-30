"""The whole of it, from the tray and back, without a hand on the PC except for the approvals.
The microphone, the recogniser, the voices, the programs and the PC are stand-ins."""

from __future__ import annotations

import pytest

from eva.core.application import EvaCore
from eva.core.services.apps import App
from eva.core.voice.session import Stage
from eva.desktop.ui.hands_free import ALRIGHT
from tests.gui.test_hands_free import (  # noqa: F401
    Until,
    eva,
    listening,
    ready,
    said,
    until,
    waiting,
)
from tests.gui.test_talking import Talk
from tests.integration.test_pc_and_web import CHROME, FakePc
from tests.integration.test_programs_files import FakeLauncher

# ruff: noqa: F811 - the fixtures are shared


def approve(eva: Talk, until: Until, title: str) -> None:
    until(lambda: [v.title for v in eva.controller.pending()] == [title])
    view = eva.controller.pending()[0]
    assert eva.controller.approve(view.id, view.digest).ok


@pytest.fixture
def launcher(monkeypatch: pytest.MonkeyPatch) -> FakeLauncher:
    """Before ``eva``, so that its core is made with these programs."""
    made = FakeLauncher()
    made.found = [App("sys-0000000000000001", "Google Chrome", CHROME)]
    create = EvaCore.create
    monkeypatch.setattr(
        EvaCore, "create", lambda *a, **k: create(*a, launcher=made, controls=FakePc(), **k)
    )
    return made


def test_from_the_tray_by_voice_and_back(launcher: FakeLauncher, eva: Talk, until: Until) -> None:
    ready(eva, until)
    eva.window.hide()  # 1. only the tray
    overlay = eva.window.hands

    eva.room.clap_twice()  # 2. two claps
    until(overlay.isVisible)  # 3. the Reactor, over the desktop
    until(said(eva, "Yes, Maya?"))  # 4. a spoken greeting
    until(lambda: listening(eva))

    eva.room.say("Open Chrome.")  # 5. and 6. a command, understood
    until(waiting(eva, Stage.APPROVAL))
    until(said(eva, "Shall I open Google Chrome?"))
    assert launcher.started == []  # nothing before the approval
    approve(eva, until, "Open Google Chrome?")  # 7. the owner's own yes, in the approval window
    until(lambda: bool(launcher.started))  # 8. done
    until(said(eva, "Google Chrome"))  # 9. and said
    until(lambda: listening(eva))

    eva.room.say("Search for Python tutorials")  # 10. the next request, without waking Eva again
    approve(eva, until, "Search Google?")
    until(lambda: bool(getattr(launcher, "pages", [])))
    browser, address = launcher.pages[0]
    assert browser == CHROME and address.endswith("q=Python%20tutorials")
    until(lambda: listening(eva))

    eva.room.say("That's all.")  # 11. back to standby
    until(waiting(eva, Stage.STANDBY))
    until(lambda: not overlay.isVisible())
    assert ALRIGHT in eva.room.voices.said
    assert not eva.window.isVisible()  # the main window never came up
    assert eva.controller.hands.microphone_open


def test_a_spoken_no_also_takes_the_window_away(
    launcher: FakeLauncher, eva: Talk, until: Until
) -> None:
    ready(eva, until)
    eva.controller.hands.activate("clap")
    until(lambda: listening(eva))
    eva.room.say("Open Chrome.")
    until(waiting(eva, Stage.APPROVAL))
    until(lambda: len(eva.window.approval_windows()) == 1)
    until(lambda: not eva.controller.voice.hears_itself())
    eva.room.say("No.")
    until(lambda: not eva.controller.pending())
    assert eva.window.approval_windows() == []  # it was the owner's own answer
    assert launcher.started == []
