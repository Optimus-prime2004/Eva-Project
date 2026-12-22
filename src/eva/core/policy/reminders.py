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
# Allow-list of Unicode general categories for text that appears in an approval preview:
# letters, marks, numbers, punctuation, symbols and the ordinary space separator. Everything
# else (controls, line/paragraph separators, bidi overrides, private-use, unassigned) could make a
# preview display differently from the data it approves.
_ALLOWED_CATEGORY_PREFIXES = ("L", "M", "N", "P", "S")
_ALLOWED_EXTRA = {"\u200c", "\u200d"}  # ZWNJ / ZWJ are used in Tamil and other Indic scripts
_EMOJI_SELECTORS = {"\ufe0e", "\ufe0f"}  # allowed only directly after a symbol
MAX_COMBINING_RUN = 3

# Unicode Default_Ignorable_Code_Point (DerivedCoreProperties) plus U+2800 (braille blank, which
# renders as empty space). These are invisible, so two different texts could look identical.
_INVISIBLE_RANGES = (
    (0x00AD, 0x00AD), (0x034F, 0x034F), (0x061C, 0x061C), (0x115F, 0x1160),
    (0x17B4, 0x17B5), (0x180B, 0x180F), (0x200B, 0x200F), (0x202A, 0x202E),
    (0x2060, 0x206F), (0x2800, 0x2800), (0x3164, 0x3164), (0xFE00, 0xFE0F),
    (0xFEFF, 0xFEFF), (0xFFA0, 0xFFA0), (0xFFF0, 0xFFF8), (0x1BCA0, 0x1BCA3),
    (0x1D173, 0x1D17A), (0xE0000, 0xE0FFF),
)  # fmt: skip


def _invalid(message: str) -> Deny:
    return Deny("invalid_params", message)


def _invisible(cp: int) -> bool:
    return any(lo <= cp <= hi for lo, hi in _INVISIBLE_RANGES)


def _visible_categories_only(text: str) -> bool:
    previous_cat = ""
    for ch in text:
        cat = unicodedata.category(ch)
        if ch in _EMOJI_SELECTORS:
            if not previous_cat.startswith("S"):
                return False
        elif ch not in _ALLOWED_EXTRA and (
            _invisible(ord(ch)) or not (cat == "Zs" or cat.startswith(_ALLOWED_CATEGORY_PREFIXES))
        ):
            return False
        previous_cat = cat
    return True


def _combining_runs_short(text: str) -> bool:
    """At most MAX_COMBINING_RUN marks per visible base character, and no orphan marks.

    Measured on the fully decomposed form so precomposed letters count their own marks.
    Joiners and emoji selectors are neutral: they neither reset the count nor act as a base.
    """
    run = 0
    has_base = False
    for ch in unicodedata.normalize("NFD", text):
        cat = unicodedata.category(ch)
        if cat.startswith("M"):
            if not has_base:
                return False
            run += 1
            if run > MAX_COMBINING_RUN:
                return False
        elif ch in _ALLOWED_EXTRA or ch in _EMOJI_SELECTORS:
            continue
        else:
            run = 0
            has_base = cat != "Zs"
    return True


def _safe_to_display(text: str) -> bool:
    return _visible_categories_only(text) and _combining_runs_short(text)


def clean_text(raw: object) -> str | Deny:
    if not isinstance(raw, str):
        return _invalid("Reminder text must be text.")
    text = unicodedata.normalize("NFC", raw).strip()
    if not text:
        return _invalid("Reminder text is empty.")
    if len(text) > MAX_TEXT:
        return _invalid(f"Reminder text is longer than {MAX_TEXT} characters.")
    if not _safe_to_display(text):
        return _invalid("Reminder text contains characters that can't be shown safely.")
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
            ("Target", "Eva's reminder list on this PC"),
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
            ("Target", "This reminder in Eva on this PC"),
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
