"""Finding secrets in text: so they are never remembered, and never reach a model from a file.

It errs on the side of finding too much. It can't find everything, and nothing in Eva relies on
it alone: files stay on this PC whatever it finds.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Secret:
    kind: str
    start: int
    end: int


# Every repeat below is bounded, or starts only where a run starts: a file made to be slow must not
# hold up the window, and with it Stop, Pause and Lock.
_NAME = (
    r"(?:pass(?:word|phrase|wd|code)|(?<![a-z])pass(?![a-z])|pwd|secret|token(?!s)|api[ _-]?key|"
    r"access[ _-]?key|private[ _-]?key|client[ _-]?(?:secret|key)|key-data|"
    r"auth(?:orization|(?![a-z]))|credentials?|connection[ _-]?string)"
)
_KEY = rf"{_NAME}[\w-]{{0,64}}[\"']?"
_TYPE = r"(?:str(?:ing)?|int|bool|bytes|any|none|null|true|false|varchar|optional|required)\b"
_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "private key",
        re.compile(
            r"-----BEGIN [A-Z ]{0,40}PRIVATE KEY-----.*?"
            r"(?:-----END [A-Z ]{0,40}PRIVATE KEY-----|\Z)",
            re.S,
        ),
    ),
    (
        "access key",
        re.compile(
            r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|\bgh[pousr]_[A-Za-z0-9]{30,}\b|"
            r"\bgithub_pat_\w{40,}\b|(?<![\w-])xox[abprs]-[\w-]{10,}|(?<![\w-])sk-[\w-]{20,}|"
            r"\bAIza[\w-]{35}\b|(?<![\w-])glpat-[\w-]{20,}|\b[rs]k_(?:live|test)_\w{16,}\b"
        ),
    ),
    ("sign-in token", re.compile(r"(?<![\w-])eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]*")),
    (
        "sign-in token",
        re.compile(
            r"(?i)\bauthorization[\"']?[ \t]{0,20}[:=][ \t]{0,20}[\"']?"
            r"(?P<value>[^\s\"'][^\r\n\"']{2,})"
        ),
    ),
    (
        "sign-in token",
        re.compile(r"(?i)\b(?:bearer|basic)[ \t]{1,20}(?P<value>(?=[^\s\"']*[\d=])[\w.~+/=-]{8,})"),
    ),
    ("password in an address", re.compile(r"(?<=://)[^\s:/@]+:[^\s@/]+(?=@)")),
    # password = "x", "apiKey": "x"
    (
        "password or key",
        re.compile(
            rf"""(?i){_KEY}\s{{0,20}}(?::=|=>|[:=])\s{{0,20}}(?P<value>"[^"\n]{{3,}}"|'[^'\n]{{3,}}')"""
        ),
    ),
    # a line of settings: the value is the rest of the line, spaces and commas too
    (
        "password or key",
        re.compile(
            r"(?im)^[ \t]{0,40}(?:export[ ]|set[ ]|-[ ])?[\w.-]{0,64}?"
            rf"""{_KEY}[ \t]{{0,20}}[:=]"""
            rf"""[ \t]{{0,20}}(?!{_TYPE})(?P<value>[^\s"'\[|>,;][^\r\n]{{3,}})"""
        ),
    ),
    # connect(password=x)
    (
        "password or key",
        re.compile(
            rf"""(?i){_KEY}\s{{0,20}}(?::=|=>|[:=])[ \t]{{0,20}}(?!{_TYPE})"""
            r"""(?P<value>[^\s"',;\[|>](?:[^\s"',;]|,(?=[^\s"'])){3,})"""
        ),
    ),
    # password: |        password:
    #   x                  x
    (
        "password or key",
        re.compile(
            rf"(?i){_KEY}[ \t]{{0,20}}:[ \t]{{0,20}}[|>][-+]?[ \t]{{0,20}}\r?\n"
            r"(?P<value>(?:[ \t]+[^\n]*(?:\n|\Z))+)"
        ),
    ),
    (
        "password or key",
        re.compile(
            rf"(?i){_KEY}[ \t]{{0,20}}:[ \t]{{0,20}}\r?\n[ \t]{{1,40}}"
            r"(?P<value>(?=[^\s:]*\d)[^\s:]{6,})(?=\s|\Z)"
        ),
    ),
    (
        "password or key",
        re.compile(
            rf"(?i)<[\w:.-]{{0,64}}?{_NAME}[\w:.-]{{0,64}}>\s{{0,20}}(?P<value>[^<\s][^<]{{2,}})"
        ),
    ),
    (
        "password or key",
        re.compile(
            rf"""(?i)\b(?:key|name)[ ]?=[ ]?["'][\w .:-]{{0,64}}?{_NAME}[\w .:-]{{0,64}}["']"""
            r"""\s{1,20}value[ ]?=[ ]?["'](?P<value>[^"'\n]+)"""
        ),
    ),
    # my password is x, PIN: 1234, otp 123456
    (
        "password or code",
        re.compile(
            r"(?i)\b(?:password|passcode|passphrase|pin|otp|cvv|recovery code|api key|"
            r"கடவுச்சொல்|பின்)\b(?:\s{0,9}[:=]|\s{1,9}(?:number|no|code|is|was|dhaan|than)\b)*"
            r"\s{0,9}(?P<value>(?=[^\s\[]*\d)[^\s\[:=][^\s\[]{2,})"
        ),
    ),
    # Eva's own recovery code (infra/security/recovery.py), and others written like it
    (
        "recovery code",
        re.compile(r"(?i)(?<![\w-])(?:[0-9A-Z]{5}-){4}[0-9A-Z]{6}(?!\w)"),
    ),
    (
        "recovery code",
        re.compile(
            r"(?<![\w-])(?:(?:[0-9A-Z]{5} ){4}[0-9A-Z]{6}|"
            r"(?:[0-9A-Z]{4,6}-){4,}[0-9A-Z]{4,6})(?!\w)"
        ),
    ),
)
_CARD = re.compile(r"(?<![\d-])\d(?:[ -]?\d){12,18}(?![\d-])")
_AADHAAR = re.compile(r"(?<![\d-])[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?![\d-])")
_PAN = re.compile(r"\b[A-Z]{3}[ABCFGHLJPT][A-Z]\d{4}[A-Z]\b")
# What a person says about a secret without the secret itself being recognisable.
_TOPIC = re.compile(
    r"(?i)\b(?:password|passcode|passphrase|pin|otp|cvv|recovery code|api key|secret key|"
    r"access token|private key|seed phrase|account number|card number|pwd|passwd|"
    r"pass (?:is|was)|wi-?fi pass|secret (?:is|was)|"
    r"(?:door|gate|lock|locker|safe|entry|access|alarm) code|code (?:is|was) \S{0,20}\d)\b"
    r"|கடவுச்சொல்"
)

_D = (
    "0123456789", "1234067895", "2340178956", "3401289567", "4012395678",
    "5987604321", "6598710432", "7659821043", "8765932104", "9876543210",
)  # fmt: skip
_P = (
    "0123456789", "1576283094", "5803796142", "8916043527",
    "9453126870", "4286573901", "2793806415", "7046913258",
)  # fmt: skip


def _luhn(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        n = int(char) * (2 if index % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def _verhoeff(digits: str) -> bool:
    check = 0
    for index, char in enumerate(reversed(digits)):
        check = int(_D[check][int(_P[index % 8][int(char)])])
    return check == 0


def find_secrets(text: str) -> list[Secret]:
    """Every secret found, in order, without overlaps."""
    found: list[Secret] = []
    for kind, pattern in _PATTERNS:
        for match in pattern.finditer(text):
            whole = "value" not in pattern.groupindex
            start, end = match.span() if whole else match.span("value")
            found.append(Secret(kind, start, end))
    for match in _CARD.finditer(text):
        digits = re.sub(r"\D", "", match.group())
        if _luhn(digits) and len(set(digits)) > 1:
            found.append(Secret("card number", *match.span()))
    for match in _AADHAAR.finditer(text):
        if _verhoeff(re.sub(r"\D", "", match.group())):
            found.append(Secret("identity number", *match.span()))
    found += [Secret("identity number", *m.span()) for m in _PAN.finditer(text)]
    found.sort(key=lambda s: (s.start, -s.end))
    apart: list[Secret] = []
    for secret in found:
        if not apart or secret.start >= apart[-1].end:
            apart.append(secret)
        elif secret.end > apart[-1].end:
            apart[-1] = Secret(apart[-1].kind, apart[-1].start, secret.end)
    return apart


def redact(text: str) -> tuple[str, int]:
    """The text with each secret replaced by a note of what it was, and how many there were."""
    secrets = find_secrets(text)
    for secret in reversed(secrets):
        text = f"{text[: secret.start]}[{secret.kind} removed]{text[secret.end :]}"
    return text, len(secrets)


def is_sensitive(text: str) -> bool:
    """Whether Eva must not remember this: it holds a secret, or is about one."""
    return bool(find_secrets(text)) or about_secret(text)


def about_secret(text: str) -> bool:
    """Whether it talks about a password, a PIN or a code, though none may be recognisable."""
    return _TOPIC.search(text) is not None
