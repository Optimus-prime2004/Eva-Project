"""Eva's answers about notes, tasks, the calendar, the focus timer and the day.

Nothing is saved here: a Turn's ``plan`` is saved when the owner presses Save. Finishing a task the
owner named is the one change made at once; it can be undone and takes nothing away.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

from eva.core.assistant.conversation import Turn
from eva.core.assistant.planning import (
    Agenda,
    Finish,
    Focus,
    FocusEnd,
    NeedTime,
    Pending,
    Plan,
    Reminders,
    Save,
    Show,
)
from eva.core.policy.preview import clock_text, format_when
from eva.core.services.controls import LockedError
from eva.core.services.focus import LONGEST, FocusTimer
from eva.core.services.planner import Item, Kind, PlannerError, PlannerService, check_item

PRIVATE = "Private mode is on, so I don't show or save anything here. Your Planner page has it."
TEMPORARY = "This is a temporary conversation, so I save nothing from it."
PRIVATE_REMINDERS = "Private mode is on, so I don't show your reminders here."
CANCEL_HINT = "Each reminder has its own Cancel button on the Reminders page."
SETUP = "Set up Windows Hello first. Then I can keep notes, tasks and your calendar."
_NAMES = {Kind.NOTE: "note", Kind.TASK: "task", Kind.EVENT: "calendar entry"}
_MANY = {Kind.NOTE: "notes", Kind.TASK: "tasks", Kind.EVENT: "calendar entries"}
MOST = 12  # lines in one answer

_WORDS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")

type Due = Callable[[], list[tuple[str, datetime]]]


def _count(number: int, one: str, many: str) -> str:
    return f"{number} {one if number == 1 else many}"


class PlanAnswers:
    def __init__(self, planner: PlannerService, focus: FocusTimer, due: Due) -> None:
        """``due``: the reminders still to come."""
        self._planner = planner
        self._focus = focus
        self._due = due

    def answer(
        self, plan: Plan, now: datetime, zone: str, *, private: bool, temporary: bool
    ) -> Turn:
        match plan:
            case Focus(minutes=minutes):
                return self._start(minutes, now, zone)
            case FocusEnd():
                was = self._focus.running
                self._focus.stop()
                return Turn("Focus timer stopped." if was else "No focus timer is running.")
        try:
            match plan:
                case Agenda():
                    return Turn(self.briefing(now, zone, private=private))
                case Pending():
                    return Turn(self._pending(private=private))
                case Reminders(cancel=cancel):
                    return Turn(self._reminders(now, zone, cancel=cancel, private=private))
                case _ if private:
                    return Turn(PRIVATE)
                case Save():
                    return Turn(TEMPORARY) if temporary else self._offer(plan, now, zone)
                case NeedTime(text=text):
                    return Turn(
                        f'When is "{text}"? Say it with a day and a time, for example: '
                        f'"schedule {text} tomorrow at 5 pm".'
                    )
                case Show(kind=kind, about=about):
                    return Turn(self._list(kind, about, now, zone))
                case Finish(text=text):
                    return Turn(self._finish(text))
        except LockedError:
            return Turn(SETUP)

    def _start(self, minutes: int, now: datetime, zone: str) -> Turn:
        try:
            self._focus.start(minutes, now)
        except ValueError as wrong:
            return Turn(str(wrong))
        until = (now + (self._focus.left(now) or (now - now))).astimezone(ZoneInfo(zone))
        return Turn(
            f"Focus timer started: {_count(minutes, 'minute', 'minutes')}, until "
            f'{clock_text(until)}. Say "stop focus" to end it. The longest is {LONGEST} minutes.'
        )

    def _offer(self, plan: Save, now: datetime, zone: str) -> Turn:
        try:
            text = check_item(plan.kind, plan.text)
        except PlannerError as refused:
            return Turn(str(refused))
        if plan.at is not None and plan.at <= now:
            return Turn("That time has already passed. When should it be?")
        when = "" if plan.at is None else f"\n{format_when(plan.at, zone, now)}"
        return Turn(
            f"Save this {_NAMES[plan.kind]}? I only save it if you press Save.\n{text}{when}",
            plan=Save(plan.kind, text, plan.at),
        )

    def _list(self, kind: Kind, about: str, now: datetime, zone: str) -> str:
        items = self._planner.all(kind)
        if kind is Kind.TASK:
            items = [i for i in items if i.done_at is None]
        if kind is Kind.EVENT:
            items = [i for i in items if i.at is not None and i.at >= now]
        if about:
            items = [i for i in items if about.casefold() in i.text.casefold()]
        if not items:
            what = "open tasks" if kind is Kind.TASK else _MANY[kind]
            return f'No {what} about "{about}".' if about else f"You have no {what}."
        lines = [_line(i, now, zone) for i in items[:MOST]]
        if len(items) > MOST:
            lines.append(f"{len(items) - MOST} more are on the Planner page.")
        head = {
            Kind.TASK: _count(len(items), "open task", "open tasks"),
            Kind.NOTE: _count(len(items), "note", "notes"),
            Kind.EVENT: _count(len(items), "calendar entry", "calendar entries") + " to come",
        }[kind]
        return "\n".join([f"{head}:", *lines])

    def _pending(self, *, private: bool) -> str:
        tasks = [i for i in self._planner.all(Kind.TASK) if i.done_at is None]
        if not tasks:
            return "You have no pending tasks."
        number = _WORDS[len(tasks)] if len(tasks) < len(_WORDS) else str(len(tasks))
        said = f"You have {number} pending {'task' if len(tasks) == 1 else 'tasks'}"
        if private:
            return f"{said}. Private mode hides the details."
        lines = [f"- {i.text}" for i in tasks[:MOST]]
        if len(tasks) > MOST:
            lines.append(f"{len(tasks) - MOST} more are on the Planner page.")
        return "\n".join([f"{said}:", *lines])

    def _reminders(self, now: datetime, zone: str, *, cancel: bool, private: bool) -> str:
        if private:
            return f"{PRIVATE_REMINDERS} {CANCEL_HINT}" if cancel else PRIVATE_REMINDERS
        due = sorted((r for r in self._due() if r[1] >= now), key=lambda r: r[1])
        if not due:
            return "You have no reminders to come."
        lines = [f"{_count(len(due), 'reminder', 'reminders')} to come:"]
        lines += [f"- {format_when(at, zone, now)}: {text}" for text, at in due[:MOST]]
        if len(due) > MOST:
            lines.append(f"{len(due) - MOST} more are on the Reminders page.")
        return "\n".join([*lines, CANCEL_HINT] if cancel else lines)

    def _finish(self, text: str) -> str:
        wanted = text.casefold()
        open_tasks = [i for i in self._planner.all(Kind.TASK) if i.done_at is None]
        exact = [i for i in open_tasks if i.text.casefold() == wanted]
        found = exact or [i for i in open_tasks if wanted in i.text.casefold()]
        if not found:
            return f'I can\'t find an open task called "{text}".'
        if len(found) > 1:
            return f"{len(found)} open tasks match that. Say the whole name of one."
        self._planner.set_done(found[0].id, True)
        return f"Done: {found[0].text}"

    def briefing(self, now: datetime, zone: str, *, private: bool) -> str:
        """Today's calendar, reminders and open tasks. In Private mode only how many."""
        tz = ZoneInfo(zone)
        today = now.astimezone(tz).date()

        def still_today(at: datetime | None) -> bool:
            return at is not None and at >= now and at.astimezone(tz).date() == today

        events = [i for i in self._planner.all(Kind.EVENT) if still_today(i.at)]
        reminders = [(t, at) for t, at in self._due() if still_today(at)]
        tasks = [i for i in self._planner.all(Kind.TASK) if i.done_at is None]
        counts = (
            _count(len(events), "calendar entry", "calendar entries"),
            _count(len(reminders), "reminder", "reminders"),
            _count(len(tasks), "open task", "open tasks"),
        )
        if private:
            return f"Still today: {', '.join(counts)}. Private mode hides the details."
        if not (events or reminders or tasks):
            return "Nothing more is planned for today, and you have no open tasks."
        lines: list[str] = []
        for title, entries in (
            (counts[0], [(i.text, i.at) for i in events if i.at is not None]),
            (counts[1], list(reminders)),
        ):
            if entries:
                lines.append(f"{title} still today:")
                for text, at in entries[:MOST]:
                    lines.append(f"- {clock_text(at.astimezone(tz))} {text}")
        if tasks:
            lines.append(f"{counts[2]}:")
            lines += [f"- {i.text}" for i in tasks[:MOST]]
            if len(tasks) > MOST:
                lines.append(f"- and {len(tasks) - MOST} more")
        return "\n".join(lines)


def _line(item: Item, now: datetime, zone: str) -> str:
    if item.at is not None:
        return f"- {format_when(item.at, zone, now)}: {item.text}"
    first, _, more = item.text.partition("\n")
    return f"- {first[:160]}{'...' if more or len(first) > 160 else ''}"
