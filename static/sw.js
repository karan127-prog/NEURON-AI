const CACHE_NAME = "neuron-ai-shell-v7";
const PRECACHE = [
  "/",
  "/static/styles.css?v=28",
  "/static/app.js?v=30",
  "/static/manifest.json",
  "/static/icon.svg",
  "/static/icon-192.png",
  "/static/icon-512.png",
];

self.addEventListener("install", (e) => {
  // Pre-cache full app shell so launching on phone is instant (<30ms) with no blank screen or long loading line!
  e.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(PRECACHE).catch(() => {}))
  );
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("message", (e) => {
  if (e.data && e.data.type === "SKIP_WAITING") {
    self.skipWaiting();
  }
});

self.addEventListener("fetch", (e) => {
  const url = e.request.url;
  // Never cache API, auth, privacy, or assetlinks requests
  if (
    e.request.method !== "GET" ||
    !url.startsWith(self.location.origin) ||
    url.includes("/api/") ||
    url.includes("/.well-known/") ||
    url.includes("/privacy")
  ) {
    return;
  }

  // Instant Cache-First for app shell & static assets (eliminates blank screen + Chrome loading line!)
  e.respondWith(
    caches.match(e.request, { ignoreSearch: false }).then((cached) => {
      if (cached) return cached;
      return fetch(e.request).then((res) => {
        if (res && res.status === 200) {
          const copy = res.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(e.request, copy)).catch(() => {});
        }
        return res;
      });
    })
  );
});
