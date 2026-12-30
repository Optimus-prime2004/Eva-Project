"""Help with a booking: what is asked, and that nothing is booked, invented or sent."""

from __future__ import annotations

import time
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from eva.core.application import App, EvaCore
from eva.core.assistant.booking import Trip, booking, compared, filled, options
from eva.core.clock import ManualClock
from tests.helpers import T0, ZONE, make_env
from tests.integration.test_pc_and_web import FakePc
from tests.integration.test_programs_files import FakeLauncher

TOMORROW = date(2026, 12, 22)


@pytest.fixture
def launcher() -> FakeLauncher:
    made = FakeLauncher()
    made.found = [App("chrome", "Google Chrome", r"C:\made-up\chrome.exe", ("chrome",))]
    return made


@pytest.fixture
def core(tmp_path: Path, launcher: FakeLauncher) -> EvaCore:
    env = make_env(tmp_path)
    core = EvaCore.create(
        env.store, ManualClock(T0), env.keyring.audit_mac, ZONE, launcher=launcher,
        controls=FakePc(),
    )  # fmt: skip
    core.apps.look()
    return core


@pytest.mark.parametrize(
    ("text", "trip"),
    [
        ("book a flight from Chennai to New Delhi tomorrow for 2 people",
         Trip("flight", origin="Chennai", to="New Delhi", on=TOMORROW, people=2)),
        ("Book a train to Madurai", Trip("train", to="Madurai")),
        ("Chennai la irundhu Madurai ku naalaiku train ticket book pannu",
         Trip("train", origin="Chennai", to="Madurai", on=TOMORROW)),
        ("சென்னையிலிருந்து மதுரைக்கு நாளைக்கு பஸ் டிக்கெட் புக் பண்ணு",
         Trip("bus", origin="சென்னை", to="மதுரை", on=TOMORROW)),
        ("book a hotel in Ooty for 3 nights", Trip("hotel", to="Ooty", nights=3)),
        ("book two movie tickets in Coimbatore on 25 December",
         Trip("movie", to="Coimbatore", on=date(2026, 12, 25), people=2)),
    ],
)  # fmt: skip
def test_what_was_said_is_not_asked_again(text: str, trip: Trip) -> None:
    assert booking(text, T0, ZONE) == trip


@pytest.mark.parametrize(
    "text",
    ["cancel my train ticket", "how do I book a flight?", "I have booked the hotel", "book a cab",
     "remind me to book a train tomorrow at 6 pm", "read a book on trains", "is the bus late",
     "add book train tickets to my to-do list"],
)  # fmt: skip
def test_other_sentences_start_no_booking(text: str) -> None:
    assert booking(text, T0, ZONE) is None


def test_a_booking_asks_its_way_to_a_site_and_books_nothing(
    core: EvaCore, launcher: FakeLauncher
) -> None:
    said = [
        core.submit_text(text).reply_text
        for text in ("book a flight", "Chennai", "to Kochi", "next Friday", "two of us")
    ]
    assert said == [
        "Where from?", "Where to?", "Which day?", "For how many people?",
        'Any budget, time or class you want? Or say "any".',
    ]  # fmt: skip
    turn = core.submit_text("under 6000, morning")
    assert "Flight from Chennai to Kochi" in turn.reply_text
    assert "2 people, under 6000, morning" in turn.reply_text
    assert "I haven't booked anything" in turn.reply_text and "₹" not in turn.reply_text
    assert turn.request is not None
    shown = dict(turn.request.preview.rows)
    assert shown["Website"] == "Google Flights"
    assert "under 6000" not in shown["Address"] and "2026-12-" in shown["Address"]


@pytest.mark.parametrize(
    ("text", "site"),
    [("book a train from Chennai to Salem tomorrow for one person", "IRCTC"),
     ("book a bus from Chennai to Salem tomorrow for one person", "redBus")],
)  # fmt: skip
def test_a_site_that_takes_no_words_gets_none(core: EvaCore, text: str, site: str) -> None:
    core.submit_text(text)
    turn = core.submit_text("any")
    assert turn.request is not None
    shown = dict(turn.request.preview.rows)
    assert shown["Website"] == site and "Salem" not in shown["Address"]


def test_a_day_that_has_passed_is_asked_again(core: EvaCore) -> None:
    turn = core.submit_text("book a train from Chennai to Salem yesterday for one person")
    assert turn.reply_text == "That day has passed. Which day?"
    assert core.submit_text("2026-01-05").reply_text == "That day has passed. Which day?"


@pytest.mark.parametrize("way_out", ["cancel", "never mind", "no"])
def test_a_booking_can_be_dropped(core: EvaCore, way_out: str) -> None:
    core.submit_text("book a train to Madurai")
    core.submit_text(way_out)
    assert "Where to" not in core.submit_text("Chennai").reply_text
    assert core.pending() == []


def test_another_request_in_between_is_not_taken_for_an_answer(core: EvaCore) -> None:
    core.submit_text("book a train from Chennai to Madurai")
    assert core.submit_text("what time is it?").reply_text.startswith("It's ")


def test_offers_are_compared_only_from_what_was_typed(core: EvaCore) -> None:
    turn = core.submit_text(
        "compare these flights:\nIndiGo 4,500 2h 15m\nAir India ₹5200 1h 50m\nAkasa rs 4300 3h"
    )
    assert turn.reply_text == (
        "- Akasa: ₹4,300, 3 h 00 min, cheapest\n"
        "- IndiGo: ₹4,500, 2 h 15 min, ₹200 more\n"
        "- Air India: ₹5,200, 1 h 50 min, ₹900 more, fastest"
    )
    assert turn.label is not None and "haven't checked" in turn.label


@pytest.mark.parametrize(
    "text", ["compare these two files", "compare Python and Java", "compare a; b"]
)
def test_other_comparisons_are_left_alone(text: str) -> None:
    assert options(text) is None


def test_equal_prices_and_no_times() -> None:
    found = options("compare: A 500; B 500; C 700")
    assert found is not None
    assert compared(found) == "- A: ₹500, cheapest\n- B: ₹500\n- C: ₹700, ₹200 more"


def test_nothing_is_offered_while_paused(core: EvaCore) -> None:
    core.pause()
    assert core.submit_text("book a train to Madurai").reply_text != "Where from?"


# -- found by the second review --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "price"),
    [("IndiGo 6E-2341 4500 2h", 4500), ("Air India AI 540 5200 1h 45m", 5200),
     ("Akasa QP1102 ₹3,900", 3900), ("Vande Bharat rs 1200 seat 45", 1200), ("Bus 850/-", 850)],
)  # fmt: skip
def test_a_flight_number_is_no_price(line: str, price: int) -> None:
    found = options(f"compare these: {line}; Other 9999")
    assert isinstance(found, list) and found[0].price == price


@pytest.mark.parametrize(
    "line", ["Train 12637 450", "A 1000 off 200 rs 800", "Air India AI 540", "B 1200 or 1500"]
)
def test_an_unclear_price_is_asked_about_and_never_chosen(core: EvaCore, line: str) -> None:
    reply = core.submit_text(f"compare these: {line}; Other ₹900").reply_text
    assert f'which number is the price in "{line}"' in reply
    assert "cheapest" not in reply


@pytest.mark.parametrize(
    "text",
    ["write a function to book train tickets", "my movie ticket price was 200",
     "bus ticket project report", "add book flight tickets to my list",
     "explain the jungle book movie", "design a flight ticket booking website"],
)  # fmt: skip
def test_talk_about_bookings_starts_none(text: str) -> None:
    assert booking(text, T0, ZONE) is None


@pytest.mark.parametrize(
    ("text", "title"),
    [("book Jailer movie for two", "Jailer"), ("book Leo movie at PVR tonight", "Leo"),
     ("book tickets for the movie Leo in Chennai", "Leo"), ("book a movie for two", "")],
)  # fmt: skip
def test_a_film_title_is_never_made_up(text: str, title: str) -> None:
    trip = booking(text, T0, ZONE)
    assert trip is not None and trip.title == title


@pytest.mark.parametrize(
    "said", ["remind me to call mum at 5 pm", "open calculator", "what's my battery level"]
)
def test_another_request_is_done_instead_of_filling_a_gap(core: EvaCore, said: str) -> None:
    alone = core.submit_text(said).reply_text
    core.drop_question()
    core.submit_text("book a flight from Chennai to Delhi on friday")
    assert core.submit_text(said).reply_text == alone
    core.drop_question()
    core.submit_text("book a flight")
    assert core.submit_text(said).reply_text == alone


@pytest.mark.parametrize(
    ("said", "people"),
    [("just me", "1 person"), ("me and my wife", "2 people"), ("4 people please", "4 people"),
     ("rendu peru", "2 people")],
)  # fmt: skip
def test_how_many_people(core: EvaCore, said: str, people: str) -> None:
    core.submit_text("book a flight from Chennai to Delhi on friday")
    core.submit_text(said)
    assert people in core.submit_text("any").reply_text


def test_one_very_long_word_takes_no_time() -> None:
    start = time.perf_counter()
    booking("book train tickets " + "x" * 50_000, T0, ZONE)
    booking("டிக்கெட் புக் பண்ணு ரயில் " + "அ" * 50_000, T0, ZONE)
    assert time.perf_counter() - start < 1.5


# -- found by the third review ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("typed", "prices"),
    [
        ("IndiGo ₹90k; Air India ₹1.2 lakh", [90_000, 120_000]),
        ("A ₹1.5 lakh; B ₹90,000", [150_000, 90_000]),
        ("A ₹1,20,000; B 90 thousand rupees", [120_000, 90_000]),
        ("IndiGo 6E 2341 ₹4500; AI 540 ₹5200", [4500, 5200]),
        ("Pixel 8 ₹55,000; Pixel 9 ₹75,000", [55_000, 75_000]),
        ("Sea View 2000 rs 3 star; Hill View 3000 rs 4 star", [2000, 3000]),
        ("Rail 499.50 rupees; Bus ₹650", [Decimal("499.50"), 650]),
    ],
)
def test_a_price_is_read_as_it_was_written(typed: str, prices: list[object]) -> None:
    found = options(f"compare these offers: {typed}")
    assert isinstance(found, list) and [o.price for o in found] == prices


@pytest.mark.parametrize(
    "line",
    [
        "A $450",
        "A ₹12345678901234",
        "A ₹45x0",
        "A €300",
        "A 500 USD",
        "A ₹1.2.3",
        "A ₹4500 or ₹4800",
    ],
)
def test_a_price_that_isnt_clear_is_asked_about(line: str) -> None:
    assert options(f"compare these offers: {line}; B ₹90,000") == line


@pytest.mark.parametrize(
    "text",
    ["compare the years 1947; 1950", "compare this code: x = 1000; y = 200",
     "compare chapter 101; chapter 202"],
)  # fmt: skip
def test_numbers_that_are_no_prices_are_left_alone(text: str) -> None:
    assert options(text) is None


@pytest.mark.parametrize(
    ("text", "to"),
    [
        ("tomorrow book a train to Madurai", "Madurai"),
        ("yes book a train to Madurai", "Madurai"),
        ("train ticket Chennai to Madurai", "Madurai"),
        ("flight tickets Chennai to Delhi 5 January", "Delhi"),
        ("movie tickets at PVR tonight", "PVR"),
        ("Madurai ku bus ticket podu", "Madurai"),
        ("book a flight to Delhi for my project", "Delhi"),
        ("book tickets for the movie Project K", ""),
    ],
)
def test_ordinary_ways_to_ask_for_a_booking(text: str, to: str) -> None:
    trip = booking(text, T0, ZONE)
    assert trip is not None and trip.to == to


@pytest.mark.parametrize(
    "text",
    ["write a function to book a train from Chennai to Madurai", "explain the bus ticket API",
     "train tickets are expensive on Friday", "my comic book is about a train to Madurai"],
)  # fmt: skip
def test_talk_with_the_same_words_starts_none(text: str) -> None:
    assert booking(text, T0, ZONE) is None


@pytest.mark.parametrize(
    ("said", "people"),
    [("2 adults and 1 child", 3), ("a family of four", 4), ("just the two of us", 2),
     ("me and my wife", 2), ("three adults, two kids", 5)],
)  # fmt: skip
def test_how_many_is_understood(said: str, people: int) -> None:
    trip = filled(Trip("train"), "people", said, T0, ZONE)
    assert isinstance(trip, Trip) and trip.people == people


@pytest.mark.parametrize("said", ["me and my parents", "me and my kids", "about 40 or 50 people"])
def test_how_many_is_asked_again_and_nothing_is_lost(core: EvaCore, said: str) -> None:
    core.submit_text("book a train from Chennai to Madurai tomorrow")
    again = core.submit_text(said)
    assert "How many" in again.reply_text or "how many" in again.reply_text
    assert "4 people" in core.submit_text("4").reply_text or core.awaiting_answer


def test_no_wishes_is_no_refusal(core: EvaCore) -> None:
    core.submit_text("book a train from Chennai to Madurai tomorrow for 2 people")
    turn = core.submit_text("no")
    assert turn.request is not None and "2 people" in turn.reply_text


@pytest.mark.parametrize(
    "said",
    ["compare: A ₹ 4 500; B ₹ 5 200",
     "compare: A ₹4500-5000; B ₹4800"],
)  # fmt: skip
def test_a_price_that_is_not_one_plain_number_is_asked_about(said: str) -> None:
    assert isinstance(options(said), str)


def test_a_price_with_rs_right_behind_it() -> None:
    found = options("compare A 4500rs; B 5200rs")
    assert isinstance(found, list) and [o.price for o in found] == [4500, 5200]


def test_a_million_is_read_as_one() -> None:
    found = options("compare: A ₹5 million; B ₹90 lakh")
    assert isinstance(found, list) and [o.price for o in found] == [5_000_000, 9_000_000]


def test_a_capital_l_is_a_lakh() -> None:
    found = options("compare: A ₹5 L; B ₹90,000; C ₹1.5L")
    assert isinstance(found, list) and [o.price for o in found] == [500_000, 90_000, 150_000]


@pytest.mark.parametrize(
    "price",
    ["₹2 billion", "₹2bn", "₹ 1 20 000", "₹1 lakh 20 thousand", "₹1 lakh 20,000", "₹4500 or 5000",
     "₹4500/5000", "₹1k-2k", "₹1k to 2k", "₹1k or 2k", "₹90k-1.2L", "₹4500 — 5000", "₹4500~5000",
     "₹1 lakh, 20 thousand", "4500 or 5000 rupees", "1 lakh 20 thousand rupees"],
)  # fmt: skip
def test_half_a_price_is_never_taken_for_the_whole(price: str) -> None:
    assert options(f"compare: A {price}; B ₹90,000") == f"A {price}"


def test_other_numbers_behind_a_price_are_no_part_of_it() -> None:
    found = options("compare: A ₹1.2 lakh 2 nights; B ₹4500 6E 2341; C ₹550 21:40")
    assert isinstance(found, list) and [o.price for o in found] == [120_000, 4500, 550]


def test_a_litre_is_no_lakh() -> None:
    assert not isinstance(options("compare these: Oil 1 L; Oil 5 L ₹700"), list)
    found = options("compare: Pril 5 L ₹450; Vim 2 L ₹300; Bus 10 to 12 ₹500")
    assert isinstance(found, list) and [o.price for o in found] == [450, 300, 500]


def test_many_spaces_in_a_price_take_no_time() -> None:
    begun = time.perf_counter()
    options("compare: A ₹1" + " " * 9000 + "; B 1" + " " * 9000 + "rupees")
    assert time.perf_counter() - begun < 1


def test_a_size_is_no_lakh_either() -> None:
    assert options("compare: Dress ₹500 L; Shirt ₹700") == "Dress ₹500 L"
