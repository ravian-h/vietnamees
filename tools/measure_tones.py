"""Meet het toonhoogteverloop (F0) van de zes tonen per stem en geeft een score.

Verwachte vormen (Hà Nội), grofweg:
  ma  ngang : vlak, middel
  mà  huyền : laag, rustig dalend
  má  sắc   : stijgend, eindigt hoog
  mả  hỏi   : dalend (laag), soms licht terug omhoog
  mã  ngã   : stijgend met breuk/glottalisatie halverwege, eindigt hoog
  mạ  nặng  : kort, laag, dalend, afgekapt (vaak kraak/stilte aan het eind)
"""
import json, sys
from pathlib import Path
import numpy as np
import soundfile as sf

def f0_track(path):
    d, sr = sf.read(str(path), always_2d=True)
    d = d.mean(1); d = d / (np.abs(d).max() or 1)
    win, hop = int(sr * .04), int(sr * .01)
    f, voiced = [], []
    for s in range(0, len(d) - win, hop):
        x = d[s:s + win]
        if np.sqrt((x ** 2).mean()) < 0.04:
            continue
        x = x - x.mean()
        ac = np.correlate(x, x, "full")[win - 1:]
        lo, hi = sr // 400, sr // 70
        lag = lo + int(np.argmax(ac[lo:hi]))
        c = ac[lag] / (ac[0] or 1)
        f.append(sr / lag if c > .5 else np.nan)
    f = np.array(f)
    return f

def describe(f):
    v = f[~np.isnan(f)]
    if len(v) < 4: return None
    med = np.median(v)
    st = 12 * np.log2(v / med)  # halve tonen t.o.v. mediaan
    n = len(st); a, b, c = st[: n // 3].mean(), st[n // 3: 2 * n // 3].mean(), st[2 * n // 3:].mean()
    gaps = np.isnan(f).sum() / len(f)
    r = lambda x: round(float(x), 1)
    return dict(start=r(a), mid=r(b), end=r(c), slope=r(c - a), min=r(st.min()),
                dur=r(len(f) * .01 * 10) / 10, gaps=round(float(gaps), 2), hz=round(float(med)))

folder = Path(sys.argv[1])
man = json.load(open(folder / "manifest.json", encoding="utf-8"))
TONES = ["ma", "mà", "má", "mả", "mã", "mạ"]
for voice, files in man.items():
    print("==", voice)
    rows = {}
    for t in TONES:
        if t not in files: continue
        dsc = describe(f0_track(folder / files[t]))
        rows[t] = dsc
        print(f"   {t:3s} {dsc}")
    # eenvoudige checks: onderscheidt de stem de lastige paren?
    try:
        hoi, nga, nang, huyen = rows["mả"], rows["mã"], rows["mạ"], rows["mà"]
        print(f"   -> ngã eindigt {nga['end'] - hoi['end']:+.1f} halve tonen t.o.v. hỏi (verwacht duidelijk hoger)")
        print(f"   -> nặng duur {nang['dur']:.2f}s vs huyền {huyen['dur']:.2f}s, gaps nặng {nang['gaps']} (verwacht korter/afgekapt)")
    except Exception:
        pass
