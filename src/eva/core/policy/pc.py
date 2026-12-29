"""Validation and preview for pc.control v1: one small, named control of this PC.

Every value is exact: "louder" was turned into the new volume before anybody is asked.
"""

from __future__ import annotations

from collections.abc import Mapping

from eva.core.domain.models import JsonValue, Preview
from eva.core.policy.apps import valid_program
from eva.core.policy.decisions import Deny, Offer, PolicyContext
from eva.core.policy.preview import ORIGIN_LABELS
from eva.core.policy.reminders import THIS_PC, safe_to_display

DARKEST = 5  # a black screen couldn't be read to undo it
MEDIA = {
    "play_pause": "Play or pause the media",
    "next": "Go to the next track",
    "previous": "Go to the previous track",
}
WINDOW = {
    "minimise": "Minimise {name}",
    "restore": "Bring back {name}",
    "switch": "Switch to {name}",
    "close": "Close {name}",
}
# The pages of Windows' settings that Eva knows. Opening one changes nothing.
PAGES = {
    "": "Windows settings",
    "bluetooth": "Bluetooth settings",
    "network-wifi": "Wi-Fi settings",
    "network-status": "Network settings",
    "display": "Display settings",
    "nightlight": "Night light settings",
    "sound": "Sound settings",
    "notifications": "Notification settings",
    "powersleep": "Power and sleep settings",
    "batterysaver": "Battery settings",
    "storagesense": "Storage settings",
    "appsfeatures": "Installed apps settings",
    "defaultapps": "Default apps settings",
    "startupapps": "Startup apps settings",
    "windowsupdate": "Windows Update settings",
    "personalization": "Personalisation settings",
    "dateandtime": "Date and time settings",
    "regionlanguage": "Language settings",
    "mousetouchpad": "Mouse settings",
    "privacy-microphone": "Microphone privacy settings",
    "about": "About this PC",
}
# May be done without asking each time, once the owner switched that on with Windows Hello.
# Closing a program never is: unsaved work could be lost.
QUICK = ("volume", "mute", "brightness", "media", "window", "minimise_all", "settings")


def quick(params: Mapping[str, JsonValue]) -> bool:
    return params.get("do") in QUICK and params.get("value") != "close"


def validate_pc(params: Mapping[str, JsonValue], ctx: PolicyContext) -> Offer | Deny:
    do, value, name, program = (params.get(k) for k in ("do", "value", "name", "program"))
    title = None
    if set(params) != {"do", "value", "name", "program"}:
        return _bad()
    if not (isinstance(do, str) and isinstance(name, str) and isinstance(program, str)):
        return _bad()
    effect = "Changes it now. You can change it back the same way."
    number = value if isinstance(value, int) and not isinstance(value, bool) else None
    if do == "volume" and number is not None and 0 <= number <= 100:
        title = f"Set the volume to {number}%"
    elif do == "mute" and number in (0, 1):
        title = "Mute the sound" if number else "Unmute the sound"
    elif do == "brightness" and number is not None and DARKEST <= number <= 100:
        title = f"Set the brightness to {number}%"
    elif do == "media" and value in MEDIA:
        title = MEDIA[str(value)]
        effect = "Presses that media key. The program that plays something answers it."
    elif do == "minimise_all" and value == "":
        title = "Minimise all windows"
    elif do == "settings" and value in PAGES:
        title = f"Open {PAGES[str(value)]}"
        effect = "Shows that page. It changes no setting."
    if do == "window":
        if value not in WINDOW or not valid_program(program):
            return _bad()
        if not (0 < len(name) <= 60 and safe_to_display(name)):
            return _bad()
        title = WINDOW[str(value)].format(name=name)
        if value == "close":
            effect = (
                "Asks it to close all its windows, like pressing X. It may ask you to save first. "
                "Work that it doesn't ask about can be lost."
            )
    elif name or program:
        return _bad()
    if title is None:
        return _bad()
    rows = [("Action", title)]
    if program:
        rows.append(("Program", program.removeprefix("store:")))
    rows += [
        ("Target", "This PC"),
        ("Effect", effect),
        ("Data shared", "Nothing leaves this PC"),
        ("Cost", "None"),
        ("Requested from", ORIGIN_LABELS[ctx.origin]),
    ]
    clean: dict[str, JsonValue] = {"do": do, "value": value, "name": name, "program": program}
    return Offer("pc.control", 1, clean, Preview(title=f"{title}?", rows=tuple(rows)), THIS_PC)


def _bad() -> Deny:
    return Deny("invalid_params", "That isn't something Eva can do on this PC.")
