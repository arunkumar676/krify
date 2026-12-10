"""A site's pop-up asks the user to choose something the task doesn't settle – the site's language.

Real run (IRCTC, "Welcome to IRCTC – Please select your preferred language", buttons हिंदी / English): the AI hunted for
"English" for ~10 steps. Which language is the user's choice, not Krify's: when the task doesn't name one, Krify asks the
user in code (no AI call), with the pop-up's own buttons as the choices. When the task names one ("always choose English"),
the AI clicks it as told."""

import re

# The pop-up asks for a language (English, or the Hindi word भाषा = language).
LANGUAGE_ASK = re.compile(r"\b(select|choose|pick|preferred|change)\b\W+(\w+\W+){0,4}?languages?\b|भाषा", re.I)
# The task already says which language (or the user answered: "(You asked the user; they answered: English)").
NAMED = re.compile(r"\b(english|hindi|telugu|tamil|kannada|malayalam|marathi|bengali|bangla|gujarati|punjabi|odia|oriya|"
                   r"urdu|assamese|french|spanish|german|arabic|chinese|japanese|languages?)\b|[ऀ-෿]", re.I)
POPUP = re.compile(r"^🔲 ")
PART = re.compile(r"^┌ ")
BUTTON = re.compile(r'^\s*\[\d+\] (?:button|link|clickable|option|radio|input radio)\b[^"]*"([^"]{1,30})"')
NOT_A_CHOICE = re.compile(r"^\s*(×|x|close|cancel|skip|later|not now|ok|okay|done|submit|continue|next|back)\s*$", re.I)

LANGUAGE_QUESTION = "The site asks which language to use. Which one should I choose?\n{}"


def popup_text(view):
    """The open pop-up's part of the page view (from its 🔲 line to the next ┌ part), or ''."""
    lines, inside = [], False
    for line in (view or "").splitlines():
        if POPUP.match(line):
            inside = True
        elif inside and PART.match(line):
            break
        if inside:
            lines.append(line)
    return "\n".join(lines)


def language_question(state):
    """The question to put to the user, with the pop-up's choices as '- choice' lines, or None: asked once per task,
    only when an open pop-up asks for a language, the task names none and the pop-up offers 2+ choices."""
    if state.choice_asked:
        return None
    popup = popup_text(state.view_text)
    if not popup or not LANGUAGE_ASK.search(popup) or NAMED.search(state.task_text or ""):
        return None
    choices = []
    for line in popup.splitlines():
        if (m := BUTTON.match(line)) and not NOT_A_CHOICE.match(m.group(1)) and m.group(1) not in choices:
            choices.append(m.group(1).strip())
    if len(choices) < 2:
        return None
    return LANGUAGE_QUESTION.format("\n".join(f"- {c}" for c in choices))
