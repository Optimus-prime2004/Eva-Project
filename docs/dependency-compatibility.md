# Dependency compatibility: Python 3.14 on Windows x64

Checked on 2026-12-21 against PyPI with `scripts/check_wheels.py` (run it again before any upgrade).
"OK" means PyPI publishes a wheel that installs on CPython 3.14 Windows x64 without a compiler:
an exact `cp314` wheel, a stable-ABI `abi3` wheel, a pure-Python wheel, or a Python-independent binary.

## Interpreter

| Item | Value |
|---|---|
| Python | 3.14.11, python.org installer, Authenticode signer "Python Software Foundation" (status Valid) |
| Installer SHA-256 | `6151191bc5710e215e92edd214056313415330105e563c8028b78054539dabae` |
| Location | `%LOCALAPPDATA%\Programs\Python\Python314` (per user) |
| Options | `InstallAllUsers=0 PrependPath=0 AssociateFiles=0 Shortcuts=0 Include_launcher=0` |
| Effect on existing setup | `python` on PATH still 3.11.0. A user `py.ini` (`%LOCALAPPDATA%\py.ini`) keeps bare `py` on 3.11; use `py -3.14` for 3.14 |

## E0 runtime (requirements/runtime.lock)

All installed with `pip install --require-hashes --only-binary :all:` into `.venv`.

| Package | Version | Wheel used on 3.14 |
|---|---|---|
| pyside6-essentials | 6.12.1 | abi3 (cp310+) |
| shiboken6 | 6.12.1 | abi3 (cp310+) |
| pydantic | 2.14.4 | pure Python |
| pydantic-core | 2.50.5 | cp314 win_amd64 |
| cryptography | 51.0.1 | abi3 (cp311+) |
| cffi | 2.1.1 | cp314 win_amd64 |
| pycparser | 3.12 | pure Python |
| tzdata | 2026.6 | pure Python |
| annotated-types | 0.8.0 | pure Python |
| typing-extensions | 4.16.0 | pure Python |
| typing-inspection | 0.4.5 | pure Python |

`PySide6-Essentials` is used instead of the full `PySide6` metapackage: E0 needs only QtCore, QtGui and QtWidgets, and leaving out the add-on modules (WebEngine, Multimedia and others) keeps the install smaller and the attack surface narrower.

## E0 development tools (requirements/dev.lock)

All 48 pins have 3.14 Windows wheels. Binary ones: mypy 2.5.0, hypothesis 6.177.1, charset-normalizer 3.5.3, msgpack 1.2.4, librt 0.17.0, tomli 2.5.0 (cp314); ast-serialize 0.13.1 (abi3); ruff 0.17.8 (Python-independent). Everything else is pure Python: pytest 9.2.0, pytest-qt 4.5.0, pytest-socket 0.8.1, pip-tools 7.7.0, pip-audit 2.10.1 and their dependencies.

## E1a: Windows Hello (task A1, passed)

Checked on 2026-12-22 and 2026-12-23 in a separate environment outside the project, first silently, then in two sessions with the owner at the PC, who started every step and answered the prompts. Each session used one throwaway credential and deleted it. **Nothing was added to Eva's `.venv` or lock files during A1.**

**Verdict: suitable, without weakening the design**, with the rules below.

| Package | Version | Wheel | Licence | Contents |
|---|---|---|---|---|
| winrt-runtime | 4.2.1 | cp314 win_amd64 | MIT | One compiled file; the only native code added |
| winrt-Windows.Security.Credentials, .Foundation, .Foundation.Collections, .Storage.Streams, .UI, .Security.Cryptography.Core | 10.0.28000.3231 (epoch 4) | pure Python | MIT | Descriptions of the Windows interfaces |

- `pip-audit`: no known vulnerabilities. No start-up hooks, and no network or process calls found in the Python files. The compiled file was not taken apart.
- Import takes about 40 ms, so it is loaded only when needed.
- Argon2id is part of `cryptography` 51 (OpenSSL 4.1), already used by Eva: `argon2-cffi` is not needed. Measured here: 64 MiB, 3 passes, 4 lanes in 83 ms; 128 MiB in 166 ms.

| Question | Result on this PC |
|---|---|
| Do the Windows calls exist? | Yes: create and sign, each with and without a window, and a shared-secret call that matters for the optional enhanced privacy mode |
| Can an unpackaged Python program ask Windows about Hello? | Yes |
| Is Hello available for this account? | Yes, since the owner set a PIN. Before that Windows reported "not supported". No fingerprint reader or Hello camera was found; TPM 2.0 is present |
| Opening a credential that does not exist | "Not found", without a prompt |
| Deleting one that does not exist | An error Eva has to expect: `NTE_BAD_KEYSET` without a PIN on the account, `NTE_NO_KEY` with one |
| Signature format | RSA 2048, **PKCS#1 v1.5** with SHA-256, in all 3 signatures checked both ways in the first session; the second session verified as PKCS#1 v1.5 too. Microsoft's page says PSS, which did not verify |
| Cancel in the prompt | Reported as `USER_CANCELED` |
| Does Windows ask every time? | **Every time except one:** the first signature straight after creating the credential came back in 0.2 s without a prompt, in both sessions. The next one asked. A signature straight after a PIN entry asked, and so did one 5 s later |
| Can another program use the credential? | It can open it (same Windows account). Its request straight after the owner's PIN entry showed its own prompt |
| Can Eva withdraw a prompt? | **No.** Canceling the call had no effect within 30 s |
| Eva's window during a prompt | Never blocked for more than 24 ms |
| Prompt position | First session: the owner saw it behind in 3 of 6 steps. Second session, recorded by the test: in front within 0.5 s in all 8 prompts, each started from a window that was in front. No forced raising was needed, so that was not exercised |

Rules that follow for Eva:

1. **The free signature is used up during set-up** and counts for nothing. Set-up finishes only with a second signature. Eva does not try to recognise a prompt-free signature later; it never creates a credential outside set-up.
2. **Eva's own clock decides expiry.** The prompt can outlive the request, so a late signature is refused.
3. Eva asks from the window the owner just used, and tells them to look at the taskbar if they see no prompt.
4. Signatures are checked as PKCS#1 v1.5 with SHA-256 and nothing else.

Not tested: fingerprint or face, a PIN reset, a locked-out PIN, and Windows versions other than this one (build 28120).

**Added to Eva for E1a** (`requirements/runtime.in`, hash-pinned in `runtime.lock`): `winrt-runtime` 4.2.1 and the `winrt-Windows.*` packages for Foundation, Foundation.Collections, Security.Credentials, Foundation.Metadata, Security.Cryptography.Core, Storage.Streams and UI at 10.0.28000.3231. The hashes match those checked in A1. No other pinned version changed.

## Future AI and voice dependencies (E1b/E2): known Python 3.14 issues

Latest versions on PyPI as of 2026-12-21. Nothing here is installed yet.

| Package | Version | 3.14 Windows wheel | Issue and plan |
|---|---|---|---|
| numpy | 2.5.5 | Yes (cp314) | None |
| sounddevice | 0.5.6 | Pure Python | Bundles PortAudio; microphone access only after owner permission (E1) |
| faster-whisper | 1.2.1 | Pure Python | Depends on ctranslate2 (below) |
| ctranslate2 | 4.9.4 | Yes (cp314) | CUDA build compatibility with the RTX 2050 driver to be checked in E1 |
| onnxruntime | 1.32.0 | Yes (cp314) | GPU variant (`onnxruntime-gpu`) not checked yet |
| openwakeword | 0.6.0 | Pure Python | Its optional `tflite-runtime` backend has **no Windows wheel**: use the ONNX backend. Pretrained models are non-commercial; plan a custom model |
| tflite-runtime | 2.14.0 | **No** | Avoid (see above) |
| torch | 2.16.0 | Yes (cp314) | PyPI Windows wheels are CPU-only; CUDA builds come from the PyTorch index and need their own hash pins. Only needed if SpeechBrain is chosen |
| torchaudio | 2.11.1 | Yes | Same index caveat as torch |
| speechbrain | 1.1.2 | Pure Python | Pulls torch; model checkpoints are pickle-based: load only with safe loading or convert to ONNX/safetensors (SECURITY.md T13) |
| silero-vad | 6.3 | Pure Python | Prefer its ONNX model to avoid torch |
| webrtcvad | 2.0.10 | **Source only** | Needs a C compiler. Use `webrtcvad-wheels` 2.0.14.post1 (cp314 wheel) instead |
| llama-cpp-python | 0.3.38 | **Source only** | Needs a local C++/CUDA toolchain. Options for E2: build once with Visual Studio Build Tools and pin the built wheel by hash, use a vetted prebuilt wheel index, or run `llama.cpp`'s server binary as the sandboxed worker instead of the Python binding |
| sentencepiece | 0.2.3 | Yes (cp314) | None |
| tokenizers | 1.0.0 | abi3 (cp311+) | None |
| transformers | 5.27.1 | Pure Python | Heavy; only if IndicTrans2 needs it (E2) |
| safetensors | 0.8.0 | abi3 | None |
| argon2-cffi / argon2-cffi-bindings | 25.1.0 / 26.2.0 | Pure / abi3 | None (recovery code, E1) |
| winrt-runtime | 4.2.1 | Yes (cp314) | Windows Hello and session APIs (E1) |
| winrt-Windows.Security.Credentials(.UI) | 10.0.28000.3231 | Pure Python | Projection version tracks the Windows SDK; verify on the Insider build and on stable Windows |
| pytesseract | 0.3.13 | Pure Python | Needs the Tesseract executable installed separately (with Tamil data) |
| opencv-python-headless | 5.1.0.95 | abi3 | Only if image pre-processing for OCR needs it |

General notes for later milestones:

- Re-run `scripts/check_wheels.py` before adopting any package; versions above will move.
- Any package without a 3.14 wheel must not be installed from source silently. Either pin a locally built wheel by hash with a recorded build recipe, or choose an alternative.
- GPU packages (CUDA builds) come from vendor indexes, not PyPI. They need separate hash-pinned lock files and a licence check.
