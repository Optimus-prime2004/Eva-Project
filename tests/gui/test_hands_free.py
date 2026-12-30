"""A conversation without touching anything, on stand-ins for the microphone, the recogniser and
the voices. No real device is opened. What matters most: the microphone is closed unless the owner
opened it, a lock closes it at once, and nothing said aloud approves anything."""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from eva.core.application import EvaCore
from eva.core.clock import ManualClock
from eva.core.domain.states import RequestState
from eva.core.voice.session import Stage
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.fonts import load_fonts
from eva.desktop.ui.hands_free import ALRIGHT, NOT_BY_VOICE, NOT_CAUGHT
from eva.desktop.ui.main_window import MainWindow
from eva.desktop.ui.theme import install_theme
from tests.gui.fakes import QUIET, WAKE_SOUND, FakeModel, FakeWake, Room
from tests.gui.test_talking import Talk
from tests.helpers import T0, ZONE, make_env
from tests.integration.test_programs_files import FakeLauncher

SECOND = QUIET * 20


@pytest.fixture
def eva(qtbot: QtBot, tmp_path: Path) -> Iterator[Talk]:
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    install_theme(app, load_fonts(), mode="dark")
    env = make_env(tmp_path)
    core = EvaCore.create(env.store, ManualClock(T0), env.keyring.audit_mac, ZONE)
    model, room = FakeModel(), Room(wake=FakeWake())
    controller = DesktopController(core, reduce_motion=True, model=model, kit=room.kit)
    window = MainWindow(controller)
    qtbot.addWidget(window)
    window.show()
    controller.startup()
    controller.set_display_name("Maya")
    one = Talk(core, controller, window, model, room)
    one.set("sound.on", False)
    one.set("voice.speak", True)
    yield one
    controller.shutdown()
    window.close_all_popups()
    window.close()
    window.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.fixture
def until(qtbot: QtBot) -> Callable[[Callable[[], bool]], None]:
    return lambda check: qtbot.waitUntil(check, timeout=5000)


type Until = Callable[[Callable[[], bool]], None]


def listening(eva: Talk) -> bool:
    """Eva listens, and the last sound it made itself is over."""
    return eva.controller.hands.stage is Stage.LISTENING and not eva.controller.voice.hears_itself()


def waiting(eva: Talk, stage: Stage = Stage.STANDBY) -> Callable[[], bool]:
    return lambda: eva.controller.hands.stage is stage


def meant(eva: Talk, words: str) -> str:
    find = eva.controller.meant(words)
    return "" if find is None else find()


def said(eva: Talk, words: str) -> Callable[[], bool]:
    return lambda: any(words in part for part in eva.room.voices.said)


def ready(eva: Talk, until: Until, *, follow: bool = True) -> None:
    eva.set("voice.microphone", True)
    eva.set("hands.clap", True)
    eva.set("hands.follow", follow)
    until(lambda: eva.controller.hands.microphone_open)


# -- the microphone --------------------------------------------------------------------------------


def test_nothing_listens_until_the_owner_switches_it_on(eva: Talk, qtbot: QtBot) -> None:
    assert eva.controller.hands.stage is Stage.OFF
    eva.set("voice.microphone", True)  # push to talk alone keeps nothing open
    qtbot.wait(50)
    assert eva.room.microphone.lines == 0
    assert not eva.controller.hands.microphone_open


def test_switching_the_microphone_off_closes_it_at_once(eva: Talk, until: Until) -> None:
    ready(eva, until)
    assert eva.controller.hands.microphone_open
    eva.set("voice.microphone", False)
    assert not eva.controller.hands.microphone_open
    until(lambda: not eva.room.microphone.open_now)
    assert eva.controller.hands.stage is Stage.OFF


@pytest.mark.parametrize("how", ["lock", "toggle_pause", "start_lockdown", "lock_with_windows"])
def test_whatever_closes_eva_closes_the_microphone(
    eva: Talk, until: Until, qtbot: QtBot, how: str
) -> None:
    ready(eva, until)
    eva.controller.hands.activate()
    until(lambda: listening(eva))
    getattr(eva.controller, how)()
    assert not eva.controller.hands.microphone_open
    assert eva.controller.hands.stage is Stage.OFF
    until(lambda: not eva.room.microphone.open_now)
    lines = eva.room.microphone.lines
    eva.room.clap_twice()
    qtbot.wait(80)
    assert eva.room.microphone.lines == lines
    assert not eva.controller.hands.activate()


def test_after_a_lock_it_waits_again_only_once_the_owner_unlocked(eva: Talk, until: Until) -> None:
    ready(eva, until)
    eva.controller.lock()
    until(lambda: not eva.room.microphone.open_now)
    eva.controller.unlock()
    until(lambda: eva.controller.hands.microphone_open)
    assert eva.controller.hands.stage is Stage.STANDBY


def test_an_unplugged_microphone_is_told_once_and_tried_again(eva: Talk, until: Until) -> None:
    from eva.core.voice import VoiceError, VoiceProblem

    told: list[str] = []
    eva.controller.voice_problem.connect(told.append)
    real = eva.room.microphone.listen

    def broken(*_a: object, **_k: object) -> None:
        raise VoiceError(VoiceProblem.NO_DEVICE)

    eva.room.microphone.listen = broken  # type: ignore[method-assign]
    eva.set("voice.microphone", True)
    eva.set("hands.clap", True)
    until(lambda: bool(told))
    assert eva.controller.hands.stage is Stage.OFF
    eva.room.microphone.listen = real  # type: ignore[method-assign]
    eva.controller.hands.sync()
    until(waiting(eva))
    assert len(told) == 1


# -- waking up -------------------------------------------------------------------------------------


def test_two_claps_start_a_conversation_and_eva_answers(eva: Talk, until: Until) -> None:
    ready(eva, until)
    eva.room.clap_twice()
    until(said(eva, "Yes, Maya?"))
    until(lambda: listening(eva))


def test_claps_do_nothing_when_they_are_off(eva: Talk, until: Until, qtbot: QtBot) -> None:
    ready(eva, until)
    eva.set("hands.wake", True)
    eva.set("hands.clap", False)
    until(lambda: eva.room.microphone.open_now)
    eva.room.clap_twice()
    qtbot.wait(150)
    assert eva.controller.hands.stage is Stage.STANDBY


def test_the_wake_phrase_and_the_request_in_one_breath(eva: Talk, until: Until) -> None:
    ready(eva, until)
    eva.set("hands.clap", False)
    eva.set("hands.wake", True)
    until(lambda: eva.room.microphone.open_now)
    told: list[tuple[str, str]] = []
    eva.controller.hands.said.connect(lambda who, words: told.append((who, words)))
    eva.room.microphone.hears(WAKE_SOUND)
    eva.room.say("what time is it")
    until(said(eva, "It's"))
    assert told == [("you", "what time is it")]  # no greeting came in between


def test_the_wake_phrase_can_be_switched_on_while_claps_are_listened_for(
    eva: Talk, until: Until
) -> None:
    ready(eva, until)
    fed = eva.room.wake.fed  # type: ignore[union-attr]
    eva.set("hands.wake", True)
    until(lambda: eva.room.wake.fed > fed)  # type: ignore[union-attr]
    eva.set("hands.wake", False)
    until(lambda: eva.room.wake.closed == 1)  # type: ignore[union-attr]


def test_the_wake_phrase_alone_is_greeted(eva: Talk, until: Until) -> None:
    eva.set("voice.microphone", True)
    eva.set("hands.wake", True)
    until(lambda: eva.room.microphone.open_now)
    eva.room.microphone.hears(WAKE_SOUND)
    until(said(eva, "Yes, Maya?"))


def test_a_key_starts_it_without_standby_and_closes_the_microphone_after(
    eva: Talk, until: Until
) -> None:
    eva.set("voice.microphone", True)
    assert eva.controller.hands.activate()
    until(lambda: listening(eva))
    eva.room.say("that's all")
    until(waiting(eva, Stage.OFF))
    until(lambda: not eva.room.microphone.open_now)
    assert ALRIGHT in eva.room.voices.said


# -- talking ---------------------------------------------------------------------------------------


def test_several_turns_without_waking_again_then_back_to_standby(eva: Talk, until: Until) -> None:
    ready(eva, until)
    eva.controller.hands.activate("clap")
    until(lambda: listening(eva))
    eva.room.say("what time is it")
    until(lambda: len(eva.controller.messages) == 2)
    until(lambda: listening(eva))
    eva.room.say("Eva, help")
    until(lambda: len(eva.controller.messages) == 4)
    assert eva.controller.messages[2].text == "help"
    until(lambda: listening(eva))
    eva.room.say("That's all.")
    until(waiting(eva))
    assert ALRIGHT in eva.room.voices.said
    assert eva.controller.hands.microphone_open


def test_without_follow_up_it_goes_back_after_one_answer(eva: Talk, until: Until) -> None:
    ready(eva, until, follow=False)
    eva.controller.hands.activate("clap")
    until(lambda: listening(eva))
    eva.room.say("what time is it")
    until(lambda: len(eva.controller.messages) == 2)
    until(waiting(eva))


def test_silence_ends_the_conversation(eva: Talk, until: Until) -> None:
    ready(eva, until)
    eva.controller.hands.activate("clap")
    until(lambda: listening(eva))
    eva.room.microphone.hears(SECOND * 9)
    until(waiting(eva))
    assert eva.controller.messages == []


def test_stop_listening_completely_releases_the_microphone(eva: Talk, until: Until) -> None:
    ready(eva, until)
    eva.controller.hands.activate("clap")
    until(lambda: listening(eva))
    eva.room.say("Stop listening completely.")
    until(waiting(eva, Stage.OFF))
    until(lambda: not eva.room.microphone.open_now)
    assert eva.controller.setting("voice.microphone") is False
    until(said(eva, "The microphone is off now"))


def test_words_eva_isnt_sure_of_are_asked_about(eva: Talk, until: Until) -> None:
    ready(eva, until)
    eva.controller.hands.activate("clap")
    until(lambda: listening(eva))
    eva.room.recogniser.confidence = 0.3
    eva.room.say("what time is it")
    until(said(eva, "I heard: what time is it"))
    assert eva.controller.messages == []
    until(lambda: listening(eva))
    eva.room.say("yes")
    until(lambda: len(eva.controller.messages) == 2)
    assert eva.controller.messages[0].text == "what time is it"


def test_a_misheard_command_is_asked_about_and_done_only_after_a_yes(
    eva: Talk, until: Until
) -> None:
    ready(eva, until)
    eva.controller.hands.activate("clap")
    until(lambda: listening(eva))
    eva.room.say("என்ன ஒர்க் பெயிண்டிங் இருக்கு")
    until(said(eva, "Did you mean: what work is pending?"))
    assert eva.controller.messages == []
    until(lambda: listening(eva))
    eva.room.say("yes")
    until(lambda: len(eva.controller.messages) == 2)
    assert eva.controller.messages[0].text == "what work is pending"


def test_a_program_name_nobody_has_is_asked_about_too(eva: Talk) -> None:
    assert meant(eva, "யூட்டியூப் ஆ open பண்ணு") in ("", "open youtube")
    eva.core._apps._launcher = FakeLauncher()
    assert meant(eva, "கே்கலேட்டர் ஆ open பண்ணு") == "open Calculator"
    assert meant(eva, "open notepad") == ""
    assert meant(eva, "open frobnicator") == ""


def test_a_wrong_guess_is_dropped(eva: Talk, until: Until) -> None:
    ready(eva, until)
    eva.controller.hands.activate("clap")
    until(lambda: listening(eva))
    eva.room.say("என்ன ஒர்க் பெயிண்டிங் இருக்கு")
    until(said(eva, "Did you mean"))
    until(lambda: listening(eva))
    eva.room.say("no")
    until(said(eva, "Please say it again"))
    assert eva.controller.messages == []


def test_what_answers_evas_question_is_never_guessed_at(eva: Talk) -> None:
    eva.controller.hear("remind me to water the plants")
    assert meant(eva, "என்ன ஒர்க் பெயிண்டிங் இருக்கு") == ""


def test_nothing_understood_is_asked_once_then_it_goes_back(eva: Talk, until: Until) -> None:
    ready(eva, until)
    eva.controller.hands.activate("clap")
    until(lambda: listening(eva))
    eva.room.say("")
    until(said(eva, NOT_CAUGHT[:20]))
    until(lambda: listening(eva))
    eva.room.say("")
    until(waiting(eva))


# -- approvals -------------------------------------------------------------------------------------


def ask_for_a_reminder(eva: Talk, until: Until) -> str:
    ready(eva, until)
    eva.controller.hands.activate("clap")
    until(lambda: listening(eva))
    eva.room.say("remind me to call Ravi in 2 hours")
    until(waiting(eva, Stage.APPROVAL))
    until(lambda: not eva.controller.voice.hears_itself())
    (view,) = eva.controller.pending()
    return view.id


def test_a_spoken_yes_approves_nothing(eva: Talk, until: Until) -> None:
    request = ask_for_a_reminder(eva, until)
    for words in ("yes", "yes approve it", "approve", "okay do it"):
        eva.room.say(words)
    until(said(eva, NOT_BY_VOICE[:25]))
    view = eva.core.request_view(request)
    assert view is not None and view.state is RequestState.PENDING_APPROVAL
    assert eva.controller.reminders() == []


def test_a_spoken_no_denies_it(eva: Talk, until: Until) -> None:
    request = ask_for_a_reminder(eva, until)
    eva.room.say("no")
    until(lambda: not eva.controller.pending())
    view = eva.core.request_view(request)
    assert view is not None and view.state is RequestState.DENIED
    until(lambda: listening(eva))


def test_the_result_is_said_after_the_owner_approved_and_it_goes_on(
    eva: Talk, until: Until
) -> None:
    request = ask_for_a_reminder(eva, until)
    view = eva.core.request_view(request)
    assert view is not None
    eva.controller.approve(request, view.digest)
    until(said(eva, "Reminder set for"))
    until(lambda: listening(eva))


# -- interrupting ----------------------------------------------------------------------------------


def test_eva_doesnt_answer_its_own_voice(eva: Talk, until: Until, qtbot: QtBot) -> None:
    ready(eva, until)
    eva.controller.hands.activate("clap")
    until(lambda: listening(eva))
    eva.room.speakers.waits = True
    eva.room.say("what time is it")
    until(waiting(eva, Stage.SPEAKING))
    eva.room.say("open the door")  # Eva's voice, as the microphone hears it
    eva.room.clap_twice()
    qtbot.wait(150)
    assert len(eva.controller.messages) == 2
    assert eva.controller.hands.stage is Stage.SPEAKING


def test_the_wake_phrase_interrupts_eva(eva: Talk, until: Until) -> None:
    ready(eva, until)
    eva.set("hands.wake", True)
    eva.controller.hands.activate("clap")
    eva.room.microphone.lines = 0
    until(lambda: listening(eva))
    eva.room.speakers.waits = True
    eva.room.say("what time is it")
    until(waiting(eva, Stage.SPEAKING))
    eva.room.microphone.hears(WAKE_SOUND)
    until(lambda: listening(eva))
    assert eva.room.speakers.cut >= 1


def test_with_headphones_talking_interrupts_eva(eva: Talk, until: Until) -> None:
    ready(eva, until)
    eva.set("hands.headphones", True)
    eva.controller.hands.activate("clap")
    until(lambda: listening(eva))
    eva.room.speakers.waits = True
    eva.room.say("what time is it")
    until(waiting(eva, Stage.SPEAKING))
    eva.room.say("help")
    until(lambda: eva.room.speakers.cut >= 1)
    eva.room.speakers.waits = False
    until(lambda: len(eva.controller.messages) == 4)


def test_with_headphones_words_begun_as_eva_ends_arent_lost(eva: Talk, until: Until) -> None:
    ready(eva, until)
    eva.set("hands.headphones", True)
    eva.controller.hands.activate("clap")
    until(lambda: listening(eva))
    eva.room.speakers.waits = True
    eva.room.say("what time is it")
    until(waiting(eva, Stage.SPEAKING))
    eva.room.say("help")
    eva.room.speakers.waits = False
    until(lambda: len(eva.controller.messages) == 4)


def test_stop_ends_what_a_model_is_doing(eva: Talk, until: Until) -> None:
    eva.set("ai.provider", "ollama")
    eva.set("ai.model", "fake:1b")
    eva.model.waits = True
    ready(eva, until)
    eva.controller.hands.activate("clap")
    until(lambda: listening(eva))
    eva.room.say("tell me about the history of Rome please")
    until(lambda: eva.controller.ai.busy)
    until(waiting(eva, Stage.THINKING))
    eva.room.say("Stop.")
    until(lambda: not eva.controller.ai.busy)
    until(said(eva, "Stopped"))


def test_stop_is_heard_while_eva_still_makes_out_the_request(eva: Talk, until: Until) -> None:
    eva.set("ai.provider", "ollama")
    eva.set("ai.model", "fake:1b")
    eva.model.waits = True
    ready(eva, until)
    eva.controller.hands.activate("clap")
    until(lambda: listening(eva))
    recogniser, go = eva.room.recogniser, threading.Event()
    plain = recogniser.hear

    def slowly(*given: object) -> object:
        go.wait(5)
        return plain(*given)  # type: ignore[arg-type]

    recogniser.hear = slowly  # type: ignore[method-assign, assignment]
    eva.room.say("tell me about the history of Rome please")
    until(waiting(eva, Stage.THINKING))
    eva.room.say("Stop.")
    until(lambda: eva.room.microphone.line.empty())
    go.set()
    until(said(eva, "Stopped"))
    assert not eva.controller.ai.busy


# -- quiet modes -----------------------------------------------------------------------------------


def test_muted_eva_answers_in_writing_and_still_listens(eva: Talk, until: Until) -> None:
    ready(eva, until)
    eva.controller.toggle_mute()
    assert eva.controller.muted
    eva.controller.hands.activate("clap")
    until(lambda: listening(eva))
    eva.room.say("what time is it")
    until(lambda: len(eva.controller.messages) == 2)
    until(lambda: listening(eva))
    assert eva.room.speakers.played == []


def test_eva_talks_when_only_the_sound_effects_are_off(eva: Talk, until: Until) -> None:
    eva.set("voice.speak", False)  # as it is at first; sounds are off here already
    ready(eva, until)
    assert not eva.controller.muted
    eva.controller.hands.activate("clap")
    until(said(eva, "Yes, Maya?"))
    eva.controller.toggle_mute()
    assert eva.controller.muted
    eva.controller.toggle_mute()
    assert eva.controller.setting("hands.speak") is True
    assert not eva.controller.muted


def test_a_conversation_by_voice_is_spoken_even_when_typed_answers_arent(
    eva: Talk, until: Until
) -> None:
    eva.set("voice.speak", False)
    eva.set("sound.on", True)
    ready(eva, until)
    eva.controller.hands.activate("clap")
    until(said(eva, "Yes, Maya?"))


def test_private_mode_says_no_name(eva: Talk, until: Until) -> None:
    ready(eva, until)
    eva.controller.set_private(True)
    assert eva.controller.hands.greeting() == "Yes?"
