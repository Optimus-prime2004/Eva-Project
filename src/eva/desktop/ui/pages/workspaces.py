"""Workspaces: folders Eva may read, one permission each, and the file a conversation is about.
The same view is a page and, in the workspace layout, the panel beside the conversation."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from eva.core.application import Workspace
from eva.core.domain.models import ReminderState
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.dialogs import Confirmation, ask_confirmation
from eva.desktop.ui.pages.layout import PageColumn
from eva.desktop.ui.widgets import (
    ElidedLabel,
    EmptyState,
    IconLabel,
    Panel,
    button,
    clear_layout,
    clock_text,
    label,
    plain_tooltip,
    wrapped,
)

INTRO = (
    "A workspace is one folder that Eva may read. Eva opens a file only when you choose it, takes "
    "out passwords and keys it recognises, and gives the text only to an AI model on this PC. It "
    "never runs or uploads a file, changes one only when you approve every changed line, and "
    "nothing a file says can give Eva a permission."
)
EMPTY_TITLE = "No workspaces"
EMPTY_BODY = "Add a folder to ask Eva about its documents or code. Windows Hello confirms it."
SETUP_BODY = "Eva opens folders once Windows Hello can check that it is you."
CLOSED_TITLE = "Closed while Eva is paused"
SHOWN = 300  # files listed at a time; the filter reaches the rest
PREVIEW = 6000  # characters


class WorkspaceView(QWidget):
    setup_requested = Signal()
    ask_requested = Signal()  # a file was attached: back to the message box

    def __init__(self, controller: DesktopController, *, beside: bool = False) -> None:
        super().__init__()
        self._controller = controller
        self._beside = beside
        self._chosen: str | None = None
        self.ask: Callable[[Confirmation], bool] = lambda c: ask_confirmation(self, c)
        self.pick_folder: Callable[[], str] = lambda: QFileDialog.getExistingDirectory(
            self, "Choose a folder Eva may read"
        )
        self._box = QVBoxLayout(self)
        self._box.setContentsMargins(0, 0, 0, 0)
        self._box.setSpacing(10)
        self.status = wrapped("", role="small")
        self.status.setAccessibleDescription("Workspace status")
        self.status.hide()
        self._box.addWidget(self.status)
        holder = QWidget()
        self._rows = QVBoxLayout(holder)
        self._rows.setContentsMargins(0, 0, 0, 0)
        self._rows.setSpacing(10)
        self._box.addWidget(holder)
        undo = QWidget()
        self._undo = QVBoxLayout(undo)
        self._undo.setContentsMargins(0, 0, 0, 0)
        self._undo.setSpacing(10)
        self._box.addWidget(undo)
        controller.approvals_changed.connect(self._show_changes)
        controller.workspace_changed.connect(self.refresh)
        controller.files.changed.connect(self.refresh)
        controller.controls_changed.connect(self.refresh)
        controller.identity_changed.connect(self.refresh)
        self.refresh()

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        if self._chosen is not None:  # files may have come or gone since
            self._controller.workspace_files(self._chosen, again=True)

    def refresh(self) -> None:
        clear_layout(self._rows)
        clear_layout(self._undo)
        self.files: QListWidget | None = None
        c = self._controller
        if c.needs_setup or c.locked or c.paused:
            self._say("")
            self._chosen = None
            title = "Set up Windows Hello first" if c.needs_setup else CLOSED_TITLE
            body = SETUP_BODY if c.needs_setup else "Resume Eva to open them again."
            if self._beside:
                self._rows.addWidget(wrapped(title, role="muted"))
                return
            empty = EmptyState("folder", title, body)
            if c.needs_setup:
                set_up = button("Set up Windows Hello", kind="primary")
                set_up.clicked.connect(self.setup_requested)
                empty.add_action(set_up)
            self._rows.addWidget(empty)
            return
        self._show_attached()
        found = c.workspaces()
        self.add_button = button("Add a folder", kind=None if found else "primary")
        self.add_button.clicked.connect(self._add)
        if not found:
            if self._beside:
                self._rows.addWidget(wrapped(EMPTY_BODY, role="small"))
                self._rows.addWidget(self.add_button, 0, Qt.AlignmentFlag.AlignLeft)
                return
            empty = EmptyState("folder", EMPTY_TITLE, EMPTY_BODY)
            empty.add_action(self.add_button)
            self._rows.addWidget(empty)
            return
        if self._chosen not in {w.id for w in found}:
            self._chosen = found[0].id
        panel = Panel()
        for workspace in found:
            panel.add_row(self._workspace_row(workspace))
        self._rows.addWidget(panel)
        self._rows.addWidget(self.add_button, 0, Qt.AlignmentFlag.AlignLeft)
        self._show_files()
        self._show_changes()

    def _show_attached(self) -> None:
        attached = self._controller.attached
        if attached is None:
            return
        panel = Panel()
        head = QWidget()
        row = QHBoxLayout(head)
        row.setContentsMargins(14, 6, 6, 6)
        row.addWidget(IconLabel("file", role="accent_text", size=18))
        row.addWidget(ElidedLabel(attached.name), 1)
        self.close_file = button("Close", name="Stop using this file", kind="ghost")
        self.close_file.clicked.connect(self._controller.detach)
        row.addWidget(self.close_file)
        panel.add_row(head)
        notes = [
            "Your messages are about this file until you close it. The AI then forgets this talk, "
            "so it never mixes with other work."
        ]
        if attached.removed:
            count = attached.removed
            notes.append(f"{count} password{'s' if count > 1 else ''} or key taken out.")
        if attached.shortened:
            notes.append("It is long, so Eva reads only its beginning.")
        note = wrapped(" ".join(notes), role="small")
        note.setContentsMargins(14, 8, 14, 8)
        panel.add_row(note)
        view = QPlainTextEdit(attached.text[:PREVIEW])
        view.setReadOnly(True)
        view.setProperty("role", "codeView")
        view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        view.setAccessibleName(f"Text of {attached.name}")
        view.setTabChangesFocus(True)
        view.setFixedHeight(220)
        panel.add_row(view)
        self._rows.addWidget(panel)

    def _workspace_row(self, workspace: Workspace) -> QWidget:
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(14, 6, 6, 6)
        role = "accent_text" if workspace.id == self._chosen else "text_muted"
        row.addWidget(IconLabel("folder", role=role, size=18))
        name = ElidedLabel(workspace.name)
        name.setToolTip(plain_tooltip(workspace.root))
        row.addWidget(name, 1)
        if workspace.id == self._chosen:
            row.addWidget(label("Open", role="small"))
        else:
            choose = button("Open", name=f"Open {workspace.name}", kind="ghost")
            choose.clicked.connect(lambda: self._choose(workspace.id))
            row.addWidget(choose)
        remove = button("Remove", name=f"Remove {workspace.name}", kind="ghost")
        remove.clicked.connect(lambda: self._remove(workspace))
        row.addWidget(remove)
        return holder

    def _show_files(self) -> None:
        if self._chosen is None:
            return
        found = self._controller.workspace_files(self._chosen)
        if found is None:
            self._rows.addWidget(wrapped("Looking through the folder...", role="small"))
            return
        self._listed, problem = found
        if problem or not self._listed:
            self._rows.addWidget(
                wrapped(problem or "There are no text files Eva can read in it.", role="small")
            )
            return
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Find a file")
        self.filter.setAccessibleName("Find a file in this workspace")
        self.filter.textChanged.connect(self._fill)
        self._rows.addWidget(self.filter)
        self.files = QListWidget()
        self.files.setAccessibleName("Files Eva can read. Press Enter to ask about one.")
        self.files.setMinimumHeight(180 if self._beside else 300)
        self.files.itemActivated.connect(self._attach)
        self._rows.addWidget(self.files)
        self.more = label("", role="small")
        self._rows.addWidget(self.more)
        self._fill("")

    def _fill(self, wanted: str) -> None:
        if self.files is None:
            return
        self.files.clear()
        matching = [f for f in self._listed if wanted.casefold() in f.path.casefold()]
        for entry in matching[:SHOWN]:
            item = QListWidgetItem(entry.path)
            item.setToolTip(plain_tooltip(entry.path))
            self.files.addItem(item)
        rest = len(matching) - SHOWN
        self.more.setText(
            f"{rest} more. Type part of a name to find them." if rest > 0
            else "Double-click a file, or press Enter, to ask about it."
        )  # fmt: skip

    def _show_changes(self) -> None:
        """What Eva changed in this folder, each with a way back."""
        clear_layout(self._undo)
        c = self._controller
        if self._beside or self._chosen is None or c.needs_setup or c.locked or c.paused:
            return
        changes = c.tools.file_changes(self._chosen)
        if not changes:
            return
        self._undo.addWidget(label("Files Eva changed", role="section"))
        panel = Panel()
        for change in changes:
            holder = QWidget()
            row = QHBoxLayout(holder)
            row.setContentsMargins(14, 6, 6, 6)
            row.addWidget(ElidedLabel(change.path), 1)
            row.addWidget(label(c.when_text(change.at), role="small"))
            undo = button("Undo", name=f"Ask to undo the change to {change.path}", kind="ghost")
            undo.clicked.connect(lambda _=False, i=change.id: c.tools.undo(i))
            row.addWidget(undo)
            panel.add_row(holder)
        self._undo.addWidget(panel)

    # -- changes ----------------------------------------------------------------------------------

    def _choose(self, workspace_id: str) -> None:
        self._chosen = workspace_id
        self.refresh()

    def _attach(self, item: QListWidgetItem) -> None:
        if self._chosen is None:
            return
        self._say("Reading the file...")
        self._controller.attach(self._chosen, item.text(), self._attached)

    def _attached(self, problem: str) -> None:
        self._say(problem)
        if not problem:
            self.ask_requested.emit()

    def _add(self) -> None:
        path = self.pick_folder()
        if path:
            self._controller.add_workspace(path, self._added)

    def _added(self, workspace: Workspace | None, problem: str) -> None:
        if workspace is not None:
            self._choose(workspace.id)
        self._say(problem)

    def _remove(self, workspace: Workspace) -> None:
        question = Confirmation(
            f"Remove {workspace.name}?",
            "Eva may no longer read this folder, and what it remembers for it is deleted. The "
            "folder and its files stay as they are.",
            "Remove",
        )
        if self.ask(question):
            self._controller.remove_workspace(workspace.id)

    def _say(self, text: str) -> None:
        self.status.setText(text)
        self.status.setVisible(bool(text))


class WorkspacesPage(QWidget):
    def __init__(self, controller: DesktopController) -> None:
        super().__init__()
        page = PageColumn(self)
        page.add(wrapped(INTRO, role="muted"))
        self.view = WorkspaceView(controller)
        page.add(self.view)
        page.finish()


class SidePanel(QScrollArea):
    """Beside the conversation: the open file and folder, what waits, and what comes up."""

    review_requested = Signal(str)
    WIDTH = 340

    def __init__(self, controller: DesktopController) -> None:
        super().__init__()
        self._controller = controller
        self.setObjectName("SidePanel")
        self.setFixedWidth(self.WIDTH)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setAccessibleName("Workspace panel")
        content = QWidget()
        box = QVBoxLayout(content)
        box.setContentsMargins(16, 18, 16, 18)
        box.setSpacing(10)
        holder = QWidget()
        self._now = QVBoxLayout(holder)
        self._now.setContentsMargins(0, 0, 0, 0)
        self._now.setSpacing(6)
        box.addWidget(holder)
        box.addWidget(label("Workspace", role="section"))
        self.view = WorkspaceView(controller, beside=True)
        box.addWidget(self.view)
        box.addStretch(1)
        self.setWidget(content)
        for signal in (
            controller.approvals_changed,
            controller.reminders_changed,
            controller.controls_changed,
            controller.identity_changed,
        ):
            signal.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        clear_layout(self._now)
        c = self._controller
        self._now.addWidget(label("Waiting for your approval", role="section"))
        waiting = c.pending()
        if not waiting:
            self._now.addWidget(label("Nothing", role="small"))
        for view in waiting:
            row = QHBoxLayout()
            row.addWidget(ElidedLabel(view.title.rstrip("?")), 1)
            row.addWidget(label(clock_text(view.seconds_left), role="small"))
            review = button("Review", name=f"Review: {view.title}")
            review.clicked.connect(lambda _=False, i=view.id: self.review_requested.emit(i))
            row.addWidget(review)
            self._now.addLayout(row)
        self._now.addSpacing(6)
        self._now.addWidget(label("Coming up", role="section"))
        coming = [r for r in c.reminders() if r.state is ReminderState.SCHEDULED][:3]
        if not coming:
            self._now.addWidget(label("No reminders", role="small"))
        for reminder in coming:
            hidden = reminder.hidden or c.private
            self._now.addWidget(ElidedLabel("Hidden" if hidden else reminder.title))
            self._now.addWidget(wrapped(reminder.when_text, role="small"))
        self._now.addSpacing(6)
