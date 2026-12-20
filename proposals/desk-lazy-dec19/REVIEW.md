# Desk lazy-load — review note (19 Dec 2026)

Branch `pepper-desk-lazy-dec19`, base main `fbcf62d` (STRC shadow live).
Test branch only — Dwight pre-review before any live go.

## What changes

- `screener.html` no longer loads `screener-indicator-chart.js`
  (~148 KB / ~44 KB gz) eagerly. It loads the new tiny stub
  `assets/js/desk-lazy-loader.js?v=dl1` (~8.6 KB / ~3 KB gz) instead,
  plus reserved-canvas-height CSS for the loading placeholder.
- The stub loads the engine (`?v=deskta15`, fresh pin) on:
  first pill tap/click/Enter/Space, hover/focus/touch intent on a
  pill, or at idle after load (skipped on Save-Data / 2G).
- First tap opens the modal immediately: symbol title, "Loading
  chart…", canvas height reserved (280px, 240px short landscape) so
  nothing jumps when the chart arrives.
- Latest `screener-rows` / `screener-ind-rows` payloads are cached by
  the stub and replayed into the engine on load, so the first chart
  never paints from absent/stale rows.
- Shared promise: concurrent taps/intent/idle share one script load.
  Latest-symbol-wins: closing the placeholder or tapping another pill
  while loading invalidates the earlier request. The pill node is
  re-found at open time (patch-render may have replaced it).
- Failed engine load: modal stays up with a plain failure status and
  the existing Retry button; retry really retries (promise evicted).
- Engine change is one thing only: its `DOMContentLoaded` init is now
  `initModalBindings()` run immediately if the document is already
  parsed (guarded against double-wiring), since the engine can now be
  injected long after `DOMContentLoaded`. No chart maths touched.
- Pin-expectation tests updated (`test_desk_speed_big_two`,
  `test_optimization_dec19`); new headless suite
  `tests/test_desk_lazy_load.py` wired into `run_all.sh`.

## Risks to check in pre-review

1. Placeholder modal does not scroll-lock (the engine locks on open,
   saving the true scroll position). During a slow first load the
   page behind could scroll; the engine then saves/restores wherever
   it ended up. Brief and self-consistent, but check on iOS.
2. Idle prefetch still downloads+parses the engine on most visits —
   the win is first paint / interaction readiness, not total bytes
   for visitors who stay. Save-Data/2G visitors only pay on tap.
3. Symbol lists in the stub duplicate the engine's CONFIGS/STOCKS
   keys. A future pill added to the engine but not the stub would
   not lazy-open (it would still work after idle/intent load via the
   engine's own handlers — degraded, not broken).
4. Synthetic click dispatch after load: if the pill was filtered out
   of the DOM while loading, nothing opens (modal placeholder is
   cleared). Rare; failure mode is a closed modal, not a wrong chart.

## Tests

- `tests/test_desk_lazy_load.py` — 17/17 headless: not eager, first-tap
  placeholder + reserved height, one engine request across
  tap/reopens, Enter, touch, close-while-loading latest-wins, failed
  load + Retry, rows replay (card line), idle prefetch.
- Full `tests/run_all.sh` result in the PR body (known xfollow pin
  FAIL pre-existing).

## Rollback

Restore the eager engine script tag in `screener.html`
(`screener-indicator-chart.js?v=deskta15`), delete the loader tag.
Engine late-init guard is harmless if left in.
