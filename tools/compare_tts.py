"""Maakt testaudio met VieNeu-TTS en ZeroTTS voor een vergelijking van tonen.

Gebruik: .venv-tts\\Scripts\\python.exe tools\\compare_tts.py <uitvoermap>
"""
import json, sys, time
from pathlib import Path

OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
TONES = ["ma", "mà", "má", "mả", "mã", "mạ"]
PHRASES = ["Anh yêu em.", "Em ăn cơm chưa?", "Cháu chào hai bác ạ.", "Anh nhớ em.", "Cảm ơn em nhiều."]
manifest = {}

def safe(s):
    return "".join(c if c.isalnum() else "_" for c in s)

# ---- VieNeu-TTS ----
from vieneu import Vieneu
t0 = time.time()
vn = Vieneu()
print("VieNeu geladen in", round(time.time() - t0), "s")
voices = dict((label, vid) for label, vid in vn.list_preset_voices())
print("VieNeu-stemmen:", list(voices))
NORTH = ["Mai Anh", "Ngọc Huyền", "Quỳnh Anh", "Đoan Trang", "Ngọc Linh", "Hải Đăng", "Thiện Minh", "Minh Đức", "Phạm Tuyên"]
for name in NORTH:
    vid = next((v for l, v in voices.items() if name in l), None)
    if not vid:
        print("  niet gevonden:", name); continue
    for i, text in enumerate(TONES + PHRASES):
        tts_text = text + "." if text in TONES else text
        a = vn.infer(tts_text, voice=vid)
        f = OUT / f"vieneu-{safe(name)}-{i}.wav"
        vn.save(a, str(f))
        manifest.setdefault(f"VieNeu · {name}", {})[text] = f.name
    print("  klaar:", name)

# ---- ZeroTTS ----
try:
    from zerotts import ZeroTTS
    zt = ZeroTTS()
    zv = zt.list_voices()
    print("ZeroTTS-stemmen:", zv)
    import soundfile as sf
    for name in zv:
        for i, text in enumerate(TONES + PHRASES):
            tts_text = text + "." if text in TONES else text
            audio = zt.synthesize(tts_text, voice=name)
            f = OUT / f"zerotts-{safe(name)}-{i}.wav"
            sr = getattr(zt, "sample_rate", 24000)
            sf.write(str(f), getattr(audio, "audio", audio), sr)
            manifest.setdefault(f"ZeroTTS · {name}", {})[text] = f.name
        print("  klaar:", name)
except Exception as e:
    print("ZeroTTS FOUT:", repr(e))

json.dump(manifest, open(OUT / "manifest.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("Klaar:", len(manifest), "stemmen")
