"""Small controls of this PC, and pages in the owner's browser.

Both ask for approval like every other action. The owner can switch on, with Windows Hello, that
small reversible controls (volume, brightness, media keys, windows, settings pages) are done as soon
as they are asked for; closing a program and opening a web page always ask.

Success is reported only after looking: the volume is read back, a window is checked. What can't be
checked (a media key) is described as what was pressed, not as what came of it.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Protocol

from eva.core.clock import Clock
from eva.core.domain.models import ActionProposal, ActionRequest, JsonValue
from eva.core.policy.decisions import Deny, Offer, PolicyContext
from eva.core.policy.pc import DARKEST, PAGES, WINDOW, quick, validate_pc
from eva.core.policy.web import address
from eva.core.ports import Store, Tx
from eva.core.services.activity import ActivityRecorder
from eva.core.services.apps import App, AppService, Launcher
from eva.core.services.execution import NotDoneError

STEP = 10  # how much "louder" is


class PcControls(Protocol):
    """Windows' side. Numbers are 0 to 100; None: this PC doesn't have or tell it."""

    def volume(self) -> int | None: ...
    def set_volume(self, value: int) -> None: ...
    def muted(self) -> bool | None: ...
    def set_muted(self, on: bool) -> None: ...
    def brightness(self) -> int | None: ...
    def set_brightness(self, value: int) -> None: ...
    def press(self, key: str) -> None: ...
    def windows(self, program: str) -> int:
        """How many windows it has. Their titles aren't read."""
        ...

    def window(self, program: str, what: str) -> bool:
        """minimise, restore, switch or close. Whether Windows did it."""
        ...

    def minimise_all(self) -> bool: ...


class PcProblem(ValueError):  # noqa: N818
    """Why it can't be done. The message is for the owner."""


class PcService:
    def __init__(
        self,
        store: Store,
        clock: Clock,
        recorder: ActivityRecorder,
        controls: PcControls | None,
        launcher: Launcher | None,
        apps: AppService,
        may_be_quick: Callable[[], bool],
    ) -> None:
        self._store, self._clock, self._recorder = store, clock, recorder
        self._controls, self._launcher, self._apps = controls, launcher, apps
        self._may_be_quick = may_be_quick

    @property
    def available(self) -> bool:
        return self._controls is not None

    # -- what exactly is asked for ----------------------------------------------------------------

    def level(self, what: str, to: int | None, by: int) -> ActionProposal:
        """Volume or brightness: a number, or so much more or less than now."""
        controls = self._need()
        now = controls.volume() if what == "volume" else controls.brightness()
        if now is None:
            raise PcProblem(
                "I can't find a speaker to control on this PC."
                if what == "volume"
                else "I can't change this screen's brightness. It works on built-in screens only."
            )
        least = 0 if what == "volume" else DARKEST
        wanted = max(least, min(100, now + by if to is None else to))
        if wanted == now and not (what == "volume" and controls.muted()):
            raise PcProblem(f"The {what} is already {now}%.")
        return _proposal(what, wanted)

    def mute(self, on: bool) -> ActionProposal:
        now = self._need().muted()
        if now is None:
            raise PcProblem("I can't find a speaker to control on this PC.")
        if now is on:
            raise PcProblem("The sound is already off." if on else "The sound is already on.")
        return _proposal("mute", int(on))

    def simple(self, do: str, value: str) -> ActionProposal:
        self._need()
        return _proposal(do, value)

    def window(self, app: App, what: str) -> ActionProposal:
        if not self._need().windows(app.program):
            raise PcProblem(f"{app.name} has no open window.")
        return _proposal("window", what, app)

    def page(self, site: str, words: str, browser: App) -> ActionProposal:
        url = address(site, words)
        if url is None:
            raise PcProblem(
                "I can't open that address. I open plain https pages of public websites."
            )
        return ActionProposal(
            "web.open", 1,
            {"site": site, "words": words, "url": url, "browser": browser.name,
             "program": browser.program},
        )  # fmt: skip

    # -- doing it ---------------------------------------------------------------------------------

    def at_once(self, proposal: ActionProposal, ctx: PolicyContext) -> tuple[str, bool] | None:
        """Do a small control without asking, if the owner switched that on. What was done, in
        words, and whether it worked. None: it has to be approved."""
        if proposal.action_type != "pc.control" or not quick(proposal.params):
            return None
        if ctx.paused or ctx.locked or ctx.needs_setup or not self._may_be_quick():
            return None
        offer = validate_pc(proposal.params, ctx)
        if not isinstance(offer, Offer):
            return None
        try:
            self.do(offer.params)
            outcome, said = "completed", done_text(offer.params)
        except NotDoneError, OSError:
            outcome, said = "failed", "Windows didn't do that, or not all of it."
        with self._store.transaction() as tx:
            self._recorder.record(
                tx, self._clock.now(), "action", action_type="pc.control", outcome=outcome
            )
        return said, outcome == "completed"

    def do(self, params: Mapping[str, JsonValue]) -> None:
        """Do it and look whether it happened. ``NotDoneError``: it didn't."""
        controls = self._need()
        do, value = params["do"], params["value"]
        program = str(params["program"])
        held = True
        if do == "volume" and isinstance(value, int):
            controls.set_volume(value)
            if value and controls.muted():
                controls.set_muted(False)
            held = _near(controls.volume(), value)
        elif do == "mute":
            controls.set_muted(bool(value))
            held = controls.muted() is bool(value)
        elif do == "brightness" and isinstance(value, int):
            controls.set_brightness(value)
            held = _near(controls.brightness(), value)
        elif do == "media":
            controls.press(str(value))
        elif do == "window":
            held = controls.window(program, str(value))
        elif do == "minimise_all":
            held = controls.minimise_all()
        elif do == "settings" and self._launcher is not None and value in PAGES:
            self._launcher.open_settings(str(value))
        else:
            held = False
        if not held:
            raise NotDoneError

    def still_there(self, params: Mapping[str, JsonValue]) -> bool:
        if self._controls is None:
            return False
        return params["do"] != "window" or self._controls.windows(str(params["program"])) > 0

    def browser_version(self, tx: Tx, program: str) -> str | None:
        """None: it is no longer a browser Eva knows."""
        if self._launcher is None or not any(b.program == program for b in self._apps.browsers(tx)):
            return None
        return self._launcher.fingerprint(program)

    def open_page(self, program: str, url: str) -> None:
        if self._launcher is None:
            raise NotDoneError
        self._launcher.open_page(program, url)

    def open_mail(self, url: str) -> None:
        if self._launcher is None:
            raise NotDoneError
        self._launcher.open_mail(url)

    def _need(self) -> PcControls:
        if self._controls is None:
            raise PcProblem("I can't control this PC here.")
        return self._controls


def _near(now: int | None, wanted: int) -> bool:
    return now is not None and abs(now - wanted) <= 2  # screens round to the steps they have


def _proposal(do: str, value: JsonValue, app: App | None = None) -> ActionProposal:
    return ActionProposal(
        "pc.control", 1,
        {"do": do, "value": value, "name": app.name if app else "",
         "program": app.program if app else ""},
    )  # fmt: skip


def done_text(params: Mapping[str, JsonValue]) -> str:
    """What happened, and no more than Eva can know."""
    do, value, name = params["do"], params["value"], params["name"]
    if do in ("volume", "brightness"):
        return f"The {do} is {value}% now."
    if do == "mute":
        return "The sound is off." if value else "The sound is on."
    if do == "media":
        pressed = {"play_pause": "play and pause", "next": "next track"}
        return f"I pressed {pressed.get(str(value), 'previous track')}."
    if do == "window" and value in WINDOW:
        return {
            "minimise": f"{name} is minimised.",
            "restore": f"{name} is back.",
            "switch": f"{name} is in front.",
        }.get(str(value), f"I asked {name} to close. It may ask you to save something first.")
    if do == "minimise_all":
        return "All windows are minimised."
    return f"{PAGES.get(str(value), 'The page')} should open now."


class PcExecutor:
    external = True

    def __init__(self, pc: PcService) -> None:
        self._pc = pc

    def prepare(self, tx: Tx, params: Mapping[str, JsonValue]) -> str | Deny | None:
        if self._pc.still_there(params):
            return None
        return Deny("not_found", "That program has no open window.")

    def precondition(self, tx: Tx, request: ActionRequest, now: datetime) -> str | None:
        return None if self._pc.still_there(request.params) else "resource_changed"

    def apply(self, tx: Tx, request: ActionRequest, now: datetime) -> None:
        self._pc.do(request.params)

    def effect_exists(self, tx: Tx, request: ActionRequest) -> bool:
        return False  # an interrupted one stays unknown


class MailExecutor:
    external = True

    def __init__(self, pc: PcService) -> None:
        self._pc = pc

    def prepare(self, tx: Tx, params: Mapping[str, JsonValue]) -> str | Deny | None:
        return None

    def precondition(self, tx: Tx, request: ActionRequest, now: datetime) -> str | None:
        return None

    def apply(self, tx: Tx, request: ActionRequest, now: datetime) -> None:
        self._pc.open_mail(str(request.params["url"]))

    def effect_exists(self, tx: Tx, request: ActionRequest) -> bool:
        return False


class WebExecutor:
    """Opens an approved page: of a website, or WhatsApp's page for one chat."""

    external = True

    def __init__(self, pc: PcService) -> None:
        self._pc = pc

    def prepare(self, tx: Tx, params: Mapping[str, JsonValue]) -> str | Deny | None:
        version = self._pc.browser_version(tx, str(params["program"]))
        return version or Deny("not_found", "I can't find that browser any more.")

    def precondition(self, tx: Tx, request: ActionRequest, now: datetime) -> str | None:
        same = self._pc.browser_version(tx, str(request.params["program"]))
        return None if same and same == request.resource_version else "resource_changed"

    def apply(self, tx: Tx, request: ActionRequest, now: datetime) -> None:
        self._pc.open_page(str(request.params["program"]), str(request.params["url"]))

    def effect_exists(self, tx: Tx, request: ActionRequest) -> bool:
        return False
