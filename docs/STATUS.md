# EVA — Status

Snapshot: 2026-12-22. Branch `feature/e0-foundation` (pushed to GitHub, not merged into `main`). Milestone **E0 plus the E0.1 refinement built; waiting for the owner's final review**. E1 has not started.

## Works now (tested)

| Feature | What it does | Evidence |
|---|---|---|
| Tray app | Window, tray icon and menu, close-to-tray, one Eva per data folder; ready about 0.9 s after launch | Real launches; `measure.ps1`; `gui/test_app.py` |
| Welcome | First launch only: what Eva is, theme, an optional display name, the shortcut and the safety controls. Skippable; nothing is collected unless you type it | `gui/test_redesign.py` |
| Themes and text | Premium Dark, Premium Light and Match Windows, switchable at runtime from the top bar or Settings; Windows high contrast still wins, in icons, switches and Eva's mark too, and is followed while Eva runs; text size 90, 100, 112 or 125 % | `gui/test_design_system.py`, `gui/test_desktop.py` |
| Orb | Eva's state in the top bar and quick ask: idle, ready, working, waiting for approval, done, error, paused, locked, each with a text label. Animates only while visible and motion is allowed | `gui/test_design_system.py` |
| Typed chat | Fixed commands only: help, reminders, sample translation, stop, pause. Anything else gets help. Suggestions offer real features only and never send by themselves. Chat is kept for this session only | `test_interpreter.py`, `test_conversation.py`, `gui/test_redesign.py` |
| Reminders | Create and cancel through approval; exactly one delivery per reminder; late and missed reminders labelled; survive restart | `test_scheduler.py`, `test_application.py`, walkthrough |
| Approval window | Separate window; action, exact details, target, where the request came from, countdown and approval method; Deny focused; Approve once armed after 1 s; 2-minute expiry; single use; tied to the exact details shown. Closing it or pressing Esc cancels the request, and it says so. Details scroll on short screens; the buttons stay in view | `test_approvals.py`, `gui/test_desktop.py`, `gui/test_redesign.py`, walkthrough |
| Policy | Deny by default; company data, work-data sync, cloud AI and every unbuilt capability refused with a reason; everything refused while locked | `test_policy.py` |
| Emergency pause | One click (top bar, tray, quick ask or typed); cancels waiting requests; hides reminder text in cards and lists until Resume; survives restart | `test_application.py`, `test_lock_and_privacy.py`, `gui/test_desktop.py` |
| Lock | Enforced by Eva's core, not only the screen: reading reminders, requests or activity, verifying or deleting history, changing settings, dismissing cards and resuming are refused; new requests are refused. Survives restart. Pause and Stop stay available | `test_lock_and_privacy.py`, `gui/test_desktop.py` |
| Quick ask | Win+Alt+E (or the shortcut you choose); floating window with the orb; fades in and out; drag to move, position remembered; Esc dismisses; always on top unless you turn it off | `test_windows_infra.py`, `gui/test_redesign.py` |
| Activity history | Allow-listed events, HMAC chain, Verify, Delete history | `test_audit.py`, `test_application.py` |
| Retention | Per kind of record: finished reminders 30 days, canceled reminders 7, closed requests 7, completed requests 30, activity 90 (each adjustable). Preview before running; active reminders and cards still on screen are never removed; history stays verifiable. A clock set far ahead holds clean-up until you confirm | `test_retention.py`, `gui/test_redesign.py` |
| Delete data | Delete reminder history; Delete all local data (you type "delete"), which also removes the database copies kept from before upgrades; every delete asks first | `test_retention.py`, `gui/test_redesign.py` |
| Encryption at rest | Reminder text, previews and your display name AES-256-GCM; key wrapped by Windows DPAPI; typed text absent from raw database, WAL, log and key files | `test_storage.py`, `test_crash_and_sweep.py` |
| Key problems | A missing key or a key from another database stops Eva with a recovery message; no new key is made and nothing is changed or deleted. A database from before E0.1 must decrypt one of its own rows with the key before the key is recorded | `test_security_infra.py`, `gui/test_app.py` |
| Errors | An unexpected error shows a short notice and is logged as type and code location only | `gui/test_app.py`, `gui/test_redesign.py` |
| Crash safety | A crash during execution leaves a consistent state; startup reconciliation marks it failed | `test_crash_and_sweep.py` |
| No network | No network modules in the code; sockets disabled in tests; the running app owned no TCP/UDP endpoints (E0 check) | `test_boundaries.py` |
| Layout and accessibility | Accessible names, 40 px targets, visible focus, keyboard operation, reduced motion (Windows or Eva's setting), sidebar collapses below 900 px; checked at 100 to 200 % scaling for 1366x768, 1920x1080 and 2560x1440 | `gui/test_desktop.py`, `gui/test_redesign.py`, `screenshots/e0.1/scaling/results.json` |

## Demo or limited (labelled in the app)

- **Translation** is a table of five sample phrases (English ↔ Tamil), labelled "Sample translation (demo data, not a translator)". Suggestions never offer it.
- **Approval** is a demo confirmation: a click, no Windows Hello. The approval window says so in its Verification row.
- **Lock** refuses private actions in the core, but it is a local demo: anyone at this PC can unlock it until Windows Hello arrives in E1. The lock screen, Privacy page, welcome and tray all say so.

## Not in this build

Voice, wake word, microphone, camera, screen capture, file access, cloud AI, company context, Android app and pairing, messaging, calls, calendar, OS controls, remote sessions, telephony, updates, packaging and code signing. The Privacy page shows each as "Not available in this build" or Off. The orb has looks for listening, speaking and voice checking, but nothing in this build can reach them.

## Pending before E0.1 can be accepted

1. Owner reviews E0.1, including the screenshots in `docs/screenshots/e0.1/` (dark, light, scaling) against `docs/screenshots/e0/`.
2. Owner runs `docs/manual-test-checklist-windows.md` (real Win+Alt+E press, tray, Tamil shaping by eye, keyboard order, wall-clock reminder, restart with lock on, high contrast, themes, clean-up).
3. Owner decides whether to merge `feature/e0-foundation` (already on GitHub) into `main`, and answers the open questions in `IMPLEMENTATION_PLAN.md` §10.

## Known limitations

| # | Limitation | Plan |
|---|---|---|
| L1 | Lock, unlock, pause and resume need no authentication | E1 (Windows Hello) |
| L2 | Resolved in E0.1: reminder and request rows now have retention | — |
| L3 | Resolved in E0.1: activity retention is adjustable (30 to 365 days) | — |
| L4 | Withdrawn: the E0 report said Enter does nothing in the approval window. In fact Enter presses the focused button (Deny when the window opens), and a test proves it | — |
| L5 | Tested on a Windows 11 Insider build only | Retest on a stable release before packaging (E7) |
| L6 | Runs from source; no installer, no code signing, no auto-update | E7 |
| L7 | Resolved in E0.1: idle CPU with the window open is 0.31 % of one core (0.03 % of the whole machine); 0.03 % of one core in the tray | — |
| L8 | Reminders still come due while paused. Their cards say "Resume Eva to see it" instead of the text | Owner may want delivery held instead |
| L9 | A second start cannot bring the first window forward (no local IPC is allowed); it tells you to look in the tray | Revisit with E1 |
| L10 | Resolved in E0.1: a missing or mismatched key stops Eva with a recovery message and no new key | — |
| L11 | Resolved in E0.1, with a limit: forward time seen while Eva runs is trusted. After Eva was closed for more than 7 days, clean-up waits for one click on the Privacy page | — |
| L12 | Resolved in E0.1: unexpected errors show a notice | — |
| L13 | 2560x1440 was checked offscreen only (this PC's screen is 1920x1080). 1366x768 at 175 % and 200 % leaves less room than Eva's smallest window (540 x 460) and is not supported | Check on a real 1440p screen when one is available |
| L14 | Resolved in the E0.1 review fixes: before a database from E0 learns its key check value, the key must decrypt one of its existing rows; a wrong key is refused and nothing is recorded. A database with no encrypted rows yet accepts any key (there is nothing to protect) | — |
| L15 | The shortest retention choice is 7 days | By design: matches the clock guard's 7-day window |

### Minor issues found by the E0.1 review, not yet fixed

| # | Issue | Effect |
|---|---|---|
| M1 | The "clean-up on hold" notice waits for the next slow tick | It can appear up to 30 s after the hold starts |
| M2 | At the narrowest top bar the status words are hidden and the orb has no tooltip | The state shows by colour there; screen readers still get it from the orb's description |
| M3 | Reopening the welcome tour before an earlier one closed | Two welcome dialogs can stack |
| M4 | The display-name rule's wording about full stops | The message is less precise than the rule |
| M5 | Delete all local data runs as several transactions | If Eva is killed part-way, part of the data remains; running it again finishes the job |
| M6 | Requests left in the UNKNOWN state after a crash | Clean-up never removes them |
| M7 | The hold notice's wording | It could say more plainly what to check |
| M8 | Two fixed replies point to a "side panel": typing while locked, and typing "resume" | The redesign removed it: Unlock is on the lock screen, Resume in the top bar and the paused notice |
| M9 | A few database bookkeeping timestamps use the system clock directly | Bookkeeping only; reminder and retention times use Eva's clock |

Full lists: `SECURITY.md` §15.1 and `TEST_REPORT.md`.
