// Talks to the worker that holds the solver. Calls made before it is ready simply wait.
//
// If the worker stops or hangs it is started again once, and the calls that were waiting are
// repeated. After a second failure they fail; the next call, or again(), makes a new worker.

const PATIENCE = 30_000;

export class Engine {
  // onstate(state): "starting", "ready", "restarting" or "failed"
  // onprogress(loaded, total): bytes that have arrived while it starts
  constructor(onstate, onprogress = () => {}) {
    this.onstate = onstate;
    this.onprogress = onprogress;
    this.waiting = new Map();
    this.nextId = 1;
    this.style = null;
    this.again();
  }

  // A new worker, with a second chance of its own.
  again() {
    this.worker?.terminate();
    for (const call of this.waiting.values()) clearTimeout(call.timer);
    this.restarted = false;
    this.failed = false;
    this.open("starting");
  }

  open(state) {
    this.ready = false;
    this.onstate(state);
    // What did not start may be a broken download, which the browser would hand out again.
    const address = this.broken ? "../worker.js?fresh" : "../worker.js";
    this.worker = new Worker(new URL(address, import.meta.url), {type: "module"});
    this.worker.onmessage = (event) => this.receive(event.data);
    this.worker.onerror = (event) => {
      event.preventDefault();
      this.stopped();
    };
  }

  receive(message) {
    if (message.ready) {
      this.ready = true;
      this.broken = false;
      if (this.style) this.post({id: 0, name: "style", args: [this.style]});
      for (const call of this.waiting.values()) this.send(call);
      this.onstate("ready");
      return;
    }
    if (message.total) {
      this.onprogress(message.loaded, message.total);
      return;
    }
    if (message.fatal) {
      console.warn("The solver could not start:", message.fatal);
      this.stopped();
      return;
    }
    const call = this.waiting.get(message.id);
    if (!call) return;
    clearTimeout(call.timer);
    this.waiting.delete(message.id);
    if ("error" in message) {
      console.warn(`The solver failed in ${call.name}:`, message.error);
      call.reject(new Error("The solver could not deal with this problem."));
    } else {
      call.resolve(message.value);
    }
  }

  stopped() {
    this.worker.terminate();
    this.broken = !this.ready;
    for (const call of this.waiting.values()) clearTimeout(call.timer);
    if (!this.restarted) {
      this.restarted = true;
      this.open("restarting");
      return;
    }
    this.failed = true;
    this.ready = false;
    this.onstate("failed");
    const message = this.broken
      ? "The solver could not be loaded. Check your connection and try again."
      : "The solver has stopped. Please try again.";
    for (const call of this.waiting.values()) call.reject(new Error(message));
    this.waiting.clear();
  }

  post({id, name, args}) {
    this.worker.postMessage({id, name, args});
  }

  send(call) {
    call.timer = setTimeout(() => this.stopped(), PATIENCE);
    this.post(call);
  }

  setStyle(style) {
    this.style = style;
    if (this.ready) this.post({id: 0, name: "style", args: [style]});
  }

  call(name, ...args) {
    if (this.failed) this.again();
    return new Promise((resolve, reject) => {
      const call = {id: this.nextId++, name, args, resolve, reject};
      this.waiting.set(call.id, call);
      if (this.ready) this.send(call);
    });
  }
}
