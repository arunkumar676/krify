// Runs the REAL "Ask" code of extension/context/content.js (cut out by its comments) on a fake YouTube page: an "Ask questions"
// button that opens the "Ask about this video" panel, a question box, a send arrow, and an answer that is written out bit by
// bit (question shown first, then half an answer, then the whole answer + "AI can make mistakes" + suggested questions).
// Needs only Node. It can't know YouTube's real HTML (only one screenshot of the panel was seen): that needs a real watch page.

const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");

const src = fs.readFileSync(path.join(__dirname, "..", "..", "..", "extension", "context", "content.js"), "utf8");
const a = src.indexOf("// ---------- YouTube's own \"Ask\" panel (video action \"ask\") ----------");
const b = src.indexOf("  function articleHead(a) {", a);
assert.ok(a >= 0 && b > a, "markers not found");
const code = src.slice(a, b);

const ANSWER = "The creator recommends disabling several camera settings:\nLens Correction (0:50 - 1:10): stops the camera cropping ultra-wide shots.\nPrioritize Faster Shooting (1:21 - 1:47): turn it off for detail.";
const OLD = "Ask about this video\nAn older answer about something else.\nAI can make mistakes, so double-check it\nWhat settings should I enable on my iPhone camera?";

class FakeTextArea { set value(v) { this._v = v; } get value() { return this._v; } }
class FakeInput { set value(v) { this._v = v; } get value() { return this._v; } }

function world({ withButton = true, answers = true, textarea = false, alreadyOpen = false } = {}) {
  const sim = { open: alreadyOpen, sent: false, step: 0, typed: "", how: "" };
  const el = (extra) => ({ children: [], getClientRects: () => [1], getAttribute: () => null, ...extra });
  const sendBtn = el({ disabled: false, getAttribute: (n) => (n === "aria-label" ? "Send" : null), click() { sim.sent = true; sim.how = "button"; } });
  const closeBtn = el({ getAttribute: (n) => (n === "aria-label" ? "Close" : null) });
  const row = { querySelectorAll: () => [sendBtn, closeBtn] };
  const box = el({
    tagName: textarea ? "TEXTAREA" : "DIV",
    getAttribute: (n) => (n === "contenteditable" && !textarea ? "true" : n === "placeholder" ? "Ask a question..." : null),
    focus() {}, dispatchEvent() { return true; }, parentElement: row, textContent: "",
    set value(v) { sim.typed = v; },
  });
  if (textarea) Object.setPrototypeOf(box, FakeTextArea.prototype);
  const panel = {
    parentElement: null,
    querySelector: () => box,
    querySelectorAll: (sel) => (sel === "button" ? [sendBtn, closeBtn] : [box]),
    get innerText() {
      if (!sim.sent) return OLD;
      const reply = !answers ? "" : sim.step < 2 ? "" : sim.step < 3 ? "The creator recommends dis" : `${ANSWER}\nAI can make mistakes, so double-check it\nWhat else does he cover?`;
      return `${OLD}\n${sim.typed}\n${reply}`.trim();
    },
  };
  row.parentElement = panel;
  const heading = el({ textContent: "Ask about this video", parentElement: panel, getClientRects: () => (sim.open ? [1] : []) });
  const askBtn = el({ textContent: " Ask questions ", click() { sim.open = true; } });
  const document = {
    querySelectorAll: (sel) => (sel.includes("h1, h2") ? [heading] : sel.includes("tp-yt-paper-button") && withButton ? [askBtn] : []),
    querySelector: () => null,
    execCommand: (cmd, _ui, text) => { if (cmd === "insertText") sim.typed = text; return true; },
  };
  return { document, sim, box };
}

function load(w) {
  const squash = (t) => String(t || "").replace(/\s+/g, " ").trim();
  const sleep = () => { if (w.sim.sent) w.sim.step++; return Promise.resolve(); };
  const fn = new Function("document", "squash", "sleep", "HTMLTextAreaElement", "HTMLInputElement", "Event", "InputEvent", "KeyboardEvent",
    `${code}\nreturn { askVideo };`);
  return fn(w.document, squash, sleep, FakeTextArea, FakeInput, class {}, class {}, class {});
}

(async () => {
  // ---- opens the panel, types, sends, waits for the whole answer, drops the footer and the suggestions ----
  let w = world();
  const reply = await load(w).askVideo("what camera settings does he disable?");
  assert.ok(w.sim.open, "the Ask button was clicked");
  assert.equal(w.sim.typed, "what camera settings does he disable?");
  assert.equal(w.sim.how, "button", "sent with the send arrow");
  assert.ok(reply.startsWith("YouTube's AI answered (Krify can't check it):"), reply);
  assert.ok(reply.includes("Lens Correction (0:50 - 1:10)") && reply.includes("Prioritize Faster Shooting"), "the whole answer, not half of it");
  assert.ok(!reply.includes("AI can make mistakes") && !reply.includes("What else does he cover?"), "no footer or suggested questions");
  assert.ok(!reply.includes("what camera settings does he disable?") && !reply.includes("older answer"), "neither the question nor the older answer");

  // ---- the panel is already open, and the box is a <textarea> ----
  w = world({ alreadyOpen: true, textarea: true });
  const again = await load(w).askVideo("q?");
  assert.ok(again.includes("Lens Correction"), again);
  assert.equal(w.box._v, "q?", "typed through the textarea's native value setter");
  assert.ok(w.sim.sent && w.sim.how === "button", "and sent");

  // ---- the refusals ----
  await assert.rejects(() => load(world({ withButton: false })).askVideo("hi there"), /no “Ask” button/);
  await assert.rejects(() => load(world()).askVideo("   "), /needs the question/);
  await assert.rejects(() => load(world({ answers: false })).askVideo("will it answer?"), /No answer appeared/);

  console.log(JSON.stringify({ reply }));
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
