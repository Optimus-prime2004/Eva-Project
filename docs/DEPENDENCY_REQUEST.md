# Eva: voice and language models

Approved by the owner on 2026-12-28 (speech: 1 GB in all; Qwen3 4B: up to 3 GB) and fetched the same day. Nothing was installed in Windows, and no model is in Git.

## Fetched

| What | Version | Licence | Size | Used for |
|---|---|---|---|---|
| `sherpa-onnx`, `sherpa-onnx-core`, `numpy` ([PyPI](https://pypi.org/project/sherpa-onnx/)) | `requirements/speech.lock` | Apache-2.0, BSD | see below | Runs the speech models, in a Python environment of its own |
| Whisper small, INT8 ([files](https://huggingface.co/csukuangfj/sherpa-onnx-whisper-small)) | `8f3c18b358` | MIT (OpenAI Whisper) | 375 MB | English speech |
| IndicConformer Tamil, INT8 ([files](https://huggingface.co/csndhanasekar/sherpa-onnx-indicconformer-ta-int8)) | `a41ba03ed8` | MIT | 138 MB | Tamil and Tanglish speech |
| Kokoro 82M, INT8 ([files](https://huggingface.co/csukuangfj/kokoro-int8-multi-lang-v1_0)) | `d384ef19c4` | Apache-2.0; its espeak-ng data files GPL-3.0 | 156 MB | English voices |
| Piper Tamil Rasa, female, medium ([files](https://huggingface.co/tinisoft/piper-ta_IN-rasa_female-medium)) | `89e15edafc` | CC BY 4.0: credit needed | 64 MB | Tamil and Tanglish voice |
| Ollama model `qwen3:4b-q4_K_M` ([page](https://ollama.com/library/qwen3)) | 2bfd38a7daaf | Apache-2.0 | 2.6 GB | Answers and sorting unclear requests |

- **Speech, all together:** 733 MB of models and the engine in `D:\eva-speech`. With public test recordings (FLEURS, CC BY 4.0) and the voice samples the whole folder is about 970 MB, inside the 1 GB budget.
- **Why not plain `qwen3:4b`:** that name now means an edition that always thinks first and answers slowly. The one fetched is the same model and size, with thinking switched off.
- **Checks:** every speech file is compared with a pinned size and SHA-256 before it is used, and the engine is installed with `--require-hashes`. No downloaded code is run apart from the published packages.
- **To undo:** delete `D:\eva-speech`; `ollama rm qwen3:4b-q4_K_M`.

## Before Eva is sold

| Item | To settle |
|---|---|
| Kokoro's folder | Holds data files of espeak-ng (GPL-3.0) |
| Piper Tamil Rasa | Credit line for the Rasa recordings (CC BY 4.0) |
| `qwen2.5:3b-instruct-q4_K_M`, already on this PC | Qwen Research licence: **not for sale** |
| Windows voices ("Heera" and others) | Can't be shipped; used only as a fallback |

## Not fetched

| What | Why |
|---|---|
| Whisper turbo (1.04 GB) | Over the budget. It could help with English at speed |
| `gemma4:e2b-it-qat` (4.3 GB), `qwen3.5:4b` (3.3 GB) | Not approved. A better Tamil writer is needed (`STATUS.md`, L27), and these are the first to try |
| Silero voice detection (2 MB) | Not needed while you hold the button to talk |
| Indic Parler-TTS (3.75 GB) | Too large, and needs PyTorch |
