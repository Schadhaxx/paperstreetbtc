#!/usr/bin/env python3
"""Tests for tools/ta_lines_desk.py (Desk trendlines).

Pure Python, no network, no browser. Gold is the regression check: the
job MUST reproduce the frozen gold run exactly (ATR $237.21, last
close $3,743.70, levels $4,836.35 / $3,985.57 / $4,410.60, one bounding sloped
resistance -$27.71 per week, 3 touches (the old +$15.39/+$15.23
lines cut through price and fail the bounding rule)), and every
one of the 24 Desk symbols must be present in the committed fixture
with well-formed levels/sloped lists.

Frozen-gold refresh (Desk review, 17 Dec 2026): the old pins
(ATR $231.66, last close $3,863.30, +$14.92) were computed Dec 9
while the Dec 7 week was still in progress; that week has since
closed at $3,743.70, so the pins now use the final Dec 7 close on
the frozen 267-week prefix (see below). The committed fixture
still carries the Dec 9 in-progress snapshot (asOf Dec 9), so it
is matched on levels + week count only — its ATR/lastClose/sloped
differ by that in-progress week, which is expected until the
fixture is regenerated.

Why gold's pinned values changed (Dec 9, 2026, Market God review):
the tool was reworked from a single dollar ATR tolerance to percent
tolerances, sloped lines are re-typed by where price sits now (not by
pivot kind), and a validity filter drops single-touch levels, levels
>40% from the last close, and levels not touched in >52 weeks. Gold's
old supports ($3,152.03 / $3,506.77) were stale (70+ weeks untouched)
and its old sloped "supports" ended above the close, so they are now
correctly typed resistance. The original 47-week run gave
ATR $232.76, levels $5,510.15 / $4,836.35 / $4,027.70 and one sloped
resistance -$27.71/wk; those numbers are history, not a regression.

The fixture is computed on the full backfilled series. MSTR keeps a
single fallback level ($100.19, 9 touches) because a big decline
leaves every cluster far or stale.

usage: python3 tests/test_ta_lines_desk.py   exit 0 = all pass
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                '..', 'tools'))
import ta_lines_desk as TLD

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOLD_FILE = os.path.join(R, 'assets', 'data', 'gold-weekly.json')
FIXTURE = os.path.join(R, 'assets', 'data', 'ta-lines-desk.json')

n = 0
f = 0


def chk(name, ok, info=''):
    global n, f
    n += 1
    if not ok:
        f += 1
        print('FAIL', name, info)
    else:
        print('PASS', name)


with open(GOLD_FILE) as fh:
    gold_live = json.load(fh)['weeks']
# Frozen pin (Desk review, 17 Dec 2026): the live gold file grows
# weekly (268 by Dec 14); the pinned values below are the Dec 7 2026
# week's 267-week series the fixture was computed on. Slice the
# historical prefix instead of tracking the live length — if the
# fixture is regenerated on a longer series, re-pin deliberately.
chk('gold: live file reaches frozen 2026-12-07 week',
    bool(gold_live) and gold_live[-1]['monday'] >= '2026-12-07',
    gold_live[-1]['monday'] if gold_live else None)
gold_weeks = [w for w in gold_live if w['monday'] <= '2026-12-07']
chk('gold: frozen prefix holds 267 weeks (backfilled)', len(gold_weeks) == 267, len(gold_weeks))
rec = TLD.compute(gold_weeks)

chk('gold: 267 weeks', rec['weeks'] == 267, rec['weeks'])
chk('gold: ATR 237.21 (final Dec 7 close)', rec['atr'] == 237.21, rec['atr'])
chk('gold: last close 3743.7 (final Dec 7 close)', rec['lastClose'] == 3743.7, rec['lastClose'])
chk('gold: 3 levels',
    [lv['price'] for lv in rec['levels']] == [4836.35, 3985.57, 4410.6],
    rec['levels'])
chk('gold: levels all resistance (old supports were stale)',
    [lv['type'] for lv in rec['levels']] == ['resistance'] * 3,
    rec['levels'])
chk('gold: levels 2/3/2 touches',
    [lv['touches'] for lv in rec['levels']] == [2, 3, 2], rec['levels'])
# Bounding rule (ported from tools/ta_lines.py sloped_line_valid):
# the old +15.39/+15.23 resistances cut through price, so they are
# dropped; one bounding resistance remains.
chk('gold: 1 sloped line (bounding rule)', len(rec['sloped']) == 1, rec['sloped'])
sl = rec['sloped'][0]
chk('gold: sloped[0] resistance -27.71/wk, 3 touches, anchor [221, 5586.2], end 4339.4',
    sl['type'] == 'resistance' and sl['slope'] == -27.71 and sl['touches'] == 3
    and sl['anchor'] == [221, 5586.2] and sl['endPrice'] == 4339.4, sl)

# Plateau pivots (tools/ta_lines.py pivots()): two equal-high plateaus
# are two touches, not four.
_wk = [{'monday': '2026-01-05', 'open': 100, 'high': 101, 'low': 99, 'close': 100}
       for _ in range(40)]
for _i in (10, 11, 25, 26):
    _wk[_i] = dict(_wk[_i], high=110)
_plat = TLD.compute([dict(w) for w in _wk])
chk('plateau: equal highs count once per plateau (2 touches at 110)',
    any(lv['price'] == 110 and lv['touches'] == 2 for lv in _plat['levels']),
    _plat['levels'])
# ATR seeding (tools/ta_lines.py atr()): the first bar's range is not
# a true range; a huge first bar must not enter the seed.
_wk2 = [{'monday': '2026-01-05', 'open': 100, 'high': 101, 'low': 99, 'close': 100}
        for _ in range(15)]
_wk2[0] = dict(_wk2[0], high=200, low=100)
chk('atr: first-bar range excluded from the Wilder seed',
    TLD.compute([dict(w) for w in _wk2])['atr'] == 2.0,
    TLD.compute([dict(w) for w in _wk2])['atr'])
chk('atr: fewer than period+1 bars -> atr None, no levels',
    TLD.compute([dict(w) for w in _wk2[:10]])['atr'] is None)
# Pivot-pair loop: anchor span is measured in candles, not pivot-list
# positions. Three collinear swing highs (the only pivots) must form
# one line; counting pivots (b >= a+3) could never pair them, and the
# (10,30)/(30,50) anchor pairs are the same geometric line, not two.
_wk3 = [{'monday': '2026-01-05', 'open': 100, 'high': 101, 'low': 99, 'close': 100}
        for _ in range(70)]
for _i, _p in ((10, 130), (30, 120), (50, 110)):
    _wk3[_i] = dict(_wk3[_i], high=_p)
_pair = TLD.compute([dict(w) for w in _wk3])['sloped']
chk('pivot pairs: 3 collinear pivots form exactly one sloped line',
    len(_pair) == 1 and _pair[0]['slope'] == -0.5
    and _pair[0]['anchor'] == [10, 130] and _pair[0]['touches'] == 3
    and _pair[0]['touchIdx'] == [10, 30, 50], _pair)

with open(FIXTURE) as fh:
    fix = json.load(fh)

chk('fixture: 24 symbols', len(fix) == 24, len(fix))
chk('fixture: all expected symbols present',
    set(fix) == {s for s, _, _ in TLD.SYMBOLS}, sorted(set(fix)))
chk('fixture: CADUSD key present, USDCAD key absent',
    'CADUSD' in fix and 'USDCAD' not in fix, sorted(fix))
fixture_bars = fix['GOLD']['weeks']
gold_fixture_weeks = gold_live[:fixture_bars] if len(gold_live) >= fixture_bars else gold_live
gold_live_rec = TLD.compute(gold_fixture_weeks)
chk('fixture: GOLD matches live compute',
    fix['GOLD']['weeks'] == gold_live_rec['weeks']
    and fix['GOLD']['levels'] == gold_live_rec['levels']
    and fix['GOLD']['sloped'] == gold_live_rec['sloped'],
    fix['GOLD'])
ok_shape = True
for sym, entry in fix.items():
    if not (isinstance(entry.get('levels'), list) and len(entry['levels']) <= 3):
        ok_shape = False
    if not (isinstance(entry.get('sloped'), list) and len(entry['sloped']) <= 2):
        ok_shape = False
    for lv in entry.get('levels', []):
        if not (isinstance(lv.get('price'), (int, float))
                and math.isfinite(lv['price'])
                and lv.get('type') in ('support', 'resistance')):
            ok_shape = False
    for ln in entry.get('sloped', []):
        if not (isinstance(ln.get('slope'), (int, float))
                and isinstance(ln.get('anchor'), list) and len(ln['anchor']) == 2
                and ln.get('touches', 0) >= 3):
            ok_shape = False
chk('fixture: every symbol has <=3 levels, <=2 sloped, well-formed entries', ok_shape)
with_levels = sum(1 for e in fix.values() if e.get('levels'))
chk('fixture: 23+ of 24 symbols got levels', with_levels >= 23, with_levels)

# Sanity: validity filters hold on the committed fixture. A level must
# have 2+ touches, sit within 40% of the last close, have been touched
# within 52 weeks, and sit on the correct side of the close. A sloped
# line must be on the correct side at its end price, within 40%, and
# touched within 52 weeks. The MSTR fallback level (43% away) is the
# one documented exception.
ok_valid = True
bad = []
for sym, entry in fix.items():
    c = entry['lastClose']
    weeks = entry['weeks']
    for lv in entry.get('levels', []):
        if lv['touches'] < 2:
            ok_valid = False
            bad.append((sym, 'single-touch level', lv))
        if sym != 'MSTR' and abs(lv['price'] - c) / c > 0.40:
            ok_valid = False
            bad.append((sym, 'level >40% from close', lv))
        if sym != 'MSTR' and lv['ageCandles'] > 52:
            ok_valid = False
            bad.append((sym, 'level stale >52w', lv))
        if lv['type'] == 'support' and lv['price'] > c:
            ok_valid = False
            bad.append((sym, 'support above close', lv))
        if lv['type'] == 'resistance' and lv['price'] < c:
            ok_valid = False
            bad.append((sym, 'resistance below close', lv))
    for ln in entry.get('sloped', []):
        if ln['type'] == 'support' and ln['endPrice'] > c:
            ok_valid = False
            bad.append((sym, 'sloped support ends above close', ln))
        if ln['type'] == 'resistance' and ln['endPrice'] < c:
            ok_valid = False
            bad.append((sym, 'sloped resistance ends below close', ln))
        if abs(ln['endPrice'] - c) / c > 0.40:
            ok_valid = False
            bad.append((sym, 'sloped end >40% from close', ln))
        if (weeks - 1) - max(ln['touchIdx']) > 52:
            ok_valid = False
            bad.append((sym, 'sloped stale >52w', ln))
chk('fixture: validity filters hold (2+ touches, <=40% away, <=52w old, correct side)', ok_valid, bad)
chk('fixture: MSTR fallback is the single documented exception (1 level, >40% away, 9 touches)',
    len(fix['MSTR']['levels']) == 1
    and fix['MSTR']['levels'][0]['price'] == 100.19
    and fix['MSTR']['levels'][0]['touches'] == 9
    and 0.40 < abs(fix['MSTR']['levels'][0]['price'] - fix['MSTR']['lastClose']) / fix['MSTR']['lastClose'] < 0.60,
    fix['MSTR']['levels'])
chk('fixture: SPCX entry is well-formed',
    isinstance(fix['SPCX']['levels'], list) and isinstance(fix['SPCX']['sloped'], list), fix['SPCX'])

# Near-duplicates: no two levels in the same symbol within the dedup
# tolerance (0.5 ATR in percent terms) of each other. The tolerance
# uses the higher price (the most conservative base); the tool dedups
# against the level's own price, so anything passing here passes there.
ok_dedup = True
bad_dup = []
for sym, entry in fix.items():
    c = entry['lastClose']
    atr = entry['atr']
    if not atr or not c:
        continue
    atr_pct = atr / c
    lvls = sorted(entry.get('levels', []), key=lambda l: l['price'])
    for i in range(len(lvls)):
        for j in range(i + 1, len(lvls)):
            tol = 0.5 * atr_pct * max(lvls[i]['price'], lvls[j]['price'])
            if abs(lvls[j]['price'] - lvls[i]['price']) <= tol:
                ok_dedup = False
                bad_dup.append((sym, lvls[i]['price'], lvls[j]['price'], round(tol, 4)))
chk('fixture: no near-duplicate levels in any symbol (0.5 ATR percent dedup)', ok_dedup, bad_dup)

# Per-asset rounding: CADUSD levels at 4 decimals, US10Y slopes at 3.
cad = fix['CADUSD']
chk('fixture: CADUSD levels carry 4 decimals (at least one needs them)',
    all(lv['price'] == round(lv['price'], 4) for lv in cad['levels'])
    and any(lv['price'] != round(lv['price'], 2) for lv in cad['levels'])
    and cad['lastClose'] == round(cad['lastClose'], 4), cad)
us10y = fix['US10Y']
chk('fixture: US10Y slopes carry 3 decimals',
    all(ln['slope'] == round(ln['slope'], 3) for ln in us10y['sloped'])
    and us10y['lastClose'] == round(us10y['lastClose'], 3), us10y)

print(f'{n - f}/{n} checks passed')
sys.exit(1 if f else 0)
