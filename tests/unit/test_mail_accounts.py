"""How a mail account would be connected. Nothing here reaches a service."""

from __future__ import annotations

import base64
import hashlib
from email import message_from_bytes, policy
from urllib.parse import parse_qs, urlsplit

import pytest

from eva.core.mail.accounts import (
    GMAIL,
    OUTLOOK,
    DraftAccount,
    Mail,
    MailProblem,
    Service,
    SignIn,
    mail_accounts,
)

CLIENT = "made-up-client-0001"
MAIL = Mail(("priya@example.com",), "பயணம்", "Hi,\nsee you.")


def test_without_a_registration_it_says_what_is_missing() -> None:
    with pytest.raises(MailProblem, match="registered with Google"):
        SignIn(GMAIL, "", 5000)


@pytest.mark.parametrize("service", mail_accounts())
def test_the_page_asks_for_drafts_only_and_proves_who_asked(service: Service) -> None:
    attempt = SignIn(service, CLIENT, 5000)
    asked = {k: v[0] for k, v in parse_qs(urlsplit(attempt.page()).query).items()}
    assert "send" not in asked["scope"].casefold()
    assert asked["redirect_uri"] == "http://127.0.0.1:5000/"
    digest = hashlib.sha256(attempt.verifier.encode()).digest()
    assert asked["code_challenge"] == base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    assert attempt.verifier not in attempt.page() and attempt.verifier not in repr(attempt)
    assert attempt.exchange("c")["code_verifier"] == attempt.verifier
    assert attempt.state != SignIn(service, CLIENT, 5000).state


def test_only_the_answer_to_this_attempt_counts() -> None:
    attempt = SignIn(OUTLOOK, CLIENT, 5000)
    home = "http://127.0.0.1:5000/"
    assert attempt.code(f"{home}?code=abc&state={attempt.state}") == "abc"
    for wrong in (
        f"{home}?code=abc&state=other", f"{home}?code=abc",
        f"{home}?error=access_denied&state={attempt.state}",
        f"{home}?code=a&code=b&state={attempt.state}",
        f"http://127.0.0.1:5001/?code=abc&state={attempt.state}",
        f"https://example.com/?code=abc&state={attempt.state}",
    ):  # fmt: skip
        with pytest.raises(MailProblem):
            attempt.code(wrong)


def test_a_draft_is_the_same_mail_for_both() -> None:
    sent = []
    for service in (GMAIL, OUTLOOK):
        DraftAccount(service, lambda url, body: sent.append((url, body)) or "https://x/").draft(
            MAIL
        )
    (gmail, first), (outlook, second) = sent
    assert gmail.endswith("/drafts") and "send" not in outlook.casefold()
    message = message_from_bytes(
        base64.urlsafe_b64decode(first["message"]["raw"]), policy=policy.default
    )
    assert message["To"] == "priya@example.com" and message["Subject"] == "பயணம்"
    assert message.get_content().strip() == MAIL.body
    assert second["body"]["content"] == MAIL.body and second["subject"] == "பயணம்"


def test_a_subject_cannot_add_a_field() -> None:
    sent = []
    account = DraftAccount(GMAIL, lambda _url, body: sent.append(body) or "")
    account.draft(Mail(("a@example.com",), "Hi\r\nBcc: b@example.com", "x"))
    assert message_from_bytes(base64.urlsafe_b64decode(sent[0]["message"]["raw"]))["Bcc"] is None
