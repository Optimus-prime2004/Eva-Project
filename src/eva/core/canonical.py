"""Canonical JSON (RFC 8785 subset) and content digests.

Approvals bind to a SHA-256 digest of the canonical form, so Python and the future Java client
must produce identical bytes. Floats are forbidden (money is integer minor units), integers are
limited to the IEEE-754 safe range, keys are sorted by UTF-16 code units, strings are emitted as
UTF-8 with only the escapes JSON requires.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence

MAX_SAFE_INT = 2**53 - 1  # RFC 7493 I-JSON / ECMAScript Number.MAX_SAFE_INTEGER


class CanonicalError(ValueError):
    """The value cannot be represented canonically."""


def _utf16_key(s: str) -> bytes:
    return s.encode("utf-16-be")


def _string(s: str) -> str:
    try:
        s.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise CanonicalError("string contains a lone surrogate") from exc
    return json.dumps(s, ensure_ascii=False)


def _emit(value: object, out: list[str]) -> None:
    if value is None:
        out.append("null")
    elif value is True:
        out.append("true")
    elif value is False:
        out.append("false")
    elif isinstance(value, int):
        if abs(value) > MAX_SAFE_INT:
            raise CanonicalError("integer outside the safe range")
        out.append(str(value))
    elif isinstance(value, float):
        raise CanonicalError("floats are not allowed in canonical data")
    elif isinstance(value, str):
        out.append(_string(value))
    elif isinstance(value, Mapping):
        keys = list(value.keys())
        if not all(isinstance(k, str) for k in keys):
            raise CanonicalError("object keys must be strings")
        out.append("{")
        for i, key in enumerate(sorted(keys, key=_utf16_key)):
            if i:
                out.append(",")
            out.append(_string(key))
            out.append(":")
            _emit(value[key], out)
        out.append("}")
    elif isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        out.append("[")
        for i, item in enumerate(value):
            if i:
                out.append(",")
            _emit(item, out)
        out.append("]")
    else:
        raise CanonicalError(f"unsupported type {type(value).__name__}")


def canonical_json(value: object) -> bytes:
    out: list[str] = []
    _emit(value, out)
    return "".join(out).encode("utf-8")


def content_digest(value: object) -> bytes:
    return hashlib.sha256(canonical_json(value)).digest()
