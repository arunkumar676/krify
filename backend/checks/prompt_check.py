"""The system prompt may only talk about tools that are sent with it.

For every combination of the optional tool groups: every tool name in the rules (the page-view legend is
about the view, not the tools, so it is left out) must be a tool sent for that combination. Also that
BY_GROUP uses real group names in TOOL_GROUPS order, and that "all groups" and "None" are the same text
(also for the topic blocks, prompt.TOPICS: each has trigger words, and a topic's text is sent only with it).
Exit 0 = all good (run by checks/run.py).
"""

import itertools
import re
import sys

from app.context import prompt
from app.tools.schemas import GROUP_ORDER, TOOL_GROUPS, tools_for

OPTIONAL = [g for g in GROUP_ORDER if g != "basic"]
EVERY_TOOL = {name for names in TOOL_GROUPS.values() for name in names}
problems = []

# BY_GROUP: real groups, same order as TOOL_GROUPS.
unknown = [g for g in prompt.BY_GROUP if g not in OPTIONAL]
if unknown:
    problems.append(f"BY_GROUP has groups that don't exist: {unknown}")
order = [g for g in OPTIONAL if g in prompt.BY_GROUP]
if list(prompt.BY_GROUP) != order:
    problems.append(f"BY_GROUP order {list(prompt.BY_GROUP)} differs from TOOL_GROUPS order {order}")

# TOPICS: every topic has trigger words for the task and for the page.
for topic in prompt.TOPICS:
    for table, label in ((prompt.TOPIC_WORDS, "TOPIC_WORDS"), (prompt.PAGE_WORDS, "PAGE_WORDS")):
        if topic not in table:
            problems.append(f"topic '{topic}' has no entry in {label}")
for table, label in ((prompt.TOPIC_WORDS, "TOPIC_WORDS"), (prompt.PAGE_WORDS, "PAGE_WORDS")):
    if unknown := [t for t in table if t not in prompt.TOPICS]:
        problems.append(f"{label} has topics that don't exist: {unknown}")

TOPIC_COMBOS = [set(c) for n in range(len(prompt.TOPICS) + 1) for c in itertools.combinations(prompt.TOPICS, n)]
checked = 0
for size in range(len(OPTIONAL) + 1):
    for combo in itertools.combinations(OPTIONAL, size):
        groups = {"basic", *combo}
        sent = {t["function"]["name"] for t in tools_for(groups)}
        for topics in TOPIC_COMBOS:
            text = prompt.rules(groups, topics)
            for name in sorted(EVERY_TOOL - sent):
                if re.search(rf"(?<![\w]){re.escape(name)}(?![\w])", text):
                    problems.append(f"groups {sorted(groups)}, topics {sorted(topics)}: the rules name '{name}', which isn't sent")
            for topic, block in prompt.TOPICS.items():
                if (block in text) != (topic in topics):
                    problems.append(f"groups {sorted(groups)}, topics {sorted(topics)}: the '{topic}' block is {'missing' if topic in topics else 'sent'}")
            checked += 1

# URL_TOPICS (the YouTube address rules) are chosen only while Show animations is off.
for topic in prompt.URL_TOPICS:
    if topic not in prompt.TOPICS:
        problems.append(f"URL_TOPICS has '{topic}', which isn't a topic")
yt_task, yt_view = "search youtube for iphone 16e review", "PAGE https://www.youtube.com/results?search_query=x"
for got, want, what in (
    (prompt.task_topics(yt_task, animations=True), set(), "task, animations on"),
    (prompt.task_topics(yt_task, animations=False), {"youtube"}, "task, animations off"),
    (prompt.page_topics(yt_view, animations=True), set(), "page, animations on"),
    (prompt.page_topics(yt_view, animations=False), {"youtube"}, "page, animations off"),
    (prompt.task_topics("cheapest iphone on amazon", animations=True), {"shopping"}, "shopping, animations on"),
    (prompt.task_topics("cheapest iphone on amazon", animations=False), {"shopping", "amazon"}, "shopping, animations off"),
    (prompt.task_topics("open my inbox", animations=False), set(), "unrelated task, animations off"),
    (prompt.task_topics("search google for iphone 16e", animations=False), {"google"}, "google task, animations off"),
    (prompt.task_topics("search google for iphone 16e", animations=True), set(), "google task, animations on"),
    (prompt.task_topics("google the best phone under 20000", animations=False), {"google"}, "'google the …', animations off"),
    (prompt.task_topics("open google sheets and add a row", animations=False), set(), "Google Sheets is not a search"),
    (prompt.task_topics("fill the Google Docs table", animations=False), set(), "Google Docs is not a search"),
    (prompt.page_topics("PAGE search results\n//www.google.com/search?q=x", animations=False), {"google"}, "google search page"),
    (prompt.page_topics("PAGE grid\nhttps://docs.google.com/spreadsheets/d/1/edit", animations=False), set(), "a Google Sheet"),
    (prompt.page_topics("PAGE video\nhttps://www.youtube.com/watch?v=x", animations=False), {"youtube"}, "youtube page address"),
    (prompt.task_topics("find the cheapest iphone 16e on amazon.in", animations=False), {"amazon", "shopping"}, "amazon task, animations off"),
    (prompt.task_topics("find the cheapest iphone 16e on amazon.in", animations=True), {"shopping"}, "amazon task, animations on"),
    (prompt.task_topics("open amazon pay and check my balance", animations=False) - {"shopping"}, set(), "Amazon Pay is not the shop"),
    (prompt.page_topics("PAGE search results\nhttps://www.amazon.in/s?k=x", animations=False), {"amazon"}, "amazon.in page address"),
    (prompt.page_topics("PAGE home\nhttps://www.amazon.com/", animations=False), set(), "amazon.com is not covered"),
):
    if got != want:
        problems.append(f"{what}: topics {sorted(got)}, expected {sorted(want)}")
if prompt.YOUTUBE in prompt.system_prompt({"basic"}, set()):
    problems.append("the YouTube rule is sent without its topic")

if prompt.system_prompt(None) !=prompt.system_prompt({"basic", *OPTIONAL}, set(prompt.TOPICS)):
    problems.append("system_prompt(None) differs from system_prompt(every group, every topic)")
plain, everything = len(prompt.system_prompt({"basic"}, set())), len(prompt.system_prompt())
if plain >= everything:
    problems.append(f"the basic-only prompt ({plain}) is not shorter than the full one ({everything})")

for line in problems:
    print("✗", line)
print(f"{checked} group/topic combinations checked; basic only {plain} chars, all groups {everything} chars")
sys.exit(1 if problems else 0)
