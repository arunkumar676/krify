"""set_date in headless Chrome: the REAL extension/context/content.js setDate on fake calendars (checks/js/date_page.html).

An IRCTC-like one-month calendar (icon-only prev/next, greyed past days), an IndiGo-like two-month one (aria-labels,
"Next Month"), a real date box, a plain "MM/DD/YYYY" text box, a calendar with month/year dropdowns, and a button that
isn't a date field. Skipped (exit 0) without Chrome."""

import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PAGE = Path(__file__).resolve().parent / "js" / "date_page.html"
WINDOWS = [Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
           Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe")]

chrome = next((path for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome")
               if (path := shutil.which(name))), None) or next((str(p) for p in WINDOWS if p.exists()), None)
if not chrome:
    print("skip: no Chrome / Chromium found – the set_date checks were not run")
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


ok("irctc_feb", "24 Feb 2027", "picked in the calendar", '"24/02/2027"')  # two next-month clicks
assert out["irctc_feb_value"] == "24/02/2027"
ok("irctc_same_month", '"24/12/2026"')
assert out["irctc_same_value"] == "24/12/2026"
ok("irctc_stays", '"24/12/2026"')  # a calendar that stays open after the pick is closed (it covered "Search Trains")
assert out["irctc_stays_value"] == "24/12/2026" and out["irctc_stays_closed"], out["irctc_stays"]
assert "still open" not in out["irctc_stays"]["value"]
refused("irctc_past", "greyed out")
refused("irctc_bad", "YYYY-MM-DD")
ok("indigo_second_panel", "20 Jan 2027", "Wed, 20 Jan")  # the second of two shown months
assert out["indigo_text"] == "Wed, 20 Jan"
ok("indigo_march", "5 Mar 2027")  # "Next Month" by its aria-label
assert out["indigo_march_text"] == "Fri, 5 Mar"
ok("native", '"1995-07-04"')
assert out["native_value"] == "1995-07-04" and out["native_changed"] == 1
ok("typed", 'typed "12/24/2026"')  # the placeholder's order
assert out["typed_value"] == "12/24/2026"
ok("selects", "15 Jun 2028", '"Jun 15, 2028"')
assert out["selects_value"] == "Jun 15, 2028"
refused("not_date", "opened no calendar")
