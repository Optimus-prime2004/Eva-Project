# How well Eva hears and speaks

Measured on 2026-12-28 on the owner's PC (i5-12450HX, 12 GB, no graphics card used). Raw rows are in `speech/`. No microphone was opened. **Recordings of people and made-up speech are never added together:** made-up speech is easier.

## Recordings of people

Test recordings of [FLEURS](https://huggingface.co/datasets/google/fleurs) (CC BY 4.0): read sentences, not commands. Wrong words, lower is better.

| | Clips | Whisper small | IndicConformer Tamil | Eva, Automatic |
|---|---|---|---|---|
| English | 60 | **6.4 %** (letters 2.9 %) | not for English | 6.4 % |
| Tamil | 40 | 78.9 % (letters 49.3 %) | **31.0 %** (letters 9.2 %) | 30.4 % (letters 9.1 %) |
| Tanglish | 0 | no open recordings found | | |
| Indian English | 0 | no open recordings found | | |

So Whisper is used for English and IndicConformer for Tamil and Tanglish. In Tamil about 1 word in 3 is wrong, mostly by a letter or an ending. Whisper small is of no use for Tamil.

## Made-up speech: Eva's own commands

Spoken by Eva's voices and by Windows' Indian English voice. "Understood" means that Eva's rules, without an AI model, got the right kind of request from what was heard. Typed, the same commands are understood 25 of 25, 24 of 25 and 25 of 25 times.

| | Clean | Faster | Slower | Noise 10 dB | Noise 5 dB |
|---|---|---|---|---|---|
| English, Automatic: understood | 22/25 | 10/13 | 7/13 | 12/13 | 10/13 |
| English: wrong words | 7.1 % | 26.2 % | 16.2 % | 8.8 % | 15.0 % |
| Tamil, Automatic: understood | 13/25 | 7/13 | 5/13 | 5/13 | 5/13 |
| Tamil, set to Tamil: understood | 9/25 | 7/13 | 7/13 | 6/13 | 3/13 |
| Tamil, Automatic: wrong words | 25.2 % | 25.0 % | 34.4 % | 26.6 % | 28.1 % |
| **Tanglish, Automatic: understood** | **5/25** | 3/13 | 5/13 | 4/13 | 3/13 |
| Tanglish, set to Tanglish: understood | 7/25 | 3/13 | 5/13 | 4/13 | 3/13 |

**Spoken Tanglish is experimental.** Most spoken Tanglish commands are not understood yet. The English words in them arrive in Tamil letters, often misspelt. Eva shows what she heard, and never acts without approval.

Wrong actions suggested (each would still need approval): at most 1 per column. Names that survived: English 4 of 5 clean; Tanglish 0 of 1. Eva has no contacts, so nothing picks out a person's name yet.

## Hands-free commands (2026-12-29)

Computer voices again; no recording of the owner. "Right" means the action and every detail. Eva may ask "Did you mean ...?"; the last column counts those that were right after one yes.

| Commands | Voice | Right at once | Right with the question |
|---|---|---|---|
| **50 Tanglish, held out until the rules were final** | Tamil | 16 | **18** |
| 40 Tanglish, used for tuning | Tamil | 6 | 14 |
| 40 Tanglish, used for tuning | Windows' English (India) | 4 | 20 |
| 15 Tamil, used for tuning | Tamil | 8 | 12 |
| 15 English, first try | Kokoro | 14 | 14 |
| 15 English, first try | Windows' English (India) | 14 | 14 |

Of the 50 held-out sentences 33 are understood when typed, without an AI model. 5 of the 50 offered a wrong action, mostly a reminder with a misspelt text: the approval window shows it. None of 43 ordinary typed sentences was taken for a command.

One run of a whole conversation with the real recognisers and voices, a made-up microphone at real speed and nothing played (`run_hands_free.py flow`):

| | |
|---|---|
| Two claps to the greeting | at once, after Eva has waited a few seconds |
| End of a sentence to its words | 1.0 to 2.2 s, 0.9 s of it the pause that ends a sentence |
| Words to the approval window | 0.04 to 0.07 s |
| Words to Eva's question aloud | 1.5 to 1.9 s |
| Approval to "Done." aloud | 0.04 s, after the result was checked |
| Waiting for claps, made-up quiet room | 0.10 % of one core; microphone off: 0.0 % |
| Claps missed: loud and quiet room / soft / loud and noisy room | 2.7 % / 28.5 % / 3.0 % of 400 made-up pairs each |
| False wakes | 0 in 0.5 h of recorded speech: too short for a rate per hour, and speech only |

The third request in that run, "Chrome open pannu", was misheard and not understood; the same clip was understood in an earlier run. Not measured: a real microphone, music, typing, doors, television, battery, hours of use.

## Hands-free commands again (2026-12-30)

Three new sets, each written and committed before the work it judges, and scored once when that was finished. `fresh2` and `fresh3` are roundabout on purpose ("the sound is too low, raise it"), so they are harder than the sets above. The author of the rules also wrote the sentences; nobody else has checked them. Computer voices only. Files: `spoken/*.json`.

**Typed, so without any hearing mistakes:**

| Set | Tanglish, rules only | Tanglish, with Qwen3 4B | Tamil, rules only | Tamil, with Qwen3 4B |
|---|---|---|---|---|
| `fresh2` | 13 of 50 | 24 of 50 | 4 of 15 | 9 of 15 |
| `fresh3`, code before the wording was widened | 18 of 50 | 25 of 50 | 9 of 15 | 10 of 15 |
| `fresh3`, code after it | **21 of 50** | **28 of 50** | **11 of 15** | **12 of 15** |

The sentences that failed were then used to widen the rules again. The rules now get 59 of the 65 right and one more after a yes, which proves nothing about new ones.

**Spoken, language chosen by Eva, right in the end (after at most one "Did you mean ...?"):**

| Set | Voice | Rules only | With Qwen3 4B | Wrong action suggested, rules / model |
|---|---|---|---|---|
| `fresh`, 60 Tanglish | Tamil | 32 | 33 | 9 / 9 |
| | Windows' English (India) | 16 | 18 | 5 / 6 |
| `fresh2`, 50 Tanglish | Tamil | 17 | 26 | 2 / 5 |
| | Windows' English (India) | 9 | 14 | 0 / 6 |
| **`fresh3`, 50 Tanglish** | Tamil | 21 | **22** | 5 / 8 |
| | Windows' English (India) | 9 | **12** | 2 / 6 |
| `fresh3`, 15 Tamil | Tamil | 9 | **10** | 0 / 1 |

So spoken Tanglish is right in **24 to 44 %** of new, roundabout commands. The earlier 36 % was measured on easier ones, so this is not a clear improvement. **Hearing is the limit:** the same `fresh3` sentences are right in 56 % when typed, and 45 to 54 % of the sounds in the recognised words are wrong. A wrong suggestion still needs an approval that shows it in full.

**Compared:** Whisper small alone and IndicConformer alone do far worse on Tanglish than Eva's choice between them. For Tamil IndicConformer is the best, with 5 to 6 % of sounds wrong; for English Whisper, with 5 to 6 %. Listening takes 1.2 to 1.4 s with Automatic and 0.2 s with the language chosen (median).

**Twelve conversations in a row** (`run_hands_free.py flow --wait phrase --owner --rounds 12`; Eva's real wake detector, voice check, recogniser and voices, a made-up microphone, one computer voice as the owner, made-up programs, nothing played aloud): all 12 went from the wake phrase through three requests back to waiting. All 36 requests were understood, approved by the script with the window's own button, and done. A different voice was refused and nothing it said was used. File: `flow/wake-and-owner-12.json`.

| Step | Median | Longest |
|---|---|---|
| End of the wake phrase to the Reactor on the screen | 0.7 s | 0.7 s |
| Reactor to "Yes?" | 0.9 s | 0.9 s |
| End of a request to its words | 1.8 s | 2.2 s |
| Words to the approval window | 0.05 s | 0.07 s |
| Words to the spoken question | 1.7 s | 2.2 s |
| Approval to "Done." | 0.04 s | 0.05 s |

| While talking without a break (8.6 minutes) | |
|---|---|
| Processor | 3.0 of 12 cores, Reactor drawn in software because the run is offscreen |
| Memory of all of Eva's processes | 2.0 GB from the second conversation to the last: 1.77 GB are the two recognisers and the voices, given back after 90 s without use |
| Eva's own process | 125 MB at first, 156 MB after 12 conversations: about 3 MB each, for the messages in the chat. "New conversation" clears them |

These twelve use one clear computer voice and short English requests. They show that the parts work together for a while, not how well Eva understands people.

**Waiting, 60 s each in a made-up quiet room, nothing else running:** microphone off 0.03 % of one core, two claps 0.03 %, wake phrase 0.10 %, both 0.0 %. Windows counts in steps of 16 ms, so these are one to four steps each. While there is sound, the wake detector takes 1.5 to 2.8 % of one core. Memory: 87 to 89 MB for Eva and 50 MB for the wake detector.

## Wake phrase (2026-12-30)

108 calls ("Hey Eva", "Hello Eva", "Eva, turn on", "Eva, wake up") and 180 similar sentences by computer voices, 48 of Eva's own answers, and 3.0 hours of other sound: licensed recordings of talk in English and Tamil, music, typing, doors and claps, and a made-up television. Files: `wake/level-*.json`.

| Sensitivity | Missed, quiet | Missed, noisy room | Missed, far away | Similar names that woke it | Its own answers that woke it | False wakes in 3.0 h |
|---|---|---|---|---|---|---|
| 1, lowest | 22 % | 42 % | 30 % | 8 of 180 | 0 of 48 | 0 |
| **3, normal** | **19 %** | **32 %** | **29 %** | **14 of 180** | **1 of 48** | **0** |
| 5, highest | 18 % | 33 % | 22 % | 21 of 180 | 2 of 48 | 1, in 0.23 h of Tamil talk |

"Hey Eva" is missed most, "Hey Ava" and "Hey Evan" are taken for it most. Three hours are too short to promise a rate: none in 3 hours is compatible with one an hour.

## Only my voice (2026-12-30)

Public recordings of 40 people: 316 checks of the owner and 12,324 of strangers for each length. One check takes 36 ms. File: `owner.json`.

| Strictness | Owner refused, 1 s of speech | Owner refused, 2 s | Owner refused, 2 s in a noisy room | Stranger let in, 2 s | Computer voice let in | Recording of the owner let in |
|---|---|---|---|---|---|---|
| 1 | 1.6 % | 0.3 % | 5.4 % | 4.9 % | 2.7 % | 100 % |
| **3, normal** | **7.6 %** | **2.5 %** | **17.1 %** | **0.8 %** | **0.4 %** | **97.5 %** |

Very short commands ("mute") are refused more often: 16.8 % at 0.7 s. **It doesn't notice a recording of the owner**, so it approves nothing.

## Speed and memory, with nothing else running

| | |
|---|---|
| Tamil command | 0.16 s (first one after a pause: 1.3 s) |
| English sentence, language set to English | 3.1 s |
| English sentence, Automatic | 3.8 s |
| First sound, English voice (Kokoro) | 1.6 to 1.9 s for a sentence of 1.6 s; first one 3.7 s |
| First sound, Tamil voice (Piper) | 0.1 s; first one 1.6 s |
| Memory of the speech process, highest | 340 MB with Tamil only, 1.1 to 1.7 GB with both recognisers |
| After 90 s without use, or a lock, pause or Stop | the process ends and gives all of it back |

The seconds in `speech/people-*.json` and `speech/made-up-*.json` were taken with other work running and are too high. The ones above come from `speech/quiet/`.

## Voices

`af_heart` is the default English voice: it was the fastest of the three. `af_bella` and `bf_emma` can be chosen in Settings. Tamil and Tanglish use the Piper Rasa voice. **Whether any of them sounds natural has not been judged:** that takes a listener. What was tested is that the sound can be understood again by the recognisers above.

## Limits of these numbers

- The commands were written for this test, not by a native speaker, and the voices are computer voices.
- The rule that tells Tamil from English was chosen on some of the same clips.
- One Tamil recording was read twice.
- English words inside Tamil sentences count as wrong when they are written in English letters.
- Long conversations and voices over other voices were not tested.
