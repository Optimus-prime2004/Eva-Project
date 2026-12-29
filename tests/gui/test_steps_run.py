"""Doing several steps: each with its own approval, and none after a no, a failure or Stop."""

from __future__ import annotations

import os

import pytest
from pytestqt.qtbot import QtBot

from eva.core.domain.states import RequestState
from eva.desktop.ui.steps import EXPLAIN
from tests.gui.test_tools import Tools, tools  # noqa: F401
from tests.integration.test_pc_and_web import FakePc

# ruff: noqa: F811 - the fixture is shared


@pytest.fixture
def pc(tools: Tools) -> FakePc:
    made = FakePc()
    tools.core._pc._controls = made
    return made


def waiting(tools: Tools, qtbot: QtBot, title: str) -> str:
    def there() -> bool:
        return [v.title for v in tools.controller.pending()] == [title]

    qtbot.waitUntil(there, timeout=3000)
    return tools.controller.pending()[0].id


def say_yes(tools: Tools, request_id: str) -> None:
    view = tools.controller.request_view(request_id)
    assert view is not None
    assert tools.controller.approve(request_id, view.digest).ok


def said(tools: Tools) -> str:
    return "\n".join(m.text for m in tools.controller.messages if m.author == "eva")


def test_the_next_step_waits_for_the_one_before(tools: Tools, pc: FakePc, qtbot: QtBot) -> None:
    tools.controller.send("open calculator and then volume up")
    first = waiting(tools, qtbot, "Open Calculator?")
    assert "Step 1 of 2" in said(tools) and "2. volume up" in said(tools)
    qtbot.wait(50)
    assert len(tools.controller.pending()) == 1 and pc.log == []
    say_yes(tools, first)
    second = waiting(tools, qtbot, "Set the volume to 50%?")
    assert len(tools.launcher.started) == 1
    say_yes(tools, second)
    qtbot.waitUntil(lambda: "That was the last step." in said(tools), timeout=3000)
    assert pc.log == [("volume", 50)] and not tools.controller.steps.running


@pytest.mark.parametrize("ends", ["deny", "stop", "lock", "message", "new", "expire", "fail"])
def test_nothing_comes_after_a_step_that_didnt_happen(
    tools: Tools, pc: FakePc, qtbot: QtBot, ends: str
) -> None:
    controller = tools.controller
    controller.send("volume up, then open calculator")
    first = waiting(tools, qtbot, "Set the volume to 50%?")
    if ends == "deny":
        controller.deny(first)
    elif ends == "stop":
        controller.stop_all()
    elif ends == "lock":
        controller.lock()
    elif ends == "message":
        controller.send("what time is it")
        say_yes(tools, first)
    elif ends == "new":
        controller.new_conversation()
        say_yes(tools, first)
    elif ends == "expire":
        tools.clock.advance(3600)
        controller.tick()
    else:
        pc.obeys = False
        view = controller.request_view(first)
        assert view is not None and not controller.approve(first, view.digest).ok
    qtbot.wait(80)
    assert tools.launcher.started == [] and not controller.steps.running
    if ends in ("deny", "fail", "expire"):
        assert "stopped at step 1 of 2" in said(tools)
    if ends != "lock":
        assert all(v.state is not RequestState.PENDING_APPROVAL for v in controller.pending())


def test_a_step_that_cant_be_done_is_said(tools: Tools, pc: FakePc, qtbot: QtBot) -> None:
    pc.loud = None
    tools.controller.send("volume up, then open calculator")
    qtbot.waitUntil(lambda: "stopped at step 1 of 2" in said(tools), timeout=3000)
    assert "speaker" in said(tools) and tools.controller.pending() == []


def test_the_newest_error_of_a_project_is_read_and_explained(
    tools: Tools, pc: FakePc, qtbot: QtBot
) -> None:
    tools.open_folder()
    old, new = tools.folder / "old.log", tools.folder / "run.log"
    old.write_text("ValueError: old\n", encoding="utf-8")
    new.write_text("fine\n" * 9000 + "ZeroDivisionError: division by zero\n", encoding="utf-8")
    (tools.folder / "empty.log").write_text("all is well\n", encoding="utf-8")
    os.utime(old, (1, 1))
    tools.controller.send("open calculator, find my Python project and explain the latest error")
    say_yes(tools, waiting(tools, qtbot, "Open Calculator?"))
    qtbot.waitUntil(lambda: "newest error is in run.log" in said(tools), timeout=4000)
    qtbot.waitUntil(lambda: bool(tools.model.asked), timeout=3000)
    heard = tools.model.asked[-1]
    assert EXPLAIN in heard and "ZeroDivisionError" in heard


def test_without_a_project_or_a_log_nothing_is_made_up(
    tools: Tools, pc: FakePc, qtbot: QtBot
) -> None:
    tools.controller.send("explain the latest error in my Python project")
    qtbot.waitUntil(lambda: "look only in folders you open" in said(tools), timeout=3000)
    tools.open_folder()
    tools.controller.send("explain the latest error in my Java project")
    qtbot.waitUntil(lambda: "found no Java project" in said(tools), timeout=3000)
    tools.controller.send("explain the latest error in my Python project")
    qtbot.waitUntil(lambda: "found no log" in said(tools), timeout=3000)
    assert tools.model.asked == []
