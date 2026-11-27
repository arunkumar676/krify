"""LLM report check: record fake requests (one ok, one failed, one with a screenshot) and assert the
report's numbers, the screenshot redaction, who may read it, pruning and deletion. Prints "ok" lines
(the run.py job fails on any assertion). Uses the in-memory database run.py sets up."""

import json

from openai.types.chat import ChatCompletion

from app import history
from app.llm import report

IMG = "data:image/png;base64," + "A" * 4096
TOOLS = [{"type": "function", "function": {"name": "click", "parameters": {}}}]


def completion(prompt, out, content="hi", tool=None, cached=None):
    message = {"role": "assistant", "content": content}
    if tool:
        message["tool_calls"] = [{"id": "c1", "type": "function", "function": {"name": tool, "arguments": "{}"}}]
    return ChatCompletion.model_validate({
        "id": "x", "object": "chat.completion", "created": 0, "model": "m",
        "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
        "usage": {"prompt_tokens": prompt, "completion_tokens": out, "total_tokens": prompt + out,
                  **({"prompt_tokens_details": {"cached_tokens": cached}} if cached is not None else {})},
    })


def call(response=None, status="ok", tools=TOOLS, model="groq:a", messages=None, attempt=0):
    messages = messages or [{"role": "system", "content": "sys"}, {"role": "user", "content": "task"}]
    report.record_call(model, "groq", attempt, messages, tools, {"reasoning_effort": "low"}, False, 120,
                       response, status, "boom" if status != "ok" else "")


task = history.start_task("find a mouse", "groq:a", "client-1")
other = history.start_task("someone else's", "groq:a", "client-2")
report.set_task(task)
call(completion(10, 2, content="plan"), tools=None)  # planner
report.set_step(1)
call(status="rate_limit", model="groq:a")
call(completion(100, 20, tool="click", cached=64), model="gemini:b", attempt=0,
     messages=[{"role": "user", "content": [{"type": "text", "text": "look"}, {"type": "image_url", "image_url": {"url": IMG}}]}])

r = report.task_report(task, "client-1")
t = r["totals"]
assert (t["calls"], t["ok"], t["failed"]) == (3, 2, 1), t
assert (t["prompt_tokens"], t["completion_tokens"], t["total_tokens"]) == (110, 22, 132), t
assert [c["seq"] for c in r["calls"]] == [1, 2, 3]
assert t["cached_tokens"] == 64 and [c["cached_tokens"] for c in r["calls"]] == [None, None, 64], "cached tokens"
assert [c["purpose"] for c in r["calls"]] == ["planner", "agent_step", "agent_step"]
assert r["calls"][0]["step"] is None and r["calls"][1]["step"] == 1
assert r["by_model"]["groq:a"]["failed"] == 1 and r["by_model"]["gemini:b"]["total_tokens"] == 120
assert r["calls"][2]["response"]["tool_calls"][0]["function"]["name"] == "click"
assert r["calls"][2]["request"]["tools"] == ["click"] and r["calls"][0]["request"]["tools"] == []
dump = json.dumps(r)
assert IMG not in dump and "[image ~4 KB]" in dump, "screenshot must be redacted"
md = report.task_report_markdown(r)
assert "LLM calls: 3 (2 ok, 1 failed)" in md and "[image ~4 KB]" in md and "boom" in md
assert "Sent 100 tokens (64 cached)" in md and "64 of the sent came from" in md
print("ok: totals, order, redaction, markdown")

assert report.task_report(task, "client-2") is None, "another client must not read it"
assert report.latest_task_id("client-1") == task
print("ok: only the owner can read it")

assert report.totals(task) == (3, 110, 22)
history.finish_task(task, "done", "x", 132, "groq:a", *report.totals(task))
assert history.recent("client-1")[0]["calls"] == 3
report.prune(keep=1)  # keeps only the newest task's text
pruned = report.task_report(task, "client-1")["calls"][0]
assert pruned["request"] is None and pruned["prompt_tokens"] == 10, "pruning drops text, keeps numbers"
assert "no longer stored" in report.task_report_markdown(report.task_report(task, "client-1"))
print("ok: history totals, pruning")

history.clear("client-1")
assert report.totals(task) == (0, 0, 0), "deleting a task deletes its calls"
print("ok: delete")

# The gate's call is labelled "router" (not "planner") and the purpose resets afterwards.
gated = history.start_task("hai", "groq:a", "client-1")
report.set_task(gated)
report.set_purpose("router")
call(completion(30, 5), tools=None)
report.set_purpose(None)
call(completion(10, 2), tools=None)
r = report.task_report(gated, "client-1")
assert [c["purpose"] for c in r["calls"]] == ["router", "planner"], r["calls"]
assert set(r["by_purpose"]) == {"router", "planner"}
assert "· router · groq:a" in report.task_report_markdown(r), "markdown must say router, not 'step None'"
print("ok: router purpose")

# Clearing the report: only this client's calls, History rows stay, the running task is kept.
mine, running, theirs = (history.start_task(t, "groq:a", c) for t, c in
                         [("old task", "client-1"), ("running now", "client-1"), ("not mine", "client-2")])
for t in (mine, running, theirs):
    report.set_task(t)
    call(completion(10, 2), tools=None)
    call(completion(20, 4), tools=None)
assert report.clear("client-1", keep_task_id=running) == 2 + 2, "gated task (from above) is cleared too"
assert report.totals(mine) == (0, 0, 0) and report.totals(theirs)[0] == 2, "other client's calls untouched"
assert report.totals(running)[0] == 2, "the running task keeps its calls"
assert any(i["id"] == mine for i in history.recent("client-1")), "History rows stay"
assert report.clear("client-1", keep_task_id=running) == 0 and report.clear("nobody") == 0
print("ok: clear")

# The gate's difficulty estimate (easy / medium / tough): none until the gate gives one, then saved on the task,
# listed in History and shown in the report. An old database without the column gets it added.
rated = history.start_task("compare laptops on amazon and flipkart", "groq:a", "client-3")
plain = history.start_task("sign in", "groq:a", "client-3")
assert report.task_report(rated, "client-3")["task"]["level"] == "", "no estimate until the gate gives one"
history.set_level(rated, "tough")
history.set_level(99999, "easy")  # no such task: ignored, no error
r = report.task_report(rated, "client-3")
assert r["task"]["level"] == "tough"
assert "Gate's difficulty estimate:** tough" in report.task_report_markdown(r)
assert "difficulty" not in report.task_report_markdown(report.task_report(plain, "client-3"))
levels = {i["text"]: i["level"] for i in history.recent("client-3")}
assert levels == {"compare laptops on amazon and flipkart": "tough", "sign in": ""}, levels
from app import db  # noqa: E402

with db.engine.begin() as conn:
    conn.exec_driver_sql("ALTER TABLE task DROP COLUMN level")  # what a database made before this column looks like
db._add_missing_columns()
assert {i["level"] for i in history.recent("client-3")} == {""}, "old rows read as 'no estimate'"
history.set_level(rated, "easy")
assert history.recent("client-3")[1]["level"] == "easy", "the new column works"
print("ok: difficulty level saved, listed, reported, migrated")
