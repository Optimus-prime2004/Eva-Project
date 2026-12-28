"""Pack fonts, cues, voice samples and their loudness curves into assets.js, so that the prototype
opens from a folder with no server and no network."""

import base64
import json
import math
import struct
import wave
from pathlib import Path

HERE = Path(__file__).parent.parent
FONTS = HERE.parent.parent / "src/eva/desktop/ui/assets/fonts/mukta-malar"


def b64(path):
    return base64.b64encode(path.read_bytes()).decode()


def loudness(path, step=0.02):
    with wave.open(str(path)) as f:
        rate, n, width = f.getframerate(), f.getnframes(), f.getsampwidth()
        assert width == 2 and f.getnchannels() == 1, path
        data = struct.unpack(f"<{n}h", f.readframes(n))
    size = int(rate * step)
    rms = [math.sqrt(sum(x * x for x in data[i : i + size]) / size) for i in range(0, n - size, size)]
    top = sorted(rms)[int(len(rms) * 0.97)] or 1
    return round(n / rate, 3), [round(min(1.0, x / top), 2) for x in rms]


lines = json.loads((HERE / "lines.json").read_text(encoding="utf-8"))
for line in lines:
    path = HERE / "audio/voice" / f"{line['id']}.wav"
    if path.exists():
        line["seconds"], line["level"] = loudness(path)
        line["audio"] = b64(path)
    line.pop("say", None)
cues = {p.stem: b64(p) for p in sorted((HERE / "audio/cues").glob("*.wav"))}
fonts = {w: b64(FONTS / f"MuktaMalar-{n}.ttf") for w, n in ((400, "Regular"), (500, "Medium"), (700, "Bold"))}
out = HERE / "assets.js"
out.write_text(
    "window.ASSETS=" + json.dumps({"lines": lines, "cues": cues, "fonts": fonts}, ensure_ascii=False), encoding="utf-8"
)
print(out.name, round(out.stat().st_size / 1e6, 2), "MB")
