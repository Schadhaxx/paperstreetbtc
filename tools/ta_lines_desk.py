#!/usr/bin/env python3
"""Smart Trendlines for ALL Desk assets (TA 2.0).

Generalised from ~/workspace/desk-ta-mockup/ta_lines_gold.py (which computed
the same algorithm for gold alone):
- pivots: fractal swing highs/lows, lookback k=3
- cluster pivot prices with a PERCENT tolerance (1.0 ATR as a fraction of
  price), so re-rated assets keep meaningful levels: a dollar ATR across
  5 years of linear prices merges pivots spanning a huge range (PLTR
  $13.93 with 26 touches spanning $5.92-27.50 under the old dollar
  tolerance). Percent distance keeps clusters tight at low prices and
  wide at high prices, matching how the series actually moved.
- score: touches (diminishing 0.7^j), recency in CANDLES, broken-on-close
  counted with flip (0.85^crossed penalty)
- top 3 horizontal levels + up to 2 sloped lines (3+ touches, sane slope)
- ATR(14) Wilder, reported in dollars; tolerances use atr_pct = atr /
  last_close (today's ATR as a fraction of today's price)

Validity filters (Market God review, PR #62):
- levels: drop single-touch levels, levels more than 40% from the last
  close, and levels not touched in over 52 weeks; dedup near-duplicates
  (within 0.5 ATR in percent terms of a higher-scored level)
- sloped lines: typed by where price sits NOW (endPrice vs lastClose),
  not by the pivot kind; drop lines whose last touch is over 52 weeks
  old or whose endPrice is more than 40% from the last close
- rounding is per asset: 4 decimals for FX (CADUSD), 3 for yields
  (US10Y), 2 everywhere else (2-decimal rounding broke FX levels at
  0.8/0.76/0.7 and yields slopes at 0.01/0.0)

Reads every Desk weekly file (16 stocks + 8 indicators) from the repo's
assets/data/ and writes assets/data/ta-lines-desk.json, keyed by symbol,
as a locally generated fixture. There is NO workflow file: the fixture
is committed as generated.

BTC is intentionally absent: it is not a Desk screener asset (the Desk
is 16 stocks + 8 indicators; BTC has its own separate chart), so there
is no BTC weekly series and no BTC entry here.

The CADUSD key holds USD per 1 CAD (Yahoo CADUSD=X); the Desk page
symbol is USDCAD, and the pill maps USDCAD -> CADUSD when it reads
this file.

Gold is the regression check: on the frozen 267-week prefix it MUST
reproduce ATR $237.21, last close $3,743.70, levels $4,836.35 /
$3,985.57 / $4,410.60 and one bounding sloped resistance
-$27.71 per week, 3 touches (tests/test_ta_lines_desk.py). The gold mockup artifact used a longer Yahoo series
and different numbers; the branch uses the site's backfilled
267-week file (Dec 2026 recompute; the original 47-week run gave
ATR $232.76, levels $5,510.15 / $4,836.35 / $4,027.70, one sloped
resistance -$27.71/wk). Gold's pinned values changed in Dec 2026
when the tool moved to percent tolerances plus the validity filters:
the old supports ($3,152.03 / $3,506.77) were stale (70+ weeks
untouched) and the old sloped "supports" ended above the close, so
they are now correctly typed resistance.

usage: python3 tools/ta_lines_desk.py   (from the repo root)
"""
import json
import os
import sys

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(R, 'assets', 'data')
OUT = os.path.join(DATA, 'ta-lines-desk.json')

K = 3               # pivot lookback
ATR_PERIOD = 14
CLUSTER_TOL_ATR = 1.0   # merge pivots within ~1 ATR, in percent terms
SLOPE_TOL_ATR = 0.5     # a pivot "touches" a sloped line within 0.5 ATR, in percent terms
SLOPE_MIN_SPAN = 10     # anchor pivots at least this many candles apart (tools/ta_lines.py)
LEVEL_MAX_DIST = 0.40   # drop levels more than 40% from the last close
LEVEL_MAX_AGE = 52      # drop levels not touched in over 52 weeks
LEVEL_MIN_TOUCHES = 2   # drop single-touch levels
LEVEL_DEDUP_TOL_ATR = 0.5  # dedup levels within 0.5 ATR (percent) of a better level
SLOPED_MAX_DIST = 0.40  # drop sloped lines whose endPrice is >40% from the last close
SLOPED_MAX_AGE = 52     # drop sloped lines not touched in over 52 weeks
WRONG_TOL_ATR = 0.5     # wrong-side tolerance, in ATR (percent terms)
CONSEC_LIMIT = 3        # >= this many consecutive wrong-side closes -> invalid
RECENT_BARS = 6         # any wrong-side close in the last this many bars -> invalid
TOTAL_CAP = 5           # more than this many wrong-side closes total -> invalid

# symbol -> (weekly file, display name)
# CADUSD (not USDCAD): the value is USD per 1 CAD (Yahoo CADUSD=X).
SYMBOLS = [
    ('TSLA', 'stock-weekly-TSLA.json', 'Tesla'),
    ('PLTR', 'stock-weekly-PLTR.json', 'Palantir'),
    ('MSTR', 'stock-weekly-MSTR.json', 'Strategy'),
    ('IBIT', 'stock-weekly-IBIT.json', 'iShares Bitcoin ETF'),
    ('MU', 'stock-weekly-MU.json', 'Micron'),
    ('META', 'stock-weekly-META.json', 'Meta'),
    ('SPCX', 'stock-weekly-SPCX.json', 'SPDR S&P 500 ETF'),
    ('BRK.B', 'stock-weekly-BRK.B.json', 'Berkshire Hathaway'),
    ('AAPL', 'stock-weekly-AAPL.json', 'Apple'),
    ('AMZN', 'stock-weekly-AMZN.json', 'Amazon'),
    ('MSFT', 'stock-weekly-MSFT.json', 'Microsoft'),
    ('NFLX', 'stock-weekly-NFLX.json', 'Netflix'),
    ('SPOT', 'stock-weekly-SPOT.json', 'Spotify'),
    ('XYZ', 'stock-weekly-XYZ.json', 'Block'),
    ('GOOGL', 'stock-weekly-GOOGL.json', 'Alphabet'),
    ('NVDA', 'stock-weekly-NVDA.json', 'Nvidia'),
    ('GOLD', 'gold-weekly.json', 'Gold'),
    ('WTI', 'wti-weekly.json', 'WTI Crude'),
    ('US10Y', 'us10y-weekly.json', '10-Year Treasury'),
    ('VIX', 'vix-weekly.json', 'VIX'),
    ('DIA', 'dia-weekly.json', 'Dow Jones ETF'),
    ('QQQ', 'qqq-weekly.json', 'Nasdaq 100 ETF'),
    ('CADUSD', 'usdcad-weekly.json', 'CAD/USD'),
    ('DXY', 'dxy-weekly.json', 'US Dollar Index'),
]

# decimals for rounding prices/slopes/ATR per symbol (2-decimal rounding
# breaks FX levels and yield slopes). Default 2.
DECIMALS = {
    'CADUSD': 4,   # FX
    'US10Y': 3,    # yields
}


def rnd(value, sym):
    return round(value, DECIMALS.get(sym, 2))


def compute(weeks, sym=''):
    """Smart Trendlines on one weekly candle series. Returns the per-symbol
    record (levels + sloped lines), or None when there are too few weeks
    to form a pivot."""
    candles = [
        {'monday': w['monday'], 'open': w['open'], 'high': w['high'],
         'low': w['low'], 'close': w['close']}
        for w in weeks
    ]
    n = len(candles)
    closes = [c['close'] for c in candles]
    highs = [c['high'] for c in candles]
    lows = [c['low'] for c in candles]

    # --- ATR(14), Wilder (tools/ta_lines.py atr(): true ranges start
    # at the second bar, seeded on the first ATR_PERIOD of them) ---
    if n < ATR_PERIOD + 1:
        return {'lastClose': rnd(closes[-1], sym) if closes else None,
                'atr': None, 'weeks': n, 'levels': [], 'sloped': []}
    trs = []
    for i in range(1, n):
        trs.append(max(highs[i] - lows[i],
                       abs(highs[i] - closes[i - 1]),
                       abs(lows[i] - closes[i - 1])))
    atr = sum(trs[:ATR_PERIOD]) / ATR_PERIOD
    for tr in trs[ATR_PERIOD:]:
        atr = (atr * (ATR_PERIOD - 1) + tr) / ATR_PERIOD
    last_close = closes[-1]
    # Today's ATR as a fraction of today's price. All tolerances below are
    # expressed in percent terms (tolerance = k * atr_pct * price), so a
    # re-rated asset is judged against the price where the pivots sit,
    # not against today's dollar ATR.
    atr_pct = (atr / last_close) if last_close else 0.0

    # --- Pivots (fractal, k=3; tools/ta_lines.py pivots(): first bar
    # of a maximal plateau only, so equal highs/lows do not each
    # count as a separate touch) ---
    swing_highs, swing_lows = [], []  # (index, price)
    for i in range(K, n - K):
        if highs[i] > highs[i - 1] and highs[i] == max(highs[i - K:i + K + 1]):
            swing_highs.append((i, highs[i]))
        if lows[i] < lows[i - 1] and lows[i] == min(lows[i - K:i + K + 1]):
            swing_lows.append((i, lows[i]))

    # --- Cluster pivots into horizontal levels (percent tolerance) ---
    def cluster(pivots):
        pts = sorted(pivots, key=lambda p: p[1])
        clusters = []
        for idx, price in pts:
            placed = False
            for cl in clusters:
                tol = CLUSTER_TOL_ATR * atr_pct * cl['price']
                if abs(price - cl['price']) <= tol:
                    cl['members'].append((idx, price))
                    cl['price'] = sum(p for _, p in cl['members']) / len(cl['members'])
                    placed = True
                    break
            if not placed:
                clusters.append({'price': price, 'members': [(idx, price)]})
        return clusters

    def score_cluster(cl):
        members = sorted(cl['members'])
        touches = len(members)
        touch_score = sum(0.7 ** j for j in range(touches))
        last_touch = members[-1][0]
        age = (n - 1) - last_touch
        recency = 1.0 / (1.0 + age / 15.0)
        first_idx = members[0][0]
        crossed = sum(1 for i in range(first_idx + 1, n)
                      if (closes[i - 1] - cl['price']) * (closes[i] - cl['price']) < 0)
        score = round(touch_score * (0.7 + 0.3 * recency) * (0.85 ** crossed), 2)
        return {
            'price': rnd(cl['price'], sym),
            'type': 'support' if cl['price'] < last_close else 'resistance',
            'touches': touches,
            'lastTouch': last_touch,
            'ageCandles': age,
            'brokenOnClose': crossed,
            'flipped': crossed > 0,
            'score': score,
        }

    clusters = cluster(swing_highs + swing_lows)
    scored = [score_cluster(cl) for cl in clusters]
    # Validity filters: drop single-touch levels, levels more than 40%
    # from the last close, and levels not touched in over 52 weeks.
    # (The raw cluster price is the unrounded mean; recompute distance
    # from it so rounding cannot flip a borderline level.)
    levels = []
    for lv, cl in zip(scored, clusters):
        if lv['touches'] < LEVEL_MIN_TOUCHES:
            continue
        if abs(cl['price'] - last_close) / last_close > LEVEL_MAX_DIST:
            continue
        if lv['ageCandles'] > LEVEL_MAX_AGE:
            continue
        levels.append(lv)
    # Dedup: drop a level within 0.5 ATR (percent) of a higher-scored one.
    levels.sort(key=lambda l: l['score'], reverse=True)
    deduped = []
    for lv in levels:
        tol = LEVEL_DEDUP_TOL_ATR * atr_pct * lv['price']
        if any(abs(lv['price'] - k['price']) <= tol for k in deduped):
            continue
        deduped.append(lv)
    levels = deduped[:3]
    if not levels and scored:
        # Fallback: every cluster failed the strict filters (a big
        # decline leaves all levels far or stale, e.g. MSTR). Keep the
        # single best level under relaxed caps (60% distance, 104 weeks,
        # still 2+ touches) so the asset is not left empty. Single-touch
        # levels are never kept, so a short-history asset such as SPCX
        # can still end up with no levels.
        relaxed = []
        for lv, cl in zip(scored, clusters):
            if lv['touches'] < LEVEL_MIN_TOUCHES:
                continue
            if abs(cl['price'] - last_close) / last_close > 0.60:
                continue
            if lv['ageCandles'] > 104:
                continue
            relaxed.append(lv)
        relaxed.sort(key=lambda l: l['score'], reverse=True)
        levels = relaxed[:1]

    # --- Sloped lines: pivot pairs with 3+ touches, sane slope ---
    def bounds_price(i0, p0, slope, kind):
        # tools/ta_lines.py sloped_line_valid() rule A, in percent
        # terms: the line must bound the price, never cut through it.
        end_price = p0 + slope * ((n - 1) - i0)
        if kind == 'support' and end_price > last_close:
            return False
        if kind == 'resistance' and end_price < last_close:
            return False
        def wrong_side(i):
            lp = p0 + slope * (i - i0)
            tol = WRONG_TOL_ATR * atr_pct * lp
            return ((kind == 'support' and closes[i] < lp - tol) or
                    (kind == 'resistance' and closes[i] > lp + tol))
        for i in range(max(i0, n - RECENT_BARS), n):
            if wrong_side(i):
                return False
        wrong = consec = 0
        for i in range(i0, n):
            if wrong_side(i):
                wrong += 1
                consec += 1
                if consec >= CONSEC_LIMIT or wrong > TOTAL_CAP:
                    return False
            else:
                consec = 0
        return True

    def sloped_lines(pivots):
        out = []
        pts = sorted(pivots)
        for a in range(len(pts)):
            for b in range(a + 1, len(pts)):
                i0, p0 = pts[a]
                i1, p1 = pts[b]
                if i1 - i0 < SLOPE_MIN_SPAN:
                    continue
                slope = (p1 - p0) / (i1 - i0)  # $ per week
                # Sane slope: under 1.5 ATR per week, in percent terms
                # (judged against the anchor price, not today's price).
                if abs(slope) > 1.5 * atr_pct * p0:
                    continue
                touched = []
                for idx, price in pts:
                    line_price = p0 + slope * (idx - i0)
                    if abs(price - line_price) <= SLOPE_TOL_ATR * atr_pct * line_price:
                        touched.append(idx)
                if len(touched) >= 3:
                    end_price = p0 + slope * ((n - 1) - i0)
                    kind = 'support' if end_price < last_close else 'resistance'
                    if not bounds_price(i0, p0, slope, kind):
                        continue
                    lo = min(lows) * (1.0 - atr_pct)
                    hi = max(highs) * (1.0 + atr_pct)
                    if lo <= end_price <= hi:
                        out.append({
                            'slope': slope,
                            'anchor': [i0, p0],
                            'anchor2': [i1, p1],
                            'touches': len(touched),
                            'touchIdx': touched,
                            'endPrice': end_price,
                        })
        out.sort(key=lambda l: (-l['touches'], l['anchor'][0]))
        # Collapse exact duplicates: different anchor pairs on the same
        # geometric line are one line, not competing candidates.
        seen, uniq = set(), []
        for ln in out:
            key = (round(ln['slope'], 9), round(ln['endPrice'], 6))
            if key in seen:
                continue
            seen.add(key)
            uniq.append(ln)
        kept = []
        for ln in uniq:
            if any(abs(ln['slope'] - k['slope']) < 0.3 * atr_pct * k['anchor'][1] and
                   abs(ln['anchor'][1] - k['anchor'][1]) < 0.5 * atr_pct * k['anchor'][1]
                   for k in kept):
                continue
            kept.append(ln)
        return kept

    cands = sloped_lines(swing_highs) + sloped_lines(swing_lows)
    # Type each line by where price sits NOW (endPrice vs last close),
    # not by the pivot kind it was built from; then drop lines that are
    # stale (last touch over 52 weeks old) or far (endPrice over 40%
    # from the last close).
    sloped = []
    for ln in cands:
        end_price = ln['endPrice']
        last_touch = max(ln['touchIdx'])
        age = (n - 1) - last_touch
        if age > SLOPED_MAX_AGE:
            continue
        if abs(end_price - last_close) / last_close > SLOPED_MAX_DIST:
            continue
        sloped.append({
            'type': 'support' if end_price < last_close else 'resistance',
            'slope': rnd(ln['slope'], sym),
            'anchor': [ln['anchor'][0], rnd(ln['anchor'][1], sym)],
            'anchor2': [ln['anchor2'][0], rnd(ln['anchor2'][1], sym)],
            'touches': ln['touches'],
            'touchIdx': ln['touchIdx'],
            'endPrice': rnd(end_price, sym),
        })
    sloped.sort(key=lambda l: -l['touches'])
    sloped = sloped[:2]

    return {
        'lastClose': rnd(last_close, sym),
        'atr': rnd(atr, sym),
        'weeks': n,
        'levels': levels,
        'sloped': sloped,
    }


def main():
    out = {}
    for sym, fname, name in SYMBOLS:
        path = os.path.join(DATA, fname)
        with open(path) as f:
            d = json.load(f)
        weeks = d['weeks']
        if len(weeks) <= 2 * K:
            print(f'{sym}: SKIP — only {len(weeks)} weeks, no pivots possible')
            out[sym] = {'symbol': sym, 'name': name, 'asOf': d.get('asOf'),
                        'lastClose': weeks[-1]['close'] if weeks else None,
                        'atr': None, 'weeks': len(weeks), 'levels': [], 'sloped': []}
            continue
        rec = compute(weeks, sym)
        rec['symbol'] = sym
        rec['name'] = name
        rec['asOf'] = d.get('asOf')
        out[sym] = rec
        lv = ' / '.join(f"${l['price']} ({l['type'][:3]}, {l['touches']}t)" for l in rec['levels'])
        sl = ' / '.join(f"{s['type'][:3]} {s['slope']:+}/wk {s['touches']}t" for s in rec['sloped'])
        print(f"{sym}: weeks={rec['weeks']} atr={rec['atr']} last={rec['lastClose']} "
              f"levels=[{lv}] sloped=[{sl}]")
    with open(OUT + '.tmp', 'w') as f:
        json.dump(out, f, indent=1)
    os.replace(OUT + '.tmp', OUT)
    print('wrote', OUT, f"({len(out)} symbols)")


if __name__ == '__main__':
    main()
