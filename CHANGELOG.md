# Changelog

All notable changes to Eva are recorded here. Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions will follow semantic versioning once there is a release.

## [Unreleased]

### Added

- 2026-12-22 (E0.1 refinement, on the same unreleased build):
  - Design system: central tokens for colour, type, spacing and radii; Premium Dark, Premium Light and Match Windows themes (switchable at runtime; Windows high contrast still wins); painter-drawn icons; an animated orb with eight states (idle, ready, working, waiting for approval, done, error, paused, locked) and three future voice states that nothing can reach yet; a new logo and app icon.
  - New shell: collapsible sidebar (New conversation, Home, Reminders, Activity, Privacy and security, Settings), a top bar with page title, orb state, "On this PC" and "No network" chips, theme menu, Pause everything and Lock; conversation bubbles, suggested commands for real features only, a floating multiline composer with a clear button and shortcut hint.
  - Quick ask as a floating window: small orb, fade in and out, drag to move (position remembered), Esc to dismiss, optional always on top.
  - Approval window redesign: action, exact details, target, where the request came from, countdown, the verification method ("Demo confirmation", with Windows Hello named for E1), icons per row; details scroll on short screens while Deny and Approve once stay in view.
  - First-launch welcome (theme, an optional display name stored encrypted, the shortcut and the safety controls); text size (90 to 125 %), reduced motion, a custom global shortcut, quick-ask always-on-top.
  - Retention you can set per kind of record, with a preview of what clean-up would remove, and Delete reminder history and Delete all local data (typed confirmation).
  - A notice when something goes wrong inside Eva, without your text; recovery messages when the encryption key is missing or belongs to another database.
  - Scripts: `capture_screenshots.py` renders every screen in both themes and checks a scaling matrix (`--scaling`); `measure.ps1` measures start-up, memory and idle CPU per core and per machine.
  - Screenshots: `docs/screenshots/e0.1/` (dark, light, scaling); the E0 set moved to `docs/screenshots/e0/`.
  - 821 automated tests (342 unit, 213 integration, 266 GUI); the 266 GUI tests also run on the real Windows desktop with `check.ps1 -RealGui`.
- 2026-12-22 (E0): Windows desktop app, version `0.1.0.dev0`, run from source (`scripts\run.ps1`).
  - Tray app with main window, quick ask (Win+Alt+E), single instance per data folder, close to tray.
  - Typed chat with a fixed command set: help, reminders, sample translation (labelled demo data), stop, pause everything. Clarifies AM/PM, past times, missing text and daylight-saving gaps.
  - Local reminders, created or canceled only after approval in a separate window (Deny focused, Approve armed after 1 s, 2-minute expiry, single use, bound to the details shown). Exactly-once delivery, late and missed labels, restart recovery.
  - Deny-by-default policy engine with an action registry; company data, work-data sync and cloud AI always refused.
  - Emergency pause (survives restart) and a lock screen that hides private content.
  - Activity history with an allow-list of events, an HMAC chain, Verify, Delete history and 90-day retention.
  - SQLite storage with WAL and secure delete; reminder text and approval previews encrypted with AES-256-GCM under a key wrapped by Windows DPAPI; checksummed migrations with a backup before each upgrade.
  - Allow-list JSON application log that never records typed text.
  - Privacy page and "What Eva can use" strip showing each capability's real state; Settings for reduced motion and the global shortcut.
  - Versioned contracts (`contracts/v1`) with JSON schemas and canonical-JSON test vectors for the future Android app.
  - Bundled fonts: Mukta Malar and JetBrains Mono (SIL OFL 1.1).
  - Scripts: `setup.ps1` (hash-checked install), `run.ps1`, `check.ps1` (`-SkipAudit`, `-RealGui`), `lock.ps1`, `capture_screenshots.py`.
  - 526 automated tests, plus 45 GUI tests that also run on the real Windows desktop.
  - Documents: `README.md`, `docs/STATUS.md`, `docs/manual-test-checklist-windows.md`, `docs/dependency-compatibility.md`, `docs/screenshots/`.
- 2026-12-21: Planning drafts for owner review: `docs/ARCHITECTURE.md`, `docs/SECURITY.md`, `docs/IMPLEMENTATION_PLAN.md`, `docs/PROGRESS.md`, `docs/TEST_REPORT.md`.

### Changed

- 2026-12-22 (E0.1): Lock persists across restarts and is enforced by the core: reading reminders, requests or activity, verifying or deleting history, changing settings, dismissing cards and resuming are refused while locked; new requests are refused by the policy engine. Pause and lock both hide reminder text in cards and lists until Resume or Unlock. Closing an approval window, or pressing Esc in it, cancels its request (the window says so).
- 2026-12-22 (E0.1): Activity retention is configurable (30 to 365 days) and joins clean-up for finished reminders and closed or completed requests (defaults 30, 7, 7, 30 and 90 days). Trimming history keeps the chain verifiable.
- 2026-12-22 (E0.1): The reminder tick runs once a second only while a request waits or a reminder is due within a minute; otherwise every 30 seconds, with a precise timer for the next due reminder. The orb animates only while visible, not minimised and motion is allowed.
- 2026-12-22 (E0.1): The Approvals page is gone from navigation; a waiting request shows in a strip on Home with its countdown and Review.
- 2026-12-22: Architecture and security documents updated to match the E0 build: policy checks the deployment profile before the registry, the shipped database schema, Win+Alt+E as the default shortcut, the logging design and the E0 limitations.

### Fixed

- 2026-12-22 (E0.1): Deleting only the `keys` folder no longer makes Eva create a new key and then fail; Eva explains how to recover and changes nothing (L10). A key that does not belong to the database is refused the same way.
- 2026-12-22 (E0.1): Unexpected errors now show a short notice as well as being logged (L12).
- 2026-12-22 (E0.1): A system clock set far ahead no longer removes history early: automatic clean-up holds until you confirm the clock (L11).
- 2026-12-22 (E0.1): Found by the real-desktop runs and renders, each with a test: the approval window could be taller than a 1366x768 screen at 125 %; the top bar overflowed beside the open sidebar at 911 px; a drop-shadow effect re-blurred the composer on every caret blink; scroll handles were nearly invisible; Windows gave menus, drop-down lists and the activity header its own font; 23 labels briefly appeared as separate windows during start-up (start-up to ready fell from 1.81 s to 0.77 s).
- 2026-12-22 (E0.1): Correction: the E0 report said Enter does nothing in the approval window (L4). That was wrong: Enter presses the focused button, which is Deny when the window opens; an existing test already proved it.
- 2026-12-22 (E0.1 independent review, each with a test that failed first):
  - A failing reminder tick no longer stops the reminder timer for the rest of the session.
  - Resume is no longer offered while Eva is locked (it raised an error); Verify history and Delete history explain the lock instead of failing.
  - Deleted reminder text no longer stays on screen: the reminder card re-reads what still exists, and an approval window whose request is gone closes.
  - Pausing now hides the conversation from before the pause (with a note), closes canceled approval windows and clears quick ask's reply, so no reminder text stays visible.
  - Windows high contrast now reaches icons, switches, the theme menu, Eva's mark and chat avatars, draws no shadows, and is followed while Eva runs.
  - A long data folder is shown whole in Settings (a read-only field that scrolls) instead of being cut off.
- 2026-12-22 (E0 final review): without a tray icon, closing the window left Eva running with nothing on screen; it now quits. Errors raised inside Qt callbacks were lost under `pythonw`; they are now written to `eva.log` as type and code location only.

### Security

- 2026-12-22 (E0.1 independent review): a database from before E0.1 records its key check value only after the key decrypts one of its rows, so a wrong key is never trusted. Delete all local data also removes the database copies taken before upgrades, and clean-up removes those copies after 7 days.
- 2026-12-22 (E0.1): Lock, pause and private-data rules moved from the widgets into `EvaCore` and the policy engine, so no screen can bypass them. The display name is stored encrypted (`private_settings`, migration 0002). A key check value detects a key that does not match the database; no replacement key is ever generated when data exists. The approval preview now includes the target, bound into the approval digest.
- 2026-12-22: No network code in the app (enforced by an import test; sockets disabled in tests; no endpoints at runtime). Reminder text is restricted to an allow-list of Unicode categories, normalised to NFC, and stripped of invisible characters and stacked combining marks.
