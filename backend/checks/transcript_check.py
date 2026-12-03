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
# Ask first, the transcript as the fallback (and for exact words): the order the rule gives them in
assert prompt.MEDIA.index("video ask") < prompt.MEDIA.index("read_transcript"), "the media rule must name Ask before the transcript"
assert "If Ask isn't offered, fails" in prompt.MEDIA and "exact words" in prompt.MEDIA, "the fallback and the exact-words case are in the rule"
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

# ---- a quote that ends in "?" is an answer, not a question to the user (the first real exact-words test ended as an "ask") ----
from app.output.text_reply import plain_answer, quoted_from  # noqa: E402

QUOTE = ("Mary, why don’t you go here? Look, I got you this new cat bed. Look. Yeah. Why do you want to try it or you just "
         "want to completely avoid it like it’s made of poison?")
assert plain_answer(QUOTE) == "ask", "the root cause: text ending in a question mark reads as a question for the user"
read_once = [f'[Transcript] "Demo" – 26:00\n[t49] 25:30 something else entirely\n[t50] 25:35 {QUOTE}\n[End of the transcript.]']
assert quoted_from(QUOTE, read_once), "a passage that was read, word for word, is a quote"
assert quoted_from(f"“{QUOTE}”", read_once), "also inside quotation marks"
across = ["[t49] 25:30 Mary, why don't you go here? Look,\n[t50] 25:35 I got you this new cat bed. Why do you want to try it?"]
assert quoted_from("Mary, why don’t you go here? Look, I got you this new cat bed. Why do you want to try it?", across), \
    "a quote that runs over two parts (the [tN] time markers between them are ignored, curly apostrophes too)"
assert not quoted_from("Which storage size do you want, 128 GB or 256 GB for the iPhone 16e?", read_once), "a real question is not a quote"
assert not quoted_from("Why do you want to try it?", read_once), "too short to tell"
assert not quoted_from(QUOTE, []) and not quoted_from(QUOTE, None), "nothing read: nothing to quote"
print("ok: a passage the AI read is an answer even when it ends in '?'; a real question to the user is still a question")

# ---- Ask comes first: read_transcript before Ask is refused once (the model prefers the dedicated tool) ----
from app.verification.transcript import check_ask_first  # noqa: E402

s = state("summarize this video")
first = check_ask_first(s)
assert first and first.startswith("NOT DONE") and "action=ask" in first and "read_transcript" in first, first
assert check_ask_first(s) is None, "refused once only"
s = state("summarize this video")
s.ask_tried = True
assert check_ask_first(s) is None, "after Ask was tried (even a failed one) the transcript is the fallback"
for wants_the_words in ("give me the exact words he says about the camera", "read the transcript and summarize it",
                        "quote him on the price", "what is said at the timestamp 3:57", "what does he say word for word"):
    assert check_ask_first(state(wants_the_words)) is None, wants_the_words
s = state("summarize this video")
s.ask_tried = s.ask_first_nudged = True
s.start("thanks", False)
assert not s.ask_tried and not s.ask_first_nudged, "a new message starts afresh"
print("ok: read_transcript before Ask is refused once; not for 'transcript' / 'exact words' tasks, nor after Ask was tried")

# ... and the other way round: a task that wants the exact words goes to the transcript, not to Ask
from app.verification.transcript import check_transcript_first  # noqa: E402

s = state("give me the exact words he says about the cat")
refused = check_transcript_first(s)
assert refused and refused.startswith("NOT DONE") and "read_transcript" in refused and "paraphrases" in refused, refused
assert check_transcript_first(s) is None, "refused once only"
s = state("give me the exact words he says about the cat")
s.transcript_tried = True
assert check_transcript_first(s) is None, "after read_transcript was tried (even a failed one) Ask is allowed"
for ordinary in ("summarize this video", "what camera settings does he disable?", "ask this video who the creator is"):
    assert check_transcript_first(state(ordinary)) is None, ordinary
s = state("quote him on the price")
s.transcript_tried = s.transcript_first_nudged = True
s.start("thanks", False)
assert not s.transcript_tried and not s.transcript_first_nudged, "a new message starts afresh"
print("ok: Ask for an exact-words task is refused once and sent to the transcript; ordinary questions are not")

rep = subprocess.run([sys.executable, "-m", "checks.replay", "transcript_first_guard"], capture_output=True, text=True, encoding="utf-8",
                     env={**os.environ, "PYTHONUTF8": "1"}, cwd=str(Path(__file__).parent.parent), timeout=120)
assert rep.returncode == 0, rep.stderr[-2000:]
calls = [json.loads(line.split("browser: ", 1)[1])[0] for line in rep.stdout.splitlines() if line.startswith("[transcript_first_guard] browser: ")]
assert "read_transcript" in calls and "video" not in calls, f"the transcript must be read and Ask not called: {calls}"
assert "The exact words are wanted" in rep.stdout, "the side panel says why the step was refused"
print("ok: replay – the AI's Ask is refused for 'exact words', it reads the transcript instead")

rep = subprocess.run([sys.executable, "-m", "checks.replay", "ask_first_guard"], capture_output=True, text=True, encoding="utf-8",
                     env={**os.environ, "PYTHONUTF8": "1"}, cwd=str(Path(__file__).parent.parent), timeout=120)
assert rep.returncode == 0, rep.stderr[-2000:]
browser = [json.loads(line.split("browser: ", 1)[1])[0] for line in rep.stdout.splitlines() if line.startswith("[ask_first_guard] browser: ")]
assert "video" in browser and "read_transcript" not in browser, f"the transcript must not be read, Ask must be called: {browser}"
assert "Asking YouTube first" in rep.stdout, "the side panel says why the step was refused"
print("ok: replay – the AI's read_transcript is refused, it asks YouTube, and the transcript is never read")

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
