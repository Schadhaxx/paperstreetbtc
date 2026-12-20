# Dedupe slice 1 — shared chart math (20 Dec 2026)

Test branch only. No merge/live without Dwight pre-review + Sunil's go.
Base: main `dfdeaae` (Desk lazy-load live). Watchdog PR #102 was still
open when this was built — recheck/rebase on the new main before merge
(it touches tools/tests/run_all only, so the only expected overlap is
the run_all.sh suite list).

## What

`assets/js/ps-chart-math.js?v=cm1` (new, ~3.4 KB) is now the single
definition of the helpers three files each carried verbatim:

- Catmull-Rom `traceLine` (+ internal `spline`/`clamp`): was
  `cmpTraceLine` (compare.js), `s2TraceLine` (s2.js), `nativeSpline`
  (screener-chart.js) — identical logic, ~1.5 KB each.
- `roundRect`: was `cmpRoundRect` / `s2RoundRect`.
- `niceNum`: was `cmpNiceNum` (compare + screener) / `s2NiceNum`.
  Shared version keeps the screener copy's `x <= 0 → 1` guard; compare
  and s2 callers only pass `span/(ticks-1)` with span > 0, so the
  guard is unreachable there (their copies returned NaN).
- `niceTicks` (plot-height form): was `cmpNiceTicks` (compare) /
  `s2NiceTicks`, verbatim identical.

Consumers alias the names they already call
(`var cmpTraceLine = window.PSChartMath.traceLine;` etc.) — no call
site changes, no chart maths changes. Pages load the shared file
immediately before the consumer (defer order preserved on home):
index (s2 p21→p22), compare (et49→et50), screener (cmp20→cmp21).

Net: −172 lines across the three consumers, +1 shared file. Per page
it is one extra small request, cached across home/compare/Desk;
consumer files shrink ~1.5–2 KB each. The win is one definition to
fix, not bytes.

## Deliberately not merged

- screener-chart `cmpNiceTicks(min, max, maxTicks)` — takes maxTicks
  directly, unlike the plot-height form. Different semantics.
- btcchart-panel.js minified spline/clamp/niceNum copies — panel is
  lazy-loaded by btcchart.js; sharing needs loader sequencing.
  Follow-up slice.
- Desk `stackTagYs`/`deskLiveFresh`/`DESK_LIVE_URL` duplicated in
  screener-chart + screener-indicator-chart — indicator is lazy and
  some tests load it standalone; needs a shared-file or fallback
  decision. Follow-up slice.
- Inline theme-boot/analytics snippets and recap-month inline
  CSS/JS — inline is intentional (pre-paint / frozen generated
  pages); extracting would add requests or touch frozen months.
- Freshness labels: declined by Sunil, not added.

## Tests

- `tests/test_chart_math_dedupe.js` 21/21 (equivalence vs old
  formulas, alias/no-local-copy, pin + load order), wired into
  run_all.sh.
- Targeted suites + full run_all: see PR body (baseline 11
  pre-existing fails incl. xfollow pin split; zero new expected).

## Risks / rollback

- Load order is the whole risk: if ps-chart-math.js fails to load,
  the consumer throws at alias time. Same failure class as any
  script on these pages; pins are fresh (cm1/p22/et50/cmp21).
- Snapshot push drops `tests/run_all.sh` mode — restore 100755
  after merge (same as #92/#101/#102).
- Rollback: revert the merge; pins revert with it.
