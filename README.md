# Eva

Eva is a private personal assistant for one person. This repository holds the Windows desktop app; an Android companion comes later. The full vision is in `Eva-Standalone-Plan.md`.

**Current build: E0 (foundation).** It is a tray app with typed chat, local reminders that only happen after you approve them in a separate window, an emergency pause, a lock screen, a tamper-evident activity history and a privacy page. It has no voice, camera, screen capture, file access, cloud AI, phone or network features. The "translation" is a small table of sample phrases and says so. See `docs/STATUS.md` for exactly what works and what does not.

![Eva home screen with a reminder request waiting for approval](docs/screenshots/01-home-with-request.png)

## Requirements

- Windows 11 (or 10) x64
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
# Your real Eva data, kept in %LOCALAPPDATA%\Eva
powershell -ExecutionPolicy Bypass -File scripts\run.ps1

# A separate folder for trying things out with made-up data
powershell -ExecutionPolicy Bypass -File scripts\run.ps1 -DataDir D:\eva-demo-data
```

Eva opens its window and puts an icon in the system tray. Closing the window keeps Eva running in the tray; use **Quit Eva** in the tray menu to stop it. Press **Win+Alt+E** anywhere for quick ask. Only one Eva runs per data folder; a second start shows a short notice and exits.

To start straight to the tray, run it directly with `--minimized`:

```powershell
$env:PYTHONPATH = "D:\Eva Project\src"
& "D:\Eva Project\.venv\Scripts\pythonw.exe" -m eva --minimized
```

Things to type on Home: `help`, `remind me to call the bank at 5 pm`, `remind me to stretch in 20 minutes`, `remind me to pay rent tomorrow at 9 am`, `translate "good morning" to tamil`, `pause everything`.

## Check

```powershell
powershell -ExecutionPolicy Bypass -File scripts\check.ps1              # lint, format, types, tests, dependency audit
powershell -ExecutionPolicy Bypass -File scripts\check.ps1 -SkipAudit   # same, without the online pip-audit lookup
powershell -ExecutionPolicy Bypass -File scripts\check.ps1 -RealGui     # also run the GUI tests on the real Windows desktop
```

Tests run with network sockets disabled and use synthetic data in temporary folders. GUI tests use Qt's offscreen platform unless `-RealGui` is given (windows will briefly appear). `pip-audit` is the only step that goes online: it sends the pinned package names and versions to the PyPI advisory service.

The owner's manual checks are in `docs/manual-test-checklist-windows.md`.

## Screenshots

`docs/screenshots/` holds renders of Eva's own windows made from synthetic data. To regenerate them (and run the 13-step walkthrough that checks them):

```powershell
.venv\Scripts\python.exe scripts\capture_screenshots.py C:\path\to\an\empty\scratch\folder
```

The script refuses your real data folder and any folder that is not empty. It renders only Eva's windows; it does not capture the screen.

## Where Eva keeps data

`%LOCALAPPDATA%\Eva` (or the `-DataDir` folder):

| Path | What it is |
|---|---|
| `eva.db` | SQLite database. Reminder text and approval previews are encrypted with AES-256-GCM |
| `keys\dek.v1.bin` | The database key, wrapped by Windows DPAPI for your Windows account |
| `logs\eva.log` | Event names and short codes only; never what you typed |
| `backups\` | Copy of the database taken before each schema upgrade |

Delete the folder to remove everything. The database key only works for your Windows account on this PC.

## Project layout

| Folder | Contents |
|---|---|
| `src/eva/core` | Pure logic: policy, approvals, reminders, interpreter, activity history. No Qt, storage or Windows calls |
| `src/eva/infra` | SQLite store, DPAPI and encryption, logging, Windows glue (shortcut, single instance) |
| `src/eva/desktop` | PySide6 user interface |
| `src/eva/contracts` | Versioned message shapes shared with the future Android app |
| `tests` | Unit, integration and GUI tests |
| `docs` | Architecture, security, plan, progress, test report, status |

## Documents

- `docs/STATUS.md`: what works today and what is pending
- `docs/ARCHITECTURE.md`: how Eva is built
- `docs/SECURITY.md`: threat model and safeguards
- `docs/IMPLEMENTATION_PLAN.md`: milestones and the E0 checklist
- `docs/PROGRESS.md`: progress log
- `docs/TEST_REPORT.md`: test runs with real output
- `CHANGELOG.md`

## Licences

Bundled fonts: Mukta Malar and JetBrains Mono, both under the SIL Open Font License 1.1 (licence files next to the fonts in `src/eva/desktop/ui/assets/fonts/`). PySide6 is used under the LGPL-3.0.
