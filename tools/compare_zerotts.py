"""Testaudio met ZeroTTS (vult manifest.json aan in de opgegeven map)."""
import json, sys
from pathlib import Path
from zerotts import ZeroTTS

OUT = Path(sys.argv[1])
TONES = ["ma", "mà", "má", "mả", "mã", "mạ"]
PHRASES = ["Anh yêu em.", "Em ăn cơm chưa?", "Cháu chào hai bác ạ.", "Anh nhớ em.", "Cảm ơn em nhiều."]
man = json.load(open(OUT / "manifest.json", encoding="utf-8"))
tts = ZeroTTS.from_pretrained("zeroweight-ai/ZeroTTS")
voices = tts.list_voices()
print("ZeroTTS-stemmen:", voices)
for v in voices:
    for i, text in enumerate(TONES + PHRASES):
        audio = tts.synthesize(text + "." if text in TONES else text, voice=v)
        f = OUT / f"zerotts-{v}-{i}.wav"
        tts.save_audio(audio, str(f))
        man.setdefault(f"ZeroTTS · {v}", {})[text] = f.name
    print("  klaar:", v)
json.dump(man, open(OUT / "manifest.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
