"""Toont per opname: duur, volumeverloop (per 50 ms) en toonhoogte, om rare stukjes te vinden.
Gebruik: .venv-tts\\Scripts\\python.exe tools\\inspect_audio.py woord [woord ...]"""
import json, re, sys
from pathlib import Path
import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
A = json.loads(re.search(r"window.AUDIO = (.*);", (ROOT / "docs/data.js").read_text(encoding="utf-8")).group(1))
bars = " ▁▂▃▄▅▆▇█"
for w in sys.argv[1:]:
    for v, e in A[w].items():
        x, sr = sf.read(str(ROOT / "docs/audio" / e["f"]))
        if x.ndim > 1: x = x.mean(1)
        hop = int(sr * .05)
        env = [np.sqrt((x[i:i + hop] ** 2).mean()) for i in range(0, len(x), hop)]
        mx = max(env) or 1
        line = "".join(bars[min(8, int(8 * e_ / mx + .5))] for e_ in env)
        # spectrale 'helderheid' per 50 ms (hoog = sisklank/ruis)
        cent = []
        for i in range(0, len(x) - hop, hop):
            s = np.abs(np.fft.rfft(x[i:i + hop] * np.hanning(hop)))
            f = np.fft.rfftfreq(hop, 1 / sr)
            cent.append(int((s * f).sum() / (s.sum() or 1) / 100))
        print(f"{w:5s} {v:5s} {len(x)/sr:.2f}s |{line}|  ok={e.get('ok')}")
        print(f"            helderheid(x100Hz): {cent}")
        print(f"            toon: {e['p']}")
