"""Faults an independent review found in conversations by voice and in doing several steps."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

import pytest
from pytestqt.qtbot import QtBot

from eva.core.assistant.steps import Step
from eva.core.domain.models import Origin
from eva.core.voice import VoiceError, VoiceProblem
from eva.core.voice.session import Stage
from eva.desktop.ui import steps as running
from tests.gui.fakes import QUIET, SPEECH
from tests.gui.test_hands_free import Until, eva, listening, ready, said, until  # noqa: F401
from tests.gui.test_steps_run import pc, waiting  # noqa: F401
from tests.gui.test_steps_run import said as shown
from tests.gui.test_talking import Talk
from tests.gui.test_tools import Tools, tools  # noqa: F401
from tests.gui.test_whole_flow import launcher  # noqa: F401
from tests.integration.test_pc_and_web import FakePc

# ruff: noqa: F811 - the fixtures are shared


def names(tools: Tools) -> list[str]:
    return [f.path for m in tools.controller.messages for f in m.found]


# -- several steps ---------------------------------------------------------------------------------


@pytest.mark.parametrize("then", ["find the file budget.txt", "find my Python project"])
def test_a_search_is_over_before_the_next_step(
    tools: Tools, pc: FakePc, qtbot: QtBot, then: str
) -> None:
    tools.open_folder()
    (tools.folder / "invoice.txt").write_text("a", encoding="utf-8")
    (tools.folder / "budget.txt").write_text("b", encoding="utf-8")
    tools.controller.send(f"find the file invoice.txt, then {then}")
    qtbot.waitUntil(lambda: "That was the last step." in shown(tools), timeout=4000)
    assert "invoice.txt" in names(tools)
    assert "budget.txt" in names(tools) or "budget" not in then
    assert tools.controller.messages[-1].text == "That was the last step."


def test_a_search_that_finds_nothing_ends_the_rest(tools: Tools, pc: FakePc, qtbot: QtBot) -> None:
    tools.open_folder()
    tools.controller.send("find the file nosuchthing.txt, then open calculator")
    qtbot.waitUntil(lambda: "stopped at step 1 of 2" in shown(tools), timeout=4000)
    qtbot.wait(50)
    assert tools.controller.pending() == []


def test_a_quick_control_that_failed_ends_the_rest(tools: Tools, pc: FakePc, qtbot: QtBot) -> None:
    assert tools.controller.set_setting("pc.quick", True)
    pc.obeys = False
    tools.controller.send("volume up, then open calculator")
    qtbot.waitUntil(lambda: "stopped at step 1 of 2" in shown(tools), timeout=3000)
    assert tools.controller.pending() == []


def heard_whole(eva: Talk) -> list[tuple[str, bool]]:
    """What the speakers play from now on, and whether it was heard to its end."""
    log: list[tuple[str, bool]] = []

    def play(
        pcm: bytes, rate: int, *, channels: int = 1, device: str = "",
        stopped: Callable[[], bool] = lambda: False,
        at: Callable[[float], None] = lambda _s: None,
    ) -> bool:  # fmt: skip
        text, end = eva.room.voices.said[-1], time.monotonic() + 0.3
        while time.monotonic() < end:
            if stopped():
                log.append((text, False))
                return False
            time.sleep(0.005)
        log.append((text, True))
        return True

    eva.room.speakers.play = play  # type: ignore[method-assign]
    return log


def test_each_steps_answer_is_heard_to_its_end(launcher: object, eva: Talk, until: Until) -> None:
    ready(eva, until)
    eva.core.settings.set("ai.provider", "ollama")
    eva.core.settings.set("ai.model", "fake:1b")
    eva.controller.hands.activate()
    until(lambda: listening(eva))
    log = heard_whole(eva)
    eva.controller.hands._set_stage(Stage.THINKING)  # as after a spoken request
    eva.controller.steps.start(
        (Step("do", "what time is it"), Step("do", running.EXPLAIN)), Origin.LOCAL_VOICE
    )
    until(lambda: ("That was the last step.", True) in log)
    assert ("Paris is the capital of France.", True) in log
    assert all(whole for text, whole in log if "steps:" not in text)
    until(lambda: listening(eva))  # and only then is it the owner's turn


def test_stop_while_a_step_is_spoken_ends_the_rest(
    launcher: object, eva: Talk, until: Until, qtbot: QtBot
) -> None:
    ready(eva, until)
    eva.controller.hands.activate()
    until(lambda: listening(eva))
    eva.room.speakers.waits = True
    eva.controller.hands._set_stage(Stage.THINKING)
    eva.controller.steps.start(
        (Step("do", "what time is it"), Step("do", "open chrome", acts=True)), Origin.LOCAL_VOICE
    )
    until(lambda: eva.controller.voice.speaking)
    eva.controller.stop_all()
    eva.room.speakers.waits = False
    qtbot.wait(300)
    assert not eva.controller.steps.running and eva.controller.pending() == []


# -- a conversation --------------------------------------------------------------------------------


def test_in_private_mode_an_unsure_sentence_is_not_shown(eva: Talk, until: Until) -> None:
    ready(eva, until)
    eva.controller.set_private(True)
    until(lambda: eva.controller.hands.microphone_open)
    eva.controller.hands.activate()
    until(lambda: listening(eva))
    told: list[str] = []
    eva.controller.hands.said.connect(lambda who, words: told.append(words) if who == "eva" else 0)
    eva.room.recogniser.confidence = 0.4
    eva.room.say("remind me to see the clinic tomorrow at 5 pm")
    until(lambda: bool(told))
    until(lambda: listening(eva))
    assert not any("clinic" in words for words in told)
    overlay = eva.window.hands
    assert "clinic" not in overlay.answer.text() + overlay.heard.text()
    eva.room.recogniser.confidence = 0.9
    eva.room.say("என்ன ஒர்க் பெயிண்டிங் இருக்கு")
    until(lambda: len(eva.controller.messages) == 2)  # taken as it is
    assert not any("Did you mean" in words for words in told)


def test_a_typed_message_ends_evas_question(launcher: object, eva: Talk, until: Until) -> None:
    ready(eva, until)
    eva.controller.hands.activate()
    until(lambda: listening(eva))
    eva.room.recogniser.confidence = 0.4
    eva.room.say("open chrome")
    until(said(eva, "I heard: open chrome"))
    until(lambda: listening(eva))
    eva.room.recogniser.confidence = 0.9
    eva.controller.send("no, remind me to call mom tomorrow at 5 pm")
    assert eva.core.awaiting_answer
    until(said(eva, "Just to be sure"))  # Eva doesn't listen while it asks that aloud
    until(lambda: listening(eva))
    eva.room.say("yes")
    until(lambda: bool(eva.controller.pending()))
    assert not any("Chrome" in v.title for v in eva.controller.pending())


@pytest.mark.parametrize("word", ["no", "yes"])
def test_an_answer_about_a_request_that_waited_already(
    launcher: object, eva: Talk, until: Until, word: str
) -> None:
    ready(eva, until)
    eva.controller.send("open chrome")
    assert eva.controller.pending()
    eva.controller.hands.activate()
    until(lambda: listening(eva))
    eva.room.say(word)
    if word == "no":
        until(lambda: not eva.controller.pending())
    else:
        until(said(eva, "can't take a yes by voice"))
        assert len(eva.controller.pending()) == 1


def test_stop_begun_before_the_approval_appears_counts(
    launcher: object, eva: Talk, until: Until, qtbot: QtBot
) -> None:
    ready(eva, until)
    hands = eva.controller.hands
    eva.core.settings.set("ai.provider", "ollama")
    eva.core.settings.set("ai.model", "fake:1b")
    eva.model.waits = True
    hands.activate()
    until(lambda: listening(eva))
    eva.room.say("tell me about the capital of France")
    until(lambda: eva.controller.ai.busy and hands.stage is Stage.THINKING)
    qtbot.wait(300)
    ear = hands._ear
    eva.room.recogniser.next.append("stop")
    eva.room.microphone.hears(SPEECH)
    until(lambda: ear.started)
    eva.set("hands.speak", False)
    eva.set("voice.speak", False)
    turn = eva.core.submit_text("open chrome", Origin.LOCAL_VOICE)
    eva.controller.ai.cancel()
    eva.controller.take(turn)
    until(lambda: hands.stage is Stage.APPROVAL)
    eva.room.microphone.hears(QUIET * 60)
    until(lambda: not eva.controller.pending())


def test_a_missing_microphone_is_told_once_however_often_it_is_tried(
    eva: Talk, until: Until, qtbot: QtBot
) -> None:
    told: list[str] = []
    tries: list[int] = []
    eva.controller.voice_problem.connect(told.append)

    def broken(*_a: object, **_k: object) -> None:
        tries.append(1)
        raise VoiceError(VoiceProblem.NO_DEVICE)

    eva.room.microphone.listen = broken  # type: ignore[method-assign,assignment]
    eva.controller.hands._again.setInterval(30)
    eva.set("voice.microphone", True)
    eva.set("hands.clap", True)
    until(lambda: len(tries) > 5)
    assert len(told) == 1


def test_nothing_is_loaded_after_a_lock(eva: Talk, until: Until, qtbot: QtBot) -> None:
    ready(eva, until)
    go = threading.Event()
    eva.controller.hands._mind.submit(lambda: go.wait(3))  # busy with the sentence before
    eva.controller.hands.activate()
    eva.controller.lock()
    before = eva.room.recogniser.prepared
    go.set()
    qtbot.wait(200)
    assert eva.room.recogniser.prepared == before


def test_a_refusal_is_not_taken_for_a_wish(launcher: object, eva: Talk) -> None:
    for words in ("excel open panna vendam", "chrome open pannadhe", "க்ரோம் open பண்ண வேண்டாம்"):
        assert eva.controller.meant(words) == ""
