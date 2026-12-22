"""Owner preferences. Only listed keys can be set; the deployment profile cannot be changed."""

from __future__ import annotations

from collections.abc import Callable

from eva.core.domain.models import JsonValue
from eva.core.ports import Store

# Win+Alt avoids the AltGr clash of Ctrl+Alt and the code-editor clash of Ctrl+Shift
# (ARCHITECTURE.md §9.5). If Windows refuses it, Settings says so and offers the others.
HOTKEY_CHOICES = ("Win+Alt+E", "Ctrl+Alt+Space", "Ctrl+Shift+Space")
DEFAULT_HOTKEY = HOTKEY_CHOICES[0]

_VALIDATORS: dict[str, Callable[[JsonValue], bool]] = {
    # None follows the Windows animation setting.
    "ui.reduce_motion": lambda v: v is None or isinstance(v, bool),
    "ui.hotkey": lambda v: isinstance(v, str) and v in HOTKEY_CHOICES,
}
DEFAULTS: dict[str, JsonValue] = {"ui.reduce_motion": None, "ui.hotkey": DEFAULT_HOTKEY}


class SettingError(ValueError):
    pass


class SettingsService:
    def __init__(self, store: Store, guard: Callable[[], None] = lambda: None) -> None:
        self._store = store
        self._guard = guard  # raises while Eva is locked

    def get(self, key: str) -> JsonValue:
        if key not in _VALIDATORS:
            raise SettingError(f"unknown setting {key!r}")
        with self._store.transaction() as tx:
            value = tx.get_setting(key)
        return DEFAULTS[key] if value is None else value

    def set(self, key: str, value: JsonValue) -> None:
        if key == "profile":
            raise SettingError("The personal build has one profile. Company mode does not exist.")
        validator = _VALIDATORS.get(key)
        if validator is None:
            raise SettingError(f"unknown setting {key!r}")
        if not validator(value):
            raise SettingError(f"invalid value for {key!r}")
        self._guard()
        with self._store.transaction() as tx:
            tx.set_setting(key, value)
