# Eva

Eva is a private personal assistant for one person. This repository holds the Windows desktop app; an Android companion comes later. The full vision is in `Eva-Standalone-Plan.md`.

**Current build on `Vallidev`: E1b, E2 and the first parts of E3, E4 and E5** (`main` holds E1a). Eva is a tray app you can type or, if you allow it, talk to. It sets reminders, opens programs and changes a file only after you approve that in a separate window with Windows Hello. It keeps notes, tasks and a small calendar. With Ollama installed it can also answer questions, in a local AI model on this PC. It can wait for "Hey Eva" or two claps, answer only your voice, prepare messages and mails for you to send, and look up weather, rates and articles; each of these is off or does nothing until you allow it. What you write stays on this PC, except the few words of a look-up you asked for. It remembers only what you save, reads only the folders you add, locks when Windows locks, and has an emergency pause, a Private mode and a Lockdown. English speech works well, Tamil speech with mistakes, and spoken Tanglish is experimental. `docs/STATUS.md` says exactly what works, what is limited and what is waiting.

![Eva's home screen in the Arc Blue theme, with its three-dimensional core](docs/screenshots/e1b/dark/50-home.png)

## Requirements

- Windows 11 (or 10) x64
- Windows Hello, at least a PIN: Windows Settings > Accounts > Sign-in options. Without it Eva runs, but keeps private data closed and approves nothing
- Python 3.14 installed for your user only, from python.org. Eva's scripts look for it at `%LOCALAPPDATA%\Programs\Python\Python314\python.exe`; other Python installs are left alone.

## Set up

From PowerShell, in the project folder:

```powershell
cd "D:\Eva Project"
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

This creates `.venv` and installs the exact package versions in `requirements\runtime.lock` and `requirements\dev.lock`. Every package's hash is checked and only prebuilt wheels are accepted. Nothing is installed globally. Versions and the Python 3.14 checks are in `docs/dependency-compatibility.md`.

## Run

```powershell
# Your Eva data, kept in %LOCALAPPDATA%\Eva
powershell -ExecutionPolicy Bypass -File scripts\run.ps1

# A demo with made-up reminders and no real authentication, kept in %LOCALAPPDATA%\Eva-Demo
powershell -ExecutionPolicy Bypass -File scripts\run.ps1 -Demo

# A normal Eva in another folder, for trying Windows Hello with made-up data
powershell -ExecutionPolicy Bypass -File scripts\run.ps1 -DataDir D:\eva-e1a-test
```

A demo and a normal folder can't be turned into each other. Starting this version on data from E0 upgrades it, and the E0 version can't open it afterwards.

Eva opens its window and puts an icon in the system tray. The first start shows a short welcome, then offers to set up Windows Hello and your recovery code. Closing the window keeps Eva running in the tray; use **Quit Eva** in the tray menu to stop it. Press **Win+Alt+E** anywhere for quick ask (Settings lets you choose another shortcut). Only one Eva runs per data folder; a second start shows a short notice and exits.

**Local AI (optional).** Install [Ollama](https://ollama.com) and a model yourself, then switch on "AI on this PC" in Settings. Eva never downloads a model. Check a model's licence before selling anything built on it. `qwen3:4b-q4_K_M` (Apache-2.0, 2.6 GB) understood most in our tests, but writes poor Tamil, like every model tried.

**Speech (optional).** `scripts\get_speech.py` fetches the speech engine and models, about 750 MB, into `D:\eva-speech`. Every file is pinned and checked, nothing is installed in Windows, and deleting the folder undoes it. Without it Eva uses Windows' own recogniser and voices.

```powershell
.venv\Scripts\python.exe scripts\get_speech.py
```

To start straight to the tray, run it directly with `--minimized`:

```powershell
$env:PYTHONPATH = "D:\Eva Project\src"
& "D:\Eva Project\.venv\Scripts\pythonw.exe" -m eva --minimized
```

Things to type on Home: `help`, `remind me to call the bank at 5 pm`, `remind me to stretch in 20 minutes`, `remind me to pay rent tomorrow at 9 am`, `translate "good morning" to tamil`, `add a task to water the plants`, `what is my day like?`, `open calculator`, `naalaikku kaalai 9 manikku bank-ku call panna remind pannu`, `pause everything`.

## Check

```powershell
powershell -ExecutionPolicy Bypass -File scripts\check.ps1              # lint, format, types, tests, dependency audit
powershell -ExecutionPolicy Bypass -File scripts\check.ps1 -SkipAudit   # same, without the online pip-audit lookup
powershell -ExecutionPolicy Bypass -File scripts\check.ps1 -RealGui     # also run the GUI tests on the real Windows desktop
```

Tests run with network sockets disabled and use synthetic data in temporary folders. GUI tests use Qt's offscreen platform unless `-RealGui` is given (windows will briefly appear). `pip-audit` is the only step that goes online: it sends the pinned package names and versions to the PyPI advisory service.

The owner's manual checks are in `docs/manual-test-checklist-windows.md`.

## Screenshots

Renders of Eva's own windows, made from synthetic data:

- `docs/screenshots/e1b/dark/` (Arc Blue) and `light/` (Arctic): every screen of the current build. `violet/` (Royal Violet) has the assistant's screens. AI answers in them come from a stand-in.
- `docs/screenshots/e1b/scaling/`: Home, approval, Settings, the lock page, the welcome, the recovery code and the factory-reset question at 100 % to 200 % for 1366x768, 1920x1080 and 2560x1440, with `results.json`.
- `docs/screenshots/e1a/`, `docs/screenshots/e0.2/`, `docs/screenshots/e0.1/` and `docs/screenshots/e0/`: the earlier builds, kept for before-and-after comparison.

To regenerate them (the walkthrough checks each step as it goes, with a software stand-in for Windows Hello):

```powershell
.venv\Scripts\python.exe scripts\capture_screenshots.py C:\path\to\an\empty\scratch\folder
.venv\Scripts\python.exe scripts\capture_screenshots.py C:\path\to\another\empty\folder --scaling
```

The script refuses your real data folder and any folder that is not empty. It renders only Eva's windows; it does not capture the screen.

## Measure

```powershell
powershell -ExecutionPolicy Bypass -File scripts\measure.ps1 -DataDir C:\path\to\an\empty\scratch\folder -Runs 10
```

In each run it starts three Evas side by side in the scratch folder: a demo with its window open and then minimised, a demo in the tray, and a normal folder that starts locked. It reports start-up time, memory and CPU, with warm-up apart from idle, the median and maximum over all runs, and the busiest second. Ten runs take about 25 minutes; leave the PC alone meanwhile. It stops only the Evas it started.

```powershell
.venv\Scripts\python.exe scripts\measure_core.py   # how smoothly the core moves, and what it costs
```

```powershell
.venv\Scripts\python.exe benchmarks\run_commands.py                       # typed commands, without a model
.venv\Scripts\python.exe benchmarks\run_speech.py people --language ta     # recognisers, on public recordings
.venv\Scripts\python.exe benchmarks\show_answers.py                       # what a model really answers
```

```powershell
.venv\Scripts\python.exe benchmarks\run_hands_free.py flow --wait phrase --owner   # whole conversations, with a made-up microphone
.venv\Scripts\python.exe benchmarks\run_wake.py --help     # wake phrase: missed, false alarms
.venv\Scripts\python.exe benchmarks\run_owner.py --help    # the owner's voice against 39 others
```

Results are in `benchmarks/results/`; `speech.md` explains them. No benchmark opens the microphone.

## Where Eva keeps data

`%LOCALAPPDATA%\Eva` (or the `-DataDir` folder):

| Path | What it is |
|---|---|
| `eva.db` | SQLite database. Reminder text, approval previews and your display name are encrypted with AES-256-GCM |
| `keys\dek.v1.bin` | The database key, wrapped by Windows DPAPI for your Windows account |
| `keys\recovery.v1.bin` | The same key, wrapped by your recovery code. The code itself is nowhere on the PC |
| `logs\eva.log` | Event names and short codes only; never what you typed |
| `backups\` | Copy of the database taken before each schema upgrade; clean-up removes it after 7 days, and Clear personal data or Factory reset removes it at once |

Privacy and security in Eva lets you preview and run clean-up, delete reminder history, clear personal data (your settings stay; you type "clear"), or factory reset Eva (everything goes, the key included, and Eva closes; you type "reset"). Eva says a deletion worked only after checking it. The database key works only for your Windows account on this PC. If it is missing or does not match, Eva changes nothing and asks for your recovery code. If you have lost that too, Eva can set the old data aside, undeleted, and start fresh.

## Project layout

| Folder | Contents |
|---|---|
| `src/eva/core` | Pure logic: policy, approvals, reminders, interpreter, activity history. No Qt, storage or Windows calls |
| `src/eva/infra` | SQLite store, DPAPI and encryption, logging, Windows glue (shortcut, single instance) |
| `src/eva/desktop` | PySide6 user interface |
| `src/eva/contracts` | Versioned message shapes shared with the future Android app |
| `tests` | Unit, integration and GUI tests |
| `benchmarks` | Test commands, measuring scripts and their results |
| `docs` | Architecture, security, plan, progress, test report, status |

## Documents

- `docs/STATUS.md`: what works today and what is pending
- `docs/ARCHITECTURE.md`: how Eva is built
- `docs/SECURITY.md`: threat model and safeguards
- `docs/DEPENDENCY_REQUEST.md`: voice and language models: what was fetched, licences, and what was not
- `docs/IMPLEMENTATION_PLAN.md`: milestones, the E0 checklist, E0.1 (§11), E0.2 (§12) and the owner's decisions (§10)
- `docs/enhanced-privacy-evaluation.md`: could Windows Hello protect the encryption key too? (not built)
- `docs/PROGRESS.md`: progress log
- `docs/TEST_REPORT.md`: test runs with real output
- `CHANGELOG.md`

## Licences

Bundled fonts: Mukta Malar and JetBrains Mono, both under the SIL Open Font License 1.1 (licence files next to the fonts in `src/eva/desktop/ui/assets/fonts/`). PySide6 is used under the LGPL-3.0, and the `winrt` packages for Windows Hello under the MIT licence.
