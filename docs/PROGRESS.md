# EVA — Progress

## Current state

**Phase:** E0 built on branch `feature/e0-foundation` (not pushed, not merged). Waiting for the owner to review it, run `manual-test-checklist-windows.md` and approve the next step.
**Automated checks:** 526 tests pass offscreen and 45 GUI tests pass on the real Windows desktop; ruff, format, mypy strict and pip-audit clean (`TEST_REPORT.md`).
**Next step:** owner review of E0. E1 (Windows Hello, voice activation) starts only with the owner's approval.

## Milestones

| Phase | Status | Evidence |
|---|---|---|
| Planning | Approved for E0 (2026-12-21) | `ARCHITECTURE.md`, `SECURITY.md`, `IMPLEMENTATION_PLAN.md` |
| E0 Tray app, policy, approvals, reminders | **Built; awaiting owner review and manual checks** | `STATUS.md`, `TEST_REPORT.md`, `screenshots/` |
| E1 Windows Hello, voice activation | Not started | — |
| E2 Chat, translation, screen and code | Not started | — |
| E3 Android app and pairing | Not started | — |
| E4 Messaging, calls, calendar, OS controls | Not started | — |
| E5 Remote session and encrypted delivery | Not started | — |
| E6 Telephone gateway, sandbox booking | Not started | — |
| E7 Security review, updates, recovery | Not started | — |
| P1–P4 Personal modules | Not started | — |

## Open decisions

See `IMPLEMENTATION_PLAN.md` §10. Q1 approved; Q2, Q3, Q5, Q6 and the new Q7 (reminder and request retention) are open; Q4 (visual direction) waits on the screenshots.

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
