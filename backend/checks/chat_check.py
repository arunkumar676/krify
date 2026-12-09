"""Site chat bot check (no network): the 💬 CHAT BOT line in the page view (pageview.chat_line), from what
content.js chatWidget reports as page.chat – on the page itself or in a chat company's own embedded frame.
Prints "ok" lines (the run.py job fails on any assertion). chatWidget runs on fake buttons in checks/js/chat_test.js
(needs Node); real sites still need a real browser."""

import copy
import json

from app.context import pageview

base = json.load(open("fixtures/amazon_search.json", encoding="utf-8"))
first = base["pages"][0]["elements"][0]
label = pageview._label(first["text"])


def view(*chats):
    """The fixture with page.chat set on page 0 (and on extra embedded pages, one per further chat)."""
    model = copy.deepcopy(base)
    for i, chat in enumerate(chats):
        if i == 0:
            model["pages"][0]["page"]["chat"] = chat
        else:
            model["pages"].append({"frame": "chat widget", "page": {"chat": chat}, "sections": [], "cards": [],
                                   "elements": []})
    return pageview.render(model).text


assert "CHAT BOT" not in pageview.render(copy.deepcopy(base)).text, "no chat: no line"
assert "CHAT BOT" not in view(""), 'chat "" (none found): no line'
print("ok: no chat bot, no line")

text = view({"name": "Intercom", "ids": [first["id"]]})
assert f'💬 CHAT BOT  Intercom – open it: [{first["id"]}] "{label}"' in text, text[:600]
print("ok: a known company with its open button")

text = view({"name": "chat", "ids": []})
assert "💬 CHAT BOT\n" in text + "\n", "unknown company, no button: just the line"
assert "CHAT BOT  chat" not in text
print("ok: an unknown chat with no button")

# The page knows only a floating "chat" button; the widget's own frame knows the company.
text = view({"name": "chat", "ids": [first["id"]]}, {"name": "Zendesk", "ids": []})
assert f'💬 CHAT BOT  Zendesk – open it: [{first["id"]}]' in text, text[:600]
assert text.count("CHAT BOT") == 1
print("ok: the page's button and the frame's company make one line")

# An id that isn't in the view (an old extension, a stale number) is left out, never invented.
text = view({"name": "Drift", "ids": [99999]})
assert "💬 CHAT BOT  Drift\n" in text + "\n", text[:600]
print("ok: an unknown element number is left out")

# ---- the real content.js detection (chatWidget) on fake buttons and frames (needs Node) ----
import shutil  # noqa: E402
import subprocess  # noqa: E402
from pathlib import Path  # noqa: E402

node = shutil.which("node")
if not node:
    print("skip: Node is not installed – content.js's chat bot detection was not run")
else:
    run = subprocess.run([node, str(Path(__file__).parent / "js" / "chat_test.js")], capture_output=True, text=True,
                         encoding="utf-8", timeout=60)
    assert run.returncode == 0, run.stderr[-2000:]
    out = json.loads(run.stdout.strip().splitlines()[-1])
    assert out["amazon"]["name"] == "Amazon Rufus", out
    # What content.js reports for Amazon becomes the line the AI reads.
    model = copy.deepcopy(base)
    model["pages"][0]["page"]["chat"] = {"name": out["amazon"]["name"], "ids": [first["id"]]}
    assert f'💬 CHAT BOT  Amazon Rufus – open it: [{first["id"]}]' in pageview.render(model).text
    print("ok: content.js finds Amazon's Rufus button (not floating), floating bubbles, chat companies' frames; "
          "not menu links or a header 'Support' button")
