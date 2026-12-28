// Minimal safe service worker for PWA installability.
// Never caches authenticated HTML, API, or tenant financial data.
self.addEventListener('install', (event) => {
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener('fetch', () => {
  // Intentionally pass all requests straight to the network to preserve
  // fresh sessions, CSRF tokens, and multi-tenant data isolation.
});
