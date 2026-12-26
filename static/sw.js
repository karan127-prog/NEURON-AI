const CACHE_NAME = "neuron-ai-shell-v36";
const PRECACHE = [
  "/static/styles.css?v=56",
  "/static/app.js?v=58",
  "/static/manifest.json?v=47",
  "/static/icon.svg?v=47",
  "/static/icon-192.png?v=47",
  "/static/icon-512.png?v=47",
];

self.addEventListener("install", (e) => {
  // Precache new assets quietly WITHOUT activating or touching the user's current version cache!
  e.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(PRECACHE).catch(() => {}))
  );
});

self.addEventListener("activate", (e) => {
  // Do NOT delete existing caches on activate — only delete when user explicitly clicks Update!
  e.waitUntil(self.clients.claim());
});

self.addEventListener("message", (e) => {
  if (e.data && e.data.type === "SKIP_WAITING") {
    self.skipWaiting();
  }
  if (e.data && e.data.type === "CLEAR_OLD_CACHES") {
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))));
  }
});

self.addEventListener("fetch", (e) => {
  const url = e.request.url;
  if (
    e.request.method !== "GET" ||
    !url.startsWith(self.location.origin) ||
    url.includes("/api/") ||
    url.includes("/.well-known/") ||
    url.includes("/privacy") ||
    url.includes("/share/")
  ) {
    return;
  }

  // Always fetch "/" from the server so per-account frozen release snapshots (v3.2.0, v3.3.0) stay exact!
  const reqUrl = new URL(url);
  if (reqUrl.pathname === "/") {
    e.respondWith(
      fetch(e.request, { cache: "no-store" })
        .then((res) => {
          if (res && res.status === 200) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(e.request, copy)).catch(() => {});
          }
          return res;
        })
        .catch(() => caches.match(e.request))
    );
    return;
  }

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
