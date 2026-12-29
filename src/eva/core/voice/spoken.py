"""What Eva may say aloud, and in which pieces. Anybody in the room can hear it."""

from __future__ import annotations

import re

from eva.core.ai.language import Language, detect
from eva.core.ai.secrets import about_secret, redact
from eva.core.voice.ports import Voice

HIDDEN = "I've shown the rest on the screen."
_CODE = re.compile(r"```.*?(?:```|$)", re.S)
_MARKS = re.compile(r"[*_`#>|]+|^\s*[-•]\s+", re.M)
_LINK = re.compile(r"\bhttps?://\S+|\b\S+@\S+\.\S+", re.I)
_LONG_CODE = re.compile(r"\b(?=\w*\d)(?=\w*[A-Za-z])[\w-]{12,}\b|\b\d(?:[ -]?\d){5,}\b")
_END = re.compile(r"(?<=[.!?।])\s+|\n+")
_SENTENCE = re.compile(r"(?<=[.!?।\n])(?=\s|\S)")
_MOST = 700  # characters: a long answer is read faster than it is heard
_PIECE = 220


def speakable(text: str) -> str:
    """``text`` as it may be spoken: without secrets, long numbers, code, links and markup."""
    clean, removed = redact(text)
    said = _CODE.sub(" ", clean)
    said, links = _LINK.subn(" ", said)
    said, codes = _LONG_CODE.subn(" ", said)
    said = re.sub(r"\[[^\]]*removed[^\]]*\]", " ", said, flags=re.I)
    parts = _SENTENCE.split(said)
    said = "".join(part for part in parts if not about_secret(part))
    secret = any(about_secret(part) for part in parts)
    said = _MARKS.sub(" ", said)
    lines = [" ".join(line.split()) for line in said.splitlines()]
    said = "\n".join(line for line in lines if line)
    left_out = bool(removed or secret or links or codes or _CODE.search(clean))
    if len(said) > _MOST:
        short = said[:_MOST]
        end = max(short.rfind(mark) for mark in ".!?\n")
        said, left_out = short[: end + 1] if end > 200 else short, True
    return f"{said}\n{HIDDEN}".strip() if left_out else said


def pieces(text: str) -> list[str]:
    """Sentences, short enough that speaking can start and stop at once."""
    found: list[str] = []
    for sentence in _END.split(text):
        words = sentence.strip()
        while len(words) > _PIECE:
            cut = words.rfind(" ", 0, _PIECE)
            cut = cut if cut > 0 else _PIECE
            found.append(words[:cut])
            words = words[cut:].strip()
        if words:
            found.append(words)
    return found


def language_code(text: str) -> str:
    return "ta" if detect(text) is Language.TAMIL else "en"


DONE = "Done."


def first_short(parts: list[str]) -> list[str]:
    """The same, with a long first piece cut at a comma, so that Eva starts to talk sooner. A
    leading "Done." is its own: Eva has that one ready."""
    if parts and parts[0].startswith(f"{DONE} "):
        return [DONE, parts[0][len(DONE) + 1 :], *parts[1:]]
    cut = re.search(r"(?<=[,;:])\s", parts[0][20:]) if parts and len(parts[0]) > 60 else None
    if cut:
        at = 20 + cut.start()
        return [parts[0][:at], parts[0][at:].strip(), *parts[1:]]
    return parts


def pick_voice(voices: list[Voice], wanted: str, text: str) -> Voice | None:
    """The owner's voice if it speaks the language of ``text``, else the best that does: a trained
    one, a woman's, Indian English first. None: no voice here can say it."""
    able = [v for v in voices if v.language.casefold().startswith(language_code(text))]
    if detect(text) is Language.TANGLISH:  # an English voice can't pronounce it
        able = [v for v in voices if v.tanglish] or able
    for voice in able:
        if voice.id == wanted or voice.name == wanted:
            return voice
    able.sort(
        key=lambda v: (not v.natural, not v.female, not v.language.casefold().endswith("-in"))
    )
    return able[0] if able else None
