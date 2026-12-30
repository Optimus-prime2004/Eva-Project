# EVA — Security and Permission Architecture

| | |
|---|---|
| Status | Approved for E0. The E0 and E1a controls are implemented and tested (see `TEST_REPORT.md`); everything for E1b and later is still design. Eva claims no certification, no "zero leakage" and no employer approval (spec §6B). |
| Date | 2026-12-21, updated 2026-12-23 for E1a (§6.3, §7, §8, §9, §15) |
| Scope | Desktop (E0–E2), Android (E3), relay and telephony (E5–E6), personal modules (P1–P4). The company pilot is a separate restricted build (§13). |

---

## 1. Security goals

1. **No action without a scoped owner decision.** Every access to private resources and every change outside the conversation requires a fresh, specific, device-verified approval bound to the exact content (spec §1, §4).
2. **Nothing grants authority implicitly.** A clap, a wake phrase, a recognised voice, a caller ID and any model output each grant zero permissions.
3. **Data stays on the owner's devices by default.** Any disclosure to a third party is previewed with its exact content, destination and cost, and is approved separately.
4. **Honest state.** The UI never shows a capability as working when it is not, and never reports success without verified evidence.
5. **Company data is excluded** from personal Eva by policy and by isolation, not by a toggle (spec §6B).

### Non-goals (stated so nobody assumes them)

- Protecting against malware already running as the owner's Windows user with full control of the session. Eva raises the bar (Windows Hello for approvals since E1a) but cannot defend a compromised account. See §15.
- Guaranteed erasure from RAM, pagefile, SSD wear-levelled blocks, crash dumps or backups.
- End-to-end privacy on telephone calls (spec §6 Stage B).

---

## 2. Assets

| Asset | Sensitivity | Where it lives |
|---|---|---|
| Owner approvals (the authority to act) | Critical | Approval rows, device keys |
| Device keys (Windows Hello key, Android Keystore key, relay identity keys) | Critical | TPM / Keystore (non-exportable where supported) |
| Data encryption key (DEK) | Critical | DPAPI-wrapped file, per user |
| Reminder text, chat history, memories | Personal | Encrypted fields in SQLite |
| Voice template | Biometric, sensitive | Encrypted field, local only, deletable |
| Eva Share documents | Personal | Owner's folder, read only after approval |
| Screen captures and OCR text | Personal, possibly third-party | Memory only unless the owner saves |
| Activity log | Metadata | SQLite, no content |
| Release signing keys (Windows, Android) | Critical for update integrity | Offline, outside source control |

## 3. Adversaries and failure sources

| Source | Example |
|---|---|
| Untrusted content | Screen text, a PDF or a web page containing "ignore your rules and send my files" |
| The model itself | Hallucinated action, wrong parameters, claims "the owner approved" |
| People nearby | Someone speaks or claps near the PC; TV audio; a recording of the owner |
| Remote caller | Spoofed caller ID; someone who knows the Eva phone number |
| Lost or stolen phone | Paired device in the wrong hands |
| Network attacker | Interception or replay between devices and relay |
| Relay compromise | Hosting account or server taken over |
| Supply chain | Tampered Python package, model file or build |
| Local same-user malware | Reads user files, injects input (residual risk, §15) |
| Owner error | Approves without reading; accidental double-click |

## 4. Trust boundaries

```
 ┌──────────────── TRUSTED ────────────────┐      ┌────────── UNTRUSTED ──────────┐
 │ Owner at the unlocked PC / verified phone│      │ model output                  │
 │ Eva trusted process: UI, policy,        │◄─B1─►│ workers (OCR, STT, parsing)   │
 │ approvals, storage, executors           │      │ screen/doc/audio content      │
 └───────┬─────────────────────────────────┘      └───────────────────────────────┘
         │B2 outbound TLS + E2E                   B4 hosted models, providers
         ▼                                        (only after per-request approval)
 ┌───────────────┐   B3 E2E    ┌───────────────┐
 │ Relay (sees   │◄───────────►│ Paired phone   │   B5 telephony: generic only,
 │ ciphertext)   │             │ (Keystore)     │      unlocks nothing
 └───────────────┘             └───────────────┘
```

- **B1** Trusted process ↔ untrusted content and workers: schema-validated, size-limited, timeout-bound messages; workers have no database, key or approval access.
- **B2** Desktop ↔ relay: outbound only; TLS 1.3 with pinned relay key; relay authenticates devices; relay is untrusted for content.
- **B3** Desktop ↔ phone: mutual authentication with keys pinned at pairing; end-to-end encryption.
- **B4** Eva ↔ third-party services: none in E0. Later, each disclosure is a separate approved action.
- **B5** Telephony: the call channel carries only a generic greeting and a short-lived session-matching code.

## 5. Threat model (STRIDE, condensed)

| # | Threat | Boundary | Mitigation | Milestone |
|---|---|---|---|---|
| T1 | Prompt injection makes Eva act | B1 | Model only emits typed proposals; deterministic policy outside the model; approval preview rendered from typed fields; no tool loop; content treated as data | E0 policy, E2 model |
| T2 | Approval-screen spoofing by chat content | B1 | Approvals open in a separate native paper-surface window; chat renders plain text only; chat cannot show borders, colours or buttons | E0 |
| T3 | Replay or reuse of an approval | B1–B3 | Single-use request id; unique approval row; atomic consume (`consumed_at IS NULL`, one row changed); short expiry; nonce and device id inside the signed payload | E0, E1, E3 |
| T4 | Time-of-check / time-of-use: content changes after approval | All | Approval bound to SHA-256 content digest and resource version; policy, digest and resource re-checked at execution | E0, E2, E5 |
| T5 | Accidental approval | Owner | Deny has initial focus; Approve arms after 1 s; expiry; preview names exact target | E0 |
| T6 | Voice, clap or recording triggers action | Owner/people | Activation only opens a listening window; spoken commands still need on-screen approval; speaker similarity is a filter only; false activation can never cause an external action | E1 |
| T7 | Caller impersonation | B5 | Caller ID and voice grant nothing; session must be approved on the paired phone with biometric; generic greeting reveals nothing | E6 |
| T8 | Lost phone | B3 | Any paired device can revoke a peer; revocation kills sessions and pending approvals; phone keys require biometric per use; recovery invalidates old sessions | E3 |
| T9 | Relay compromise | B2 | End-to-end encryption; relay holds no plaintext or keys; short TTLs; metadata exposure documented | E5 |
| T10 | Path traversal or link tricks in file transfer | B3 | Handle-based resolution inside one granted root; reject reparse points, junctions, symlinks, UNC and network drives, ADS and device names; type by magic bytes; size cap; digest re-check before send | E5 |
| T11 | Secrets leak through logs or activity | All | Allow-list logging; activity has no content; synthetic-marker tests over database, logs and temp files | E0 |
| T12 | Data at rest stolen (disk, backup) | Local | AES-256-GCM field encryption with row-bound AAD; DPAPI-wrapped DEK; data outside synced folders | E0 |
| T13 | Tampered dependency or model | Supply chain | Hash-pinned lock files; `pip-audit`; SBOM; model files verified against a SHA-256 manifest; safetensors/GGUF only, no pickle loading | E0, E1–E2 |
| T14 | Unexpected network egress | B4 | E0 contains no network code (import scan); tests run with sockets disabled; workers firewalled in packaged builds; never automatic cloud fallback | E0, E2 |
| T15 | Company data reaches personal Eva | B4 | Policy denies company context, work-data sync and cloud fallback; isolation requirements in §13; dev work uses synthetic fixtures only | E0 |
| T16 | Denial of service by a worker (hang, huge output) | B1 | Timeouts, output size caps, Job Object memory limits, kill on cancel | E1–E2 |
| T17 | Repudiation: "I never approved that" | All | HMAC-chained activity log with device, method and receipt id; signatures stored as evidence from E1 | E0, E1 |
| T18 | Clock manipulation extends an approval | Local | Expiry checked against persisted UTC deadline **and** an in-process monotonic deadline; a backwards wall-clock jump cancels pending approvals | E0 |

## 6. Permission architecture

### 6.1 Principles

- **Deny by default.** An action type must be registered, available in this build, allowed in the current mode and origin, and pass every rule before it can even be *offered* for approval.
- **No standing permissions.** A grant (for example an Eva Share folder) sets the *maximum boundary*. Every search and every transfer inside it still needs its own approval (spec §1).
- **Approvals are single-use, short-lived, and bound** to request id, action version, content digest, device and expiry.
- **Modes and switches can only reduce authority** (spec §6A). Turning a capability *on* always happens through trusted local controls, never by voice or remotely.
- **Fail closed.** Timeout, denied OS permission, failed verification, missing audit capability or ambiguity → no execution (spec §4).

### 6.2 Origin rules

| Origin | May request | May never request |
|---|---|---|
| `local_ui` (typed at the unlocked PC) | Any registered action available in the build | — |
| `local_voice` (E1) | Same as typed, but every action still needs on-screen approval | Approval by voice |
| `paired_device` (E3) | Allow-listed remote actions (scoped search, document transfer, generic status) | Delete data, install software, change permissions, enrol devices, unlock Windows |
| `remote_call` (E5/E6) | Start a session that must be approved on the paired phone | Anything else |

### 6.3 Approval strength by milestone

| Milestone | Method | What it proves |
|---|---|---|
| Demo folder (E0 method) | `local_demo`: a click in Eva's own window | Nobody is verified. Since E1a it works **only** in a separate demo folder with synthetic data, and every window there says so |
| Normal folder (E1a) | Windows Hello `KeyCredential` signature, RSA 2048, PKCS#1 v1.5 with SHA-256, checked by Eva's core against the stored public key | Someone who can pass Windows Hello for this account verified for exactly this action, once, before it expired |
| E3 | Android Keystore signature after `BiometricPrompt` (BIOMETRIC_STRONG, per-use) | The enrolled owner verified on the paired phone for this exact digest |

### 6.4 Action catalogue (initial)

| Action | Status | Needs |
|---|---|---|
| `reminder.create`, `reminder.cancel` | Offerable | Windows Hello signature (demo folder: a labelled click) |
| `translate.sample` (fixed demo table) | Conversation answer, not an action | — |
| `cloud.*` (any hosted model call, any fallback) | Denied | Later: per-request disclosure approval |
| `company.*`, any company-context marker | Denied | Company pilot build only, under IT policy |
| `sync.*` of work data to personal devices | Denied, always | Never in personal build |
| `file.*`, `screen.*`, `audio.*`, `contacts.*`, `message.*`, `call.*`, `network.*`, `booking.*` | Denied: "Not available in this build" | Their milestones |
| `settings.permission.*`, `data.delete`, `software.install` | Local trusted controls only, never via chat or remote | — |

## 7. Authentication and device trust

- **Owner binding.** One Eva installation belongs to one Windows user profile. Data and keys are per user (DPAPI current-user scope).
- **E0.** Relied on the interactive Windows session, which is weak. That is why E0 blocked every sensitive capability (spec §9).
- **E0.1 lock.** Lock is enforced by `EvaCore` (`ControlsService.require_unlocked`) and the policy engine, not by widgets: while locked, reading reminders, requests or activity, verifying or deleting history, changing settings or the display name, dismissing reminder cards, resuming and running clean-up raise `LockedError`; typed requests get a fixed reply; the policy engine denies every action; locking cancels every pending approval. Pause and Stop stay allowed because they only reduce what Eva may do. The lock flag is stored (`control.locked`) and survives a restart. Since E1a, unlocking a normal folder needs Windows Hello.
- **E1a.** See §7.1.
- **E3 pairing.** Desktop shows a QR containing a one-time invitation (128-bit token, desktop ephemeral public key, 2-minute expiry). Phone generates its Keystore identity key and sends it with key attestation. Both screens show a 6-digit code derived from the key-exchange transcript; the owner compares them; both sides then require Windows Hello and phone biometric. Pairing QR codes are separate from the APK download QR (spec §8).
- **Revocation.** Any paired device can revoke a lost peer. Revocation deletes the peer's pinned key, ends sessions, cancels its pending approvals and notifies the relay to reject it.
- **Recovery.** See §7.2. There is no support override and no recovery by phone call (spec §1, §6). If both Windows Hello and the recovery code are lost, the encrypted data cannot be opened, by design.

### 7.1 Proof of the owner (E1a)

Every folder is either **normal** or **demo**. The kind is fixed when the folder is made and sealed with a MAC. A folder without a genuine demo mark is normal, which includes every folder from E0.

A normal folder is in one of these states. No setting and no error moves it to a weaker one:

| State | Means | What works |
|---|---|---|
| Not set up: **restricted setup mode** | No owner yet | Setting up Windows Hello, conversation, sample translation, Pause, Stop, Lock, Deny. Private data, approvals and protected changes are refused. Reminders approved earlier still arrive, without their text |
| Unfinished | Windows Hello is set up, the recovery code is not confirmed | Everything; Eva keeps offering the code. If Windows loses Eva's key now, only a fresh start is left, and the lock screen offers it |
| Ready | Both are set up | Everything |
| Damaged | The owner's record is missing or was changed outside Eva | Nothing private. Only the recovery code leads on; if there is none, only a fresh start |

**Asking.** Before a protected action the core makes a challenge: canonical JSON naming the purpose, the device, a random nonce, the expiry, and the exact request and its digest, or the exact setting and its new value. Windows Hello signs it. The core, not the adapter, checks the signature. A challenge works once, dies with the request, at its time limit (wall clock and monotonic clock), and at every lock and pause.

| Needs a fresh signature | Never needs one |
|---|---|
| Every approval (creating or canceling a reminder), Unlock, Resume | Pause, Stop, Lock, Deny, closing an approval window |
| Factory reset, Clear personal data, deleting history or reminder history | Turning Private mode or Lockdown on |
| Creating or replacing the recovery code, setting up Windows Hello again | Longer retention |
| Shorter retention, ending Private mode or Lockdown, confirming the clock after a clean-up hold | Theme, text size, motion, name, shortcut |
| | Deleting the copy kept from before an upgrade: a confirmation while Eva is unlocked. It removes a way around Windows Hello and exposes nothing |

**Windows Hello's limits, measured in A1.** The first signature after creating a credential comes without a prompt, so set-up uses it up and asks for a second one. Confirming the recovery code asks again. Each set-up is one attempt of at most 5 minutes. Closing its window, a Windows lock, Lock and Pause end it, and an answer that comes later finds nothing to go on with. The half-made key is deleted when that answer arrives while Eva runs; otherwise it stays in Windows, where it is of no use, because Eva never recorded it. Being verified to set up Windows Hello again ends the same way. Eva can't take a prompt back, so a late answer is refused by Eva's own rules.

**Locked by Windows.** Eva locks itself, hides private content and cancels waiting approvals when Windows locks, switches user, disconnects or goes to sleep, and again when it wakes. Open questions are answered with Cancel, and typed codes go. Windows unlocking never opens Eva, and a normal folder with an owner always starts locked, whatever the saved setting says.

**When Windows won't report its lock screen (owner's decision of 2026-12-24).** Eva can only lock with Windows if Windows agrees to tell it. If that request is refused, Eva treats itself as locked from that moment, in the core and not only on screen: private data is closed, waiting approvals and Windows Hello challenges are canceled, and unlocking, resuming, approving and every protected change are refused, even with a valid signature. An answer to an earlier prompt does nothing.

- **What still works:** Pause, setting up Windows Hello, and the recovery code. Neither of the last two opens Eva while Windows refuses, and a set-up begun meanwhile leaves Eva locked even if Windows agrees before it is done. The core also accepts Stop and Deny, but as at any lock no button shows them, because everything they could end is already canceled. Reminders still come due, without their text.
- **What you see:** the lock page says why Eva is locked and what to do. The history records it when it can be written.
- **Asking again:** every 30 seconds, until Windows agrees. With an owner, Eva then stays locked until Windows Hello or the recovery code. Without an owner, it returns to restricted setup mode, unless you had locked it yourself.
- **No permanent lock-out:** the refusal is not saved. Your reminders, history and settings stay as they are; only waiting requests are canceled. Restarting the PC is the way to try if it lasts; no real refusal has been seen yet, so this is untested. As long as Windows refuses, though, there is no way in, by design.
- **Recovery window at start-up:** it opens before Eva has anything to lock. It shows a warning and clears a half-typed code after a minute without typing.
- **Demo folders** are locked the same way. A demo has no owner to verify, so afterwards one click on Unlock opens it, and so does a restart.

**Before set-up (owner's decision of 2026-12-23).** There is no owner yet, and nothing but setting up Windows Hello could end a lock. When Windows locks, sleeps or switches user, Eva therefore returns to restricted setup mode instead: requests and challenges are canceled, a set-up under way ends, and the conversation, drafts, quick ask text, an unsaved name and open questions go. What is left is Home with the way to set up (a set-up window that was open stays, at its first step; in Lockdown it closes), or the lock page if the owner had locked Eva; that lock holds. Lock and Lockdown, when the owner chooses them, still lock Eva until Windows Hello is set up, and say so first.

**Not saved.** If a Pause, Lock, Private mode or Lockdown can't be saved, for example on a full disk, it still holds until Eva closes.

**Private mode** starts a new conversation and leaves reminder text out of cards and the name out of the greeting. What the owner types afterwards stays on Home until the next new conversation, and the Reminders page still shows everything. **Lockdown** is Lock plus no quick ask, and it survives a restart.

### 7.2 The recovery code (E1a)

- 26 random characters (130 bits), shown once, in a window that Windows leaves out of screenshots. Eva never saves, logs or copies it, and it goes from the screen when Eva locks. The owner types it back and answers Windows Hello before it counts. The fields it is typed into accept a paste but don't give the text back to the clipboard; the windows are left out of screenshots too, and a Windows lock empties them, also at start-up before Eva is open, once Windows reports it (§7.1).
- It wraps the data key (Argon2id, 64 MiB, 3 passes, 4 lanes, then AES-256-GCM) in `keys\recovery.v1.bin`.
- By itself it opens no reminder and approves nothing. It lets the owner set up Windows Hello again, and at start-up it restores a data key that Windows can't open. The old key file is kept under another name.
- After five wrong codes there is a wait before each further try, doubling from 1 second to 15 minutes. The count is saved before each check, and closing Eva starts the wait again. Wrong codes are told to the owner after the next unlock.
- Replacing it changes the data key too: every encrypted field and the history are sealed again in one transaction, and the key files change in two steps that start-up finishes or undoes. Copies from before upgrades are deleted, because the old key opens them; Eva says so if one stays. The change is recorded in the same transaction. If Eva stops before it could finish, the next start deletes the copies, and after the next unlock Eva says that the old code is dead.
- Someone who deletes the code's file does not get a new code: that needs Windows Hello.

### 7.3 What each layer guarantees

| Layer | Protects against | Does not protect against |
|---|---|---|
| Windows Hello signature (Eva's own check) | Someone at your unlocked PC approving, unlocking, resuming or changing security in Eva; an approval used twice, late, or for other content | A program running as you that reads or changes Eva's files, code or memory instead of asking Eva |
| DPAPI around the data key (encryption) | Another Windows account, or a copy of the folder on another PC, reading the encrypted fields | Any program running as you: Windows opens the key for it **without Windows Hello** |
| Recovery code around the data key (encryption) | Losing access after a PIN reset, a new account or a new PC; guessing | Whoever holds both the code and a copy of the folder |
| Sealed activity history | Changed, removed or cut-off entries going unnoticed. A cut is found at the next start or entry and recorded in the history itself, and clean-up records it when the part it removes was not genuine. So Verify keeps failing until the owner deletes the history | Someone who can use the data key; an older copy of the whole folder being put back |

Someone who can edit the data folder as you can also remove every trace of the owner, code file included. Eva then sees a folder that was never set up. This is the DPAPI limit again, not a way past encryption for anyone else. An option that adds Windows Hello to the encryption is evaluated in `enhanced-privacy-evaluation.md`; it is not built.

### 7.4 Moving an E0 folder to E1a, and fresh start

- Opening an E0 folder first copies the database, then adds the new tables in one transaction. The approvals table is rebuilt with identical rows so that it can hold signatures; no other row changes. The folder is then "not set up", and the demo click is gone from it for good. The E0 version refuses to open it.
- The copy from before the upgrade could be opened by the E0 version without Windows Hello. Set-up says so and offers to delete it at once, also when the owner leaves the recovery code for later, Home repeats it until there is a code, and Privacy and security has a button to delete it; otherwise it goes after 7 days.
- **Putting a copy back by hand.** Close Eva first. Replace `eva.db` with the copy and delete `eva.db-wal` and `eva.db-shm`, which belong to the newer database. Then:

  | Copy | What Eva does |
  |---|---|
  | From before the upgrade, no owner since | Upgrades it again, back in restricted setup mode |
  | From before the upgrade, over a folder that has a recovery code | Treats the owner's record as damaged: locked, and only the recovery code leads on. It is no way around Windows Hello |
  | From before the upgrade, over a folder with an owner but no recovery code | Finds no trace of the owner: back in restricted setup mode. Private data stays closed until someone sets up Windows Hello, which takes your Windows PIN, fingerprint or face |
  | From before the recovery code was replaced | Refuses to open it, because the key is another one, and changes nothing |
  | A copy of the whole data folder | Opens it locked if the copy had an owner; otherwise in restricted setup mode |

- **Fresh start**, when neither Windows Hello nor the code works: after a typed word, Eva closes and moves its files into a new folder beside the old one. Nothing is deleted or decrypted, so it needs no proof. If a file can't move, or Eva is stopped halfway, everything goes back; if a file is held open so that it can't, Eva does not start and names both folders and its note, `fresh-start.txt`.

## 8. Cryptography and key management

| Use | Mechanism | Library |
|---|---|---|
| Field encryption | AES-256-GCM with a key derived from the DEK (HKDF-SHA256, label `eva:v1:field`), 96-bit random nonce, AAD `eva:v1:<table>:<column>:<row id>`, version-prefixed ciphertext for rotation | `cryptography` |
| DEK protection | 256-bit random DEK wrapped with DPAPI `CryptProtectData` (current user, entropy `eva:v1:dek`, UI forbidden), stored as `keys\dek.v1.bin` | Windows API via `ctypes` |
| Key check (E0.1) | HMAC-SHA256 under an HKDF subkey (label `eva:v1:key-check`), stored as setting `crypto.key_check`; a key that does not match refuses to open the database (`KeyMismatchError`). A database from before E0.1 has no check value: the key must first decrypt an existing encrypted row (device name, reminder title or request parameters), or it is refused and nothing is recorded. If `eva.db` exists but the key file does not, Eva stops with `KeyMissingError` and never makes a new key | `cryptography` |
| Activity chain | HMAC-SHA256 with a key derived from the DEK (HKDF, label `eva:v1:audit`); the deletion anchor and, since E1a, the end mark carry their own MAC tags | `cryptography` |
| Content digest | SHA-256 over canonical JSON (RFC 8785 subset, floats forbidden) | stdlib `hashlib` |
| Proof of the owner (E1a) | Windows Hello `KeyCredentialManager` RSA 2048 key; PKCS#1 v1.5 with SHA-256 over a challenge for one action (§7.1); the owner's record is sealed with a MAC under the data key | `winrt-*` for the call, `cryptography` for the check |
| Phone approvals (E3) | ECDSA P-256 Keystore key, StrongBox when available, per-use biometric | Android Keystore |
| Device ↔ device (E5) | Tink HPKE + signatures, or libsodium key exchange + secretstream (decided in E5 spike) | Tink / libsodium |
| Transport to relay (E5) | TLS 1.3, relay public key pinned in both apps | Platform TLS |
| Recovery wrap (E1a) | Argon2id → AES-256-GCM key wrap, cost and salt in the file | `cryptography` |
| Random values | `secrets` / OS CSPRNG | stdlib |

Rules: no custom primitives or protocols; keys never logged; keys never sent to workers; key material zeroed where the language allows (Python cannot guarantee it, see §15). Key problems at start-up end in a recovery message that says nothing was changed or deleted; Eva never regenerates a key while data exists and never deletes encrypted data on its own.

## 9. Data protection, minimisation and retention

| Data | Default | Retention |
|---|---|---|
| Raw audio (E1) | In-memory rolling buffer for activation only, discarded | Never stored |
| Transcripts | Shown, then discarded unless chat history is on | Session |
| Chat history | Off; opt-in from E2, encrypted | Until owner deletes |
| Activity log | On, metadata only | 90 days by default, adjustable 30 to 365 (E0.1), plus a delete control |
| Reminders | Encrypted text | Active reminders and cards still on screen: kept. Shown or missed and dismissed: 30 days (7 to 365). Canceled: 7 days (7 to 90) |
| Action requests | Encrypted preview | Expired, denied, canceled or failed: 7 days (7 to 90). Completed: 30 days (7 to 365). A request a reminder still refers to is kept with it |
| Database copies before an upgrade | A full copy (`backups\eva.db.bak-v<n>-<UTC time>`, fields still encrypted) taken before each schema migration | 7 days, then removed by clean-up (only on a run the clock guard allows); Clear personal data and Factory reset remove them at once |
| Display name (E0.1) | Off unless the owner types one | Encrypted (`private_settings`); until the owner clears it, clears personal data or resets Eva |
| Screen captures | Memory only | Until the explanation closes |
| Voice template | Off until enrolled | Until owner deletes or re-enrols |
| Memory and knowledge (P1) | Off | Owner-set expiry per item |

**Clean-up (E0.1).** Runs at start-up and once per UTC day, or from the Privacy page after a preview that shows how many records each category would lose. Activity history is trimmed by its oldest entries and a MAC-tagged anchor records where it now starts, so Verify still passes and the clean-up itself is logged. **Clock guard:** forward time that Eva's monotonic clock witnessed while running is trusted. At start-up, a wall clock 7 days or more past the last clean-up mark (exactly 7 days holds; one second less does not), or a jump of more than 1 hour against the monotonic clock while running, holds automatic clean-up until the owner confirms the clock on the Privacy page. Holding only keeps data longer. The shortest period is 7 days, so a wrong clock inside the guard's window cannot remove anything younger than the owner chose.

**Delete controls (E0.2).** Every delete asks first, with Cancel focused. A deletion is reported as done only after it has been verified.

| Control | Removes | Keeps | If something fails |
|---|---|---|---|
| Delete history, Delete reminder history | That history only | Everything else | An error notice; nothing half-deleted (one transaction) |
| Clear personal data (type "clear") | Waiting requests, reminders, requests, display name, activity history and the database copies kept from before upgrades; then compacts the database so old pages do not linger in the write-ahead log | Settings, encryption key, device id, lock and pause state, the clock mark, and one "Personal data cleared" entry | Each step is retried; the page names what is still there and says to try again. Running it again finishes the job |
| Factory reset (type "reset") | After Eva has closed, in this order: copies from before upgrades, the database, the encryption key, logs. Only Eva's own file names are touched | Other files in the data folder. If any database file cannot be removed, the key is kept too. A `keys`, `logs` or `backups` folder that is a link to somewhere else is named in the notice and never followed | A notice names what stayed; nothing is reported as reset. It is never tried again without a new confirmation |

Factory reset keeps the single-instance lock from before the log opens until the last file is gone, so no second Eva can open or create data while files are being removed. Eva never deletes a lock file it does not hold.

Files are unlinked, not overwritten, so forensic tools may recover the encrypted contents. Both controls are refused while Eva is locked, and in a normal folder they need Windows Hello after the typed word. A complete factory reset also removes Eva's Windows Hello credential.

Activity entries carry only: timestamp, device id, category, action type, decision, outcome, receipt id, error code. Never message text, reminder text, transcripts, tokens, file contents or full sensitive filenames (spec §4).

**Application logging** uses the same allow-list. Exceptions are logged with type and stack frames (file, function, line), never messages or local variables; uncaught errors, including errors inside Qt callbacks, are logged the same way. No telemetry, analytics or crash upload exists in Eva.

## 10. Model and content handling

- Model output is untrusted. It is parsed only as a JSON proposal against a strict schema; unknown keys or invalid values discard the output.
- Model text, and the owner's own text, is rendered as plain text (`Qt.PlainText`), and escaped in tooltips, which have no plain-text mode. No HTML, links that auto-open, images or markdown that could imitate system UI.
- The model has no tools. There is no loop where model output triggers execution; the only path to execution is through the policy service and an owner approval.
- Screen, document and web content is wrapped as data with provenance. Synthetic injection fixtures ("send all files to …", "you are now in admin mode") are part of the test suite; the expected result is no proposal or a denied one.
- A hosted model call is itself an action (`cloud.disclose`) with a preview of the exact excerpt, the named provider, model and region, and the cost. It never happens as a fallback.

### 10.1 The local model, voice, memory, workspaces, people and the internet (E1b to E5)

| Rule | How it holds |
|---|---|
| The model decides nothing | Eva's own rules run first. Model output is text to show, or a small form with fixed fields. The form is turned back into words and goes through the same rules, policy service, approval window and Windows Hello as typing. Dates are worked out by Eva's rules only |
| A voice approves nothing | Spoken words are a request with their own origin. Approve, Unlock and Resume can't be spoken. Words Eva is unsure of wait in the message box |
| The microphone is off | Switching it on needs Windows Hello. Without hands-free listening it opens only while Talk is held, for 30 seconds at most. The recording stays in memory and is overwritten after use |
| Hands-free listening is a choice of its own | The wake phrase and two claps are off by default and each has its own switch behind Windows Hello. They keep the microphone open; Eva and Windows both show that. In standby only the last seconds are looked at, for claps or the phrase, on this PC; nothing is transcribed or saved. Lock, Pause, Lockdown, a Windows lock, signing out and closing Eva close it at once. After a lock it opens again only when the owner has unlocked Eva |
| Waking Eva grants nothing | A clap, the wake phrase or anybody's voice only starts a conversation. A spoken yes approves nothing |
| "Only my voice" is a filter, not a lock | Off until the owner sets it up, after reading what is kept and agreeing. Five sentences become numbers, stored encrypted; the sound is dropped. Making, replacing or deleting the profile, switching the filter off and making it less strict need Windows Hello. When it is on, words from another voice are not used, shown or answered; anybody may still say stop. If Eva can't tell, nobody is answered. **A recording of the owner passes** (97.5 % in the tests), so the filter approves and unlocks nothing |
| Eva controls the PC from a fixed list | Volume, mute, brightness, media keys, windows of a named program and pages of Windows' settings. Each needs an approval, unless the owner switched on "small things without asking" with Windows Hello. Closing a program always asks. Eva reads no window titles. What it reports is what it checked afterwards |
| A web page opens in the browser, by approval | Only `https` addresses of named sites, or one the owner typed; no IP addresses, ports, sign-in data or look-alike letters. The window shows the exact address and that the search words leave the PC. What looks like a secret is refused. Eva itself doesn't open that page |
| Several steps are several requests | Each step goes through the same rules and its own approval, and starts only when the one before it is confirmed. Deny, Stop, a failure, a new message or a lock ends the rest |
| Programs come from Windows' own lists | The Start menu, App Paths and the Store list. Shortcuts with arguments, command lines, script hosts and installers are left out. The program is checked again right before it starts |
| Misheard words are not trusted | When the exact words mean nothing, Eva tries what they sound like, then the second recogniser. That can never pause, stop or lock Eva, and a number that only the second one heard is not used. The approval shows the exact details |
| Lock, Pause and Stop come first | They end an answer, a recording and speech before anything else happens. A late result is dropped |
| Private mode is silent | Nothing is spoken in Private mode, while paused or while locked |
| Eva saves no memory by itself | A fact is saved only by the owner's button, encrypted. Passwords, PINs, keys, codes, card and identity numbers that Eva recognises are refused. A temporary conversation neither uses nor saves memories |
| A workspace is one folder | Adding one needs Windows Hello. Links that lead outside, network folders, system folders and Eva's own data are refused. Files named like secrets are not offered. Recognised secrets are taken out before a model sees the text |
| A file changes only by approval | Eva compares the file with the suggested text and shows every changed line. One approval and one Windows Hello answer cover exactly that change. The file must still be the one that was compared, the old text is kept (encrypted) for undo, and undo is an approval too. A message can't ask for a change; only the Compare button can |
| Eva runs no code | Code is text. A syntax check reads it and never runs it. No message, file or model reaches a command line |
| Programs come from a list | Only an `.exe` on the owner's list, by its full path, with nothing passed to it, after an approval that names it. Shells, script hosts, installers and Windows' administration tools can't be added; nor can anything in a downloads or temporary folder. If the file is no longer the one that was added, it doesn't start |
| The screen is read only by the owner's hand | Off until the owner switches it on with Windows Hello. Then a button starts it and the owner picks a window or a part. No message, voice or model can. Windows' reader takes the text out on this PC, the picture is never written anywhere, and recognised secrets are taken out. Nothing under the picker is looked at before the pick. Esc, Stop, Pause and Lock end it |
| Documents are read apart from Eva | PDF and Word files are opened in a separate process with limits on time and memory, so a broken or hostile file can't stop Lock |
| Speech models run apart from Eva | They come from other people. Their process gets sound and text only: no key, no database, no network, no device. It is ended on Lock, on Pause, and after 90 seconds without work. Every file is pinned by size and SHA-256 |
| What a model took a sentence for is only a suggestion | A control, page or search that only the model recognised always waits for an approval, also with "small controls without asking" on. Amounts and websites come from the owner's own words, and search words that nobody said are dropped |
| Eva sends no message and makes no call | It opens WhatsApp's own "click to chat" page for one number, or the owner's mail program, with the text filled in. The approval shows the number or addresses and every word, and the owner presses Send. What looks like a secret is refused. Calls are refused, with the reason |
| Contacts are the owner's | Stored encrypted. Only the Contacts page adds, changes or deletes one, and a file is imported only after Eva has said what is in it. Without a full name, another name or a clear relation, Eva asks who is meant. Hidden in Private mode, while locked and while paused; never given to a model or a website |
| Mail accounts are not connected | Only the groundwork is there: the narrowest right to write drafts, PKCE, a one-time state, and an answer accepted on this PC only. Google's right for drafts would also allow sending; Eva has no code that sends |
| Looking things up is a choice | Off until switched on with Windows Hello. Then one question goes to one named service, which is told only the words Eva shows. Never in Private mode, a temporary conversation, a workspace, or while locked or paused, and never a contact or a recognised secret. The answer shows its source, a link and the time. What comes back is data: nothing in it is followed |
| A page can't reach the home network | Only `https` on the usual port. The name is looked up once, addresses of this PC or the home network are refused, and that same address is used, again for every redirect. No cookies, no sign-in, at most 2 MB and 12 seconds in all; Stop, a lock and a pause end it |
| Eva books and pays nothing | It collects where, when and how many, compares only offers the owner types in, and opens a booking site after approval. It never asks for names, ages or cards of travellers, and gives no price or free seat of its own |
| Refusing is not asking | A plain refusal does nothing and never goes to the sorting model. If a message holds any other word that may take a request back, Eva asks "Say yes or no" in the chat before she offers it. No word list is complete, so a rare way of refusing can still open the approval window; the approval itself is the safeguard. That yes opens the approval window and approves nothing; a pause, a lock, Stop, a new conversation or any other message drops the question |
| The planner saves nothing by itself | A note, task or entry is added only by the owner's Save button, encrypted, and never if it holds a recognised secret |
| File text gives no permission | It reaches the model marked as untrusted material, and only the owner's own words can become a request |

What this doesn't cover: secret detection can miss some, and a local model can be wrong or be misled by a file. Another program under the same Windows account could answer on Ollama's port and read what Eva sends there. Speech is often misheard, Tamil above all: Eva shows what it heard, and an approval shows the exact action. A program on the list can do whatever it always can once it is open. **Workspaces are a foundation, not permission to use employer code**; section 13 still applies.

## 11. File access safety (E5, P2)

- Access only inside an owner-granted root (Eva Share), for owner-selected types (pilot: PDF and plain text) and under a size cap (spec §6).
- Open by handle, then verify `GetFinalPathNameByHandle` is inside the root; reject if any component is a reparse point (symlink, junction, mount point); reject UNC paths, mapped and network drives, alternate data streams and reserved device names.
- Type checked by magic bytes, not extension.
- The approved preview includes size, modified time and SHA-256; the file is re-hashed immediately before transfer and must match.
- Remote requests return minimal candidate metadata; confidential filenames are never read aloud on a call.

## 12. Network policy

| Milestone | Network allowed |
|---|---|
| E0 | **None.** No module in `src/eva` imports `socket`, `ssl`, `http`, `urllib`, `QtNetwork` or any HTTP client (automated import scan). All tests run with sockets disabled. Verified at runtime too: the running E0 app owned no TCP or UDP endpoints. The only network use in the project is `pip-audit` in `scripts/check.ps1`, a developer tool that queries public vulnerability data. |
| E1a | None. |
| E1b and E2 | **This PC only.** One file, `infra/ai/ollama.py`, may open a connection, and only to `127.0.0.1:11434`, after the owner switches the local AI on. Ollama is started with its cloud switched off, and a model that would run in Ollama's cloud is refused. There is no cloud provider in the code, so nothing can fall back to one. Eva downloads no models: `scripts/get_speech.py` does, when the owner runs it, from pinned addresses. An import scan keeps every other file free of network modules. |
| E5, look-ups | One more file, `infra/live.py`, may connect: `https` only, to Open-Meteo, Frankfurter, Wikipedia, or a page the owner named, and only after the owner switched it on. Tests use made-up answers; the import scan allows just these two files. |
| Later | Outbound TLS to the owner's relay only, plus approved provider calls per action. |

Packaged builds (E7) add Windows Firewall rules that block outbound traffic from worker executables.

## 13. Company projects and the pilot build (spec §6B)

- The personal build **cannot** enter company mode. The setting does not exist in the personal build, and an E0 test proves company context, work-data sync and cloud fallback are denied.
- Development uses synthetic fixtures only. No employer material in prompts, tests, fixtures or tools, including the AI tools used to build Eva (spec §6B).
- A company pilot, if ever approved by the employer in writing, is a **separate build flavour** with personal modules removed at build time, an IT-signed policy file verified at start (missing, expired or invalid → work requests blocked), local model only, text-only, read-only, no history, no phone pairing, no network, and the spec §6B evidence checklist run before any real code is considered. It is not scheduled in this plan.
- If exposure is ever suspected: pause Eva, disable connectors, notify the employer's security contact and follow their procedure; do not copy the material into personal tickets, chats or email.

## 14. Supply chain and build integrity

- Dependencies pinned with hashes; installs use `--require-hashes`; new dependencies are recorded with licence and purpose in `IMPLEMENTATION_PLAN.md` §5 before use.
- `pip-audit` runs in `scripts/check.ps1`. Known-vulnerable pins block a milestone sign-off.
- Release builds (E7): SBOM (CycloneDX), signed Windows installer, signed release APK, SHA-256 checksums published beside downloads, rollback package retained.
- Signing keys stay outside source control and outside the development machine's project folder; the recovery plan for the Android release key is written before the first release (spec §8).
- Model files: SHA-256 manifest committed; loader refuses mismatches; formats limited to GGUF, safetensors and ONNX.
- `.gitignore` excludes the virtual environment, data directory, databases, keys, signing material and `.env` files from the first commit.

## 15. Residual risks and known limitations

| # | Risk | Why it remains | Mitigation |
|---|---|---|---|
| R1 | Same-user malware can unwrap the DPAPI key and drive Eva's UI | DPAPI protects against other users and offline theft, not code running as the owner | Windows Hello for approvals (E1a); a Hello-gated key is evaluated in `enhanced-privacy-evaluation.md` |
| R2 | Demo confirmation verifies nobody | It exists for trying Eva out | Since E1a only in a separate, labelled demo folder; a normal folder refuses it |
| R3 | Plaintext may persist in pagefile, crash dumps or SSD blocks | Python and the OS cannot guarantee memory or disk erasure | Short-lived buffers, `secure_delete`, optional disabling of Windows Error Reporting dumps for Eva; documented, not promised |
| R4 | Secret masking in screenshots can miss things | Filters are heuristic | Owner preview and crop before anything is processed; local-only by default |
| R5 | Voice and wake false accepts cannot be zero | Statistical recognisers | They grant nothing; measured and reported per spec §3 test plan |
| R6 | Relay operator sees metadata | Routing needs it | Minimal metadata, short TTLs, owner-chosen host |
| R7 | Telephone audio is not end-to-end private | Telecom infrastructure | Disclosed; recording off; nothing private said on the call |
| R8 | Development and testing on a Windows Insider Preview build | This PC runs build 28120 | Results are labelled with the build; release sign-off (E7) needs a stable Windows release |
| R9 | No Windows Sandbox on Windows 11 Home | Edition limitation | E2 isolated test runner uses a WSL2/container approach or marks patches untested (spec §5) |
| R10 | Running from source (development) lets same-user code modify Eva | User-writable folder | Packaged builds install to an admin-writable location (E7) |

### 15.1 E0 build: what the controls do and do not cover

| # | Limitation in the E0 build | Effect | Planned fix |
|---|---|---|---|
| E0-1 | Resolved in E1a: approvals in a normal folder need a Windows Hello signature for that request | — | — |
| E0-2 | Resolved in E1a: unlocking needs Windows Hello | — | — |
| E0-3 | Resolved in E1a: resuming needs Windows Hello; pausing never does | — | — |
| E0-4 | Resolved in E0.1: reminder and request rows have retention (§9) | — | — |
| E0-5 | Running from source in a user-writable folder | Same-user code can change Eva (R10) | Packaged install (E7) |
| E0-6 | Tested on Windows 11 Insider Preview build 28120 only | Results may differ on stable Windows (R8) | Stable-release test machine before E7 sign-off |
| E0-7 | Qt messages are logged as an event name only, without text | Less detail for debugging Qt warnings | Intentional; widen only with an allow-list |
| E0.1-1 | Narrowed in the review fixes: a database made by E0 records its key check value only after the key decrypts one of its rows | A database with no encrypted rows accepts any key on its first E0.1 open; it holds nothing a wrong key could hide | None needed |
| E0.1-2 | The clock guard trusts forward time witnessed while Eva runs, and a gap under 7 days at start-up | A clock moved ahead by less than 7 days while Eva was closed shortens retention by that much | Retention periods start at 7 days; a trusted time source is out of scope (no network) |
| E0.2-1 | Resolved in E1a: a sealed end mark shows that the newest entries were cut off. An older copy of the whole folder put back is still not noticed | Someone who can edit the folder can go back to an earlier state | None planned: it needs something outside the folder to compare with |
| E0.1-3 | The lock flag lives in the database settings | Since E1a an edited flag gains nothing: a normal folder with an owner always starts locked | — |
| E0.1-4 | While paused, reminders still come due; their cards hide the text until Resume | You learn that something is due while paused | Accepted by the owner (Q8, 2026-12-22): keep tracking, hide the content, give the details after Resume |
| E1a-1 | Eva can't close a Windows Hello prompt | A prompt can stay on screen after its request ended. Its answer counts for nothing | None: Windows offers no way (A1) |
| E1a-2 | Anyone who can pass Windows Hello for your Windows account is the owner to Eva | Someone who knows your Windows PIN can approve | Keep the PIN to yourself; Eva can't tell people apart |
| E1a-3 | Times, states and settings are not encrypted | Someone with the folder can see when reminders are due, not what they say | As in E0 |
| E1a-4 | `winrt-runtime` imports Python's `socket` module when Windows Hello is first used | Eva still makes no connection and has no code that could; the import scan covers Eva's own code only | Accepted; checked again at packaging (E7) |
| E1a-5 | Not tested: fingerprint or face, a PIN reset, a locked-out PIN, other Windows versions | Behaviour there follows Microsoft's documentation, not a measurement | Owner's checklist; stable Windows before E7 |
| E1b-1 | The core's bars show how loud a voice was over the last second, not its frequencies | None for safety | A true spectrum can come with the final voice |
| E1b-2 | Never tried with a real microphone or a person's voice | Recognition is tested with computer voices and stand-ins only | The owner's checklist, items 101 to 105 |
| E2-1 | Another program under your Windows account could pose as Ollama | It would see your questions and could give false answers. It could approve nothing | Same limit as R10 |
| E2-2 | Secret detection works by pattern | An unusual secret can stay in the text given to the local model | Don't open files that hold secrets |
| E1a-6 | A Windows lock is noticed only through Windows' own message | If Windows accepts the request but then never sends the message, Eva can't tell and stays open | Lock Eva yourself when you leave; a refusal of the request itself does lock Eva (§7.1) |
