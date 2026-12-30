# ruff: noqa: F811 - the fixture is used by its name
"""Looking things up online, through the real window and with a made-up service."""

from __future__ import annotations

from threading import Event

import pytest
from PySide6.QtWidgets import QLabel, QPushButton

from eva.core.application import App, Contact, Live, LiveError
from tests.gui.test_tools import Tools, tools  # noqa: F401


class Service:
    def __init__(self) -> None:
        self.asked, self.go, self.problem = [], Event(), None
        self.go.set()

    def __call__(self, wanted, now, canceled):
        self.asked.append(wanted)
        self.go.wait(5)
        if self.problem:
            raise self.problem
        if canceled():
            raise LiveError("Stopped.")
        return Live("Chennai: 29°C.", "Open-Meteo", "https://open-meteo.com/", now, "Credit")


@pytest.fixture
def service(tools: Tools) -> Service:
    made = Service()
    tools.controller.tools._online = made
    return made


def last(tools: Tools):
    return tools.controller.messages[-1]


def test_nothing_is_asked_while_it_is_off(tools: Tools, service: Service) -> None:
    tools.controller.send("weather in Chennai")
    assert service.asked == []
    assert "is off" in last(tools).text


def test_an_answer_shows_its_source_and_opens_it_only_after_approval(
    tools: Tools,
    service: Service,
    qtbot,
) -> None:
    tools.core.settings.set("live.on", True)
    tools.controller.send("weather in Chennai")
    qtbot.waitUntil(lambda: last(tools).author == "eva")
    assert last(tools).text == "Chennai: 29°C."
    assert last(tools).label.startswith("Live, ")
    assert not tools.controller.tools.busy
    source = next(
        b for b in tools.window.home.findChildren(QPushButton) if b.text() == "Open the source"
    )
    tools.launcher.found = []
    source.click()
    assert getattr(tools.launcher, "pages", []) == []  # it waits for approval, or has no browser


def test_stop_drops_what_is_still_being_asked(
    tools: Tools,
    service: Service,
    qtbot,
) -> None:
    tools.core.settings.set("live.on", True)
    service.go.clear()
    tools.controller.send("weather in Chennai")
    qtbot.waitUntil(lambda: bool(service.asked))
    assert tools.controller.tools.busy
    tools.controller.stop_all()
    assert not tools.controller.tools.busy
    service.go.set()
    qtbot.wait(100)
    assert last(tools).text == "Stopped."


def test_a_problem_is_shown_and_never_an_invented_answer(
    tools: Tools,
    service: Service,
    qtbot,
) -> None:
    tools.core.settings.set("live.on", True)
    service.problem = LiveError("I couldn't reach that service.")
    tools.controller.send("weather in Chennai")
    qtbot.waitUntil(lambda: last(tools).author == "eva")
    assert last(tools).text == "I couldn't reach that service."


def test_the_usual_place_is_kept_and_used(tools: Tools, service: Service, qtbot) -> None:
    tools.core.settings.set("live.on", True)
    tools.controller.send("what's the weather?")
    assert last(tools).text.startswith("Which place?")
    online = tools.window.settings_page.online
    online.place.setText("Madurai")
    online._save_place()
    tools.controller.send("what's the weather?")
    qtbot.waitUntil(lambda: bool(service.asked))
    assert service.asked[0].words == "Madurai"
    tools.controller.lock()
    assert online.place.text() == ""


def test_switching_it_on_needs_the_owner(tools: Tools) -> None:
    toggle = tools.window.settings_page.online.toggle
    assert not toggle.isChecked()
    assert tools.core.settings.is_sensitive("live.on", True)


def test_the_window_never_claims_no_internet_while_it_is_allowed(tools: Tools) -> None:
    chip = tools.window.topbar.network_chip
    assert chip.text_label.text() == "No internet"
    tools.controller.set_setting("live.on", True)
    assert chip.text_label.text() == "Online by request"
    assert "one public service" in chip.toolTip()
    words = " ".join(
        label.text() for label in tools.window.privacy_page.findChildren(QLabel)
    ).casefold()
    assert "never connects" not in words and "look things up online" in words
    tools.controller.set_setting("live.on", False)
    assert chip.text_label.text() == "No internet"


def test_what_is_approved_stands_first(tools: Tools) -> None:
    tools.launcher.found = [App("chrome", "Google Chrome", r"C:\made-up\chrome.exe", ("chrome",))]
    tools.core.apps.look()
    tools.core.contacts.save(Contact("Asha", (("mobile", "98765 00001"),), ("a@example.com",)))
    for text, first in (
        ("send a WhatsApp message to Asha saying hello", ["To", "Number", "Message"]),
        ("search google for kolam", ["Website", "Search for", "Address"]),
    ):
        tools.controller.send(text)
        window = tools.window.approval_windows()[-1]
        assert window.primary_names() == first
        window.deny_button.click()
    turn = tools.core.request_mail(["a@example.com"], "The trip", "Hello", ())
    tools.controller.take(turn)
    window = tools.window.approval_windows()[-1]
    assert window.primary_names() == ["To", "Subject", "Text"]
    window.deny_button.click()
