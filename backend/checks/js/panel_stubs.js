// Stands in for the browser's extension APIs and the server connection, so the REAL sidepanel.js can run in a plain
// page (checks/login_js_check.py). Everything the panel sends to the server lands in window.__sent.
window.__sent = [];
window.__store = {};
const done = (value) => Promise.resolve(value);
const tab = { id: 1, windowId: 1, index: 0, active: true, url: "https://members.example.com/data", title: "Market data" };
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
  // sendMessage = what the panel tells the page's bridge (extension/context/bridge.js), kept in window.__toTab. window.__bridge
  // = "present" (answers a ping and confirms an answer) or "none" (no bridge on the tab: Chrome rejects the message).
  // create = a tab Krify opens by itself (the bridge's krify-open-chat), kept in window.__created; window.__createFails makes Chrome refuse.
  tabs: withFallback({ query: () => done([tab]), get: () => done(tab), update: () => done(tab),
    create: (properties) => {
      (window.__created ||= []).push(properties);
      return window.__createFails ? Promise.reject(new Error("Tabs cannot be edited right now.")) : done({ id: 7, windowId: 1, index: 1, ...properties });
    },
    sendMessage: (tabId, message) => {
      (window.__toTab ||= []).push({ tabId, message });
      return window.__bridge === "none" ? Promise.reject(new Error("Could not establish connection. Receiving end does not exist.")) : done({ ok: true });
    } }),
  windows: withFallback({ update: () => done({}) }),
  // The listeners the panel registers for messages from a page's bridge (extension/context/bridge.js), so a test can call them.
  runtime: withFallback({ onMessage: withFallback({ addListener: (fn) => (window.__onMessage ||= []).push(fn) }) }),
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
