// Krify's bridge to YOUR website. Runs only on the sites listed in manifest.json → content_scripts → matches.
//
// The website posts a message to its own window (e.g. when the user clicks a button):
//   window.postMessage({ source: "my-site", type: "krify-fill", text: "Create invoice for ACME" }, location.origin);
// This script checks it and hands the text to the Krify side panel of THIS tab, which puts it in the task box.
// Nothing is started from here: the user reads the text and presses Send, so the password guard, plan approval and
// Allow/Block all apply as usual.
//
// The page gets one answer back, so it can show "open Krify first" instead of failing silently:
//   { source: "krify", type: "krify-fill-result", ok: true }
//   { source: "krify", type: "krify-fill-result", ok: false, reason }
//   reason: "empty" | "too-long" | "panel-closed" (no Krify panel open on this tab) | "reload-page" (extension was reloaded)
//
// Never put a password or token in `text`: the task box goes to the AI provider and is kept in the task history.
//
// And back: under each answer the side panel shows a "Send to CRM" button (only on a tab with this bridge). Nothing is sent
// until the user clicks it; then the panel sends the answer here and it is posted to the page, which listens with
// window.addEventListener("message", …):
//   { source: "krify", type: "krify-answer", status: "done", text }
// (`status` may also be "ask" | "error" | "stopped" – the panel only sends "done" today.) `text` is written for a person
// (a sentence, maybe bullets) and may contain whatever Krify read: treat it as untrusted text (React escapes it; never put
// it in innerHTML).
(() => {
  const FROM_PAGE = "my-site"; // `source` the website writes
  const FILL = "krify-fill"; // `type` of the message that fills the task box
  const REPLY = "krify-fill-result";
  const MAX_TEXT = 2000; // the side panel enforces the same limit
  const ANSWER = "krify-answer"; // `type` of what the page is told when the user sends it an answer
  const PING = "krify-ping"; // the panel asks whether this tab has a bridge
  const STATUSES = ["done", "ask", "error", "stopped"];

  const reply = (ok, reason) =>
    window.postMessage({ source: "krify", type: REPLY, ok, ...(ok ? {} : { reason }) }, location.origin);

  window.addEventListener("message", async (event) => {
    // Only the page itself: not an embedded frame, not another window. Anything that isn't our message is ignored
    // without an answer (React DevTools and other scripts post here all the time).
    if (event.source !== window || event.origin !== location.origin) return;
    const data = event.data;
    if (!data || typeof data !== "object" || data.source !== FROM_PAGE || data.type !== FILL) return;

    const text = typeof data.text === "string" ? data.text.trim() : "";
    if (!text) return reply(false, "empty");
    if (text.length > MAX_TEXT) return reply(false, "too-long");
    try {
      const answer = await chrome.runtime.sendMessage({ type: FILL, text });
      reply(answer?.ok === true, answer?.reason || "panel-closed");
    } catch (error) {
      reply(false, /context invalidated/i.test(error?.message) ? "reload-page" : "panel-closed");
    }
  });

  // From the side panel of this tab (chrome.tabs.sendMessage reaches only this tab). A ping tells the panel this tab has a
  // bridge (it then shows "Send to CRM" under an answer); an answer is handed to the page and confirmed.
  chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
    if (sender.id !== chrome.runtime.id) return;
    if (message?.type === PING) {
      sendResponse({ ok: true });
    } else if (message?.type === ANSWER) {
      if (!STATUSES.includes(message.status) || typeof message.text !== "string") return sendResponse({ ok: false });
      window.postMessage({ source: "krify", type: ANSWER, status: message.status, text: message.text }, location.origin);
      sendResponse({ ok: true });
    }
  });
})();
