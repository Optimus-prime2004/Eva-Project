from __future__ import annotations

import hashlib

import pytest

from eva.core.canonical import CanonicalError, canonical_json, content_digest


def test_keys_sorted_and_compact() -> None:
    assert canonical_json({"b": 1, "a": [True, None, "x"]}) == b'{"a":[true,null,"x"],"b":1}'


def test_keys_sorted_by_utf16_code_units() -> None:
    # U+E000 sorts before U+1F600 (surrogate pair D83D...) in UTF-16 even though it is lower
    # in code points the other way round: RFC 8785 requires UTF-16 ordering.
    data = {"\U0001f600": 1, "\ue000": 2}
    assert canonical_json(data) == '{"\U0001f600":1,"\ue000":2}'.encode()


def test_canonical_preserves_tamil() -> None:
    out = canonical_json({"text": "காலை வணக்கம்"})
    assert out == '{"text":"காலை வணக்கம்"}'.encode()
    assert b"\\u" not in out


def test_control_characters_escaped_lowercase() -> None:
    assert canonical_json("a\x01b\n") == b'"a\\u0001b\\n"'


@pytest.mark.parametrize("bad", [1.5, {"x": 0.0}, [float("nan")]])
def test_floats_rejected(bad: object) -> None:
    with pytest.raises(CanonicalError):
        canonical_json(bad)


@pytest.mark.parametrize("bad", [2**53, -(2**53), 2**53 + 1])
def test_ints_outside_safe_range_rejected(bad: int) -> None:
    # RFC 7493 / ECMAScript safe integers: |n| <= 2**53 - 1. 2**53 and 2**53 + 1 collapse to the
    # same IEEE-754 double in other parsers, which would let two inputs share one digest.
    with pytest.raises(CanonicalError):
        canonical_json(bad)


def test_largest_safe_int_accepted() -> None:
    assert canonical_json(2**53 - 1) == b"9007199254740991"
    assert canonical_json(-(2**53 - 1)) == b"-9007199254740991"


def test_non_string_keys_rejected() -> None:
    with pytest.raises(CanonicalError):
        canonical_json({1: "a"})


def test_lone_surrogate_rejected() -> None:
    with pytest.raises(CanonicalError):
        canonical_json("\ud800")


def test_unsupported_types_rejected() -> None:
    with pytest.raises(CanonicalError):
        canonical_json({"s": {1, 2}})


def test_tuples_serialise_as_arrays() -> None:
    assert canonical_json(("a", 1)) == b'["a",1]'


def test_digest_is_sha256_of_canonical_form() -> None:
    obj = {"b": 1, "a": "x"}
    assert content_digest(obj) == hashlib.sha256(b'{"a":"x","b":1}').digest()


def test_digest_changes_with_any_field() -> None:
    assert content_digest({"a": "x"}) != content_digest({"a": "y"})
