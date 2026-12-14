// Service Worker with static offline/unreachable fallback for Hexastack PWAs.
// Never caches auth-gated HTML, API responses, NiceGUI WebSockets, or SSE/health endpoints.
const CACHE_NAME = "__CACHE_NAME__";
const CACHE_PREFIX = "__CACHE_PREFIX__";
const OFFLINE_URL = "__OFFLINE_URL__";
const GATEWAY_ERROR_STATUSES = new Set(__GATEWAY_ERROR_STATUSES__);

self.addEventListener("install", (event) => {
    event.waitUntil(
        caches
            .open(CACHE_NAME)
            .then((cache) => cache.add(new Request(OFFLINE_URL, { cache: "reload" })))
            .catch(() => {})
            .then(() => self.skipWaiting()),
    );
});

self.addEventListener("activate", (event) => {
    event.waitUntil(
        caches
            .keys()
            .then((keys) =>
                Promise.all(
                    keys
                        .filter((key) => key.startsWith(CACHE_PREFIX) && key !== CACHE_NAME)
                        .map((key) => caches.delete(key)),
                ),
            )
            .then(() => self.clients.claim()),
    );
});

self.addEventListener("fetch", (event) => {
    const url = new URL(event.request.url);
    if (
        url.pathname.startsWith("/_nicegui_ws") ||
        url.pathname.endsWith("/events") ||
        url.pathname.endsWith("/health") ||
        event.request.method !== "GET"
    ) {
        return;
    }
    if (event.request.mode !== "navigate") {
        event.respondWith(fetch(event.request));
        return;
    }
    event.respondWith(
        fetch(event.request)
            .then((response) => {
                if (GATEWAY_ERROR_STATUSES.has(response.status)) {
                    return caches.match(OFFLINE_URL).then((cached) => cached || response);
                }
                return response;
            })
            .catch(() => caches.match(OFFLINE_URL).then((cached) => cached || Response.error())),
    );
});
