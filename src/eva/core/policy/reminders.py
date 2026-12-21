"""Validation and previews for reminder.create v1 and reminder.cancel v1."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from datetime import timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from eva.core.domain.models import JsonValue, Preview
from eva.core.policy.decisions import Clarify, Deny, Offer, PolicyContext
from eva.core.policy.preview import ORIGIN_LABELS, format_when
from eva.core.timeutil import parse_utc_iso, utc_iso

MAX_TEXT = 200
MAX_AHEAD = timedelta(days=366)
THIS_PC = "this_pc"

_ZONE_RE = re.compile(r"[A-Za-z_]+(?:/[A-Za-z0-9_+\-]+){0,2}")
_ID_RE = re.compile(r"[A-Z2-7]{26}")
# Bidirectional overrides and isolates can make a preview read differently from its data.
_BIDI_CONTROLS = {chr(c) for c in (*range(0x202A, 0x202F), *range(0x2066, 0x206A))}
_ALLOWED_FORMAT = {"\u200c", "\u200d"}  # ZWNJ / ZWJ are used in Tamil and other Indic scripts


def _invalid(message: str) -> Deny:
    return Deny("invalid_params", message)


def clean_text(raw: object) -> str | Deny:
    if not isinstance(raw, str):
        return _invalid("Reminder text must be text.")
    text = raw.strip()
    if not text:
        return _invalid("Reminder text is empty.")
    if len(text) > MAX_TEXT:
        return _invalid(f"Reminder text is longer than {MAX_TEXT} characters.")
    for ch in text:
        if ch in _BIDI_CONTROLS:
            return _invalid("Reminder text contains direction-override characters.")
        cat = unicodedata.category(ch)
        if cat == "Cc" or (cat == "Cf" and ch not in _ALLOWED_FORMAT):
            return _invalid("Reminder text contains control characters.")
    return text


def _zone(raw: object) -> str | Deny:
    if not isinstance(raw, str) or not _ZONE_RE.fullmatch(raw):
        return _invalid("Unknown time zone.")
    try:
        ZoneInfo(raw)
    except ZoneInfoNotFoundError, ValueError:
        return _invalid("Unknown time zone.")
    return raw


def _exact_keys(params: Mapping[str, JsonValue], keys: set[str]) -> Deny | None:
    if set(params) != keys:
        return _invalid("Unexpected or missing fields.")
    return None


def validate_create(params: Mapping[str, JsonValue], ctx: PolicyContext) -> Offer | Deny | Clarify:
    if (bad := _exact_keys(params, {"text", "due_at_utc", "zone"})) is not None:
        return bad
    text = clean_text(params["text"])
    if isinstance(text, Deny):
        return text
    zone = _zone(params["zone"])
    if isinstance(zone, Deny):
        return zone
    raw_due = params["due_at_utc"]
    if not isinstance(raw_due, str):
        return _invalid("Due time must be a timestamp.")
    try:
        due = parse_utc_iso(raw_due)
    except ValueError:
        return _invalid("Due time is not a valid timestamp.")
    if due <= ctx.now:
        return Clarify("That time has already passed. What time should I use instead?")
    if due - ctx.now > MAX_AHEAD:
        return _invalid("Reminders can be at most 366 days ahead.")
    preview = Preview(
        title="Create a reminder?",
        rows=(
            ("Reminder", text),
            ("When", format_when(due, zone, ctx.now)),
            ("Repeats", "No"),
            ("Where it shows", "In Eva on this PC, while Eva is running"),
            ("Data shared", "Nothing leaves this PC"),
            ("Cost", "None"),
            ("Requested from", ORIGIN_LABELS[ctx.origin]),
        ),
    )
    normalized: dict[str, JsonValue] = {"text": text, "due_at_utc": utc_iso(due), "zone": zone}
    return Offer("reminder.create", 1, normalized, preview, THIS_PC)


def validate_cancel(params: Mapping[str, JsonValue], ctx: PolicyContext) -> Offer | Deny | Clarify:
    if (bad := _exact_keys(params, {"reminder_id", "title", "due_at_utc", "zone"})) is not None:
        return bad
    rid = params["reminder_id"]
    if not isinstance(rid, str) or not _ID_RE.fullmatch(rid):
        return _invalid("Unknown reminder.")
    title = clean_text(params["title"])
    if isinstance(title, Deny):
        return title
    zone = _zone(params["zone"])
    if isinstance(zone, Deny):
        return zone
    raw_due = params["due_at_utc"]
    if not isinstance(raw_due, str):
        return _invalid("Due time must be a timestamp.")
    try:
        due = parse_utc_iso(raw_due)
    except ValueError:
        return _invalid("Due time is not a valid timestamp.")
    preview = Preview(
        title="Cancel a reminder?",
        rows=(
            ("Reminder", title),
            ("When", format_when(due, zone, ctx.now)),
            ("Effect", "The reminder will not be shown"),
            ("Data shared", "Nothing leaves this PC"),
            ("Cost", "None"),
            ("Requested from", ORIGIN_LABELS[ctx.origin]),
        ),
    )
    normalized: dict[str, JsonValue] = {
        "reminder_id": rid,
        "title": title,
        "due_at_utc": utc_iso(due),
        "zone": zone,
    }
    return Offer("reminder.cancel", 1, normalized, preview, THIS_PC)
