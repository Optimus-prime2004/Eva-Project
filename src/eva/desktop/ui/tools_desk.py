"""What Eva can do besides reminders: the planner, the focus timer, programs, finding and changing
files, and reading a part of the screen. The controller owns one; pages talk to it."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from time import monotonic
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Signal

from eva.core.application import (
    PROBLEM_TEXT,
    SCREEN_ID,
    App,
    AppError,
    Attachment,
    Contact,
    ContactError,
    EvaCore,
    FileChange,
    FileEntry,
    Find,
    FolderError,
    Help,
    Item,
    Job,
    Kind,
    Language,
    Live,
    LiveError,
    LockedError,
    Look,
    Match,
    ModelProblem,
    PlannerError,
    Reply,
    Save,
    SetupNeededError,
    Turn,
    Workspace,
    add_app,
    from_file,
    matching,
)
from eva.core.assistant.steps import Step, endings
from eva.core.code.changes import compare, put_back
from eva.core.code.checks import Code, check, language_of
from eva.desktop.ui.screen_desk import ScreenDesk
from eva.desktop.ui.worker import Worker

if TYPE_CHECKING:
    from eva.desktop.ui.controller import DesktopController

CLOSED = "Eva can't do that now. Unlock and resume it first."
SETUP = "Set up Windows Hello first."
NO_WORKSPACE = "Eva can look only in folders you open to it. Add one under Workspaces."
NOT_IN_FOLDER = (
    "I found none in a folder called {}. I look only in folders you open to me on the "
    "Workspaces page."
)
NOT_FOUND = "I found no file like that in your workspaces."
NO_LOG = (
    "I found no log with an error in it. Paste the error here, or press the screen button and pick "
    "the part that shows it."
)
FOCUS_OVER = "Your focus time is over. Take a break."
NO_TEXT = "I found no text in that part of the screen."
SCREEN_READ = (
    "I read the text in the part you picked, and the picture is gone. Ask me about it: what it "
    "says, what an error means, or for the code in it. Reading a screen can get letters wrong."
)
UNSURE = (
    "I can't tell which part of the file this belongs to, so I won't guess. Copy it, or ask for "
    "the whole function or file."
)
MOST_FOUND = 8
MOST_BYTES = 8_000_000
LOOK_AGAIN = 600.0  # seconds
NOT_ONLINE = "I can't reach the internet from here."
NOT_UNDERSTOOD = "Something went wrong while I looked that up."


@dataclass(frozen=True)
class Found:
    workspace_id: str
    workspace: str
    path: str
    note: str = ""


@dataclass(frozen=True)
class Change:
    """A corrected piece of code, put into the file it is about."""

    workspace_id: str
    path: str
    old: str
    new: str
    summary: str
    lines: str
    problem: str = ""  # a syntax error in the new text


# Asks a public service, on another thread, unless it was stopped meanwhile.
type Ask = Callable[[Look, datetime, Callable[[], bool]], Live]


class ToolsDesk(QObject):
    planner_changed = Signal()
    contacts_changed = Signal()
    programs_changed = Signal()
    focus_changed = Signal()
    focus_over = Signal()
    busy_changed = Signal()
    found = Signal(bool)  # a search is over, and whether it found anything

    def __init__(
        self,
        controller: DesktopController,
        core: EvaCore,
        screen: ScreenDesk,
        online: Ask | None = None,
    ) -> None:
        super().__init__(controller)
        self._online = online
        self._net = Worker("eva-online", self)
        self._looks = False
        self._controller = controller
        self._core = core
        self._worker = Worker("eva-finding", self)
        self._round = 0
        self._opening = 0
        self._looked: float | None = None
        self._finds = self._opens = False
        self._reader: Callable[[Attachment | None, str], None] | None = None  # waits for a file
        self.screen = screen
        screen.changed.connect(self.busy_changed)

    @property
    def busy(self) -> bool:
        return self._finds or self._opens or self._looks or self.screen.reading

    def _now_busy(
        self, *, finds: bool | None = None, opens: bool | None = None, looks: bool | None = None
    ) -> None:
        before = self.busy
        self._finds = self._finds if finds is None else finds
        self._opens = self._opens if opens is None else opens
        self._looks = self._looks if looks is None else looks
        if self.busy != before:
            self.busy_changed.emit()

    # -- the planner ------------------------------------------------------------------------------

    def items(self, kind: Kind) -> list[Item] | None:
        """None while they are closed."""
        try:
            return self._core.planner.all(kind)
        except LockedError:
            return None

    def save(self, plan: Save) -> tuple[bool, str]:
        """The owner pressed Save. What happened, in words."""
        return self._change(
            lambda: self._core.planner.add(plan.kind, plan.text, plan.at),
            "Saved. It is on the Planner page.",
        )

    def add(self, kind: Kind, text: str) -> tuple[bool, str]:
        """From the Planner page. A calendar entry says its day and time in the same line."""
        plan: Save | None = Save(kind, text)
        if kind is Kind.EVENT:
            plan = self._core.read_event(text)
            if plan is None:
                return False, "Say when, for example: dentist tomorrow at 5 pm."
            if plan.at is not None and plan.at <= self._core.now():
                return False, "That time has already passed."
        return self.save(plan) if plan else (False, "")

    def edit(self, item_id: str, text: str) -> tuple[bool, str]:
        return self._change(lambda: self._core.planner.edit(item_id, text), "Changed.")

    def set_done(self, item_id: str, done: bool) -> tuple[bool, str]:
        said = "Done." if done else "Open again."
        return self._change(lambda: self._core.planner.set_done(item_id, done), said)

    def delete(self, item_id: str) -> tuple[bool, str]:
        return self._change(lambda: self._core.planner.delete(item_id), "Deleted.")

    def delete_done(self) -> tuple[bool, str]:
        return self._change(self._core.planner.delete_done, "Deleted.")

    def _change(self, change: Callable[[], object], said: str) -> tuple[bool, str]:
        try:
            result = change()
        except SetupNeededError:
            return False, SETUP
        except LockedError:
            return False, CLOSED
        except PlannerError as refused:
            return False, str(refused)
        self.planner_changed.emit()
        self._controller.activity_changed.emit()
        return (True, said) if result is not False else (False, "It isn't there any more.")

    def remind(self, text: str, at: datetime) -> None:
        self._ask(lambda: self._core.request_reminder(text, at))

    # -- contacts ---------------------------------------------------------------------------------

    def contacts(self) -> list[Contact] | None:
        """None while they are closed."""
        try:
            return self._core.contacts.all()
        except LockedError:
            return None

    def same_contacts(self, contact: Contact) -> tuple[list[Contact], str]:
        """Who may be the same person, and why it couldn't be saved at all."""
        try:
            return self._core.contacts.duplicates(contact), ""
        except LockedError:
            return [], CLOSED
        except ContactError as refused:
            return [], str(refused)

    def save_contact(self, contact: Contact) -> tuple[bool, str]:
        return self._people(lambda: self._core.contacts.save(contact), "Saved.")

    def delete_contact(self, contact_id: str) -> str:
        return self._people(lambda: self._core.contacts.delete(contact_id), "Deleted.")[1]

    def _people(self, change: Callable[[], object], said: str) -> tuple[bool, str]:
        try:
            change()
        except LockedError:
            return False, CLOSED
        except ContactError as refused:
            return False, str(refused)
        self.contacts_changed.emit()
        self._controller.activity_changed.emit()
        return True, said

    def read_contacts(self, file: Path, done: Callable[[list[Contact], int, str], None]) -> None:
        """The people in a file the owner picked. Nothing is saved yet."""

        def read() -> tuple[list[Contact], int]:
            if file.stat().st_size > MOST_BYTES:
                raise ContactError("That file is too large for me to read.")
            return from_file(file.name, file.read_text(encoding="utf-8", errors="replace"))

        def finished(found: tuple[list[Contact], int] | None, problem: Exception | None) -> None:
            if self.contacts() is None:
                return  # Eva was locked meanwhile
            if found is not None:
                done(*found, "")
            elif isinstance(problem, ContactError):
                done([], 0, str(problem))
            else:
                done([], 0, "I can't read that file.")

        self._worker.submit(read, finished)

    def import_contacts(self, people: list[Contact]) -> str:
        counts = (0, 0)

        def add() -> None:
            nonlocal counts
            counts = self._core.contacts.add_all(people)

        well, said = self._people(add, "")
        if not well:
            return said
        added, left = counts
        return f"Added {added}." + (f" {left} were there already or didn't fit." if left else "")

    # -- a message or a mail ----------------------------------------------------------------------

    def help_write(
        self, wanted: Help, text: str, language: Language,
        done: Callable[[str | None, str], None],
    ) -> None:  # fmt: skip
        """A suggestion from the model on this PC, or why there is none."""
        try:
            job = self._core.help_write(wanted, text, language)
        except LockedError:
            job = CLOSED
        if isinstance(job, str):
            done(None, job)
            return

        def finished(job: Job, reply: Reply | None, problem: ModelProblem | None) -> None:
            self._controller.helped()
            answer = None if reply is None else self._core.written(job, reply)
            if answer:
                done(answer, "")
            else:
                done(None, PROBLEM_TEXT[problem] if problem else "Nothing came of that.")

        self._controller.ai.run(job, finished, lambda: done(None, "Stopped."), quiet=True)

    def prepare_message(self, number: str, text: str) -> str:
        """Ask for approval. Why it can't be done, or ""."""
        return self._prepare(lambda: self._core.request_message(number, text))

    def prepare_mail(self, to: list[str], subject: str, text: str, files: tuple[str, ...]) -> str:
        return self._prepare(lambda: self._core.request_mail(to, subject, text, files))

    def _prepare(self, request: Callable[[], Turn]) -> str:
        try:
            turn = request()
        except SetupNeededError:
            return SETUP
        except LockedError:
            return CLOSED
        except ContactError as refused:
            return str(refused)
        if turn.request is None:
            return turn.reply_text
        self._controller.take(turn)
        return ""

    # -- the focus timer --------------------------------------------------------------------------

    def focus_left(self) -> int | None:
        """Whole minutes, rounded up. None when it isn't running."""
        left = self._core.focus.left(self._core.now())
        return None if left is None else -int(-left.total_seconds() // 60)

    def start_focus(self, minutes: int) -> None:
        self._core.focus.start(minutes, self._core.now())
        self._focus_moved()

    def stop_focus(self) -> None:
        self._core.focus.stop()
        self._focus_moved()

    def _focus_moved(self) -> None:
        self.focus_changed.emit()
        self._controller.reminders_changed.emit()  # the next wake-up may be another one

    def tick(self) -> None:
        if self._core.focus.ended(self._core.now()):
            self._controller.say(FOCUS_OVER)
            self._controller.voice.chime("reminder")
            self.focus_changed.emit()
            self.focus_over.emit()
        elif self._core.focus.running:
            self.focus_changed.emit()

    # -- programs ---------------------------------------------------------------------------------

    def programs(self) -> list[App] | None:
        try:
            return self._core.apps.all()
        except LockedError:
            return None

    def look_for_programs(self) -> None:
        """What is installed, for "open Chrome". On another thread, and not again too soon."""
        now = monotonic()
        if self._looked is not None and now - self._looked < LOOK_AGAIN:
            return
        self._looked = now
        self._worker.submit(self._core.apps.look, lambda _done, _problem: self._looked_through())

    def _looked_through(self) -> None:
        self.programs_changed.emit()

    def installed_programs(self) -> int:
        try:
            return len(self._core.apps.installed())
        except LockedError:
            return 0

    def add_program(self, path: str, done: Callable[[App | None, str], None]) -> None:
        try:
            program = self._core.apps.check(path)
        except AppError as refused:
            done(None, str(refused))
            return
        except LockedError:
            done(None, CLOSED)
            return

        def added(app: App | None, problem: str) -> None:
            self.programs_changed.emit()
            self._controller.activity_changed.emit()
            done(app, problem)

        self._controller.with_owner(
            add_app(program), lambda proof: self._core.apps.add(program, proof), added
        )

    def remove_program(self, app_id: str) -> None:
        try:
            self._core.apps.remove(app_id)
        except LockedError:
            return
        self.programs_changed.emit()
        self._controller.activity_changed.emit()

    def open_program(self, app_id: str) -> None:
        self._ask(lambda: self._core.request_app(app_id))

    def _ask(self, request: Callable[[], Turn]) -> None:
        """From a button: show the approval, or why there is none."""
        try:
            turn = request()
        except SetupNeededError:
            turn = Turn(SETUP)
        except LockedError:
            turn = Turn(CLOSED)
        self._controller.take(turn)

    # -- finding files ----------------------------------------------------------------------------

    def find(self, wanted: Find) -> None:
        """Look on another thread. Only the owner sees the names; no model does. ``found``
        tells when it is over, unless something else took its place."""
        self._round += 1
        now = self._round
        try:
            places = self._places()
            if folder := wanted.folder.casefold():
                named = [p for p in places if folder in p.name.casefold()]
                # Not one of the opened folders by name: perhaps a folder within one of them.
                wanted = wanted if named else replace(wanted, words=wanted.folder)
                places = named or places
            looks = [
                (
                    place,
                    self._core.workspaces.look(place.id),
                    self._core.workspaces.search(
                        place.id, wanted.inside, lambda: self._round != now
                    ),
                )
                for place in places
            ]
        except (FolderError, LockedError) as refused:
            self._controller.say(str(refused) if isinstance(refused, FolderError) else CLOSED)
            self.found.emit(False)
            return
        if not places:
            self._controller.say(NO_WORKSPACE)
            self.found.emit(False)
            return

        def look() -> list[Found]:
            found: list[Found] = []
            for place, files, inside in looks:
                if self._round != now:
                    break
                try:
                    found += _named(place, files(), wanted) if not wanted.inside else _holding(
                        place, inside(), wanted
                    )  # fmt: skip
                except FolderError:
                    continue
            return found

        def done(found: list[Found] | None, problem: Exception | None) -> None:
            if self._round != now:
                return
            self._controller.show_note("")
            self._now_busy(finds=False)
            if problem is not None:
                self._controller.say("Something went wrong while I looked.")
                self.found.emit(False)
                raise problem  # for the log
            files = found or []
            if not files:
                self._controller.say(
                    NOT_IN_FOLDER.format(wanted.folder) if wanted.folder else NOT_FOUND
                )
                self.found.emit(False)
                return
            shown = tuple(files[: 1 if wanted.newest and len(places) == 1 else MOST_FOUND])
            count = "1 file" if len(files) == 1 else f"{len(files)} files"
            head = "The newest one:" if wanted.newest else f"I found {count}:"
            self._controller.say(head, found=shown)
            self.found.emit(True)

        self._controller.show_note("Looking through your workspaces")
        self._now_busy(finds=True)
        self._worker.submit(look, done)

    def find_project(self, step: Step, done: Callable[[list[Workspace], str], None]) -> None:
        """Among the folders the owner opened to Eva: by its name, or by what it is written in."""
        try:
            places = self._core.workspaces.all()
            looks = [(p, self._core.workspaces.look(p.id)) for p in places]
        except FolderError, LockedError:
            done([], CLOSED)
            return
        if not places:
            done([], NO_WORKSPACE)
            return
        wanted = step.name.casefold()
        kinds = endings(step.language)

        def look() -> list[Workspace]:
            fits = []
            for place, files in looks:
                if wanted and wanted not in place.name.casefold():
                    continue
                try:
                    if any(f.path.casefold().endswith(kinds) for f in files()):
                        fits.append(place)
                except FolderError:
                    continue
            return fits

        what = " ".join(filter(None, (step.language.capitalize(), step.name)))
        none = f"I found no {what + ' ' if what else ''}project in the folders you opened to me."
        self._look_for(look, lambda found: done(found or [], none))

    def find_error(
        self, place: Workspace | None, done: Callable[[Workspace | None, str, str], None]
    ) -> None:
        """The newest log with an error in it, in one project or in all of them."""
        try:
            places = [place] if place is not None else self._core.workspaces.all()
            now = self._round + 1  # what this search will be, once it starts
            looks = [(p, self._core.error_finder(p.id, lambda: self._round != now)) for p in places]
        except FolderError, LockedError:
            done(None, "", CLOSED)
            return
        if not places:
            done(None, "", NO_WORKSPACE)
            return

        def look() -> tuple[float, Workspace, str] | None:
            found = []
            for where, newest in looks:
                try:
                    log = newest()
                except FolderError:
                    continue
                if log is not None:
                    found.append((log[0], where, log[1]))
            return max(found, key=lambda f: f[0]) if found else None

        def told(log: tuple[float, Workspace, str] | None) -> None:
            if log is None:
                done(None, "", NO_LOG)
            else:
                done(log[1], log[2], "")

        self._look_for(look, told)

    def _look_for[T](self, look: Callable[[], T], done: Callable[[T | None], None]) -> None:
        self._round += 1
        now = self._round

        def looked(found: T | None, problem: Exception | None) -> None:
            if self._round != now:
                return
            self._controller.show_note("")
            self._now_busy(finds=False)
            done(found)
            if problem is not None:
                raise problem  # for the log

        self._controller.show_note("Looking through your workspaces")
        self._now_busy(finds=True)
        self._worker.submit(look, looked)

    def _places(self) -> list[Workspace]:
        """While a conversation is about one workspace, only that one."""
        attached = self._controller.attached
        every = self._core.workspaces.all()
        if attached is None or attached.workspace_id == SCREEN_ID:
            return every
        return [w for w in every if w.id == attached.workspace_id]

    def open_file(
        self, workspace_id: str, path: str, done: Callable[[Attachment | None, str], None]
    ) -> None:
        """Read a file on another thread: a PDF may take a while."""
        self._end_reading()  # only the newest counts, and who asked for the one before is told
        self._opening += 1
        now = self._opening
        try:
            read = self._core.file_opener(workspace_id, path, lambda: self._opening != now)
        except (FolderError, LockedError) as refused:
            done(None, str(refused) if isinstance(refused, FolderError) else CLOSED)
            return

        def opened(attachment: Attachment | None, problem: Exception | None) -> None:
            if self._opening != now:
                return
            self._reader = None
            self._now_busy(opens=False)
            if isinstance(problem, FolderError):
                done(None, str(problem))
            elif problem is not None:
                done(None, "Eva couldn't read that file.")
                raise problem  # for the log
            else:
                done(attachment, "")

        self._reader = done
        self._now_busy(opens=True)
        self._worker.submit(read, opened)

    # -- looking things up online -----------------------------------------------------------------

    def look_up(self, wanted: Look) -> None:
        """The core has checked that this may be asked, and checks again before it is shown."""
        self._round += 1
        now, at = self._round, self._core.now()
        ask = self._online
        if ask is None:
            self._looked_up(wanted, None, NOT_ONLINE)
            return

        def done(found: Live | None, problem: Exception | None) -> None:
            if self._round != now:
                return
            self._controller.show_note("")
            self._now_busy(looks=False)
            told = "" if problem is None else NOT_UNDERSTOOD
            self._looked_up(wanted, found, str(problem) if isinstance(problem, LiveError) else told)
            if problem is not None and not isinstance(problem, LiveError):
                raise problem  # for the log

        self._controller.show_note("Looking that up online")
        self._now_busy(looks=True)
        self._net.submit(lambda: ask(wanted, at, lambda: self._round != now), done)

    def _looked_up(self, wanted: Look, found: Live | None, problem: str) -> None:
        turn = self._core.looked_up(wanted, found, problem)
        if turn is not None:
            self._controller.take(turn)

    def open_source(self, link: str) -> None:
        self._ask(lambda: self._core.request_source(link))

    def stop_finding(self) -> None:
        self._round += 1
        self._now_busy(finds=False, looks=False)

    def cancel(self) -> None:
        """Lock, Pause, Stop, a new conversation: whatever is still under way no longer counts."""
        self.stop_finding()
        self._opening += 1
        self._now_busy(opens=False)
        self._end_reading()
        self.screen.cancel()

    def _end_reading(self) -> None:
        reader, self._reader = self._reader, None
        if reader is not None:
            reader(None, "Stopped. The file wasn't opened.")

    # -- changing a file --------------------------------------------------------------------------

    def prepare(self, code: str, workspace_id: str, path: str) -> Change | str:
        """What the file would look like with ``code`` in it, or why Eva can't tell."""
        try:
            _, old = self._core.workspaces.exact(workspace_id, path)
        except FolderError as refused:
            return str(refused)
        except LockedError:
            return CLOSED
        new = put_back(old, code)
        if new is None:
            return UNSURE
        if new == old:
            return "The file already says exactly this."
        difference = compare(old, new)
        lines = "\n".join(difference.lines)
        found = check(Code(new, language_of(path)))
        problem = "" if found is None else f"Line {found.line}: {found.message}."
        return Change(workspace_id, path, old, new, difference.summary, lines, problem)

    def ask_change(self, change: Change) -> None:
        self._ask(
            lambda: self._core.request_file_change(
                change.workspace_id, change.path, change.old, change.new
            )
        )

    def file_changes(self, workspace_id: str) -> list[FileChange]:
        try:
            return self._core.file_changes(workspace_id)
        except LockedError:
            return []

    def undo(self, change_id: str) -> None:
        self._ask(lambda: self._core.request_undo(change_id))

    # -- the screen -------------------------------------------------------------------------------

    @property
    def may_read_screen(self) -> bool:
        return self.screen.available and self._controller.setting("screen.on") is True

    def read_screen(self) -> None:
        """The owner pressed the button: let them pick a part. Never from a message."""
        controller = self._controller
        if not self.may_read_screen or controller.locked or controller.paused:
            return

        def done(text: str | None, problem: str) -> None:
            if text is None:
                if problem:
                    controller.say(problem)
                return
            try:
                attachment = self._core.attach_screen(text)
            except LockedError:
                return
            if attachment is None:
                controller.say(NO_TEXT)
            else:
                controller.opened(SCREEN_READ)

        self.screen.pick(done)

    def close(self) -> None:
        self.cancel()
        self._worker.close()
        self._net.close(0.5)  # a slow service must not hold up closing
        self.screen.close()


def _named(place: Workspace, files: list[FileEntry], wanted: Find) -> list[Found]:
    paths = matching([(f.path, f.changed) for f in files], wanted)
    return [Found(place.id, place.name, path) for path in paths]


def _holding(place: Workspace, matches: list[Match], wanted: Find) -> list[Found]:
    found: dict[str, Found] = {}
    for match in matches:
        if not wanted.kinds or match.path.casefold().endswith(wanted.kinds):
            note = f"line {match.line}"
            found.setdefault(match.path, Found(place.id, place.name, match.path, note))
    return list(found.values())
