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

## Waiting for your approval (2026-12-29)

Nothing here has been downloaded. Hands-free listening works without any of it when you clap twice, press the shortcut or click Eva; only what the table names is missing.

| Order | What | Licence | Size | Runs on | For |
|---|---|---|---|---|---|
| 1 | Wake phrase: `sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01`, INT8 ([release](https://github.com/k2-fsa/sherpa-onnx/releases/tag/kws-models), [documentation](https://k2-fsa.github.io/sherpa/onnx/kws/pretrained_models/index.html)) | **Not stated on its page.** A [copy](https://huggingface.co/johannwest/chappie-kws) says Apache-2.0, "unchanged from upstream". Trained on GigaSpeech, whose own terms limit the recordings | about 19 MB to fetch, 5 MB used | Processor, one thread, no graphics memory | "Hey Eva", "Hello Eva", "Eva, turn on" |
| 2 | Your voice: WeSpeaker VoxCeleb ResNet34 ([files](https://huggingface.co/csukuangfj/speaker-embedding-models)) | CC BY 4.0, according to [WeSpeaker](https://github.com/wenet-e2e/wespeaker/blob/master/docs/pretrained.md): credit needed | 27 MB | Processor, only after Eva was woken | "Only my voice" |
| 3 | Everyday sounds: ESC-10 part of [ESC-50](https://github.com/karolpiczak/ESC-50) | ESC-10: CC BY. The rest: CC BY-NC, so for tests only and never shipped | about 600 MB, deleted after the test | Tests only | Real recordings of clapping, typing, doors and rain. Clap detection is tested only with computer-made sounds so far |

- **Memory:** not measured, because the models aren't here. No extra package is needed: the installed `sherpa-onnx` 2.0.4 runs both models.
- **Private use now, selling later:** 1 is fine to try on your own PC. Before Eva is sold its licence has to be confirmed in writing by its makers, or replaced by a model of our own.
- **A wake model of our own:** "Hey Eva" spoken by many computer voices, and public speech as counter-examples. It needs PyTorch (about 2.5 GB) and several hours on your graphics card. Worth it only if 1 mishears too often or its licence can't be settled.
- **Ready-made alternative:** openWakeWord's models are CC BY-NC-SA, so not for sale, and none of them knows "Eva".

**How "only my voice" will work.** You switch it on yourself, after reading what is kept. You say five sentences; Eva keeps only a list of numbers made from them, encrypted like your reminders, never the sound. After Eva is woken, the first sentence is compared with it, and an unknown voice gets no answer. You can delete the profile at any time. It is a filter against other people in the room, not a lock: a recording of you could pass, so it never replaces Windows Hello or an approval.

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
| Silero voice detection (2 MB) | Eva's own detection of when you start and stop is enough in the tests so far; to be looked at again after your first tries with a real microphone |
| Indic Parler-TTS (3.75 GB) | Too large, and needs PyTorch |
