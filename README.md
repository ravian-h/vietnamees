# Học tiếng Việt: Vietnamees leren (Noord / Hà Nội)

**Gebruiken:** open `docs/index.html` in je browser (dubbelklikken werkt), of open de online versie (GitHub Pages).
Zet de online versie op je iPhone via Safari → Deel → "Zet op beginscherm". Daarna werkt hij ook offline.

**Mappen**
- `lessons.json`: alle lessen, woorden en zinnen (dit pas je aan)
- `build.py`: maakt de audio met edge-tts, de iconen, `docs/data.js` en de offline-cache `docs/sw.js`
- `docs/`: de app zelf, inclusief `audio/`. GitHub Pages publiceert deze map.

**Woorden toevoegen**
1. Voeg ze toe in `lessons.json`. `{I}` = jij (anh/em), `{you}` = je vriendin.
2. Draai `.venv-tts\Scripts\python.exe build.py`. Alleen nieuwe audio wordt gemaakt, lokaal met ZeroTTS
   (stemmen Bảo Trang, Hữu Đức, Quang Minh; MIT-licentie). Voor de toontrainer worden per toonwoord
   meerdere pogingen gemaakt en wordt de opname gekozen waarvan het toonlijntje het best bij de toon past.
3. Commit en push. Een minuut later is de site bijgewerkt en de app op je telefoon werkt zich vanzelf bij.

Je voortgang wordt in de browser opgeslagen (localStorage), dus per apparaat.
