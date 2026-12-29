"""Validation and preview for app.open v1: starting one program that is on Eva's list.

A request names an entry of the list, never a command. Nothing is passed to the program.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from eva.core.domain.models import JsonValue, Preview
from eva.core.policy.decisions import Deny, Offer, PolicyContext
from eva.core.policy.preview import ORIGIN_LABELS
from eva.core.policy.reminders import THIS_PC, safe_to_display

_ID = re.compile(r"[a-z]{2,20}|own-[A-Z2-7]{26}|sys-[0-9a-f]{16}")
_STORE = re.compile(r"store:[A-Za-z0-9.\-]{3,50}_[a-z0-9]{13}![A-Za-z0-9._\-]{1,64}")
_PROGRAM = re.compile(r'[A-Za-z]:\\[^<>:"/|?*\x00-\x1f]+\.exe', re.I)


def valid_program(program: str) -> bool:
    """A full path of an .exe file, or a Store app's id; both can be shown as they are."""
    return bool(
        len(program) <= 260
        and (_PROGRAM.fullmatch(program) or _STORE.fullmatch(program))
        and safe_to_display(program)
        and ".." not in program
    )


def validate_open(params: Mapping[str, JsonValue], ctx: PolicyContext) -> Offer | Deny:
    app_id, name, program = (params.get(k) for k in ("app_id", "name", "program"))
    if (
        set(params) != {"app_id", "name", "program"}
        or not (isinstance(app_id, str) and _ID.fullmatch(app_id))
        or not (isinstance(name, str) and 0 < len(name) <= 60 and safe_to_display(name))
        or not (isinstance(program, str) and valid_program(program))
    ):
        return Deny("invalid_params", "That isn't a program Eva can open.")
    preview = Preview(
        title=f"Open {name}?",
        rows=(
            ("Program", name),
            ("Microsoft Store app", program.removeprefix("store:"))
            if program.startswith("store:")
            else ("File", program),
            ("Target", "This PC"),
            ("Effect", "Starts the program, as if you opened it from the Start menu"),
            ("Passed to it", "Nothing"),
            ("Data shared", "Nothing leaves this PC through Eva"),
            ("Cost", "None"),
            ("Requested from", ORIGIN_LABELS[ctx.origin]),
        ),
    )
    clean: dict[str, JsonValue] = {"app_id": app_id, "name": name, "program": program}
    return Offer("app.open", 1, clean, preview, THIS_PC)
