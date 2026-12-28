"""Answers from a model, speech and sounds, through the controller and the windows. Everything runs
on stand-ins. What matters most: lock, pause and stop end it at once, and a voice approves
nothing."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from eva.core.application import EvaCore, ModelProblem
from eva.core.clock import ManualClock
from eva.core.domain.models import JsonValue
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.fonts import load_fonts
from eva.desktop.ui.main_window import MainWindow
from eva.desktop.ui.orb import OrbState
from eva.desktop.ui.theme import install_theme
from tests.gui.fakes import FakeModel, Room
from tests.helpers import T0, ZONE, make_env

QUESTION = "what is the capital of France?"


@dataclass
class Talk:
    core: EvaCore
    controller: DesktopController
    window: MainWindow
    model: FakeModel
    room: Room

    def set(self, key: str, value: JsonValue) -> None:
        assert self.controller.set_setting(key, value)

    def texts(self) -> list[str]:
        return [m.text for m in self.controller.messages]


@pytest.fixture
def talk(qtbot: QtBot, tmp_path: Path) -> Iterator[Talk]:
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    install_theme(app, load_fonts(), mode="dark")
    env = make_env(tmp_path)
    core = EvaCore.create(env.store, ManualClock(T0), env.keyring.audit_mac, ZONE)
    model, room = FakeModel(), Room()
    controller = DesktopController(core, reduce_motion=True, model=model, kit=room.kit)
    window = MainWindow(controller)
    qtbot.addWidget(window)
    window.resize(1280, 820)
    window.show()
    controller.startup()
    one = Talk(core, controller, window, model, room)
    one.set("ai.provider", "ollama")
    one.set("ai.model", "fake:1b")
    one.set("sound.on", False)
    yield one
    controller.shutdown()
    window.close_all_popups()
    window.close()
    window.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


# -- answers ---------------------------------------------------------------------------------------


def test_a_question_is_answered_by_the_model_and_says_so(talk: Talk, qtbot: QtBot) -> None:
    talk.controller.send(QUESTION)
    qtbot.waitUntil(lambda: len(talk.controller.messages) == 2, timeout=5000)
    answer = talk.controller.messages[-1]
    assert answer.text == talk.model.says
    assert "local AI model" in (answer.label or "")
    assert talk.window.home.live.isHidden()
    assert talk.controller.presence is OrbState.READY


def test_the_answer_shows_while_it_is_written(talk: Talk, qtbot: QtBot) -> None:
    talk.model.waits = True
    talk.controller.send(QUESTION)
    qtbot.waitUntil(lambda: talk.controller.answer == "Paris", timeout=5000)
    assert talk.window.home.live.text.text() == "Paris"
    assert talk.controller.presence is OrbState.PROCESSING
    talk.model.go.set()
    qtbot.waitUntil(lambda: talk.texts()[-1] == talk.model.says, timeout=5000)


@pytest.mark.parametrize("how", ["lock", "toggle_pause", "stop", "new_conversation"])
def test_nothing_of_an_answer_arrives_after_it_was_ended(
    talk: Talk, qtbot: QtBot, how: str
) -> None:
    talk.model.waits = True
    talk.controller.send(QUESTION)
    qtbot.waitUntil(lambda: talk.controller.answer != "", timeout=5000)
    getattr(talk.controller, how)()
    assert talk.controller.answer == "" and not talk.controller.ai.busy
    qtbot.waitUntil(lambda: talk.model.stopped == 1, timeout=5000)
    qtbot.wait(60)
    assert talk.model.says not in talk.texts()


def test_locking_gives_the_models_memory_back(talk: Talk, qtbot: QtBot) -> None:
    talk.controller.send(QUESTION)
    qtbot.waitUntil(lambda: len(talk.controller.messages) == 2, timeout=5000)
    talk.controller.lock()
    qtbot.waitUntil(lambda: talk.model.released == ["fake:1b"], timeout=5000)


def test_a_model_that_fails_is_reported_in_words(talk: Talk, qtbot: QtBot) -> None:
    talk.model.fails = ModelProblem.NO_MEMORY
    talk.controller.send(QUESTION)
    qtbot.waitUntil(lambda: len(talk.controller.messages) == 2, timeout=5000)
    assert "memory" in talk.texts()[-1].lower()


def test_a_new_message_replaces_the_one_being_answered(talk: Talk, qtbot: QtBot) -> None:
    talk.model.waits = True
    talk.controller.send(QUESTION)
    qtbot.waitUntil(lambda: talk.controller.answer != "", timeout=5000)
    talk.model.waits = False
    talk.controller.send("and of Italy, please?")
    qtbot.waitUntil(lambda: talk.texts()[-1] == talk.model.says, timeout=5000)
    qtbot.wait(60)
    assert talk.texts().count(talk.model.says) == 1


def test_quick_ask_shows_the_answer_too(talk: Talk, qtbot: QtBot) -> None:
    overlay = talk.window.overlay
    overlay.toggle()
    overlay.input.setText(QUESTION)
    qtbot.keyClick(overlay.input, Qt.Key.Key_Return)
    qtbot.waitUntil(lambda: overlay.reply_label.text() == talk.model.says, timeout=5000)
    talk.controller.toggle_pause()
    assert overlay.reply_label.text() == ""


# -- listening -------------------------------------------------------------------------------------


def _hold(talk: Talk, qtbot: QtBot) -> None:
    talk.window.home.talk_button.pressed.emit()
    qtbot.waitUntil(lambda: talk.controller.voice.listening, timeout=5000)
    assert talk.room.microphone.open_now


def _let_go(talk: Talk) -> None:
    talk.window.home.talk_button.released.emit()


def test_the_microphone_stays_shut_until_the_owner_allows_it(talk: Talk, qtbot: QtBot) -> None:
    assert not talk.controller.voice.may_listen
    asked: list[bool] = []
    talk.window.home.voice_setup_requested.connect(lambda: asked.append(True))
    talk.window.home.talk_button.pressed.emit()
    qtbot.wait(40)
    assert talk.room.microphone.opened == 0 and asked == [True]
    assert not talk.controller.talk()  # nor by any other way
    qtbot.wait(40)
    assert talk.room.microphone.opened == 0


def test_the_microphone_is_open_only_while_talk_is_held(talk: Talk, qtbot: QtBot) -> None:
    talk.set("voice.microphone", True)
    qtbot.wait(40)
    assert talk.room.microphone.opened == 0  # allowing it opens nothing
    _hold(talk, qtbot)
    assert talk.controller.presence is OrbState.LISTENING
    assert talk.window.topbar.microphone_chip.text_label.text() == "Listening"
    _let_go(talk)
    qtbot.waitUntil(lambda: talk.texts()[:1] == ["help"], timeout=5000)
    assert not talk.room.microphone.open_now
    assert not any(talk.room.microphone.last)  # the recording was overwritten
    assert talk.window.topbar.microphone_chip.text_label.text() == "Push to talk"


@pytest.mark.parametrize("how", ["lock", "toggle_pause", "stop", "lock_with_windows"])
def test_the_microphone_shuts_at_once(talk: Talk, qtbot: QtBot, how: str) -> None:
    talk.set("voice.microphone", True)
    _hold(talk, qtbot)
    getattr(talk.controller, how)()
    assert not talk.controller.voice.listening
    qtbot.waitUntil(lambda: not talk.room.microphone.open_now, timeout=2000)
    qtbot.wait(60)
    assert "help" not in talk.texts()  # what was said until then counts for nothing
    if how != "stop":
        assert not talk.controller.talk()


def test_switching_the_microphone_off_shuts_it(talk: Talk, qtbot: QtBot) -> None:
    talk.set("voice.microphone", True)
    _hold(talk, qtbot)
    talk.set("voice.microphone", False)
    qtbot.waitUntil(lambda: not talk.room.microphone.open_now, timeout=2000)


def test_uncertain_words_wait_for_the_owner(talk: Talk, qtbot: QtBot) -> None:
    talk.set("voice.microphone", True)
    talk.room.recogniser.text, talk.room.recogniser.confidence = "remind me to tall mum", 0.3
    talk.window.activateWindow()
    talk.controller.voice.understood.emit("remind me to tall mum", False)
    home, overlay = talk.window.home.input, talk.window.overlay.input
    assert "remind me to tall mum" in (home.text(), overlay.text())
    assert talk.controller.messages == []


@pytest.mark.parametrize("words", ["approve", "yes approve it", "approve once", "yes"])
def test_a_voice_never_approves(talk: Talk, qtbot: QtBot, words: str) -> None:
    talk.set("ai.provider", "off")
    talk.set("voice.microphone", True)
    talk.controller.voice.understood.emit("remind me to stretch in 10 minutes", True)
    (request,) = talk.controller.pending()
    talk.controller.voice.understood.emit(words, True)
    assert [r.id for r in talk.controller.pending()] == [request.id]
    assert talk.controller.reminders() == []


@pytest.mark.parametrize("words", ["unlock", "resume", "unlock eva"])
def test_a_voice_never_opens_eva(talk: Talk, words: str) -> None:
    talk.set("ai.provider", "off")
    talk.controller.toggle_pause()
    talk.controller.voice.understood.emit(words, True)
    assert talk.controller.paused


# -- speaking --------------------------------------------------------------------------------------


def test_replies_are_silent_until_the_owner_wants_them_spoken(talk: Talk, qtbot: QtBot) -> None:
    talk.controller.send("help")
    qtbot.wait(60)
    assert talk.room.voices.said == []
    talk.set("voice.speak", True)
    talk.room.speakers.waits = True
    talk.controller.send("help")
    qtbot.waitUntil(lambda: talk.controller.voice.speaking, timeout=3000)
    assert talk.controller.presence is OrbState.SPEAKING
    qtbot.waitUntil(lambda: talk.window.home.captions.text() != "", timeout=3000)


@pytest.mark.parametrize("how", ["lock", "toggle_pause", "stop", "lock_with_windows"])
def test_speech_ends_at_once(talk: Talk, qtbot: QtBot, how: str) -> None:
    talk.set("voice.speak", True)
    talk.room.speakers.waits = True
    talk.controller.send("help")
    qtbot.waitUntil(lambda: len(talk.room.speakers.played) == 1, timeout=3000)
    getattr(talk.controller, how)()
    assert not talk.controller.voice.speaking
    assert talk.window.home.captions.text() == ""
    qtbot.waitUntil(lambda: talk.room.speakers.cut == 1, timeout=1000)


def test_a_sentence_still_being_made_is_given_up(talk: Talk, qtbot: QtBot) -> None:
    talk.set("voice.speak", True)
    talk.room.voices.hold = threading.Event()
    talk.controller.send("what is the capital of France?")
    qtbot.waitUntil(lambda: bool(talk.room.voices.said), timeout=3000)
    talk.controller.voice.hush()
    qtbot.waitUntil(lambda: talk.room.voices.stopped, timeout=1000)


def test_nothing_is_spoken_in_private_mode(talk: Talk, qtbot: QtBot) -> None:
    talk.set("voice.speak", True)
    talk.controller.set_private(True)
    assert talk.core.private
    talk.controller.send("help")
    qtbot.wait(80)
    assert talk.room.voices.said == [] and not talk.controller.voice.speaking


def test_mute_silences_both_and_gives_both_back(talk: Talk) -> None:
    talk.set("sound.on", True)
    talk.set("voice.speak", True)
    talk.controller.toggle_mute()
    assert talk.controller.muted
    talk.controller.toggle_mute()
    assert talk.controller.setting("sound.on") and talk.controller.setting("voice.speak")


def test_an_approval_has_a_sound_and_a_muted_one_has_none(talk: Talk, qtbot: QtBot) -> None:
    talk.set("ai.provider", "off")
    talk.set("sound.on", True)
    talk.set("sound.muted", ["confirm"])
    talk.controller.send("remind me to stretch in 10 minutes")
    qtbot.wait(60)
    assert talk.room.speakers.played == []
    talk.set("sound.muted", [])
    talk.controller.send("remind me to stretch in 20 minutes")
    qtbot.waitUntil(lambda: len(talk.room.speakers.played) == 1, timeout=3000)


# -- starting --------------------------------------------------------------------------------------


@pytest.mark.parametrize("how", ["key", "click"])
def test_a_key_or_a_click_skips_the_start_and_still_counts(
    talk: Talk, qtbot: QtBot, how: str
) -> None:
    home = talk.window.home
    home.hero_orb.set_reduce_motion(False)
    talk.window.open_up()
    assert home.hero_orb.waking
    if how == "key":
        qtbot.keyClick(home.input, Qt.Key.Key_H)
        assert home.input.text() == "h"
    else:
        qtbot.mouseClick(talk.window.sidebar.nav_buttons()[1], Qt.MouseButton.LeftButton)
        assert talk.window.topbar.title_label.text() == "Reminders"
    assert not home.hero_orb.waking
