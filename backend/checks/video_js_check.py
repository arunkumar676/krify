"""In-browser video check: the REAL extension/context/content.js `videoControl` in headless Chrome (no extension, no server).

A `video` call that comes in the same reply as the click that opens the video runs while the player is still being
built. This checks the waiting that makes that safe, against scripted players (checks/js/video_page.html): one that
shows up late, one that loads late, one that puts the speed back, one that swaps to another file, one that never loads
and a page with no video. Times are measured in the page; Chrome runs with virtual time so the waits cost nothing real.
Skipped (exit 0) when there is no Chrome. Prints "ok" lines (the run.py job fails on any assertion)."""

import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAGE = HERE / "js" / "video_page.html"

chrome = next((path for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome")
               if (path := shutil.which(name))), None)
if not chrome:
    print("skip: no Chrome / Chromium found – the in-page checks were not run")
    sys.exit(0)

with tempfile.TemporaryDirectory() as profile:
    run = subprocess.run(
        [chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-extensions", f"--user-data-dir={profile}",
         "--allow-file-access-from-files", "--virtual-time-budget=120000", "--dump-dom", PAGE.as_uri()],
        capture_output=True, text=True, timeout=180)
match = re.search(r'<pre id="result">(.*?)</pre>', run.stdout, re.S)
assert match, f"the test page produced no result (Chrome exit {run.returncode}):\n{run.stdout[-1500:]}\n{run.stderr[-1500:]}"
out = json.loads(html.unescape(match.group(1)))
assert "crash" not in out, out["crash"]


def ok(case):
    assert case["ok"], case
    return case["value"]


# A. nothing to wait for
value = ok(out["ready"])
assert "at 2x" in value and out["ready"]["ms"] < 1500, out["ready"]
print(f'ok: a player that is already loaded gets the speed at once ({out["ready"]["ms"]} ms)')

# B. the video appears after the call started
value = ok(out["late"])
assert "at 2x" in value and out["late"]["ms"] >= 1100, out["late"]
assert out["late"]["sets"] and out["late"]["sets"][0]["at"] >= out["late"]["appeared"], out["late"]
print(f'ok: waits for a <video> that appears 1.2 s later, then sets the speed ({out["late"]["ms"]} ms)')

# C. no video: bounded wait, same message as before
value = ok(out["none"])
assert value.startswith("No video on this page") and 3500 <= out["none"]["ms"] <= 6500, out["none"]
print(f'ok: a page with no video waits {out["none"]["ms"]} ms, then answers "No video on this page"')

# D. loads late: the speed is set only after it loaded
value = ok(out["slow"])
assert "at 2x" in value and out["slow"]["sets"][0]["at"] >= 3000, out["slow"]
print(f'ok: the speed is set only after the player loaded (first set at {out["slow"]["sets"][0]["at"]} ms, loads at 3000)')

# E. a player that resets the speed: set again, the answer is the real speed
value = ok(out["reset"])
assert "at 1.5x" in value and len(out["reset"]["sets"]) == 2, out["reset"]
print("ok: a player that put the speed back gets it once more, and the answer says what stuck")

# F. play does not wait for a video that has not loaded
value = ok(out["play"])
assert out["play"]["plays"] == 1 and out["play"]["ms"] < 1500 and value.startswith("Video: playing"), out["play"]
print(f'ok: play starts a not-yet-loaded video without waiting for it ({out["play"]["ms"]} ms)')

# G. the player swaps to the next video: the speed goes on the new one
value = ok(out["swap"])
assert "at 2x" in value and out["swap"]["sets"][0]["at"] >= 700, out["swap"]
print(f'ok: while the player swaps to another video the speed waits for the new one (set at {out["swap"]["sets"][0]["at"]} ms, swap ends at 700)')

# H. never loads: bounded, still applied and reported
value = ok(out["never"])
assert "at 2x" in value and 7500 <= out["never"]["ms"] <= 11000, out["never"]
print(f'ok: a player that never loads is waited for {out["never"]["ms"]} ms at most, then the speed is applied and reported')

# I. bad value
assert not out["bad"]["ok"] and "speed must be between 0.25 and 4" in out["bad"]["error"], out["bad"]
print("ok: a bad speed is still refused with the same message")
