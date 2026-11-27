"""Does a new message point back to the previous task? Decided in code, not left to a model.

The gate (router.py) and the planner (understand.py) are shown the previous task so that "now on flipkart" or
"do it again" make sense. Their prompts say to use it only for such a follow-up, but the models don't obey: a
YouTube request after a contact-form task was planned as that form again. So the previous task is only
handed over when the new message looks like a follow-up. A wrong "yes" costs what it always did (a model
may be misled); a wrong "no" costs a follow-up its context, which the agent still has from the chat's digest.
"""

import re

PREVIOUS_CHARS = 200  # how much of the previous task a model is shown
SHORT_WORDS = 2  # "flipkart", "on flipkart": too short to stand on its own, so it is read as a follow-up

# Words that refer to something said before. Not "this" (= the current page), "here", "then" / "last" (common
# in a fresh multi-step task: "search X, then open the first result", "the last 5 videos").
POINTERS = frozenset({
    "it", "its", "that", "those", "them", "they", "same", "again", "also", "there", "now", "instead", "another",
    "too", "previous", "earlier", "continue", "retry", "redo",
})


def points_back(task):
    """True when the message may refer to the previous task."""
    words = re.findall(r"[a-z0-9']+", task.lower())
    return len(words) <= SHORT_WORDS or any(word in POINTERS for word in words)


def previous_for(task, last_task):
    """The part of the previous task to show a model next to this message ("" = show nothing)."""
    if not last_task or not points_back(task):
        return ""
    return last_task[:PREVIOUS_CHARS]
