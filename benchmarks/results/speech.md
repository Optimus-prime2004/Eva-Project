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
