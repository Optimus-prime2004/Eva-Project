# E1b proposal: voice and visual experience

**Status:** proposal for the owner's review (2026-12-28). Nothing here is built into Eva. No package was installed, no model was downloaded and no microphone was used.

**What needs a decision:** the design (section 2), the models to test (section 5) and the order of work (section 9). They are gathered in section 11.

**Not available for this proposal:**
- The Instagram reel opens only after signing in, so it was not watched.
- The Eva UI concept image did not arrive with the brief and is not in the project.
- The designs therefore follow the written brief only. If either shows something different, the designs need another look.

## 1. What E1b would add

Eva listens while a button is held, shows what she heard, answers aloud with captions, and gets a new look in four modes. Everything that protects the owner today stays as it is: every action still needs the approval window and Windows Hello.

| Included | Not included |
|---|---|
| Push-to-talk, speech to text on this PC, text shown before it is sent | Always-on listening, wake phrase, double clap |
| Eva's voice on this PC, captions, interruption | Cloud speech, cloud AI |
| New look: full screen, floating, workspace, quick ask | Changes to approvals, Windows Hello, recovery or encryption |
| Twelve states with text, picture and optional sound | Real calls or messages |

Eva has no chat model yet. In E1b she can speak only about what she can already do, such as reminders.

## 2. Three designs

All three keep the five dots and the single unbroken thread of Eva's logo, and the midnight, lavender, cyan and mint colours. They differ in what carries the voice, where the words stand and how much is on screen. Open `prototypes/e1b/index.html` to try them; pictures are in `prototypes/e1b/shots/`.

| | A. Vaasal (threshold) | B. Izhai (thread) | C. Pulli (dots) |
|---|---|---|---|
| Idea | A glass sphere hovers over a kolam drawn on the ground, as at a doorway | The thread leaves the kolam and crosses the screen; its loops are the voice | Thousands of rice-flour grains form the kolam and regroup |
| Voice shown by | The thread rippling on the sphere | The line itself, as a waveform | Grains lifting off, or opening into a ring |
| Words | Large, centred, like film captions | Large, left aligned, under the line | Compact, beside a list of all states |
| Best at | Full screen; closest to "cinematic" and "3D orb" | Floating and quick ask; the calmest | Workspace; the most technical |
| Weak point | The square floating window has less room for words | Less of an "orb" | Busiest; the grains can distract |

**Recommendation: A, with B's wide strip for the floating window and quick ask.** A answers the brief most directly. In a small window B shows both the waveform and two lines of text, where A has to stack them.

### The twelve states

Each state has a label, one plain sentence and a picture that differs in shape as well as colour.

| State | Picture | Sound | Moves? |
|---|---|---|---|
| Ready | Whole kolam | | No |
| Waking up | The thread draws itself | Yes | Briefly |
| Listening | The thread follows the voice | Yes | Yes |
| Thinking | A light runs along the thread, dots dim | | Yes |
| Speaking | The thread follows Eva's voice | | Yes |
| Working | One dot lights up per finished step | | Yes |
| Needs your approval | The thread has a gap, amber | Yes, unresolved | No |
| Done | The gap closes, mint | Yes, resolved | No |
| Something went wrong | The thread is loose, coral | Yes | No |
| Paused | Only the dots | Yes | No |
| Locked | Small and folded, grey | Yes | No |
| Lockdown | Smaller, inside a ring | Yes | No |

### Rules for every design

- The approval window looks the same everywhere, stands apart from the conversation and starts on Deny. The conversation can't draw it.
- Eva never imitates the Windows Hello prompt. The prototype shows a labelled placeholder instead.
- Pause, Stop and Lock stay reachable. In the small windows, Stop takes the place of Hold to talk while Eva is busy.
- Nothing is drawn while the picture is still, hidden or minimised.

## 3. The prototype

Three designs, four modes, twelve states and six scenes, all acted out with made-up data. Checked in a hidden Chrome:

| Check | Result |
|---|---|
| Stop during speech | Sound paused in about 1 ms |
| Pause during speech | Sound paused, caption removed |
| Lock with an approval open | Window closed, nothing approved |
| Approval window | Deny has the focus; Approve is off for the first 0.9 s; Escape denies |
| Denied reminder / approved reminder | Adds nothing / adds one |
| Resume | Needs the Windows Hello step; cancelling leaves Eva paused |
| Ready state, and "thinking" with less motion | No frames drawn |
| Network requests | None; the page's own rules also block them |
| 1366x768 at 200 %, full screen | Words, Stop, Pause and Lock all visible in the three designs |

Not checked: a screen reader, and people other than the author using it.

## 4. Sound and voice samples

- **Cues:** twelve original sounds, computed from scratch by `tools/make_cues.py`. The five notes of the raga Mohanam stand for the five dots. Asking for approval ends on an open note; "done" resolves it.
- **English and Tanglish speech:** six lines made with "Microsoft Heera", an English (India) voice already on this PC. They show timing and captions only. They are not Eva's voice, must not be shipped, and stay out of git. An English voice also reads Tanglish poorly.
- **Tamil speech: missing.** This PC has no Tamil voice, and every candidate needs a model download, which needs approval. The Tamil scene has captions and a made-up level only.

Eva's real voice can be chosen only by ear, after the test in section 5. The owner should also check the Tamil and Tanglish wording.

## 5. Models compared

Figures come from the makers' own pages unless marked. **None has been tested on this PC**, and figures from different sources can't be compared directly. "Est." is an estimate from the model's size.

### Speech to text

| Model | Licence | Size | Languages | Accuracy published | Memory | Verdict |
|---|---|---|---|---|---|---|
| Whisper small, run with faster-whisper | Apache-2.0; engine MIT | 244M parameters | Tamil, English, Hindi, Malay | Weak on Tamil without extra training | 1.5 GB RAM, on the processor | **Test:** light, and leaves the graphics card free |
| Whisper large-v3-turbo | MIT | 809M | 99 languages | Large-v3: 44 % word errors on Tamil (measured by GyrusAI) | Est. 1 to 2 GB on the card | **Test:** English and future languages |
| Gyrus Tamil turbo | MIT | 0.81B | Tamil with common English words | 18.4 % word errors | Est. 1 to 2 GB on the card | **Test:** closest to Tanglish at this size; not meant for English alone |
| Whisper Tamil small / medium (vasista22) | Apache-2.0 | 244M / 769M | Tamil | 9.1 % / 7.0 %, own test | Est. 1.5 / 2 GB | **Test the small one:** Tamil on the processor |
| IndicConformer 600M | MIT, sign-up needed | 600M | 22 Indian languages, no Malay | Not found in the pages read | Est. 1 to 2.5 GB | Second round |
| Indic-Transcribe core / flex | Indic Open Model License, sign-up needed | 1.2B, 4.6 GB | Indian languages, mixed speech | About 10.8 % on Tamil | 9.2 GB in the maker's test (eight at once) | Probably too big; later |

Mixed Tamil and English stays hard: one published study reports about 30 % word errors even after extra training. Eva must therefore show what she heard and let the owner correct it.

### Text to speech

| Model | Licence | Size | Tamil | English | Fits this PC | Verdict |
|---|---|---|---|---|---|---|
| Indic Parler-TTS | Apache-2.0, sign-up needed | 0.9B, 3.75 GB | Yes; "Jaya" recommended | Indian English | Est. about 2 GB on the card at half precision | **Test first:** one model for both languages |
| Indic-Speak | Indic Open Model License, sign-up needed | 3B and more | Yes, "Anitha"; made for mixed speech | Yes | No, unless shrunk to a quarter; no ready version found | **Test second:** best match for Tanglish, may not fit |
| Piper, Tamil (Google data) | Engine GPL-3.0; recordings CC BY-SA 4.0 | 77 MB | Yes, 40 speakers, gender not stated | No | Easily, on the processor | **Test:** light fallback; read the licence notes below |
| Kokoro 82M | Apache-2.0 | 327 MB, or about 90 MB reduced | No | Yes, good female voices | Easily, on the processor | **Test:** English fallback |
| IndicF5 | MIT, sign-up needed | 0.4B | Yes, by copying a voice sample | | Probably | Only with a consenting speaker's recording |
| MMS Tamil | CC BY-NC 4.0 | | Yes | | | **Rejected:** no commercial use |

**No model is proven to give one warm female voice in English, Tamil and Tanglish on 4 GB.** Indic Parler-TTS is the best first candidate. If nothing passes, the honest choices are separate voices per language, or a licensed voice actor and a small custom voice later.

### Silence detection and wake phrase

| Part | Licence | Use |
|---|---|---|
| Silero VAD, about 2 MB | MIT on its page; confirm in the licence file | Finds the end of speech while the button is held |
| sherpa-onnx keyword models, 19 to 38 MB | Engine Apache-2.0; model licence not stated | Later, only after the licence is confirmed |
| livekit-wakeword | Apache-2.0 | Later, for a custom "Eva" model; terms of the voices used in training need checking |
| openWakeWord's ready-made models | CC BY-NC-SA 4.0 | **Rejected** |

## 6. How it would be built

```
Eva (window, policy, approvals, encrypted data)
   |  small typed messages over a private pipe
   +-- Listener process: microphone, silence detection, speech to text
   +-- Speaker process:  text to speech, playback
```

- **Separate processes.** Neither has the database, the keys or a network connection. A Windows job limits their memory. Ending a process frees the microphone and the graphics memory for certain.
- **Listener:** starts when the owner turns voice on, opens the microphone only while the button is held, keeps sound in memory only, and returns text.
- **What Eva heard is untrusted text.** It goes into the message box; the owner edits it and sends it. It can prepare a request, never approve one.
- **Speaker:** receives finished sentences, sends back loudness and word timing for the orb and captions. If a model gives no word times, captions advance by sentence.
- **One heavy model at a time.** Models load on first use and unload after a minute without use (adjustable).
- **Orb:** Qt's OpenGL widget with the prototype's shaders. Qt already includes it. PCs without suitable graphics keep today's drawn orb.

**First hurdle:** Eva runs on Python 3.14, and speech packages often support new versions late. If one doesn't, the speech processes can use their own Python; this also keeps their packages out of Eva.

## 7. What it should cost on this PC

The PC: Core i5-12450HX (8 cores, 12 threads), 11.7 GB usable memory, RTX 2050 with 4 GB, Intel graphics for the screen. While measuring, **only 2.8 GB of memory was free**. That limits the models more than the graphics card does.

### Measured: drawing the orb in Qt

`tools/bench_qt.py`, 4.5 seconds per case, one run each, screen at 125 %.

| Drawing | Frames a second | Processor, one core | Whole processor | Memory of the test program |
|---|---|---|---|---|
| Intel graphics, small window | 59 | 27 % | 2.3 % | 115 MB |
| Intel graphics, small window | 30 | 14 % | 1.2 % | 115 MB |
| Intel graphics, full screen | 59 | 26 % | 2.2 % | 157 MB |
| Intel graphics, full screen | 30 | 14 % | 1.2 % | 158 MB |
| Intel graphics, still picture | 0 | 0 % | 0 % | 116 MB |
| Processor only, small window | 59 | 46 % | 3.9 % | 58 MB |
| Processor only, full screen | 30 | 56 % | 4.7 % | 64 MB |

- Full screen used about 35 % of the Intel graphics at 59 frames and 20 % at 30 (one reading each).
- The processor version is simpler: no glass, no shading, no floor.
- The RTX 2050 was not used and stays free for the models. Drawing on it was not measured.
- Design C's grains were not measured in Qt.

**Proposal:** 30 frames a second on Intel graphics, 60 as an option, 20 in battery saver, none when still. The graphics route adds about 60 MB for a small window and 100 MB for full screen. With Eva's present 103 to 117 MB, that stays within the 250 MB limit.

### Estimated: speech

| Step | Estimate | Based on |
|---|---|---|
| Text after releasing the button, 5 s of speech | 1 to 3 s | Whisper small needs about 0.13 s per second of speech on a faster desktop processor |
| First sound of Eva's answer | 0.5 to 3 s | Unknown for this card; the widest guess here |
| Memory while listening or speaking | 1.5 to 2.5 GB extra | Published figures for similar sizes |
| Idle, voice off | No change from today | Neither process runs |

Milestone V1 replaces these with measurements before anything is built on them.

## 8. Security and privacy

| Risk | Answer |
|---|---|
| Someone else, a video or a call speaks to Eva | The button must be held; the text is shown first; every action needs the approval window and Windows Hello. A voice never approves, unlocks or resumes |
| Sound recorded in secret | The microphone is closed unless the button is held. Eva and Windows both show it. Off by default, with a switch that closes the device |
| Recordings left behind | Memory only; nothing written to disk. Test recordings only in sessions the owner starts |
| Eva reads a secret aloud | Speech gets text only from a list of allowed message types. Recovery codes, PINs, passwords, keys and tokens have no route to it, and a pattern check is a second barrier. Private reminders aloud are off by default |
| Company information spoken aloud | Eva can't recognise it reliably. Hence: reading aloud is off by default and Private mode is silent |
| Speech continues after Lock, Pause or Stop | They end playback first, then clear captions. Target: silent within 100 ms |
| A harmful or swapped model file | Fixed SHA-256 list, no formats that can run code, loaded only in the process without data or network |
| A harmful program under the owner's account | Not solved: it can use the microphone by itself. As documented for E1a |

No camera and no screen capture is part of E1b.

## 9. Licences for a product that will be sold

| Item | Can be sold with Eva? | Condition |
|---|---|---|
| Kolam designs, orb code, cues | Yes | Made for this project |
| Mukta Malar and JetBrains Mono | Yes | Keep the font licence with them |
| Qt / PySide6 | Yes, as today | LGPL conditions |
| Whisper, faster-whisper, Gyrus, IndicConformer, Silero | Yes | Include the notices |
| Indic Parler-TTS, Kokoro | Yes | Include the notices; Kokoro's usual text helper (espeak-ng) is GPL, so replace it or keep it apart |
| Indic-Speak, Indic-Transcribe | Yes, with limits | Show "Built with ..."; written permission to offer it as an online service; upstream Llama terms also apply; separate licence for very large companies |
| Piper engine | With care | GPL-3.0: ship it as a separate program with its source |
| Piper Tamil voice | Unclear | Share-alike recordings: ask a lawyer before selling |
| MMS, openWakeWord models, Piper's Hindi voices "pratham" and "priyamvada" | **No** | Non-commercial |
| "Microsoft Heera" samples | **No** | Placeholders for this PC only |

This is a reading of the published licences, not legal advice. Eva should also say that her voice is computer-made.

## 10. WhatsApp: simulation now, no real integration yet

The prototype acts out the full path with a made-up contact: contact, exact message, approval, Windows Hello step, calling, ringing, connected, introduction, message, End call, and a summary that says what really happened. "No answer" says that the message was not delivered. Ending early says that only part may have been heard.

What WhatsApp allows, from its own terms:

| Route | Finding |
|---|---|
| Automating a personal account | **Not allowed.** The terms ban automated messages, automated calls and non-personal use |
| Business Platform with an AI assistant | **Meta's terms (23 September 2026, 4.7) prohibit AI providers where AI is the main function.** Exceptions exist for some countries; they were not checked |
| Business calling | Needs a registered business number and the person's permission to be called: at most 1 request a day and 2 a week, and it ends after 4 unanswered calls. Available to Indian businesses; calls are billed |
| A chat link that opens WhatsApp with the text filled in | **Allowed.** The owner presses Send |

**Recommendation:** keep the call as a simulation outside the app. The realistic first real step is a chat opened with the approved text, which the owner sends. Eva would report "WhatsApp opened", never "delivered". Any AI voice call also needs the recipient to know that it is a machine and agree, and a check of telephone rules in India.

## 11. Milestones and decisions

| Step | Result | Needs from the owner first |
|---|---|---|
| V0 | Design chosen, details settled | A choice of design |
| V1 Model test | Time, memory, errors and voice samples measured on this PC with licensed public recordings; no microphone | Permission for the downloads and test packages; sign-up on Hugging Face where a model asks for it |
| V2 New look | Orb, states, four modes in Eva; no voice | Approval of V0 |
| V3 Eva speaks | Speaker process, captions, Stop within 100 ms | A choice of voice from V1 |
| V4 Listener with a fake source | Limits, crashes, clean ending proven without a microphone | |
| V5 Push-to-talk | First use of the microphone | **Explicit permission at that point** |
| V6 Check | Independent review, full tests, owner's checklist | |

V1 and V2 don't depend on each other. If no voice passes V1, the new look can still go ahead.

**V1 downloads to approve** (exact files and sizes are shown again before each one): Indic Parler-TTS (3.75 GB), Piper Tamil (77 MB), Kokoro (327 MB), Whisper small, Whisper large-v3-turbo, Gyrus Tamil turbo, Whisper Tamil small, Silero (2 MB). Together roughly 8 to 10 GB, kept outside the project.

| # | Decision | Recommendation |
|---|---|---|
| 1 | Design | A, with B's strip for floating and quick ask |
| 2 | V1 model test and its downloads | Approve; everything about voice depends on it |
| 3 | If no single voice does all three languages | One voice per language at first |
| 4 | Eva reads private reminders aloud | Off by default |
| 5 | WhatsApp | Simulation only, outside the app |

## 12. Test and acceptance checklist

**Look**
- [ ] Twelve states recognisable without colour, each with text a screen reader announces
- [ ] Four modes at 1366x768, 1920x1080 and 2560x1440, at 100 to 200 % and every text size
- [ ] Pause, Stop, Lock, Approve and Deny reachable everywhere; approval window unchanged
- [ ] Tamil shown without cut or broken letters
- [ ] Less motion and battery saver work without a restart

**Speed**
- [ ] Idle under 1 % of one core, over 10 runs; no frames drawn when still, hidden or minimised
- [ ] Eva under 250 MB with voice off; speech processes gone and memory returned within 60 s of the last use
- [ ] Orb at 30 frames a second or more on Intel graphics
- [ ] Median time from releasing the button to text: 2 s or less; to Eva's first sound: 2 s or less

**Voice**
- [ ] Word errors reported for English, Tamil and Tanglish, with counts and conditions
- [ ] The owner accepts the voice in all three after listening
- [ ] Speed, volume, voice mute and sound effects work separately
- [ ] Captions match what is said and stop with it

**Security**
- [ ] Microphone closed at start, after release, and on Pause, Stop, Lock, Windows lock and a crash; Windows' own indicator goes off
- [ ] Lock, Pause and Stop silence Eva within 100 ms
- [ ] Spoken "yes", "approve" or "unlock" never approves, unlocks or resumes
- [ ] No sound on disk after any test, including a crash
- [ ] Recovery codes, PINs, passwords and tokens never reach the speaker process
- [ ] Neither speech process can open the database, the keys or a network connection
- [ ] A changed model file is refused
- [ ] All 1,334 existing tests still pass

**Release**
- [ ] Every model and package listed with licence, source and SHA-256
- [ ] Independent review done and its fixes checked again
- [ ] The owner's checklist passed, with the microphone in a session they started

## Sources (read 2026-12-28)

- Speech to text: [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [Whisper small](https://huggingface.co/openai/whisper-small), [Whisper large-v3-turbo](https://huggingface.co/openai/whisper-large-v3-turbo), [Gyrus Tamil turbo](https://huggingface.co/GyrusAI/gyrus-tamil-large-turbo), [Whisper Tamil small](https://huggingface.co/vasista22/whisper-tamil-small) and [medium](https://huggingface.co/vasista22/whisper-tamil-medium), [IndicConformer](https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual), [Indic-Transcribe core](https://huggingface.co/bodhan-ai/indic-transcribe-core) and [flex](https://huggingface.co/bodhan-ai/indic-transcribe-flex), [study of Tamil-English speech](https://link.springer.com/article/10.1186/s13636-026-00477-y)
- Text to speech: [Indic Parler-TTS](https://huggingface.co/ai4bharat/indic-parler-tts), [Indic-Speak](https://huggingface.co/bodhan-ai/indic-speak), [IndicF5](https://huggingface.co/ai4bharat/IndicF5), [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M), [MMS Tamil](https://huggingface.co/facebook/mms-tts-tam), [Piper voices](https://huggingface.co/rhasspy/piper-voices), [Piper engine](https://github.com/OHF-Voice/piper1-gpl)
- Silence and wake phrase: [Silero VAD](https://github.com/snakers4/silero-vad), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), [openWakeWord](https://github.com/dscripka/openWakeWord), [livekit-wakeword](https://github.com/livekit/livekit-wakeword)
- WhatsApp: [Business Platform terms](https://www.facebook.com/legal/Meta-Terms-for-WhatsApp-Business-Platform), [calling](https://developers.facebook.com/documentation/business-messaging/whatsapp/calling/), [terms of service](https://www.whatsapp.com/legal/terms-of-service), [automated use](https://faq.whatsapp.com/5957850900902049), [chat links](https://faq.whatsapp.com/5913398998672934)
