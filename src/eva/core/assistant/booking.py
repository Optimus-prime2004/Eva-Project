""" "Book a train to Madurai on Friday": what is wanted, asked for piece by piece.

Eva books nothing, pays nothing and knows no price and no free seat. It gathers what a booking site
will ask, then opens that site, once approved, for the owner to go on there. Names, ages and cards
of travellers are never asked for. Offers can be compared only from what the owner types in.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import date, datetime
from zoneinfo import ZoneInfo

from eva.core.ai.intents import plain_request
from eva.core.assistant.interpreter import day_of
from eva.core.assistant.timeparse import DayOnly, parse_when

_KINDS = {
    "flight": r"\b(?:flights?|plane|air)\b|விமான|ஃப்ளைட்|பிளைட்",
    "train": r"\btrains?\b|ரயில்|டிரெயின்|ட்ரெயின்",
    "bus": r"\bbus(?:es)?\b|பஸ்|பேருந்து",
    "hotel": r"\b(?:hotels?|rooms?)\b|ஹோட்டல்",
    "movie": r"\b(?:movies?|cinema|films?|padam)\b|படம்|படத்து|சினிமா",
}
_WANTED = re.compile(
    r"(?:^|\b(?:to|and|please|me|us|you|let'?s|just|now)\s+)(?:book|reserve)\b|"
    r"\b(?:book|booking|reserve|reservation)\s+(?:pann|sei|venu|vend)|"
    r"\b(?:want|need|get|buy)\b.*\btickets?\b|\btickets?\s+(?:to|from|for)\b|"
    r"\btickets?\b.*\b(?:venu|vend|vaang|edu)|டிக்கெட்|புக்\s+(?:பண்|செய்)|முன்பதிவு",
    re.I,
)
_OTHER = re.compile(  # a question, or about a booking there is already
    r"\b(?:a|an|the|this|that|my|read|good)\s+book\b|"
    r"^(?:how|why|what|when|where|who|which|is|are|did|do|does|have|has|can i|should|remind)\b|"
    r"\b(?:cancel|refund|booked|already|reminder|note|to-?do|calendar|list|was|were|"
    r"function|method|code|script|program|app|web\s?site|page|api|class|database|sql|query|"
    r"project|report|essay|story|poem|explain|write|design)\b",
    re.I,
)
_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "oru": 1, "rendu": 2,
    "moonu": 3, "naalu": 4, "anju": 5, "ஒரு": 1, "ரெண்டு": 2, "இரண்டு": 2, "மூணு": 3, "மூன்று": 3,
    "நாலு": 4, "நான்கு": 4, "ஐந்து": 5, "me": 1, "myself": 1, "enaku": 1, "enakku": 1, "எனக்கு": 1,
}  # fmt: skip
_NUMBER = rf"(\d{{1,2}}|{'|'.join(_NUMBERS)})"
_PEOPLE = re.compile(
    rf"{_NUMBER}\s*(?:(?:movie|cinema|train|bus|flight)\s+)?(?:people|persons?|passengers?|adults?|guests?|tickets?|seats?|per\b|peru?kk?u|"
    rf"பேர்|பேருக்கு|டிக்கெட்)|\bfor\s+{_NUMBER}(?!\s*(?:nights?|days?|hours?|am|pm|:))\b",
    re.I,
)
_NIGHTS = re.compile(rf"{_NUMBER}\s*(?:nights?|naal|நாள்|இரவு)", re.I)
_DAYS = {
    "naalaiku": "tomorrow", "naalaikku": "tomorrow", "nalaiku": "tomorrow", "நாளைக்கு": "tomorrow",
    "நாளை": "tomorrow", "innaiku": "today", "innaikku": "today", "tonight": "today",
    "இன்னைக்கு": "today", "இன்று": "today",
}  # fmt: skip
_NAME = r"([^\W\d_]{1,40}(?:\s(?!(?:to|on|for|from|in|next|by|at|today|tomorrow|and|with)\b)[^\W\d_]{1,40})?)"  # noqa: E501
_FROM = (
    re.compile(rf"\bfrom\s+{_NAME}", re.I),
    re.compile(r"\b([^\W\d_]{1,40}?)\s*-?\s*(?:la|le)?\s*(?:irundhu|irunthu|irundu)\b", re.I),
    re.compile(r"(?<!\S)(\S{1,40}?)(?:யிலிருந்து|விலிருந்து|இலிருந்து|ல\s+இருந்து|லிருந்து)"),
)  # fmt: skip
_TO = (
    re.compile(rf"\bto\s+{_NAME}", re.I),
    re.compile(r"\b([^\W\d_]{1,40}?)(?:\s*-?\s*(?:ku|kku|uku|ukku))\b", re.I),
    re.compile(r"(?<!\S)([^\s\d]{1,40}?)(?:வுக்கு|உக்கு|ுக்கு|க்கு)(?=\s|$)"),
)
_IN = re.compile(rf"\b(?:in|at|near)\s+{_NAME}", re.I)
_NO_PLACE = re.compile(
    r"(?:naalai|nalai|innai|mani|pe?ru?|per|ena|eva|unaku|weekend|monday|tuesday|wednesday|thursday|"
    r"friday|saturday|sunday|me|us|book|the|a|train|bus|flight|நாளை|இன்னை|பேரு?|எனக்?|ரெண்டு|மணி)\w*",
    re.I,
)
_TITLE = (
    re.compile(r"(?:tickets?\s+(?:for|to)|book)\s+(?:the\s+)?(.{1,80}?)\s+(?:movie|film|padam)\b", re.I),  # noqa: E501
    re.compile(r"(?:movie|film)\s+(?:called\s+)?[\"'\u201c]?([^\"'\u201d]+?)[\"'\u201d]?(?=\s+(?:in|on|at|for|today|tomorrow)\b|$)", re.I),  # noqa: E501
)  # fmt: skip
_NO_TITLE = re.compile(r"(?:for|at|in|on|to|from|today|tonight|tomorrow|tickets?)\b", re.I)
_PLAIN = re.compile(r"(?:\d+|a|the|some|me|tickets?|two|three|four|movie|\s)+", re.I)


@dataclass(frozen=True)
class Trip:
    kind: str
    title: str = ""  # of a film
    origin: str = ""
    to: str = ""  # or the city of a hotel or cinema
    on: date | None = None
    nights: int | None = None
    people: int | None = None
    wishes: str | None = None  # budget, time, class; "" when there are none


def booking(text: str, now: datetime, zone: str) -> Trip | None:
    asked = plain_request(text).strip(" .!?")
    if not _WANTED.search(asked) or _OTHER.search(asked):
        return None
    kind = next((k for k, words in _KINDS.items() if re.search(words, asked, re.I)), None)
    if kind is None:
        return None
    trip = Trip(kind, on=_day(asked, now, zone), people=_people(asked))
    if kind in ("hotel", "movie"):
        titles = (m[1].strip() for p in _TITLE if (m := p.search(asked)))
        title = next((t for t in titles if not (_PLAIN.fullmatch(t) or _NO_TITLE.match(t))), "")
        return replace(
            trip,
            to=_place(asked, (_IN,)),
            nights=_count(_NIGHTS.search(asked)) if kind == "hotel" else None,
            title=title if kind == "movie" else "",
        )
    return replace(trip, origin=_place(asked, _FROM), to=_place(asked, _TO))


def _place(text: str, forms: tuple[re.Pattern[str], ...]) -> str:
    for form in forms:
        for found in form.finditer(text):
            name = found[1].strip()
            if name and not _NO_PLACE.fullmatch(name):
                return name[:1].upper() + name[1:]
    return ""


def _count(found: re.Match[str] | None) -> int | None:
    if found is None:
        return None
    word = next(g for g in found.groups() if g).casefold()
    number = _NUMBERS.get(word) or (int(word) if word.isdigit() else 0)
    return number if 1 <= number <= 30 else None


def _people(text: str) -> int | None:
    return _count(_PEOPLE.search(text))


def _day(text: str, now: datetime, zone: str) -> date | None:
    words = re.sub(r"[.,!?;:\"'()]", " ", text.casefold()).split()
    for size in range(5, 0, -1):
        for at in range(len(words) - size + 1):
            part = " ".join(words[at : at + size])
            when = parse_when(_DAYS.get(part, part)) or parse_when(f"on {part}")
            if isinstance(when, DayOnly):
                return day_of(when.day, now, zone)
    return None


# -- what is still open ----------------------------------------------------------------------------


def next_question(trip: Trip) -> tuple[str, str] | None:
    """What to ask next: the field, and the words."""
    if trip.kind == "movie":
        order = [
            ("title", "Which movie?"), ("to", "In which city?"), ("on", "Which day?"),
            ("people", "How many tickets?"),
        ]  # fmt: skip
    elif trip.kind == "hotel":
        order = [
            ("to", "In which city?"), ("on", "From which day?"), ("nights", "How many nights?"),
            ("people", "For how many people?"),
        ]  # fmt: skip
    else:
        order = [
            ("origin", "Where from?"), ("to", "Where to?"), ("on", "Which day?"),
            ("people", "For how many people?"),
        ]  # fmt: skip
    order.append(("wishes", 'Any budget, time or class you want? Or say "any".'))
    for field, question in order:
        if getattr(trip, field) in (None, "") and not (field == "wishes" and trip.wishes == ""):
            return field, question
    return None


_ONLY_NUMBER = re.compile(
    rf"(?:(?:for|just|only|we|we're|there|are|it's|its|is|naanga|namma)\s+)*{_NUMBER}"
    r"(?:\s*(?:of|us|people|persons?|passengers?|adults?|guests?|tickets?|seats?|nights?|days?|"
    r"naal|per|pe?ru?kk?u|peru|only|please|mattum|dhaan|thaan|பேர்|பேருக்கு|பேரு|டிக்கெட்|நாள்|இரவு|மட்டும்))*",
    re.I,
)
_ME_AND_ONE = re.compile(
    r"(?:(?:for|just)\s+)?(?:me\s+and\s+(?:my\s+)?[^\W\d_]+|[^\W\d_]+\s+and\s+(?:me|i))", re.I
)


def filled(trip: Trip, field: str, text: str, now: datetime, zone: str) -> Trip | None:
    """None: that was no answer to it."""
    said = " ".join(text.split()).strip(" .!?")
    if field == "on":
        day = _day(said, now, zone)
        return None if day is None else replace(trip, on=day)
    if field in ("people", "nights"):
        number = 2 if _ME_AND_ONE.fullmatch(said) else _count(_ONLY_NUMBER.fullmatch(said))
        if number is None:
            return None
        return replace(trip, people=number) if field == "people" else replace(trip, nights=number)
    if field == "wishes":
        nothing = re.fullmatch(
            r"(?:any(?:thing)?|none|nothing|edhuvum illa\w*|எதுவும் இல்ல\S*|whatever)", said, re.I
        )
        return replace(trip, wishes="" if nothing else said[:120])
    if not said or len(said) > 60 or "?" in text:
        return None
    if field != "title" and (len(said.split()) > 5 or re.search(r"\d", said)):
        return None  # no place is called that
    said = re.sub(r"^(?:from|to|in)\s+", "", said, flags=re.I)
    said = said[:1].upper() + said[1:]
    match field:
        case "title":
            return replace(trip, title=said)
        case "origin":
            return replace(trip, origin=said)
    return replace(trip, to=said)


# -- what comes of it ------------------------------------------------------------------------------


def described(trip: Trip) -> str:
    parts = []
    if trip.kind == "movie":
        parts += [f"Movie: {trip.title}", trip.to]
    elif trip.kind == "hotel":
        parts += [f"Hotel in {trip.to}"]
    else:
        parts += [f"{trip.kind.capitalize()} from {trip.origin} to {trip.to}"]
    if trip.on is not None:
        parts.append(f"{trip.on:%A} {trip.on.day} {trip.on:%B %Y}")
    if trip.nights:
        parts.append("1 night" if trip.nights == 1 else f"{trip.nights} nights")
    if trip.people:
        parts.append("1 person" if trip.people == 1 else f"{trip.people} people")
    if trip.wishes:
        parts.append(trip.wishes)
    return ", ".join(parts)


def where(trip: Trip) -> tuple[str, str]:
    """The site for it, and the words it gets. Sites that take none are opened as they are."""
    if trip.kind == "flight" and trip.on is not None:
        return "flights", f"Flights from {trip.origin} to {trip.to} on {trip.on.isoformat()}"
    if trip.kind == "hotel" and trip.on is not None:
        return "hotels", f"Hotels in {trip.to} from {trip.on.isoformat()}"
    return {"train": "irctc", "bus": "redbus", "movie": "bookmyshow"}.get(trip.kind, "google"), ""


def too_late(trip: Trip, now: datetime, zone: str) -> bool:
    return trip.on is not None and trip.on < now.astimezone(ZoneInfo(zone)).date()


# -- offers the owner typed ------------------------------------------------------------------------

_COMPARE = re.compile(r"^\s*compare\b\s*(?:these|the)?\s*(?:options|prices|offers|tickets|flights|trains|buses|hotels)?\s*:?\s*(?P<list>.+)$", re.I | re.S)  # fmt: skip  # noqa: E501
_MARKED = (
    re.compile(r"(?:₹|\brs\.?|\binr)\s*(\d[\d,]{0,9})", re.I),
    re.compile(r"\b(\d[\d,]{0,9})\s*(?:₹|rs\b|rupees\b|inr\b|/-)", re.I),
)
_BARE = re.compile(r"(?<![\w-])(\d{1,3}(?:,\d{2,3})+|\d{3,6})\b(?!\s*(?:h|m)\b)", re.I)
_CODE = re.compile(r"\b(?:[A-Z]{2}|\d[A-Z]|[A-Z]\d)[ -]?\d{2,4}\b")  # a flight number
_TIME = re.compile(r"\b(\d{1,2})\s*h(?:ours?|rs?)?(?:\s*(\d{1,2})\s*m?(?:in\w*)?)?\b|\b(\d{1,3})\s*min\w*\b", re.I)  # fmt: skip  # noqa: E501


@dataclass(frozen=True)
class Option:
    name: str
    price: int
    minutes: int | None = None


def _price(line: str) -> tuple[int, tuple[int, int]] | None:
    """The one number that is the price, and where it stands. None: none, or more than one could
    be: then it is the owner who says which."""
    found = {m.span(1): (m[1], m.span()) for form in _MARKED for m in form.finditer(line)}
    if not found:
        codes = [m.span() for m in _CODE.finditer(line)]
        found = {
            m.span(1): (m[1], m.span()) for m in _BARE.finditer(line)
            if not any(a < m.end() and m.start() < b for a, b in codes)
        }  # fmt: skip
    if len(found) != 1:
        return None
    [(number, span)] = found.values()
    return int(number.replace(",", "")), span


def options(text: str) -> list[Option] | str | None:
    """Two offers or more, one on a line or with semicolons. None: it isn't such a list. Words: the
    first line whose price isn't clear."""
    found = _COMPARE.match(text)
    if found is None:
        return None
    result: list[Option] = []
    unclear = ""
    lines = [line for line in re.split(r"[;\n]", found["list"]) if line.strip()]
    for line in lines:
        time = _TIME.search(line)
        rest = line if time is None else line[: time.start()] + " " + line[time.end() :]
        price = _price(rest)
        if price is None:
            unclear = unclear or (line.strip() if re.search(r"\d{3}", line) else "")
            continue
        cost, (start, end) = price
        name = (rest[:start] + " " + rest[end:]).strip(" -,:.*•\t")
        minutes = None
        if time is not None:
            minutes = int(time[3]) if time[3] else int(time[1]) * 60 + int(time[2] or 0)
        name = " ".join(name.split())[:60] or f"Offer {len(result) + 1}"
        result.append(Option(name, cost, minutes))
    if unclear and len(lines) >= 2:
        return unclear[:80]
    return result if len(result) >= 2 else None


def compared(found: list[Option]) -> str:
    """Cheapest first."""
    order = sorted(found, key=lambda o: (o.price, o.minutes or 10**6))
    timed = [o for o in order if o.minutes is not None]
    fastest = min(timed, key=lambda o: o.minutes or 0) if len(timed) >= 2 else None
    lines = []
    for option in order:
        notes = [f"₹{option.price:,}"]
        if option.minutes is not None:
            notes.append(f"{option.minutes // 60} h {option.minutes % 60:02d} min")
        if option is order[0]:
            notes.append("cheapest")
        elif extra := option.price - order[0].price:
            notes.append(f"₹{extra:,} more")
        if option is fastest:
            notes.append("fastest")
        lines.append(f"- {option.name}: {', '.join(notes)}")
    return "\n".join(lines)
