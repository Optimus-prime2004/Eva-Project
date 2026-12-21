# Changelog

All notable changes to Eva are recorded here. Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions will follow semantic versioning once there is a release.

## [Unreleased]

### Added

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

- 2026-12-22: Architecture and security documents updated to match the E0 build: policy checks the deployment profile before the registry, the shipped database schema, Win+Alt+E as the default shortcut, the logging design and the E0 limitations.

### Fixed

- 2026-12-22 (final review): without a tray icon, closing the window left Eva running with nothing on screen; it now quits. Errors raised inside Qt callbacks were lost under `pythonw`; they are now written to `eva.log` as type and code location only.

### Security

- 2026-12-22: No network code in the app (enforced by an import test; sockets disabled in tests; no endpoints at runtime). Reminder text is restricted to an allow-list of Unicode categories, normalised to NFC, and stripped of invisible characters and stacked combining marks.
