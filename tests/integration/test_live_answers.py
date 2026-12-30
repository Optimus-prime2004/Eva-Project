"""Looking things up online: only when it is switched on, only what was asked, and labelled."""

from __future__ import annotations

import json
import socket
import threading
import time
from datetime import timedelta

import pytest

from eva.core.live import sources
from eva.core.live.asking import Look, asking
from eva.core.live.service import IN_WORKSPACE, OFF, PERSONAL, PRIVATE
from eva.core.live.sources import Live, LiveError, look
from eva.core.people.contacts import Contact
from eva.infra.live import LONGEST, fetcher
from tests.helpers import T0
from tests.integration.test_pc_and_web import World, world  # noqa: F401

CHENNAI = Look("weather", "Chennai")


@pytest.fixture
def online(world: World) -> World:  # noqa: F811
    world.core.settings.set("live.on", True)
    return world


def found(world, text="Chennai: 29°C and clear now."):  # noqa: F811
    return Live(text, "Open-Meteo", "https://open-meteo.com/", world.core.now(), "Weather data")


def test_it_is_off_until_the_owner_says_otherwise(world):  # noqa: F811
    assert world.core.settings.get("live.on") is False
    assert world.core.settings.is_sensitive("live.on", True)
    turn = world.core.submit_text("what's the weather in Chennai?")
    assert (turn.look, turn.reply_text) == (None, OFF)


def test_the_answer_says_where_it_is_from_and_when(online):
    turn = online.core.submit_text("what's the weather in Chennai?")
    assert turn.look == CHENNAI
    told = online.core.looked_up(CHENNAI, found(online))
    assert told.reply_text == "Chennai: 29°C and clear now."
    assert told.label == "Live, 11:30 AM, from Open-Meteo. Weather data."
    assert told.link == "https://open-meteo.com/"


def test_a_kept_answer_is_told_as_one(online):
    online.core.submit_text("weather in Chennai")
    online.core.looked_up(CHENNAI, found(online))
    online.clock.advance(timedelta(minutes=10).total_seconds())
    again = online.core.submit_text("weather in Chennai")
    assert again.look is None
    assert again.label.startswith("Looked up earlier, at 11:30 AM, from Open-Meteo.")
    online.clock.advance(600)
    assert online.core.submit_text("weather in Chennai").look == CHENNAI


@pytest.mark.parametrize("what", ["pause", "lock", "stop", "new_conversation"])
def test_an_answer_nobody_waits_for_is_dropped(online, what):
    online.core.submit_text("weather in Chennai")
    getattr(online.core, what)()
    assert online.core.looked_up(CHENNAI, found(online)) is None


def test_a_later_message_drops_it_too(online):
    online.core.submit_text("weather in Chennai")
    online.core.submit_text("hello")
    assert online.core.looked_up(CHENNAI, found(online)) is None


def test_switched_off_meanwhile_nothing_is_shown(online):
    online.core.submit_text("weather in Chennai")
    online.core.settings.set("live.on", False)
    assert online.core.looked_up(CHENNAI, found(online)).reply_text == OFF


def test_nothing_private_goes_out(online):
    online.core.contacts.save(Contact("Asha Kumar"))
    ask = online.core.submit_text
    for said in (
        "look up asha kumar on wikipedia",
        "look up asha@example.com on wikipedia",
        "look up 98765 43210 on wikipedia",
        "look up password: hunter2hunter2 on wikipedia",
    ):
        turn = ask(said)
        assert (turn.look, turn.reply_text) == (None, PERSONAL), said
    online.core.set_private(True)
    assert ask("weather in Chennai").reply_text == PRIVATE


def test_not_from_a_company_workspace(online):
    online.core.settings.set("screen.on", True)
    assert online.core.attach_screen("some text on the screen") is not None
    assert online.core.submit_text("weather in Chennai").reply_text == IN_WORKSPACE


def test_a_problem_is_told(online):
    online.core.submit_text("weather in Chennai")
    turn = online.core.looked_up(CHENNAI, None, "I couldn't reach that service.")
    assert turn.failed
    assert turn.reply_text == "I couldn't reach that service."


# -- fetching, with a made-up network -------------------------------------------------------------


class Net:
    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def __call__(self, host, target):
        self.asked.append((host, target))
        return self.answers.pop(0)


OK = (200, {"content-type": "application/json; charset=utf-8"}, b"{}")


def test_only_the_named_hosts_are_asked():
    net = Net(OK)
    fetch = fetcher(("api.open-meteo.com",), lambda: False, net)
    assert fetch("https://api.open-meteo.com/v1/forecast?a=1") == b"{}"
    assert net.asked == [("api.open-meteo.com", "/v1/forecast?a=1")]
    for url in (
        "https://example.org/",
        "https://api.open-meteo.com.example.org/",
        "http://127.0.0.1/",
    ):
        with pytest.raises(LiveError):
            fetch(url)
    assert len(net.asked) == 1


def test_a_service_cannot_send_eva_elsewhere():
    away = (302, {"location": "https://example.org/"}, b"")
    with pytest.raises(LiveError, match="somewhere else"):
        fetcher(("api.open-meteo.com",), lambda: False, Net(away, OK))(
            "https://api.open-meteo.com/"
        )
    home = (302, {"location": "https://192.168.0.1/"}, b"")
    with pytest.raises(LiveError):
        fetcher((), lambda: False, Net(home, OK))("https://example.org/")
    around = [(302, {"location": "/again"}, b"")] * 9
    with pytest.raises(LiveError):
        fetcher((), lambda: False, Net(*around))("https://example.org/")


@pytest.mark.parametrize(
    "answer",
    [
        (500, {}, b""),
        (404, {}, b""),
        (429, {}, b""),
        (200, {"content-type": "application/pdf"}, b"%PDF"),
    ],
)
def test_what_is_no_text_is_not_read(answer):
    with pytest.raises(LiveError):
        fetcher((), lambda: False, Net(answer))("https://example.org/")


def test_stop_ends_it_before_anything_is_asked():
    net = Net(OK)
    with pytest.raises(LiveError):
        fetcher((), lambda: True, net)("https://example.org/")
    assert net.asked == []


def test_an_address_at_home_is_refused_after_its_name_was_looked_up(monkeypatch):
    from eva.infra import live

    def named(*_a, **_k):
        return [(2, 1, 6, "", ("192.168.1.20", 443))]

    monkeypatch.setattr(live.socket, "getaddrinfo", named)
    with pytest.raises(LiveError, match="public internet"):
        live.public_address("router.example.org")
    assert LONGEST <= 2_000_000


def test_every_kind_has_a_source_that_says_what_it_is_told():
    assert set(sources.SOURCES) == {"weather", "money", "news", "article", "page"}
    assert all(s.name and s.told for s in sources.SOURCES.values())


# -- found by the second review --------------------------------------------------------------------


local_socket = pytest.mark.allow_hosts(["127.0.0.1"])  # both ends of it are in this test


class Slow:
    """A service that sends one byte now and then, for as long as somebody listens."""

    def __init__(self, monkeypatch, start: bytes) -> None:
        from eva.infra import live

        self.ours, self.theirs = socket.socketpair()
        self.gone = threading.Event()
        monkeypatch.setattr(live, "public_address", lambda _host: "203.0.113.9")
        monkeypatch.setattr(live, "SECONDS", 0.6)
        monkeypatch.setattr(
            live._Pinned, "connect", lambda connection: setattr(connection, "sock", self.ours)
        )
        threading.Thread(target=self._send, args=(start,), daemon=True).start()

    def _send(self, start: bytes) -> None:
        try:
            self.theirs.sendall(start)
            for _ in range(100):
                time.sleep(0.05)
                self.theirs.sendall(b"x")
        except OSError:
            self.gone.set()
        finally:
            self.theirs.close()


HEAD = b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 60000\r\n"


@local_socket
@pytest.mark.parametrize("start", [HEAD + b"\r\n", HEAD + b"X-A: "], ids=["body", "headers"])
def test_a_service_that_dawdles_is_left_in_time(monkeypatch, start):
    slow, began = Slow(monkeypatch, start), time.monotonic()
    with pytest.raises(LiveError, match="too long"):
        fetcher((), lambda: False)("https://example.org/")
    assert time.monotonic() - began < 2
    assert slow.gone.wait(2)  # and the connection is closed, not only forgotten


@local_socket
def test_stop_closes_a_connection_at_once(monkeypatch):
    slow, began = Slow(monkeypatch, HEAD + b"\r\n"), time.monotonic()
    monkeypatch.setattr("eva.infra.live.SECONDS", 30.0)
    with pytest.raises(LiveError, match="Stopped"):
        fetcher((), lambda: time.monotonic() - began > 0.3)("https://example.org/")
    assert time.monotonic() - began < 1.5
    assert slow.gone.wait(2)


@local_socket
def test_an_answer_that_comes_in_pieces_is_read_whole(monkeypatch):
    whole = b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 12\r\n\r\nab"
    slow = Slow(monkeypatch, whole)
    monkeypatch.setattr("eva.infra.live.SECONDS", 5.0)
    assert fetcher((), lambda: False)("https://example.org/") == b"ab" + b"x" * 10
    assert slow.gone.wait(2)


@pytest.mark.parametrize("inside", ["64:ff9b::a00:1", "64:ff9b:1::a00:1", "::ffff:10.0.0.1"])
def test_an_address_that_leads_home_in_another_form_is_refused(monkeypatch, inside):
    from eva.infra import live

    monkeypatch.setattr(
        live.socket, "getaddrinfo", lambda *_a, **_k: [(23, 1, 6, "", (inside, 443))]
    )
    with pytest.raises(LiveError, match="public internet"):
        live.public_address("example.org")


def test_a_temporary_conversation_asks_nobody(online):
    online.core.new_conversation(temporary=True)
    turn = online.core.submit_text("weather in Chennai")
    assert turn.look is None and "temporary conversation" in turn.reply_text
    online.core.new_conversation()
    assert online.core.submit_text("weather in Chennai").look is not None


@pytest.mark.parametrize(
    "words", ["https://example.org/?q=ravi%20kumar", "https://example.org/?q=ravi+kumar",
              "https://example.org/?to=me%40example.com"],
)  # fmt: skip
def test_a_name_hidden_in_an_address_is_noticed(online, words):
    online.core.contacts.save(Contact("Ravi Kumar"))
    turn = online.core.submit_text(f"summarise {words}")
    assert turn.look is None and "private" in turn.reply_text
    assert online.core.submit_text("look up Kumar, Ravi on wikipedia").look is None


@pytest.mark.parametrize("rate", ["NaN", "Infinity", "-3", "0"])
def test_a_rate_that_is_none_is_not_shown(rate):
    data = json.dumps({"date": "2026-12-29", "rates": {"INR": rate}}).encode()
    with pytest.raises(LiveError):
        look(Look("money", "USD INR", "100"), T0, lambda _url: data)


def test_an_amount_nobody_has_is_no_crash():
    data = json.dumps({"date": "2026-12-29", "rates": {"INR": 90.1}}).encode()
    with pytest.raises(LiveError):
        look(Look("money", "USD INR", "9" * 40), T0, lambda _url: data)


@pytest.mark.parametrize("said", ["explain socket.io", "explain next.config"])
def test_a_library_is_no_page(said):
    assert asking(said) is None
    assert asking("explain example.org/story") == Look("page", "example.org/story")
    assert asking("explain the page example.org") == Look("page", "example.org")


# -- found by the third review ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("translated", "good"),
    [("64:ff9b::808:808", True), ("64:ff9b::c0a8:114", False), ("64:ff9b:1::808:808", False)],
)
def test_a_translated_address_counts_as_what_it_stands_for(monkeypatch, translated, good):
    from eva.infra import live

    monkeypatch.setattr(live.socket, "getaddrinfo", lambda *_a, **_k: [
        (2, 1, 6, "", ("8.8.8.8", 443)), (23, 1, 6, "", (translated, 443)),
    ])  # fmt: skip
    if good:
        assert live.public_address("example.org") == "8.8.8.8"
    else:
        with pytest.raises(LiveError, match="public internet"):
            live.public_address("example.org")


@local_socket
def test_stop_also_closes_a_connection_the_library_has_let_go_of(monkeypatch):
    head = b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n"
    slow = Slow(monkeypatch, head + b"Transfer-Encoding: chunked\r\n\r\n")
    began = time.monotonic()
    with pytest.raises(LiveError, match="Stopped"):
        fetcher((), lambda: time.monotonic() - began > 0.3)("https://example.org/")
    assert slow.gone.wait(1)
