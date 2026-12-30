"""Settings for the daily briefing, and what is missing before a mail account can be connected."""

from __future__ import annotations

from PySide6.QtCore import QObject

from eva.core.application import BRIEFING, BRIEFING_PARTS, mail_accounts
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.pages.layout import PageColumn
from eva.desktop.ui.widgets import Panel, SettingRow, Toggle, label, wrapped

INTRO = 'Say or type "brief me", or "what\'s on tomorrow?". Choose what Eva tells you.'
NAMES = {
    "calendar": ("Calendar", ""),
    "reminders": ("Reminders still to come", ""),
    "overdue": ("Missed reminders", "Those of the last day that came while Eva wasn't running."),
    "tasks": ("Open tasks", ""),
    "focus": ("Focus timer", "Only while it runs."),
    "battery": ("Battery", ""),
    "weather": (
        "Weather", "Asks Open-Meteo about your usual place. Needs looking things up online."
    ),
}  # fmt: skip
MAIL = (
    "Eva opens a finished mail in your usual mail program, and you send it there. Putting drafts "
    "straight into an account isn't available yet, so Eva never asks you to sign in to one."
)


class BriefingSettings(QObject):
    def __init__(self, page: PageColumn, controller: DesktopController) -> None:
        super().__init__()
        self._controller = controller
        page.section("Daily briefing")
        page.add(wrapped(INTRO, role="small"))
        panel = Panel()
        self.toggles: dict[str, Toggle] = {}
        for part in BRIEFING_PARTS:
            name, about = NAMES[part]
            toggle = self.toggles[part] = Toggle(f"In the briefing: {name}")
            toggle.toggled.connect(self._save)
            panel.add_row(SettingRow(name, about, toggle))
        page.add(panel)
        controller.settings_changed.connect(lambda _key: self.load())
        self.load()

    def load(self) -> None:
        wanted = self._controller.setting(BRIEFING)
        parts = wanted if isinstance(wanted, list) else []
        for part, toggle in self.toggles.items():
            toggle.blockSignals(True)
            toggle.setChecked(part in parts)
            toggle.blockSignals(False)

    def _save(self) -> None:
        self._controller.set_setting(
            BRIEFING, [part for part, toggle in self.toggles.items() if toggle.isChecked()]
        )
        self.load()  # it stays as it was if it couldn't be saved


class MailSettings(QObject):
    def __init__(self, page: PageColumn) -> None:
        super().__init__()
        page.section("Mail accounts")
        page.add(wrapped(MAIL, role="small"))
        panel = Panel()
        for account in mail_accounts():
            panel.add_row(
                SettingRow(account.name, account.missing, label("Not available yet", role="small"))
            )
        page.add(panel)
