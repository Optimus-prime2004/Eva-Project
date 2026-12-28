"""Planner: tasks, calendar entries, notes and the focus timer. All of it stays on this PC."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPlainTextEdit, QVBoxLayout, QWidget

from eva.core.application import Item, Kind
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.dialogs import Confirmation, ask_confirmation
from eva.desktop.ui.pages.layout import PageColumn
from eva.desktop.ui.widgets import (
    EmptyState,
    Panel,
    SegmentedControl,
    button,
    clear_layout,
    label,
    wrapped,
)

INTRO = (
    "Tasks, calendar entries and notes, encrypted on this PC. A calendar entry only shows up here "
    "and in your day; press Remind me on it to get a reminder. This isn't connected to any other "
    "calendar, and Eva refuses passwords, keys and codes here."
)
KINDS = ((Kind.TASK, "Task"), (Kind.EVENT, "Calendar"), (Kind.NOTE, "Note"))
PLACEHOLDERS = {
    Kind.TASK: "Something to do, for example: buy milk",
    Kind.EVENT: "What and when, for example: dentist tomorrow at 5 pm",
    Kind.NOTE: "Something to write down",
}
SECTIONS = {Kind.TASK: "Tasks", Kind.EVENT: "Calendar", Kind.NOTE: "Notes"}
NOTHING = {
    Kind.TASK: "No tasks.",
    Kind.EVENT: "Nothing in your calendar.",
    Kind.NOTE: "No notes.",
}
MINUTES = (15, 25, 50)
SHOWN = 60


class PlannerPage(QWidget):
    setup_requested = Signal()

    def __init__(self, controller: DesktopController) -> None:
        super().__init__()
        self._controller = controller
        self._tools = controller.tools
        self.ask: Callable[[Confirmation], bool] = lambda c: ask_confirmation(self, c)
        self._kind = Kind.TASK
        self._editing: str | None = None
        page = PageColumn(self)
        page.add(wrapped(INTRO, role="muted"))
        self.entry = QWidget()
        box = QVBoxLayout(self.entry)
        box.setContentsMargins(0, 6, 0, 0)
        self.kinds = SegmentedControl(tuple((k.value, name) for k, name in KINDS))
        self.kinds.setAccessibleName("What to add")
        self.kinds.set_value(self._kind.value)
        self.kinds.selected.connect(self._choose)
        box.addWidget(self.kinds, 0, Qt.AlignmentFlag.AlignLeft)
        row = QHBoxLayout()
        self.input = QLineEdit()
        self.input.returnPressed.connect(self._add)
        self.add_button = button("Add", name="Add it to the planner", kind="primary")
        self.add_button.clicked.connect(self._add)
        row.addWidget(self.input, 1)
        row.addWidget(self.add_button)
        box.addLayout(row)
        page.add(self.entry)
        self.status = wrapped("", role="small")
        self.status.setAccessibleDescription("Planner status")
        self.status.hide()
        page.add(self.status)
        self.focus = QWidget()
        self._focus_row = QHBoxLayout(self.focus)
        self._focus_row.setContentsMargins(0, 4, 0, 0)
        page.add(self.focus)
        self._body = QWidget()
        self._rows = QVBoxLayout(self._body)
        self._rows.setContentsMargins(0, 4, 0, 0)
        self._rows.setSpacing(10)
        page.add(self._body)
        page.finish()
        self._choose(self._kind.value)
        for signal in (
            self._tools.planner_changed,
            controller.controls_changed,
            controller.identity_changed,
            controller.data_deleted,
        ):
            signal.connect(self.refresh)
        self._tools.focus_changed.connect(self._show_focus)
        self._left: int | None = -1
        self.refresh()

    def forget(self) -> None:
        self.input.setText("")
        self._editing = None
        self._say("")

    def _choose(self, kind: str) -> None:
        self._kind = Kind(kind)
        self.input.setPlaceholderText(PLACEHOLDERS[self._kind])
        self.input.setAccessibleName(PLACEHOLDERS[self._kind])

    def _say(self, text: str) -> None:
        self.status.setText(text)
        self.status.setVisible(bool(text))

    def _add(self) -> None:
        if not self.input.text().strip():
            return
        done, said = self._tools.add(self._kind, self.input.text())
        self._say(said)
        if done:
            self.input.setText("")

    # -- what is shown ----------------------------------------------------------------------------

    def refresh(self) -> None:
        clear_layout(self._rows)
        c = self._controller
        lists = {kind: self._tools.items(kind) for kind, _ in KINDS}
        is_open = all(items is not None for items in lists.values())
        self.entry.setVisible(is_open)
        self.focus.setVisible(is_open)
        if not is_open:
            self.forget()
            if c.needs_setup:
                empty = EmptyState(
                    "shield_check", "Set up Windows Hello first",
                    "Eva keeps your notes and tasks once it can check that it is you.",
                )  # fmt: skip
                set_up = button("Set up Windows Hello", kind="primary")
                set_up.clicked.connect(self.setup_requested)
                empty.add_action(set_up)
            else:
                empty = EmptyState(
                    "lock", "Closed for now", "Unlock and resume Eva to open your planner again."
                )
            self._rows.addWidget(empty)
            return
        self._left = -1
        self._show_focus()
        if self._controller.private:  # an entry being changed shows all of its text
            self._editing = None
        for kind, items in lists.items():
            self._rows.addWidget(label(SECTIONS[kind], role="section"))
            if not items:
                self._rows.addWidget(label(NOTHING[kind], role="small"))
                continue
            panel = Panel()
            for item in items[:SHOWN]:
                editing = item.id == self._editing
                panel.add_row(self._edit_row(item) if editing else self._row(item))
            self._rows.addWidget(panel)
            if len(items) > SHOWN:
                more = f'{len(items) - SHOWN} more. Ask "show my notes about ..." to find one.'
                self._rows.addWidget(label(more, role="small"))
            if kind is Kind.TASK and any(i.done_at for i in items):
                self.clear_done = button("Delete finished tasks", kind="ghost")
                self.clear_done.clicked.connect(self._delete_done)
                self._rows.addWidget(self.clear_done, 0, Qt.AlignmentFlag.AlignLeft)

    def _show_focus(self) -> None:
        left = self._tools.focus_left()
        if left == self._left:
            return
        self._left = left
        clear_layout(self._focus_row)
        self._focus_row.addWidget(label("Focus timer", role="section"))
        if left is None:
            for minutes in MINUTES:
                start = button(f"{minutes} min", name=f"Start a focus timer: {minutes} minutes")
                start.clicked.connect(lambda _=False, m=minutes: self._tools.start_focus(m))
                self._focus_row.addWidget(start)
        else:
            self._focus_row.addWidget(label(f"{left} min left"))
            stop = button("Stop", name="Stop the focus timer")
            stop.clicked.connect(self._tools.stop_focus)
            self._focus_row.addWidget(stop)
        self._focus_row.addStretch(1)

    def _row(self, item: Item) -> QWidget:
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(16, 10, 10, 10)
        text = QVBoxLayout()
        text.setSpacing(2)
        hidden = self._controller.private
        text.addWidget(wrapped("Hidden in Private mode" if hidden else item.text))
        if item.at is not None:
            when = self._controller.when_text(item.at)
            text.addWidget(label(when if item.at > self._controller.now() else f"{when}, past",
                                 role="small"))  # fmt: skip
        if item.done_at is not None:
            text.addWidget(label("Finished", role="small"))
        row.addLayout(text, 1)
        short = "" if hidden else item.text[:60]
        if item.kind is Kind.TASK:
            done = item.done_at is not None
            mark = button("Reopen" if done else "Done", name=f"{'Reopen' if done else 'Done'}: "
                          f"{short}", kind="ghost")  # fmt: skip
            mark.clicked.connect(lambda: self._say(self._tools.set_done(item.id, not done)[1]))
            row.addWidget(mark)
        at = item.at
        if at is not None and at > self._controller.now() and not hidden:
            remind = button("Remind me", name=f"Ask for a reminder: {short}", kind="ghost")
            remind.clicked.connect(lambda: self._tools.remind(item.text, at))
            row.addWidget(remind)
        if not hidden:
            change = button("Change", name=f"Change: {short}", kind="ghost")
            change.clicked.connect(lambda: self._edit(item.id))
            row.addWidget(change)
        delete = button("Delete", name=f"Delete: {short}", kind="ghost")
        delete.clicked.connect(lambda: self._delete(item))
        row.addWidget(delete)
        return holder

    def _edit_row(self, item: Item) -> QWidget:
        holder = QWidget()
        box = QVBoxLayout(holder)
        box.setContentsMargins(12, 10, 10, 10)
        field: QLineEdit | QPlainTextEdit
        if item.kind is Kind.NOTE:
            field = QPlainTextEdit(item.text)
            field.setTabChangesFocus(True)
            field.setFixedHeight(130)
        else:
            field = QLineEdit(item.text)
        field.setAccessibleName("Change the text")
        save = button("Save", name="Save the change", kind="primary")
        cancel = button("Cancel", name="Keep it as it was", kind="ghost")

        def keep() -> None:
            text = field.text() if isinstance(field, QLineEdit) else field.toPlainText()
            done, said = self._tools.edit(item.id, text)
            self._say(said)
            if done:
                self._edit(None)

        if isinstance(field, QLineEdit):
            field.returnPressed.connect(keep)
        save.clicked.connect(keep)
        cancel.clicked.connect(lambda: self._edit(None))
        box.addWidget(field)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(save)
        box.addLayout(row)
        field.setFocus()
        return holder

    def _edit(self, item_id: str | None) -> None:
        self._editing = item_id
        self.refresh()

    def _delete(self, item: Item) -> None:
        if self.ask(Confirmation("Delete this?", "It is removed and can't be undone.", "Delete")):
            self._say(self._tools.delete(item.id)[1])

    def _delete_done(self) -> None:
        question = Confirmation(
            "Delete finished tasks?", "Every finished task is removed. This can't be undone.",
            "Delete",
        )  # fmt: skip
        if self.ask(question):
            self._say(self._tools.delete_done()[1])
