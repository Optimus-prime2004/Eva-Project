"""Whether something may be looked up online now, and how the answer is told.

Off until the owner switches it on with Windows Hello. Then each question goes to one named service
and tells it only the words shown in the answer. Nothing goes out while Eva is paused or locked, in
Private mode, in a temporary conversation or in a workspace, and never a secret or something from
the owner's contacts.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from urllib.parse import unquote_plus
from zoneinfo import ZoneInfo

from eva.core.ai.secrets import is_sensitive
from eva.core.live.asking import Look
from eva.core.live.sources import SOURCES, Live
from eva.core.people.contacts import Contact
from eva.core.policy.decisions import PolicyContext
from eva.core.policy.preview import clock_text

OFF = (
    "Looking things up online is off, so I asked nobody. You can switch it on under Settings, "
    'Online. Or say, for example, "search Google for weather in Chennai".'
)
PRIVATE = "Private mode is on, so I don't look anything up online."
IN_WORKSPACE = (
    "A workspace is open in this conversation, so I don't look anything up online. Close it first."
)
TEMPORARY = (
    "This is a temporary conversation, so nothing of it goes online. Start a normal one first."
)
PERSONAL = "That names something private, so I won't send it to a website."
LASTS = {
    "weather": timedelta(minutes=15), "news": timedelta(minutes=30), "money": timedelta(hours=6),
    "article": timedelta(hours=24), "page": timedelta(0),
}  # fmt: skip
KEPT = 40


@dataclass(frozen=True)
class Told:
    text: str
    label: str
    link: str
    material: str = ""


class LiveService:
    def __init__(
        self,
        allowed: Callable[[], bool],
        private: Callable[[], bool],
        contacts: Callable[[], list[Contact]],
        place: Callable[[], str] = lambda: "",
    ) -> None:
        self._allowed, self._private, self._contacts = allowed, private, contacts
        self._place = place
        self._kept: dict[Look, Live] = {}

    def complete(self, wanted: Look) -> Look | None:
        """With the owner's usual place, if a question about the weather names none. None: there is
        none to use."""
        if wanted.kind != "weather" or wanted.words:
            return wanted
        place = self._place()
        return replace(wanted, words=place) if place else None

    def refusal(self, wanted: Look, *, in_workspace: bool, temporary: bool = False) -> str:
        """Why it isn't looked up, or "". Asked again before the answer is shown."""
        if not self._allowed():
            return OFF
        if self._private():
            return PRIVATE
        if in_workspace:
            return IN_WORKSPACE
        if temporary:
            return TEMPORARY
        if wanted.words and wanted.kind != "money" and self._personal(wanted.words):
            return PERSONAL
        return ""

    def _personal(self, words: str) -> bool:
        words = unquote_plus(words)  # an address can spell a name as "ravi%20kumar"
        if is_sensitive(words) or re.search(r"[^\s@]+@[^\s@]+\.\w|(?:\d[\s-]?){8,}", words):
            return True
        low = f" {' '.join(re.findall(r'[^\W_]+', words.casefold()))} "
        for contact in self._contacts():
            for name in (contact.name, *contact.aliases):
                plain = " ".join(re.findall(r"[^\W_]+", name.casefold()))
                # One common word, like "Rose", is no reason: a whole name is.
                turned = " ".join(reversed(plain.split()))  # "Kumar, Ravi"
                if " " in plain and (f" {plain} " in low or f" {turned} " in low):
                    return True
        return False

    def kept(self, wanted: Look, now: datetime) -> Live | None:
        found = self._kept.get(wanted)
        fresh = found is not None and timedelta(0) <= now - found.fetched < LASTS[wanted.kind]
        return found if fresh else None

    def keep(self, wanted: Look, found: Live) -> None:
        if LASTS[wanted.kind]:
            self._kept[wanted] = found
            while len(self._kept) > KEPT:
                self._kept.pop(next(iter(self._kept)))

    def forget(self) -> None:
        self._kept.clear()

    @staticmethod
    def told(found: Live, ctx: PolicyContext) -> Told:
        local = found.fetched.astimezone(ZoneInfo(ctx.zone))
        old = ctx.now - found.fetched >= timedelta(minutes=1)
        how = (
            f"Looked up earlier, at {clock_text(local)}," if old else f"Live, {clock_text(local)},"
        )
        credit = f" {found.credit}." if found.credit else ""
        return Told(found.text, f"{how} from {found.source}.{credit}", found.link, found.material)


def told_text() -> tuple[tuple[str, str, str], ...]:
    """For the settings: what each thing asks, and what it tells them."""
    names = {
        "weather": "Weather", "money": "Exchange rates", "news": "Headlines",
        "article": "Wikipedia articles", "page": "Reading a page you name",
    }  # fmt: skip
    return tuple((name, SOURCES[kind].name, SOURCES[kind].told) for kind, name in names.items())
