"""Maakt de audio voor alle lessen met ZeroTTS, meet per bestand het toonlijntje,
en schrijft docs/data.js, de iconen en de offline-cache (sw.js).

Gebruik (in de map van het project):
    .venv-tts\\Scripts\\python.exe build.py
Alleen ontbrekende audio wordt gemaakt; bestaande bestanden blijven staan.
"""
import hashlib
import io
import json
import math
import os
import struct
import zlib
from pathlib import Path

os.environ.setdefault("PYTHONUTF8", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

import numpy as np
import soundfile as sf

ROOT = Path(__file__).parent
APP = ROOT / "docs"
AUDIO = APP / "audio"

# ZeroTTS-stemmen (MIT-licentie). Sleutels blijven gelijk zodat oude instellingen werken.
VOICES = {"vrouw": "baotrang", "man": "huuduc", "man2": "quangminh"}
ROLES = {"anh": {"I": "anh", "you": "em"}, "em": {"I": "em", "you": "anh"}}

# Toontrainer: dezelfde lettergreep in alle zes tonen
TONE_NAMES = ["ngang", "huyền", "sắc", "hỏi", "ngã", "nặng"]
TONE_SETS = {
    "ma": ["ma", "mà", "má", "mả", "mã", "mạ"],
    "ba": ["ba", "bà", "bá", "bả", "bã", "bạ"],
    "la": ["la", "là", "lá", "lả", "lã", "lạ"],
    "me": ["me", "mè", "mé", "mẻ", "mẽ", "mẹ"],
}


def render(text: str, role: str) -> str:
    out = text.replace("{I}", ROLES[role]["I"]).replace("{you}", ROLES[role]["you"])
    return out[:1].upper() + out[1:] if text.startswith("{") else out


def filename(voice: str, text: str) -> str:
    h = hashlib.sha1(f"zt|{voice}|{text}".encode("utf-8")).hexdigest()[:16]
    return f"{voice}-{h}.mp3"


def f0_track(x, sr):
    """Toonhoogte (Hz) per 20 ms, None waar geen stem klinkt."""
    x = x / (np.abs(x).max() or 1)
    win, hop = int(sr * .04), int(sr * .02)
    out = []
    for s in range(0, len(x) - win, hop):
        w = x[s:s + win]
        if np.sqrt((w ** 2).mean()) < 0.04:
            out.append(None); continue
        w = w - w.mean()
        ac = np.correlate(w, w, "full")[win - 1:]
        lo, hi = sr // 400, sr // 70
        lag = lo + int(np.argmax(ac[lo:hi]))
        out.append(sr / lag if ac[lag] / (ac[0] or 1) > .5 else None)
    # stilte aan begin en eind weg
    while out and out[0] is None: out.pop(0)
    while out and out[-1] is None: out.pop()
    # uitschieters (octaaffouten) weg: meer dan 7 halve tonen van de buren
    for i in range(1, len(out) - 1):
        a, b, c = out[i - 1], out[i], out[i + 1]
        if a and b and c and abs(12 * math.log2(b / a)) > 7 and abs(12 * math.log2(b / c)) > 7:
            out[i] = None
    return out


def tone_score(ti, track, ref):
    """(score, past) voor hoe goed een toonlijn bij toon ti past.
    ti: 0 ngang, 1 huyền, 2 sắc, 3 hỏi, 4 ngã, 5 nặng. Waarden in halve tonen t.o.v. de stem."""
    v = [12 * math.log2(f / ref) for f in track if f]
    if len(v) < 3:
        return (-99, False)
    n = len(v)
    a = sum(v[: max(1, n // 3)]) / max(1, n // 3)
    c = sum(v[(2 * n) // 3:]) / len(v[(2 * n) // 3:])
    mean, slope, length = sum(v) / n, c - a, len(track)
    if ti == 0:   # ngang: vlak, niet laag
        return (-abs(slope) - max(0, -2 - mean), abs(slope) <= 2.5 and mean >= -3)
    if ti == 1:   # huyền: dalend, laag
        return (min(-slope, 5) - max(0, mean), slope <= -1.5 and mean <= 0.5)
    if ti == 2:   # sắc: stijgend, hoog eindigend
        return (min(slope, 8) + min(c, 6) / 2, slope >= 2 and c >= 1.5)
    if ti == 3:   # hỏi: dalend, laag
        return (min(-slope, 8) - max(0, mean + 1), slope <= -2 and mean <= -0.5)
    if ti == 4:   # ngã: stijgend, hoog eindigend
        return (min(slope, 8) + min(c, 8) / 2, slope >= 3 and c >= 2.5)
    # nặng: kort, laag, niet stijgend
    return (-max(0, length - 12) * 0.5 - max(0, slope) * 1.5 - max(0, mean),
            length <= 14 and slope <= 0.5 and mean <= 1)


def main():
    from zerotts import ZeroTTS

    data = json.loads((ROOT / "lessons.json").read_text(encoding="utf-8"))
    AUDIO.mkdir(parents=True, exist_ok=True)
    cache_path = ROOT / "pitch_cache.json"
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}

    texts = {render(it["vi"], r) for l in data["lessons"] for it in l["items"] for r in ROLES}
    texts |= {t for s in TONE_SETS.values() for t in s}
    texts = sorted(texts)

    todo = [(v, t) for v in VOICES for t in texts if not (AUDIO / filename(v, t)).exists() or filename(v, t) not in cache]
    print(f"{len(texts)} zinnen/woorden, {len(todo)} nieuwe audiobestanden te maken...")
    if todo:
        tts = ZeroTTS.from_pretrained("zeroweight-ai/ZeroTTS")
        for n, (vkey, text) in enumerate(todo, 1):
            fn = filename(vkey, text)
            say = text if text[-1] in ".?!" else text + "."
            audio = tts.synthesize(say, voice=VOICES[vkey])
            tmp = AUDIO / (fn + ".wav")
            tts.save_audio(audio, str(tmp))
            x, sr = sf.read(str(tmp)); tmp.unlink()
            if x.ndim > 1: x = x.mean(1)
            buf = io.BytesIO(); sf.write(buf, x, sr, format="MP3")
            (AUDIO / fn).write_bytes(buf.getvalue())
            cache[fn] = f0_track(x, sr)
            if n % 25 == 0: print(f"  {n}/{len(todo)}")
        cache_path.write_text(json.dumps(cache), encoding="utf-8")

    # referentietoonhoogte per stem = mediaan van alle stemhebbende frames
    ref = {}
    for vkey in VOICES:
        vals = [f for t in texts for f in cache.get(filename(vkey, t), []) if f]
        ref[vkey] = float(np.median(vals)) if vals else 150.0

    # Toontrainer: per toonwoord de beste van meerdere pogingen houden
    tone_ok = cache.setdefault("_tone_ok", {})
    tts = None
    for base, words in TONE_SETS.items():
        for ti, word in enumerate(words):
            for vkey in VOICES:
                fn = filename(vkey, word)
                if fn in tone_ok:
                    continue
                best = (tone_score(ti, cache[fn], ref[vkey]), None, cache[fn])
                tries = 0
                while not best[0][1] and tries < 8:
                    if tts is None:
                        from zerotts import ZeroTTS
                        tts = ZeroTTS.from_pretrained("zeroweight-ai/ZeroTTS")
                    tries += 1
                    tmp = AUDIO / (fn + ".try.wav")
                    tts.save_audio(tts.synthesize(word + ".", voice=VOICES[vkey]), str(tmp))
                    x, sr = sf.read(str(tmp)); tmp.unlink()
                    if x.ndim > 1: x = x.mean(1)
                    tr = f0_track(x, sr)
                    sc = tone_score(ti, tr, ref[vkey])
                    if sc[0] > best[0][0]:
                        best = (sc, (x, sr), tr)
                if best[1] is not None:
                    x, sr = best[1]
                    buf = io.BytesIO(); sf.write(buf, x, sr, format="MP3")
                    (AUDIO / fn).write_bytes(buf.getvalue())
                    cache[fn] = best[2]
                tone_ok[fn] = bool(best[0][1])
                print(f"  toon {word} ({vkey}): {'ok' if best[0][1] else 'NIET ok'} na {tries} extra pogingen")
    cache_path.write_text(json.dumps(cache), encoding="utf-8")

    manifest = {}
    for t in texts:
        manifest[t] = {}
        for vkey in VOICES:
            fn = filename(vkey, t)
            # halve tonen t.o.v. de stem, x2 als geheel getal (compact); null = geen stem
            p = [None if f is None else round(24 * math.log2(f / ref[vkey])) for f in cache.get(fn, [])]
            manifest[t][vkey] = {"f": fn, "p": p}
            if fn in tone_ok:
                manifest[t][vkey]["ok"] = tone_ok[fn]

    # oude audiobestanden die niet meer gebruikt worden opruimen
    used = {m["f"] for v in manifest.values() for m in v.values()}
    for p in AUDIO.glob("*.mp3"):
        if p.name not in used:
            p.unlink()

    js = "window.LESSONS = " + json.dumps(data["lessons"], ensure_ascii=False, indent=1) + ";\n"
    js += "window.TONES = " + json.dumps({"names": TONE_NAMES, "sets": TONE_SETS}, ensure_ascii=False) + ";\n"
    js += "window.AUDIO = " + json.dumps(manifest, ensure_ascii=False, separators=(",", ":")) + ";\n"
    (APP / "data.js").write_text(js, encoding="utf-8")

    make_icons()
    write_service_worker()
    print("Klaar. Open docs/index.html in je browser.")


def png(size: int, path: Path):
    """App-icoon: rode achtergrond met gele ster, zonder extra libraries."""
    cx = cy = size / 2
    outer, inner = size * 0.36, size * 0.36 * 0.382
    pts = []
    for k in range(10):
        r = outer if k % 2 == 0 else inner
        a = -math.pi / 2 + k * math.pi / 5
        pts.append((cx + r * math.cos(a), cy + size * 0.02 + r * math.sin(a)))

    def inside(x, y):
        c = False
        for i in range(len(pts)):
            (x1, y1), (x2, y2) = pts[i], pts[i - 1]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                c = not c
        return c

    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            s = sum(inside(x + dx, y + dy) for dx in (0.25, 0.75) for dy in (0.25, 0.75)) / 4
            red, gold = (179, 38, 30), (255, 205, 0)
            rows += bytes(round(red[i] * (1 - s) + gold[i] * s) for i in range(3))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
    data += chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b"")
    path.write_bytes(data)


def make_icons():
    for size in (180, 192, 512):
        p = APP / f"icon-{size}.png"
        if not p.exists():
            png(size, p)


def write_service_worker():
    """Offline-cache: alle bestanden van de app. Versie verandert mee met de inhoud."""
    files = ["./", "index.html", "data.js", "manifest.json", "icon-180.png", "icon-192.png", "icon-512.png"]
    files += [f"audio/{p.name}" for p in sorted(AUDIO.glob("*.mp3"))]
    h = hashlib.sha1()
    for f in files[1:]:
        h.update((APP / f).read_bytes())
    sw = (ROOT / "sw.template.js").read_text(encoding="utf-8")
    sw = sw.replace("__VERSION__", h.hexdigest()[:12]).replace("__FILES__", json.dumps(files))
    (APP / "sw.js").write_text(sw, encoding="utf-8")


if __name__ == "__main__":
    main()
