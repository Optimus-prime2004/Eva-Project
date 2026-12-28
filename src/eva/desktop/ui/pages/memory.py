"""Memory: the facts the owner chose to save. Each can be changed or deleted, or all at once."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from eva.core.application import Memory
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.dialogs import Confirmation, ask_confirmation
from eva.desktop.ui.pages.layout import PageColumn
from eva.desktop.ui.widgets import EmptyState, Panel, button, clear_layout, label, wrapped

INTRO = (
    "Eva remembers only what you save here or with a Save button in the conversation. It is "
    "encrypted on this PC. Eva refuses passwords, PINs, keys, codes, card and identity numbers."
)
DELETE_ALL = Confirmation(
    "Delete everything Eva remembers?",
    "Every saved fact is removed, also those for one workspace. This cannot be undone.",
    "Delete all",
)
CLOSED_TITLE = "Closed for now"
CLOSED_BODY = "Eva shows what it remembers once it is unlocked, resumed and set up."
SETUP_TITLE = "Set up Windows Hello first"
SETUP_BODY = "Eva remembers things about you once it can check that it is you."
EMPTY_TITLE = "Eva remembers nothing yet"
EMPTY_BODY = 'Write a fact above, or say "remember that I prefer short answers".'


class MemoryPage(QWidget):
    setup_requested = Signal()

    def __init__(self, controller: DesktopController) -> None:
        super().__init__()
        self._controller = controller
        self.ask: Callable[[Confirmation], bool] = lambda c: ask_confirmation(self, c)
        self._editing: str | None = None
        page = PageColumn(self)
        page.add(wrapped(INTRO, role="muted"))
        self.entry = QWidget()
        row = QHBoxLayout(self.entry)
        row.setContentsMargins(0, 6, 0, 0)
        self.input = QLineEdit()
        self.input.setPlaceholderText("Something to remember, for example: I work in Chennai")
        self.input.setAccessibleName("Something for Eva to remember")
        self.input.returnPressed.connect(self._save)
        self.save_button = button("Save", name="Save to memory", kind="primary")
        self.save_button.clicked.connect(self._save)
        row.addWidget(self.input, 1)
        row.addWidget(self.save_button)
        page.add(self.entry)
        self.status = wrapped("", role="small")
        self.status.setAccessibleDescription("Memory status")
        self.status.hide()
        page.add(self.status)
        self._body = QWidget()
        self._rows = QVBoxLayout(self._body)
        self._rows.setContentsMargins(0, 4, 0, 0)
        self._rows.setSpacing(10)
        page.add(self._body)
        page.finish()
        for signal in (
            controller.memory_changed,
            controller.controls_changed,
            controller.identity_changed,
            controller.workspace_changed,
        ):
            signal.connect(self.refresh)
        self.refresh()

    def forget(self) -> None:
        """What was typed but not saved goes."""
        self.input.setText("")
        self._say("")
        self._editing = None

    def refresh(self) -> None:
        clear_layout(self._rows)
        memories = self._controller.memories()
        self.entry.setVisible(memories is not None)
        if memories is None:
            self.forget()
            if self._controller.needs_setup:
                empty = EmptyState("shield_check", SETUP_TITLE, SETUP_BODY)
                set_up = button("Set up Windows Hello", kind="primary")
                set_up.clicked.connect(self.setup_requested)
                empty.add_action(set_up)
            else:
                empty = EmptyState("lock", CLOSED_TITLE, CLOSED_BODY)
            self._rows.addWidget(empty)
            return
        if not memories:
            self._rows.addWidget(EmptyState("bookmark", EMPTY_TITLE, EMPTY_BODY))
            return
        names = {w.id: w.name for w in self._controller.workspaces()}
        panel = Panel()
        for memory in memories:
            editing = memory.id == self._editing
            panel.add_row(self._edit_row(memory) if editing else self._row(memory, names))
        self._rows.addWidget(panel)
        self.delete_all_button = button("Delete all", name="Delete all memories", kind="danger")
        self.delete_all_button.clicked.connect(self._delete_all)
        self._rows.addWidget(self.delete_all_button, 0, Qt.AlignmentFlag.AlignLeft)

    def _row(self, memory: Memory, names: dict[str, str]) -> QWidget:
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(16, 10, 10, 10)
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(wrapped(memory.text))
        where = names.get(memory.project)
        if where:
            text.addWidget(label(f"Only while you work in {where}", role="small"))
        row.addLayout(text, 1)
        change = button("Change", name=f"Change: {memory.text}", kind="ghost")
        change.clicked.connect(lambda: self._edit(memory.id))
        delete = button("Delete", name=f"Delete: {memory.text}", kind="ghost")
        delete.clicked.connect(lambda: self._delete(memory.id))
        row.addWidget(change)
        row.addWidget(delete)
        return holder

    def _edit_row(self, memory: Memory) -> QWidget:
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(12, 10, 10, 10)
        field = QLineEdit(memory.text)
        field.setAccessibleName("Change this memory")
        save = button("Save", name="Save the change", kind="primary")
        cancel = button("Cancel", name="Keep it as it was", kind="ghost")

        def keep() -> None:
            done, said = self._controller.edit_memory(memory.id, field.text())
            self._say(said)
            if done:
                self._edit(None)

        field.returnPressed.connect(keep)
        save.clicked.connect(keep)
        cancel.clicked.connect(lambda: self._edit(None))
        row.addWidget(field, 1)
        row.addWidget(save)
        row.addWidget(cancel)
        field.setFocus()
        return holder

    def _edit(self, memory_id: str | None) -> None:
        self._editing = memory_id
        self.refresh()

    def _say(self, text: str) -> None:
        self.status.setText(text)
        self.status.setVisible(bool(text))

    def _save(self) -> None:
        if not self.input.text().strip():
            return
        done, said = self._controller.remember(self.input.text())
        self._say(said)
        if done:
            self.input.setText("")

    def _delete(self, memory_id: str) -> None:
        if self._controller.delete_memory(memory_id):
            self._say("Deleted.")

    def _delete_all(self) -> None:
        if self.ask(DELETE_ALL) and self._controller.delete_memory(None):
            self._say("Eva remembers nothing now.")
