"""The site's own chat bot (ask_site_bot): one question is asked once per task.

First real test ("ask the chat bot to cancel my last order"): the bot said it can't cancel orders and explained how,
and the AI asked again – "Please cancel my last order", then "Cancel my last order now" – because the plan's finish
check wanted the bot to confirm. Pushing a bot doesn't change its answer; its reply is already in the chat."""

import re

# Words that only push ("please", "now", "can you") – left out when comparing two questions.
FILLER = re.compile(r"\b(please|kindly|now|again|just|right away|immediately|asap|can you|could you|would you|will you|"
                    r"i want you to|i need you to|for me)\b", re.I)

ASKED_BEFORE = ("NOT asked again: you already asked the site's chat bot this (\"{}\"), and its reply is above. Asking again "
                "or more firmly won't change it. Use that reply: tell the user what it said, or do the task yourself on the "
                "site (the bot may have said where to go).")


# ---------- bot first: an action task on a site with its own bot – Krify asks the bot itself, before the AI acts ----------
# The rule alone wasn't enough (IndiGo, "search Rajahmundry to Mumbai flights"): the plan was made before Krify saw the
# site's bot, the rule treats bots as guides for questions, and the backup models ignored a tip shown 11 times. So the
# code decides: the first time the page shows a 💬 CHAT BOT line, an action task is put to the bot once.
BOT_LINE = re.compile(r"^💬 CHAT BOT\b(.*)$", re.M)
BOT_BUTTON = re.compile(r'\[(\d+)\] "([^"]*)"')
# A question ("what is…", "how do I…?") – the AI asks the bot itself when the rule says so; only actions go first.
QUESTION = re.compile(r"^\s*(how|what|where|when|why|which|who|whose|is|are|am|do|does|did|can i|could i|should i|"
                      r"may i|tell me|explain)\b|\?\s*$", re.I)
# Not for the bot: personal details (an e-mail, a phone or card number), a form to fill or a Google Sheet/Doc.
PERSONAL = re.compile(r"[\w.+-]+@[\w-]+\.\w|\d[\d -]{8,}\d")
# The plan starts by going to a site: if that isn't the site open now, its bot is the wrong one to ask (real run: the tab
# was on Amazon, the plan said "Open IRCTC…", and Amazon's Alexa was asked about trains – it said it can't help, and
# its reply made the next request too big for Groq's 8k limit).
# A plain search / sort / filter on the site ("search for wireless mouse, sort by price"): Krify does that itself in one or
# two steps. Asking Amazon's Alexa first cost a step and made the next request too big for Groq (real run). Not for
# bookings, orders or account matters – what the bot-first rule is for (IndiGo's 6Eskai found the flights).
SIMPLE_TASK = re.compile(r"\b(search|look (up|for)|find|sort|filter|show me|open)\b", re.I)
NOT_SIMPLE = re.compile(r"\b(flights?|trains?|bus(es)?|hotels?|rooms?|book\w*|tickets?|orders?|cancel\w*|refund\w*|returns?|"
                        r"track\w*|account|subscri\w*|deliver\w*|pnr|status|complain\w*|help)\b", re.I)
OPENS = re.compile(r"^\s*(open|go to|visit|navigate to|launch|head to)\b", re.I)
NOT_A_NAME = {"open", "visit", "launch", "navigate", "head", "the", "and", "site", "website", "page", "home", "homepage",
              "official", "app", "web", "online", "reliable", "search", "find", "www", "com", "org", "net"}

BOT_FIRST = ("[Krify asked the site's own chat bot first: \"{}\"]\n{}\n"
             "Use this before anything else: if the bot did the task or shows what was asked, report it (say it came from "
             "the bot) – check it on the page when you can; if it explains how, follow that on the site; if it is still "
             "waiting for something the task doesn't say, ask_user; if it can't help, carry on with your plan. Don't ask it "
             "the same again.")

# ---------- a conversation, not one question: the bot asks something back ----------
# 6Eskai's real first reply was "Sure — just need the return date (or One-way only)" with a "One-way only" button; nothing
# told the AI to answer the bot, so it went back to the form – and a later click on that button was thrown away by
# leaving the page. Now the code answers (up to MAX_BOT_ANSWERS times), with a small tool-less AI call that only picks
# the answer from the task.
MAX_BOT_ANSWERS = 3
BUTTONS = re.compile(r"^\[Reply buttons: (.+)\]\s*$", re.M)
WANTS = re.compile(r"\?\s*$|\b(just need|need (the|your|a)\b|please (share|provide|tell|select|choose|confirm|enter|let me)|"
                   r"which (one|date|city|day|class|option)|could you (tell|share|confirm)|let me know|choose (one|an option)|"
                   r"select (one|an option)|one-way or|or one-way)", re.I | re.M)
BOT_ANSWER_PROMPT = """You answer a website's chat bot for the user. Reply with ONLY the text to send to the bot – nothing else.
- Take the answer from the user's task (a date, one-way or return, a city, a number of passengers…).
- If the bot offers reply buttons and one fits the task, reply with that button's text exactly.
- If the task doesn't say what the bot asks, or the bot asks for personal details, a password, a card number or an OTP, \
reply exactly: SKIP"""
BOT_ASKS = ("\n(The bot is asking you something. If the task says the answer, reply to it with ask_site_bot – question = "
            "your short answer, or one of its reply buttons exactly; if it doesn't, ask_user.)")


def bot_asks(reply):
    """Is the bot waiting for an answer? Its reply offers buttons, ends in a question, or says what it still needs."""
    text = BUTTONS.sub("", str(reply or "")).strip()
    return bool(BUTTONS.search(str(reply or ""))) or bool(WANTS.search(text))


def bot_answer_messages(state, reply):
    """The messages for the small AI call that writes Krify's answer to the bot."""
    task = state.task_text + (f"\nGoal: {state.goal}" if state.goal else "")
    return [{"role": "system", "content": BOT_ANSWER_PROMPT},
            {"role": "user", "content": f"User's task: {task}\n\nThe bot said:\n{reply}"}]


def clean_answer(text):
    """The AI's answer for the bot → the text to send, or "" (SKIP, empty, too long, or personal details)."""
    answer = str(text or "").strip().strip("\"'").strip()
    if not answer or answer.upper().startswith("SKIP") or len(answer) > 200 or PERSONAL.search(answer):
        return ""
    return answer
BOT_FIRST_FAILED = ("[Krify tried asking the site's own chat bot first: \"{}\" – it didn't work: {}] Carry on with your "
                    "plan on the site; don't ask the bot again.")


def bot_first_args(state, task_groups):
    """The ask_site_bot arguments for asking the site's bot first, or None. Once per task, the first time the view has
    a 💬 CHAT BOT line, for an ACTION task that doesn't already name the bot (then the AI asks it as told) and holds no
    personal details; not for forms or Google Sheets/Docs. task_groups: the tool groups the task's words call for."""
    if state.bot_first_tried or state.bot_questions:
        return None
    line = BOT_LINE.search(state.view_text or "")
    task = state.task_text or ""
    if not line or QUESTION.search(task) or PERSONAL.search(task) or {"chatbot", "forms", "sheets"} & set(task_groups):
        return None
    if plan_leaves_site(state) or (SIMPLE_TASK.search(task) and not NOT_SIMPLE.search(task)):
        return None
    goal = (state.goal or task).strip().rstrip(".")
    args = {"question": f"Can you help me with this: {goal}"}
    if "open now" not in line.group(1) and (button := BOT_BUTTON.search(line.group(1))):
        args.update(element=int(button.group(1)), label=button.group(2))
    return args


def plan_leaves_site(state):
    """Does the plan's first step open some other site than the one in the tab? ("Open IRCTC Train Enquiry…" on
    amazon.in → yes; "Open indigo.in" on goindigo.in → no: one of its names is part of the address.)"""
    first = str(state.plan[0]) if state.plan else ""
    if not OPENS.search(first):
        return False
    host = re.sub(r"^https?://(www\.|m\.)?", "", (state.current_url or "").lower()).split("/")[0]
    names = [w for w in re.findall(r"[a-z0-9]+", first.lower()) if len(w) >= 3 and w not in NOT_A_NAME]
    return bool(host and names) and not any(w in host for w in names)


def bot_key(question):
    """A question without filler words, punctuation and case: 'Cancel my last order now!' → 'cancel my last order'."""
    words = re.findall(r"[a-z0-9]+", FILLER.sub(" ", str(question or "").lower()))
    return " ".join(words)


def check_bot_repeat(state, args):
    """A question the bot already answered this task → the refusal text; else None."""
    key = bot_key(args.get("question"))
    for asked in state.bot_questions:
        if bot_key(asked) == key:
            return ASKED_BEFORE.format(asked)
    return None


def note_bot_reply(state, question, result):
    """The bot replied: remember the question (asked once) and where and when, for the answer's source note."""
    state.bot_asked = True
    state.bot_questions.append(str(question or ""))
    state.bot_url = state.current_url
    state.seen.append(result)
    state.bot_seen_at = len(state.seen)  # what is read after this is not the bot's reply
