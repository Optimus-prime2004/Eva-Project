"""Unsent text: kept apart when Eva is paused or locked, never cut, never sent by itself."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from pytestqt.qtbot import QtBot

from eva.core.application import MAX_INPUT
from eva.desktop.ui.drafts import HeldDraft
from tests.gui.conftest import Ui

BEFORE = "remind me to call the bank at 5 pm"
DURING = "remind me to pay the rent tomorrow"


class Field:
    def __init__(self) -> None:
        self.value = ""

    def text(self) -> str:
        return self.value

    def setText(self, text: str) -> None:
        self.value = text


# -- the holder ------------------------------------


def test_text_typed_while_held_stays_and_the_earlier_text_is_offered() -> None:
    field = Field()
    draft = HeldDraft(field)
    field.value = BEFORE
    draft.hold()
    field.value = DURING
    draft.release()
    assert field.value == DURING and draft.offered == (BEFORE,)
    draft.use()  # swaps: neither text is lost
    assert field.value == BEFORE and draft.offered == (DURING,)
    draft.discard()
    assert field.value == BEFORE and draft.offered == ()


def test_paused_then_locked_keeps_both_texts_apart() -> None:
    field = Field()
    draft = HeldDraft(field)
    field.value = BEFORE
    draft.hold()
    field.value = DURING
    draft.hold()  # locked while paused
    assert field.value == "" and draft.held
    draft.release()
    assert field.value == DURING and draft.offered == (BEFORE,)


def test_a_release_without_a_hold_leaves_the_field_alone() -> None:
    # Stop also reports a change of controls; an offered text must not jump into the field.
    field = Field()
    draft = HeldDraft(field)
    field.value = BEFORE
    draft.hold()
    field.value = DURING
    draft.release()
    field.value = ""  # sent
    draft.release()
    assert field.value == "" and draft.offered == (BEFORE,)


def test_pausing_again_and_again_does_not_multiply_the_texts() -> None:
    field = Field()
    draft = HeldDraft(field)
    field.value = BEFORE
    draft.hold()
    field.value = DURING
    draft.release()
    for _ in range(5):
        draft.hold()
        assert draft.offered == ()  # nothing on show while held
        draft.release()
        assert field.value == DURING and draft.offered == (BEFORE,)


# -- in the windows ------------------------------------


@pytest.mark.parametrize("where", ["home", "overlay"])
def test_the_owner_chooses_which_text_to_go_on_with(ui: Ui, qtbot: QtBot, where: str) -> None:
    ui.window.overlay.toggle()
    view = getattr(ui.window, where)
    top = view.window()
    view.input.setText(BEFORE)
    ui.controller.toggle_pause()
    assert not view.saved_bar.isVisibleTo(top)
    view.input.setText(DURING)
    ui.controller.toggle_pause()
    assert view.input.text() == DURING
    assert view.saved_bar.isVisibleTo(top) and BEFORE in view.saved_bar.text_label.text()
    said = [m.text for m in ui.controller.messages]
    qtbot.mouseClick(view.saved_bar.use_button, Qt.MouseButton.LeftButton)
    assert view.input.text() == BEFORE and DURING in view.saved_bar.text_label.text()
    assert [m.text for m in ui.controller.messages] == said and ui.core.pending() == []  # not sent
    qtbot.mouseClick(view.saved_bar.discard_button, Qt.MouseButton.LeftButton)
    assert not view.saved_bar.isVisibleTo(top) and view.input.text() == BEFORE


@pytest.mark.parametrize("event", ["pause", "lock"])
def test_a_saved_text_on_offer_is_hidden_again(ui: Ui, qtbot: QtBot, event: str) -> None:
    home = ui.window.home
    home.input.setText(BEFORE)
    ui.controller.toggle_pause()
    home.input.setText(DURING)
    ui.controller.toggle_pause()
    if event == "pause":
        ui.controller.toggle_pause()
    else:
        ui.controller.lock()
    assert not home.saved_bar.isVisibleTo(ui.window)
    assert "bank" not in home.saved_bar.text_label.text()
    assert "bank" not in home.saved_bar.text_label.toolTip()


@pytest.mark.parametrize("event", ["new conversation", "clear"])
def test_saved_text_goes_with_a_new_conversation_or_a_clear(ui: Ui, event: str) -> None:
    home = ui.window.home
    home.input.setText(BEFORE)
    ui.controller.toggle_pause()
    home.input.setText(DURING)
    ui.controller.toggle_pause()
    if event == "clear":
        ui.controller.clear_personal_data()
    else:
        ui.controller.new_conversation()
    assert not home.saved_bar.isVisibleTo(ui.window) and home.input.text() == ""
    assert home.draft.offered == () and "bank" not in home.saved_bar.text_label.text()


# -- text that is too long ------------------------------------


@pytest.mark.parametrize("where", ["home", "overlay"])
def test_a_long_paste_is_kept_whole_and_not_sent(ui: Ui, qtbot: QtBot, where: str) -> None:
    ui.window.overlay.toggle()
    view = getattr(ui.window, where)
    notice = view.hint if where == "home" else view.limit_label
    long = "word " * 299 + "THE END"  # 1,502 characters
    view.input.setText("")
    view.input.insertPlainText(long) if where == "home" else view.input.insert(long)
    assert view.input.text() == long
    assert "1,502 of 1,000" in notice.text() and notice.isVisibleTo(view.window())
    assert not view.send_button.isEnabled()
    qtbot.keyClick(view.input, "\r")
    assert view.input.text() == long and ui.controller.messages == []
    view.input.setText("a" * MAX_INPUT)
    assert "of 1,000" not in notice.text() and view.send_button.isEnabled()


def test_the_limit_counts_what_the_core_counts(ui: Ui, qtbot: QtBot) -> None:
    # Runs of spaces and line breaks count once, so a message the window lets through is never
    # refused, and one that would be accepted is never blocked.
    spaced = "a  \n " * 400  # 2,000 typed characters, 799 as Eva reads them
    ui.window.home.input.setText(spaced)
    assert ui.window.home.send_button.isEnabled()
    ui.say(qtbot, spaced)
    assert "too long" not in ui.controller.messages[-1].text


# -- the waiting hint ------------------------------------


@pytest.mark.parametrize("event", ["lock", "pause", "stop"])
def test_the_waiting_hint_goes_when_the_question_is_dropped(
    ui: Ui, qtbot: QtBot, event: str
) -> None:
    ui.say(qtbot, "remind me to call the bank at 5")
    assert "waiting" in ui.window.home.hint.text()
    if event == "lock":
        ui.controller.lock()
        ui.controller.unlock()
    elif event == "pause":
        ui.controller.toggle_pause()
        ui.controller.toggle_pause()
    else:
        ui.controller.stop()
    assert not ui.core.awaiting_answer
    assert ui.window.home.hint.text() == ""


@pytest.mark.parametrize("where", ["home", "quick ask"])
def test_stop_while_paused_leaves_the_text_being_typed(ui: Ui, where: str) -> None:
    view = ui.window.home if where == "home" else ui.window.overlay
    view.input.setText(BEFORE)
    ui.controller.toggle_pause()
    view.input.setText("half typed")
    ui.controller.stop()
    assert view.input.text() == "half typed"
    ui.controller.lock()  # but a lock still hides it
    assert view.input.text() == ""


def test_quick_ask_keeps_a_very_long_paste_whole(ui: Ui) -> None:
    text = "a" * 40_000  # a line edit stops at 32,767 by default
    ui.window.overlay.input.setText(text)
    assert ui.window.overlay.input.text() == text
