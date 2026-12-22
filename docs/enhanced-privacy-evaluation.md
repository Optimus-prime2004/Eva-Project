# Enhanced privacy mode: evaluation

Written 2026-12-23 for E1a (owner decision E1-Q4). **Evaluation only: nothing described here is built.**

## The question

Eva's data key is protected by the Windows account (DPAPI). Any program running as you can ask Windows to open it, without Windows Hello. Could the key need Windows Hello as well, so that such a program can't read Eva's data by itself?

## What is known

| Question | Answer | Basis |
|---|---|---|
| Can Windows Hello protect a key directly? | No. Its private key never leaves Windows, and it signs; it does not decrypt | A1 |
| Way 1: a shared secret from Windows Hello | Windows has a call for it, and it exists on this PC. Whether it works from Eva, and gives the same secret every time, is **not tested** | A1 saw the call; using it needs a prompt |
| Way 2: a key made from a signature over a fixed message | The signature format measured in A1 (PKCS#1 v1.5) always gives the same signature for the same message, so this can work. It relies on Windows keeping that format. **Not tested** | A1; RFC 8017 |
| After a PIN reset, a TPM reset or a new PC | The Windows Hello key is gone, and the data key with it. Only the recovery code would open the data | Follows from the design |
| Reminders after signing in, before the first Windows Hello | Eva could not read them. It could say "a reminder is due" only because times are stored unencrypted, as today | Data design |

## What it would and would not stop

- **Would stop:** a program running as you that reads Eva's files and asks Windows to open the key, as long as you never answer a Windows Hello prompt for it.
- **Would not stop:** a program that reads Eva's memory while Eva is unlocked; a program that changes Eva itself; a program that shows its own Windows Hello prompt and gets you to answer it. Another program under your account can open Eva's credential, although Windows then shows a prompt (A1).

## Costs

- One Windows Hello prompt before Eva can read anything after each start, and again after each lock if the key is to leave memory.
- A lost Windows Hello key makes the recovery code the only way in. The mode must refuse to switch on until a code is confirmed.
- More states to recover from when a change is interrupted: the key would have two wraps that must change together.

## Recommendation

**Not now.** It closes one path for a program that already runs under your account, and leaves the others. Look at it again when Eva is packaged (E7) and installed where such a program can't change it, because only then does this layer add real protection. The first step would be a five-minute test with the owner at the PC, using a throwaway credential: does way 1 give the same secret twice, and does it survive a restart?
