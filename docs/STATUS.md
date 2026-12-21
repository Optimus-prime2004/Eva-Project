# EVA — Status

Snapshot: 2026-12-22. Branch `feature/e0-foundation` (not pushed, not merged). Milestone **E0 built; waiting for the owner's review and approval**. E1 has not started.

## Works now (tested)

| Feature | What it does | Evidence |
|---|---|---|
| Tray app | Window, tray icon and menu, close-to-tray, one Eva per data folder, starts in about 1 s | Real launch; `gui/test_app.py` |
| Typed chat | Fixed commands only: help, reminders, sample translation, stop, pause. Anything else gets help. Chat is kept for this session only | `test_interpreter.py`, `test_conversation.py` |
| Reminders | Create and cancel through approval; exactly one delivery per reminder; late and missed reminders labelled; survive restart | `test_scheduler.py`, `test_application.py`, walkthrough |
| Approval window | Separate light window, Deny focused, Approve armed after 1 s, 2-minute expiry, single use, tied to the exact details shown | `test_approvals.py`, `test_desktop.py`, walkthrough |
| Policy | Deny by default; company data, work-data sync, cloud AI and every unbuilt capability refused with a reason | `test_policy.py` |
| Emergency pause | One click (window, tray, quick ask or typed); cancels waiting requests; survives restart | `test_application.py`, `test_desktop.py` |
| Lock | Hides conversation, panels and approval windows; reminder cards show no text while locked | `test_desktop.py` |
| Quick ask | Win+Alt+E (registered with Windows on the real desktop); Ctrl+Alt+Space or Ctrl+Shift+Space selectable | `test_windows_infra.py`; real launch log |
| Activity history | Allow-listed events, HMAC chain, Verify, Delete history, 90-day retention | `test_audit.py`, `test_application.py` |
| Encryption at rest | Reminder text and previews AES-256-GCM; key wrapped by Windows DPAPI; typed text absent from raw database, WAL, log and key files | `test_storage.py`, `test_crash_and_sweep.py`, sweep of the walkthrough data |
| Crash safety | A crash during execution leaves a consistent state; startup reconciliation marks it failed | `test_crash_and_sweep.py` |
| No network | No network modules in the code; sockets disabled in tests; the running app owned no TCP/UDP endpoints | `test_boundaries.py`; runtime check |
| Accessibility | Accessible names, 40 px targets, visible focus, Windows reduced motion and high contrast followed, right panel hides under 960 px | `test_desktop.py` |

## Demo or limited (labelled in the app)

- **Translation** is a table of five sample phrases (English ↔ Tamil), labelled "Sample translation (demo data, not a translator)".
- **Approval** uses the E0 "local demo" method: a click, no Windows Hello. The approval window says so.
- **Lock** is a privacy screen, not access control: anyone at this PC can unlock it until Windows Hello arrives in E1. The lock screen says so.

## Not in this build

Voice, wake word, microphone, camera, screen capture, file access, cloud AI, company context, Android app and pairing, messaging, calls, calendar, OS controls, remote sessions, telephony, updates, packaging and code signing. The Privacy page shows each as "Not available in this build" or Off.

## Pending before E0 can be accepted

1. Owner runs `docs/manual-test-checklist-windows.md` (real Win+Alt+E press, tray, Tamil shaping by eye, keyboard tab order, wall-clock reminder, restart with a missed reminder, high contrast, Delete history).
2. Owner reviews the screenshots in `docs/screenshots/` (visual direction, Q4 in `IMPLEMENTATION_PLAN.md` §10).
3. Owner decides whether to push `feature/e0-foundation` and merge it into `main`.

## Known limitations

| # | Limitation | Plan |
|---|---|---|
| L1 | Lock, unlock, pause and resume need no authentication | E1 (Windows Hello) |
| L2 | Reminder and request rows are kept until Delete history or the data folder is removed; only activity history has retention | Proposed for E1 (`IMPLEMENTATION_PLAN.md` Q7) |
| L3 | Activity retention is fixed at 90 days; the owner cannot change it yet | Later setting |
| L4 | In the approval window, Enter does nothing (Space presses the focused button). Safe, because Enter never approves, but not the usual Windows behaviour | E1 UI pass |
| L5 | Tested on a Windows 11 Insider build only | Retest on a stable release before packaging (E7) |
| L6 | Runs from source; no installer, no code signing, no auto-update | E7 |
| L7 | Idle CPU is 1.6 % of one core from the 1 s reminder tick (0.13 % of total CPU) | Event-driven scheduling if it matters |
| L8 | Reminders while paused still fire (they show text you already approved); new requests are blocked | Owner may want this changed |
| L9 | A second start cannot bring the first window forward (no local IPC is allowed); it tells you to look in the tray | Revisit with E1 |
| L10 | If only the `keys` folder is deleted and `eva.db` kept, Eva makes a new key and then fails at start reading the old encrypted rows (the error is logged; no message is shown) | Detect a key/database mismatch and explain it (E1) |
| L11 | Activity retention trusts the wall clock: a system clock set months ahead would remove history early | Guard against large forward jumps (E1) |
| L12 | An unexpected error is logged but not shown to you | Show a short notice (E1) |

Full lists: `SECURITY.md` §15.1 and `TEST_REPORT.md`.
