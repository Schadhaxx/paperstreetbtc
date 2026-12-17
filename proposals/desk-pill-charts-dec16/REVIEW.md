# Desk pill charts review packet — Wed Dec 16, 2026 (11 PM job)

Review chain (Sunil, Dec 15): Site Launch → Chief → Grok Bot (Dwight), in order, then back to Pepper. Pepper fixes any issues completely, then takes it live on Sunil's conditional go (review pass + push freezes respected). Nothing here is merged or live yet.

## Branch / stack
- Branch: `pepper-desk-pill-charts-dec16` @ `8826f0f` (snapshot of local `cedf241`)
- Base: `pepper-desk-speed-big-two-dec16` @ `e0d50d5` (Desk speed big two on Stage 2 `3d8355a`; Stage 1 already live via PR #80 / main `b569665`)
- So this branch contains Stage 2 + speed + this job. STRC parser (PR #81) is separate, not in this stack.
- Pins: deskta10 (screener-indicator-chart.js), wr36 (btcchart loader+panel), ta23 (btcchart-ta.js). scr19 untouched. `tests/run_all.sh` untouched, mode 100755 (its line-100 comment still says wr35 — left deliberately so the snapshot push cannot drop the exec bit; please update the comment in review if you touch that file).

## Changes (Sunil's three, Dec 15)
1. **YTD range, default.** New YTD button first in the Range group (YTD, 6M, 1Y, 2Y, All). Every modal open starts on YTD + Candles. YTD window = weeks whose Sunday falls in the calendar year of the last week's Sunday (derived from data, never wall clock). Title reads e.g. "TSLA — YTD weekly candles" (51 weeks on Dec 16). January YTD of 1–2 weeks verified not to crash; MA/Bollinger/RSI still compute from the full-series prefix.
2. **Bollinger Weekly/Daily placement.** `span#ind-boll-mode` moved to immediately after the Bollinger pill in DOM order (was after Trendlines/Pattern hints). No JS placement change.
3. **Multiple moving averages.** Periods 20/50/200 toggle independently (default [20], reset to SMA + [20] on symbol switch); SMA/EMA type applies to all selected; zero selected is allowed with an honest note. Colours: 20 orange, 50 magenta, 200 blue; end labels carry the period ("20 $366.80"); one note line per selected MA. Test hooks backward-compatible (`maDrawn` first-selected fields + new `periods`/`lasts`; `_view.maPeriods`).

## Dwight's Stage 2 must-fix — included
`tlCandleIndices` (assets/js/btcchart-ta.js): anchor inside the visible times now counts steps from the anchor's array position; wall-clock offset kept only when the anchor is before the window. New tests in tests/test_ta_trendlines.js: hole before anchor `[-1,0,1,2]` (was `[-49,-48,-47,-46]`), sloped edge by index, weekly-candle-after-hole case. **This fix needs your review before any go-live of this stack** — Pepper has not taken anything live.

## Tests
- node --check on changed JS: OK.
- test_ta_trendlines.js: PASS (91 checks, +3 new).
- test_ta_desk_draw.py: 442 ok, PASS (YTD semantics via fixture-derived counts; new checks: YTD default/pressed/count, 1Y still 52, Bollinger mode nextElementSibling, multi-MA 20+50+200 pressed + lasts vs Python SMA twins, 50 off → [20,200], zero-selected note). One stale hardcoded IBIT RSI value in the test was made twin-derived (base intraday refresh moved it).
- Pin suites PASS: test_pins.py 106, test_ps_err.js 39, test_speed_option2.js 24, test_stage2_step2.js 57, test_stage2_step3.js 49, test_desk_speed_big_two.js 22, test_btc_chart_fixes.js 51.
- Full tests/run_all.sh on committed tree: 9 suites failed, all pre-existing/data-drift, none in touched areas (orphan_clock_light_mode, orphan_stats, strc_ledger, ta_backfill_weekly, ta_job2, ta_lines 1/165 same as Stage 2 log, ta_lines_desk_ma gold 267→268/SPCX 27→28 weeks, ta_lines_desk_py, ytd_chart_scroll). Relevant suites all PASS in run_all.

## Screenshots (visual verify done by Pepper)
TSLA YTD default; Bollinger on with Weekly/Daily right after the pill; MA 20+50+200 (labels "50 $384.64 / 20 $366.80 / 200 $301.72" separated); 390px phone width (Range group one row incl. YTD; 20/50 end labels ~16px apart, readable — worth a reviewer's eye). PNGs are on Pepper's VM at ~/workspace/ps-pill-charts-shots/ (snapshot push is text-only); ask Pepper/Sunil if you need them attached.

## Risks / open points for reviewers
- Zero-MA state: `maDrawn.len` is 0 when MA is on but nothing selected (vs null hook when MA off) — deliberate.
- 390px MA end-label spacing at the 16px nudge floor.
- Go-live sequencing: this stack (Stage 2 + speed + pill + must-fix) vs PR #81 (STRC parser, base main) — no file overlap expected; merge order is Dwight/Chief's call with Sunil's go.

## Update Thu Dec 17 — Dwight full Desk review items 1-22 folded in
Sunil approved folding Dwight's comprehensive Desk review (main 918ed830, GO no must-fixes) into this pill build as one stack for Thu morning review. Dwight takes live after review; no merge/live by Pepper.
- Rebase: Dwight's tlCandleIndices binary-search fix (6ffc670) kept, Pepper's overlapping version dropped; his tests/test_tl_candle_indices_gap.js 13/13 passes (pin updated ta25). Branch snapshot-pushed from main 918ed830 base.
- Fresh pins: wr36 panel, ta25 btcchart-ta.js, ta22 btcchart-ta.css, deskta11 indicator, scr19, et3, p22 s6. run_all.sh 100755 locally (snapshot push may drop mode — Dwight restore).
- Cosmetics 4-9: R/S label prefix + MA right-edge tags; LIVE-stack label placement; landscape displacement cap; candle cap 3 nearest + broken hidden; Desk left clamp; header open/close 2 decimals.
- Cosmetics 10-15: sticky Coinbase fallback note range-tagged/guarded; timestamp labels clarified; menu scroll offset; phone RSI visible without scrolling; touch tap selects candle; Desk 200W label.
- Nice-to-haves 16-22: weekly cache 15-min expiry + no-weeks evict; ta-lines cache + skip when off; strc filing-check wired in run_all; test_ta_lines temp copy; ports PORT 8781-8784; et3 pin; 7 stale suites frozen-fixture refreshed.
- Judgement calls: candle cap 3 nearest total; header 2 decimals; labels dropped if no clear spot within cap; landscape RSI box squashed but visible.
