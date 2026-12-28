# EVA — Implementation Plan

| | |
|---|---|
| Status | Approved by the owner for **E0 only** on 2026-12-21. E0, the E0.1 and E0.2 refinements (§11, §12) and the final correction pass (§13) are accepted and merged into `main` (2026-12-22). E1 is planned in `superpowers/plans/2026-12-22-e1-proposal.md` and does not start without the owner's authorization. |
| Date | 2026-12-21, updated 2026-12-22 |
| Inputs | `Eva-Standalone-Plan.md` v1.1, `ARCHITECTURE.md`, `SECURITY.md`, a read-only inventory of this PC's runtimes and hardware |

---

## 1. Working rules

1. **One milestone at a time.** Build only the milestone the owner names; stop at its exit evidence and wait for permission (spec §9).
2. **Test first.** Each behaviour gets a failing test, then the code. Spec-required tests are listed per milestone and traced in §2.
3. **Honest reporting.** `TEST_REPORT.md` records the exact commands and real output. Untested features are labelled untested. Fixture adapters are labelled in the UI and in the docs. No fake completion states.
4. **Synthetic data only.** All fixtures are invented. No access to company projects, personal documents, microphone, camera, screen, contacts or paid accounts without explicit owner permission for that specific step.
5. **Docs kept current.** Every working session updates `PROGRESS.md`, `TEST_REPORT.md` and `CHANGELOG.md`; architecture or security changes update `ARCHITECTURE.md` / `SECURITY.md` in the same change.
6. **Never automatic:** publishing, sending, buying, deploying, pushing, renting numbers, installing software outside the project's virtual environment.

---

## 2. Requirements traceability

Every requirement in the spec has an id, a milestone and a verification method. Nothing is dropped silently; anything deferred says where it went.

Legend: **T** automated test, **M** manual check (Windows checklist or real device), **R** review/inspection, **B** benchmark report.

### 2.1 Product rules and permission model

| Id | Requirement (spec section) | Milestone | Verify |
|---|---|---|---|
| R01 | One owner per installation; independent of Kris and Soteria (§1) | All | R |
| R02 | Windows first, Java Android second (§1) | Roadmap | R |
| R03 | Direct questions answered in an authenticated conversation; any new access or outside change needs a scoped owner decision; no standing permission (§1) | E0 | T |
| R04 | Clap, wake phrase, voice, caller ID and model output grant zero permissions (§1) | E0 policy, E1, E6 | T |
| R05 | Typed proposal; separate policy service resolves owner, resource, destination, action, cost, scope (§4) | E0 | T |
| R06 | Fixed preview generated from exact fields (§4) | E0 | T |
| R07 | Short expiry, single-use request id (§4) | E0 | T |
| R08 | Device-bound, user-verified approval (§4) | E1 desktop, E3 phone | T + M |
| R09 | Approval bound to action version and content digest; any change invalidates (§4) | E0 | T |
| R10 | Recheck state and permissions at execution (§4) | E0 | T |
| R11 | Atomic consume; deduplicate retries; unknown results reconciled (§4) | E0 | T |
| R12 | Reject on timeout, denied permission, failed verification, missing audit capability or ambiguity (§4) | E0 | T |
| R13 | A chat message saying "approved" never authorises (§4) | E0 | T |
| R14 | No hidden tool calls; local activity without raw audio, transcripts, tokens, content or full sensitive filenames (§4) | E0 | T |
| R15 | Single control disables all remote requests and revokes pending approvals (§4) | E0 (pending approvals), E3/E5 (remote) | T |
| R16 | Execution states and terminal states (§7) | E0 | T |
| R17 | Shared versioned schemas Python/Java; proposal fields; owner derived from authentication (§7) | E0 schemas, E3 Java | T |
| R18 | Windows usable without the public gateway (§7) | All | T (E0 no network) |

### 2.2 First use, interface and activation

| Id | Requirement | Milestone | Verify |
|---|---|---|---|
| R19 | Fresh install: manual mode; startup, microphone, folders, cloud, remote all off (§1) | E0 | T (defaults) + M |
| R20 | Windows Hello or passkey with user verification; recovery; local emergency stop; no support override (§1) | E0 emergency stop; E1 Hello; E1/E7 recovery | T + M |
| R21 | Choose language, voice, local model, accessibility; test speech; enable each listening option separately (§1) | E1–E2 | M |
| R22 | Install signed APK from desktop panel; QR pairing, code comparison, authentication on both; device list and revocation (§1) | E3 | M (real phone) |
| R23 | Eva Share folder, document types, background availability authorised separately; grant is a boundary, each search and transfer approved (§1) | E5 | T + M |
| R24 | Guided demo: reject first, verify nothing changed, approve, check receipt (§1) | E0 reminder demo; E5 document demo | M |
| R25 | Tray and compact overlay: text input, keyboard shortcut, stop, lock (§2) | E0 | M |
| R26 | Push-to-talk and microphone state in overlay (§2) | E1 | M |
| R27 | Home: today's reminders, quick actions, connection status; chat history if enabled (§2) | E0; history E2 | M |
| R28 | Screen and code screen (§2) | E2 | M |
| R29 | Permission inbox: device, action, exact target, data, cost, expiry, approve once, deny (§2) | E0 desktop; E3 phone | T + M |
| R30 | Privacy screen: devices, voice, microphone, folders, cloud routing, delete history, remote kill switch (§2) | E0 shows real states; controls arrive with their features | M |
| R31 | Activity: timestamp, device, decision, sanitised outcome, receipt, error (§2) | E0 | T + M |
| R32 | Get Android app panel; "Android release unavailable" until a verified release (§2, §8) | E0 panel; E3 release | M |
| R33 | Keyboard navigation, large targets, text alternatives, visible state labels (§2) | E0 | M + T (accessible names) |
| R34 | Lock-screen alerts say only "Review a request in Eva." (§2) | E0 none shown; E3 notifications | M |
| R35 | Approval screen native and outside model-generated chat (§2) | E0 | T + M |
| R36 | Manual activation always available (§3) | E0 | M |
| R37 | Local wake phrase with short listening window (§3) | E1 | T + M + B |
| R38 | Double-clap default; configurable after calibration (§3) | E1 | T + M + B |
| R39 | Optional launch at sign-in, starts locked, restores only enabled listening (§3) | E1 | M |
| R40 | Never claim wake from shutdown; on Windows lock stop private output and capture; never unlock remotely (§3) | E1, E5 | M |
| R41 | Rolling in-memory buffer, discard idle audio, indicator, tone, timeout; mute stops all capture (§3) | E1 | T + M |
| R42 | Optional voice enrolment, protected local template, delete and re-enrol (§3) | E1 | T + M |
| R43 | Speaker similarity is a filter, never a credential; uncertain → manual verification (§3) | E1 | T |
| R44 | Show transcript; flag uncertain names, numbers, dates, filenames, amounts; clarify instead of guessing; no self-hearing (§3) | E1–E2 | T + M |
| R45 | Stop cancels pending work immediately; report whether an external step already completed (§3) | E0 (local), E4+ (external) | T |
| R46 | Recognition test plan: rooms, distances, English, Tamil, mixed, false accepts and rejects, wake-ups per hour, held-out set (§3) | E1 | B |

### 2.3 Capabilities

| Id | Requirement | Milestone | Verify |
|---|---|---|---|
| R47 | Deterministic offline help and clearly labelled sample translations (§9) | E0 | T |
| R48 | Real one-time reminders: persistent, preview, approve once, deny; in-app display; missed on restart; injectable clock (§9) | E0 | T + M |
| R49 | Chat and translation: spoken and typed, interruptible, text-only privacy mode, English and Tamil, then Malay; live two-language view; preserve names and numbers; show uncertainty (§5) | E2 (Malay after Tamil) | T + M + B |
| R50 | Ask before reading private text aloud or sharing a translation (§5) | E2 | T |
| R51 | Memory off until enabled; inspect, correct, erase (§5, §6A) | P1 | T + M |
| R52 | Screen explanation: one frame, preview, crop, masking, local OCR, approval before hosted excerpt, injected instructions treated as data (§5) | E2 | T + M |
| R53 | Code edits: approved scope, base revision check, smallest change, recoverable edit, isolated tests or "untested"; never push, deploy, install or run model shell commands (§5) | E2 | T + M |
| R54 | Contacts via system picker; duplicates prompt choice; WhatsApp compose and dialer flows; no automation or scraping; "Opened composer" (§5) | E4 | M (real phone) |
| R55 | App launch, media, volume, timers, notes, tasks, calendar, weather, briefing, email drafts via narrow adapters; settings page fallback (§5) | E4 | T + M |
| R56 | Recurring reminders with recurrence, zone and end condition; changes need fresh approval (§4) | E4 | T |
| R57 | Ticket booking rules: one provider, disclosure preview, recheck before purchase, official checkout, no credentials in Eva, no blind retry (§5) | E6 sandbox | T + M |
| R58 | Stage A private app call over outbound connection; PC not exposed (§6) | E5 | T + M |
| R59 | Stage B telephone: owner approval before renting; verified webhooks; no recording; disclosure (§6) | E6 | T + M |
| R60 | Away flow steps 1–7 (§6) | E5–E6 | M (acceptance) |
| R61 | Hard boundaries: no remote screen or shell, no arbitrary paths, no forwarding, no phone recovery, no remote enrolment; safe path resolution; PDF and text only; size cap; refuse if phone offline; new request after sleep; revoke lost peer (§6) | E5 | T + M |
| R62 | Modes; switching only reduces authority (§6A) | Private/Lockdown E1, Guest E2, layouts P2 | T |
| R63 | P1–P4 modules opt-in, inherit §4, unavailable ones labelled (§6A) | P1–P4 | T + M |
| R64 | Dry run for multi-step actions, irreversible labels, undo, partial-failure report (§6A) | P2 | T |
| R65 | §6A acceptance examples (revoke memory, cancel routine, reject recording, generic lock-screen notification, Guest isolation) | P1–P3 | T + M |

### 2.4 Company, platform and delivery

| Id | Requirement | Milestone | Verify |
|---|---|---|---|
| R66 | Company data excluded; no company mode in E0; policy test denies company context, personal sync of work data and cloud fallback (§6B, §9) | E0 | T |
| R67 | Company pilot is a separate restricted build with §6B evidence (§6B, §8) | Not scheduled; needs employer approval | — |
| R68 | Python + PySide6 tray and overlay; signed Windows installer (§7) | E0 app; E7 installer | M |
| R69 | Hardware assumption; benchmark speech, OCR and model separately; load on demand; never auto-switch to paid cloud; spending disabled (§7) | E1–E2 | B |
| R70 | APK download requirements: HTTPS URL, QR, signing identity, checksum, no debug APK as release, upgrade test, key recovery plan, regional rules (§8) | E3 | M |
| R71 | Pilot release gate evidence list (§8) | E7 | M |
| R72 | Pinned dependencies; PowerShell setup documented (§9) | E0 | R |
| R73 | README.md, docs/STATUS.md, manual Windows test checklist (§9) | E0 | R |

### 2.5 Owner's additional instructions

| Id | Requirement | Where |
|---|---|---|
| U1 | Maintain ARCHITECTURE, IMPLEMENTATION_PLAN, SECURITY, PROGRESS, TEST_REPORT, CHANGELOG | Rule 5 above |
| U2 | Synthetic data | Rule 4; `tests/fixtures/` only |
| U3 | No access to company projects, personal documents, microphone, camera or screen without permission | Rule 4; each such step is listed under "Owner actions" in §7 |
| U4 | No fake functionality; no claims for untested features | Rule 3 |
| U5 | Clean architecture, modularity, separation of concerns, secure coding | `ARCHITECTURE.md` §5; import-scan test |

---

## 3. Missing requirements and proposed resolutions

| # | Gap in the spec | Proposed resolution | Decide by |
|---|---|---|---|
| G1 | Recovery is required but not specified | Recovery code shown once at setup wraps a DEK copy; no support override; losing both Hello and the code loses the data | E1 (owner confirms) |
| G2 | Backup and restore ("restore settings safely", E7) not designed | Encrypted export of settings and reminders, protected by the recovery code; keys never exported in plaintext | E7 |
| G3 | Update mechanism undefined for personal builds | Manual, signature-verified updates; no silent auto-update | E7 |
| G4 | Time zone and DST behaviour for reminders | Keep the original zone; ask on nonexistent or ambiguous local times; re-anchoring needs fresh approval | E0 (my call) |
| G5 | UI language (Tamil interface strings) not specified | English UI first with all strings ready for translation; Tamil UI as a later option | Owner, any time |
| G6 | Activity retention period | 90 days default, adjustable, delete control | E0 (my call) |
| G7 | Single-instance behaviour | Lock file; second launch points to the tray | E0 (my call) |
| G8 | Clock changes (manual change, sleep) | Monotonic + persisted deadlines for approvals; late reminders labelled | E0 (my call) |
| G9 | Windows toast notifications | In-app only in E0; toasts later, with generic text on the lock screen | E1+ |
| G10 | Android independent chat and translation need a model on the phone or a cloud route | Decide at E3: on-device small model (device-dependent) or approved hosted route per request | E3 |
| G11 | Relay hosting (provider, domain, TLS certificate, cost) | Owner selects; Eva never rents or buys anything itself | E5 |
| G12 | Code-signing certificate for the Windows installer (cost) | Owner selects; options documented at E7 | E7 |
| G13 | Distribution scope: personal only, or shared/sold | Determines acceptable model and library licences, privacy notice and signing needs | Owner, before E1 |
| G14 | Owner's country/region | Affects telephony providers, number rules and Android verification enforcement | Owner, before E3 |
| G15 | Accessibility target | WCAG 2.2 AA-equivalent contrast, keyboard and labelling for the desktop app | E0 (my call) |
| G16 | Performance budgets | Targets in `ARCHITECTURE.md` §13; measured and reported | E0 (my call) |

## 4. Technical limitations and risks found

| # | Finding | Impact | Response |
|---|---|---|---|
| L1 | Only Python 3.11.0 is installed; spec asks for 3.12; 3.12 Windows installers no longer receive security fixes | Need a new interpreter | Install Python 3.14 per-user (owner approval; `ARCHITECTURE.md` D1) |
| L2 | Windows 11 **Home**, **Insider Preview** build 28120 | No Windows Sandbox, Group Policy or AppLocker; preview APIs may differ from release Windows | Label all results with the build; E2 isolated test runner via WSL2/container or "untested"; E7 sign-off on a stable release |
| L3 | GPU RTX 2050, 4 GB VRAM; 11.7 GB RAM | Local models limited to roughly 3–4 B parameters at 4-bit; one heavy model at a time | Benchmark in E1/E2; report honestly; no automatic cloud fallback |
| L4 | Small local models are weak in Tamil and Tamil-English mixed speech and text | Quality may disappoint | Measure with a held-out synthetic set; show uncertainty; owner decides on any hosted route |
| L5 | No Android SDK or Android Studio; JDK 21 present but not on PATH | E3 needs installs and a real phone | Owner approves installs at E3 |
| L6 | Google developer verification applies to sideloaded apps on certified devices (regional enforcement from 30 Sep 2026; global from 2027) | APK distribution needs registration | Use the Android Developer Console; a free limited-distribution account covers up to 20 devices |
| L7 | WhatsApp has no official API for personal accounts | Only share/compose intents and deep links | Matches spec: Eva opens the composer, the owner sends |
| L8 | Booking providers need commercial agreements | Real bookings may be unavailable | E6 uses sandboxes; real use only with a provider the owner signs up to |
| L9 | Telephone numbers in some countries need identity documents and local registration | Stage B may be blocked or slow | Confirm country first (G14) |
| L10 | Licences: openWakeWord pretrained models and NLLB-200 are non-commercial; some Piper builds are GPL; some small LLMs have research-only licences | Conflicts if Eva is ever distributed | Prefer permissive components; record every licence (§5); owner decision G13 |
| L11 | Windows Graphics Capture picker from Python needs WinRT window interop | Risky integration | E2 spike first; fallback is Eva's own region selector, single frame |
| L12 | Python cannot guarantee secret zeroing | Residual risk | Documented in `SECURITY.md` R3 |

## 5. Dependencies and hardware

### 5.1 E0 dependencies (installed in `.venv`; exact versions and wheel checks in `dependency-compatibility.md`)

| Package | Purpose | Licence |
|---|---|---|
| Python 3.14 (python.org, per-user) | Runtime | PSF |
| PySide6-Essentials 6.12.1 (Qt 6) | UI, tray, timers | LGPL-3.0 (dynamic linking; relinkable in packaged build) |
| pydantic v2 | Strict validation at boundaries, JSON Schema export | MIT |
| cryptography | AES-GCM, HKDF, HMAC | Apache-2.0 / BSD |
| tzdata | IANA time zones on Windows | Apache-2.0 |
| winrt-runtime and seven winrt-Windows.* packages (E1a) | Windows Hello | MIT |
| pytest, pytest-qt, pytest-socket, hypothesis | Tests | MIT, MIT, MIT, MPL-2.0 |
| ruff, mypy | Lint, types | MIT |
| pip-tools, pip-audit | Hash-pinned locks, vulnerability audit | BSD, Apache-2.0 |
| Mukta Malar, JetBrains Mono fonts | UI type | SIL OFL 1.1 (fallback: Windows system fonts) |

No other runtime dependency was added in E0. Installed runtime versions: Python 3.14.11, PySide6-Essentials 6.12.1 (shiboken6 6.12.1), pydantic 2.14.4 (pydantic-core 2.50.5), cryptography 51.0.1 (cffi 2.1.1, pycparser 3.12), tzdata 2026.6. Dev: pytest 9.2.0, pytest-qt 4.5.0, pytest-socket 0.8.1, hypothesis 6.177.1, ruff 0.17.8, mypy 2.5.0, pip-tools 7.7.0, pip-audit 2.10.1.

### 5.2 Later milestones (candidates, licence-checked before adoption)

| Milestone | Components |
|---|---|
| E1b | sounddevice + numpy; openWakeWord (custom model); Silero VAD; faster-whisper; SpeechBrain ECAPA (weights loaded safely) |
| E2 | llama.cpp bindings + 3–4 B instruct model (GGUF); IndicTrans2; Malay translation model; Tesseract (Tamil); Windows OCR; WSL2 or container for isolated test runs |
| E3 | Android Studio, Android SDK, Gradle; AndroidX Biometric; ZXing or CameraX barcode; generated contract classes |
| E5 | FastAPI, uvicorn, websockets; Tink or libsodium; hosting for the relay |
| E6 | Telephony provider SDK (sandbox); booking-provider sandbox |
| E7 | PyInstaller or Nuitka; installer tool; code-signing; CycloneDX SBOM |

### 5.3 Hardware

| Need | E0 | E1–E2 (local voice and models) | E3+ |
|---|---|---|---|
| Windows | Windows 10/11 x64 | Same; TPM 2.0 for Windows Hello keys (present on this PC) | Same |
| RAM | 4 GB | 12 GB (this PC: 11.7 GB) | — |
| GPU | None | Optional NVIDIA ≥ 4 GB VRAM (this PC: RTX 2050 4 GB); CPU fallback | — |
| Disk | ~0.5 GB | +10–15 GB for models (D: has 62 GB free) | — |
| Microphone | None | Required for voice (owner permission each time it is enabled) | — |
| Android phone | — | — | Real device, Android 11+, biometric hardware |
| Server | — | — | Small VPS or equivalent for the relay (E5) |

## 6. Environment setup (done for E0; repeatable)

What was run, from `D:\Eva Project` (details in `dependency-compatibility.md`):

1. Python 3.14.11 from python.org, installed for this user only (`InstallAllUsers=0 PrependPath=0`), signature checked. Python 3.11 stays the `python` on PATH, and a user `py.ini` keeps bare `py` on 3.11.
2. `scripts\setup.ps1` creates `.venv` with that interpreter and installs from the hash-pinned lock files only (`--require-hashes --only-binary :all:`). Nothing is installed globally.
3. `scripts\lock.ps1` regenerates `requirements\*.lock` with hashes after an `.in` change; `scripts\check_wheels.py` re-checks Python 3.14 wheels first.
4. `scripts\check.ps1 [-SkipAudit] [-RealGui]` runs ruff, format check, mypy (strict), pytest (sockets disabled) and pip-audit; `-RealGui` also runs the GUI tests on the real Windows desktop.

---

## 7. Milestone roadmap

Each milestone ends with its spec evidence, a `TEST_REPORT.md` entry and a stop for owner review.

| Phase | Build | Exit evidence (spec §8) | Owner actions needed |
|---|---|---|---|
| **E0** | Tray app, overlay, typed commands, offline help and sample translations, reminders, deny-by-default policy, approvals, emergency pause, sanitised activity, privacy screen | Decline leaves state unchanged. Approved reminder survives restart and fires once. All §8.3 tests pass | Approve installs (§6); run the manual Windows checklist |
| **E0.1** | Refinement requested by the owner before accepting E0: premium redesign with themes, orb and onboarding; lock and pause enforced in the core; key recovery; visible errors; configurable retention (Q7) with a clock guard; adaptive timers. Details in §11 | All E0 evidence still holds; every brief item built or deferred with a reason; real-desktop GUI pass; scaling matrix; measurements both ways; independent review | Final review of E0.1; manual checklist; push and merge decision |
| **E1** | Windows Hello approvals and unlock, recovery code, manual speech, push-to-talk, wake phrase, double clap, speaker filter, mute, session-lock handling, Private and Lockdown modes, workers | Unrecognised speech cannot act. Mute releases the microphone. No activation executes a command. Recognition test report | Permission to use the microphone for tests; consenting voices for the test set; Windows Hello enrolment |
| **E2** | Local chat model, real translation (en↔ta, then ms), screen explanation, code review and patch proposals, isolated test runner, opt-in chat history, Guest mode | Only selected content is processed. A changed file invalidates an approved patch. Benchmarks recorded | Permission for each screen-capture test; model downloads; choice on any hosted route |
| **E3** | Java Android app, pairing, approval inbox, secure inbox, signed release APK, download panel, device revocation | Install and upgrade on a real phone. Revoked device loses access | Android Studio install; real phone; Developer Console registration; release-key custody |
| **E4** | Messaging and call composers, calendar, recurring reminders, approved OS controls, travel comparisons | Duplicate names prompt selection. Drafts stay unsent. Changed fares reset approval | Contacts permission on the phone for tests (synthetic contacts preferred) |
| **E5** | Relay, private remote session, Eva Share, encrypted delivery | One successful transfer; wrong device, locked PC, sleeping PC, changed file, stale request and interrupted delivery all refused correctly | Choose and pay for relay hosting; create Eva Share with synthetic documents |
| **E6** | Optional telephone gateway, sandbox ticket booking | Unverified calls reveal nothing. Duplicate events and uncertain payments cause no duplicate transactions | Approve number rental (or stay on sandbox); provider sandbox accounts |
| **E7** | Independent security review, privacy controls, signed updates, backup and recovery, installer | Restore settings safely, revoke lost phone, signed updates verified, residual risks documented, pilot release gate | Code-signing certificate; external reviewer; stable Windows test machine |
| P1–P4 | Optional personal modules from spec §6A, after E-series controls pass | Per-module acceptance examples (R65) | Per-module permissions |

## 8. E0 detailed checklist

Status after the E0 build (2026-12-22). Ticked items are implemented and covered by the tests named in `TEST_REPORT.md`. Notes say where the build differs from the line as first written.

### 8.1 Foundation

- [x] git (branch `feature/e0-foundation`); `.gitignore` (venv, data dir, `*.db`, keys, signing material, `.env`); `.gitattributes` (LF)
- [x] Python 3.14 user install; `.venv`; `requirements/*.in` and hash-pinned `*.lock`
- [x] `pyproject.toml`: package `eva` under `src/`, ruff, mypy strict (for all of `eva`, not only `eva.core`), pytest with `--disable-socket` and `filterwarnings=error`, Qt offscreen for GUI tests unless `EVA_GUI_REAL=1`
- [x] `scripts/setup.ps1`, `scripts/check.ps1` (plus `run.ps1`, `lock.ps1`, `check_wheels.py`, `export_contracts.py`, `capture_screenshots.py`)
- [x] Import-boundary tests: `eva.core` imports no Qt, sqlite3, ctypes, pydantic or infra; `src/eva` imports no network modules (QtNetwork included); the UI does not import storage or policy

### 8.2 Core domain and services

- [x] `Clock` port, `SystemClock`, `ManualClock` test double; monotonic deadline helper
- [x] Canonical JSON (RFC 8785 subset; floats rejected; integers within ±(2^53−1)) and SHA-256 digest; cross-check vectors in `contracts/v1/canonical-vectors.json` for the Java client
- [x] `ActionRequest` entity; transition table; illegal transitions raise; compare-and-set versioning
- [x] Action registry: `reminder.create`, `reminder.cancel` offerable; denied catalogue (`cloud.*`, `company.*`, `sync.*`, `file.*`, `screen.*`, `audio.*`, `contacts.*`, `message.*`, `call.*`, `network.*`, `settings.permission.*`)
- [x] Policy engine with the 8 ordered rules (`ARCHITECTURE.md` §6.3; profile now runs before the registry)
- [x] Preview renderer: fixed templates, typed fields only
- [x] `ApprovalService` (approve, deny, cancel, expire). Note: the E0 method `local_demo` is recorded directly; the verifier interface arrives with Windows Hello in E1
- [x] `ExecutionService`: re-run policy, recompute digest, atomic consume, single-transaction local effect
- [x] Expiry sweeper and backwards-clock guard (wall clock and monotonic deadline)
- [x] Startup reconciliation (pending → EXPIRED or CANCELED; AUTHORIZED → FAILED `interrupted`; EXECUTING/UNKNOWN → COMPLETED if the effect exists, else UNKNOWN)
- [x] `ReminderScheduler`: due query, exactly-once occurrence, late and missed labelling, redisplay of undismissed cards
- [x] Emergency pause and resume (stored; survives restart)
- [x] Activity recorder: allow-list sanitiser, HMAC chain, verify routine, delete-history and 90-day retention with a MAC-tagged anchor

### 8.3 Infrastructure

- [x] Data directory resolution (`%LOCALAPPDATA%\Eva`, `EVA_DATA_DIR` override, absolute paths only)
- [x] SQLite connection with pragmas (WAL, FULL sync, foreign keys, secure_delete, trusted_schema off); migration runner with checksums and pre-migration backup
- [x] One store with typed transactions for settings, devices, requests, approvals, reminders, occurrences, activity (instead of separate repository classes)
- [x] DPAPI key protector (ctypes) and in-memory test protector; DEK creation and load
- [x] Field cipher (AES-256-GCM, row-bound AAD, versioned)
- [x] Single-instance lock (stale lock from a crash is taken over)
- [x] Global shortcut (`RegisterHotKey`) opens quick ask, which has Pause everything. Note: no separate pause shortcut
- [x] Allow-list JSON application log (added during E0)

### 8.4 Interpreter

- [x] Grammar: help, reminders (`at`, `in`, `today`, `tomorrow`, `on YYYY-MM-DD`, word times), sample translation, stop, pause everything
- [x] Clarifications: AM/PM, missing time, past time, DST gap (repeated hour uses the first occurrence), empty text ("Tell me what to remind you about…"); more than 366 days ahead is refused with a reason
- [x] Sample translation table (synthetic phrases, English ↔ Tamil), every answer labelled "Sample translation (demo data, not a translator)"
- [x] Property tests (Hypothesis): arbitrary input never crashes and never yields an action unless it matches the grammar

### 8.5 User interface

- [x] Theme tokens and stylesheet; bundled fonts with licence files, system fallback (Nirmala UI, Cascadia Mono)
- [x] Tray icon and menu (Open Eva, Quick ask, Pause everything / Resume, Lock / Unlock, Quit Eva)
- [x] Compact overlay (quick ask); main window with rail (Home, Approvals, Reminders, Activity, Privacy, Settings) and a right panel hidden below 960 px
- [x] Presence mark with all E0 states, text labels and reduced-motion handling (follows Windows unless set in Settings)
- [x] Approval window (paper surface, Deny focused, 1 s arm delay, countdown, expiry state, demo label)
- [x] Reminder cards; missed reminders shown at startup and listed as "Missed while Eva was closed"
- [x] "What Eva can use" strip with real states; Privacy screen; Settings with "Android release unavailable"
- [x] Chat renders plain text only
- [x] Accessible names (tested), focus ring, high-contrast mode (system colours; tested), Tamil font coverage (tested). Pending manual: tab order walk-through and Tamil shaping by eye (`docs/manual-test-checklist-windows.md`)

### 8.6 Required tests (spec §9 plus security)

- [x] Denial leaves the reminders table unchanged
- [x] Cancellation (by owner, by emergency pause) prevents execution
- [x] Expiry prevents execution, including after a backwards clock change
- [x] Duplicate approval of the same request is rejected; retry of execution is idempotent
- [x] Changed parameters invalidate the approval (digest mismatch)
- [x] Unrecognised commands produce help and no request
- [x] Persistence: approved reminder survives restart
- [x] Exactly one occurrence per reminder across restarts and repeated scheduler ticks
- [x] Missed reminders are reported once on restart
- [x] "approved" typed in chat changes nothing
- [x] Policy denies company context, personal sync of work data and cloud fallback; company mode cannot be enabled
- [x] No network: sockets disabled in tests; import scan passes; the running app owned no TCP/UDP endpoints
- [x] A synthetic marker in reminder text never appears in the activity log, the app log or raw database bytes (DB, WAL, keys, logs)
- [x] Activity chain verifies; editing a row breaks verification
- [x] Crash between approval and effect leaves a consistent state (subprocess `os._exit` inside the execution transaction)
- [x] GUI tests: overlay, approval window focus and arm delay, pause cancels pending approval, plus 30+ more on offscreen and the real Windows platform

### 8.7 Documentation and report

- [x] `README.md` with PowerShell setup and run steps
- [x] `docs/STATUS.md` snapshot; `docs/manual-test-checklist-windows.md`
- [x] `PROGRESS.md`, `TEST_REPORT.md` (real command output), `CHANGELOG.md`, architecture and security docs updated
- [x] Stop at E0 and wait for permission

## 9. Definition of done (any milestone)

1. All automated tests pass; the exact output is in `TEST_REPORT.md`.
2. Manual checks are run by the owner or marked "pending manual verification".
3. Lint, type checks and `pip-audit` are clean, or exceptions are written down with reasons.
4. No requirement of the milestone is silently dropped: each is done, or deferred with an id and a destination.
5. Fixture and demo behaviour is labelled in the UI and the docs.
6. Docs updated; changelog entry written.

## 10. Decisions needed from the owner

| # | Decision | Needed before | Recommendation |
|---|---|---|---|
| Q1 | Approve this plan and E0 start, including: Python 3.14 per-user install (instead of 3.12), `git init`, a project virtual environment with the §5.1 packages from PyPI, and the two OFL fonts | E0 | **Approved 2026-12-21** (E0 only) |
| Q2 | Personal use only, or will Eva be shared or sold? (licences, privacy notice, signing) | E1 | **Decided 2026-12-22**: personal use at first, with an architecture that supports commercial distribution later. Components stay permissive or LGPL (PySide6 under LGPL-3.0, fonts under OFL); a privacy notice and code signing become required before Eva is shared |
| Q3 | Country/region for telephony and Android distribution | E3 | **Decided 2026-12-22**: India is the initial region, with configurable international support (time zone, date and number formats and phone-number rules must not be hard-coded to India). Telephone integration stays deferred |
| Q4 | Visual direction | E0 UI work | **Redirected by the owner's E0.1 brief** (premium dark and light themes, violet and cyan accents, animated orb). Built in E0.1; screenshots in `docs/screenshots/e0.1/` for the owner's review |
| Q7 | Retention for reminder and request rows | E1 | **Decided; defaults accepted 2026-12-22**, subject to the clock-boundary correction made in E0.2: finished reminders 30 days, canceled 7, expired and rejected requests 7, completed requests 30, activity 90, chat for the session only; active reminders kept; each adjustable |
| Q5 | Recovery design (recovery code; data lost if both Hello and code are lost) | E1 | **Decided 2026-12-22**: an offline recovery code, with secure regeneration and revocation of the old code. No cloud escrow: losing both Windows Hello and the code means the encrypted data cannot be recovered. Built in E1, not before |
| Q6 | Relay hosting and code-signing purchases | E5, E7 | **Decided 2026-12-22**: no hosting or signing purchases now. Asked again at E5 and E7 |
| Q8 | While paused, should a reminder that comes due wait until Resume, or show as now? | E1 | **Decided 2026-12-22**: keep tracking due reminders during a pause, hide private content, and hold the detailed notification until Resume. This is how Eva behaves; E0.2 pinned it with `test_reminder_due_while_paused_shows_details_after_resume` |

## 11. E0.1 refinement (owner brief of 2026-12-22)

The owner kept the E0 branch unmerged and asked for E0.1 before accepting E0. Plan: `docs/superpowers/plans/2026-12-22-e0.1-refinement.md`. Every E0 control was kept.

| Brief item | Built | Evidence or note |
|---|---|---|
| 1 Design system | Central tokens (colour, type scale, spacing, radii) in `desktop/ui/tokens.py`; `theme.py` builds the style sheet and palette from them; reusable widgets in `widgets.py`; painter-drawn icons (`icons.py`); Fusion as the base style so Eva's look is the same everywhere | `gui/test_design_system.py` |
| 2 Themes | Premium Dark (the briefed palette), Premium Light, Match Windows; runtime switching; text-safe accent variants where the briefed colour fails WCAG AA for small text (`#A78BFA` beside `#8B5CF6`); high contrast restores system colours | Contrast tests for every text token |
| 3 Identity | New logo and app icon; animated orb (layered radial light, kolam line kept from E0); 8 states plus 3 future voice states unreachable in this build; animation stops when hidden, minimised or motion is off | `gui/test_design_system.py` |
| 4 Layout | Collapsible sidebar, top bar (title, orb state, On this PC, No network, theme menu, Pause everything, Lock), greeting, bubbles, real-feature suggestions, floating multiline composer with clear button and shortcut hint, empty states | `gui/test_redesign.py`; screenshots |
| 5 Quick ask | Floating window, small orb, fade, drag with remembered position, Esc, optional always on top, Tab order | `gui/test_redesign.py` |
| 6 Approval window | Action, exact details, target, source, countdown, verification method ("Demo confirmation"), icons; Deny focused; arm delay, single use, expiry and digest binding unchanged; the target row is part of the bound preview; close or Esc cancels and the window says so | `test_approvals.py`, `gui/test_desktop.py`, `gui/test_redesign.py` |
| 7 Every screen | Home, chat, approval, reminders, activity, privacy, settings, reminder card, quick ask, paused, locked, narrow; hover, focus rings, tooltips, empty and error states; Tamil rendering; scaling matrix | `screenshots/e0.1/`; `scaling/results.json`. No loading spinner: every request completes within one frame, so a spinner would be fake |
| 8 UX | Welcome tour, theme choice, optional display name (encrypted, refused while locked), custom shortcut, reduced motion, text size, privacy explanations, delete controls with confirmation (typed for delete-all), actionable error and recovery messages | `gui/test_redesign.py`, `test_settings_private.py` |
| 9 Security | Lock and pause in the core and policy engine; lock persisted; reminder text masked while locked or paused; L10 and L12 fixed; L11 by the clock guard; L4 withdrawn (it was wrong); key check value | `test_lock_and_privacy.py`, `test_security_infra.py`, `gui/test_app.py` |
| 10 Retention (Q7) | Five categories with the briefed defaults, adjustable; preview; activity trimmed by prefix with a MAC-tagged anchor so Verify still passes; clock guard | `test_retention.py` |
| 11 Performance | 1 s tick only while needed; orb stops when not visible; cached shadows instead of a graphics effect; stray start-up windows removed. Measured both ways (`TEST_REPORT.md`) | `measure.ps1` |
| 12 Review and tests | Separate reviewer agent on the whole E0.1 range; a regression test for each fix | `TEST_REPORT.md` |

Decisions taken during E0.1 that the owner should check are listed as rulings in the final E0.1 report and in `STATUS.md` (limitations L8, L11, L13 to L15).

## 12. E0.2 refinement (owner brief of 2026-12-22, after an outside review of `bc79e75`)

Plan: `docs/superpowers/plans/2026-12-22-e0.2-refinement.md`. Each finding was checked against the code before anything changed.

| Finding | Verdict | Root cause | Correction | Evidence |
|---|---|---|---|---|
| 1 Conversation reset | Verified | "New conversation" only cleared the messages on screen; the unfinished request and the session id lived on in the core, which had no way to start a conversation | `EvaCore` starts a conversation: new session id, unfinished request forgotten, composer and quick ask emptied. A request already waiting for approval stays open in its own window | `test_application.py`, `gui/test_redesign.py` |
| 2 Deletion reliability | Verified | Deletion was a chain of independent calls with no report: a failure part-way left some data behind and the page said nothing | **Clear personal data** runs named steps, retries each, then verifies nothing remains, and reports exactly what failed. **Factory reset** is separate: it closes Eva, then removes Eva's own files, and says so if any stay | `test_deletion.py`, `gui/test_app.py` |
| 3 Clock boundary | Verified | The code held clean-up only after *more* than 7 days, and the documents disagreed with each other | Exactly 7 days now holds, in code and documents | `test_retention.py` (7 days, one second less, one second more) |
| 4 Privacy of open surfaces | Partly verified | Masking covered stored data, not text that existed only in a widget. Tray notices, reminder cards and approval windows were already safe | Unsent text is hidden on pause and lock, returns afterwards, and is gone after a clear; every open surface is emptied by a clear | `gui/test_redesign.py` |
| 5 Status in words, small screens | Verified | The narrowest top bar hid the status words, and fixed minimum sizes were larger than 1366x768 at 175 % and 200 % | Status words, Pause and Lock never leave the bar; the smallest window is 480x296; dialogs, welcome, lock page and approval details scroll | `gui/test_redesign.py`, `screenshots/e0.2/scaling/results.json` |
| 6 Visual polish | Accepted as a request | n/a | Kolam identity, deeper orb, dated greeting, starter suggestions, command list in the help reply, approval window that leads with what and when, expiry bar, empty states | `gui/test_polish.py`, `screenshots/e0.2/` |
| 7 Decisions | Recorded | n/a | Q2, Q3, Q5, Q6, Q7 and Q8 in §10 | This document |
| 8 Independent review | A fresh reviewer agent read all of `src/eva`, E0 code included | n/a | 1 critical, 8 important and 8 of 17 minor findings fixed; the rest are in `STATUS.md` | `TEST_REPORT.md` |

## 13. Final correction pass (owner brief of 2026-12-22, after an outside review of `b7b3802`)

Scope: corrections only, no new milestone. Each finding was checked against the code first, and each fix has a test that failed before it.

| Finding | Verdict | Root cause | Correction | Evidence |
|---|---|---|---|---|
| 1 Factory reset ownership | Verified and reproduced: a second Eva started during and right after the removal | The lock was released before the files were removed, the log opened before the lock was taken, the request was a stored flag, and a failing shutdown step skipped the reset without a word | Lock first, release last; the request is the event loop's exit code; every shutdown step runs; `reset.py` never touches the lock file | `gui/test_reset_ownership.py`: concurrent start, killed reset at three stages, locked file, partial failure, lost exit, restart |
| 2 Minor issues (M1, M10 to M16) | Verified | See `STATUS.md` | All fixed | `gui/test_drafts.py`, `gui/test_small_windows.py`, `gui/test_surfaces.py`, `test_deletion.py` |
| Found on the way: the global shortcut never worked | Eva's own finding | Qt hands the message over as a pointer object that is always false in a truth test; the old test used a plain number | Compared as a number; tested with real Windows messages sent to Eva's own window | `gui/test_app.py::test_eva_acts_on_real_windows_messages` |
| 3 Independent review | A fresh reviewer checked all critical and important findings of both earlier reviews by undoing each fix, then this pass | n/a | 2 important and 5 minor findings, all fixed and re-checked by the same reviewer, who then called the branch ready to merge. The re-check found 3 more minor points: 2 fixed, 1 listed (L19) | `TEST_REPORT.md` |

## 14. E1a: identity (owner brief of 2026-12-22)

Tasks and decisions: `superpowers/plans/2026-12-22-e1-proposal.md`. What was built, against the owner's fifteen additional requirements:

| # | Requirement | Where |
|---|---|---|
| 1 | Windows Hello through supported Windows APIs | `infra/windows/hello.py` (`KeyCredentialManager`) |
| 2, 3 | Compatibility check first; real prompts only with the owner | A1, `dependency-compatibility.md`. No automated test can show a prompt |
| 4 | No password, PIN or biometric data | Windows draws the prompt; Eva gets a status and a signature |
| 5 | Lock with Windows | `infra/windows/session.py` |
| 6 | Repeated recovery attempts | `AttemptLimiter` in `infra/security/recovery.py` |
| 7 | End of the activity history | End mark in `core/services/activity.py` |
| 8, 9 | Approvals expire while a prompt is open; changed, canceled or revoked ones are refused | `core/services/identity.py`, `approvals.py`, `execution.py`; `gui/test_owner_flows.py` |
| 10 | E0 functions, look, speed and tests kept | Every E0 test still runs, on demo folders. Tests changed where the demo wording or a method's signature changed |
| 11 | Interfaces for set-up, recovery and security settings | `identity_dialogs.py`, `pages/lock.py`, `pages/privacy.py` |
| 12 | Synthetic data only | Folders in temporary directories; the E0 folder in `tests/fixtures/` was made with the released E0 code |
| 13 | Independent review and re-review | `TEST_REPORT.md`: 26 findings fixed and re-checked, 4 minor points recorded; verdict "ready" |
| 14, 15 | Dependencies, licences, limits; approved packages only | §5.1, `dependency-compatibility.md`, `SECURITY.md` §15 |

Changes from the plan, and why:

- The recovery screens are dialogs (`identity_dialogs.py`), not a page: they must also work before the main window exists.
- A factory reset takes Windows Hello only, not the recovery code directly. With the code, set up Windows Hello again first; without either, use a fresh start.
- Eva does not ask Windows at start whether the session is locked. A folder with an owner always starts locked, and one without shows nothing private.
- `approvals` had to be rebuilt after all, to tie a signature to its method. Its rows are copied unchanged.

**Restricted setup mode (owner's decision of 2026-12-23).** Checked against the code; what was missing was added, test first:

| Requirement | Before | Now |
|---|---|---|
| Before set-up: set-up in reach; Pause, Stop and Deny; no approvals or private data; no demo in a normal folder | Held | Unchanged |
| Before set-up: a Windows lock cancels challenges | A set-up whose prompt was open still finished | Each set-up is an attempt that locks, pauses and closing end |
| Before set-up: nothing typed or open stays | Conversation and drafts went; quick ask, an unsaved name, open questions and a code half typed at start-up stayed | All go, and Home shows |
| With an owner: always lock with Windows | Held, but if Windows refused once to report its lock screen Eva did not ask again | Asks every 30 seconds; since 2026-12-24 Eva also stays locked meanwhile (next table) |
| With an owner: no unlock by Windows, by a restart, or by old answers; recovery only when Windows Hello is gone | Held | Unchanged; more tests |
| Any lock with a question open | The question stayed and blocked the way to unlock | Answered with Cancel |

Lock and Lockdown stay available before set-up (decision E1a-2) and say what ends them.

**When Windows won't report its lock screen (owner's brief of 2026-12-24).** Before, Eva asked again every 30 seconds but stayed open, so a Windows lock could pass unnoticed. Now, test first:

| Requirement | How |
|---|---|
| Restrict access at once; no protected operations | `EvaCore.set_watched(False)`: the core counts as locked, in memory, whatever is saved |
| Cancel approvals and challenges | The same path as a Windows lock |
| Pause, Stop and Deny stay | The core accepts them at any time. Pause has its button; Stop and Deny have nothing left to end at a lock, so none is shown |
| A clear warning | Lock page (`pages/lock.py`) and the recovery window (`identity_dialogs.py`) |
| Keep asking | Every 30 seconds (`app.py`) |
| Never open by itself; fresh authentication | With an owner the lock stays after Windows agrees; old answers do nothing, and a set-up begun meanwhile opens nothing |
| No permanent lock-out | Set-up and recovery work meanwhile; the refusal is not saved |
| Start-up, enrolment, recovery, normal use | `test_session_watch.py`, `gui/test_session_watch.py`, `gui/test_hello_adapter.py` |

---

## 15. E1b and E2: new look, voice and local AI (owner brief of 2026-12-28)

Design and module map: `superpowers/plans/2026-12-28-e1b-e2-build.md`. Built on `Vallidev` only. What works and what waits: `STATUS.md`. Models to approve: `DEPENDENCY_REQUEST.md`.
