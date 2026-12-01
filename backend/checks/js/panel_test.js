// The real sidepanel.js, driven like a user (checks/login_js_check.py). Writes its findings into <pre id="result">.
const out = {};
try {
  await import("/extension/sidepanel/sidepanel.js");
  const $ = (id) => document.getElementById(id);
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const USER = "member@example.com", PASS = "s3cret-pw";
  await wait(300); // connect() reads the storage, then "opens" the fake socket

  // Saved logins: the form, the list (a masked username, never the password), the validation messages.
  $("loginUseSite").click();
  await wait(50);
  out.useSite = $("loginSite").value;
  $("loginSite").value = "https://www.Members.Example.com/login";
  $("loginUser").value = USER;
  $("loginPass").value = PASS;
  $("loginSave").click();
  await wait(100);
  out.saved = {
    store: JSON.parse(JSON.stringify(window.__store.logins || {})),
    list: [...document.querySelectorAll("#loginList li")].map((li) => li.textContent),
    note: $("loginNote").textContent,
    fieldsCleared: $("loginUser").value === "" && $("loginPass").value === "",
  };
  $("loginSite").value = "localhost"; $("loginUser").value = USER; $("loginPass").value = PASS;
  $("loginSave").click();
  await wait(100);
  out.badSite = $("loginNote").textContent;
  $("loginSite").value = "a.example.com"; $("loginUser").value = ""; $("loginPass").value = PASS;
  $("loginSave").click();
  await wait(100);
  out.noUser = $("loginNote").textContent;
  $("loginPass").value = "";

  // A task with a password in it is NOT sent.
  const tasks = () => window.__sent.filter((m) => m.type === "task");
  const risky = ["log in with password: abc12345", "my password is hunter2 please sign in", "pwd=Tr0ub4dor then open the site",
                 "passcode: 99887766"];
  const fine = ["the password is wrong, reset it", "password is required on this form", "open the page and reset my password",
                "change password for the demo site", "find the password policy page"];
  out.guard = [];
  out.guardOpensLogins = true;
  for (const text of [...risky, ...fine]) {
    $("taskInput").value = text;
    $("startBtn").click();
    await wait(60);
    const sent = tasks().length > 0;
    out.guard.push({ text, sent });
    // A text that was not sent switches to the Saved logins screen (a task that is sent goes back to the chat).
    if (!sent) out.guardOpensLogins = out.guardOpensLogins && !$("loginsView").hidden;
    if (sent) { // a task that went through put the panel in "busy": reset for the next one
      window.__sent.length = 0;
      window.__ws.onmessage({ data: JSON.stringify({ type: "done", text: "ok" }) });
      await wait(60);
    }
  }
  out.guardMessage = [...document.querySelectorAll(".entry.error")].map((e) => e.textContent).at(-1) || "";

  // A normal task carries the list of SITES with a saved login – never the username or the password.
  window.__sent.length = 0;
  $("taskInput").value = "open youtube and play the video at 2x speed";
  $("startBtn").click();
  await wait(200);
  const task = tasks()[0];
  out.task = { text: task?.text, logins: task?.logins, keys: Object.keys(task || {}).sort(),
               leaks: JSON.stringify(task || {}).includes(PASS) || JSON.stringify(task || {}).includes(USER) };

  // The server asks the user to sign in: a Continue button, which answers with the normal "task" message.
  window.__ws.onmessage({ data: JSON.stringify({ type: "ask_login", text: "This data is for members. Please sign in on this page, then press Continue." }) });
  await wait(200);
  const button = document.querySelector(".entry.ask.login button.go");
  out.ask = { hasButton: !!button, label: button?.textContent, question: document.querySelector(".entry.ask.login")?.textContent || "",
              inputEnabled: !$("taskInput").disabled };
  window.__sent.length = 0;
  button?.click();
  await wait(200);
  out.continued = { sent: tasks().map((m) => ({ text: m.text, logins: m.logins })), buttonGone: !document.querySelector(".entry.ask.login button.go") };

  // Remove a saved login.
  document.querySelector("#loginList li button").click();
  await wait(100);
  out.removed = { sites: Object.keys(window.__store.logins || {}), note: $("loginNote").textContent };

  // Text from the user's own website (the bridge's { type: "krify-fill" }): goes in the task box, is never sent, only this
  // panel's own tab (?tab=1) may fill it, and the text is never read as HTML. The panel is busy here: filling still works.
  const fire = (message, sender = { tab: { id: 1 } }) => {
    let reply;
    for (const listener of window.__onMessage) listener(message, sender, (r) => (reply = r));
    return reply;
  };
  const fill = (text, sender) => fire({ type: "krify-fill", text }, sender);
  const box = () => $("taskInput").value;
  window.__sent.length = 0;
  $("taskInput").value = "";
  out.fill = { listeners: window.__onMessage.length };
  out.fill.first = [fill("Create invoice for ACME"), box()];
  out.fill.second = [fill("  Create invoice for Globex  "), box()]; // the page's own earlier text is replaced
  $("taskInput").value = "my own note";
  out.fill.keepsTyped = [fill("Third"), box()];
  out.fill.noDuplicate = [fill("Third"), box()];
  $("taskInput").value = "";
  out.fill.otherTab = [fill("from another tab", { tab: { id: 2 } }), box()];
  out.fill.noTab = [fill("from the background", {}), box()];
  out.fill.otherType = [fire({ type: "something-else", text: "x" }), box()];
  out.fill.empty = [fill("   "), box()];
  out.fill.notText = [fill({ a: 1 }), box()];
  out.fill.tooLong = [fill("a".repeat(2001)), box()];
  out.fill.maxLength = [fill("b".repeat(2000)), box().length];
  $("taskInput").value = "";
  out.fill.html = [fill('<img src=x onerror="window.__xss=1">'), box(), !!document.querySelector("img[src=x]"), !!window.__xss];
  out.fill.tasksSent = window.__sent.filter((m) => m.type === "task").length;

  // Opening the chat with a long prompt (the bridge's { type: "krify-open-chat" }): the PROMPT goes into the address of a new
  // tab that Krify opens itself – never through the task box or the AI – and only the short task text is put in the box.
  // Same gates as a fill: this panel's own tab only, never sent, never read as HTML. Answered once the tab is open.
  const openChat = async (message, sender = { tab: { id: 1 } }) => {
    window.__created = [];
    let reply; // (fire() reads the answer straight away; this one arrives after the tab is open)
    for (const listener of window.__onMessage) listener({ type: "krify-open-chat", ...message }, sender, (r) => (reply = r));
    await wait(40);
    return reply;
  };
  const PROMPT = "You are an expert.\nTarget: Ünï 😀 & co = 100%?#\n1. Do it.";
  const CHAT = "https://chatgpt.com/?q=";
  $("taskInput").value = "";
  window.__sent.length = 0;
  const answers = {};
  answers.ok = [await openChat({ prompt: PROMPT, task: "Read the answer" }), [...window.__created], box()];
  $("taskInput").value = "";
  answers.noTask = [await openChat({ prompt: PROMPT }), window.__created.length, box()];
  $("taskInput").value = "my own note";
  answers.keepsTyped = [await openChat({ prompt: PROMPT, task: "Read the answer" }), box()];
  $("taskInput").value = "";
  answers.otherTab = [await openChat({ prompt: PROMPT, task: "x" }, { tab: { id: 2 } }), window.__created.length, box()];
  answers.noTab = [await openChat({ prompt: PROMPT }, {}), window.__created.length];
  answers.empty = [await openChat({ prompt: "   " }), window.__created.length];
  answers.notString = [await openChat({ prompt: { a: 1 } }), window.__created.length];
  answers.noPrompt = [await openChat({ task: "only a task" }), window.__created.length, box()];
  answers.tooLong = [await openChat({ prompt: "a".repeat(4001) }), window.__created.length];
  // Short in characters but not in the address: every "é" becomes six characters once encoded, and a longer address than
  // ~6000 characters is refused by the site's reverse proxy (HTTP 414) – on the very page this opens.
  answers.addressTooLong = [await openChat({ prompt: "é".repeat(2000) }), window.__created.length];
  answers.taskTooLong = [await openChat({ prompt: "p", task: "t".repeat(2001) }), window.__created.length, box()];
  window.__createFails = true;
  answers.chromeRefuses = [await openChat({ prompt: PROMPT, task: "Read the answer" }), box()];
  window.__createFails = false;
  answers.html = [await openChat({ prompt: '<img src=x onerror="window.__xss=1">', task: "<b>bold</b>" }), box(),
    !!document.querySelector("img[src=x]"), !!window.__xss];
  answers.tasksSent = window.__sent.filter((m) => m.type === "task").length;
  answers.expectedUrl = CHAT + encodeURIComponent(PROMPT);
  out.chat = answers;

  // An answer gets a "Send to CRM" button when this panel's tab has the bridge (a ping says so); nothing is sent to the page
  // until the click. Everything the panel tells its tab is collected in window.__toTab.
  const server = (message) => window.__ws.onmessage({ data: JSON.stringify(message) });
  const toTab = () => window.__toTab.splice(0).map((t) => [t.tabId, t.message.type, t.message.status, t.message.text]);
  const buttons = () => [...document.querySelectorAll(".entry.done button.to-site")];
  $("newBtn").click(); // a clean chat
  window.__bridge = "present";
  window.__toTab = [];
  out.site = {};
  server({ type: "done", text: "Created invoice 42\n· used 1.2k tokens (3 requests)" });
  await wait(80);
  out.site.first = { traffic: toTab(), buttons: buttons().map((b) => b.textContent), entry: buttons()[0]?.parentElement.firstChild?.textContent || buttons()[0]?.parentElement.textContent };
  buttons()[0].click();
  await wait(80);
  out.site.clicked = { traffic: toTab(), label: buttons()[0].textContent, disabled: buttons()[0].disabled };

  // No bridge on the tab (Krify on another site): no button, nothing sent.
  window.__bridge = "none";
  server({ type: "done", text: "Answer on another site" });
  await wait(80);
  out.site.noBridge = { buttons: buttons().length, traffic: toTab().map((t) => t[1]) };

  // The tab left the CRM between the answer and the click: the button says so and can be pressed again.
  window.__bridge = "present";
  server({ type: "done", text: "Fourth answer" });
  await wait(80);
  toTab();
  window.__bridge = "none";
  buttons()[1].click();
  await wait(80);
  out.site.failed = { label: buttons()[1].textContent, disabled: buttons()[1].disabled, traffic: toTab().map((t) => t[1]) };
  window.__bridge = "present";
  buttons()[1].click();
  await wait(80);
  out.site.retried = { label: buttons()[1].textContent, traffic: toTab() };

  // A question, an error and a stop are never sent to the page, and have no button.
  server({ type: "ask", text: "Which customer?" });
  server({ type: "error", text: "Something broke" });
  server({ type: "stopped" });
  await wait(80);
  out.site.others = { buttons: buttons().length, traffic: toTab() };
  out.site.html = [...document.querySelectorAll(".entry.done")].map((e) => e.textContent);

  // Which saved login covers a page: the site itself or a parent domain – never a look-alike name or a bare TLD.
  const logins = await import("/extension/tools/logins.js");
  window.__store.logins = { "example.com": { username: "u1", password: "p1" }, "other.org": { username: "u2", password: "p2" } };
  const who = async (host) => (await logins.loginFor(host))?.username ?? null;
  out.match = {
    exact: await who("example.com"), sub: await who("members.example.com"), www: await who("www.example.com"),
    deep: await who("a.b.other.org"), lookalike: await who("notexample.com"), suffix: await who("example.com.evil.io"),
    tld: await who("com"), empty: await who(""), url: await who("https://Members.Example.com/x"),
    mask: [logins.maskUser("santhosh@krify.com"), logins.maskUser("ab"), logins.maskUser("x"), logins.maskUser("a-very-long-user-name@x.io")],
    siteOf: [logins.siteOf("https://www.Example.com/a?b=1"), logins.siteOf("Example.com"), logins.siteOf(""), logins.siteOf("http://")],
  };
} catch (error) {
  out.crash = String((error && error.stack) || error);
}
const pre = document.createElement("pre");
pre.id = "result";
pre.textContent = JSON.stringify(out);
document.body.append(pre);
