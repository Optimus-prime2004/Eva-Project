# EVA — Progress

## Current state

**Phase:** E0 and E1a are on GitHub `main` (`ef15ea1`). E1b, E2 and the first parts of E3 and E4 are built on `Vallidev`.
**Automated checks:** see the newest run in `TEST_REPORT.md`.
**Next step:** the owner's check (items 91 to 159), their yes or no to a stronger model for spoken Tanglish (`DEPENDENCY_REQUEST.md`), and their decision on a merge into `main`.

## Milestones

| Phase | Status | Evidence |
|---|---|---|
| Planning | Approved for E0 (2026-12-21) | `ARCHITECTURE.md`, `SECURITY.md`, `IMPLEMENTATION_PLAN.md` |
| E0 Tray app, policy, approvals, reminders | Built; owner chose to keep the branch and asked for E0.1 first (2026-12-22) | `STATUS.md`, `TEST_REPORT.md`, `screenshots/e0/` |
| E0.1 Redesign, security hardening, retention, performance | Built; conditional approval by the owner's outside review (2026-12-22), which led to E0.2 | `IMPLEMENTATION_PLAN.md` §11, `STATUS.md`, `TEST_REPORT.md`, `screenshots/e0.1/` |
| E0.2 Conversation reset, reliable deletion, privacy of unsent text, small screens, visual polish | Built; conditionally accepted by the owner's outside review (2026-12-22), which led to the correction pass | `IMPLEMENTATION_PLAN.md` §12, `TEST_REPORT.md`, `screenshots/e0.2/` |
| Final correction pass: reset ownership, global shortcut, minor issues | Accepted by the owner and merged into `main` (2026-12-22) | `IMPLEMENTATION_PLAN.md` §13, `TEST_REPORT.md` |
| E1a Identity | Accepted after the owner's own Windows Hello check (items 66 to 90) and merged into `main` (2026-12-28) | `IMPLEMENTATION_PLAN.md` §14, `SECURITY.md` §7, `TEST_REPORT.md`, `screenshots/e1a/` |
| E1b New look, voice, sound | Built, with local speech models. Spoken Tanglish is experimental | `STATUS.md`, `../benchmarks/results/speech.md`, `screenshots/e1b/` |
| E2 Local AI, memory, workspaces | Built. The models' Tamil is poor | `STATUS.md`, `SECURITY.md` §10.1 |
| E3 (owner's brief of 2026-12-28) Screen text, code help, files | Built; tried on made-up files and pictures only | `superpowers/plans/2026-12-28-e3-e4-build.md` |
| E4 (same brief) Programs, notes, tasks, calendar, focus timer | Built | same |
| Hands-free assistant and PC control (owner's brief of 2026-12-29) | Built, with the wake phrase and the owner's voice since 2026-12-30. Spoken Tanglish is still weak. Not tried with a real microphone | `STATUS.md`, `SECURITY.md` §10.1, `TEST_REPORT.md` |
| Android app and pairing (E3 in the first plan) | Not started | — |
| Communication and web information (E5 in the owner's brief of 2026-12-30) Contacts, WhatsApp hand-over, email drafts, look-ups, trip planning, daily briefing | Built; tried with made-up contacts and answers only. No account is connected and nothing is sent, booked or paid by Eva | `STATUS.md`, `SECURITY.md`, `TEST_REPORT.md` |
| Calls, sending mail through an account, other calendars (E4 in the first plan) | Not started | — |
| E5 Remote session and encrypted delivery | Not started | — |
| E6 Telephone gateway, sandbox booking | Not started | — |
| E7 Security review, updates, recovery | Not started | — |
| P1–P4 Personal modules | Not started | — |

## Open decisions

None. The owner answered Q2, Q3, Q5, Q6, Q7 and Q8 in the E0.2 brief; see `IMPLEMENTATION_PLAN.md` §10. Q1 was approved earlier, and Q4 (visual direction) was set by the E0.1 brief.

## Log

### 2026-12-21

- Read `Eva-Standalone-Plan.md` v1.1 in full.
- Read-only inventory of this PC: Python 3.11.0 only; git 2.49; Node 24; Temurin JDK 21 at `JAVA_HOME` (not on PATH); no Android SDK; NVIDIA RTX 2050 4 GB; Intel i5-12450HX (8 cores / 12 threads); 11.7 GB RAM; TPM 2.0 present; 62 GB free on D:; Windows 11 Home Insider Preview build 28120. No personal or company files were opened.
- Checked external facts that affect the plan: Python 3.12 security releases are source-only (no Windows installers), Python 3.14 supported by current PySide6, Google Android developer verification timeline.
- Wrote planning drafts: `ARCHITECTURE.md`, `SECURITY.md`, `IMPLEMENTATION_PLAN.md`, this file, `TEST_REPORT.md`, `../CHANGELOG.md`.
- The owner initialised the git repository ("first commit") with remote `Optimus-prime2004/Eva-Project`. At the owner's request, added a `.gitignore` that excludes databases, keys, signing material and `.env` files, and pushed `main` to GitHub.

### 2026-12-21 — E0 approved and started

- Owner approved E0 only, on branch `feature/e0-foundation`, with no push and no E1 without further approval.
- Wrote the step-by-step plan `docs/superpowers/plans/2026-12-21-e0-foundation.md` (Tasks 0–12).
- Task 0: installed Python 3.14.11 for this user only from python.org (signature checked). The installer made `py` default to 3.14, so a user `py.ini` restores 3.11 as the default; the 3.11 install was not touched. Created `.venv`, checked every E0 package has a Python 3.14 Windows wheel, and generated hash-pinned lock files. Downloaded Mukta Malar and JetBrains Mono from their official repositories with their OFL licence files. Wrote `dependency-compatibility.md`, including known Python 3.14 problems for future AI and voice packages.
- Tasks 1–10: core primitives, request lifecycle, deny-by-default policy, activity chain, DPAPI and AES-GCM storage, approval and execution services, reminder scheduler, interpreter, the `EvaCore` facade, contracts and logging. Each task test-first; a security pass hardened reminder text (Unicode allow-list, invisible characters, combining-mark stacking) and the canonical integer range.
- Task 11: PySide6 desktop UI, tray, quick ask, Win+Alt+E shortcut, single instance and the app entry point. First real launch: window shown, shortcut registered, second instance refused.

### 2026-12-22 — E0 verification and documents

- Ran a scripted walkthrough on the real Windows platform at 125 % scaling. It found 8 UI defects the offscreen tests could not see (old rows painted over new ones, transcript not following, clipped lock text, thick dividers, short digits in Mukta Malar, cut-off table cells, empty locked mark, account name in the data path). Each fixed with a test; `check.ps1 -RealGui` now runs the GUI tests on the real desktop.
- Added the crash test (process killed inside the execution transaction) and the full marker sweep (database, WAL, log, keys).
- Audited the E0 checklist and built the 5 missing items: 90-day activity retention, Pause on quick ask, a high-contrast fix (real bug), a 100 ms response test and canonical-JSON vectors for the Java client.
- Measured the running app: 1.04 s to ready, 97 MB working set, idle CPU 0.13 % of total, no TCP or UDP endpoints.
- Saved 11 screenshots (renders of Eva's own windows, synthetic data). Updated all six maintained documents and added `README.md`, `STATUS.md` and the manual checklist.
- Final whole-branch review (a self-review: no separate reviewer was available in this session). Fixed two findings test-first: Eva kept running unseen when the window closed without a tray, and errors in Qt callbacks left no trace under `pythonw`. Deferred minors are listed in `STATUS.md`.

### 2026-12-22 — E0.1 approved and built

- The owner kept `feature/e0-foundation` as it was (option 3) and asked for E0.1 before E0 is accepted: a premium redesign, security hardening, retention (Q7), performance work and an independent review. No push, no merge, no E1.
- Wrote the plan `docs/superpowers/plans/2026-12-22-e0.1-refinement.md` (Tasks 1 to 8) and executed it test-first on the same branch.
- Task 1: lock and pause enforced in `EvaCore` and the policy engine; lock persists across restarts; reminder text masked while locked or paused; closing an approval window cancels its request.
- Task 2: no replacement key when data exists (L10); key check value against a swapped key; recovery messages; a visible notice for unexpected errors (L12).
- Task 3: configurable retention with preview and the clock guard (L11); delete reminder history and delete all local data; encrypted display name (migration 0002); settings for theme, text size, shortcut and quick ask.
- Task 4: the 1-second tick only while needed, otherwise 30 seconds.
- Task 5: design system (tokens, themes, icons, orb, logo and app icon). Task 6: every screen and window rebuilt, plus onboarding and confirm dialogs.
- Task 7: screenshots of every screen in both themes, a scaling matrix (1366x768, 1920x1080, 2560x1440 at 100 to 200 %) and measurements. Fixed what they found: approval window taller than short screens, top bar overflow, a shadow effect re-blurring on every caret blink, faint scroll handles.
- Task 8: documents; a real-desktop GUI run found Windows' own fonts replacing Eva's in menus and lists, and a start-up trace found 23 labels flashing as separate windows (start-up to ready 1.81 s to 0.77 s). Both fixed with tests. Independent review by a separate reviewer agent (results in `TEST_REPORT.md`).
- Review fixes: 7 important findings, all fixed with tests that failed first (timer kept running after a failing tick; Resume while locked; deleted and paused reminder text left on screen; a wrong key trusted on the first E0.1 open of an E0 database; upgrade backups kept after Delete all local data; high contrast reaching only the orb). Re-running the scaling matrix then found a long data folder cut off in Settings; fixed with a test. Monotonic time on Windows counts sleep (Microsoft's documentation), so laptop sleep does not hold clean-up.
- Correction to the E0 report: L4 ("Enter does nothing in the approval window") was wrong. Enter presses the focused button, Deny, and a test already proved it.

### 2026-12-22 — Branch pushed

- At the owner's request, pushed `feature/e0-foundation` (E0 and E0.1) to `origin` (GitHub, Optimus-prime2004/Eva-Project). Before the push: no database, key or log files tracked, and no Windows account name in code, docs or screenshots. `main` is unchanged; no pull request was opened.
- The owner renamed the branch to `Vallidev`, locally and on GitHub; `feature/e0-foundation` no longer exists. New work is done on `Vallidev` and merged into `main` once it works and is checked.

### 2026-12-22 — E0.2 built

- An outside review of `bc79e75` gave conditional approval, and the owner asked for E0.2 on `Vallidev`: no merge, no E1.
- Checked each finding against the code first: conversation reset, deletion, clock boundary and small-screen layout were confirmed; the privacy finding was partly right (stored data was already hidden, unsent text was not). Verdicts and root causes are in `IMPLEMENTATION_PLAN.md` §12.
- Fixed each with a test that failed first, then refined the look within the existing palette.
- Recorded the owner's decisions on Q2, Q3, Q5, Q6, Q7 and Q8.
- A fresh reviewer agent read the whole codebase and said not to accept it yet: with a tray icon, a confirmed Factory reset could silently wait and erase newer data later. That and 16 more findings are fixed, each with a test that failed first; the reset was then checked with a real tray icon on the real desktop. What was left is in `STATUS.md` (M10 to M16, L18).

### 2026-12-22 — Final correction pass

- An outside review of `b7b3802` conditionally accepted E0.2 and asked for one correction pass on `Vallidev`: factory reset ownership, the remaining minor issues, and a review of the earlier fixes. No merge, no E1.
- Reproduced the reset problem with separate processes, then fixed it: Eva holds its lock from before the log opens until the last file is removed.
- Found that the global shortcut had never worked: the old test used a plain number where Qt passes a pointer object. Fixed, and tested with real Windows messages. The E0, E0.1 and E0.2 reports listed it as working, which was wrong.
- A fresh reviewer undid the earlier fixes one by one to see whether their tests notice. One earlier finding (I5, silent start-up failures) was only partly fixed although reported as fixed; it is complete now. The reviewer's 7 findings on this pass are fixed and re-checked.
- Nothing was installed for E1.

### 2026-12-22 — E0 merged into `main`

- The owner ran the essential manual checks (Win+Alt+E included), had `63356af` reviewed outside, and approved the merge.
- The checks on the merged code found one unreliable test: it looked at a layout after a fixed 20 ms, while a real desktop needs up to about 75 ms. Eva's layout was right. `main` was not pushed until the owner approved a test-only fix (`7ae2810`), and every check passed again.
- Merged `main` back into `Vallidev`, and recorded the owner's decisions on E1-Q1 to E1-Q7 in the E1 proposal. Nothing was installed.

### 2026-12-22 — E1a authorized, A1 started

- The owner authorized E1a with final decisions E1a-1 to E1a-4; they are in the plan, with the guarantees of each layer, the migration of E0 installations and the fresh start.
- A1, silent part, in an environment outside the project: packages, licences and the Windows calls are suitable. Windows Hello has no PIN on this account, so nothing with a prompt could be tested. Stopped there for the owner.

### 2026-12-23 — E1a built and reviewed

- A1 passed with the owner present: two short tests with real prompts and throwaway credentials, both deleted. Results in `dependency-compatibility.md`.
- Built A2 to A8: Windows Hello for every approval, unlock, resume and protected change; recovery code and key change; locking with Windows; Private mode and Lockdown; the end mark of the history; fresh start; demo folders; upgrade of E0 folders.
- Independent review, re-review and a final re-check by the same reviewer: 26 findings fixed, each covered by a test; 4 minor points left open or documented; verdict "ready".
- The GUI tests on the real desktop found one more fault, a message box cut by 2 px in the smallest demo window. Fixed, and every check run again.
- Decision for the owner to confirm: before Windows Hello is set up, a Windows lock clears the conversation and cancels what waits, but does not lock Eva.
- Pushed to `Vallidev` only.

### 2026-12-24 — Restricted setup mode

- The owner's decision after an outside review: before Windows Hello is set up, Eva is in restricted setup mode, and a Windows lock clears what is open and returns to it. With an owner, Eva always locks. This settles the open point above.
- Compared the code with all twelve rules; closed the gaps, test first. M17, M18 and M19 are fixed.
- Tested moving E0 data and putting copies back, on synthetic folders only.
- Same independent reviewer, three rounds: 0 critical, 0 important, 15 minor points, all fixed; verdict "ready".
- Lock and Lockdown stay available before set-up (decision E1a-2), and say what ends them.
- Pushed to `Vallidev` only. Next: the owner's own test with real Windows Hello prompts.

### 2026-12-24 — Lock when Windows won't report locks; CPU checked

- The owner's outside review of `ae23f2d` accepted E1a provisionally for manual testing and asked for this pass.
- If Windows refuses to report its lock screen, Eva now locks at once, cancels what waits, warns, keeps asking and needs the owner afterwards. Before, it only asked again.
- Same independent reviewer, three rounds: 0 critical, 0 important; verdict "ready" each time. All code points fixed.
- CPU: 10 runs and one of five minutes per state. Idle is under 1 % of one core everywhere. The earlier 5.26 % did not come back; someone using the window is the likely cause.
- Pushed to `Vallidev` only. Next: the owner's own test with real Windows Hello prompts (checklist items 66 to 90), then their decision about merging.

### 2026-12-28 and 29 — Languages, speech, and the first parts of E3 and E4

- The owner approved speech models (1 GB) and Qwen3 4B (3 GB). Fetched, pinned and checked: `DEPENDENCY_REQUEST.md`.
- Built: speech in English, Tamil and Tanglish in a process of its own; planner, programs, files with approved changes and undo, screen text; Tamil and Tanglish wordings for everyday requests.
- Measured on 357 made-up commands, 100 public recordings of people and made-up speech: `benchmarks/results/`. Half of the commands were set aside and only scored, never read, while the rules were being improved.
- An independent reviewer read E1b, E2 and every later change in rounds. All critical and important findings were fixed with tests: `superpowers/plans/2026-12-28-e3-e4-build.md`.
- 3,028 tests passed offscreen and 711 GUI tests on the real desktop (`TEST_REPORT.md`).
- What the numbers say: typed commands and English speech work well, Tamil speech with mistakes, spoken Tanglish mostly not yet, and no model tried writes good Tamil.

### 2026-12-30 — Hands-free Eva and PC control reviewed and checked

- An independent reviewer read the hands-free work in four rounds. The important findings, among them steps that went on after an interruption and a microphone that could stay open after a lock, are fixed with tests.
- 3,470 tests passed offscreen and 812 GUI tests on the real desktop (`TEST_REPORT.md`).
- Waits for: the owner's check with a real microphone (items 121 to 140), and a yes or no to the two small models for the wake phrase and the owner's voice (`DEPENDENCY_REQUEST.md`).

### 2026-12-30 — Wake phrase, owner's voice, Tanglish, and communication (E5)

- The owner approved two small models for evaluation. Fetched, pinned and checked: `DEPENDENCY_REQUEST.md`. The wake-phrase model may be tried, but not sold until the terms of its training data are settled.
- Built: "Hey Eva", "Hello Eva", "Eva, turn on" and "Eva, wake up"; "only my voice" with an encrypted voice profile; looser wordings in Tanglish; contacts, WhatsApp hand-over, email drafts, look-ups with source and time, trip planning, and a daily briefing.
- Found why idle CPU went above 1 %: Intel's graphics driver keeps working while Eva holds on to it. Eva now gives it back after 10 seconds without movement.
- Measured: `../benchmarks/results/speech.md`, `../benchmarks/results/wake/`, `../benchmarks/results/owner.json`. The wake phrase and the voice check work with recordings; spoken Tanglish did not clearly improve, because the words are misheard before Eva can understand them.
- An independent reviewer read the changes in rounds. Every critical and important finding was fixed with tests that failed first (`TEST_REPORT.md`).
