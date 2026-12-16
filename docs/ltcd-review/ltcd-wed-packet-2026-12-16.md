# LTCD Wednesday first-pass review packet — Wed 16 Dec 2026

Compiled Wed 16 Dec 2026, ~2:10 PM ET (compile-only job; the 7:00 PM ET job is
send-only). Review only — no site changes, no model changes, nothing live
without Sunil's go. Packet location for reviewers: GitHub branch
`pepper-ltcd-review-packet`, `docs/ltcd-review/` (Schadhaxx/paperstreetbtc);
this file is also saved at
`~/workspace/goals/let-the-chart-decide-live-tools/hidden_files/ltcd-wed-packet-2026-12-16.md`.
A ready-to-send email draft is at the end of this file.

## Labels in force (read first)

Sunil, 16 Dec 2026 (supersedes the 15 Dec rename; labels only, math untouched,
no colour system): **ICE** (formerly CHILLY / Washed-Out Setup) and
**RED HOT** (formerly BOILING / Extended Zone) on both tools.

- Stocks: ICE (forming / gate-blocked / one leg away — nothing has turned yet)
  / COLD / THAWING (only a confirmed COLD exiting toward MILD) → MILD → HOT →
  RED HOT.
- Sleeves: ICE → recovering → neutral → stretched → RED HOT.
- Neither ICE nor THAWING is a buy recommendation; RED HOT is context only,
  not sell. Gauges Floor Zone / Low / Mid / High / Ceiling Zone and the US10Y
  rates-velocity headline are unchanged.
- Restricted claims unchanged: no validated BUY leg and no gauge SELL claim;
  the pooled cold-side edge is gauge-driven, ranging cold reads ex-gauges did
  not beat random entry, and the hot end is context only. Stocks Live is a
  general-market condition read / rough market context, not a timing tool.
  Sleeves ranking, monthly gate and mNAV bands are tool heuristics, not
  PaperStreet rules or actions (four sleeves only, starting weights only,
  holdings float, no rebalancing; only trade is STRC dividends redeployed on
  pay date — Berkshire/Hodler 100% BTC, HFK 50/50 BTC/MSTR, Saylor Moon 100%
  MSTR; Saylor Bitcoin hypothetical, gold benchmark-only).

## What changed Dec 14–16

### Dec 14 — Portfolio Bot review and must-changes (applied same day, math unchanged)
- Portfolio's verdict via Dwight: Stocks Live usable only as rough market
  context, not timing; Sleeves Live not sound as presented ("BUY HFK" headline
  vs disclaimer, unvalidated monthly rule). Sunil approved applying the
  must-changes to both tools: neutral headlines, not-validated-vs-random
  adjacent to claims, floating weights/as-of, dated gaps, mNAV formulas,
  timezone labels. Evidence corrected the record: the trending leg is 36.7% of
  non-gauge headline cold weeks (145/395, all floor-band; RSI branches fired
  0 times ex-gauges); the n=1,180 pool (fell 43.6%) is the
  extended/ceiling-state week pool, not trending RED HOT context.
- Also live Dec 14: shadow trim-zone warning/logging for net mNAV 1.5–1.8x
  (display only; live 1.2x/1.8x bands unchanged), mNAV slider rescaled to
  0.50–3.50x, dip-buy rule and disclosures clarified.
- Falling-knife backtest (Dec 14): a strong signal still caught falling
  knives about a third of the time, median entry 8.5% above the eventual low.
  Continuous-score variant rejected (favoured momentum). Floor-reclaim wait
  helped a little (would have skipped MSTR Nov 2026) but was seen after the
  fact — shadow test only, not adopted.
- Full-page captures status: uncropped full-page text captures and viewport
  screenshots for both tools are on the review branch
  (`stocks-live-fullpage-text-2026-12-14.txt`,
  `sleeves-live-fullpage-text-2026-12-14.txt`, plus screenshot .svg/.png.b64;
  branch head a2986a9, "LTCD Portfolio final must-fixes: wording, full-page
  captures, mNAV prices"). This was the last Portfolio sign-off item; no
  notification was sent to Dwight about it at the time — **this packet is the
  ask: Portfolio, please sign off or list remaining must-fixes.**

### Dec 14 diagnostics → label fix (items 1+2 done, item 3 deferred)
Daily diagnostics (5:10 PM ET) found the old RECOVERING stratum broader than
Sunil's meaning (5 of 7 gate-blocked at floors, nothing improving). Sunil
approved items 1+2 the same evening, labels/wording only:
1. Setup stratum split out (forming/gate-blocked/one-leg-away — now ICE);
   THAWING reserved for a confirmed COLD actually exiting toward MILD
   (count 0 then and since). Neither is a buy recommendation.
2. Language sweep: "extended/ceiling-state week pool" (n=1,180, fell 43.6%),
   internal BUY/SELL action codes renamed to condition codes on both tools,
   methodology typo fixed, mNAV note aggregates other preferred stock
   ($4.9236B + STRC $6.6777B = $11.6013B, Dec 13 inputs; no other-preferred
   tickers named, per STRC-only scope).
3. **Deferred to this Wed/Fri review — still open (see asks below):**
   freshness age badges, mNAV WATCH hysteresis/direction, all-sleeves-ICE
   saturation note.

### Dec 15 — cold-to-hot rename, quarterly baseline, diagnostics
- Rename implemented and verified live on Stocks Live headlines, filters and
  legend (old names only in parentheses in the legend plus Dec 12 measurement
  provenance); superseded Dec 16 by ICE / RED HOT above. Sleeves scale aligned
  Dec 16 (ICE → recovering → neutral → stretched → RED HOT).
- Quarterly model review baseline (Dec 15): adoption Dec 12, no weekly close
  since, 0 post-adoption confirmed asset-weeks/episodes/matured fwd13, flip
  rate undefined — no live pass/fail claimable. Board then: ICE 7 / COLD 0 /
  THAWING 0 / MILD 8 / HOT 3 / RED HOT 0, SPCX no call; gauges WTI Floor Zone,
  DXY Ceiling Zone, US10Y RATES: EASING. Live flags all zero (wick 0/~10,
  euphoria 0, extreme fear 0, CNN 22.8 above the <20 trigger). Printed claims
  matched the Dec 14 corrected baseline; no drift. Watch item: extreme-fear
  banner phrase "marked opportunity, not danger" is the strongest sentence
  left — Sunil's call. ADX-15 and floor-reclaim remain shadow only. Next
  quarterly review 15 Mar 2027.
- Diagnostics Dec 15 (5:11 PM ET): both tools refreshed clean, confirmed
  readings unchanged, disclosures adjacent and correct. Drift flagged
  (proposals only): (a) freshness header vs panel ages (US10Y 2:59 PM ET,
  equities 4:00 PM closes, VIX 4:15 PM; no age badge; shadow-trim log latest
  observation 4:11 PM despite 5:11 PM refresh — cadence unexplained on page);
  (b) sleeves saturation (all 4 ICE provisional, ranking discriminates poorly)
  and mNAV WATCH saying "approaching 1.2x" while net had fallen 0.10x in a
  month and cancels below 1.0x (then 1.02x); HFK support leg displays
  "3.0% above · needs ≤3.0%" (actual 2.96%) — looks like an exact tie;
  (c) label-provenance collisions: the Dec 12 measurement note repeats on
  MILD panels, and sleeves recovering/neutral/stretched can be confused with
  THAWING/MILD/HOT. Suggestions: age badges + shadow-log cadence label;
  WATCH direction/hysteresis wording, saturation note, extra decimal near
  the 3.0% line; provenance note moved to legend/methodology.

### Dec 16 AM read (8:06 AM ET refresh; labels updated to ICE / RED HOT)
- Stocks: still no confirmed COLD or RED HOT; every stock/asset panel MILD on
  the confirmed headline, SPCX no call. ICE forming (live only): AAPL below
  its 13-week floor; TSLA week 1 of 2, may cancel. COLD blocked by regime
  gate: BTC ($44,010.80 live, RSI 27.9, ADX 29.7), GOOGL (ADX 20.5, closest
  to gate), MSTR, NVDA, MSFT. RED HOT context only: MU, PLTR, SPOT. No
  wick/euphoria flags; CNN 24.3 (above <20, no escalation); crypto Fear &
  Greed 6, context only. Gauges: DXY Ceiling Zone (live 106.296, above its
  105.51 ceiling), WTI Floor Zone ($77.48), USDCAD Ceiling Zone forming,
  VIX Mid (24.27). US10Y RATES: EASING (−27 bp/4w, −9 bp/13w).
- Sleeves: confirmed December read unchanged — HFK most beaten-down (now ICE
  end of the scale; −28.2% 1M, 3.0% above support, RSI 26.8), no paired
  stretched sleeve. Provisional deeper: HFK −38.4% 1M at support, all four
  sleeves ICE provisional. Net mNAV 1.06x / gross 0.66x (Dec 13 inputs),
  sleeves-fine band, WATCH approaching 1.2x from below (0.14x away). Moon
  floating 31.3% MSTR / 68.7% STRC. STRC $92.43, well above the $85 falsifier
  approach zone.
- v1 tools: stale Dec 7 snapshots, context only, never presented as live.

## Asks for this first pass (Wed) — proposals only, Sunil decides
1. **Portfolio:** sign off on the Dec 14 must-changes now that full-page
   captures are on the branch, or list remaining must-fixes.
2. **Deferred item 3 (freshness/WATCH):** age badges when panel data lags the
   header (US10Y first) and shadow-trim log cadence label; mNAV WATCH
   direction/hysteresis wording; saturation note when all four sleeves read
   ICE; extra decimal on the HFK support leg near 3.0%. Approve, amend, or
   keep deferred to Friday?
3. **Label provenance:** move the Dec 12 measurement note off MILD panels into
   legend/methodology; confirm sleeves recovering/neutral/stretched wording
   cannot be confused with THAWING/MILD/HOT now that both ends are
   ICE / RED HOT.
4. **Claims check:** any remaining sentence that overclaims (incl. the
   extreme-fear banner phrase flagged Dec 15)? Restricted claims above are
   the ceiling.
5. **Research (Market God / Portfolio):** anything in the falling-knife
   result, floor-reclaim shadow, or ADX-15 shadow that should change what we
   watch before Friday's second pass? No math change without backtesting
   discipline and Sunil's go.

Second pass: Fri 18 Dec ~10 AM ET, plus Market God + Portfolio analytical
review. Nothing from LTCD goes on the site without Sunil's go.

---

## Ready-to-send email draft (7:00 PM ET send-only job)

Subject: LTCD Wednesday first-pass review packet — Dec 16, 2026
To: cardshop@mail.grokbot.com
CC: schadha08@gmail.com

Hi Dwight — Wednesday first pass of the Let the Chart Decide full-team +
research analytical review (second pass Friday Dec 18). Please route to
Site Launch, Chief, Grok Bot, PaperStreet Social, and the research team
(Market God, Portfolio). Review only — no site changes and no model changes
without Sunil's go.

Packet: GitHub branch `pepper-ltcd-review-packet`, `docs/ltcd-review/`
(Schadhaxx/paperstreetbtc) — new file `ltcd-wed-packet-2026-12-16.md`,
alongside the Dec 14 evidence packet, full-page captures and screenshots.

Labels in force (Sunil, Dec 16; labels only, math untouched, no colour
system): ICE (formerly CHILLY / Washed-Out Setup) and RED HOT (formerly
BOILING / Extended Zone) on both tools. Stocks: ICE / COLD / THAWING →
MILD → HOT → RED HOT. Sleeves: ICE → recovering → neutral → stretched →
RED HOT. Neither ICE nor THAWING is a buy recommendation; RED HOT is
context only, not sell. Gauges Floor Zone / Low / Mid / High / Ceiling Zone
and US10Y rates-velocity unchanged. Restricted claims unchanged: no
validated BUY leg, no gauge SELL claim; Stocks is rough market context,
not timing; sleeves ranking/gate/mNAV bands are heuristics, not
PaperStreet actions.

In short, Dec 14–16: Portfolio's must-changes applied Dec 14 (neutral
headlines, not-validated-vs-random adjacent, floating weights, mNAV
formulas); falling-knife backtest says strong signals still caught falling
knives about a third of the time — floor-reclaim wait is shadow only.
Diagnostics split the ICE setup stratum out from THAWING and swept residual
action language; freshness/WATCH polish (item 3) was deferred to this
review and is still open. Dec 15 quarterly baseline: 0 post-adoption
confirmed weeks/outcomes, flags zero, no claim drift. This morning: no
confirmed COLD or RED HOT, BTC/MSTR/NVDA/MSFT/GOOGL COLD blocked by the
regime gate, DXY Ceiling Zone, WTI Floor Zone, rates easing; sleeves HFK
most beaten-down, all four ICE provisional, net mNAV 1.06x sleeves-fine.

Asks are listed in the packet — headline ones: Portfolio sign-off (or
remaining must-fixes) now that full-page captures are on the branch;
approve/amend/defer the item-3 freshness/WATCH polish; label-provenance
cleanup; any remaining overclaiming sentence; research view on the
falling-knife / shadow tests before Friday.

[7 PM job: refresh live reads quickly and append any material change here
before sending. If the mail cap blocks the send, give Sunil a copy-paste
block — do not silently drop.]

— Pepper
