"""Contacts: the people the owner saved. Only here can one be added, changed or deleted."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QComboBox, QFileDialog, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from eva.core.application import Compose, Contact
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.dialogs import Confirmation, ask_confirmation
from eva.desktop.ui.pages.layout import PageColumn
from eva.desktop.ui.widgets import EmptyState, Panel, button, clear_layout, label, wrapped

INTRO = (
    'People you want to write to, encrypted on this PC. Say or type "message Amma" and Eva '
    "prepares it for you. Eva never adds anyone itself, never guesses who you mean, and never "
    "sends a message."
)
LABELS = ("mobile", "home", "work", "phone")
SHOWN = 100
PREVIEW = 12  # names shown before an import


class ContactsPage(QWidget):
    setup_requested = Signal()
    compose_requested = Signal(object)

    def __init__(self, controller: DesktopController) -> None:
        super().__init__()
        self._controller = controller
        self._tools = controller.tools
        self.ask: Callable[[Confirmation], bool] = lambda c: ask_confirmation(self, c)
        self.pick: Callable[[], str] = lambda: QFileDialog.getOpenFileName(
            self, "Import contacts", "", "Contacts (*.vcf *.csv)"
        )[0]
        self._editing: Contact | None = None
        page = PageColumn(self)
        page.add(wrapped(INTRO, role="muted"))
        self.entry = QWidget()
        row = QHBoxLayout(self.entry)
        row.setContentsMargins(0, 6, 0, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search")
        self.search.setAccessibleName("Search your contacts")
        self.search.textChanged.connect(lambda _text: self.refresh())
        self.add_button = button("Add a contact", kind="primary")
        self.add_button.clicked.connect(lambda: self._edit(Contact("")))
        self.import_button = button("Import", name="Import contacts from a file")
        self.import_button.clicked.connect(self._import)
        row.addWidget(self.search, 1)
        row.addWidget(self.import_button)
        row.addWidget(self.add_button)
        page.add(self.entry)
        self.status = wrapped("", role="small")
        self.status.setAccessibleDescription("Contacts status")
        self.status.hide()
        page.add(self.status)
        self._body = QWidget()
        self._rows = QVBoxLayout(self._body)
        self._rows.setContentsMargins(0, 4, 0, 0)
        self._rows.setSpacing(10)
        page.add(self._body)
        page.finish()
        for signal in (
            self._tools.contacts_changed, controller.controls_changed, controller.identity_changed,
            controller.data_deleted,
        ):  # fmt: skip
            signal.connect(self.refresh)
        self.refresh()

    def forget(self) -> None:
        self._editing = None
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self._say("")

    def _say(self, text: str) -> None:
        self.status.setText(text)
        self.status.setVisible(bool(text))

    # -- what is shown ----------------------------------------------------------------------------

    def refresh(self) -> None:
        people = self._tools.contacts()
        hidden = self._controller.private
        self.entry.setVisible(people is not None and not hidden)
        if people is None or hidden:
            self.forget()
        clear_layout(self._rows)
        if people is None:
            self._rows.addWidget(self._closed())
            return
        if hidden:
            self._rows.addWidget(
                EmptyState("lock", "Hidden in Private mode", "Your contacts are still there.")
            )
            return
        if self._editing is not None:
            self._rows.addWidget(_Form(self._editing, self._save, lambda: self._edit(None)))
            return
        words = self.search.text().casefold().split()
        fits = [c for c in people if all(w in _all_of(c) for w in words)]
        if not people:
            self._rows.addWidget(
                EmptyState(
                    "person", "No contacts yet", "Add someone, or import a .vcf or .csv file."
                )
            )
        elif not fits:
            self._rows.addWidget(label("Nobody fits that.", role="small"))
        else:
            panel = Panel()
            for contact in fits[:SHOWN]:
                panel.add_row(self._row(contact))
            self._rows.addWidget(panel)
            if len(fits) > SHOWN:
                more = f"{len(fits) - SHOWN} more. Search to find them."
                self._rows.addWidget(label(more, role="small"))

    def _closed(self) -> EmptyState:
        if not self._controller.needs_setup:
            return EmptyState(
                "lock", "Closed for now", "Unlock and resume Eva to see your contacts again."
            )
        empty = EmptyState(
            "shield_check", "Set up Windows Hello first",
            "Eva keeps your contacts once it can check that it is you.",
        )  # fmt: skip
        set_up = button("Set up Windows Hello", kind="primary")
        set_up.clicked.connect(self.setup_requested)
        empty.add_action(set_up)
        return empty

    def _row(self, contact: Contact) -> QWidget:
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(16, 10, 10, 10)
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(wrapped(contact.name))
        about = ", ".join(filter(None, (contact.relation, *contact.aliases)))
        ways = ", ".join([*(f"{name} {n}" for name, n in contact.phones), *contact.emails])
        for line in filter(None, (about, ways)):
            text.addWidget(wrapped(line, role="small"))
        row.addLayout(text, 1)
        if contact.phones:
            numbers = dict(contact.phones)
            to = numbers.get("mobile", contact.phones[0][1])
            write = button(
                "Message", name=f"Write a WhatsApp message to {contact.name}", kind="ghost"
            )
            write.clicked.connect(
                lambda: self.compose_requested.emit(Compose("whatsapp", contact.name, to))
            )
            row.addWidget(write)
        if contact.emails:
            mail = button("Mail", name=f"Write a mail to {contact.name}", kind="ghost")
            mail.clicked.connect(
                lambda: self.compose_requested.emit(
                    Compose("email", contact.name, contact.emails[0])
                )
            )
            row.addWidget(mail)
        change = button("Change", name=f"Change {contact.name}", kind="ghost")
        change.clicked.connect(lambda: self._edit(contact))
        delete = button("Delete", name=f"Delete {contact.name}", kind="ghost")
        delete.clicked.connect(lambda: self._delete(contact))
        row.addWidget(change)
        row.addWidget(delete)
        return holder

    # -- changing ---------------------------------------------------------------------------------

    def _edit(self, contact: Contact | None) -> None:
        self._editing = contact
        self._say("")
        self.refresh()

    def _save(self, contact: Contact) -> str:
        """Why it can't be saved, or ""."""
        same, problem = self._tools.same_contacts(contact)
        if problem:
            return problem
        if same and not self.ask(
            Confirmation(
                "Save it anyway?",
                f"This may be someone you have already: {', '.join(c.name for c in same[:5])}. "
                "The name, a number or an address is the same.",
                "Save anyway",
            )
        ):
            return "Not saved."
        saved, said = self._tools.save_contact(contact)
        if not saved:
            return said
        self._edit(None)
        self._say(said)
        return ""

    def _delete(self, contact: Contact) -> None:
        question = Confirmation(
            f"Delete {contact.name}?", "They are removed from Eva. This can't be undone.", "Delete"
        )
        if self.ask(question):
            self._say(self._tools.delete_contact(contact.id))

    def _import(self) -> None:
        chosen = self.pick()
        if not chosen:
            return
        self._say("Reading the file...")

        def read(found: list[Contact], skipped: int, problem: str) -> None:
            if problem or not found:
                self._say(problem or "I found no contacts in that file.")
                return
            names = "\n".join(c.name for c in found[:PREVIEW])
            more = f"\nand {len(found) - PREVIEW} more" if len(found) > PREVIEW else ""
            left = f"\n\n{skipped} entries can't be used and are left out." if skipped else ""
            people = "1 contact" if len(found) == 1 else f"{len(found)} contacts"
            question = Confirmation(
                f"Import {people}?",
                f"{names}{more}{left}\n\nPeople you have already are left out.",
                "Import",
            )
            self._say(self._tools.import_contacts(found) if self.ask(question) else "")

        self._tools.read_contacts(Path(chosen), read)


def _all_of(contact: Contact) -> str:
    numbers = [n for _, n in contact.phones]
    return " ".join(
        (contact.name, contact.relation, *contact.aliases, *numbers, *contact.emails)
    ).casefold()


class _Form(Panel):
    """One person. Several numbers get a line each; addresses and other names have commas."""

    def __init__(
        self, contact: Contact, save: Callable[[Contact], str], cancel: Callable[[], None]
    ) -> None:
        super().__init__()
        self._contact, self._keep = contact, save
        holder = QWidget()
        box = QVBoxLayout(holder)
        box.setContentsMargins(16, 14, 16, 14)
        box.setSpacing(6)
        self.name = _field(box, "Name", contact.name, "Priya Raman")
        box.addWidget(label("Phone numbers", role="section"))
        self._phones = QVBoxLayout()
        self.phones: list[tuple[QComboBox, QLineEdit]] = []
        box.addLayout(self._phones)
        for kind, number in contact.phones or (("mobile", ""),):
            self._add_phone(kind, number)
        more = button("Another number", kind="ghost")
        more.clicked.connect(lambda: self._add_phone("mobile", ""))
        box.addWidget(more, 0, Qt.AlignmentFlag.AlignLeft)
        self.emails = _field(box, "Email addresses", ", ".join(contact.emails), "priya@example.com")
        self.relation = _field(box, "Who this is to you", contact.relation, "sister, doctor")
        self.aliases = _field(box, "Other names you use", ", ".join(contact.aliases), "Pri, பிரியா")
        self.problem = wrapped("", role="small")
        self.problem.setAccessibleDescription("Why it can't be saved")
        self.problem.hide()
        box.addWidget(self.problem)
        feet = QHBoxLayout()
        feet.addStretch(1)
        stop = button("Cancel", kind="ghost")
        stop.clicked.connect(cancel)
        self.save_button = button("Save", name="Save this contact", kind="primary")
        self.save_button.clicked.connect(self._save)
        feet.addWidget(stop)
        feet.addWidget(self.save_button)
        box.addLayout(feet)
        self.add_row(holder)
        self.name.setFocus()

    def _add_phone(self, kind: str, number: str) -> None:
        if len(self.phones) >= 8:
            return
        line = QHBoxLayout()
        kinds = QComboBox()
        kinds.addItems([name.capitalize() for name in LABELS])
        kinds.setCurrentIndex(LABELS.index(kind) if kind in LABELS else 3)
        kinds.setAccessibleName("Kind of number")
        field = QLineEdit(number)
        field.setPlaceholderText("+91 98765 43210")
        field.setAccessibleName("Phone number")
        line.addWidget(kinds)
        line.addWidget(field, 1)
        self._phones.addLayout(line)
        self.phones.append((kinds, field))

    def _save(self) -> None:
        contact = Contact(
            name=self.name.text(),
            phones=tuple(
                (LABELS[kinds.currentIndex()], field.text())
                for kinds, field in self.phones
                if field.text().strip()
            ),
            emails=_many(self.emails),
            aliases=_many(self.aliases),
            relation=self.relation.text(),
            id=self._contact.id,
        )
        if problem := self._keep(contact):
            self.problem.setText(problem)
            self.problem.show()


def _field(box: QVBoxLayout, title: str, text: str, example: str) -> QLineEdit:
    box.addWidget(label(title, role="section"))
    field = QLineEdit(text)
    field.setPlaceholderText(f"For example: {example}")
    field.setAccessibleName(title)
    box.addWidget(field)
    return field


def _many(field: QLineEdit) -> tuple[str, ...]:
    return tuple(part.strip() for part in field.text().split(",") if part.strip())
