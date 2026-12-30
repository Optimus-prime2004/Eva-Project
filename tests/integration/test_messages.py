"""Messages and mails: prepared exactly, opened after approval, and never sent by Eva."""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

import pytest

from eva.core.application import EvaCore, Origin
from eva.core.clock import ManualClock
from eva.core.domain.models import ActionProposal
from eva.core.people.contacts import Contact
from eva.core.policy.message import (
    MAX_MAIL_ADDRESS,
    chat_address,
    is_chat_address,
    mail_address,
)
from tests.helpers import T0, ZONE, make_env
from tests.integration.test_pc_and_web import CHROME, World, world  # noqa: F401

RAVI, ASHA = "+919876500001", "+919876500002"


@pytest.fixture
def people(world: World) -> World:  # noqa: F811
    save = world.core.contacts.save
    save(Contact("Ravi Shankar", phones=(("mobile", RAVI),), aliases=("ரவி",)))
    save(Contact("Asha Kumar", phones=(("mobile", ASHA), ("work", "+914412345678")),
                 emails=("asha@example.com",), relation="sister"))  # fmt: skip
    return world


def rows(turn):
    assert turn.request is not None, turn.reply_text
    return dict(turn.request.preview.rows)


def test_a_message_shows_who_and_every_word_and_opens_only_after_approval(people):
    turn = people.core.submit_text(
        "send a WhatsApp message to Asha Kumar saying I'll be 10 min late & hungry"
    )
    shown = rows(turn)
    assert shown["To"] == "Asha Kumar"
    assert shown["Number"] == "+91 98765 00002"
    assert shown["Message"] == "I'll be 10 min late & hungry"
    assert "press Send yourself" in shown["Not done"]
    assert "I'll be 10 min late & hungry" in turn.reply_text
    assert not hasattr(people.launcher, "pages")
    assert people.approve(turn) == "completed"
    [(browser, url)] = people.launcher.pages
    assert browser == CHROME
    parts = urlsplit(url)
    assert (parts.scheme, parts.netloc, parts.path) == ("https", "wa.me", "/919876500002")
    assert parse_qs(parts.query) == {"text": ["I'll be 10 min late & hungry"]}


@pytest.mark.parametrize(
    ("said", "who", "words"),
    [
        ("message my sister that lunch is ready", "Asha Kumar", "Lunch is ready"),
        ("ரவிக்கு நான் வர லேட் ஆகும்னு வாட்ஸ்அப் பண்ணு", "Ravi Shankar", "நான் வர லேட் ஆகும்"),
    ],
)
def test_other_ways_to_say_it(people, said, who, words):
    shown = rows(people.core.submit_text(said))
    assert (shown["To"], shown["Message"]) == (who, words)


def test_what_is_missing_is_asked_and_never_made_up(people):
    asked = people.core.submit_text("Ravi Shankar ku whatsapp pannu")
    assert asked.request is None
    assert asked.reply_text == "What should the message to Ravi Shankar say?"
    assert asked.compose is not None and asked.compose.to == RAVI
    assert (
        rows(people.core.submit_text("remind me to buy milk"))["Message"] == "Remind me to buy milk"
    )


@pytest.mark.parametrize("no", ["cancel", "no", "vendam", "வேண்டாம்"])
def test_a_no_ends_it(people, no):
    people.core.submit_text("whatsapp Ravi Shankar")
    people.core.submit_text("send Ravi Shankar a whatsapp message")
    assert people.core.submit_text(no).request is None
    assert not people.core.awaiting_answer


@pytest.mark.parametrize("word", ["stop", "pause", "lock"])
def test_stop_is_never_the_text_of_a_message(people, word):
    people.core.submit_text("send Ravi Shankar a whatsapp message")
    turn = people.core.submit_text(word)
    assert turn.control is not None
    assert turn.request is None


def test_an_old_question_takes_no_answer(people):
    people.core.submit_text("send Ravi Shankar a whatsapp message")
    people.clock.advance(360)
    turn = people.core.submit_text("see you there")
    assert turn.request is None


def test_two_people_with_one_name_are_asked_about(people):
    people.core.contacts.save(Contact("Ravi Varma", phones=(("mobile", "+919876500003"),)))
    asked = people.core.submit_text("message Ravi that dinner is ready")
    assert asked.request is None
    assert asked.reply_text == "Which one do you mean: Ravi Shankar or Ravi Varma?"
    assert rows(people.core.submit_text("Varma"))["Number"] == "+91 98765 00003"
    people.core.submit_text("message Ravi that dinner is ready")
    assert people.core.submit_text("somebody else").request is None


def test_a_name_that_is_only_close_is_asked_about(people):
    asked = people.core.submit_text("message Asa Kumar that dinner is ready")
    assert asked.request is None
    assert asked.reply_text == "Did you mean Asha Kumar? Say yes or no."
    assert rows(people.core.submit_text("yes"))["To"] == "Asha Kumar"
    assert people.core.submit_text("message Zubin that hello").request is None


def test_a_mail_is_prepared_with_nothing_hidden_in_it(people):
    asked = people.core.submit_text("email Asha Kumar about the invoice")
    assert asked.reply_text == "What should the mail to Asha Kumar about the invoice say?"
    turn = people.core.submit_text("Please send it by Friday?&bcc=evil@example.com")
    shown = rows(turn)
    assert shown["To"] == "asha@example.com"
    assert shown["Subject"] == "The invoice"
    assert people.approve(turn) == "completed"
    [url] = people.launcher.mails
    assert set(parse_qs(urlsplit(url).query)) == {"subject", "body"}
    assert parse_qs(urlsplit(url).query)["body"] == [
        "Please send it by Friday?&bcc=evil@example.com"
    ]


def test_attachments_are_named_for_the_owner_to_add(people):
    turn = people.core.errands.mail(
        ["asha@example.com"], "Papers", "Here they are", files=("bill.pdf",)
    )
    assert rows(turn)["Attach yourself"] == "bill.pdf"


def test_a_secret_or_a_mail_too_long_is_refused(people):
    core = people.core
    assert core.errands.chat("Asha", ASHA, "password: hunter2hunter2").request is None
    assert core.errands.mail(["asha@example.com"], "x", "password: hunter2hunter2").request is None
    long = core.errands.mail(["asha@example.com"], "x", "word " * (MAX_MAIL_ADDRESS // 5))
    assert long.request is None
    assert "too long" in long.reply_text


@pytest.mark.parametrize(
    "change",
    [
        {"url": "https://wa.me/919999999999?text=Hi"},
        {"url": "https://example.com/?text=Hi"},
        {"number": "9876500001"},
        {"text": "Something else"},
        {"text": "a\u202eb"},
        {"contact": ""},
    ],
)
def test_the_address_must_be_the_one_for_what_is_shown(people, change):
    params = {"contact": "Ravi", "number": RAVI, "text": "Hi", "url": chat_address(RAVI, "Hi"),
              "browser": "Google Chrome", "program": CHROME} | change  # fmt: skip
    turn = people.core._commands.propose(ActionProposal("message.open_chat", 1, params))
    assert turn.request is None


@pytest.mark.parametrize(
    "to", [["a@example.com?cc=b@example.com"], [], ["a@example.com,b@example.com"]]
)
def test_no_address_can_bring_in_another(to):
    assert mail_address(to, "s", "b") is None


def test_calls_are_never_made(people):
    turn = people.core.submit_text("call Ravi Shankar")
    assert turn.request is None
    assert "can't make calls" in turn.reply_text
    assert turn.label == "Not available yet"


def test_paused_locked_or_said_with_a_no_nothing_is_prepared(people):
    core = people.core
    assert core.submit_text("don't message Ravi Shankar that I'm late").request is None
    spoken = core.submit_text("message Ravi Shankar that I'm late", Origin.LOCAL_VOICE)
    assert rows(spoken)["Requested from"] == "Spoken at this PC"
    core.pause()
    assert core.submit_text("message Ravi Shankar that I'm late").request is None


# -- found by the second review --------------------------------------------------------------------

TAMIL_TEXT = "நாளைக்கு மீட்டிங் பத்து மணிக்கு இருக்கு, மறக்காம வந்துடுங்க சரியா"


@pytest.mark.parametrize("text", [TAMIL_TEXT, TAMIL_TEXT * 8, "See you at ten. " * 60])
def test_a_long_message_that_was_approved_really_opens(people, text):
    """The launcher once took only short addresses, and a Tamil letter is nine characters there."""
    assert people.approve(people.core.request_message(RAVI, text.strip())) == "completed"
    [(_, url)] = people.launcher.pages
    assert parse_qs(urlsplit(url).query)["text"] == [text.strip()]


def test_a_message_too_long_for_a_link_is_refused_before_the_approval(people):
    turn = people.core.request_message(RAVI, "அ" * 990)
    assert turn.request is None
    assert "too long" in turn.reply_text


@pytest.mark.parametrize(
    "url",
    ["https://wa.me/919876500001", "https://wa.me/919876500001?text=a&phone=1",
     "https://wa.me/x?text=a",
     "https://wa.me.example.org/919876500001?text=a", "--flag",
     "https://wa.me/919876500001?text=a b",
     "https://wa.me/919876500001?text=" + "a" * 9000],
)  # fmt: skip
def test_only_a_chat_link_counts_as_one(url):
    assert not is_chat_address(url)


def test_in_private_mode_no_contact_is_named_or_used(people):
    people.core.contacts.save(Contact("Ravi Kumar", phones=(("mobile", "+919876500003"),)))
    people.core.set_private(True)
    for said in (
        "send a message to Ravi saying hi",
        "send a message to Asha saying hi",
        "message my sister that hi",
        "call Asha Kumar",
        "send a mail to Asha Kumar",
    ):
        turn = people.core.submit_text(said)
        assert turn.request is None and turn.compose is None
        assert not any(n in turn.reply_text for n in ("Kumar", "Shankar", "+91", "asha@")), said
    turn = people.core.submit_text("send a message to +91 98765 43210 saying hi")
    assert rows(turn)["Number"] == "+91 98765 43210"


@pytest.mark.parametrize(
    "said",
    ["message queue: explain kafka", "mail server: setup steps",
     "call by value and call by reference", "text wrapping: how does it work in css"],
)  # fmt: skip
def test_what_only_looks_like_a_message_is_left_to_the_model(people, said):
    turn = people.core.submit_text(said)
    assert "contacts" not in turn.reply_text and "make calls" not in turn.reply_text


def test_the_short_form_works_for_people_there_are(people):
    assert rows(people.core.submit_text("message Ravi Shankar: dinner is ready"))["To"] == (
        "Ravi Shankar"
    )
    assert "make calls" in people.core.submit_text("call Ravi Shankar").reply_text


def test_several_addresses_all_get_the_mail(people):
    turn = people.core.submit_text("send a mail to boss@example.com, x@example.com about fees")
    assert turn.compose is not None
    assert (turn.compose.to, turn.compose.subject) == ("boss@example.com, x@example.com", "Fees")
    shown = rows(people.core.submit_text("The fees are due"))
    assert "boss@example.com" in shown["To"] and "x@example.com" in shown["To"]


# -- found by the third review ---------------------------------------------------------------------


@pytest.mark.parametrize("said", ["message box: explain in tkinter", "call the function twice"])
def test_code_words_start_no_message_and_no_call(people, said):
    turn = people.core.submit_text(said)
    assert "Who is" not in turn.reply_text and "can't make calls" not in turn.reply_text


@pytest.mark.parametrize("said", ["message queue: explain kafka", "text alignment: center or left"])
def test_before_set_up_a_code_question_is_no_message(tmp_path, said):
    env = make_env(tmp_path, demo=False)
    core = EvaCore.create(env.store, ManualClock(T0), env.keyring.audit_mac, ZONE)
    assert "Windows Hello" not in core.submit_text(said).reply_text
    assert "Windows Hello" in core.submit_text("send a message to Ravi saying hello").reply_text


def test_the_short_form_takes_several_addresses_too(people):
    asked = people.core.submit_text("mail p@example.com, x@example.com: see you at five")
    assert "mail to p@example.com, x@example.com about see you at five say" in asked.reply_text
