"""What can be asked of this PC and of the browser, once it is understood."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Level:
    what: str  # volume or brightness
    to: int | None = None
    by: int = 0


@dataclass(frozen=True)
class Mute:
    on: bool


@dataclass(frozen=True)
class Press:
    key: str


@dataclass(frozen=True)
class Window:
    what: str  # minimise, restore, switch or close
    name: str


@dataclass(frozen=True)
class MinimiseAll:
    pass


@dataclass(frozen=True)
class SettingsPage:
    page: str


@dataclass(frozen=True)
class Page:
    site: str
    words: str = ""
    browser: str = ""  # as it was named, or "" for the usual one


type Desktop = Level | Mute | Press | Window | MinimiseAll | SettingsPage | Page
