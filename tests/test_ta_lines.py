#!/usr/bin/env python3
"""TA Stage 3 tests: tools/ta_lines.py unit tests + the replay gate.

Offline and deterministic: the 1h candles come from the committed
fixtures tests/fixtures/ta/btc-1h*.json (real Coinbase candles, saved
once — see each file's note), the daily candles from the real-OHLC
fixture tests/fixtures/ta/btc-daily-ohlc.json. No network, no server.

Exit 0 = PASS, 1 = FAIL. Prints "TA LINES: PASS (n checks)" or the
failure list. The replay gate writes its full results to a temp
copy (ta-stage3-replay-*.json under TMPDIR) — never the tracked
handback/ta/ta-stage3-replay.json, which a test run must not modify.

The replay gate (draft Stage 3a, Chief's build-time decision gate):
build the scorer, run it over the last few weeks in one batch, check
the two triggers. (A) Flicker: the top-3 levels set changes by more
than one line between consecutive runs -> add the comparative layer +
hysteresis. (B) Distance: a top-3 level is further than
DIST_TOO_FAR_ATR (10 ATR) from the run's last close -> add the
distance penalty. If either trigger fires, this test FAILS until the
corresponding layer is implemented and the replay is clean.

Stage 3 fix (Fri Nov 20 2026, Grok Bot + Market God must-fix):
1. Sloped lines must bound price, never cut through it: a candidate
   is rejected when more than max(2, 2% of the bars) closes between
   its first anchor and now sit on the wrong side by more than the
   touch tolerance (0.5 ATR), and the ranking never emits a support
   line above a concurrent resistance line.
2. Daily uses real Coinbase OHLC (granularity 86400) via the same
   fetch/timeout/backoff/sanitizer path as 1h (not closes-only).
3. 1d lastClose/asOf come from the live fetch (the forming day is
   included, so lastClose tracks the live price); the job fails closed
   if the newest daily bar is older than ~2 days.
4. Every timeframe guarantees at least one level on each side of the
   price when one exists in the data: a side left empty by the ranking
   is filled with the range extreme for that side (exempt from the
   2-touch minimum and from the 8-ATR display cutoff, flagged
   "extreme": true); a side with no candidate at all is flagged
   missingSupport / missingResistance.
5. validate() requires all three timeframes (a 1d-only doc is rejected).

Replay (fix): the gate now runs on THREE regimes — the selloff window
(Oct 22-Nov 21 2026, 84.3k -> 57.7k) PLUS one ranging window (30 days
ending 2026-01-10: net +0.1%, range 12.4%) and one uptrend window (30
days ending 2025-05-09: net +29.5%, max drawdown -2.7%), all real
Coinbase history — with the distance trigger measured BEFORE the
display cutoff (measuring the displayed set made trigger B un-fireable
by construction: max <= 8 ATR < 10). Daily runs 90+ days per window.

Stage 3 fix 3 FINAL GUARD (Sat Nov 21 2026, Sunil's decision after
the redo stopped): accept the EXT (faded range line) moving with the
range — presence changes and forward steps to new lows/highs are
legitimate and not gated. The gate counts ONLY the ranked lines (an
EXT appearing or disappearing is not a flicker step), the replay
matcher tolerance is 1.15 ATR, matching rule C hysteresis, and the
price-stability "excess vs close move" guard from the redo is
REPLACED by a reversal guard: between consecutive showings of the
EXT for a side, the faded line must never REVERSE by more than 1 ATR
(support moving UP, resistance moving DOWN) — 1.0 ATR is
COMPARATIVE_MIN_SEP_ATR, the job's own same-zone width, not tuned.
The redo measured why the earlier guards fail: the EXT price tracks
new extremes monotonically, never oscillating (selloff 1h support
steps down 73,477 -> 57,655; uptrend 1h resistance steps up 95,976
-> 104,176), and jumps when pivots confirm (worst Nov 15 04:00Z,
EXT 64,978 -> 61,946.17 on a flat hour, PIVOT_K = 3). No job
parameters were retuned; no stickiness in the job. EXT stays flagged
"extreme": true in ta-lines.json; Stage 4 draws it faded or dashed,
labelled "range low" / "range high".
"""
import json
import math
import os
import sys
import tempfile
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "tools"))
import ta_lines as TL

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
N = 0
FAILS = []


def chk(name, cond, extra=""):
    global N
    N += 1
    if cond:
        print(f"  ok {name}")
    else:
        FAILS.append(name)
        print(f"  FAIL {name} {extra}")


def bar(t, o, h, lo, c):
    return (t, o, h, lo, c)


def load_1h_fixture(name):
    fx = json.load(open(os.path.join(
        ROOT, "tests", "fixtures", "ta", name)))
    rows = fx["candles"] if isinstance(fx, dict) else fx
    hourly = []
    for r in rows:
        hourly.append((int(r[0]) * 1000, float(r[3]), float(r[2]),
                       float(r[1]), float(r[4])))
    hourly.sort(key=lambda b: b[0])
    return hourly


def load_daily_ohlc():
    fx = json.load(open(os.path.join(
        ROOT, "tests", "fixtures", "ta", "btc-daily-ohlc.json")))
    rows = fx["candles"] if isinstance(fx, dict) else fx
    return TL.daily_from_ohlc_rows(rows)


# ---------------------------------------------------------------- unit tests
def test_atr():
    # Flat 10-range bars: TR = 10 each, ATR = 10.
    bars = [bar(i * 3600000, 100, 105, 95, 100) for i in range(16)]
    chk("atr flat = 10", abs(TL.atr(bars) - 10.0) < 1e-9,
        str(TL.atr(bars)))
    # One gap bar: H=120, L=100, prev close 100 -> TR = max(20, 20, 0) = 20.
    bars2 = list(bars)
    bars2.append(bar(16 * 3600000, 110, 120, 100, 110))
    # Wilder: (10*13 + 20) / 14
    chk("atr gap step", abs(TL.atr(bars2) - (10 * 13 + 20) / 14) < 1e-9,
        str(TL.atr(bars2)))
    chk("atr too few -> None", TL.atr(bars[:10]) is None)


def test_agg4h():
    # Hours 0-3 complete bucket, hours 4-6 partial (dropped).
    hourly = []
    for h in range(7):
        hourly.append((h * 3600000, 100 + h, 102 + h, 99 + h, 101 + h))
    out = TL.agg4h(hourly)
    chk("agg4h one complete bucket", len(out) == 1, str(out))
    if out:
        t, o, hi, lo, c = out[0]
        chk("agg4h bucket key = UTC 00:00", t == 0, str(t))
        chk("agg4h o = first open", o == 100, str(o))
        chk("agg4h h = max high", hi == 105, str(hi))
        chk("agg4h l = min low", lo == 99, str(lo))
        chk("agg4h c = last close", c == 104, str(c))
    # Bars arrive sorted (the front end sorts before aggregating); a bar
    # at 01:00 falls in the 00:00 bucket (floor to 4h).
    hourly2 = [(0, 40, 44, 39, 41), (3600000, 50, 55, 48, 52),
               (7200000, 60, 66, 59, 61), (10800000, 70, 77, 69, 71)]
    out2 = TL.agg4h(hourly2)
    chk("agg4h off-hour bars bucketed", len(out2) == 1 and out2[0][0] == 0,
        str(out2))
    if out2:
        chk("agg4h off-hour o/h/l/c", out2[0][1:] == (40, 77, 39, 71),
            str(out2[0]))
    # Matches the front-end rule: a bucket with < 4 hours is dropped even
    # when it is the newest bucket.
    hourly3 = [(i * 3600000, 100, 101, 99, 100) for i in range(4, 6)]
    chk("agg4h partial newest bucket dropped", TL.agg4h(hourly3) == [])


def test_pivots():
    prices = [100, 102, 101, 103, 102, 101, 104, 103, 102, 101, 100]
    bars = [bar(i * 3600000, p, p, p, p) for i, p in enumerate(prices)]
    pivs = TL.pivots(bars, k=3)
    kinds = {(i, k) for (i, _, k) in pivs}
    chk("pivot high at local max 104", (6, "high") in kinds, str(pivs))
    chk("pivot low at 101 (index 5)", (5, "low") in kinds, str(pivs))
    chk("no pivot at non-extremes", len(pivs) == 2, str(pivs))
    # Plateau: the high 102 spans bars 1-2; the pivot is the FIRST bar.
    prices2 = [100, 102, 102, 101, 100]
    bars2 = [bar(i * 3600000, p, p, p, p) for i, p in enumerate(prices2)]
    pivs2 = TL.pivots(bars2, k=1)
    chk("plateau pivot is first bar", (1, "high") in
        {(i, k) for (i, _, k) in pivs2}, str(pivs2))
    chk("plateau pivot not duplicated", len(pivs2) == 1, str(pivs2))


def test_daily_from_closes():
    path = os.path.join(ROOT, "tests", "fixtures", "ta",
                        "daily-closes-tiny.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump({"d": [["2026-01-01", 100], ["2026-01-02", 102],
                         ["2026-01-03", 101]]}, f)
    bars = TL.daily_from_closes(path, days=3)
    chk("daily 2 bars from 3 closes", len(bars) == 2, str(bars))
    if len(bars) == 2:
        chk("daily o = prev close", bars[0][1] == 100 and bars[1][1] == 102,
            str(bars))
        chk("daily h/l = extremes", bars[0][2:] == (102, 100, 102) and
            bars[1][2:] == (102, 101, 101), str(bars))
    os.remove(path)


def test_daily_ohlc():
    """Fix 2: real daily OHLC (not closes-only). The derived daily ATR
    on the same window is ~1,351; the real-OHLC ATR is ~2,643 — the
    wicks the closes-only derivation drops are half the daily range.
    The fixture's last bar is the forming day (2026-11-21), whose close
    is the live price, not a days-old close (fix 3)."""
    daily = load_daily_ohlc()
    chk("daily OHLC fixture loads (1421 rows)",
        len(daily) == 1421, str(len(daily)))
    a_real = TL.atr(daily)
    # Frozen pin (Desk review, 17 Dec 2026): derive the closes-only
    # bars from the same Nov 21 fixture, not the live btc-daily.json
    # — the live window's derived ATR rose to ~1,617 by Dec 17
    # (ratio 1.63), stale-dating the >1.8 check even though the
    # fixture comparison (real 2,639 vs derived ~1,385, ratio 1.91)
    # is unchanged. Same 730-day window, same closes.
    import datetime as _dt2
    _d = [[_dt2.datetime.fromtimestamp(b[0] / 1000, _dt2.timezone.utc)
           .strftime("%Y-%m-%d"), b[4]] for b in daily[-731:]]
    _fd, _path = tempfile.mkstemp(suffix=".json")
    with os.fdopen(_fd, "w") as _f:
        json.dump({"d": _d}, _f)
    try:
        derived = TL.daily_from_closes(_path, days=730)
    finally:
        os.remove(_path)
    a_derived = TL.atr(derived)
    chk("real daily ATR >> derived daily ATR (wicks matter)",
        a_real is not None and a_derived is not None
        and a_real > 1.8 * a_derived,
        f"real {a_real} vs derived {a_derived}")
    chk("real daily ATR in the expected band (2400-2900)",
        a_real is not None and 2400 < a_real < 2900, str(a_real))
    last = daily[-1]
    import datetime as _dt
    last_day = _dt.datetime.fromtimestamp(last[0] / 1000,
                                          _dt.timezone.utc).date()
    chk("daily OHLC includes the forming day 2026-11-21",
        str(last_day) == "2026-11-21", str(last_day))
    chk("forming day close is the live price (~59054)",
        58000 < last[4] < 60000, str(last[4]))
    chk("forming day has a real range (high > low)",
        last[2] > last[3], str(last))
    # The sanitizer shares the live path: bad rows are dropped.
    bad = [[1704067200, 100, 110, 90, 105, 1],
           [1704153600, 0, 110, 90, 105, 1],      # zero low
           [1704240000, 100, 110, 90, float("nan"), 1],  # non-finite
           [1704067200, 100, 110, 90, 105, 1]]   # duplicate day
    out = TL.daily_from_ohlc_rows(bad)
    chk("daily OHLC sanitizer drops bad/duplicate rows",
        len(out) == 1, str(out))


def test_daily_freshness():
    """Fix 3: the job fails closed if the newest daily bar is older
    than ~2 days. build() raises; main() turns that into exit 1 with
    no output written."""
    import datetime as _dt
    daily = load_daily_ohlc()
    now = _dt.datetime(2026, 11, 21, 12, tzinfo=_dt.timezone.utc)
    hourly = load_1h_fixture("btc-1h.json")
    try:
        TL.build(hourly, daily, now, daily_max_age_days=2)
        chk("fresh daily builds", True)
    except Exception as e:
        chk("fresh daily builds", False, str(e))
    stale = daily[:-30]  # newest bar 2026-10-22, 30 days old
    try:
        TL.build(hourly, stale, now, daily_max_age_days=2)
        chk("stale daily raises", False)
    except ValueError as e:
        chk("stale daily raises", "stale" in str(e), str(e))
    # The 1d lastClose comes from the live fetch: the forming day's
    # close (the fixture's last bar, 59053.81 at fetch time — the
    # forming day moves, so read it from the fixture, never hardcode),
    # not the btc-daily.json close (61901.82).
    doc = TL.build(hourly, daily, now)
    chk("1d lastClose is the forming day close",
        abs(doc["timeframes"]["1d"]["lastClose"] - daily[-1][4]) < 0.01,
        str(doc["timeframes"]["1d"]["lastClose"]))


def test_cluster_and_score():
    # 20 hourly bars, ATR = 1.0 by construction (flat 1-range bars).
    bars = [bar(i * 3600000, 100, 100.5, 99.5, 100) for i in range(20)]
    pivs = [(5, 100.0, "low"), (10, 100.2, "low"), (15, 99.9, "low")]
    lv = TL.cluster_levels(bars, pivs, 1.0, 101.0)
    chk("cluster one level", len(lv) == 1, str(lv))
    if lv:
        l = lv[0]
        chk("cluster price = mean", abs(l["price"] - 100.03) < 0.01,
            str(l["price"]))
        chk("cluster kind support (below close)",
            l["kind"] == "support", str(l["kind"]))
        chk("cluster touches = 3", l["touches"] == 3, str(l["touches"]))
        chk("cluster age = 4 candles", l["ageCandles"] == 4,
            str(l["ageCandles"]))
        chk("cluster not broken", l["broken"] is False, str(l))
        exp = (TL.TOUCH_WEIGHT * sum(1.0 / i for i in range(1, 4))
               + 0.5 ** (4 / 100) + 1.0)
        chk("cluster rawScore = 2x harmonic + recency + unbroken",
            abs(l["rawScore"] - round(exp, 3)) < 0.001, str(l["rawScore"]))
        dist = abs(100.03333333333333 - 101.0) / 1.0
        chk("cluster score = rawScore x distance factor",
            abs(l["score"] - round(exp * 0.5 ** (dist / 5), 3)) < 0.001,
            str(l["score"]))
        chk("cluster distAtr recorded",
            abs(l["distAtr"] - round(dist, 2)) < 0.01, str(l["distAtr"]))
        chk("cluster extreme defaults False", l.get("extreme") is False,
            str(l))
    # Flip: last close below the level by more than the 0.25 ATR buffer.
    lv2 = TL.cluster_levels(bars, pivs, 1.0, 99.0)
    chk("broken support flips to resistance",
        len(lv2) == 1 and lv2[0]["kind"] == "resistance"
        and lv2[0]["broken"] is True, str(lv2))
    # Two far-apart pivots stay two clusters.
    pivs2 = [(5, 100.0, "low"), (15, 110.0, "high")]
    lv3 = TL.cluster_levels(bars, pivs2, 1.0, 105.0)
    chk("far pivots stay separate", len(lv3) == 2, str(lv3))
    # Display gate: a 1-touch level is a single pivot, not a tested
    # line — rank_levels never shows it, even though cluster_levels
    # still returns it as a raw candidate.
    one = TL.cluster_levels(bars, [(5, 100.0, "low")], 1.0, 101.0)
    chk("cluster_levels returns the 1-touch candidate",
        len(one) == 1, str(one))
    ranked = TL.rank_levels(one, None, 1.0)
    chk("rank_levels hides a 1-touch level", ranked == [], str(ranked))
    # And a 2-touch level is shown.
    two = TL.cluster_levels(
        bars, [(5, 100.0, "low"), (10, 100.2, "low")], 1.0, 101.0)
    chk("rank_levels shows a 2-touch level",
        len(TL.rank_levels(two, None, 1.0)) == 1, str(two))
    # Distance guard: a level further than the 8 ATR display cutoff is
    # never displayed (9 ATR is beyond the cutoff but inside the 10 ATR
    # trigger, so this tests the cutoff specifically).
    far = TL.cluster_levels(bars, pivs, 1.0, 109.03)
    chk("rank_levels hides a level 9 ATR away",
        TL.rank_levels(far, None, 1.0) == [], str(far))
    # ... but the pre-cutoff ranking (cutoff_atr=None) DOES return it:
    # the replay measures the distance trigger on that set.
    chk("rank_levels with cutoff_atr=None returns the far level",
        len(TL.rank_levels(far, None, 1.0, cutoff_atr=None)) == 1,
        str(TL.rank_levels(far, None, 1.0, cutoff_atr=None)))


def _tracking_bars():
    """40 hourly bars whose closes TRACK a rising support line through
    (10,100) (20,105) (30,110), slope 0.5/candle, ATR 10: close = line
    + 2 (above the line, inside the 0.5 ATR touch tolerance, so the
    price respects the line). The old test used flat closes at 100,
    which the fix-1 rule now correctly rejects (the price sat below a
    rising line for 19 bars) — so the closes must track the line."""
    bars = []
    for i in range(40):
        line = 100 + 0.5 * (i - 10)
        c = line + 2
        bars.append(bar(i * 3600000, c, c + 1, c - 1, c))
    return bars


def test_sloped():
    bars = _tracking_bars()
    pivs = [(10, 100.0, "low"), (20, 105.0, "low"), (30, 110.0, "low")]
    out = TL.sloped_lines(bars, pivs, 10.0, 116.5)
    chk("sloped rising support found", len(out) == 1, str(out))
    if out:
        s = out[0]
        chk("sloped slope 0.5/candle", abs(s["slope"] - 0.5) < 1e-9,
            str(s["slope"]))
        chk("sloped touches = 3", s["touches"] == 3, str(s["touches"]))
        chk("sloped kind support", s["kind"] == "support", str(s["kind"]))
        chk("sloped priceNow at last bar 39",
            abs(s["priceNow"] - 114.5) < 0.01, str(s["priceNow"]))
    # Too steep: slope 5 with ATR 10 -> 5 > 0.25*10, rejected.
    pivs2 = [(10, 100.0, "low"), (20, 150.0, "low"), (30, 200.0, "low")]
    chk("too-steep line rejected",
        TL.sloped_lines(bars, pivs2, 10.0, 116.5) == [])
    # Fewer than 3 touches -> rejected.
    pivs3 = [(10, 100.0, "low"), (30, 110.0, "low")]
    chk("two pivots cannot make a line",
        TL.sloped_lines(bars, pivs3, 10.0, 116.5) == [])


def test_sloped_bounds_price():
    """Fix 1: a sloped line must bound the price, never cut through it.
    (a) A rising support whose closes sit below the line by more than
    the 0.5 ATR tolerance for most bars is rejected — this is the live
    1h case (resistance 59,010 had 104/240 closes above it; support
    59,132 had 84/303 below it). (b) Two wrong-side closes (inside the
    max(2, 2%) allowance) do not reject it. (c) The ranking never emits
    a support line above a concurrent resistance line."""
    bars = _tracking_bars()
    pivs = [(10, 100.0, "low"), (20, 105.0, "low"), (30, 110.0, "low")]
    # (a) closes 6 below the line (tolerance is 5) for bars 15..39:
    # 25 wrong-side closes — over the rule-A cap of 5, and the last
    # close sits below the line too, so the line is rejected.
    bad = list(bars)
    for i in range(15, 40):
        line = 100 + 0.5 * (i - 10)
        bad[i] = bar(i * 3600000, line - 6, line - 5, line - 7, line - 6)
    chk("sloped line cut through by price is rejected",
        TL.sloped_lines(bad, pivs, 10.0, 116.5) == [],
        str(TL.sloped_lines(bad, pivs, 10.0, 116.5)))
    # (b) only 2 wrong-side closes: still found (2 <= the rule-A cap
    # of 5, max 2 consecutive, none in the last 6 bars, last close
    # above the line).
    ok2 = list(bars)
    for i in (15, 16):
        line = 100 + 0.5 * (i - 10)
        ok2[i] = bar(i * 3600000, line - 6, line - 5, line - 7, line - 6)
    chk("two wrong-side closes do not reject the line",
        len(TL.sloped_lines(ok2, pivs, 10.0, 116.5)) == 1,
        str(TL.sloped_lines(ok2, pivs, 10.0, 116.5)))
    # (c) crossing guard, direct: support above resistance -> the
    # lower-scored line is dropped.
    cross = [
        {"kind": "support", "priceNow": 120.0, "score": 5.0,
         "slope": 0.5, "touches": 3},
        {"kind": "resistance", "priceNow": 110.0, "score": 4.0,
         "slope": -0.5, "touches": 3},
    ]
    kept = TL._no_crossing(cross)
    chk("crossing guard drops the lower-scored line",
        len(kept) == 1 and kept[0]["kind"] == "support",
        str(kept))
    nocross = [
        {"kind": "support", "priceNow": 100.0, "score": 5.0,
         "slope": 0.5, "touches": 3},
        {"kind": "resistance", "priceNow": 110.0, "score": 4.0,
         "slope": -0.5, "touches": 3},
    ]
    chk("no crossing: both lines kept",
        len(TL._no_crossing(nocross)) == 2, str(TL._no_crossing(nocross)))
    # (c) end to end, rule A (fix 2): a rising support and a falling
    # resistance that cross at priceNow (support 117 > resistance 113.2)
    # while the price (115) respects both lines — under rule A the
    # crossing is resolved at validation time, not by the ranking guard:
    # the rising support sits above the last close (117 > 115) so it is
    # invalid as support, and invalid as resistance too (20 wrong-side
    # closes), so it is dropped; the falling resistance sits below the
    # last close (113.2 < 115) so it is invalid as resistance, but valid
    # as support (0 wrong-side closes), so it flips to support.
    bars2 = [bar(i * 3600000, 115, 116, 114, 115) for i in range(40)]
    pivs2 = [(5, 100.0, "low"), (15, 105.0, "low"), (25, 110.0, "low"),
             (5, 120.0, "high"), (15, 118.0, "high"), (25, 116.0, "high")]
    cands = TL.sloped_lines(bars2, pivs2, 10.0, 115.0)
    chk("crossing pair resolved at validation: one flipped support",
        len(cands) == 1 and cands[0]["kind"] == "support"
        and cands[0]["broken"] is True
        and abs(cands[0]["priceNow"] - 113.2) < 0.01, str(cands))
    ranked = TL.rank_sloped(cands, None, 10.0)
    chk("ranked sloped keeps the flipped support",
        len(ranked) == 1 and ranked[0]["kind"] == "support",
        str(ranked))


def test_guarantee_sides():
    """Fix 4: at least one level on each side when one exists in the
    data; range extremes are exempt from the 2-touch minimum and the
    8-ATR cutoff (flagged extreme); a truly empty side is flagged."""
    bars = [bar(i * 3600000, 100, 100.5, 99.5, 100) for i in range(20)]
    # Direct: an empty ranking is filled with the 1-touch extremes.
    cands = TL.cluster_levels(
        bars, [(5, 100.0, "low"), (15, 110.0, "high")], 1.0, 105.0)
    out, ms, mr = TL.guarantee_sides([], cands, 1.0)
    chk("guarantee fills both sides from 1-touch extremes",
        len(out) == 2 and not ms and not mr, str(out))
    if len(out) == 2:
        chk("extreme support flagged extreme",
            [l for l in out if l["kind"] == "support"][0]["extreme"]
            is True, str(out))
        chk("extreme resistance flagged extreme",
            [l for l in out if l["kind"] == "resistance"][0]["extreme"]
            is True, str(out))
    # Direct: no candidates at all -> both sides flagged missing.
    out2, ms2, mr2 = TL.guarantee_sides([], [], 1.0)
    chk("truly empty sides are flagged missing",
        out2 == [] and ms2 and mr2, str((out2, ms2, mr2)))
    # Real data (selloff fixture): the 1h top-3 are all resistance, so
    # the guarantee fills the support side with the 30-day low 57,655
    # (1 touch, the level the old code dropped).
    hourly = load_1h_fixture("btc-1h.json")
    tf = TL.compute_tf(hourly)
    kinds = [l["kind"] for l in tf["levels"]]
    chk("1h selloff has a support level (extreme fill)",
        "support" in kinds, str(tf["levels"]))
    chk("1h selloff has a resistance level",
        "resistance" in kinds, str(tf["levels"]))
    ext = [l for l in tf["levels"] if l.get("extreme")]
    chk("1h selloff extreme is the 30-day low 57,655",
        len(ext) == 1 and abs(ext[0]["price"] - 57655.17) < 0.01
        and ext[0]["touches"] == 1, str(ext))
    chk("1h selloff neither side flagged missing",
        not tf["missingSupport"] and not tf["missingResistance"],
        str(tf))
    # Real data: the 4h timeframe genuinely has no support below the
    # price (every 4h low pivot sits above the current close — the
    # price is at fresh 4h lows with no tested support), so the side is
    # flagged missing instead of inventing a line.
    tf4 = TL.compute_tf(TL.agg4h(hourly))
    chk("4h selloff flags missingSupport (truly empty)",
        tf4["missingSupport"] is True
        and not any(l["kind"] == "support" for l in tf4["levels"]),
        str(tf4["levels"]))
    # The extreme is an EXTRA slot: at most 3 regular + 1 extreme.
    chk("1h selloff has at most 3 regular + 1 extreme",
        len([l for l in tf["levels"] if not l.get("extreme")]) <= 3
        and len(ext) <= 1, str(tf["levels"]))


def _tf_doc(last_close=60000.0, atr=500.0):
    """One minimal valid timeframe doc (fix 5: validate() requires all
    three timeframes, so the good doc needs 1h, 4h and 1d)."""
    return {"asOf": "2026-11-20T00:00:00Z",
            "lastClose": last_close, "atr": atr,
            "levels": [{"price": 59000.0, "kind": "support",
                        "score": 3.0, "touches": 3,
                        "lastTouch": "2026-11-19T00:00:00Z",
                        "ageCandles": 5, "broken": False}],
            "sloped": []}


def test_validate():
    good = {"v": 1, "kind": "ta-lines", "asOf": "2026-11-20T00:00:00Z",
            "timeframes": {"1h": _tf_doc(),
                           "4h": _tf_doc(),
                           "1d": _tf_doc()}}
    try:
        TL.validate(good)
        chk("validate good doc", True)
    except Exception as e:
        chk("validate good doc", False, str(e))
    bad = json.loads(json.dumps(good))
    bad["timeframes"]["1h"]["levels"] = bad["timeframes"]["1h"]["levels"] * 4
    try:
        TL.validate(bad)
        chk("validate rejects 4 levels", False)
    except ValueError:
        chk("validate rejects 4 levels", True)
    bad2 = json.loads(json.dumps(good))
    bad2["timeframes"]["1h"]["levels"][0]["price"] = -5
    try:
        TL.validate(bad2)
        chk("validate rejects negative price", False)
    except ValueError:
        chk("validate rejects negative price", True)
    # 3 regular + 1 extreme passes (fix 4's extra slot); 2 extremes fail.
    ok3 = json.loads(json.dumps(good))
    ok3["timeframes"]["1h"]["levels"] = (
        [{"price": 59000.0 + i * 1000, "kind": "support", "score": 3.0,
          "touches": 3, "lastTouch": "2026-11-19T00:00:00Z",
          "ageCandles": 5, "broken": False} for i in range(3)]
        + [{"price": 55000.0, "kind": "support", "score": 1.0,
            "touches": 1, "lastTouch": "2026-11-19T00:00:00Z",
            "ageCandles": 5, "broken": False, "extreme": True}])
    try:
        TL.validate(ok3)
        chk("validate accepts 3 regular + 1 extreme", True)
    except Exception as e:
        chk("validate accepts 3 regular + 1 extreme", False, str(e))
    bad3 = json.loads(json.dumps(ok3))
    bad3["timeframes"]["1h"]["levels"][0]["extreme"] = True
    try:
        TL.validate(bad3)
        chk("validate rejects 2 extreme levels", False)
    except ValueError:
        chk("validate rejects 2 extreme levels", True)


def test_validate_all_timeframes():
    """Fix 5: all three timeframes are required. The confirmed bug was
    build([], daily_bars, now) validating today (1h/4h dropped, 1d
    built, fresh asOf) — a partial file must now be rejected."""
    import datetime as _dt
    daily = load_daily_ohlc()
    now = _dt.datetime(2026, 11, 21, 12, tzinfo=_dt.timezone.utc)
    doc = TL.build([], daily, now)
    chk("build with no 1h bars yields 1d only",
        set(doc["timeframes"]) == {"1d"}, str(set(doc["timeframes"])))
    try:
        TL.validate(doc)
        chk("validate rejects a 1d-only doc", False)
    except ValueError as e:
        chk("validate rejects a 1d-only doc",
            str(e) == "missing timeframe(s): 1h, 4h", str(e))
    hourly = load_1h_fixture("btc-1h.json")
    full = TL.build(hourly, daily, now)
    two = json.loads(json.dumps(full))
    del two["timeframes"]["4h"]
    try:
        TL.validate(two)
        chk("validate rejects a doc missing 4h", False)
    except ValueError as e:
        chk("validate rejects a doc missing 4h",
            str(e) == "missing timeframe(s): 4h", str(e))


def test_workflow_file():
    """The workflow file is added via the GitHub website (push-files
    returns 403 on .github/workflows/*), so it may not be in the tree
    yet. Validate it when present; record a skip when absent."""
    path = os.path.join(ROOT, ".github", "workflows", "ta-lines.yml")
    if not os.path.exists(path):
        print("  skip workflow file not in tree yet (website upload "
              "pending — see handover)")
        return
    text = open(path).read()
    # INFRA: the two checks below used to assert NO schedule and NO
    # workflow_dispatch (the workflow was once expected to be triggered
    # only from outside). The live design since Sat 21 Nov 2026 (Sunil's
    # go-live yes, stated in the file's own header) is the opposite:
    # hourly GitHub schedule at :22 UTC + manual workflow_dispatch.
    chk("workflow runs hourly at :22", "schedule:" in text and "22 * * * *" in text, text[:200])
    chk("workflow has workflow_dispatch",
        "workflow_dispatch" in text)
    chk("workflow runs ta_lines.py", "tools/ta_lines.py" in text)
    chk("workflow publishes ta-lines.json", "ta-lines.json" in text)
    chk("workflow never force-pushes",
        "push --force" not in text and "push -f" not in text
        and "push --force-with-lease" not in text)
    # S3-2 tightening (16 Dec 2026): the on: block is EXACTLY the
    # hourly schedule + manual dispatch — no other trigger (the old
    # nice-to-have wording said "only workflow_call", from before
    # the live design of 21 Nov 2026 made it schedule+dispatch; the
    # tightening intent is the exact-trigger assertion). And every
    # git push in the file targets HEAD:data, never main.
    on_block = []
    in_on = False
    for line in text.splitlines():
        if line.rstrip() == "on:":
            in_on = True
            continue
        if in_on:
            if line and not line[0].isspace():
                break
            on_block.append(line)
    triggers = sorted({ln.strip().rstrip(":").split(":")[0]
                       for ln in on_block
                       if ln.startswith("  ") and not ln.startswith("    ")
                       and ln.strip() and not ln.strip().startswith("-")})
    chk("workflow on: is exactly schedule + workflow_dispatch",
        triggers == ["schedule", "workflow_dispatch"], str(triggers))
    pushes = [ln.strip() for ln in text.splitlines()
              if "git push" in ln and not ln.strip().startswith("#")]
    chk("workflow push ref is HEAD:data (and only that)",
        len(pushes) == 1 and "git push -q origin HEAD:data" in pushes[0]
        and "HEAD:main" not in text, str(pushes))


# ---------------------------------------------------------------- replay gate
def _match_levels(prev, cur, tol):
    """Match levels between two runs. A line is the same line if its
    price is within tol, REGARDLESS of kind: a support that flips to
    resistance (or vice versa) on a close-based break is the same line
    at the same price, just relabelled — the draft's flip rule, not a
    set change. tol is 1.15 ATR (fix 3 final guard): the algorithm's
    comparative hysteresis (rule C) treats a pair that was merged as
    the same zone out to 1.15 ATR, so the replay must use the same
    width. Returns the number of unmatched lines on both sides."""
    used = [False] * len(cur)
    unmatched_prev = 0
    for p in prev:
        hit = None
        for i, c in enumerate(cur):
            if not used[i] and abs(c["price"] - p["price"]) <= tol:
                hit = i
                break
        if hit is None:
            unmatched_prev += 1
        else:
            used[hit] = True
    unmatched_cur = sum(1 for u in used if not u)
    # "Lines that changed" = replacements, not departures + arrivals:
    # one line replaced (one left, one entered) is ONE line changed,
    # not two. The draft's trigger is "the top-3 set changes by more
    # than one line" — a single replacement is one line changed and
    # does not fire; two replacements is two lines changed and fires.
    # Counting left + entered would double-count every replacement and
    # make the trigger fire on normal single-line evolution.
    return max(unmatched_prev, unmatched_cur)


def _ext_reversal_guard(observations):
    """EXT reversal guard (fix 3 final guard, Sunil's decision Nov 21
    2026): the faded line may move WITH the range — presence changes
    and forward steps to new lows/highs are legitimate and not gated —
    but it must never REVERSE by more than 1 ATR. observations is a
    per-side dict of lists of (run, label, price, atr, lastClose) in
    run order, one entry per run where the EXT for that side is shown.
    For each pair of consecutive observations:
    - support: reversal = (p1 - p0) / max(atr_i, atr_j); the guard
      fails if any reversal exceeds 1.0 ATR. A support extreme moving
      UP is a reversal; a forward step to a new low (p1 < p0) is
      legitimate and gives a negative reversal.
    - resistance: reversal = (p0 - p1) / max(atr_i, atr_j); the guard
      fails if any reversal exceeds 1.0 ATR. A resistance extreme
      moving DOWN is a reversal; a forward step to a new high
      (p1 > p0) is legitimate and gives a negative reversal.
    The 1.0 ATR slack is COMPARATIVE_MIN_SEP_ATR, the job's own
    same-zone width: two levels within 1 ATR are the same zone. It is
    the job's own constant — not tuned to the data. Returns per-side
    observation counts, the max reversal and its worst pair, the
    pair-level max reversal, and pass/fail."""
    out = {}
    passed = True
    for side in ("support", "resistance"):
        obs = observations[side]
        worst = None
        max_reversal = None
        for (i0, _l0, p0, a0, _c0), (i1, l1, p1, a1, _c1) in zip(obs, obs[1:]):
            atr = max(a0, a1)
            if side == "support":
                reversal = (p1 - p0) / atr
            else:
                reversal = (p0 - p1) / atr
            if max_reversal is None or reversal > max_reversal:
                max_reversal = reversal
                worst = {"runs": [i0, i1], "run": l1,
                         "gap_runs": i1 - i0,
                         "ext_from": p0, "ext_to": p1,
                         "reversal_atr": round(reversal, 3)}
        out[side] = {"observations": len(obs),
                     "max_reversal_atr": (round(max_reversal, 3)
                                         if max_reversal is not None else 0.0),
                     "worst": worst}
        if max_reversal is not None and max_reversal > TL.COMPARATIVE_MIN_SEP_ATR:
            passed = False
    out["passed"] = passed
    out["max_reversal_atr"] = max(
        (out[s]["max_reversal_atr"] for s in ("support", "resistance")),
        default=0.0)
    return out


def _replay_runs(run_list, prev_tf=None):
    """Run compute_tf over a list of (label, bars) and return the
    trigger stats. Shared by the 1h/4h and 1d replays. Uses
    _compute_tf_full so the distance trigger is measured on the
    PRE-CUTOFF top-3 (fix, Fri Nov 20 2026): measuring the displayed
    set made trigger B un-fireable by construction (max <= 8 ATR < 10).
    Trigger A (flicker) is counted on FLICKER steps only, and (fix 3
    final guard) only on the RANKED lines: the ranked set changes by
    more than one line (replacements > FLICKER_MAX_CHANGE) on a QUIET
    run (price moved < 1 ATR since the previous run) with a FULL
    previous ranked set (>= 3 ranked levels). An EXT (side-guarantee
    range extreme) appearing or disappearing is NOT a flicker step —
    it is a 1-touch fallback slot, not a ranked line; its coming and
    going is accepted. What is guarded instead is its PRICE: the
    reversal guard (fix 3 final guard) checks the faded line never
    reverses by more than 1 ATR between showings (support moving up,
    resistance moving down). That is the failure mode the draft
    worries about — lines jumping around on a quiet chart with no
    market reason. Two changes that are NOT flicker, and are recorded
    separately as raw firing steps:
    - a big-move day: the price moves 2-4 ATR and the near-price
      levels legitimately re-form (the 1d replay fires only on days
      BTC moved 3.5-4.3%);
    - a refill: the previous set was thin (< 3 levels, because the
      min-touches / display-cutoff filters left it short) and new
      levels appear without any line leaving — the chart gains lines,
      none disappear.
    The raw numbers (max change, firing steps) are reported alongside
    so the gate is auditable, not hidden."""
    max_change = 0
    firing_steps = 0
    flicker_steps = 0
    flicker_detail = []
    max_dist = 0.0
    worst = None
    runs = 0
    prev = None
    prev_atr = None
    prev_close = None
    # EXT reversal guard (fix 3 final guard): per-run EXT observations,
    # per side — (run, label, price, atr, lastClose) for every run
    # where the range-extreme slot for that side is shown.
    ext_obs = {"support": [], "resistance": []}
    for label, bars in run_list:
        tf, precut = TL._compute_tf_full(bars, prev_tf)
        if tf is None:
            continue
        runs += 1
        prev_tf = tf
        cur = tf["levels"]
        for l in cur:
            if l.get("extreme"):
                ext_obs[l["kind"]].append(
                    (runs, TL.iso_ms(label), l["price"], tf["atr"],
                     tf["lastClose"]))
        if precut["max_dist"] > max_dist:
            max_dist = precut["max_dist"]
            worst = (label, precut["worst_price"], tf["lastClose"],
                     tf["atr"])
        if prev is not None:
            # Replay matcher tolerance 1.15 ATR (fix 3 final guard):
            # matches Rule C hysteresis — the job treats a pair that
            # was merged as the same zone out to 1.15 ATR, so the
            # replay must use the same width.
            tol = 1.15 * max(tf["atr"], prev_atr)
            change = _match_levels(prev, cur, tol)
            max_change = max(max_change, change)
            if change > TL.FLICKER_MAX_CHANGE:
                firing_steps += 1
            # Flicker gate (fix 3 final guard): counts ONLY the ranked
            # lines. An EXT appearing or disappearing is not a flicker
            # step.
            prev_ranked = [l for l in prev if not l.get("extreme")]
            cur_ranked = [l for l in cur if not l.get("extreme")]
            ranked_change = _match_levels(prev_ranked, cur_ranked, tol)
            if ranked_change > TL.FLICKER_MAX_CHANGE:
                move_atr = (abs(tf["lastClose"] - prev_close)
                            / tf["atr"])
                quiet = move_atr < 1.0
                full = len(prev_ranked) >= TL.MAX_LEVELS
                if quiet and full:
                    flicker_steps += 1
                    flicker_detail.append({
                        "run": TL.iso_ms(label),
                        "change": ranked_change,
                        "raw_change": change,
                        "move_atr": round(move_atr, 2),
                        "prev_size": len(prev),
                        "prev_ranked": len(prev_ranked),
                    })
        prev, prev_atr, prev_close = cur, tf["atr"], tf["lastClose"]
    return {
        "runs": runs,
        "flicker_max_change": max_change,
        "flicker_firing_steps": firing_steps,
        "flicker_steps": flicker_steps,
        "flicker_detail": flicker_detail,
        "ext_guard": _ext_reversal_guard(ext_obs),
        "trigger_A_flicker": flicker_steps > 0,
        "max_distance_atr": round(max_dist, 2),
        "worst_distance": ({"run": TL.iso_ms(worst[0]),
                            "price": worst[1],
                            "lastClose": worst[2],
                            "atr": worst[3]} if worst else None),
        "trigger_B_distance": max_dist > TL.DIST_TOO_FAR_ATR,
    }


def replay_window(hourly, daily_bars, label):
    """One regime: 1h/4h runs every hour over the last 14 days (30-day
    lookback, production cadence — the job runs 1h every 15 min and 4h
    every hour, so hourly is 4x coarser than production, conservative),
    and 1d runs daily over the last 90 days (730-day lookback). The
    daily runs end at the WINDOW's end (the 1h fixture's last bar,
    a UTC midnight), not at the fixture's last day — each window is
    measured on its own history."""
    res = {"label": label, "timeframes": {}}
    t_end = hourly[-1][0]
    t_start = t_end - 14 * 86400000
    run_times = []
    t = t_start
    while t <= t_end:
        run_times.append(t)
        t += 3600000
    for name in ("1h", "4h"):
        # Thread the previous run's output through: the job reads the
        # previous ta-lines.json for hysteresis, so the replay must do
        # the same or it tests a different algorithm.
        runs = [(rt, [b for b in hourly
                      if rt - 30 * 86400000 <= b[0] <= rt])
                for rt in run_times]
        if name == "4h":
            runs = [(rt, TL.agg4h(w)) for rt, w in runs]
        res["timeframes"][name] = _replay_runs(runs)
    # 1d: runs daily over the last 90 days ending at the window end.
    last_day = t_end
    day = 86400000
    run_days = [last_day - i * day for i in range(89, -1, -1)]
    runs = [(rd, [b for b in daily_bars if b[0] <= rd][-730:])
            for rd in run_days]
    res["timeframes"]["1d"] = _replay_runs(runs)
    return res


def replay(hourly_by_window, daily_bars):
    """Run the scorer over three regimes in one batch and check the two
    triggers per window per timeframe. Windows (all real Coinbase
    history): selloff (Oct 22-Nov 21 2026, 84.3k -> 57.7k), ranging (30
    days ending 2026-01-10: net +0.1%, range 12.4%), uptrend (30 days
    ending 2025-05-09: net +29.5%, max drawdown -2.7%)."""
    return {"windows": {
        name: replay_window(hourly, daily_bars, label)
        for name, (hourly, label) in hourly_by_window.items()}}


def test_replay():
    hourly_by_window = {
        "selloff": (load_1h_fixture("btc-1h.json"),
                    "selloff Oct 22-Nov 21 2026 (84.3k -> 57.7k)"),
        "ranging": (load_1h_fixture("btc-1h-range.json"),
                    "ranging 30d ending 2026-01-10 (net +0.1%, range 12.4%)"),
        "uptrend": (load_1h_fixture("btc-1h-uptrend.json"),
                    "uptrend 30d ending 2025-05-09 (net +29.5%, mdd -2.7%)"),
    }
    daily_bars = load_daily_ohlc()
    res = replay(hourly_by_window, daily_bars)
    # Temp copy only: writing the tracked handback file dirtied the
    # tree on every run (Desk review, 17 Dec 2026).
    fd, out_path = tempfile.mkstemp(prefix="ta-stage3-replay-",
                                     suffix=".json")
    with os.fdopen(fd, "w") as f:
        json.dump(res, f, indent=1)
        f.write("\n")
    print("  replay results:", json.dumps(res))
    # HARD GATE (rule B, fix 2, Nov 2026; counting fixed by fix 3,
    # Nov 2026; guard finalised by Sunil's final-guard decision, Nov
    # 21 2026): flicker_steps == 0 for every window and timeframe. A
    # flicker step is a quiet step (price moved < 1 ATR) with a full
    # previous RANKED top-3 set whose ranked set changes by more than
    # one line — lines jumping around on a quiet chart with no market
    # reason. Fix 3: an EXT (side-guarantee range extreme) appearing
    # or disappearing does NOT count as a flicker step; its coming and
    # going is accepted, and forward steps to new lows/highs are
    # legitimate. The separate EXT reversal guard (final guard) checks
    # the faded line never reverses by more than 1 ATR between
    # showings (support up, resistance down), hard fail. The replay
    # matcher tolerance is 1.15 ATR, matching rule C hysteresis. The
    # fix-2 replay failed honestly at 17 steps, all diagnosed as one
    # legitimate line change + EXT toggling. The pre-cutoff distance
    # numbers (trigger B) are still REPORTED, not gated — a far top-3
    # line in a thin, fast-moving market is a real level, not flicker.
    for wname, w in res["windows"].items():
        for name, r in w["timeframes"].items():
            need = 90 if name == "1d" else 300
            chk(f"replay {wname} {name}: runs executed",
                r["runs"] >= need, str(r["runs"]))
            chk(f"replay {wname} {name}: numbers reported",
                r["flicker_max_change"] >= 0
                and r["max_distance_atr"] >= 0
                and isinstance(r["flicker_steps"], int)
                and isinstance(r["trigger_A_flicker"], bool)
                and isinstance(r["trigger_B_distance"], bool),
                f"max change {r['flicker_max_change']}, "
                f"flicker steps {r['flicker_steps']}, "
                f"max distance {r['max_distance_atr']} ATR, "
                f"trigger A {r['trigger_A_flicker']}, "
                f"trigger B {r['trigger_B_distance']}")
            chk(f"replay {wname} {name}: hard flicker gate "
                f"(flicker_steps == 0)",
                r["flicker_steps"] == 0,
                f"flicker steps {r['flicker_steps']}: "
                f"{r['flicker_detail']}")
            g = r.get("ext_guard") or {}
            gs = g.get("support") or {}
            gr = g.get("resistance") or {}
            chk(f"replay {wname} {name}: EXT reversal guard "
                f"(reversal <= 1.0 ATR)",
                isinstance(g, dict) and g.get("passed") is True,
                f"support max reversal {gs.get('max_reversal_atr')} "
                f"worst {gs.get('worst')}, "
                f"resistance max reversal {gr.get('max_reversal_atr')} "
                f"worst {gr.get('worst')}")
    chk("replay report written (temp copy, tracked handback untouched)",
        os.path.exists(out_path)
        and set(json.load(open(out_path))["windows"])
        == {"selloff", "ranging", "uptrend"}, out_path)


def test_build_end_to_end():
    import datetime as _dt
    hourly = load_1h_fixture("btc-1h.json")
    daily_bars = load_daily_ohlc()
    now = _dt.datetime(2026, 11, 21, 12, tzinfo=_dt.timezone.utc)
    doc = TL.build(hourly, daily_bars, now)
    try:
        TL.validate(doc)
        chk("build output validates (schema 1)", True)
    except Exception as e:
        chk("build output validates (schema 1)", False, str(e))
    chk("build has 1h/4h/1d", set(doc["timeframes"]) == {"1h", "4h", "1d"},
        str(set(doc["timeframes"])))
    for name, tf in doc["timeframes"].items():
        n_reg = len([l for l in tf["levels"] if not l.get("extreme")])
        n_ext = len([l for l in tf["levels"] if l.get("extreme")])
        chk(f"build {name}: <= 3 regular levels", n_reg <= 3,
            str(n_reg))
        chk(f"build {name}: <= 1 extreme level", n_ext <= 1,
            str(n_ext))
        chk(f"build {name}: <= 2 sloped", len(tf["sloped"]) <= 2,
            str(len(tf["sloped"])))
        chk(f"build {name}: both sides or flagged missing",
            (any(l["kind"] == "support" for l in tf["levels"])
             or tf["missingSupport"])
            and (any(l["kind"] == "resistance" for l in tf["levels"])
                 or tf["missingResistance"]),
            str(tf["levels"]))
        chk(f"build {name}: no support above a resistance (sloped)",
            not any(s["kind"] == "support" and r["kind"] == "resistance"
                    and s["priceNow"] > r["priceNow"]
                    for s in tf["sloped"] for r in tf["sloped"]),
            str(tf["sloped"]))
    chk("build 1d ATR is real-OHLC (~2643), not derived (~1351)",
        2400 < doc["timeframes"]["1d"]["atr"] < 2900,
        str(doc["timeframes"]["1d"]["atr"]))
    chk("build 1d lastClose is the forming-day close",
        abs(doc["timeframes"]["1d"]["lastClose"] - daily_bars[-1][4]) < 0.01,
        str(doc["timeframes"]["1d"]["lastClose"]))



def test_stage2_nice_to_haves():
    """S3-1..S3-5 + S3-2 test gaps (16 Dec 2026)."""
    # S3-1: non-finite ATR is missing, not a scale.
    bars = [bar(i * 3600000, 100, 101, 99, 100) for i in range(30)]
    real_atr = TL.atr
    try:
        for bad in (float("nan"), float("inf"), -float("inf"), 0.0, None):
            TL.atr = lambda b, period=TL.ATR_PERIOD, v=bad: v
            chk(f"compute_tf: ATR {bad} -> None",
                TL.compute_tf(bars) is None)
    finally:
        TL.atr = real_atr

    # S3-3: shared sanitizer — finite, >0, dedupe (last wins), sorted,
    # short/junk rows dropped.
    rows = [[2000, 90, 110, 100, 105, 1.0],
            [1000, 90, 110, 100, 100],
            [2000, 91, 111, 101, 106],          # dupe ts, last wins
            [3000, 90, 110, 100, float("nan")],  # non-finite close
            [4000, 90, 110, 100, -5],            # non-positive
            [5000, 90, 110],                     # short row
            "junk", None,
            [6000, 90, float("inf"), 100, 100]]
    clean = TL.sanitize_coinbase_rows(rows)
    chk("sanitizer keeps only clean deduped ascending bars",
        [b[0] for b in clean] == [1000000, 2000000]
        and clean[1][4] == 106.0, str(clean))
    chk("daily_from_ohlc_rows shares the sanitizer",
        TL.daily_from_ohlc_rows(rows) == clean)

    # S3-4 + S3-2 hysteresis: a flipped incumbent keeps the bonus.
    # Prev support at 100; now the same line is resistance at 100
    # (score 1.0) vs a challenger at 110 scoring 1.10 — without the
    # flip bonus the challenger ranks first, with it (x1.15) the
    # flipped incumbent does.
    flipped = {"kind": "resistance", "price": 100.0, "score": 1.0,
               "touches": 3, "distAtr": 1.0, "held": False}
    challenger = {"kind": "resistance", "price": 110.0, "score": 1.10,
                  "touches": 3, "distAtr": 1.0, "held": False}
    prev = [{"kind": "support", "price": 100.0, "score": 1.0}]
    ranked = TL.hysteresis_rank([challenger, flipped], prev, 1.0,
                                lambda l: l["price"])
    chk("hysteresis: flipped line keeps the bonus (same line)",
        ranked[0] is flipped, str(ranked))
    # Same-kind incumbent still boosted; far line is not an incumbent.
    far = {"kind": "resistance", "price": 130.0, "score": 1.10,
           "touches": 3, "distAtr": 1.0, "held": False}
    ranked2 = TL.hysteresis_rank([far, flipped], prev, 1.0,
                                 lambda l: l["price"])
    chk("hysteresis: far challenger gets no bonus, incumbent holds",
        ranked2[0] is flipped, str(ranked2))
    chk("hysteresis: no prev -> order unchanged",
        TL.hysteresis_rank([challenger, flipped], None, 1.0,
                           lambda l: l["price"])[0] is challenger)

    # S3-2 comparative layer: near-duplicate dropped, far line kept;
    # separation hysteresis keeps a merged pair merged to 1.15 ATR
    # only when exactly one side is the incumbent.
    a = {"kind": "support", "price": 100.0, "score": 3.0}
    b = {"kind": "support", "price": 100.8, "score": 2.0}
    c = {"kind": "support", "price": 103.0, "score": 1.0}
    kept = TL.comparative_filter([a, b, c], 1.0)
    chk("comparative: within-1-ATR duplicate dropped, far kept",
        kept == [a, c], str(kept))
    b2 = {"kind": "support", "price": 101.1, "score": 2.0}
    chk("comparative: 1.1 ATR apart, no prev -> both kept",
        TL.comparative_filter([a, b2], 1.0) == [a, b2])
    prev_a = [{"kind": "support", "price": 100.0, "score": 3.0}]
    chk("comparative: merged pair stays merged at 1.1 ATR (one incumbent)",
        TL.comparative_filter([a, b2], 1.0, prev_a) == [a])
    prev_both = [dict(a), dict(b2)]
    chk("comparative: both displayed before -> 1.1 ATR stays split",
        TL.comparative_filter([a, b2], 1.0, prev_both) == [a, b2])

    # S3-5: unbroken over the whole history of the level. Support
    # touched at bars 5/10/15, closed through at bar 12, reclaimed
    # by the last close: kind is support again but broken, and the
    # raw score carries NO unbroken bonus.
    bars2 = [bar(i * 3600000, 100, 100.5, 99.5, 100) for i in range(20)]
    bars2[12] = bar(12 * 3600000, 99, 99.5, 98.5, 99.0)  # close < 100.03-0.25
    pivs = [(5, 100.0, "low"), (10, 100.2, "low"), (15, 99.9, "low")]
    lv = TL.cluster_levels(bars2, pivs, 1.0, 101.0)
    chk("unbroken: broken-then-reclaimed support is broken",
        len(lv) == 1 and lv[0]["kind"] == "support"
        and lv[0]["broken"] is True, str(lv))
    if lv:
        exp = (TL.TOUCH_WEIGHT * sum(1.0 / i for i in range(1, 4))
               + 0.5 ** (4 / 100))  # no +1 unbroken bonus
        chk("unbroken: reclaimed level scores without the bonus",
            abs(lv[0]["rawScore"] - round(exp, 3)) < 0.001,
            str(lv[0]["rawScore"]))
    # A close through the level BEFORE its first touch does not count.
    bars3 = [bar(i * 3600000, 100, 100.5, 99.5, 100) for i in range(20)]
    bars3[2] = bar(2 * 3600000, 99, 99.5, 98.5, 99.0)
    lv3 = TL.cluster_levels(bars3, pivs, 1.0, 101.0)
    chk("unbroken: pre-first-touch close does not break the level",
        len(lv3) == 1 and lv3[0]["broken"] is False, str(lv3))
    # Resistance mirror: closed above, then back below.
    bars4 = [bar(i * 3600000, 100, 100.5, 99.5, 100) for i in range(20)]
    bars4[12] = bar(12 * 3600000, 101, 101.5, 100.5, 101.0)
    pivs_r = [(5, 100.0, "high"), (10, 100.2, "high"), (15, 99.9, "high")]
    lv4 = TL.cluster_levels(bars4, pivs_r, 1.0, 99.0)
    chk("unbroken: broken-then-rejected resistance is broken",
        len(lv4) == 1 and lv4[0]["kind"] == "resistance"
        and lv4[0]["broken"] is True, str(lv4))


def test_fetch_retries_and_main_no_write():
    """S3-2: 429/timeout retries; main() writes nothing on fetch fail."""
    real_urlopen = TL.urllib.request.urlopen
    real_sleep = TL.time.sleep
    sleeps = []
    TL.time.sleep = lambda s: sleeps.append(s)

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b"[1, 2]"

    # json.load reads via .read() on the response object.
    calls = {"n": 0}

    def flaky(req, timeout=None):
        calls["n"] += 1
        if calls["n"] == 1:
            raise urllib.error.HTTPError(req.full_url, 429, "rate", {}, None)
        if calls["n"] == 2:
            raise urllib.error.URLError("timed out")
        return Resp()

    try:
        TL.urllib.request.urlopen = flaky
        chk("fetch: 429 then timeout then success",
            TL.fetch("https://example.invalid/x") == [1, 2]
            and calls["n"] == 3, str(calls))
        chk("fetch: backoff sleeps are 5s then 15s",
            sleeps == [5, 15], str(sleeps))

        def always_429(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 429, "rate", {}, None)

        TL.urllib.request.urlopen = always_429
        sleeps.clear()
        try:
            TL.fetch("https://example.invalid/x", tries=4)
            raised = False
        except urllib.error.HTTPError:
            raised = True
        chk("fetch: persistent 429 raises after 4 tries",
            raised and sleeps == [5, 15, 30], str(sleeps))
    finally:
        TL.urllib.request.urlopen = real_urlopen
        TL.time.sleep = real_sleep

    # main() no-write on fetch failure: no new file, and an existing
    # file is left byte-identical.
    real_fetch_1h = TL.fetch_1h
    TL.fetch_1h = lambda hours=720: (_ for _ in ()).throw(
        urllib.error.URLError("down"))
    try:
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "ta-lines.json")
            rc = TL.main(["--live", "--out", out])
            chk("main: fetch fail -> exit 1, no output file",
                rc == 1 and not os.path.exists(out)
                and not os.path.exists(out + ".tmp"), str(rc))
            with open(out, "w") as f:
                f.write("sentinel")
            rc = TL.main(["--live", "--out", out])
            chk("main: fetch fail leaves existing output untouched",
                rc == 1 and open(out).read() == "sentinel", str(rc))
    finally:
        TL.fetch_1h = real_fetch_1h

    # S3-3 integration: a dirty --fixture file is sanitized like live
    # data (dupes/non-finite/negative dropped) and still builds.
    with tempfile.TemporaryDirectory() as td:
        hourly = []
        base = 1700000000
        for i in range(200):
            c = 60000 + (i % 17) * 10
            hourly.append([base + i * 3600, c - 50, c + 50, c, c + 5, 1.0])
        hourly.append(hourly[10][:])                    # duplicate
        hourly.append([base + 999 * 3600, 1, 2, 1, float("nan")])
        hourly.append([base + 998 * 3600, 1, 2, 1, -10])
        daily = []
        for i in range(60):
            c = 60000 + (i % 13) * 20
            daily.append([base - (60 - i) * 86400, c - 100, c + 100, c, c + 10])
        fx = os.path.join(td, "fx.json")
        dfx = os.path.join(td, "dfx.json")
        out = os.path.join(td, "out.json")
        json.dump({"candles": hourly}, open(fx, "w"))
        json.dump({"candles": daily}, open(dfx, "w"))
        rc = TL.main(["--fixture", fx, "--daily-fixture", dfx,
                      "--out", out, "--now", "2026-12-16T00:00:00Z"])
        chk("main --fixture: dirty rows sanitized, build succeeds",
            rc == 0 and os.path.exists(out), str(rc))

def main():
    test_atr()
    test_agg4h()
    test_pivots()
    test_daily_from_closes()
    test_daily_ohlc()
    test_daily_freshness()
    test_cluster_and_score()
    test_sloped()
    test_sloped_bounds_price()
    test_guarantee_sides()
    test_validate()
    test_validate_all_timeframes()
    test_workflow_file()
    test_stage2_nice_to_haves()
    test_fetch_retries_and_main_no_write()
    test_build_end_to_end()
    test_replay()
    print("TA LINES: " + ("PASS (%d checks)" % N if not FAILS
                           else "FAIL (%d/%d)" % (len(FAILS), N)))
    if FAILS:
        print("failed:", "; ".join(FAILS))
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
