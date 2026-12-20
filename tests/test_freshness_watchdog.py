#!/usr/bin/env python3
"""Tests for tools/freshness_watchdog.py (19 Dec 2026).

Pure Python, no network: synthetic datasets in a temp dir, fixed --now,
dispatch/active-run injected. Run:
python3 tests/test_freshness_watchdog.py   exit 0 = all pass
"""
import argparse
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                '..', 'tools'))
import freshness_watchdog as FW

R = []


def chk(name, ok, detail=''):
    R.append((name, bool(ok), detail))
    print('%-62s %s %s' % (name, 'PASS' if ok else 'FAIL', detail))


# Fri 2026-12-18 18:00 ET = 23:00Z. Expected session Fri 18th.
FRI_EVE = '2026-12-18T23:00:00Z'
# Sat 2026-12-19 12:00 ET.
SAT = '2026-12-19T17:00:00Z'
# Tue 2026-12-22 18:00 ET (Mon+Tue sessions should be published).
TUE_EVE = '2026-12-22T23:00:00Z'
# Tue 2026-12-22 16:37 ET (inside the desk-intraday final window 16:15-16:45).
TUE_FINAL = '2026-12-22T21:37:00Z'
# Tue 2026-12-22 08:07 ET (watchdog morning tick, outside the final window).
TUE_AM = '2026-12-22T13:07:00Z'
# Thu 2026-12-24 early close, 13:22 ET (inside 13:15-13:30 final window).
EARLY_FINAL = '2026-12-24T18:22:00Z'


def make_data(root, asof='2026-12-18', btc_end='2026-12-18',
              opens='2026-12-18T23:00:00Z'):
    def w(name, obj):
        with open(os.path.join(root, name), 'w') as f:
            json.dump(obj, f)
    w('screener-pack.json', {'asOf': asof})
    w('cmp-daily.json', {'asOf': asof})
    w('ind-daily-wti.json', {'asOf': asof})
    w('ind-daily-vix.json', {'asOf': asof})
    w('stock-weekly-TSLA.json', {'asOf': asof})
    w('stock-weekly-MSTR.json', {'asOf': asof})
    w('btc-meta.json', {'end': btc_end})
    w('ta-ma200.json', {'dataThrough': btc_end})
    w('ta-floor.json', {'dataThrough': btc_end})
    w('opens.json', {'updated': opens})


def args_for(root, now, execute=False, health=None):
    return argparse.Namespace(
        execute=execute, now=now, data_dir=root, health=health,
        state=os.path.join(root, 'state.json'),
        repo='Schadhaxx/paperstreetbtc', json_out=None)


def stale_names(report):
    return sorted(f['dataset'] for f in report['findings'] if f['stale'])


def main():
    tmp = tempfile.mkdtemp(prefix='freshness-test-')

    # 1. Fresh Friday evening: nothing stale, no actions/failures.
    make_data(tmp)
    rep = FW.run(args_for(tmp, FRI_EVE))
    chk('fresh Fri eve: nothing stale', stale_names(rep) == [], str(stale_names(rep)))
    chk('fresh Fri eve: no failures', rep['failures'] == [])

    # 2. Saturday noon, Friday data: still fresh (weekend expects Fri;
    #    BTC end Fri is within UTC today-2).
    rep = FW.run(args_for(tmp, SAT))
    chk('Sat noon Fri data: nothing stale', stale_names(rep) == [], str(stale_names(rep)))

    # 3. Tuesday evening still on Friday data: session datasets stale
    #    (>1 session behind), BTC stale, opens stale (>4d? Fri 18:00 ET
    #    to Tue 18:00 ET is exactly 4d -> not stale; boundary pinned).
    rep = FW.run(args_for(tmp, TUE_EVE))
    names = stale_names(rep)
    chk('Tue eve Fri data: session+BTC stale',
        'screener-pack.json' in names and 'stock-weekly-*.json' in names
        and 'btc-meta.json' in names and 'ta-ma200.json' in names, str(names))
    chk('opens exactly 4d: not stale', 'opens.json' not in names, str(names))

    # 4. Holiday grace: Monday evening with Friday data = 1 session
    #    behind expected (Mon) -> not stale.
    rep = FW.run(args_for(tmp, '2026-12-21T23:00:00Z'))
    chk('Mon eve Fri data: holiday grace, session fresh',
        'screener-pack.json' not in stale_names(rep), str(stale_names(rep)))

    # 5. Dry-run stale: would-dispatch actions, no failures, state file
    #    not written.
    rep = FW.run(args_for(tmp, TUE_EVE))
    chk('dry-run stale: would-dispatch, no failure',
        any('would re-dispatch' in a for a in rep['actions'])
        and rep['failures'] == [], str(rep['actions']))
    chk('dry-run: state not written',
        not os.path.exists(os.path.join(tmp, 'state.json')))

    # 6. Execute stale with injected dispatch: prices + desk-intraday +
    #    ta-lines-refresh dispatched once each (deduped per workflow),
    #    state persisted, no failures (alert only if heal fails).
    #    Run at TUE_FINAL: desk-intraday.yml is only dispatched inside its
    #    final window (outside it the watchdog waits, see tests 20-23).
    #    Data is Thu 17th: before 17:30 ET the expected session is Mon
    #    21st, so Thu (not Fri) is what makes stock-weekly >1 session behind.
    make_data(tmp, asof='2026-12-17', btc_end='2026-12-17',
              opens='2026-12-17T23:00:00Z')
    calls = []
    rep = FW.run(args_for(tmp, TUE_FINAL, execute=True), token='x',
                 dispatch_fn=lambda r, w, t: calls.append(w),
                 active_fn=lambda r, w, t: False)
    chk('execute stale: one dispatch per workflow',
        sorted(calls) == ['desk-intraday.yml', 'prices.yml', 'ta-lines-refresh.yml'],
        str(calls))
    chk('execute stale: no failures', rep['failures'] == [])
    state = json.load(open(os.path.join(tmp, 'state.json')))
    chk('execute stale: state records dispatches',
        sorted(state['dispatches']) == sorted(calls), str(state))

    # 7. Cooldown: same stale data 10 min later -> no second dispatch,
    #    still no failure.
    calls2 = []
    rep = FW.run(args_for(tmp, '2026-12-22T21:47:00Z', execute=True), token='x',
                 dispatch_fn=lambda r, w, t: calls2.append(w),
                 active_fn=lambda r, w, t: False)
    chk('cooldown: no re-dispatch, no failure',
        calls2 == [] and rep['failures'] == [], str(rep['actions']))

    # 8. Cap exhausted: 2 dispatches today, cooldown passed, still
    #    stale -> failure (the alert).
    with open(os.path.join(tmp, 'state.json'), 'w') as f:
        json.dump({'kill_switch': False, 'dispatches': {
            'prices.yml': ['2026-12-22T14:00:00Z', '2026-12-22T20:00:00Z'],
            'desk-intraday.yml': ['2026-12-22T14:00:00Z', '2026-12-22T20:00:00Z'],
            'ta-lines-refresh.yml': ['2026-12-22T14:00:00Z', '2026-12-22T20:00:00Z']}}, f)
    rep = FW.run(args_for(tmp, TUE_FINAL, execute=True), token='x',
                 dispatch_fn=lambda r, w, t: calls.append(w),
                 active_fn=lambda r, w, t: False)
    chk('cap exhausted: failures raised (alert)',
        len(rep['failures']) == 3
        and all('exhausted' in x for x in rep['failures']), str(rep['failures']))

    # 9. Dispatch API failure -> failure. No token -> failure.
    os.remove(os.path.join(tmp, 'state.json'))
    def boom(r, w, t):
        raise RuntimeError('HTTP 403')
    rep = FW.run(args_for(tmp, TUE_FINAL, execute=True), token='x',
                 dispatch_fn=boom, active_fn=lambda r, w, t: False)
    chk('dispatch failure: failures raised',
        len(rep['failures']) == 3, str(rep['failures']))
    rep = FW.run(args_for(tmp, TUE_FINAL, execute=True), token=None)
    chk('no token: failures raised', len(rep['failures']) == 3, str(rep['failures']))

    # 10. Run already in flight -> skip dispatch, no failure.
    calls3 = []
    rep = FW.run(args_for(tmp, TUE_FINAL, execute=True), token='x',
                 dispatch_fn=lambda r, w, t: calls3.append(w),
                 active_fn=lambda r, w, t: True)
    chk('run in flight: no dispatch, no failure',
        calls3 == [] and rep['failures'] == [], str(rep['actions']))

    # 11. Kill switch: report only, no dispatch, no failure, state kept.
    with open(os.path.join(tmp, 'state.json'), 'w') as f:
        json.dump({'kill_switch': True, 'dispatches': {}}, f)
    rep = FW.run(args_for(tmp, TUE_FINAL, execute=True), token='x',
                 dispatch_fn=lambda r, w, t: calls3.append(w),
                 active_fn=lambda r, w, t: False)
    chk('kill switch: report only',
        calls3 == [] and rep['failures'] == []
        and any('kill_switch' in a for a in rep['actions']), str(rep['actions']))
    os.remove(os.path.join(tmp, 'state.json'))

    # 12. health.json: stale last_run inside fetch window (Fri 12:00 ET,
    #     last_run 3h old) -> stale, prices owner. Fresh data otherwise:
    #     asOf Thu (expected Thu before 17:30), BTC end Thu.
    make_data(tmp, asof='2026-12-17', btc_end='2026-12-17',
              opens='2026-12-18T00:00:00Z')
    health = os.path.join(tmp, 'health.json')
    with open(health, 'w') as f:
        json.dump({'last_run': '2026-12-18T14:00:00Z', 'status': 'ok',
                   'symbols': {}, 'alerts': []}, f)
    rep = FW.run(args_for(tmp, '2026-12-18T17:00:00Z', health=health))
    chk('health stale in window: flagged, prices owner',
        any(f['dataset'] == 'health.json' and f['stale']
            and f['workflow'] == 'prices.yml' for f in rep['findings']),
        str(rep['findings'][0]))

    # 13. Same stale health outside window (Sat) -> not stale.
    rep = FW.run(args_for(tmp, SAT, health=health))
    chk('health old on Sat: not stale',
        not any(f['dataset'] == 'health.json' and f['stale']
                for f in rep['findings']))

    # 14. Health hold + error alert: surfaced, never dispatched.
    with open(health, 'w') as f:
        json.dump({'last_run': '2026-12-18T16:55:00Z', 'status': 'hold',
                   'hold_reason': 'validation', 'symbols': {},
                   'alerts': [{'type': 'recap_stalled', 'severity': 'error',
                               'since': '2026-12-15'}]}, f)
    rep = FW.run(args_for(tmp, '2026-12-18T17:00:00Z', health=health))
    chk('health hold/alert: surfaced, no workflow',
        any(f['dataset'] == 'health.json status' and f['workflow'] is None
            for f in rep['findings'])
        and any(f['dataset'] == 'health.json alert' for f in rep['findings']))

    # 15. Missing dataset file counts stale; missing health in window too.
    os.remove(os.path.join(tmp, 'screener-pack.json'))
    rep = FW.run(args_for(tmp, '2026-12-18T17:00:00Z',
                          health=os.path.join(tmp, 'nope.json')))
    names = stale_names(rep)
    chk('missing pack + missing health in window: stale',
        'screener-pack.json' in names and 'health.json' in names, str(names))

    # 16. Weekend BTC owner is weekend-btc-refresh.
    make_data(tmp, asof='2026-12-18', btc_end='2026-12-15')
    rep = FW.run(args_for(tmp, SAT))
    chk('Sat stale BTC: weekend workflow owner',
        any(f['dataset'] == 'btc-meta.json' and f['stale']
            and f['workflow'] == 'weekend-btc-refresh.yml'
            for f in rep['findings']))

    # 17. Allowlist: dispatch refuses non-allowlisted workflows; prices
    #     carries force=true.
    try:
        FW.dispatch('Schadhaxx/paperstreetbtc', 'post-merge-smoke.yml', 'x')
        chk('allowlist refuses other workflows', False)
    except ValueError:
        chk('allowlist refuses other workflows', True)
    chk('prices dispatch inputs force=true',
        FW.ALLOWLIST['prices.yml'] == {'force': 'true'})

    # 18. expected_session boundaries.
    chk('expected Fri 17:29 ET = Thu',
        str(FW.expected_session(FW.parse_now('2026-12-18T22:29:00Z'))) == '2026-12-17')
    chk('expected Fri 17:30 ET = Fri',
        str(FW.expected_session(FW.parse_now('2026-12-18T22:30:00Z'))) == '2026-12-18')
    chk('expected Mon 09:00 ET = Fri',
        str(FW.expected_session(FW.parse_now('2026-12-21T14:00:00Z'))) == '2026-12-18')

    # 19. CLI dry-run on fresh data exits 0 and prints FRESHNESS OK.
    make_data(tmp)
    import subprocess
    p = subprocess.run([sys.executable,
                        os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                     '..', 'tools', 'freshness_watchdog.py'),
                        '--data-dir', tmp, '--now', FRI_EVE,
                        '--state', os.path.join(tmp, 'state.json')],
                       capture_output=True, text=True)
    chk('CLI fresh dry-run exit 0', p.returncode == 0
        and 'FRESHNESS OK' in p.stdout, p.stdout[-200:] + p.stderr[-200:])

    # 20. Desk final-window gate: stale stock-weekly outside the window
    #     (Tue 08:07 ET, Tue 18:00 ET) -> waiting, no dispatch, no cap
    #     burn, no alert. Other owners still dispatch normally.
    def desk_waiting(rep):
        return any(a.startswith('desk-intraday.yml: waiting for final window')
                   for a in rep['actions'])
    for label, when, asof in (('Tue 08:07 ET', TUE_AM, '2026-12-17'),
                              ('Tue 18:00 ET', TUE_EVE, '2026-12-18')):
        make_data(tmp, asof=asof, btc_end=asof)
        st = os.path.join(tmp, 'state.json')
        if os.path.exists(st):
            os.remove(st)
        rep = FW.run(args_for(tmp, when))
        chk('%s stale stock-weekly: flagged' % label,
            'stock-weekly-*.json' in stale_names(rep), str(stale_names(rep)))
        chk('%s dry-run: desk waiting, no desk would-dispatch' % label,
            desk_waiting(rep) and not any(
                'desk-intraday.yml: would re-dispatch' in a for a in rep['actions']),
            str(rep['actions']))
        calls = []
        rep = FW.run(args_for(tmp, when, execute=True), token='x',
                     dispatch_fn=lambda r, w, t: calls.append(w),
                     active_fn=lambda r, w, t: False)
        state = json.load(open(st)) if os.path.exists(st) else {'dispatches': {}}
        chk('%s execute: no desk dispatch, no cap burn, no alert' % label,
            'desk-intraday.yml' not in calls
            and 'desk-intraday.yml' not in state['dispatches']
            and desk_waiting(rep) and rep['failures'] == []
            and not any('desk-intraday' in x for x in rep['failures']),
            '%s %s %s' % (calls, state, rep['failures']))
        # Even with the desk cap already exhausted, waiting never alerts.
        with open(st, 'w') as f:
            json.dump({'kill_switch': False, 'dispatches': {
                'desk-intraday.yml': ['2026-12-22T14:00:00Z',
                                      '2026-12-22T14:50:00Z']}}, f)
        rep = FW.run(args_for(tmp, when, execute=True), token='x',
                     dispatch_fn=lambda r, w, t: calls.append(w),
                     active_fn=lambda r, w, t: False)
        chk('%s desk cap spent: still waiting, no alert' % label,
            rep['failures'] == [] and desk_waiting(rep), str(rep['failures']))
        os.remove(st)

    # 21. Tue 16:37 ET inside the final window: desk dispatches and the
    #     dispatch is recorded (counts toward the cap).
    make_data(tmp, asof='2026-12-17', btc_end='2026-12-17')
    rep = FW.run(args_for(tmp, TUE_FINAL))
    chk('Tue 16:37 ET: stock-weekly stale (Thu data)',
        'stock-weekly-*.json' in stale_names(rep), str(stale_names(rep)))
    calls = []
    rep = FW.run(args_for(tmp, TUE_FINAL, execute=True), token='x',
                 dispatch_fn=lambda r, w, t: calls.append(w),
                 active_fn=lambda r, w, t: False)
    state = json.load(open(os.path.join(tmp, 'state.json')))
    chk('Tue 16:37 ET final window: desk dispatched + recorded',
        'desk-intraday.yml' in calls
        and len(state['dispatches'].get('desk-intraday.yml', [])) == 1
        and rep['failures'] == [], '%s %s' % (calls, state))
    os.remove(os.path.join(tmp, 'state.json'))

    # 22. Early close Thu 24 Dec 13:22 ET: inside 13:15-13:30 final
    #     window -> desk dispatches. 13:07 ET and 13:37 ET are outside.
    make_data(tmp, asof='2026-12-18', btc_end='2026-12-23')
    rep = FW.run(args_for(tmp, EARLY_FINAL))
    chk('early close 13:22 ET: stock-weekly stale',
        'stock-weekly-*.json' in stale_names(rep), str(stale_names(rep)))
    calls = []
    rep = FW.run(args_for(tmp, EARLY_FINAL, execute=True), token='x',
                 dispatch_fn=lambda r, w, t: calls.append(w),
                 active_fn=lambda r, w, t: False)
    chk('early close 13:22 ET: desk dispatched',
        'desk-intraday.yml' in calls and rep['failures'] == [], str(calls))
    for when in ('2026-12-24T18:07:00Z', '2026-12-24T18:37:00Z'):
        os.remove(os.path.join(tmp, 'state.json'))
        calls = []
        rep = FW.run(args_for(tmp, when, execute=True), token='x',
                     dispatch_fn=lambda r, w, t: calls.append(w),
                     active_fn=lambda r, w, t: False)
        chk('early close %s outside final window: desk waits' % when[11:16],
            'desk-intraday.yml' not in calls and desk_waiting(rep)
            and rep['failures'] == [], str(rep['actions']))
    os.remove(os.path.join(tmp, 'state.json'))

    # 23. Gate reuses desk_intraday.final_run exactly (no drift).
    import desk_intraday as DI
    import datetime as _dt
    mism = []
    for day in range(21, 26):
        for h in range(24):
            for m in (0, 7, 15, 22, 30, 37, 45):
                t = _dt.datetime(2026, 12, day, h, m, tzinfo=_dt.timezone.utc)
                if DI.final_run(t.astimezone(FW.ET)) != DI.final_run(t):
                    mism.append(t)
    chk('gate uses desk_intraday.final_run', FW.desk_intraday.final_run is DI.final_run
        and not mism and DI.final_run(FW.parse_now(EARLY_FINAL).astimezone(FW.ET))
        and DI.final_run(FW.parse_now(TUE_FINAL).astimezone(FW.ET))
        and not DI.final_run(FW.parse_now(TUE_EVE).astimezone(FW.ET)))

    # 24. State file: --execute on unchanged content leaves the file
    #     byte-identical (pretty-printed, indent=1, sorted keys).
    make_data(tmp)
    st = os.path.join(tmp, 'state.json')
    pretty = json.dumps({'dispatches': {}, 'kill_switch': False},
                        indent=1, sort_keys=True) + '\n'
    with open(st, 'w') as f:
        f.write(pretty)
    before = os.stat(st).st_mtime_ns
    FW.run(args_for(tmp, FRI_EVE, execute=True), token='x',
           dispatch_fn=lambda r, w, t: None, active_fn=lambda r, w, t: False)
    chk('fresh execute: state byte-identical',
        open(st).read() == pretty and os.stat(st).st_mtime_ns == before)
    os.remove(st)

    # 25. desk-intraday rolling cap: final-window heals happen at most
    #     once per ET day, so the cap is 2 dispatches over the last 3 ET
    #     weekdays. (a) 1st final-window dispatch, (b) 2nd on the next
    #     trading day, (c) still stale on the 3rd trading day -> no
    #     dispatch + alert.
    def desk_run(when):
        c = []
        rp = FW.run(args_for(tmp, when, execute=True), token='x',
                    dispatch_fn=lambda r, w, t: c.append(w),
                    active_fn=lambda r, w, t: False)
        return c, rp
    st = os.path.join(tmp, 'state.json')
    if os.path.exists(st):
        os.remove(st)
    # stock-weekly stuck on Thu 17th; BTC/opens fresh so only desk matters.
    make_data(tmp, asof='2026-12-17', btc_end='2026-12-23',
              opens='2026-12-22T23:00:00Z')
    with open(os.path.join(tmp, 'screener-pack.json'), 'w') as f:
        json.dump({'asOf': '2026-12-22'}, f)
    for nm in ('cmp-daily.json', 'ind-daily-wti.json', 'ind-daily-vix.json'):
        with open(os.path.join(tmp, nm), 'w') as f:
            json.dump({'asOf': '2026-12-22'}, f)
    c, rp = desk_run(TUE_FINAL)                      # Tue 22 Dec 16:37 ET
    chk('rolling (a) 1st final-window desk dispatch succeeds',
        c == ['desk-intraday.yml'] and rp['failures'] == [],
        '%s %s %s' % (c, rp['failures'], stale_names(rp)))
    c, rp = desk_run('2026-12-23T21:37:00Z')          # Wed 23 Dec 16:37 ET
    chk('rolling (b) 2nd desk dispatch next trading day succeeds',
        c == ['desk-intraday.yml'] and rp['failures'] == [],
        '%s %s %s' % (c, rp['failures'], stale_names(rp)))
    c, rp = desk_run(EARLY_FINAL)                     # Thu 24 Dec 13:22 ET (early close)
    state = json.load(open(st))
    chk('rolling (c) 3rd trading day still stale: no dispatch, alert',
        c == [] and any(x.startswith('desk-intraday.yml') and 'exhausted' in x
                        for x in rp['failures'])
        and len(state['dispatches'].get('desk-intraday.yml', [])) == 2,
        '%s %s %s' % (c, rp['failures'], state))
    # Weekend span: Fri + Mon dispatches -> Tue still stale alerts
    # (trading-day window, not calendar days).
    with open(st, 'w') as f:
        json.dump({'kill_switch': False, 'dispatches': {
            'desk-intraday.yml': ['2026-12-18T21:37:00Z',
                                  '2026-12-21T21:37:00Z']}}, f)
    c, rp = desk_run(TUE_FINAL)
    chk('rolling across weekend: Fri+Mon heals, Tue still stale alerts',
        c == [] and any('desk-intraday.yml' in x for x in rp['failures']),
        '%s %s' % (c, rp['failures']))
    # Old heals fall out of the window: dispatches on Mon 14 + Tue 15
    # Dec do not block a Tue 22 Dec heal.
    with open(st, 'w') as f:
        json.dump({'kill_switch': False, 'dispatches': {
            'desk-intraday.yml': ['2026-12-14T21:37:00Z',
                                  '2026-12-15T21:37:00Z']}}, f)
    c, rp = desk_run(TUE_FINAL)
    chk('rolling: old desk heals outside window do not block',
        c == ['desk-intraday.yml'] and rp['failures'] == [],
        '%s %s' % (c, rp['failures']))
    os.remove(st)
    # Other workflows keep the same-day cap of 2: 2 dispatches
    # yesterday do not cap prices.yml today.
    now_t = FW.parse_now(TUE_FINAL)
    cap, det = FW.cap_status({'dispatches': {'prices.yml': [
        '2026-12-21T14:00:00Z', '2026-12-21T20:00:00Z']}}, 'prices.yml', now_t)
    chk('prices.yml keeps same-day cap (yesterday does not count)',
        cap == 'ok', '%s %s' % (cap, det))

    # 26. Defensive state validation: malformed state never crashes.
    make_data(tmp, asof='2026-12-17', btc_end='2026-12-17',
              opens='2026-12-17T23:00:00Z')
    bad_states = [
        '[1, 2, 3]',                                            # non-dict state
        json.dumps({'dispatches': ['x']}),                       # non-dict dispatches
        json.dumps({'dispatches': {'desk-intraday.yml': 'nope',
                                   'prices.yml': {'a': 1}}}),   # non-list entries
        json.dumps({'dispatches': {'desk-intraday.yml': [
            '2026-12-22T21:00:00', 'garbage', 5, None,
            '2026-12-22T20:00:00Z'],
            'prices.yml': ['2026-12-22T15:00:00']}}),           # naive/malformed ts
        '{not json',
    ]
    for i, txt in enumerate(bad_states):
        with open(st, 'w') as f:
            f.write(txt)
        try:
            c, rp = desk_run(TUE_FINAL)
            ok = True
            det = '%s %s' % (c, rp['failures'])
        except Exception as e:
            ok, det = False, repr(e)
        chk('malformed state #%d handled without crash' % (i + 1), ok, det)
    # Direct calls on malformed structures.
    try:
        FW.prune_state({'dispatches': {'a': 'str', 'b': [None, 'bad',
                                                         '2026-12-22T10:00:00']}},
                       FW.parse_now(TUE_FINAL))
        FW.prune_state(['x'], FW.parse_now(TUE_FINAL))
        FW.cap_status({'dispatches': ['x']}, 'prices.yml', FW.parse_now(TUE_FINAL))
        FW.cap_status({'dispatches': {'prices.yml': 'x'}}, 'prices.yml',
                      FW.parse_now(TUE_FINAL))
        FW.cap_status(None, 'desk-intraday.yml', FW.parse_now(TUE_FINAL))
        ok = True
        det = ''
    except Exception as e:
        ok, det = False, repr(e)
    chk('prune_state/cap_status tolerate malformed input', ok, det)
    with open(st, 'w') as f:
        f.write(json.dumps({'dispatches': {'desk-intraday.yml': [
            '2026-12-22T21:00:00', 7, '2026-12-22T20:00:00Z']}}))
    loaded = FW.load_state(st)
    chk('load_state drops naive/non-string timestamps',
        loaded['dispatches'] == {'desk-intraday.yml': ['2026-12-22T20:00:00Z']},
        str(loaded))
    if os.path.exists(st):
        os.remove(st)

    failed = [r for r in R if not r[1]]
    print('\n%d/%d passed' % (len(R) - len(failed), len(R)))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
