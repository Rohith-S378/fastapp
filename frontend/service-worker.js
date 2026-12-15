const PREFIX = 'maatra-patient-';
const CACHE = `${PREFIX}__CACHE_VERSION__`;
const URLS = __PRECACHE_URLS__;
const ASSETS = new Set(URLS);

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(URLS)));
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    for (const key of await caches.keys()) {
      if (key.startsWith(PREFIX) && key !== CACHE) await caches.delete(key);
    }
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== 'GET' || url.origin !== self.location.origin || url.pathname.startsWith('/api/')) return;

  if (request.mode === 'navigate') {
    if (url.pathname === '/') {
      event.respondWith(fetch(request).catch(async () => (await caches.open(CACHE)).match('/index.html')));
    }
    return;
  }

  if (ASSETS.has(url.pathname)) {
    event.respondWith((async () => {
      const cached = await (await caches.open(CACHE)).match(url.pathname);
      return cached || fetch(request);
    })());
  }
});
