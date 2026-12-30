"""Validation and preview for web.open v1: one page in the owner's browser.

Eva builds every address itself, from a site it knows and the owner's words, or from an address the
owner typed. The browser gets that one address and nothing else. What the site is told is in the
preview, because opening a page is the one thing here that leaves this PC.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import quote, urlsplit

from eva.core.ai.secrets import is_sensitive
from eva.core.domain.models import JsonValue, Preview
from eva.core.policy.apps import valid_program
from eva.core.policy.decisions import Deny, Offer, PolicyContext
from eva.core.policy.preview import ORIGIN_LABELS
from eva.core.policy.reminders import safe_to_display

ADDRESS = "address"  # the site of an address the owner typed
MAX_WORDS = 200
MAX_ADDRESS = 500


@dataclass(frozen=True)
class Site:
    name: str
    home: str
    search: str = ""  # with the words at the end


SITES: dict[str, Site] = {
    "google": Site("Google", "https://www.google.com/", "https://www.google.com/search?q="),
    "youtube": Site("YouTube", "https://www.youtube.com/",
                    "https://www.youtube.com/results?search_query="),
    "github": Site("GitHub", "https://github.com/", "https://github.com/search?q="),
    "stackoverflow": Site("Stack Overflow", "https://stackoverflow.com/",
                          "https://stackoverflow.com/search?q="),
    "wikipedia": Site("Wikipedia", "https://www.wikipedia.org/",
                      "https://en.wikipedia.org/w/index.php?search="),
    "maps": Site("Google Maps", "https://www.google.com/maps",
                 "https://www.google.com/maps/search/?api=1&query="),
    "flights": Site("Google Flights", "https://www.google.com/travel/flights",
                    "https://www.google.com/travel/flights?q="),
    "hotels": Site("Google Hotels", "https://www.google.com/travel/hotels",
                   "https://www.google.com/travel/search?q="),
    "irctc": Site("IRCTC", "https://www.irctc.co.in/nget/train-search"),
    "redbus": Site("redBus", "https://www.redbus.in/"),
    "bookmyshow": Site("BookMyShow", "https://in.bookmyshow.com/"),
    "gmail": Site("Gmail", "https://mail.google.com/"),
    "drive": Site("Google Drive", "https://drive.google.com/"),
    "python": Site("Python documentation", "https://docs.python.org/3/",
                   "https://docs.python.org/3/search.html?q="),
    "javascript": Site("MDN web documentation", "https://developer.mozilla.org/",
                       "https://developer.mozilla.org/en-US/search?q="),
    "typescript": Site("TypeScript documentation", "https://www.typescriptlang.org/docs/"),
    "react": Site("React documentation", "https://react.dev/"),
    "java": Site("Java documentation", "https://docs.oracle.com/en/java/"),
    "postgresql": Site("PostgreSQL documentation", "https://www.postgresql.org/docs/"),
    "git": Site("Git documentation", "https://git-scm.com/doc"),
}  # fmt: skip

_HOST = re.compile(r"(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}")
# Endings of files and of names inside a home network, not of public sites.
_NOT_PUBLIC = re.compile(
    r"\.(?:exe|txt|py|js|json|pdf|docx?|xlsx?|csv|zip|local|localhost|internal|lan|home|corp|test|"
    r"invalid|example|onion)$"
)


def typed_address(text: str) -> str | None:
    """A plain https address of a public site. None: Eva doesn't open that."""
    text = text.strip()
    if not text.isascii() or not text.isprintable() or len(text) > MAX_ADDRESS:
        return None
    if re.search(r"[\s\"'<>\\^`{|}]", text):
        return None
    if not re.match(r"[a-z][a-z0-9+.\-]*:", text, re.I):
        text = f"https://{text}"
    try:
        parts = urlsplit(text)
        port = parts.port
    except ValueError:
        return None
    host = (parts.hostname or "").lower()
    if parts.scheme.lower() not in ("https", "http") or port is not None or "@" in parts.netloc:
        return None
    # "xn--" hides letters that only look like the ones of a known site.
    if not _HOST.fullmatch(host) or _NOT_PUBLIC.search(host) or "xn--" in host:
        return None
    query = f"?{parts.query}" if parts.query else ""
    fragment = f"#{parts.fragment}" if parts.fragment else ""
    return f"https://{host}{parts.path or '/'}{query}{fragment}"


def address(site: str, words: str) -> str | None:
    if site == ADDRESS:
        return typed_address(words)
    known = SITES.get(site)
    if known is None or (words and not known.search):
        return None
    return known.search + quote(words, safe="") if words else known.home


def validate_web(params: Mapping[str, JsonValue], ctx: PolicyContext) -> Offer | Deny:
    keys = ("site", "words", "url", "browser", "program")
    values = [params.get(k) for k in keys]
    if set(params) != set(keys) or not all(isinstance(v, str) for v in values):
        return _bad()
    site, words, url, browser, program = (str(v) for v in values)
    if len(words) > MAX_WORDS and site != ADDRESS:
        return Deny("invalid_params", f"Keep the search under {MAX_WORDS} characters.")
    if (
        url != address(site, words)
        or (words and not safe_to_display(words))
        or not (0 < len(browser) <= 60 and safe_to_display(browser))
        or not valid_program(program)
        or program.startswith("store:")
    ):
        return _bad()
    if is_sensitive(words):
        return Deny(
            "secret", "That looks like a password, a key or a card number, so I won't send it to a "
            "website."
        )  # fmt: skip
    if site == ADDRESS:
        host = urlsplit(url).hostname or ""
        title, name, shared = f"Open {host}?", host, "The address below"
        steps = f"Opens this page in {browser}"
    elif words:
        name = SITES[site].name
        title, shared = f"Search {name}?", f"Your search words, with {name}"
        steps = f"1. Opens {browser}. 2. Searches {name} for these words"
    else:
        name = SITES[site].name
        title, shared = f"Open {name}?", "Nothing but the visit itself"
        steps = f"Opens this page in {browser}"
    rows = [("Website", name)]
    if words and site != ADDRESS:
        rows.append(("Search for", words))
    rows += [
        ("Address", url),
        ("Browser", browser),
        ("What happens", steps),
        ("Leaves this PC", shared),
        ("Not done", "No signing in, no clicking and no forms"),
        ("Cost", "None"),
        ("Requested from", ORIGIN_LABELS[ctx.origin]),
    ]
    clean: dict[str, JsonValue] = {
        "site": site, "words": words, "url": url, "browser": browser, "program": program,
    }  # fmt: skip
    return Offer("web.open", 1, clean, Preview(title=title, rows=tuple(rows)), name)


def _bad() -> Deny:
    return Deny("invalid_params", "That isn't a page Eva can open.")
