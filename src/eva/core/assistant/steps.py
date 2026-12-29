"""Several requests in one sentence: "open VS Code, find my Python project and explain the latest
error". Each part has to be something Eva knows by its rules; otherwise the sentence is left whole.
The steps are then done one after the other, each exactly as if it had been asked for alone.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from eva.core.ai.intents import plain_request

MOST = 5
DO, PROJECT, ERROR = "do", "project", "error"


@dataclass(frozen=True)
class Step:
    kind: str
    text: str  # as it was said
    language: str = ""
    name: str = ""
    acts: bool = False  # something has to happen on this PC, so an answer alone isn't success


_THEN = (
    r"\s*[,;.]?\s+(?:and\s+then|and\s+after\s+that|after\s+that|then|appuram|apparam|aprom|"
    r"அப்புறம்|பிறகு|பின்னர்)\s+"
)
_COMMA = r"\s*[,;]\s*(?:and\s+)?"
_AND = r"\s+(?:and|மற்றும்)\s+"
_JOINS = [re.compile(p, re.I) for p in (_THEN, f"{_THEN}|{_COMMA}", f"{_THEN}|{_COMMA}|{_AND}")]
# "open panni ..." goes on with the next thing: "having opened".
_HAVING = re.compile(
    r"\b(open|close|minimi[sz]e|start|search|find|mute)\s+(?:panni(?:ttu|tu)?|pannittu)\b\s*,?\s*",
    re.I,
)
_LANGUAGES = {
    "python": (".py",), "java": (".java",), "javascript": (".js", ".jsx"),
    "typescript": (".ts", ".tsx"), "react": (".jsx", ".tsx"), "sql": (".sql",),
}  # fmt: skip
_KIND = r"(?P<l>python|javascript|java|typescript|react|sql)?"
_PROJECT = re.compile(
    rf"(?:find|open|locate|look\s+(?:for|in)|show(?:\s+me)?|check|go\s+to)\s+(?:my|the)\s+"
    rf"{_KIND}\s*(?P<n>[\w.\- ]{{0,40}}?)\s*project",
    re.I,
)
_ERROR = re.compile(
    r"(?:explain|find|show(?:\s+me)?|check|read|fix|tell\s+me(?:\s+about)?|what(?:'s|\s+is|\s+was))\s+"
    r"(?:the\s+|my\s+)?(?P<w>latest|last|newest|most\s+recent|recent|current)?\s*"
    r"(?:errors?|crash|exception|traceback)(?:\s+(?:message|log))?"
    rf"(?:\s+(?:in|of|from)\s+(?:my|the)\s+(?P<p>{_KIND}\s*(?P<n>[\w.\- ]{{0,40}}?)\s*project))?",
    re.I,
)


def endings(language: str) -> tuple[str, ...]:
    return _LANGUAGES.get(language, tuple(e for es in _LANGUAGES.values() for e in es))


def project(text: str) -> Step | None:
    match = _PROJECT.fullmatch(plain_request(text).strip(" .!?"))
    if match is None:
        return None
    return Step(PROJECT, text, (match["l"] or "").casefold(), match["n"].strip())


def error(text: str) -> list[Step] | None:
    """The newest error Eva can find in a project: perhaps the project first."""
    match = _ERROR.fullmatch(plain_request(text).strip(" .!?"))
    if match is None:
        return None
    found = [Step(ERROR, text, name="" if match["w"] is None else "latest")]
    if match["p"]:
        found.insert(0, Step(PROJECT, text, (match["l"] or "").casefold(), match["n"].strip()))
    return found


def split(text: str, known: Callable[[str], Step | None]) -> tuple[Step, ...]:
    """The steps in it, or () if it isn't clearly made of several known requests."""
    whole = _HAVING.sub(r"\1 pannu, ", plain_request(text)).strip(" .!?")
    for join in _JOINS:
        parts = [p.strip(" ,;.") for p in join.split(whole)]
        if not 2 <= len(parts) <= MOST or not all(parts):
            continue
        steps: list[Step] = []
        for part in parts:
            if (errors := error(part)) is not None:
                steps += errors
            elif (step := project(part) or known(part)) is not None:
                steps.append(step)
            else:
                break
        else:
            if len(steps) <= MOST:
                return tuple(steps)
    return ()
