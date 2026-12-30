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

### Recommended, not fetched: a stronger model for spoken Tanglish

Spoken Tanglish stays too weak for daily use with the models here (`../benchmarks/results/speech.md`). One model is worth trying:

| What | Version | Licence | Size | For |
|---|---|---|---|---|
| Whisper large-v3-turbo, INT8 ([files](https://huggingface.co/csukuangfj/sherpa-onnx-whisper-turbo)) | `2ca6ff69fc` | MIT, for [OpenAI's model](https://huggingface.co/openai/whisper-large-v3-turbo); the converted files name none of their own | 1,037 MB: `turbo-encoder.int8.onnx` 675, `turbo-decoder.int8.onnx` 361, `turbo-tokens.txt` 1 | Tanglish, and perhaps Tamil |

- **Why this one:** it is a much larger version of the Whisper model Eva already runs, and needs no new program.
- **Not known until tried:** whether it hears Tanglish better, how slow it is on this processor, and how much memory it takes. It will be slower than Whisper small and will not run at the same time as Qwen3 4B without memory pressure. `fresh3` can no longer judge it fairly, so a new set comes first.
- **Looked at and not recommended:** a Whisper small adapter for Tanglish, whose [own page](https://friendli.ai/models/Dhanush66-rv/whisper-small-tanglish-lora) reports 68 % of words wrong; Tamil-only versions of Whisper large; [Omnilingual ASR 300M](https://huggingface.co/csukuangfj/sherpa-onnx-omnilingual-asr-1600-languages-300M-ctc-int8-2025-11-12) (365 MB), for which no Tanglish result was found.
- **A free alternative:** the owner's own voice may do better or worse than computer voices. Items 121 to 131 of the checklist show that first.

### Wake phrase and voice (approved and fetched 2026-12-30)

| What | File kept in `D:\eva-speech\models` | Licence | Size | For |
|---|---|---|---|---|
| `sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01`, INT8 ([release](https://github.com/k2-fsa/sherpa-onnx/releases/tag/kws-models)) | `wake/`; archive SHA-256 `f170013b…561a` | Its own README says Apache-2.0, so trying it out is allowed. It was trained on GigaSpeech, whose terms were not checked | 19 MB fetched, 5 MB used | "Hey Eva", "Hello Eva", "Eva, turn on", "Eva, wake up" |
| WeSpeaker VoxCeleb ResNet34 ([files](https://huggingface.co/csukuangfj/speaker-embedding-models)) | `speaker/model.onnx`; SHA-256 `ce2c5db3…e39b` | [CC BY 4.0](https://github.com/wenet-e2e/wespeaker/blob/master/docs/pretrained.md): credit to WeSpeaker and VoxCeleb needed | 27 MB | "Only my voice" |

- **Runtime:** the installed `sherpa-onnx` 2.0.4 runs both on the processor. No new package.
- **Test recordings**, for tests only and not in Git: LibriSpeech and part of MUSAN (both CC BY 4.0, from OpenSLR), about 1.2 GB in `D:\eva-test-sound`. It can be deleted after the owner's check.
- **To undo:** delete the two folders. Both settings then say that their model isn't there.

## Before Eva is sold

| Item | To settle |
|---|---|
| Wake phrase model | **Not for sale** until its makers confirm the licence in writing, GigaSpeech included, or a model of our own replaces it |
| WeSpeaker | Credit line (CC BY 4.0) |
| Weather | Open-Meteo's free service is for non-commercial use only; a sold Eva needs its paid plan |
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
