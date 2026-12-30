"""Faults an independent review found in conversations by voice and in doing several steps."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

import pytest
from pytestqt.qtbot import QtBot

from eva.core.assistant.steps import Step
from eva.core.domain.models import Origin
from eva.core.voice import Heard, VoiceError, VoiceProblem
from eva.core.voice.session import Stage
from eva.desktop.ui import steps as running
from tests.gui.fakes import QUIET, SPEECH
from tests.gui.test_hands_free import Until, eva, listening, meant, ready, said, until  # noqa: F401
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


def heard_whole(eva: Talk, long: str = "") -> list[tuple[str, bool]]:
    """What the speakers play from now on, and whether it was heard to its end. What has ``long``
    in it takes until somebody interrupts, once: what was made ready before has no name here."""
    log: list[tuple[str, bool]] = []

    def play(
        pcm: bytes, rate: int, *, channels: int = 1, device: str = "",
        stopped: Callable[[], bool] = lambda: False,
        at: Callable[[float], None] = lambda _s: None,
    ) -> bool:  # fmt: skip
        text = eva.room.voices.said[-1]
        holds = long and long in text and (text, False) not in log
        end = time.monotonic() + (30 if holds else 0.3)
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


@pytest.mark.parametrize("how", ["wake", "headphones", "end", "talk"])
def test_who_interrupts_eva_between_steps_ends_the_rest(
    launcher: object, eva: Talk, until: Until, qtbot: QtBot, how: str
) -> None:
    """Small controls run at once here, so the next step would be done, not only asked about."""
    ready(eva, until)
    controller = eva.controller
    assert controller.set_setting("pc.quick", True)
    if how == "headphones":
        eva.set("hands.headphones", True)
        until(lambda: controller.hands.microphone_open)
    controller.hands.activate()
    until(lambda: listening(eva))
    log = heard_whole(eva, long="It's")
    controller.hands._set_stage(Stage.THINKING)
    controller.steps.start(
        (Step("do", "what time is it"), Step("do", "volume up", acts=True)), Origin.LOCAL_VOICE
    )
    until(lambda: any("It's" in part for part in eva.room.voices.said))
    until(lambda: controller.voice.speaking)
    if how == "wake":
        controller.hands.activate("wake")
    elif how == "headphones":
        eva.room.say("what about the weather")
        until(lambda: not controller.voice.speaking)
    elif how == "end":
        controller.hands.end()
    else:
        controller.voice.listen()  # Talk is held
    until(lambda: any("It's" in text and not whole for text, whole in log))
    qtbot.wait(400)
    assert eva.core._pc._controls.log == []  # type: ignore[attr-defined]
    assert not controller.steps.running
    assert any("stopped at step 1 of 2" in m.text for m in controller.messages)


def test_waking_eva_ends_steps_that_were_typed(
    launcher: object, eva: Talk, until: Until, qtbot: QtBot
) -> None:
    ready(eva, until)
    controller = eva.controller
    assert controller.set_setting("pc.quick", True)
    eva.set("voice.speak", True)
    until(lambda: controller.hands.waits)
    log = heard_whole(eva, long="It's")
    controller.steps.start(
        (Step("do", "what time is it"), Step("do", "volume up", acts=True)), Origin.LOCAL_UI
    )
    until(lambda: any("It's" in part for part in eva.room.voices.said))
    until(lambda: controller.voice.speaking)
    controller.hands.activate("wake")
    until(lambda: any("It's" in text and not whole for text, whole in log))
    until(lambda: listening(eva))
    qtbot.wait(300)
    assert eva.core._pc._controls.log == []  # type: ignore[attr-defined]
    assert any("stopped at step 1 of 2" in m.text for m in controller.messages)


def test_why_eva_stopped_is_shown_even_when_interrupted(
    launcher: object, eva: Talk, until: Until
) -> None:
    ready(eva, until)
    controller = eva.controller
    controller.hands.activate()
    until(lambda: listening(eva))
    heard_whole(eva, long="Shall I")
    controller.hands._set_stage(Stage.THINKING)
    controller.steps.start(
        (Step("do", "what time is it"), Step("do", "open chrome", acts=True)), Origin.LOCAL_VOICE
    )
    until(lambda: bool(controller.pending()))
    until(lambda: controller.voice.speaking)
    controller.deny(controller.pending()[0].id)
    assert controller.voice.speaking
    controller.hands.activate("wake")
    until(lambda: any("stopped at step 2 of 2" in m.text for m in controller.messages))


def test_opening_a_file_ends_the_steps_and_says_so(tools: Tools, pc: FakePc, qtbot: QtBot) -> None:
    place = tools.open_folder()
    tools.model.waits = True
    controller = tools.controller
    controller.steps.start(
        (Step("do", "what is the capital of France"), Step("do", "open calculator", acts=True)),
        Origin.LOCAL_UI,
    )
    qtbot.waitUntil(lambda: controller.ai.busy, timeout=3000)
    controller.attach(place.id, "report march.txt")
    qtbot.waitUntil(lambda: "stopped at step 1 of 2" in shown(tools), timeout=3000)
    assert not controller.steps.running and not controller.busy


@pytest.mark.parametrize("wish", ["file", "project"])
def test_opening_a_file_during_a_search_ends_the_steps(
    tools: Tools, pc: FakePc, qtbot: QtBot, wish: str
) -> None:
    tools.open_folder()
    controller, go = tools.controller, threading.Event()
    controller.tools._worker.submit(lambda: go.wait(3))
    controller.send(
        "find the file invoice.txt, then open calculator"
        if wish == "file"
        else "find my Python project, then open calculator"
    )
    qtbot.waitUntil(lambda: controller.tools.busy, timeout=3000)
    controller.opened("")  # a file that was being read already
    go.set()
    qtbot.waitUntil(lambda: "stopped at step 1 of 2" in shown(tools), timeout=3000)
    assert not controller.steps.running and not controller.busy


def test_a_file_opened_while_another_is_read_is_told_to_the_first(tools: Tools) -> None:
    place = tools.open_folder()
    told: list[str] = []
    tools.controller.attach(place.id, "report march.txt", told.append)
    tools.controller.attach(place.id, "report march.txt")
    assert told and "wasn't opened" in told[0]


def test_ai_switched_off_ends_the_steps(tools: Tools, pc: FakePc, qtbot: QtBot) -> None:
    tools.model.waits = True
    controller = tools.controller
    controller.steps.start(
        (Step("do", "what is the capital of France"), Step("do", "open calculator", acts=True)),
        Origin.LOCAL_UI,
    )
    qtbot.waitUntil(lambda: controller.ai.busy, timeout=3000)
    assert controller.set_setting("ai.provider", "off")
    qtbot.waitUntil(lambda: "stopped at step 1 of 2" in shown(tools), timeout=3000)
    assert not controller.steps.running and controller.pending() == []


def test_a_conversation_goes_on_when_its_answer_was_dropped(
    launcher: object, eva: Talk, until: Until
) -> None:
    ready(eva, until)
    eva.core.settings.set("ai.provider", "ollama")
    eva.core.settings.set("ai.model", "fake:1b")
    eva.model.waits = True
    controller = eva.controller
    controller.hands.activate()
    until(lambda: listening(eva))
    controller.hands._set_stage(Stage.THINKING)
    controller.steps.start(
        (Step("do", running.EXPLAIN), Step("do", "open chrome", acts=True)), Origin.LOCAL_VOICE
    )
    until(lambda: controller.ai.busy)
    controller.opened("I read the text in the part you picked.")
    until(said(eva, "stopped at step 1 of 2"))
    until(lambda: listening(eva))


def test_nothing_starts_after_eva_was_closed(
    launcher: object, eva: Talk, until: Until, qtbot: QtBot
) -> None:
    ready(eva, until)
    controller = eva.controller
    controller.hands.activate()
    until(lambda: listening(eva))
    eva.room.speakers.waits = True
    controller.hands._set_stage(Stage.THINKING)
    controller.steps.start(
        (Step("do", "what time is it"), Step("do", "open chrome", acts=True)), Origin.LOCAL_VOICE
    )
    until(lambda: controller.voice.speaking)
    count = len(controller.messages)
    controller.shutdown()
    qtbot.wait(300)
    assert len(controller.messages) == count and not controller.steps.running


def test_the_idle_timer_ends_with_eva(eva: Talk, until: Until) -> None:
    ready(eva, until)
    until(eva.controller.idle_timer.isActive)
    eva.controller.shutdown()
    assert not eva.controller.idle_timer.isActive()  # it leads to the settings, closed by then


# -- a conversation --------------------------------------------------------------------------------


def test_private_mode_clears_what_was_heard(eva: Talk, until: Until) -> None:
    ready(eva, until)
    eva.controller.hands.activate()
    until(lambda: listening(eva))
    eva.room.say("remind me to see the clinic tomorrow at 5 pm")
    until(lambda: bool(eva.controller.pending()))
    overlay = eva.window.hands
    assert "clinic" in overlay.heard.text()
    eva.controller.set_private(True)
    assert "clinic" not in overlay.heard.text() + overlay.answer.text() + overlay.captions.text()


def test_a_new_conversation_ends_evas_question(
    launcher: object, eva: Talk, until: Until, qtbot: QtBot
) -> None:
    ready(eva, until)
    eva.controller.hands.activate()
    until(lambda: listening(eva))
    eva.room.recogniser.confidence = 0.4
    eva.room.say("open chrome")
    until(said(eva, "I heard: open chrome"))
    until(lambda: listening(eva))
    eva.room.recogniser.confidence = 0.9
    eva.controller.new_conversation()
    eva.room.say("yes")
    qtbot.wait(600)
    assert eva.controller.pending() == []


def test_in_private_mode_a_television_doesnt_keep_eva_listening(eva: Talk, until: Until) -> None:
    ready(eva, until)
    eva.controller.set_private(True)
    until(lambda: eva.controller.hands.microphone_open)
    eva.controller.hands.activate()
    until(lambda: listening(eva))
    eva.room.recogniser.confidence = 0.4
    told: list[str] = []
    eva.controller.hands.said.connect(lambda who, words: told.append(words) if who == "eva" else 0)
    eva.room.say("some talk on the television")
    until(lambda: bool(told))
    until(lambda: listening(eva))
    eva.room.say("more talk on the television")
    until(lambda: eva.controller.hands.stage is Stage.STANDBY)
    assert len(told) == 1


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
        assert meant(eva, words) == ""


# -- small faults found in the review before: M20 to M24 ------------------------------------------


def test_the_window_goes_on_while_a_misheard_command_is_worked_out(
    eva: Talk, until: Until, monkeypatch: pytest.MonkeyPatch
) -> None:
    """M20: comparing with every program takes a while."""
    ready(eva, until)
    eva.controller.hands.activate("clap")
    until(lambda: listening(eva))
    where, go = [], threading.Event()

    def slow(_words: str) -> Callable[[], str]:
        def find() -> str:
            where.append(threading.current_thread().name)
            go.wait(5)
            return "open Calculator"

        return find

    monkeypatch.setattr(eva.controller, "meant", slow)
    eva.room.say("கேல ஓப பண்ண")
    until(lambda: bool(where))
    assert where[0] != threading.main_thread().name
    assert eva.controller.hands.stage is Stage.THINKING
    go.set()
    until(lambda: any("Did you mean" in t for t in eva.room.voices.said))


@pytest.mark.parametrize("how", ["said", "lock"])
def test_a_stop_ends_working_out_what_was_meant(
    eva: Talk, until: Until, monkeypatch: pytest.MonkeyPatch, how: str
) -> None:
    ready(eva, until)
    eva.controller.hands.activate("clap")
    until(lambda: listening(eva))
    go, begun = threading.Event(), threading.Event()
    monkeypatch.setattr(
        eva.controller,
        "meant",
        lambda _words: lambda: (begun.set(), go.wait(5), "open Calculator")[2],
    )
    eva.room.say("கேல ஓப பண்ண")
    until(begun.is_set)
    asked: list[str] = []
    monkeypatch.setattr(eva.controller, "hear", asked.append)
    if how == "lock":
        eva.controller.lock()
        go.set()
        until(lambda: eva.controller.hands.stage is Stage.OFF)
    else:
        # The one worker is still busy with the first sentence, so this is made out after it.
        eva.controller.hands._understood(Heard("Stop.", 0.9), Stage.THINKING)
        go.set()
        until(said(eva, "Stopped."))
        until(lambda: listening(eva))
    time.sleep(0.1)
    assert asked == []
    assert not any("Did you mean" in t for t in eva.room.voices.said)


def test_no_wake_detector_without_a_microphone(eva: Talk, until: Until) -> None:
    """M21: it was started again every few seconds before Eva found that out."""

    def nothing(*_given: object, **_named: object) -> None:
        raise VoiceError(VoiceProblem.NO_DEVICE)

    eva.room.microphone.listen = nothing  # type: ignore[method-assign, assignment]
    made: list[int] = []
    kit = eva.controller.voice.kit
    object.__setattr__(kit, "wake", lambda *_a: made.append(1) or eva.room.wake)
    eva.set("voice.microphone", True)
    eva.set("hands.wake", True)
    until(lambda: eva.controller.hands._told)
    assert made == []


def test_a_typed_message_doesnt_swallow_how_the_steps_ended(tools: Tools, qtbot: QtBot) -> None:
    """M23"""
    runner = tools.controller.steps
    runner._last, runner._next = "Several projects fit: a, b.", lambda: None
    tools.controller.send("hello")
    assert "Several projects fit: a, b." in [m.text for m in tools.controller.messages]


def test_a_step_that_waits_for_approval_is_named(tools: Tools) -> None:
    """M24: the approval stays open, and Eva says so."""
    runner = tools.controller.steps
    runner._steps = (Step("pc", "open calculator"), Step("pc", "open notepad"))
    runner._at, runner._request = 0, "waiting"
    assert runner.interrupt() == (
        "I stopped at step 1 of 2, and did nothing after it. That step still waits for your "
        "approval."
    )
