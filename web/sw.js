// Works offline after the first visit: the site's own files and Pyodide are kept when the
// service worker installs, and everything is then served from the cache first.
//
// The build fills in the placeholders. The shell cache is named after a hash of the files, so
// any change installs a new one; Pyodide has a cache of its own that lasts as long as its version.
const CACHE = "mechanics-__VERSION__-__SHELL_HASH__";
const SHELL = __SHELL__;
const PYODIDE_CACHE = "mechanics-pyodide-__PYODIDE_VERSION__";
const PYODIDE = "pyodide/";
const PYODIDE_FILES = [
  "pyodide.mjs",
  "pyodide.asm.mjs",
  "pyodide.asm.wasm",
  "python_stdlib.zip",
  "pyodide-lock.json",
].map((name) => `${PYODIDE}${name}`);

function url(path) {
  return new URL(path, self.registration.scope).href;
}

async function install() {
  // "no-cache" asks whether the browser's own copy is still right, and only fetches it again if
  // it is not: on a first visit most of these files have just been downloaded by the page.
  const shell = await caches.open(CACHE);
  await shell.addAll(SHELL.map((path) => new Request(url(path), {cache: "no-cache"})));
  const pyodide = await caches.open(PYODIDE_CACHE);
  const missing = [];
  for (const path of PYODIDE_FILES) {
    if (!(await pyodide.match(url(path)))) missing.push(new Request(url(path), {cache: "no-cache"}));
  }
  await pyodide.addAll(missing);
}

self.addEventListener("install", (event) => {
  event.waitUntil(install().then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      for (const name of await caches.keys()) {
        const ours = name.startsWith("mechanics-");
        if (ours && name !== CACHE && name !== PYODIDE_CACHE) await caches.delete(name);
      }
      await self.clients.claim();
    })()
  );
});

async function respond(request) {
  const pyodide = request.url.startsWith(url(PYODIDE));
  const cache = await caches.open(pyodide ? PYODIDE_CACHE : CACHE);
  const address = request.url.split(/[?#]/)[0].replace(/\/index\.html$/, "/");
  return (await cache.match(address)) || fetch(request);
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET" || !request.url.startsWith(self.registration.scope)) return;
  if (request.headers.has("range")) return;
  event.respondWith(respond(request));
});
