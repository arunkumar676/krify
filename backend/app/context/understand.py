"""Before acting: turn the user's words into a clear goal, a short plan and a "done when" check.

Planned from the AI's own knowledge plus the full view of the page that is open now (the same view
the agent gets). Other sites haven't been seen yet: the agent fixes the plan later, when it sees each one.
"""

import json
import logging
import re

from app.context.followup import previous_for
from app.context.prompt import today_line, where_line
from app.llm.client import ask_ai

log = logging.getLogger("krify")

MIN_WORDS = 4  # shorter tasks ("open youtube") are simple enough to skip planning

PLANNER_PROMPT = """You plan tasks for a browser agent. Requests may be casual.
Reply with ONLY this JSON, nothing else:
{"goal": "...", "steps": ["...", "..."], "done_when": "..."}

- goal: one clear English sentence saying what the user wants. Keep their exact names, numbers and sites.
  The goal and steps cover ONLY what the user's task asks. The previous task is there only to fill in
  words that point back to it ("it", "that", "the same", "there", "again", "also", "now on flipkart").
  A request that makes sense on its own is a new task: don't carry anything over from the previous one.
  "This page/site/app" means the current page, not the previous task.
- steps: 2-6 short steps (sites to open, what to search, what to read and note). Plan from what you know;
  you haven't seen other sites yet, so don't name their buttons. The current page is shown below the task:
  for a task about that page you may use what it really shows (its fields, buttons, text). Don't invent details the user didn't give
  (price limits, currency, models, shops). If the task is about the current page, don't plan to open it.
  Current page is a Google Sheet: read_text to see the columns, then sheet_query (SQL) for the answer.
  A video on the page (play, pause, speed, seek, mute, volume, loop; on YouTube also quality, captions, theater,
  fullscreen, autoplay, next/previous, skip an ad): ONE step per setting with the video tool, e.g. "Set the video speed to 2x
  with the video tool", "Set the video quality to 720p with the video tool" – never plan the player's menus
  (Settings › Quality).
  What a YouTube video says (summarise it, a question about it, find where something is said): ONE step, e.g.
  "Ask the video 'Summarise this video in short bullet points' with the video tool's ask action (read_transcript if
  Ask isn't available)" – never plan scrolling the page, the comments or the player. BUT when the user wants the
  video's exact words, a quote, or a number or time that must be right: ONE step "Read the video's transcript with
  read_transcript …" instead – YouTube's Ask paraphrases and can't be quoted.
  Asking the site's own chat bot (the page shows a "💬 CHAT BOT" line, or the user says to ask it): ONE step, e.g.
  "Ask the site's chat bot 'Do you have a free plan?' with ask_site_bot" – it opens the chat, sends, waits and
  returns the reply; never plan clicking the chat's button, closing pop-ups or menus first, searching for "CHAT BOT"
  (it is Krify's own label, not on the page), typing or reading the chat as separate steps. Its done_when is the bot's
  reply, whatever it says – never the bot doing something (it usually can't: then Krify reports or does it itself).
  Filling a form: ONE step for all its fields and the submit, e.g. "Fill Full Name, Email and Phone with
  fill_form and submit" (missing values: a step before it to ask the user for all of them at once) – never
  one step per field.
  A search form (From/To stations or cities, a date, then Search) is a form too: ONE step, e.g. "Fill From = Samalkot,
  To = Kaikalur, date = 2026-12-24 with fill_form and click Search Trains" – its suggestion boxes and calendar are
  filled by that step (no year given = the next one from today). Outside a form: a box that suggests as you type is
  one step ("Type Kaikalur in To and choose KAIKALUR"), a date one step ("Set the journey date to 24 Dec 2026") –
  never opening the calendar, clicking its days or arrows, or typing then clicking a suggestion as separate steps.
- done_when: how to tell the task is finished, as something visible (e.g. "both prices are noted from
  real pages"). Going to / opening a page: just that page being open (its title or URL, or its menu item
  marked current/selected) – don't require content you only assume that page has.
- A product that comes in versions with different prices (storage, size, RAM) and the user didn't say
  which: don't ask now. Plan to look on the first site, note the versions and prices there, then ask
  the user which one (with those real options), and only then check the other sites. Example for
  "compare iphone 16e on amazon and flipkart": ["Search amazon.in for iPhone 16e", "Note each storage
  version with its price", "Ask the user which version", "Search flipkart.com for that exact version
  and note its price", "Compare the two prices"].
- You can't ask the user anything here: plan a step to ask later instead, once the sites show the options."""


def _parse(text):
    """Pull the JSON object out of the reply (models sometimes wrap it in ``` or add words)."""
    match = re.search(r"\{.*\}", text or "", re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    goal = str(data.get("goal") or "").strip()
    steps = [str(s).strip() for s in (data.get("steps") or []) if str(s).strip()][:6]
    if not goal or not steps:
        return None
    return {
        "goal": goal[:300],
        "steps": steps,
        "done_when": str(data.get("done_when") or "").strip()[:200],
    }


async def understand(task, page, last_task, model, location=None, on_note=None):
    """Return ({goal, steps, done_when} or None, tokens used). None = carry on without a plan."""
    if len(task.split()) < MIN_WORDS:
        return None, 0
    context = f"User's task: {task}\n{today_line()}\n{page}"
    if where := where_line(location):
        context += f"\n{where}"
    if previous := previous_for(task, last_task):  # only for a follow-up: a new task must not inherit the old one
        context += f"\nPrevious task (use only if the task points back to it): {previous}"
    messages = [{"role": "system", "content": PLANNER_PROMPT}, {"role": "user", "content": context}]
    try:
        reply, _, tokens = await ask_ai(messages, None, model, on_note=on_note)
    except Exception as err:  # planning is optional: never fail the task because of it
        log.warning("Planning skipped: %s", err)
        return None, 0
    result = _parse(reply.content)
    if not result:
        log.info("Planning skipped: unusable reply %r", (reply.content or "")[:200])
    return result, tokens
