// Gegenereerd door build.py: niet direct aanpassen (pas sw.template.js aan).
const VERSION = "__VERSION__";
const FILES = __FILES__;
const CACHE = "vn-" + VERSION;   // kern: index.html, data.js, iconen (klein, per versie)
const AUDIO = "vn-audio";        // audio: blijft bewaard over versies heen (hash in de naam)
const CORE = FILES.filter(f => !f.startsWith("audio/"));
const SOUNDS = FILES.filter(f => f.startsWith("audio/"));

// Installeren = alleen de paar kernbestanden ophalen. Dat duurt een paar seconden,
// dus een update lukt ook als de app maar even open is. Audio komt daarna, op de achtergrond.
self.addEventListener("install", e => {
  e.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    await Promise.all(CORE.map(async f => {
      const r = await fetch(f, { cache: "reload" });
      if (!r.ok) throw new Error(f + " " + r.status);
      await cache.put(f, r);
    }));
    await self.skipWaiting();
  })());
});

// Oude kern-caches blijven nog even staan: daar zit audio in die we eerst overnemen.
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));

// Audio aanvullen op de achtergrond (de app vraagt hierom bij het openen).
// Wordt dit onderbroken, dan gaat het de volgende keer gewoon verder.
let filling = null;
async function fill() {
  const audio = await caches.open(AUDIO);
  const old = (await caches.keys()).filter(k => k.startsWith("vn-") && k !== CACHE && k !== AUDIO);
  const oldCaches = await Promise.all(old.map(k => caches.open(k)));
  const have = new Set((await audio.keys()).map(r => new URL(r.url).pathname.split("/").pop()));
  const todo = SOUNDS.filter(f => !have.has(f.split("/").pop()));
  let i = 0, failed = 0;
  const worker = async () => {
    while (i < todo.length) {
      const f = todo[i++];
      try {
        let hit = null;
        for (const c of oldCaches) { hit = await c.match(f); if (hit) break; }
        if (!hit) { hit = await fetch(f); if (!hit.ok) throw 0; }
        await audio.put(f, hit);
      } catch { failed++; }
    }
  };
  await Promise.all(Array.from({ length: 6 }, worker));
  // alles binnen: oude versies opruimen
  if (!failed) await Promise.all(old.map(k => caches.delete(k)));
}

self.addEventListener("message", e => {
  if (e.data === "fill") {
    filling = filling || fill().finally(() => { filling = null; });
    e.waitUntil(filling);
  } else if (e.data === "version" && e.ports[0]) {
    e.ports[0].postMessage(VERSION);
  }
});

// Eerst uit de cache (snel en offline). Audio die nog niet in de cache zit: online halen
// en meteen bewaren. iOS vraagt audio op in stukjes ('Range'): die knippen we zelf.
self.addEventListener("fetch", e => {
  if (e.request.method !== "GET") return;
  const range = e.request.headers.get("range");
  e.respondWith((async () => {
    let hit = await caches.match(e.request, { ignoreSearch: true });
    if (!hit) {
      const path = new URL(e.request.url).pathname;
      if (!path.includes("/audio/")) return fetch(e.request);
      const r = await fetch(path);
      if (!r.ok) return r;
      await (await caches.open(AUDIO)).put(path, r.clone());
      hit = r;
    }
    if (!range) return hit;
    const buf = await hit.arrayBuffer();
    const [, a, b] = /bytes=(\d*)-(\d*)/.exec(range) || [];
    const start = a ? +a : Math.max(0, buf.byteLength - +b);
    const end = a && b ? Math.min(+b, buf.byteLength - 1) : buf.byteLength - 1;
    return new Response(buf.slice(start, end + 1), {
      status: 206,
      headers: {
        "Content-Type": hit.headers.get("Content-Type") || "audio/mpeg",
        "Content-Range": `bytes ${start}-${end}/${buf.byteLength}`,
        "Content-Length": String(end - start + 1),
        "Accept-Ranges": "bytes"
      }
    });
  })());
});
