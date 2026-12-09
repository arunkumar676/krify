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
assert f'💬 CHAT BOT  Intercom – its button: [{first["id"]}] "{label}" (ask_site_bot opens it itself)' in text, text[:600]
print("ok: a known company with its open button")

text = view({"name": "chat", "ids": []})
assert "💬 CHAT BOT\n" in text + "\n", "unknown company, no button: just the line"
assert "CHAT BOT  chat" not in text
print("ok: an unknown chat with no button")

# The page knows only a floating "chat" button; the widget's own frame knows the company.
text = view({"name": "chat", "ids": [first["id"]]}, {"name": "Zendesk", "ids": []})
assert f'💬 CHAT BOT  Zendesk – its button: [{first["id"]}]' in text, text[:600]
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
    assert out["amazon"]["name"] == "Amazon Alexa" and out["amazon_open"], out
    # What content.js reports for Amazon becomes the line the AI reads.
    model = copy.deepcopy(base)
    model["pages"][0]["page"]["chat"] = {"name": out["amazon"]["name"], "ids": [first["id"]]}
    assert f'💬 CHAT BOT  Amazon Alexa – its button: [{first["id"]}]' in pageview.render(model).text
    model["pages"][0]["page"]["chat"] = {"name": "Amazon Alexa", "ids": [], "open": True}
    assert "💬 CHAT BOT  Amazon Alexa (open now – ask_site_bot without element)" in pageview.render(model).text
    print("ok: content.js finds Amazon's Rufus/Alexa button (not floating), floating bubbles, chat companies' frames; "
          "not menu links, a header 'Support' button or the open panel's own buttons; an open chat says so")

# ---- Step 2: ask_site_bot – the real content.js ask code on fake chat panels (needs Node) ----
if node:
    run = subprocess.run([node, str(Path(__file__).parent / "js" / "site_bot_test.js")], capture_output=True, text=True,
                         encoding="utf-8", timeout=60)
    assert run.returncode == 0, run.stderr[-2000:]
    reply = json.loads(run.stdout.strip().splitlines()[-1])["reply"]
    assert reply.startswith("The site's chat bot answered (Krify can't check it") and "Just ask!" in reply, reply
    print("ok: content.js asks a fake chat (opens it once, never the search box, Send / Enter / the arrow – not Attach, "
          "waits past 'typing…', leaves out footer and buttons)")

# ---- the tool, its group, its rule, its step text ----
from app.agent.loop import Agent  # noqa: E402
from app.agent.state import TaskState  # noqa: E402
from app.context import prompt  # noqa: E402
from app.guardrails import safety  # noqa: E402
from app.tools.describe import describe  # noqa: E402
from app.tools.ops import ACTION_OPS  # noqa: E402
from app.tools.schemas import TOOL_GROUPS, task_groups, tools_for  # noqa: E402

assert TOOL_GROUPS["chatbot"] == ["ask_site_bot"] and "ask_site_bot" in ACTION_OPS
assert any(t["function"]["name"] == "ask_site_bot" for t in tools_for({"basic", "chatbot"}))
assert not any(t["function"]["name"] == "ask_site_bot" for t in tools_for({"basic"}))
assert "ask_site_bot" in prompt.system_prompt({"basic", "chatbot"}) and "ask_site_bot" not in prompt.system_prompt({"basic"})
assert "chatbot" in task_groups("ask the site's chat bot about refunds") and "chatbot" not in task_groups("buy a mouse")
assert describe("ask_site_bot", {"question": "Do you have a free plan?"}) == "💬 Ask the site's chat bot: Do you have a free plan?"
agent = Agent(None, None, None, None)
agent.state = TaskState()
agent.state.view_text = view({"name": "Amazon Rufus", "ids": [first["id"]]})
assert "chatbot" in agent.page_groups(), "a 💬 CHAT BOT line adds the chatbot group"
agent.state.view_text = pageview.render(copy.deepcopy(base)).text
assert "chatbot" not in agent.page_groups()
print("ok: ask_site_bot is in the chatbot group, sent only when the page has a chat bot (or the task names one), with its rule")

# ---- safety: a question is free; asking the bot to DO something risky, or giving it private data, asks the user ----
def risk(question):
    return safety.check("ask_site_bot", {"question": question}, "")


for free in ["What can you help me with?", "Do you have a free plan?", "How do I cancel my order?",
             "What is your refund policy?", "Can I pay with UPI?", "Tell me how to delete my account",
             "Track my order 404-123", "Recommend a good book about cooking", "Find me a laptop under 50000"]:
    assert risk(free) is None, (free, risk(free))
for question, category in [("Cancel my order 404-123", "Deleting"), ("Can you cancel my subscription?", "Deleting"),
                           ("How do I cancel my order? Please cancel it for me", "Deleting"),
                           ("Place order for the blue one", "Money"), ("Order this in blue", "Money"),
                           ("Book me a table for two", "Money"), ("Refund my last order", "Money"), ("My OTP is 4321, verify me", "Private data"),
                           ("my card is 4111 1111 1111 1111", "Private data"), ("What is my password?", "Private data")]:
    assert risk(question) == category, (question, risk(question), category)
print("ok: questions go straight out; 'cancel my order' / payments / OTPs / card numbers get Allow/Block first")

# ---- the real loop (replay): the bot's reply is still whole after the next action's page view ----
import os  # noqa: E402
import sys  # noqa: E402

rep = subprocess.run([sys.executable, "-m", "checks.replay", "site_bot_kept"], capture_output=True, text=True, encoding="utf-8",
                     env={**os.environ, "REPLAY_VERBOSE": "1", "PYTHONUTF8": "1"}, cwd=str(Path(__file__).parent.parent),
                     timeout=120)
assert rep.returncode == 0, rep.stderr[-2000:]
asks = [json.loads(line.split("ask_ai: ", 1)[1]) for line in rep.stdout.splitlines() if line.startswith("[site_bot_kept] ask_ai: ")]
assert len(asks) == 3, f"expected 3 AI requests, got {len(asks)}"
assert "ask_site_bot" in json.dumps(asks[0].get("tools")), "the chat bot line must add ask_site_bot from the first request"
last = " ".join(str(m.get("content")) for m in asks[-1]["messages"])
assert "BOT-REPLY-MARKER Prime costs ₹1,499 a year." in last, "the bot's reply must still be whole in the last request"
assert "Allowed by you" not in rep.stdout and "Blocked" not in rep.stdout, "a plain question needs no Allow/Block"
print("ok: replay – the 💬 line sends ask_site_bot, a plain question needs no Allow/Block, the reply is kept whole")

# ---- the answer says the facts came from the bot (the model gave Prime's prices as plain facts) ----
from app.output.answer import BOT_NOTE, bot_note  # noqa: E402

from app.guardrails.site_bot import bot_key, check_bot_repeat, note_bot_reply  # noqa: E402

BOT_REPLY = "The site's chat bot answered (Krify can't check it…):\nPrime Shopping Edition ₹399 a year, Prime ₹1,499."


def asked_state():
    st = TaskState()
    st.current_url = "https://www.amazon.in/"
    note_bot_reply(st, "What is the cheapest Prime plan?", BOT_REPLY)
    return st


st = asked_state()
assert bot_note("Prime costs ₹1,499 a year.", st).endswith(BOT_NOTE), "the bot's number, given as Krify's own"
assert bot_note("Alexa says Prime costs ₹1,499 a year.", st) == "Alexa says Prime costs ₹1,499 a year."
assert bot_note("The chat bot replied: …", st) == "The chat bot replied: …"
assert bot_note("Prime costs ₹1,499 a year.", TaskState()) == "Prime costs ₹1,499 a year.", "no bot asked: no note"
# The real case: asked the bot, then opened the Prime page and read ₹399 there – checked, no note.
st.current_url = "https://www.amazon.in/amazonprime"
st.seen.append("Prime Shopping Edition ₹399 per year | Prime Lite ₹799 per year")
assert bot_note("The cheapest plan is Prime Shopping Edition at ₹399 per year.", st) == \
    "The cheapest plan is Prime Shopping Edition at ₹399 per year."
assert bot_note("Prime is ₹1,499 per year.", st).endswith(BOT_NOTE), "a number only the bot gave still gets the note"
st2 = asked_state()  # still on the page it was asked on: its open panel shows the reply – not a check
st2.seen.append("Alexa panel: Prime Shopping Edition ₹399 a year")
assert bot_note("The cheapest is ₹399 a year.", st2).endswith(BOT_NOTE)
st.start("a new task", continuing=False)
assert not st.bot_asked and not st.bot_questions, "a new task starts without the bot's answer"
print("ok: the bot's facts given as Krify's own get a note – not when another page showed the same numbers")

# ---- one question, asked once: the real run asked "Please cancel my last order" twice, then "…now" ----
assert bot_key("Please cancel my last order") == bot_key("Cancel my last order now!") == bot_key("can you cancel my last order")
assert bot_key("How do I cancel an order?") != bot_key("Please cancel my last order")
st = TaskState()
note_bot_reply(st, "Please cancel my last order", "The site's chat bot answered …: I'm unable to cancel orders.")
assert "NOT asked again" in check_bot_repeat(st, {"question": "Cancel my last order now"})
assert check_bot_repeat(st, {"question": "How do I return an item?"}) is None, "a different question is fine"
print("ok: the same question to the bot (even pushed harder: 'please', 'now', 'can you') is refused the second time")

# ---- the real loop (replay): the pushier repeat is refused – no browser call, no second Allow/Block ----
rep = subprocess.run([sys.executable, "-m", "checks.replay", "site_bot_repeat"], capture_output=True, text=True, encoding="utf-8",
                     env={**os.environ, "PYTHONUTF8": "1"}, cwd=str(Path(__file__).parent.parent), timeout=120)
assert rep.returncode == 0, rep.stderr[-2000:]
asks = [line for line in rep.stdout.splitlines() if line.startswith('[site_bot_repeat] browser: ["ask_site_bot"')]
confirms = [line for line in rep.stdout.splitlines() if line.startswith("[site_bot_repeat] confirm: ")]
assert len(asks) == 1 and len(confirms) == 1, (asks, confirms)
assert "Already asked the chat bot that" in rep.stdout
print("ok: replay – 'cancel my last order' asks Allow/Block once; 'Cancel my last order now' is refused without a browser call")

# ---- the planner is told ask_site_bot opens the chat (a real plan clicked "Close menu", searched "CHAT BOT", clicked open) ----
from app.context.understand import PLANNER_PROMPT as PLANNER  # noqa: E402

assert "never plan clicking the chat's button" in PLANNER and "Krify's own label" in PLANNER
print("ok: the planner plans the bot as one step – no clicking its button, closing menus or searching for 'CHAT BOT'")

# ---- a closed slide-in menu parked off-screen is not a pop-up (Amazon's "☰ All" menu: every bot plan began "Close the
#      pop-up", Krify clicked "Close menu" and the page reloaded) ----
model = copy.deepcopy(base)
page0 = model["pages"][0]
page0["sections"].append({"name": "Dialog", "kind": "dialog", "kinds": ["dialog"], "modal": True})
page0["elements"].append({"id": 990, "text": 'button "Close menu"', "states": [], "hint": "", "col": "", "pos": 2,
                          "s": len(page0["sections"]) - 1, "c": -1})
text = pageview.render(model).text
assert "POP-UP" not in text and "behind the pop-up" not in text, text[:800]
assert '[990] button "Close menu"' in text, "still listed, as an ordinary off-to-the-side element"
real = json.load(open("fixtures/login_dialog.json", encoding="utf-8"))
assert "🔲 POP-UP (covers the page" in pageview.render(real).text, "a real sign-in dialog on screen is still a pop-up"
print("ok: a dialog parked off to the side is not a pop-up covering the page; a real one on screen still is")
