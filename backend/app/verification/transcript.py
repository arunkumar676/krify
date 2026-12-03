"""Before a summary of a video goes out: was the whole transcript read?

read_transcript (extension/context/content.js) ends every result with a "Transcript read so far" line – how many of the
transcript's parts the AI has been sent. The same story as verification/article.py: a model asked to summarise often
answers from the first part only (one read_transcript call is capped), so a summary sent while the transcript is only
partly read is sent back once, with where to read on. The second try goes through, like the other checks in this layer.
"""

import re

from app.verification.article import SUMMARY

# Keep in step with transcriptSoFar() in content.js.
TRANSCRIPT_SO_FAR = re.compile(r"\[Transcript read so far: (?:all (\d+) parts|(\d+) of (\d+) parts[^\]]*?next unread: t(\d+))")
TRANSCRIPT_CHECK = ("REJECTED – not sent to the user: the task asks for a summary, but you have read only {read} of the "
                    "video transcript's {total} parts ({share}%). Read the rest first – read_transcript whole=true "
                    "from={next} – then summarise the WHOLE video.")


# The user wants the video's own words, so the transcript is the right first step (not YouTube's Ask).
EXACT_WORDS = re.compile(r"\b(transcript|exact(ly)?|verbatim|word[- ]for[- ]word|quotes?|timestamps?)\b", re.I)
ASK_FIRST = ("NOT DONE – ask YouTube first: it is cheaper and reads the whole video for you. Call video with action=ask and "
             "value=the user's question (for a summary: \"Summarise this video in short bullet points\"). Use read_transcript "
             "only if ask isn't offered, fails or its answer is unclear.")


def check_ask_first(state):
    """read_transcript before YouTube's Ask was tried: refuse once and say to ask first (the model picked the
    dedicated tool over the `ask` action of video, even though the rule says Ask comes first). Not when the task
    wants the video's exact words, or after the nudge."""
    if state.ask_tried or state.ask_first_nudged or EXACT_WORDS.search(state.task_text or ""):
        return None
    state.ask_first_nudged = True
    return ASK_FIRST


TRANSCRIPT_FIRST = ("NOT DONE – the user wants the video's own words (exact words, a quote, a number or time that must be right): "
                    "YouTube's Ask paraphrases and can't be quoted. Use read_transcript (from/to for a section, or whole=true), "
                    "not ask.")


def check_transcript_first(state):
    """The other way round: Ask for a task that wants the video's exact words (the planner wrote an Ask step for "give me
    the exact words he says about the cat", and the answer then went out as quotes without being the video's words):
    refuse once, and say to read the transcript. Not after read_transcript was tried, nor after the nudge."""
    if state.transcript_tried or state.transcript_first_nudged or not EXACT_WORDS.search(state.task_text or ""):
        return None
    state.transcript_first_nudged = True
    return TRANSCRIPT_FIRST


def note_transcript_read(state, result):
    """Remember how much of the transcript the newest read_transcript result says has been read."""
    match = TRANSCRIPT_SO_FAR.search(str(result or ""))
    if not match:
        return
    if match.group(1):
        total = int(match.group(1))
        state.transcript_read = (total, total, 0)
    else:
        state.transcript_read = (int(match.group(2)), int(match.group(3)), int(match.group(4)))


def check_transcript(state, summary):
    """A summary while the transcript is only partly read: reject once, saying where to read on."""
    if state.transcript_check_failed or not state.transcript_read or not SUMMARY.search(state.task_text or ""):
        return None
    read, total, next_unread = state.transcript_read
    if read >= total:
        return None
    state.transcript_check_failed = True
    return TRANSCRIPT_CHECK.format(read=read, total=total, share=round(100 * read / total), next=next_unread)
