#!/usr/bin/env python3
"""Tests for the weekend BTC refresh (Dec 2026): Sat + Sun morning run of
the weekday btc-daily + TA-lines refresh.

Pure Python, no network, no browser. The stall-check cases run
tools/btc_daily.py as a subprocess in --check-only mode (which never
fetches — it raises before any fetch — and reads only the local fixture
files). Dates are relative to today, so the 48 h stall boundaries are
exact whenever the test runs. Run:
python3 tests/test_weekend_btc_refresh.py   exit 0 = all pass
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WF = os.path.join(ROOT, '.github', 'workflows', 'weekend-btc-refresh.yml')
TOOL = os.path.join(ROOT, 'tools', 'btc_daily.py')

R = []


def chk(name, ok, detail=''):
    R.append((name, bool(ok), detail))
    print('%-58s %s %s' % (name, 'PASS' if ok else 'FAIL', detail))


def read(p):
    with open(p) as f:
        return f.read()


def cron_fields(text):
    """The workflow's schedule cron (minute hour dom month dow), or None."""
    m = re.search(r"cron:\s*'([^']+)'", text)
    if not m:
        return None
    parts = m.group(1).split()
    return parts if len(parts) == 5 else None


def final(d, now):
    """Same rule as tools/btc_daily.py: a UTC day is final 20 min after it ends."""
    return now >= dt.datetime(d.year, d.month, d.day,
                               tzinfo=dt.timezone.utc) + dt.timedelta(days=1, minutes=20)


def main():
    wf = read(WF) if os.path.exists(WF) else ''
    tool = read(TOOL)

    # --- 1. Weekend schedule: Sat + Sun, morning, clear of the freeze ---
    chk('workflow file exists', wf != '', WF)
    parts = cron_fields(wf)
    chk('schedule: has a 5-field cron',
        parts is not None, 'no cron line' if parts is None else '')
    minute, hour, _dom, _mon, dow = parts or ('', '', '', '', '')
    days = set(dow.split(',')) if dow else set()
    chk('schedule: runs Saturday and Sunday',
        '6' in days and '0' in days, 'dow=%s' % dow)
    chk('schedule: morning UTC (single fixed time)',
        hour.isdigit() and 0 <= int(hour) <= 11, 'hour=%s' % hour)
    # 8:00-9:30 PM ET freeze = 20:00-21:30 ET = 1200-1290 min after
    # midnight ET. The run's ET time (both EST UTC-5 and EDT UTC-4)
    # must be outside it.
    et_ok = False
    et_detail = 'no cron line'
    if hour.isdigit() and minute.isdigit():
        et_mins = [((int(hour) - off) % 24) * 60 + int(minute)
                   for off in (5, 4)]
        et_ok = all(not (1200 <= m <= 1290) for m in et_mins)
        et_detail = 'ET times %s' % ['%02d:%02d' % (m // 60, m % 60)
                                     for m in et_mins]
    chk('schedule: clear of the 8:00-9:30 PM ET freeze', et_ok, et_detail)

    # --- 2. Order + BTC-only scope ---
    btc_i = wf.find('tools/btc_daily.py')
    ta_i = wf.find('tools/ta_floor.py')
    chk('order: btc-daily built before the TA lines',
        0 <= btc_i < ta_i < wf.find('tools/ta_ma200.py'),
        'btc_daily@%d ta_floor@%d ta_ma200@%d' % (btc_i, ta_i,
                                                  wf.find('tools/ta_ma200.py')))
    m = re.search(r'git add ([^\n]+)', wf)
    added = set(m.group(1).split()) if m else set()
    chk('scope: commit adds exactly the three BTC files',
        added == {'assets/data/btc-daily.json',
                  'assets/data/ta-floor.json',
                  'assets/data/ta-ma200.json'},
        'added=%s' % sorted(added))
    invoked = set(re.findall(r'python3 tools/(\w+)\.py', wf))
    chk('scope: only BTC tools invoked (no recap/ledger/stocks)',
        bool(invoked) and invoked <= {'btc_daily', 'ta_floor', 'ta_ma200'},
        'invoked=%s' % sorted(invoked))
    m = re.search(r'python3 tools/btc_daily\.py([^\n]*)', wf)
    args = m.group(1).split() if m else []
    chk('scope: btc-daily runs WITHOUT history.json (stale Friday '
        'history.json would pause the refresh via hold_from)',
        args == ['assets/data/btc-daily.json'], 'args=%s' % args)

    # --- 3. Zero-volume / degenerate Coinbase bar guard ---
    cb_start = tool.find('# Coinbase backup')
    cb_end = tool.find('# P5:', cb_start)
    cb = tool[cb_start:cb_end]
    chk('guard: Coinbase loop skips in-progress / future-day bars',
        'if not final(k): continue' in cb, 'final(k) check present')
    chk('guard: Coinbase loop skips zero-volume bars',
        '(vol or 0) == 0' in cb, 'volume check present')
    chk('guard: Coinbase loop skips degenerate O=H=L=C bars',
        'lo == hi == op == cl' in cb, 'degenerate check present')
    chk('guard: Coinbase loop skips a missing close',
        'cl is None' in cb, 'None close check present')
    skip_i = cb.find('Coinbase degenerate bar skipped')
    assign_i = cb.find('bars[k.isoformat()] =')
    chk('guard: the skip runs before any bar is written',
        0 <= skip_i < assign_i, 'skip@%d assign@%d' % (skip_i, assign_i))
    # The observed bars (Sat Dec 5 2026): Coinbase returned a Dec 6 UTC
    # placeholder bar O=H=L=C=52753.08 volume 0 (it repeats Dec 3's
    # close), and a real Dec 4 bar. The guard must skip the first and
    # keep the second.
    def would_skip(op, hi, lo, cl, vol):
        return cl is None or (vol or 0) == 0 or (lo == hi == op == cl)
    chk('guard: observed Dec 6 placeholder bar (O=H=L=C=52753.08, V=0) '
        'would be skipped',
        would_skip(52753.08, 52753.08, 52753.08, 52753.08, 0))
    chk('guard: observed real Dec 4 bar (O=52753.08 H=55049.47 '
        'L=44066.07 C=45442.63, V>0) would be kept',
        not would_skip(52753.08, 55049.47, 44066.07, 45442.63, 2500.0))
    now_obs = dt.datetime(2026, 12, 5, 15, 35, tzinfo=dt.timezone.utc)
    chk('completed-days-only: Dec 6 is not final on Sat Dec 5 15:35 UTC',
        not final(dt.date(2026, 12, 6), now_obs))
    chk('completed-days-only: Dec 4 IS final on Sat Dec 5 15:35 UTC',
        final(dt.date(2026, 12, 4), now_obs))

    # --- 4. Stall check: no false alarm, true stall still alarms ---
    # Dates relative to today so the 48 h rule is exact on any run date.
    today = dt.datetime.now(dt.timezone.utc).date()
    D = today - dt.timedelta(days=4)      # >48 h after its UTC day ended
    D2 = today - dt.timedelta(days=1)     # recent, <48 h
    def btc_file(last, closes, prov):
        return {'v': 1, 'd': [[d.isoformat(), c] for d, c in closes],
                'provisional': prov}
    def hist_file(closes, fb):
        return {'v': 1, 'closes': {d.isoformat(): {'BTC': c}
                                   for d, c in closes},
                'btc_provisional': [],
                'fallback_sources': {d.isoformat(): {'BTC': s}
                                     for d, s in fb},
                'tiingo_final': {}, 'revisions_ignored': []}
    def check(btc, hist):
        with tempfile.TemporaryDirectory() as tmp:
            bf = os.path.join(tmp, 'btc-daily.json')
            hf = os.path.join(tmp, 'history.json')
            json.dump(btc, open(bf, 'w'))
            json.dump(hist, open(hf, 'w'))
            r = subprocess.run(
                [sys.executable, TOOL, bf, hf, '--check-only'],
                capture_output=True, text=True)
            return r.returncode, r.stdout + r.stderr
    closes = [(D - dt.timedelta(days=2), 59959.48),
              (D - dt.timedelta(days=1), 59535.66), (D, 59621.58)]
    # A: phantom provisional — btc-daily holds D as a final Yahoo value,
    # but the weekday-stale history.json still lists D as a
    # coinbase-unchecked fallback. Must NOT alarm (exit 0).
    rc, out = check(btc_file(D, closes, []),
                    hist_file([(D, 59621.58)], [(D, 'coinbase-unchecked')]))
    chk('stall check: stale fallback provenance for a Yahoo-final date '
        'does NOT alarm', rc == 0, 'rc=%d %s' % (rc, out.strip()[:160]))
    # B: true stall — D is genuinely provisional in btc-daily and >48 h
    # old, with nothing to heal it. Must STILL alarm (exit 3).
    rc, out = check(btc_file(D, closes, [D.isoformat()]), hist_file([], []))
    chk('stall check: genuine >48 h provisional still alarms',
        rc == 3, 'rc=%d %s' % (rc, out.strip()[:160]))
    # C: clean recent run — no provisional, recent last date. No alarm.
    closes2 = [(D2 - dt.timedelta(days=1), 59535.66), (D2, 59621.58)]
    rc, out = check(btc_file(D2, closes2, []),
                    hist_file([(D2, 59621.58)], []))
    chk('stall check: clean recent run does not alarm',
        rc == 0, 'rc=%d %s' % (rc, out.strip()[:160]))

    bad = [x for x in R if not x[1]]
    print('\n%d checks, %d failed' % (len(R), len(bad)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
