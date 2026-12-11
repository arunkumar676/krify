"""The final answer: what the user sees when a task ends."""

import logging
import re

from app import history
from app.context import router
from app.llm import report
from app.verification.facts import unexplained_numbers, unverified_phrases

log = logging.getLogger("krify")

# The answer already says where its facts came from ("Alexa says…", "the chat bot replied…").
BOT_SAID = re.compile(r"\b(chat ?bot|bot|assistant|alexa|rufus|according to)\b", re.I)
BOT_NOTE = "\n(This comes from the site's chat bot – Krify didn't check it on the site.)"
# The bot said it can't help: nothing in the answer can have come from it (real run: Alexa refused a train question, the
# fares came from erail.in, and the note was still added because the answer wrote ₹1165 as "₹1 165").
BOT_REFUSED = re.compile(r"\b(can(no|')?t|can not|unable to|not able to)\s+(help|assist)|outside (of )?what i can|"
                         r"not something i can (help|do)|i('m| am) (only|best) (able|suited) to help", re.I)


def bot_note(text, state):
    """The site's chat bot answered this task (ask_site_bot) but the answer gives its facts as Krify's own: say so.
    The rule asks the AI to, and it doesn't always (first real test: Prime's prices as plain facts). Not when Krify
    went to another page afterwards and read the answer's numbers there ("ask the bot, then check the Prime page":
    ₹399 was checked)."""
    if not state.bot_asked or BOT_SAID.search(text or ""):
        return text
    reply = str(state.seen[state.bot_seen_at - 1]) if 0 < state.bot_seen_at <= len(state.seen) else ""
    if BOT_REFUSED.search(reply) and not re.search(r"\d{3}", reply.split("\n", 1)[-1]):
        return text
    later = state.seen[state.bot_seen_at:]
    if state.current_url != state.bot_url and not unexplained_numbers(text, later):
        # Krify went on to another page and its answer is what it did or read there ("searched and sorted"): not the bot's.
        return text
    return text + BOT_NOTE


def preview(text, limit=160):
    """Short one-line preview of a read result, for the dev-mode debug trace."""
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= limit else text[:limit] + "…"


class OutputMixin:
    """How a task ends: the final message in the side panel and the history record.

    Mixed into Agent (agent/loop.py): uses its connection (browser, ui, confirm, messages, …), its
    TaskState (self.state) and the other layers' methods through self."""

    async def try_gate(self, task):
        """The cheap-model gate (context/router.py): when the message needs no browser (chat, general
        knowledge) the cheap model's reply is the answer and the agent never starts. Returns True when it
        answered, False to carry on with the agent (also whenever the gate is off or has any problem).
        For a message that goes on to the agent, the gate's difficulty estimate (easy / medium / tough) is sent
        to the side panel and saved on the task; no estimate (gate off, failed, none given) = nothing is shown."""
        self.router_groups = None  # unknown until the gate answers: then all tools are sent
        self.task_level = None  # likewise: no estimate until the gate gives one
        cheap = router.cheap_model()
        if not cheap:
            return False
        report.set_purpose("router")
        try:
            kind, reply, tokens, self.router_groups, level = await router.gate(task, self.last_task, self.gate_tail, cheap)
        finally:
            report.set_purpose(None)
        self.tokens += tokens
        if kind == "task":
            self.gate_tail = ""  # a browser task follows: the chit-chat context no longer applies
            if level:
                self.task_level = level
                history.set_level(self.task_id, level)
                await self.ui("level", level)
            return False
        self.gate_tail = router.tail_of(task, reply)
        self.model = cheap
        await self.finish("done", reply, verify=False)  # its own words, not read from a page: nothing to fact-check
        return True

    async def finish(self, kind, text, verify=True):
        """Send the final message, with how many tokens the task used, and save the result."""
        log.info("Task used %d tokens", self.tokens)
        if kind == "done" and verify:
            if missing := unexplained_numbers(text, self.state.seen):
                text = f"{text}\n⚠️ Krify couldn't confirm these numbers on the pages it read: {', '.join(missing)}"
            if missing := unverified_phrases(text, self.state.seen):
                text = f"{text}\n⚠️ Krify couldn't confirm these names on the pages it read: {', '.join(missing)}"
            text = bot_note(text, self.state)
        self.end_task(kind, text)
        if self.dev_mode and self.trace:
            steps = "\n".join(f"{i}. {t}" for i, t in enumerate(self.trace, 1))
            text = f"{text}\n\n🔍 Debug trace:\n{steps}"
        if kind == "done":
            detail = ""
            if self.task_id and (t := report.totals(self.task_id))[0]:
                detail = f" ({t[1] / 1000:.1f}k sent / {t[2] / 1000:.1f}k received, {t[0]} LLM calls)"
            text = f"{text}\n· used {self.tokens / 1000:.1f}k tokens{detail}"
        # A question that hands the sign-in to the user: the panel adds an "I've signed in – continue" button.
        await self.ui("ask_login" if kind == "ask" and self.state.ask_login else kind, text)

    def end_task(self, status, summary):
        """Save how the task ended (done / ask / stopped / error) in the history."""
        self.last_status = status
        if self.in_agent and status != "ask":  # ("ask": the task goes on with the user's answer)
            self.remember_task(status, summary)
        self.in_agent = False
        if self.task_id:
            calls, sent, received = report.totals(self.task_id)
            history.finish_task(self.task_id, status, summary, self.tokens, self.model, calls, sent, received)
            report.prune()
