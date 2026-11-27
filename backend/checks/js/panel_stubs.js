// Stands in for the browser's extension APIs and the server connection, so the REAL sidepanel.js can run in a plain
// page (checks/login_js_check.py). Everything the panel sends to the server lands in window.__sent.
window.__sent = [];
window.__store = {};
const done = (value) => Promise.resolve(value);
const tab = { id: 1, windowId: 1, active: true, url: "https://members.example.com/data", title: "Market data" };
const anything = new Proxy(function () {}, {
  get: (_, key) => (key === "then" ? undefined : anything),
  apply: () => done({}),
});
// What a namespace doesn't define (chrome.tabs.onRemoved, chrome.runtime.onMessage …) is a harmless no-op.
const withFallback = (target) => new Proxy(target, { get: (t, key) => (key in t ? t[key] : anything) });
window.chrome = withFallback({
  storage: withFallback({ local: withFallback({
    get: (key) => done(typeof key === "string" ? (key in window.__store ? { [key]: window.__store[key] } : {}) : { ...window.__store }),
    set: (items) => { Object.assign(window.__store, JSON.parse(JSON.stringify(items))); return done(); },
  }) }),
  tabs: withFallback({ query: () => done([tab]), get: () => done(tab), update: () => done(tab) }),
  windows: withFallback({ update: () => done({}) }),
  scripting: withFallback({ executeScript: () => done([{ result: { ok: true, value: "ok" } }]) }),
});

class FakeSocket {
  static OPEN = 1;
  constructor() {
    window.__ws = this;
    this.readyState = 0;
    setTimeout(() => { this.readyState = 1; this.onopen?.(); }, 10);
  }
  send(data) { window.__sent.push(JSON.parse(data)); }
  close() { this.readyState = 3; }
}
window.WebSocket = FakeSocket;
