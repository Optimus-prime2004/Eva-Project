"""The public services Eva can ask, what each is told, and how its answer is read.

Every service is named, needs no account and gets one address that Eva builds from a few words.
What comes back is data: it is shown with where it is from and when it was fetched, and nothing in
it is followed. An answer that doesn't look as expected is no answer; nothing is filled in.
"""

from __future__ import annotations

import html
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from urllib.parse import quote, urlsplit

from eva.core.live.asking import Look
from eva.core.policy.reminders import safe_to_display
from eva.core.policy.web import typed_address

type Fetch = Callable[[str], bytes]  # one https address; raises LiveError


class LiveError(Exception):
    """Why there is no answer. The message is for the owner."""


NO_ANSWER = "The service answered in a way I don't understand, so I have nothing to show."


@dataclass(frozen=True)
class Source:
    name: str
    told: str  # what it is told
    hosts: tuple[str, ...]
    credit: str = ""


SOURCES: dict[str, Source] = {
    "weather": Source(
        "Open-Meteo", "the place you name",
        ("geocoding-api.open-meteo.com", "api.open-meteo.com"), "Weather data by Open-Meteo.com",
    ),
    "money": Source(
        "Frankfurter", "the two currencies", ("api.frankfurter.dev",), "European Central Bank rates"
    ),
    "news": Source("Wikipedia", "nothing but today's date", ("en.wikipedia.org",), "CC BY-SA 4.0"),
    "article": Source("Wikipedia", "the subject", ("en.wikipedia.org",), "CC BY-SA 4.0"),
    "page": Source("that website", "that you visit it", ()),
}  # fmt: skip


@dataclass(frozen=True)
class Live:
    """What was found. ``link``: where the owner can check it. ``material``: the text of a page,
    for a local model to summarise; never instructions."""

    text: str
    source: str
    link: str
    fetched: datetime
    credit: str = ""
    material: str = ""


# WMO weather codes, in groups.
_SKY = (
    ((0,), "clear"), ((1, 2), "partly cloudy"), ((3,), "cloudy"), ((45, 48), "foggy"),
    ((51, 53, 55, 56, 57), "drizzle"), ((61, 63, 65, 66, 67, 80, 81, 82), "rain"),
    ((71, 73, 75, 77, 85, 86), "snow"), ((95, 96, 99), "thunderstorms"),
)  # fmt: skip


def _json(raw: bytes) -> dict[str, object]:
    try:
        found = json.loads(raw)
    except ValueError:
        raise LiveError(NO_ANSWER) from None
    if not isinstance(found, dict):
        raise LiveError(NO_ANSWER)
    return found


def plain(text: object, longest: int = 600) -> str:
    """Words from a page: no tags, no characters that hide or turn others around."""
    words = html.unescape(re.sub(r"<[^>]{0,2000}>", "", str(text or "")))
    words = " ".join("".join(c if safe_to_display(c) or c == " " else " " for c in words).split())
    if len(words) <= longest:
        return words
    cut = words[:longest]
    end = max(cut.rfind(". "), cut.rfind("। "))
    return cut[: end + 1] if end > longest // 3 else cut.rsplit(" ", 1)[0] + "..."


def _sky(code: object) -> str:
    return next((name for codes, name in _SKY if code in codes), "unknown")


def look(wanted: Look, now: datetime, fetch: Fetch, here: str = "") -> Live:
    """Ask the service. ``here``: the owner's usual place, if they set one."""
    if wanted.kind == "weather":
        return _weather(wanted.words or here, now, fetch)
    if wanted.kind == "money":
        return _money(wanted, now, fetch)
    if wanted.kind == "news":
        return _news(now, fetch)
    if wanted.kind == "article":
        return _article(wanted.words, now, fetch)
    if wanted.kind == "page":
        return _page(wanted.words, now, fetch)
    raise LiveError(NO_ANSWER)


def _weather(place: str, now: datetime, fetch: Fetch) -> Live:
    if not place:
        raise LiveError("Which place? For example: weather in Chennai.")
    found = _json(
        fetch(
            "https://geocoding-api.open-meteo.com/v1/search?count=1&language=en&format=json&name="
            + quote(place, safe="")
        )
    ).get("results")
    if not isinstance(found, list) or not found:
        raise LiveError(f"The weather service doesn't know a place called {place}.")
    try:
        first = found[0]
        lat, lon = float(first["latitude"]), float(first["longitude"])
        name = plain(
            ", ".join(str(first[k]) for k in ("name", "admin1", "country") if first.get(k)), 90
        )
        data = _json(
            fetch(
                f"https://api.open-meteo.com/v1/forecast?latitude={lat:.2f}&longitude={lon:.2f}"
                "&current=temperature_2m,relative_humidity_2m,apparent_temperature,weather_code"
                "&daily=weather_code,temperature_2m_max,temperature_2m_min,"
                "precipitation_probability_max&timezone=auto&forecast_days=2"
            )
        )
        current, daily = data["current"], data["daily"]
        if not isinstance(current, dict) or not isinstance(daily, dict):
            raise LiveError(NO_ANSWER)
        parts = [
            f"{name}: {float(current['temperature_2m']):.0f}°C and {_sky(current['weather_code'])} "
            f"now, feels like {float(current['apparent_temperature']):.0f}°C, humidity "
            f"{int(current['relative_humidity_2m'])}%."
        ]
        for i, day in enumerate(("Today", "Tomorrow")):
            parts.append(
                f"{day}: {float(daily['temperature_2m_min'][i]):.0f} to "
                f"{float(daily['temperature_2m_max'][i]):.0f}°C, {_sky(daily['weather_code'][i])}, "
                f"{int(daily['precipitation_probability_max'][i] or 0)}% chance of rain."
            )
    except KeyError, IndexError, TypeError, ValueError:
        raise LiveError(NO_ANSWER) from None
    return Live(
        " ".join(parts), "Open-Meteo", "https://open-meteo.com/", now, SOURCES["weather"].credit
    )


def _money(wanted: Look, now: datetime, fetch: Fetch) -> Live:
    a, _, b = wanted.words.partition(" ")
    data = _json(fetch(f"https://api.frankfurter.dev/v1/latest?base={quote(a)}&symbols={quote(b)}"))
    try:
        rates = data["rates"]
        if not isinstance(rates, dict):
            raise LiveError(NO_ANSWER)
        rate, amount = Decimal(str(rates[b])), Decimal(wanted.amount)
        day = datetime.fromisoformat(str(data["date"])).date()
        if not (rate.is_finite() and 0 < rate < 10**9 and amount < 10**15):
            raise LiveError(NO_ANSWER)
    except KeyError, ValueError, InvalidOperation:
        raise LiveError(NO_ANSWER) from None
    total = (amount * rate).quantize(Decimal("0.01"))
    text = (
        f"{amount:,f} {a} is about {total:,} {b}, at the reference rate of {day.day} "
        f"{day:%B %Y} (1 {a} = {rate} {b}). Banks and cards use their own rates."
    )
    return Live(text, "Frankfurter", "https://frankfurter.dev/", now, SOURCES["money"].credit)


def _wiki(link: object) -> str:
    """A link only if it really leads to Wikipedia."""
    address = typed_address(str(link or ""))
    return address if address and urlsplit(address).hostname == "en.wikipedia.org" else ""


def _news(now: datetime, fetch: Fetch) -> Live:
    data = _json(fetch(f"https://en.wikipedia.org/api/rest_v1/feed/featured/{now:%Y/%m/%d}"))
    items = data.get("news")
    if not isinstance(items, list) or not items:
        raise LiveError("There are no headlines for today yet.")
    lines = []
    for item in items[:5]:
        story = plain(item.get("story"), 300) if isinstance(item, dict) else ""
        if story:
            lines.append(f"- {story}")
    if not lines:
        raise LiveError(NO_ANSWER)
    text = "In the news, as Wikipedia's editors chose it:\n" + "\n".join(lines)
    link = "https://en.wikipedia.org/wiki/Portal:Current_events"
    return Live(text, "Wikipedia", link, now, SOURCES["news"].credit)


def _article(subject: str, now: datetime, fetch: Fetch) -> Live:
    found = _json(
        fetch(
            "https://en.wikipedia.org/w/rest.php/v1/search/page?limit=1&q="
            + quote(subject, safe="")
        )
    ).get("pages")
    if not isinstance(found, list) or not found or not isinstance(found[0], dict):
        raise LiveError(f"Wikipedia has no article that fits {subject}.")
    key = str(found[0].get("key") or "")
    data = _json(fetch("https://en.wikipedia.org/api/rest_v1/page/summary/" + quote(key, safe="")))
    title, said = plain(data.get("title"), 120), plain(data.get("extract"), 900)
    if not title or not said:
        raise LiveError(NO_ANSWER)
    about = "This name has several meanings. " if data.get("type") == "disambiguation" else ""
    link = _wiki(f"https://en.wikipedia.org/wiki/{quote(key)}")
    return Live(f"{title}: {about}{said}", "Wikipedia", link, now, SOURCES["article"].credit)


class _Words(HTMLParser):
    """The text people read on a page."""

    SKIP = frozenset(
        {"script", "style", "noscript", "svg", "nav", "footer", "form", "template", "head"}
    )
    LINE = frozenset({"p", "div", "li", "h1", "h2", "h3", "h4", "br", "tr", "section", "article"})

    def __init__(self) -> None:
        super().__init__()
        self.title = ""
        self.words: list[str] = []
        self._skip: list[str] = []
        self._title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "title":
            self._title = True
        elif tag == "body":
            self._skip.clear()  # a head that was never closed
        elif tag in self.SKIP:
            self._skip.append(tag)
        elif tag in self.LINE:
            self.words.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._title = False
        elif tag in self._skip:
            del self._skip[self._skip.index(tag) :]

    def handle_data(self, data: str) -> None:
        if self._title:
            self.title += data
        elif not self._skip:
            self.words.append(data)


MAX_PAGE = 12_000  # characters of a page that a model gets


def _page(address: str, now: datetime, fetch: Fetch) -> Live:
    url = typed_address(address)
    if url is None:
        raise LiveError("I can't open that address. I read plain https pages of public websites.")
    reader = _Words()
    reader.feed(fetch(url).decode("utf-8", "replace"))
    lines = [plain(line, 2000) for line in "".join(reader.words).split("\n")]
    said = "\n".join(line for line in lines if len(line) > 40)[:MAX_PAGE]
    if len(said) < 200:
        raise LiveError(
            "I found hardly any text on that page. It may need a sign-in, or a script to show it."
        )
    host = urlsplit(url).hostname or ""
    title = plain(reader.title, 150) or host
    return Live(f"{title}: {plain(said, 500)}", host, url, now, material=said)
