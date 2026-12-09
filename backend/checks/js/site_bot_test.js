// Runs the REAL ask_site_bot code of extension/context/content.js (askSiteBot / openSiteBot / chatBox and their helpers,
// cut out by their comments, with askType from YouTube's Ask and chatVendor from the chat bot detection) on fake chat
// panels: a side panel opened by its button (Amazon's Rufus), a reply written out bit by bit after a "typing…" line, a
// footer and button words to leave out, the page's own search box (never the chat box), and three ways of sending (a Send
// button, Enter, the unnamed arrow next to the box – not "Attach file"). Prints one JSON line for checks/chat_check.py;
// any failed assertion exits non-zero. Needs only Node. Real sites' chat HTML still needs a real browser.

const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");

const src = fs.readFileSync(path.join(__dirname, "..", "..", "..", "extension", "context", "content.js"), "utf8");
const cut = (from, to) => {
  const a = src.indexOf(from);
  const b = src.indexOf(to, a);
  assert.ok(a >= 0 && b > a, `markers not found: ${from}`);
  return src.slice(a, b);
};
const code = [
  cut("  // ---------- the site's own chat bot ----------", "  // A rough page type"),
  cut("  function askType(box, text) {", "  // The send arrow"),
  cut("  // ---------- asking the site's own chat bot (ask_site_bot) ----------", "  function articleHead(a) {"),
].join("\n");

class FakeTextArea { set value(v) { this._v = v; } get value() { return this._v; } }
class FakeInput { set value(v) { this._v = v; } get value() { return this._v; } }
class FakeKey { constructor(type, init) { this.type = type; Object.assign(this, init); } }

const WELCOME = "Rufus\nHi! I'm your shopping assistant. Ask me anything.";
// (Amazon's ordered lists come out with the number twice: "1." / "1." – it must be once.)
const ANSWER = "I can help you find products, compare them, track orders and answer questions about Prime.\n1.\n1.\nGo to Your Orders\nJust ask!";

// send: "button" (a "Send message" button), "enter" (Enter sends), "arrow" (only an unnamed arrow next to the box).
function world({ send = "button", replies = true, open = false } = {}) {
  const sim = { open, sent: false, step: 0, launcherClicks: 0, how: "", attachClicked: false };
  const shown = (el) => (sim.open ? [1] : []);
  const btn = (label, onClick) => ({
    tagName: "BUTTON", textContent: "", disabled: false, getClientRects: shown,
    getAttribute: (n) => (n === "aria-label" ? label : null), click: onClick,
  });
  const body = { tagName: "BODY" };
  const panel = {
    tagName: "DIV", parentElement: body, getAttribute: (n) => (n === "role" ? "complementary" : null),
    querySelectorAll: () => buttonsInPanel(),
    get innerText() {
      if (!sim.sent) return WELCOME;
      const reply = !replies ? "" : sim.step < 2 ? "Rufus is typing…" : sim.step < 4 ? "I can help you find products"
        : `${ANSWER}\nCopy\nWas this helpful?\nWhat's on sale today?`;
      return `${WELCOME}\n${box._v}\n${reply}`;
    },
  };
  const row = { tagName: "DIV", parentElement: panel, getAttribute: () => null, querySelectorAll: () => rowButtons() };
  const box = Object.assign(Object.create(FakeTextArea.prototype), {
    tagName: "TEXTAREA", disabled: false, readOnly: false, parentElement: row, getClientRects: shown,
    getAttribute: (n) => (n === "placeholder" ? "Ask a shopping question" : null),
    closest: () => panel, focus() {},
    dispatchEvent(ev) {
      if (ev.type === "keydown" && ev.key === "Enter" && send === "enter") { sim.sent = true; sim.how = "enter"; sim.question = this._v; this._v = ""; } // a chat empties its box once sent
      return true;
    },
  });
  const sendBtn = btn("Send message", () => { sim.sent = true; sim.how = "button"; sim.question = box._v; box._v = ""; });
  const attach = btn("Attach file", () => { sim.attachClicked = true; });
  const arrow = btn("", () => { sim.sent = true; sim.how = "arrow"; sim.question = box._v; box._v = ""; });
  const buttonsInPanel = () => (send === "button" ? [attach, sendBtn] : [attach, arrow]);
  const rowButtons = () => (send === "button" ? [attach, sendBtn] : [attach, arrow]);
  // The page's own search box: shown, editable – and never the chat's box.
  const search = Object.assign(Object.create(FakeInput.prototype), {
    tagName: "INPUT", disabled: false, readOnly: false, getClientRects: () => [1], closest: () => null,
    getAttribute: (n) => (n === "placeholder" ? "Search Amazon.in" : n === "type" ? "text" : null),
  });
  const launcher = {
    getAttribute: (n) => (n === "aria-expanded" ? String(sim.open) : null),
    click() { sim.launcherClicks++; sim.open = true; },
  };
  const document = {
    body,
    documentElement: {},
    querySelectorAll: (sel) => (sel.includes("textarea") ? [search, ...(sim.open ? [box] : [])] : []),
    execCommand: () => false,
  };
  return { document, sim, box, launcher };
}

function load(w) {
  const top = {};
  const squash = (t) => String(t || "").replace(/\s+/g, " ").trim();
  const sleep = () => { if (w.sim.sent) w.sim.step++; return Promise.resolve(); };
  const find = (id) => { assert.equal(id, 7, "the launcher's number"); return w.launcher; };
  const fn = new Function("window", "top", "location", "document", "squash", "sleep", "find", "getComputedStyle",
    "HTMLTextAreaElement", "HTMLInputElement", "Event", "InputEvent", "KeyboardEvent", "floating", "isRendered",
    `${code}\nreturn { openSiteBot, askSiteBot, chatBox };`);
  return fn(top, top, new URL("https://www.amazon.in/dp/x"), w.document, squash, sleep, find, () => ({ position: "static" }),
    FakeTextArea, FakeInput, class {}, class {}, FakeKey, () => false, () => true);
}

(async () => {
  const out = {};

  // ---- Amazon-like: the button opens the side panel; the reply is written out after "typing…" ----
  let w = world();
  let k = load(w);
  assert.equal(k.chatBox(), null, "the page's search box is never the chat box");
  assert.equal(await k.openSiteBot(7), "open");
  assert.equal(w.sim.launcherClicks, 1);
  const reply = await k.askSiteBot("What can you help me with?");
  assert.equal(w.sim.how, "button", "sent with the Send button");
  assert.ok(!w.sim.attachClicked, "never the Attach button");
  assert.ok(reply.startsWith("The site's chat bot answered (Krify can't check it"), reply);
  assert.ok(reply.includes("track orders and answer questions about Prime") && reply.includes("Just ask!"), `the whole reply: ${reply}`);
  for (const not of ["typing", "Copy", "Was this helpful", "on sale today", "What can you help me with", "Ask me anything"]) {
    assert.ok(!reply.includes(not), `no "${not}" in: ${reply}`);
  }
  assert.ok(reply.includes("1.\nGo to Your Orders") && !reply.includes("1.\n1."), `a doubled list number once: ${reply}`);
  out.reply = reply;

  // ---- already open: no second click (it would close the panel) ----
  w = world({ open: true });
  k = load(w);
  assert.equal(await k.openSiteBot(7), "open");
  assert.equal(w.sim.launcherClicks, 0, "an open chat isn't clicked again");
  out.already_open = true;

  // ---- no Send button: Enter sends ----
  w = world({ send: "enter", open: true });
  assert.ok((await load(w).askSiteBot("hello")).includes("Just ask!"));
  assert.equal(w.sim.how, "enter");
  out.enter = true;

  // ---- Enter does nothing: the unnamed arrow next to the box, not "Attach file" ----
  w = world({ send: "arrow", open: true });
  assert.ok((await load(w).askSiteBot("hello")).includes("Just ask!"));
  assert.equal(w.sim.how, "arrow");
  assert.ok(!w.sim.attachClicked);
  out.arrow = true;

  // ---- the refusals ----
  await assert.rejects(() => load(world()).askSiteBot("hi"), /NO_CHAT_BOX/); // closed chat: operations.js tries other frames
  await assert.rejects(() => load(world({ open: true })).askSiteBot("  "), /needs the question/);
  await assert.rejects(() => load(world({ open: true, replies: false })).askSiteBot("anyone there?"), /didn't reply/);
  out.refusals = true;

  console.log(JSON.stringify(out));
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
