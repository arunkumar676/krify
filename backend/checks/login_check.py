"""Sign-in check (no network): pages that need a sign-in and the user's saved logins (guardrails/login.py).

What must hold: the password never goes through the AI (nothing asks for one in the chat, a password box's value is
hidden, the saved login is typed by the extension and the server only knows WHICH sites have one); a login wall is
never reported as "no data"; the hand-off to the user gets its Continue button. Prints "ok" lines (the run.py job
fails on any assertion). The in-page half (content.js fillLogin / masking) is checks/login_js_check.py."""

import asyncio
import copy
import json
import os
import subprocess
import sys

from app import main as server
from app.agent.loop import Agent
from app.agent.state import TaskState
from app.context import pageview
from app.guardrails import login, safety
from app.tools.describe import describe
from app.tools.ops import ACTION_OPS
from app.tools.schemas import TOOL_GROUPS, TOOLS, tools_for


def state(**fields):
    s = TaskState()
    for key, value in fields.items():
        setattr(s, key, value)
    return s


# ---- which saved login covers a page ----
assert login.site_of("https://www.Market.Example/data?x=1#top") == "market.example"
assert login.site_of("not a url") == "" and login.site_of(None) == ""
saved = ["market.example", "Other.org"]
assert login.saved_login_for(saved, "https://market.example/login") == "market.example"
assert login.saved_login_for(saved, "https://www.market.example/") == "market.example"
assert login.saved_login_for(saved, "https://members.market.example/x") == "market.example", "a parent domain covers its subdomains"
assert login.saved_login_for(saved, "https://other.org/") == "other.org"
assert login.saved_login_for(saved, "https://notmarket.example/") == "", "only real subdomains, not look-alike names"
assert login.saved_login_for(saved, "https://example/") == "" and login.saved_login_for(["com"], "https://a.com/") == ""
assert login.saved_login_for([], "https://market.example/") == "" and login.saved_login_for(None, "https://market.example/") == ""
print("ok: saved_login_for")

# ---- a password box's value never goes on (an older extension still sends it) ----
assert login.hide_secrets('input password "Password" (value: "s3cret-pw")') == 'input password "Password" (value: "••••")'
assert login.hide_secrets('[7] input password "Password" (value: "a \\"b\\" c")') == '[7] input password "Password" (value: "••••")'
line = 'input email "Email" (value: "me@example.com")'
assert login.hide_secrets(line) == line, "only password boxes are hidden here"
assert login.hide_secrets('input password "Password" (empty)') == 'input password "Password" (empty)'
assert login.hide_secrets("") == "" and login.hide_secrets(None) is None
model = json.load(open("fixtures/members_login.json", encoding="utf-8"))
view = pageview.render(copy.deepcopy(model))
for text in (view.text, view.flat):
    assert "s3cret-pw" not in text and "••••" in text, text
print("ok: hide_secrets, and pageview.render hides the value in both the view and the flat list")

# ---- the 🔒 LOGIN WALL line ----
view = pageview.render(json.load(open("fixtures/members_wall.json", encoding="utf-8")))
assert view.login_wall.startswith("Our market database is for members"), view.login_wall
wall_line = next(line for line in view.text.splitlines() if line.startswith("🔒 LOGIN WALL"))
assert '[1] "Member Login"' in wall_line and "Join as a member" not in wall_line, wall_line
assert pageview.render(json.load(open("fixtures/members_data.json", encoding="utf-8"))).login_wall == ""
assert "LOGIN WALL" not in pageview.render(json.load(open("fixtures/amazon_search.json", encoding="utf-8"))).text
print("ok: login wall line")

# ---- a "no data" answer on a login wall is sent back once ----
s = state(login_wall="Our database is for members.")
first = login.check_login_wall(s, "No data is visible.")
assert first and "REJECTED" in first and "ask_user with login=true" in first and "saved_login" not in first, first
assert login.check_login_wall(s, "No data is visible.") is None, "only once: a second done goes through"
s = state(login_wall="Our database is for members.", saved_login="market.example")
assert "call saved_login" in login.check_login_wall(s, "x"), "with a saved login it says to use it"
assert login.check_login_wall(state(), "No data is visible.") is None, "no wall: nothing to say"
print("ok: check_login_wall")

# ---- never ask for a password in the chat ----
for question in ("What is your password?", "Please enter your password.", "I need your password to continue.",
                 "Tell me the passcode", "Can you provide the password for this site?"):
    s = state()
    assert login.check_password_ask(s, {"question": question}), question
for question in ("Please type your password on the page yourself, then say done.", "Enter your password in this tab.",
                 "Which account do you want to use?", "Do you want me to reset the password?", "What is the product name?"):
    assert login.check_password_ask(state(), {"question": question}) is None, question
assert login.check_password_ask(state(), {"question": "What is your password?", "login": True}) is None, "login=true is the hand-off"
s = state()
assert login.check_password_ask(s, {"question": "What is your password?"})
assert login.check_password_ask(s, {"question": "What is your password?"}) is None, "once"
assert "saved_login" in login.check_password_ask(state(saved_login="market.example"), {"question": "What is your password?"})
print("ok: check_password_ask")

# ---- the hand-off ----
assert login.is_login_ask(state(), {"question": "Sign in please", "login": True})
assert login.is_login_ask(state(login_wall="members only"), {"question": "Please sign in on this page, then press Continue."})
assert login.is_login_ask(state(elements='[3] input password "Password"'), {"question": "Please log in, then continue."})
assert not login.is_login_ask(state(), {"question": "Please sign in on this page."}), "not a sign-in page: a plain question"
assert not login.is_login_ask(state(login_wall="members only"), {"question": "Which month do you want?"})
print("ok: is_login_ask")

# ---- the saved login is tried at most MAX_TRIES times per site ----
s = state(current_url="https://market.example/login")
assert login.login_budget(s) == ("market.example", None)
s.login_tries["market.example"] = login.MAX_TRIES
site, refusal = login.login_budget(s)
assert site == "market.example" and "ask_user with login=true" in refusal, refusal
assert login.login_budget(state(current_url="https://other.org/")) == ("other.org", None), "the count is per site"
print("ok: login_budget")

# ---- the tool: only in its own group, an action that always needs the user's Allow, no secret anywhere ----
assert "saved_login" in TOOL_GROUPS["login"] and "saved_login" in ACTION_OPS
assert "saved_login" not in {t["function"]["name"] for t in tools_for({"basic"})}
assert "saved_login" in {t["function"]["name"] for t in tools_for({"basic", "login"})}
tool = next(t for t in TOOLS if t["function"]["name"] == "saved_login")
assert not tool["function"]["parameters"]["properties"], "the AI passes nothing: it can't name a site or a value"
ask = next(t for t in TOOLS if t["function"]["name"] == "ask_user")["function"]["parameters"]
assert ask["properties"]["login"]["type"] == "boolean" and ask["required"] == ["question"]
assert safety.check("saved_login", {}, "") == "Accounts"
assert describe("saved_login", {"site": "market.example"}) == "🔑 Sign in with the saved login for market.example"
assert describe("type", {"element": 3, "text": "hunter2", "_secret": True}) == '⌨️ Type "••••" into [3]'
assert describe("type", {"element": 3, "text": "hello"}) == '⌨️ Type "hello" into [3]'
assert safety.is_private_field('input password "Password"') and not safety.is_private_field('input text "Search"')
print("ok: tool, group, Allow/Block reason, step text")

# ---- the server only takes site names from the side panel ----
assert server.login_sites(["Market.Example ", "", 5, None, {"a": 1}, "x" * 500]) == ["market.example", "x" * 120]
assert server.login_sites("market.example") == [] and server.login_sites(None) == []
assert len(server.login_sites([f"s{i}.example" for i in range(500)])) == server.MAX_LOGIN_SITES
print("ok: login_sites")


# ---- the saved_login tool is sent only when it can be used ----
async def nothing(*_):
    return None

agent = Agent(nothing, nothing, nothing, nothing, client="check")
assert agent.saved_logins == []
agent.state.saved_login, agent.state.login_wall = "market.example", "for members"
assert "login" in agent.page_groups(), "a saved login + a wall"
agent.state.login_wall, agent.state.elements = "", '[3] input password "Password"'
assert "login" in agent.page_groups(), "a saved login + a password box"
agent.state.elements = '[3] input text "Search"'
assert "login" not in agent.page_groups(), "a saved login but nothing asks for a sign-in"
agent.state.saved_login, agent.state.login_wall = "", "for members"
assert "login" not in agent.page_groups(), "a wall but no saved login: the tool would be useless"
print("ok: page_groups")

# ---- end to end (replay scenarios): what the AI is sent, and the panel's events ----
env = {**os.environ, "DATABASE_URL": "sqlite://", "PYTHONHASHSEED": "0", "STRUCTURED_VIEW": "1"}
out = subprocess.run([sys.executable, "-m", "checks.replay", "login_wall_handoff", "login_password_never_in_chat",
                      "saved_login_flow", "saved_login_gives_up", "secret_text_hidden"],
                     env=env, capture_output=True, text=True, check=True).stdout
assert "s3cret-pw" not in out, "a password value reached what the AI is sent"
assert out.count('ui: ["ask_login"') == 3, "each hand-off shows the panel's Continue button"
assert '"saved_login", {"site": "market.example"}' in out, "the browser is told to sign in, with no value"
assert out.count("Signing in was already tried") == 1, "the third saved_login is refused"
assert "REJECTED – not sent to the user: the page says its content needs a sign-in" in out
assert "never ask the user to type a password" in out
shown = [line for line in out.splitlines() if line.startswith("[secret_text_hidden] ") and (" ui: " in line or " confirm: " in line)]
assert any('Type \\"••••\\" into [3]' in line for line in shown), "the typed text is shown as ••••"
assert any(" confirm: " in line and "Private data" in line for line in shown), "typing in a password box asks Allow/Block"
assert not any("hunter2" in line for line in shown), f"the typed password reached the side panel: {shown}"
print("ok: replay scenarios (5): no password value in anything sent to the AI or shown in the panel")
