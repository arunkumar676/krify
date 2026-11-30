"""Before a summary goes out: was the whole article read?

read_article (extension/context/content.js) ends every result with a "Read so far" line – how many of the article's
paragraphs the AI has been sent. A model asked to summarise often answers from the first part only (one read_article
call is capped), so a summary sent while the article is only partly read is sent back once, with where to read on.
The second try goes through (the AI may know the rest doesn't matter), like the other checks in this layer.
"""

import re

# Keep in step with readSoFar() in content.js.
READ_SO_FAR = re.compile(r"\[Read so far: (?:all (\d+) paragraphs|(\d+) of (\d+) paragraphs[^\]]*?next unread: p(\d+))")
SUMMARY = re.compile(r"\b(summar(y|ies|i[sz]e\w*)|tl;?dr|overview|gist|key points|main points|recap|in short|brief(ly)?)\b",
                     re.I)
ARTICLE_CHECK = ("REJECTED – not sent to the user: the task asks for a summary, but you have read only {read} of the "
                 "article's {total} paragraphs ({share}%). Read the rest first – read_article whole=true from={next} – "
                 "then summarise the WHOLE article.")


def note_article_read(state, result):
    """Remember how much of the article the newest read_article result says has been read."""
    match = READ_SO_FAR.search(str(result or ""))
    if not match:
        return
    if match.group(1):
        total = int(match.group(1))
        state.article_read = (total, total, 0)
    else:
        state.article_read = (int(match.group(2)), int(match.group(3)), int(match.group(4)))


def check_article(state, summary):
    """A summary while the article is only partly read: reject once, saying where to read on."""
    if state.article_check_failed or not state.article_read or not SUMMARY.search(state.task_text or ""):
        return None
    read, total, next_unread = state.article_read
    if read >= total:
        return None
    state.article_check_failed = True
    return ARTICLE_CHECK.format(read=read, total=total, share=round(100 * read / total), next=next_unread)
