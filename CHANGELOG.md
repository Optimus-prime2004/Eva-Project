# Changelog

All notable changes to Eva are recorded here. Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions will follow semantic versioning once there is a release.

## [Unreleased]

### Added

- 2026-12-30 (your voice, people and the internet, on `Vallidev`):
  - Wake phrase: "Hey Eva", "Hello Eva", "Eva, turn on" and "Eva, wake up". Off until you switch it on.
  - Only my voice: Eva learns your voice from five sentences, after you agree, and answers nobody else. It approves nothing.
  - Contacts, encrypted, with import. WhatsApp messages and mails to write, translate and approve; you press Send.
  - Looking things up online, off until you allow it: weather, exchange rates, headlines, Wikipedia and pages you name, each with source and time.
  - Help with a booking, up to the booking site. A daily briefing in English, Tamil and Tanglish.
  - Common Python, JavaScript and Java error messages explained without a model.
  - Tanglish and Tamil commands are compared with what they would sound like. The local model may also suggest volume, brightness, windows, settings pages and searches; those always wait for your approval.
  - "... 5 manikku ... sollu" may be meant for you or for somebody else, so Eva asks once whether it is a reminder for you.
  - Less work for the processor while nothing moves: Eva gives the graphics driver back after 10 seconds.
  - Saying no to a request also takes its window away. The greeting stays ready after you change your voice profile, name or voice.
  - 4,227 automated tests, 869 of them GUI tests that also pass on the real Windows desktop.
- 2026-12-29 (hands-free Eva and PC control, on `Vallidev`):
  - Talk without touching the PC: two claps or Win+Alt+V, the Reactor over the desktop with subtitles, spoken answers, follow-up requests, back to waiting. Everything that listens is off until you switch it on.
  - Start with Windows, in the notification area.
  - Installed programs by name; web pages and searches; volume, brightness, media, windows and closing programs; several steps in one request. What needs approval still does.
  - Tanglish and Tamil are understood better by sound. Eva asks "Did you mean ...?" about a misheard command and does nothing by itself.
  - Small talk, "what work is pending", and a fuller description of the PC.
  - Interrupting Eva between several steps ends the rest, and the chat says where it stopped.
  - 3,474 automated tests, 812 of them GUI tests that also pass on the real Windows desktop.
- 2026-12-29 (languages, and the first parts of E3 and E4, on `Vallidev`):
  - Speech in English, Tamil and Tanglish with local models, and English and Tamil voices. Spoken Tanglish is experimental. The core moves by the voice's real frequencies.
  - Planner: notes, tasks, calendar entries, a focus timer and today's overview.
  - Opening programs from a list, after approval. Finding and reading files (text, code, PDF, Word) in your workspace folders. Changing a file after you approve every line, with undo. Reading text from a part of the screen you pick.
  - Many more ways to ask in Tamil and Tanglish. If a message also says no to something, Eva asks before she offers anything.
  - 3,032 automated tests (1,723 unit, 598 integration, 711 GUI); the 711 GUI tests also pass on the real Windows desktop.
  - Thinking longer when you ask for it, and a choice of how long the model stays loaded.
  - A warning on every Tamil or Tanglish answer of an AI model.
  - `benchmarks/` with commands, scripts and results; `scripts\get_speech.py`.
  - No new packages in Eva itself. The speech engine has a Python environment of its own.
- 2026-12-28 (E1b and E2, on `Vallidev`):
  - A new look: a three-dimensional reactor as Eva's core, a gyroscope at start-up, the Vector mark, and the themes Arc Blue, Royal Violet and Arctic. They replace the kolam and the glass orb.
  - Control centre and workspace layouts, a floating assistant, full screen (F11), Memory and Workspaces pages, code blocks with Copy.
  - Answers from a local AI model through Ollama, off until you switch it on: follow-up questions, code, translation, English, Tamil and Tanglish. A model can only suggest an action; your approval is still needed.
  - Reminders understood in Tamil and Tanglish. For things Eva can't do yet it says so.
  - Memory that saves only what you press Save for, and temporary conversations.
  - Workspaces: read-only folders, with recognised secrets taken out.
  - Push-to-talk (off until Windows Hello allows it), spoken replies with captions, and original sounds. Voices are Windows placeholders.
  - `measure_core.py`; screenshots in `docs/screenshots/e1b/`.
  - No new packages.
- 2026-12-24 (E1a, locks that Windows won't report):
  - If Windows refuses to report its lock screen, Eva locks at once, cancels waiting approvals and Windows Hello requests, and says why. It asks again every 30 seconds and afterwards needs Windows Hello or the recovery code. Setting up and recovering stay possible, and open nothing meanwhile.
  - The recovery window at start-up warns in that case and clears a half-typed code after a minute.
  - A welcome tour missed at a locked start comes later.
  - `measure.ps1` takes several runs, reads CPU every second, keeps warm-up apart, and shows when someone used the PC.
  - 1,334 automated tests (347 unit, 444 integration, 543 GUI); the 543 GUI tests also pass on the real Windows desktop.
- 2026-12-23 (E1a, identity):
  - Windows Hello for every approval, unlock and resume, and for every protected change: factory reset, clearing data, deleting history, shorter retention, a new recovery code, setting up Windows Hello again, ending Private mode or Lockdown. Each signature is for one exact action and works once.
  - Set-up with a recovery code that is shown once and typed back. Replacing it also changes the encryption key. Recovery on the lock screen, and at start-up when Windows can't open the key.
  - Eva locks when Windows locks, sleeps or switches user, and starts locked once it has an owner.
  - Private mode, Lockdown, and Fresh start, which sets old data aside without deleting it.
  - Demo folders (`run.ps1 -Demo`), labelled in every window. The demo click no longer works anywhere else.
  - Verify history notices entries cut off the end.
  - Database schema v3. Opening E0 data upgrades it after a copy; the E0 version can't open it afterwards.
  - New packages: `winrt-runtime` and seven `winrt-Windows.*` packages (MIT).
  - A button in Privacy and security to delete the copy kept from before an upgrade.
  - Screenshots: `docs/screenshots/e1a/`.
  - 1,237 automated tests (347 unit, 399 integration, 491 GUI); the 491 GUI tests also pass on the real Windows desktop.
- 2026-12-22 (correction pass): text set aside by a pause or lock is offered back beside the message box (Use this, or discard); a message over 1,000 characters is kept whole and explained instead of cut. 978 automated tests (347 unit, 242 integration, 389 GUI); the 389 GUI tests also pass on the real Windows desktop.
- 2026-12-22 (E0.2 refinement, on the same unreleased build):
  - Clear personal data and Factory reset, in place of Delete all local data. Each step is retried and verified; a partial failure names what is left.
  - A dated greeting with the number of reminders left today, starter suggestions with icons, the help reply's commands as buttons that fill the input, and a tick on completed actions.
  - Approval window: what and when lead in their own block; an expiry bar under the header; verification on its own band.
  - Support for 1366x768 at 175 % and 200 % scaling: the smallest window is now 480x296, and dialogs, the welcome and the lock page scroll.
  - Screenshots: `docs/screenshots/e0.2/`.
  - 911 automated tests (347 unit, 239 integration, 325 GUI); the 325 GUI tests also pass on the real Windows desktop.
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

- 2026-12-30: With the window open and nothing moving, Eva gives the graphics driver back after 10 seconds. That driver kept two threads busy and was the cause of the idle processor use above 1 %.
- 2026-12-30: The welcome tour no longer says that nothing goes to the internet or that the microphone opens only for Talk; both can be changed in Settings now.
- 2026-12-22 (E0.2): New conversation starts a new session in the core, forgets an unfinished request and empties the composer; requests waiting for approval stay open.
- 2026-12-22 (E0.2): Eva's mark is an exact five-dot sikku kolam, in the orb, the logo and the app icon.
- 2026-12-22 (E0.2): Clearing personal data keeps your settings; only Factory reset returns Eva to a new install.
- 2026-12-22 (E0.1): Lock persists across restarts and is enforced by the core: reading reminders, requests or activity, verifying or deleting history, changing settings, dismissing cards and resuming are refused while locked; new requests are refused by the policy engine. Pause and lock both hide reminder text in cards and lists until Resume or Unlock. Closing an approval window, or pressing Esc in it, cancels its request (the window says so).
- 2026-12-22 (E0.1): Activity retention is configurable (30 to 365 days) and joins clean-up for finished reminders and closed or completed requests (defaults 30, 7, 7, 30 and 90 days). Trimming history keeps the chain verifiable.
- 2026-12-22 (E0.1): The reminder tick runs once a second only while a request waits or a reminder is due within a minute; otherwise every 30 seconds, with a precise timer for the next due reminder. The orb animates only while visible, not minimised and motion is allowed.
- 2026-12-22 (E0.1): The Approvals page is gone from navigation; a waiting request shows in a strip on Home with its countdown and Review.
- 2026-12-22: Architecture and security documents updated to match the E0 build: policy checks the deployment profile before the registry, the shipped database schema, Win+Alt+E as the default shortcut, the logging design and the E0 limitations.

### Fixed

- 2026-12-29: requests made by voice could never be approved ("origin not allowed"). A spoken "Stop" was lost while Eva was still making out the sentence before it. With sound effects off, a conversation by voice was silent.
- 2026-12-22 (correction pass, each with a test that failed first):
  - **The global shortcut (Win+Alt+E) did nothing in every earlier build.** Windows accepted it, but Eva ignored the press.
  - A second Eva could start while a factory reset was removing files. Eva now holds its lock from before the log opens until the last file is gone.
  - A factory reset could be skipped without a word when a shutdown step failed, and its request could outlive the exit it belonged to.
  - Text hidden by a pause was joined to text typed meanwhile.
  - Choosing Follow Windows needed a restart; the waiting hint outlived its question; a delete refused by the lock said "Deleted 0 items."; Clear personal data could name requests that were gone; the clean-up hold notice came late; the smallest windows were cramped at 125 % text.
- 2026-12-22 (review of the correction pass, each with a test that failed first):
  - Eva said nothing when its log or data folder could not be opened at start, and called a leftover lock file a running Eva.
  - Stop, pressed while paused, moved half-typed text out of the box.
  - The shortcut could open quick ask over a question that had the keyboard.
  - Screen readers were given a tooltip's markup, and a data folder Eva may not write to was explained as a leftover lock (both found by the re-check).
- 2026-12-22 (E0.2, each with a test that failed first):
  - An answer typed after New conversation could complete the request from the conversation before it.
  - A deletion that failed part-way left data behind without saying so.
  - Automatic clean-up now holds at a start-up gap of exactly 7 days, as documented; before, it held only above 7 days.
  - Unsent text stayed visible while Eva was paused, and stayed in quick ask and Home after a clear.
  - The narrowest top bar showed Eva's state by colour alone.
  - The top bar measured old chip widths and did not re-fit when the page title changed.
  - The approval window kept a scrollbar it did not need, and showed the outcome of a closed request below the visible part.
- 2026-12-22 (E0.2 independent review, each with a test that failed first):
  - With the tray icon and another Eva window open, Quit and Factory reset could silently not happen; a reset left waiting that way ran at the next Quit and erased newer data.
  - Ctrl+Z in quick ask brought back text hidden by a pause, a clear or a new conversation.
  - A long unbroken text, such as a link, ran out of sight in the approval window; it now wraps and is shown in full.
  - A reminder card hidden during a pause was too small for its text after Resume, and could be dismissed before anyone had read it.
  - After an error while showing a reminder, Eva retried without pause and kept a processor core busy; it now waits longer each time. One damaged reminder no longer holds back the others.
  - Eva said nothing when a damaged database stopped it from starting.
  - Verify history failed with an error on some damaged entries instead of reporting them.
  - "remind me tomorrow to call mom at 5 pm" proposed today.
  - Two replies pointed to a side panel that no longer exists.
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
- 2026-12-23 (E1a, restricted setup mode): before Windows Hello is set up, a Windows lock, sleep or user switch cancels a set-up under way, takes back open questions, clears conversation, drafts, quick ask and an unsaved name, and returns to restricted setup mode. Any lock closes open questions. The recovery window at start-up empties when Windows locks. Eva keeps asking Windows to report its lock screen after a refusal.

- 2026-12-22 (correction pass): tooltips show the owner's text as text. At commit `2b3f915`, the first of this pass, a tooltip read it as HTML and loaded images it named; earlier builds had no such tooltips. Eva never deletes a lock file it does not hold.
- 2026-12-22 (E0.2 independent review): Factory reset removes old copies first, touches only Eva's own file names and never follows a linked folder. Approving always sends the digest of the details on screen, and an approval that fails can still be canceled. A new encryption key is forced to disk before it is used.
- 2026-12-22 (E0.1 independent review): a database from before E0.1 records its key check value only after the key decrypts one of its rows, so a wrong key is never trusted. Delete all local data also removes the database copies taken before upgrades, and clean-up removes those copies after 7 days.
- 2026-12-22 (E0.1): Lock, pause and private-data rules moved from the widgets into `EvaCore` and the policy engine, so no screen can bypass them. The display name is stored encrypted (`private_settings`, migration 0002). A key check value detects a key that does not match the database; no replacement key is ever generated when data exists. The approval preview now includes the target, bound into the approval digest.
- 2026-12-22: No network code in the app (enforced by an import test; sockets disabled in tests; no endpoints at runtime). Reminder text is restricted to an allow-list of Unicode categories, normalised to NFC, and stripped of invisible characters and stacked combining marks.
