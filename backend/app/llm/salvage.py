"""Rescue what a model meant to say when Groq rejects its tool call.

gpt-oss on Groq (HTTP 400, code tool_use_failed / output_parse_failed) now and then writes its answer in a
shape Groq's own parser calls a tool call: a made-up tool name (`none`, `answer`, `commentary`, `name=done`) or
prose where the JSON arguments belong. Groq returns the raw output as `failed_generation`; asking again costs a
whole request and often fails the same way, while that text is usually exactly the answer. `salvage` turns the
shapes it is sure about into a normal reply and returns None for everything else (the caller then retries as
before). A salvaged answer is an ordinary reply, so every check in the agent loop still runs on it.

Pure functions, no network.
"""

import json
import re
import uuid

from openai.types.chat import ChatCompletionMessage
from openai.types.chat.chat_completion_message_tool_call import ChatCompletionMessageToolCall, Function

MIN_PROSE = 20  # characters: shorter is not an answer worth taking from a broken reply
MAX_RAW = 1500  # characters of failed_generation kept in the LLM report
WRAPPER = re.compile(r'^\s*\{\s*"name"\s*:\s*"(?P<name>[^"]*)"\s*,\s*"arguments"\s*:\s*', re.DOTALL)
ONLY_KEY = {"summary": "done", "question": "ask_user"}  # a call with just this argument is meant for that tool
# The model's own note to itself, not an answer ("We have answer. Need to call done with summary." / "User just said skip.
# Likely task done. Call done."): taking it from a broken reply sent that text to the user as the answer.
THINKING = re.compile(
    r"\b(call (the )?done|need(s)? to call|should call|likely (the )?task (is )?done|(the )?user (just )?(said|asked|asks|wants|says)|"
    r"we (already )?have (the )?answer|we need to (call|answer|respond|reply|provide|give)|we should (call|answer|respond|reply))\b",
    re.I)


def failed_generation(err):
    """The raw model output Groq attached to a 400 error ("" if there is none), as text."""
    body = getattr(err, "body", None)
    raw = body.get("failed_generation") if isinstance(body, dict) else None
    if raw is None:
        return ""
    return raw if isinstance(raw, str) else json.dumps(raw, ensure_ascii=False, default=str)


def describe(err, raw):
    """The error text for the LLM report: the provider's message plus what the model actually wrote."""
    return f"{err} | failed_generation: {raw[:MAX_RAW]}" if raw else str(err)


def _arguments(text):
    """The arguments after `"arguments":` as a dict when they are a JSON object (with or without the wrapper's
    closing brace), else None."""
    for candidate in (text, text[:-1] if text.endswith("}") else None):
        try:
            value = json.loads(candidate) if candidate else None
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    return None


def _prose(text):
    """`text` as a sentence-like answer, or None when it is code, JSON, a harmony control token or too short."""
    text = text.strip()
    if text.endswith("}") and text.count("}") > text.count("{"):  # the wrapper's closing brace
        text = text[:-1].rstrip()
    if len(text) < MIN_PROSE or text.startswith(("{", "[", "```")) or "<|" in text or "to=functions" in text:
        return None
    if THINKING.search(text):  # the model talking to itself: asked again instead
        return None
    return text


def salvage(raw, tool_names):
    """A ChatCompletionMessage for what the model meant, or None.

    - `{"name": X, "arguments": {"summary": …}}` with X not one of the request's tools → a `done` call
      (`{"question": …}` → `ask_user`), when that tool was offered;
    - `{"name": X, "arguments": <prose>}` with X not a tool, or bare prose → a plain-text message;
    - anything else (a real tool name, other arguments, empty, JSON, control tokens) → None."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    wrapper = WRAPPER.match(raw)
    if not wrapper:
        text = _prose(raw)
        return ChatCompletionMessage(role="assistant", content=text) if text else None
    if wrapper.group("name") in tool_names:
        return None  # the name was fine: the arguments are what failed, which is not guessed at here
    rest = raw[wrapper.end():].strip()
    if (args := _arguments(rest)) is not None:
        tool = ONLY_KEY.get(next(iter(args))) if len(args) == 1 else None
        value = next(iter(args.values()), None)
        if tool in tool_names and isinstance(value, str) and value.strip() and not THINKING.search(value):
            call = ChatCompletionMessageToolCall(
                id=f"call_salvaged_{uuid.uuid4().hex[:8]}", type="function",
                function=Function(name=tool, arguments=json.dumps(args, ensure_ascii=False)),
            )
            return ChatCompletionMessage(role="assistant", content=None, tool_calls=[call])
        return None
    text = _prose(rest)
    return ChatCompletionMessage(role="assistant", content=text) if text else None
