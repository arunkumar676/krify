"""Transcript check (no network): read_transcript's "Transcript read so far" line is understood, a summary of a partly
read transcript is sent back once (verification/transcript.py), and the tool is in the media group with its rule.
Prints "ok" lines (the run.py job fails on any assertion). The extension side (content.js readTranscript) needs a real
YouTube page: checks/js/transcript_test.js runs its parts-grouping on a fake page when Node is installed."""

from app.agent.state import TaskState
from app.context import prompt
from app.tools.describe import describe
from app.tools.ops import READ_OPS
from app.tools.schemas import TOOL_GROUPS, task_groups, tools_for
from app.verification.transcript import check_transcript, note_transcript_read

# What content.js transcriptSoFar() writes (keep in step with it).
PART = "[t1] 0:00 hi\n[Transcript read so far: 6 of 25 parts (24%) – next unread: t7. For a summary, read the rest first.]"
ALL = "[t25] 14:50 bye\n[End of the transcript.]\n[Transcript read so far: all 25 parts – the whole transcript.]"


def state(task):
    s = TaskState()
    s.start(task, False)
    return s


# ---- the "Transcript read so far" line ----
s = state("summarize this video")
note_transcript_read(s, "Error: There is no “Show transcript” button on this page")
assert s.transcript_read is None, "an error says nothing about progress"
note_transcript_read(s, PART)
assert s.transcript_read == (6, 25, 7), s.transcript_read
note_transcript_read(s, ALL)
assert s.transcript_read == (25, 25, 0), s.transcript_read
print("ok: the Transcript read so far line is understood (part, whole, and an error)")

# ---- a summary of a partly read transcript: sent back once, then allowed ----
s = state("summarize this video")
note_transcript_read(s, PART)
first = check_transcript(s, "The video is about phones.")
assert first and first.startswith("REJECTED") and "6 of the video transcript's 25" in first and "from=7" in first, first
assert check_transcript(s, "The video is about phones.") is None, "the second try goes through"
print("ok: a summary after reading 24% is sent back once, pointing at t7")

s = state("give me the key points of this video")
note_transcript_read(s, ALL)
assert check_transcript(s, "- point") is None, "the whole transcript was read"
s = state("where does he talk about the editing workflow?")
note_transcript_read(s, PART)
assert check_transcript(s, "at 8:04") is None, "a question about one place needs only its section"
s = state("summarize this video")
assert check_transcript(s, "summary") is None, "no read_transcript at all: nothing to judge"
s = state("summarize this video")
note_transcript_read(s, PART)
s.start("thanks", False)
assert s.transcript_read is None and not s.transcript_check_failed, "a new message starts afresh"
print("ok: no rejection once it's all read, for a question about one place, without read_transcript, or in a new task")

# ---- the real content.js code on a fake YouTube page (needs Node): its lines are what the server reads ----
import json  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
from pathlib import Path  # noqa: E402

node = shutil.which("node")
if not node:
    print("skip: Node is not installed – content.js's transcript code was not run")
else:
    run = subprocess.run([node, str(Path(__file__).parent / "js" / "transcript_test.js")], capture_output=True, text=True,
                         encoding="utf-8", timeout=60)
    assert run.returncode == 0, run.stderr[-2000:]
    out = json.loads(run.stdout.strip().splitlines()[-1])
    s = state("summarize this video")
    note_transcript_read(s, out["outline"])
    assert s.transcript_read == (0, 20, 1), s.transcript_read
    note_transcript_read(s, out["some"])
    assert s.transcript_read == (3, 20, 4), s.transcript_read
    first = check_transcript(s, "A summary")
    assert first and "3 of the video transcript's 20" in first and "from=4" in first, first
    note_transcript_read(s, out["whole"])
    assert s.transcript_read == (20, 20, 0), s.transcript_read
    print("ok: content.js's transcript reader (fake page: button, 20 parts, chapters, cache) writes lines the server understands")

# ---- YouTube's own Ask (video action "ask"): the real content.js code on a fake panel (needs Node), and the tool text ----
if node:
    run = subprocess.run([node, str(Path(__file__).parent / "js" / "ask_test.js")], capture_output=True, text=True,
                         encoding="utf-8", timeout=60)
    assert run.returncode == 0, run.stderr[-2000:]
    reply = json.loads(run.stdout.strip().splitlines()[-1])["reply"]
    assert reply.startswith("YouTube's AI answered") and "Lens Correction" in reply and "AI can make mistakes" not in reply, reply
    print("ok: content.js's Ask code (fake panel: open, type, send, wait for the streamed answer, drop footer and suggestions)")
video_tool = next(t for t in tools_for({"basic", "media"}) if t["function"]["name"] == "video")
assert "ask" in video_tool["function"]["parameters"]["properties"]["action"]["enum"]
assert "media" in task_groups("ask this video what the settings are") and "video ask" in prompt.system_prompt({"basic", "media"})
assert "video ask" not in prompt.system_prompt({"basic"})
assert describe("video", {"action": "ask", "value": "what settings?"}) == "🎬 Video: ask what settings?"
print("ok: the video tool has the ask action, its rule is sent with the media group only, and it is described in the side panel")

# ---- a summary read in two goes: the first read must still be in full for the last request (real Agent.run, replay) ----
import os  # noqa: E402
import sys  # noqa: E402

env = {**os.environ, "REPLAY_VERBOSE": "1", "PYTHONUTF8": "1"}
rep = subprocess.run([sys.executable, "-m", "checks.replay", "transcript_kept"], capture_output=True, text=True, encoding="utf-8",
                     env=env, cwd=str(Path(__file__).parent.parent), timeout=120)
assert rep.returncode == 0, rep.stderr[-2000:]
asks = [json.loads(line.split("ask_ai: ", 1)[1]) for line in rep.stdout.splitlines() if line.startswith("[transcript_kept] ask_ai: ")]
assert len(asks) == 3, f"expected 3 AI requests, got {len(asks)}"
last = " ".join(str(m.get("content")) for m in asks[-1]["messages"])
assert "FIRST-HALF-MARKER" in last and "SECOND-HALF-MARKER" in last, "the last request must hold BOTH transcript reads in full"
assert "older screen text removed" not in last, "a transcript read must not be replaced by the 'older screen text' placeholder"
print("ok: a summary read in two goes keeps both reads in full (no re-reading of the first half)")

# ---- the tool, its group, its rule ----
assert "read_transcript" in TOOL_GROUPS["media"] and "read_transcript" in READ_OPS
tool = next(t for t in tools_for({"basic", "media"}) if t["function"]["name"] == "read_transcript")
assert set(tool["function"]["parameters"]["properties"]) == {"from", "to", "whole"}
assert "read_transcript" not in {t["function"]["name"] for t in tools_for({"basic"})}
assert "media" in task_groups("summarize this video") and "media" in task_groups("get the transcript")
assert "media" not in task_groups("summarize this article") and "media" not in task_groups("buy a mouse")
assert "read_transcript" in prompt.system_prompt({"basic", "media"}) and "read_transcript" not in prompt.system_prompt({"basic"})
assert describe("read_transcript", {}) == "📝 Read the video's transcript outline"
assert describe("read_transcript", {"whole": True}) == "📝 Read the whole transcript"
assert describe("read_transcript", {"whole": True, "from": 7}) == "📝 Read the whole transcript from part 7"
assert describe("read_transcript", {"from": 3, "to": 6}) == "📝 Read the transcript, parts 3–6"
print("ok: read_transcript is in the media group, sent with its rule only then, and described in the side panel")
