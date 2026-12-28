# EVA — Status

Snapshot: 2026-12-28. **E0 and E1a (identity) are accepted and on GitHub `main`** (`ef15ea1`). **E1b (new look, voice, sound) and E2 (local AI, memory, workspaces) are built on `Vallidev`** and wait for the owner's check and for model approval (`DEPENDENCY_REQUEST.md`). They have had automated tests but no independent review.

## E1b and E2 at a glance

| Fully working | Working with a placeholder or a limit | Waiting |
|---|---|---|
| Reactor core with 11 looks, gyroscope start-up, Vector mark, Arc Blue, Royal Violet, Arctic | **Answers:** from the installed Ollama models; weak in Tamil and Tanglish | **Tamil and Tanglish speech recognition:** needs a model |
| Control centre, workspace layout, quick ask, floating assistant, full screen | **Eva's voice:** Windows voices, not Eva's final one; no Tamil | **A final female voice, and any Tamil voice:** needs a model |
| Original start-up and everyday sounds, each can be switched off | **Push-to-talk:** Windows' US English recogniser, tried only with computer voices | **First use of the microphone:** the owner's decision |
| Reminders in English, Tamil and Tanglish, always through the approval window | **Core's bars:** show loudness, not frequencies | **Wake phrase and clap:** an interface only; nothing listens |
| Memory: save, change, delete, temporary conversation | **Translation:** by the AI model when it is on, otherwise sample phrases | **Cloud AI:** not built, and never a fallback |
| Workspaces: one folder, read only, secrets taken out | **Secret detection:** by pattern; can miss some | **Notes, calendar, opening apps, file search, screen, WhatsApp, email, booking:** recognised, then "isn't available", nothing done |

Safety rules for all of this: `SECURITY.md` §10.1.

## Works now (tested)

| Feature | What it does | Evidence |
|---|---|---|
| Tray app | Window, tray icon and menu, close-to-tray, one Eva per data folder; ready about 1.5 s after launch (E1a: about 1 s) | Real launches; `measure.ps1`; `gui/test_app.py` |
| Welcome | First launch only: what Eva is, theme, an optional display name, the shortcut and the safety controls. Skippable; nothing is collected unless you type it | `gui/test_redesign.py` |
| Windows Hello (E1a) | In a normal folder every approval, unlock, resume and protected change needs its own Windows Hello signature, checked by Eva's core for exactly that action. Canceled, late, reused or changed ones count for nothing. Eva never sees a PIN, fingerprint or face | `test_identity.py`, `gui/test_owner_flows.py`, `gui/test_hello_adapter.py` (with a software key; real prompts only in task A1 so far) |
| Restricted setup mode (E1a) | Before Windows Hello is set up: set-up, conversation, Pause, Stop, Lock and Deny work. Reminders, history and approvals stay closed; reminders approved earlier arrive without their text. A Windows lock cancels a set-up under way, clears what was typed or open and comes back to this mode | `test_identity.py`, `gui/test_owner_flows.py`, `gui/test_restricted_setup.py` |
| Recovery code (E1a) | Shown once, typed back, needed only when Windows Hello or the Windows key is lost. Replacing it changes the encryption key too and survives being cut short at any step. Waits after five wrong codes | `test_recovery.py`, `gui/test_startup_identity.py` |
| Windows lock (E1a) | Eva locks and cancels waiting approvals when Windows locks, sleeps or switches user. Windows unlocking never opens Eva. A folder with an owner always starts locked. If Windows refuses to report its lock screen, Eva stays locked with a warning, asks again every 30 seconds, and needs Windows Hello or the recovery code afterwards | `test_session_watch.py`, `gui/test_session_watch.py`, `gui/test_hello_adapter.py` (Windows' own messages, sent only to Eva's windows), `gui/test_restricted_setup.py`, `test_migration_restore.py` |
| Private mode and Lockdown (E1a) | Private mode keeps reminder text off Home and out of cards. Lockdown locks Eva and switches quick ask off, also after a restart. Turning either off needs Windows Hello | `test_identity.py`, `gui/test_owner_flows.py` |
| Fresh start (E1a) | When nothing opens the data: Eva moves it into a folder beside the old one and starts again. Nothing is deleted | `test_fresh_start.py`, `gui/test_startup_identity.py` |
| Demo folders (E1a) | `run.ps1 -Demo`: a folder of its own with made-up reminders, labelled in every window. A demo never opens a normal folder, or the other way round | `test_demo_folder.py`, `gui/test_startup_identity.py` |
| Upgrade from E0 (E1a) | Adds the new tables after a copy; the E0 version refuses the result. A copy put back never opens without Windows Hello or the recovery code. Tested on folders made with the released E0 code | `test_identity.py`, `test_recovery.py`, `test_migration_restore.py` |
| Themes and text | Arc Blue (dark), Royal Violet (dark), Arctic (light) and Match Windows, switchable at runtime from the top bar or Settings; Windows high contrast still wins, in icons, switches and Eva's mark too, and is followed while Eva runs; text size 90, 100, 112 or 125 % | `gui/test_design_system.py`, `gui/test_desktop.py` |
| Orb | Eva's state in the top bar and quick ask: idle, ready, working, waiting for approval, done, error, paused, locked, each with a text label. Animates only while visible and motion is allowed | `gui/test_design_system.py` |
| Typed chat | Fixed rules come first: help, reminders, sample translation, stop, pause. With the AI model on, other text is answered by the model on this PC; with it off, it gets help. Suggestions, and the commands in the help reply, fill the input and never send by themselves. A message over 1,000 characters is kept whole and not sent, with a note asking you to shorten it. New conversation forgets an unfinished request. Chat is kept for this session only | `test_interpreter.py`, `test_conversation.py`, `gui/test_redesign.py` |
| Reminders | Create and cancel through approval; exactly one delivery per reminder; late and missed reminders labelled; survive restart | `test_scheduler.py`, `test_application.py`, walkthrough |
| Approval window | Separate window; action, exact details, target, where the request came from, countdown and approval method; Deny focused; Approve once armed after 1 s; 2-minute expiry; single use; tied to the exact details shown. Closing it or pressing Esc cancels the request, and it says so. Details scroll on short screens; the buttons stay in view | `test_approvals.py`, `gui/test_desktop.py`, `gui/test_redesign.py`, walkthrough |
| Policy | Deny by default; company data, work-data sync, cloud AI and every unbuilt capability refused with a reason; everything refused while locked | `test_policy.py` |
| Emergency pause | One click (top bar, tray, quick ask or typed); cancels waiting requests; hides reminder text and unsent text until Resume; survives restart | `test_application.py`, `test_lock_and_privacy.py`, `gui/test_desktop.py` |
| Lock | Enforced by Eva's core, not only the screen: reading reminders, requests or activity, verifying or deleting history, changing settings, dismissing cards and resuming are refused; new requests are refused. Survives restart. Pause stays available; Stop has nothing left to end | `test_lock_and_privacy.py`, `gui/test_desktop.py` |
| Quick ask | Win+Alt+E (or the shortcut you choose); floating window with the orb; fades in and out; drag to move, position remembered; Esc dismisses; always on top unless you turn it off. **The shortcut did nothing in E0, E0.1 and E0.2** (Windows accepted it, Eva ignored the press); fixed in the correction pass and tested with a real Windows message | `gui/test_app.py`, `test_windows_infra.py`, `gui/test_redesign.py` |
| Unsent text | Hidden by a pause or lock and back in the box afterwards. Text typed while paused is never joined to it: the earlier text is offered beside the box, to use or discard, and nothing is sent by itself | `gui/test_drafts.py` |
| Activity history | Allow-listed events, HMAC chain, Verify, Delete history | `test_audit.py`, `test_application.py` |
| Retention | Per kind of record: finished reminders 30 days, canceled reminders 7, closed requests 7, completed requests 30, activity 90 (each adjustable). Preview before running; active reminders and cards still on screen are never removed; history stays verifiable. A clock 7 days or more ahead holds clean-up until you confirm | `test_retention.py`, `gui/test_redesign.py` |
| Delete data | Delete reminder history; **Clear personal data** (you type "clear"): retried, verified, and any part that could not be removed is named; **Factory reset** (you type "reset"): Eva closes and removes its own files, key and settings included. No other Eva can start until that is finished, and a reset that failed or was interrupted never continues later by itself. Every delete asks first; success is shown only after it is verified | `test_deletion.py`, `gui/test_reset_ownership.py`, `gui/test_app.py`, `gui/test_redesign.py` |
| Encryption at rest | Reminder text, previews and your display name AES-256-GCM; key wrapped by Windows DPAPI; typed text absent from raw database, WAL, log and key files | `test_storage.py`, `test_crash_and_sweep.py` |
| Key problems | A missing key or a key from another database stops Eva with a recovery message; no new key is made and nothing is changed or deleted. A database from before E0.1 must decrypt one of its own rows with the key before the key is recorded | `test_security_infra.py`, `gui/test_app.py` |
| Errors | An unexpected error shows a short notice and is logged as type and code location only. If Eva cannot start, it says so and that nothing was deleted, also when its log or data folder can't be opened. A leftover lock file is explained instead of being called a running Eva. A damaged reminder is still announced, without its text, and does not hold back the others; a damaged history entry is reported by Verify | `gui/test_app.py`, `gui/test_surfaces.py`, `test_damaged_data.py` |
| Crash safety | A crash during execution leaves a consistent state; startup reconciliation marks it failed | `test_crash_and_sweep.py` |
| No internet | One file may connect, and only to Ollama on this PC, once the owner switches the AI on. Every other file is free of network modules; sockets are disabled in tests | `test_boundaries.py`, `test_ollama.py` |
| Layout and accessibility | Accessible names, 40 px targets, visible focus, keyboard operation, reduced motion (Windows or Eva's setting), sidebar collapses below 900 px; checked at 100 to 200 % scaling for 1366x768, 1920x1080 and 2560x1440 | `gui/test_desktop.py`, `gui/test_redesign.py`, `screenshots/e1a/scaling/results.json` |

## Demo or limited (labelled in the app)

- **Translation**, while the AI model is off, is a table of five sample phrases (English ↔ Tamil), labelled "Sample translation (demo data, not a translator)". Suggestions never offer it.
- **Demo folders** have no real authentication: a click approves and unlocks. Every window says so.

## Not in this build

Always-on listening, wake phrase, camera, screen capture, file changes, cloud AI, company mode, Android app and pairing, messaging, calls, calendar, OS controls, remote sessions, telephony, updates, packaging and code signing.

## Pending

1. The owner's check of E1b and E2: `manual-test-checklist-windows.md`, items 91 to 105.
2. The owner's answer to `DEPENDENCY_REQUEST.md`.
3. An independent review before any merge into `main`.

**Before you open your real data with this version or with `main`:** data from E0 is upgraded at that moment, and the E0 version can't open it afterwards. Eva keeps a copy from before the upgrade for 7 days, or until you delete it. E1b and E2 change nothing in the database's structure.

## Known limitations

| # | Limitation | Plan |
|---|---|---|
| L1 | Resolved in E1a: unlock and resume need Windows Hello in a normal folder; lock and pause never do | — |
| L2 | Resolved in E0.1: reminder and request rows now have retention | — |
| L3 | Resolved in E0.1: activity retention is adjustable (30 to 365 days) | — |
| L4 | Withdrawn: the E0 report said Enter does nothing in the approval window. In fact Enter presses the focused button (Deny when the window opens), and a test proves it | — |
| L5 | Tested on a Windows 11 Insider build only | Retest on a stable release before packaging (E7) |
| L6 | Runs from source; no installer, no code signing, no auto-update | E7 |
| L7 | Resolved in E0.1; idle CPU with the window open is 0.27 % of one core (0.02 % of the whole machine), the median of 10 runs | — |
| L8 | Decided (Q8): reminders still come due while paused; the card hides the text until Resume | — |
| L9 | A second start cannot bring the first window forward (no local IPC is allowed); it tells you to look in the tray | Not planned |
| L10 | Resolved in E0.1: a missing or mismatched key stops Eva with a recovery message and no new key | — |
| L11 | Resolved in E0.1, with a limit: forward time seen while Eva runs is trusted. After Eva was closed for 7 days or more, clean-up waits for one click on the Privacy page | — |
| L12 | Resolved in E0.1: unexpected errors show a notice | — |
| L13 | 2560x1440 was checked offscreen only (this PC's screen is 1920x1080). 1366x768 at 175 % and 200 % is supported since E0.2; at 200 % the approval details scroll and only the first of them show without scrolling | Check on a real 1440p screen when one is available |
| L14 | Resolved in the E0.1 review fixes: before a database from E0 learns its key check value, the key must decrypt one of its existing rows; a wrong key is refused and nothing is recorded. A database with no encrypted rows yet accepts any key (there is nothing to protect) | — |
| L15 | The shortest retention choice is 7 days | By design: matches the clock guard's 7-day window |
| L16 | Deleted files are unlinked, not overwritten, so forensic tools may recover their encrypted contents | By design on SSDs, where overwriting is unreliable |
| L17 | Factory reset removes only files with Eva's own names, and never follows a folder that is a link. Anything else you put in the data folder stays | By design |
| L18 | Resolved in E1a: Verify history notices entries cut off the end. An older copy of the whole folder put back is not noticed | — |
| L19 | A leftover `eva.lock` that is marked read-only (a data folder restored from a backup, say) is still reported as a running Eva | Rare and safe: Eva does not start and nothing changes. Delete the file if Eva is not in the tray |
| L20 | Checked only by the owner: a real Win+Alt+E press, a screen reader, real sleep, and a question coming forward when Eva's main window is minimised | `manual-test-checklist-windows.md` |

| L21 | Eva can't close a Windows Hello prompt; an old one can stay on screen. Answering it does nothing | None: Windows offers no way |
| L22 | Windows Hello was tried with a PIN only, on this PC only. Fingerprint, face, a PIN reset and a locked-out PIN are untested | Owner's checklist; stable Windows before E7 |
| L23 | A program that already runs under your Windows account can read Eva's data without Windows Hello | `SECURITY.md` §7.3; `enhanced-privacy-evaluation.md` |
| L25 | The first AI answer takes about 15 s while the model loads; later ones about a second | Smaller or faster model; keeps the model for 5 minutes |
| L26 | Two Evas or a model beside other programs can run short of memory (12 GB) | Eva gives the model back when idle or locked, and says so when there is no room |
| L24 | While Windows refuses to report its lock screen, Eva can't be unlocked at all. No real refusal has been seen; tests simulate it | By design (`SECURITY.md` §7.1). Restart the PC if it lasts; no data is lost |

### Minor issues found by the E0.1 review, not yet fixed

| # | Issue | Effect |
|---|---|---|
| M1 | Fixed in the correction pass: the "clean-up on hold" notice shows at start-up and right after the PC's clock is changed | — |
| M2 | Fixed in E0.2: the status words stay at every width and the orb has a tooltip | — |
| M3 | Reopening the welcome tour before an earlier one closed | Two welcome dialogs can stack |
| M4 | The display-name rule's wording about full stops | The message is less precise than the rule |
| M5 | Fixed in E0.2: Clear personal data removes all records in one transaction, retries, verifies and reports what is left | — |
| M6 | Requests left in the UNKNOWN state after a crash | Clean-up never removes them |
| M7 | The hold notice's wording | It could say more plainly what to check |
| M8 | Fixed in E0.2: the two replies now name controls that exist | — |
| M9 | A few database bookkeeping timestamps use the system clock directly | Bookkeeping only; reminder and retention times use Eva's clock |

### Minor issues found by the E0.2 review, all fixed in the correction pass

| # | Issue | Now |
|---|---|---|
| M10 | Choosing Follow Windows after Reduce motion needed a restart | Applies at once, and Eva follows a change in Windows while it runs |
| M11 | "Eva is waiting for your answer." stayed after lock and unlock | It goes when the question is dropped |
| M12 | "Deleted 0 items." when a delete was refused because Eva is locked | Says that Eva is locked and nothing was deleted |
| M13 | On the smallest screens the message box got very short, and Unlock needed scrolling at 125 % text | Notices shrink to one short line, and Unlock is in view |
| M14 | Text over 1,000 characters was cut without a message | Kept whole, not sent, with a message |
| M15 | Clear personal data could name "requests" as not removed when they were | Names only what is still there |
| M16 | `EvaTray.notify_approval` was never called | Removed |

### Minor issues found by the E1a review, all fixed on 2026-12-23

| # | Issue | Fix |
|---|---|---|
| M17 | If Eva can't read its state right after the first recovery code was saved, the window reported an error although the code worked | A saved code counts at once |
| M18 | Before Windows Hello is set up, the Lockdown button and the tray's Lock didn't say that only setting it up ends the lock | Both say so |
| M19 | If saving fails while setting up Windows Hello again, the next click said "That took too long" | It says that Eva has to check again that it is you |

Full lists: `SECURITY.md` §15.1 and `TEST_REPORT.md`.
