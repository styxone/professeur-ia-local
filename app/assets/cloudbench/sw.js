// Professeur IA serves the Azure lab without a service worker (lab docs/PROFESSORIA-INTEGRATION.md).
// This replacement removes a worker installed by an older copy, and only the lab's own caches,
// so the next load shows the current lab.
self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', event => event.waitUntil((async () => {
  for (const name of await caches.keys()) {
    if (name.startsWith('workbox-precache') || name.startsWith('cloudbench-')) await caches.delete(name)
  }
  await self.registration.unregister()
})()))
