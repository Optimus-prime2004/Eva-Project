"""Render Eva's own windows to PNG files with QWidget.grab() (no screen capture), using
synthetic data in a throwaway data folder.

.venv\\Scripts\\python.exe scripts\\capture_screenshots.py C:\\path\\to\\empty-scratch-folder

The folder must be empty or missing and must not be Eva's real data folder. Images go to
docs/screenshots/. The walkthrough doubles as a smoke test on the real Windows platform: each
step checks what it expects and the script exits non-zero if any check fails.
"""

from __future__ import annotations

import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QCoreApplication  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from eva.app import Composition, compose  # noqa: E402
from eva.core.clock import ManualClock  # noqa: E402
from eva.infra.paths import data_dir, ensure_layout  # noqa: E402
from eva.infra.security.dpapi import DpapiKeyProtector  # noqa: E402

OUT = ROOT / "docs" / "screenshots"
START = datetime(2026, 12, 21, 6, 0, tzinfo=UTC)  # 11:30 in Asia/Kolkata
ZONE = "Asia/Kolkata"


def pump(seconds: float = 0.15) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        time.sleep(0.01)


def save(widget: QWidget, name: str) -> None:
    pump()
    if not widget.grab().save(str(OUT / name), "PNG"):
        raise SystemExit(f"could not write {name}")
    print(f"saved docs/screenshots/{name}")


def check(ok: bool, what: str) -> None:
    if not ok:
        raise SystemExit(f"walkthrough check failed: {what}")
    print(f"ok: {what}")


def say(c: Composition, text: str) -> None:
    home = c.window.home
    home.input.setText(text)
    home.send_button.click()
    pump()


def walkthrough(c: Composition, clock: ManualClock) -> None:
    window, controller = c.window, c.controller
    window.resize(1280, 800)
    window.show()
    controller.startup()
    pump(0.5)

    say(c, 'translate "good morning" to tamil')
    say(c, "remind me to call the plumber at 5 pm")
    approvals = window.approval_windows()
    check(len(approvals) == 1, "a reminder request opens one approval window")
    approval = approvals[0]
    check(not approval.approve_button.isEnabled(), "Approve starts disabled")
    check(approval.focusWidget() is approval.deny_button, "Deny has the initial focus")
    save(window, "01-home-with-request.png")
    pump(1.2)
    check(approval.approve_button.isEnabled(), "Approve arms after one second")
    save(approval, "02-approval-window.png")

    approval.approve_button.click()
    pump()
    check(controller.messages[-1].text.startswith("Approved once."), "approval creates it once")
    window.show_page(window.reminders_page)
    check(window.reminders_page.upcoming_titles() == ["Call the plumber"], "reminder is listed")
    save(window, "03-reminders.png")

    window.show_page(window.activity_page)
    window.activity_page.verify_button.click()
    check(
        window.activity_page.verify_label.text().startswith("History verified"),
        "activity history verifies",
    )
    save(window, "04-activity.png")

    window.show_page(window.privacy_page)
    save(window, "05-privacy.png")
    window.show_page(window.settings_page)
    save(window, "06-settings.png")

    window.show_page(window.home)
    say(c, "remind me to stretch in 2 minutes")
    stretch = window.approval_windows()[-1]
    pump(1.2)
    stretch.approve_button.click()
    clock.advance(125)
    controller.tick()
    pump()
    check(window.reminder_popup.isVisible(), "a due reminder opens the reminder card")
    check(window.reminder_popup.title_label.text() == "Stretch", "the card shows the reminder")
    save(window.reminder_popup, "07-reminder-due.png")
    window.reminder_popup.dismiss_button.click()

    window.overlay.toggle()
    window.overlay.input.setText("help")
    window.overlay.send_button.click()
    pump()
    check(window.overlay.reply_label.text() != "", "quick ask answers")
    save(window.overlay, "08-quick-ask.png")
    window.overlay.hide()

    window.pause_button.click()
    say(c, "remind me to stretch in 5 minutes")
    check(window.pause_button.text() == "Resume", "Pause everything switches to Resume")
    save(window, "09-paused.png")
    window.pause_button.click()

    window.lock_button.click()
    check(window.is_content_hidden(), "lock hides conversation and panels")
    save(window, "10-locked.png")
    window.unlock_button.click()

    window.resize(860, 760)
    pump(0.3)
    check(not window.right_panel.isVisible(), "right panel hides below 960 px")
    save(window, "11-narrow-window.png")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    data = Path(argv[1]).resolve()
    real = data_dir({k: v for k, v in os.environ.items() if k != "EVA_DATA_DIR"}).resolve()
    if data == real or real in data.parents:
        raise SystemExit("refusing to use Eva's real data folder")
    if data.exists() and any(data.iterdir()):
        raise SystemExit("data folder must be empty or missing")
    OUT.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv[:1])
    clock = ManualClock(START)
    composition = compose(
        app, ensure_layout(data), protector=DpapiKeyProtector(), clock=clock, zone=ZONE,
        reduce_motion=True, use_tray=False, use_hotkey=False,
    )  # fmt: skip
    print(f"Qt platform: {app.platformName()}")
    try:
        walkthrough(composition, clock)
    finally:
        composition.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
