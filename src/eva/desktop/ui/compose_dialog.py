"""The window a WhatsApp message or a mail is written in. Nothing is sent from here: "Continue"
asks for approval, and what is approved is opened in WhatsApp or the mail program, where the owner
presses Send. A suggestion of the model only ever replaces the text in a field, and can be put back.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from eva.core.application import Compose, Help, Language
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.identity_dialogs import FittedDialog
from eva.desktop.ui.widgets import (
    FlowLayout,
    SegmentedControl,
    button,
    clear_layout,
    label,
    scrolled,
    wrapped,
)

NOT_SENT = {
    "whatsapp": "Eva doesn't send it. After your approval WhatsApp opens in your browser with this "
    "text, and you press Send there.",
    "email": "Eva doesn't send it. After your approval your mail program opens with this mail, and "
    "you press Send there.",
}
ATTACH = "Eva can't add files to a mail. It lists them so that you don't forget them: {}"
LANGUAGES = (
    (Language.ENGLISH, "English"), (Language.TAMIL, "Tamil"), (Language.TANGLISH, "Tanglish"),
)  # fmt: skip
MOST_FILES = 10
PEEK = 600  # characters shown of a text file
PLAIN = (".txt", ".md", ".csv", ".log")


class ComposeDialog(FittedDialog):
    def __init__(
        self, parent: QWidget | None, controller: DesktopController, draft: Compose
    ) -> None:
        super().__init__(parent, "Write a mail" if draft.how == "email" else "Write a message")
        self._controller = controller
        self._how = draft.how
        self._files: list[Path] = []
        self._before: tuple[str, str] | None = None  # what a suggestion replaced
        self._waiting = False
        self.pick: Callable[[], list[str]] = lambda: QFileDialog.getOpenFileNames(
            self, "Files to remember"
        )[0]
        body = QWidget()
        box = QVBoxLayout(body)
        box.setContentsMargins(0, 0, 8, 0)
        box.setSpacing(8)
        mail = self._how == "email"
        self.to = QLineEdit(draft.to)
        self.to.setAccessibleName("To: addresses, with commas" if mail else "To: phone number")
        self.to.setPlaceholderText("name@example.com" if mail else "+91 98765 43210")
        who = f"To {draft.contact}" if draft.contact and draft.contact != draft.to else "To"
        self.who = label(who, role="section")
        self.to.textEdited.connect(lambda _text: self.who.setText("To"))
        box.addWidget(self.who)
        box.addWidget(self.to)
        self.subject = QLineEdit(draft.subject)
        self.subject.setMaxLength(150)
        self.subject.setAccessibleName("Subject")
        if mail:
            box.addWidget(label("Subject", role="section"))
            box.addWidget(self.subject)
        box.addWidget(label("Text", role="section"))
        self.text = QPlainTextEdit(draft.text)
        self.text.setAccessibleName("Text")
        self.text.setTabChangesFocus(True)
        self.text.setMinimumHeight(140)
        box.addWidget(self.text, 1)
        box.addWidget(self._helpers(mail))
        self.status = wrapped("", role="small")
        self.status.setAccessibleDescription("Message status")
        self.status.hide()
        box.addWidget(self.status)
        self.files = QWidget()
        self._file_rows = QVBoxLayout(self.files)
        self._file_rows.setContentsMargins(0, 0, 0, 0)
        if mail:
            box.addWidget(self.files)
        box.addWidget(wrapped(NOT_SENT[self._how], role="small"))

        self.cancel_button = button("Close", name="Close without doing anything", kind="ghost")
        self.cancel_button.clicked.connect(self.reject)
        self.copy_button = button("Copy the text")
        self.copy_button.clicked.connect(self._copy)
        self.go_button = button("Continue", name="Continue to the approval", kind="primary")
        self.go_button.clicked.connect(self._continue)
        for other in (self.cancel_button, self.copy_button, self.go_button):
            other.setAutoDefault(False)  # Enter in a field must not go on by itself
        feet = QHBoxLayout()
        feet.addWidget(self.cancel_button)
        feet.addStretch(1)
        feet.addWidget(self.copy_button)
        feet.addWidget(self.go_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(12)
        layout.addWidget(scrolled(body, "ComposeBody"), 1)
        layout.addLayout(feet)
        self._show_files()
        (self.text if draft.to else self.to).setFocus()

    # -- help from the model ----------------------------------------------------------------------

    def _helpers(self, mail: bool) -> QWidget:
        holder = QWidget()
        rows = QVBoxLayout(holder)
        rows.setContentsMargins(0, 0, 0, 0)
        first = QHBoxLayout()
        self.translate_button = button("Translate to", kind="ghost")
        self.language = SegmentedControl(tuple((c.value, name) for c, name in LANGUAGES))
        self.language.setAccessibleName("Language to translate to")
        self.language.set_value(Language.ENGLISH.value)
        self.translate_button.clicked.connect(lambda: self._help(Help.TRANSLATE))
        first.addWidget(self.translate_button)
        first.addWidget(self.language)
        first.addStretch(1)
        rows.addLayout(first)
        others = QWidget()
        flow = FlowLayout(others)
        self.professional_button = button("Make it professional", kind="ghost")
        self.professional_button.clicked.connect(lambda: self._help(Help.PROFESSIONAL))
        self.reply_button = button("Draft a reply to this text", kind="ghost")
        self.reply_button.setToolTip("Paste what you received, then press this")
        self.reply_button.clicked.connect(lambda: self._help(Help.REPLY))
        self.subject_button = button("Suggest a subject", kind="ghost")
        self.subject_button.clicked.connect(lambda: self._help(Help.SUBJECT))
        self.back_button = button("Put it back", name="Put back what was there", kind="ghost")
        self.back_button.clicked.connect(self._put_back)
        self.back_button.hide()
        self._help_buttons = [self.translate_button, self.professional_button, self.reply_button]
        if mail:
            self._help_buttons.append(self.subject_button)
        for one in (*self._help_buttons[1:], self.back_button):
            flow.addWidget(one)
        for one in (*self._help_buttons, self.back_button):
            one.setAutoDefault(False)
        rows.addWidget(others)
        return holder

    def _help(self, wanted: Help) -> None:
        language = Language(self.language.value() or Language.ENGLISH)
        now = self.text.toPlainText()

        def done(answer: str | None, problem: str) -> None:
            self._busy(False)
            if answer is None:
                self._say(problem)
                return
            if self.text.toPlainText() != now:
                self._say("You changed the text meanwhile, so I left it as it is.")
                return
            self._before = self.subject.text(), now
            self.back_button.show()
            if wanted is Help.SUBJECT:
                self.subject.setText(answer)
            else:
                self.text.setPlainText(answer)
            self._say("Written by the local AI. Read it before you use it.")

        self._busy(True)
        self._say("The local AI is writing...")
        self._controller.tools.help_write(wanted, now, language, done)

    def _busy(self, on: bool) -> None:
        self._waiting = on
        for one in (*self._help_buttons, self.go_button):
            one.setEnabled(not on)

    def _put_back(self) -> None:
        if self._before is not None:
            subject, text = self._before
            self.subject.setText(subject)
            self.text.setPlainText(text)
            self._before = None
        self.back_button.hide()
        self._say("")

    def _say(self, text: str) -> None:
        self.status.setText(text)
        self.status.setVisible(bool(text))

    # -- files to remember -------------------------------------------------------------------------

    def _show_files(self) -> None:
        clear_layout(self._file_rows)
        add = button("Add a file to remember", kind="ghost")
        add.setAutoDefault(False)
        add.clicked.connect(self._add_files)
        self._file_rows.addWidget(add, 0, Qt.AlignmentFlag.AlignLeft)
        if self._files:
            names = "the names go into the approval window."
            self._file_rows.addWidget(wrapped(ATTACH.format(names), role="small"))
        for path in self._files:
            row = QHBoxLayout()
            text = QVBoxLayout()
            text.setSpacing(2)
            text.addWidget(wrapped(path.name))
            about, peek = _about(path)
            text.addWidget(label(about, role="small"))
            if peek:
                text.addWidget(wrapped(peek, role="small"))
            row.addLayout(text, 1)
            remove = button("Remove", name=f"Remove: {path.name}", kind="ghost")
            remove.setAutoDefault(False)
            remove.clicked.connect(lambda _=False, p=path: self._remove(p))
            row.addWidget(remove, 0, Qt.AlignmentFlag.AlignTop)
            self._file_rows.addLayout(row)

    def _add_files(self) -> None:
        chosen = [Path(p) for p in self.pick()]
        self._files = list(dict.fromkeys([*self._files, *chosen]))[:MOST_FILES]
        self._show_files()

    def _remove(self, path: Path) -> None:
        self._files.remove(path)
        self._show_files()

    # -- what comes of it --------------------------------------------------------------------------

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText(self.text.toPlainText())
        self.copy_button.setText("Copied")

    def _continue(self) -> None:
        tools, text = self._controller.tools, self.text.toPlainText()
        if self._how == "email":
            to = [a.strip() for a in self.to.text().replace(";", ",").split(",") if a.strip()]
            names = tuple(p.name for p in self._files)
            problem = tools.prepare_mail(to, self.subject.text().strip(), text, names)
        else:
            problem = tools.prepare_message(self.to.text(), text)
        if problem:
            self._say(problem)
        else:
            self.accept()

    def done(self, result: int) -> None:
        """However it closes, nothing of it stays."""
        if self._waiting:
            self._waiting = False
            self._controller.ai.cancel()
        for field in (self.to, self.subject):
            field.clear()
        self.text.setPlainText("")
        self._files, self._before = [], None
        super().done(result)


def _about(path: Path) -> tuple[str, str]:
    """Its size, and the beginning of a plain text file."""
    try:
        size = path.stat().st_size
        shown = f"{size / 2**20:.1f} MB" if size >= 2**20 else f"{max(1, size // 1024)} KB"
        kind = path.suffix.removeprefix(".").upper() or "File"
        if path.suffix.casefold() not in PLAIN:
            return f"{kind}, {shown}", ""
        with path.open(encoding="utf-8", errors="replace") as file:
            peek = file.read(PEEK).strip()
    except OSError:
        return "I can't open this file", ""
    return f"{kind}, {shown}", "\n".join(peek.splitlines()[:6])
