#!/usr/bin/env python3
"""Tests for the weekend BTC refresh (Dec 2026): Sat + Sun morning run of
the weekday btc-daily + TA-lines refresh.

Behavioural tests: the tool (tools/btc_daily.py) is run as a subprocess
against MOCKED Yahoo/Coinbase responses with a MOCKED clock, so every
check exercises the real code path (final(), the Coinbase guards, the
freshness check, the stall alarm, the Monday heal) — no source-text
greps and no reimplemented final(). The workflow section parses the
workflow YAML (structure, not text) and RUNS its pieces: the freeze guard
(tools/weekend_freeze_guard.py, mocked clock) and the commit step's BTC-only
scope guard (in a throwaway git repo). GB weekend fixes (Dec 2026): Sat ->
Sun -> Mon sequence, 2% provisional-heal cap, any-final-day freshness alarm,
freeze refusal without a failure alert.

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

import yaml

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
            f"sys.argv=['btc_daily.py',{bd!r}" + (f",{hp!r}" if hp else "") + (f",'--heal-list',{hl!r}" if heal_list is not None else "") +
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
C5 = 42857.13         # Dec 5 (Sat) close used in the sequence
SAT = '2026-12-05T09:05:00'   # Saturday cron time: Dec 4 final, Dec 5 in progress
SUN = '2026-12-06T09:05:00'   # Sunday cron time: Dec 5 final, Dec 6 in progress
MON = '2026-12-07T09:05:00'   # Monday: Dec 6 final
MON_WD = '2026-12-07T09:01:00'   # Monday weekday (history.json) run
GUARD = os.path.join(ROOT, 'tools', 'weekend_freeze_guard.py')
BTC3 = {'assets/data/btc-daily.json', 'assets/data/btc-meta.json',
        'assets/data/ta-floor.json', 'assets/data/ta-ma200.json'}  # + tiny home summary, same btc_daily run


def guard(now_iso):
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, 'out')
        open(out, 'w').close()
        r = subprocess.run([sys.executable, GUARD, '--now', now_iso],
                           capture_output=True, text=True,
                           env=dict(os.environ, GITHUB_OUTPUT=out))
        return r.returncode, open(out).read().strip(), r.stdout + r.stderr


def scope_guard(push_run, change):
    """Run the commit step's script up to (not incl.) `git commit` in a temp repo."""
    pre = push_run.split('git commit', 1)[0] + '\necho REACHED_COMMIT\n'
    with tempfile.TemporaryDirectory() as tmp:
        sh = lambda *a: subprocess.run(list(a), cwd=tmp, capture_output=True, text=True)
        sh('git', 'init', '-q'); sh('git', 'config', 'user.email', 't@t'); sh('git', 'config', 'user.name', 't')
        os.makedirs(os.path.join(tmp, 'assets', 'data'))
        for f in sorted(BTC3) + ['assets/data/prices.json']:
            open(os.path.join(tmp, f), 'w').write('{}')
        sh('git', 'add', '-A'); sh('git', 'commit', '-qm', 'base')
        change(tmp)
        r = subprocess.run(['bash', '-c', pre], cwd=tmp, capture_output=True, text=True,
                           env=dict(os.environ, GITHUB_OUTPUT=os.path.join(tmp, '.o')))
        return r.returncode, r.stdout + r.stderr


def main():
    wf = read(WF) if os.path.exists(WF) else ''
    Y = yaml.safe_load(wf) if wf else {}
    on = Y.get(True, Y.get('on', {})) or {}
    job = (Y.get('jobs') or {}).get('weekend-btc', {})
    steps = job.get('steps', [])
    byname = lambda sub: next((i for i, s_ in enumerate(steps) if sub in (s_.get('name') or '')), -1)

    # --- 1. Workflow file (parsed YAML + executed pieces) ---
    chk('workflow file exists and parses', bool(steps), WF)
    sched = [c.get('cron') for c in on.get('schedule') or []]
    chk('schedule: exactly Sat + Sun 09:05 UTC; dispatch allowed; no push trigger',
        sched == ['5 9 * * 6,0'] and 'workflow_dispatch' in on and 'push' not in on, 'on=%s' % on)
    chk('permissions: top-level {} and job = pages: write + issues: write only',
        Y.get('permissions') == {} and job.get('permissions') == {'pages': 'write', 'issues': 'write'},
        'job perms=%s' % job.get('permissions'))
    co = steps[0] if steps else {}
    chk('checkout: pinned SHA, ref main, DATA_DEPLOY_KEY ssh key, shallow (no fetch-depth)',
        re.fullmatch(r'actions/checkout@[0-9a-f]{40}', co.get('uses', '')) is not None
        and (co.get('with') or {}).get('ref') == 'main'
        and (co.get('with') or {}).get('ssh-key') == '${{ secrets.DATA_DEPLOY_KEY }}'
        and 'fetch-depth' not in (co.get('with') or {}), co)
    fi = byname('Freeze guard')
    chk('freeze guard: step 2, id freeze, runs tools/weekend_freeze_guard.py',
        fi == 1 and steps[fi].get('id') == 'freeze'
        and steps[fi].get('run', '').strip() == 'python3 tools/weekend_freeze_guard.py', steps[fi] if fi >= 0 else None)
    ai = byname('Alert')
    gated = [s_.get('name') for s_ in steps[fi + 1:] if s_ is not steps[ai]
             and "steps.freeze.outputs.ok == '1'" not in str(s_.get('if', ''))] if fi >= 0 else ['?']
    chk("freeze guard: every later step is gated on steps.freeze.outputs.ok == '1'", not gated, 'ungated=%s' % gated)
    chk('alert: last step, if: failure(), deduped by open-issue title',
        ai == len(steps) - 1 and steps[ai].get('if') == 'failure()'
        and 'issues?state=open' in steps[ai].get('run', ''), steps[ai].get('if') if ai >= 0 else None)
    runs = [(i, l.strip()) for i, s_ in enumerate(steps) for l in (s_.get('run') or '').splitlines()]
    py = [(i, l) for i, l in runs if l.startswith('python3 tools/')]
    chk('scope: only btc_daily, ta_floor, ta_ma200 (+ the freeze guard) are invoked',
        {l.split()[1] for _, l in py} == {'tools/weekend_freeze_guard.py', 'tools/btc_daily.py', 'tools/ta_floor.py', 'tools/ta_ma200.py'},
        sorted({l.split()[1] for _, l in py}))
    bd_ = [(i, l) for i, l in py if l.split()[1] == 'tools/btc_daily.py']
    ta_ = [i for i, l in py if l.split()[1] in ('tools/ta_floor.py', 'tools/ta_ma200.py')]
    chk('btc-daily runs once, WITHOUT history.json, before the TA lines',
        len(bd_) == 1 and bd_[0][1] == 'python3 tools/btc_daily.py assets/data/btc-daily.json'
        and ta_ and all(bd_[0][0] < i for i in ta_), bd_)
    pi = byname('Commit + push')
    push_run = steps[pi].get('run', '') if pi >= 0 else ''
    adds = [l for _, l in runs if l.startswith('git add ')]
    chk('commit: git add exactly the BTC files (incl. btc-meta); push without force',
        len(adds) == 1 and set(adds[0].split()[2:]) == BTC3 and '--force' not in push_run and ' -f ' not in push_run, adds)
    def wr(rel, txt='{"x":1}'):
        return lambda t: open(os.path.join(t, rel), 'w').write(txt)
    rc, out = scope_guard(push_run, wr('assets/data/btc-daily.json'))
    chk('scope guard (executed): only btc-daily changed -> proceeds to commit', rc == 0 and 'REACHED_COMMIT' in out, out.strip()[-120:])
    rc, out = scope_guard(push_run, lambda t: (wr('assets/data/btc-daily.json')(t), wr('assets/data/prices.json')(t)))
    chk('scope guard (executed): prices.json also changed -> refuses (exit 1)', rc == 1 and 'UNEXPECTED' in out, out.strip()[-120:])
    rc, out = scope_guard(push_run, wr('stray.txt'))
    chk('scope guard (executed): untracked stray file -> refuses (exit 1)', rc == 1 and 'UNEXPECTED' in out, out.strip()[-120:])
    rc, out = scope_guard(push_run, lambda t: None)
    chk('scope guard (executed): nothing changed -> "no BTC change", exit 0, no commit', rc == 0 and 'no BTC change' in out and 'REACHED_COMMIT' not in out, out.strip()[-120:])
    gi = byname('Pages build')
    chk('pages: gated on freeze ok AND pushed; a failed request exits 1 (then the alert fires)',
        gi >= 0 and "steps.push.outputs.pushed == '1'" in str(steps[gi].get('if')) and 'exit 1' in steps[gi].get('run', '').splitlines()[-1], steps[gi].get('if') if gi >= 0 else None)

    # Freeze guard (executed, mocked clock): 20:00 <= ET < 21:30, EST and EDT.
    for now_iso, want, lab in (('2026-12-06T01:00:00+00:00', '0', 'EST 20:00 (start)'),
                               ('2026-12-06T02:29:00+00:00', '0', 'EST 21:29'),
                               ('2026-12-06T00:59:00+00:00', '1', 'EST 19:59'),
                               ('2026-12-06T02:30:00+00:00', '1', 'EST 21:30 (end, exclusive)'),
                               ('2026-07-11T00:30:00+00:00', '0', 'EDT 20:30'),
                               ('2026-07-11T01:31:00+00:00', '1', 'EDT 21:31'),
                               ('2026-12-06T09:05:00+00:00', '1', 'cron 09:05 UTC (04:05 EST)'),
                               ('2026-07-11T09:05:00+00:00', '1', 'cron 09:05 UTC (05:05 EDT)')):
        rc, o, txt = guard(now_iso)
        chk('freeze guard (executed): %s -> %s, exit 0' % (lab, 'skip (ok=0, no alert)' if want == '0' else 'proceed (ok=1)'),
            rc == 0 and o == 'ok=' + want, 'rc=%d out=%s' % (rc, o))
    rc, o, txt = guard('garbage')
    chk('freeze guard (executed): bad --now -> exit 2 (a real error still fails + alerts)', rc == 2 and o == '', 'rc=%d' % rc)

    # --- 2. Tool behaviour (mocked Yahoo/Coinbase, mocked clock) ---
    with tempfile.TemporaryDirectory() as tmp:
        bd = os.path.join(tmp, 'btc-daily.json')
        hp = os.path.join(tmp, 'history.json')

        mk_btc(bd, [(D3, C3)])
        rc, got, pv, out = run_tool(bd, None, {D3: C3, D4: C4_YAHOO, D5: 45000.00},
                                    {D5: (44900.0, 45100.0, 45000.0, 45000.00, 1200.0)}, SAT)
        chk('behaviour: Sat 09:05 — Dec 4 appended PROVISIONAL, in-progress Dec 5 NOT written, no freshness alarm',
            rc == 0 and got.get(D4) == C4_YAHOO and D5 not in got and pv == [D4], 'rc=%d got=%s pv=%s' % (rc, got, pv))

        mk_btc(bd, [(D3, C3)])
        rc, got, pv, out = run_tool(bd, None, {D3: C3, D4: C4_YAHOO}, {D6: (C3, C3, C3, C3, 0)}, SAT)
        chk('behaviour: future-day zero-volume placeholder (Dec 6, O=H=L=C, V=0) is skipped',
            rc == 0 and got.get(D4) == C4_YAHOO and D6 not in got, 'rc=%d got=%s' % (rc, got))

        for lab, bar in (('volume 0', (50000.0, 51000.0, 49000.0, 50500.00, 0)),
                         ('O=H=L=C', (50500.0, 50500.0, 50500.0, 50500.00, 1000.0))):
            mk_btc(bd, [(D3, C3), (D4, C4_YAHOO), (D5, 45000.00)])
            raw0 = open(bd).read()
            rc, got, pv, out = run_tool(bd, None, None, {D6: bar}, MON)
            chk('behaviour: final Dec 6 with only a Coinbase %s bar — NOT written, freshness alarm (exit 1), file untouched' % lab,
                rc == 1 and D6 not in got and 'stale' in out and open(bd).read() == raw0, 'rc=%d got=%s' % (rc, got))

        mk_btc(bd, [(D3, C3)])
        rc, got, pv, out = run_tool(bd, None, None, {D4: (44066.07, 55049.47, C3, C4_CB, 2500.0)}, SAT)
        chk('behaviour: Yahoo down, Coinbase fills Dec 4 as PROVISIONAL',
            rc == 0 and got.get(D4) == C4_CB and pv == [D4], 'rc=%d got=%s pv=%s' % (rc, got, pv))

        # Freshness: ANY final UTC day missing (20-min grace), not only >48 h.
        mk_btc(bd, [(D3, C3)])
        raw0 = open(bd).read()
        rc, got, pv, out = run_tool(bd, None, None, None, SAT)
        chk('freshness: both sources down at Sat 09:05, Dec 4 (final) missing -> exit 1, file untouched',
            rc == 1 and 'stale' in out and D4 in out and open(bd).read() == raw0, 'rc=%d %s' % (rc, out.strip()[-160:]))
        mk_btc(bd, [(D3, C3)])
        rc, got, pv, out = run_tool(bd, None, {D3: C3, D4: C4_YAHOO, D5: None}, None, SUN)
        chk('freshness: Sun 09:05, Yahoo has Dec 4 but a null Dec 5, Coinbase down -> exit 1 (Dec 5 missing), file untouched',
            rc == 1 and 'stale' in out and D5 in out and open(bd).read() == raw0, 'rc=%d %s' % (rc, out.strip()[-160:]))
        rc, got, pv, out = run_tool(bd, None, None, None, '2026-12-05T00:15:00')
        chk('freshness: 00:15 UTC (inside the 20-min grace) Dec 4 not final yet -> exit 0, no alarm',
            rc == 0 and 'stale' not in out, 'rc=%d %s' % (rc, out.strip()[-120:]))
        rc, got, pv, out = run_tool(bd, None, None, None, '2026-12-05T00:21:00')
        chk('freshness: 00:21 UTC (grace over) Dec 4 final and missing -> exit 1',
            rc == 1 and 'stale' in out, 'rc=%d' % rc)
        mk_btc(bd, [(D3, C3), (D4, C4_YAHOO), (D5, 45000.00), (D6, 44800.00)])
        rc, got, pv, out = run_tool(bd, None, None, None, MON)
        chk('freshness: both sources down but every final day present -> exit 0, no alarm',
            rc == 0 and 'up to date' in out, 'rc=%d %s' % (rc, out.strip()[-120:]))
        mk_btc(bd, [(D3, C3)])
        mk_hist(hp, [(D3, C3), (D4, C4_YAHOO)], fb={D4: 'coinbase-unchecked'})
        rc, got, pv, out = run_tool(bd, hp, {D3: C3, D4: C4_YAHOO}, None, '2026-12-05T01:30:00')   # Fri-evening ET recap run (Sat 00-01:59 UTC cron), <48 h
        chk('freshness: weekday (history.json) run paused by hold_from does NOT trip the freshness alarm',
            rc == 0 and 'stale' not in out and 'paused' in out, 'rc=%d %s' % (rc, out.strip()[-160:]))

        mk_btc(bd, [(D3, C3), (D4, C4_CB), (D5, 45000.00)], prov=[D4])
        rc, got, pv, out = run_tool(bd, None, None, None, MON)
        chk('behaviour: stale provisional row (>48 h, no Yahoo bar) alarms (exit 3 takes precedence)',
            rc == 3 and 'stalled' in out, 'rc=%d %s' % (rc, out.strip()[:160]))
        mk_btc(bd, [(D3, C3), (D4, C4_YAHOO), (D5, C5)], prov=[D4, D5])
        rc, got, pv, out = run_tool(bd, None, {D4: C4_YAHOO, D5: C5, D6: 44800.0}, None, '2026-12-07T10:00:00')
        chk('behaviour: provisional >48 h that Yahoo HAS published is waiting for the weekday confirm, not a stall',
            rc == 0 and 'stalled' not in out and pv == [D4, D5, D6], 'rc=%d pv=%s %s' % (rc, pv, out.strip()[-120:]))

    # --- 3. Sat -> Sun -> Mon sequence (GB weekend fixes) ---
    def seq(mon_d4, mon_d5):
        with tempfile.TemporaryDirectory() as tmp:
            bd = os.path.join(tmp, 'btc-daily.json'); hp = os.path.join(tmp, 'history.json')
            mk_btc(bd, [(D3, C3)])
            s1 = run_tool(bd, None, {D3: C3, D4: C4_YAHOO, D5: 44000.0}, None, SAT)
            s2 = run_tool(bd, None, {D4: C4_YAHOO, D5: C5, D6: 41500.0}, None, SUN)
            raw2 = open(bd).read()
            mk_hist(hp, [(D3, C3), (D4, mon_d4)])
            s3 = run_tool(bd, hp, {D4: mon_d4, D5: mon_d5, D6: 41000.0}, None, MON_WD)
            return s1, s2, s3, raw2, open(bd).read()
    s1, s2, s3, raw2, raw3 = seq(45400.00, 42900.00)
    chk('sequence Sat: Dec 4 appended PROVISIONAL', s1[0] == 0 and s1[1].get(D4) == C4_YAHOO and s1[2] == [D4], s1[:3])
    chk('sequence Sun: Dec 5 appended, Dec 4 AND Dec 5 still PROVISIONAL (Sunday never confirms)',
        s2[0] == 0 and s2[1].get(D5) == C5 and s2[2] == [D4, D5], s2[:3])
    chk('sequence Mon (weekday, history.json): Dec 4 heals to history (+0.09%), Dec 5 to Yahoo (+0.10%), both confirmed, Dec 6 appended, exit 0',
        s3[0] == 0 and s3[1].get(D4) == 45400.00 and s3[1].get(D5) == 42900.00 and s3[1].get(D6) == 41000.0 and not s3[2] and 'heal refused' not in s3[3],
        (s3[0], s3[2], s3[3].strip()[-160:]))
    s1, s2, s3, raw2, raw3 = seq(45358.29, C5)
    chk('sequence Mon: unchanged values -> plain confirmation (no heal), exit 0', s3[0] == 0 and not s3[2] and 'HEALED' not in s3[3], (s3[0], s3[2]))
    s1, s2, s3, raw2, raw3 = seq(round(C4_YAHOO * 1.019, 2), C5)
    chk('sequence Mon: history Dec 4 +1.9% (inside the 2% cap) -> healed, exit 0', s3[0] == 0 and s3[1].get(D4) == round(C4_YAHOO * 1.019, 2), (s3[0], s3[3].strip()[-120:]))
    s1, s2, s3, raw2, raw3 = seq(round(C4_YAHOO * 1.03, 2), C5)
    chk('sequence Mon: history Dec 4 +3% (above the 2% cap) -> refused, exit 4, file byte-identical (rows kept provisional)',
        s3[0] == 4 and 'heal refused' in s3[3] and raw3 == raw2, (s3[0], s3[3].strip()[-160:]))
    s1, s2, s3, raw2, raw3 = seq(45358.29, round(C5 * 1.87, 2))
    chk('sequence Mon: Yahoo revises Saturday\'s Dec 5 to 1.87x (inside the old 0.5x-2x band) -> refused, exit 4, file byte-identical',
        s3[0] == 4 and 'heal refused' in s3[3] and raw3 == raw2, (s3[0], s3[3].strip()[-160:]))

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

    with tempfile.TemporaryDirectory() as tmp:
        bd = os.path.join(tmp, 'btc-daily.json'); hp = os.path.join(tmp, 'history.json')
        mk_btc(bd, [('2026-12-18', 45702.83), ('2026-12-19', 46000.0)], prov=['2026-12-18'])
        mk_hist(hp, [('2026-12-18', 45696.65)], fb={'2026-12-18': 'coinbase-unchecked'},
                tiingo={'2026-12-18': {'BTC': 45696.65}})
        rc, rows, prov, out = run_tool(bd, hp, {'2026-12-18': 45702.83, '2026-12-19': 46000.0}, None, '2026-12-21T13:00:00')
        chk('tiingo-confirmed existing provisional row aligns to history value',
            rc == 0 and rows.get('2026-12-18') == 45696.65 and '2026-12-18' in prov, out.strip()[:160])
        rc, rows, prov, out = run_tool(bd, hp, {'2026-12-18': 45702.83, '2026-12-19': 46000.0}, None, '2026-12-21T13:05:00')
        chk('tiingo-confirmed second run stays at history value',
            rc == 0 and rows.get('2026-12-18') == 45696.65 and '2026-12-18' in prov, out.strip()[:160])

    bad = [x for x in R if not x[1]]
    print('\n%d checks, %d failed' % (len(R), len(bad)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
