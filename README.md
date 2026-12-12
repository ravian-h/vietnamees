# Học tiếng Việt: Vietnamees leren (Noord / Hà Nội)

**Gebruiken:** open `docs/index.html` in je browser (dubbelklikken werkt), of open de online versie (GitHub Pages).
Zet de online versie op je iPhone via Safari → Deel → "Zet op beginscherm". Daarna werkt hij ook offline.

**Mappen**
- `lessons.json`: alle lessen, zinnen en grammaticatips (`tips`: komen vlak vóór zin `before`, met een mini-vraag `q`)
- `words.json`: woordenboek met betekenis per woord en woordgroep (voor tikken op een woord en de regel 'woord voor woord')
- Lesopbouw: elke les in `lessons.json` draait om één regel (de tip), in volgorde (les 0 t/m 10). Een tip kan voorbeelden in gekleurde vakjes hebben (`[vi, nl, "wie doet wat"]`, één label per woord), een `pattern` (patroon-oefening) en de les een `dialog` (mini-gesprek). build.py controleert of het aantal vakjes klopt. Het scherm Grammatica toont alle tips per les.
- `build.py`: deelt zinnen op in woorden, maakt de audio met ZeroTTS (ook per los woord), de iconen, `docs/data.js` en de offline-cache `docs/sw.js`
- `docs/`: de app zelf, inclusief `audio/`. GitHub Pages publiceert deze map.

**Woorden toevoegen**
1. Voeg ze toe in `lessons.json`. `{I}` = jij (anh/em), `{you}` = de ander (je partner). Nieuwe woorden ook in `words.json`:
   build.py stopt en noemt ze als ze ontbreken.
2. Draai `.venv-tts\Scripts\python.exe build.py`. Alleen nieuwe audio wordt gemaakt, lokaal met ZeroTTS
   (stemmen Bảo Trang, Hữu Đức, Quang Minh; MIT-licentie). Voor de toontrainer worden per toonwoord
   meerdere pogingen gemaakt en wordt de opname gekozen waarvan het toonlijntje het best bij de toon past.
3. Commit en push. Een minuut later is de site bijgewerkt en de app op je telefoon werkt zich vanzelf bij.

Je voortgang wordt in de browser opgeslagen (localStorage), dus per apparaat.
