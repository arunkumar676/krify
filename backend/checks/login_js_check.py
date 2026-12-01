"""In-browser sign-in check: the REAL extension code in headless Chrome (no extension install, no server).

1) extension/context/content.js – fillLogin (the saved-login typing), loginWall (the "for members" notice) and the
   masking: the username and password are typed into the right boxes and the right button is pressed, nothing is typed
   into a newsletter or search box, and neither value is ever in the result, an error or the page view the AI is sent.
2) extension/sidepanel/sidepanel.js with a stubbed chrome API and a fake socket: the Saved logins form and list, the
   refusal to send a task that holds a password, the site list (never a login) sent with a task, and the
   "I've signed in – continue" button.
3) extension/context/bridge.js (a website's `postMessage` → the panel) and the panel's side of it: text goes in the task
   box and is never sent, only this panel's own tab may fill it, the text is never read as HTML, and the page hears
   back why a fill didn't work.
   And back: an answer gets a "Send to CRM" button (only on a tab with the bridge), and only the click posts it to the page.
4) A long prompt that must reach a chat UNCHANGED: the bridge's `krify-open-chat` makes the panel open the chat itself with the
   prompt in the address (never typed by the AI, never in the task box), and a newline typed into a rich-text box is a soft
   line break (content.js `type`, realinput.js `realType`) so the text lands as ONE input instead of one block / one sent
   message per line.
Skipped (exit 0) when there is no Chrome. Prints "ok" lines (the run.py job fails on any assertion)."""

import functools
import html
import http.server
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]  # the repository: extension/ and backend/
PAGE = HERE / "js" / "login_page.html"
USER, PASS = "member@example.com", "s3cret-pw"

chrome = next((path for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome")
               if (path := shutil.which(name))), None)
if not chrome:
    print("skip: no Chrome / Chromium found – the in-page checks were not run")
    sys.exit(0)



def result_of(url):
    """Open the page in headless Chrome and return the JSON its script wrote into <pre id="result">."""
    with tempfile.TemporaryDirectory() as profile:
        run = subprocess.run(
            [chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-extensions", f"--user-data-dir={profile}",
             "--allow-file-access-from-files", "--virtual-time-budget=20000", "--dump-dom", url],
            capture_output=True, text=True, timeout=120)
    match = re.search(r'<pre id="result">(.*?)</pre>', run.stdout, re.S)
    assert match, f"the test page produced no result (Chrome exit {run.returncode}):\n{run.stdout[-1500:]}\n{run.stderr[-1500:]}"
    data = json.loads(html.unescape(match.group(1)))
    assert "crash" not in data, data["crash"]
    return data


out = result_of(PAGE.as_uri())
typing = result_of(PAGE.with_name("typing_page.html").as_uri())

# 1. one-page sign-in
one = out["one"]
assert one["result"]["ok"], one
assert (one["user"], one["pass"]) == (USER, PASS), "both boxes filled"
assert one["search"] == "", "the header's search box is not a sign-in box"
assert one["clicked"] == "login", f'pressed {one["clicked"]!r}, not "Log in"'
assert sorted(one["marked"]) == ["p", "u"], "both boxes are marked secret"
assert 'Filled the username and the password' in one["result"]["value"] and 'clicked "Log in"' in one["result"]["value"]
assert not one["leaks_in_result"], "the result must not contain the login"
assert not one["leaks_in_page_view"], f'the AI would see: {one["seen_by_ai"]}'
boxes = [t for t in one["seen_by_ai"] if t.startswith("input")]
assert any("password" in t and '(value: "••••")' in t for t in boxes), boxes
assert any("email" in t and '(value: "••••")' in t for t in boxes), f"the username is hidden too: {boxes}"
print("ok: one-page sign-in fills both boxes, presses Log in (not Create account), and the AI sees only ••••")

# 2. two-step
two = out["two"]
assert two["result"]["ok"] and two["email"] == USER and two["clicked"] == "next", two
assert "the username" in two["result"]["value"] and "password" not in two["result"]["value"] and not two["leaks_in_result"]
print("ok: two-step sign-in fills the username and presses Next")

# 3. newsletter / 4. nothing
news = out["newsletter"]
assert not news["result"]["ok"] and news["email"] == "" and news["clicked"] == "", news
assert "No sign-in form" in news["result"]["error"]
assert not out["none"]["ok"] and "No sign-in form" in out["none"]["error"]
for result in (news["result"], out["none"]):
    assert USER not in json.dumps(result) and PASS not in json.dumps(result)
print("ok: nothing is typed into a newsletter box or a page without a sign-in form")

# 5. the wall
assert out["wall"].startswith("The database is for members"), out["wall"]
assert out["no_wall_in_menus"] == "", f'menus / header / footer are not a wall: {out["no_wall_in_menus"]!r}'
assert "sign in to download" in out["wall_sign_in"].lower(), out["wall_sign_in"]
print("ok: login wall found in the page's text, not in menus, header or footer")

# 6. masking
masked = out["masking"]
assert PASS not in json.dumps(masked), masked
assert sum('(value: "••••")' in t for t in masked) == 2, f"a password box and a current-password box are hidden: {masked}"
assert any('"hello world"' in t for t in masked), f"an ordinary box still shows its value: {masked}"
print("ok: password boxes are hidden from the page view, ordinary boxes are not")


# ---------- the side panel ----------
def panel_page():
    """sidepanel.html's own markup + the stubs + the driver script, as one page served from memory."""
    body = re.search(r"<body>(.*)</body>", (ROOT / "extension/sidepanel/sidepanel.html").read_text(encoding="utf-8"), re.S).group(1)
    body = re.sub(r"<script\b.*?</script>", "", body, flags=re.S)
    return ("<!doctype html><html><head><meta charset=utf-8><base href=/extension/sidepanel/>"
            "<link rel=stylesheet href=sidepanel.css></head><body>" + body +
            "<script src=/backend/checks/js/panel_stubs.js></script>"
            "<script type=module src=/backend/checks/js/panel_test.js></script></body></html>").encode()


class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/__panel__"):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(panel_page())
        else:
            super().do_GET()

    def log_message(self, *_):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(ROOT)))
threading.Thread(target=server.serve_forever, daemon=True).start()
try:
    base = f"http://127.0.0.1:{server.server_address[1]}"
    panel = result_of(f"{base}/__panel__?tab=1")
    bridge = result_of(f"{base}/backend/checks/js/bridge_page.html")
    realtype = result_of(f"{base}/backend/checks/js/realtype_page.html")
finally:
    server.shutdown()

assert panel["useSite"] == "members.example.com", panel["useSite"]
saved = panel["saved"]
assert saved["store"] == {"members.example.com": {"username": USER, "password": PASS}}, saved["store"]
assert len(saved["list"]) == 1 and "members.example.com" in saved["list"][0] and "m•" in saved["list"][0], saved["list"]
assert PASS not in json.dumps(saved["list"]) and USER not in saved["list"][0], "the list shows neither the password nor the full username"
assert saved["fieldsCleared"] and "Saved the login for members.example.com" in saved["note"], saved
assert "Enter the site" in panel["badSite"] and "Enter the username" in panel["noUser"], (panel["badSite"], panel["noUser"])
print("ok: Saved logins – save (site cleaned up), masked list, fields cleared, validation messages")

for item in panel["guard"]:
    risky = item["text"] in ("log in with password: abc12345", "my password is hunter2 please sign in",
                             "pwd=Tr0ub4dor then open the site", "passcode: 99887766")
    assert item["sent"] is not risky, f'{"a password was SENT" if risky else "a harmless task was blocked"}: {item["text"]!r}'
assert "NOT sent" in panel["guardMessage"] and "Saved logins" in panel["guardMessage"] and panel["guardOpensLogins"]
print("ok: a task with a password in it is not sent (and points to Saved logins); look-alike sentences still go")

task = panel["task"]
assert task["text"] == "open youtube and play the video at 2x speed" and task["logins"] == ["members.example.com"], task
assert not task["leaks"] and task["keys"] == ["location", "logins", "model", "text", "type"], task
print("ok: a task carries only the SITES that have a saved login – never a username or password")

ask = panel["ask"]
assert ask["hasButton"] and "I've signed in" in ask["label"] and "members" in ask["question"] and ask["inputEnabled"], ask
cont = panel["continued"]
assert cont["sent"] == [{"text": "I've signed in – continue.", "logins": ["members.example.com"]}] and cont["buttonGone"], cont
print("ok: ask_login shows the Continue button, which answers with a normal task message")

assert panel["removed"]["sites"] == [] and "Removed the login for members.example.com" in panel["removed"]["note"], panel["removed"]
print("ok: Remove deletes the saved login")

m = panel["match"]
assert (m["exact"], m["sub"], m["www"], m["deep"], m["url"]) == ("u1", "u1", "u1", "u2", "u1"), m
assert m["lookalike"] is None and m["suffix"] is None and m["tld"] is None and m["empty"] is None, f"wrong site's login: {m}"
assert m["mask"][0].startswith("s") and m["mask"][0].endswith("@krify.com") and "santhosh" not in m["mask"][0], m["mask"]
assert all("a-very-long-user-name" not in x for x in m["mask"]) and m["siteOf"] == ["example.com", "example.com", "", ""], m
print("ok: loginFor matches the site or a parent domain only (not look-alikes); the list masks usernames")

# 3. the website → task box bridge
GOOD = [{"type": "krify-fill", "text": "Create invoice for ACME, amount 1200"}]
assert bridge["ok"]["forwarded"] == GOOD, bridge["ok"]  # trimmed, and nothing else added
assert bridge["ok"]["replies"] == [{"source": "krify", "type": "krify-fill-result", "ok": True}], bridge["ok"]
for name in ("devtools", "wrongType", "wrongSource", "notObject"):
    assert bridge[name] == {"forwarded": [], "replies": []}, f"{name}: a message that is not ours must be ignored without an answer: {bridge[name]}"


def refused(name, reason):
    got = bridge[name]
    assert got["forwarded"] == [], f"{name}: nothing may reach the panel: {got}"
    assert got["replies"] == [{"source": "krify", "type": "krify-fill-result", "ok": False, "reason": reason}], (name, got)


for name in ("empty", "noText", "notString"):
    refused(name, "empty")
refused("tooLong", "too-long")
assert bridge["maxLength"]["forwarded"] == [{"type": "krify-fill", "text": "b" * 2000}], "2000 characters is allowed"
assert bridge["panelRefuses"]["replies"][0]["reason"] == "too-long" and not bridge["panelRefuses"]["replies"][0]["ok"], bridge["panelRefuses"]
assert bridge["noAnswer"]["replies"][0]["reason"] == "panel-closed" and bridge["panelClosed"]["replies"][0]["reason"] == "panel-closed"
assert bridge["reloaded"]["replies"][0]["reason"] == "reload-page", bridge["reloaded"]
print("ok: bridge – only our own message is acted on (trimmed, forwarded once), bad text is answered with a reason, the panel's answer reaches the page")

f = panel["fill"]
assert f["listeners"] == 1, f
assert f["first"] == [{"ok": True}, "Create invoice for ACME"], f["first"]
assert f["second"] == [{"ok": True}, "Create invoice for Globex"], f["second"]
assert f["keepsTyped"] == [{"ok": True}, "my own note\nThird"] and f["noDuplicate"] == [{"ok": True}, "my own note\nThird"], (f["keepsTyped"], f["noDuplicate"])
for name in ("otherTab", "noTab", "otherType"):
    assert f[name] == [None, ""], f"{name}: only this panel's own tab may fill the box: {f[name]}"
assert f["empty"] == [{"ok": False, "reason": "empty"}, ""] and f["notText"] == [{"ok": False, "reason": "empty"}, ""], (f["empty"], f["notText"])
assert f["tooLong"] == [{"ok": False, "reason": "too-long"}, ""], f["tooLong"]
assert f["maxLength"] == [{"ok": True}, 2000], f["maxLength"]
assert f["html"] == [{"ok": True}, '<img src=x onerror="window.__xss=1">', False, False], f"the text must stay text: {f['html']}"
assert f["tasksSent"] == 0, "filling the box must never start a task"
print("ok: the panel puts the page's text in the task box – never sent, own tab only, typed text kept, no HTML")

AN = lambda status, text: {"source": "krify", "type": "krify-answer", "status": status, "text": text}
OK = {"ok": True}
for status in ("done", "ask", "error", "stopped"):
    assert bridge["answers"][status] == {"posted": [AN(status, f"text for {status}")], "response": OK}, (status, bridge["answers"][status])
assert bridge["answers"]["multiline"]["posted"] == [AN("done", "Found 3\n- a\n- b\n- <b>c</b>")], bridge["answers"]["multiline"]  # text stays text
assert bridge["answers"]["ping"] == {"posted": [], "response": OK}, "a ping is answered and posts nothing to the page"
for name in ("otherExtension", "otherPing", "noSender", "wrongType", "noMessage"):
    assert bridge["answers"][name] == {"posted": []}, f"{name}: not from this extension / not ours: ignored, no response (undefined drops out of JSON): {bridge['answers'][name]}"
for name in ("wrongStatus", "noStatus", "notText"):
    assert bridge["answers"][name] == {"posted": [], "response": {"ok": False}}, f"{name}: a malformed answer is refused, nothing posted: {bridge['answers'][name]}"
print("ok: bridge – answers a ping, posts a well-formed answer from the side panel to the page (and confirms), refuses/ignores the rest")

site = panel["site"]
first = site["first"]
assert first["traffic"] == [[1, "krify-ping", None, None]], f"only a ping before the click – nothing is sent to the page on its own: {first['traffic']}"
assert first["buttons"] == ["Send to CRM"], first["buttons"]
assert "Created invoice 42" in first["entry"] and "tokens" not in first["entry"], first["entry"]
clicked = site["clicked"]
assert clicked["traffic"] == [[1, "krify-answer", "done", "Created invoice 42"]], f"the click sends the answer, without the token line: {clicked['traffic']}"
assert clicked["label"] == "✓ Sent to CRM" and clicked["disabled"], clicked
assert site["noBridge"] == {"buttons": 1, "traffic": ["krify-ping"]}, f"no bridge on the tab: no button, nothing sent: {site['noBridge']}"
failed = site["failed"]
assert failed["label"] == "Couldn't reach the CRM page – try again" and not failed["disabled"] and failed["traffic"] == ["krify-answer"], failed
retried = site["retried"]
assert retried["label"] == "✓ Sent to CRM" and retried["traffic"] == [[1, "krify-answer", "done", "Fourth answer"]], retried
assert site["others"] == {"buttons": 2, "traffic": []}, f"a question, an error and a stop get no button and send nothing: {site['others']}"
print("ok: an answer gets a Send to CRM button (only where the bridge is); the click – and only the click – hands it to the page")

# 4. a long prompt that must reach a chat unchanged: opening the chat (bridge → panel), and newlines typed into a rich-text box
CHAT_RESULT = "krify-open-chat-result"
OPEN = lambda **message: [{"type": "krify-open-chat", **message}]
op = bridge["open"]
assert op["ok"]["forwarded"] == OPEN(prompt="Research X\nLine two", task="Read the answer"), op["ok"]  # trimmed, newline kept
assert op["ok"]["replies"] == [{"source": "krify", "type": CHAT_RESULT, "ok": True}], op["ok"]
for name in ("noTask", "blankTask", "taskNotString"):
    assert op[name]["forwarded"] == OPEN(prompt="p"), f"{name}: the optional task is only forwarded when it is real text: {op[name]}"
for name in ("empty", "noPrompt", "notString", "textIsNotAPrompt"):
    assert op[name] == {"forwarded": [], "replies": [{"source": "krify", "type": CHAT_RESULT, "ok": False, "reason": "empty"}]}, (name, op[name])
for name in ("tooLong", "taskTooLong"):
    assert op[name] == {"forwarded": [], "replies": [{"source": "krify", "type": CHAT_RESULT, "ok": False, "reason": "too-long"}]}, (name, op[name])
assert op["maxLength"]["forwarded"] == OPEN(prompt="b" * 4000), "4000 characters of prompt are allowed"
assert op["wrongSource"] == {"forwarded": [], "replies": []}, f"only the site's own message is acted on: {op['wrongSource']}"
for name, reason in (("openPanelRefuses", "open-failed"), ("openNoAnswer", "panel-closed"), ("openPanelClosed", "panel-closed"),
                     ("openReloaded", "reload-page")):
    assert bridge[name]["replies"] == [{"source": "krify", "type": CHAT_RESULT, "ok": False, "reason": reason}], (name, bridge[name])
print("ok: bridge – krify-open-chat: only our own message, prompt trimmed with its newlines kept, bad ones answered with a reason")

c = panel["chat"]
url = c["expectedUrl"]
assert url.startswith("https://chatgpt.com/?q=") and "%0A" in url and "%F0%9F%98%80" in url and "%26" in url and "%23" in url, url
assert c["ok"][0] == {"ok": True} and c["ok"][1] == [{"url": url, "active": True, "windowId": 1, "index": 1, "openerTabId": 1}], c["ok"]
assert c["ok"][2] == "Read the answer", f"only the short task is in the box – the prompt travels in the address: {c['ok'][2]!r}"
assert c["noTask"] == [{"ok": True}, 1, ""], c["noTask"]
assert c["keepsTyped"] == [{"ok": True}, "my own note\nRead the answer"], c["keepsTyped"]
assert c["otherTab"] == [None, 0, ""] and c["noTab"] == [None, 0], f"only this panel's own tab may open it: {c['otherTab']} {c['noTab']}"
for name in ("empty", "notString"):
    assert c[name] == [{"ok": False, "reason": "empty"}, 0], (name, c[name])
assert c["noPrompt"] == [{"ok": False, "reason": "empty"}, 0, ""], f"a task alone opens nothing and fills nothing: {c['noPrompt']}"
for name in ("tooLong", "addressTooLong"):
    assert c[name] == [{"ok": False, "reason": "too-long"}, 0], f"{name}: nothing opened: {c[name]}"
assert c["taskTooLong"] == [{"ok": False, "reason": "too-long"}, 0, ""], c["taskTooLong"]
assert c["chromeRefuses"] == [{"ok": False, "reason": "open-failed"}, ""], f"no tab, so no task text either: {c['chromeRefuses']}"
assert c["html"] == [{"ok": True}, "<b>bold</b>", False, False], f"text stays text: {c['html']}"
assert c["tasksSent"] == 0, "opening the chat must never start a task"
print("ok: the panel opens the chat itself with the prompt in the address (newlines, emoji, & and # encoded), puts only the short task in the box, never sends")

# a newline typed into a rich-text box is a soft line break: ONE block, not one per line (old behaviour kept as the control)
for name, breaks, text in (("instant", 3, "Line one Line two Line four"), ("animated", 1, "ab cd"), ("windows", 2, "Line one Line two Line three")):
    got = typing[name]
    assert got["result"]["ok"], (name, got)
    assert (got["blocks"], got["breaks"], got["text"]) == (0, breaks, text), f"{name}: line breaks, not new blocks: {got}"
assert (typing["single"]["blocks"], typing["single"]["breaks"], typing["single"]["text"]) == (0, 0, "just one line"), typing["single"]
nl = typing["noLineBreak"]
assert (nl["blocks"], nl["breaks"], nl["text"]) == (0, 0, "Line one Line two"), f"an editor without line breaks gets a space, not a block: {nl}"
assert typing["control"]["blocks"] == 1 and typing["control"]["breaks"] == 0, f"Chrome no longer splits insertText('\\n') into blocks – the checks above prove nothing: {typing['control']}"
assert typing["textarea"]["result"]["ok"] and typing["textarea"]["value"] == "first\nsecond", typing["textarea"]
print("ok: content.js type – a newline in a rich-text box is a soft line break (one block; the old insertText gave one per line); textarea unchanged")

assert realtype["enter"] == [["a", 0], ["Enter", 0], ["b", 0]], f"Docs/Sheets: \\n is still an Enter: {realtype['enter']}"
assert realtype["soft"] == [["a", 0], ["Enter", 8], ["b", 0]], f"softNewline: Shift+Enter, which never sends a chat message: {realtype['soft']}"
assert realtype["softTab"] == [["a", 0], ["Tab", 0], ["b", 0], ["Enter", 8], ["c", 0]], realtype["softTab"]
assert realtype["noNewline"] == [["h", 0], ["i", 0], "text: ", ["t", 0], ["h", 0], ["e", 0], ["r", 0], ["e", 0]], realtype["noNewline"]
assert realtype["defaults"] == [["Enter", 0]], realtype["defaults"]
print("ok: realinput.js realType – \\n is Enter by default (Docs/Sheets) and Shift+Enter with softNewline; Tab and plain text unchanged")
