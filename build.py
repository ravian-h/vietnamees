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
# Klankentrainer: groepjes beginklanken die op elkaar lijken. Zelfde klinker en toon, alleen de
# beginklank verschilt. (Klanken die in Hà Nội gelijk klinken, zoals d/gi/r, s/x en ch/tr, staan er niet in.)
_F = ["a", "à", "o", "ò", "ô", "i", "ì", "ờ"]
SOUND_SETS = [
    {"id": "bmn", "name": "b · m · n", "letters": ["b", "m", "n"], "frames": _F},
    {"id": "nl", "name": "n · l", "letters": ["n", "l"], "frames": _F},
    {"id": "tth", "name": "t · th", "letters": ["t", "th"], "frames": ["a", "à", "o", "ô", "i", "ờ"]},
    {"id": "tdd", "name": "t · đ", "letters": ["t", "đ"], "frames": ["a", "à", "o", "ô", "i", "ờ"]},
    {"id": "hkh", "name": "h · kh", "letters": ["h", "kh"], "frames": ["a", "à", "o", "ô", "i", "ờ"]},
    {"id": "ngnh", "name": "ng · nh", "letters": ["ng", "nh"], "frames": ["a", "à", "o", "ô", "ờ"]},
]
SOUND_WORDS = sorted({l + f for g in SOUND_SETS for l in g["letters"] for f in g["frames"]})

TONE_SETS = {
    "ma": ["ma", "mà", "má", "mả", "mã", "mạ"],
    "ba": ["ba", "bà", "bá", "bả", "bã", "bạ"],
    "la": ["la", "là", "lá", "lả", "lã", "lạ"],
    "me": ["me", "mè", "mé", "mẻ", "mẽ", "mẹ"],
}


def render(text: str, role: str) -> str:
    out = text.replace("{I}", ROLES[role]["I"]).replace("{you}", ROLES[role]["you"])
    return out[:1].upper() + out[1:] if text.startswith("{") else out


TONE_MARKS = {"̀": 1, "́": 2, "̉": 3, "̃": 4, "̣": 5}


def tone_of(syllable: str) -> int:
    """Toon van een lettergreep uit het toonteken (0 = ngang)."""
    import unicodedata
    for ch in unicodedata.normalize("NFD", syllable):
        if ch in TONE_MARKS:
            return TONE_MARKS[ch]
    return 0


SPECIAL = ("{I}", "{you}", "...", "…")


def tokenize(text: str, lower: dict, missing: set) -> list:
    """Deel een zin op in woorden en vaste woordgroepen uit het woordenboek.
    Geeft [{w: zoals in de zin, k: sleutel in het woordenboek (of {I}/{you}), p: leestekens erna}]."""
    import re
    parts = re.findall(r"\{I\}|\{you\}|\.\.\.|…|[.,?!]|[^\s.,?!…]+", text)
    toks, i = [], 0
    while i < len(parts):
        p = parts[i]
        if p in ("{I}", "{you}"):
            toks.append({"w": p, "k": p}); i += 1; continue
        if p in ("...", "…"):
            toks.append({"w": "...", "k": None}); i += 1; continue
        if p in ".,?!":
            if toks: toks[-1]["p"] = toks[-1].get("p", "") + p
            i += 1; continue
        for n in range(4, 0, -1):  # langste woordgroep eerst
            seg = parts[i:i + n]
            if len(seg) < n or any(s in SPECIAL or s in ".,?!" for s in seg):
                continue
            key = lower.get(" ".join(seg).lower())
            if key:
                toks.append({"w": " ".join(seg), "k": key}); i += n; break
        else:
            missing.add(p); toks.append({"w": p, "k": None}); i += 1
    return toks


def filename(voice: str, text: str) -> str:
    h = hashlib.sha1(f"zt|{voice}|{text}".encode("utf-8")).hexdigest()[:16]
    return f"{voice}-{h}.mp3"


def f0_track(x, sr):
    """Toonhoogte (Hz) per 20 ms, None waar geen stem klinkt."""
    x = x / (np.abs(x).max() or 1)
    win, hop = int(sr * .04), int(sr * .02)
    out, rms = [], []
    for s in range(0, len(x) - win, hop):
        w = x[s:s + win]
        r = float(np.sqrt((w ** 2).mean())); rms.append(r)
        if r < 0.04:
            out.append(None); continue
        w = w - w.mean()
        ac = np.correlate(w, w, "full")[win - 1:]
        lo, hi = sr // 400, sr // 70
        lag = lo + int(np.argmax(ac[lo:hi]))
        out.append(sr / lag if ac[lag] / (ac[0] or 1) > .5 else None)
    # zacht aan- en uitklinken weg: dat is geen toon, maar de stem die wegsterft
    top = max(rms) if rms else 0
    while out and (out[-1] is None or rms[len(out) - 1] < 0.3 * top): out.pop()
    k = 0
    while k < len(out) and (out[k] is None or rms[k] < 0.15 * top): k += 1
    out = out[k:]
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


CACHE_VERSION = 2  # ophogen als f0_track verandert: dan worden alle lijntjes opnieuw gemeten

_tts = None
def tts():
    global _tts
    if _tts is None:
        from zerotts import ZeroTTS
        _tts = ZeroTTS.from_pretrained("zeroweight-ai/ZeroTTS")
    return _tts


# (stem, woord) -> (stem, woord) waarvan de opname gebruikt wordt. Gevonden door klinkers te meten.
BAD_AUDIO = {
    ("man2", "to"): ("man", "to"),      # klonk als 'tư/tu' in plaats van een open o
    ("vrouw", "có"): ("vrouw", "Có"),   # klonk als 'ta/ké'; dezelfde stem zegt 'Có' wel goed
}


def synth(vkey, text, tries=6):
    """Maak een opname; probeer opnieuw als er een los klankje of iets raars in zit."""
    from audio_check import artifact
    say = text if text[-1] in ".?!" else text + "."
    for i in range(tries):
        tmp = AUDIO / f"_tmp_{vkey}.wav"
        tts().save_audio(tts().synthesize(say, voice=VOICES[vkey]), str(tmp))
        x, sr = sf.read(str(tmp)); tmp.unlink()
        if x.ndim > 1: x = x.mean(1)
        why = artifact(x, sr, text)
        if not why:
            return x, sr
        print(f"  opnieuw: {text} ({vkey}): {why}")
    return x, sr


def save_mp3(fn, x, sr):
    buf = io.BytesIO(); sf.write(buf, x, sr, format="MP3")
    (AUDIO / fn).write_bytes(buf.getvalue())


def main():
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    from audio_check import artifact

    data = json.loads((ROOT / "lessons.json").read_text(encoding="utf-8"))
    AUDIO.mkdir(parents=True, exist_ok=True)
    cache_path = ROOT / "pitch_cache.json"
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}

    words = json.loads((ROOT / "words.json").read_text(encoding="utf-8"))["words"]
    lower = {k.lower(): k for k in words}
    missing = set()
    for l in data["lessons"]:
        for it in l["items"]:
            it["tok"] = tokenize(it["vi"], lower, missing)
    # regels (tips): voorbeelden in vakjes, patronen en het mini-gesprek per les
    extra_texts = []
    bad_slots = []
    def slotted(vi, slots=""):
        tok = tokenize(vi, lower, missing)
        if slots and len(slots.split()) != len(tok):
            bad_slots.append(f"{vi!r}: {len(tok)} woorden, {len(slots.split())} vakjes")
        extra_texts.append(vi)
        return tok
    for l in data["lessons"]:
        for tip in l.get("tips", []):
            tip["ex"] = [[e[0], e[1], e[2] if len(e) > 2 else "", slotted(e[0], e[2] if len(e) > 2 else "")] for e in tip.get("ex", [])]
            for v in tip.get("pattern", {}).get("vars", []):
                v["tok"] = slotted(v["vi"], v["s"])
        for line in l.get("dialog", []):
            # de ander: ['a', zin, nl]; jij: ['me', [goed, fout, fout], nl] → alleen het goede antwoord krijgt audio
            line.append(slotted(line[1] if line[0] == "a" else line[1][0]))
    if missing:
        raise SystemExit("Deze woorden staan nog niet in words.json: " + ", ".join(sorted(missing)))
    if bad_slots:
        raise SystemExit("Aantal vakjes klopt niet in lessons.json:\n  " + "\n  ".join(bad_slots))

    texts = {render(it["vi"], r) for l in data["lessons"] for it in l["items"] for r in ROLES}
    texts |= {render(t, r) for t in extra_texts for r in ROLES}
    texts |= set(words)  # elk los woord krijgt eigen audio
    tone_words = {t for s in TONE_SETS.values() for t in s}
    texts |= tone_words
    texts |= set(SOUND_WORDS)
    texts = sorted(texts)

    # referentietoonhoogte per stem uit wat er al gemeten is (voor de toonkeuze van losse woorden)
    ref0 = {}
    for vkey in VOICES:
        vals = [f for k, tr in cache.items() if k.startswith(vkey + "-") and isinstance(tr, list) for f in tr if f]
        ref0[vkey] = float(np.median(vals)) if vals else None

    todo = [(v, t) for v in VOICES for t in texts if not (AUDIO / filename(v, t)).exists() or filename(v, t) not in cache]
    print(f"{len(texts)} zinnen/woorden, {len(todo)} nieuwe audiobestanden te maken...")
    for n, (vkey, text) in enumerate(todo, 1):
        fn = filename(vkey, text)
        x, sr = synth(vkey, text)
        tr = f0_track(x, sr)
        # losse lettergreep: kies uit een paar opnames degene waarvan de toon klopt
        if " " not in text and text not in tone_words and ref0[vkey]:
            ti = tone_of(text)
            sc, tries = tone_score(ti, tr, ref0[vkey]), 0
            while not sc[1] and tries < 3:
                tries += 1
                x2, sr2 = synth(vkey, text)
                tr2 = f0_track(x2, sr2)
                sc2 = tone_score(ti, tr2, ref0[vkey])
                if sc2[0] > sc[0]:
                    x, sr, tr, sc = x2, sr2, tr2, sc2
        save_mp3(fn, x, sr)
        cache[fn] = tr
        cache.setdefault("_checked", []).append(fn)
        if n % 25 == 0:
            print(f"  {n}/{len(todo)}", flush=True)
            cache_path.write_text(json.dumps(cache), encoding="utf-8")  # tussentijds bewaren
    if todo:
        cache_path.write_text(json.dumps(cache), encoding="utf-8")

    # Bestaande opnames controleren op losse klankjes (eenmalig per bestand) en
    # lijntjes opnieuw meten als de meetmethode veranderd is.
    remeasure = cache.get("_ver") != CACHE_VERSION
    checked = set(cache.get("_checked", []))
    tone_words = {t for s in TONE_SETS.values() for t in s}
    for vkey in VOICES:
        for t in texts:
            fn = filename(vkey, t)
            if fn in checked and not remeasure:
                continue
            x, sr = sf.read(str(AUDIO / fn))
            if x.ndim > 1: x = x.mean(1)
            if fn not in checked and artifact(x, sr, t):
                print(f"  fout gevonden in {t} ({vkey}): {artifact(x, sr, t)}")
                x, sr = synth(vkey, t)
                save_mp3(fn, x, sr)
                cache.get("_tone_ok", {}).pop(fn, None)   # toon opnieuw beoordelen
            cache[fn] = f0_track(x, sr)
            checked.add(fn)
    if remeasure:
        cache["_tone_ok"] = {}
    cache["_checked"], cache["_ver"] = sorted(checked), CACHE_VERSION
    cache_path.write_text(json.dumps(cache), encoding="utf-8")

    # referentietoonhoogte per stem = mediaan van alle stemhebbende frames
    ref = {}
    for vkey in VOICES:
        vals = [f for t in texts for f in cache.get(filename(vkey, t), []) if f]
        ref[vkey] = float(np.median(vals)) if vals else 150.0

    # Toontrainer: per toonwoord de beste van meerdere pogingen houden
    tone_ok = cache.setdefault("_tone_ok", {})
    for base, tset in TONE_SETS.items():
        for ti, word in enumerate(tset):
            for vkey in VOICES:
                fn = filename(vkey, word)
                if fn in tone_ok:
                    continue
                best = (tone_score(ti, cache[fn], ref[vkey]), None, cache[fn])
                tries = 0
                while not best[0][1] and tries < 8:
                    tries += 1
                    x, sr = synth(vkey, word)
                    tr = f0_track(x, sr)
                    sc = (-99, False) if artifact(x, sr, word) else tone_score(ti, tr, ref[vkey])
                    if sc[0] > best[0][0]:
                        best = (sc, (x, sr), tr)
                if best[1] is not None:
                    save_mp3(fn, *best[1])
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
            elif " " not in t.strip():
                # losse lettergreep: klopt de toon van deze opname? (voor de oefening 'toon kiezen')
                manifest[t][vkey]["ok"] = bool(tone_score(tone_of(t), cache.get(fn, []), ref[vkey])[1])

    # opnames die fout klinken (gemeten of gehoord): gebruik die van een andere stem
    for (vkey, t), (ov, ot) in BAD_AUDIO.items():
        if t in manifest and ov in manifest.get(ot, {}):
            manifest[t][vkey] = dict(manifest[ot][ov])

    # oude audiobestanden die niet meer gebruikt worden opruimen
    used = {m["f"] for v in manifest.values() for m in v.values()}
    for p in AUDIO.glob("*.mp3"):
        if p.name not in used:
            p.unlink()

    js = "window.LESSONS = " + json.dumps(data["lessons"], ensure_ascii=False, indent=1) + ";\n"
    js += "window.CHAPTERS = " + json.dumps(data.get("chapters", []), ensure_ascii=False) + ";\n"
    js += "window.WORDS = " + json.dumps(words, ensure_ascii=False, separators=(",", ":")) + ";\n"
    js += "window.TONES = " + json.dumps({"names": TONE_NAMES, "sets": TONE_SETS}, ensure_ascii=False) + ";\n"
    js += "window.SOUNDS = " + json.dumps(SOUND_SETS, ensure_ascii=False) + ";\n"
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
