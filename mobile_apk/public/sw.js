const CACHE_NAME = "gro-nr1-pwa-shell-v2";
const SHELL_URLS = [
  "./",
  "./index.html",
  "./manifest.webmanifest",
  "./icon-192.png",
  "./icon-512.png",
  "./apple-touch-icon.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then(async (cache) => {
      await cache.addAll(SHELL_URLS);
      // Precacheia automaticamente os arquivos JS/CSS do bundle citados no index.html
      try {
        const res = await fetch("./index.html", { cache: "no-store" });
        const html = await res.text();
        const matches = [...html.matchAll(/(?:src|href)=["'](\.\/assets\/[^"']+)["']/g)].map((m) => m[1]);
        if (matches.length) {
          await cache.addAll([...new Set(matches)]);
        }
      } catch (_) {
        // Segue mesmo se algum asset ja estiver em cache
      }
    }).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);

  // Nunca cacheia chamadas de sincronizacao (API local ou Supabase)
  if (url.pathname.includes("/api/sync/") || url.hostname.endsWith(".supabase.co")) return;
  // Somente mesma origem
  if (url.origin !== self.location.origin) return;

  // Navegacao offline cai sempre no index.html em cache
  if (req.mode === "navigate") {
    event.respondWith(
      fetch(req)
        .then((resp) => {
          if (resp && resp.status === 200) {
            const copy = resp.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put("./index.html", copy));
          }
          return resp;
        })
        .catch(() => caches.match("./index.html"))
    );
    return;
  }

  event.respondWith(
    caches.match(req).then((cached) => {
      const networkFetch = fetch(req)
        .then((resp) => {
          if (resp && resp.status === 200 && resp.type === "basic") {
            const copy = resp.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, copy));
          }
          return resp;
        })
        .catch(() => cached);
      return cached || networkFetch;
    })
  );
});
