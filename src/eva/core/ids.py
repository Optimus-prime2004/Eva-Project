"""Random identifiers. Request ids carry 128 bits from the OS CSPRNG."""

from __future__ import annotations

import base64
import secrets


def _b32(raw: bytes) -> str:
    return base64.b32encode(raw).decode("ascii").rstrip("=")


def new_id() -> str:
    """26-character base32 id (128 random bits)."""
    return _b32(secrets.token_bytes(16))


def display_id(identifier: str) -> str:
    """Short, readable form for people: first 12 characters in groups of four."""
    head = identifier[:12]
    return "-".join(head[i : i + 4] for i in range(0, 12, 4))


def receipt_id() -> str:
    """Receipt reference shown in the activity history, e.g. R-K7Q2M4XA."""
    return "R-" + _b32(secrets.token_bytes(5))
