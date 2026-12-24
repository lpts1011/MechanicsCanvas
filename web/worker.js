// The engine: the project's own Python code in Pyodide, in a Web Worker.
//
// From the page:  {id, name, args}         call mechanicscanvas.api.<name>(*args)
// To the page:    {loaded, total}          bytes that have arrived so far, as they travel
//                 {ready: true}            once, when calls can be answered
//                 {id, value}              the answer
//                 {id, error}              the call failed in an unexpected way
//                 {fatal: message}         the engine could not start
//
// Everything loads from this site; Pyodide's own default addresses are never used.
import {loadPyodide} from "./pyodide/pyodide.mjs";

const BASE = new URL("./", self.location.href).href;
const PYODIDE = `${BASE}pyodide/`;
// After a failed start the browser asks whether its own copies are still right.
const ASKING = self.location.search ? {cache: "no-cache"} : {};
// {file: [its size, its size on the way here]}, filled in by the build.
const SIZES = __SIZES__;

// JSON in both directions keeps the two languages' objects apart.
const BOOT = `
import json
import sys

sys.path.insert(0, "/engine")
from mechanicscanvas import api

_CALLS = {
    name: getattr(api, name)
    for name in (
        "read", "solution", "style", "change", "wants", "find", "graph",
        "check_diagram", "check_answer", "practise", "as_text",
        "for_an_assistant",
    )
}


def _tick(text, time, forces, lit, hide=False):
    """One moment: the picture and the speeds that belong to it."""
    moment = None if hide else api.moment(text, time)
    return {"svg": api.frame(text, time, forces, lit, hide), "moment": moment}


_CALLS["tick"] = _tick


def _call(name, args):
    return json.dumps(_CALLS[name](*json.loads(args)), ensure_ascii=False)


_call
`;

// ----- Downloading, with its progress ---------------------------------------------------------

const arrived = new Map();
let told = -1;

function progress(name, part) {
  arrived.set(name, Math.min(1, part) * (SIZES[name]?.[1] ?? 0));
  const loaded = [...arrived.values()].reduce((sum, bytes) => sum + bytes, 0);
  const total = Object.values(SIZES).reduce((sum, [, bytes]) => sum + bytes, 0);
  // Every hundredth is enough.
  if (!total || (loaded - told < total / 100 && loaded < total)) return;
  told = loaded;
  self.postMessage({loaded, total});
}

// The same answer, counted while it is read.
async function counted(name) {
  const response = await fetch(BASE + name, ASKING);
  if (!response.ok) throw new Error(`${name}: HTTP ${response.status}`);
  const size = SIZES[name]?.[0];
  if (!size || !response.body) return response;
  let read = 0;
  const count = new TransformStream({
    transform(chunk, out) {
      read += chunk.byteLength;
      progress(name, read / size);
      out.enqueue(chunk);
    },
  });
  return new Response(response.body.pipeThrough(count), {headers: response.headers});
}

// Pyodide asks for its files one after another. Asking for all of them at once saves the waits;
// it then gets the answers that are already on their way.
const early = new Map();
for (const name of ["pyodide-lock.json", "pyodide.asm.wasm", "python_stdlib.zip"]) {
  const answer = counted(`pyodide/${name}`);
  answer.catch(() => {}); // Dealt with where it is used.
  early.set(PYODIDE + name, answer);
}
const usualFetch = self.fetch;
self.fetch = (resource, options) => {
  const address = String(resource?.url ?? resource);
  const answer = early.get(address);
  early.delete(address);
  return answer ?? usualFetch(resource, options);
};
import(`${PYODIDE}pyodide.asm.mjs`).then(
  () => progress("pyodide/pyodide.asm.mjs", 1),
  () => {}
);

async function start() {
  const [pyodide, engine] = await Promise.all([
    loadPyodide({
      indexURL: PYODIDE,
      packageBaseUrl: PYODIDE,
      lockFileURL: `${PYODIDE}pyodide-lock.json`,
    }),
    counted("engine.zip").then((response) => response.arrayBuffer()),
  ]);
  pyodide.unpackArchive(engine, "zip", {extractDir: "/engine"});
  return pyodide.runPython(BOOT);
}

const starting = start();
starting.then(
  () => self.postMessage({ready: true}),
  (error) => self.postMessage({fatal: String((error && error.message) || error)})
);

self.onmessage = async (event) => {
  const {id, name, args} = event.data;
  let call;
  try {
    call = await starting;
  } catch {
    return; // Already reported as fatal.
  }
  try {
    self.postMessage({id, value: JSON.parse(call(name, JSON.stringify(args)))});
  } catch (error) {
    self.postMessage({id, error: String((error && error.message) || error)});
  }
};
