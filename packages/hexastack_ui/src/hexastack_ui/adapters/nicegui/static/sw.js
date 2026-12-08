// Minimal pass-through Service Worker for installable Hexastack PWAs.
// Never caches auth-gated HTML, NiceGUI WebSockets, or SSE/health endpoints.

self.addEventListener("install", () => {
    self.skipWaiting();
});

self.addEventListener("activate", (event) => {
    event.waitUntil(self.clients.claim());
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
    event.respondWith(fetch(event.request));
});
