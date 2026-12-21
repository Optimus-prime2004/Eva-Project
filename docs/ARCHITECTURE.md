# EVA — System Architecture

| | |
|---|---|
| Status | Approved by the owner for E0 on 2026-12-21. **E0 is implemented** on branch `feature/e0-foundation` and awaits owner review; sections describing E1+ are still design. |
| Date | 2026-12-21, updated 2026-12-22 for the E0 build |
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
| Approval verification | E0: local demo confirmation (reminders only, clearly labelled). E1: Windows Hello `KeyCredential` signature. E3: Android Keystore key + `BiometricPrompt` | Spec §4 "device-bound user-verified approval" |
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
│  Reminder cards                ExecutionService                       WindowsHello (E1)      │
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

- **Single instance.** A `QLockFile` in the data directory prevents two Eva processes racing on reminders or approvals. A second launch shows "Eva is already running. Look for it in the system tray." for 5 s and exits with code 1 without opening the data. A lock left by a crashed or killed Eva is taken over (Qt checks the owning process id), which a test and a real kill-and-relaunch both confirmed. No local IPC server is opened for this (it would be an extra attack surface), so the second launch cannot raise the first window.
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
│  │  ├─ services/               approvals, execution + executors, scheduler, activity,
│  │  │                          settings, controls (pause and lock)
│  │  ├─ application.py          EvaCore: the one facade the desktop layer talks to
│  │  ├─ capabilities.py         what this build can use, with real states
│  │  ├─ ports.py                Store / Tx interfaces implemented by infra
│  │  └─ clock.py, ids.py, canonical.py, timeutil.py
│  ├─ contracts/v1.py            strict pydantic models; source of contracts/v1/*.schema.json
│  ├─ infra/
│  │  ├─ storage/                SQLite store, migrator, migrations/0001_initial.sql
│  │  ├─ security/               DPAPI protector, key ring (DEK + HKDF subkeys), field cipher
│  │  ├─ windows/                global shortcut (RegisterHotKey), animation/contrast/time zone
│  │  ├─ paths.py                data folder layout
│  │  └─ logging_setup.py        allow-list JSON log
│  ├─ desktop/ui/                controller, main window, pages/, approval window, overlay,
│  │                             reminder card, tray, presence mark, theme, fonts, widgets,
│  │                             assets/fonts/ (Mukta Malar, JetBrains Mono, OFL licences)
│  ├─ app.py                     composition root (the only module that knows every class)
│  └─ __main__.py                python -m eva [--minimized]
├─ tests/{unit,integration,gui}  plus helpers.py (synthetic data only)
├─ scripts/                      setup, run, check, lock, export_contracts, capture_screenshots
└─ docs/                         these documents, screenshots/, manual Windows checklist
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
2. On approve, the verifier produces evidence: E0 `local_demo` (same-process click in the trusted window); E1 a Windows Hello signature over `request_id ‖ content_digest ‖ expires_at ‖ device_id`; E3 an Android Keystore signature over the same payload after `BiometricPrompt`.
3. `ApprovalService.approve` recomputes the digest from the stored request, verifies the evidence, checks expiry with the injected clock **and** an in-process monotonic deadline, and records the decision in one transaction. The approval row is unique per `request_id`; a second approval of the same request is rejected and logged.
4. At execution, `ExecutionService` re-runs the policy, recomputes the digest, re-reads any `resource_version`, then consumes the approval with `UPDATE … SET consumed_at=? WHERE request_id=? AND consumed_at IS NULL` and requires exactly one row changed.
5. Any change to content, destination, price, device or file produces a different digest, so the old approval cannot match (spec §4).
6. A chat message saying "approved" is just text to the interpreter; the interpreter has no access to `ApprovalService`.

### 6.5 Reminder scheduler (exactly once)

- `reminders` stores the due instant in UTC, the IANA zone captured at creation, and encrypted title text.
- A Qt timer ticks the scheduler (every second while running) with the injected clock. The scheduler is a plain class so tests drive it without Qt.
- **Firing** = inserting one row into `reminder_occurrences` with `UNIQUE(reminder_id, scheduled_for)` in the same transaction as moving the reminder to `delivered`. The UI shows the card after the commit. A card stays until dismissed and reappears after restart if it was never dismissed; that is the same occurrence redisplayed, not a second firing.
- **Missed on restart.** At startup, reminders due while Eva was not running become `missed` and are shown once in a "Missed while Eva was closed" list with their original time. Reminders delivered more than 60 s late while Eva was running (sleep, clock jump) are labelled "late".
- **Time zone changes.** A reminder keeps its original zone and fires at the same absolute instant; the card shows both zones when they differ. Re-anchoring to a new zone is a change, so it needs fresh approval (my call, see §14).
- **Emergency pause** holds action execution and cancels pending approvals; reminder cards still display because showing them has no external effect (my call, see §14).
- Recurring reminders ("every weekday") are not in E0; they arrive with calendar work (E4) and keep the spec rule: the schedule is confirmed once and changes need fresh approval.

### 6.6 Command interpretation

- **E0:** a strict grammar. Supported: `help`; `remind me to <text> at <time> [today|tomorrow|on YYYY-MM-DD]`; `remind me to <text> in <n> minutes|hours`; word times (`at noon`, `tonight`, `this evening` and similar); `translate "<phrase>" to Tamil|English` (from a fixed sample table only, labelled as demo); `cancel` / `stop` (cancels pending work immediately, spec §3); `pause everything` (engages emergency pause immediately, because reducing authority never needs approval; resuming is only possible from the Resume button, not by typing). A missing AM/PM, a missing time, a past time or a time inside a DST gap becomes a question; a repeated hour at a DST change uses the first occurrence. Typed approval words ("yes", "approved") change nothing and point to the approval window. Anything else returns 'I didn't understand that. Type "help" to see what I can do.' No fuzzy date parsing library is used, because guessing is forbidden (spec §3).
- **E2:** a local model runs in a worker and returns a JSON proposal validated against `contracts/v1/action_proposal.schema.json`. Invalid output is discarded. The model never sees keys, approval state or tool handles, and its text is rendered as plain text.

### 6.7 Modes and emergency controls

| Control | Effect | Milestone |
|---|---|---|
| Emergency pause (header button, tray, quick ask opened by the global shortcut, typed `pause everything`) | Cancels every pending approval, stops executing work at the next safe point, kills workers (E1+), blocks new actions until resumed by a local owner action (E1: Windows Hello). The paused state is stored and survives a restart | E0 |
| Lock (header, tray, quick ask) | Hides conversation, private panels and open approval windows; reminder cards show only "A reminder is due". E0 lock is in memory and anyone at the PC can unlock it | E0 (screen only), E1 (Hello unlock) |
| Remote kill switch | One control disables all remote requests and revokes pending approvals (spec §4) | E3/E5; E0 shows it as "Remote access: off, not available in this build" |
| Lockdown, Private, Guest, Sleep, Remote, Security | Authority-reducing modes from spec §6A | Private and Lockdown with E1; Guest with E2; layout modes in P2 |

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
| Settings | Plain (non-secret flags only) |

### 8.3 E0 schema

As shipped in `src/eva/infra/storage/migrations/0001_initial.sql`, plus `schema_migrations (version, checksum, applied_at)` created by the migrator. Changes from the planning draft: `action_requests` gained `preview_enc` (the encrypted preview the owner saw) and `receipt_id`; `audit_purge_guard` and two triggers make `activity_log` append-only at the database level.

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

### 8.4 Later tables (designed now, created by their milestone's migration)

| Milestone | Tables |
|---|---|
| E1 | `auth_credentials` (Windows Hello key id, public key), `voice_templates` (encrypted, deletable), `listening_settings` |
| E2 | `conversations`, `messages` (encrypted, only when history is enabled), `capture_sessions` (metadata only), `patch_proposals` (base revision digest, affected files) |
| E3 | `pairing_invitations` (one-time, 2-min expiry), device keys in `devices`, `device_sessions` |
| E4 | `contact_resolutions` (no contact copies stored), `recurring_rules` |
| E5 | `share_grants` (folder root, types, size cap, background flag), `transfers` (file digest, size, state, ack_at), `remote_sessions` |
| P1 | `memories` (source, date, expiry, encrypted), `knowledge_sources`, vector index in a separate deletable file |

---

## 9. UI and UX design

### 9.1 Design intent

Eva is a personal instrument that asks permission. The interface has to make two things unmistakable at every moment: **what Eva is doing**, and **what Eva can currently use**. "Futuristic" here means precise and luminous, not busy: thin vector line-work, a calm dark field, one warm light source.

Two surfaces with different roles:

- **Ink surfaces** hold Eva's words, conversation and lists. Model-generated content only ever appears here, as plain text.
- **Paper surfaces** are trusted system surfaces: approval windows, permission and privacy controls. They are light, solid and structured, so the chat can never imitate them. Chat cannot render colour, borders, images or rich text.

### 9.2 Tokens (proposal)

| Name | Hex | Role |
|---|---|---|
| Ink | `#10162A` | Window background (blue-ink, not neutral black) |
| Deep slate | `#1A2238` | Panels, rail, input field |
| Mist | `#E4E8F1` | Primary text on ink (contrast ≈ 15:1) |
| Pewter | `#98A2B8` | Secondary text on ink (≈ 7:1) |
| Lamp brass | `#D9A441` | Eva's presence mark and keyboard focus ring; the one bold colour (≈ 8:1 on ink) |
| Paper | `#F4F5F7` | Trusted surfaces, with Ink text |
| Signal red | `#E5484D` | Emergency pause and stop only |
| Check green | `#4CC38A` | Completed state only |

Type: **Mukta Malar** (SIL OFL) for all interface text. One family designed for both Tamil and Latin, so English, Tamil and mixed text share weights and rhythm instead of falling back to a mismatched system font. **JetBrains Mono** (SIL OFL) only where character-exact reading matters: code, diffs, request IDs and the exact target in approval windows. Scale (px at 100 %): 13 / 15 / 18 / 24, line height 1.5 for body. Respects Windows text scaling. If the fonts are not approved for download, fallback is Nirmala UI + Cascadia Mono, both shipped with Windows.

### 9.3 The presence mark

The single memorable element: a small *pulli kolam*, a 3×3 dot grid with one continuous line looping around the dots, drawn in lamp brass. Its line-work changes with Eva's state, and **every state also has a text label and an icon**, so colour and motion are never the only signal (spec §2: visible labels for idle, listening, processing, waiting for approval, executing, finished).

| State | Mark | Label |
|---|---|---|
| Idle | Line at rest, dim brass | Ready |
| Listening (E1) | Dots brighten with input level | Listening |
| Processing | Line traces around the grid | Working |
| Waiting for approval | Line stops, grid outlined | Waiting for your approval |
| Executing | Line fills progressively | Doing it now |
| Finished | Loop closes once | Done |
| Paused | Mark greyed, red bar | Paused |
| Locked | Mark hidden | Locked |

With Windows "Animation effects" off, states change without motion.

### 9.4 Main window

```
┌────────────────────────────────────────────────────────────────────────────────┐
│ [kolam] Eva   Ready                                  [Lock]  [Pause everything] │
├────────────┬───────────────────────────────────────────┬───────────────────────┤
│ Home       │ Today                                     │ Waiting for you       │
│ Approvals 1│                                           │  Reminder, 5:00 PM    │
│ Reminders  │ You  remind me to call the bank at 5      │  [Review]             │
│ Activity   │ Eva  5 AM or 5 PM?                        │                       │
│ Privacy    │ You  5 pm                                 │ Today                 │
│ Settings   │ Eva  I've prepared a reminder. Review it  │  5:00 PM Call the bank│
│            │      in the approval window.              │                       │
│            │                                           │ What Eva can use      │
│            │                                           │  Microphone      Off  │
│            │                                           │  Screen          Off  │
│            │                                           │  Files           Off  │
│            │                                           │  Cloud AI        Off  │
│            │                                           │  Remote access   Off  │
│            ├───────────────────────────────────────────┤  Memory          Off  │
│            │ [ Type a request                    ][Send]│  Chat history  Session│
└────────────┴───────────────────────────────────────────┴───────────────────────┘
```

The "What Eva can use" strip is always visible. It is the personal equivalent of the spec §6B requirement to always show input scope, model location, network policy and storage behaviour. Unbuilt capabilities read "Off, not available in this build", never a working-looking toggle.

### 9.5 Compact overlay (tray or a configurable global shortcut)

The default shortcut is **Win+Alt+E**. Ctrl+Alt combinations clash with AltGr keyboard layouts and Ctrl+Shift combinations with code editors, so Settings offers Win+Alt+E, Ctrl+Alt+Space and Ctrl+Shift+Space only. Registration uses `RegisterHotKey` with `MOD_NOREPEAT` on the main window. If Windows refuses it, Settings says so and suggests another choice instead of failing silently. Win+Alt+E registered on this PC during the E0 launch.

```
┌───────────────────────────────────────────────────────────────┐
│ [kolam] Ready          [Stop] [Lock] [Open] [Pause everything] │
│ [ Ask Eva                                             ][Send] │
│ Eva's reply, plain text                                       │
└───────────────────────────────────────────────────────────────┘
```

Push-to-talk and the microphone state appear here in E1; in E0 they are absent rather than disabled-looking.

### 9.6 Approval window (paper surface, separate native window)

```
┌─ Eva approval ─────────────────────────────────────────────────────┐
│ Create a reminder?                                                  │
│                                                                     │
│ Reminder        Call the bank                                       │
│ When            Today, 21 Dec 2026, 5:00 PM (Asia/Kolkata)          │
│ Repeats         No                                                  │
│ Where it shows  In Eva on this PC, while Eva is running             │
│ Data shared     Nothing leaves this PC                              │
│ Cost            None                                                │
│ Requested from  Typed on this PC                                    │
│ Request         7F3K-92QD-W1M4                                      │
│                                                                     │
│ Expires in 1:54                                                     │
│ Demo confirmation. Device verification with Windows Hello comes in  │
│ milestone E1.                                                       │
│                                          [ Deny ]  [ Approve once ] │
└─────────────────────────────────────────────────────────────────────┘
```

- Opens as its own top-level window, never inside the chat.
- Initial focus is on **Deny**. **Approve once** arms after 1 s, so a double-click or a keystroke already in flight cannot approve.
- No field comes from model prose; each line is a typed field through a fixed template.
- On expiry the window greys out and reads "This request expired. Nothing was changed."

### 9.7 Other screens

- **Approvals inbox:** initiating device, action, exact target, data shared, cost, expiry countdown, Approve once / Deny (spec §2).
- **Reminders:** upcoming, delivered, missed; cancel is itself an approved action.
- **Activity:** timestamp, device, action, decision, outcome, receipt id, error status. Never content.
- **Privacy:** device list, each capability with its real state, folder boundaries (E5), cloud routing (E2), delete history, remote kill switch (E3/E5). Each unbuilt control reads "Not available in this build".
- **Settings, Get Android app:** "Android release unavailable" until a verified signed release exists (spec §8).

### 9.8 Accessibility and copy

- Full keyboard operation, visible focus ring (lamp brass, 2 px), logical tab order, accessible names on every control, minimum 40 × 40 px targets, high-contrast mode honoured, no information by colour alone.
- Tamil text must render with correct shaping (Qt uses HarfBuzz). An automated test checks the bundled font loads and covers the Tamil block; shaping itself is checked by eye with synthetic Tamil strings in the manual Windows checklist.
- Copy: plain verbs, sentence case. Buttons say exactly what happens ("Approve once", "Deny", "Pause everything") and results reuse the verb ("Approved once", "Denied"). Errors say what happened and what to do, without apology. Lock-screen and notification text says only "Review a request in Eva." (spec §2).

Clickable mockups can be produced before the E0 UI is built if the owner wants to react to the look first.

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

Resource policy on this PC (11.7 GB RAM, RTX 2050 4 GB): one heavy model resident at a time; models unload after idle; never switch to paid cloud processing automatically; spending starts disabled (spec §7).

---

## 13. Quality attributes

| Attribute | Target (E0) | How it is checked | E0 result (see `TEST_REPORT.md`) |
|---|---|---|---|
| Idle CPU | < 1 % | Measured on the running app | 0.13 % of all 12 logical CPUs (1.6 % of one core), from the 1 s scheduler tick |
| Memory | < 250 MB without models | Measured | 97 MB working set, 50 MB private |
| Startup to tray | < 3 s | Measured | 1.0 s from launch to `app.started` |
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
| D4 | Emergency pause and reminders | Not specified | Pause cancels approvals and blocks actions; reminder cards still display | My call |
| D5 | Time zone change | Not specified | Reminders keep their original zone; re-anchoring needs fresh approval | My call |
| D6 | Chat history in E0 | "if enabled" | Session-only in E0; persistent encrypted history arrives with E2 chat | My call, avoids a toggle with nothing behind it |
| D7 | Get Android app panel | E3 | Panel shown from E0, reading "Android release unavailable" | My call, matches the spec's required wording |
| D8 | Local approval expiry | "short" | 120 s local, 60 s remote | My call |
| D9 | Activity retention | Not specified | 90 days default, owner adjustable, delete control | My call |
| D10 | Visual identity | Not specified | Ink/paper surfaces, lamp brass, kolam presence mark, Mukta Malar | Built in E0; owner may redirect |
| D11 | Qt package | PySide6 | PySide6-Essentials (same Qt, fewer modules) | My call in E0: smaller install, nothing E0 needs is missing |
| D12 | Global shortcut | Not specified | Win+Alt+E by default, two alternatives | My call in E0 (§9.5) |
| D13 | Policy rule order | — | Deployment profile checked before the registry | Changed in E0 (§6.3) |
| D14 | Activity retention | Not specified | 90 days, fixed in E0; owner-adjustable period later | E0 builds the fixed period only |
| D15 | Lock in E0 | Local unlock | Lock hides content, but anyone at the PC can unlock until Windows Hello (E1) | Labelled on the lock screen |
| D16 | Data folder in Settings | Not specified | Shown as `%LOCALAPPDATA%\...` so screenshots and screen shares don't reveal the Windows account name | My call in E0 |
