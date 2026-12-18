// Minimal service worker: makes the portal installable.
// It never caches pages, because attendance data must always be live and private.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", (event) => {
  if (event.request.mode === "navigate") {
    event.respondWith(
      fetch(event.request).catch(() =>
        new Response(
          "<h2 style='font-family:Arial;padding:24px'>No internet connection.<br>Please reconnect and try again.</h2>",
          { headers: { "Content-Type": "text/html" } }
        )
      )
    );
  }
});
