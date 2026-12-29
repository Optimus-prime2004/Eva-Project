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
    r"(?:pass(?:word|phrase|wd|code)|(?<![a-z])pass(?![a-z])|pwd|secret(?!ar)|token|"
    r"api[ _-]?key|(?:access|account|private)[ _-]?key|client[ _-]?(?:secret|key)|key-data|"
    r"auth(?:orization|(?![a-z]))|credentials?|connection[ _-]?string)"
)
_KEY = rf"{_NAME}[\w-]{{0,64}}+[\"']?"  # "+": what follows is never a letter, so don't try again
# "token_count", "passwordField", "tokenizer": about a secret, but not one ...
_ABOUT = re.compile(
    rf"(?i)token(?:s|i[sz]\w*)|{_NAME}(?:[_-]?(?:count|field|len|length|limit|type|usage|size|input|label|"
    r"error|hint|policy|index)(?![a-z]))"
)
# ... unless what it is set to looks like one all the same.
_MIXED = re.compile(r"(?i)[a-z][\w-]*\d|\d[\w-]*[a-z]")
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
            rf"""(?i){_KEY}\s{{0,20}}(?::=|=>|[:=])\s{{0,20}}(?P<value>"(?:[^"\\\n]|\\.){{3,}}"|'(?:[^'\\\n]|\\.){{3,}}')"""
        ),
    ),
    # passwords = ["x", "y"]
    (
        "password or key",
        re.compile(
            rf"""(?i){_KEY}\s{{0,20}}[:=]\s{{0,20}}\[\s{{0,20}}(?P<value>["'][^\]]{{3,2000}})\]"""
        ),
    ),
    # passwords:
    #   - x
    (
        "password or key",
        re.compile(
            rf"(?i){_KEY}[ \t]{{0,20}}:[ \t]{{0,20}}\r?\n"
            r"(?P<value>(?:[ \t]{0,40}-[ \t]{1,20}[^\n]+(?:\n|\Z))+)"
        ),
    ),
    # curl -u name:x
    (
        "password or key",
        re.compile(r"""(?<!\S)(?:-u|--user)[ =]{1,4}["']?[^\s:"']{1,64}:(?P<value>[^\s"']{2,})"""),
    ),
    # use the token abc123def
    (
        "password or key",
        re.compile(
            r"(?i)\btoken[ ](?:is[ ])?(?P<value>(?=[\w-]{0,64}\d)(?=[\w-]{0,64}[a-z])[\w-]{8,})"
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
            r"(?P<value>(?=[^\s:]{0,64}\d)[^\s:]{6,})(?=\s|\Z)"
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
            r"\s{0,9}(?P<value>(?=[^\s\[]{0,64}\d)[^\s\[:=][^\s\[]{2,})"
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
# What code puts where a secret could stand: another name, a member or a call.
_CALL = re.compile(
    r"(?:await\s+|new\s+)?[A-Za-z_$][\w$]*(?:\??\.[A-Za-z_$][\w$]*)*[(\[]"
    r"(?P<given>[^\r\n]*)[)\]]"
    r"[\w$.()?\[\]]*"
)
_MEMBER = re.compile(
    rf"(?i)(?:self|this|cls|req|request|res|response|config|settings|props|state|os|process|env|user|"
    rf"args|ctx|options|params|data|form|event)(?:\??\.[a-z_$]+)+|"
    rf"(?:[a-z_$]+\.)*[a-z_$]*{_NAME}[a-z_$]*(?:\.[a-z_$]+)*(?:\s*\|\s*None)?(?:\s*=\s*None)?"
)
_GIVEN = re.compile(r"""["'][^"']*\d[^"']*["']""")
# os.getenv("DB_PASSWORD", "what it is without one"), os.getenv("DB_PASSWORD") or "the same"
_ANY = (  # not a word for "there is none"
    r"""["'](?!(?:none|null|true|false|unknown|missing|default|undefined|optional|required|nothing|empty)["'])"""
    r"""[^"'\r\n]{4,}["']"""
)
# nor another entry's name, or a path
_OTHER = rf"""(?!["'](?:/|(?:[a-z]+[_.-])*{_NAME}(?:[_.-][a-z]+)*["'])){_ANY}"""
_FALLBACK = re.compile(
    # os.getenv("PW", "x"), data.get("password", "x"), config.get("db", "pw", fallback="x")
    rf"""(?i)(?:[\w$.]*env[\w$.]*|config)\(\s{{0,40}}["'][^"'\r\n]{{0,100}}["'],"""
    rf"""\s{{0,40}}(?:default\s*=\s*)?{_ANY}|"""
    rf"""[\w$.]*(?:get(?!text|pass)\w*|pop|setdefault|fetch|value)\(\s{{0,40}}["'][\w.-]{{0,64}}?{_NAME}[\w.-]{{0,64}}["'],\s{{0,40}}{_OTHER}|"""
    rf"""[\w$.]+\([^()\r\n]{{0,100}},\s{{0,40}}(?:default|fallback)\s*=\s*{_ANY}|"""
    # os.getenv("PW") or "x", os.environ["PW"] if there else "x"
    r"""[\w$.]+(?:[(\[][^()\[\]\r\n]{0,100}[)\]])?\s{0,20}"""
    rf"""(?:\bor\b|\|\||\?\?|\?:|if\b[^\r\n"']{{1,80}}?\belse\b)\s{{0,20}}{_ANY}"""
)
_COMMENT = re.compile(r"(?:^|\s)(?:#|//|--|/\*)[^\r\n]*$|^\s*\*[^\r\n]*$")
_LONGEST_CODE = 200  # longer than this it isn't looked at: matching could take too long
_CARD = re.compile(r"(?<![\d-])\d(?:[ -]?\d){12,18}(?![\d-])")
_AADHAAR = re.compile(r"(?<![\d-])[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?![\d-])")
_PAN = re.compile(r"\b[A-Z]{3}[ABCFGHLJPT][A-Z]\d{4}[A-Z]\b")
# What a person says about a secret without the secret itself being recognisable.
_TOPIC = re.compile(
    r"(?i)\b(?:password|passcode|passphrase|pin|otp|cvv|recovery code|api key|secret key|"
    r"access token|private key|seed phrase|account number|card number|pwd|passwd|"
    r"log-?in (?:is|was|details)|net ?banking|"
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


def _is_code(value: str) -> bool:
    """Whether an unquoted value is plainly code that gets a secret from somewhere else."""
    if len(value) > _LONGEST_CODE:
        return False
    value = value.strip().rstrip(";,)} \t")
    if value[:1] == "(":  # a tuple, unless it holds something like a password
        return not _GIVEN.search(value)
    for closed in ("", ")", "))", ")))"):
        if match := _CALL.fullmatch(value + closed):
            # A real password may hold a bracket too, but hardly after a name without a digit.
            name = re.split(r"[(\[]", value)[0]
            return not re.search(r"\d", name) and not _GIVEN.search(match["given"])
    return _MEMBER.fullmatch(value) is not None


def find_secrets(text: str, *, source: bool = False) -> list[Secret]:
    """Every secret found, in order, without overlaps. ``source``: the text of a source code file,
    where a value without quotes is an expression. Anywhere else it may be the secret itself."""
    found: list[Secret] = []
    for kind, pattern in _PATTERNS:
        for match in pattern.finditer(text):
            whole = "value" not in pattern.groupindex
            start, end = match.span() if whole else match.span("value")
            if kind in ("password or key", "password or code"):
                other = _FALLBACK.match(text, start, start + 400) if source else None
                if other is not None:
                    end = max(end, other.end())
                elif source and _is_code(text[start:end]):
                    line = text[max(0, match.start() - 200) : start].rpartition("\n")[2]
                    # "# password: supersecret" is somebody's note, though it could be a name
                    if not (
                        _COMMENT.search(line) and re.fullmatch(r"\w+", text[start:end].strip())
                    ):
                        continue
                key = text[match.start() : start]
                if _ABOUT.search(key) and not _MIXED.search(text[start : min(end, start + 200)]):
                    continue
            if kind == "recovery code" and len(set(text[start:end]) - {"-", " "}) == 1:
                continue  # XXXXX-XXXXX-...: where to type one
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


def redact(text: str, *, source: bool = False) -> tuple[str, int]:
    """The text with each secret replaced by a note of what it was, and how many there were."""
    secrets = find_secrets(text, source=source)
    for secret in reversed(secrets):
        text = f"{text[: secret.start]}[{secret.kind} removed]{text[secret.end :]}"
    return text, len(secrets)


def is_sensitive(text: str) -> bool:
    """Whether Eva must not remember this: it holds a secret, or is about one."""
    return bool(find_secrets(text)) or about_secret(text)


def about_secret(text: str) -> bool:
    """Whether it talks about a password, a PIN or a code, though none may be recognisable."""
    return _TOPIC.search(text) is not None
