# EVA — Test Report

This report records only tests that were actually run, with the exact command, environment and output. Features without a recorded passing test are untested.

## Summary

| Milestone | Automated | Real Windows launch | Manual (owner) | Real device | Benchmarks |
|---|---|---|---|---|---|
| E0 | **526 passed** (offscreen) + **45 GUI passed on the real Windows desktop**; ruff, format, mypy strict and pip-audit clean | Done: launch, shortcut registration, second instance, kill and relaunch, network check, resource use, scripted walkthrough (13 checks) | **Pending**: `docs/manual-test-checklist-windows.md` | n/a | Resource use measured (below) |

## Test environment

| Item | Value |
|---|---|
| OS | Windows 11 Home Single Language, **Insider Preview** build 28120 (results are not a substitute for a stable release, `SECURITY.md` R8) |
| Display | 125 % scaling (device pixel ratio 1.25) |
| CPU / RAM | Intel Core i5-12450HX, 12 logical CPUs / 11.7 GB |
| Python | 3.14.11 (per-user install), virtual environment `.venv` |
| Qt | PySide6-Essentials 6.12.1, Qt runtime 6.12.1, default style `windows11` |
| Test tools | pytest 9.2.0, pytest-qt 4.5.0, pytest-socket 0.8.1 (`--disable-socket`), hypothesis 6.177.1 |
| Data | Synthetic only. Every run used a temporary or scratch data folder, never `%LOCALAPPDATA%\Eva` |

## Runs

### 2026-12-22 — E0 — final check after the review fixes

Command: `powershell -ExecutionPolicy Bypass -File scripts\check.ps1 -RealGui`, on `feature/e0-foundation` with the two final-review fixes (below).

Result: all checks passed.

    == ruff check
    All checks passed!
    == ruff format --check
    101 files already formatted
    == mypy (strict)
    Success: no issues found in 75 source files
    == pytest
    Qt platform for GUI tests: offscreen
    ============================ 526 passed in 35.47s =============================
    == pytest tests\gui on the real Windows platform
    Qt platform for GUI tests: windows (real desktop)
    ============================= 45 passed in 38.63s =============================
    == pip-audit
    No known vulnerabilities found
    ALL CHECKS PASSED

The two added tests are in `gui/test_app.py` (now 6 tests): `test_without_a_tray_closing_the_window_quits` and `test_error_in_a_qt_callback_is_logged_without_its_text`. Both failed before their fix.

### 2026-12-22 — E0 — full automated check, including the real-desktop GUI pass

Command:

    powershell -ExecutionPolicy Bypass -File scripts\check.ps1 -RealGui

Environment: commit `555045f` on `feature/e0-foundation`.

Result: all checks passed.

Output (trimmed only where marked):

    == ruff check
    All checks passed!
    == ruff format --check
    101 files already formatted
    == mypy (strict)
    Success: no issues found in 75 source files
    == pytest
    platform win32 -- Python 3.14.11, pytest-9.2.0, pluggy-1.7.0
    PySide6 6.12.1 -- Qt runtime 6.12.1 -- Qt compiled 6.12.1
    Qt platform for GUI tests: offscreen
    plugins: hypothesis-6.177.1, platformdirs-4.16.0, qt-4.5.0, socket-0.8.1
    collected 524 items
    [per-file progress lines trimmed; counts below]
    ============================ 524 passed in 33.11s =============================
    == pytest tests\gui on the real Windows platform
    Qt platform for GUI tests: windows (real desktop)
    collected 43 items
    ============================= 43 passed in 38.38s =============================
    == pip-audit
    No known vulnerabilities found
    ALL CHECKS PASSED

(`pip-audit` prints its result on stderr, so PowerShell wraps that line in a `NativeCommandError` record. The exit code was 0.)

Tests per file (at `555045f`; the final run adds 2 to `gui/test_app.py`):

| File | Tests | Covers |
|---|---|---|
| `unit/test_domain.py` | 151 | Lifecycle transition table, models, reminder text rules (Unicode categories, invisible characters, combining-mark stacking) |
| `unit/test_policy.py` | 71 | Deny-by-default rule order, registry, denied catalogue, company, sync and cloud denial, reminder validation |
| `unit/test_interpreter.py` | 69 | Grammar, clarifications (AM/PM, past, DST gap and repeat), typed approval words, Hypothesis properties |
| `integration/test_approvals.py` | 33 | Approve, deny, cancel, expiry (wall and monotonic), backwards clock, digest mismatch, duplicate approval, idempotent execution, startup reconciliation |
| `integration/test_application.py` | 27 | E0 exit criteria end to end, persistence across restart, settings, controls, activity delete and 90-day retention |
| `gui/test_desktop.py` | 39 | Approval window (Deny focus, 1 s arm, countdown, expiry), pause, lock, overlay, reminder card, accessibility names, 40 px targets, responsive panel, plain-text chat, rendering checks |
| `integration/test_windows_infra.py` | 21 | Shortcut parsing, RegisterHotKey round trip, WM_HOTKEY filter, Windows animation and contrast settings, time zone mapping |
| `unit/test_canonical.py` | 17 | Canonical JSON rules |
| `integration/test_storage.py` | 15 | Migrations, checksums, backup, encryption at rest, marker absent from raw bytes |
| `unit/test_audit.py` | 14 | Activity allow-list, HMAC chain, tamper detection |
| `integration/test_logging_paths.py` | 11 | Allow-list log formatter, redaction, data folder layout |
| `integration/test_conversation.py` | 10 | Conversation service and clarification flow |
| `integration/test_scheduler.py` | 10 | Exactly-once delivery, late and missed labelling, restart redisplay |
| `integration/test_security_infra.py` | 10 | DPAPI round trip, key ring, AES-GCM with row-bound AAD |
| `unit/test_contracts.py` | 8 | Strict contracts; checked-in schemas match the export |
| `unit/test_clock_ids.py` | 7 | Clocks and ids |
| `gui/test_app.py` | 4 | Composition root, second instance exits, stale lock after a crash, fresh-process font check |
| `unit/test_boundaries.py` | 3 | Import rules: core purity, no network modules, UI isolation |
| `integration/test_crash_and_sweep.py` | 2 | Crash inside the execution transaction; full marker sweep of DB, WAL, log and keys |
| `unit/test_canonical_vectors.py` | 2 | `contracts/v1/canonical-vectors.json` (for Java parity in E3) |

Not covered by this run: a real press of the global shortcut, the tray icon and its notifications (the tray is not created in tests), Tamil shaping quality, keyboard tab order. These are in the manual checklist.

### 2026-12-21 — E0 — real launch from source

Command:

    powershell -ExecutionPolicy Bypass -File scripts\run.ps1 -DataDir <scratch folder>

Result: the window titled "Eva" appeared and responded; Windows accepted the default shortcut. Log (`logs\eva.log`):

    {"event": "hotkey.registered", "hotkey": "Win+Alt+E", "level": "INFO", "logger": "eva.app", "ts": "2026-12-21T15:13:48.433229Z"}
    {"event": "app.started", "level": "INFO", "logger": "eva.app", "platform": "windows", "python_version": "3.14.11", "qt_version": "6.12.1", "ts": "2026-12-21T15:13:48.434043Z", "version": "0.1.0.dev0"}

Data folder after start: `eva.db`, `eva.db-wal`, `eva.db-shm`, `eva.lock`, `keys\dek.v1.bin` (267 bytes, DPAPI-wrapped), `logs\`, `backups\`.

### 2026-12-21 — E0 — second instance, kill and relaunch

- A second `python -m eva` against the same data folder showed its notice and exited with **code 1 after 6 s**; the log recorded `app.second_instance`; the first instance kept running.
- The first instance was then killed (`Stop-Process`). The lock file was still on disk, and a relaunch **started normally** (stale lock taken over). The wrapped key file was unchanged (same SHA-256), so the existing DPAPI-protected key was reused.

### 2026-12-22 — E0 — network and resource use of the running app

Eva was launched from source and observed with `Get-NetTCPConnection`, `Get-NetUDPEndpoint` and `Get-Process`:

| Measure | Result | Target (`ARCHITECTURE.md` §13) |
|---|---|---|
| TCP endpoints owned by Eva | 0 | 0 |
| UDP endpoints owned by Eva | 0 | 0 |
| Launch to `app.started` | 1.04 s (polled every 100 ms) | < 3 s |
| Idle CPU over 30 s | 0.13 % of all 12 logical CPUs (469 ms CPU time, 1.6 % of one core) | < 1 % (met as a share of total CPU; not per core) |
| Memory | 97.2 MB working set, 49.5 MB private | < 250 MB |

### 2026-12-22 — E0 — scripted walkthrough and screenshots on the real Windows platform

Command:

    .venv\Scripts\python.exe scripts\capture_screenshots.py <empty scratch folder>

The script runs the real composition (real DPAPI, synthetic data, a fixed clock) on Qt's `windows` platform. It checks each step, exits non-zero on any failure, and renders Eva's own windows with `QWidget.grab()` (no screen capture). Result: `Qt platform: windows`, 13 of 13 checks passed, 11 images in `docs/screenshots/`.

Checks: one approval window per request; Approve starts disabled; Deny has focus; Approve arms after 1 s; approval creates the reminder once; the reminder is listed; history verifies; a due reminder opens its card; the card shows the reminder; quick ask answers; Pause switches to Resume; lock hides content; the right panel hides below 960 px.

Afterwards the scratch data folder was searched for the typed reminder words ("plumber", "stretch") in UTF-8 and UTF-16: **no plain-text hits** in `eva.db` or `keys\dek.v1.bin`.

### Defects found by the real-platform runs (all fixed, each with a test)

The first walkthrough on the real desktop (125 % scaling) found faults the offscreen tests could not see:

| Defect | Fix | Test |
|---|---|---|
| Rows replaced in a layout stayed painted over the new rows | Hide removed widgets at once (`clear_layout`) | `test_replaced_rows_are_not_left_on_screen` |
| Transcript did not follow new messages | Scroll on the scroll bar's range change | `test_transcript_follows_new_messages` (fails only with `EVA_GUI_REAL=1`) |
| Lock screen clipped its wrapped note | Fixed-width centred column | `test_wrapped_text_is_not_clipped_on_lock_screen` |
| Dividers drew 5 px instead of 1 px | Plain 1 px widget instead of a QFrame line | `test_dividers_are_hairlines` |
| Mukta Malar's default figures sit below cap height ("E0" read as "Eo") | Tabular figures app-wide | `test_digits_render_at_cap_height`, `test_every_widget_uses_full_height_figures` |
| Table cells lost the figure setting (Windows class fonts, item-view text path) | Explicit font feature and a plain-text cell delegate | `test_table_cells_paint_full_height_figures`, `test_fresh_app_table_keeps_full_height_figures` |
| Activity table cells elided at 125 % scaling | Measured column widths with slack | `test_activity_columns_fit_their_text` |
| Locked presence mark drew nothing | Muted mark for the locked state | `test_locked_presence_mark_is_drawn` |
| Settings showed the Windows account name in the data path | Show `%LOCALAPPDATA%\...` | `test_settings_shows_data_folder_without_account_name` |

A later audit of the E0 checklist found one more defect: switching high contrast on after the theme was applied kept the dark palette. It now resets to the system palette (`test_high_contrast_keeps_system_colours`). The same audit added tests for 90-day activity retention, pausing from quick ask, the 100 ms response target and the canonical-JSON parity vectors.
