"""Maakt de audio voor alle lessen met edge-tts en schrijft docs/data.js,
de iconen en de offline-cache (sw.js).

Gebruik:  python build.py
Alleen ontbrekende audio wordt gemaakt; bestaande bestanden blijven staan.
"""
import asyncio
import hashlib
import json
import math
import struct
import zlib
from pathlib import Path

import edge_tts

ROOT = Path(__file__).parent
APP = ROOT / "docs"
AUDIO = APP / "audio"

# Noord-Vietnamese (Hanoi) stemmen van Microsoft
VOICES = {"vrouw": "vi-VN-HoaiMyNeural", "man": "vi-VN-NamMinhNeural"}
ROLES = {"anh": {"I": "anh", "you": "em"}, "em": {"I": "em", "you": "anh"}}


def render(text: str, role: str) -> str:
    out = text.replace("{I}", ROLES[role]["I"]).replace("{you}", ROLES[role]["you"])
    return out[:1].upper() + out[1:] if text.startswith("{") else out


def filename(voice: str, text: str) -> str:
    h = hashlib.sha1(f"{voice}|{text}".encode("utf-8")).hexdigest()[:16]
    return f"{voice}-{h}.mp3"


async def make(sem, voice_id, text, path):
    async with sem:
        for attempt in range(4):
            try:
                await edge_tts.Communicate(text, voice_id).save(str(path))
                return
            except Exception as e:  # netwerkfout: opnieuw proberen
                if attempt == 3:
                    print(f"  MISLUKT: {text!r} ({e})")
                await asyncio.sleep(2 * (attempt + 1))


async def main():
    data = json.loads((ROOT / "lessons.json").read_text(encoding="utf-8"))
    AUDIO.mkdir(parents=True, exist_ok=True)

    texts = sorted({render(it["vi"], r) for l in data["lessons"] for it in l["items"] for r in ROLES})
    manifest, jobs = {}, []
    sem = asyncio.Semaphore(6)
    for text in texts:
        manifest[text] = {}
        for vkey, vid in VOICES.items():
            fn = filename(vkey, text)
            manifest[text][vkey] = fn
            p = AUDIO / fn
            if not p.exists() or p.stat().st_size == 0:
                jobs.append(make(sem, vid, text, p))

    print(f"{len(texts)} zinnen/woorden, {len(jobs)} nieuwe audiobestanden te maken...")
    await asyncio.gather(*jobs)

    js = "window.LESSONS = " + json.dumps(data["lessons"], ensure_ascii=False, indent=1) + ";\n"
    js += "window.AUDIO = " + json.dumps(manifest, ensure_ascii=False) + ";\n"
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
    asyncio.run(main())
