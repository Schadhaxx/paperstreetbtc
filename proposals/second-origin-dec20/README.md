# Second-origin fallback — slice 1 (Home history + Desk prices/packs)

Sunil go 20 Dec 2026 (voice, ~12:27 AM ET): build tonight, discuss in
the morning, potentially live tomorrow. Test branch only.

## Problem
The site's live data has two doors and each file used only one:
- `history.json` / `prices.json` come from the `data` branch via
  raw.githubusercontent.com. If that host is down/blocked, Home drops
  to the stale last-good cache and the Desk loses prices.json (5
  symbols have no Worker quote at all).
- Shipped pack/vehicle files come same-origin; a missing/corrupt
  deployed copy had no second chance.

## Change
- book.js (bk5 -> bk6): after the existing 3 primary attempts fail,
  fetch the same `history.json` from api.github.com contents (raw
  media type) — same data branch, different origin. Validated
  identically, adopted `historySource='mirror'`, fresh (not
  stale-labelled), saved as last-good. Both origins down -> existing
  stale cache -> rejection, unchanged. `?psdata=` override never
  touches the mirror. `vehicle-daily.json` falls back to its raw
  main-branch copy.
- screener.js (scr22 -> scr23): `fetchPrices` falls back to the
  api.github.com copy of prices.json (shape-validated: stocks object)
  on network/HTTP/bad-shape; both down -> null as before.
  `fetchPack` falls back to the raw main-branch copy of the shipped
  pack (pin stripped).

Mirror is only ever spent on primary failure, so the GitHub API
unauthenticated rate limit (60/hr/IP) is not a normal-operation cost.
No freshness labels added (Sunil declined those 20 Dec). No chart
maths touched. Files deliberately avoid the dedupe slice
(compare/s2/screener-chart) and the watchdog PR (tools/workflow).

## Tests
- test_book_hardening 25/25 (7 new mirror scenarios).
- test_second_origin 8/8 (new; extracted screener fetch functions).
- Full run_all: see PR comment (baseline 11 pre-existing fails).

## Risks for Dwight
- api.github.com raw media type + CORS: verified contents endpoint
  serves history.json (58 KB) 20 Dec; raw Accept header is the
  documented way to get file bytes. Please confirm in headless with
  raw.githubusercontent blocked.
- Mirror history is adopted fresh: it is the same data branch, but
  if the API ever served a cached copy the as-of label still shows
  the true last session date.
- Snapshot push drops tests/run_all.sh 100755 -> restore.
- Rebase note: built on dfdeaae; if watchdog PR #102 / dedupe land
  first, rebase (no shared files expected except run_all.sh lines
  and pin tests).

Rollback: revert the PR (pins bk6/scr23 back to bk5/scr22).
