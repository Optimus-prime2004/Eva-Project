# EVA — Status

Snapshot: 2026-12-30. **E0 and E1a are on GitHub `main`** (`ef15ea1`). **E1b, E2 and the first parts of E3, E4 and E5 are built on `Vallidev`**, independently reviewed, and wait for the owner's check (`manual-test-checklist-windows.md`, items 91 to 159).

## What works, and how well

| Fully working | Experimental: works, often wrong | Not available, and Eva says so |
|---|---|---|
| The Reactor look, themes, floating assistant, quick ask, sounds | **Spoken Tanglish:** 12 to 22 of 50 new test commands right, depending on the voice. Typed Tanglish in loose words: 28 of 50. Not good enough for daily use | Calls. Sending a WhatsApp message or a mail by itself: Eva fills it in, you press Send |
| Typed commands in English, Tamil and Tanglish, by fixed rules | **Spoken Tamil:** 10 of 15 new test commands right with a computer voice; about 1 word in 3 wrong on recordings of people | Booking and paying: Eva gathers the details and opens a booking site. It knows no price |
| Reminders, notes, tasks, calendar entries, focus timer, "what is my day like?" | **Tamil and Tanglish answers and translations from the AI model:** often wrong, sometimes nonsense. Every one carries a warning | Cloud AI: not built, never a fallback |
| Opening installed programs by name, web pages and searches, closing programs, volume, brightness, media and windows, after approval; several steps in one request | **Voices:** clear enough for the recognisers; nobody has judged how natural they sound | Gmail and Outlook accounts (groundwork only), other calendars, phone |
| Files: find, read (text, code, PDF, Word), summarise, ask about; one change after approval, with undo | **Reading text from the screen:** English only, some letters wrong; tried on made-up pictures only | Running code |
| English speech: 6.4 % wrong words on recordings of people | **Code help:** as good as a small model; check it | Reading Tamil from the screen |
| Answers in English from a model on this PC | **Secret detection:** by pattern; can miss some | |
| Contacts, messages and mails to look over and send yourself | **Wake phrase:** about 1 call in 5 missed in the tests, "Hey Eva" most; names like "Ava" can wake it | |
| Weather, rates, headlines, articles and pages, each with its source, once you allow it | **Only my voice:** tested on recordings, not on you; a recording of you passes | |
| Daily briefing in three languages; common error messages explained without a model | **Booking help:** tried with made-up trips only | |

Nothing is simulated in a normal folder. In a demo folder the authentication is, and the five sample translations are labelled as samples.

Measured results: `../benchmarks/results/speech.md`, `commands-models.json` and `answers-qwen3-4b.md` (unedited answers) in the same folder. Safety rules: `SECURITY.md` §10.1.

## Works now (tested)

| Feature | What it does | Evidence |
|---|---|---|
| Tray app | Window, tray icon and menu, close-to-tray, one Eva per data folder; ready about 1.6 s after launch (E1a: about 1 s) | Real launches; `measure.ps1`; `gui/test_app.py` |
| Welcome | First launch only: what Eva is, theme, an optional display name, the shortcut and the safety controls. Skippable; nothing is collected unless you type it | `gui/test_redesign.py` |
| Windows Hello (E1a) | In a normal folder every approval, unlock, resume and protected change needs its own Windows Hello signature, checked by Eva's core for exactly that action. Canceled, late, reused or changed ones count for nothing. Eva never sees a PIN, fingerprint or face | `test_identity.py`, `gui/test_owner_flows.py`, `gui/test_hello_adapter.py` (with a software key; real prompts only in task A1 so far) |
| Restricted setup mode (E1a) | Before Windows Hello is set up: set-up, conversation, Pause, Stop, Lock and Deny work. Reminders, history and approvals stay closed; reminders approved earlier arrive without their text. A Windows lock cancels a set-up under way, clears what was typed or open and comes back to this mode | `test_identity.py`, `gui/test_owner_flows.py`, `gui/test_restricted_setup.py` |
| Recovery code (E1a) | Shown once, typed back, needed only when Windows Hello or the Windows key is lost. Replacing it changes the encryption key too and survives being cut short at any step. Waits after five wrong codes | `test_recovery.py`, `gui/test_startup_identity.py` |
| Windows lock (E1a) | Eva locks and cancels waiting approvals when Windows locks, sleeps or switches user. Windows unlocking never opens Eva. A folder with an owner always starts locked. If Windows refuses to report its lock screen, Eva stays locked with a warning, asks again every 30 seconds, and needs Windows Hello or the recovery code afterwards | `test_session_watch.py`, `gui/test_session_watch.py`, `gui/test_hello_adapter.py` (Windows' own messages, sent only to Eva's windows), `gui/test_restricted_setup.py`, `test_migration_restore.py` |
| Private mode and Lockdown (E1a) | Private mode keeps reminder text off Home and out of cards. Lockdown locks Eva and switches quick ask off, also after a restart. Turning either off needs Windows Hello | `test_identity.py`, `gui/test_owner_flows.py` |
| Fresh start (E1a) | When nothing opens the data: Eva moves it into a folder beside the old one and starts again. Nothing is deleted | `test_fresh_start.py`, `gui/test_startup_identity.py` |
| Demo folders (E1a) | `run.ps1 -Demo`: a folder of its own with made-up reminders, labelled in every window. A demo never opens a normal folder, or the other way round | `test_demo_folder.py`, `gui/test_startup_identity.py` |
| Upgrade from E0 (E1a) | Adds the new tables after a copy; the E0 version refuses the result. A copy put back never opens without Windows Hello or the recovery code. Tested on folders made with the released E0 code | `test_identity.py`, `test_recovery.py`, `test_migration_restore.py` |
| A "no" in a message (E2) | A plain refusal does nothing. If a message holds any word that may take a request back, Eva asks "Just to be sure: ... Say yes or no" first, and drops the question after 5 minutes. Yes only opens the approval window. No word list is complete: a rare way of refusing can still open that window, where nothing happens unless you approve | `test_ways_to_say_it.py` (249 refusals, 110 ordinary sentences) |
| Planner (E4) | Notes, tasks and calendar entries, encrypted, saved only when you press Save; focus timer; today's overview. Private mode hides them in the chat | `test_planning.py`, `test_planner.py`, `gui/test_tools.py` |
| Programs (E4) | Calculator, Notepad, browser, VS Code, File Explorer and ones you add. Each start needs approval, takes no arguments, and never goes through a shell. A program that changed on disk is refused | `test_programs_files.py`, `gui/test_tools.py` |
| Files (E3) | Finds files by name, text or "latest" in the folders you added; reads text, code, PDF and Word in a process of its own; changes one file only after you approve every line, keeps the old text for Undo | `test_programs_files.py`, `gui/test_tools.py` |
| Screen text (E3) | Off until you switch it on. You pick a part of the screen each time; Windows reads the text on this PC and the picture is dropped | `gui/test_tools.py` |
| Hands-free | Off until switched on. Two claps or Win+Alt+V bring up the Reactor over the desktop; a request, a spoken answer, the next request without waking Eva again, then back to waiting. The microphone closes on Pause, Lock, Lockdown, a Windows lock and exit. A spoken yes approves nothing. **Tried only with a made-up microphone:** real rooms and real claps are for the owner to check | `gui/test_hands_free.py`, `gui/test_whole_flow.py`, `test_activation.py`, `../benchmarks/run_hands_free.py` |
| Wake phrase | "Hey Eva", "Hello Eva", "Eva, turn on", "Eva, wake up", with a sensitivity, a rest and a sound. Off by default; only starts listening | `test_wake.py`, `gui/test_hands_free.py`, `../benchmarks/run_wake.py` |
| Only my voice | Five sentences after you agree; the profile is encrypted, the sound dropped. Other voices get no answer and nothing of yours; anybody may say stop. Approves nothing | `test_owner_voice.py`, `gui/test_owner_voice.py`, `../benchmarks/run_owner.py` |
| Contacts (E5) | Several numbers, other names, relations, Tamil and English; finds likely doubles; imports `.vcf` and `.csv` after showing what is in it. Asks when a name could be two people | `test_contacts.py`, `gui/test_contacts_page.py` |
| Messages and mails (E5) | Written, translated or made professional in a window; you approve recipient and full text; WhatsApp or your mail program opens with it and **you** send. Files are only listed to remember | `test_messages.py`, `test_sending.py`, `gui/test_contacts_page.py` |
| Looking things up (E5) | Off until allowed. Weather, exchange rates, headlines, Wikipedia, a page you name. Source, link and time with each answer; never in Private mode, a temporary conversation or a workspace | `test_live_answers.py`, `test_live.py`; tests use made-up answers |
| Booking help (E5) | Trains, buses, flights, hotels, films: asks what is missing, compares offers you type in, opens a site after approval | `test_booking.py` |
| Daily briefing | Calendar, reminders, tasks, focus, battery, optional weather; you choose the parts | `test_briefing.py` |
| Error messages | Common Python, JavaScript and Java errors explained by rules, with the line | `test_errors.py` |
| PC controls and web pages | Volume, mute, brightness, media keys, windows, Settings pages, PC information. Small controls can run without asking once Windows Hello allowed it. Closing a program and opening a page always ask. An address is built by Eva, never by a model | `test_pc_and_web.py`, `test_windows_control.py`, `test_steps.py`, `gui/test_steps_run.py` |
| Start with Windows | Off until switched on; starts in the notification area, locked if there is an owner | `test_autostart.py` |
| Speech (E1b) | Hold to talk; Automatic, English, Tamil or Tanglish; English and Tamil voices with captions. Runs in a process of its own that ends after 90 s, a lock, a pause or Stop | `test_heard.py`, `test_speech.py`, `gui/test_talking.py` |
| Themes and text | Arc Blue (dark), Royal Violet (dark), Arctic (light) and Match Windows, switchable at runtime from the top bar or Settings; Windows high contrast still wins, in icons, switches and Eva's mark too, and is followed while Eva runs; text size 90, 100, 112 or 125 % | `gui/test_design_system.py`, `gui/test_desktop.py` |
| Orb | Eva's state in the top bar and quick ask: idle, ready, working, waiting for approval, done, error, paused, locked, each with a text label. Animates only while visible and motion is allowed, and gives the graphics driver back after 10 s without movement | `gui/test_design_system.py` |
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
| Network | Two files may connect: one to Ollama on this PC, once the AI is on; one to the look-up services, once "Look things up online" is on. Every other file is free of network modules; sockets are disabled in tests | `test_boundaries.py`, `test_ollama.py`, `test_live.py` |
| Layout and accessibility | Accessible names, 40 px targets, visible focus, keyboard operation, reduced motion (Windows or Eva's setting), sidebar collapses below 900 px; checked at 100 to 200 % scaling for 1366x768, 1920x1080 and 2560x1440 | `gui/test_desktop.py`, `gui/test_redesign.py`, `screenshots/e1a/scaling/results.json` |

## Demo or limited (labelled in the app)

- **Translation**, while the AI model is off, is a table of five sample phrases (English ↔ Tamil), labelled "Sample translation (demo data, not a translator)". Suggestions never offer it.
- **Demo folders** have no real authentication: a click approves and unlocks. Every window says so.

## Not in this build

Camera, cloud AI, connections to mail accounts or other calendars, sending messages, calls, making or paying a booking, Android app and pairing, remote sessions, telephony, updates, packaging and code signing.

## Pending

1. The owner's check: `manual-test-checklist-windows.md`, items 91 to 159. No real microphone, real screen or real program has been used yet.
2. The owner's ear for the voices, and a Tamil speaker's eye for Eva's Tamil words.
3. The owner's decision on merging into `main`.

**Before you open your real data with this version or with `main`:** data from E0 is upgraded at that moment, and the E0 version can't open it afterwards. Eva keeps a copy from before the upgrade for 7 days, or until you delete it. E1b to E4 change nothing in the database's structure.

## Known limitations

| # | Limitation | Plan |
|---|---|---|
| L1 | Resolved in E1a: unlock and resume need Windows Hello in a normal folder; lock and pause never do | — |
| L2 | Resolved in E0.1: reminder and request rows now have retention | — |
| L3 | Resolved in E0.1: activity retention is adjustable (30 to 365 days) | — |
| L4 | Withdrawn: the E0 report said Enter does nothing in the approval window. In fact Enter presses the focused button (Deny when the window opens), and a test proves it | — |
| L5 | Tested on a Windows 11 Insider build only | Retest on a stable release before packaging (E7) |
| L6 | Runs from source; no installer, no code signing, no auto-update | E7 |
| L7 | Resolved. Idle CPU with the window open is 0.31 % of one core, the median of 6 runs, 0.55 % at most (2026-12-30). The runs above 1 % came from Intel's graphics driver; Eva gives it back after 10 s without movement | — |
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
| L25 | The first AI answer takes 15 to 20 s while the model loads; later ones start within a second | You choose how long the model stays loaded |
| L27 | No model tried writes good Tamil. The recommended one translated "Friday" wrongly | Another model, after the owner approves a download; a warning on every such answer |
| L28 | A thinking answer takes 40 s or more on this PC | Off unless asked for |
| L29 | Before a sale: Kokoro's folder holds espeak-ng data (GPL-3.0); Rasa's voice needs a credit line (CC BY 4.0); `qwen2.5:3b` must not be sold | Check in E7 |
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

### Minor issues found by the hands-free review (M20 to M24)

All fixed on 2026-12-30, each with a test: the search for a misheard command no longer runs in the window's thread, a missing microphone is noticed before the wake detector starts, a stalled detector no longer holds up claps, closing words aren't lost when you type meanwhile, and interrupting several steps also withdraws the approval that was waiting.

### Minor issues found by the review of the wake phrase, Tanglish and E5, open

| # | Issue | Effect |
|---|---|---|
| M25 | "chennai ku 5 manikku kelambanum nu sollu": a place Eva doesn't know, said before the time | Eva says it isn't in your contacts. With the time first it works |
| M26 | "naalaiku Ravi ku varen nu message pannu": the day before the name | Not taken for a message. With the name first it works |
| M27 | "₹4,500, 5,000" is read as ₹4,500, and "5L" without ₹ or Rs isn't taken for a price | Eva compares only what you typed; check its list |
| M28 | "shopping list la yaar podu" (who?) offers a task | It needs your approval |

Full lists: `SECURITY.md` §15.1 and `TEST_REPORT.md`.
