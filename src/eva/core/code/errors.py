"""What a common error message means, in words short enough to be read aloud. Needs no model.

Only messages whose meaning is certain are explained. For all others there is no answer here, and
Eva says so or asks a model. The text is somebody else's: names from it are shown, never followed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

LONGEST = 40_000
_AROUND = 160  # what may stand before and after the error and still be a question about it


@dataclass(frozen=True)
class Explained:
    name: str
    meaning: str
    file: str = ""
    line: int = 0

    @property
    def text(self) -> str:
        where = f" Look at line {self.line} of {self.file}." if self.file and self.line else ""
        return f"{self.name}: {self.meaning}{where}"


# The kind of error, what its message looks like, and what it means. The first that fits wins.
_Q = r"['\"‘’“”`]"
_KNOWN: tuple[tuple[str, str, str], ...] = (
    # Python
    ("NameError", rf"name {_Q}(\w+){_Q} is not defined", "Python doesn't know the name {0}. Usually it's misspelled, not imported, or used before it gets a value."),
    ("UnboundLocalError", rf"{_Q}(\w+){_Q}", "{0} is used before it gets a value in this function. Give it one first, or pass it in."),
    ("ModuleNotFoundError", rf"No module named {_Q}([\w.]+){_Q}", "Python can't find the package {0}. It isn't installed in this environment, or the name is wrong."),
    ("ImportError", rf"cannot import name {_Q}(\w+){_Q}", "The module is there, but it has nothing called {0}. Check the spelling and the version, and whether two files import each other."),
    ("AttributeError", rf"{_Q}NoneType{_Q} object has no attribute {_Q}(\w+){_Q}", "The value is None, so it has no {0}. Something before this line returned nothing. Check for None first."),
    ("AttributeError", rf"{_Q}?(\w+){_Q}? (?:object )?{_Q}?(?:\w+{_Q} )?has no attribute {_Q}(\w+){_Q}", "A {0} has nothing called {1}. Either the name is misspelled, or the value isn't of the kind you expect."),
    ("TypeError", rf"{_Q}NoneType{_Q} object is not (\w+)", "The value is None, where one that is {0} was needed. Something before this line returned nothing."),
    ("TypeError", rf"unsupported operand type\(s\) for (\S+): {_Q}(\w+){_Q} and {_Q}(\w+){_Q}", "{0} doesn't work between {1} and {2}. Turn one of them into the other's type first."),
    ("TypeError", rf"can only concatenate str \(not {_Q}(\w+){_Q}\) to str", "Text and {0} can't be joined with +. Turn it into text with str() first, or use an f-string."),
    ("TypeError", r"(\w+)\(\) missing (\d+) required (?:positional|keyword-only) arguments?", "{0} was called without everything it needs: {1} missing. Compare the call with how {0} is defined."),
    ("TypeError", r"(\w+)\(\) takes .{1,40} positional arguments? but (\d+) (?:was|were) given", "{0} was called with too many values: it got {1}. For a method, the object itself counts as one."),
    ("TypeError", rf"{_Q}(\w+){_Q} object is not callable", "A value of type {0} is called like a function. Look for a name used for both a value and a function, or a missing operator before a bracket."),
    ("TypeError", rf"{_Q}(\w+){_Q} object is not (?:iterable|subscriptable)", "A value of type {0} is used like a list. Check what the variable really holds."),
    ("IndexError", r"(?:list|tuple|string|pop) .*out of range|pop from empty list", "The position asked for doesn't exist. The list is shorter than expected. The first position is 0, so the last is its length minus 1."),
    ("KeyError", r"(.{1,60})", "The dictionary has no key {0}. Check the spelling, or use get(), which returns None instead."),
    ("ValueError", r"invalid literal for int\(\) with base \d+", "The text can't be turned into a whole number. Check what it really holds. It may be empty, or have a decimal point."),
    ("ValueError", r"(?:too many|not enough) values to unpack", "The number of names on the left isn't the number of values on the right."),
    ("ZeroDivisionError", r".*", "Something is divided by zero. Check the divisor before dividing."),
    ("FileNotFoundError", r".*", "The file isn't at that path. A path without a folder is looked for where the program was started."),
    ("PermissionError", r".*", "The system doesn't allow this. The file may be open in another program, be a folder, or belong to somebody else."),
    ("UnicodeDecodeError", r".*", "The file isn't stored in the encoding used to read it. Try opening it with encoding=\"utf-8\"."),
    ("RecursionError", r".*", "A function calls itself without ever stopping. Check the case that should end it."),
    ("IndentationError", r".*", "The spaces at the start of a line don't fit. Lines of one block need the same indent, and tabs and spaces don't mix."),
    ("SyntaxError", r"(?:expected ':'|invalid syntax.*|'\S' was never closed)", "The line can't be read as Python. Look for a missing colon, bracket or quote there or on the line before."),
    # JavaScript and TypeScript
    ("TypeError", rf"Cannot (?:read|set) propert(?:y|ies) (?:{_Q}\w+{_Q} )?of (undefined|null)(?: \((?:reading|setting) {_Q}(\w+){_Q}\))?", "The value before the dot is {0}. It wasn't set yet, or its name is wrong. Check it first, or use ?. instead of the dot."),
    ("TypeError", r"([\w.$]{1,60}) is not a function", "{0} isn't a function. Check the spelling, what it was imported from, and whether the value was replaced."),
    ("TypeError", r"([\w.$]{1,60}) is not iterable", "{0} can't be looped over. It isn't a list. It may be undefined, or a single object."),
    ("TypeError", r"Assignment to constant variable", "A const can't get a new value. Use let if it has to change."),
    ("TypeError", r"Failed to fetch|fetch failed", "The request got no answer. The address may be wrong, the server not running, or the browser blocked it (CORS)."),
    ("ReferenceError", r"([\w$]{1,60}) is not defined", "JavaScript doesn't know the name {0}. Usually it's misspelled, or not imported."),
    ("ReferenceError", rf"Cannot access {_Q}(\w+){_Q} before initialization", "{0} is used above the line that creates it. Move the use below, or the declaration above."),
    ("SyntaxError", r"Unexpected token .{0,60}(?:JSON|<)", "What should be JSON isn't. The server often sent an error page instead. Look at the raw answer."),
    ("SyntaxError", r"Unexpected (?:token|end|identifier).*", "The code can't be read at that place. Look for a missing bracket, comma or quote just before it."),
    ("RangeError", r"Maximum call stack size exceeded", "A function calls itself without ever stopping. In React, setting state while drawing does it too."),
    ("Error", rf"Cannot find module {_Q}([^'\"]{{1,80}}){_Q}", "Node can't find {0}. Install the package, or check the path. A path to your own file starts with ./"),
    ("Error", r"listen EADDRINUSE.*?:(\d+)", "Port {0} is already in use. Another copy of the server may still be running."),
    # Java
    ("NullPointerException", rf".*?because {_Q}([^'\"]{{1,60}}){_Q} is null.*", "{0} is null, so nothing can be asked of it. Find where it should have got a value."),
    ("NullPointerException", r".*", "Something that is null was used as if it held an object. Find which value on that line was never set."),
    ("ArrayIndexOutOfBoundsException", r"Index (-?\d+) out of bounds for length (\d+)", "Position {0} was asked for, but the array has {1}. The first position is 0, so the last is its length minus 1."),
    ("IndexOutOfBoundsException", r"Index (-?\d+) out of bounds for length (\d+)", "Position {0} was asked for, but the list has {1}. The first position is 0, so the last is its size minus 1."),
    ("ClassCastException", r".*", "An object was treated as a type it isn't. Check it with instanceof before the cast."),
    ("NumberFormatException", r".*", "The text can't be turned into a number. Check what it really holds. It may be empty, or have spaces."),
    ("ArithmeticException", r"/ by zero", "A whole number is divided by zero. Check the divisor before dividing."),
    ("ClassNotFoundException", r"([\w.$]{1,80}).*", "Java can't find the class {0}. The library that holds it isn't on the class path, or the name is wrong."),
    ("ConcurrentModificationException", r".*", "A list was changed while it was being looped over. Use the iterator's remove(), or removeIf()."),
    ("StackOverflowError", r".*", "A method calls itself without ever stopping. Check the case that should end it."),
    ("OutOfMemoryError", r".*", "The program ran out of memory. Something keeps growing, or the limit is too low for the data."),
)  # fmt: skip
_RULES = tuple((name, re.compile(message, re.I), meaning) for name, message, meaning in _KNOWN)
# "TypeError: ...", "java.lang.NullPointerException", 'Exception in thread "main" ...'
_LINE = re.compile(
    r"^[ \t>]*(?P<before>[^\n]{0,120}?)"
    r"(?<![\w])(?:[a-z][\w]*\.){0,6}(?P<name>[A-Z]?\w*(?:Error|Exception))"
    r"(?P<colon>:[ \t]*)?(?P<message>[^\n]{0,400})$",
    re.M,
)
_PYTHON_AT = re.compile(r'File "([^"\n]{1,300})", line (\d{1,7})')
_JS_AT = re.compile(
    r"^\s*at (?:.{0,200}\()?([^()\n]{1,300}\.(?:[cm]?[jt]sx?)):(\d{1,7}):\d+\)?", re.M
)
_JAVA_AT = re.compile(r"^\s*at ([\w.$<>]{1,300})\((\w{1,100}\.java):(\d{1,7})\)", re.M)
_LIBRARY = ("java.", "javax.", "jdk.", "sun.", "org.springframework.", "org.junit.")


def explained(text: str) -> Explained | None:
    """The error the text shows, or None: it shows none, or one that isn't known here."""
    if len(text) > LONGEST:
        return None
    # Python and Java tell the real cause last, JavaScript has one only.
    for shown in reversed(list(_LINE.finditer(text))):
        if not shown["colon"] and not _frames(text):
            continue  # "what is a NullPointerException?"
        for name, message, meaning in _RULES:
            if shown["name"] != name:
                continue
            fits = message.match(shown["message"].strip())
            if fits is None:
                continue
            values = [" ".join((v or "").split())[:60] for v in fits.groups()]
            file, line = _where(text)
            return Explained(name, meaning.format(*values), file, line)
    return None


def about_an_error(text: str) -> Explained | None:
    """For a message that is an error and a few words about it, not code with one in it."""
    found = explained(text)
    if found is None:
        return None
    lines = text.strip().split("\n")
    shown = [
        i for i, line in enumerate(lines)
        if _LINE.match(line) or _frames(line) or line.startswith("Traceback")
    ]  # fmt: skip
    before, after = lines[: shown[0]], lines[shown[-1] + 1 :]
    around = len(" ".join(before)) <= _AROUND and len(" ".join(after)) <= _AROUND
    return found if around else None


def _frames(text: str) -> bool:
    return any(p.search(text) for p in (_PYTHON_AT, _JS_AT, _JAVA_AT))


def _where(text: str) -> tuple[str, int]:
    """The nearest place in the owner's own code, as far as that can be told."""
    if places := _PYTHON_AT.findall(text):
        own = [p for p in places if "site-packages" not in p[0] and not p[0].startswith("<")]
        file, line = (own or places)[-1]
    elif places := _JS_AT.findall(text):
        own = [p for p in places if "node_modules" not in p[0] and "node:" not in p[0]]
        file, line = (own or places)[0]
    elif frames := _JAVA_AT.findall(text[max(0, text.rfind("Caused by:")) :]):
        mine = [f for f in frames if not f[0].startswith(_LIBRARY)]
        _, file, line = (mine or frames)[0]
    else:
        return "", 0
    return re.split(r"[\\/]", file)[-1][:80], int(line)
