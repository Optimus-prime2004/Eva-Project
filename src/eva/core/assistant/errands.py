"""Requests that take a question or two: a message to somebody, a mail.

Nothing here sends anything. Once it is clear who is meant and what it says, the exact message is
put to the owner for approval, and what is approved is opened in WhatsApp or the mail program for
the owner to send.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import replace

from eva.core.ai.intents import Intent, recognise
from eva.core.assistant.booking import (
    AGAIN,
    Trip,
    described,
    filled,
    next_question,
    too_late,
    where,
)
from eva.core.assistant.conversation import CommandService, Compose, Turn
from eva.core.assistant.phrases import in_one_script
from eva.core.assistant.sending import Send
from eva.core.domain.models import ActionProposal, JsonValue, Origin
from eva.core.people.contacts import Contact, ContactError, ContactService, email, look_up, phone
from eva.core.policy.decisions import PolicyContext
from eva.core.policy.message import chat_address, mail_address
from eva.core.services.apps import App, AppService
from eva.core.services.controls import LockedError
from eva.core.services.pc import PcService

PRIVATE = (
    "Private mode is on, so I don't use or name your contacts. Say the number or the address "
    "itself, or switch Private mode off first."
)
SETUP_FOR_CONTACTS = "Set up Windows Hello first. Then I can use your contacts."
NO_CALLS = (
    "I can't make calls: WhatsApp lets no program call for a personal account, and Eva has no "
    "phone line. Nothing was done."
)
NOT_AVAILABLE_LABEL = "Not available yet"


BOOKS_NOTHING = (
    "I haven't booked anything, and I don't know prices or free seats. You choose, sign in and pay "
    "on the site yourself."
)


_AN_ANSWER = (Intent.CONVERSATION, Intent.BOOKING)


class Errands:
    def __init__(
        self, commands: CommandService, contacts: ContactService, apps: AppService,
        country: Callable[[], str], pc: PcService, context: Callable[[], PolicyContext],
        private: Callable[[], bool],
    ) -> None:  # fmt: skip
        self._commands, self._contacts, self._apps = commands, contacts, apps
        self._country, self._pc, self._context = country, pc, context
        self._private = private

    # -- a trip, a room, a film -------------------------------------------------------------------

    def book(self, trip: Trip, origin: Origin, *, doubtful: bool = False) -> Turn:
        """Ask for what is missing, then offer to open the site it can be booked on."""
        ctx = self._context()
        late = too_late(trip, ctx.now, ctx.zone)
        if late:
            trip = replace(trip, on=None)
        if (missing := next_question(trip)) is not None:
            field, question = missing

            def take(answer: str) -> Turn | None:
                meant = recognise(in_one_script(answer))
                if meant is Intent.REMINDER or (field != "title" and meant not in _AN_ANSWER):
                    return None  # another request, not the answer
                now = self._context()
                more = filled(trip, field, answer, now.now, now.zone)
                if more is AGAIN:
                    return self._commands.ask_open(f"As a number, please. {question}", take, no)
                return None if more is None else self.book(more, origin, doubtful=doubtful)

            def no() -> Turn | None:
                if field != "wishes":
                    return None
                return self.book(replace(trip, wishes=""), origin, doubtful=doubtful)

            asked = f"That day has passed. {question}" if late else question
            return self._commands.ask_open(asked, take, no)
        site, words = where(trip)
        browser = self._browser()
        head = f"{described(trip)}.\n\n{BOOKS_NOTHING}"
        if browser is None:
            return Turn(f"{head} I can't find a web browser on this PC to open the site with.")
        page = self._pc.page(site, words, browser)
        turn = self._commands.propose(page, origin, doubtful=doubtful)
        return replace(turn, reply_text=f"{head}\n\n{turn.reply_text}")

    # -- who --------------------------------------------------------------------------------------

    def whom(self, how: str, origin: Origin, *, doubtful: bool = False) -> Turn:
        """A message or a mail was asked for, but not in words that say who it is for."""

        def take(answer: str) -> Turn | None:
            who = answer.strip(" .!")
            if not who or "?" in who or len(who.split()) > 4:
                return None  # something else
            return self.send(Send(how, who), origin, doubtful=doubtful) or Turn(unknown_person(who))

        return self._commands.ask_open(
            f"Who is the {'mail' if how == 'email' else 'message'} for?", take
        )

    def send(self, wanted: Send, origin: Origin, *, doubtful: bool = False) -> Turn | None:
        """None: nobody the owner knows is called that."""
        direct = self._direct(wanted)
        if direct is None and self._private():
            if wanted.how == "call":
                return Turn(NO_CALLS, NOT_AVAILABLE_LABEL)
            return None if wanted.only_if_known else Turn(PRIVATE)
        if direct is not None and wanted.how != "call":
            return self._to(direct, wanted, origin, doubtful)
        try:
            found = self._contacts.find(wanted.who)
        except LockedError:
            if wanted.how == "call":
                return Turn(NO_CALLS)
            return None if wanted.only_if_known else Turn(SETUP_FOR_CONTACTS)
        if wanted.only_if_known and direct is None and not (found.sure or found.named):
            return None
        if wanted.how == "call":
            return Turn(self._no_call(found.only), NOT_AVAILABLE_LABEL)
        if (only := found.only) is not None:
            return self._to(only, wanted, origin, doubtful)
        if not found.all:
            return None
        if len(found.all) == 1:
            one = found.all[0]
            return self._commands.ask_first(
                f"Did you mean {one.name}? Say yes or no.",
                lambda: self._to(one, wanted, origin, doubtful),
            )
        names = [c.name for c in found.all]

        def which(answer: str) -> Turn | None:
            chosen = look_up(answer, found.all)
            picked = chosen.only or (chosen.like[0] if len(chosen.like) == 1 else None)
            return None if picked is None else self._to(picked, wanted, origin, doubtful)

        return self._commands.ask_open(f"Which one do you mean: {_either(names)}?", which)

    def _direct(self, wanted: Send) -> Contact | None:
        """A number or an address that was typed out instead of a name."""
        try:
            if wanted.how == "email":
                many = tuple(email(a) for a in re.split(r"\s*(?:,|&|\band\b)\s*", wanted.who))
                return Contact(", ".join(many), emails=many)
            number = phone(wanted.who, self._country())
            return Contact(number, phones=(("phone", number),))
        except ContactError:
            return None

    @staticmethod
    def _no_call(contact: Contact | None) -> str:
        if contact is None or not contact.phones:
            return NO_CALLS
        return f"{NO_CALLS} You find the number of {contact.name} on the Contacts page."

    # -- to where --------------------------------------------------------------------------------

    def _to(self, contact: Contact, wanted: Send, origin: Origin, doubtful: bool) -> Turn:
        mail = wanted.how == "email"
        if mail and len(contact.emails) > 1 and contact.name == ", ".join(contact.emails):
            return self._says(contact.name, contact.name, wanted, origin, doubtful)  # to them all
        ways = [("", a) for a in contact.emails] if mail else list(contact.phones)
        if not ways:
            what = "an email address" if mail else "a phone number"
            return Turn(f"I don't have {what} for {contact.name}. Add it on the Contacts page.")
        mobiles = [w for w in ways if w[0] == "mobile"]
        if len(ways) > 1 and len(mobiles) != 1:

            def which(answer: str) -> Turn | None:
                said = answer.casefold().strip(" .!")
                digits = "".join(c for c in said if c.isdigit())
                fits = [
                    w for w in ways
                    if (w[0] and w[0] in said) or said == w[1].casefold()
                    or (len(digits) >= 3 and w[1].endswith(digits))
                ]  # fmt: skip
                if len(fits) != 1:
                    return None
                return self._says(contact.name, fits[0][1], wanted, origin, doubtful)

            shown = [f"{label} {value}".strip() for label, value in ways]
            return self._commands.ask_open(f"Which one: {_either(shown)}?", which)
        to = (mobiles or ways)[0][1]
        return self._says(contact.name, to, wanted, origin, doubtful)

    # -- what it says ----------------------------------------------------------------------------

    def _says(self, name: str, to: str, wanted: Send, origin: Origin, doubtful: bool) -> Turn:
        if wanted.how == "email":
            subject = wanted.words[:1].upper() + wanted.words[1:]
            draft = Compose("email", name, to, subject)

            def written(text: str) -> Turn:
                return self.mail(
                    to.split(", "), subject, _sentence(text), origin, doubtful=doubtful
                )

            about = f" about {wanted.words}" if wanted.words else ""
            asked = self._commands.ask_open(f"What should the mail to {name}{about} say?", written)
            return replace(asked, compose=draft)
        if wanted.words:
            return self.chat(name, to, _sentence(wanted.words), origin, doubtful=doubtful)
        asked = self._commands.ask_open(
            f"What should the message to {name} say?",
            lambda text: self.chat(name, to, _sentence(text), origin, doubtful=doubtful),
        )
        return replace(asked, compose=Compose("whatsapp", name, to))

    # -- the exact request -----------------------------------------------------------------------

    def chat(
        self, name: str, number: str, text: str, origin: Origin = Origin.LOCAL_UI, *,
        doubtful: bool = False,
    ) -> Turn:  # fmt: skip
        browser = self._browser()
        if browser is None:
            return Turn("I can't find a web browser on this PC to open WhatsApp with.")
        proposal = ActionProposal(
            "message.open_chat", 1,
            {"contact": name, "number": number, "text": text,
             "url": chat_address(number, text) or "", "browser": browser.name,
             "program": browser.program},
        )  # fmt: skip
        turn = self._commands.propose(proposal, origin, doubtful=doubtful)
        return replace(turn, compose=Compose("whatsapp", name, number, text=text))

    def mail(
        self, to: list[str], subject: str, body: str, origin: Origin = Origin.LOCAL_UI, *,
        files: tuple[str, ...] = (), doubtful: bool = False,
    ) -> Turn:  # fmt: skip
        people: list[JsonValue] = [*to]
        names: list[JsonValue] = [*files]
        proposal = ActionProposal(
            "mail.compose", 1,
            {"to": people, "subject": subject, "body": body,
             "url": mail_address(to, subject, body) or "", "files": names},
        )  # fmt: skip
        turn = self._commands.propose(proposal, origin, doubtful=doubtful)
        return replace(
            turn, compose=Compose("email", to[0] if to else "", ", ".join(to), subject, body)
        )

    def _browser(self) -> App | None:
        return self._apps.browser("")


def unknown_person(who: str) -> str:
    return (
        f"I don't have {who} in your contacts, so I haven't prepared anything. "
        "Add them on the Contacts page, then ask me again."
    )


def _either(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} or {names[-1]}"


def _sentence(text: str) -> str:
    text = text.strip()
    return text[:1].upper() + text[1:]
