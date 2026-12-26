/* Service Worker der Musikliste.
   App-Dateien: Cache-first. data.json und konzerte.json: werden von der App selbst geprueft und gespeichert
   (Cache "musikliste-daten-<version>" bzw. "musikliste-konzerte-<version>"), Versionsdateien: immer aus dem Netz. */
"use strict";
const DATA_VERSION = "dev";   // wird von build_data.py ersetzt
const APP_VERSION = "dev";    // wird im GitHub-Lauf durch den Commit ersetzt
const APP_CACHE = "musikliste-app-" + APP_VERSION + "-" + DATA_VERSION;
const DATA_PREFIX = "musikliste-daten-";
const KONZERTE_PREFIX = "musikliste-konzerte-";
const SHELL = ["./", "index.html", "app.js", "konzerte.js", "style.css", "manifest.webmanifest",
  "icon-180.png", "icon-192.png", "icon-512.png", "logo-maske.png", "app-logo.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(APP_CACHE).then((c) => c.addAll(SHELL.map((u) => new Request(u, { cache: "reload" }))))
    .then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys
    .filter((k) => k.startsWith("musikliste-app-") && k !== APP_CACHE)
    .map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});

async function fromDataCache(prefix, file) {
  const keys = (await caches.keys()).filter((k) => k.startsWith(prefix));
  for (const k of keys) {
    const r = await (await caches.open(k)).match(file);
    if (r) return r;
  }
  return null;
}

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  const path = url.pathname;
  if (path.endsWith("/version.json") || path.endsWith("/konzerte-version.json")) return;   // immer Netz
  for (const [file, prefix] of [["data.json", DATA_PREFIX], ["konzerte.json", KONZERTE_PREFIX]]) {
    if (!path.endsWith("/" + file)) continue;
    if (url.search) return;                                // App laedt neue Version selbst
    e.respondWith(fromDataCache(prefix, file).then((r) => r || fetch(req)));
    return;
  }
  e.respondWith((async () => {
    const c = await caches.open(APP_CACHE);
    const hit = await c.match(req, { ignoreSearch: true }) ||
      (req.mode === "navigate" ? await c.match("index.html") : null);
    if (hit) return hit;
    try {
      const r = await fetch(req);
      if (r.ok && r.type === "basic") c.put(req, r.clone());
      return r;
    } catch (err) {
      if (req.mode === "navigate") { const i = await c.match("index.html"); if (i) return i; }
      throw err;
    }
  })());
});
