"""Broken-reply check (no network): what llm/salvage.py takes from the raw output of a rejected tool call, and what
llm/client.py `_try_model` does with it – use it at once, or ask again with a changed temperature. Uses the
in-memory database run.py sets up. Prints "ok" lines (the run.py job fails on any assertion)."""

import asyncio
import json

import httpx
import openai
from openai.types.chat import ChatCompletion

from app import history
from app.llm import client, report
from app.llm.salvage import MAX_RAW, describe, failed_generation, salvage

TOOLS = {"done", "click", "ask_user", "plan"}
PROSE = "The page is the homepage of Core Chain Logistica, presenting its logistics services and contact details."


def done_summary(msg):
    """The summary of a salvaged `done` call, asserting it is exactly one such call and nothing else."""
    assert msg is not None and msg.content is None and len(msg.tool_calls) == 1, msg
    call = msg.tool_calls[0]
    assert call.function.name == "done" and call.id.startswith("call_salvaged_"), call
    dumped = call.model_dump(exclude_none=True)  # what loop.py appends to the chat
    assert dumped["type"] == "function" and set(dumped) == {"id", "type", "function"}, dumped
    return json.loads(call.function.arguments)["summary"]


# ---- the shapes seen in real logs ----
# 1) a `done` call with a made-up tool name (the model's own words are in `summary`)
assert done_summary(salvage('{"name": "none", "arguments": {\n  "summary": "Google homepage opened."\n}}', TOOLS)) == "Google homepage opened."
# ... also without the wrapper's closing brace, and with the 'name=done' variant
assert done_summary(salvage('{"name": "none", "arguments": {"summary": "Done it."}', TOOLS)) == "Done it."
assert done_summary(salvage('{"name": "name=done", "arguments": {"summary": "Opened it."}}', TOOLS)) == "Opened it."
# 2) the whole answer written as prose where the JSON arguments belong → a plain-text reply, wrapper brace dropped
for raw in ('{"name": "answer", "arguments": ' + PROSE, '{"name": "answer", "arguments": ' + PROSE + "}",
            '{"name": "commentary", "arguments": \n' + PROSE + "\n}"):
    msg = salvage(raw, TOOLS)
    assert msg is not None and msg.tool_calls is None and msg.content == PROSE, (raw, msg)
# 3) bare prose, no wrapper
assert salvage(PROSE, TOOLS).content == PROSE
# a question for the user, only when ask_user was offered
assert salvage('{"name": "ask", "arguments": {"question": "Which size?"}}', TOOLS).tool_calls[0].function.name == "ask_user"
assert salvage('{"name": "ask", "arguments": {"question": "Which size?"}}', {"done"}) is None
print("ok: salvaged shapes")

# ---- what is NOT taken (the caller asks again as before) ----
NOT_TAKEN = {
    "unknown arguments": '{"name": "commentary", "arguments": {"foo": "bar"}}',
    "two arguments": '{"name": "none", "arguments": {"summary": "a", "extra": "b"}}',
    "empty summary": '{"name": "none", "arguments": {"summary": ""}}',
    "non-text summary": '{"name": "none", "arguments": {"summary": 5}}',
    "no arguments": '{"name": "none", "arguments": {}}',
    "real tool, prose arguments": '{"name": "done", "arguments": ' + PROSE + "}",
    "real tool, other arguments": '{"name": "click", "arguments": {"summary": "x"}}',
    "too short": '{"name": "answer", "arguments": Done.}',
    "json instead of prose": '{"reason": "bad", "attempted_arguments": "' + "x" * 40 + '"}',
    "list": '["' + PROSE + '"]',
    "code fence": "```json\n" + PROSE + "\n```",
    "harmony control tokens": "<|channel|>commentary to=functions.click <|message|>" + PROSE,
    "function recipient": "to=functions.click " + PROSE,
    "empty": "", "blank": "   \n", "none": None, "not text": 42,
    # the model's own note to itself, seen in real logs as the "answer" sent to the user
    "note as a done summary": '{"name": "none", "arguments": {"summary": "We have answer. Need to call done with summary."}}',
    "note as bare prose": 'User just said "skip". We clicked skip already. Likely task done. Call done.',
    "note as wrapper prose": '{"name": "answer", "arguments": We have answer. Need to call done with summary.}',
}
for name, raw in NOT_TAKEN.items():
    assert salvage(raw, TOOLS) is None, (name, salvage(raw, TOOLS))
print("ok: not salvaged:", ", ".join(NOT_TAKEN))
# a real answer that only sounds a little like a note is still taken
REAL = "The real name of the streamer known as chocoTaco is Jacob Throop, often called Jake."
assert salvage(REAL, TOOLS).content == REAL
assert done_summary(salvage('{"name": "none", "arguments": {"summary": "Ad skipped and the video is playing."}}', TOOLS)) == "Ad skipped and the video is playing."
print("ok: real answers are still salvaged")


# ---- the raw output is read from the error and kept for the LLM report ----
def bad_request(failed, code="tool_use_failed", message="Tool call validation failed"):
    body = {"message": message, "type": "invalid_request_error", "code": code}
    if failed is not None:
        body["failed_generation"] = failed
    return openai.BadRequestError(message, response=httpx.Response(400, request=httpx.Request("POST", "https://x")), body=body)


assert failed_generation(bad_request("raw text")) == "raw text"
assert json.loads(failed_generation(bad_request({"reason": "bad"}))) == {"reason": "bad"}
assert failed_generation(bad_request(None)) == ""
assert failed_generation(ValueError("not an API error")) == ""
assert describe(bad_request("x"), "") == "Tool call validation failed"
assert "failed_generation: raw text" in describe(bad_request("raw text"), "raw text")
assert len(describe(bad_request("x"), "y" * 10 * MAX_RAW)) < 200 + MAX_RAW, "raw output is cut"
print("ok: failed_generation read and described")


# ---- _try_model: salvage at once, ask again with a different temperature ----
class FakeCompletions:
    """Answers the scripted outcomes in order (an Exception is raised) and remembers what it was sent."""

    def __init__(self, outcomes):
        self.outcomes, self.sent = list(outcomes), []

    async def create(self, **kwargs):
        self.sent.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def completion(text):
    return ChatCompletion.model_validate({
        "id": "x", "object": "chat.completion", "created": 0, "model": "m",
        "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": text}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
    })


MODEL = "fake:m"
client.MODELS[MODEL] = {"label": "Fake", "tier": "strong", "extra": {"reasoning_effort": "low"}}
client.PROVIDERS["fake"] = {"name": "Fake"}
TOOL_LIST = [{"type": "function", "function": {"name": n, "parameters": {}}} for n in sorted(TOOLS)]
MESSAGES = [{"role": "system", "content": "sys"}, {"role": "user", "content": "task"}]


def run(outcomes, tools=TOOL_LIST):
    """(result of _try_model, what the fake API was sent, the report's calls) for one scripted conversation."""
    fake = FakeCompletions(outcomes)
    client._clients["fake"] = type("Fake", (), {"chat": type("Chat", (), {"completions": fake})})()
    client._blocked_until.pop(MODEL, None)
    task = history.start_task("t", MODEL, "client-x")
    report.set_task(task)
    result = asyncio.run(client._try_model(MODEL, MESSAGES, tools, None))
    return result, fake.sent, report.task_report(task, "client-x")["calls"]


# a salvageable answer: one request, no retry, no tokens counted, recorded as "salvaged" with the raw text
result, sent, calls = run([bad_request('{"name": "none", "arguments": {"summary": "All done here."}}')])
assert result is not None and result[1] == 0 and done_summary(result[0]) == "All done here."
assert len(sent) == 1 and "temperature" not in sent[0], sent
assert [c["status"] for c in calls] == ["salvaged"] and '"summary": "All done here."' in calls[0]["error"], calls
assert client._blocked_until.get(MODEL) is None, "a salvaged reply must not block the model"

# plain prose in a broken call becomes a plain-text reply
result, sent, calls = run([bad_request('{"name": "answer", "arguments": ' + PROSE, code="output_parse_failed")])
assert result[0].content == PROSE and result[0].tool_calls is None and len(sent) == 1

# not salvageable: asked again, attempt 0 as before, then 0.3, then 0.1 – and the raw output is in every report row
unreadable = '{"name": "commentary", "arguments": {"foo": "bar"}}'
result, sent, calls = run([bad_request(unreadable), bad_request(unreadable), completion("fine")])
assert result is not None and result[0].content == "fine" and result[1] == 12, result
assert ["temperature" in s for s in sent] == [False, True, True], sent
assert [s.get("temperature") for s in sent] == [None, 0.3, 0.1], sent
assert all(s["reasoning_effort"] == "low" for s in sent), "the model's own settings stay"
assert [c["status"] for c in calls] == ["broken_reply", "broken_reply", "ok"], calls
assert [c["request"]["settings"].get("temperature") for c in calls] == [None, 0.3, 0.1], "the report shows what was sent"
assert all("failed_generation:" in c["error"] and unreadable in c["error"] for c in calls[:2])

# all three attempts fail: the model is blocked and the caller moves on to another one
result, sent, calls = run([bad_request(unreadable)] * 3)
assert result is None and len(sent) == 3 and client._blocked_until.get(MODEL), (result, len(sent))
assert [c["status"] for c in calls] == ["broken_reply"] * 3

# another kind of 400 is never salvaged, even when its failed_generation would be
result, sent, calls = run([bad_request('{"name": "none", "arguments": {"summary": "x y z"}}', code="invalid_request_error")])
assert result is None and len(sent) == 1 and [c["status"] for c in calls] == ["rejected"], calls

# no tools offered (a plain-text request): a `done` call is never made up, so it is asked again like any broken reply
result, sent, calls = run([bad_request('{"name": "none", "arguments": {"summary": "All done here."}}')] * 3, tools=None)
assert result is None and len(sent) == 3, "no tool call may be made up when no tools were offered"
print("ok: _try_model salvages, retries with 0.3 / 0.1, blocks after three failures")
