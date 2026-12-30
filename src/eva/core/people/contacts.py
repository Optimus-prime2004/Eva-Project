"""The owner's own address book.

Contacts are kept encrypted with the other personal settings, so locking, clearing personal data and
a change of the data key cover them. They are saved only from the Contacts page: a conversation, a
voice and a model can look somebody up, never add or change anybody. Who is meant is never guessed:
one exact match counts, anything else is a question.
"""

from __future__ import annotations

import csv
import io
import quopri
import re
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace

from eva.core.clock import Clock
from eva.core.domain.models import JsonValue
from eva.core.ids import new_id
from eva.core.policy.reminders import safe_to_display
from eva.core.ports import Store, Tx
from eva.core.services.activity import ActivityRecorder
from eva.core.voice.guess import distance, sound

CONTACTS_KEY = "people.contacts"
MAX_CONTACTS = 1000
MAX_FILE = 4_000_000  # characters
COUNTRY = "91"  # what a number without a country code belongs to, until the owner says otherwise
_LABELS = ("mobile", "home", "work", "phone")
_LIKE = 0.3  # how far a name may be from what was said to be offered


class ContactError(ValueError):
    """Why this can't be saved. The message is for the owner."""


@dataclass(frozen=True)
class Contact:
    name: str
    phones: tuple[tuple[str, str], ...] = ()  # what it is, and +country number
    emails: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()
    relation: str = ""
    id: str = ""


@dataclass(frozen=True)
class Found:
    """``sure``: the name, another name or the relation is exactly this. ``like``: part of it is,
    or it sounds like it. ``named``: a part of the name, or the whole of it in another script."""

    sure: tuple[Contact, ...] = ()
    like: tuple[Contact, ...] = ()
    named: bool = False

    @property
    def all(self) -> tuple[Contact, ...]:
        return self.sure or self.like

    @property
    def only(self) -> Contact | None:
        return self.sure[0] if len(self.sure) == 1 else None


def phone(text: str, country: str = COUNTRY) -> str:
    """The number with its country, as WhatsApp and a phone need it."""
    if not re.fullmatch(r"\s*\+?[\d\s().-]+", text) or not text.isascii():
        raise ContactError("That isn't a phone number I can use.")
    digits = re.sub(r"\D", "", text)
    if "+" not in text:
        digits = digits[2:] if digits.startswith("00") else country + digits.lstrip("0")
    if not 8 <= len(digits) <= 15 or digits.startswith("0"):
        raise ContactError("That isn't a phone number I can use.")
    return f"+{digits}"


_EMAIL = re.compile(r"[A-Za-z0-9._%+'-]{1,64}@(?:[A-Za-z0-9-]{1,63}\.)+[A-Za-z]{2,24}")


def email(text: str) -> str:
    text = text.strip()
    if len(text) > 254 or not _EMAIL.fullmatch(text) or ".." in text:
        raise ContactError("That isn't an email address I can use.")
    return text


def _line(text: str, what: str, longest: int = 80) -> str:
    text = unicodedata.normalize("NFC", " ".join(text.split()))
    if not text or len(text) > longest or not safe_to_display(text):
        raise ContactError(f"The {what} is empty, too long or has characters I can't show safely.")
    return text


def checked(contact: Contact, country: str = COUNTRY) -> Contact:
    """The contact as it would be saved. Raises ContactError."""
    if len(contact.phones) > 8 or len(contact.emails) > 8 or len(contact.aliases) > 8:
        raise ContactError("One contact can have up to 8 numbers, addresses and other names each.")
    phones = tuple(
        dict.fromkeys(
            (label if label in _LABELS else "phone", phone(number, country))
            for label, number in contact.phones
        )
    )
    return replace(
        contact,
        name=_line(contact.name, "name"),
        phones=phones,
        emails=tuple(dict.fromkeys(email(e) for e in contact.emails)),
        aliases=tuple(dict.fromkeys(_line(a, "other name") for a in contact.aliases)),
        relation=_line(contact.relation, "relation", 40) if contact.relation.strip() else "",
    )


_RELATIONS = {
    "mother": "amma|mom|mum|mummy|mother|அம்மா", "father": "appa|dad|daddy|father|அப்பா",
    "brother": "brother|bro", "elder brother": "elder brother|anna|annan|அண்ணா|அண்ணன்",
    "younger brother": "younger brother|thambi|தம்பி",
    "sister": "sister|sis", "elder sister": "elder sister|akka|அக்கா",
    "younger sister": "younger sister|thangachi|thangai|தங்கச்சி|தங்கை",
    "wife": "wife|manaivi|மனைவி", "husband": "husband|kanavar|கணவர்",
    "son": "son|magan|மகன்", "daughter": "daughter|magal|மகள்",
    "manager": "manager|boss|மேனேஜர்", "doctor": "doctor|டாக்டர்", "friend": "friend|நண்பன்|தோழி",
}  # fmt: skip
_RELATION_OF = {word: name for name, words in _RELATIONS.items() for word in words.split("|")}
_MY = re.compile(r"^(?:my|en|ennoda|enoda|என்|என்னோட|என்னுடைய)\s+", re.I)


def _plain(name: str) -> str:
    return unicodedata.normalize("NFC", " ".join(name.casefold().split()))


def _relation(text: str) -> str:
    text = _plain(text)
    return _RELATION_OF.get(text, text)


def _related(relation: str, wanted: str) -> bool:
    """A brother may be the elder or the younger one; those two are never the same."""
    return relation.endswith(f" {wanted}") or wanted.endswith(f" {relation}")


def look_up(asked: str, among: Iterable[Contact]) -> Found:
    """Sure only of what was said in full. Whatever has to be interpreted is asked about."""
    whole = _plain(asked)
    asked = _MY.sub("", whole)
    if not asked:
        return Found()
    people = list(among)
    wanted = _relation(asked)
    kin = [c for c in people if c.relation and _relation(c.relation) == wanted]
    if kin:  # "my brother" may be the younger one too
        kin += [c for c in people if c.relation and _related(_relation(c.relation), wanted)]
    if sure := [c for c in people if asked in {_plain(n) for n in (c.name, *c.aliases)}]:
        return Found(tuple({c.id or c.name: c for c in (*sure, *kin)}.values()))
    # "Anna" is a name as well as "elder brother".
    part = [
        c for c in people
        if asked in {word for n in (c.name, *c.aliases) for word in _plain(n).split()}
    ]  # fmt: skip
    if kin and (asked != whole or not part):
        return Found(tuple(kin))
    said = sound(asked)
    if not part and not kin and not asked.isascii():  # the same name in the other script
        part = [c for c in people if said in {sound(n) for n in (c.name, *c.aliases)}]
    if not part and not kin:
        kin = [c for c in people if c.relation and _related(_relation(c.relation), wanted)]
    if part or kin:
        both = {c.id or c.name: c for c in (*part, *kin)}
        return Found((), tuple(both.values())[:6], named=True)
    like = []
    for contact in people:
        names = [n for full in (contact.name, *contact.aliases) for n in (full, *full.split())]
        if len(said) >= 3:
            far = min(distance(said, sound(n), _LIKE) for n in names)
            if far < _LIKE:
                like.append((far, contact))
    like.sort(key=lambda pair: pair[0])
    return Found((), tuple(contact for _, contact in like[:6]))


class ContactService:
    """``guard`` raises while private data is closed."""

    def __init__(
        self,
        store: Store,
        clock: Clock,
        recorder: ActivityRecorder,
        guard: Callable[[], None],
        country: Callable[[], str] = lambda: COUNTRY,
    ) -> None:
        self._store, self._clock, self._recorder = store, clock, recorder
        self._guard, self._country = guard, country

    def all(self) -> list[Contact]:
        self._guard()
        with self._store.transaction() as tx:
            return sorted(self._read(tx), key=lambda c: _plain(c.name))

    def get(self, contact_id: str) -> Contact | None:
        return next((c for c in self.all() if c.id == contact_id), None)

    def find(self, asked: str) -> Found:
        return look_up(asked, self.all())

    def duplicates(self, contact: Contact) -> list[Contact]:
        """Who may be the same person: the same name, number or address."""
        contact = checked(contact, self._country())
        return [c for c in self.all() if c.id != contact.id and _same(c, contact)]

    def save(self, contact: Contact) -> Contact:
        """Add it, or change the one with its id."""
        self._guard()
        contact = checked(contact, self._country())
        with self._store.transaction() as tx:
            people = self._read(tx)
            if contact.id:
                if all(c.id != contact.id for c in people):
                    raise ContactError("That contact is no longer there.")
                people = [contact if c.id == contact.id else c for c in people]
            elif len(people) >= MAX_CONTACTS:
                raise ContactError(f"I keep up to {MAX_CONTACTS} contacts. Delete one first.")
            else:
                contact = replace(contact, id=new_id())
                people.append(contact)
            self._write(tx, people, "contacts.saved")
        return contact

    def add_all(self, contacts: Iterable[Contact]) -> tuple[int, int]:
        """After the owner looked at them: how many were added, and how many were left out because
        they are there already or there is no room."""
        self._guard()
        wanted = [checked(c, self._country()) for c in contacts]
        with self._store.transaction() as tx:
            people = self._read(tx)
            before = len(people)
            for contact in wanted:
                if len(people) < MAX_CONTACTS and not any(_same(c, contact) for c in people):
                    people.append(replace(contact, id=new_id()))
            if len(people) > before:
                self._write(tx, people, "contacts.imported")
        added = len(people) - before
        return added, len(wanted) - added

    def delete(self, contact_id: str) -> bool:
        self._guard()
        with self._store.transaction() as tx:
            people = self._read(tx)
            left = [c for c in people if c.id != contact_id]
            if len(left) == len(people):
                return False
            self._write(tx, left, "contacts.deleted")
        return True

    @staticmethod
    def _read(tx: Tx) -> list[Contact]:
        raw = tx.get_private_setting(CONTACTS_KEY)
        found = [_from_json(item) for item in raw] if isinstance(raw, list) else []
        return [c for c in found if c is not None]

    def _write(self, tx: Tx, people: list[Contact], action: str) -> None:
        value: JsonValue = [_to_json(c) for c in people]
        tx.set_private_setting(CONTACTS_KEY, value if people else None)
        self._recorder.record(tx, self._clock.now(), "security", action_type=action)


def _same(a: Contact, b: Contact) -> bool:
    return (
        _plain(a.name) == _plain(b.name)
        or bool({n for _, n in a.phones} & {n for _, n in b.phones})
        or bool({e.casefold() for e in a.emails} & {e.casefold() for e in b.emails})
    )


def _to_json(contact: Contact) -> dict[str, JsonValue]:
    return {
        "id": contact.id,
        "name": contact.name,
        "phones": [[label, number] for label, number in contact.phones],
        "emails": list(contact.emails),
        "aliases": list(contact.aliases),
        "relation": contact.relation,
    }


def _strings(raw: JsonValue) -> tuple[str, ...]:
    return tuple(str(item) for item in raw) if isinstance(raw, list) else ()


def _from_json(raw: JsonValue) -> Contact | None:
    if not isinstance(raw, dict) or not raw.get("id") or not raw.get("name"):
        return None  # one damaged entry must not hide the others
    phones = raw.get("phones")
    pairs = [p for p in phones if isinstance(p, list) and len(p) == 2] if isinstance(phones, list) else []  # fmt: skip  # noqa: E501
    return Contact(
        name=str(raw["name"]),
        phones=tuple((str(p[0]), str(p[1])) for p in pairs),
        emails=_strings(raw.get("emails")),
        aliases=_strings(raw.get("aliases")),
        relation=str(raw.get("relation") or ""),
        id=str(raw["id"]),
    )


# -- a file the owner chose -----------------------------------------------------------------------


def from_file(name: str, text: str, country: str = COUNTRY) -> tuple[list[Contact], int]:
    """The contacts in an exported file, and how many entries couldn't be used. Saves nothing."""
    if len(text) > MAX_FILE:
        raise ContactError("That file is too large for me to read.")
    kind = name.casefold().rpartition(".")[2]
    if kind not in ("vcf", "csv"):
        raise ContactError("I can read contacts from .vcf and .csv files.")
    found, skipped = [], 0
    entries: Iterable[Contact | None] = _cards(text) if kind == "vcf" else _rows(text)
    for raw in entries:
        good = None if raw is None else _usable(raw, country)
        if good is None:
            skipped += 1
        else:
            found.append(good)
    return found[:MAX_CONTACTS], skipped + max(0, len(found) - MAX_CONTACTS)


def _usable(raw: Contact, country: str) -> Contact | None:
    """What can be used of it: one bad number doesn't lose the person."""
    phones, emails = [], []
    for label, number in raw.phones[:8]:
        try:
            phones.append((label, phone(number, country)))
        except ContactError:
            continue
    for address in raw.emails[:8]:
        try:
            emails.append(email(address))
        except ContactError:
            continue
    try:
        return checked(
            replace(raw, phones=tuple(phones), emails=tuple(emails), aliases=raw.aliases[:8]),
            country,
        )
    except ContactError:
        return None


def _whole_lines(text: str) -> Iterable[str]:
    """Long lines are cut in the file: quoted ones end in "=", others go on after a blank. A photo
    ends in "=" as well, and what follows it is not a part of it."""
    parts: list[str] = []
    more = False
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if more and raw.strip().upper() != "END:VCARD":
            more = raw.endswith("=")
            parts.append(raw[:-1] if more else raw)
        elif raw.startswith((" ", "\t")):
            parts.append(raw[1:])
        else:
            yield "".join(parts)
            more = raw.endswith("=") and "QUOTED-PRINTABLE" in raw.partition(":")[0].upper()
            parts = [raw[:-1] if more else raw]
    yield "".join(parts)


def _split_cards(text: str) -> Iterable[list[str] | None]:
    """Line by line: one expression over a damaged file took minutes, with the window frozen.
    None: a card that never ends."""
    card: list[str] | None = None
    for line in _whole_lines(text):
        match line.strip().upper():
            case "BEGIN:VCARD":
                if card is not None:
                    yield None
                card = []
            case "END:VCARD":
                if card is not None:
                    yield card
                card = None
            case _ if card is not None:
                card.append(line)
    if card is not None:
        yield None


def _cards(text: str) -> Iterable[Contact | None]:
    for card in _split_cards(text):
        if card is None:
            yield None
            continue
        fields: dict[str, list[tuple[str, str]]] = {}
        for line in card:
            head, colon, value = line.partition(":")
            if not colon:
                continue
            key, *about = head.upper().split(";")
            if "ENCODING=QUOTED-PRINTABLE" in about or "QUOTED-PRINTABLE" in about:
                value = quopri.decodestring(value.encode()).decode("utf-8", "replace")
            value = re.sub(r"\\([,;\\])", r"\1", value.replace("\\n", " ")).strip()
            fields.setdefault(key.rpartition(".")[2], []).append((" ".join(about), value))
        name = next((v for _, v in fields.get("FN", [])), "")
        if not name and (parts := fields.get("N")):
            name = " ".join(reversed([p for p in parts[0][1].split(";")[:2] if p]))
        phones = [(_label(about), v.removeprefix("tel:")) for about, v in fields.get("TEL", [])]
        nicknames = ",".join(v for _, v in fields.get("NICKNAME", [])).split(",")
        yield Contact(
            name=name,
            phones=tuple(phones),
            emails=tuple(v for _, v in fields.get("EMAIL", [])),
            aliases=tuple(a.strip() for a in nicknames if a.strip()),
        )


def _label(about: str) -> str:
    for word, label in (("CELL", "mobile"), ("HOME", "home"), ("WORK", "work")):
        if word in about:
            return label
    return "phone"


def _rows(text: str) -> Iterable[Contact]:
    rows = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    for row in rows:
        cells = [(str(k or "").casefold(), str(v or "").strip()) for k, v in row.items()]
        names = {k: v for k, v in cells if v}
        name = names.get("name") or names.get("display name") or " ".join(
            filter(None, (names.get("first name"), names.get("last name")))
        )  # fmt: skip
        many = [(k, part.strip()) for k, v in cells for part in v.split(":::") if part.strip()]
        yield Contact(
            name=name or "",
            phones=tuple(
                (_label(k.upper().replace("MOBILE", "CELL")), v)
                for k, v in many
                if re.search(r"phone|mobile", k) and not re.search(r"type|label", k)
            ),
            emails=tuple(
                v for k, v in many
                if re.search(r"e-?mail", k) and not re.search(r"type|label|name", k)
            ),
        )  # fmt: skip
