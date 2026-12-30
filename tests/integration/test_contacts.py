"""The owner's own address book: kept here, encrypted, and never guessed from."""

from __future__ import annotations

import time

import pytest

from eva.core.application import EvaCore
from eva.core.clock import ManualClock
from eva.core.people.contacts import (
    MAX_CONTACTS,
    Contact,
    ContactError,
    from_file,
    phone,
)
from eva.core.services.controls import LockedError
from tests.helpers import T0, ZONE, make_env


@pytest.fixture
def core(tmp_path):
    env = make_env(tmp_path)
    return EvaCore.create(env.store, ManualClock(T0), env.keyring.audit_mac, ZONE)


def add(core, name, **more):
    return core.contacts.save(Contact(name=name, **more))


@pytest.mark.parametrize(
    ("typed", "kept"),
    [
        ("98765 43210", "+919876543210"),
        ("098765-43210", "+919876543210"),
        ("+91 98765 43210", "+919876543210"),
        ("0091 9876543210", "+919876543210"),
        ("+60 12-345 6789", "+60123456789"),
    ],
)
def test_a_number_is_kept_with_its_country(typed, kept):
    assert phone(typed, "91") == kept


@pytest.mark.parametrize("typed", ["", "12", "call me", "98765 4321O", "+", "123456789012345678"])
def test_what_is_no_number_is_refused(typed):
    with pytest.raises(ContactError):
        phone(typed, "91")


def test_a_contact_is_added_changed_and_deleted(core):
    made = add(
        core, "Asha Kumar", phones=(("mobile", "98765 43210"),), emails=("asha@example.com",)
    )
    assert made.id
    assert made.phones == (("mobile", "+919876543210"),)
    changed = core.contacts.save(
        Contact(id=made.id, name="Asha K", phones=(("home", "+914412345678"), *made.phones))
    )
    assert [c.name for c in core.contacts.all()] == ["Asha K"]
    assert len(changed.phones) == 2
    assert core.contacts.delete(made.id)
    assert core.contacts.all() == []


def test_names_are_found_in_both_scripts_by_alias_and_by_relation(core):
    add(core, "Lakshmi", aliases=("Amma", "அம்மா"), relation="mother")
    add(core, "முருகன்")
    for asked in ("lakshmi", "Amma", "அம்மா", "my mother"):
        assert [c.name for c in core.contacts.find(asked).sure] == ["Lakshmi"], asked
    assert [c.name for c in core.contacts.find("லக்ஷ்மி").like] == ["Lakshmi"]  # Eva asks
    assert [c.name for c in core.contacts.find("murugan").all] == ["முருகன்"]


def test_one_name_for_two_people_is_never_decided_by_eva(core):
    add(core, "Ravi Shankar")
    add(core, "Ravi Varma")
    found = core.contacts.find("Ravi")
    assert found.only is None
    assert {c.name for c in found.all} == {"Ravi Shankar", "Ravi Varma"}
    assert core.contacts.find("Ravi Varma").only.name == "Ravi Varma"


def test_a_name_that_only_sounds_alike_is_offered_and_not_taken(core):
    add(core, "Karthik")
    found = core.contacts.find("Kartik")
    assert found.only is None
    assert [c.name for c in found.like] == ["Karthik"]
    assert core.contacts.find("Zubin").all == ()


def test_the_same_person_twice_is_noticed(core):
    first = add(core, "Asha", phones=(("mobile", "9876543210"),))
    same_number = Contact(name="Asha Office", phones=(("work", "+91 98765 43210"),))
    assert core.contacts.duplicates(same_number) == [first]
    assert core.contacts.duplicates(Contact(name="asha")) == [first]
    assert core.contacts.duplicates(first) == []  # changing it isn't adding it twice


@pytest.mark.parametrize(
    "bad",
    [
        Contact(name=""),
        Contact(name="x" * 81),
        Contact(name="A\u202eB"),
        Contact(name="A", emails=("not an address",)),
        Contact(name="A", emails=("a@example.com?bcc=b@example.com",)),
        Contact(name="A", phones=tuple(("mobile", f"98765432{n:02d}") for n in range(9))),
    ],
)
def test_what_could_mislead_is_refused(core, bad):
    with pytest.raises(ContactError):
        core.contacts.save(bad)
    assert core.contacts.all() == []


def test_they_are_private_encrypted_and_cleared_with_everything_else(core, tmp_path):
    add(core, "Quillfeather", phones=(("mobile", "9876543210"),))
    stored = b"".join(p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())
    assert b"Quillfeather" not in stored
    assert b"9876543210" not in stored
    core.lock()
    with pytest.raises(LockedError):
        core.contacts.all()
    with pytest.raises(LockedError):
        core.contacts.find("Quillfeather")


VCARD = (
    "BEGIN:VCARD\r\nVERSION:3.0\r\nFN:Asha Kumar\r\nTEL;TYPE=CELL:+91 98765 43210\r\n"
    "EMAIL;TYPE=INTERNET:asha@example.com\r\nNICKNAME:Ash\r\nEND:VCARD\r\n"
    "BEGIN:VCARD\r\nVERSION:2.1\r\nFN;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:"
    "=E0=AE=B0=E0=AE=B5=E0=AE=BF\r\nitem1.TEL:044 1234 5678\r\nEND:VCARD\r\n"
    "BEGIN:VCARD\r\nFN:\r\nEND:VCARD\r\n"
)
CSV = "Name,Phone 1 - Value,E-mail 1 - Value\nAsha Kumar,98765 43210,asha@example.com\n,1,\n"


def test_a_file_of_contacts_is_read_and_shown_before_anything_is_saved(core):
    people, skipped = from_file("people.vcf", VCARD)
    assert [(p.name, p.aliases) for p in people] == [("Asha Kumar", ("Ash",)), ("ரவி", ())]
    assert people[1].phones == (("phone", "+914412345678"),)
    assert skipped == 1
    assert core.contacts.all() == []
    assert core.contacts.add_all(people) == (2, 0)
    assert core.contacts.add_all(people) == (0, 2)  # those are there already


def test_a_table_of_contacts_is_read_too():
    people, skipped = from_file("people.csv", CSV)
    assert people == [
        Contact(
            name="Asha Kumar", phones=(("phone", "+919876543210"),), emails=("asha@example.com",)
        )
    ]
    assert skipped == 1
    with pytest.raises(ContactError):
        from_file("people.exe", "MZ")


def test_there_is_a_limit(core):
    people = [Contact(name=f"Person {n}") for n in range(MAX_CONTACTS + 5)]
    assert core.contacts.add_all(people) == (MAX_CONTACTS, 5)
    with pytest.raises(ContactError):
        add(core, "One more")


# -- found by the second review --------------------------------------------------------------------


def names(found):
    return [c.name for c in found.sure], [c.name for c in found.like]


def test_an_elder_and_a_younger_brother_are_never_taken_for_each_other(core):
    add(core, "Ravi Shankar", relation="annan")
    assert names(core.contacts.find("my annan")) == (["Ravi Shankar"], [])
    assert names(core.contacts.find("என் அண்ணா")) == (["Ravi Shankar"], [])
    assert names(core.contacts.find("my thambi")) == ([], [])
    assert names(core.contacts.find("my brother")) == ([], ["Ravi Shankar"])  # asked about


def test_a_name_that_is_also_a_relation_is_asked_about(core):
    add(core, "Ravi Shankar", relation="annan")
    add(core, "Anna Thomas")
    assert names(core.contacts.find("Anna")) == ([], ["Anna Thomas", "Ravi Shankar"])
    assert names(core.contacts.find("my anna")) == (["Ravi Shankar"], [])


@pytest.mark.parametrize(
    ("saved", "said"), [("Jeeva", "சிவா"), ("Kita", "கீதா"), ("Zara", "சாரா"), ("Ravi", "ரவி")]
)
def test_a_name_that_only_sounds_the_same_is_asked_about(core, saved, said):
    add(core, saved)
    assert names(core.contacts.find(said)) == ([], [saved])


def test_a_damaged_contact_file_is_read_at_once(core):
    start = time.perf_counter()
    assert from_file("x.vcf", "BEGIN:VCARD\n" * 100_000) == ([], 100_000)
    card = "BEGIN:VCARD\r\nFN:Asha Kumar\r\nTEL;CELL:+919876543210\r\nEND:VCARD\r\n"
    found, _ = from_file("x.vcf", "BEGIN:VCARD\n" * 50_000 + card + "END:VCARD\n" * 50_000)
    assert [c.name for c in found] == ["Asha Kumar"]
    assert time.perf_counter() - start < 3


# -- found by the third review ---------------------------------------------------------------------


@pytest.mark.parametrize("end", ["CEAA=", "CEA==", "BDAA"])
def test_a_contact_with_a_photo_is_not_lost(end):
    one = "BEGIN:VCARD\r\nVERSION:3.0\r\nFN:{}\r\nTEL:98765 4321{}\r\n{}END:VCARD\r\n"
    photo = f"PHOTO;ENCODING=b;TYPE=JPEG:/9j/4AAQ\r\n AAAA\r\n {end}\r\n"
    text = (
        one.format("Ravi Kumar", 0, photo)
        + one.format("Priya", 1, photo)
        + one.format("Asha", 2, "")
    )
    found, skipped = from_file("phone.vcf", text)
    assert [c.name for c in found] == ["Ravi Kumar", "Priya", "Asha"] and skipped == 0
    assert [len(c.phones) for c in found] == [1, 1, 1]


def test_a_long_quoted_name_is_still_put_together():
    name = "=E0=AE=B0=E0=AE=\r\n=B5=E0=AE=BF"
    card = (
        f"BEGIN:VCARD\r\nFN;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:{name}\r\n"
        "TEL:9876543210\r\nEND:VCARD"
    )
    assert [c.name for c in from_file("old.vcf", card)[0]] == ["ரவி"]


def test_a_card_that_never_ends_is_counted():
    card = "BEGIN:VCARD\nFN:Ravi\nTEL:9876543210\n"
    good = card.replace("Ravi", "Asha") + "END:VCARD\n"
    found, skipped = from_file("cut.vcf", card + good + card)
    assert [c.name for c in found] == ["Asha"] and skipped == 2


@pytest.mark.parametrize(
    ("people", "said"),
    [
        ((("Karthik", "brother"), ("Vimal", "younger brother")), "my brother"),
        ((("Anna", ""), ("Suresh", "elder brother")), "my anna"),
        ((("Anna", ""), ("Suresh", "elder brother")), "anna"),
    ],
)
def test_two_who_fit_are_asked_about(core, people, said):
    for name, relation in people:
        core.contacts.save(Contact(name, relation=relation))
    found = core.contacts.find(said)
    assert found.only is None and {c.name for c in found.all} == {name for name, _ in people}
