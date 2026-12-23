#!/usr/bin/env python3
"""tools/indicator_weekly.py bars_from_payload — round then check OHLC.

Regression for the Nov 18 2026 CADUSD=X Yahoo bar: close sat ~0.00004
above high in the raw floats, which is consistent once rounded to the
4 decimals CADUSD is shown at. The fixture path already rounded first;
the live Yahoo path did not, so desk-intraday kept CADUSD stale.

Also covers the opt-in current-week envelope repair (repair_from,
Sunil 17 Dec 2026): a cents-level impossible bar in the current week
repairs + logs; without repair_from, or in a historical week, or
grossly inconsistent, it still raises. A bracketed current-week null
bar is skipped + logged; trailing and historical nulls still raise.

No network.
"""
import contextlib
import datetime as dt
import io
import os
import sys

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(R, 'tools'))
import indicator_weekly as IW

n = f = 0
def chk(name, ok, info=''):
    global n, f
    n += 1
    f += (not ok)
    print(('PASS' if ok else 'FAIL'), name, '' if ok else info)

def payload(rows):
    """rows: (date_iso, o, h, l, c). Timestamps are noon UTC."""
    ts, o, h, l, c = [], [], [], [], []
    for d, oo, hh, ll, cc in rows:
        dd = dt.date.fromisoformat(d)
        ts.append(int(dt.datetime(dd.year, dd.month, dd.day, 12, 0, tzinfo=dt.timezone.utc).timestamp()))
        o.append(oo); h.append(hh); l.append(ll); c.append(cc)
    return {'timestamp': ts, 'indicators': {'quote': [{'open': o, 'high': h, 'low': l, 'close': c}]}}

# Exact raw Yahoo CADUSD=X daily bar for Wed 18 Nov 2026 (from the
# desk-intraday failure log). Close is above high by ~4e-5 raw, but
# rounds at nd=4 to o=0.6992 h=0.6993 l=0.6974 c=0.6993, which is consistent.
NOV18 = (
    0.6992322206497192,
    0.6993007063865662,
    0.6974133253097534,
    0.6993447542190552,
)
p = payload([('2026-11-18', *NOV18)])
bars = IW.bars_from_payload('CADUSD', p)
day = dt.date(2026, 11, 18)
chk('Nov 18 CADUSD raw Yahoo bar parses at nd=4', day in bars, bars)
if day in bars:
    b = bars[day]
    chk('Nov 18 rounded values are o=0.6992 h=0.6993 l=0.6974 c=0.6993',
        (b['open'], b['high'], b['low'], b['close']) == (0.6992, 0.6993, 0.6974, 0.6993), b)
    chk('CADUSD SPECS still 4dp', IW.SPECS['CADUSD'][1] == 4, IW.SPECS['CADUSD'])

# A clearly broken bar (low well above high) must still fail closed,
# including after rounding.
try:
    IW.bars_from_payload('CADUSD', payload([('2026-11-18', 0.70, 0.71, 0.80, 0.705)]))
    chk('low above high by a lot still raises', False, 'no error raised')
except RuntimeError as e:
    chk('low above high by a lot still raises', 'OHLC inconsistent' in str(e), str(e))

# Envelope repair (repair_from): DIA's actual 2 Dec 2026 bad bar
# (low $510.08 vs open $510.05) repairs in its own week + logs, and
# stays strict without repair_from or in a historical week. A gross
# inconsistency raises even in the current week.
DIA_BAD = payload([('2026-12-02', 510.05, 514.18, 510.08, 512.82)])
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    bars = IW.bars_from_payload('DIA', DIA_BAD, repair_from=dt.date(2026, 11, 30))
chk('DIA bad bar repairs in current week (low -> open print)',
    bars[dt.date(2026, 12, 2)]['low'] == 510.05, bars)
chk('repair logs a FALLBACK line', 'FALLBACK DIA: 2026-12-02' in buf.getvalue(), buf.getvalue())
for name, kw in [('without repair_from', {}),
                 ('historical week', {'repair_from': dt.date(2026, 12, 7)})]:
    try:
        IW.bars_from_payload('DIA', DIA_BAD, **kw)
        chk(f'DIA bad bar still raises {name}', False, 'no error raised')
    except RuntimeError as e:
        chk(f'DIA bad bar still raises {name}', 'OHLC inconsistent' in str(e), str(e))
try:
    IW.bars_from_payload('DIA', payload([('2026-12-02', 510.05, 514.18, 520.00, 512.82)]),
                         repair_from=dt.date(2026, 11, 30))
    chk('gross current-week inconsistency still raises', False, 'no error raised')
except RuntimeError as e:
    chk('gross current-week inconsistency still raises', 'OHLC inconsistent' in str(e), str(e))

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    bars = IW.bars_from_payload('DIA', payload([
        ('2026-12-21', 496.62, 498.0, 496.26, 497.38),
        ('2026-12-22', None, None, None, None),
        ('2026-12-23', 497.0, 499.0, 496.5, 498.0)]),
        repair_from=dt.date(2026, 12, 21))
chk('bracketed current-week null bar is skipped', set(bars) == {dt.date(2026, 12, 21), dt.date(2026, 12, 23)}, bars)
chk('null skip logs a FALLBACK line', 'FALLBACK DIA: 2026-12-22 null OHLC bar skipped' in buf.getvalue(), buf.getvalue())
for name, rows in [
        ('trailing null', [('2026-12-21', 496.62, 498.0, 496.26, 497.38), ('2026-12-22', None, None, None, None)]),
        ('historical null', [('2026-12-15', None, None, None, None), ('2026-12-21', 496.62, 498.0, 496.26, 497.38)])]:
    try:
        IW.bars_from_payload('DIA', payload(rows), repair_from=dt.date(2026, 12, 21))
        chk(f'{name} still raises', False, 'no error raised')
    except RuntimeError as e:
        chk(f'{name} still raises', 'null OHLC' in str(e), str(e))

print('INDICATOR_WEEKLY_OHLC TESTS', n, 'FAIL', f)
sys.exit(1 if f else 0)
