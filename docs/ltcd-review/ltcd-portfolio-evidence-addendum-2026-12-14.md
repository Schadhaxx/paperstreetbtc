# LTCD Portfolio evidence addendum — episodes, eras, benchmarks, gauge SELL, fall closes vs lows (Dec 14, 2026)

Final evidence additions requested for PaperStreet Portfolio, extracted from the
existing backtests in `~/workspace/research_notes/ltcd-stocks-study/`
(`backtest_full_board.py`, `backtest_bottom_quality.py`, stored
`results_full_board_validation.json` / `results_bottom_quality.json`, weekly
data `board_weekly.json` + `extended_weekly.json`). No model, tool, or site
changes. Extraction script: `ltcd-portfolio-evidence-extract.py` in
`~/workspace/ltcd-portfolio-packet/` (reuses the existing indicator/zone code
verbatim; writes the CSVs below to both packet locations).

**Reproduction check (exact):** re-running the extraction reproduces every
stored headline number to the printed precision — full-board BUY weeks n=864
+9.32% mean / +3.54 median / 63.7% up, SELL n=1,180 +2.30 / fall 43.6%, all
four era BUY/SELL cells, all five gauge BUY/SELL cells, and bottom-quality
208 episodes +10.32% mean, fall>10% 35.1%, fall>20% 17.3%, median 8.5% above
the 26w low. New numbers below are breakdowns of that same run, not a new
backtest with new rules.

## Definitions (apply to every table)

- **Universe:** full board = 24 scored symbols (SPCX excluded, 27wk history;
  IBIT scored from week 60, others from week 200 so the 200W MA exists;
  MSTR from 2020-08-10, PLTR 2020-09-28, SPOT 2018-04-02). Gauges =
  DXY/VIX/US10Y/USDCAD/WTI (always ranging treatment). "BQ18" = the
  bottom-quality universe: 18 non-gauge symbols excluding IBIT.
- **Scored weeks:** Mondays 2015-01-05 to 2026-11-30 (weekly bars Mon–Sun
  UTC from Yahoo daily OHLC). A week enters return stats only if its 13-week
  forward close exists, so the last scored weeks drop out of fwd13 stats.
- **Episode ("trade"):** a contiguous run of confirmed headline BUY (or SELL)
  weeks under the live asymmetric confirmation (2wk entry / 1wk exit).
  Primary episode list = episodes whose **first confirmed week is scored and
  has a fwd13** (entry at that week's close, fwd13 = close 13 weeks later).
  Episode starts therefore run 2015-01-05 to 2026-08-24. Episodes are
  condition episodes, **not executed trades**: no sizing, cash constraint,
  costs, slippage, taxes, dividends, or short/borrow modelling anywhere.
- **Weeks vs episodes:** stored headline stats count every headline week
  (overlapping fwd13 windows; a long episode contributes many correlated
  observations). Episode stats count each run once, at entry. Both are shown
  because they answer different questions and, for gauges, disagree (below).
- **Unconditional benchmark:** mean/median fwd13 over **all** scored weeks in
  the same scope/era (the like-for-like "random week" baseline). This is the
  only true benchmark the existing work supports; see buy-and-hold caveats.

## 1. Episode / trade list summary

CSV: `ltcd-portfolio-episodes-2026-12-14.csv` — **757 primary episodes**
(373 BUY + 384 SELL), one row each: symbol, gauge flag, label, start/end
Monday, duration, entry close, regime, ADX, RSI, band, distance to
floor/ceiling, trigger at entry, era, fwd13, max drawdown/gain on closes and
on weekly lows/highs (weeks 1–13), distance above 26w low (closes and lows),
and a flag for the 208 bottom-quality episodes.

| Scope | Label | Episodes | Headline weeks (stored) | Duration mean/med/max (wk) | Episode fwd13 mean/med | Episode hit-up / fall |
|---|---|---:|---:|---|---:|---:|
| Full board 24 | BUY | 373 | 864 | 2.3 / 2 / 11 | +8.53% / +3.12% | 62.5% up |
| Full board 24 | SELL | 384 | 1,180 | 3.0 / 2 / 16 | +3.29% / +1.80% | 39.3% fall |
| Gauges 5 | BUY | 163 | 463 | — | +6.38% / +0.79% | 56.4% up |
| Gauges 5 | SELL | 167 | 567 | — | −0.10% / +0.20% | 46.7% fall |
| Non-gauge 19 (incl. IBIT) | BUY | 210 | 401 | — | +10.21% / +7.13% | 67.1% up |
| Non-gauge 19 (incl. IBIT) | SELL | 217 | 613 | — | +5.89% / +3.98% | 33.6% fall |
| BQ18 subset | BUY | 208 | 395 | — | +10.32% / +7.13% | 67.3% up |

- **Reconciliation:** primary episodes cover 858 of the 864 BUY weeks and
  1,159 of the 1,180 SELL weeks. The remainder comes from 4 episodes that
  started before their symbol's scored window and ran into it (WTI BUY from
  2014-10-06, 5 scored weeks; SPOT BUY from 2022-01-03, 1; DXY SELL from
  2014-12-22, 10; USDCAD SELL from 2014-12-08, 11). Episodes starting after
  2026-08-24 have no fwd13 yet and are excluded from the primary list.
- **Triggers at episode entry:** BUY — floor 370, floor+RSI 2, RSI-only 1
  (both RSI cases are gauges: WTI, US10Y). **All 210 non-gauge BUY episodes
  entered on the floor leg**; the RSI legs never fired at a non-gauge episode
  entry. SELL — ceiling 381, ceiling+RSI 3.
- **Regime at BUY entry:** ranging 281 (incl. all 163 gauge episodes),
  trending 92. Ex-gauges: ranging 118 / trending 92.

## 2. Per-era results vs unconditional (full board 24, week basis + episode counts)

CSV: `ltcd-portfolio-era-unconditional-2026-12-14.csv` (same table for
full-24, non-gauge-19, BQ18, gauges-5, pooled + 4 eras).

| Era | Uncond. n / mean fwd13 | BUY weeks n / mean (vs uncond.) | SELL weeks n / mean (vs uncond.) | BUY−SELL | Episodes BUY/SELL |
|---|---|---|---|---:|---|
| 2015–2019 | 4,729 / +5.42% | 333 / +7.11% (+1.69pp) | 554 / −0.01% (−5.43pp) | +7.12pp | 138 / 174 |
| 2020–2021 | 2,153 / +12.01% | 153 / +9.40% (−2.61pp) | 169 / +9.19% (−2.82pp) | +0.21pp | 60 / 46 |
| 2022–2023 | 2,284 / +4.73% | 161 / +7.51% (+2.78pp) | 204 / +0.72% (−4.01pp) | +6.79pp | 77 / 71 |
| 2024–2026 | 3,269 / +7.34% | 217 / +13.99% (+6.65pp) | 253 / +4.01% (−3.33pp) | +9.98pp | 98 / 93 |
| Pooled | 12,435 / +6.94% | 864 / +9.32% (+2.38pp) | 1,180 / +2.30% (−4.64pp) | +7.02pp | 373 / 384 |

Honest reads:

- **2020–21 BUY weeks underperformed a random week** (+9.40% vs +12.01%
  unconditional); the era spread (+0.21pp) exists only because SELL weeks
  were also weak relative to a rising market. Episode basis same story:
  BUY episodes +7.34% mean that era.
- The pooled BUY edge over unconditional is **gauge-driven**. Pooled week
  basis: gauges BUY +9.49% vs unconditional +3.28% (**+6.21pp**); BQ18 BUY
  +8.92% vs +8.21% (**+0.71pp**, hit-up 65.3% vs 65.3% unconditional — no
  hit-rate edge at all ex-gauges). BQ18 by era, BUY weeks vs unconditional:
  2015–19 −0.99pp, 2020–21 −4.24pp, 2022–23 +4.36pp, 2024–26 +2.98pp. The
  ex-gauge BUY edge is a 2022+ phenomenon in this sample, not a stable
  decade-long one.
- SELL weeks are below unconditional in every era (−2.82 to −5.43pp), but
  ex-gauge SELL weeks still rose +5.47% on average (fall only 34.7%) —
  "less good than random", not "falls".

## 3. Buy-and-hold / unconditional comparison

CSV: `ltcd-portfolio-buy-and-hold-2026-12-14.csv` — per symbol: first scored
Monday/close → last close (week of 2026-11-30), total price return, CAGR,
scored weeks, and that symbol's unconditional fwd13 stats.

- Same-window (2015-01-05 → 2026-11-30, 11.9y) price-only buy-and-hold:
  **QQQ +537.7% (16.8% CAGR), DIA +186.4% (9.2%), GOLD +211.1% (10.0%)**.
  These are context for how strong the sample's drift was — the unconditional
  13w mean of +6.94% (full board) / +8.21% (BQ18) is that drift in fwd13
  units, and is the benchmark the BUY/SELL numbers above are measured
  against.
- **There is still no strategy-vs-buy-and-hold portfolio benchmark, and this
  addendum does not create one.** No equity curve exists because the model
  has no position sizing, cash rule, or rule for overlapping signals across
  24 symbols. Any "beat QQQ" claim would require inventing those rules.
- Per-symbol B&H windows differ by construction (first scored week: most
  2015-01-05, but META 2016-03-14, BTC 2018-07-16, XYZ 2019-09-16, MSTR
  2020-08-10, SPOT 2022-01-31, PLTR 2024-07-29, IBIT 2025-03-03), so
  cross-symbol CAGR ranking is not like-for-like (PLTR's 132.5% CAGR is a
  2.3-year window). The board was also selected in 2026 with hindsight
  (survivorship/selection bias — e.g. NVDA +27,746% price return in-window),
  returns are price-only (Yahoo quote closes; dividends not included), and
  gauge "buy-and-hold" (VIX/DXY/US10Y/USDCAD/WTI) is not an investable
  position. Treat the CSV as drift context, not a benchmark portfolio.

## 4. Gauge SELL: benchmark and trade (episode) counts

CSV: `ltcd-portfolio-gauge-sell-2026-12-14.csv` — per gauge, pooled + per era:
unconditional, BUY/SELL weeks, BUY/SELL episodes, SELL-minus-unconditional,
mean SELL episode duration. Pooled:

| Gauge | Uncond. mean fwd13 (n=609 ea.) | SELL weeks n / mean / med / fall | SELL wks − uncond. | SELL episodes n / mean / med / fall | BUY wks mean (n) / BUY eps mean (n) |
|---|---|---|---|---|---|
| VIX | +7.77% | 53 / −19.96% / −28.02% / 79.2% | −27.73pp | 25 / −12.30% / −20.81% / 64.0% | +20.86% (137) / +13.92% (48) |
| WTI | +3.82% | 139 / −1.99% / −0.47% / 52.5% | −5.81pp | 36 / **+2.00%** / +2.00% / **38.9%** | +15.24% (75) / +12.30% (30) |
| USDCAD | +0.33% | 128 / −0.85% / −0.82% / 61.7% | −1.18pp | 34 / **−0.02%** / +0.35% / **41.2%** | +1.77% (78) / +1.63% (26) |
| DXY | +0.19% | 139 / +0.01% / +0.16% / 47.5% | −0.18pp | 38 / −0.48% / −0.29% / 60.5% | +0.06% (98) / −0.15% (29) |
| US10Y | +4.31% | 108 / +7.40% / +2.03% / 38.0% | **+3.09pp** | 34 / +6.97% / +3.87% / 32.4% | +3.34% (75) / −1.18% (30) |

Honest reads:

- **VIX SELL is the only gauge SELL that survives episode counting**:
  25 episodes, −12.30% mean, 64.0% fall, negative mean in all four eras
  (weeks: −24.31 / −9.66 / −23.95 / −10.66).
- **WTI and USDCAD SELL do not survive episode counting.** On the stored
  week basis they look like signals (WTI −1.99%, fall 52.5%; USDCAD −0.85%,
  fall 61.7%), but at first-confirmed-week entry WTI SELL episodes averaged
  **+2.00%** (fall 38.9%, 36 episodes) and USDCAD **−0.02%** (fall 41.2%,
  34 episodes). The week-basis edge comes from later weeks inside long
  episodes (mean duration WTI 3.9wk, USDCAD 3.4wk) — i.e. the condition
  describes a stretched state that eventually normalises, it does not time
  an entry. Any "gauge SELL validated" claim should be scoped to VIX on an
  episode basis, or explicitly labelled week-basis/condition-persistence
  for WTI/USDCAD. WTI SELL week means by era: −6.65 / **+8.00** / −3.97 /
  −5.39 (2020–21 oil recovery is the exception era).
- DXY SELL: no signal either basis (−0.18pp vs unconditional weeks).
  US10Y-as-gauge remains perverse both bases (+3.09pp vs unconditional) —
  already replaced in the tool by the yield-velocity condition; it is
  included here only because it is inside the stored full-board stats.
- Gauges are not directly tradable as modelled (no VIX-futures roll, FX
  carry, or rates instrument); episode counts are condition counts, not
  executable trade counts.

## 5. Fall rates: closes vs weekly lows

CSV: `ltcd-portfolio-fall-closes-vs-lows-2026-12-14.csv`. Definitions match
the stored bottom-quality study, with one added column family: max drawdown
over weeks 1–13 measured on **minimum weekly close** (stored) vs **minimum
weekly low** (new; weekly low = lowest daily low in that week, entry week
excluded both ways). Distance above 26w low uses weeks 0–26, closes vs lows.

| Scope / basis | n | Fall>10% close → low | Fall>20% close → low | Mean max DD close → low | Median dist. above 26w low, close → low |
|---|---:|---|---|---|---|
| BQ18 BUY episodes | 208 | 35.1% → **44.2%** | 17.3% → **21.6%** | −8.57% → −12.46% | 8.5% → 11.3% |
| Full-board BUY episodes | 373 | 32.7% → 41.6% | 14.2% → 18.5% | −8.24% → −13.21% | 7.2% → 10.3% |
| Gauge BUY episodes | 163 | 29.4% → 38.0% | 9.8% → 14.1% | −7.75% → −14.06% | 6.7% → 8.9% |
| BQ18 BUY weeks (overlapping) | 395 | 35.7% → 45.8% | 18.7% → 24.1% | −9.54% → −13.38% | 8.9% → 11.9% |
| Full-board BUY weeks (overlapping) | 864 | 28.0% → 39.0% | 12.2% → 16.8% | −7.38% → −12.54% | 6.5% → 9.6% |

BQ18 BUY episodes by era, fall>10% close → low: 2015–19 23.9% → 37.3%
(n=67); 2020–21 34.4% → 46.9% (n=32); 2022–23 42.3% → 48.1% (n=52);
2024–26 42.1% → 47.4% (n=57).

So the stored close-based fall rates **understate intraweek drawdown by
roughly 9pp** on the >10% measure: about **44% of BQ18 BUY episodes traded
more than 10% below entry at some point in the next 13 weeks**, and the
median entry was 11.3% above the eventual 26-week intraday low (not 8.5%).
The close-based numbers remain the right ones for close-to-close fwd13
accounting; the low-based numbers are the right ones for "how much pain /
stop-out risk after entry".

## Gaps that remain (not fixed by this addendum)

1. **No portfolio backtest**: no sizing, cash, overlapping-signal allocation,
   rebalancing, costs, slippage, taxes, dividends, or shorting — so no
   equity curve, Sharpe, max drawdown of a strategy, or beat-buy-and-hold
   claim is supported.
2. **Selection/survivorship bias**: 24-symbol board chosen in 2026; delisted
   or failed names absent; per-symbol B&H windows start at different dates.
3. **Dependence**: fwd13 windows overlap across weeks and symbols; episode
   counting reduces but does not remove this (episodes cluster in market-wide
   selloffs). No new significance tests were run for the episode/era/gauge
   splits here — the only CI remains the stored full-board spread
   +7.02pp [3.85, 10.18] (block bootstrap, week basis).
4. **Small cells**: several era×gauge and per-symbol cells are tiny (e.g.
   VIX SELL 2020–21 = 7 weeks / 4 episodes; IBIT BUY = 6 weeks / 2
   episodes). CSVs carry the n's; do not quote means without them.
5. **Price-only data**: Yahoo quote OHLC, split-adjusted, dividends excluded;
   BTC week ends Sun UTC vs stocks Fri, as previously disclosed.
6. **Recent episodes censored**: anything starting after 2026-08-24 has no
   fwd13 and is absent from episode stats (not counted as success or
   failure).

## Files

Identical copies in `~/workspace/goals/let-the-chart-decide-live-tools/files/`
and `~/workspace/ltcd-portfolio-packet/`:

- `ltcd-portfolio-evidence-addendum-2026-12-14.md` (this file)
- `ltcd-portfolio-episodes-2026-12-14.csv` (757 episodes)
- `ltcd-portfolio-era-unconditional-2026-12-14.csv` (20 rows)
- `ltcd-portfolio-gauge-sell-2026-12-14.csv` (25 rows)
- `ltcd-portfolio-fall-closes-vs-lows-2026-12-14.csv` (14 rows)
- `ltcd-portfolio-buy-and-hold-2026-12-14.csv` (24 symbols)

Plus, in the packet folder only: `ltcd-portfolio-evidence-extract.py`
(reproduction/extraction script; prints the validation check above).

Review only — no site/tool changes without Sunil's go.
