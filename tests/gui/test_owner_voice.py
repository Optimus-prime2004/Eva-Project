"""Only the owner's voice gets an answer, once they asked for that. It approves nothing either way.
The microphone, the recogniser and the voices are stand-ins; nobody's voice is recorded."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from eva.core.application import EvaCore
from eva.core.clock import ManualClock
from eva.core.domain.states import RequestState
from eva.core.services.settings import OWNER_ONLY
from eva.core.voice.owner import SAMPLES, SENTENCES
from eva.core.voice.session import Stage
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.fonts import load_fonts
from eva.desktop.ui.hands_free import NOT_BY_VOICE
from eva.desktop.ui.main_window import MainWindow
from eva.desktop.ui.pages.settings_hands import NO_PROFILE
from eva.desktop.ui.theme import install_theme
from eva.desktop.ui.voice_desk import NOT_THE_OWNER
from eva.desktop.ui.voice_dialog import NOT_ALIKE, TOO_SHORT, VoiceDialog
from tests.gui.fakes import FakeModel, FakeSpeaker, FakeWake, Room
from tests.gui.test_hands_free import Until, listening, ready, said, until, waiting  # noqa: F401
from tests.gui.test_talking import Talk
from tests.helpers import T0, ZONE, make_env

# ruff: noqa: F811 - the fixtures are shared

OWNER, STRANGER = 1, 2


@pytest.fixture
def eva(qtbot: QtBot, tmp_path: Path) -> Iterator[Talk]:
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    install_theme(app, load_fonts(), mode="dark")
    env = make_env(tmp_path)
    core = EvaCore.create(env.store, ManualClock(T0), env.keyring.audit_mac, ZONE)
    model, room = FakeModel(), Room(wake=FakeWake(), speaker=FakeSpeaker(OWNER))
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


def speaker(eva: Talk) -> FakeSpeaker:
    assert eva.room.speaker is not None
    return eva.room.speaker


def teach(eva: Talk) -> None:
    one = speaker(eva).print_of(b"", lambda: False)
    told: list[tuple[bool | None, str]] = []
    eva.controller.save_voice((one,) * SAMPLES, lambda ok, why: told.append((ok, why)))
    assert told == [(True, "")]
    assert eva.controller.setting(OWNER_ONLY) is True


def talking(eva: Talk, until: Until) -> None:
    ready(eva, until)
    eva.controller.hands.activate("clap")
    until(lambda: listening(eva))


# -- conversations ---------------------------------------------------------------------------------


def test_the_owner_is_answered(eva: Talk, until: Until) -> None:
    teach(eva)
    talking(eva, until)
    assert "Maya" not in eva.controller.hands.greeting()  # it could be anybody yet
    eva.room.say("remind me to stretch in 30 minutes")
    until(waiting(eva, Stage.APPROVAL))
    assert [v.state for v in eva.controller.pending()] == [RequestState.PENDING_APPROVAL]


def test_the_greeting_is_made_again_when_it_changes(eva: Talk, until: Until) -> None:
    """While Eva already waits, so that the first greeting is never made only when needed."""
    ready(eva, until)
    until(lambda: "Yes, Maya?" in eva.room.voices.said)
    teach(eva)
    until(lambda: "Yes?" in eva.room.voices.said)
    eva.controller.delete_voice()
    eva.controller.set_display_name("Asha")
    until(lambda: "Yes, Asha?" in eva.room.voices.said)


def test_the_greeting_stays_ready_after_many_changes(eva: Talk, until: Until) -> None:
    ready(eva, until)
    for speed in (1, 2, 3, 4, 5, -1, -2, -3, -4, -5):
        eva.room.voices.said.clear()
        eva.controller.set_setting("voice.speed", speed)
        until(lambda: "Yes, Maya?" in eva.room.voices.said)
        until(lambda: len(eva.room.voices.said) == 3)
    eva.room.voices.said.clear()
    eva.controller.hands.activate("clap")
    until(lambda: listening(eva))
    assert "Yes, Maya?" not in eva.room.voices.said  # it was ready


def test_another_voice_is_told_once_and_then_left(eva: Talk, until: Until) -> None:
    teach(eva)
    talking(eva, until)
    speaker(eva).voice = STRANGER
    heard: list[tuple[str, str]] = []
    eva.controller.hands.said.connect(lambda who, text: heard.append((who, text)))
    eva.room.say("what is my name")
    until(said(eva, NOT_THE_OWNER[:27]))
    until(lambda: listening(eva))
    eva.room.say("remind me to stretch in 30 minutes")
    until(waiting(eva))
    assert eva.controller.pending() == [] and eva.controller.messages == []
    assert [text for who, text in heard if who == "you"] == []


@pytest.mark.parametrize("words", ["Stop.", "That's all.", "Stop listening completely."])
def test_anybody_may_say_stop(eva: Talk, until: Until, words: str) -> None:
    teach(eva)
    talking(eva, until)
    speaker(eva).voice = STRANGER
    eva.room.say(words)
    if "listening" in words:
        until(lambda: not eva.controller.hands.microphone_open)
        assert eva.controller.setting("voice.microphone") is False
    else:
        until(lambda: eva.controller.hands.stage is not Stage.LISTENING)
        assert not said(eva, NOT_THE_OWNER[:27])()


def test_another_voice_cant_answer_what_eva_asked_the_owner(eva: Talk, until: Until) -> None:
    teach(eva)
    talking(eva, until)
    eva.room.recogniser.confidence = 0.3
    eva.room.say("remind me to stretch in 30 minutes")
    until(said(eva, "I heard: "))
    until(lambda: listening(eva))
    eva.room.recogniser.confidence = 0.9
    speaker(eva).voice = STRANGER
    eva.room.say("yes")
    until(said(eva, NOT_THE_OWNER[:27]))
    until(lambda: listening(eva))
    assert eva.controller.pending() == []
    speaker(eva).voice = OWNER
    eva.room.say("yes")
    until(lambda: len(eva.controller.pending()) == 1)


def test_the_owners_voice_approves_nothing(eva: Talk, until: Until) -> None:
    teach(eva)
    talking(eva, until)
    eva.room.say("remind me to stretch in 30 minutes")
    until(waiting(eva, Stage.APPROVAL))
    until(lambda: not eva.controller.voice.hears_itself())
    eva.room.say("yes")
    until(said(eva, NOT_BY_VOICE[:20]))
    assert [v.state for v in eva.controller.pending()] == [RequestState.PENDING_APPROVAL]


@pytest.mark.parametrize("how", ["no profile", "no model", "broken"])
def test_when_it_cant_tell_nobody_is_answered(eva: Talk, until: Until, how: str) -> None:
    if how == "no profile":
        eva.set(OWNER_ONLY, True)
    else:
        teach(eva)
    if how == "no model":
        object.__setattr__(eva.controller.voice.kit, "speaker", None)
        eva.controller.settings_changed.emit("*")
    speaker(eva).broken = how == "broken"
    talking(eva, until)
    eva.room.say("remind me to stretch in 30 minutes")
    until(said(eva, NOT_THE_OWNER[:27]))
    assert eva.controller.pending() == []


def test_the_filter_is_back_after_a_lock(eva: Talk, until: Until) -> None:
    teach(eva)
    ready(eva, until)
    eva.controller.lock()
    eva.controller.unlock()
    until(lambda: eva.controller.hands.microphone_open)
    speaker(eva).voice = STRANGER
    eva.controller.hands.activate("clap")
    until(lambda: listening(eva))
    eva.room.say("remind me to stretch in 30 minutes")
    until(said(eva, NOT_THE_OWNER[:27]))


@pytest.mark.parametrize("voice", [OWNER, STRANGER])
def test_talk_follows_the_same_rule(eva: Talk, until: Until, voice: int) -> None:
    teach(eva)
    eva.set("voice.microphone", True)
    speaker(eva).voice = voice
    problems: list[str] = []
    eva.controller.voice.problem.connect(problems.append)
    eva.room.recogniser.text = "remind me to stretch in 30 minutes"
    assert eva.controller.voice.listen()
    until(lambda: eva.controller.voice.listening)
    eva.controller.voice.release()
    if voice == OWNER:
        until(lambda: len(eva.controller.pending()) == 1)
    else:
        until(lambda: problems == [NOT_THE_OWNER])
        assert eva.controller.pending() == [] and eva.controller.messages == []


# -- teaching --------------------------------------------------------------------------------------


@pytest.fixture
def dialog(eva: Talk, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> VoiceDialog:
    eva.set("voice.microphone", True)
    monkeypatch.setattr("eva.desktop.ui.voice_desk.seconds", lambda _pcm: 3.0)
    page = eva.window.settings_page.hands
    page.load()
    page.teach.click()
    found = eva.window.findChildren(VoiceDialog)
    assert len(found) == 1
    return found[0]


def read(dialog: VoiceDialog, eva: Talk, until: Until) -> None:
    dialog.main.click()
    until(lambda: eva.controller.voice.listening)
    dialog.main.click()
    until(lambda: dialog.main.isEnabled())


def test_nothing_is_recorded_before_the_owner_agrees(eva: Talk, dialog: VoiceDialog) -> None:
    assert not dialog.main.isEnabled()
    dialog.main.click()
    assert eva.room.microphone.opened == 0
    dialog.agree.setChecked(True)
    dialog.main.click()
    assert dialog.sentence.text() == SENTENCES[0]
    assert eva.room.microphone.opened == 0  # only when they start reading


def test_five_sentences_make_a_profile(eva: Talk, dialog: VoiceDialog, until: Until) -> None:
    dialog.agree.setChecked(True)
    dialog.main.click()
    for at in range(SAMPLES):
        assert dialog.sentence.text() == SENTENCES[at]
        read(dialog, eva, until)
    assert eva.controller.voice_made() is None  # not before they save it
    dialog.main.click()
    until(lambda: eva.controller.voice_made() is not None)
    assert eva.controller.setting(OWNER_ONLY) is True
    assert not eva.controller.voice.sampling
    assert eva.room.recogniser.asked == []  # no words were made out
    page = eva.window.settings_page.hands
    until(lambda: page.teach.text() == "Make again")
    page.ask = lambda _q: True
    page.forget.click()
    assert eva.controller.voice_made() is None
    assert eva.controller.setting(OWNER_ONLY) is False
    assert page.profile_row.detail_label.text() == NO_PROFILE


def test_an_unlike_or_short_sample_is_read_again(
    eva: Talk, dialog: VoiceDialog, until: Until, monkeypatch: pytest.MonkeyPatch
) -> None:
    dialog.agree.setChecked(True)
    dialog.main.click()
    read(dialog, eva, until)
    speaker(eva).voice = STRANGER
    read(dialog, eva, until)
    assert dialog.status.text() == NOT_ALIKE and dialog.sentence.text() == SENTENCES[1]
    monkeypatch.setattr("eva.desktop.ui.voice_desk.seconds", lambda _pcm: 0.5)
    speaker(eva).voice = OWNER
    read(dialog, eva, until)
    assert dialog.status.text() == TOO_SHORT and dialog.sentence.text() == SENTENCES[1]


@pytest.mark.parametrize("how", ["lock", "toggle_pause", "close"])
def test_leaving_early_keeps_nothing(
    eva: Talk, dialog: VoiceDialog, until: Until, how: str
) -> None:
    dialog.agree.setChecked(True)
    dialog.main.click()
    read(dialog, eva, until)
    dialog.main.click()
    until(lambda: eva.controller.voice.listening)
    prints = dialog._prints
    act: Callable[[], object] = dialog.close if how == "close" else getattr(eva.controller, how)
    act()
    until(lambda: not eva.room.microphone.open_now)
    assert not eva.controller.voice.sampling and prints == []
    if how == "lock":
        eva.controller.unlock()
    assert eva.controller.voice_made() is None


def test_reading_hey_eva_aloud_doesnt_wake_it(
    eva: Talk, dialog: VoiceDialog, until: Until, qtbot: QtBot
) -> None:
    ready(eva, until)
    eva.set("hands.wake", True)
    until(lambda: eva.controller.hands.microphone_open)
    from tests.gui.fakes import WAKE_SOUND

    eva.room.microphone.hears(WAKE_SOUND)
    qtbot.wait(100)
    assert not eva.controller.hands.active
