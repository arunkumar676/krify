// Runs the REAL transcript code of extension/context/content.js (the helpers and readTranscript, cut out of the file by
// their comments) on a fake YouTube page: a "Show transcript" button that fills the panel, 120 timed lines, a chapter list.
// Prints one JSON line the Python check (checks/transcript_check.py) reads; any failed assertion exits non-zero.
// Needs only Node. It checks the grouping into ~30 s parts, the outline with chapters, from/to, whole, the cache (one click
// per video), closing the panel, the "read so far" lines, and the refusals. It can't know YouTube's real HTML: that needs
// a real watch page.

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
const helpers = cut("// ---------- a YouTube video's transcript (read_transcript) ----------", "  function articleHead(a) {");
const method = cut("    async readTranscript(", "    // Google Sheets: name of the open sheet tab");

const clock = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

function fakePage({ withButton = true, host = "www.youtube.com", pathname = "/watch" } = {}) {
  const state = { clicks: 0, closed: false, open: false };
  const segments = Array.from({ length: 120 }, (_, i) => ({ innerText: `${clock(i * 5)}\nsegment ${i} talks about the iPhone camera and more words` }));
  const chapters = [["0:00", "Intro"], ["3:57", "Camera Settings"], ["8:04", "Editing Workflow"], ["3:57", "Camera Settings"]]
    .map(([at, title]) => ({ innerText: `${at}\n${title}\n1 minute` }));
  const button = { textContent: " Show transcript ", getAttribute: () => "", click() { state.clicks++; state.open = true; } };
  const document = {
    title: "(302) The BEST iPhone Camera Settings - YouTube",
    querySelectorAll(sel) {
      if (sel.includes("ytd-transcript-segment-renderer")) return state.open ? segments : [];
      if (sel.includes("ytd-macro-markers-list-item-renderer")) return chapters;
      if (sel.includes("tp-yt-paper-button")) return withButton ? [button] : [];
      return [];
    },
    querySelector(sel) {
      if (sel.includes("#visibility-button")) return { click() { state.closed = true; } };
      if (sel === "video") return { duration: 900 };
      return null;
    },
  };
  const location = { search: "?v=abc123", pathname, hostname: host };
  return { document, location, state };
}

function load(page) {
  const win = {};
  const fn = new Function("document", "location", "window", "top", "squash", "sleep", "URLSearchParams",
    `${helpers}\nconst api = {\n${method}\n};\nreturn api;`);
  const squash = (text) => String(text || "").replace(/\s+/g, " ").trim();
  return fn(page.document, page.location, win, win, squash, () => Promise.resolve(), URLSearchParams);
}

(async () => {
  // ---- a normal watch page ----
  const page = fakePage();
  const api = load(page);
  const outline = await api.readTranscript();
  assert.match(outline, /^\[Transcript\] "The BEST iPhone Camera Settings" – 15:00 · about \d+ words · 20 parts of ~30 s/);
  assert.match(outline, /Chapters: 0:00 Intro \[t1\] · 3:57 Camera Settings \[t8\] · 8:04 Editing Workflow \[t17\]/, "chapters, once each, with their parts");
  assert.match(outline, /\[Transcript read so far: 0 of 20 parts \(0%\) – next unread: t1\./);
  assert.equal(page.state.clicks, 1, "the button was clicked once");
  assert.ok(page.state.closed, "the panel is closed after reading (its lines would flood the page view)");

  const some = await api.readTranscript(1, 3);
  assert.match(some, /\[t1\] 0:00 segment 0 /);
  assert.match(some, /\[t3\] 1:00 /);
  assert.ok(!some.includes("[t4]"));
  assert.match(some, /\[Transcript read so far: 3 of 20 parts \(15%\) – next unread: t4\./);

  const whole = await api.readTranscript(4, null, true);
  assert.match(whole, /\[End of the transcript\.\]/);
  assert.match(whole, /\[Transcript read so far: all 20 parts – the whole transcript\.\]/);
  assert.equal(page.state.clicks, 1, "the second and third read use the saved text: no second click");

  // ---- the refusals ----
  await assert.rejects(() => load(fakePage({ withButton: false })).readTranscript(), /no .Show transcript. button/);
  await assert.rejects(() => load(fakePage({ host: "www.google.com", pathname: "/search" })).readTranscript(), /YouTube video page/);

  console.log(JSON.stringify({ outline, some, whole }));
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
