"""Bouwt een luister- en vergelijkingspagina (index.html + a/) van alle teststemmen."""
import json, shutil, sys, unicodedata
from pathlib import Path

SCR = Path(sys.argv[1]); OUT = Path(sys.argv[2])
(OUT / "a").mkdir(parents=True, exist_ok=True)
TONES = ["ma", "mà", "má", "mả", "mã", "mạ"]
PHRASES = ["Anh yêu em.", "Em ăn cơm chưa?", "Cháu chào hai bác ạ.", "Anh nhớ em.", "Cảm ơn em nhiều."]

# beoordeling uit de toonmeting (tools/measure_tones.py)
VERDICT = {
    "ZeroTTS · quangminh": ("goed", "man"), "VieNeu · Mai Anh": ("goed", "vrouw"),
    "VieNeu · Minh Đức": ("goed", "man"), "ZeroTTS · huuduc": ("goed", "man"),
    "VieNeu · Thiện Minh": ("goed", "man"), "ZeroTTS · tiendat": ("goed", "man"),
    "ZeroTTS · baotrang": ("redelijk", "vrouw"), "VieNeu · Quỳnh Anh": ("redelijk", "vrouw"),
    "VieNeu · Hải Đăng": ("redelijk", "man"), "VieNeu · Đoan Trang": ("redelijk", "vrouw"),
    "ZeroTTS · maichi": ("redelijk", "vrouw"), "VieNeu · Ngọc Huyền": ("zwak", "vrouw"),
    "VieNeu · Ngọc Linh": ("zwak", "vrouw"), "VieNeu · Phạm Tuyên": ("zwak", "man"),
    "ZeroTTS · hamy": ("zwak", "vrouw"), "ZeroTTS · giahuy": ("zwak (klinkt Zuidelijk)", "man"),
    "ZeroTTS · kimoanh": ("zwak (klinkt Zuidelijk)", "vrouw"),
    "Microsoft · Hoài My (nu in de app)": ("zwak", "vrouw"), "Microsoft · Nam Minh (nu in de app)": ("zwak", "man"),
}
ORDER = list(VERDICT)

n = 0
def add(src):
    global n
    n += 1
    ext = src.suffix
    dst = f"a/{n:03d}{ext}"
    shutil.copy(src, OUT / dst)
    return dst

voices = {}
man = json.load(open(SCR / "compare" / "manifest.json", encoding="utf-8"))
for v, files in man.items():
    voices[v] = {t: add(SCR / "compare" / f) for t, f in files.items()}
edge = json.load(open(SCR / "edge" / "manifest.json", encoding="utf-8"))
for v, files in edge.items():
    label = v.replace("Edge ·", "Microsoft ·") + " (nu in de app)"
    voices[label] = {}
    for t, f in files.items():
        key = t if t in TONES else next((p for p in PHRASES if p.rstrip(".?") == t.rstrip(".?")), t)
        voices[label][key] = add(SCR / "edge" / f)

human = {}
for t, spk in [("mà", "Jessica Nguyen (Pamputt)"), ("má", "Jessica Nguyen (Pamputt)"), ("mạ", "Jessica Nguyen (Pamputt)"), ("mã", "Penn Zero MSSJ")]:
    p = SCR / "ll_audio" / f"LL-Q9199 (vie)-{spk}-{t}.wav"
    if p.exists():
        human[t] = add(p)

data = [{"name": v, "verdict": VERDICT.get(v, ("?", ""))[0], "sex": VERDICT.get(v, ("", "?"))[1], "files": voices[v]}
        for v in ORDER if v in voices]
page = (Path(__file__).parent / "compare_template.html").read_text(encoding="utf-8")
page = page.replace("__DATA__", json.dumps({"voices": data, "human": human, "tones": TONES, "phrases": PHRASES}, ensure_ascii=False))
(OUT / "index.html").write_text(page, encoding="utf-8")
print(n, "audiobestanden,", len(data), "stemmen")
