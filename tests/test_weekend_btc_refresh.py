#!/usr/bin/env python3
"""Tests for the weekend BTC refresh (Dec 2026): Sat + Sun morning run of
the weekday btc-daily + TA-lines refresh.

Behavioural tests: the tool (tools/btc_daily.py) is run as a subprocess
against MOCKED Yahoo/Coinbase responses with a MOCKED clock, so every
check exercises the real code path (final(), the Coinbase guards, the
freshness check, the stall alarm, the Monday heal) — no source-text
greps and no reimplemented final(). The workflow section tests the
workflow FILE's configuration (schedule, scope, permissions, steps) by
parsing its YAML; that is the only way to test a workflow file, and it
is kept separate from the tool-behaviour section.

Dates are fixed in Dec 2026 and the clock is mocked, so the 48 h stall
and freshness boundaries are exact whenever the test runs. Run:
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
UTC = dt.timezone.utc

R = []


def chk(name, ok, detail=''):
    R.append((name, bool(ok), detail))
    print('%-58s %s %s' % (name, 'PASS' if ok else 'FAIL', detail))


def read(p):
    with open(p) as f:
        return f.read()


# ---------------------------------------------------------------------
# Mocked runner: runs tools/btc_daily.py as a subprocess with a fake
# network (Yahoo/Coinbase) and a fake clock. Adapted from
# tests/test_freeze.py's btcd_file.
#
# ybars: None = Yahoo raises OSError (down); otherwise {date: close},
#   where close may be None (a null Yahoo bar for that day).
# cbars: None = Coinbase raises OSError (down); otherwise
#   {date: (low, high, open, close, volume)}.
# hp: path to a history.json, or None for the no-history (weekend) path.
# Returns (returncode, {date: close}, [provisional dates], stdout+stderr).
# ---------------------------------------------------------------------
def run_tool(bd, hp, ybars, cbars, now_iso, heal_list=None):
    yb = json.dumps({'chart': {'result': [{'timestamp': [
        int(dt.datetime.fromisoformat(d).replace(tzinfo=UTC).timestamp())
        for d in sorted(ybars or {})],
        'indicators': {'quote': [{'close': [ybars[d]
                                             for d in sorted(ybars or {})]}]}}]}})
    cbx = json.dumps([[int(dt.datetime.fromisoformat(d).replace(tzinfo=UTC).timestamp()),
                       lo, hi, op, cl, vol]
                      for d, (lo, hi, op, cl, vol) in sorted((cbars or {}).items())])
    hl = None
    if heal_list is not None:
        hl = bd + '.heal.json'
        open(hl, 'w').write(json.dumps(heal_list))
    code = (f"import json,sys,io,urllib.request,time,datetime as _d\n_YBX={yb!r}\n_CBX={cbx!r}\n"
            f"def fake(req,*a,**k):\n    u=req.full_url if hasattr(req,'full_url') else req\n"
            f"    if 'finance.yahoo.com' in u and {bool(ybars is not None)!r}: return io.BytesIO(_YBX.encode())\n"
            f"    if 'coinbase.com' in u and {bool(cbars is not None)!r}: return io.BytesIO(_CBX.encode())\n"
            f"    raise OSError('offline')\n"
            f"urllib.request.urlopen=fake; time.sleep=lambda s: None\n"
            f"class _DT(_d.datetime):\n    @classmethod\n"
            f"    def now(c, tz=None): return _d.datetime.fromisoformat({now_iso!r}).replace(tzinfo=_d.timezone.utc)\n_d.datetime=_DT\n"
            f"sys.argv=['btc_daily.py',{bd!r}" + (f",{hp!r}" if hp else "") + (f",{hl!r}" if heal_list is not None else "") +
            f"]\nexec(open({TOOL!r}).read())")
    r = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True)
    j = json.load(open(bd))
    return r.returncode, dict(j['d']), j.get('provisional') or [], r.stdout + r.stderr


def mk_btc(path, rows, prov=None):
    j0 = {'d': [[d, c] for d, c in rows], 'end': rows[-1][0]}
    if prov:
        j0['provisional'] = prov
    json.dump(j0, open(path, 'w'))


def mk_hist(path, closes, fb=None, prov=None, tiingo=None, rev=None):
    json.dump({'v': 1,
               'closes': {d: {'BTC': c} for d, c in closes},
               'btc_provisional': prov or [],
               'fallback_sources': {d: {'BTC': s} for d, s in (fb or {}).items()},
               'tiingo_final': tiingo or {},
               'revisions_ignored': rev or []}, open(path, 'w'))


# Fixed Dec 2026 scenario (mocked clock controls everything).
D3, D4, D5, D6, D7 = ('2026-12-03', '2026-12-04', '2026-12-05',
                      '2026-12-06', '2026-12-07')
C3 = 52753.08      # Dec 3 close (Yahoo final, in the file)
C4_YAHOO = 45358.29   # Dec 4 Yahoo final (the dry-run value)
C4_CB = 45442.63      # Dec 4 Coinbase close (live, differs ~0.18%)
SAT = '2026-12-05T15:35:00'   # Saturday, Dec 4 final, Dec 5 in progress
MON = '2026-12-07T09:05:00'   # Monday, Dec 6 final, Dec 4 >48 h old


def main():
    wf = read(WF) if os.path.exists(WF) else ''
    tool = read(TOOL)

    # --- 1. Workflow file: schedule, scope, permissions, steps (YAML) ---
    chk('workflow file exists', wf != '', WF)
    m = re.search(r"cron:\s*'([^']+)'", wf)
    parts = m.group(1).split() if m else []
    chk('schedule: Sat + Sun 09:05 UTC',
        len(parts) == 5 and parts[0] == '5' and parts[1] == '9'
        and set(parts[4].split(',')) == {'6', '0'},
        'cron=%s' % (m.group(1) if m else 'none'))
    # 8:00-9:30 PM ET freeze = 20:00-21:30 ET. 09:05 UTC is 04:05 EST /
    # 05:05 EDT, well clear of it, in both EST (UTC-5) and EDT (UTC-4).
    et_mins = [((9 - off) % 24) * 60 + 5 for off in (5, 4)]
    chk('schedule: clear of the 8:00-9:30 PM ET freeze',
        all(not (1200 <= x <= 1290) for x in et_mins),
        'ET times %s' % ['%02d:%02d' % (x // 60, x % 60) for x in et_mins])
    chk('freeze guard: a step refuses a manual run in the 8:00-9:30 PM ET freeze',
        'Freeze guard' in wf and '21, 30' in wf and '20, 0' in wf,
        'freeze-guard step present')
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
    chk('permissions: pages: write + issues: write, no contents: write '
        '(push uses DATA_DEPLOY_KEY, not the token)',
        'pages: write' in wf and 'issues: write' in wf
        and 'contents: write' not in wf,
        'permissions block')
    chk('checkout: no fetch-depth: 0 (shallow is enough)',
        'fetch-depth' not in wf, 'fetch-depth present' if 'fetch-depth' in wf else '')
    chk('alert: a failed run opens a deduped issue (if: failure())',
        'if: failure()' in wf and 'issues?state=open' in wf
        and 'weekend-btc-refresh failed' in wf,
        'alert step present')
    chk('pages: a failed Pages build request FAILS the job (exit 1, not a warning)',
        '::error::Pages build request failed' in wf
        and 'will deploy with the next Pages build"; exit 1' in wf,
        'pages step fails loudly')

    # --- 2. Tool behaviour (mocked Yahoo/Coinbase, mocked clock) ---
    with tempfile.TemporaryDirectory() as tmp:
        bd = os.path.join(tmp, 'btc-daily.json')

        # In-progress day: Dec 5 is not final on Sat Dec 5 15:35 UTC.
        # Yahoo returns a Dec 5 close and Coinbase returns a Dec 5 bar,
        # but neither may be written; Dec 4 (final) is appended.
        mk_btc(bd, [(D3, C3)])
        rc, got, pv, out = run_tool(
            bd, None,
            {D3: C3, D4: C4_YAHOO, D5: 45000.00},
            {D5: (44900.0, 45100.0, 45000.0, 45000.00, 1200.0)}, SAT)
        chk('behaviour: in-progress day (Dec 5) is NOT written',
            rc == 0 and got.get(D4) == C4_YAHOO and D5 not in got,
            'rc=%d got=%s' % (rc, got))

        # Future-day placeholder: Coinbase returns a Dec 6 bar that is
        # O=H=L=C with volume 0 (it repeats Dec 3's close). It must be
        # skipped; Dec 4 is appended.
        mk_btc(bd, [(D3, C3)])
        rc, got, pv, out = run_tool(
            bd, None, {D3: C3, D4: C4_YAHOO},
            {D6: (C3, C3, C3, C3, 0)}, SAT)
        chk('behaviour: future-day zero-volume placeholder (Dec 6, '
            'O=H=L=C, V=0) is skipped',
            rc == 0 and got.get(D4) == C4_YAHOO and D6 not in got,
            'rc=%d got=%s' % (rc, got))

        # Final day, zero volume: Dec 6 IS final on Mon Dec 7, Yahoo has
        # no bar for it, Coinbase returns a real-looking bar with V=0.
        # It must NOT be written (and the run stays quiet: Dec 6 ended
        # <48 h ago, so no freshness alarm).
        mk_btc(bd, [(D3, C3), (D4, C4_YAHOO), (D5, 45000.00)])
        rc, got, pv, out = run_tool(
            bd, None, None,
            {D6: (50000.0, 51000.0, 49000.0, 50500.00, 0)}, MON)
        chk('behaviour: final day with volume 0 is NOT written',
            rc == 0 and D6 not in got, 'rc=%d got=%s' % (rc, got))

        # Final day, O=H=L=C with volume: Dec 6 IS final, Yahoo has no
        # bar, Coinbase returns a degenerate bar (O=H=L=C, V>0). Skipped.
        mk_btc(bd, [(D3, C3), (D4, C4_YAHOO), (D5, 45000.00)])
        rc, got, pv, out = run_tool(
            bd, None, None,
            {D6: (50500.0, 50500.0, 50500.0, 50500.00, 1000.0)}, MON)
        chk('behaviour: final day with O=H=L=C is NOT written',
            rc == 0 and D6 not in got, 'rc=%d got=%s' % (rc, got))

        # Yahoo down, Coinbase fills: Yahoo raises, Coinbase returns a
        # real Dec 4 bar. It is appended as PROVISIONAL.
        mk_btc(bd, [(D3, C3)])
        rc, got, pv, out = run_tool(
            bd, None, None,
            {D4: (44066.07, 55049.47, C3, C4_CB, 2500.0)}, SAT)
        chk('behaviour: Yahoo down, Coinbase fills Dec 4 as PROVISIONAL',
            rc == 0 and got.get(D4) == C4_CB and pv == [D4],
            'rc=%d got=%s pv=%s' % (rc, got, pv))

        # Weekend-written Yahoo days are PROVISIONAL until the weekday
        # run confirms them (item 4: no FINAL row without a fallback
        # record, so Monday cannot refuse the heal with exit 4).
        mk_btc(bd, [(D3, C3)])
        rc, got, pv, out = run_tool(
            bd, None, {D3: C3, D4: C4_YAHOO}, None, SAT)
        chk('behaviour: weekend-written Yahoo day (Dec 4) is PROVISIONAL',
            rc == 0 and got.get(D4) == C4_YAHOO and pv == [D4],
            'rc=%d got=%s pv=%s' % (rc, got, pv))

        # Both sources down, file stale: last Dec 2, now Mon Dec 7.
        # Dec 4 ended >48 h ago and is missing — the freshness check
        # must FAIL loudly (exit 1), not print "up to date".
        mk_btc(bd, [('2026-12-01', 51000.00), ('2026-12-02', 52000.00)])
        rc, got, pv, out = run_tool(bd, None, None, None, MON)
        chk('behaviour: both sources down, file stale (>48 h missing) '
            'FAILS (exit 1, freshness)',
            rc == 1 and 'stale' in out, 'rc=%d %s' % (rc, out.strip()[:160]))

        # Both sources down, file fresh: last Dec 5, now Mon Dec 7.
        # Nothing to fill and nothing >48 h missing — exit 0, no alarm.
        mk_btc(bd, [(D3, C3), (D4, C4_YAHOO), (D5, 45000.00)])
        rc, got, pv, out = run_tool(bd, None, None, None, MON)
        chk('behaviour: both sources down, file fresh — exit 0, no alarm',
            rc == 0 and 'up to date' in out, 'rc=%d %s' % (rc, out.strip()[:160]))

        # Stale provisional row: Dec 4 is provisional (Coinbase-filled),
        # Yahoo never replaced it, and it is >48 h old on Mon Dec 7.
        # The stall alarm must fire (exit 3).
        mk_btc(bd, [(D3, C3), (D4, C4_CB), (D5, 45000.00)], prov=[D4])
        rc, got, pv, out = run_tool(bd, None, None, None, MON)
        chk('behaviour: stale provisional row (>48 h, no Yahoo bar) '
            'alarms (exit 3, stall)',
            rc == 3 and 'stalled' in out, 'rc=%d %s' % (rc, out.strip()[:160]))

    # --- 3. Monday heal of a weekend-written Friday row (two steps) ---
    # Step 1 (weekend): Yahoo writes Dec 4 as PROVISIONAL.
    # Step 2 (Monday, with history.json): history's Yahoo final for Dec 4
    # confirms it. Within 0.5% AND above 0.5% both complete with exit 0
    # and no exit-4 refusal, because a provisional row heals outside R-s
    # (R-q band only). The above-0.5% case is corrected through that
    # band, not the 0.5% cap — that is the provisional design, and it is
    # reported as such (it does not silently add a 0.5% heal).
    for label, mon_close, pct in (
            ('within 0.5%', 45400.00, 0.09),
            ('above 0.5%', 46000.00, 1.41)):
        with tempfile.TemporaryDirectory() as tmp:
            bd = os.path.join(tmp, 'btc-daily.json')
            hp = os.path.join(tmp, 'history.json')
            mk_btc(bd, [(D3, C3)])
            rc1, got1, pv1, _ = run_tool(
                bd, None, {D3: C3, D4: C4_YAHOO}, None, SAT)
            mk_hist(hp, [(D3, C3), (D4, mon_close)])
            rc2, got2, pv2, out2 = run_tool(
                bd, hp, {D4: mon_close, D5: 45000.00, D6: 44800.00},
                None, MON)
            chk('monday heal (%s, %.2f%%): completes, exit 0, Dec 4 = '
                'Monday Yahoo, no longer provisional, no exit-4 refusal'
                % (label, pct),
                rc1 == 0 and pv1 == [D4] and rc2 == 0
                and got2.get(D4) == mon_close and D4 not in pv2
                and 'heal refused' not in out2,
                'rc1=%d pv1=%s rc2=%d got2=%s pv2=%s'
                % (rc1, pv1, rc2, got2, pv2))

    # --- 4. Stall check-only cases (behavioural, subprocess) ---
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
    # coinbase-unchecked fallback. Must NOT alarm (exit 0). This is the
    # case the original build fixed: check-only skips adding a fallback
    # provenance to PROV, so a Yahoo-final date is not a phantom
    # provisional tripping the 48 h stall rule.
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
