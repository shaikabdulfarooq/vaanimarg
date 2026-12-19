/* VaaniMarg Offline Pack & IndexedDB helper */
(function () {
  'use strict';

  var DB_NAME = 'vaanimarg_offline_db';
  var STORE_NAME = 'bundles';

  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('./sw.js').catch(function () {});
    });
  }

  function openDb() {
    return new Promise(function (resolve, reject) {
      if (!window.indexedDB) { reject(new Error('IndexedDB unavailable')); return; }
      var req = indexedDB.open(DB_NAME, 1);
      req.onupgradeneeded = function (ev) {
        var db = ev.target.result;
        if (!db.objectStoreNames.contains(STORE_NAME)) {
          db.createObjectStore(STORE_NAME, { keyPath: 'id' });
        }
      };
      req.onsuccess = function (ev) { resolve(ev.target.result); };
      req.onerror = function (ev) { reject(ev.target.error); };
    });
  }

  async function saveBundle(bundle) {
    try {
      var db = await openDb();
      return new Promise(function (resolve) {
        var tx = db.transaction(STORE_NAME, 'readwrite');
        tx.objectStore(STORE_NAME).put({ id: 'latest', data: bundle, savedAt: Date.now() });
        tx.oncomplete = function () { resolve(true); };
        tx.onerror = function () { resolve(false); };
      });
    } catch (e) {
      try { localStorage.setItem('vaanimarg_offline_bundle', JSON.stringify(bundle)); } catch (e2) {}
      return false;
    }
  }

  async function loadBundle() {
    try {
      var db = await openDb();
      return await new Promise(function (resolve) {
        var tx = db.transaction(STORE_NAME, 'readonly');
        var req = tx.objectStore(STORE_NAME).get('latest');
        req.onsuccess = function () { resolve(req.result ? req.result.data : null); };
        req.onerror = function () { resolve(null); };
      });
    } catch (e) {
      try {
        var raw = localStorage.getItem('vaanimarg_offline_bundle');
        return raw ? JSON.parse(raw) : null;
      } catch (e2) { return null; }
    }
  }

  function latLonToTile(lat, lon, zoom) {
    var n = Math.pow(2, zoom);
    var x = Math.floor(((lon + 180) / 360) * n);
    var latRad = (lat * Math.PI) / 180;
    var y = Math.floor(((1 - Math.log(Math.tan(latRad) + 1 / Math.cos(latRad)) / Math.PI) / 2) * n);
    return { x: x, y: y };
  }

  async function downloadOfflinePack(apiBase, bounds) {
    var res = await fetch(apiBase + '/offline/bundle');
    if (!res.ok) throw new Error('Offline bundle fetch failed');
    var bundle = await res.json();
    await saveBundle(bundle);

    var cachedTiles = 0;
    if (window.caches) {
      try {
        var cache = await caches.open('vaanimarg-offline-v1');
        // Cache API bundle & GTFS routes in CacheStorage too
        await Promise.all([
          cache.put(apiBase + '/offline/bundle', new Response(JSON.stringify(bundle), { headers: { 'Content-Type': 'application/json' } })),
          fetch(apiBase + '/gtfs/routes').then(function (r) { if (r.ok) return cache.put(apiBase + '/gtfs/routes', r); }).catch(function () {})
        ]);
        if (bounds) {
          var z = 13;
          var nw = latLonToTile(bounds.getNorth(), bounds.getWest(), z);
          var se = latLonToTile(bounds.getSouth(), bounds.getEast(), z);
          var urls = [];
          for (var x = Math.min(nw.x, se.x); x <= Math.max(nw.x, se.x) && urls.length < 16; x++) {
            for (var y = Math.min(nw.y, se.y); y <= Math.max(nw.y, se.y) && urls.length < 16; y++) {
              urls.push('./tiles/' + z + '/' + x + '/' + y + '.png');
              urls.push('https://tile.openstreetmap.org/' + z + '/' + x + '/' + y + '.png');
            }
          }
          await Promise.all(urls.map(function (u) {
            var ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
            var tid = ctrl ? setTimeout(function () { ctrl.abort(); }, 2500) : null;
            return fetch(u, ctrl ? { mode: 'cors', signal: ctrl.signal } : { mode: 'cors' }).then(function (r) {
              if (tid) clearTimeout(tid);
              if (r.ok) { cachedTiles++; return cache.put(u, r); }
            }).catch(function () { if (tid) clearTimeout(tid); });
          }));
        }
      } catch (e) {}
    }
    return {
      stopsCount: (bundle.stops || []).length,
      routesCount: (bundle.gtfs_routes || []).length,
      cachedTiles: cachedTiles,
      voicePrompts: bundle.voice_prompts || {},
      hasChime: !!bundle.chime_wav_base64
    };
  }

  window.VaaniOffline = {
    downloadOfflinePack: downloadOfflinePack,
    loadBundle: loadBundle
  };
})();
