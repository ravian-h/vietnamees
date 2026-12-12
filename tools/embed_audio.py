"""Zet de audio van een pagina om naar MP3 en zet alles in één HTML-bestand (single.html)."""
import base64, io, re, sys
from pathlib import Path
import soundfile as sf

d = Path(sys.argv[1])
html = (d / "index.html").read_text(encoding="utf-8")

def conv(m):
    p = d / m.group(1)
    if p.suffix == ".mp3":
        b = p.read_bytes()
    else:
        x, sr = sf.read(str(p))
        if x.ndim > 1:
            x = x.mean(1)
        buf = io.BytesIO()
        sf.write(buf, x, sr, format="MP3")
        b = buf.getvalue()
    return '"data:audio/mpeg;base64,' + base64.b64encode(b).decode() + '"'

out = re.sub(r'"(a/\d+\.(?:wav|mp3))"', conv, html)
(d / "single.html").write_text(out, encoding="utf-8")
print(round(len(out) / 1e6, 2), "MB")
