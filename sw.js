/* Service worker for the Taipei & Hokkaido itinerary.
 *
 * Why this exists: the family will open this app on a phone in Hokkaido, in a
 * lift queue, in a car park, in a valley with one bar of signal. Every
 * top-rated travel app is offline-first because that is where they are used.
 * Without a service worker the app is a blank "Failed to fetch" page the
 * moment the network drops.
 *
 * Strategy:
 *   app shell + JSON  -> cache-first (the data only changes when we deploy)
 *   photos            -> cache-first, lazily added as they are viewed
 *   map tiles/fonts   -> stale-while-revalidate
 *
 * Version bumping is required: iOS Safari caches the old worker indefinitely
 * and the "add to home screen" icon will keep serving the old build.
 */
const VERSION = 'th2027-v15';
const SHELL = `shell-${VERSION}`;
const DATA = `data-${VERSION}`;
const MEDIA = `media-${VERSION}`;

const SHELL_URLS = [
  './',
  './index.html',
  './app.html',
  './venues.json',
  './parts/photos.json',
  './parts/climate.json',
  './manifest.webmanifest',
  './icons/icon-192.png',
  './icons/icon-512.png',
  './icons/apple-touch-icon.png',
  './icons/icon-maskable-512.png',
  './media/og-card.png',
  './media/splash.png',
  './media/hero-banner.png',
  './media/teaser-34s.mp4',
];

self.addEventListener('install', (e) => {
  // addAll() is ATOMIC: one bad URL aborts the whole install and the worker is
  // discarded, so the app silently loses its offline support. Put each file
  // individually instead and record what failed - a missing font or a renamed
  // JSON must never take the service worker down with it.
  e.waitUntil((async () => {
    const c = await caches.open(SHELL);
    const results = await Promise.all(SHELL_URLS.map(async (u) => {
      try {
        const res = await fetch(u, { cache: 'reload' });
        if (!res.ok) return { u, ok: false, why: 'HTTP ' + res.status };
        await c.put(u, res.clone());
        return { u, ok: true };
      } catch (err) {
        return { u, ok: false, why: String(err && err.message || err).slice(0, 80) };
      }
    }));
    const failed = results.filter(r => !r.ok);
    try { await c.put('/__sw_install_log', new Response(JSON.stringify(results), {
      headers: { 'Content-Type': 'application/json' } })); } catch (e) {}
    if (failed.length) console.warn('[sw] precache misses:', JSON.stringify(failed));
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys.filter((k) => k !== SHELL && k !== DATA && k !== MEDIA).map((k) => caches.delete(k))
      ))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);

  // never touch cross-origin except tiles/fonts, which we cache opportunistically
  const sameOrigin = url.origin === self.location.origin;
  const isTile = /tile\.|basemaps|cdn\.jsdelivr|fonts\.g/.test(url.href);

  if (sameOrigin && /\/img\//.test(url.pathname)) {
    // photos: cache-first, and pull into cache on first view
    e.respondWith(
      caches.open(MEDIA).then((c) =>
        c.match(req, {ignoreSearch: true}).then((hit) => hit || fetch(req).then((res) => {
          if (res && (res.ok || res.type === 'opaque')) c.put(req, res.clone());
          return res;
        }))
      )
    );
    return;
  }

  if (req.mode === 'navigate') {
    // A navigation with any query string must still resolve to the cached
    // shell. Search every cache - the shell files live in SHELL, the data in
    // DATA, and they were cached by DIFFERENT handlers.
    e.respondWith(
      caches.match(req, { ignoreSearch: true }).then((hit) => {
        if (hit) return hit;
        return caches.open(SHELL).then((c) => c.match('./index.html', { ignoreSearch: true }))
                           .then((h) => h || fetch(req));
      })
    );
    return;
  }

  if (sameOrigin) {
    // app shell + json: cache-first, refresh in the background.
    // Look in every cache - a miss here is what turns the app into a blank
    // "Failed to fetch" page the moment the signal drops.
    e.respondWith(
      caches.match(req, { ignoreSearch: true }).then((hit) => {
        if (hit) {
          // refresh in the background so a redeploy is picked up next visit
          fetch(req).then((res) => {
            if (res && res.ok) caches.open(DATA).then((c) => c.put(req, res.clone()));
          }).catch(() => {});
          return hit;
        }
        return fetch(req).then((res) => {
          if (res && res.ok) caches.open(DATA).then((c) => c.put(req, res.clone()));
          return res;
        });
      })
    );
    return;
  }

  if (isTile) {
    e.respondWith(
      caches.open(MEDIA).then((c) =>
        c.match(req).then((hit) => hit || fetch(req).then((res) => {
          if (res && (res.ok || res.type === 'opaque')) c.put(req, res.clone());
          return res;
        }).catch(() => hit))
      )
    );
  }
});

// "add to home screen" prompt
self.addEventListener('message', (e) => {
  if (e.data === 'skip-waiting') self.skipWaiting();
});
