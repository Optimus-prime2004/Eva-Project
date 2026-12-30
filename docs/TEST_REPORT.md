# EVA — Test Report

This report records only tests that were actually run, with the exact command, environment and output. Features without a recorded passing test are untested.

## Summary

| Milestone | Automated | Real Windows launch | Manual (owner) | Real device | Benchmarks |
|---|---|---|---|---|---|
| Wake phrase, owner's voice, Tanglish and communication (E5) | **4,222 passed** (offscreen; 5 more need a graphics driver and pass on the desktop) + **869 GUI passed** on the real Windows desktop; ruff, format, mypy strict and pip-audit clean | Done: walkthrough in three themes (156 checks), scaling matrix, start-up, memory and idle CPU, twelve conversations in a row with the real speech engines | **Pending**: items 91 to 159 | None: a made-up microphone, nothing played aloud | `benchmarks/results/speech.md`, `wake/`, `owner.json` |
| Hands-free Eva and PC control | **3,470 passed** (offscreen; 4 more need a graphics driver and pass on the desktop) + **812 GUI passed** on the real Windows desktop; ruff, format, mypy strict and pip-audit clean | Done: walkthrough in three themes (153 checks), scaling matrix, start-up, memory and idle CPU, the whole flow with the real speech engines | **Pending**: items 121 to 140 | None: a made-up microphone, nothing played aloud | `benchmarks/results/speech.md` |
| E3 and E4, first parts; speech | **3,028 passed** (offscreen; 4 more need a graphics driver and pass on the desktop) + **711 GUI passed** on the real Windows desktop; ruff, format, mypy strict and pip-audit clean | Done: walkthrough in three themes, scaling matrix, core's speed, start-up, memory and idle CPU | **Pending**: items 91 to 120 | None: no microphone, no real screen | `benchmarks/results/` |
| E1b and E2 | **1,651 passed** (offscreen; 4 more need a graphics driver and pass on the desktop) + **665 GUI passed** on the real Windows desktop; ruff, format, mypy strict and pip-audit clean | Done: walkthrough (111 checks, three themes), scaling matrix (15 of 15), core's speed, start-up, memory and idle CPU; a trial with a real local model | **Pending**: items 91 to 105 | None | See the run below |
| E1a | **1,334 passed** (offscreen) + **543 GUI passed on the real Windows desktop**; ruff, format, mypy strict and pip-audit clean | Done: start-up, memory and idle CPU measured, scripted walkthrough (70 checks, both themes), scaling matrix (all 15 combinations ok) | **Pending**: real Windows Hello through Eva, Win+L and sleep: `docs/manual-test-checklist-windows.md`, part E1a (items 66 to 90) | n/a | Measured (below) |
| Correction pass | **978 passed** (offscreen) + **389 GUI passed on the real Windows desktop**; ruff, format, mypy strict and pip-audit clean | Done: reset and quit with a real tray icon, start-up, memory and idle CPU measured, scripted walkthrough (44 checks, both themes), scaling matrix (all 15 combinations ok) | **Pending**: `docs/manual-test-checklist-windows.md` (65 items) | n/a | Measured (below) |
| E0.2 | **911 passed** (offscreen) + **325 GUI passed on the real Windows desktop**; ruff, format, mypy strict and pip-audit clean | Done: reset and quit with a real tray icon, start-up, memory and idle CPU measured, scripted walkthrough (44 checks, both themes), scaling matrix (all 15 combinations ok) | **Pending**: `docs/manual-test-checklist-windows.md` (60 items) | n/a | Measured (below) |
| E0.1 | **821 passed** (offscreen) + **266 GUI passed on the real Windows desktop**; ruff, format, mypy strict and pip-audit clean | Done: real launches, start-up, memory and idle CPU measured, scripted walkthrough (44 checks, both themes), scaling matrix (13 supported combinations ok, 2 below Eva's minimum window) | **Pending**: `docs/manual-test-checklist-windows.md` (53 items) | n/a | Measured (below) |
| E0 | **526 passed** (offscreen) + **45 GUI passed on the real Windows desktop**; ruff, format, mypy strict and pip-audit clean | Done: launch, shortcut registration, second instance, kill and relaunch, network check, resource use, scripted walkthrough (13 checks) | **Pending**: `docs/manual-test-checklist-windows.md` | n/a | Resource use measured (below) |

## Test environment

| Item | Value |
|---|---|
| OS | Windows 11 Home Single Language, **Insider Preview** build 28120 (results are not a substitute for a stable release, `SECURITY.md` R8) |
| Display | 125 % scaling (device pixel ratio 1.25) |
| CPU / RAM | Intel Core i5-12450HX, 12 logical CPUs / 11.7 GB |
| Python | 3.14.11 (per-user install), virtual environment `.venv` |
| Qt | PySide6-Essentials 6.12.1, Qt runtime 6.12.1; E0 used the default style `windows11`, E0.1 uses Fusion under Eva's style sheet (native style under high contrast) |
| Test tools | pytest 9.2.0, pytest-qt 4.5.0, pytest-socket 0.8.1 (`--disable-socket`), hypothesis 6.177.1 |
| Data | Synthetic only. Every run used a temporary or scratch data folder, never `%LOCALAPPDATA%\Eva` |

## Runs

### 2026-12-30 — Wake phrase, owner's voice, Tanglish and communication (E5)

Code at `be25486`; the commit that adds this entry changes only documents and pictures.

    ruff check, ruff format --check, mypy (strict)    clean; 206 files in src checked by mypy
    pytest, offscreen, in 4 parts side by side        4222 passed, 5 skipped in 271 s
    EVA_GUI_REAL=1 pytest tests/gui                   869 passed in 1096.87s, real desktop
    pip-audit --require-hashes (all three lock files) No known vulnerabilities found
    capture_screenshots.py, three themes              156 checks passed
    capture_screenshots.py --scaling                  15 of 15 combinations ok (2560x1440 offscreen)

The 5 skipped tests are GUI tests and ran in the desktop run, which used `27405c4`. The one commit after it changes how three kinds of sentence are read ("enakku ... sollu" and a price) and no window; its tests ran offscreen.

**Twelve conversations in a row**, how fast Eva answers, the wake phrase, the voice check and Tanglish: `../benchmarks/results/speech.md`.

**Idle, start-up and memory** (`measure.ps1`, 6 runs, 40 s each after 15 s to settle, nobody using the PC, AI, speech and sounds off):

| State | Median of one core | Highest | Runs above 1 % | Memory, highest |
|---|---|---|---|---|
| Window open | 0.31 % | 0.55 % | 0 | 184 MB |
| Minimised | 0.08 % | 0.12 % | 0 | 184 MB |
| Tray only | 0 % | 0 % | 0 | 153 MB |
| Locked | 0 % | 0.12 % | 0 | 172 MB |

Ready after launch: 2.1 s (median), 3.4 s at most, with three Evas starting at once. The cause of the runs above 1 % in the report below was Intel's graphics driver, which keeps working while a program holds on to it. Eva now gives it back after 10 s without movement. Graphics memory of an idle Eva: 0.2 MB on the Intel chip. The NVIDIA card showed 0 MB in use.

**Found while measuring, and fixed with a test:** the greeting was made only when it was needed after "only my voice" had been switched on (about 25 s on a busy PC, 0.9 s now), and a request refused by voice left its closed window on the screen.

**Independent review:** six rounds by one reviewer, on `f863e62..ca02b69`, `a174e40`, `3dad934`, `f18da0b`, `361e09b` and `27405c4`. No critical finding. Every important one is fixed with a test that failed first. The last verdict was "ready after one small fix"; that fix is `be25486`, which the reviewer has not seen. The minor points left are M25 to M28 in `STATUS.md`.

**Not run:** a real microphone, a person speaking or clapping, voices judged by ear, a real room, television or music, other people's voices at the owner's own PC, battery use (the PC was plugged in), a day or more without a break, a real Windows Hello prompt with the new screens, WhatsApp, a mail program, the real look-up services, a screen reader.

### 2026-12-30 — Hands-free Eva and PC control

On `Vallidev`, code at `cbbe06d`; the commit that adds this entry changes only documents and pictures.

    ruff check, ruff format --check, mypy (strict)    clean; 176 files in src checked by mypy
    pytest, offscreen, in 6 parts side by side        3470 passed, 4 skipped
    EVA_GUI_REAL=1 pytest tests/gui                   812 passed in 818.03s, real desktop
    pip-audit --require-hashes (all three lock files) No known vulnerabilities found
    capture_screenshots.py, three themes              153 checks passed
    capture_screenshots.py --scaling                  15 of 15 combinations ok (2560x1440 offscreen)

The 4 skipped tests need OpenGL and ran in the desktop run. The pictures were taken one line of code earlier (`84dc7ff`): the idle timer now stops when Eva closes.

**The whole flow** (`run_hands_free.py flow`, one run): real speech recognition and voices, a made-up microphone, made-up programs, a script that approves, nothing played aloud. Three requests, one of them "Chrome open pannu", were understood, approved, done and confirmed aloud; "That's all" sent Eva back to waiting. In an earlier run the same Tanglish request was misheard.

| Step | Time |
|---|---|
| End of a sentence to the words | 0.9 to 2.0 s |
| Words to the approval window | 0.04 to 0.06 s |
| Words to the question being heard | 1.4 to 1.8 s |
| Approval to "Done." | 0.03 to 0.05 s |

**Waiting for two claps** (45 s, made-up quiet room): 0.42 % of one core, 0.10 % the day before. Microphone off: 0.0 %.

**Idle, start-up and memory** (`measure.ps1`, 40 s each after 15 s to settle, nobody using the PC, AI, speech and sounds off). The version on GitHub (`1a73a93`) was measured in turn with this one, because the PC gave higher numbers than on 2026-12-29:

| State | This version | `1a73a93`, same evening |
|---|---|---|
| Window open, median of one core | 0.90 % (8 runs, 0.63 to 1.33 %) | 0.74 % (3 runs, 0.55 to 1.17 %) |
| Minimised, median | 0.49 % (8 runs, 0.23 to 1.05 %) | 0.47 % (3 runs, 0.35 to 0.63 %) |
| Tray only | 0 % | 0 % |
| Memory, window open / tray only | 195 to 198 MB / 144 to 148 MB | 181 to 183 MB / 130 MB |

Above the target of 1 % were 3 of the 8 runs with the window open, up to 1.33 %, and 1 of the 8 minimised. No timer was added that runs while the microphone is off, and the older version went above 1 % as well. The cause of the higher numbers was not found. Two more runs were left out because the mouse or keyboard was in use. Ready after launch: 1.7 to 1.8 s (median), 2.1 s at most.

**Independent review:** four rounds, on `54c0fe8`, `4839df6`, `279004b` and `84dc7ff`. No critical finding. All 11 important ones are fixed with tests that failed first; the last verdict is "ready". The fourth round read the code without running it, and the reviewer has not seen `cbbe06d`. Five minor points are open: M20 to M24 in `STATUS.md`.

**Not run:** a real microphone, a person speaking or clapping, voices judged by ear, the wake phrase and "only my voice" (their models aren't on this PC), music, typing, doors and television as false alarms, battery use, GPU use, long sessions, a real Windows Hello prompt with the new screens, a screen reader.

### 2026-12-29 — Languages, speech, planner, programs, files and screen text

On `Vallidev`, code at `a78181e`; the commit that adds this entry changes only documents.

    ruff check, ruff format --check, mypy (strict)    clean; 238 files formatted, 156 checked
    pytest, offscreen, in 4 parts side by side        3028 passed, 4 skipped (757 in each part)
    EVA_GUI_REAL=1 pytest tests/gui                   711 passed in 910.37s, real desktop
    pip-audit --require-hashes (all three lock files) No known vulnerabilities found
    capture_screenshots.py --scaling                  15 of 15 combinations ok (2560x1440 offscreen)

3,032 tests: 1,723 unit, 598 integration, 711 GUI. The 4 skipped ones need OpenGL and ran in the desktop run. The screenshots in `docs/screenshots/e1b/` are from 2026-12-28 (`f475798`); the later changes are to wording, secrets and speed, not to the look.

**A limit missed for part of the day.** `test_request_opens_approval_window_within_100ms` failed for some hours: 110 to 140 ms, and 125 to 133 ms with the code already on GitHub, which had passed before. The PC was short of memory, with a page file of 19.5 GB. Labels no longer measure their words again and again, and the window's style is set once. The limit was not changed. The test passed in both complete runs above.

**The core in the real window** (`measure_core.py`, 241 px at 125 % scaling, one run of 6 s each, Intel graphics):

| State | Pictures a second | One core |
|---|---|---|
| Start-up | 63 | 54 % |
| Working, listening, speaking | 30 | 22 to 28 % |
| Ready, once still; minimised | 0 | 0.0 % |

**Idle, start-up and memory** (`measure.ps1`, 3 runs, 40 s each after 15 s to settle; nobody used the PC; AI, speech and sounds off):

| State | Median of one core | Highest run | Highest, whole PC | Memory |
|---|---|---|---|---|
| Window open | 0.47 % | 0.51 % | 0.042 % | 184 MB |
| Minimised | 0.27 % | 0.78 % | 0.065 % | 184 MB |
| Tray only | 0 % | 0 % | 0 % | 131 MB |
| Locked | 0.23 to 0.35 % | 0.39 % | 0.033 % | 182 MB |

Ready after launch: 1.6 to 1.8 s (median), 1.9 s at most.

**Speech, commands and models:** `../benchmarks/results/speech.md`, `commands-rules.json`, `commands-models.json`, `answers-qwen3-4b.md`. The typed commands were scored again after the last changes to the rules: no difference. The runs with models and with speech were not repeated after them.

**Independent review:** nine rounds, `superpowers/plans/2026-12-28-e3-e4-build.md`. No critical finding is open. The reviewer has not seen the fixes for the ninth round.

**Not run:** a real microphone, a person speaking to Eva, voices judged by ear, a native speaker's check of the Tamil, a real Windows Hello prompt with the new screens, the owner's real screen, a screen reader, battery use, long sessions, a real 1440p screen.

### 2026-12-28 — E1b and E2: new look, voice and local AI

On `Vallidev`, the commit that adds this entry.

    ruff check, ruff format --check, mypy (strict)    clean; 190 files formatted, 135 checked
    pytest, offscreen, in 4 parts side by side        1651 passed, 4 skipped (371 + 196 + 94 + 990)
    EVA_GUI_REAL=1 pytest tests/gui                   665 passed in 633.76s, real desktop
    pip-audit --require-hashes (both lock files)      No known vulnerabilities found
    capture_screenshots.py, three themes              49 + 49 + 13 checks passed
    capture_screenshots.py --scaling                  15 of 15 combinations ok (2560x1440 offscreen)

1,655 tests: 469 unit, 521 integration, 665 GUI. The 4 skipped ones draw the core and need OpenGL, which Qt's offscreen platform lacks; they run in the desktop run.

**Found on the real desktop.** An earlier full run there had 1 failure in 657: the "Done" glow takes 2.7 s in three dimensions, and the test allowed 2.5 s from the old drawing. The look is meant to be that way. The desktop wait is now 6 s, and a new test without a clock holds every change of state to 3 s.

**The core in the real window** (`measure_core.py`, 241 px at 125 % scaling, one run of 5 s each, Intel graphics):

| State | Pictures a second | One core |
|---|---|---|
| Start-up | 62 | 39 % |
| Working, listening, speaking | 30 | 26 to 29 % |
| Ready, once still | 0 | 0.9 % |
| Minimised | 0 | 0.0 % |

Before a fix the middle row was 21 a second: Windows rounded a 33 ms timer up to about 47 ms.

**Idle, start-up and memory** (`measure.ps1`, 3 runs, 40 s each after 15 s to settle; nobody used the PC; AI and sounds off). Taken just before that timer fix, which changes only a moving core:

| State | Median of one core | Highest run | Highest, whole PC | Memory |
|---|---|---|---|---|
| Window open | 0.51 % | 0.66 % | 0.055 % | 178 MB |
| Minimised | 0.35 % | 0.51 % | 0.042 % | 178 MB |
| Tray only | 0 % | 0.04 % | 0.003 % | 124 MB |
| Locked | 0.39 to 0.47 % | 0.63 % | 0.052 % | 181 MB |

Ready after launch: 1.5 to 1.6 s (median), 1.8 s at most. E1a had about 1.0 s and 103 to 117 MB: the 3D core costs roughly half a second and 60 MB.

**Trial with a real model.** Eva's real window and controller, on made-up data, with `qwen2.5:1.5b-instruct` in Ollama and a Windows voice whose sound went to a stand-in. First answer after 15.2 s (loading), the next two after 0.4 s and 1.2 s. A follow-up question was understood. A Tanglish reminder stopped at the approval window. A WhatsApp request was refused as unavailable. Locking took 0.05 s. Five questions are a trial, not a measure of quality; earlier trials showed the installed models to be weak in Tamil.

**Not run:** a real microphone, a person's voice, sound judged by ear, a real Windows Hello prompt with the new screens, a screen reader, battery use, the RTX 2050 for drawing, long sessions, a real 1440p screen. **No independent review** was made of E1b and E2.

### 2026-12-24 — E1a, Windows not reporting its lock screen; CPU check — final check

On `Vallidev` at `5b55993` (all code of E1a; later commits change documents and screenshots only).

    ruff check src tests scripts                      All checks passed!
    ruff format --check src tests scripts             145 files already formatted
    python -m mypy                                    Success: no issues found in 94 source files
    python -m pytest (8 processes, offscreen)         1334 passed (791 + 38 + 43 + 192 + 84 + 37 + 41 + 108)
    EVA_GUI_REAL=1 python -m pytest tests/gui         543 passed in 403.59s, real desktop
    pip-audit --require-hashes (both lock files)      No known vulnerabilities found
    capture_screenshots.py                            70 checks passed
    capture_screenshots.py --scaling                  15 of 15 combinations ok (2560x1440 offscreen)

1,334 tests: 347 unit, 444 integration, 543 GUI.

**What was wrong.** When Windows refused to report its lock screen, Eva asked again every 30 seconds but could be unlocked and stay open meanwhile. The first 22 core tests for the new rule all failed before the change. They cover a refusal at start-up, during set-up, during recovery and in normal use, refusals repeated and ended, answers to prompts opened before the refusal, a full disk, a restart, Lockdown and demo folders. The rule itself is in `SECURITY.md` §7.1.

**An earlier full run on nearly the same code had one failure:** `test_request_opens_approval_window_within_100ms` took 104 ms while the type check ran beside eight test processes. Alone it passed 5 of 5 times, and the time to open the window is about the same as in the commit before (medians 64 to 67 ms and 57 to 63 ms). The final run above passed.

**Do the tests notice?** The new rules and fixes were undone one at a time in a copy: 21 for the rule, 11 for the review fixes. At first three of the 21 were not noticed: two got a test, and one line was redundant and was removed. The two last corrections were each made after a test that failed first.

**Not run:** a real refusal by Windows (simulated), monitoring that stops after Windows has agreed (Windows gives no sign of that), and everything listed under the earlier E1a runs.

### 2026-12-24 — E1a — CPU over 10 runs, warm-up and sustained

`measure.ps1 -Seconds 60 -Runs 10`, then `-Seconds 300 -Runs 1`, code at `5b55993`, on mains power, no tests running. Other programs on the PC (an editor, sound, antivirus) used about 30 % of the whole processor just before. Each run starts three Evas side by side. Figures are % of one core; divide by 12 for the whole machine.

| State | Median of 10 | Highest of 10 | 5 minutes on end | Busiest second (median) |
|---|---|---|---|---|
| Window open and in front | 0.273 | **1.067** (run 9), otherwise 0.417 | 0.229 | 3.1 |
| Window minimised | 0.052 | 0.104 | 0.068 | 3.1 |
| Tray only, first and second minute | 0; 0.026 | 0.026; 0.052 | 0.026; 0.016 | 0; 1.6 |
| Normal folder, locked, first and second minute | 0; 0 | 0.052; 0.052 | 0.005; 0 | 0; 0 |

Windows counts CPU time in steps of 16 ms, so a busiest second of 3.1 % is two steps.

**Warm-up, not part of the figures above:** from launch until 10 s after it was ready, an Eva used 0.92 to 1.06 s of CPU time (median by kind of start; highest 1.25 s). Ready after 0.94 to 1.14 s (median; highest 1.32 s) with three starting one after the other. Memory at most 117.9 MB.

**Target, under 1 % of one core when idle: met** in every idle run and over five minutes. Run 9 with the window open was not idle: the mouse or keyboard was used in 30 of its 60 seconds, and Eva's windows were opened or minimised in 17 and 29 of them. It is the only such run and the only one over 1 %.

**The 5.26 % and 1.25 % of the run before.** They did not come back in 11 runs. A trace of three idle Evas over a minute showed only their own timers: every 30 seconds, the blinking text cursor, and a few single ones after the start. There is no polling loop, and the orb stands still when idle, locked, minimised or in the tray. Using the window costs far more: about 570 ms of CPU time per second while it is resized, 86 ms while pages are changed. Five to six seconds of resizing equal the 3,156 ms behind the 5.26 %. So someone using Eva during that run is the likely cause. It is not proven, because the script did not record it then; it does now. No application code was changed for this.

### 2026-12-24 — E1a, restricted setup mode — final check

On `Vallidev` at `7c29336` (all code of E1a; later commits change documents and screenshots only).

    ruff check src tests scripts                      All checks passed!
    ruff format --check src tests scripts             143 files already formatted
    python -m mypy                                    Success: no issues found in 94 source files
    python -m pytest (8 processes, offscreen)         1280 passed (759 + 38 + 41 + 192 + 82 + 37 + 41 + 90)
    EVA_GUI_REAL=1 python -m pytest tests/gui         521 passed in 375.90s, real desktop
    pip-audit --require-hashes (both lock files)      No known vulnerabilities found
    capture_screenshots.py                            64 checks passed
    capture_screenshots.py --scaling                  15 of 15 combinations ok (2560x1440 offscreen)

1,280 tests: 347 unit, 412 integration, 521 GUI.

**What the owner's decision of 2026-12-23 changed.** Each of its twelve rules was compared with the code. The gaps, each confirmed by a test that failed first: a set-up whose Windows prompt was open still finished after a Windows lock; open questions stayed through a lock and blocked the way to unlock; quick ask, an unsaved name and a half-typed code at start-up stayed; the conversation stayed when the core had trouble; Eva did not ask Windows again after a refusal to report its lock screen.

**Moving E0 data and putting copies back** (`test_migration_restore.py`, synthetic folders made with the released E0 code, a stand-in for Windows' key protection): the upgrade keeps everything through set-up, a restart and a key change; the copy equals the E0 database; copies put back before set-up, over an owner's data, after a key change, and as a whole folder never open without Windows Hello or the recovery code. A one-time check with the real E0 code: it opens the copy with every reminder and refuses the upgraded folder.

**Do the tests notice?** The new rules and fixes were undone one at a time in a copy. Six were not noticed at first (one of them found by the reviewer): for five, a test was made stricter or added; the sixth line was redundant and was removed. In the end a test failed for each of the 29.

**Idle CPU, three runs of `measure.ps1 -Seconds 60`, % of one core (of all 12):**

| State | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| Window visible | 0.365 (0.0304) | 0.338 (0.0282) | 0.208 (0.0174) |
| Window minimised | **5.260 (0.4383)** | 0.078 (0.0065) | 0.026 (0.0022) |
| Tray only | 0 | 0 | 0 |
| Normal folder, locked | **1.250 (0.1042)** | 0 | 0 |

Run 1 is over the target of 1 % of one core in two states. It did not happen again in runs 2 and 3, on the same code with nothing else started, and its cause is unknown. Memory 102.6 to 117.2 MB; start 0.94 to 1.12 s.

**Not run:** the same as in the run below. In addition, what Windows does with an open Windows Hello prompt at a real Win+L is not known; the tests cover both possible answers.

### 2026-12-23 — E1a — final check

On `Vallidev` at `ab10a78` (all code of E1a; later commits change documents and screenshots only).

    ruff check src tests scripts                      All checks passed!
    ruff format --check src tests scripts             141 files already formatted
    python -m mypy                                    Success: no issues found in 94 source files
    python -m pytest (8 processes, offscreen)         1237 passed (746 + 38 + 35 + 192 + 82 + 37 + 41 + 66)
    EVA_GUI_REAL=1 python -m pytest tests/gui         491 passed in 310.20s, real desktop
    pip-audit --require-hashes (both lock files)      No known vulnerabilities found (run at 1f46d19; the lock files are the same)
    capture_screenshots.py                            64 checks passed
    capture_screenshots.py --scaling                  15 of 15 combinations ok (2560x1440 offscreen)

1,237 tests: 347 unit, 399 integration, 491 GUI.

**A first real-desktop run, at `1f46d19`, failed: 490 of 491.** `test_the_message_box_keeps_its_height_with_a_request_waiting[480x296]` failed again in 6 of 6 repeats and passes on `main`, so E1a caused it: in a demo folder, at the smallest size, 125 % text and with every notice showing, the new demo strip left the message box 2 px short. Short pages now use less space around the box. The test also compares the box with the height it asks for, so it fails offscreen too without the fix.

**Do the tests notice?** 23 protections and review fixes were undone one at a time in a copy; a test failed for each.

**Not run:** a real Windows Hello prompt through Eva's own code (task A1 used a separate test program with the owner), fingerprint or face, a PIN reset, a locked-out PIN, a real Win+L, sleep or user switch (tests send Windows' own messages to Eva's window), a real full disk or power loss (simulated), a screen reader, a real 2560x1440 screen, another Windows version.

### 2026-12-23 — E1a — start-up, memory and idle CPU

`measure.ps1 -Seconds 60`, code at `ab10a78`. The first three states use a demo folder, the last a normal folder with a software key:

    start-up: app.started after 1.01 s, window shown after 1.01 s
    tray start-up: app.started after 0.96 s
    normal folder: app.started after 0.88 s, window shown after 0.88 s

    State                 CPU ms Over s % of one core % of all 12 Working set MB Private MB
    Window visible           109     60         0.182      0.0152          111.8       67.3
    Window minimised          16     60         0.026      0.0022          111.9       67.4
    Tray only (no window)     16     60         0.026      0.0022          104.8       63.4
    Normal folder, locked      0     60             0           0          110.2       65.6

All targets are met (idle CPU under 1 %, memory under 250 MB, start under 3 s). Memory is about 5 MB above the correction pass. Each figure is one run.

### 2026-12-23 — E1a — independent review

A fresh reviewer agent (no earlier context) read all of E1a in a copy, with synthetic data and no access to Windows Hello. It found no way to approve, unlock, resume or reset without a valid signature for exactly that action. The same reviewer then checked the corrections twice.

| Round | Code | Found | Result |
|---|---|---|---|
| Review | `93d7139` | 0 critical, 8 important, 10 minor | All 18 confirmed in the code and fixed; 40 new test cases failed first |
| Re-review | `ba651bf` | The 18 are resolved, two with small gaps; 1 important, 7 minor | All 8 fixed; 16 new test cases failed first |
| Final re-check | `1f46d19` | The 8 are resolved; 0 critical, 0 important, 4 minor | Verdict: **ready**. The four are recorded, not fixed (`STATUS.md` M17 to M19; one was a gap in `SECURITY.md` §7.1, now closed). M17 to M19 were fixed later, see the next rows |
| Restricted setup mode | `557a4bf` | 0 critical, 0 important, 6 minor; none of the twelve rules could be broken, 24 late answers to old prompts included | All 6 fixed |
| Re-check | `34254d3` | The 6 are resolved; 7 minor, 5 of them wording in the documents | All 7 fixed |
| Last look, by reading only | `7c29336` | The 7 are resolved; 2 small wording points | Verdict: **ready** if the tests pass, which they did. Both corrected |
| Windows not reporting its lock screen | `700a6bc` | 0 critical, 0 important, 7 minor. 32 core operations tried in four states: none gave or changed private data | Verdict: **ready**. 6 fixed; the seventh (no Stop button while locked) is explained in `SECURITY.md` §7.1 |
| Re-check | `ea5f5d9` | The 6 are resolved, one with a small gap; 120 random orders of refusals, set-ups, locks and restarts never opened Eva wrongly or locked the owner out; 2 minor in the code, the rest in `measure.ps1` and the documents | Verdict: **ready**. Fixed |
| Last look, by reading only | `914eaac` | Resolved; 1 optional point | Verdict: **ready**. Fixed in `5b55993`, after a test that failed; the reviewer has not seen that last change |

The important ones, all fixed:

1. History entries cut off the end were noticed only until Eva wrote something new.
2. The first recovery code could be made without Windows Hello.
3. Losing Windows Hello before there was a recovery code left no way on.
4. On a PC without Windows Hello, the first Win+L locked Eva for good.
5. A fresh start that failed on a full disk could stop Eva from starting.
6. After an error while replacing the code, nothing said that the old one had stopped working.
7. On a full disk, Lock left private text on screen and Pause did not pause.
8. Private mode left earlier messages on Home.
9. (Re-review) An error at the moment set-up was saved could make Windows forget the key Eva had just stored.

The reviewer's own probes: 24 random runs of 60 steps with 566 injected database failures gave no false history alarm; failing each database statement of the set-up in turn never lost the owner's key. It did not see the layout fix in `ab10a78`, which changes spacing only.

### 2026-12-22 — E0 merge — complete check on `main`

First run, on the merged code at `63356af`: everything passed except **1 of 389 GUI tests on the real desktop**, `test_command_notes_stay_on_one_line_when_there_is_room`. It failed in 5 of 8 repeats. The test read positions 20 ms after a resize; 14 timed runs showed the layout right within 75 ms every time. It had passed in earlier full runs by luck.

The test now waits, for at most 2 seconds, until the same assertions hold. No application code changed. It passed 25 of 25 times on the real desktop, and still fails for two layouts broken on purpose (notes always beside, notes always below).

Second run, on `main` at `7ae2810`, the commit that was pushed:

    ruff check / ruff format --check                  All checks passed! / 126 files already formatted
    python -m mypy                                    Success: no issues found in 87 source files
    python -m pytest (7 processes, offscreen)         978 passed (27 + 589 + 37 + 41 + 10 + 82 + 192)
    EVA_GUI_REAL=1 python -m pytest tests/gui         389 passed in 227.00s, real desktop
    pip-audit --require-hashes (both lock files)      No known vulnerabilities found

### 2026-12-22 — Correction pass — final check

On `Vallidev` at `3d3b7e3` (all code of this pass; later commits change documents only). The parts of `scripts\check.ps1 -RealGui` were run separately with the same commands and settings.

    ruff check src tests scripts                      All checks passed!
    ruff format --check src tests scripts             126 files already formatted
    python -m mypy                                    Success: no issues found in 87 source files
    python -m pytest (7 processes, offscreen)         978 passed (27 + 589 + 37 + 41 + 10 + 82 + 192)
    EVA_GUI_REAL=1 python -m pytest tests/gui         389 passed in 225.02s, real desktop
    pip-audit --require-hashes (both lock files)      No known vulnerabilities found
    capture_screenshots.py                            44 checks passed
    capture_screenshots.py --scaling                  15 of 15 combinations ok (2560x1440 offscreen)

978 tests: 347 unit, 242 integration, 389 GUI. Two E0 and E0.1 tests were removed because the brief changed what they proved: one expected text to be cut at 1,000 characters, one expected hidden and new text to be joined.

| Asked for in the brief | Test |
|---|---|
| Concurrent start during a reset | `test_no_other_eva_can_start_while_a_reset_runs`, `test_a_second_eva_touches_nothing_in_the_data_folder` |
| Interrupted reset | `test_eva_starts_after_a_reset_that_was_killed` (3 stages), `test_a_reset_whose_exit_was_lost_is_not_kept_for_a_later_quit` |
| Locked files, partial failure | `test_a_locked_file_is_reported_and_the_reset_never_resumes_by_itself`, `test_a_reset_that_breaks_says_so_and_releases_the_folder`, `test_a_shutdown_problem_does_not_keep_the_database_open` |
| Restart after a reset | `test_eva_starts_as_new_after_a_successful_reset` |
| Drafts kept apart, never sent | `gui/test_drafts.py` |
| Small windows, large text | `gui/test_small_windows.py` |
| Global shortcut, Windows settings, clock | `test_eva_acts_on_real_windows_messages` |

The reset tests run Eva in separate processes on temporary folders. The locked file, killed reset and restart cases also pass on the code before this pass: they show that those cases hold, not that something changed.

**Real tray icon:** Factory reset and Quit, each with a reminder card, an approval window and quick ask open: 6 of 6 closed Eva at once; the database was gone after each reset and intact after each quit.

**Not run:** a real key press of Win+Alt+E (tests send the Windows message to Eva's own window instead), a real 2560x1440 screen, a real change of Windows scaling, a screen reader, real sleep, power loss, battery drain, and the owner's manual checklist.

### 2026-12-22 — Correction pass — start-up, memory and idle CPU

`measure.ps1 -Seconds 60`, same method and PC as before, code at `3d3b7e3`:

    start-up: app.started after 1.04 s, window shown after 1.04 s
    tray start-up: app.started after 0.99 s

    State                 CPU ms Over s % of one core % of all 12 Working set MB Private MB
    Window visible           156     60          0.26      0.0217          106.9       62.4
    Window minimised          31     60         0.052      0.0043            107       62.4
    Tray only (no window)      0     60             0           0           99.4         58

All targets are met (idle CPU under 1 %, memory under 250 MB, start under 3 s). Idle CPU with the window open is above E0.2's 0.10 % and below E0.1's 0.31 %. Each figure is one run, so this may be variation or a small real cost; one run cannot tell.

### 2026-12-22 — Correction pass — independent review

A fresh reviewer agent (Claude Opus, no earlier context) worked in copies with synthetic data. **Earlier findings:** it checked every critical and important finding of the E0.1 and E0.2 reviews, mostly by undoing the fix and running its test (parts of E0.1 findings 1 and 2 were only read). Of 30 fixes undone, this pass's included, 28 made a test fail. All earlier findings were fixed except I5, which was only partly fixed. **This pass:** no critical, 2 important, 5 minor.

| # | Finding | Fix | Test (failed first) |
|---|---|---|---|
| N1 (important) | A tooltip read the owner's text as HTML and loaded images it named; new in this pass | Escaped | `test_a_tooltip_shows_markup_as_text`, `test_no_tooltip_loads_an_image_named_in_the_owners_text` |
| N2 (important, rest of I5) | Nothing was shown when the log or data folder could not be opened | A notice | `test_a_start_that_fails_before_the_database_says_so` |
| N3 | A leftover lock was called a running Eva | Its own message | `test_a_leftover_lock_is_not_called_a_running_eva` |
| N4 | Stop, while paused, moved half-typed text out of the box | Only pause and lock hide text | `test_stop_while_paused_leaves_the_text_being_typed` |
| N5 | The shortcut opened quick ask over a question | The question comes forward | `test_the_shortcut_does_not_open_quick_ask_over_a_question` |
| N6 | A late motion refresh used a closed database | Ignored after shutdown | `test_a_windows_setting_change_after_shutdown_is_ignored` |
| N7 | Quick ask cut text at 32,767 characters | No cut | `test_quick_ask_keeps_a_very_long_paste_whole` |

It also found the test for I2 (long text in the approval window) too weak; `test_the_last_character_of_a_long_word_is_painted` now compares pictures and fails when the painting is undone.

**Re-check at `1c06a46` by the same reviewer: all seven and I5 fixed; "ready to merge into main: Yes".** Three processes competing for the lock never got in together (2,769 times taken). 218 random and systematic orders of pause, lock, stop and clear showed no hidden text. It found three new minor points: a tooltip's markup reached screen readers and a write-protected folder got the wrong advice (both fixed at `3d3b7e3`, each with a test that failed first, not seen by the reviewer), and a read-only leftover lock is still called a running Eva (`STATUS.md` L19).

### 2026-12-22 — E0.2 — final check after the review fixes

On `Vallidev` at `a404374` plus documents. To save time the parts of `scripts\check.ps1 -RealGui` were run side by side instead of through the script; the commands and settings are the same, and the counts were checked against the full collection (911).

    ruff check src tests scripts                      All checks passed!
    ruff format --check src tests scripts             123 files already formatted
    python -m mypy                                    Success: no issues found in 87 source files
    python -m pytest (6 processes, offscreen)         911 passed (18 + 586 + 38 + 42 + 47 + 180)
    EVA_GUI_REAL=1 python -m pytest tests/gui         325 passed in 182.31s, Qt platform windows (real desktop)
    pip-audit --require-hashes (both lock files)      No known vulnerabilities found

911 tests: 347 unit, 239 integration, 325 GUI. All E0 and E0.1 tests are kept; expectations changed only where the owner's brief changed the behaviour (deletion, the 7-day boundary, the smallest window).

| Asked for in the brief | Where |
|---|---|
| Conversation reset | `test_application.py`, `gui/test_redesign.py`, `gui/test_surfaces.py` |
| Deletion failures (temporary folders only) | `test_deletion.py`, `gui/test_app.py` |
| Retention boundary (7 days, one second either side) | `test_retention.py` |
| Privacy and permission checks | `test_policy.py`, `test_approvals.py`, `test_lock_and_privacy.py`, `test_boundaries.py`, `gui/test_surfaces.py` |
| Damaged data | `test_damaged_data.py`, `gui/test_app.py` |

**Not run:** a real 2560x1440 screen, a real change of Windows scaling, a screen reader, real sleep and clock changes, battery drain, and the owner's manual checklist.

### 2026-12-22 — E0.2 — leaving Eva with a real tray icon

The review's critical finding could only be simulated offscreen, so it was also checked on the real desktop with a real tray icon, a stand-in key protector and temporary data folders. Factory reset and Quit were each tried with a reminder card, an approval window and quick ask open: **6 of 6 closed Eva at once**, with no window left. The database was gone after each reset and intact after each quit.

### 2026-12-22 — E0.2 — start-up, memory and idle CPU

Same command, method and PC as E0.1 (`measure.ps1 -Seconds 60`, on AC power, nothing else running), final code at `a404374`:

    start-up: app.started after 1.00 s, window shown after 1.01 s
    tray start-up: app.started after 1.03 s

    State                 CPU ms Over s % of one core % of all 12 Working set MB Private MB
    Window visible            62     60         0.104      0.0087          105.4       60.6
    Window minimised          16     60         0.026      0.0022          104.3       60.7
    Tray only (no window)      0     60             0           0             98       57.2

| Measure | E0.1 | E0.2 | Target |
|---|---|---|---|
| Idle CPU, window open | 0.31 % of one core, 0.026 % of all 12 | 0.10 % of one core, 0.009 % of all 12 | < 1 %: met both ways |
| Idle CPU, minimised | 0.10 % of one core | 0.03 % of one core | < 1 % |
| Idle CPU, tray only | 0.03 % of one core | Below what Windows can measure here (one 16 ms step) | < 1 % |
| Memory, window open | 103.6 MB working set | 105.4 MB working set | < 250 MB |
| Launch to `app.started` | 0.92 s | 1.00 s (tray 1.03 s) | < 3 s |

One run each. Windows counts CPU time in steps of about 16 ms, so the CPU differences are a few steps and should be read as "no heavier than E0.1", not as a threefold gain. Start-up is about 0.1 s slower, which may be run-to-run variation or a real cost; one run cannot tell.

### 2026-12-22 — E0.2 — walkthrough, screenshots and scaling matrix

`scripts\capture_screenshots.py <empty folder>`: Qt platform `windows`, **44 checks passed** (22 per theme), 22 images per theme in `docs/screenshots/e0.2/`. With `--scaling`: **all 15 combinations ok**, including 1366x768 at 175 % (781x391 free) and 200 % (683x336 free), which E0.1 did not support. 2560x1440 ran offscreen because this PC's screen is 1920x1080. The matrix checks that the window, dialogs and welcome fit, that Approve, Deny, Pause, Lock, Resume and Unlock can be reached, and that the status is written in words.

### 2026-12-22 — E0.2 — independent review

A fresh reviewer agent (Claude Opus, no earlier context) read all of `src/eva` at `49ce359`, E0 and E0.1 code included, wrote its own probes with synthetic data and ran the suite (873 passed). Verdict: **not ready**: 1 critical, 8 important, 17 minor. All critical and important findings were confirmed and fixed.

| # | Finding | Fix | Test (failed first) |
|---|---|---|---|
| C1 | With a tray icon and another window open, Quit and Factory reset could silently not happen; the reset then ran at a later Quit and erased newer data | Leaving no longer asks the windows for permission | `test_leaving_always_works_while_other_windows_are_open` |
| I1 | Ctrl+Z in quick ask brought hidden or cleared text back | The field is emptied without undo history | `test_undo_never_brings_hidden_text_back` |
| I2 | Long unbroken text was cut off in the approval window | Such text wraps; nothing is added to it | `test_the_approval_window_shows_all_of_a_long_link` |
| I3 | A card hidden during a pause was too small after Resume | The card follows its text | `test_a_card_masked_during_pause_fits_its_text_after_resume` |
| I4 | A failing tick repeated at full speed; one unreadable reminder blocked the rest | Growing wait up to 30 s; the damaged one is announced without its text | `test_a_tick_that_keeps_failing_slows_down`, `test_an_unreadable_reminder_does_not_hold_back_the_others` |
| I5 | Some start-up failures showed nothing | A notice and a log entry (only partly fixed here; completed in the correction pass) | `test_a_failed_start_says_so_and_deletes_nothing` |
| I6 | Verify failed with an error on some damaged entries | They are reported as a broken history | `test_verify_reports_an_entry_that_cannot_be_read` |
| I7 | A folder in use could end a reset without its report | The report always comes | `test_factory_reset_reports_even_when_an_empty_folder_is_in_use` |
| I8 | A reset followed a linked `keys` folder and deleted files elsewhere | Links are reported, not followed; only Eva's file names are removed | `test_factory_reset_never_follows_a_linked_folder` |

Eight minor findings were fixed too, because they could lose data, skip a reminder, mislead or weaken an approval: an interrupted reset leaving an old copy, a minimised approval window, the digest sent on approval, an approval that fails, a hidden card dismissed unread, a day said first, a false promise that text returns, and the key file not forced to disk. A ninth, that Verify cannot see newest entries cut off the end, is documented as a limit (`SECURITY.md` E0.2-1). The others are in `STATUS.md` (M10 to M16) or were already listed there (M1).

### 2026-12-22 — E0.1 — final check after the review fixes

Command: `powershell -ExecutionPolicy Bypass -File scripts\check.ps1 -RealGui`, on `feature/e0-foundation` at `f10cfcc` (all review fixes in).

Result: all checks passed.

    == ruff check
    All checks passed!
    == ruff format --check
    115 files already formatted
    == mypy (strict)
    Success: no issues found in 83 source files
    == pytest
    Qt platform for GUI tests: offscreen
    collected 821 items
    ======================= 821 passed in 69.49s (0:01:09) ========================
    == pytest tests\gui on the real Windows platform
    Qt platform for GUI tests: windows (real desktop)
    collected 266 items
    ======================= 266 passed in 87.56s (0:01:27) ========================
    == pip-audit
    No known vulnerabilities found
    ALL CHECKS PASSED

821 tests: 342 unit, 213 integration, 266 GUI. Windows PowerShell 5.1 prints pip-audit's message wrapped as a `NativeCommandError` because the tool writes it to stderr; the exit code was 0. The walkthrough (44 checks) and the scaling matrix were re-run after the fixes with the same results as below; the screenshots in `docs/screenshots/e0.1/` are from that run.


### 2026-12-22 — E0.1 — start-up, memory and idle CPU

Command (Eva runs for real against an empty scratch folder; the script refuses the real data folder and stops only the process it started):

    powershell -ExecutionPolicy Bypass -File scripts\measure.ps1 -DataDir <empty scratch folder> -Seconds 60

**Method.** Start-up is timed from launching `pythonw -m eva` to the `app.started` line in `eva.log` and to the main window getting a window handle (polled every 50 ms). CPU is the process's `TotalProcessorTime` over 60 s, after 10 s to settle, for the real interpreter process (the venv's `pythonw.exe` is a launcher stub that starts it as a child). It is reported two ways: **% of one core** (CPU time ÷ wall time) and **% of all 12 logical processors** (that figure ÷ 12). Memory is the working set and private bytes at the end of the window. The welcome tour was marked as seen first, so the measured state is the everyday one. Windows 11 Insider build 28120, 125 % scaling, on AC power (checked just after the run).

Result (final code at `f10cfcc`, after the review fixes; on AC power, battery status 2):

    start-up: app.started after 0.92 s, window shown after 0.92 s
    tray start-up: app.started after 0.87 s

    State                 CPU ms Over s % of one core % of all 12 Working set MB Private MB
    Window visible           188     60         0.312       0.026          103.6       59.1
    Window minimised          62     60         0.104      0.0087          103.8       59.2
    Tray only (no window)     16     60         0.026      0.0022           96.4       55.7

The run before the review fixes (after Task 8's two fixes) gave 0.286, 0.052 and 0.026 % of one core, 103.1 MB working set and 0.87 s to `app.started`. The minimised figure doubled (31 to 62 ms of CPU in a minute), within the run-to-run noise of a 30 s tick; every state stays far under the target.

| Measure | E0 | E0.1 | Target (`ARCHITECTURE.md` §13) |
|---|---|---|---|
| Idle CPU, window open | 1.6 % of one core, 0.13 % of all 12 (30 s) | 0.31 % of one core, 0.026 % of all 12 (60 s) | < 1 %: **met both ways** in E0.1 |
| Idle CPU, minimised | not measured | 0.10 % of one core, 0.009 % of all 12 | < 1 % |
| Idle CPU, tray only | not measured | 0.03 % of one core, 0.002 % of all 12 | < 1 % |
| Memory | 97.2 MB working set, 49.5 MB private | 103.6 MB working set, 59.1 MB private | < 250 MB |
| Launch to `app.started` | 1.04 s | 0.92 s (window shown 0.92 s); 0.87 s starting to the tray | < 3 s |

Earlier runs in this session, for the record: before the cached shadow, the window-visible figure was 0.755 % of one core; with the shadow fix but before the stray-window fix, start-up was 1.94 s to `app.started`. Not measured: battery drain and GPU use directly. Eva draws with Qt's raster engine (no GPU contexts); idle CPU above is the proxy for battery cost.

### 2026-12-22 — E0.1 — scripted walkthrough and screenshots, both themes

Command:

    .venv\Scripts\python.exe scripts\capture_screenshots.py <empty scratch folder>

Real composition (real DPAPI, synthetic data, a fixed clock at 21 Dec 2026 08:30 Asia/Kolkata, synthetic name "Asha") on Qt's `windows` platform. Each step is checked as it goes and the script exits non-zero on any failure; images are renders of Eva's own windows (`QWidget.grab()`), not screen captures. Result: `Qt platform: windows`, **44 checks passed** (22 per theme). Images: `docs/screenshots/e0.1/dark/` and `light/`, 22 each (welcome 1 to 3, home, empty reminders, waiting request, approval, conversation, reminder card, reminders, activity, privacy and privacy full-length, settings and settings full-length, delete-all confirmation, quick ask, paused, locked, error notice, narrow window, clean-up on hold). The E0 set is kept in `docs/screenshots/e0/` for comparison.

### 2026-12-22 — E0.1 — scaling matrix

Command:

    .venv\Scripts\python.exe scripts\capture_screenshots.py <empty scratch folder> --scaling

One child process per screen and scale, with `QT_ENABLE_HIGHDPI_SCALING=0` and `QT_SCALE_FACTOR` set to the scale, so the window gets exactly the logical space a Windows display of that size and scale gives (less a 48 px taskbar). Each child checks the device pixel ratio, that the window fits, that the composer, send, Review and Pause are inside it, that the sidebar folds below 900 px, that no label is clipped (Home and Settings), and that the approval window fits the screen with both buttons visible. This PC's screen is 1920x1080, and Windows keeps windows inside the physical screen, so 2560x1440 ran on Qt's offscreen platform (same layout code, no real compositor).

| Screen | 100 % | 125 % | 150 % | 175 % | 200 % |
|---|---|---|---|---|---|
| 1366x768 (windows) | ok | ok | ok | not supported (781x391 logical) | not supported (683x336 logical) |
| 1920x1080 (windows) | ok | ok | ok | ok | ok |
| 2560x1440 (offscreen) | ok | ok | ok | ok | ok |

"Not supported" means the logical screen is smaller than Eva's smallest window (540 x 460), so Windows would show part of it off-screen; the approval window still fits there (369 and 317 px tall, scrolling its details). Images and `results.json` are in `docs/screenshots/e0.1/scaling/`. These runs scale through Qt, not by changing the Windows display setting; a real change of Windows scaling is item 13 of the manual checklist.

### Defects found by E0.1's real-platform runs (all fixed, each with a test that failed first)

| Defect | Found by | Fix | Test |
|---|---|---|---|
| Approval window about 640 px tall, taller than 1366x768 at 125 % and above | Scaling matrix | Details scroll; rule and buttons fixed; `fit_to()` keeps it on the available screen | `test_approval_window_fits_a_short_screen` |
| Top bar overflowed beside the open sidebar at 911 px | Scaling matrix | Top bar shortens chips and controls to fit | `test_top_bar_fits_beside_the_open_sidebar` |
| A drop-shadow graphics effect re-blurred the composer on every caret blink (about 1.25 % of one core) | Idle CPU measurement | Cached shadow image drawn under the surface | `test_floating_surfaces_have_no_graphics_effect`, `test_shadow_follows_its_surface_and_is_drawn_from_a_cache` |
| Scroll-bar handles nearly invisible | Screenshots | Handle uses the control-border colour (≥ 3:1) | `test_scroll_handles_stand_out` |
| Windows' own fonts (Segoe UI 9 pt) replaced Eva's in menus, drop-down lists and the activity header after each restyle, ignoring text size and figures | Real-desktop GUI run (`-RealGui`) | Application font set after styling | `test_windows_class_fonts_give_way_to_evas_font` (fails only with `EVA_GUI_REAL=1`) |
| 23 labels shown before they had a parent became separate windows, flashing on the desktop during start-up | Window trace of a real start | Optional labels are only hidden, never shown while parentless | `test_building_eva_shows_no_stray_windows` |
| A long data folder (for example from `run.ps1 -DataDir`) was cut off in Settings at every scale | Scaling matrix re-run after the review fixes | Read-only path field that scrolls, copies the real path and keeps the row's description readable | `test_a_long_data_folder_is_shown_whole_and_never_cut_off` |

Visual defects seen in the renders and fixed in Task 6, each with a test in `gui/test_redesign.py`: a stray composer scroll bar, bubbles wrapping too early, initial focus on the sidebar toggle, a gap from an empty name status in Settings, Activity spanning the full width, notice spacing, an invisible disabled send icon in the light theme, a misleading "delete" placeholder, and the error state lingering in a later screenshot.

### E0 tests in E0.1

All E0 tests still run, except two whose subject was replaced by the redesign: `test_locked_presence_mark_is_drawn` (the kolam presence mark became the orb; now `test_locked_tray_icon_is_drawn`) and `test_right_panel_hidden_below_960px` (the right panel is gone; now `test_pending_request_stays_reachable_when_narrow` and `test_sidebar_collapses_below_900px`). Two E0 tests changed their expectation by ruling: `test_activity_older_than_retention_is_purged_on_startup` now accounts for the clock guard, and `test_pause_everything_cancels_pending_and_shows_paused` now expects the canceled approval window to close on pause (it showed reminder text). E0 had 267 test functions (526 tests); E0.1 has 415 (821 tests).

### 2026-12-22 — E0.1 — independent review

A separate reviewer agent (Claude Opus, fresh context) reviewed the whole E0.1 range (`a2b7e67..72d001f`): architecture, security controls, permission enforcement, privacy, UI and UX, performance, error handling, accessibility, maintainability and missing requirements. It ran the suite itself (803 passed; ruff and mypy clean) and checked the upgrade from an E0 database. Verdict: "With fixes": 0 critical, 7 important, 9 minor.

| # | Important finding | Fix | Test (failed first) |
|---|---|---|---|
| 1 | An error inside one reminder tick stopped the single-shot timer for the rest of the session | The tick re-arms itself whatever happens; if the schedule can't be read it retries in 1 s | `test_a_failing_tick_does_not_stop_the_timer`, `test_an_unreadable_schedule_still_arms_the_timer` |
| 2 | Resume was offered on the lock screen and raised an error; Verify and Delete history raised while locked | Resume hidden while locked and paused (top bar, tray); the actions explain the lock | `test_resume_is_not_offered_while_locked`, `test_history_actions_while_locked_explain_instead_of_failing` |
| 3 | Deleted reminder text stayed on screen (a shown card; an armed approval window for a deleted request) | The card re-reads what still exists; windows for requests that are gone close | `test_deleting_data_clears_reminder_text_from_screen`, `test_deleting_reminder_history_removes_its_card` |
| 4 | The first E0.1 open of an E0 database recorded whichever key opened it, so a wrong key was trusted and the right one then refused | The key must decrypt an existing row before it is recorded | `test_first_open_of_an_older_database_proves_the_key_before_trusting_it` |
| 5 | Delete all local data left `backups\eva.db.bak-v1-*`, a full copy of the E0 database | Delete-all removes every upgrade copy; clean-up removes them after 7 days | `test_delete_all_data_removes_migration_backups`, `test_clean_up_removes_migration_backups_after_seven_days` |
| 6 | While paused, the conversation and the greyed approval window still showed reminder text | Earlier messages hidden with a note until Resume; canceled windows close; quick ask clears its reply | `test_paused_hides_reminder_text_everywhere` |
| 7 | Windows high contrast reached only the orb | Icons, switches, theme menu, mark and avatars take system colours; no shadows; followed while running | `test_high_contrast_*` (4 tests), `test_theme_follows_windows_high_contrast_while_running`, `test_eva_avatars_follow_high_contrast` |

Minor findings, deferred and listed in `STATUS.md`: the hold notice can appear up to 30 s late; at the narrowest top bar the status words are hidden and the orb has no tooltip; onboarding dialogs can pile up; the display-name rule's wording; delete-all runs as several transactions; requests left in the UNKNOWN state are never cleaned up; the hold notice's wording. One minor (chat avatars not following the theme) was fixed with finding 7, and one (history actions while locked) with finding 2.

Questions the reviewer left to me: whether monotonic time counts laptop sleep (it does: on Windows Python reads `QueryPerformanceCounter`, which Microsoft documents as counting standby, hibernate and connected standby; pinned by `test_monotonic_time_counts_while_the_pc_sleeps`), the real-desktop run, the audit and the measurements (run, below), and a real 1440p screen (not available).

### 2026-12-22 — E0 — final check after the review fixes

Command: `powershell -ExecutionPolicy Bypass -File scripts\check.ps1 -RealGui`, on `feature/e0-foundation` with the two final-review fixes (below).

Result: all checks passed.

    == ruff check
    All checks passed!
    == ruff format --check
    101 files already formatted
    == mypy (strict)
    Success: no issues found in 75 source files
    == pytest
    Qt platform for GUI tests: offscreen
    ============================ 526 passed in 35.47s =============================
    == pytest tests\gui on the real Windows platform
    Qt platform for GUI tests: windows (real desktop)
    ============================= 45 passed in 38.63s =============================
    == pip-audit
    No known vulnerabilities found
    ALL CHECKS PASSED

The two added tests are in `gui/test_app.py` (now 6 tests): `test_without_a_tray_closing_the_window_quits` and `test_error_in_a_qt_callback_is_logged_without_its_text`. Both failed before their fix.

### 2026-12-22 — E0 — full automated check, including the real-desktop GUI pass

Command:

    powershell -ExecutionPolicy Bypass -File scripts\check.ps1 -RealGui

Environment: commit `555045f` on `feature/e0-foundation`.

Result: all checks passed.

Output (trimmed only where marked):

    == ruff check
    All checks passed!
    == ruff format --check
    101 files already formatted
    == mypy (strict)
    Success: no issues found in 75 source files
    == pytest
    platform win32 -- Python 3.14.11, pytest-9.2.0, pluggy-1.7.0
    PySide6 6.12.1 -- Qt runtime 6.12.1 -- Qt compiled 6.12.1
    Qt platform for GUI tests: offscreen
    plugins: hypothesis-6.177.1, platformdirs-4.16.0, qt-4.5.0, socket-0.8.1
    collected 524 items
    [per-file progress lines trimmed; counts below]
    ============================ 524 passed in 33.11s =============================
    == pytest tests\gui on the real Windows platform
    Qt platform for GUI tests: windows (real desktop)
    collected 43 items
    ============================= 43 passed in 38.38s =============================
    == pip-audit
    No known vulnerabilities found
    ALL CHECKS PASSED

(`pip-audit` prints its result on stderr, so PowerShell wraps that line in a `NativeCommandError` record. The exit code was 0.)

Tests per file (at `555045f`; the final run adds 2 to `gui/test_app.py`):

| File | Tests | Covers |
|---|---|---|
| `unit/test_domain.py` | 151 | Lifecycle transition table, models, reminder text rules (Unicode categories, invisible characters, combining-mark stacking) |
| `unit/test_policy.py` | 71 | Deny-by-default rule order, registry, denied catalogue, company, sync and cloud denial, reminder validation |
| `unit/test_interpreter.py` | 69 | Grammar, clarifications (AM/PM, past, DST gap and repeat), typed approval words, Hypothesis properties |
| `integration/test_approvals.py` | 33 | Approve, deny, cancel, expiry (wall and monotonic), backwards clock, digest mismatch, duplicate approval, idempotent execution, startup reconciliation |
| `integration/test_application.py` | 27 | E0 exit criteria end to end, persistence across restart, settings, controls, activity delete and 90-day retention |
| `gui/test_desktop.py` | 39 | Approval window (Deny focus, 1 s arm, countdown, expiry), pause, lock, overlay, reminder card, accessibility names, 40 px targets, responsive panel, plain-text chat, rendering checks |
| `integration/test_windows_infra.py` | 21 | Shortcut parsing, RegisterHotKey round trip, WM_HOTKEY filter, Windows animation and contrast settings, time zone mapping |
| `unit/test_canonical.py` | 17 | Canonical JSON rules |
| `integration/test_storage.py` | 15 | Migrations, checksums, backup, encryption at rest, marker absent from raw bytes |
| `unit/test_audit.py` | 14 | Activity allow-list, HMAC chain, tamper detection |
| `integration/test_logging_paths.py` | 11 | Allow-list log formatter, redaction, data folder layout |
| `integration/test_conversation.py` | 10 | Conversation service and clarification flow |
| `integration/test_scheduler.py` | 10 | Exactly-once delivery, late and missed labelling, restart redisplay |
| `integration/test_security_infra.py` | 10 | DPAPI round trip, key ring, AES-GCM with row-bound AAD |
| `unit/test_contracts.py` | 8 | Strict contracts; checked-in schemas match the export |
| `unit/test_clock_ids.py` | 7 | Clocks and ids |
| `gui/test_app.py` | 4 | Composition root, second instance exits, stale lock after a crash, fresh-process font check |
| `unit/test_boundaries.py` | 3 | Import rules: core purity, no network modules, UI isolation |
| `integration/test_crash_and_sweep.py` | 2 | Crash inside the execution transaction; full marker sweep of DB, WAL, log and keys |
| `unit/test_canonical_vectors.py` | 2 | `contracts/v1/canonical-vectors.json` (for Java parity in E3) |

Not covered by this run: a real press of the global shortcut, the tray icon and its notifications (the tray is not created in tests), Tamil shaping quality, keyboard tab order. These are in the manual checklist.

### 2026-12-21 — E0 — real launch from source

Command:

    powershell -ExecutionPolicy Bypass -File scripts\run.ps1 -DataDir <scratch folder>

Result: the window titled "Eva" appeared and responded; Windows accepted the default shortcut. Log (`logs\eva.log`):

    {"event": "hotkey.registered", "hotkey": "Win+Alt+E", "level": "INFO", "logger": "eva.app", "ts": "2026-12-21T15:13:48.433229Z"}
    {"event": "app.started", "level": "INFO", "logger": "eva.app", "platform": "windows", "python_version": "3.14.11", "qt_version": "6.12.1", "ts": "2026-12-21T15:13:48.434043Z", "version": "0.1.0.dev0"}

Data folder after start: `eva.db`, `eva.db-wal`, `eva.db-shm`, `eva.lock`, `keys\dek.v1.bin` (267 bytes, DPAPI-wrapped), `logs\`, `backups\`.

### 2026-12-21 — E0 — second instance, kill and relaunch

- A second `python -m eva` against the same data folder showed its notice and exited with **code 1 after 6 s**; the log recorded `app.second_instance`; the first instance kept running.
- The first instance was then killed (`Stop-Process`). The lock file was still on disk, and a relaunch **started normally** (stale lock taken over). The wrapped key file was unchanged (same SHA-256), so the existing DPAPI-protected key was reused.

### 2026-12-22 — E0 — network and resource use of the running app

Eva was launched from source and observed with `Get-NetTCPConnection`, `Get-NetUDPEndpoint` and `Get-Process`:

| Measure | Result | Target (`ARCHITECTURE.md` §13) |
|---|---|---|
| TCP endpoints owned by Eva | 0 | 0 |
| UDP endpoints owned by Eva | 0 | 0 |
| Launch to `app.started` | 1.04 s (polled every 100 ms) | < 3 s |
| Idle CPU over 30 s | 0.13 % of all 12 logical CPUs (469 ms CPU time, 1.6 % of one core) | < 1 % (met as a share of total CPU; not per core) |
| Memory | 97.2 MB working set, 49.5 MB private | < 250 MB |

### 2026-12-22 — E0 — scripted walkthrough and screenshots on the real Windows platform

Command:

    .venv\Scripts\python.exe scripts\capture_screenshots.py <empty scratch folder>

The script runs the real composition (real DPAPI, synthetic data, a fixed clock) on Qt's `windows` platform. It checks each step, exits non-zero on any failure, and renders Eva's own windows with `QWidget.grab()` (no screen capture). Result: `Qt platform: windows`, 13 of 13 checks passed, 11 images in `docs/screenshots/`.

Checks: one approval window per request; Approve starts disabled; Deny has focus; Approve arms after 1 s; approval creates the reminder once; the reminder is listed; history verifies; a due reminder opens its card; the card shows the reminder; quick ask answers; Pause switches to Resume; lock hides content; the right panel hides below 960 px.

Afterwards the scratch data folder was searched for the typed reminder words ("plumber", "stretch") in UTF-8 and UTF-16: **no plain-text hits** in `eva.db` or `keys\dek.v1.bin`.

### Defects found by the real-platform runs (all fixed, each with a test)

The first walkthrough on the real desktop (125 % scaling) found faults the offscreen tests could not see:

| Defect | Fix | Test |
|---|---|---|
| Rows replaced in a layout stayed painted over the new rows | Hide removed widgets at once (`clear_layout`) | `test_replaced_rows_are_not_left_on_screen` |
| Transcript did not follow new messages | Scroll on the scroll bar's range change | `test_transcript_follows_new_messages` (fails only with `EVA_GUI_REAL=1`) |
| Lock screen clipped its wrapped note | Fixed-width centred column | `test_wrapped_text_is_not_clipped_on_lock_screen` |
| Dividers drew 5 px instead of 1 px | Plain 1 px widget instead of a QFrame line | `test_dividers_are_hairlines` |
| Mukta Malar's default figures sit below cap height ("E0" read as "Eo") | Tabular figures app-wide | `test_digits_render_at_cap_height`, `test_every_widget_uses_full_height_figures` |
| Table cells lost the figure setting (Windows class fonts, item-view text path) | Explicit font feature and a plain-text cell delegate | `test_table_cells_paint_full_height_figures`, `test_fresh_app_table_keeps_full_height_figures` |
| Activity table cells elided at 125 % scaling | Measured column widths with slack | `test_activity_columns_fit_their_text` |
| Locked presence mark drew nothing | Muted mark for the locked state | `test_locked_presence_mark_is_drawn` |
| Settings showed the Windows account name in the data path | Show `%LOCALAPPDATA%\...` | `test_settings_shows_data_folder_without_account_name` |

A later audit of the E0 checklist found one more defect: switching high contrast on after the theme was applied kept the dark palette. It now resets to the system palette (`test_high_contrast_keeps_system_colours`). The same audit added tests for 90-day activity retention, pausing from quick ask, the 100 ms response target and the canonical-JSON parity vectors.
