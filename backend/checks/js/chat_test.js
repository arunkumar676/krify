// Runs the REAL chat bot detection of extension/context/content.js (chatWidget and its word lists, cut out of the file by
// their comments) on fake numbered elements and frames. Prints one JSON line the Python check (checks/chat_check.py)
// reads; any failed assertion exits non-zero. Needs only Node. It can't know a real site's HTML: that needs a real page.

const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");

const src = fs.readFileSync(path.join(__dirname, "..", "..", "..", "extension", "context", "content.js"), "utf8");
const a = src.indexOf("  // ---------- the site's own chat bot ----------");
const b = src.indexOf("  // A rough page type", a);
assert.ok(a >= 0 && b > a, "chat bot section markers not found in content.js");
// chatWidget also uses the open-chat-window helpers of the ask_site_bot section (chatBox, chatPanel, botBoxName).
const c = src.indexOf("  // ---------- asking the site's own chat bot (ask_site_bot) ----------");
const d = src.indexOf("  function articleHead(a) {", c);
assert.ok(c >= 0 && d > c, "ask_site_bot section markers not found in content.js");
const code = src.slice(a, b) + src.slice(c, d);

// el: { tag, text, href, role, aria, id, cls, float } → a numbered element as numberElements makes it.
let nextId = 0;
function item({ tag = "BUTTON", text = "", href = null, role = null, aria = null, id = "", cls = "", float = false, expanded = null }) {
  const attrs = { href, role, "aria-label": aria, title: null, name: null, "aria-expanded": expanded };
  const el = { tagName: tag, id, className: cls, float, getAttribute: (k) => attrs[k] ?? null };
  const kind = tag === "A" ? "link" : "button";
  nextId += 1;
  return { id: nextId, el, text: `${kind} "${text}"` };
}

// An open chat window: a text box with this placeholder inside a panel (role: "dialog", or "" = a plain box) with a heading.
function chatWindow({ placeholder = "Ask me anything...", role = "dialog", heading = "IndiGo 6Eskai" } = {}) {
  const panel = {
    tagName: "DIV", parentElement: null, isShell: !!role, getAttribute: (k) => (k === "role" ? role || null : null),
    querySelectorAll: () => [{ textContent: heading }],
  };
  return {
    tagName: "TEXTAREA", disabled: false, readOnly: false, parentElement: panel, getClientRects: () => [1],
    getAttribute: (k) => (k === "placeholder" ? placeholder : null),
  };
}

// frames: [{ src, title, name, id, w, h, shown }] in the page; inFrame: the frame's own address (a widget's frame).
// boxes: text boxes on the page (chatWindow()).
function detect(numbered, { frames = [], inFrame = null, boxes = [] } = {}) {
  const els = frames.map((f) => ({
    tagName: f.tag || "IFRAME", src: f.src || "", title: f.title || "", name: f.name || "", id: f.id || "",
    shown: f.shown !== false, getBoundingClientRect: () => ({ width: f.w ?? 60, height: f.h ?? 60 }),
  }));
  const top = {};
  const window = inFrame ? {} : top;
  const location = inFrame ? new URL(inFrame) : new URL("https://www.example.com/");
  const document = { body: {}, documentElement: {}, querySelectorAll: (sel) => (sel.includes("textarea") ? boxes : els) };
  const floating = (el) => el.float;
  const isRendered = (el) => el.shown;
  const squash = (t) => String(t || "").replace(/\s+/g, " ").trim();
  const getComputedStyle = () => ({ position: "static" });
  // Stand-ins for content.js's component-aware helpers (site_bot_test.js tests a box inside a component).
  const parentOf = (el) => el.parentElement || null;
  const deepAll = (sel, root = document) => (root === document ? document.querySelectorAll(sel) : root.querySelectorAll?.(sel) || []);
  const closestDeep = (el) => { for (let p = el; p; p = parentOf(p)) if (p.isShell) return p; return null; };
  const shadowOf = () => null;
  const run = new Function("window", "top", "location", "document", "floating", "isRendered", "numbered", "squash",
    "getComputedStyle", "deepAll", "parentOf", "closestDeep", "shadowOf", `${code}\nreturn chatWidget(numbered);`);
  return run(window, top, location, document, floating, isRendered, numbered, squash, getComputedStyle,
    deepAll, parentOf, closestDeep, shadowOf);
}

const out = {};

// 1. Amazon: "Open Rufus panel" sits next to the search box (not floating) – still found, named. The "Echo & Alexa"
//    menu link and a menu "Help" link are not bots.
{
  const rufus = item({ text: "Open Rufus panel" });
  const echo = item({ tag: "A", text: "Echo & Alexa", href: "/alexa" });
  const help = item({ tag: "A", text: "Customer Service & Help", href: "/help" });
  const got = detect([echo, help, rufus]);
  assert.deepEqual(got, { name: "Amazon Alexa", ids: [rufus.id] });
  out.amazon = got;
}

// 1b. Amazon renamed it "Open Alexa panel"; its code names still say "rufus". Still found, by either.
{
  const alexa = item({ text: "Open Alexa panel", cls: "nav-rufus-disco" });
  assert.deepEqual(detect([alexa]), { name: "Amazon Alexa", ids: [alexa.id] });
  out.amazon_alexa = true;
}

// 1c. The chat is open: its button says "Close Alexa panel" (expanded) and the panel's own buttons match "rufus" in
//     their code names. No button to click (a click would close it), and never "Alexa overflow menu" (the real miss).
{
  const close = item({ text: "Close Alexa panel", cls: "nav-rufus-disco", expanded: "true" });
  const overflow = item({ text: "Alexa overflow menu", cls: "rufus-overflow" });
  const thumbs = item({ text: "thumbs up feedback", cls: "rufus-feedback" });
  assert.deepEqual(detect([close, overflow, thumbs]), { name: "Amazon Alexa", ids: [], open: true });
  out.amazon_open = true;
}

// 2. A floating "Chat with us" bubble with no company: found, name "chat".
{
  const bubble = item({ text: "", aria: "Open chat", float: true });
  assert.deepEqual(detect([bubble]), { name: "chat", ids: [bubble.id] });
  out.bubble = true;
}

// 3. Vague words in the page itself (a "Support" button in the header, not floating): not a bot.
{
  assert.equal(detect([item({ text: "Support" }), item({ text: "Chat" })]), "");
  out.vague_not_floating = true;
}

// 4. Strong words but a LINK (goes to another page): not a bot.
{
  assert.equal(detect([item({ tag: "A", text: "Try our AI assistant", href: "/ai" })]), "");
  out.strong_link = true;
}

// 5. A known company's frame (Intercom's launcher has no src, only a name/title), shown → named; hidden → nothing.
{
  assert.deepEqual(detect([], { frames: [{ name: "intercom-launcher-frame", title: "Intercom live chat" }] }),
    { name: "Intercom", ids: [] });
  assert.equal(detect([], { frames: [{ name: "intercom-frame", w: 0, h: 0 }] }), "");
  assert.equal(detect([], { frames: [{ src: "https://widget.intercom.io/x", shown: false }] }), "");
  out.vendor_frame = true;
}

// 6. Company frame AND a floating button on the page: the company's name, the page's button.
{
  const bubble = item({ text: "Need help?", float: true });
  assert.deepEqual(detect([bubble], { frames: [{ src: "https://static.zdassets.com/web_widget/x" }] }),
    { name: "Zendesk", ids: [bubble.id] });
  out.vendor_and_button = true;
}

// 7. Inside a chat company's own frame: its button opens the chat.
{
  const open = item({ text: "Open messaging window" });
  assert.deepEqual(detect([open], { inFrame: "https://embed.tawk.to/abc/default" }), { name: "Tawk.to", ids: [open.id] });
  out.own_frame = true;
}

// 8. Clearly named first, at most two: a strong header button and two floating bubbles → the strong one first.
{
  const s = item({ text: "Ask AI" });
  const f1 = item({ text: "Chat", float: true });
  const f2 = item({ text: "Support", float: true });
  const got = detect([f1, f2, s]);
  assert.deepEqual(got.ids, [s.id, f1.id]);
  out.order = true;
}

// 8b. IndiGo: 6Eskai is ALREADY OPEN as a dialog with "Ask me anything..." and nothing named "chat" around it – it is
//     the bot, open (Krify once closed it as an obstacle). The dialog's heading names it.
{
  assert.deepEqual(detect([item({ text: "Close" })], { boxes: [chatWindow()] }), { name: "IndiGo 6Eskai", ids: [], open: true });
  out.open_window = true;
}

// 8c. Not every box is a chat window: a newsletter box in a dialog, a search box, "Ask me anything" outside any panel.
{
  assert.equal(detect([], { boxes: [chatWindow({ placeholder: "Your email address" })] }), "");
  assert.equal(detect([], { boxes: [chatWindow({ placeholder: "Search flights" })] }), "");
  assert.equal(detect([], { boxes: [chatWindow({ role: "" })] }), "", "a chat-like box outside any dialog / side panel");
  out.not_a_window = true;
}

// 9. Nothing chat-like: "".
{
  assert.equal(detect([item({ text: "Add to cart" }), item({ text: "Back to top", float: true })]), "");
  out.none = true;
}

console.log(JSON.stringify(out));
