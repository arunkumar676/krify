"""Follow-up check (no network): the gate and the planner are shown the previous task only when the new message
points back to it (context/followup.py). Regression: "open youtube search for latest trends in ai and play the
video 2x speed" after a contact-form task was planned as that form, and the gate picked the form's tool groups.
Prints "ok" lines (the run.py job fails on any assertion)."""

import asyncio

from app.context import router, understand
from app.context.followup import PREVIOUS_CHARS, points_back, previous_for

FORM = ('navigate "krify.co.uk/contact" page \n\nfill the form with following details \n\nName : Santhosh \n'
        "Phone Number : 9381062338 \nEmail Address : a@b.com \nLocation : Kakinada \nYour Message : Testing \n\n"
        "Submit the form and Give me the report whether the form submitted or not")

# ---- messages that stand on their own: the previous task is not shown ----
for text in ("open youtube search for latest trends in ai and play the video 2x speed",
             "price of iPhone 16e 256GB on amazon",
             "search for wireless mouse, then open the first result",  # "then" is common in a fresh task
             "show me the last 5 videos on this page",  # "last" / "this" are not pointers
             "compare laptops on amazon and flipkart please",
             "what is the weather today"):
    assert not points_back(text), text
    assert previous_for(text, FORM) == "", text

# ---- follow-ups: it is shown ----
for text in ("now do the same on flipkart", "do it again", "also add the second one", "try again please", "go back there",
             "open another tab for that", "flipkart", "on flipkart", "Retry", "DO IT AGAIN"):
    assert points_back(text), text
    assert previous_for(text, FORM) == FORM[:PREVIOUS_CHARS], text

# ---- nothing to show ----
assert previous_for("do it again", "") == "" and previous_for("do it again", None) == ""
assert len(previous_for("do it again", "x" * 5000)) == PREVIOUS_CHARS, "the planner's copy is capped like the gate's"
print("ok: points_back / previous_for")

# ---- wired in: what the gate and the planner really send ----
sent = []


async def fake_ask(messages, tools, model, on_note=None, boost=False):
    sent.append(messages[-1]["content"])

    class Reply:  # just enough of a reply for gate() and understand() to read
        content = '{"kind": "task", "reply": "", "groups": [], "goal": "g", "steps": ["s"], "done_when": "d"}'

    return Reply(), None, 0


router.ask_ai = understand.ask_ai = fake_ask
NEW = "open youtube search for latest trends in ai and play the video 2x speed"
FOLLOW = "now do the same thing again please"
for text, shown in ((NEW, False), (FOLLOW, True)):
    sent.clear()
    asyncio.run(router.gate(text, FORM, "", "test:cheap"))
    asyncio.run(understand.understand(text, "[Current page] x", FORM, "test:model"))
    assert len(sent) == 2, sent
    gate_text, plan_text = sent
    assert ("Previous browser task:" in gate_text) is shown and ("Previous task (" in plan_text) is shown, (text, sent)
    assert ("Santhosh" in gate_text + plan_text) is shown, (text, "the old task's details must not leak in")
print("ok: gate() and understand() show the previous task only to a follow-up")
