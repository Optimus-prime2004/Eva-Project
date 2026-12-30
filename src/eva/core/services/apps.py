"""The programs Eva may start: a few that belong to Windows, those Windows lists as installed, and
those the owner added.

- Adding one needs the owner's Windows Hello, for exactly that file.
- Starting one is an action like any other: its own approval, for that program, once.
- Eva passes nothing to it: no file, no address, no command.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher
from typing import Protocol

from eva.core.ai.intents import plain_request
from eva.core.clock import Clock
from eva.core.domain.models import ActionProposal, ActionRequest, JsonValue
from eva.core.ids import new_id
from eva.core.policy.decisions import Deny
from eva.core.ports import Store, Tx
from eva.core.services.activity import ActivityRecorder
from eva.core.services.identity import Proof, Protected, Purpose

APPS_KEY = "apps.added"
MAX_APPS = 30


class AppError(ValueError):
    """The program can't be used. The message is for the owner."""


@dataclass(frozen=True)
class App:
    id: str
    name: str
    program: str
    also: tuple[str, ...] = ()  # other names it is asked for by

    @property
    def own(self) -> bool:
        return self.id.startswith("own-")


class Launcher(Protocol):
    def built_in(self) -> list[App]:
        """The fixed programs that are on this PC."""
        ...

    def installed(self) -> list[App]:
        """What ``look`` found last."""
        ...

    def look(self) -> None:
        """Find the installed programs. Slow: never on the window's thread."""
        ...

    def check(self, path: str) -> tuple[str, str]:
        """The program's real path and its name. Raises AppError for one Eva must not start."""
        ...

    def fingerprint(self, program: str) -> str | None:
        """Changes when the file is replaced. None: it is gone, or may not be started."""
        ...

    def start(self, program: str) -> None: ...

    def open_page(self, browser: str, url: str) -> None:
        """One https address, to one browser."""
        ...

    def open_mail(self, url: str) -> None:
        """One mailto address, to the owner's usual mail program."""
        ...

    def open_settings(self, page: str) -> None:
        """A page of Windows' settings, by the name Eva has for it."""
        ...


def add_app(program: str) -> Protected:
    return Protected(Purpose.CHANGE_SECURITY, "app", {"program": program})


_VERB = re.compile(
    r"^(?:open|launch|start|run)\s+(?:up\s+)?(?:the\s+|my\s+)?(?P<a>.+?)(?:\s+(?:app|program|"
    r"application))?$|^(?P<b>.+?)(?:[\s-]*(?:ah|ai|a|ஐ|ை))?\s+(?:open|start|ஓபன்)\s+(?:pannu|"
    r"pannunga|pannuda|pannidu|panu|பண்ணு|பண்ணுங்க|செய்)$|^(?P<c>.+?)(?:[\s-]*(?:ah|ai|a))?\s+th[io]ra(?:ndhu)?(?:\s+(?:kaa?ttu|vai|vidu))?$|"
    r"^(?P<d>.+?)\s+திற(?:க்கவும்|ந்து விடு|ங்க)?$",
    re.I,
)


def _same(name: str) -> str:
    return re.sub(r"[^\w\u0b80-\u0bff]+", "", name.casefold())


# How speech recognition writes names in Tamil letters.
SPOKEN_NAMES = {
    "குரோம்": "chrome", "க்ரோம்": "chrome", "கூகுள் குரோம்": "chrome", "எட்ஜ்": "edge",
    "வேர்ட்": "word", "வேர்டு": "word", "எக்ஸெல்": "excel", "எக்செல்": "excel", "எக்சல்": "excel",
    "பவர்பாயிண்ட்": "powerpoint", "வாட்ஸ்அப்": "whatsapp", "வாட்ஸப்": "whatsapp",
    "வாட்சப்": "whatsapp",
    "கால்குலேட்டர்": "calculator", "நோட்பேட்": "notepad", "பிரவுசர்": "browser",
    "ஸ்பாட்டிஃபை": "spotify", "ஸ்பாட்டிபை": "spotify",
    "டெலிகிராம்": "telegram", "ஆன்டிகிராவிட்டி": "antigravity", "செட்டிங்ஸ்": "settings",
}  # fmt: skip
_MAKER = re.compile(r"^(?:microsoft|google|mozilla|adobe|apache|jetbrains)\s+(?=\S)", re.I)
_KIND = re.compile(r"(?<=\S)\s+(?:ide|app|desktop|launcher)$", re.I)
_VERSION = re.compile(
    r"\s*(?:\((?:x?\d+[\s-]?bit|x64|user|preview)\)|\s\d{4}|\s\d+(?:\.\d+)+)$", re.I
)


def _names(app: App) -> set[str]:
    """Every way to say its whole name: with and without the maker and the version."""
    names = {app.name, *app.also}
    names |= {_VERSION.sub("", n) for n in names}
    names |= {_MAKER.sub("", n) for n in names}
    names |= {_KIND.sub("", n) for n in names}
    return {_same(n) for n in names} - {""}


def _closeness(said: str, name: str) -> float:
    if len(said) >= 4 and (name.startswith(said) or (said.startswith(name) and len(name) >= 4)):
        return 0.9
    return SequenceMatcher(None, said, name).ratio()


BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe"}


def _file(program: str) -> str:
    return program.replace("/", "\\").rsplit("\\", 1)[-1].casefold()


class AppService:
    def __init__(
        self,
        store: Store,
        clock: Clock,
        recorder: ActivityRecorder,
        launcher: Launcher | None,
        guard: Callable[[], None],
        authorize: Callable[[Protected, Proof | None], None],
    ) -> None:
        self._store = store
        self._clock = clock
        self._recorder = recorder
        self._launcher = launcher
        self._guard = guard
        self._authorize = authorize

    @property
    def available(self) -> bool:
        return self._launcher is not None

    def all(self) -> list[App]:
        self._guard()
        with self._store.transaction() as tx:
            return self.read(tx)

    def read(self, tx: Tx) -> list[App]:
        built_in = self._launcher.built_in() if self._launcher else []
        return [*built_in, *self._own(tx)]

    def browsers(self, tx: Tx) -> list[App]:
        """Web browsers Windows lists, the owner's usual one first. Not one they added: a page's
        address goes to it, so only a program known to be a browser counts."""
        if self._launcher is None:
            return []
        usual = [a for a in self._launcher.built_in() if a.id == "browser"]
        others = [
            a
            for a in self._launcher.installed()
            if _file(a.program) in BROWSERS and a.program not in {u.program for u in usual}
        ]
        return [*usual, *others]

    def is_browser(self, app: App) -> bool:
        with self._store.transaction() as tx:
            return any(b.program == app.program for b in self.browsers(tx))

    def browser(self, name: str = "") -> App | None:
        """The one meant by its name, or the usual one."""
        self._guard()
        with self._store.transaction() as tx:
            found = self.browsers(tx)
        if not name:
            return found[0] if found else None
        meant = self.named(name)
        return next((b for b in found if meant and b.program == meant.program), None)

    def check(self, path: str) -> str:
        """The real file the owner is about to allow: what the approval names."""
        self._guard()
        return self._need().check(path)[0]

    def add(self, program: str, proof: Proof | None = None) -> App:
        """``program`` is what ``check`` returned. It is checked again: it may have changed."""
        self._guard()
        real, name = self._need().check(program)
        if real != program:
            raise AppError("That program changed. Choose it again.")
        self._authorize(add_app(program), proof)
        with self._store.transaction() as tx:
            own = self._own(tx)
            for app in self.read(tx):
                if app.program.casefold() == program.casefold():
                    return app
            if len(own) >= MAX_APPS:
                raise AppError(f"Eva keeps at most {MAX_APPS} programs. Remove one.")
            app = App(f"own-{new_id()}", name, program)
            self._write(tx, [*own, app], "app.added")
        return app

    def remove(self, app_id: str) -> bool:
        self._guard()
        with self._store.transaction() as tx:
            own = self._own(tx)
            left = [a for a in own if a.id != app_id]
            if len(left) == len(own):
                return False
            self._write(tx, left, "app.removed")
        return True

    def asked_for(self, text: str) -> str | None:
        """The program somebody asks to open, as they said it. None: that isn't asked."""
        match = _VERB.match(plain_request(text).rstrip(".!? "))
        return next((g for g in match.groups() if g), None) if match else None

    def look(self) -> None:
        """Find what is installed. From any thread but the window's."""
        if self._launcher is not None:
            self._launcher.look()

    def installed(self) -> list[App]:
        """What Windows lists as installed, besides Eva's own list."""
        self._guard()
        return self._launcher.installed() if self._launcher else []

    def names(self) -> tuple[str, ...]:
        """Of every program there is, each once, Eva's own list first."""
        return tuple(dict.fromkeys(a.name for a in [*self.all(), *self.installed()]))

    def named(self, name: str) -> App | None:
        """Only by its whole name: on Eva's list first, then among what is installed."""
        wanted = {_same(name)}
        if name.endswith("ை"):  # "பிரவுசரை": the browser, as the thing to open
            wanted.add(_same(name[:-1] + "்"))
        elif name[-1:] >= "க" and name[-1:] <= "ஹ":  # "ஸ்பாட்டிஃபை", with its end taken for one
            wanted.add(_same(name + "ை"))
        wanted |= {_same(latin) for said, latin in SPOKEN_NAMES.items() if _same(said) in wanted}
        for app in [*self.all(), *self.installed()]:
            if wanted & _names(app):
                return app
        return None

    def like(self, name: str) -> list[App]:
        """What may have been meant: part of a name, or nearly spelled like one. At most three."""
        said = _same(name)
        if len(said) < 3:
            return []
        scored = []
        for app in [*self.all(), *self.installed()]:
            close = max((_closeness(said, other) for other in _names(app)), default=0.0)
            if close >= 0.75:
                scored.append((-close, len(app.name), app.name, app))
        found: dict[str, App] = {}
        for *_, app in sorted(scored, key=lambda s: s[:3]):
            found.setdefault(app.name.casefold(), app)
        best = list(found.values())[:3]
        return best

    @staticmethod
    def proposal(app: App) -> ActionProposal:
        return ActionProposal(
            "app.open", 1, {"app_id": app.id, "name": app.name, "program": app.program}
        )

    def _need(self) -> Launcher:
        if self._launcher is None:
            raise AppError("Opening programs is not available here.")
        return self._launcher

    @staticmethod
    def _own(tx: Tx) -> list[App]:
        raw = tx.get_private_setting(APPS_KEY)
        found: list[App] = []
        for item in raw if isinstance(raw, list) else []:
            if isinstance(item, dict) and {"id", "name", "program"} <= set(item):
                found.append(App(str(item["id"]), str(item["name"]), str(item["program"])))
        return found

    def _write(self, tx: Tx, apps: list[App], action: str) -> None:
        value: JsonValue = [{"id": a.id, "name": a.name, "program": a.program} for a in apps]
        tx.set_private_setting(APPS_KEY, value if apps else None)
        self._recorder.record(tx, self._clock.now(), "security", action_type=action)


class AppOpenExecutor:
    """Starts exactly the approved file, if it is still on the list and unchanged."""

    external = True

    def __init__(self, apps: AppService, launcher: Launcher | None) -> None:
        self._apps = apps
        self._launcher = launcher

    def prepare(self, tx: Tx, params: Mapping[str, JsonValue]) -> str | Deny | None:
        version = self._version(tx, params)
        return version or Deny("not_found", "That program isn't on Eva's list any more.")

    def precondition(self, tx: Tx, request: ActionRequest, now: datetime) -> str | None:
        same = self._version(tx, request.params) == request.resource_version
        return None if same else "resource_changed"

    def apply(self, tx: Tx, request: ActionRequest, now: datetime) -> None:
        if self._launcher is None:
            raise AppError("Opening programs is not available here.")
        self._launcher.start(str(request.params["program"]))

    def effect_exists(self, tx: Tx, request: ActionRequest) -> bool:
        return False  # nobody can tell afterwards, so an interrupted start stays unknown

    def _version(self, tx: Tx, params: Mapping[str, JsonValue]) -> str | None:
        if self._launcher is None:
            return None
        for app in [*self._apps.read(tx), *self._launcher.installed()]:
            if (app.id, app.name, app.program) == (
                params["app_id"], params["name"], params["program"],
            ):  # fmt: skip
                return self._launcher.fingerprint(app.program)
        return None
