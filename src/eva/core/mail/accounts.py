"""How Eva would put a draft into a Gmail or Outlook account.

Not connected to anything: each service wants Eva to be registered with it first, which only the
owner can do, and nothing here opens a connection. What is settled is what may be asked for and how
an answer is checked, so that it can't be widened later by accident:

* The narrowest right each service has for writing drafts. Google's (gmail.compose) also allows
  sending; Microsoft's (Mail.ReadWrite) doesn't. Eva has nothing here that could send.
* The owner signs in on the service's own page in their browser. Eva never sees the password.
* PKCE (RFC 7636) and a one-time ``state``: a code that wasn't asked for here, or was caught by
  another program, is worth nothing.
* The answer comes back to this PC only, on 127.0.0.1.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from email.message import EmailMessage
from typing import Protocol
from urllib.parse import parse_qs, urlencode, urlsplit

from eva.core.domain.models import JsonValue


class MailProblem(ValueError):  # noqa: N818
    """Why it can't be done, for the owner."""


@dataclass(frozen=True)
class Mail:
    to: tuple[str, ...]
    subject: str
    body: str


@dataclass(frozen=True)
class Service:
    id: str
    name: str
    sign_in: str
    exchange: str
    drafts: str
    scope: str
    missing: str
    more: tuple[tuple[str, str], ...] = ()


class MailProvider(Protocol):
    """What a connected account would offer. There is no way to send."""

    @property
    def service(self) -> Service: ...
    def draft(self, mail: Mail) -> str:
        """Save it as a draft; an address where the owner can read it."""


GMAIL = Service(
    "gmail",
    "Gmail",
    "https://accounts.google.com/o/oauth2/v2/auth",
    "https://oauth2.googleapis.com/token",
    "https://gmail.googleapis.com/gmail/v1/users/me/drafts",
    "https://www.googleapis.com/auth/gmail.compose",
    "Eva has to be registered with Google first. For other people to use it, Google also has to "
    "check it.",
    (("access_type", "offline"), ("prompt", "consent")),
)
OUTLOOK = Service(
    "outlook",
    "Outlook",
    "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
    "https://login.microsoftonline.com/common/oauth2/v2.0/token",
    "https://graph.microsoft.com/v1.0/me/messages",
    "offline_access Mail.ReadWrite",
    "Eva has to be registered with Microsoft first.",
)


def mail_accounts() -> tuple[Service, ...]:
    return GMAIL, OUTLOOK


def _random() -> str:
    return secrets.token_urlsafe(48)


@dataclass(frozen=True)
class SignIn:
    """One attempt to connect an account."""

    service: Service
    client_id: str
    port: int
    verifier: str = field(default_factory=_random, repr=False)
    state: str = field(default_factory=_random, repr=False)

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[\w.~-]{8,200}", self.client_id):
            raise MailProblem(f"{self.service.name} isn't available yet. {self.service.missing}")

    @property
    def back_to(self) -> str:
        return f"http://127.0.0.1:{self.port}/"

    def page(self) -> str:
        """The service's own sign-in page, for the owner's browser."""
        digest = hashlib.sha256(self.verifier.encode()).digest()
        return f"{self.service.sign_in}?" + urlencode(
            {
                "client_id": self.client_id,
                "redirect_uri": self.back_to,
                "response_type": "code",
                "scope": self.service.scope,
                "state": self.state,
                "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode(),
                "code_challenge_method": "S256",
                **dict(self.service.more),
            }
        )

    def code(self, came_back: str) -> str:
        """The one-time code in the address the browser was sent back to."""
        parts = urlsplit(came_back)
        if f"{parts.scheme}://{parts.netloc}/" != self.back_to:
            raise MailProblem("That answer didn't come back to Eva.")
        said = parse_qs(parts.query)
        state, code = said.get("state", []), said.get("code", [])
        if len(state) != 1 or not hmac.compare_digest(state[0].encode(), self.state.encode()):
            raise MailProblem("That answer wasn't for this sign-in, so I didn't use it.")
        if "error" in said or len(code) != 1:
            raise MailProblem("The account wasn't connected.")
        return code[0]

    def exchange(self, code: str) -> dict[str, str]:
        """What the service gets for its answer. No password and no secret of Eva is in it."""
        return {
            "client_id": self.client_id, "code": code, "code_verifier": self.verifier,
            "grant_type": "authorization_code", "redirect_uri": self.back_to,
        }  # fmt: skip


def draft_for(service: Service, mail: Mail) -> JsonValue:
    """The draft as the service wants it."""
    if service.id == GMAIL.id:
        message = EmailMessage()
        message["To"] = ", ".join(mail.to)
        message["Subject"] = " ".join(mail.subject.split())
        message.set_content(mail.body)
        return {"message": {"raw": base64.urlsafe_b64encode(message.as_bytes()).decode()}}
    people: list[JsonValue] = [{"emailAddress": {"address": a}} for a in mail.to]
    return {
        "subject": mail.subject, "toRecipients": people,
        "body": {"contentType": "text", "content": mail.body},
    }  # fmt: skip


type Post = Callable[[str, JsonValue], str]  # an address and what it gets; the draft's own address


@dataclass(frozen=True)
class DraftAccount:
    """A connected account, over whatever carries the request. Tests use a made-up one."""

    service: Service
    post: Post

    def draft(self, mail: Mail) -> str:
        return self.post(self.service.drafts, draft_for(self.service, mail))
