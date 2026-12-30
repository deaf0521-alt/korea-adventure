/* Korea Adventure — PWA service worker (v10.4.3)
 *
 * Cache policy (deliberately conservative):
 *   - NEVER cache /api/*, /healthz, /sw.js, or any non-GET request. Those always go straight to the network.
 *   - Navigations (/ , /index.html , ?lang=... ) : network-first — a new Render deploy shows up on the very
 *     next load; the last good HTML is kept only as an offline fallback.
 *   - Static /assets/* , /chars/* , /manifest.json : stale-while-revalidate — instant from cache, refreshed in background.
 *   - Everything else (cross-origin, Range requests, other same-origin GETs) is not cached.
 */
const CACHE_NAME = 'ka-pwa-v1';
const CACHE_PREFIX = 'ka-';
const PRECACHE_URLS = ['/', '/manifest.json', '/assets/icon-192.png', '/assets/icon-512.png'];

const OFFLINE_HTML = '<!doctype html><html lang="ko"><head><meta charset="utf-8">' +
  '<meta name="viewport" content="width=device-width, initial-scale=1">' +
  '<title>코리아 어드벤처 — 오프라인</title>' +
  '<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#0a2a4a;color:#eaf6ff;' +
  'font-family:system-ui,sans-serif;text-align:center;padding:24px}div{max-width:420px;line-height:1.6}' +
  'h2{margin:0 0 8px}</style></head><body><div>' +
  '<h2>📡 오프라인 상태입니다</h2>' +
  '<p>인터넷 연결을 확인한 뒤 다시 시도해 주세요.</p>' +
  '<p>Offline — please check your connection and try again.</p>' +
  '<p>オフラインです。接続を確認してからもう一度お試しください。</p>' +
  '<p>当前离线，请检查网络连接后重试。</p>' +
  '</div></body></html>';

function isBypassed(pathname) {
  return pathname === '/api' || pathname.startsWith('/api/') ||
         pathname === '/healthz' || pathname === '/sw.js';
}

function isStaticAsset(pathname) {
  return pathname.startsWith('/assets/') || pathname.startsWith('/chars/') || pathname === '/manifest.json';
}

function isNavigationRequest(request, url) {
  if (request.mode === 'navigate') return true;
  return url.pathname === '/' || url.pathname === '/index.html';
}

async function handleNavigation(request) {
  const cache = await caches.open(CACHE_NAME);
  try {
    // Revalidate with the server so a fresh deploy is picked up immediately (ETag / 304 when unchanged).
    const response = await fetch(request, { cache: 'no-cache' });
    if (response && response.ok && response.type === 'basic') {
      try { await cache.put('/', response.clone()); } catch (_) {}
    }
    return response;
  } catch (_) {
    const cached = (await cache.match('/')) || (await cache.match('/index.html'));
    if (cached) return cached;
    return new Response(OFFLINE_HTML, { status: 200, headers: { 'Content-Type': 'text/html; charset=utf-8' } });
  }
}

async function handleStatic(request) {
  const cache = await caches.open(CACHE_NAME);
  const cached = await cache.match(request);
  const networkPromise = fetch(request).then(async (response) => {
    if (response && response.status === 200 && response.type === 'basic') {
      try { await cache.put(request, response.clone()); } catch (_) {}
    }
    return response;
  }).catch(() => null);
  if (cached) return cached;              // stale-while-revalidate: serve immediately, refresh in background
  const fresh = await networkPromise;
  if (fresh) return fresh;
  return new Response('', { status: 504, statusText: 'Offline' });
}

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE_NAME);
    await Promise.allSettled(PRECACHE_URLS.map((u) => cache.add(new Request(u, { cache: 'reload' }))));
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys
      .filter((k) => k.startsWith(CACHE_PREFIX) && k !== CACHE_NAME)
      .map((k) => caches.delete(k)));
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;                               // non-GET: never intercepted, never cached
  if (request.headers && request.headers.has('range')) return;        // audio/video seeking: let the browser stream directly
  let url;
  try { url = new URL(request.url); } catch (_) { return; }
  if (url.origin !== self.location.origin) return;                    // cross-origin: untouched
  if (isBypassed(url.pathname)) return;                               // /api/*, /healthz, /sw.js: network only
  if (isNavigationRequest(request, url)) {
    event.respondWith(handleNavigation(request));
    return;
  }
  if (isStaticAsset(url.pathname)) {
    event.respondWith(handleStatic(request));
    return;
  }
  // Any other same-origin GET: leave it to the network; nothing is cached.
});
