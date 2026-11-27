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
