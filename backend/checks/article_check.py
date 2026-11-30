"""Article check (no network): read_article's "Read so far" line is understood, a summary of a partly read article is
sent back once (verification/article.py), and the reading group is offered on an article page (Agent.page_groups).
Prints "ok" lines (the run.py job fails on any assertion)."""

from app.agent.state import TaskState
from app.context import prompt
from app.tools.describe import describe
from app.tools.ops import READ_OPS
from app.tools.schemas import TOOL_GROUPS, task_groups, tools_for
from app.verification.article import check_article, note_article_read

# What content.js readSoFar() writes (keep in step with it).
PART = "[p1] text\n[Read so far: 12 of 39 paragraphs (31%) – next unread: p13. For a summary, read the rest first.]"
ALL = "[p39] the end\n[End of the article.]\n[Read so far: all 39 paragraphs – the whole article.]"


def state(task):
    s = TaskState()
    s.start(task, False)
    return s


# ---- the "Read so far" line ----
s = state("summarize this article")
note_article_read(s, "(Not an article: no main body of text found on this page. Use read_text or find_text.)")
assert s.article_read is None, "a refusal says nothing about progress"
note_article_read(s, PART)
assert s.article_read == (12, 39, 13), s.article_read
note_article_read(s, ALL)
assert s.article_read == (39, 39, 0), s.article_read
print("ok: the Read so far line is understood (part, whole, and a refusal)")

# ---- a summary of a partly read article: sent back once, then allowed ----
s = state("summarize this article")
note_article_read(s, PART)
first = check_article(s, "The article says solar is cheap.")
assert first and first.startswith("REJECTED") and "12 of the article's 39" in first and "from=13" in first, first
assert check_article(s, "The article says solar is cheap.") is None, "the second try goes through"
print("ok: a summary after reading 31% is sent back once, pointing at p13")

s = state("give me the key points of this blog")
note_article_read(s, ALL)
assert check_article(s, "- point") is None, "the whole article was read"
s = state("what does the article say about battery prices?")
note_article_read(s, PART)
assert check_article(s, "4,999 dollars") is None, "a fact question needs only its section"
s = state("summarize this article")
assert check_article(s, "summary") is None, "no read_article at all (read_text was used): nothing to judge"
s = state("summarize this article")
note_article_read(s, PART)
s.start("thanks", False)
assert s.article_read is None and not s.article_check_failed, "a new message starts afresh"
print("ok: no rejection once it's all read, for a fact question, without read_article, or in a new task")

# ---- the tool, its group, its rule ----
assert TOOL_GROUPS["reading"] == ["read_article"] and "read_article" in READ_OPS
tool = next(t for t in tools_for({"basic", "reading"}) if t["function"]["name"] == "read_article")
assert set(tool["function"]["parameters"]["properties"]) == {"from", "to", "whole"}
assert "read_article" not in {t["function"]["name"] for t in tools_for({"basic"})}
assert "reading" in task_groups("summarize this article") and "reading" not in task_groups("buy a mouse")
assert "read_article" in prompt.system_prompt({"basic", "reading"}) and "read_article" not in prompt.system_prompt({"basic"})
assert describe("read_article", {}) == "📰 Read the article's outline"
assert describe("read_article", {"whole": True}) == "📰 Read the whole article"
assert describe("read_article", {"whole": True, "from": 13}) == "📰 Read the whole article from paragraph 13"
assert describe("read_article", {"from": 3, "to": 6}) == "📰 Read the article, paragraphs 3–6"
print("ok: read_article is in the reading group, sent with its rule only then, and described in the side panel")

# ---- offered on an article page ----
from app.agent.loop import Agent  # noqa: E402  (after the pure checks: building an Agent needs more of the app)


async def _noop(*_):
    return None


agent = Agent(_noop, _noop, _noop, _noop, client="check")
agent.state.view_text = 'PAGE  article · "Is solar worth it?" · top of page\n┌ MAIN'
assert "reading" in agent.page_groups()
agent.state.view_text = 'PAGE  list · "Mice" · top of page\n┌ MAIN'
assert "reading" not in agent.page_groups()
print("ok: the reading tools are offered on a PAGE article view only")
