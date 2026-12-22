"""Owner preferences. Only listed keys can be set; the deployment profile cannot be changed.

Plain preferences live in the settings table. The optional display name is personal, so it is
stored encrypted (private_settings) and, like every change, refused while Eva is locked.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable

from eva.core.domain.models import JsonValue
from eva.core.ports import Store
from eva.core.services.identity import Proof

# Win+Alt avoids the AltGr clash of Ctrl+Alt and the code-editor clash of Ctrl+Shift
# (ARCHITECTURE.md §9.5). If Windows refuses it, Settings says so and offers the others.
HOTKEY_CHOICES = ("Win+Alt+E", "Ctrl+Alt+Space", "Ctrl+Shift+Space")
DEFAULT_HOTKEY = HOTKEY_CHOICES[0]
HOTKEY_MODIFIERS = ("Ctrl", "Alt", "Shift", "Win")
_HOTKEY_KEY = re.compile(r"[A-Z0-9]|F(?:[1-9]|1[0-2])|Space")

THEMES = ("dark", "light", "system")
TEXT_SCALES = (90, 100, 112, 125)
_POSITION_LIMIT = 100_000

# Retention periods in days: key suffix -> (choices, default). Active reminders are never removed.
RETENTION_CHOICES: dict[str, tuple[tuple[int, ...], int]] = {
    "reminders_done": ((7, 30, 90, 365), 30),
    "reminders_canceled": ((7, 30, 90), 7),
    "requests_closed": ((7, 30, 90), 7),
    "requests_completed": ((7, 30, 90, 365), 30),
    "activity": ((30, 90, 180, 365), 90),
}

DISPLAY_NAME_KEY = "profile.display_name"
DISPLAY_NAME_MAX = 40
_NAME_PUNCTUATION = frozenset(" -'.\u2019")


def valid_hotkey(value: JsonValue) -> bool:
    """Two or more distinct modifiers and one letter, digit, F1-F12 or Space, as "Ctrl+Alt+K".

    One modifier is refused: Alt+F4 or Win+L style shortcuts belong to Windows and other apps.
    """
    if not isinstance(value, str):
        return False
    *mods, key = value.split("+")
    return (
        len(mods) >= 2
        and len(set(mods)) == len(mods)
        and all(m in HOTKEY_MODIFIERS for m in mods)
        and _HOTKEY_KEY.fullmatch(key) is not None
    )


def _position(value: JsonValue) -> bool:
    if value is None:
        return True
    return (
        isinstance(value, list)
        and len(value) == 2
        and all(type(v) is int and abs(v) <= _POSITION_LIMIT for v in value)
    )


def _bool(value: JsonValue) -> bool:
    return isinstance(value, bool)


def _choice(choices: tuple[object, ...]) -> Callable[[JsonValue], bool]:
    return lambda v: type(v) in (int, str) and v in choices


_VALIDATORS: dict[str, Callable[[JsonValue], bool]] = {
    # None follows the Windows animation setting.
    "ui.reduce_motion": lambda v: v is None or isinstance(v, bool),
    "ui.hotkey": valid_hotkey,
    "ui.theme": _choice(THEMES),
    "ui.text_scale": _choice(TEXT_SCALES),
    "ui.sidebar_collapsed": _bool,
    "ui.quick_ask_on_top": _bool,
    "ui.quick_ask_pos": _position,
    "ui.onboarded": _bool,
    **{f"retention.{k}": _choice(choices) for k, (choices, _) in RETENTION_CHOICES.items()},
}
DEFAULTS: dict[str, JsonValue] = {
    "ui.reduce_motion": None,
    "ui.hotkey": DEFAULT_HOTKEY,
    "ui.theme": "system",
    "ui.text_scale": 100,
    "ui.sidebar_collapsed": False,
    "ui.quick_ask_on_top": True,
    "ui.quick_ask_pos": None,
    "ui.onboarded": False,
    **{f"retention.{k}": default for k, (_, default) in RETENTION_CHOICES.items()},
}


class SettingError(ValueError):
    pass


def clean_display_name(name: str | None) -> str | None:
    """NFC, trimmed, at most 40 characters of letters, marks, spaces and - ' . only.

    Blank means no name. Anything else (digits, symbols, controls, bidi overrides) is refused.
    """
    if name is None:
        return None
    text = unicodedata.normalize("NFC", name).strip()
    if not text:
        return None
    if len(text) > DISPLAY_NAME_MAX:
        raise SettingError("A name can be at most 40 characters.")
    for char in text:
        category = unicodedata.category(char)
        if not (category[0] in "LM" or char in _NAME_PUNCTUATION):
            raise SettingError("A name can use letters, spaces, hyphens and apostrophes only.")
    return text


class SettingsService:
    def __init__(
        self,
        store: Store,
        guard: Callable[[], None] = lambda: None,
        private_guard: Callable[[], None] | None = None,
        authorize: Callable[[str, JsonValue, Proof | None], None] = lambda _k, _v, _p: None,
    ) -> None:
        """``guard`` raises while Eva is locked, ``private_guard`` also until an owner is set up,
        and ``authorize`` when a sensitive change comes without the owner's proof."""
        self._store = store
        self._guard = guard
        self._private_guard = private_guard or guard
        self._authorize = authorize

    def get(self, key: str) -> JsonValue:
        if key not in _VALIDATORS:
            raise SettingError(f"unknown setting {key!r}")
        with self._store.transaction() as tx:
            value = tx.get_setting(key)
        return DEFAULTS[key] if value is None else value

    def is_sensitive(self, key: str, value: JsonValue) -> bool:
        """Keeping things for a shorter time deletes them sooner, so it needs the owner."""
        current = self.get(key)
        if not key.startswith("retention."):
            return False
        return not (isinstance(value, int) and isinstance(current, int) and value >= current)

    def set(self, key: str, value: JsonValue, proof: Proof | None = None) -> None:
        if key == "profile":
            raise SettingError("The personal build has one profile. Company mode does not exist.")
        validator = _VALIDATORS.get(key)
        if validator is None:
            raise SettingError(f"unknown setting {key!r}")
        if not validator(value):
            raise SettingError(f"invalid value for {key!r}")
        (self._guard if key.startswith("ui.") else self._private_guard)()
        if self.is_sensitive(key, value):
            self._authorize(key, value, proof)
        with self._store.transaction() as tx:
            tx.set_setting(key, value)

    def display_name(self) -> str | None:
        self._private_guard()
        with self._store.transaction() as tx:
            value = tx.get_private_setting(DISPLAY_NAME_KEY)
        return value if isinstance(value, str) else None

    def set_display_name(self, name: str | None) -> None:
        cleaned = clean_display_name(name)
        self._private_guard()
        with self._store.transaction() as tx:
            tx.set_private_setting(DISPLAY_NAME_KEY, cleaned)
