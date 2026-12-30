"""Owner preferences. Only listed keys can be set; the deployment profile cannot be changed.

Plain preferences live in the settings table. The optional display name is personal, so it is
stored encrypted (private_settings) and, like every change, refused while Eva is locked.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable

from eva.core.ai.dialogue import LANGUAGES, LENGTHS, STYLES
from eva.core.assistant.briefing import PARTS, USUAL
from eva.core.domain.models import JsonValue
from eva.core.ports import Store, Tx
from eva.core.services.identity import Proof

# Win+Alt avoids the AltGr clash of Ctrl+Alt and the code-editor clash of Ctrl+Shift
# (ARCHITECTURE.md §9.5). If Windows refuses it, Settings says so and offers the others.
HOTKEY_CHOICES = ("Win+Alt+E", "Ctrl+Alt+Space", "Ctrl+Shift+Space")
DEFAULT_HOTKEY = HOTKEY_CHOICES[0]
HOTKEY_MODIFIERS = ("Ctrl", "Alt", "Shift", "Win")
_HOTKEY_KEY = re.compile(r"[A-Z0-9]|F(?:[1-9]|1[0-2])|Space")

THEMES = ("dark", "violet", "light", "system")
LAYOUTS = ("centre", "workspace")
CORE_QUALITIES = ("auto", "high", "medium", "low", "still")
SOUND_SETS = ("minimal", "cinematic", "professional")
SOUND_EVENTS = (
    "startup", "activate", "listen", "listened", "recognised", "confirm", "success", "error",
    "reminder", "lock", "unlock", "shutdown",
)  # fmt: skip
AI_PROVIDERS = ("off", "ollama")
MICROPHONE = "voice.microphone"
SCREEN = "screen.on"
WAKE, CLAP = "hands.wake", "hands.clap"  # the microphone stays open while Eva waits
OWNER_ONLY, OWNER_LEVEL = "hands.owner", "hands.owner_level"  # answer only the owner's voice
QUICK = "pc.quick"  # small, reversible controls of this PC without asking each time
LIVE = "live.on"  # may ask public services on the internet
SENSES = (MICROPHONE, SCREEN, WAKE, CLAP, QUICK, LIVE)  # switching one on needs the owner
_MODEL = re.compile(r"[A-Za-z0-9][\w.\-/]{0,80}(?::[\w.\-]{1,60})?")
_DEVICE = re.compile(r"[^\x00-\x1f]{0,64}")
# Appearance and behaviour that say nothing about the owner: only a lock keeps them from changing.
_OPEN = ("ui.", "ai.", "voice.", "sound.", "core.", "hands.")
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
BRIEFING = "brief.parts"  # what the daily briefing tells
PLACE_KEY = "profile.place"  # where the owner usually is, for the weather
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


HANDS_HOTKEY = "Win+Alt+V"
KEEP_MINUTES = (0, 1, 5, 15, 30)  # how long a model stays in memory after an answer


def _bool(value: JsonValue) -> bool:
    return isinstance(value, bool)


def _choice(choices: tuple[object, ...]) -> Callable[[JsonValue], bool]:
    return lambda v: type(v) in (int, str) and v in choices


def _whole(low: int, high: int) -> Callable[[JsonValue], bool]:
    return lambda v: type(v) is int and low <= v <= high


def _text(pattern: re.Pattern[str], *, empty: bool = True) -> Callable[[JsonValue], bool]:
    return lambda v: isinstance(v, str) and ((empty and v == "") or bool(pattern.fullmatch(v)))


def _muted(value: JsonValue) -> bool:
    return isinstance(value, list) and all(v in SOUND_EVENTS for v in value) and len(value) <= 20


_VALIDATORS: dict[str, Callable[[JsonValue], bool]] = {
    LIVE: lambda v: isinstance(v, bool),
    BRIEFING: lambda v: isinstance(v, list) and all(p in PARTS for p in v) and len(v) <= len(PARTS),
    # None follows the Windows animation setting.
    "ui.reduce_motion": lambda v: v is None or isinstance(v, bool),
    "ui.hotkey": valid_hotkey,
    "ui.theme": _choice(THEMES),
    "ui.text_scale": _choice(TEXT_SCALES),
    "ui.sidebar_collapsed": _bool,
    "ui.quick_ask_on_top": _bool,
    "ui.quick_ask_pos": _position,
    "ui.onboarded": _bool,
    "ui.layout": _choice(LAYOUTS),
    "ui.floating": _bool,
    "ui.floating_pos": _position,
    "ui.floating_on_top": _bool,
    "ui.floating_size": _choice((72, 96, 128)),
    "ui.floating_opacity": _whole(40, 100),
    "core.quality": _choice(CORE_QUALITIES),
    "core.glow": _whole(0, 150),
    "core.saver": _bool,
    "ai.provider": _choice(AI_PROVIDERS),
    "ai.model": _text(_MODEL),
    "ai.language": _choice(LANGUAGES),
    "ai.length": _choice(LENGTHS),
    "ai.style": _choice(STYLES),
    "ai.use_memory": _bool,
    "ai.think": _bool,
    "ai.keep_minutes": _choice(KEEP_MINUTES),
    MICROPHONE: _bool,
    SCREEN: _bool,
    WAKE: _bool,
    CLAP: _bool,
    QUICK: _bool,
    "hands.hotkey": valid_hotkey,
    "hands.follow": _bool,
    "hands.speak": _bool,
    "hands.headphones": _bool,
    "hands.silence": _whole(500, 2500),  # ms without a word that end a sentence
    "hands.window": _whole(4, 30),  # seconds Eva waits for the next one
    "hands.clap_level": _whole(1, 5),
    "hands.clap_gap": _whole(300, 1200),  # ms
    "hands.wake_level": _whole(1, 5),
    "hands.wake_rest": _whole(0, 10),  # seconds
    "hands.wake_sound": _choice((*SOUND_SETS, "off")),
    OWNER_ONLY: _bool,
    OWNER_LEVEL: _whole(1, 5),
    "hands.size": _choice(("compact", "large", "full")),
    "hands.on_top": _bool,
    "hands.pos": _position,
    "voice.input": _text(_DEVICE),
    "voice.output": _text(_DEVICE),
    "voice.language": _choice(LANGUAGES),
    "voice.speak": _bool,
    "voice.name": _text(_DEVICE),
    "voice.speed": _whole(-5, 5),
    "voice.volume": _whole(0, 100),
    "sound.on": _bool,
    "sound.volume": _whole(0, 100),
    "sound.set": _choice(SOUND_SETS),
    "sound.start_set": _choice(SOUND_SETS),
    "sound.muted": _muted,
    **{f"retention.{k}": _choice(choices) for k, (choices, _) in RETENTION_CHOICES.items()},
}
DEFAULTS: dict[str, JsonValue] = {
    LIVE: False,
    BRIEFING: [*USUAL],
    "ui.reduce_motion": None,
    "ui.hotkey": DEFAULT_HOTKEY,
    "ui.theme": "system",
    "ui.text_scale": 100,
    "ui.sidebar_collapsed": False,
    "ui.quick_ask_on_top": True,
    "ui.quick_ask_pos": None,
    "ui.onboarded": False,
    "ui.layout": "centre",
    "ui.floating": False,
    "ui.floating_pos": None,
    "ui.floating_on_top": True,
    "ui.floating_size": 96,
    "ui.floating_opacity": 100,
    "core.quality": "auto",
    "core.glow": 100,
    "core.saver": False,
    "ai.provider": "off",
    "ai.model": "",
    "ai.language": "auto",
    "ai.length": "normal",
    "ai.style": "friendly",
    "ai.use_memory": True,
    "ai.think": False,
    "ai.keep_minutes": 5,
    MICROPHONE: False,
    SCREEN: False,
    WAKE: False,
    CLAP: False,
    QUICK: False,
    "hands.hotkey": HANDS_HOTKEY,
    "hands.follow": False,
    "hands.speak": True,
    "hands.headphones": False,
    "hands.silence": 900,
    "hands.window": 8,
    "hands.clap_level": 3,
    "hands.clap_gap": 700,
    "hands.wake_level": 3,
    "hands.wake_rest": 1,
    "hands.wake_sound": "minimal",
    OWNER_ONLY: False,
    OWNER_LEVEL: 3,
    "hands.size": "large",
    "hands.on_top": True,
    "hands.pos": None,
    "voice.input": "",  # empty: the one Windows uses
    "voice.output": "",
    "voice.language": "auto",
    "voice.speak": False,
    "voice.name": "",
    "voice.speed": 0,
    "voice.volume": 80,
    "sound.on": True,
    "sound.volume": 60,
    "sound.set": "minimal",
    "sound.start_set": "cinematic",
    "sound.muted": [],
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


def _history(key: str, value: JsonValue) -> str:
    """The history entry for this change, or "" for the many that don't matter there."""
    if key == MICROPHONE:
        return "voice.microphone_on" if value is True else "voice.microphone_off"
    if key in (WAKE, CLAP, QUICK, LIVE, OWNER_ONLY):
        return f"{key}_{'on' if value is True else 'off'}"
    if key == SCREEN:
        return "screen.on" if value is True else "screen.off"
    if key == "ai.provider":
        return "ai.off" if value == "off" else "ai.local_on"
    return ""


class SettingsService:
    def __init__(
        self,
        store: Store,
        guard: Callable[[], None] = lambda: None,
        private_guard: Callable[[], None] | None = None,
        authorize: Callable[[str, JsonValue, Proof | None], None] = lambda _k, _v, _p: None,
        record: Callable[[Tx, str], object] = lambda _tx, _action: None,
    ) -> None:
        """``guard`` raises while Eva is locked, ``private_guard`` also until an owner is set up,
        ``authorize`` when a sensitive change comes without the owner's proof, and ``record`` puts
        a change of what Eva may hear or think with in the history."""
        self._record = record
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
        """Keeping things for a shorter time deletes them sooner, an open microphone hears the
        room, and a looser voice filter lets others in: each needs the owner."""
        current = self.get(key)
        if key in SENSES:
            return value is True and current is not True
        if key == OWNER_ONLY:
            return current is True and value is not True
        if key == OWNER_LEVEL and self.get(OWNER_ONLY) is not True:
            return False
        if not (key.startswith("retention.") or key == OWNER_LEVEL):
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
        (self._guard if key.startswith(_OPEN) and key not in SENSES else self._private_guard)()
        if self.is_sensitive(key, value):
            self._authorize(key, value, proof)
        changed = value != self.get(key)
        with self._store.transaction() as tx:
            tx.set_setting(key, value)
            if changed and (action := _history(key, value)):
                self._record(tx, action)

    def display_name(self) -> str | None:
        self._private_guard()
        with self._store.transaction() as tx:
            value = tx.get_private_setting(DISPLAY_NAME_KEY)
        return value if isinstance(value, str) else None

    def place(self) -> str:
        self._private_guard()
        with self._store.transaction() as tx:
            value = tx.get_private_setting(PLACE_KEY)
        return value if isinstance(value, str) else ""

    def set_place(self, place: str) -> None:
        cleaned = clean_display_name(place)
        self._private_guard()
        with self._store.transaction() as tx:
            tx.set_private_setting(PLACE_KEY, cleaned)

    def set_display_name(self, name: str | None) -> None:
        cleaned = clean_display_name(name)
        self._private_guard()
        with self._store.transaction() as tx:
            tx.set_private_setting(DISPLAY_NAME_KEY, cleaned)
