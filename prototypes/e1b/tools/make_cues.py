"""Eva's sound cues, computed from scratch: no samples, no packages, nothing to license.

The kolam has five dots and the Mohanam raga has five notes, so each dot has a note. A cue is a
short phrase of soft plucks. Phrases that end on the home note (Sa) mean "settled"; the approval
cue stops on Ri, which sounds unfinished, because Eva is waiting for an answer.
"""

import math
import struct
import wave
from pathlib import Path

RATE = 24000
SA = 277.18
NOTES = {"s": 1, "r": 9 / 8, "g": 5 / 4, "p": 3 / 2, "d": 5 / 3, "S": 2, "G": 5 / 2, "_s": 1 / 2, "_p": 3 / 4}
# name: (note, start in s, loudness, decay in s)
CUES = {
    "activate": [("s", 0.0, 0.5, 0.5), ("g", 0.09, 0.55, 0.5), ("p", 0.18, 0.6, 0.8)],
    "listen": [("p", 0.0, 0.5, 0.35), ("S", 0.07, 0.35, 0.5)],
    "heard": [("S", 0.0, 0.35, 0.25), ("p", 0.07, 0.4, 0.45)],
    "approval": [("g", 0.0, 0.55, 0.5), ("p", 0.14, 0.5, 0.5), ("r", 0.34, 0.6, 1.1)],
    "done": [("p", 0.0, 0.45, 0.35), ("d", 0.08, 0.45, 0.35), ("S", 0.16, 0.6, 1.0)],
    "error": [("r", 0.0, 0.5, 0.35), ("_s", 0.16, 0.6, 0.8)],
    "pause": [("p", 0.0, 0.45, 0.3), ("s", 0.1, 0.5, 0.6)],
    "lock": [("p", 0.0, 0.45, 0.22), ("g", 0.08, 0.45, 0.22), ("_s", 0.17, 0.65, 0.5)],
    "lockdown": [("_s", 0.0, 0.7, 0.3), ("_p", 0.02, 0.4, 0.3), ("_s", 0.28, 0.75, 0.7)],
    "ring": [("p", 0.0, 0.4, 0.4), ("d", 0.16, 0.4, 0.4), ("p", 0.32, 0.4, 0.4), ("g", 0.48, 0.45, 0.9)],
    "connected": [("s", 0.0, 0.45, 0.3), ("S", 0.09, 0.5, 0.7)],
    "ended": [("S", 0.0, 0.4, 0.3), ("s", 0.11, 0.5, 0.7)],
}
PARTIALS = [(1.0, 1.0, 1.0), (2.0, 0.34, 0.6), (3.01, 0.16, 0.4), (4.03, 0.07, 0.28), (0.5, 0.12, 1.2)]


def render(phrase):
    length = max(start + decay * 2.2 for _n, start, _l, decay in phrase)
    out = [0.0] * int(RATE * length)
    for note, start, loud, decay in phrase:
        freq, first = SA * 2 * NOTES[note], int(start * RATE)
        for i in range(len(out) - first):
            t = i / RATE
            attack = min(1.0, t / 0.006)
            tone = sum(
                a * math.exp(-t / (decay * 0.42 * d)) * math.sin(2 * math.pi * freq * m * t) for m, a, d in PARTIALS
            )
            out[first + i] += loud * attack * tone
    for delay, gain in ((0.031, 0.22), (0.047, 0.17), (0.071, 0.12)):  # a small room
        d = int(delay * RATE)
        for i in range(d, len(out)):
            out[i] += gain * out[i - d]
    fade = int(0.05 * RATE)
    for i in range(fade):
        out[-1 - i] *= i / fade
    top = max(abs(x) for x in out)
    return [x / top * 0.5 for x in out]


if __name__ == "__main__":
    folder = Path(__file__).parent.parent / "audio" / "cues"
    folder.mkdir(parents=True, exist_ok=True)
    for name, phrase in CUES.items():
        data = render(phrase)
        with wave.open(str(folder / f"{name}.wav"), "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(RATE)
            f.writeframes(b"".join(struct.pack("<h", int(x * 32767)) for x in data))
        print(f"{name:10} {len(data) / RATE:.2f} s")
