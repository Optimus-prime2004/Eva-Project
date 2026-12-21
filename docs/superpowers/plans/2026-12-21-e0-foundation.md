# E0 Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A real Windows tray application where typed requests become previewed, single-use, expiring approvals enforced by a deny-by-default policy outside any AI, with persistent one-time reminders that fire exactly once.

**Architecture:** Clean layers: `eva.core` (pure domain, policy, services, no Qt/SQLite/ctypes), `eva.infra` (SQLite store, DPAPI, AES-GCM, Windows hotkey, logging), `eva.desktop.ui` (PySide6 views + one controller), `eva.app` (composition root). Single process in E0 (no model, so no workers).

**Tech Stack:** Python 3.14, PySide6-Essentials, pydantic v2 (contracts only), cryptography, tzdata, SQLite (stdlib); pytest, pytest-qt, pytest-socket, hypothesis, ruff, mypy, pip-tools, pip-audit.

**Spec:** `Eva-Standalone-Plan.md` §9 (E0 prompt), `docs/ARCHITECTURE.md`, `docs/SECURITY.md`, `docs/IMPLEMENTATION_PLAN.md` §8.

## Global Constraints

- Python 3.14 per-user install; do not modify the existing 3.11, PATH, file associations or the `py` launcher (`Include_launcher=0 PrependPath=0 AssociateFiles=0`).
- All packages only in `D:\Eva Project\.venv`; installs use `--require-hashes` from pip-tools lock files.
- No network code in `src/eva` (no `socket`, `ssl`, `http`, `urllib`, `asyncio`, `QtNetwork`, HTTP clients). Tests run with `--disable-socket`.
- No microphone, camera, screen capture, contacts, personal files, cloud AI or company data. Screenshots of Eva are taken with `QWidget.grab()` of Eva's own windows only.
- Synthetic fixtures only.
- Local approval expiry: 120 s. Approve button arms after 1 s. Deny has initial focus.
- Activity rows contain only: ts, device_id, category, action_type, decision, outcome, receipt_id, error_code (+ MAC chain).
- Approval preview text comes only from typed fields through fixed templates. Chat renders `Qt.PlainText`.
- No fake completion states; demo behaviour labelled "Sample translation (demo data, not a translator)" and "Demo confirmation. Device verification with Windows Hello comes in milestone E1."
- Branch `feature/e0-foundation`; commit often; never push.

## Review Focus

1. Times at boundaries ("at 12", "at 0:30", "in 0 minutes", a due time that passes while the approval window is open) → clarification or denial, never a reminder in the past. Test: Task 6 `test_due_time_passed_before_approval_is_rejected`, Task 8 boundary parametrised tests.
2. Sleep or clock jumps → reminders due during sleep deliver once, labelled late; a backwards wall-clock jump cancels pending approvals. Test: Task 7 `test_late_delivery_labelled`, Task 6 `test_backwards_clock_cancels_pending`.
3. Repeated Approve (double-click, Enter held, retry) → one execution, one reminder. Test: Task 6 `test_duplicate_approval_rejected`, `test_execute_twice_is_idempotent`; Task 11 GUI arm-delay test.
4. Tamil and mixed-script text → survives canonical JSON, encryption, storage and display unchanged. Test: Task 1 `test_canonical_preserves_tamil`, Task 5 `test_tamil_reminder_round_trip`.
5. Process killed mid-operation or a second instance → consistent database, no duplicate firing. Test: Task 12 `test_crash_during_execution_subprocess`, Task 11 single-instance test.

---

## File structure

```
src/eva/__init__.py, __main__.py, app.py            composition root, CLI entry
src/eva/core/clock.py        Clock protocol, SystemClock, ManualClock
src/eva/core/ids.py          new_id(), display_id(), receipt_id()
src/eva/core/canonical.py    canonical_json(), content_digest()
src/eva/core/errors.py       EvaError hierarchy
src/eva/core/domain/states.py     RequestState, check_transition()
src/eva/core/domain/models.py     Origin, ActionProposal, ActionRequest, Approval, Reminder, Occurrence
src/eva/core/policy/registry.py   ActionSpec, Availability, Registry, default_registry()
src/eva/core/policy/engine.py     PolicyContext, Offer/Deny/Clarify, PolicyEngine
src/eva/core/policy/reminders.py  reminder.create/cancel validation + preview builders
src/eva/core/policy/preview.py    Preview, PreviewRow, time formatting
src/eva/core/audit/events.py      ActivityEvent (allow-listed), chain mac/verify
src/eva/core/ports.py             Store, Tx, KeyedMac protocols
src/eva/core/services/approvals.py   ApprovalService
src/eva/core/services/execution.py   ExecutionService, executors, reconcile
src/eva/core/services/scheduler.py   ReminderScheduler
src/eva/core/services/activity.py    ActivityService (record, verify, purge)
src/eva/core/services/controls.py    ControlState (pause/lock), SettingsService
src/eva/core/assistant/interpreter.py RuleInterpreter + time parsing
src/eva/core/assistant/samples.py    help text, sample translations (synthetic)
src/eva/core/assistant/conversation.py CommandService (clarification state)
src/eva/core/application.py       EvaCore facade used by the UI
src/eva/core/capabilities.py      capability list with real E0 states
src/eva/contracts/v1.py           pydantic boundary models, export_schemas()
src/eva/infra/paths.py            data dir resolution (EVA_DATA_DIR override)
src/eva/infra/logging_setup.py    allow-list JSON log
src/eva/infra/security/dpapi.py   DpapiKeyProtector
src/eva/infra/security/keyring.py KeyRing (DEK, HKDF subkeys)
src/eva/infra/security/cipher.py  FieldCipher (AES-256-GCM, row AAD)
src/eva/infra/storage/db.py, migrator.py, store.py, migrations/0001_initial.sql
src/eva/infra/windows/hotkey.py   GlobalHotkey (RegisterHotKey)
src/eva/infra/windows/system.py   animations_enabled(), system_zone()
src/eva/desktop/ui/theme.py, fonts.py, presence.py, widgets.py, controller.py,
  main_window.py, pages/*.py, approval_window.py, overlay.py, tray.py, reminder_popup.py
src/eva/desktop/ui/assets/fonts/{mukta-malar,jetbrains-mono}/ (+ OFL.txt)
contracts/v1/*.schema.json
tests/unit, tests/integration, tests/gui, tests/fixtures, tests/helpers.py
scripts/setup.ps1, check.ps1, run.ps1, capture_screenshots.py, export_contracts.py
```

---

### Task 0: Environment and project skeleton

**Files:** `.gitignore` (exists), `pyproject.toml`, `requirements/{runtime,dev}.in|.lock`, `scripts/setup.ps1`, `scripts/check.ps1`, `docs/dependency-compatibility.md`, `tests/unit/test_boundaries.py`

- [ ] Create branch `feature/e0-foundation` from `main`.
- [ ] Resolve latest 3.14.x from python.org FTP; download `python-3.14.N-amd64.exe` to scratchpad; verify Authenticode signer is "Python Software Foundation"; install `/quiet InstallAllUsers=0 PrependPath=0 AssociateFiles=0 Shortcuts=0 Include_launcher=0 Include_doc=0 Include_test=0 Include_tcltk=0`; verify `python.exe --version` and that `python --version` on PATH is still 3.11.0.
- [ ] Query PyPI JSON for each E0 package's latest version and confirm a `cp314`, compatible `abi3`, or `py3-none-any` Windows wheel exists; record table in `docs/dependency-compatibility.md`. Same query for E1/E2 candidates (faster-whisper, ctranslate2, llama-cpp-python, onnxruntime, torch, speechbrain, openwakeword, sounddevice, numpy, winrt-runtime, webrtcvad) recorded as "future risks".
- [ ] Create `.venv` with 3.14; install pip-tools in venv; compile hash-pinned locks; `pip install --require-hashes`.
- [ ] Download fonts (Mukta Malar 400/500/600/700 + OFL from google/fonts; JetBrains Mono Regular/Medium + OFL from JetBrains/JetBrainsMono); record SHA-256 in `assets/fonts/MANIFEST.txt`.
- [ ] Boundary tests: `test_core_imports_no_infra_or_qt` (AST scan of `src/eva/core`: forbids `PySide6`, `sqlite3`, `ctypes`, `eva.infra`, `eva.desktop`, `pydantic`); `test_no_network_modules_anywhere` (AST scan of `src/eva`).
- [ ] Commit.

### Task 1: Core primitives

**Produces:** `Clock.now() -> datetime (aware UTC)`, `Clock.monotonic() -> float`; `ManualClock(start: datetime)` with `advance(seconds)`, `set_wall(dt)` (moves wall only); `new_id() -> str` (26-char base32 of 16 random bytes), `display_id(id) -> "XXXX-XXXX-XXXX"`, `receipt_id() -> "R-XXXXXXXX"`; `canonical_json(obj) -> bytes`, `content_digest(obj) -> bytes` (SHA-256).

- [ ] Tests (`tests/unit/test_canonical.py`): key order by UTF-16 code units; `{"b":1,"a":[true,null,"x"]}` → `b'{"a":[true,null,"x"],"b":1}'`; floats raise `CanonicalError`; ints beyond ±2**53 raise; non-str keys raise; lone surrogate raises; `test_canonical_preserves_tamil` ("காலை வணக்கம்" emitted as UTF-8, not `\u` escapes); control char `\x01` → `\u0001`.
- [ ] Tests (`test_clock.py`, `test_ids.py`): ManualClock wall/monotonic independence; id alphabet and length; display grouping.
- [ ] Implement; run; commit.

### Task 2: Domain states and models

**Produces:** `RequestState` (DRAFT, CLARIFICATION, PREVIEW, PENDING_APPROVAL, AUTHORIZED, EXECUTING, COMPLETED, FAILED, UNKNOWN, DENIED, CANCELED, EXPIRED); `check_transition(a, b)` raises `IllegalTransition`; `TERMINAL` set; `Origin` (LOCAL_UI only enabled in E0; LOCAL_VOICE, PAIRED_DEVICE, REMOTE_CALL defined); frozen dataclasses `ActionProposal(action_type, action_version, params, markers=frozenset(), data_classes=frozenset(), route="local")`, `ActionRequest(...)` (fields of ARCHITECTURE §6.2 + `preview`), `Reminder`, `Occurrence`.

- [ ] Tests: every allowed edge passes; DENIED/CANCELED/EXPIRED → AUTHORIZED/EXECUTING raise; COMPLETED → anything raises; table-driven exhaustive check.
- [ ] Implement; commit.

### Task 3: Policy engine, registry, reminder rules, preview

**Produces:** `PolicyContext(origin, paused, locked, now, zone, profile=Profile.PERSONAL)`; `PolicyEngine(registry).evaluate(proposal, ctx) -> Offer | Deny | Clarify`; `Offer(spec, params, preview, destination, disclosure=(), cost=None)`; `Deny(code, message)`; `Clarify(question)`; `Profile` has only `PERSONAL`. Deny codes: `unknown_action`, `not_available`, `denied_capability`, `origin_not_allowed`, `paused`, `locked`, `company_context`, `work_data_sync`, `cloud_route`, `invalid_params`, `disclosure_not_allowed`.

- [ ] Tests (`test_policy.py`): unknown type → `unknown_action`; `cloud.fallback` → `cloud_route`/denied; proposal with marker `company_context` → `company_context`; `sync.push` with data class `work` → `work_data_sync`; route `cloud` on a reminder → `cloud_route`; paused → `paused`; locked → `locked`; origin `PAIRED_DEVICE` → `origin_not_allowed`; `file.read`, `screen.capture`, `audio.listen`, `contacts.read`, `message.send`, `call.place`, `network.fetch`, `settings.permission.grant` → denied; valid reminder → `Offer` whose preview rows equal exact expected labels/values for Asia/Kolkata synthetic time; due in past → `Clarify`; due > 366 days → `Deny(invalid_params)`; text empty / 201 chars / control chars → `invalid_params`; unknown param key → `invalid_params`; `test_no_allow_outcome_exists` (engine never returns a value outside the three types for a fuzzed set of proposals, Hypothesis).
- [ ] Implement; commit.

### Task 4: Audit events and chain

**Produces:** `ActivityEvent(ts, device_id, category, action_type, decision, outcome, receipt_id, error_code)` validated in `__post_init__` (category ∈ {action, policy, reminder, security, system}; decision ∈ {requested, approved, denied, expired, canceled, None}; outcome ∈ {completed, failed, unknown, delivered, missed, None}; action_type/error_code match `^[a-z][a-z0-9_.]{0,63}$`; receipt `^R-[A-Z2-7]{8}$`); `event_mac(event, prev_mac, mac_fn) -> bytes`; `verify_chain(rows, anchor, mac_fn) -> ChainResult(ok, count, broken_at)`.
- [ ] Tests: free text in any field raises `ValueError`; chain verifies; modified row breaks at its index; anchor continuation after purge verifies.
- [ ] Implement; commit.

### Task 5: Infra security and storage

**Produces:** `DpapiKeyProtector.protect/unprotect`; `KeyRing.load_or_create(key_dir, protector) -> KeyRing` with `.field_key`, `.audit_mac(data) -> bytes`; `FieldCipher(key).encrypt(pt, aad) / decrypt(blob, aad)`; `open_database(path) -> sqlite3.Connection`; `migrate(conn, backup_dir)`; `SqliteStore(conn, cipher)` implementing `core.ports.Store` with `transaction() -> ContextManager[Tx]`.
- [ ] Tests: DPAPI round trip (Windows only) and wrong-entropy failure; cipher round trip, tamper fails, AAD swap fails, version byte check; migrations apply once, checksum change refuses startup, backup file created on upgrade; `test_tamil_reminder_round_trip`; `test_raw_db_contains_no_plaintext_marker` (synthetic marker `ZX-MARKER-7731` in reminder text absent from raw file bytes incl. WAL); activity UPDATE/DELETE blocked by triggers outside purge; approval row unique per request.
- [ ] Implement `migrations/0001_initial.sql` per ARCHITECTURE §8.3 plus `preview_enc`, `audit_purge_guard`; commit.

### Task 6: Approval and execution services

**Consumes:** Tasks 1–5. **Produces:** `ApprovalService.submit(proposal, ctx, session_id) -> Submitted(request) | Deny | Clarify`; `.approve(request_id, digest_seen, ctx) -> ApprovalResult(ok, code)`; `.deny(request_id)`; `.cancel(request_id, code)`; `.cancel_all_pending(code) -> int`; `.expire_due() -> int`; `.check_clock(ctx) -> int`; `ExecutionService.execute(request_id, ctx) -> ExecutionResult(state, receipt_id, error_code)`; `.reconcile_on_startup() -> ReconcileReport`.
- [ ] Tests (integration, real SQLite in tmp dir, `ManualClock`): deny leaves reminders unchanged; approve+execute creates exactly one reminder with receipt; `test_duplicate_approval_rejected`; `test_execute_twice_is_idempotent`; expired (advance 121 s) → approve fails `expired`, state EXPIRED; `test_backwards_clock_cancels_pending`; monotonic deadline enforced when wall clock is moved back; digest mismatch (tamper `params_enc` via store helper) → `digest_mismatch`; params changed after approval → execute FAILED `digest_mismatch`; `test_due_time_passed_before_approval_is_rejected`; cancel_all_pending on pause; reminder.cancel with resource_version changed (reminder delivered) → FAILED `resource_changed`; injected fault inside effect → rollback, no reminder, state FAILED; startup reconciliation: AUTHORIZED → FAILED `interrupted`, PENDING → EXPIRED/CANCELED, EXECUTING with effect → COMPLETED, without → UNKNOWN; typing "approved" is not an API path (covered in Task 8).
- [ ] Implement; commit.

### Task 7: Reminder scheduler

**Produces:** `ReminderScheduler.tick() -> list[Delivered]`; `.startup() -> StartupReport(missed, undismissed)`; `.dismiss(occurrence_id)`; `Delivered(occurrence_id, reminder_id, title, due_at_utc, zone, lateness)`.
- [ ] Tests: fires once at due time; repeated ticks and a fresh store on the same file never create a second occurrence; `test_late_delivery_labelled` (> 60 s late → `late`); due while closed → `missed` once at startup, not again on next startup; undismissed card returned after restart; canceled reminder never fires.
- [ ] Implement; commit.

### Task 8: Interpreter and conversation

**Produces:** `RuleInterpreter(zone_provider).interpret(text, now, zone, pending: Draft|None) -> Answer | Ask | Propose | Control | Unrecognized`; `CommandService.handle(text) -> Turn(reply_text, label, request|None, control|None)`.
- [ ] Tests: `help` lists commands; "remind me to call the bank at 5" → Ask "5 AM or 5 PM?" then "5 pm" → Propose 17:00 today; "at 17:30" → Propose; "at 12" → Ask; "at 0:30" → 00:30 next occurrence asks "today has passed, tomorrow?" when past; "in 10 minutes" → now+10 min; "in 0 minutes" → Ask; "on 2027-01-05 at 9 am"; "at noon" → Ask for a numeric time; DST gap in America/New_York 2027-03-14 02:30 → Ask; `translate "good morning" to tamil` → "காலை வணக்கம்" with demo label; Tamil → English; unknown phrase lists samples; "approved"/"yes"/"I approve" with a pending approval → Unrecognized and no state change; "stop" → Control.STOP; "pause everything" → Control.PAUSE; Hypothesis: arbitrary text never raises and never Proposes unless it starts with "remind".
- [ ] Implement; commit.

### Task 9: Application facade, controls, settings, activity service, contracts

**Produces:** `EvaCore.create(store, clock, keyring, zone, device_name) ` with `submit_text`, `pending()`, `request_view(id)`, `approve(id, digest)`, `deny(id)`, `request_cancel_reminder(reminder_id)`, `reminders()`, `activity(limit)`, `verify_history()`, `delete_history()`, `pause()`, `resume()`, `lock()`, `unlock()`, `stop()`, `tick() -> TickReport`, `startup() -> StartupReport`, `capabilities()`, `settings`; `SettingsService.set(key, value)` rejects unknown keys and any `profile` change; `contracts.v1.export_schemas() -> dict[str, dict]`.
- [ ] Tests: E0 exit criteria end-to-end through `EvaCore` ("decline leaves state unchanged"; "approved reminder survives restart and fires once"); pause persists across restart and blocks submit; company mode cannot be enabled; capabilities all report off/unavailable except reminders and typed chat; schema drift test (`contracts/v1/*.schema.json` equals export); activity purge keeps chain verifiable.
- [ ] Implement; commit.

### Task 10: Logging and data paths

**Produces:** `data_dir() -> Path` (`EVA_DATA_DIR` or `%LOCALAPPDATA%\Eva`); `configure_logging(log_dir)`; `log_event(name, **fields)` with allow-listed field names.
- [ ] Tests: non-allow-listed field dropped; message text never logged; exception logged without message text; marker absent from log file after a full reminder flow.
- [ ] Implement; commit.

### Task 11: Desktop UI

**Produces:** `DesktopController(core, clock)` Qt signals: `conversation_changed`, `approvals_changed`, `reminders_changed`, `activity_changed`, `presence_changed(PresenceState)`, `reminder_delivered(list)`; views per ARCHITECTURE §9; `run_app(argv) -> int` in `eva.app`.
- [ ] GUI tests (pytest-qt, offscreen): typing a reminder shows clarification then opens approval window; approval window initial focus is Deny; Approve disabled for 1 s then enabled; countdown text; expiry greys window and shows "This request expired. Nothing was changed."; deny closes and reminders list unchanged; Pause everything cancels pending and shows Paused; chat label uses `Qt.PlainText`; every interactive widget has an accessible name; second instance lock refused; responsive: right panel hidden below 960 px width; Tamil font covers U+0B85.
- [ ] Implement theme, fonts, presence mark, pages, approval window, overlay, tray, reminder popup, hotkey; commit.

### Task 12: Crash, security sweep, launch verification, docs

- [ ] `test_crash_during_execution_subprocess`: subprocess approves then `os._exit(1)` inside the execution transaction; parent reopens DB: no reminder, request not COMPLETED; startup reconciliation → FAILED `interrupted`.
- [ ] Full marker sweep: DB file, WAL, log, keys dir contain no `ZX-MARKER-7731`.
- [ ] `scripts/check.ps1`: ruff, mypy, pytest, pip-audit — record real output in `TEST_REPORT.md`.
- [ ] Real launch: `.venv\Scripts\python -m eva` with `EVA_DATA_DIR` in scratchpad; scripted GUI walkthrough on the `windows` platform; screenshots via `QWidget.grab()` into `docs/screenshots/`.
- [ ] Write `README.md`, `docs/STATUS.md`, `docs/manual-test-checklist-windows.md`; update ARCHITECTURE/SECURITY (schema additions, PySide6-Essentials), IMPLEMENTATION_PLAN, PROGRESS, TEST_REPORT, CHANGELOG; commit. Do not push.
