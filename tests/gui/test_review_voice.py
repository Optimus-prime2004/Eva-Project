"""Findings of the independent review of E1b and E2: the microphone, answers and folders, through
the windows, on stand-ins."""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot

from eva.core.voice import Heard, VoiceError
from eva.infra.audio import winmm
from eva.infra.workspace import LocalFolders
from tests.gui.test_talking import QUESTION, Talk, _hold, _let_go, talk

__all__ = ["talk"]


def test_each_hold_of_talk_is_its_own(talk: Talk, qtbot: QtBot) -> None:
    """Held again while the first words are still being understood: the microphone opens at once,
    and what is shown is what the microphone does."""
    talk.set("voice.microphone", True)
    go, order = threading.Event(), iter(["first words", "second words"])

    def slowly(_pcm: bytes, _canceled: Callable[[], bool], _language: str) -> Heard:
        go.wait(5)
        return Heard(next(order), 0.9)

    talk.room.recogniser.hear = slowly  # type: ignore[method-assign]
    _hold(talk, qtbot)
    _let_go(talk)
    qtbot.waitUntil(lambda: not talk.controller.voice.listening, timeout=3000)
    _hold(talk, qtbot)
    qtbot.waitUntil(lambda: talk.controller.voice.listening, timeout=3000)
    go.set()
    qtbot.waitUntil(lambda: "first words" in talk.texts(), timeout=3000)
    assert talk.room.microphone.open_now and talk.controller.voice.listening
    assert talk.window.topbar.microphone_chip.text_label.text() == "Listening"
    _let_go(talk)
    qtbot.waitUntil(lambda: "second words" in talk.texts(), timeout=3000)
    assert not talk.room.microphone.open_now and not talk.controller.voice.listening


def test_listening_is_shown_only_once_the_microphone_is_open(talk: Talk, qtbot: QtBot) -> None:
    talk.set("voice.microphone", True)
    seen: list[bool] = []
    talk.controller.voice.listening_changed.connect(
        lambda on: seen.append(talk.room.microphone.open_now) if on else None
    )
    talk.window.home.talk_button.pressed.emit()
    assert not talk.controller.voice.listening
    qtbot.waitUntil(lambda: talk.controller.voice.listening, timeout=3000)
    assert seen == [True]
    _let_go(talk)


def test_a_microphone_never_opens_after_talk_was_let_go() -> None:
    calls: list[str] = []

    class Api:
        def __getattr__(self, name: str) -> Callable[..., int]:
            def call(*_args: object) -> int:
                calls.append(name)
                return 1 if name == "waveInGetNumDevs" else 0

            return call

    with pytest.raises(VoiceError):
        winmm.Microphone(Api()).record(lambda: True, lambda: False)
    assert "waveInOpen" not in calls


def test_eva_says_nothing_while_the_microphone_is_open(talk: Talk, qtbot: QtBot) -> None:
    talk.set("voice.microphone", True)
    talk.set("voice.speak", True)
    talk.model.waits = True
    talk.controller.send(QUESTION)
    qtbot.waitUntil(lambda: talk.controller.answer != "", timeout=5000)
    _hold(talk, qtbot)
    talk.model.go.set()
    qtbot.waitUntil(lambda: talk.model.says in talk.texts(), timeout=5000)
    qtbot.wait(60)
    assert talk.room.speakers.played == [] and not talk.controller.voice.speaking
    talk.controller.voice.silence()


def test_locking_during_the_first_answer_gives_the_memory_back(talk: Talk, qtbot: QtBot) -> None:
    talk.model.waits = True
    talk.controller.send(QUESTION)
    qtbot.waitUntil(lambda: talk.controller.answer != "", timeout=5000)
    talk.controller.lock()
    qtbot.waitUntil(lambda: talk.model.released == ["fake:1b"], timeout=5000)


def test_unsure_words_are_offered_beside_a_draft(talk: Talk) -> None:
    home, overlay = talk.window.home, talk.window.overlay
    for box in (home, overlay):
        box.input.setText("a long message")
        box.check_words("tall mum")
        assert box.input.text() == "a long message"
        assert "tall mum" in box.saved_bar.text_label.toolTip() + box.saved_bar.text_label.text()
        box.saved_bar.use_button.click()
        assert box.input.text() == "tall mum"
        box.draft.drop()


def test_with_the_ai_off_eva_does_not_contact_it(talk: Talk, qtbot: QtBot) -> None:
    page = talk.window.settings_page.assistant
    page.look()
    qtbot.waitUntil(lambda: talk.controller.ai.checked, timeout=3000)
    talk.set("ai.provider", "off")
    seen: list[int] = []

    def running() -> bool:
        seen.append(1)
        return True

    talk.model.running = running  # type: ignore[method-assign]
    page.look()
    qtbot.wait(100)
    assert seen == []


def _workspace(talk: Talk, folder: Path) -> str:
    talk.core.workspaces._reader = LocalFolders()
    workspace = talk.core.workspaces.add(talk.core.workspaces.check(str(folder)))
    talk.controller.workspace_changed.emit()
    return workspace.id


def test_opening_a_file_says_that_it_ends_an_answer(
    talk: Talk, qtbot: QtBot, tmp_path: Path
) -> None:
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / "x.txt").write_text("hello")
    workspace = _workspace(talk, folder)
    talk.model.waits = True
    talk.controller.send(QUESTION)
    qtbot.waitUntil(lambda: talk.controller.answer != "", timeout=5000)
    talk.controller.attach(workspace, "x.txt")
    qtbot.waitUntil(lambda: talk.controller.attached is not None, timeout=4000)
    assert not talk.controller.ai.busy
    assert "stopped" in talk.texts()[-1]


def test_stop_never_waits_for_a_folder(
    talk: Talk, qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / "x.txt").write_text("hello")
    threads: list[str] = []
    real = LocalFolders.files

    def walked(self: LocalFolders, root: str) -> object:
        threads.append(threading.current_thread().name)
        return real(self, root)

    monkeypatch.setattr(LocalFolders, "files", walked)
    _workspace(talk, folder)
    talk.window.show_page(talk.window.workspaces_page)
    view = talk.window.workspaces_page.view
    qtbot.waitUntil(lambda: view.files is not None and view.files.count() == 1, timeout=3000)
    walks = len(threads)
    talk.controller.stop()
    qtbot.wait(60)
    assert len(threads) == walks
    assert "MainThread" not in threads
    assert view.files is not None and view.files.item(0).text() == "x.txt"
