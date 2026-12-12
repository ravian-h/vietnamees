// Gegenereerd door build.py: niet direct aanpassen (pas sw.template.js aan).
const VERSION = "__VERSION__";
const FILES = __FILES__;
const CACHE = "vn-" + VERSION;

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(FILES)).then(() => self.skipWaiting()));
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
