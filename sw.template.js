// Gegenereerd door build.py: niet direct aanpassen (pas sw.template.js aan).
const VERSION = "__VERSION__";
const FILES = __FILES__;
const CACHE = "vn-" + VERSION;

// Nieuwe versie klaarzetten. Audio-bestanden hebben een hash in de naam en veranderen
// dus nooit: die nemen we over uit de oude cache. Alleen wat nieuw is, wordt gedownload.
// Eén mislukt audiobestand breekt de update niet af (dat haalt de app later gewoon online).
self.addEventListener("install", e => {
  e.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    const old = (await caches.keys()).filter(k => k.startsWith("vn-") && k !== CACHE);
    const oldCaches = await Promise.all(old.map(k => caches.open(k)));
    const core = FILES.filter(f => !f.startsWith("audio/"));
    const audio = FILES.filter(f => f.startsWith("audio/"));
    // kern (index.html, data.js, ...) altijd vers ophalen, langs de browsercache heen
    await Promise.all(core.map(async f => {
      const r = await fetch(f, { cache: "reload" });
      if (!r.ok) throw new Error(f + " " + r.status);
      await cache.put(f, r);
    }));
    let i = 0;
    const worker = async () => {
      while (i < audio.length) {
        const f = audio[i++];
        if (await cache.match(f)) continue;
        let hit = null;
        for (const c of oldCaches) { hit = await c.match(f); if (hit) break; }
        try { await cache.put(f, hit || await fetch(f)); } catch (err) { /* later online */ }
      }
    };
    await Promise.all(Array.from({ length: 6 }, worker));
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", e => {
  e.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k.startsWith("vn-") && k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

// Eerst uit de cache (snel en offline). iOS vraagt audio op in stukjes ('Range'),
// dus die stukjes knippen we zelf uit het bestand in de cache.
self.addEventListener("fetch", e => {
  if (e.request.method !== "GET") return;
  const range = e.request.headers.get("range");
  e.respondWith(
    caches.match(e.request, { ignoreSearch: true }).then(async hit => {
      if (!hit) return fetch(e.request);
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
    })
  );
});
