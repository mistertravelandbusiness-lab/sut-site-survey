/* SUT Survey — service worker (cache app-shell pour usage terrain hors ligne) */
const CACHE = 'sut-v2';
const ASSETS = [
  './', './index.html', './manifest.json', './css/app.css',
  './vendor/supabase.js', './vendor/xlsx.full.min.js',
  './js/fields.js', './js/ui.js', './js/photos.js', './js/app.js',
  './js/report.js', './js/export.js', './js/admin.js',
  './img/icon-192.png', './img/icon-512.png',
  './img/examples/acces.jpg',
  './img/examples/antenne.jpg',
  './img/examples/az_030.jpg',
  './img/examples/az_060.jpg',
  './img/examples/az_090.jpg',
  './img/examples/az_120.jpg',
  './img/examples/az_150.jpg',
  './img/examples/az_210.jpg',
  './img/examples/az_240.jpg',
  './img/examples/az_270.jpg',
  './img/examples/az_300.jpg',
  './img/examples/az_330.jpg',
  './img/examples/az_nord.jpg',
  './img/examples/az_sud.jpg',
  './img/examples/building_1.jpg',
  './img/examples/building_2.jpg',
  './img/examples/equipe.jpg',
  './img/examples/local.jpg',
  './img/examples/obstacle_photo.jpg',
  './img/examples/overview_2.jpg',
  './img/examples/pano.jpg',
  './img/examples/plaque.jpg',
  './img/examples/power_access_1.jpg',
  './img/examples/power_access_2.jpg',
  './img/examples/power_available_photo.jpg',
  './img/examples/power_distance_photo.jpg',
  './img/examples/power_sketch.jpg',
  './img/examples/power_source_1.jpg',
  './img/examples/power_source_2.jpg',
  './img/examples/road_extra.jpg',
  './img/examples/site_location.jpg',
  './img/examples/site_sketch.jpg',
  './img/examples/sol.jpg',
  './img/examples/village.jpg'
];
self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(ASSETS)).then(() => self.skipWaiting()).catch(() => {}));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET') return;
  // jamais de cache pour Supabase / auth / storage
  if (url.hostname.endsWith('supabase.co')) return;
  e.respondWith(
    caches.match(e.request).then(hit => hit || fetch(e.request).then(res => {
      const copy = res.clone();
      caches.open(CACHE).then(c => c.put(e.request, copy)).catch(() => {});
      return res;
    }).catch(() => caches.match('./index.html')))
  );
});
