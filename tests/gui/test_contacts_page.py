# ruff: noqa: F811 - the fixture is used by its name
"""The Contacts page and the window a message is written in, with made-up people."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget
from pytestqt.qtbot import QtBot

from eva.core.application import Compose, Contact
from eva.desktop.ui.pages.contacts import ContactsPage, _Form
from tests.gui.test_tools import Tools, tools  # noqa: F401

PRIYA = Contact("Priya Raman", (("mobile", "98765 43210"),), ("priya@example.com",))


@pytest.fixture
def page(tools: Tools) -> ContactsPage:
    tools.window.show_page(tools.window.contacts_page)
    return tools.window.contacts_page


def press(where: QWidget, name: str) -> None:
    found = [b for b in where.findChildren(QPushButton) if name in (b.text(), b.accessibleName())]
    assert found, name
    found[-1].click()


def shown(page: QWidget) -> str:
    QApplication.processEvents()
    return "\n".join(w.text() for w in page.findChildren(QLabel) if w.isVisibleTo(page))


def test_a_contact_is_added_changed_and_deleted(tools: Tools, page: ContactsPage) -> None:
    press(page, "Add a contact")
    form = page.findChildren(_Form)[-1]
    form.name.setText("Priya Raman")
    form.phones[0][1].setText("98765 43210")
    form.aliases.setText("Pri, பிரியா")
    press(page, "Save this contact")
    (saved,) = tools.core.contacts.all()
    assert saved.phones == (("mobile", "+919876543210"),) and saved.aliases == ("Pri", "பிரியா")
    assert "Priya Raman" in shown(page) and "Saved." in shown(page)

    press(page, "Change Priya Raman")
    page.findChildren(_Form)[-1].relation.setText("sister")
    press(page, "Save this contact")
    assert tools.core.contacts.all()[0].relation == "sister"

    asked = []
    page.ask = lambda c: bool(asked.append(c.title))
    press(page, "Delete Priya Raman")
    assert asked == ["Delete Priya Raman?"] and tools.core.contacts.all()
    page.ask = lambda _c: True
    press(page, "Delete Priya Raman")
    assert tools.core.contacts.all() == []


def test_a_wrong_number_is_explained_and_nothing_typed_is_lost(
    tools: Tools, page: ContactsPage
) -> None:
    press(page, "Add a contact")
    form = page.findChildren(_Form)[-1]
    form.name.setText("Arun")
    form.phones[0][1].setText("12")
    press(page, "Save this contact")
    assert form.problem.text() == "That isn't a phone number I can use."
    assert form.name.text() == "Arun" and tools.core.contacts.all() == []


def test_the_same_person_twice_is_asked_about(tools: Tools, page: ContactsPage) -> None:
    tools.core.contacts.save(PRIYA)
    questions = []
    page.ask = lambda c: bool(questions.append(c.text))
    press(page, "Add a contact")
    form = page.findChildren(_Form)[-1]
    form.name.setText("P. Raman")
    form.phones[0][1].setText("+919876543210")
    press(page, "Save this contact")
    assert "Priya Raman" in questions[0] and len(tools.core.contacts.all()) == 1


def test_an_import_shows_who_comes_before_it_adds_anyone(
    tools: Tools, page: ContactsPage, tmp_path: Path, qtbot: QtBot
) -> None:
    file = tmp_path / "people.vcf"
    file.write_text(
        "BEGIN:VCARD\nFN:Arun Kumar\nTEL;CELL:9876500000\nEND:VCARD\n"
        "BEGIN:VCARD\nFN:மீனா\nTEL;HOME:9876511111\nEND:VCARD\nBEGIN:VCARD\nTEL:1\nEND:VCARD\n",
        encoding="utf-8",
    )
    page.pick = lambda: str(file)
    questions = []
    page.ask = lambda c: bool(questions.append(c)) or True
    press(page, "Import contacts from a file")
    qtbot.waitUntil(lambda: len(tools.core.contacts.all()) == 2)
    assert questions[0].title == "Import 2 contacts?"
    assert "மீனா" in questions[0].text and "1 entries can't be used" in questions[0].text


@pytest.mark.parametrize("closed", ["lock", "pause", "private"])
def test_contacts_and_a_message_being_written_are_hidden(
    tools: Tools, page: ContactsPage, closed: str
) -> None:
    tools.core.contacts.save(PRIYA)
    page.refresh()
    press(page, "Write a WhatsApp message to Priya Raman")
    dialog = tools.window.compose
    dialog.text.setPlainText("See you at six")
    if closed == "private":
        tools.controller.set_private(True)
    else:
        getattr(tools.controller, "lock" if closed == "lock" else "toggle_pause")()
    assert tools.window.compose is None
    assert dialog.text.toPlainText() == "" and not dialog.isVisible()
    assert "Priya" not in shown(page)


def test_a_message_is_approved_before_a_chat_opens(tools: Tools, page: ContactsPage) -> None:
    tools.core.contacts.save(PRIYA)
    tools.launcher.found = []
    page.refresh()
    press(page, "Write a WhatsApp message to Priya Raman")
    dialog = tools.window.compose
    assert dialog.to.text() == "+919876543210" and dialog.who.text() == "To Priya Raman"
    dialog.go_button.click()
    assert dialog.isVisible() and dialog.status.text()  # nothing to send, or no browser here
    assert tools.core.pending() == []


def test_a_mail_lists_the_files_to_attach(tools: Tools, tmp_path: Path) -> None:
    file = tmp_path / "plan.txt"
    file.write_text("First line\nSecond line", encoding="utf-8")
    tools.window.write_message(Compose("email", "Priya Raman", "priya@example.com"))
    dialog = tools.window.compose
    dialog.subject.setText("The plan")
    dialog.text.setPlainText("Please read it.")
    dialog.pick = lambda: [str(file)]
    press(dialog, "Add a file to remember")
    assert "First line" in shown(dialog) and "can't add files" in shown(dialog)
    dialog.go_button.click()
    (request,) = tools.core.pending()
    rows = dict(request.rows)
    assert rows["To"] == "priya@example.com" and rows["Attach yourself"] == "plan.txt"
    assert tools.window.compose is None and getattr(tools.launcher, "mails", []) == []


def test_the_name_goes_when_the_number_is_changed(tools: Tools, qtbot: QtBot) -> None:
    tools.window.write_message(Compose("whatsapp", "Priya Raman", "+919876543210"))
    dialog = tools.window.compose
    dialog.to.setFocus()
    qtbot.keyClicks(dialog.to, "1")
    assert dialog.who.text() == "To"


def test_the_model_suggests_and_the_owner_can_put_it_back(tools: Tools, qtbot: QtBot) -> None:
    tools.model.says = '"Could you please send me the file?"'
    tools.window.write_message(Compose("email", "", "a@example.com", "", "send me the file"))
    dialog = tools.window.compose
    said = len(tools.controller.messages)
    dialog.professional_button.click()
    qtbot.waitUntil(dialog.go_button.isEnabled)
    assert dialog.text.toPlainText() == "Could you please send me the file?"
    assert len(tools.controller.messages) == said and tools.controller.answer == ""
    dialog.back_button.click()
    assert dialog.text.toPlainText() == "send me the file"

    tools.model.says = "Subject: Request for the file\nMore"
    dialog.subject_button.click()
    qtbot.waitUntil(dialog.go_button.isEnabled)
    assert dialog.subject.text() == "Request for the file"
    assert dialog.text.toPlainText() == "send me the file"


def test_stop_ends_the_help_and_leaves_the_text(tools: Tools, qtbot: QtBot) -> None:
    tools.model.waits = True
    tools.window.write_message(Compose("email", "", "a@example.com", "", "send me the file"))
    dialog = tools.window.compose
    dialog.professional_button.click()
    qtbot.waitUntil(lambda: bool(tools.model.asked))
    assert not dialog.go_button.isEnabled()
    tools.controller.ai.cancel()
    assert dialog.go_button.isEnabled() and dialog.text.toPlainText() == "send me the file"
    dialog.professional_button.click()
    dialog.reject()  # closing while it is still writing is safe too
    assert tools.window.compose is None and not tools.controller.ai.busy


def test_a_message_from_the_conversation_can_be_changed_in_the_window(tools: Tools) -> None:
    tools.core.contacts.save(PRIYA)
    tools.controller.send("email Priya Raman about the trip")
    assert "What should the mail" in tools.last()
    press(tools.window.home, "Change it in a window")
    dialog = tools.window.compose
    assert dialog.to.text() == "priya@example.com" and dialog.subject.text() == "The trip"
    tools.controller.send("what time is it")  # and no longer the text of the mail
    assert "It's" in tools.last()


def test_the_briefing_tells_only_what_is_switched_on(tools: Tools) -> None:
    page = tools.window.settings_page
    page.briefing.toggles["battery"].setChecked(False)
    assert "battery" not in tools.core.settings.get("brief.parts")
    assert page.briefing.toggles["tasks"].isChecked()
    assert not page.briefing.toggles["weather"].isChecked()
