"""Requests to find a file, in English, Tamil and Tanglish: what its name holds, which kind it is,
whether the newest is wanted, or which words stand in it."""

from __future__ import annotations

import re
from dataclasses import dataclass

from eva.core.ai.intents import plain_request

_KINDS = {
    "pdf": (".pdf",), "word": (".docx",), "docx": (".docx",), "document": (".docx", ".pdf", ".txt"),
    "python": (".py",), "java": (".java",), "javascript": (".js", ".jsx"),
    "typescript": (".ts", ".tsx"), "sql": (".sql",), "text": (".txt",), "markdown": (".md",),
    "csv": (".csv",), "json": (".json",), "config": (".ini", ".cfg", ".toml", ".yaml", ".yml"),
}  # fmt: skip


@dataclass(frozen=True)
class Find:
    words: str = ""  # in the file's name or folder
    kinds: tuple[str, ...] = ()
    newest: bool = False
    inside: str = ""  # in the file's text
    folder: str = ""  # of an opened folder, or one within it


def matching(paths: list[tuple[str, float]], find: Find) -> list[str]:
    """Of (path, when it was changed): those that fit, the best first and then the newest."""
    wanted = [w for w in re.split(r"[\s_.\-]+", find.words.casefold()) if w]
    found: list[tuple[bool, float, str]] = []
    for path, changed in paths:
        low = path.casefold()
        if find.kinds and not low.endswith(find.kinds):
            continue
        if all(word in low for word in wanted):
            name = low.replace("\\", "/").rsplit("/", 1)[-1]
            found.append((not all(word in name for word in wanted), -changed, path))
    return [path for _, _, path in sorted(found)]


_KIND = r"(?P<k>pdf|word|docx|document|python|java|javascript|typescript|sql|text|markdown|csv|json|config)"
_FILE = r"(?:files?|documents?|pdfs?)"
_VERB = r"(?:find|search(?:\s+for)?|look\s+for|locate|show(?:\s+me)?|open|get|which\s+is|what(?:'s|\s+is))"
# A file's name with its ending: only kinds that Eva can read, so "node.js" needs a verb before it.
_NAME = (
    r"(?P<w>[^\s\"'][^\"'?]*\.(?:pdf|docx|txt|md|csv|json|py|java|jsx?|tsx?|sql|ini|cfg|toml|ya?ml|html|css|"
    r"xml|log))"
)
_NEWEST = r"(?P<new>latest|newest|last|most\s+recent|recent|kadaisi|pudhu|கடைசி|புதிய)"
_SHOW = r"(?:thedu|kandupidi|kaa?t{1,2}u|kudu|eduthu|open\s+pannu|தேடு|கண்டுபிடி|காட்டு|திற)"
_RULES = (
    # ennoda downloads folder la latest pdf ah kaattu
    re.compile(
        r"^(?:(?:ennoda|en|my|என்னோட|என்)\s+)?(?P<f>[^\s\"'?]+(?:\s[^\s\"'?]+)?)\s+(?:folder|ஃபோல்டர்|போல்டர்)\s*"
        rf"(?:la|le|il|ல|ல்|இல்|உள்ள)\s+(?:(?:irukura|iruka|ulla|இருக்கிற)\s+)?{_NEWEST}\s+(?:{_KIND}s?(?:\s+{_FILE})?|{_FILE})"
        rf"\s*(?:ah|ai|a|ஐ|ஃபைல்)?\s+{_SHOW}\S*$",
        re.I,
    ),
    re.compile(
        rf"^(?:{_VERB}\s+)?(?:the\s+|my\s+)?{_NEWEST}\s+(?:{_KIND}s?(?:\s+{_FILE})?|{_FILE})\s+"
        r"(?:in|from|inside)\s+(?:the\s+|my\s+)?(?P<f>[^\s\"'?]+(?:\s[^\s\"'?]+)?)(?:\s+folder)?$",
        re.I,
    ),
    # search for total in my files
    re.compile(
        r"^(?:find|search(?:\s+for)?|look\s+for)\s+(?P<inside>.+?)\s+in(?:side)?\s+(?:all\s+)?"
        r"(?:the\s+|my\s+)?(?:files|documents|pdfs|folders?)$",
        re.I,
    ),
    re.compile(
        rf"^(?:find|search\s+for|look\s+for|locate|open|show(?:\s+me)?|where\s+is|where's)\s+"
        rf"(?:the\s+|my\s+)?(?:file\s+)?{_NAME}$",
        re.I,
    ),
    re.compile(
        rf"^{_NAME}\s+(?:file\s+)?(?:thedu|kandupidi|kaattu|kaatu|enga|எங்கே|எங்க|தேடு|கண்டுபிடி|காட்டு)\S*"
        r"(?:\s+(?:iruk|இருக்)\S*)?$",
        re.I,
    ),
    # find files that contain "invoice total"
    re.compile(
        rf"^(?:find|search(?:\s+for)?|which|look\s+for)\s+(?:all\s+)?(?:the\s+|my\s+)?(?:{_KIND}\s+)?{_FILE}\s+"
        r"(?:that\s+)?(?:contain(?:ing|s)?|mention(?:ing|s)?|with|has|have|which\s+contain)\s+"
        r"(?:the\s+(?:words?|text)\s+)?(?P<inside>.+)$",
        re.I,
    ),
    re.compile(
        rf"^(?:{_VERB}\s+)?(?:the\s+|my\s+)?(?P<new>latest|newest|last|most\s+recent|recent)\s+"
        rf"(?:changed\s+|edited\s+)?(?:{_KIND}s?(?:\s+{_FILE})?|{_FILE})$",
        re.I,
    ),
    re.compile(
        rf"^(?:find|search(?:\s+for)?|look\s+for|locate|where\s+is|where's)\s+(?:the\s+|my\s+|a\s+)?"
        rf"(?:{_KIND}\s+)?{_FILE}\s+(?:called\s+|named\s+|for\s+|about\s+)?(?P<w>.+)$",
        re.I,
    ),
    re.compile(
        rf"^(?:find|search(?:\s+for)?|look\s+for|locate|where\s+is|where's)\s+(?:the\s+|my\s+|a\s+)?"
        rf"(?P<w>.+?)\s+(?:{_KIND}\s+)?{_FILE}$",
        re.I,
    ),
    re.compile(
        r"^(?P<w>.+?)(?:\s+(?:nu|nnu|enra|endra))?\s+file(?:\s*(?:ah|ai|a))?\s+"
        r"(?:thedu|kandupidi|kaattu|kaatu|enga)\w*(?:\s+iruk\w*)?$",
        re.I,
    ),
    re.compile(
        r"^(?P<w>\S+(?:\s\S+)?)\s+n?nu\s+(?:oru\s+)?file\s+iruk\w*(?:\s+n?nu)?\s+(?:paaru|thedu|sollu)\w*$",
        re.I,
    ),
    # resume pdf enga vachen nu thedu
    re.compile(
        rf"^(?:en\s+|ennoda\s+)?(?P<w>.+?)\s+(?:{_KIND}|file)\s*(?:ah|ai|a)?\s+enga\s+(?:v[ae]i?ch\w+|iruk\w*)"
        r"(?:\s+n?nu)?\s+(?:thedu|kandupidi|paaru|sollu)\w*$",
        re.I,
    ),
    re.compile(r"^(?P<w>.+?)\s+(?:என்ற\s+)?கோப்பை?\s*(?:த்\s*)?(?:தேடு|கண்டுபிடி|காட்டு)\S*$"),
)
_NEW_WORD = re.compile(r"^(?:kadaisi|pudhu|latest|last|கடைசி|புதிய)$", re.I)


def finding(text: str) -> Find | None:
    asked = plain_request(text).rstrip(".!? ")
    for rule in _RULES:
        match = rule.match(asked)
        if match is None:
            continue
        got = match.groupdict()
        words = (got.get("w") or "").strip("\"'“” ")
        if re.search(r"\b(?:error|bug|mistake|problem|this)\b", words, re.I):
            return None  # a question about a file, not a search for one
        if re.search(r"\b(?:in|of|from)\s+(?:an?|the|each|every)$", words, re.I):
            return None  # "find the longest word in a file"
        kind = (got.get("k") or "").casefold()
        if not kind and re.search(r"\bpdfs?\b", asked, re.I):
            kind = "pdf"
        inside = (got.get("inside") or "").strip("\"'“” ")
        if folder := (got.get("f") or "").strip():
            if re.search(
                r"\b(?:word|text)\s+(?:in|from|inside)\b|\b(?:files?|document)$", asked, re.I
            ):
                return None  # "the last word in this file"
            return Find(kinds=_KINDS.get(kind, ()), newest=True, folder=folder)
        if _NEW_WORD.match(words):
            return Find(kinds=_KINDS.get(kind, ()), newest=True)
        return Find(words, _KINDS.get(kind, ()), bool(got.get("new")), inside)
    return None
