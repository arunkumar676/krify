"""In-browser sign-in check: the REAL extension code in headless Chrome (no extension install, no server).

1) extension/context/content.js – fillLogin (the saved-login typing), loginWall (the "for members" notice) and the
   masking: the username and password are typed into the right boxes and the right button is pressed, nothing is typed
   into a newsletter or search box, and neither value is ever in the result, an error or the page view the AI is sent.
2) extension/sidepanel/sidepanel.js with a stubbed chrome API and a fake socket: the Saved logins form and list, the
   refusal to send a task that holds a password, the site list (never a login) sent with a task, and the
   "I've signed in – continue" button.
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
    panel = result_of(f"http://127.0.0.1:{server.server_address[1]}/__panel__?tab=1")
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
