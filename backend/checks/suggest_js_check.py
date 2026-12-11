"""type with choose in headless Chrome: the REAL extension/context/content.js type(…, choose) on fake suggestion boxes
(checks/js/suggest_page.html): an IRCTC-like station box (role=listbox, a 400 ms "server" wait), an IndiGo-like list of
plain pointer divs that only reacts to key events, a spelling that is near two stations (the error lists the closest, the list is closed), one clearly near (chosen), and
a plain box with no list. Skipped (exit 0) without Chrome."""

import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PAGE = Path(__file__).resolve().parent / "js" / "suggest_page.html"
WINDOWS = [Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
           Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe")]

chrome = next((path for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome")
               if (path := shutil.which(name))), None) or next((str(p) for p in WINDOWS if p.exists()), None)
if not chrome:
    print("skip: no Chrome / Chromium found – the type-with-choose checks were not run")
    sys.exit(0)

with tempfile.TemporaryDirectory() as profile:
    run = subprocess.run(
        [chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-extensions", f"--user-data-dir={profile}",
         "--allow-file-access-from-files", "--virtual-time-budget=60000", "--dump-dom", PAGE.as_uri()],
        capture_output=True, text=True, timeout=180)
match = re.search(r'<pre id="result">(.*?)</pre>', run.stdout, re.S)
assert match, f"the test page produced no result (Chrome exit {run.returncode}):\n{run.stdout[-1500:]}\n{run.stderr[-1500:]}"
out = json.loads(html.unescape(match.group(1)))
assert "crash" not in out, out["crash"]


def ok(key, *words):
    result = out[key]
    assert result["ok"], f"{key}: {result}"
    for w in words:
        assert w in result["value"], f"{key}: {w!r} not in {result['value']!r}"
    print("ok", key)


def refused(key, *words):
    result = out[key]
    assert not result["ok"], f"{key} should fail: {result}"
    for w in words:
        assert w in result["error"], f"{key}: {w!r} not in {result['error']!r}"
    print("ok", key)


ok("irctc", 'chose "KAIKALUR - KKLR"', 'shows "KAIKALUR - KKLR"')  # the list came 400 ms after typing
assert out["irctc_value"] == "KAIKALUR - KKLR"
ok("irctc_two", 'chose "SAMALKOT JN - SLO"')  # two suggestions: the one asked for
assert out["irctc_two_value"] == "SAMALKOT JN - SLO"
refused("miss", 'no suggestion matches "Samarlakot"', '"SAMALKOT JN - SLO"', '"SAMALKOT TOWN - SMKT"')
assert out["miss_value"] == "Sama", "nothing clicked on a miss"
assert "Stations" not in out["miss"]["error"], "a heading row is not a suggestion"
assert out["miss_list_closed"], "a miss closes the list it left open"
ok("near", 'chose "KAIKALUR - KKLR" (the closest to "Kaikaluru"')
assert out["near_value"] == "KAIKALUR - KKLR"
ok("indigo", "Rajahmundry (RJA)", 'shows "RJA"')  # key events only; the box shows a code, not the name
assert out["indigo_value"] == "RJA"
refused("no_list", "no suggestion list appeared")
ok("plain", 'Typed "Kaikalur" into [1]')
assert out["plain"]["value"] == 'Typed "Kaikalur" into [1]', "without choose, type is unchanged"
names = " | ".join(out["junk_names"])
assert 'button "हिंदी"' in names and 'button "English"' in names, names  # own text, not the junk label
assert "SafeValue" not in names and "Aadhaar" not in names, names
assert '"Close dialog"' in names, names  # a real aria-label still names its button
print("ok junk_aria_label")
assert out["filter_modal"] == [False], out["filter_modal"]  # a side panel marked aria-modal doesn't cover the page
assert out["real_modal"] == [True], out["real_modal"]  # a box over a full-screen backdrop does
print("ok modal_covers_page")
