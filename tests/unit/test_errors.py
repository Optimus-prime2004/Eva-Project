"""What Eva says about an error message without a model."""

from __future__ import annotations

import time

import pytest

from eva.core.code.errors import about_an_error, explained

PYTHON = """Traceback (most recent call last):
  File "C:\\made-up\\shop\\app.py", line 12, in <module>
    total(cart)
  File "C:\\made-up\\venv\\Lib\\site-packages\\lib\\x.py", line 80, in total
    return prices["milk"]
KeyError: 'milk'
"""
SCRIPT = """TypeError: Cannot read properties of undefined (reading 'map')
    at List (node_modules/react/index.js:4:10)
    at Shop (/home/made-up/src/Shop.jsx:27:14)
"""
JAVA = """Exception in thread "main" java.lang.IllegalStateException: failed
\tat shop.Main.main(Main.java:9)
Caused by: java.lang.NullPointerException: Cannot invoke "Cart.size()" because "cart" is null
\tat java.util.Objects.requireNonNull(Objects.java:233)
\tat shop.Till.count(Till.java:41)
"""


@pytest.mark.parametrize(
    ("text", "name", "says", "where"),
    [
        (PYTHON, "KeyError", "no key 'milk'", ("app.py", 12)),
        (SCRIPT, "TypeError", "before the dot is undefined", ("Shop.jsx", 27)),
        (JAVA, "NullPointerException", "cart is null", ("Till.java", 41)),
        ("NameError: name 'totl' is not defined", "NameError", "the name totl", ("", 0)),
        ("TypeError: 'NoneType' object is not iterable", "TypeError", "The value is None", ("", 0)),
        ("TypeError: unsupported operand type(s) for +: 'int' and 'str'", "TypeError",
         "between int and str", ("", 0)),
        ("TypeError: add() missing 1 required positional argument: 'b'", "TypeError",
         "1 missing", ("", 0)),
        ("ModuleNotFoundError: No module named 'pandas'", "ModuleNotFoundError", "pandas", ("", 0)),
        ("AttributeError: 'str' object has no attribute 'push'", "AttributeError",
         "A str has nothing called push", ("", 0)),
        ("Error: listen EADDRINUSE: address already in use :::3000", "Error", "Port 3000", ("", 0)),
        ("SyntaxError: Unexpected token < in JSON at position 0", "SyntaxError",
         "should be JSON", ("", 0)),
        ("java.lang.ArrayIndexOutOfBoundsException: Index 5 out of bounds for length 5",
         "ArrayIndexOutOfBoundsException", "the array has 5", ("", 0)),
    ],
)  # fmt: skip
def test_it_names_the_cause_and_the_owners_own_line(text, name, says, where) -> None:
    found = explained(text)
    assert found is not None and found.name == name
    assert says in found.meaning and (found.file, found.line) == where
    assert "{" not in found.text


@pytest.mark.parametrize(
    "text",
    ["what is a NullPointerException in Java?", "Error: it went wrong", "MyError: name 'x' is not defined",
     "ValueError: the shop is closed", "I made an error: sorry", ""],
)  # fmt: skip
def test_nothing_is_guessed_about_others(text: str) -> None:
    assert explained(text) is None


def test_a_question_around_it_is_fine_but_a_program_is_not() -> None:
    assert about_an_error(f"what does this mean?\n{PYTHON}\nplease") is not None
    program = "\n".join(f"value_{i} = compute_{i}(value_{i})" for i in range(20))
    assert about_an_error(f"{program}\n{PYTHON}") is None


def test_a_long_text_does_not_hold_up_the_window() -> None:
    begin = time.perf_counter()
    for text in ("a.b." * 9000 + "Error", ("x" * 118 + "Error" + "\n") * 300, "at (" * 9000):
        explained(text)
    assert time.perf_counter() - begin < 1.5
