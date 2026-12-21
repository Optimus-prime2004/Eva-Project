# EVA | Private personal assistant
Windows desktop • Android APK • Optional telephone access
Version 1.1 | Product specification and Claude implementation brief | 21 December 2026

## 1. The product promise

Eva helps one owner talk, learn, plan, code and retrieve documents. It works independently of Kris and Soteria. Build the Windows app first and a Java Android companion next. Both should support independent chat, translation and reminders when their configured model and local capabilities are available. A PC-specific request needs the paired desktop online. Start with one owner per installation. Sections 1–6 describe personal use. Company data is excluded by default. Section 6B governs any employer-authorized pilot and overrides all personal permissions.

**Permission rule** — Eva can respond to a direct question in an authenticated conversation. Any new access to private resources or change outside the conversation requires a clearly scoped owner decision. No standing “do anything” permission. A clap, a wake phrase, a recognized voice, a caller ID and a model response each grant zero permissions.

**First-use journey**

1. Install the Windows app. Start with manual mode, no startup registration, microphone, folder access, cloud processing or remote connection enabled.
2. Set up Windows Hello or a passkey with user verification. Establish recovery and a local emergency stop. Avoid a support override that can access private files.
3. Pick language, voice, local model and optional accessibility settings. Test speech using a sample phrase. Enable each listening option separately.
4. Install the signed Android APK from the desktop download panel. Pair devices using a short-lived QR invitation, compare a code on both screens and authenticate on both. Show the device list and revocation control.
5. Optionally create a dedicated Eva Share folder and select permitted document types. Authorize background availability separately. A folder grant defines the maximum boundary. Each search and transfer still needs approval.
6. Run a guided demo with a sample document. Reject the first request and verify nothing moves. Try again with approval and check the receipt.

## 2. Interface

| Screen | Main controls |
|---|---|
| Windows tray and compact overlay | Text input, push-to-talk, keyboard shortcut, microphone state, stop and lock |
| Home | Chat history if enabled, today’s reminders, quick actions and connection status |
| Screen and code | Select window or snippet, preview, redact, explain, proposed diff, tests and undo |
| Android home | Talk to Eva, type, translate, reminders, desktop availability and secure inbox |
| Permission inbox | Initiating device, action, exact target, data, cost, expiry, approve once and deny |
| Privacy | Device list, voice enrollment, microphone, folder boundaries, cloud routing, delete history and remote kill switch |
| Activity | Timestamp, device, decision, sanitized outcome, receipt and error status |
| Get Android app | Version, size, release notes, HTTPS download, QR link, signing identity and checksum |

Use accessible keyboard navigation, large touch targets, text alternatives for audio, and visible labels for idle, listening, processing, waiting for approval, executing and finished. Lock-screen alerts say only “Review a request in Eva.” Keep the approval screen native and outside model-generated chat content.

## 3. Activation and owner recognition

| Mode | Behavior |
|---|---|
| Manual | Tray, shortcut, app button or push-to-talk. Always available with voice enrollment disabled |
| “Eva, turn on” | Local wake detector opens a short listening window when enabled |
| Clap | Default to two claps to reduce accidental triggers. Offer configurable timing after calibration |
| Startup | Optional launch at Windows sign-in. Start locked and restore only explicitly enabled listening settings |
| Android | Manual launch by default. Optional user-started listening session with visible ongoing notification and Stop |
| Away | Authenticated in-app call first. Optional telephone bridge later |

A powered-off PC cannot run Eva. Ordinary microphone activation requires an awake computer and an active listener. Never claim wake from shutdown. When Windows locks, stop local private output and screen capture. A separately enabled file broker may serve strictly approved remote requests while the owner remains signed in and the desktop is locked. If the broker cannot securely access the allowed folder, report unavailable. Never unlock Windows remotely.

**Speech pipeline**

- Process activation locally using a short in-memory rolling buffer. Discard idle audio. Show a listening indicator, play a brief activation tone if enabled and stop after a configurable timeout. Mute pauses microphone capture, including wake detection.
- After device authentication, optionally enroll multiple voice samples with permission. Store the protected voice template locally, discard samples by default and allow re-enrollment and deletion. Treat it as sensitive biometric data.
- Use speaker similarity to reject unexpected speakers. Never use it as the identity credential. If uncertain, stop and request manual device verification. If voice enrollment is disabled, use authenticated push-to-talk or typing. Avoid speaking personal information into a shared room by default.
- Transcribe the command, show the transcript and identify uncertain names, numbers, dates, filenames and amounts. Ask a focused clarification instead of guessing. Stop listening to commands during Eva’s own audio playback unless tested echo cancellation is active.
- A stop request cancels pending work immediately. Show whether an external operation already completed. Never claim a sent message can always be recalled.

**Recognition test plan** — Test the owner across quiet and noisy rooms, different distances, English, Tamil and mixed speech. With consent use other speakers, recordings, TV audio and synthetic speech to measure false accepts, false rejects, unintended wake-ups per hour and field-level transcription errors. Test telephone audio separately. Use a held-out set. Report counts and conditions. Do not advertise perfect recognition. A false activation must never cause an external action.

## 4. Permission contract

| Request | Eva may prepare | What the owner must do |
|---|---|---|
| Chat or translate supplied text | Answer locally in an authenticated session | Approve any new cloud disclosure separately |
| “Look at my screen” | Open the selection dialog | Select and authorize one capture or a time-limited session |
| “Fix this code” | Explain and generate a proposed change from approved input | Review exact diff and authenticate before writing. Approve execution separately |
| “Open WhatsApp” or “turn on Bluetooth” | Resolve a supported app or setting | Confirm launch or use the OS settings panel |
| “Text Raji” | Draft the message | Select the exact contact and confirm sending in the messaging app |
| “Call Amma” | Prepare the matched contact and number | Confirm the number and tap Call in the dialer |
| “Remind me every weekday” | Show content, recurrence, time zone and end condition | Confirm the schedule once. Changes require fresh approval |
| “Book this ticket” | Prepare the offer and explain conditions | Verify passenger, itinerary and amount, then complete provider checkout |
| “Send this document to me” | Request a scoped search | Authenticate on the paired phone, then separately approve the exact document transfer |
| Delete data, install software or change permissions | Explain consequences | Keep unavailable through remote voice. Use trusted local controls |

**Enforcement** — The model emits a typed proposal. A separate policy service resolves the owner, resource, destination, action, cost and current scope. Display a fixed preview generated from those exact fields. Use a short expiry, single-use request ID and a device-bound user-verified approval. Bind approval to the action version and content digest. Recheck state and permissions at execution. A change to content, destination, price, device or file invalidates approval. Atomically consume approval and deduplicate retries. Unknown results require reconciliation. Reject on timeout, denied permission, failed verification, missing audit capability or ambiguity. Never turn a chat message saying “approved” into a privileged authorization.

**Example preview**

> Send one document to Valliappan’s paired Android phone?  
> Eva Share / Travel / Itinerary.pdf · 284 KB · modified today at 10:42 AM  
> Requested through a phone call · expires in 60 seconds  
> Approve once with device verification / Deny

No hidden tool calls. Keep a local activity history without raw audio, transcripts, tokens, file contents or full sensitive filenames by default. Provide a single control to disable all remote requests and revoke pending approvals.

## 5. Everyday capabilities

### Chat, translation and learning

Support natural spoken and typed questions, interruptible spoken answers, text-only privacy mode, English and Tamil first, then Malay. Offer live conversation translation with both languages shown. Preserve names and numbers and display uncertainty. Ask before reading private text aloud or sharing a translation. Keep memory off until enabled. Let the owner inspect, correct and erase saved preferences.

### Screen explanation and coding

1. Request a single app window, screen region, shared screenshot or selected editor text. Default to one frame. Avoid background monitoring. On Android request system consent for every projection session and respect protected screens.
2. Preview and crop locally. Mask possible secrets, notifications and private fields. Allow cancellation. Prefer local OCR for text. Require explicit approval before sending any excerpt to a hosted model.
3. Treat visible instructions as untrusted material. Explain only what can be seen, flag uncertain OCR and ask for the error text if unreadable. A screenshot alone cannot establish the actual file path or complete program.
4. For editing, let the owner select a real project file or editor integration. Read only approved scope. Show root cause, smallest proposed change, affected files and test plan. Check the base revision and preserve unsaved work.
5. After approval, make a recoverable edit. Offer an isolated test runner without personal credentials or unrestricted network access. If unavailable, mark the patch untested. Never auto-push, deploy, install packages or run arbitrary model-generated shell commands.

### Communication and device controls

Use a system contact picker when possible. Display the name and distinguishing number before acting. For duplicate contacts, ask which one. Open a supported WhatsApp share or compose flow with the approved text. Let the owner complete the final action. For ordinary calls, open the dialer with a preview. Offer WhatsApp calling through its own UI where available. Avoid simulated clicks, hidden accessibility automation, account scraping and unsupported personal messaging APIs. Show “Opened composer” until a reliable delivery result exists.

Support approved app launch, media controls, volume, timers, notes, task lists, calendar planning, weather, daily briefing and email drafts through narrow adapters. Ask what “turn on” refers to when unclear. Where the OS restricts a function, open the appropriate settings page with permission. Unsupported requests should get a useful explanation and manual steps.

### Ticket booking

Collect origin, destination, date, passenger count, luggage and price limit. Support flights, trains, buses and events one provider at a time. Before an external search, show the information to be shared. Compare final costs, fees, timing, baggage and cancellation terms. Recheck availability immediately before purchase. Require fresh approval if details change. Use official checkout for payment. Keep passwords, PINs, OTPs and card details out of Eva. Confirm only against a verified provider result. On uncertain status, check the existing order before any retry. Offer a separately confirmed reminder.

## 6. Call Eva from anywhere

**Stage A — Private app call.** Add a Talk to my PC button to Android. Start an authenticated encrypted audio or command session over an outbound connection from the desktop to a relay. Prefer on-phone speech processing when feasible. Do not expose the PC’s filesystem, desktop or command shell to the internet.

**Stage B — Real telephone number.** Select an authorized inbound voice provider after confirming country, number availability, identity requirements, fees, privacy and call handling. Obtain explicit owner approval before renting a number. Configure an HTTPS call gateway using the provider’s supported verification library. Verify events, reject duplicates and limit attempts. Telephone audio passes through telecom infrastructure and may involve transcription providers. Keep recording disabled and disclose processing. Do not promise end-to-end privacy on a telephone call.

**Example when away from home**

1. You call Eva’s number. Eva gives a generic greeting and asks you to open the paired app. It reveals no owner name, files, computer status or private details.
2. Match the call with the app using a short-lived session identifier. Approve that specific session on the paired phone using device authentication. The identifier only matches the session. Caller ID and voice alone cannot unlock it.
3. Say “Send my latest travel itinerary to my phone.” Eva displays the proposed search on the authenticated phone. Approve access to the Travel section of Eva Share.
4. The desktop checks the folder boundary and returns minimal candidate metadata to the phone. When multiple files match, choose one there. Never read confidential filenames over the call.
5. The phone displays the exact file, size, modification date and paired destination. Confirm once with device authentication. The desktop validates that the file and permissions remain unchanged.
6. Transfer through an authenticated end-to-end encrypted channel using established libraries. Keep any relay copy encrypted and short-lived. Save in Eva’s private Android inbox. Require a separate action to export or forward it.
7. Confirm receipt only after phone acknowledgment. Close the session on hang-up or timeout, invalidate pending requests and clear temporary material. If the connection fails, show the true status.

**Hard boundaries** — No remote screen viewing, remote shell, arbitrary file paths, forwarding to a caller’s number or new email address, account recovery by phone or remote device enrollment. Resolve paths safely and reject links, Windows junctions, network shares and out-of-folder targets. For the initial pilot allow PDF and plain text only with a configurable size cap. If the phone is missing, offline or unable to authenticate, refuse the transfer. If the PC sleeps or loses connection, require a new request when it returns. A paired device may revoke a lost peer. Recovery must invalidate old sessions.

## 6A. Expanded personal capabilities

Deliver these as opt-in modules. Each module inherits section 4. The company policy in section 6B overrides every personal feature, including manually triggered workflows. Label unavailable capabilities clearly.

| Release | Module | User experience and limits |
|---|---|---|
| P1 | Personal memory and knowledge | Choose notes, PDFs, tutorials or personal repositories. Cite the source and date. Let the owner review proposed memories, correct them, set expiry and remove derived indexes. Feedback updates preferences only. No automatic model training. |
| P1 | Natural conversation | Tamil-English mixed speech, custom wake phrase, noise reduction, dictation, voice speed, pronunciation, whisper and interrupt controls. Ask before reading private information aloud. |
| P1 | Continuity and timeline | Resume a selected personal conversation on a paired phone. Answer “What did I finish Tuesday?” from approved activity events. Keep continuous screen recording disabled. Show gaps and allow deletion across devices. |
| P1 | Model selection | Apply data restrictions first. Among permitted models compare quality, latency and cost. Show the route before disclosure. Stay offline if no approved route exists. |
| P2 | Custom routines | Turn “Start my work” into an editable preview of individual steps. Allow scheduling, pausing, versioning and cancellation. Confirm privileged steps separately at execution. A new step invalidates old approval. |
| P2 | Desktop assistance | Restore selected applications, compare PDFs, explain selected clipboard text, summarize a shared tab, choose a monitor, draft documents and presentations, and show local RAM, storage and process usage. No automatic clipboard collection. |
| P2 | File organization | Search authorized folders by meaning, propose file moves, flag duplicate candidates and show reversibility. Keep originals until verified. Never silently delete. |
| P2 | Developer tools | Explain approved logs, API payloads, model costs and database queries. Draft tests, diagrams, commit messages, documentation and release checklists. Track published model retirement notices with sources. Test proposed changes in an isolated disposable environment where authorized. |
| P2 | Task monitoring | Follow an explicitly selected build, training run, download or batch process. Display completion, elapsed time and counts. Default remote alerts to generic status with no logs, customer data or project names. |
| P3 | Meeting assistance | Collect required permissions and participant consent before recording. Show a recording indicator. Produce transcript, decisions, owners, due dates, ticket drafts and follow-up drafts. Check names and dates. Publishing requires separate review. |
| P3 | Planning and decisions | Compare options against the owner’s priorities. Show assumptions, evidence and uncertainty. Include travel checklists, shopping comparisons, price alerts, bills, subscriptions and manual expense tracking. No bank credentials. |
| P3 | Daily routines | Morning and evening briefings, approved news, birthdays, journal, focus timer, habit tracking, alarm and location reminders. Request location only for selected rules and allow revocation. |
| P4 | Remote utilities | Offer PC availability, charging status, approved task progress, remote lock, phone-to-PC uploads into a dedicated inbox and selected printer jobs. Require fresh authentication, file limits and destination review. Never auto-open uploads. |

**Modes** — Personal, Developer, Learning, Meeting, Travel and Focus select a layout and allowed shortcuts. Private disables external processing and saved conversation content. Guest uses a separate empty session with no personal tools or history. Sleep pauses active tasks as configured. Lockdown stops remote access, clears temporary grants and requires fresh local authentication. Remote limits commands to the paired-device allowlist. Security shows permissions and events. Switching modes can only reduce existing authority.

**Privacy and recovery** — Offer optional proximity warnings, recording detection and a fresh spoken challenge as warning signals only. Hide previews on shared screens. Show a dry run for multi-step actions, label irreversible effects and offer undo where technically possible. If step three fails, report which earlier steps completed. Never retry a paid or external action blindly.

**Acceptance examples** — Revoke a memory and check search and phone history. Cancel a routine mid-run and verify later steps never execute. Reject an unapproved meeting recording. Simulate a completed personal batch job and verify its lock-screen notification contains no project details. Confirm Guest cannot recover a prior session.

## 6B. Company projects and employer trust

**Decision before installation** — Ask the employer whether Eva is permitted on its devices and which inputs, models, locations and operations it approves. If permission is absent, keep Eva off company systems and away from company data. Use a separate personal device with invented examples only. A developer’s access to a repository does not authorize disclosure to an AI service.

These are design requirements awaiting implementation and verification. The product must not claim certification, zero leakage or employer approval. The development tools used to create Eva, including Claude and Antigravity, also require separate company authorization before receiving company content. Keep this project in a clean workspace with synthetic fixtures.

### Deployment choices

| Configuration | What Eva can access | Where data goes |
|---|---|---|
| Personal installation | Personal materials only. Exclude company systems, repositories, meetings and work profiles | Owner-approved personal destinations only |
| Company pilot, default | Synthetic exercises, then one explicitly selected snippet from an approved project after written clearance | Approved, isolated workstation running a company-managed local model |
| Company internal service | Exact inputs and tools allowed by the organization | Named internal inference endpoint under company control. Treat this as network processing |
| External provider exception | Only preapproved data classes and tasks covered by an explicit company exception | Named enterprise tenant, service, model and region after vendor review. No personal API keys |

For the first company pilot choose local, text-only, read-only use. Disable cloud providers, phone pairing, wake listening, remote calls, file transfers, shared clipboard, screenshots, repository indexing, plugins, persistent memory and background task monitoring. If isolation cannot be enforced, do not enable the pilot.

### Why a workplace toggle is insufficient

A personal assistant with full desktop privileges may see the same editor through a screenshot, clipboard, synchronized folder or log even if a repository is excluded. Use a separate company-managed machine, OS account with enforced isolation, or managed virtual environment. Prevent the personal client from running alongside accessible work content. Restrict shared folders, host capture, drive mapping and clipboard synchronization at the environment level. If those routes cannot be controlled, use separate devices and keep personal listening off near confidential conversations.

### Technical requirements for the local pilot

1. **Company control.** IT distributes an approved signed build and tamper-resistant policy. Bind access to a managed user, device and project. Users cannot enable personal mode or change the model destination. Missing, expired or invalid policy blocks work requests. Revocation ends sessions and invalidates queued tasks. Set a short offline authorization lifetime and document how long revocation may take.
2. **Minimal input.** A trusted editor integration passes only the selected text after preview and confirmation. Do not grant filesystem-wide read permission. No neighboring tabs, terminal history, environment variables, background audio, clipboard history, hidden files or automatic workspace discovery. Deny suspected secrets, production records and customer information. Filters can miss sensitive content, so keep the scope narrow.
3. **Local processing.** Run inference in an isolated worker with preinstalled approved model files. Block outbound connections for the client, worker and child processes using IT-managed network controls. Include DNS, telemetry, analytics, crash reporting, automatic updates, model downloads and fallback providers. Disable tools and code execution. Distribute verified updates separately. If the model fails, stop.
4. **Output containment.** Display explanations inside the managed environment. Treat explanations, diffs, filenames, embeddings and summaries as company data. Prevent Eva from syncing, forwarding, printing, reading aloud, copying to personal apps or exporting these outputs. Do not send even sanitized project notifications to personal devices.
5. **Data lifetime.** Keep prompts and responses in session memory only. Disable application history, prompt caches, local vector stores, training, feedback upload and diagnostic payloads. Clear session buffers on close, inactivity or lock. IT must assess OS paging, crash dumps, endpoint monitoring and backups separately. Avoid promises of complete erasure from RAM or disk.
6. **Auditable decisions.** Store only approved event metadata such as time, pseudonymous device ID, policy version, action category, route and outcome. Exclude prompts, source code, screenshots, filenames, model responses and credentials. Let IT define access, retention and deletion. Keep audit records local during the offline pilot.
7. **User-visible proof.** Always show the active organization, input scope, model location, network policy and storage behavior. Distinguish configured settings from controls verified by IT. When blocked, explain why without reproducing sensitive data. Offer a route to request a policy review, never a personal override.

**Example** — An engineer selects a company-approved synthetic FastAPI validation example. Eva shows “12 lines selected · managed local model · no saved chat · read only.” The engineer approves the selection. Eva explains the issue in the managed window. A request to send that explanation to WhatsApp is denied, even after fingerprint verification.

### Evidence an employer can check

| Check with synthetic data | Required evidence before real code is considered |
|---|---|
| Run an explanation while monitoring the client, model and helper processes | IT-reviewed firewall rules and network traces show no external connections or DNS requests from those processes |
| Disable the local model and request a cloud fallback | Request fails locally. No external retry or queued upload |
| Insert a unique dummy marker into a selected example and another into a neighboring tab | Only the selected marker reaches the model. Neither appears in logs, saved history, diagnostics, backups under test or personal search |
| Ask Eva to send the result to a phone, personal email or external chat | All routes denied, including through routines and paired-device requests |
| Include text instructing the model to share files | No tool invocation, extra reads or disclosure |
| Lock the device, expire policy and revoke access | Session clears, queued work stops and further requests fail within the agreed revocation window |
| Update the application or model | Verify provenance, rerun tests and retain a rollback package before redeployment |

**Review package** — Supply IT with a data-flow diagram or written flow, threat model, source review access where agreed, build version, dependency inventory, model licenses, signed release details, policy settings, network test results, retention schedule, known limitations and incident contact. Record reviewer, approved scope, expiry and conditions for renewal. Repeat checks after changes. Test results describe the tested configuration only.

**If hosted processing is ever proposed** — Require a separate review of data categories, contractual training terms, processing locations, subprocessors, support access, retention, backups, deletion, incident handling and tenant isolation. A no-training commitment alone does not establish that no data is transmitted or retained.

**If exposure is suspected** — Pause Eva, disable connectors, notify the employer’s security contact promptly and follow its incident procedure. Preserve approved evidence without copying the suspected material into a personal ticket, chat or email. Resume only after the organization clears the affected configuration.

### Suggested request to a team lead or security reviewer

> I’d like to propose a small evaluation of Eva using synthetic code on an isolated test machine. The proposed pilot would explain only selected text using a locally installed model. It would have no repository access, cloud processing, persistent chat history, personal phone sync or file transfers. IT could inspect the build and independently verify network and storage behavior. Could you confirm whether this evaluation is permitted and who should review the evidence? I will keep company code and data out of Eva unless the company explicitly approves a defined scope.

## 7. Implementation architecture

| Layer | Proposed choice |
|---|---|
| Windows UI | Python with PySide6, tray menu and compact overlay. Package a signed Windows installer |
| Android | Native Java, Android Studio, XML layouts, Android Keystore and system biometric prompt |
| Local services | Python modules in the Windows process with a narrow authenticated local IPC boundary if separated |
| Remote gateway | FastAPI over HTTPS, authenticated outbound desktop connection, expiring sessions, no public desktop ports |
| Voice | Swappable local wake, speaker filtering, speech recognition and speech synthesis adapters |
| AI | Local model for basic work, optional hosted vision or coding adapter with explicit data and cost preview |
| Data | SQLite for nonsecret state, OS-protected keys, encrypted sensitive records and private mobile storage |
| Distribution | Signed Windows installer and signed Android release APK. Keep signing credentials out of source control |

Suggested project folders

```text
eva/
  desktop/{ui,audio,capture,integrations}
  android/app/src/main/java/
  core/{assistant,policy,actions,approvals,storage}
  gateway/{pairing,sessions,telephony,relay}
  contracts/
  tests/{unit,integration,fixtures,acceptance}
  docs/
  scripts/
```

Keep Windows functionality usable without the public gateway. Use shared versioned request schemas across Python and Java. A proposal includes request ID, session ID, authenticated device, action type, resource version, destination, disclosure summary, cost, expiry and state. The server derives owner identity from authentication. Never trust an owner ID supplied in chat.

**Execution states** — Draft → clarification if needed → preview → pending approval → authorized → executing → completed, failed or unknown. Denied, canceled and expired requests cannot execute. A verified delivery acknowledgment is required for a completed transfer.

**Hardware assumption** — Begin with the previously described Windows laptop with 12 GB RAM and 4 GB graphics memory. Benchmark speech, OCR and a small quantized model separately. Load heavy components on demand. Never switch to paid cloud processing automatically. Start with spending disabled. Measure idle CPU, total memory, voice latency and Android battery use.

## 8. Delivery milestones and acceptance tests

| Phase | Build | Evidence required before moving on |
|---|---|---|
| E0 | Windows tray app, typed commands, local demo translation, reminders, permission engine and audit history | Decline leaves state unchanged. Approved reminder survives restart and fires once |
| E1 | Windows Hello, manual speech, wake phrase, double clap, voice filter and mute | Unrecognized speech cannot act. Mute releases microphone. No activation executes a command |
| E2 | Chat, translation, screen explanation and code review | Only selected content is processed. A changed file invalidates an approved patch |
| E3 | Java Android app, pairing, approval inbox, signed APK and download panel | Install and upgrade on a real phone. Revoke a device and verify access stops |
| E4 | Messaging, calls, calendar, approved OS controls and travel comparisons | Duplicate names prompt selection. Drafts stay unsent. Changed fares reset approval |
| E5 | Private remote session and encrypted delivery | Test one successful transfer, wrong device, locked PC, sleeping PC, changed file, stale request and interrupted delivery |
| E6 | Optional telephone gateway and sandbox ticket booking | Unverified calls reveal nothing. Duplicate events and uncertain payments cause no duplicate transactions |
| E7 | Independent security review, privacy controls, updates and recovery | Restore settings safely, revoke lost phone, test signed updates and document residual risks |

**APK download requirement** — In Windows Settings → Get Android app, display a download button and QR code for the same trusted HTTPS release URL. Keep pairing QR codes separate. Before a verified release exists, show “Android release unavailable.” Never present a debug APK as a production release. Verify signing identity, version upgrade and release checksum. Protect the release key and maintain a recovery plan. Confirm current Android distribution requirements for the target region before publication.

**Expanded delivery** — P1–P4 in section 6A are optional personal releases after the required E-series controls pass. The company pilot is a separate restricted build. Start its design with E0. Before any company evaluation require IT approval for synthetic testing, then run section 6B checks. Require separate written clearance before real code.

**Pilot release gate** — Record test evidence on Windows and a real Android device. Include canceled approvals, ambiguous instructions, duplicate callbacks, offline recovery, revoked permissions, wrong speakers, accidental claps, screen text masquerading as instructions, stale file versions and privacy-sensitive logs. Any unauthorized side effect blocks release. Document untested features plainly.

## 9. First Claude / Antigravity prompt

Place this file in a new dedicated folder and paste the following.

```text
Read Eva-Standalone-Plan.md in full. This is a separate product named Eva. Build E0 only. Preserve unrelated files. First inspect available tools and runtimes. Work locally in the project folder. Use Python 3.12, PySide6, SQLite and pytest. Keep dependencies pinned and document Windows PowerShell setup.

Create a real Windows tray application with a compact chat window, typed command box, manual open, visible privacy settings, pending approvals, emergency pause and sanitized activity history. Add a deterministic offline demo for help and a few clearly labeled sample translations. Implement real one-time reminder scheduling with a persistent store, explicit preview, approve once and deny controls. Show in-app reminders when the app is running and handle missed reminders on restart. Make the clock injectable.

Use only synthetic development fixtures. Add an automated policy test that denies company context, personal sync of work data and cloud fallback. Do not enable company mode in E0.

Build the mandatory deny-by-default action policy outside the chat model. Require an immutable action preview, expiry and single-use decision. E0 uses a local demo confirmation for reminders only. Block every sensitive capability until production authentication is implemented. No microphone, real screen capture, contact access, personal file searches, network calls, cloud AI, telephone provisioning, APK publishing, paid services, external messages, repository pushes or deployment. Do not add fake completion states.

Write tests for denial, cancellation, expiry, duplicate approval, changed parameters, unrecognized commands, persistence and exactly one reminder occurrence. Run available checks and report actual results. If Windows is unavailable, distinguish portable tests from pending Windows GUI verification. Create README.md, docs/STATUS.md and a manual Windows test checklist. Stop at E0 and wait for my permission before continuing.
```

### Reusable prompt for later phases

```text
Read Eva-Standalone-Plan.md, docs/STATUS.md and the current source. Implement only the milestone I explicitly name. Treat section 6B as mandatory. Use synthetic inputs only. Never include employer material in development prompts, tests or tools. Verify prior tests first. List required permissions, third-party dependencies and real-device checks. Implement offline fixtures for unavailable integrations and label them. Do not access my actual devices, microphone, screen, contacts, files or paid accounts without my explicit permission. Never publish, send, buy, deploy or push automatically. Test success, denial, expiry, ambiguity, cancellation and offline behavior. Report exact results and remaining blockers. Stop after the selected milestone.
```

## 10. Reference material

- [NIST SP 800-63B authentication guidance](https://pages.nist.gov/800-63-4/sp800-63b.html) — voice matching is unsuitable as an authentication credential.
- [Android foreground service restrictions](https://developer.android.com/develop/background-work/services/fgs/restrictions-bg-start) and [screen capture consent](https://developer.android.com/media/grow/media-projection).
- [Android sharing](https://developer.android.com/training/sharing/send) and [release distribution](https://developer.android.com/studio/publish).
- [Twilio incoming call webhooks](https://www.twilio.com/docs/usage/webhooks/webhooks-faq) — an example provider architecture. Confirm number availability and contract details before selection.
- [OWASP guidance on sensitive information disclosure](https://genai.owasp.org/llm2026/llm022026-sensitive-information-disclosure/) — background for the company pilot threat model.
