"""Controles op mislukte TTS-opnames (gedeeld door build.py en losse scans)."""
import numpy as np


def envelope(x, sr, ms=50):
    hop = int(sr * ms / 1000)
    return np.array([np.sqrt((x[i:i + hop] ** 2).mean()) for i in range(0, len(x), hop)])


def artifact(x, sr, text):
    """Geeft een reden terug als de opname verdacht is, anders None.
    - extra klank na een stilte (los stukje geluid aan het eind)
    - veel te lang voor de tekst
    """
    env = envelope(x, sr)
    if not len(env) or env.max() == 0:
        return "leeg"
    loud = env > 0.12 * env.max()
    idx = np.flatnonzero(loud)
    first, last = idx[0], idx[-1]
    words = len(text.split())
    max_gap = 3 if words <= 2 else 8          # 150 ms voor losse woorden, 400 ms voor zinnen
    gap = 0
    for i in range(first, last + 1):
        if loud[i]:
            if gap >= max_gap:
                return f"extra klank na {gap * 50} ms stilte"
            gap = 0
        else:
            gap += 1
    dur = (last - first + 1) * 0.05
    syll = max(1, words)
    if dur > 0.45 * syll + 0.6:
        return f"te lang ({dur:.1f}s voor {syll} lettergrepen)"
    return None
