#!/usr/bin/env bash
# One command for every reviewer (BP): bash tests/run_all.sh [--history PATH_OR_URL]
# Read-only: serves this checkout on localhost, never pushes, never writes outside $WORK. Exit 0 only if every suite is clean.
set -eu
# DISK SAFETY (bp2): stage ONLY the git-tracked repo (git archive), never cp from / or /proc; temp dir removed on EXIT;
# df checked before/after every big step, abort if disk use grows > 2 GB (DISK_MAX_GROWTH_KB to override).
cd "$(dirname "$0")/.."; REPO=$(git rev-parse --show-toplevel); cd "$REPO"
# Ports (Desk review, 17 Dec 2026): honour $PORT, always within
# 8781-8784 (parallel reviewers each take one). An explicit PORT
# outside the range is refused; with no PORT the server pick below
# takes the first free port in the range — never a random one.
PORT_EXPLICIT=${PORT:+1}; PORT=${PORT:-8781}; export PORT
case "$PORT" in 8781|8782|8783|8784) ;; *) echo "REFUSING: PORT=$PORT is outside 8781-8784"; exit 2;; esac
case "$REPO" in /|/proc|/proc/*|/sys|/sys/*|/dev|/dev/*|/tmp|"$HOME") echo "REFUSING: repo root is $REPO"; exit 2;; esac
[ -f "$REPO/tests/run_all.sh" ] && [ -d "$REPO/assets" ] || { echo "REFUSING: $REPO is not the paperstreet repo"; exit 2; }
# INFRA (test-suite tightening, Nov 2026): several suites need the Python
# Playwright package (pip install playwright) plus a Chromium build. A fresh
# sandbox has neither, which used to fail ~20 suites with ModuleNotFoundError.
# Preflight installs the package if missing (no-op when present) and checks
# for a Chromium build; it never touches the site, only the reviewer's env.
if ! python3 -c "import playwright" 2>/dev/null; then
  echo "preflight: installing Python playwright (missing)..."
  python3 -m pip install --break-system-packages playwright || { echo "preflight: pip install playwright FAILED — install it manually (pip install playwright) and re-run"; exit 2; }
fi
if ! python3 -c "from playwright.sync_api import sync_playwright; print('ok')" 2>/dev/null; then
  echo "preflight: playwright import still fails after install — aborting"; exit 2
fi
if [ -z "$(ls ~/.cache/ms-playwright 2>/dev/null | grep -i chromium | head -1)" ] && [ -z "$(ls /root/.cache/ms-playwright 2>/dev/null | grep -i chromium | head -1)" ]; then
  echo "preflight: no Chromium build in the Playwright cache — installing (one-time download)..."
  python3 -m playwright install chromium || { echo "preflight: 'playwright install chromium' FAILED — run it manually and re-run"; exit 2; }
fi
# TG: temp root is configurable and defaults OUTSIDE /tmp (a cleaned /tmp lost runs mid-way): $PS_TMP or <repo>/../.pstmp; python temp files go there too
TROOT=${PS_TMP:-$(dirname "$REPO")/.pstmp}; case "$TROOT" in /|/proc*|/sys*|/dev*) echo "REFUSING temp root $TROOT"; exit 2;; esac; mkdir -p "$TROOT"
WORK=$(mktemp -d "$TROOT/psrun.XXXX"); export TMPDIR="$WORK"; SRV=""
cleanup(){ [ -n "$SRV" ] && kill "$SRV" 2>/dev/null; if [ -n "${KEEP_WORK:-}" ]; then echo "(KEEP_WORK set: $WORK kept)"; else rm -rf "$WORK"; fi; }
trap cleanup EXIT
DF0=$(df -Pk / | awk 'NR==2{print $3}'); MAXG=${DISK_MAX_GROWTH_KB:-2097152}
dfcheck(){ local u; u=$(df -Pk / | awk 'NR==2{print $3}'); echo "   [disk] $1: used $((u/1024)) MB (+$(((u-DF0)/1024)) MB since start), work dir $(du -sm "$WORK" | cut -f1) MB"; if [ $((u-DF0)) -gt "$MAXG" ]; then echo "ABORT: disk use grew more than $((MAXG/1024)) MB"; exit 3; fi; }
dfcheck start
OVR=""; HIST="${PS_HISTORY:-$REPO/tests/fixtures/history-2026-11-29.json}"   # INFRA: frozen fixture by default (data-independent); --history overrides with a live URL or another file
while [ $# -gt 0 ]; do case "$1" in --history) HIST="$2"; shift 2;; *) echo "unknown arg $1"; exit 2;; esac; done
echo "build tree $(git rev-parse HEAD^{tree} 2>/dev/null) | head $(git rev-parse --short HEAD 2>/dev/null) | $(TZ=America/New_York date '+%a %b %-d %-I:%M %p ET')"
# recomputable unit ID: bp-<first 12 hex of sha256 over the BP patch series, in order>. Patches dir: $PATCHES or ../fix-proposals/bp
PD=${PATCHES:-$REPO/../fix-proposals/bp}; if ls "$PD"/00[0-9][0-9]-*.patch >/dev/null 2>&1; then echo "unit ID bp-$(cat "$PD"/00[0-9][0-9]-*.patch | sha256sum | cut -c1-12) (from $PD/00[0-9][0-9]-*.patch)"; fi
export PS_WATCH=${PS_WATCH:-$PD/watch_past_values.py}   # ops tool (not deployed), used by the Grok simbp1 repros
declare -A RES; declare -A SECS; FAILS=0; T_ALL=$SECONDS   # INFRA r1: per-suite wall-clock seconds, printed in the SUMMARY
run(){ local name="$1"; shift; local t0=$SECONDS; echo; echo "=== $name"; if "$@" > "$WORK/$name.log" 2>&1; then RES[$name]="PASS"; else RES[$name]="FAIL"; FAILS=$((FAILS+1)); fi; SECS[$name]=$((SECONDS-t0)); if [ "$name" = mutation ] || [ "$name" = reviewer_repros ]; then cat "$WORK/$name.log"; else tail -n 3 "$WORK/$name.log"; fi; dfcheck "$name"; }
# expected data = history (live or given); BP has no overrides.json handling (as live)
python3 - "$HIST" "$OVR" "$WORK/history.json" <<'PY' || { echo "cannot prepare expected history"; exit 2; }
import json, sys, urllib.request
src, ovr, out = sys.argv[1:4]
h = json.load(urllib.request.urlopen(src, timeout=30)) if src.startswith('http') else json.load(open(src))
if ovr:
    for d, r in json.load(open(ovr), parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c))).items():
        if d.startswith('_'): continue
        for k, v in r.items():   # approximation for the page tests only; the real validation is exercised in test_freeze
            if k in h['closes'].get(d, {}) and isinstance(v, (int, float)) and not isinstance(v, bool): h['closes'][d][k] = float(v)
json.dump(h, open(out, 'w'), separators=(',', ':'), allow_nan=False); print('expected history:', src, '+ overrides' if ovr else '(no overrides)', '-> Oct 22 BTC', h['closes'].get('2026-10-22', {}).get('BTC'))
PY
STAGE="$WORK/stage"; case "$STAGE" in "$TROOT"/psrun.*/stage) ;; *) echo "REFUSING to stage outside the temp dir: $STAGE"; exit 2;; esac
rm -rf "$STAGE"; mkdir "$STAGE"; git -C "$REPO" archive --format=tar HEAD | tar -x -C "$STAGE"   # tracked files of HEAD only
# INFRA r1: data-independent stage. main refreshes assets/data every few minutes, so any suite that reads the shipped data drifted
# (cmp/opens/sparkline/stock-weekly/ta-floor/ta-ma200/vehicle... and the page tests served from the stage). The stage now carries a
# FROZEN snapshot of assets/data (tests/fixtures/site-data-2026-11-27, with the cmp-daily regenerated to Nov 27); code, recap pages and
# tests are HEAD. PS_LIVE_DATA=1 keeps the live assets/data in the stage instead.
FROZEN_DATA="$REPO/tests/fixtures/site-data-2026-11-27"
if [ -z "${PS_LIVE_DATA:-}" ] && [ -d "$FROZEN_DATA" ]; then rm -rf "$STAGE/assets/data"; mkdir -p "$STAGE/assets/data"; cp -a "$FROZEN_DATA/." "$STAGE/assets/data/"; rm -rf "$STAGE/recap" "$STAGE/sitemap.xml"; cp -a "$REPO/tests/fixtures/site-recap-2026-11-27/recap" "$STAGE/recap"; cp -a "$REPO/tests/fixtures/site-recap-2026-11-27/sitemap.xml" "$STAGE/sitemap.xml"; echo "stage data: FROZEN snapshot (site-data + recap pages, 2026-11-27)"; else echo "stage data: LIVE assets/data"; fi
runf(){ local n="$1"; shift; pushd "$STAGE" >/dev/null; run "$n" "$@"; popd >/dev/null; }   # run a data-reading suite from the frozen stage
# INFRA go-live: KNOWN-FAILING orphan suites (newly wired, not on main). They depend on the author's machine or the real clock/live feeds
# (see the per-suite notes). Reported as XFAIL and do NOT fail the run; a regression elsewhere still does. Fix them, then switch back to run/runf.
runx(){ local n="$1"; shift; local b=$FAILS; run "$n" "$@"; if [ "$FAILS" -gt "$b" ]; then FAILS=$b; RES[$n]="XFAIL"; fi; }
runfx(){ local n="$1"; shift; pushd "$STAGE" >/dev/null; runx "$n" "$@"; popd >/dev/null; }
for z in America/New_York Asia/Tokyo America/Los_Angeles Europe/London UTC; do run "et_${z//\//_}" env TZ=$z node tests/test_et.js; done
run test_freeze python3 tests/test_freeze.py --history "$WORK/history.json"
run reviewer_repros python3 tests/repros.py --history "$WORK/history.json"   # BP: the SL/GB repros that apply to BP, listed in the log
if [ -n "${PS_MUTATION:-}" ]; then run mutation python3 tests/mutate.py --history "$WORK/history.json"; else echo "skip mutation (slow; opt-in: PS_MUTATION=1 bash tests/run_all.sh)"; fi   # v9+: every constant/rule mutant must be caught
[ -f "$PD/test_watch.py" ] && run watch_tool python3 "$PD/test_watch.py"   # watch_past_values.py offline tests (W3)
runf opens python3 tests/test_opens.py --history "$WORK/history.json"   # CR-005: opens validation, DST, coverage, golden values, page fallback
run tiingo python3 tests/test_tiingo.py                                   # TG: Tiingo cross-check (mocked, no key)
run tiingo_mutation python3 tests/mutate_tiingo.py                          # TG: mutants of the new Tiingo code only
runf vehicle node tests/test_vehicle.js "$WORK/history.json"                 # ETF toggle: fresh / 1 stale / 2+ stale / missing / bad value
runf vehicle_daily python3 tests/test_vehicle_daily.py                       # ETF toggle: nightly IBIT/FBTC updater (offline fixtures)
runf stock_weekly_py python3 tests/test_stock_weekly.py                       # screener stock candles: generator fixtures + shipped invariants
runf stock_weekly_js node tests/test_stock_weekly.js                          # screener stock candles: shipped JSON invariants (brief 4.6)
runf screener_daily_py python3 tests/test_screener_daily.py                   # screener daily closes: Yahoo null-close fallback (history, then shipped daily)
run screener_pack_py python3 tests/test_screener_pack.py                     # screener pack: nightly regen from cmp-daily/ind-daily + Yahoo FX (offline fixtures, no network)
run screener_alert_py python3 tests/test_screener_alert.py                   # recap fail-loud step: quiet when published, alert once per incident
run prices_screener_wiring python3 tests/test_prices_screener_wiring.py      # Desk follow-ups: recap fail-loud failed=unknown + ind-lag recap re-run bound
runf sparkline node tests/test_sparkline.js                                  # Desk sparklines (enhancements 6): SVG geometry, colour, pack freshness
run desk_intraday python3 tests/test_desk_intraday.py                        # Desk intraday refresh: 15-min current-week candles (offline fixtures, no network)
run desk_live python3 tests/test_desk_live.py                              # 5-min Desk (option b): desk-live.json builder + validator (offline fixtures)
run ta_lines python3 tests/test_ta_lines.py                                # TA Stage 3: trendline job (tools/ta_lines.py) unit tests + replay gate (offline fixtures, no network)
run ta_lines_fix2 python3 tests/test_ta_lines_fix2.py                      # TA Stage 3 fix 2: sloped-line validity (rule A) live cases + B/C numbers (offline fixture, no network)
run candle_date_guardrail node tests/test_candle_date_guardrail.js             # Desk chart: live price only on the candle whose Mon-Sun range contains today (ET)
run desk_ytd_cross_year node tests/test_desk_ytd_cross_year.js
run polish_dec20 python3 tests/test_polish_dec20.py # polish package Dec20
run desk_caption_intraday node tests/test_desk_caption_intraday.js # polish Dec20 item 6
run desk_clock node tests/test_desk_clock.js                                  # Desk follow-ups: CME halt/early-close, FX hours, UTC indicator weeks, et.js fail-closed
run screener_speed node tests/test_screener_speed.js                           # Desk TA stage 3 speed: single notifyChart delivery, search debounce, preconnects, tick-skip, script-eval fetches, hidden-tab timer
run desk_speed_big_two node tests/test_desk_speed_big_two.js             # Desk speed big two (16 Dec 2026): weekly-file per-load cache (fetch once, failure evicted) + patch-render cards (node identity, reorder/filter)
run desk_lazy_load python3 tests/test_desk_lazy_load.py                   # Desk lazy-load (19 Dec 2026): engine on first tap/intent/idle, placeholder+retry, latest-wins, rows replay (headless)
run ux_perf_jan python3 tests/test_ux_perf_jan.py
run chart_math_dedupe node tests/test_chart_math_dedupe.js                   # Dedupe slice 1 (20 Dec 2026): ps-chart-math.js single trace/roundRect/niceNum/niceTicks for compare/s2/screener-chart
run optimization_dec19 node tests/test_optimization_dec19.js                   # Safe optimization bundle 19 Dec: owl WebP, preconnect/font parity, passive/cached scroll, clock visibility+hashrate, rAF hover
run home_tiny_btc python3 tests/test_home_tiny_btc.py                        # Home tiny BTC summary: btc-meta end == btc-daily end, meta-first + full-file fallback, pipeline/workflow wiring
run live_smoke python3 tests/test_live_smoke.py                            # Post-merge smoke + prepared revert: ps-self, deny list, markers/console, Sunil gate, no merge command
run book_hardening python3 tests/test_book_hardening.py                        # book.js bk6: 8s timeout, 3 attempts/backoff (network/timeout/5xx), closes validation, last-good localStorage stale fallback + label/event, no-cache rejection
run second_origin python3 tests/test_second_origin.py                          # Desk prices/packs second origin: api.github.com mirror + raw main pack copy (scr25)
run article_index python3 tests/test_article_index.py                        # Article auto-index (19 Dec 2026): cards from assets/articles.json, embedded fallback on manifest failure, modal from generated cards (headless)
run desk_monday_candle node tests/test_desk_monday_candle.js               # Desk chart: append the fresh desk-live candle as a new in-progress week on the first trading day (16 Nov 2026)
run ta_lines_desk_py python3 tests/test_ta_lines_desk.py                        # skunkworks TA 2.0: tools/ta_lines_desk.py reproduces the verified gold site-file numbers for all 24 Desk assets
run ta_backfill_weekly python3 tests/test_ta_backfill_weekly.py                     # skunkworks TA 2.0: Desk weekly files backfilled to 200+ weeks, shipped 50 untouched (SPCX/IBIT short)
run ta_lines_desk_js node tests/test_ta_lines_desk.js                           # skunkworks TA 2.0: panel _ta.valueAt sloped-line maths vs the ta-lines-desk.json fixture
run ta_lines_desk_ma node tests/test_ta_lines_desk_ma.js                           # skunkworks TA 2.0: weekly SMA/EMA moving averages on the Desk modals (20/50/200, backfilled files)
run ta_rsi_js node tests/test_ta_lines_desk_rsi.js                              # Desk pill RSI (Dec 2026): enhRSI known-answer vector + edge cases (null/NaN re-seed, flat 50, all-gain 100, all-loss 0, <15 bars)
run ta_desk_draw python3 tests/test_ta_desk_draw.py                         # PR #63 review (Site Launch): headless modal drawing — sloped lines >=2 pts in canvas, ends match the fixture, SPCX note, pattern hints
run money_format node tests/test_money_format.js                             # -$153.50 money formatters, including the stock card line
run speed_lazy_panel node tests/test_speed_option2.js                        # lazy BTC panel split (wr35 loader, wr35 panel): eager pill + lazy panel, live-feel/4H/FLIP/CAD/inline
run btc_4h_forming node tests/test_btc_4h_forming.js                     # BTC 4h forming candle + 1M 4H size (23 Dec 2026)
run btc_chart_fixes node tests/test_btc_chart_fixes.js                     # BTC chart fixes: 1H/4H clock alignment, stale-price display, first-open gating + try again, 8s timeouts, line-view day rollover
run btc_price_line node tests/test_btc_price_line.js
run btc_price_line_pw python3 tests/test_btc_price_line_pw.py               # BTC price line Playwright: vertical hover, tag no-jitter, tap/clear, compare hidden, popup/clock USD+CAD, dark/light                       # BTC price line (wr33): linear/log round-trip 1e-9, $0 floor, CAD fmt, tap state, compare/OOB hide
run ta_stage1_dec16_pw python3 tests/test_ta_stage1_dec16_pw.py        # TA Stage 1 (16 Dec 2026): S2-1 RSI popover clip at 800px + trend-support/200W MA on 5Y candles
run desk_review_a_dec17_pw python3 tests/test_desk_review_a_dec17_pw.py  # Dwight Desk review 4-7+9 (17 Dec 2026): R/S labels, MA tags, LIVE-stack, landscape cap, candle cap, header open/close
run desk_review_b_dec17_pw python3 tests/test_desk_review_b_dec17_pw.py  # Dwight Desk review 10-15 (17 Dec 2026)
run tl_candle_indices_gap node tests/test_tl_candle_indices_gap.js  # Dwight tlCandleIndices fix 13/13
runf ta_floor_py python3 tests/test_ta_floor.py                              # skunkworks floor: tools/ta_floor.py reproduces the verified floor numbers + break rule
runf ta_floor_js node tests/test_ta_floor.js                                 # skunkworks floor: panel floorAt/floorBroken (P._floor hook) vs the ta-floor.json fixture
runf ta_ma200_py python3 tests/test_ta_ma200.py                              # skunkworks 200W MA: tools/ta_ma200.py reproduces the verified MA numbers
runf ta_ma200_js node tests/test_ta_ma200.js                                 # skunkworks 200W MA: panel maAt/maWeekKey (P._ma200 hook) vs the ta-ma200.json fixture
run worker node --test worker/test/worker.test.mjs                              # Stage 2: Worker /err report + read routes (fake D1, placeholder secret)
run ps_err node tests/test_ps_err.js                                            # Stage 2: ps-err.js hook, beacon loader, /me/ page, pins
run s2_hero_cosmetic node tests/test_s2_hero_cosmetic.js                     # YTD hero: legend wrap + light grid + tooltip no-clip + fonts.ready redraw (15 Nov 2026 nice-to-haves)
run no_chartjs python3 tests/test_no_chartjs.py                              # Chart.js removed (20 Nov 2026): no refs, vendor files gone, BTC + YTD charts draw with chart.umd blocked
run desk_boll_title python3 tests/test_desk_boll_title.py                     # Desk: Bollinger title follows each symbol's own Weekly/Daily mode (21 Nov 2026)
run oi001_label node tests/test_oi001_label.js                              # OI-001: backup-source BTC label keyed on fallback_sources
run oi001_compare_scope python3 tests/test_oi001_compare_scope.py           # OI-001: Compare #pvChartNote backup label with crafted Coinbase day (scope fix)
runf cmp_daily_py python3 tests/test_cmp_daily.py                             # comparison chart: daily-close generator fixtures + shipped file
run cmp_intraday_js node tests/test_cmp_intraday.js                          # Job 10: 1D intraday comparison — CmpIntraMath pure-block unit tests (trim / align / rebase / stale rule, incl. holiday + early-close freshness)
run cmp_intraday_py python3 tests/test_cmp_intraday.py                       # Job 10: tools/cmp_intraday.py — ET gate, expected session, Yahoo payload filter, document build + validator, CLI (offline fixtures, no network)
runf cmp_js node tests/test_cmp.js                                            # comparison chart: rebase math, ranges, SPCX rule, shipped closes
run ps_ev node tests/test_ps_ev.js                                             # Stage 3: event analytics client (ps-ev.js) — hooks, ?src=, opt-out, dedupe
run share_chart node tests/test_share_chart.js
run share_chart_cmp python3 tests/test_share_chart_cmp.py
run cmp_share node tests/test_cmp_share.js                                  # shareable calculator links (enhancements 4): hash encode/decode
run review_fixes_dec9 node tests/test_review_fixes_dec9.js                  # Dec 9 review fixes: s2 hero dataYear + single point, panel YTD data-year window, 1 Jan calculator, shared grace constant
run pins python3 tests/test_pins.py                                         # INFRA: version pins — one value per file, loader/panel pairs match, files exist (no live pin values changed)
run pins_selftest python3 tests/test_pins_selftest.py                      # INFRA r1 (fix c): the pin check is keyed by full path — synthetic trees prove it
run strc_ledger python3 tests/test_strc_ledger.py                          # STRC dividend fix (Dec 2026): ledger/compare/recap lists match Portfolio's strc_dividends_applied.csv mirror; fails when the ledger lags the mirror
# STRC filing-check verifier (PR #81 on main, 55 checks there; this
# base carries the 38-check version). Wired conditionally so the
# line also lands cleanly on a base without the file.
if [ -f tests/test_strc_filing_check.py ]; then run strc_filing_check python3 tests/test_strc_filing_check.py; else echo "skip strc_filing_check (tests/test_strc_filing_check.py absent on this base)"; fi
run strc_automation python3 tests/test_strc_automation.py
run alert_positive python3 tests/test_alert_positive.py
run book_stats_reconcile python3 tests/test_book_stats_reconcile.py
run berkshire_2027_regime python3 tests/test_berkshire_2027_regime.py
run prices_workflow_steps python3 tests/test_prices_workflow_steps.py
run stage2_step2 node tests/test_stage2_step2.js
run stage2_step3 node tests/test_stage2_step3.js
run stage2_step4 node tests/test_stage2_step4.js
run daily_bollinger node tests/test_daily_bollinger.js
run floor_pack_js node tests/floor-testpack/test_floor_pack.js --repo .
run year_rollover python3 tests/test_year_rollover.py                    # Future-proofing (§4/§10): the first 2027 session rolls the pack's tile-YTD base in the real nightly order (synthetic bars, no network)
run clock_worker_memo node tests/test_clock_worker_memo.js                  # INFRA r1 (item 3 + fix b): /clock/ shared Worker fetch — one fetch per cycle, failures never cached
run clock_bundle_dec19 python3 tests/test_clock_bundle_dec19.py          # Clock bundle 19 Dec: one shared poll, in-flight guard, mempool stagger, hash defer/range-wins, last-good paint
run live_scan_fixes_dec20 python3 tests/test_live_scan_fixes_dec20.py          # 20 Dec live scan: unmasked overlays, stale cached BTC gate, -0.00%, source title
run orphan_anomaly python3 tests/test_anomaly.py                            # INFRA: orphan suites run_all.sh used to omit (Python supercharge slices + misc)
run orphan_backtest python3 tests/test_backtest.py
runfx orphan_bars_float_labels python3 tests/test_bars_float_labels.py   # XFAIL: needs the author's ps-bars-float/ps-bars-before checkouts + a phone-width screener load
runfx orphan_clock_cad_fallback python3 tests/test_clock_cad_fallback.py
run orphan_history_stale_fallback python3 tests/test_history_stale_fallback.py
run orphan_indicator_weekly_ohlc python3 tests/test_indicator_weekly_ohlc.py
run orphan_live_fallback python3 tests/test_live_fallback.py
run orphan_monthend python3 tests/test_monthend.py
run orphan_pulse_note python3 tests/test_pulse_note.py
run orphan_stats python3 tests/test_stats.py
run orphan_stats_display node tests/test_stats_display.js tests/fixtures/stats-2026-11-29.json
run orphan_stall_alert python3 tests/test_stall_alert.py
run freshness_watchdog python3 tests/test_freshness_watchdog.py   # Freshness watchdog (19 Dec): stale rules, capped re-dispatch, alert only if self-heal fails (offline)
run weekend_btc_refresh python3 tests/test_weekend_btc_refresh.py   # Weekend BTC refresh (Dec 2026): Sat+Sun morning btc-daily + TA lines, zero-volume guard, stall-check no false alarm
run orphan_validate python3 tests/test_validate.py
TD=${TG_PATCHES:-$REPO/../fix-proposals/tiingo}; ls "$TD"/00[0-9][0-9]-*.patch >/dev/null 2>&1 && echo "TG unit ID tg-$(cat "$TD"/00[0-9][0-9]-*.patch | sha256sum | cut -c1-12)"
if [ -n "${PS_LIVE:-}" ]; then run test_freeze_liveURL python3 tests/test_freeze.py --history https://raw.githubusercontent.com/Schadhaxx/paperstreetbtc/data/history.json; else echo "skip test_freeze_liveURL (needs the network; set PS_LIVE=1)"; fi   # F8: against the live data-branch URL (read-only)
run et_expiry_guard_2028-11-15 bash -c 'if ET_TEST_NOW=2028-11-15 node tests/test_et.js; then echo "guard did NOT fire"; exit 1; else echo "guard fired as expected"; fi'   # F9 (moved with the 2028 list extension)
# recap: exactly what the nightly job does: regenerate in a staging copy, then test (strict 1e-6 embedded closes)
[ -z "$(git -C "$REPO" status --porcelain --untracked-files=no)" ] || echo "   WARNING: uncommitted changes are NOT in the stage (staged = HEAD)"
dfcheck stage
echo '["2026-10-22"]' > "$WORK/btc-heal-once.json"   # R-s: the one-time heal list shipped on the data branch (dates only)
run recap_gen bash -c "cd '$WORK/stage' && python3 tools/btc_daily.py assets/data/btc-daily.json '$WORK/history.json' --heal-list '$WORK/btc-heal-once.json' || true; python3 tools/recap_gen.py --history '$WORK/history.json' --repo ."
run test_recap bash -c "cd '$WORK/stage' && python3 tests/test_recap.py --history '$WORK/history.json' --repo ."
run recap_chart node tests/test_recap_chart.js                              # monthly recap chart (enhancements 5): series slice, draw, shipped pages
run bk_cutover_polish python3 tests/test_bk_cutover_polish.py
# v7 (GB v6-2): own server only, PID alive, and /assets/js/et.js must match the staged file.
# Port (Desk review, 17 Dec 2026): an explicit $PORT is used exactly
# (busy = refuse, so parallel reviewers never steal each other's
# port); otherwise the first free port in 8781-8784. No random port.
PORT=$(python3 - "$PORT" "${PORT_EXPLICIT:-}" <<'PY'
import socket, sys
def free(p):
    s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 0)
    try: s.bind(('127.0.0.1', p)); return True
    except OSError: return False
    finally: s.close()
p, explicit = int(sys.argv[1]), bool(sys.argv[2])
if explicit:
    if not free(p):
        sys.stderr.write("REFUSING: explicit PORT %d is busy\n" % p); sys.exit(2)
    print(p)
else:
    for cand in range(8781, 8785):
        if free(cand): print(cand); break
    else:
        sys.stderr.write("REFUSING: no free port in 8781-8784\n"); sys.exit(2)
PY
) || exit 2
export PORT
( cd "$WORK/stage" && exec python3 -m http.server "$PORT" --bind 127.0.0.1 > "$WORK/server.log" 2>&1 ) & SRV=$!
ok=0; for i in $(seq 1 40); do
  sleep 0.25; kill -0 $SRV 2>/dev/null || break
  if curl -fsS "http://127.0.0.1:$PORT/assets/js/et.js" -o "$WORK/et.served" 2>/dev/null && cmp -s "$WORK/et.served" "$WORK/stage/assets/js/et.js"; then ok=1; break; fi
done
if [ $ok -ne 1 ] || ! kill -0 $SRV 2>/dev/null; then echo "FATAL: local server on port $PORT is not ours or not serving the staged build (pid $SRV); no page tests run"; cat "$WORK/server.log"; kill $SRV 2>/dev/null; exit 2; fi
echo "server: pid $SRV on 127.0.0.1:$PORT, et.js matches staged build"
run datatest_strict env DT_HISTORY="$WORK/history.json" DT_PRICES="$REPO/tests/fixtures/prices-2026-11-29.json" python3 "$WORK/stage/tools/datatest.py" "http://127.0.0.1:$PORT"
run headless env PS_PRICES_FIXTURE="$REPO/tests/fixtures/prices-2026-11-29.json" PS_HISTORY_FIXTURE="$WORK/history.json" python3 tests/headless_matrix.py "http://127.0.0.1:$PORT" "$WORK/shots"
run ta_indicators node tests/test_ta_indicators.js  # TA Stage 2: SMA/EMA/Bollinger/RSI reference values
run ta_ma_bands_donchian node tests/test_ta_ma_bands_donchian.js
run ta_trendlines node tests/test_ta_trendlines.js  # TA Stage 4: trendline validate/stale/map/sloped/filter/label (pure functions)
run ta_pack_cases node tests/test_ta_pack_cases.js  # TA Stage 4: Grok Bot test pack's 16 cases + anchor-missing (17) against tlSelectLines (fixtures are repo copies of the pack's)
run review_fixes_dec9_headless python3 tests/test_review_fixes_dec9_headless.py "http://127.0.0.1:$PORT" "$WORK/shots"   # Dec 9 review fixes: mocked 1-5 Jan 2027 (hero/S6/calculator year agree, single-point chart), no dangling card "·" at 360/390
run ta_gating node tests/test_ta_gating.js  # TA drawing fixes Stage 1 + Jobs 1-3: per-view toggle gating (pure functions; trendlines ungated by Job 1, Bollinger + SMA/EMA 200 ungated by Job 2, RSI ungated by Job 3)
run ta_job1 python3 tests/test_ta_job1.py "http://127.0.0.1:$PORT" "$WORK/shots"  # TA drawing fixes Job 1: Line-view trendlines 1D/1W — y-range expands to include drawn lines, toggle ungreyed, candles unchanged
run ta_job2 python3 tests/test_ta_job2.py "http://127.0.0.1:$PORT" "$WORK/shots"  # TA drawing fixes Job 2: indicator windows — pre-warm + retry, Bollinger + SMA/EMA 200 valid from index 0, toggles ungreyed, retry heals a failed fetch
run ta_job3 python3 tests/test_ta_job3.py "http://127.0.0.1:$PORT" "$WORK/shots"  # TA drawing fixes Job 3: RSI strip rebuild — scale, shaded 30/70 bands, live header value, taller strip, toggle ungreyed everywhere
run ta_job4 python3 tests/test_ta_job4.py "http://127.0.0.1:$PORT" "$WORK/shots"  # TA drawing fixes Job 4: label drift — trendline labels anchored to the level's own USD price, identical across FX rates
run ta_job5 python3 tests/test_ta_job5.py "http://127.0.0.1:$PORT" "$WORK/shots"  # TA drawing fixes Job 5: panel state bugs — no SMA 50 auto-select, chips show on only with the group on, Clear all empties maSet, chart type survives range switches, fallbacks reset the type to Line
run ta_job6 python3 tests/test_ta_job6.py "http://127.0.0.1:$PORT" "$WORK/shots"  # TA drawing fixes Job 6: comparison note + badge — the note reads outside the panel when a comparison hides TA; the badge counts the overlays actually drawing (comparison on -> 0, gated MAs and lineless trendlines excluded)
run ta_job8 python3 tests/test_ta_job8.py "http://127.0.0.1:$PORT" "$WORK/shots"  # TA drawing fixes Job 8: unscanned items — 1W range scanned (Line + 4H + daily candles all draw), SMA 200 on 6M decided (reads right on Line + weekly, stays ungated), SMA/EMA 200 gated on monthly candles (only ~195 months of BTC history exist, so they can never compute there)
run ta_job9 python3 tests/test_ta_job9.py "http://127.0.0.1:$PORT" "$WORK/shots"  # TA drawing fixes Job 9: candle additions — 3M/6M/YTD gain Daily (default daily), 5Y gains Weekly/Monthly, 10Y gains Monthly/Yearly (both default daily); yearly aggregation is new; Bollinger + all MAs gated on yearly (only 17 yearly closes exist)
run ta_job10 python3 tests/test_ta_job10.py "http://127.0.0.1:$PORT" "$WORK/shots"  # TA drawing fixes Job 10: 1D comparison pipeline — BTC-only 1D Line unchanged, compare toggles draw the rebased session lines, candles force toggles off (state preserved), Saturday shows the last session, Monday after the open falls back to BTC-only
run ta_job11 python3 tests/test_ta_job11.py "http://127.0.0.1:$PORT" "$WORK/shots"  # TA drawing fixes Job 11: Candles reachable on Max (Daily/Weekly/Monthly/Yearly, default Daily, extended fetch back to 2010-08-18); 1W Candles -> 1D type carry verified (scan #2 case, fixed by Job 5)
run ta_job12 python3 tests/test_ta_job12.py "http://127.0.0.1:$PORT" "$WORK/shots"  # TA drawing fixes Job 12: scan #2 axis/comparison/labelling leftovers — auto-log on extreme compare spans (10Y/Max), half-tick headroom on Line views (YTD MSTR low, 1D peak), 5Y year-label dedupe, SMA 20/50 + EMA 50 ungated on 1W, axis widens for drawn overlays (1W BB poke, 1W daily 200s)
run ta_stage1 python3 tests/test_ta_stage1.py "http://127.0.0.1:$PORT" "$WORK/shots"  # TA Stage 1: chart-type pill + menu, TA pill/panel, RSI strip, overlap 0
run ta_stage2 python3 tests/test_ta_stage2.py "http://127.0.0.1:$PORT" "$WORK/shots"  # TA Stage 2: browser indicators, warm-up, RSI strip, tooltip, perf, pixel-diff
run ta_stage4 python3 tests/test_ta_stage4.py "http://127.0.0.1:$PORT" "$WORK/shots"  # TA Stage 4: trendlines drawn from ta-lines.json, 8 display rules, stale/missing/invalid, pixel checks
run ta_rotate python3 tests/test_rotate_hint.py "http://127.0.0.1:$PORT" "$WORK/shots"  # TA rotate hint: portrait pill bottom-left of the clock chart, tap enters fs chart + prompt, landscape hides, overlap 0
run clock_pinch_fs python3 tests/test_clock_pinch_fs.py "http://127.0.0.1:$PORT" "$WORK/shots"  # iPad 820x1180 touch: pill-drag full-screen re-entry on pointerup (+ pointercancel grace), deliberate exits not fought; pinch-to-zoom (min 5 pts, pill re-click reset) when the panel has zoom
run ytd_chart_scroll python3 tests/test_ytd_chart_scroll.py "http://127.0.0.1:$PORT"  # YTD chart must not trap phone/iPad scroll (Speed Option 2 rollback)
run share_escape node tests/test_share_escape.js
run prefetch node tests/test_prefetch.js  # next-page prefetch guard rails (allowlist, no video page, save-data/slow gates) + asset budget pass/breach
run asset_budget python3 tools/asset_budget.py  # image/font/page-weight budgets (Dec 19 optimisation stays won)
runf orphan_clock_light_mode env PS_SHOTS="$WORK/shots" python3 tests/test_clock_light_mode.py  # INFRA: orphan browser suites (self-contained servers)
runx orphan_grok_live_feel_fixes env PS_SHOTS="$WORK/shots" python3 tests/test_grok_live_feel_fixes.py
runfx orphan_grok_missing_checks python3 tests/test_grok_missing_checks.py
kill $SRV 2>/dev/null; wait $SRV 2>/dev/null || true; SRV=""
dfcheck end
echo; echo "=== SUMMARY (logs + screenshots in $WORK; removed on exit unless KEEP_WORK=1)"; for k in $(printf '%s\n' "${!RES[@]}" | sort); do printf '  %-28s %-5s %4ss\n' "$k" "${RES[$k]}" "${SECS[$k]:-0}"; done; echo "TIMING total $((SECONDS-T_ALL))s wall; slowest 5:"; for k in "${!SECS[@]}"; do echo "${SECS[$k]} $k"; done | sort -rn | head -5 | sed 's/^/  /'
grep -h "^WARN\|WARNINGS" "$WORK"/datatest_strict.log 2>/dev/null | head -5 || true
echo "RUN-ALL: $FAILS suite(s) failed"; exit $((FAILS>0))
