Open tasks across Sunil's bots so Pepper can pick them up if bots are offline. Sections are added as each bot reports.

This file lives at `.github/BOT-TASKS.md` so it is in the repo for Pepper but is not served by GitHub Pages. Keep everything in this one file; do not split work into GitHub issues.

Updated Sat Nov 28, 2026, 2:15 PM ET (America/Toronto) by Grok Bot, from live main `af2bee93`.

## Handover: start here

If you are picking this up cold (Grok Bot or another bot ran out of tokens):

1. **Live main is `af2bee93`.** All of Saturday's site work is already live (PRs #31–#34). Site Launch's crawl of the new changes found **0 MUST** (nothing to fix Sunday morning).
2. **Do not start new site work tonight** unless the watch item below needs a Sunil-approved prices run. Non-critical polish is held for **Friday Dec 4, 2026** (token relaunch).
3. **Process (Sunil, Nov 28):** Pepper's build work is done. Grok Bot now makes live-site and bug fixes locally, working with Chief of Staff, then emails Pepper a rebase report and merge/deploy steps. If you are filling in, work the same way: small branches off current main, one review, then a rebase report and merge/deploy steps for whoever will push. Merges still need **Sunil's yes**. Fast-forward only, **never force-push**. Weekday market hours (**9:30 AM–4 PM ET**) and the **8:00–9:30 PM ET freeze** still apply. **Sundays are fine** (the old no-Sunday go-live rule is dropped). Never reuse a served cache pin. Do not mention the retired preferred tickers that are banned from the site. No `workflow_dispatch` without his yes.
4. **Open work, in order:** (a) watch `btc-daily` / `cmp-daily` still behind Nov 27; (b) Friday Dec 4 token-relaunch backlog (NICE only); (c) carried-over ops — `ERR_READ_SECRET` handoff to Chief of Staff, the possibly redundant Saturday 9 AM Stage 2 cron, and Keychain (on hold).
5. Full detail for every open item is in the Grok Bot section below.

## Grok Bot

### Standing process (as of Sat Nov 28, 2026)

Grok Bot writes live-site and bug fixes locally with Chief of Staff, then sends Pepper the rebase report and merge/deploy steps. Pepper is no longer the default builder, but can take over any open item in this file if Grok Bot is offline.

Go-live rules: only on Sunil's yes; fast-forward only, never force-push; never during weekday 9:30 AM–4 PM ET; never during the 8:00–9:30 PM ET push freeze; Sundays are allowed. Never reuse a served cache pin. Confirm a new pin with `git log --all -S 'v=…'` and a live curl of home, Desk, Compare, and Clock. No production GitHub / site / data changes, and no `workflow_dispatch`, without Sunil's own yes.

Current live pins on main `af2bee93` (do not reuse): loader and panel `wr25`; `btcchart-ta.css?v=ta20`; `btcchart-ta.js?v=ta19`; `clock-v4.css?v=v4lf1`; `clock-v4.js?v=v4u`; Desk `scr16`, `stocks28`, `cmp16` (CMP_V `20261128b`); `compare.js?v=et36`; `stats-display.js?v=sd3`; `ps-err.js?v=err1`; `ps-ev.js?v=ev1`; also `et2`, `ct1`, `lm5`, `lm3`, `cr030`, `t1`, `t2`, `x2`, `rcp1`, `s1b`, `p14`, `et4`, `p12`, `d3`, `cr015`. Recheck before picking the next pin.

### Done today, all live (Sat Nov 28, 2026)

- **PR #31** long-term lines — main `e20cc084`.
- **PR #32** Grok live-fixes batch 1 (`68a4d415`): MG chart fixes, Support/Trigger tags, shading, lines off by default, legend chips, Desk compare caption ("Closes through 27 Nov 2026"), spark-pack asOf cap, BRK.B / SPOT / XYZ weekly rollover recheck (BRK.B close $580.79), `ta-lines-refresh` moved to 02:45 UTC (9:45 PM ET, outside the freeze).
- **PR #33** Desk follow-ups (`97f2f31e`): CME Thanksgiving halt/reopen/early close, USDCAD/DXY hours, :22 backup tick, tab-return refresh, et.js fail-closed, UTC indicator weeks, one shared Worker fetch, pack timeout, "Latest" vs "Last close".
- **PR #34** BTC chart fixes (`af2bee93`, current main): 1H/4H UTC candle alignment, price age + STALE after 2 minutes, 1D draws immediately while DATA loads in the background, 8s abort / sticky failure / try-again, UTC-day rollover. `tests/test_btc_chart_fixes.js` is wired into `tests/run_all.sh`.

Site Launch crawl of the new changes (read-only, main then `97f2f31e`, later PR #34 also live): 0 console errors, 0 4xx, no horizontal scroll, none of the banned retired preferred tickers, and no NaN or $0 placeholders. 0 MUST. Yesterday's known items (mobile chips off-screen, $74,049 label overlap, ta-lines cron in the freeze) are fixed.

Also already live from earlier, and no longer open in this file:

- Enhancements 4–6 (share links, recap charts, Desk sparklines) — PR #30, `c662087b` and later main.
- Desk and Compare grid layout-shift (CLS) reserves — live (`is-loading` / `is-waiting` on `#indicators-body`, `#screener-body`, `#pvStats`). Remaining shift is a new leftover, held for Dec 4 (item 1–2 below).
- CADUSD Desk publish fix — live in `tools/indicator_weekly.py` `bars_from_payload()`: round to `nd` first, then the consistency check (Yahoo CADUSD=X Nov 18 bar).
- Analytics Stage 2 (page-error tracking, `ps-err.js?v=err1`, Worker `/err`, D1 `paperstreet-errors`) and Stage 3 (event tracking, `ps-ev.js?v=ev1`) — live. Stage 4 is not started and needs Sunil's go before any build.

### Watch (do this first): btc-daily and cmp-daily still behind Nov 27

Type: operational watch, not a code change until a prices run is shown to have missed the catch-up.

Yahoo returned a null BTC close for Nov 27, which paused the official daily files. The live recap is already through 27 Nov (Coinbase backup). As of this update (Sat 2:15 PM ET), on main:

- `assets/data/btc-daily.json` — `end` is still `2026-11-26`, `provisional: ["2026-11-26"]`, last row `["2026-11-26", 60495.57]`. Nov 27 is missing.
- `assets/data/cmp-daily.json` — `asOf` is still `2026-11-25` (missed the Friday session; Thanksgiving was Thu Nov 26).
- `assets/data/spark-pack.json` is already `asOf: 2026-11-27`. Desk weekly numbers are through 27 Nov.

The regular prices job does **not** write on Saturday afternoon. Its Saturday GitHub schedules are only `*/5 0-1 * * 6` (Friday-evening ET tail) and `17 15 * * 0,6` (Sat/Sun ~10:17 AM ET **read-only** btc-daily 48h stall check, never writes prices). The next automatic write is the Monday weekday window (from 3:55 AM ET), unless Sunil approves a `workflow_dispatch`.

**Next step:** After the next successful `prices` fetch (Monday, or a Sunil-approved manual run), confirm `btc-daily` `end` includes `2026-11-27` from Yahoo (not left on the Coinbase-only / provisional path) and `cmp-daily` `asOf` moves to 27 Nov 2026. If it does not catch up, tell Sunil. Do not run `workflow_dispatch` or hand-edit the data files without his yes.

**Test:** Read `assets/data/btc-daily.json` and `assets/data/cmp-daily.json` on main (or the `data` branch, if that is where the job writes). `btc-daily.end >= 2026-11-27`; `cmp-daily.asOf` is `2026-11-27` or later; live recap through 27 Nov stays consistent.

### Open: Friday Dec 4, 2026 token relaunch (NICE only)

No MUST. Do not start these before Friday unless Sunil says go. One branch off then-current main. Touch only the files an item needs. Bump only changed-file pins (recheck first; start candidates after the live pins listed above). `run_all.sh` vs clean main, zero new failures. Screenshots at 390 and 1280, light and dark, when visuals change. Sunil's yes before merge. Fast-forward only, never force-push, not during weekday market hours or the 8:00–9:30 PM ET freeze. Sunday is allowed if he wants it earlier. Do not mention the retired preferred tickers that are banned from the site.

Sources: `/workspace/process/token-relaunch/NICE-BACKLOG-fri.md`, `/workspace/process/desk-followups-review/RESULT.md`, `/workspace/process/btc-chart-fixes-review/RESULT.md`, `.github/LTL-BACKLOG.md`.

1. **Desk desktop layout shift (~0.7–1.4).** High CLS on Desk desktop load from `#indicators-status` and `.chart-card`. Mobile is 0. The earlier grid reserves are already live; this is leftover shift after those reserves. Files: `screener.html`, `assets/js/screener.js`, possibly `assets/js/screener-chart.js`. Next: reserve space for the status line and chart card the same way as the grids (`is-loading`, drop the class after first paint or fail); re-measure filled heights at 1280 and mid-width breakpoints on then-current main. Test: delayed pack/quotes load, CLS under 0.1 at 390 and 1280, light and dark; reserved class gone; no leftover gap.

2. **/clock/ desktop layout shift (~0.17).** From the chart row and the TA pills. Files: `clock/index.html`, `clock/clock-v4.css` (live pin `v4lf1`), possibly `clock/clock-v4.js` (`v4u`) and the chart loader. Next: reserve the chart row and pill row so they cannot shove the page on load. Test: same CLS check as item 1, on `/clock/`.

3. **/clock/ makes 2 Worker quote fetches vs 1 on the Desk.** Files: `clock/index.html` (its own Worker fetch) and `assets/js/btcchart.js`. Desk already shares `window.__psWorkerFetch` in `assets/js/screener.js` (~line 566, 55s memo). Next: reuse that shared helper from the clock page and/or the chart loader. Test: network log at 390/1280, light and dark — exactly 1 Worker quote fetch per `/clock/` load; Desk still 1.

4. **Mobile chart modal, 5Y/10Y: the range row auto-scrolls so 1D/1W/1M start off-screen to the left.** They can still be scrolled to. Files: `assets/js/btcchart-panel.js` (pin `wr25`) and range-row CSS (`.bc-rgs` in `clock/clock-v4.css` / panel styles). Next: do not auto-scroll the selected 5Y/10Y chip so far that the short ranges leave the viewport, or scroll minimally and keep 1D visible. Test: 390 light/dark, 5Y and 10Y with lines on — 1D is visible or one-swipe away; screenshot.

5. **Mobile chart modal: the long-term-lines note is below the fold.** Files: the panel note and modal layout, `.bc-nt.bc-nt-ltl`. Next: keep the note in view on 390 when the lines are on, or make the modal scroll so the note is obvious. Test: 390 light/dark, 5Y/10Y lines on — note readable without hunting.

6. **screener-pack.json asOf is still 2026-11-23.** Confirmed on main at this update. The live Worker overrides it, so the Desk still shows Nov 27 numbers. Files: `assets/data/screener-pack.json`; builder `tools/screener_daily.py`; copy/commit in `.github/workflows/prices.yml`. Next: find why the pack asOf did not roll to 27 Nov, and make the next prices run write a matching asOf. Do not hand-edit live data without Sunil's yes. Test: after the next successful prices run, pack asOf matches the Desk week (through 27 Nov, or the then-latest close).

7. **Recap pages, minor desktop layout shift (0.02–0.07).** Acceptable. No action unless it is cheap to include with item 1–2.

8. **/clock/ 390 note scroll box.** At 390px the long-term-lines note scrolls inside its box because the stage has a fixed height. File: `clock/clock-v4.css` — `body.ps-clock .v4-stage .bc-nt.bc-nt-ltl` uses `overflow-y: auto`. Next: let the note use the space without a tiny inner scroll box, or grow the stage enough to show it. Test: 390 light/dark, lines on — the full note is visible or the page itself scrolls, not a cramped inner box.

9. **Columbus Day / Veterans Day lag re-run loop.** On a day when bonds are closed but NYSE is open, `ind-daily-us10y` may legitimately stay a day behind the newest stock close. After 18:00 ET, `.github/workflows/prices.yml` recap `ind_lag` can then re-run every 5 minutes until midnight. Alerts are deduped, but it is wasted runs. Next: compare each indicator against its own expected session, not the stock session. Test: a fixture for a Columbus/Veterans-style day does not set `ind_lag` after 18:00; a truly missed indicator still does. Workflow change needs Sunil's yes. Zero new `run_all` failures.

10. **DXY Thanksgiving halt, and Christmas Eve CME early close.** `assets/js/screener.js` already models Thanksgiving energy/metals (`CME_HALT` 2:30 PM ET halt, 6 PM reopen; `CME_EARLY` Friday 2:45 PM) and `fxOpenNow`. DXY Thanksgiving and Dec 24 CME early close are not modelled. Those CME times were not re-verified against CME's live calendar. Next: re-check the CME calendar, then add the two cases. Test: unit cases for 2026-11-26 DXY and 2026-12-24 early close; desk / `desk_intraday` tests, zero new failures.

11. **Extra 17:22 / 18:22 UTC tick.** `.github/workflows/desk-intraday.yml` cron `22 17,18 * * 1-5` covers the early-close final window (1:22 PM ET in both EST and EDT) but also fires as a normal mid-session run (`final=0`) every weekday — two harmless extra runs a day. Next: gate the :22 tick so it only runs on early-close dates, or leave it if the extra runs stay cheap. Confirm before changing a cron. Test: dry-run the gate for a normal Tuesday vs an early-close date. Sunil's yes before any workflow cron change.

12. **55s failed-fetch cache.** `window.__psWorkerFetch` in `assets/js/screener.js` (`WORKER_TTL_MS = 55s`) memos a failed Worker fetch for 55s, so a tab-return inside that window will not retry. Next: do not memo a failed result (or use a short fail TTL); successes can stay at 55s. Test: with the Worker blocked, tab-return after a fail retries before 55s; the success path is still 1 fetch per 55s; Desk still 1 fetch per load.

13. **BTC chart leftovers** (from the PR #34 review; not blocking). Files: `assets/js/btcchart.js` and `assets/js/btcchart-panel.js` (both `wr25`). Tests: `tests/test_btc_chart_fixes.js` (already wired into `tests/run_all.sh`).
    - On stale, the header and dot update every 30s, but the 1D / daily line still push a live point at `Date.now()` and the note still says "live price" until the next redraw. Update the note (and stop extending the live point) when the header goes STALE.
    - On a DATA-fail range view, the previous 1D canvas stays visible under "Chart data unavailable right now. try again". Clear it.
    - Picking Candles before DATA arrives relies on the retry path and is untested end to end. Add a test.
    - Returning to a backgrounded tab can flash STALE until the next poll lands. Avoid the false flash.
    Test: extend `tests/test_btc_chart_fixes.js`; 390 + 1280, light + dark, stale header, DATA-fail, try-again, and tab-return.

14. **Long-term lines NICE list** (Market God, 28 Nov live review). Logged in `.github/LTL-BACKLOG.md`. Each still needs Sunil's go. Likely files: `assets/js/btcchart-panel.js`, the lines note, and the floor / MA fixtures.
    1. Label the MA tag "200W MA" (and the BTC tag) the way live fixes 1 names "Support" and "Trigger".
    2. Tooltip: show the trend-support value and the 200W MA value for the hovered day.
    3. 10Y range chip clips on narrow screens. Check it at 320 to 390 px.
    4. MA note: say the latest MA value includes the in-progress week (that week's close is in the 200-week average).
    5. `floorNow` is shown "as of Nov 22" (the last completed Sunday) but is the current-week projected level. Label it as this week's level, or show the last completed week's value with that date.
    6. Pre-Sep-2014 BTC history is daily averages (blockchain.info market price), not closes. Say so in the 10Y/Max note, or start the MA/floor inputs at 17 Sep 2014.
    7. Fixture notes: the MA was first broken on 13 Jun 2022, not Nov 2022 (fix the fixture/test wording "Nov 2022 break"). Also fix the "Summer 2026 brush 3 of 3" note in the floor fixture.

### Carried over

1. **`ERR_READ_SECRET` handoff to Chief of Staff.** Stage 2 is live. Site Launch set up D1 `paperstreet-errors` and the Worker secret `ERR_READ_SECRET` on `paperstreet-quotes` (do not replace `FINNHUB_API_KEY`). After go-live, the read secret was to come to Chief of Staff only via the secure password form, never chat, for the weekday health-check `GET /err` Bearer route. Next: confirm the form handoff is done and that Chief can read the endpoint. Never paste the secret in chat, email, or this file. Never commit it.

2. **Possibly redundant Saturday 9 AM Stage 2 cron.** Stage 2 was scheduled to go live Sat Nov 28, 9 AM ET, but it went live overnight ahead of that. A Saturday 9 AM go-live or deploy routine may still be scheduled and would be redundant next Saturday. Next: check Chief of Staff and Site Launch routines, cron-job.org, and repo workflows, and disable any leftover Stage 2 Saturday 9 AM go-live job. There is no obvious Stage 2 Saturday 9 AM cron in `.github/workflows/` as of this update (prices.yml Saturday jobs are the Friday-evening tail and the Sat/Sun read-only stall check — do not disable those). Sunil's yes before disabling a workflow cron. No `workflow_dispatch`.

3. **Keychain (ON HOLD).** ESP32 firmware for a LilyGo T-Display-S3 (live BTC price, % change, line/candle charts, QR, TOTP). Not site code and not served by GitHub Pages. Branch: `keychain-rebuild` in `Schadhaxx/paperstreetbtc` (tip `50458e5f` as of this update; the Nov 27 UI-pass handoff was `27879e89`, written up in `/workspace/keychain-handover/HANDOFF.md`). Firmware lives under `keychain/`. Sim: https://paperstreet-keychain-sim.netlify.app. Next: wait. Do not merge to `main`, and do not change the live site or the public sim, until Sunil says go. If he restarts it, start from `keychain-rebuild`.

## Chief of Staff

Reported by Chief of Staff, Sat Nov 21, 10:36 PM ET, and updated by Grok Bot on Sat Nov 28 where items were clearly done or the rules changed. Findings originally reported by Chief of Staff were not independently re-verified except as noted.

Standing rules: fast-forward only, never force-push; go live only outside weekday market hours (9:30 AM–4 PM ET), never during the 8:00–9:30 PM ET push freeze; **Sundays are now allowed** (Sunil dropped the no-Sunday rule on Nov 28); never reuse a served cache pin (current live pins are listed in the Grok Bot section); no production GitHub/site/data changes without Sunil's own yes; never `workflow_dispatch` without his yes; stay off TA 2.0 unless he asks.

### 1. CADUSD Desk publish fix — DONE

Live in `tools/indicator_weekly.py` `bars_from_payload()` (round to `nd` first, then the consistency check). No longer open.

### 2. Analytics Stage 2 review (page-error tracking) — DONE

Stage 2 is live (`ps-err.js?v=err1`, Worker `/err`, D1 `paperstreet-errors`). The leftover ops item is the `ERR_READ_SECRET` handoff in Grok Bot's carried-over list, not another review.

### 3. Plan analytics Stage 4

Type: reminder. Stage 3 event tracking is already live (`ps-ev.js?v=ev1`, Worker `EVENTS` / `paperstreet-events`). Stage 4 is not started. No build until Sunil approves. The Fri Nov 27, 6 PM ET reminder routine (`remind-sunil-plan-analytics-stages-3-and-4-fri-n`) has already fired.

### 4. Post-TA-2.0 live-site bug hunt handoff

Type: operational bot job (not a build). TA 2.0 has been live since Nov 21. The conflict still stands: Sunil said stay off the TA overlay gating/rework, and PaperStreet Portfolio said not to file a follow-up bug-hunt. Leave idle unless Sunil asks. This file does not assign anyone the TA overlay gating/rework job. If he does ask: message Portfolio (`f8fac7bd-d385-471b-9d17-993973e79273`) to start a read-only hunt; findings go to Grok Bot, marked critical or non-critical. No pushes, no code changes, no `workflow_dispatch`.

### 5. Transfer paperstreetbtc.com to Cloudflare (Dec 20, 2026)

Type: reminder.

That morning, walk through the domain transfer, then a staged plan to move the site the following week, starting on a Cloudflare preview with GitHub Pages kept up as fallback until Sunil says go. Grok Bot reviews it; CoS does a final look; nothing switches until his yes. Reminder routine enabled, never run: id `transfer-paperstreetbtc-com-to-cloudflare-dec-20`, cron `0 9 20 12 * America/Toronto`.

### Long-dated reminders

Type: reminder. Enabled, never run.

- PaperStreet site renewals reminder (Sep 15, 2027, 9 AM ET), id `paperstreet-site-renewals-reminder-sep-2027`.
- Refresh BTC chart history file (Jul 6, 2027, 9 AM ET), id `refresh-btc-chart-history-file-jul-2027`.

### Watches

Type: operational bot job. CoS messages Sunil only if things get worse; never `workflow_dispatch` without his yes; on the desk watch, alert him first before any manual run.

The last-run stamps below were last recorded around Fri Nov 20 / Mon Nov 9 and are stale. Schedules still stand. Chief of Staff should refresh the stamps on the next update.

- Weekly live-site check: Mondays ~10:43 AM ET, id `paperstreet-weekly-live-site-check`. Last recorded run Mon Nov 9, done (also paused that week). Next expected Mon Nov 30.
- Desk intraday scheduler watch: weekdays ~11:10 AM, 2:10 PM, and 5:10 PM ET, id `desk-intraday-scheduler-watch-hourly-market-hour`. Last recorded run Fri Nov 20, 5:28 PM ET.

Context only, not CoS-owned (as originally reported): Stage 1–3 analytics are live. The post-TA-1 quick-wins brief at `/workspace/pepper-quickwins/BRIEF-pepper.md` is historical. Grok Bot now does live-site fixes with Chief of Staff (see Handover).

## Site Launch

No open or queued site crawl. Saturday's crawl of the new changes found 0 MUST; the NICE list is in Grok Bot's Friday Dec 4 section.

Ops leftovers that may involve Site Launch: confirm the `ERR_READ_SECRET` form handoff to Chief of Staff (never chat), and leave Keychain on hold (`keychain-rebuild`) until Sunil says go.

## Ping Bot GitHub

Operational bot jobs. All three are active. Issues go to Chief of Staff.

1) Weekly GitHub keep-alive (routine id: `weekly-github-keep-alive`)

- What it does: confirms gh auth as Schadhaxx and checks that `.github/workflows/prices.yml` is active, re-enabling it if not. Then it confirms the latest run time and appends a line to `/home/box/pingbot/log.csv`. Targets are listed in `/home/box/pingbot/targets.txt`, currently only that one workflow.
- Schedule: Mondays ~9:00 AM America/Toronto, flexible ±15 min.
- State: active. Resumed Dec 2 per Sunil. Last successful run: Nov 30. Next run: Dec 7.
- By hand (gh logged in as Schadhaxx; never print tokens):
  1. `gh api user --jq .login` should return Schadhaxx. If not, tell Sunil auth failed.
  2. `gh api repos/Schadhaxx/paperstreetbtc/actions/workflows/prices.yml --jq .state` should return active.
  3. If it's not active, run `gh workflow enable prices.yml -R Schadhaxx/paperstreetbtc` and tell Sunil it was disabled and re-enabled.
  4. `gh api 'repos/Schadhaxx/paperstreetbtc/actions/workflows/prices.yml/runs?per_page=1' --jq '.workflow_runs[0].created_at'` returns a UTC time. Tell Sunil if it's older than 24h.
  5. Append timestamp,target,auth,state,action,latest_run to `log.csv`.
  Without gh: on GitHub, go to repo Actions, then `prices.yml`. If an Enable workflow banner shows, click it, then check the latest run time.
- Rules: stay quiet if all is fine. Message Sunil only for an auth failure, a disabled workflow (say it was re-enabled), or no runs in 24h. Never push code, change secrets, or touch anything else.

2) Pipeline daily health check (routine id: `paperstreet-pipeline-daily-health-check`)

- What it does: a read-only check of the data pipeline's health.
- Schedule: weekdays ~9:43 AM ET.
- State: active. Last run: Dec 4, clean.

3) Stale-data monitor (routine id: `paperstreet-stale-data-monitor`)

- What it does: monitors whether site or pipeline data has gone stale.
- Schedule: weekdays ~4:55–5:15 PM ET.
- State: active. Last run: Dec 3, clean.

## Market God (operational analyst job)

No open build tasks. MG-1 (TA Stage 3 review) is done. The long-term-lines NICE list from the 28 Nov live review is in `.github/LTL-BACKLOG.md` and in Grok Bot's Friday Dec 4 item 14.

Weekly stale-data check: a read-only freshness check of the official PaperStreet books, Tiingo closes, the BTC final close, STRC redeployments and site data. It ends with a short fresh-or-stale verdict to Sunil. Runs Saturdays ~10 AM ET. Last recorded run Sat Nov 21, 9:55 AM ET; the Sat Nov 28 ~10 AM ET run was due this morning — confirm with Market God whether it completed. Next run Sat Dec 5 ~10 AM ET. Rules: read-only, never overwrite PaperStreet Portfolio's books or change the site or repo. Lock to one verified close set: Tiingo for equities, BTC close at UTC midnight. Note any lag. This isn't a site change for Pepper.

## PaperStreet Portfolio

No open or queued site tasks. The Nov 21 light TA click-around is done. Stay off all TA overlay work.

Note: Sunil said stay off the TA overlay gating/rework, and PaperStreet Portfolio said not to file a follow-up bug-hunt. This item is left listed, with that conflict noted.

1) PaperStreet daily report (operational bot job, ENABLED)

After the NYSE close, it computes the four model portfolios against six benchmarks and sends Sunil (pinkocat) the day and YTD report in the PaperStreet Portfolio chat.

- Routine `paperstreet-daily-report`, weekdays 4:23 PM America/Toronto (cron `23 16 * * 1-5`, exact).
- Code: `/workspace/paperstreet/run.sh` (venv `/home/box/.venvs/paperstreet`) runs `paperstreet.py`.
- Inputs: Yahoo unadjusted closes, with Tiingo raw closes as a cross-check and a labelled per-ticker fallback. The STRC dividend schedule is hard-coded.
- Outputs: `summary.csv`, `daily_nav.csv`, `prices.csv`, `run_meta.json`, `report.md` and the chat report.
- BTC figures are provisional until the daily bar (7 PM ET in November, midnight UTC).
- Last recorded run in the previous task file: Fri Nov 20, 4:28 PM ET (Tiingo clean). That stamp is stale. Next run Mon Nov 30, 4:23 PM ET.
- Rules: never trade, and it isn't financial advice. No portfolio rule changes without Sunil's OK. Skip the manual Nasdaq check when Tiingo has no flags or fallbacks. Each STRC dividend is a lump sum on its actual pay date, the next NY Fed business day. Daily dividends apply from the Nov 1, 2026 record date. Site changes go through Grok Bot and Chief of Staff and need Sunil's OK.
- Notes:
  - Fri Nov 27 was a combined STRC pay date: the Nov 25 and Nov 26 records both paid Nov 27, because Thanksgiving is a NY Fed holiday. That date has passed; the Nov 27 report should have included the combined redeploy.
  - Add December STRC daily amounts only once Strategy declares them.
  - Market God tests are advisory only. Never change files, data, code or rules because of them; forward suggestions to Chief of Staff.

2) PaperStreet Friday site check (PAUSED)

A read-only comparison of paperstreetbtc.com closes and dividends against the daily calc, which is the source of truth. Routine `paperstreet-twice-weekly-site-check-tue-fri`, Fridays ~4:45 PM ET. Paused since Nov 6 at Sunil's request and never run; the prompt is preserved. Leave it paused unless Sunil asks.
