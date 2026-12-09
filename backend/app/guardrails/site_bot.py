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
