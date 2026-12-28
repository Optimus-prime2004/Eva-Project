"""Syntax checks that need no model: exact about where, silent about what a program means.

Code is parsed and never run. Python, JSON and TOML are read by their own parsers; for the others
only brackets, quotes and comments are followed.
"""

from __future__ import annotations

import ast
import json
import re
import tomllib
import warnings
from dataclasses import dataclass

LONGEST = 200_000
_FENCE = re.compile(r"```[ \t]*(?P<lang>[\w+#.-]*)[^\n]*\n(?P<code>.*?)(?:\n[ \t]*```|\Z)", re.S)
_NAMES = {
    "py": "Python", "python": "Python", "python3": "Python", "pyi": "Python",
    "js": "JavaScript", "javascript": "JavaScript", "mjs": "JavaScript",
    "jsx": "React", "tsx": "React (TypeScript)", "ts": "TypeScript", "typescript": "TypeScript",
    "java": "Java", "kt": "Kotlin", "c": "C", "cpp": "C++", "cs": "C#", "go": "Go", "rs": "Rust",
    "sql": "SQL", "json": "JSON", "toml": "TOML", "yaml": "YAML", "yml": "YAML", "ini": "INI",
    "cfg": "INI", "xml": "XML", "html": "HTML", "css": "CSS", "sh": "Shell", "ps1": "PowerShell",
    "properties": "Properties", "php": "PHP", "rb": "Ruby", "swift": "Swift", "dart": "Dart",
}  # fmt: skip
_BRACKETS = frozenset(
    "JavaScript React TypeScript Java Kotlin C C++ C# Go SQL CSS Swift Dart PHP".split()
) | {"React (TypeScript)"}
# The first that fits wins, so the more particular come first.
_SIGNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (name, re.compile(pattern, re.M))
    for name, pattern in (
        ("Java", r"\bpublic\s+(?:static\s+|final\s+)*(?:class|void|int|String)\b|System\.out\.print"),
        ("React", r"\bfrom\s+['\"]react['\"]|return\s*\(\s*<\w|\buse(?:State|Effect)\("),
        ("TypeScript", r"^\s*(?:export\s+)?(?:interface|type)\s+\w+\s*[={<]|\b(?:const|let)\s+\w+\s*:\s*\w+|\)\s*:\s*(?:string|number|boolean|void|Promise)\b"),
        ("JavaScript", r"^\s*(?:const|let|var)\s+\w+\s*=|\bfunction\s*\w*\s*\(|=>\s*[{(\w]|console\.log"),
        ("SQL", r"(?i)^\s*(?:select\b.+\bfrom\b|insert\s+into\b|update\s+\w+\s+set\b|create\s+(?:table|view|index)\b|delete\s+from\b|with\s+\w+\s+as\s*\()"),
        ("Python", r"^\s*(?:def|class)\s+\w+.*:?\s*$|^\s*(?:import\s+\w+|from\s+[\w.]+\s+import\b)|^\s*(?:if|for|while|elif|with|try|except)\b.*:\s*$|\bprint\("),
        ("TOML", r"^\s*\[[\w.\-\"]+\]\s*$(?=[\s\S]*^\s*[\w-]+\s*=\s*)"),
        ("C", r"^\s*#include\s*<"),
        ("CSS", r"^[.#]?[\w-]+\s*\{\s*$[\s\S]*^\s*[\w-]+\s*:\s*[^;]+;"),
    )
)  # fmt: skip


@dataclass(frozen=True)
class Finding:
    line: int  # 1 is the first
    message: str


@dataclass(frozen=True)
class Code:
    text: str
    language: str  # as shown, "Python"; "" when it can't be told
    fenced: bool = False


def language_of(name: str) -> str:
    """From a file name or a fence's label."""
    return _NAMES.get(name.rsplit(".", 1)[-1].casefold().strip(), "")


# Files that hold settings, where a value may stand without quotes, are not among these.
_SOURCE = _BRACKETS | {"Python", "Rust", "Ruby"}


def is_source(name: str) -> bool:
    return language_of(name) in _SOURCE


def guess(text: str) -> str:
    stripped = text.strip()
    if stripped[:1] in ("{", "[") and re.search(r'"\s*:|^\[\s*(?:"|\d|\{)', stripped):
        return "JSON"
    return next((name for name, sign in _SIGNS if sign.search(text)), "")


def blocks(text: str) -> list[Code]:
    """The fenced code in a message or an answer."""
    return [
        Code(m["code"], language_of(m["lang"]) or guess(m["code"]), fenced=True)
        for m in _FENCE.finditer(text)
        if m["code"].strip()
    ]


def pasted(text: str) -> Code | None:
    """Code in a message, fenced or not. None when it holds none."""
    if fenced := blocks(text):
        return max(fenced, key=lambda c: len(c.text))
    lines = text.split("\n")
    # "Explain this: x = 1": what follows the first colon, or the first line, may be the code.
    head, colon, tail = lines[0].partition(": ")
    if colon and head.replace(" ", "").isalpha() and (name := guess("\n".join([tail, *lines[1:]]))):
        return Code("\n".join([tail, *lines[1:]]).strip(), name)
    for start in range(min(3, len(lines))):
        rest = "\n".join(lines[start:])
        if (start or len(lines) == 1) and rest.strip() and (name := guess(rest)):
            return Code(rest.strip("\n"), name)
    if len(lines) > 1 and (name := guess(text)):
        return Code(text, name)
    return None


def check(code: Code) -> Finding | None:
    """The first syntax error, or None: none was found, which doesn't mean the code is right."""
    text = code.text
    if len(text) > LONGEST:
        return None
    try:
        if code.language == "Python":
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                ast.parse(text)
        elif code.language == "JSON":
            json.loads(text)
        elif code.language == "TOML":
            tomllib.loads(text)
        elif code.language in _BRACKETS:
            return _unbalanced(text, code.language)
    except SyntaxError as problem:
        return Finding(problem.lineno or 1, _plain(problem.msg))
    except json.JSONDecodeError as problem:
        return Finding(problem.lineno, _plain(problem.msg))
    except tomllib.TOMLDecodeError as problem:
        at = re.search(r"\(at line (\d+)", str(problem))  # the rest may quote the file
        return Finding(int(at[1]) if at else text.count("\n") + 1, "This is invalid TOML")
    except RecursionError, MemoryError, ValueError:
        return Finding(1, "This is nested too deeply to check.")
    return None


def _plain(message: str) -> str:
    message = " ".join(message.split())[:160]
    return message[:1].upper() + message[1:]


def checked(code: Code) -> bool:
    """Whether ``check`` can say anything about this language."""
    return code.language in ("Python", "JSON", "TOML") or code.language in _BRACKETS


_PAIRS = {")": "(", "]": "[", "}": "{"}
# A pattern such as /"[(]/ in JavaScript, and what comes before one but not before a division.
# No longer than this: a line made to be slow must not hold up the window.
_PATTERN = re.compile(r"/(?![/*])(?:[^/\\\[\n]|\\.|\[(?:[^\]\\\n]|\\.){0,100}\]){1,200}/\w*")
_BEFORE_PATTERN = re.compile(
    r"(?:^|[(,=:\[!&|?{};]|\b(?:return|throw|typeof|case|else|do|in|of|void|delete|await|yield)|=>)\s*$"
)
_RAW_CPP = re.compile(r'R"([^\s()\\"]{0,16})\(')
# "if (a) /[(]/.test(b)": after a bracket nobody can tell without understanding the code.
_MAYBE_PATTERN = re.compile(r"/[^/\n]{0,200}[\"'`()\[\]{}][^/\n]{0,200}/")
_VERBATIM = re.compile(r'"(?:[^"]|"")*"')


def _unbalanced(text: str, language: str) -> Finding | None:
    """Follows brackets, strings and comments. A quote inside JSX text can't be told from a
    string, so there an unfinished one is not reported. Where it can't know, it says nothing."""
    if language == "PHP" and (text.count("<?") != 1 or "?>" in text or text.lstrip()[:2] != "<?"):
        return None  # page text in between: an apostrophe or a bracket means nothing there
    if language == "Swift" and '#"' in text:
        return None
    sql, open_ones, line, i = language == "SQL", list[tuple[str, int]](), 1, 0
    jsx = language.startswith("React")
    script = jsx or language in ("JavaScript", "TypeScript")
    while i < len(text):
        char, two = text[i], text[i : i + 2]
        if char == "\n":
            line += 1
        elif two == ("--" if sql else "//") and not (jsx and text[i - 1 : i] == ":"):
            end = text.find("\n", i)
            i = len(text) if end < 0 else end
            continue
        elif two == "/*":
            end = text.find("*/", i + 2)
            if end < 0:
                return Finding(line, "This comment is never closed")
            line += text.count("\n", i, end)
            i = end + 1
        elif char == "#" and language == "PHP":
            end = text.find("\n", i)
            i = len(text) if end < 0 else end
            continue
        elif script and char == "/" and _BEFORE_PATTERN.search(text[max(0, i - 20) : i]):
            if pattern := _PATTERN.match(text, i):
                i = pattern.end()
                continue
        elif script and char == "/" and text[max(0, i - 20) : i].rstrip()[-1:] == ")":
            if _MAYBE_PATTERN.match(text, i):
                return None
        elif language == "C++" and char == "R" and (raw := _RAW_CPP.match(text, i)):
            end = text.find(f'){raw[1]}"', raw.end())
            if end < 0:
                return Finding(line, "This text is never closed")
            line += text.count("\n", i, end)
            i = end + len(raw[1]) + 2
            continue
        elif text.startswith("'''", i) and language == "Dart":
            end = text.find("'''", i + 3)
            if end < 0:
                return Finding(line, "This text is never closed")
            line += text.count("\n", i, end)
            i = end + 2
        elif text.startswith('"""', i) and language in ("Java", "Kotlin", "C#", "Swift", "Dart"):
            end = text.find('"""', i + 3)
            if end < 0:
                return Finding(line, "This text is never closed")
            line += text.count("\n", i, end)
            i = end + 2
            while text[i + 1 : i + 2] == '"':  # """He said "hi"""": the last ones belong to it
                i += 1
        elif char == '"' and language == "C#" and "@" in text[max(0, i - 2) : i]:
            verbatim = _VERBATIM.match(text, i)
            if verbatim is None:
                return Finding(line, "This string is never closed")
            line += verbatim.group().count("\n")
            i = verbatim.end()
            continue
        elif char in "\"'`" and not (language == "CSS" and char == "`"):
            end = _string_end(text, i, char, many=char == "`" or sql)
            if end < 0:
                if jsx or char == "'":
                    i += 1
                    continue
                return Finding(line, "This string is never closed")
            line += text.count("\n", i, end)
            i = end
        elif char in "([{":
            open_ones.append((char, line))
        elif char in ")]}":
            if not open_ones:
                return Finding(line, f"'{char}' closes nothing")
            opened, at = open_ones.pop()
            if opened != _PAIRS[char]:
                return Finding(line, f"'{char}' doesn't match '{opened}' on line {at}")
        i += 1
    if open_ones:
        opened, at = open_ones[-1]
        return Finding(at, f"'{opened}' is never closed")
    return None


def _string_end(text: str, start: int, quote: str, *, many: bool) -> int:
    i = start + 1
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        if text[i] == quote:
            return i
        if text[i] == "\n" and not many:
            return -1
        i += 1
    return -1
