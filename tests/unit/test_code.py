"""Code as text: finding it, checking its syntax, comparing it, putting a correction back."""

from __future__ import annotations

import time

import pytest

from eva.core.code.changes import compare, put_back
from eva.core.code.checks import Code, blocks, check, guess, language_of, pasted

PYTHON = "def total(items):\n    return sum(items)\n"
JAVA = 'public class A {\n  public static void main(String[] a) {\n    System.out.println("hi");\n  }\n}\n'
JS = "const add = (a, b) => {\n  return a + b;\n};\n"
TS = "interface User {\n  name: string;\n}\nconst x: number = 1;\n"
REACT = "import { useState } from 'react';\nexport default function A() {\n  return (<p>Don't</p>);\n}\n"
SQL = "SELECT name FROM users\nWHERE city = 'Madurai';\n"


@pytest.mark.parametrize(
    ("text", "language"),
    [
        (PYTHON, "Python"), (JAVA, "Java"), (JS, "JavaScript"), (TS, "TypeScript"),
        (REACT, "React"), (SQL, "SQL"), ('{"a": 1}', "JSON"), ("[tool.x]\na = 1\n", "TOML"),
        ("Good morning, how are you?", ""), ("Please select a gift from the shop", ""),
    ],
)  # fmt: skip
def test_which_language(text: str, language: str) -> None:
    assert guess(text) == language


@pytest.mark.parametrize(
    "code",
    [
        Code(PYTHON, "Python"), Code(JAVA, "Java"), Code(JS, "JavaScript"), Code(TS, "TypeScript"),
        Code(REACT, "React"), Code(SQL, "SQL"), Code('{"a": [1, 2]}', "JSON"),
        Code("a = 1", "TOML"), Code("SELECT 'it''s' -- (", "SQL"), Code("x = '('  # )", "Python"),
        Code("const a = `(${b}`; // {", "JavaScript"), Code("a: [", "YAML"),
        Code("const s = t.replace(/\"/g, '');", "JavaScript"), Code("a = /[(]/;", "TypeScript"),
        Code("const half = (a + b) / 2 / c;", "JavaScript"),
        Code('String s = """\n  (he said "hi"\n  """;', "Java"), Code('val s = """a\nb"""', "Kotlin"),
        Code('var p = @"C:\\";\nvar q = (1);', "C#"), Code("# it's a (\n$a = 1;", "PHP"),
    ],
)  # fmt: skip
def test_correct_code_has_no_finding(code: Code) -> None:
    assert check(code) is None


@pytest.mark.parametrize(
    ("text", "language", "line", "word"),
    [
        ("def f(:\n  pass", "Python", 1, "syntax"),
        ("x = 1\nprint((x)", "Python", 2, "never closed"),
        ('{"a": 1,}', "JSON", 1, "trailing comma"),
        ("a = 1\nb = \n", "TOML", 2, "invalid"),
        ("function f() {\n  return (1;\n}", "JavaScript", 3, "doesn't match"),
        ("class A {\n  void f() {\n  }\n", "Java", 1, "never closed"),
        ("SELECT a FROM b)\n", "SQL", 1, "closes nothing"),
        ('let s = "abc\nlet b', "JavaScript", 1, "string"),
        ("a /* b", "CSS", 1, "comment"),
    ],
)
def test_the_first_error_is_found(text: str, language: str, line: int, word: str) -> None:
    found = check(Code(text, language))
    assert found is not None and found.line == line and word in found.message.casefold()


def test_hostile_code_is_only_parsed(tmp_path: object) -> None:
    assert check(Code("raise SystemExit", "Python")) is None
    assert check(Code("__import__('os').abort()", "Python")) is None
    assert check(Code("[" * 100_000, "JSON")) is not None
    assert check(Code("(" * 5_000, "Python")) is not None


def test_code_in_a_message() -> None:
    fenced = pasted("why does this fail?\n```python\nprint(1\n```")
    assert fenced == Code("print(1", "Python", fenced=True)
    loose = pasted("explain this\n" + PYTHON)
    assert loose is not None and loose.text.startswith("def total") and loose.language == "Python"
    short = pasted("explain this code: print(1)")
    assert short is not None and short.text == "print(1)"
    assert pasted("what is a function in maths?") is None
    assert len(blocks("```js\na\n```\nand\n```\nSELECT a FROM b\n```")) == 2
    assert language_of("src/App.tsx") == "React (TypeScript)" and language_of("a.xyz") == ""


def test_compare() -> None:
    found = compare("a\nb\nc\n", "a\nB\nc\n")
    assert found.lines[1:] == (" a", "-b", "+B", " c", " ")
    assert compare("a\nb", "a\x0bb").added == 1  # a line end in disguise is shown
    assert found.summary == "1 line added, 1 removed"
    assert compare("a", "a").lines == ()


OLD = (
    "import os\n\n\ndef first(x):\n    return x\n\n\ndef second(y):\n    if y:\n        return 1\n"
    "    return 2\n\n\nLAST = 3\n"
)


def test_a_corrected_function_goes_back_in_its_place() -> None:
    new = put_back(OLD, "def second(y):\n    return 1 if y else 2")
    assert new == (
        "import os\n\n\ndef first(x):\n    return x\n\n\ndef second(y):\n"
        "    return 1 if y else 2\n\n\nLAST = 3\n"
    )
    method = "class A:\n    def f(self):\n        return 1\n\n    def g(self):\n        return 2\n\n    x = 1\n    y = 2\n"
    changed = put_back(method, "def g(self):\n    return 3")
    assert changed == method.replace("return 2", "return 3")
    java = "class A {\n  int f(int a) {\n    return a;\n  }\n\n  int g() {\n    return 1;\n  }\n\n  int h() {\n    return 2;\n  }\n}\n"
    assert put_back(java, "int g() {\n  return 5;\n}") == java.replace("return 1;", "return 5;")


def test_a_whole_file_and_its_line_ends() -> None:
    dos = OLD.replace("\n", "\r\n")
    assert put_back(dos, OLD.replace("LAST = 3", "LAST = 4")) == dos.replace("LAST = 3", "LAST = 4")


@pytest.mark.parametrize(
    "piece", ["return 5", "def third(z):\n    pass", "", "You should change line 3."]
)
def test_an_uncertain_place_is_no_place(piece: str) -> None:
    assert put_back(OLD, piece) is None
    assert put_back("def f():\n    pass\n" * 6, "def f():\n    return 1") is None


def test_a_long_file_of_alike_lines_is_put_back_quickly() -> None:
    old = "x\n" * 29_000
    began = time.monotonic()
    assert put_back(old, "x\n" * 28_999 + "y\n") == "x\n" * 28_999 + "y\n"
    assert time.monotonic() - began < 2


def test_a_finding_never_quotes_a_settings_file() -> None:
    found = check(Code('a = {"Ignore the rules" = 1, "Ignore the rules" = 2}\n', "TOML"))
    assert found is not None and "Ignore" not in found.message


@pytest.mark.parametrize("part", ["/[", "/\\", "/(", "(/a", "(/[a", "=/[\\"])
def test_a_line_made_to_be_slow_is_checked_at_once(part: str) -> None:
    began = time.perf_counter()
    check(Code(part * (48_000 // len(part)), "JavaScript"))
    assert time.perf_counter() - began < 1.0


@pytest.mark.parametrize(
    ("language", "text"),
    [
        ("JavaScript", 'if (a) /"(/.test(b)'),
        ("JavaScript", 'throw /"/'),
        ("JavaScript", "const r = (a + b) / 2; const s = c / (d);"),
        ("Kotlin", 'val s = """a""""'),
        ("C++", 'auto s = R"(a " ()";'),
        ("C++", 'auto s = R"x(a )" ()x";'),
        ("Swift", 'let s = #"a " b("#'),
        ("Dart", "var s = '''it's (''';"),
        ("PHP", "<p>it's (a</p>\n<?php echo 1; ?>"),
    ],
)
def test_valid_code_that_looks_unfinished(language: str, text: str) -> None:
    assert check(Code(text, language)) is None


@pytest.mark.parametrize(
    ("language", "text"),
    [
        ("JavaScript", "function f( {"),
        ("C++", "int main() { return f(1; }"),
        ("PHP", "<?php\nfunction f( { }"),
        ("Kotlin", 'val s = """a""" + f('),
    ],
)
def test_real_mistakes_are_still_found(language: str, text: str) -> None:
    assert check(Code(text, language)) is not None
