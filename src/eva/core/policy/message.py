"""Validation and preview for message.open_chat v1 and mail.compose v1.

Neither sends anything. The first opens WhatsApp's own "click to chat" page for one number with the
text filled in, the second the owner's mail program with a new mail; the owner reads it there and
presses Send. Eva has no way to press it, and WhatsApp's terms allow no program to do so for a
personal account.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from urllib.parse import quote

from eva.core.ai.secrets import is_sensitive
from eva.core.domain.models import JsonValue, Preview
from eva.core.policy.apps import valid_program
from eva.core.policy.decisions import Deny, Offer, PolicyContext
from eva.core.policy.preview import ORIGIN_LABELS
from eva.core.policy.reminders import safe_to_display

MAX_MESSAGE = 1000
MAX_SUBJECT = 150
MAX_PEOPLE = 10
MAX_MAIL_ADDRESS = 2000  # characters Windows passes to a mail program
MAX_CHAT_ADDRESS = 6000  # about 650 Tamil letters: each is nine characters in a link
_NUMBER = re.compile(r"\+[1-9]\d{7,14}")
_EMAIL = re.compile(r"[A-Za-z0-9._%+'-]{1,64}@(?:[A-Za-z0-9-]{1,63}\.)+[A-Za-z]{2,24}")
_SECRET = Deny(
    "secret", "That looks like it has a password, a key or a card number in it, so I won't pass it "
    "on. Take it out first."
)  # fmt: skip


def chat_address(number: str, text: str) -> str | None:
    """WhatsApp's documented link to a chat. None: not a number it could take."""
    if not _NUMBER.fullmatch(number):
        return None
    return f"https://wa.me/{number[1:]}?text={quote(text, safe='')}"


def is_chat_address(url: str) -> bool:
    """Exactly what ``chat_address`` makes: one number, one text and nothing else."""
    form = r"https://wa\.me/[1-9]\d{7,14}\?text=(?:[A-Za-z0-9_.~-]|%[0-9A-F]{2})*"
    return len(url) <= MAX_CHAT_ADDRESS and re.fullmatch(form, url) is not None


def mail_address(to: list[str], subject: str, body: str) -> str | None:
    """A mailto link with these three things and no other field. None: it can't be one."""
    if not to or len(to) > MAX_PEOPLE or not all(_EMAIL.fullmatch(a) for a in to):
        return None
    first, *others = (quote(a, safe="@") for a in to)
    more = "".join(f"to={a}&" for a in others)
    lines = body.replace("\r\n", "\n").replace("\n", "\r\n")
    return f"mailto:{first}?{more}subject={quote(subject, safe='')}&body={quote(lines, safe='')}"


def number_text(number: str) -> str:
    """Easier to compare: +91 98765 43210."""
    if number.startswith("+91") and len(number) == 13:
        return f"+91 {number[3:8]} {number[8:]}"
    return number


def _shown(text: str, longest: int) -> bool:
    """Every line of it can be shown as it is, so what is approved is what is passed on."""
    return len(text) <= longest and all(
        not line or safe_to_display(line) for line in text.split("\n")
    )


def validate_chat(params: Mapping[str, JsonValue], ctx: PolicyContext) -> Offer | Deny:
    keys = ("contact", "number", "text", "url", "browser", "program")
    values = [params.get(k) for k in keys]
    if set(params) != set(keys) or not all(isinstance(v, str) for v in values):
        return _bad()
    contact, number, text, url, browser, program = (str(v) for v in values)
    if not text.strip():
        return Deny("invalid_params", "The message is empty.")
    if len(text) > MAX_MESSAGE:
        return Deny("invalid_params", f"Keep the message under {MAX_MESSAGE} characters.")
    if url == chat_address(number, text) and len(url) > MAX_CHAT_ADDRESS:
        return Deny(
            "invalid_params",
            "That message is too long to pass on to WhatsApp in one piece. Shorten it, or send it "
            "in two parts.",
        )
    if (
        url != chat_address(number, text)
        or not _shown(text, MAX_MESSAGE)
        or not (0 < len(contact) <= 80 and safe_to_display(contact))
        or not (0 < len(browser) <= 60 and safe_to_display(browser))
        or not valid_program(program)
        or program.startswith("store:")
    ):
        return _bad()
    if is_sensitive(text):
        return _SECRET
    rows = (
        ("To", contact),
        ("Number", number_text(number)),
        ("Message", text),
        (
            "What happens",
            f"Opens this chat on WhatsApp's page in {browser}, with the message filled in",
        ),
        ("Not done", "Eva doesn't send it. You read it in WhatsApp and press Send yourself"),
        ("Leaves this PC", "The number and the message, with WhatsApp"),
        ("Cost", "None"),
        ("Requested from", ORIGIN_LABELS[ctx.origin]),
    )  # fmt: skip
    title = f"Open a WhatsApp chat with {contact}?"
    clean: dict[str, JsonValue] = dict(zip(keys, map(str, values), strict=True))
    return Offer("message.open_chat", 1, clean, Preview(title=title, rows=rows), "WhatsApp")


def validate_mail(params: Mapping[str, JsonValue], ctx: PolicyContext) -> Offer | Deny:
    to, subject, body, url, files = (
        params.get(k) for k in ("to", "subject", "body", "url", "files")
    )
    if (
        set(params) != {"to", "subject", "body", "url", "files"}
        or not isinstance(to, list) or not isinstance(files, list)
        or not (isinstance(subject, str) and isinstance(body, str) and isinstance(url, str))
    ):  # fmt: skip
        return _bad()
    people, names = [str(a) for a in to], [str(f) for f in files]
    if url != mail_address(people, subject, body) or "\n" in subject:
        return _bad()
    if not _shown(subject, MAX_SUBJECT) or not _shown(body, MAX_MAIL_ADDRESS):
        return _bad()
    if len(url) > MAX_MAIL_ADDRESS:
        return Deny(
            "too_long", "This mail is too long for Windows to hand over. Copy the text instead, or "
            "shorten it."
        )  # fmt: skip
    if len(names) > 10 or not all(0 < len(n) <= 200 and safe_to_display(n) for n in names):
        return _bad()
    if is_sensitive(f"{subject}\n{body}"):
        return _SECRET
    rows = [
        ("To", ", ".join(people)),
        ("Subject", subject or "(none)"),
        ("Text", body or "(empty)"),
    ]
    if names:
        rows.append(("Attach yourself", ", ".join(names)))
    rows += [
        ("What happens", "Opens a new mail in your usual mail program, filled in like this"),
        ("Not done", "Eva doesn't send it and can't add files. You check it and press Send"),
        ("Leaves this PC", "Nothing until you send it. Your mail program may save a draft online"),
        ("Cost", "None"),
        ("Requested from", ORIGIN_LABELS[ctx.origin]),
    ]
    shown: list[JsonValue] = [*people]
    attached: list[JsonValue] = [*names]
    clean: dict[str, JsonValue] = {
        "to": shown, "subject": subject, "body": body, "url": url, "files": attached,
    }  # fmt: skip
    title = f"Open a new mail to {people[0]}{' and others' if len(people) > 1 else ''}?"
    return Offer("mail.compose", 1, clean, Preview(title=title, rows=tuple(rows)), "Mail program")


def _bad() -> Deny:
    return Deny("invalid_params", "That isn't a message Eva can prepare.")
