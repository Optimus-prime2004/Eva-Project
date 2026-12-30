# EVA — System Architecture

| | |
|---|---|
| Status | Approved by the owner for E0 on 2026-12-21. **E0 (with E0.1, E0.2 and the correction pass) is merged into `main`; E1a is implemented on `Vallidev`** and awaits owner review. Sections describing E1b and later are still design. |
| Date | 2026-12-21, updated 2026-12-23 for E1a (§5.1, §6.4, §6.7, §6.8, §8, §9) |
| Source of truth | `Eva-Standalone-Plan.md` v1.1 (the "spec"). Where this document and the spec disagree, the spec wins until the owner approves the change. Every deviation is listed in §14. |
| Companion documents | `SECURITY.md` (threat model, permissions, crypto), `IMPLEMENTATION_PLAN.md` (requirements, milestones, checklists), `PROGRESS.md`, `TEST_REPORT.md`, `../CHANGELOG.md` |

---

## 1. What Eva is, in one paragraph

Eva is a private assistant for **one owner per installation**. It runs on a Windows PC first, then a paired Java Android phone. It chats, translates, sets reminders, explains selected screen content and code, and later can fetch an approved document from the PC to the phone while the owner is away. Its defining property is that **the model never holds authority**: the model can only *propose* typed actions, a separate deterministic policy service decides whether an action may be offered, and only a fresh, device-verified owner approval bound to the exact action content can make it run. Wake words, claps, voices, caller IDs and model text grant zero permissions. Eva is independent of Kris and Soteria: no shared code, data, keys or services.

"Production-quality and scalable" is interpreted here as: modular and extensible (new capabilities plug in as action types and adapters without touching the policy core), testable, observable without leaking content, and with a relay that can serve many paired devices of one owner. It is **not** a multi-tenant service; the spec fixes one owner per installation.

---

## 2. System context

```
                         ┌───────────────────── Owner ─────────────────────┐
                         │ keyboard, mouse, (E1) voice/clap, (E3) phone    │
                         └───────┬───────────────────────────────┬─────────┘
                                 │                               │
                  ┌──────────────▼──────────────┐   ┌────────────▼─────────────┐
                  │  Eva Desktop (Windows)      │   │  Eva Android (Java, E3)   │
                  │  UI + policy + storage      │   │  approvals inbox, chat,   │
                  │  + sandboxed workers (E2)   │   │  translate, reminders,    │
                  └───┬──────────────┬──────────┘   │  secure inbox             │
                      │ outbound only│              └────────────┬──────────────┘
                      │ TLS 1.3 + E2E│ (E5)                      │ TLS 1.3 + E2E
                      ▼              │                           ▼
                  ┌──────────────────┴───────────────────────────────────┐
                  │  Eva Relay (FastAPI, E5) — routes ciphertext only    │
                  │  no PC ports exposed, short-lived encrypted buffers  │
                  └──────────────────────────┬───────────────────────────┘
                                             │ verified webhooks (E6, optional)
                                  ┌──────────▼───────────┐
                                  │ Telephony provider    │  generic greeting only
                                  └───────────────────────┘

  Optional, never automatic, each disclosure previewed and approved:
  hosted model APIs (E2+), booking-provider sandboxes (E6), weather/news (P-phases)
```

The Windows app is fully usable with no relay, no phone and no network (spec §7).

---

## 3. Architectural decisions

### 3.1 Process model: three approaches considered

| | A. Single process | B. Trusted app + untrusted workers (**recommended**) | C. Background core service + UI client |
|---|---|---|---|
| Shape | Everything in the PySide6 process | UI, policy, approvals, storage and executors in one trusted process. Model inference, OCR, document parsing and speech run in separate worker processes started on demand | A long-running per-user core process (policy, storage, broker) and a separate UI process talking over an authenticated named pipe |
| Isolation of untrusted content | None: a parser or model bug runs with access to keys and the database | Workers never see the database, keys or approval APIs. They receive one input and return one schema-validated result | Same as B for workers, plus UI crash isolation |
| Complexity | Lowest | Moderate, added only from E1/E2 when workers appear | Highest: IPC authentication, service lifecycle, two processes to keep in sync |
| Fits spec | E0 only | Matches spec §7 "narrow authenticated local IPC boundary if separated" | Only needed if the UI must be closable while the file broker runs (E5) |

**Recommendation: B.** The untrusted part of Eva is not the UI, it is the model and anything that reads outside content (screens, documents, audio). B puts the boundary exactly there. E0 has no workers (no model, no OCR, no audio) so E0 is a single process, but the core already talks to interpreters, OCR and speech through ports, so moving them into workers in E1/E2 changes adapters, not the core. If E5 shows the broker must outlive the UI window, we step up to C then; the core layers do not change.

### 3.2 Key technology decisions

| Area | Decision | Why |
|---|---|---|
| Language/runtime | **Python 3.14** (spec says 3.12, see §14 D1) | 3.12 now receives security fixes as source-only releases; python.org no longer ships Windows installers for it. 3.14 is in its bugfix phase with Windows installers, and PySide6 supports it |
| Desktop UI | PySide6-Essentials 6.12 (Qt 6, LGPL-3.0): QtCore, QtGui and QtWidgets only, QSS theme, tray + compact overlay | Spec §7. Widgets give native accessibility and keyboard behaviour; QML is not needed. The Essentials wheel leaves out add-on modules E0 must not use (WebEngine, Multimedia and others); QtNetwork is in the wheel but forbidden by the import test |
| Logging | stdlib `logging` with an allow-list JSON formatter (`infra/logging_setup.py`): event names and field values must match fixed patterns or are dropped or redacted; exceptions are reduced to type and `file:function:line` | Spec §4: logs never carry personal text |
| Domain modelling | Plain frozen dataclasses in the core; **pydantic v2 (strict)** only at trust boundaries (contracts, worker I/O, settings import) | Core stays dependency-free and fast to test; strict validation where untrusted data enters |
| Storage | SQLite (stdlib `sqlite3`), WAL, versioned SQL migrations, repository classes, no ORM | Spec §7. Explicit SQL keeps atomic approval consumption obvious and reviewable |
| Encryption at rest | AES-256-GCM field encryption (`cryptography`) with a data key wrapped by Windows DPAPI (current user) | Spec "OS-protected keys, encrypted sensitive records". SQLCipher builds are fragile on Windows; field-level encryption with authenticated row binding is simpler to verify |
| Contracts | Versioned JSON Schema (draft 2020-12) in `contracts/v1/`, generated from the pydantic models and checked in; Java classes generated from the same files in E3 | Spec §7 "shared versioned request schemas across Python and Java" |
| Content digest | SHA-256 over **canonical JSON** (RFC 8785 subset). Floats are forbidden in contracts; money is integer minor units + ISO 4217 code | Digests must be byte-identical in Python and Java |
| E0 command understanding | Deterministic rule-based interpreter, no model | Spec §9 E0 prompt; ambiguity becomes a clarification question, never a guess |
| Approval verification | E1a: Windows Hello `KeyCredential` signature (a labelled click only in demo folders). E3: Android Keystore key + `BiometricPrompt` | Spec §4 "device-bound user-verified approval" |
| Time | Injectable `Clock` port; UTC storage + IANA zone name; `tzdata` package bundled | Spec §9 "make the clock injectable"; Windows has no system IANA database |
| Tests | pytest, pytest-qt (offscreen), Hypothesis for parser/state machine properties, pytest-socket to forbid network | Spec §9 |
| Dependency pinning | `pip-tools` lock files with `--generate-hashes`, installs with `--require-hashes` | Spec §9 "keep dependencies pinned"; hash pinning resists tampered packages |
| Android | Native Java, XML layouts, AndroidX, Keystore, BiometricPrompt (E3) | Spec §7 |
| Relay | FastAPI + uvicorn over TLS, WebSockets, outbound connections only (E5) | Spec §7 |

---

## 4. Desktop process model (approach B)

```
┌──────────────────────── Eva.exe  (trusted, per-user, single instance) ───────────────────────┐
│                                                                                              │
│  Presentation (PySide6)        Application services              Infrastructure adapters     │
│  ─────────────────────         ────────────────────              ───────────────────────     │
│  Tray, overlay, main window ─► CommandService ─► Interpreter port ─► RuleInterpreter (E0)    │
│  Approval window (trusted) ◄── ApprovalService ◄─ Verifier port   ─► LocalDemo (E0) /        │
│  Reminder cards                ExecutionService                       WindowsHello (E1a)     │
│  Activity, Privacy             ReminderScheduler ◄─ Clock port                               │
│                                PolicyService (pure)                   SQLite repositories    │
│                                ActivityRecorder ─► Repositories ───► Field cipher ─► DPAPI   │
│                                                                                              │
│                               ┌───────────── Worker gateway (E1+) ─────────────┐             │
│                               │ spawns worker, sends one request, validates    │             │
│                               │ one response against schema, enforces timeout  │             │
│                               └───────┬────────────────────────────────────────┘             │
└───────────────────────────────────────┼──────────────────────────────────────────────────────┘
                                        │ stdin/stdout, length-prefixed JSON, no other channel
             ┌──────────────────────────▼───────────────────────────┐
             │ eva-worker.exe  (untrusted content, E1/E2)           │
             │ model inference | OCR | doc parsing | STT/TTS        │
             │ no DB, no keys, no approval API, Job Object limits,  │
             │ outbound network blocked by firewall rule (packaged) │
             └──────────────────────────────────────────────────────┘
```

Rules:

- **Single instance.** A `QLockFile` in the data directory prevents two Eva processes racing on reminders or approvals. A second launch shows "Eva is already running. Look for it in the system tray." for 5 s and exits with code 1 without opening the data. A lock left by a crashed or killed Eva is taken over (Qt checks the owning process id), which a test and a real kill-and-relaunch both confirmed. No local IPC server is opened for this (it would be an extra attack surface), so the second launch cannot raise the first window. When nothing shows that an Eva on this PC holds the lock (an empty file, a lock from another PC name), Eva does not start, explains which file to delete, and never deletes it itself.
- **The lock comes first and goes last.** `run_app` takes it before it opens the log or the database, and a refused second Eva touches nothing in the folder. A factory reset is requested by the event loop's exit code (`RESET_EXIT`), so it is not stored anywhere and can't run at a later quit. The files are removed after the database and log are closed and before the lock is released; the notice shows after the release, because it tells the owner to start Eva again. `reset.py` never touches `eva.lock`; its holder removes it by unlocking.
- **No listening sockets, ever, on the desktop.** Remote features (E5) use an outbound connection to the relay.
- **Workers are stateless and disposable.** One request per process lifetime where practical; killed on timeout, cancel, lock or emergency pause.
- **Windows session lock** (`WTSRegisterSessionNotification`, E1): hides private content, stops capture and audio output, cancels pending local approvals. The E5 file broker may keep serving strictly approved remote requests while the owner remains signed in and the PC is locked (spec §3).

---

## 5. Layers and dependency rule (clean architecture)

```
        ┌───────────────────────────────────────────┐
        │ desktop/ui  (PySide6 views + view-models)  │   depends on ↓
        ├───────────────────────────────────────────┤
        │ core application services (use cases)      │   depends on ↓
        ├───────────────────────────────────────────┤
        │ core domain (entities, state machine,      │   depends on nothing
        │ policy rules, preview templates, errors)   │
        └───────────────────────────────────────────┘
             ▲ ports (interfaces) defined in core
             │ implemented by
        ┌────┴──────────────────────────────────────┐
        │ infra (SQLite, DPAPI, Windows APIs,        │
        │ workers, relay client)                     │
        └───────────────────────────────────────────┘
  app.py (composition root) is the only module that knows every concrete class.
```

- `eva.core` imports no Qt, no `sqlite3`, no `ctypes`, no network module. A test enforces this with an import scan.
- Everything that touches the OS sits behind a port: `Clock`, `RequestRepository`, `ReminderRepository`, `ActivityRepository`, `SettingsRepository`, `KeyProtector`, `ApprovalVerifier`, `Notifier`, `Interpreter`, and later `SpeechToText`, `WakeDetector`, `OcrEngine`, `ScreenCapture`, `ChatModel`, `Translator`, `RelayClient`.
- Every port has a **fixture adapter** for tests and offline demos. Fixture adapters are labelled in the UI wherever they are user-visible ("Sample translation: demo data, not a translator").

### 5.1 Source layout

The spec's folder list (§7) is kept, namespaced under one Python package to avoid generic top-level names like `core`:

```
D:\Eva Project\
├─ Eva-Standalone-Plan.md        spec, never modified by the build
├─ README.md                     setup and run
├─ CHANGELOG.md
├─ pyproject.toml                package metadata and tool config (ruff, mypy strict, pytest)
├─ requirements/                 *.in sources and hash-pinned *.lock files
├─ contracts/v1/                 JSON Schemas + canonical-vectors.json, shared with Java (E3)
├─ src/eva/
│  ├─ core/                      pure: no Qt, sqlite3, ctypes, pydantic or network imports
│  │  ├─ domain/                 models (entities, value objects), states (lifecycle table)
│  │  ├─ policy/                 engine (ordered rules), registry, reminder rules, preview
│  │  ├─ audit/                  allow-listed activity events, HMAC chain, verification
│  │  ├─ assistant/              rule interpreter, time parser, sample phrases, conversation
│  │  ├─ services/               identity (E1a), approvals, execution + executors, scheduler,
│  │  │                          activity, settings, controls (pause, lock, Private, Lockdown),
│  │  │                          retention (E0.1)
│  │  ├─ application.py          EvaCore: the one facade the desktop layer talks to
│  │  ├─ capabilities.py         what this build can use, with real states
│  │  ├─ ports.py                Store / Tx interfaces implemented by infra
│  │  └─ clock.py, ids.py, canonical.py, timeutil.py
│  ├─ contracts/v1.py            strict pydantic models; source of contracts/v1/*.schema.json
│  ├─ infra/
│  │  ├─ storage/                SQLite store, migrator, migrations/0001_initial.sql,
│  │  │                          0002_private_settings.sql (E0.1), 0003_identity.sql (E1a),
│  │  │                          reset (factory reset, E0.2), fresh_start (E1a)
│  │  ├─ security/               DPAPI protector, key ring (DEK + HKDF subkeys), field cipher,
│  │  │                          recovery (code, key change, attempt limit; E1a)
│  │  ├─ windows/                global shortcut (RegisterHotKey), animation/contrast/time zone,
│  │  │                          hello (Windows Hello), session (lock, sleep, user switch; E1a)
│  │  ├─ paths.py                data folder layout
│  │  ├─ files.py                file removal with retries (E0.2)
│  │  └─ logging_setup.py        allow-list JSON log
│  ├─ desktop/ui/                controller, main window, sidebar, top bar, pages/ (home,
│  │                             reminders, activity, privacy, settings, lock, layout), approval
│  │                             window, overlay (quick ask), reminder card, onboarding,
│  │                             dialogs, identity_dialogs (set-up, recovery; E1a), tray; design system: tokens, theme, icons, orb,
│  │                             brand (logo, app icon), widgets, fonts;
│  │                             assets/fonts/ (Mukta Malar, JetBrains Mono, OFL licences)
│  ├─ app.py                     composition root (the only module that knows every class)
│  └─ __main__.py                python -m eva [--minimized] [--demo]
├─ tests/{unit,integration,gui}  plus helpers.py, owner.py (stand-in for Windows Hello)
├─ scripts/                      setup, run, check, lock, export_contracts, capture_screenshots,
│                                measure (E0.1), measure_core (E1b), get_speech (E1b)
├─ benchmarks/                   command and speech benchmarks, with their results
└─ docs/                         these documents, screenshots/ (e0 to e0.2, e1a), manual Windows checklist
```

Folders for later milestones (`desktop/audio`, `desktop/capture`, `workers/`, `gateway/`, `android/`) are created by the milestone that needs them, not ahead of time.

---

## 6. Core domain

### 6.1 Action request lifecycle

Spec §7: *Draft → clarification if needed → preview → pending approval → authorized → executing → completed, failed or unknown. Denied, canceled and expired requests cannot execute.*

```
           ┌──────────┐ ambiguous ┌───────────────┐
 propose ─►│  DRAFT   ├──────────►│ CLARIFICATION │──answer──┐
           └────┬─────┘           └──────┬────────┘          │
                │ policy: offerable      │ abandoned          ▼
                ▼                        ▼                 (back to DRAFT)
           ┌──────────┐             CANCELED
           │ PREVIEW  │  (immutable preview rendered from fields; digest fixed)
           └────┬─────┘
                ▼
     ┌─────────────────────┐  deny        ┌────────┐
     │  PENDING_APPROVAL   ├─────────────►│ DENIED │
     │  expires_at fixed   ├──timeout────►│EXPIRED │
     │                     ├──cancel/────►│CANCELED│  (stop, pause, lock, revoke)
     └─────────┬───────────┘   pause      └────────┘
               │ verified approval (digest + request id + device + unexpired)
               ▼
         ┌────────────┐  recheck fails at execution  ┌────────┐
         │ AUTHORIZED ├─────────────────────────────►│ FAILED │
         └─────┬──────┘                              └────────┘
               │ approval atomically consumed
               ▼
         ┌────────────┐ ──ok──► COMPLETED
         │ EXECUTING  │ ──err─► FAILED
         └────────────┘ ──crash/timeout with unknown external result──► UNKNOWN ─► reconciliation
```

- Transitions live in one table; any other transition raises `IllegalTransition`. Every transition increments `state_version` and is written with a compare-and-set (`WHERE id=? AND state_version=?`).
- **Local-only effects** (E0 reminders) run in one SQLite transaction: consume approval + write effect + mark COMPLETED + append activity. A crash leaves either nothing or everything, so UNKNOWN cannot occur for them.
- **External effects** (E4+: opening a composer, a transfer, a booking) record EXECUTING before the side effect. A crash leaves EXECUTING, which startup reconciliation turns into UNKNOWN and checks against the external system before anything is retried. Paid or external actions are **never** retried blindly (spec §5, §6A).

### 6.2 Action proposal contract (v1)

Fields required by spec §7, plus what binding needs:

| Field | Type | Set by | Notes |
|---|---|---|---|
| `request_id` | 128-bit random, base32 | core | single use |
| `session_id` | random | core | from the authenticated session, never from chat |
| `origin` | enum: `local_ui`, `local_voice`(E1), `paired_device`(E3), `remote_call`(E5/E6) | core | origin rules in policy |
| `device_id` | id of the authenticated initiating device | core | |
| `action_type` / `action_version` | e.g. `reminder.create` / `1` | interpreter proposes, registry validates | unknown → deny |
| `params` | object, strict per-type schema | interpreter proposes | no floats; unknown keys rejected |
| `resource_version` | etag/digest of any resource read (file hash, contact version) | core | null for reminders |
| `destination` | typed target (this PC, paired phone id, …) | policy resolves | never free text |
| `disclosure` | list of data classes leaving the device, with recipient | policy computes | E0: always empty |
| `cost` | integer minor units + currency, or `none` | policy computes | E0: always none; spending disabled |
| `content_digest` | SHA-256 of canonical JSON of all fields above | core | approval binds to this |
| `created_at` / `expires_at` | UTC instants | core | default expiry: 120 s local, 60 s remote |
| `state`, `state_version` | lifecycle | core | |

**Owner identity is derived from authentication, never from content.** There is no `owner_id` field a model or caller can set.

### 6.3 Policy service (deny by default)

A pure function: `evaluate(proposal, context) → Deny(reason) | Clarify(question) | Offer(preview)`. There is **no Allow outcome** for actions. Answering a question inside the conversation is not an action and never touches the policy.

Evaluation order (first failing rule wins):

1. **Origin and session.** E0 accepts only `local_ui` from the interactive Windows session. Every remote origin is denied until its milestone ships.
2. **Global state.** Emergency pause, lockdown or a locked Windows session → deny. Modes can only *remove* allowed action types (spec §6A).
3. **Deployment profile.** Personal profile: any company-context marker, work data class, sync of work data, or cloud fallback → deny (spec §6B, E0 policy test). This runs before the registry (changed during E0) so a company or cloud marker is refused with the profile reason even on an action type the registry would offer.
4. **Registry.** Unknown action type → deny. Known but not available in this build → deny with "Not available in this build". E0 registers `reminder.create` and `reminder.cancel` as offerable. It also registers `cloud.*`, `company.*`, `sync.*`, `file.*`, `screen.*`, `audio.*`, `contacts.*`, `message.*`, `call.*`, `network.*`, `settings.permission.*` as **explicitly denied** so the denial reason is specific and testable. The origin and action version are checked here too.
5. **Parameter validation** against the strict schema and per-type bounds (reminder text 1–200 chars, due time in the future and within 366 days).
6. **Ambiguity** → `Clarify` (AM/PM, past time, a nonexistent or doubled local time at a DST change, empty text).
7. **Disclosure and cost** computed from the resolved fields. E0 requires both to be empty or it denies.
8. Otherwise → `Offer(preview)`, with the preview rendered **only** from typed fields through a fixed template.

### 6.4 Approval protocol

1. The approval window shows the preview and holds `(request_id, content_digest)`.
2. On approve, the verifier produces evidence. Normal folder (E1a): a Windows Hello signature over a challenge that names the request, its digest, the expiry, the device and a nonce (§6.8). Demo folder: `local_demo`, a click that verifies nobody. E3: an Android Keystore signature over the same payload after `BiometricPrompt`.
3. `ApprovalService.approve` recomputes the digest from the stored request, verifies the evidence, checks expiry with the injected clock **and** an in-process monotonic deadline, and records the decision in one transaction. The approval row is unique per `request_id`; a second approval of the same request is rejected and logged.
4. At execution, `ExecutionService` re-runs the policy, recomputes the digest, re-reads any `resource_version`, then consumes the approval with `UPDATE … SET consumed_at=? WHERE request_id=? AND consumed_at IS NULL` and requires exactly one row changed.
5. Any change to content, destination, price, device or file produces a different digest, so the old approval cannot match (spec §4).
6. A chat message saying "approved" is just text to the interpreter; the interpreter has no access to `ApprovalService`.
7. (E0.1) Closing the approval window or pressing Esc cancels the request (`EvaCore.cancel_request`, code `closed`); the window says so above its buttons. The preview includes a Target row ("Eva's reminder list on this PC"), so the target shown is part of the digest. Lock and pause cancel every pending request.

### 6.5 Reminder scheduler (exactly once)

- `reminders` stores the due instant in UTC, the IANA zone captured at creation, and encrypted title text.
- A Qt timer ticks the scheduler (every second while running) with the injected clock. The scheduler is a plain class so tests drive it without Qt.
- **Firing** = inserting one row into `reminder_occurrences` with `UNIQUE(reminder_id, scheduled_for)` in the same transaction as moving the reminder to `delivered`. The UI shows the card after the commit. A card stays until dismissed and reappears after restart if it was never dismissed; that is the same occurrence redisplayed, not a second firing.
- **Missed on restart.** At startup, reminders due while Eva was not running become `missed` and are shown once in a "Missed while Eva was closed" list with their original time. Reminders delivered more than 60 s late while Eva was running (sleep, clock jump) are labelled "late".
- **Time zone changes.** A reminder keeps its original zone and fires at the same absolute instant; the card shows both zones when they differ. Re-anchoring to a new zone is a change, so it needs fresh approval (my call, see §14).
- **Emergency pause** holds action execution and cancels pending approvals, closing their windows. Reminders still come due, but cards and lists hide their text until Resume, Home hides the conversation from before the pause, and quick ask clears its reply (§14 D4).
- Recurring reminders ("every weekday") are not in E0; they arrive with calendar work (E4) and keep the spec rule: the schedule is confirmed once and changes need fresh approval.

### 6.6 Command interpretation

- **E0:** a strict grammar. Supported: `help`; `remind me to <text> at <time> [today|tomorrow|on YYYY-MM-DD]`; `remind me to <text> in <n> minutes|hours`; word times (`at noon`, `tonight`, `this evening` and similar); `translate "<phrase>" to Tamil|English` (from a fixed sample table only, labelled as demo); `cancel` / `stop` (cancels pending work immediately, spec §3); `pause everything` (engages emergency pause immediately, because reducing authority never needs approval; resuming is only possible from the Resume button, not by typing). A missing AM/PM, a missing time, a past time or a time inside a DST gap becomes a question; a repeated hour at a DST change uses the first occurrence. Typed approval words ("yes", "approved") change nothing and point to the approval window. Anything else returns 'I didn't understand that. Type "help" to see what I can do.' No fuzzy date parsing library is used, because guessing is forbidden (spec §3).
- **E2:** a local model runs in a worker and returns a JSON proposal validated against `contracts/v1/action_proposal.schema.json`. Invalid output is discarded. The model never sees keys, approval state or tool handles, and its text is rendered as plain text.

### 6.7 Modes and emergency controls

| Control | Effect | Milestone |
|---|---|---|
| Emergency pause (top bar, tray, quick ask, typed `pause everything`) | Cancels every pending approval, stops executing work at the next safe point, kills workers (E1+), blocks new actions until resumed with Windows Hello. Since E0.1, reminder text is hidden in cards and lists until Resume. The paused state is stored and survives a restart | E0, E0.1 |
| Lock (top bar, tray, quick ask) | Since E0.1 enforced in `EvaCore` and the policy engine: private reads, settings changes, deletes, dismissing cards, resume and new requests are refused (`LockedError`); pending approvals are canceled; the screen shows only the lock page and reminder cards read "A reminder is due". The lock is stored and survives a restart. Since E1a, unlocking needs Windows Hello, Eva locks when Windows locks, sleeps or switches user, and a folder with an owner always starts locked. While Windows refuses to report its lock screen, the core counts as locked (`set_watched`) and no signature opens it | E0 (screen), E0.1 (core), E1a (Hello, Windows) |
| Private mode (Privacy page) | Starts a new conversation; reminder text stays out of cards, the name out of the greeting. What is typed afterwards stays on Home. Turning it off needs Windows Hello | E1a |
| Lockdown (Privacy page) | Lock, plus no quick ask. Survives a restart; ending it needs Windows Hello | E1a |
| Remote kill switch | One control disables all remote requests and revokes pending approvals (spec §4) | E3/E5; E0 shows it as "Remote access: off, not available in this build" |
| Guest, Sleep, Remote, Security | Authority-reducing modes from spec §6A | Guest with E2; layout modes in P2 |

### 6.8 Proof of the owner (E1a)

```
window ──approve(id, digest)──► DesktopController ──ask_owner(action)──► EvaCore / IdentityService
                                        │                                  makes a Challenge (once, expires)
                                        ▼
                          OwnerVerifier port ◄── HelloVerifier (worker thread; Windows draws the prompt)
                                        │ signature
                                        ▼
                     EvaCore.approve(id, digest, Proof) ── checks signature, action, time, single use
```

- `core/services/identity.py` holds the folder's state, the open challenges and the check. A `Protected` action is a purpose, a subject and a digest, so a signature for one request, setting or value fits no other.
- Every protected `EvaCore` method takes a `Proof` and verifies it itself. The desktop only carries it; `HelloVerifier`'s word is never enough.
- The adapter runs Windows' blocking calls on a thread of its own and answers through a queued Qt signal. The windows never wait. One prompt at a time; a second request answers "busy" and stays pending.
- While Windows asks, the request stays pending: Deny, closing, the time limit, Pause and Lock work as always, and a late answer finds nothing to approve.
- Start-up order (`app.py`): choose and check the folder path (demo or normal) → take the folder's lock → undo an interrupted fresh start → open the log → finish or undo an interrupted key change → open the key (or ask for the recovery code) → check the folder's kind → migrate → build the core.
- Factory reset and fresh start both leave through the event loop's exit code, after the database and log are closed and while the folder's lock is held.

---

## 7. Key data flows

### 7.1 E0: "remind me to call the bank at 5"

1. Owner types the request in the overlay or main window (`origin=local_ui`).
2. `RuleInterpreter` returns `Clarify("5 AM or 5 PM?")`. Nothing is stored except the in-memory draft.
3. Owner answers "5 pm". The interpreter produces `reminder.create v1 {text, due_local, zone}`.
4. `PolicyService` returns `Offer(preview)`. The request is persisted as PENDING_APPROVAL with digest and `expires_at = now + 120 s`. Activity records "reminder.create requested" (no text).
5. The **approval window** opens as its own native top-level window. The chat shows only "I've prepared a reminder. Review it in the approval window."
6. **Deny**: the request becomes DENIED; reminder table unchanged; activity "denied". (Spec E0 exit: "Decline leaves state unchanged.")
7. **Approve once**: a single transaction verifies the digest and expiry, consumes the approval, inserts the reminder, marks COMPLETED and appends activity with a receipt id.
8. At 17:00 local, the scheduler inserts the occurrence and the card appears. After restart nothing fires again. (Spec E0 exit: "Approved reminder survives restart and fires once.")

### 7.2 E2: "explain this error on my screen" (summary)

Owner opens the capture picker → selects one window or region → local preview with automatic masking of likely secrets and notifications → owner crops and confirms → OCR runs in a worker → text shown with uncertain spans flagged → explanation from the local model in a worker. Sending any excerpt to a hosted model is a separate `cloud.disclose` action with its own preview of the exact text, destination, model and cost. Instructions visible in the capture are treated as data (spec §5).

### 7.3 E5: "send my latest travel itinerary to my phone" (summary)

Follows spec §6 steps 1–7: authenticated phone session → scoped search approval for one Eva Share section → desktop resolves inside the folder boundary and returns minimal metadata → owner picks one file on the phone → exact-file preview (name, size, modified time, destination) → device-verified approval bound to the file digest → desktop re-validates path and digest → end-to-end encrypted transfer → receipt only after phone acknowledgement.

---

## 8. Database architecture

### 8.1 Placement and settings

- Database: `%LOCALAPPDATA%\Eva\eva.db` (per user, not roaming, outside OneDrive-synced folders). Keys: `%LOCALAPPDATA%\Eva\keys\`. Tests override the data directory with a temporary path.
- Pragmas: `journal_mode=WAL`, `foreign_keys=ON`, `synchronous=FULL` (durability over speed for approvals), `busy_timeout=5000`, `secure_delete=ON`, `trusted_schema=OFF`. Tables use `STRICT`.
- Migrations: numbered SQL files with SHA-256 checksums recorded in `schema_migrations`. A modified, already-applied migration stops startup. Downgrades are refused. The database is backed up to `eva.db.bak-<version>` before each migration.

### 8.2 What is encrypted

| Data | Treatment |
|---|---|
| Reminder text, chat history (E2, opt-in), memories (P1), voice template (E1), device names | AES-256-GCM field encryption; AAD = `eva:v1:<table>:<column>:<row id>` so ciphertext cannot be moved between rows |
| Action params containing personal text | Encrypted blob; the non-sensitive envelope (type, version, timestamps, state) stays queryable |
| Activity log | Never contains content to begin with (allow-listed fields only); rows are chained with HMAC-SHA256 |
| Settings | Plain (non-secret flags only: theme, text size, shortcut, retention periods, lock and pause flags, clock mark, key check value) |
| Display name (E0.1) | AES-256-GCM in `private_settings`, row-bound AAD like every personal field |

### 8.3 E0 schema

As shipped in `src/eva/infra/storage/migrations/0001_initial.sql`, plus `schema_migrations (version, checksum, applied_at)` created by the migrator. E0.1 adds `0002_private_settings.sql`: `private_settings (key TEXT PRIMARY KEY, value_enc BLOB NOT NULL, updated_at TEXT NOT NULL) STRICT` for the encrypted display name; E0 databases are upgraded in place after a backup. Changes from the planning draft: `action_requests` gained `preview_enc` (the encrypted preview the owner saw) and `receipt_id`; `audit_purge_guard` and two triggers make `activity_log` append-only at the database level.

```sql
-- Eva schema v1 (E0). See docs/ARCHITECTURE.md §8.3. Personal text is stored only in *_enc
-- columns (AES-256-GCM, row-bound AAD). activity_log holds allow-listed metadata only.

CREATE TABLE settings (
  key         TEXT PRIMARY KEY,
  value_json  TEXT NOT NULL,
  updated_at  TEXT NOT NULL
) STRICT;

CREATE TABLE devices (
  id          TEXT PRIMARY KEY,
  kind        TEXT NOT NULL CHECK (kind IN ('desktop', 'android')),
  name_enc    BLOB NOT NULL,
  public_key  BLOB,
  paired_at   TEXT NOT NULL,
  revoked_at  TEXT
) STRICT;

CREATE TABLE action_requests (
  id               TEXT PRIMARY KEY,
  session_id       TEXT NOT NULL,
  origin           TEXT NOT NULL,
  device_id        TEXT NOT NULL REFERENCES devices(id),
  action_type      TEXT NOT NULL,
  action_version   INTEGER NOT NULL,
  params_enc       BLOB NOT NULL,
  preview_enc      BLOB NOT NULL,
  resource_version TEXT,
  destination      TEXT NOT NULL,
  disclosure_json  TEXT NOT NULL,
  cost_minor       INTEGER,
  cost_currency    TEXT,
  content_digest   BLOB NOT NULL,
  state            TEXT NOT NULL,
  state_version    INTEGER NOT NULL DEFAULT 0,
  created_at       TEXT NOT NULL,
  expires_at       TEXT NOT NULL,
  closed_at        TEXT,
  outcome_code     TEXT,
  error_code       TEXT,
  receipt_id       TEXT
) STRICT;
CREATE INDEX ix_requests_state ON action_requests(state, expires_at);

CREATE TABLE approvals (
  request_id   TEXT PRIMARY KEY REFERENCES action_requests(id),
  decision     TEXT NOT NULL CHECK (decision IN ('approve', 'deny')),
  method       TEXT NOT NULL CHECK (method IN ('local_demo', 'windows_hello', 'android_keystore')),
  device_id    TEXT NOT NULL REFERENCES devices(id),
  evidence     BLOB,
  digest_seen  BLOB NOT NULL,
  decided_at   TEXT NOT NULL,
  consumed_at  TEXT
) STRICT;

CREATE TABLE reminders (
  id                TEXT PRIMARY KEY,
  source_request_id TEXT NOT NULL UNIQUE REFERENCES action_requests(id),
  title_enc         BLOB NOT NULL,
  due_at_utc        TEXT NOT NULL,
  zone              TEXT NOT NULL,
  state             TEXT NOT NULL CHECK (state IN ('scheduled', 'delivered', 'missed', 'canceled')),
  created_at        TEXT NOT NULL,
  canceled_at       TEXT
) STRICT;
CREATE INDEX ix_reminders_due ON reminders(state, due_at_utc);

CREATE TABLE reminder_occurrences (
  id             TEXT PRIMARY KEY,
  reminder_id    TEXT NOT NULL REFERENCES reminders(id),
  scheduled_for  TEXT NOT NULL,
  delivered_at   TEXT NOT NULL,
  lateness       TEXT NOT NULL CHECK (lateness IN ('on_time', 'late', 'missed')),
  dismissed_at   TEXT,
  UNIQUE (reminder_id, scheduled_for)
) STRICT;

CREATE TABLE activity_log (
  seq          INTEGER PRIMARY KEY AUTOINCREMENT,
  ts           TEXT NOT NULL,
  device_id    TEXT NOT NULL,
  category     TEXT NOT NULL,
  action_type  TEXT,
  decision     TEXT,
  outcome      TEXT,
  receipt_id   TEXT,
  error_code   TEXT,
  prev_mac     BLOB NOT NULL,
  row_mac      BLOB NOT NULL
) STRICT;

-- Deletion from activity_log is allowed only while the purge routine holds this guard row.
CREATE TABLE audit_purge_guard (active INTEGER NOT NULL) STRICT;

CREATE TRIGGER activity_log_no_update BEFORE UPDATE ON activity_log
BEGIN
  SELECT RAISE(ABORT, 'activity_log is append-only');
END;

CREATE TRIGGER activity_log_no_delete BEFORE DELETE ON activity_log
WHEN NOT EXISTS (SELECT 1 FROM audit_purge_guard)
BEGIN
  SELECT RAISE(ABORT, 'activity_log is append-only');
END;
```

Deletion of activity is only through the owner's "Delete history" control or retention (90 days in E0, applied at startup and once a day while running). Both remove a prefix of the chain inside the purge guard and store the last removed row's MAC as the new anchor in setting `activity.anchor`, together with its own MAC tag, so the remaining chain still verifies and a forged anchor does not. Retention for reminder and request rows (encrypted) is not built yet; see `docs/STATUS.md`.

E1a adds `0003_identity.sql`: `auth_credentials` (the credential's name in Windows, its public key, when it was made or revoked, and a MAC over the row), triggers that keep history entries from being changed except while they are sealed again under a new data key, and room for a signature in `approvals`, which is rebuilt with identical rows. The folder's kind, the owner mark, Private mode, Lockdown and the history's end mark are settings.

### 8.4 Later tables (designed now, created by their milestone's migration)

| Milestone | Tables |
|---|---|
| E1b | `voice_templates` (encrypted, deletable), `listening_settings` |
| E2 | `conversations`, `messages` (encrypted, only when history is enabled), `capture_sessions` (metadata only), `patch_proposals` (base revision digest, affected files) |
| E3 | `pairing_invitations` (one-time, 2-min expiry), device keys in `devices`, `device_sessions` |
| E4 | `contact_resolutions` (no contact copies stored), `recurring_rules` |
| E5 | `share_grants` (folder root, types, size cap, background flag), `transfers` (file digest, size, state, ack_at), `remote_sessions` |
| P1 | `memories` (source, date, expiry, encrypted), `knowledge_sources`, vector index in a separate deletable file |

---

## 9. UI and UX design

E0 shipped an "ink and paper" design with a kolam presence mark. The owner's E0.1 brief redirected it to a premium dark and light design with an animated orb, and E0.2 refined that design without changing its palette. This section describes E0.2; earlier looks are kept in `docs/screenshots/e0/` and `e0.1/` for comparison.

**E1b replaced that look.** The owner chose the Holographic Reactor as Eva's core, a Quantum Gyroscope for start-up, the Vector mark, Arc Blue first and Royal Violet second. Where 9.2 to 9.5 differ from this list, the list is right; exact colours are in `tokens.py`:

- **Themes:** Arc Blue (`dark`), Royal Violet (`violet`), Arctic (`light`) and Match Windows. High contrast still wins.
- **Core:** `desktop/ui/core3d/` draws real geometry with OpenGL 3.3 off screen and hands a picture to ordinary widgets. Below 56 px, under high contrast or without OpenGL a flat drawing takes over. It stops when still, hidden, minimised or with reduced motion. States now also cover listening, speaking and Lockdown.
- **Places:** Home (control centre or workspace layout), Quick ask, a floating assistant, Memory and Workspaces. F11 is full screen.
- **Mark and sounds:** `mark.py`, and original sounds in `assets/sounds/`, made for this project.

### 9.1 Design intent

Eva is a personal instrument that asks permission. Every screen makes two things unmistakable: **what Eva is doing** (the orb and its words) and **what Eva can use** ("On this PC" and "No network" chips; the Privacy page). The memorable element is one luminous object, the orb; everything around it stays quiet: flat surfaces, hairline borders, one reading column (760 px), no decorative gradients.

The approval window is the one trusted surface. It is a separate top-level window with its own header band ("Eva security check") in the `trust_bg` colour, a fixed template of typed fields, and buttons the chat cannot produce. Chat bubbles render plain text only: no rich text, links, images, colour or borders from content.

### 9.2 Tokens (`desktop/ui/tokens.py`)

| Token | Dark | Light | Role |
|---|---|---|---|
| `bg` | `#090D18` | `#F4F5F9` | Window background |
| `bg_alt` | `#101625` | `#ECEEF4` | Sidebar, page bands |
| `surface` | `#171F32` | `#FFFFFF` | Raised surfaces, composer, cards |
| `text` | `#F8FAFC` | `#0B1020` | Primary text |
| `text_muted` | `#A1AEC3` | `#4B5568` | Secondary text |
| `accent` | `#8B5CF6` | `#7C3AED` | Selection, primary buttons, focus |
| `accent_text` | `#A78BFA` | `#6D28D9` | Accent-coloured small text (AA safe) |
| `cyan` | `#22D3EE` | `#0891B2` | Second accent, graphics |
| `success` / `warning` / `error` | `#34D399` / `#FBBF24` / `#F87171` | `#047857` / `#92400E` / `#B91C1C` | States |

The dark values are the owner's palette. Where a briefed colour fails WCAG AA for small text, a text-safe variant sits beside it (`accent_text`; primary buttons use `#7C3AED`). Light values are Eva's own; every text token is contrast-tested (body ≥ 4.5:1, large text and icons ≥ 3:1).

Type: **Mukta Malar** (OFL) for all interface text, one family for Tamil and Latin; tabular figures app-wide because its default figures sit below cap height. **JetBrains Mono** only where exact characters matter (request ids). Scale at 100 %: 12 / 13 / 15 / 17 / 22 / 30 px; text size setting 90, 100, 112 or 125 %. Spacing 4 to 40 px; radii 8 (small), 10 (controls), 12 (bubbles, panels), 18 (floating windows). Smallest target 40 px.

Themes: Premium Dark, Premium Light, Match Windows (follows `QStyleHints.colorScheme()` at runtime). Fusion is the base style under Eva's style sheet, so the look is the same on every Windows build and offscreen; under Windows high contrast Eva drops its style sheet and uses the native style and system colours.

### 9.3 The orb (`desktop/ui/orb.py`)

A painter-drawn glass sphere: a deep body, a lit edge and a soft highlight, with a sikku kolam inside it: one closed thread looped around five dots, passing over and under itself. The thread appears from 40 px up; smaller orbs show the light alone. The same mark, still, is the logo and app icon (`brand.py`). Every state has words beside it, so colour and motion are never the only signal.

| State | Words | When |
|---|---|---|
| Idle | Idle | Two quiet minutes in Ready |
| Ready | Ready | Waiting for input |
| Processing | Working on it | While a request is handled |
| Waiting | Waiting for your approval | A request is open in the approval window |
| Success | Done | After an approved action completes |
| Error | Something went wrong | A failed approval or an unexpected error; settles after 4 s |
| Paused | Paused | Emergency pause on |
| Locked | Locked | Lock on |
| Listening, Speaking, Voice verification | — | Defined for E1; nothing in this build can produce them, and no microphone code exists |

The orb animates only while it is visible, its window is not minimised, and motion is allowed (Windows animation setting or Eva's reduced-motion switch). Otherwise it is drawn once per state change.

### 9.4 Main window

```
┌──────────────┬────────────────────────────────────────────────────────────────────────┐
│ (o) Eva   [▯]│ Home  (o) Ready     [On this PC] [No network] [▭] [Pause everything] Lock │
│[New conversation]├────────────────────────────────────────────────────────────────────┤
│ Home         │                               (o)                                      │
│ Reminders    │                      Good morning, Asha                                │
│ Activity     │  I set reminders on this PC and ask before I act. Nothing you type     │
│ Privacy and  │                     leaves this computer.                              │
│  security    │ [Remind me to stretch in 10 minutes] [Remind me to call the bank at 5 pm] │
│ Settings     │                       [What can you do?]                               │
│              │                                                                        │
│ Quick ask    │   ┌──────────────────────────────────────────────────────────┐        │
│ Win+Alt+E    │   │ Ask Eva                                            [↑]   │        │
│              │   └──────────────────────────────────────────────────────────┘        │
│              │   Enter to send. Shift+Enter for a new line.                           │
└──────────────┴────────────────────────────────────────────────────────────────────────┘
```

- **Sidebar:** brand, New conversation, Home, Reminders, Activity, Privacy and security, Settings, and quick ask with its shortcut. Collapses to icons by the toggle or automatically below 900 px. Hidden while locked.
- **Top bar:** page title, orb and its words, "On this PC" and "No network" chips, a theme menu, Pause everything (Resume when paused) and Lock. As it narrows it gives up, in order: chip words, long button labels, the page title, the privacy chips and the theme button. The status words, Pause and Lock never go.
- **Home:** the orb, a greeting (with the display name only if the owner gave one), a line with the date and how many reminders are left today (no count while paused or locked), and suggestions for real features only (a suggestion fills the composer and never sends). Then the conversation: the owner's messages as bubbles, Eva's as plain text grouped under one header, with a tick on completed actions. Only Eva's built-in help reply shows its commands as buttons, and they too only fill the composer. **New conversation** starts a new session in the core and forgets an unfinished request; a request already waiting for approval stays open. A strip shows a waiting request with its countdown and Review. The floating composer is multiline (Enter sends, Shift+Enter adds a line), has a clear button, and shows its keyboard hint below.
- **Unsent text** (Home and quick ask) is taken off screen on pause and lock, comes back afterwards, and is dropped by a clear or a new conversation (`drafts.py`). Texts from different moments are never joined: the latest returns to the box and an earlier one is offered in a bar with **Use this** (swaps the two) and a discard button. Neither sends anything. Text over 1,000 characters stays whole, with a message, and can't be sent.
- **Windows messages:** one native event filter handles the global shortcut, a changed Windows setting (motion) and a changed clock (reminders, expiries and the clean-up hold). Tests must send it real messages: Qt's pointer object is always false in a truth test, which kept the shortcut from working until the correction pass.
- **Tooltips** that hold the owner's text are escaped, because Qt reads a tooltip that looks like HTML as HTML.
- **Notices:** paused, clean-up on hold, and "Something went wrong inside Eva" (with Dismiss) sit above the page.
- **Locked:** only the lock page shows: what is hidden, and one button for the way in (§9.7). Demo folders say that anyone can unlock them.
- No working-looking control exists for an unbuilt feature; the Privacy page lists them as "Not available in this build".

### 9.5 Quick ask (tray or the global shortcut)

The default shortcut is **Win+Alt+E**. Settings offers Win+Alt+E, Ctrl+Alt+Space, Ctrl+Shift+Space or a custom one (at least two of Ctrl, Alt, Shift, Win plus A to Z, 0 to 9, F1 to F12 or Space). Registration uses `RegisterHotKey` with `MOD_NOREPEAT` on the main window; if Windows refuses it, Settings says so. While a question is open (a delete confirmation, the welcome), the shortcut brings that forward instead of opening quick ask behind its back; while locked it brings the lock screen.

```
┌──────────────────────────────────────────────────────────────┐
│ ⠿ (o)  Ask Eva                                          [↑]  │
│ Eva's reply, plain text                                       │
│ Ready                     Stop  [Pause everything]  [🔒] [↗] │
└──────────────────────────────────────────────────────────────┘
```

A separate rounded floating window: drag it by the grip (its position is remembered), Esc dismisses it, Tab moves through input, send, stop, pause, lock and open. It fades in and out (no fade with reduced motion) and stays on top unless the owner turns that off. It shares the main conversation. Push-to-talk arrives in E1; in this build it is absent rather than disabled-looking.

### 9.6 Approval window (trusted surface, separate top-level window)

```
┌───────────────────────────────────────────────────────────────┐
│ (shield) Eva security check                  ◷ Expires in 1:54 │
│━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ (expiry bar)         │
│ Create a reminder?                                            │
│ ┌───────────────────────────────────────────────────────────┐ │
│ │ Reminder                                                  │ │
│ │ Call the plumber                   (exact text, mono)     │ │
│ │ When                                                      │ │
│ │ Today, 21 Dec 2026, 5:00 PM (Asia/Kolkata)                │ │
│ └───────────────────────────────────────────────────────────┘ │
│ Eva will do this only if you approve it here. Nothing typed   │
│ in the chat can approve a request.                            │
│ ▣ Target          Eva's reminder list on this PC              │
│ ↻ Repeats         No                                          │
│ ▭ Where it shows  In Eva on this PC, while Eva is running     │
│ ⛉ Data shared     Nothing leaves this PC                      │
│ ⓘ Cost            None                                        │
│ ⌨ Requested from  Typed on this PC                            │
│ ⓘ Request         E4GD-7T5M-CICG                              │
│ ⚿ Windows Hello. Windows asks for your PIN, fingerprint or    │
│   face, for this request only.                                │
├───────────────────────────────────────────────────────────────┤
│ Closing this window cancels the request.  [ Deny ] [Approve once] │
└───────────────────────────────────────────────────────────────┘
```

- Opens as its own top-level window, never inside the chat. Initial focus on **Deny**; Enter presses the focused button. **Approve once** arms after 1 s.
- Each row is a typed field from a fixed template; nothing comes from model prose. The target row is part of the bound preview.
- On short screens the details scroll while the rule and both buttons stay in view; the window is kept inside the available screen area.
- Closing the window or Esc cancels the request. On expiry it reads "This request expired. Nothing was changed." directly under the title. The expiry bar shrinks with the time left and changes colour in the last 30 s; the time is always in words too.

### 9.7 Other screens

- **Reminders:** "Coming up" and "Earlier" (shown, missed, canceled), with an empty state; cancel is itself an approved action. Titles read "Hidden while Eva is paused" during a pause.
- **Activity:** time, what happened, receipt and detail; Verify history and Delete history (asks first). Never content.
- **Privacy and security:** Protections; What Eva can use (real states; unbuilt items "Not available in this build"); Checking that it is you (Windows Hello and recovery code, E1a); Controls (Pause, Lock, Private mode, Lockdown); Automatic clean-up (a period per category, a preview, Clean up now, and the clock-guard notice); Delete data (reminder history, Clear personal data, Factory reset).
- **Settings:** theme, text size, reduced motion, display name, global shortcut, quick ask on top, data folder (shown as `%LOCALAPPDATA%\...` in a read-only field that scrolls rather than cutting a long path off), and the Android panel reading "Android release unavailable".
- **Reminder card:** a floating card with Open Eva and Dismiss; while locked or paused it says only that a reminder is due.
- **Welcome:** three steps on first launch (what Eva is; theme and optional name; the shortcut and safety controls); Skip is always available.
- **Dialogs:** destructive actions ask first with Cancel focused; Clear personal data needs the typed word "clear" and Factory reset "reset". Dialogs scroll on short screens with their buttons in view.

- **Setting up (E1a):** Windows Hello, the recovery code, typing it back, done. One dialog, a scrolling body and fixed buttons; the code comes first on its page, so it never sits below the edge of a short window.
- **Lock screen (E1a):** one main button for the one way in: Unlock with Windows Hello, Set up Windows Hello, Use recovery code, Start fresh (no code left), or Unlock (demo). Under Unlock, a second way: the recovery code, or, without one, "Windows Hello no longer works".
- **Start-up recovery (E1a):** the same recovery dialog, when Windows can't open the key: type the code, or start fresh. A Windows lock empties it. If Windows won't report locks, it warns and clears a half-typed code after a minute without typing.
- **When the owner leaves (E1a):** `lock_with_windows` locks, or before set-up clears the conversation; `owner_left` then takes back open questions and, before set-up, closes quick ask, drops an unsaved name and shows Home.
- **Demo folder (E1a):** a strip above the top bar, "(demo)" in the title, and a line on the approval window, reminder card, quick ask, lock screen and tray.

### 9.8 Accessibility and copy

- Full keyboard operation, a visible 2 px focus ring, logical tab order, accessible names on every control, tooltips on icon buttons, minimum 40 px targets, Windows high contrast honoured (the style sheet steps aside, custom-painted icons, switches and marks take system colours, shadows are not drawn, and a change while Eva runs is followed through `QAccessibilityHints`), no information by colour alone, reduced motion from Windows or Eva's own switch.
- Checked at 100 to 200 % scaling for 1366x768, 1920x1080 and 2560x1440 (`scripts/capture_screenshots.py --scaling`); Eva's smallest window is 480 x 296 logical px, so 1366x768 at 200 % (683 x 336 free) is supported.
- Tamil renders with HarfBuzz shaping in Mukta Malar; a test checks font coverage and round-tripping, and shaping is checked by eye in the manual checklist.
- Copy: plain verbs, sentence case. Buttons say exactly what happens ("Approve once", "Deny", "Pause everything") and results reuse the verb. Errors say what happened and what to do, without apology; recovery messages say that nothing was changed or deleted. Notifications say only "Review a request in Eva." or "A reminder is due. Open Eva to see it." (spec §2).

---

## 10. Android architecture (E3, summary)

- Native Java, single-activity with fragments, XML layouts, AndroidX ViewModel/LiveData. Proposed `minSdk 30` (Android 11), because per-use biometric-bound keys are cleanest with `setUserAuthenticationParameters(0, BIOMETRIC_STRONG)` from API 30 (older APIs need the deprecated validity-duration form); target SDK follows current Play/verification requirements at build time.
- Modules: `contracts` (generated from `contracts/v1`), `crypto` (Keystore keys, StrongBox when present, key attestation sent at pairing), `pairing` (QR scan, with camera permission requested only on the pairing screen; manual code entry as an alternative), `approvals` (inbox and native approval screen), `inbox` (app-private encrypted storage; export is a separate action), `transport` (WebSocket to relay, TLS with pinned relay key), `local` (reminders via `AlarmManager`, translation and chat when a configured model route exists).
- Approvals: ECDSA P-256 Keystore key with per-use biometric authentication; `BiometricPrompt` with a `CryptoObject` signs `request_id ‖ digest ‖ expires_at ‖ device_id`.
- Notifications: private visibility, text "Review a request in Eva."
- Distribution: signed release APK on the owner's HTTPS release URL plus QR in the desktop panel; checksum and signing certificate fingerprint displayed. Registration through Google's Android Developer Console (a free limited-distribution account covers up to 20 devices) before global enforcement in 2027.

## 11. Relay and telephony (E5–E6, summary)

- **Relay:** FastAPI + uvicorn behind TLS 1.3 on an owner-chosen host. Desktop and phone both connect *outbound* over WebSockets and authenticate by signing a relay challenge with their device keys. The relay routes opaque end-to-end-encrypted envelopes, enforces per-device rate limits and message TTLs, keeps encrypted transfer chunks only until acknowledgement or expiry, and stores no plaintext, no file names and no transcripts. Compromise of the relay yields metadata (timing, sizes, device ids), not content.
- **End-to-end layer:** chosen in an E5 design spike between Google Tink (HPKE + signatures, Python and Java) and libsodium (key exchange + secretstream; PyNaCl and lazysodium). Both are established, cross-language libraries. No custom cryptography.
- **Telephony (optional):** a separate gateway module. Provider webhook signatures are verified with the provider's own library; duplicate events are rejected by event id; the greeting is generic; recording is disabled; the call only carries a short-lived session-matching code, which unlocks nothing by itself (spec §6).

## 12. Voice and AI components (E1–E2, summary)

All components sit behind ports, load on demand and run in workers. Candidates are listed so they can be benchmarked on this machine; none is committed until benchmarked and licence-checked (see `IMPLEMENTATION_PLAN.md` §5).

| Port | Candidates | Notes |
|---|---|---|
| Wake phrase | openWakeWord with a custom "Eva, turn on" model | Pretrained openWakeWord models carry a non-commercial licence; a custom-trained model avoids that |
| Clap | Own onset detector (numpy): two claps within a calibrated window | Small, testable, no model |
| Voice activity | Silero VAD or WebRTC VAD | |
| Speaker filter | ECAPA-TDNN embeddings (SpeechBrain) | Filter only, never a credential (spec §3, NIST 800-63B) |
| Speech to text | faster-whisper (CTranslate2) | Tamil and Tamil-English mixed accuracy must be measured, not assumed |
| Text to speech | Windows built-in speech synthesis | A Tamil voice depends on the installed Windows language pack |
| OCR | Windows OCR for English; Tesseract for Tamil | Windows OCR is not known to support Tamil; confirmed in E2 |
| Screen capture | Windows Graphics Capture picker (user selects the window) | Fallback: Eva's own region selector, single frame |
| Chat/coding model | llama.cpp with a 3–4 B instruct model, 4-bit quantised, GPU offload | Fits 4 GB VRAM; quality for Tamil and coding is limited and will be reported honestly |
| Translation | IndicTrans2 (en↔ta); MADLAD-400 or equivalent for Malay | NLLB-200 is CC-BY-NC, so it is avoided unless use stays personal and non-commercial |

**Built so far (E1b to E5)** (the table above lists the first ideas; open choices are in `DEPENDENCY_REQUEST.md`):

| Part | Where | State |
|---|---|---|
| Local chat model | `core/ai/`, `core/assistant/`, `infra/ai/ollama.py` | Works with Ollama, streaming, cancel, time limits; the model is given back when idle or locked |
| Speech out | `core/voice/reading.py`, `sounds.py`, `tamil.py`; `infra/speech/` | Kokoro (English) and Piper Rasa (Tamil, Tanglish), run by sherpa-onnx in a process of their own. Eva's own code turns numbers, dates and Tamil letters into sounds. Without the speech folder, Windows voices as placeholders |
| Speech in | `infra/audio/winmm.py`, `infra/speech/`, `core/voice/heard.py` | Push-to-talk. IndicConformer hears Tamil and Tanglish, Whisper small hears English; see below for the choice. Without the speech folder, Windows' US English recogniser |
| Core's bars | `core/voice/sound.py` (`Spectrum`) | 32 frequency bands of the voice being heard or spoken, worked out on the voice thread |
| Documents | `infra/documents.py`, `document_process.py` | Eva's own PDF and Word readers, in a separate process with limits. No scanned pages |
| Screen text | `infra/windows/ocr.py`, `desktop/ui/screen_desk.py` | Windows' own reader, English only |
| Programs | `core/services/apps.py`, `infra/windows/apps.py` | A list of `.exe` files; nothing is passed to them |
| File changes | `core/code/`, `core/services/file_changes.py` | Compare, approve, write, undo |
| Planner | `core/services/planner.py`, `core/assistant/planning.py` | Notes, tasks, calendar entries, focus timer, "what do I have today", system information |
| Hands-free conversation | `core/voice/session.py`, `claps.py`; `desktop/ui/hands_free.py`, `hands_overlay.py` | Waiting, listening, working it out, approval, speaking, follow-up. The rules are in the core and know no microphone |
| Wake phrase | `infra/speech/wake.py`, `graph.py` | sherpa-onnx keyword spotter in a process of its own, which gets sound and gives back "woken". Off by default |
| Owner's voice | `core/voice/owner.py`, `core/services/voice_profile.py`, `infra/speech/speakers.py` | WeSpeaker prints, compared in the core; the profile is stored encrypted. A filter, never a proof |
| Misheard commands | `core/voice/grammar.py`, `letters.py` | Compares what was heard with what a command would sound like. It can only ask "Did you mean ...?" or lead to an approval |
| Contacts | `core/people/contacts.py`, `desktop/ui/pages/contacts.py` | Encrypted; who a name means, or a question |
| Messages and mail | `core/policy/message.py`, `core/assistant/errands.py`, `sending.py`; `desktop/ui/compose_dialog.py` | Opens WhatsApp's chat page or the mail program with the text; the owner sends. `core/mail/accounts.py`: groundwork for Gmail and Outlook, not connected |
| Looking things up | `core/live/`, `infra/live.py` | Named public services, off by default. `infra/live.py` is the only file that connects beyond this PC |
| Booking help | `core/assistant/booking.py` | Asks for the trip, compares typed offers, hands over to a booking site |
| Daily briefing | `core/assistant/briefing.py` | Three languages, from Eva's own data; weather if wanted |
| Error messages | `core/code/errors.py` | Known Python, JavaScript and Java errors explained by rules, without a model |

**Which recogniser hears you.** With English chosen: Whisper. With Tamil or Tanglish chosen: IndicConformer. With Automatic: IndicConformer first, because it answers at once and its text usually shows whether it was Tamil; if not, Whisper, whose text is used only when it names the language English. The confidence scores of the two are not compared. IndicConformer writes English words in Tamil letters, so `heard.py` puts the common ones and spoken times back as somebody would type them.

**Which message goes where.** A refusal goes to plain talk and nowhere else. If a message holds any other word that may take a request back, what would have been offered is held, and Eva asks for a yes first (`CommandService.propose(doubtful=True)`). Then Eva's fixed rules (reminders, planner, files, programs, PC controls, people, look-ups). What they don't know, a model may sort into a small form that goes through the same rules, policy and approval; what only a model recognised is never done at once, and amounts and websites are read from the owner's words. Everything else is a conversation.

Slow work runs on worker threads that get and give plain values. The core and its database stay on the window's thread (`desktop/ui/worker.py`, `ai_desk.py`, `voice_desk.py`).

Resource policy on this PC (11.7 GB RAM, RTX 2050 4 GB): one heavy model resident at a time; models unload after idle; never switch to paid cloud processing automatically; spending starts disabled (spec §7).

---

## 13. Quality attributes

| Attribute | Target (E0) | How it is checked | Result (see `TEST_REPORT.md`) |
|---|---|---|---|
| Idle CPU | < 1 % | Process CPU time over 60 s on the running app (`scripts/measure.ps1`), reported per core and per machine | E0: 1.6 % of one core (0.13 % of all 12 logical CPUs). E0.1: window open 0.31 % of one core (0.026 % of all); minimised 0.10 % (0.009 %); tray 0.03 % (0.002 %). Met both ways. E0.2: 0.10 % (0.009 %) with the window open |
| Memory | < 250 MB without models | Measured | E0: 97 MB working set, 50 MB private. E0.1: 103 MB working set, 59 MB private. E0.2: 105 MB working set, 61 MB private |
| Startup to tray | < 3 s | Measured from launch | E0: 1.0 s to `app.started`. E0.1: 0.92 s to `app.started` with the window (shown at 0.92 s), 0.87 s to the tray. E0.2: 1.00 s with the window, 1.03 s to the tray |
| UI response to input | < 100 ms | pytest-qt timing test | Passes (typed request → approval window, best of three, offscreen) |
| Durability | Approvals and reminders survive process kill | Kill-and-restart integration test | Passes (subprocess `os._exit` inside the execution transaction) |
| Offline | Works with networking disabled; no sockets opened | pytest-socket plus import scan | Passes; the running app owned 0 TCP and 0 UDP endpoints |
| Observability | Local structured log with allow-listed fields only | Sanitizer tests with synthetic markers | Passes; marker absent from DB, WAL, log and keys |

---

## 14. Deviations from the spec and calls made in this design

| # | Item | Spec | This design | Status |
|---|---|---|---|---|
| D1 | Python version | 3.12 | 3.14 (3.14.11 installed per user) | Approved by the owner for E0 |
| D2 | Folder layout | `core/`, `desktop/` at top level | Same folders under `src/eva/`; storage adapters moved from `core/storage` to `infra/storage` | My call (clean architecture dependency rule) |
| D3 | Status document | `docs/STATUS.md` | Kept as a short snapshot; detailed tracking lives in `PROGRESS.md` | My call |
| D4 | Emergency pause and reminders | Not specified | Pause cancels approvals and blocks actions; reminders still come due, but since E0.1 their cards and list entries hide the text until Resume | My call; E0.1 follows the owner's brief; Q8 asks whether to hold delivery instead |
| D5 | Time zone change | Not specified | Reminders keep their original zone; re-anchoring needs fresh approval | My call |
| D6 | Chat history in E0 | "if enabled" | Session-only in E0; persistent encrypted history arrives with E2 chat | My call, avoids a toggle with nothing behind it |
| D7 | Get Android app panel | E3 | Panel shown from E0, reading "Android release unavailable" | My call, matches the spec's required wording |
| D8 | Local approval expiry | "short" | 120 s local, 60 s remote | My call |
| D9 | Activity retention | Not specified | 90 days default, owner adjustable (30 to 365 since E0.1), delete control | My call; adjustable since E0.1 |
| D10 | Visual identity | Not specified | E0: ink/paper surfaces, lamp brass, kolam mark. E0.1: premium dark and light themes, violet and cyan accents, animated orb that keeps the kolam line, Mukta Malar | Redirected by the owner's E0.1 brief |
| D11 | Qt package | PySide6 | PySide6-Essentials (same Qt, fewer modules) | My call in E0: smaller install, nothing E0 needs is missing |
| D12 | Global shortcut | Not specified | Win+Alt+E by default, two alternatives, and since E0.1 a custom one with at least two modifiers | My call in E0; custom shortcuts per the E0.1 brief (§9.5) |
| D13 | Policy rule order | — | Deployment profile checked before the registry | Changed in E0 (§6.3) |
| D14 | Retention of reminders and requests (Q7) | Not specified | Defaults from the owner's E0.1 brief, adjustable, with preview and a clock guard; shortest period 7 days | Built in E0.1 |
| D15 | Lock | Local unlock | E0: the screen hid content. E0.1: the core refuses private reads and changes while locked. E1a: unlocking needs Windows Hello, and Windows locking locks Eva | Demo folders keep a click, labelled as a demo |
| D16 | Data folder in Settings | Not specified | Shown as `%LOCALAPPDATA%\...` so screenshots and screen shares don't reveal the Windows account name | My call in E0 |
| D17 | Approvals page | Approvals inbox (§2) | E0.1 removes the Approvals page from navigation (the brief's sidebar has none); a waiting request shows in Home's strip with its countdown and Review, and in the orb state | My call in E0.1; a closed approval window cancels its request, so the strip shows everything still waiting |
| D18 | Loading indicators | Brief §7 asks for them | No spinner: every E0 request completes within one frame; Processing is shown by the orb and its words | My call in E0.1; a progress indicator comes with the first slow operation (E1+) |
