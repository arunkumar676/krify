# Fewer steps – baseline (before the change)

Real runs from krify.db (Dec 9–10, 2026). Steps = agent calls; tokens = all AI calls of the task.

| # | Task | Task ids | Steps | Tokens | Result |
|---|---|---|---|---|---|
| 1 | i need a train's details from samarlakot to kaikaluru on dec 24 after 5pm (irctc) | 298 / 300 | 25 / 25 | 171k / 227k | failed (dates, stations) |
| 2 | go to indigo.in and search for rajahmundry to mumbai flight for december 13 available flights | 289 / 292 | 21 / 25 | 154k / 257k | slow |
| 3 | click on december 2026 date 24 (on irctc) | 301 | 7 | 47k | stopped, not done |
| 4 | find out the price of ps5 pro on amazon | 296 | 7 | 73k | 6 searches, not listed |
| 5 | find out the price of realme p1 5g mobile on flipkart | 297 | 3 | 23k | ok (must not get worse) |

Where the steps went: date pickers (find_elements "24" again and again), From/To boxes with a
suggestion list (type → click → type …), repeated searches with new words.

## After

| # | Steps | Tokens | Result |
|---|---|---|---|
| 1 | 3 actions (8 AI calls) | 39k | ✓ correct trains + fares (task 303; went to erail.in, date was a plain dropdown – set_date not used) |
| 1b | IRCTC form on the page ("fill the From, To and date boxes…"): 22 AI calls incl. rate-limit retries | 93k | ✓ set_date and type+choose worked on the real site; ~5 steps lost after the "Samarlakot" miss (junk suggestion list, list left open) |
| 2 | | | |
| 3 | | | |
| 4 | | | |
| 5 | | | |
