"""The [Your task] / [Your plan] / [Your notes] lines sent to the AI with every page view."""

import re

BOT_HINT_STEPS = 8  # steps on a page with the site's chat bot, not asked yet, before the tip (guardrails/progress.py)
BOT_TIP = ("[Tip] This site has its own chat bot (💬 CHAT BOT) and you've taken {} steps here. If you're stuck or going "
           "slowly, ask it once with ask_site_bot – how to do the step you're on, or to do it for you – then use its reply.")


def header(state):
    """'[Your task] … [Your plan] … [Your notes] …' – sent with every page view."""
    lines = [f"[Your task] {state.task_text}"]
    if state.goal:
        lines.append(f"[Goal] {state.goal}")
    if state.plan:
        lines.append("[Your plan] " + " | ".join(f"{i}. {s}" for i, s in enumerate(state.plan, 1)))
    if state.notes:
        lines.append("[Your notes] " + " | ".join(state.notes))
    if state.done_when:
        lines.append(f"[Done when] {state.done_when}")
    if (state.bot_steps >= BOT_HINT_STEPS and not state.bot_questions
            and re.search(r"^💬 CHAT BOT", state.view_text or "", re.M)):
        lines.append(BOT_TIP.format(state.bot_steps))
    return "\n".join(lines)
