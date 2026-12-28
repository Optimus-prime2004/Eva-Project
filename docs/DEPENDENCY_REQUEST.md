# Eva: request to install voice and language models

Read 2026-12-28 from the makers' own pages and package indexes. **Nothing here is installed.** Eva works without all of it. RAM and VRAM figures are estimates from file sizes; nothing below has been measured on this PC.

## What to approve

| # | What, exactly | Version | Licence, sale with Eva | Download | RAM / VRAM (est.) | Why |
|---|---|---|---|---|---|---|
| 1 | Ollama model `qwen3.5:4b` ([page](https://ollama.com/library/qwen3.5)) | Card of 2026-03-02 | Apache-2.0: yes | 3.3 GB | 1 GB / 3 to 3.5 GB | Better answers than the 1.5B model in use. The maker names 201 languages, not Tamil by name |
| 2 | Ollama model `gemma4:e2b-it-qat` ([page](https://ollama.com/library/gemma4)) | Card of 2026-11-03 | Apache-2.0: yes | 4.3 GB | 1.5 to 2 GB / 3.5 GB | Rival to 1. Trained on over 140 languages. Keep the better one in Tamil and delete the other |
| 3 | Python packages `sherpa-onnx` and `sherpa-onnx-core` ([PyPI](https://pypi.org/project/sherpa-onnx/)) | 2.0.4 | Apache-2.0: yes. To check before a sale: whether the Windows build contains espeak-ng (GPL) | 21 MB | Small | One small engine for recognition, silence detection and speech. Has a Python 3.14 Windows build. No PyTorch |
| 4 | Whisper turbo, reduced ([files](https://huggingface.co/csukuangfj/sherpa-onnx-whisper-turbo)) | `2ca6ff69fc` | MIT ([original](https://huggingface.co/openai/whisper-large-v3-turbo)): yes | 1.04 GB | 1.5 GB / none | English, and the best chance for Tanglish |
| 5 | Whisper small, reduced ([files](https://huggingface.co/csukuangfj/sherpa-onnx-whisper-small)) | `8f3c18b358` | Original is Apache-2.0: yes | 375 MB | 0.6 GB / none | Faster alternative if 4 is too slow |
| 6 | IndicConformer Tamil, reduced ([files](https://huggingface.co/csndhanasekar/sherpa-onnx-indicconformer-ta-int8)) | `a41ba03ed8` | MIT: yes | 138 MB | 0.4 GB / none | Tamil speech. Its maker reports 33.5 % wrong words, so Eva must keep showing what it heard |
| 7 | Silero voice detection ([page](https://github.com/snakers4/silero-vad)) | Version for sherpa-onnx | MIT: yes | About 2 MB | Very small | Finds where speech ends better than Eva's own loudness rule |
| 8 | Kokoro 82M, reduced ([files](https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX)) | `1939ad2a8e` | Apache-2.0: yes | 92 MB | 0.4 GB / none | Natural English female voice. No Tamil |

**Total: about 9.3 GB**, of which 7.6 GB is the two rival language models. After the comparison about 5 to 6 GB stays. Drive D has 61 GB free. Memory is the tighter limit: 1.5 to 3 GB of 12 GB was free when measured, so Eva loads one large model at a time and gives it back.

## Recommended order

1. Items 3, 6, 5 and 8 (about 630 MB): speech without the graphics card.
2. Item 1, then item 2: compare both on the same Tamil, Tanglish and English questions.
3. Item 4 only if 5 is not accurate enough.

Files would go to `D:\ollama-models` (1 and 2) and a folder outside the project (4 to 8). Exact file names and checksums are shown before each download.

## A Tamil voice: no ready choice

| Candidate | Finding |
|---|---|
| [Piper Rasa Tamil](https://huggingface.co/vertexvicky/piper-rasa-tamil), female, CC BY 4.0 | Best licence, sale allowed with credit. Published only as an 846 MB training file. Turning it into a usable voice needs PyTorch (132 MB and more) and careful loading, because such files can contain code |
| [Indic Parler-TTS](https://huggingface.co/ai4bharat/indic-parler-tts), Apache-2.0 | 3.75 GB plus PyTorch; you must sign up on Hugging Face yourself; may be too slow here |
| [Piper Tamil voices](https://huggingface.co/Jeyaram-K/piper-tamil-voices) | **Not recommended.** One is named like Microsoft's own "Valluvar" voice, so where the recordings come from is unclear |
| Windows language pack for Tamil | Free from Windows Settings. Whether it brings a voice on this PC is not checked. Such a voice can't be shipped with Eva |

Recommendation: decide after step 1. Until then Eva shows Tamil as text and says that it has no Tamil voice.

## Already on this PC

| Item | Licence | Use |
|---|---|---|
| Ollama, `qwen2.5:1.5b-instruct-q4_K_M` | Apache-2.0 | Works today; weak in Tamil |
| `qwen2.5:3b-instruct-q4_K_M` | Qwen Research: **not for sale** | Private tests only; item 1 or 2 replaces it |
| Windows voices, "Heera" among them | Windows licence | Placeholders. They are not Eva's final voice and can't be shipped |
