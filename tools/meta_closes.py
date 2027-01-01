#!/usr/bin/env python3
"""META daily closes sidecar for the 2027 Berkshire Killer regime.
usage: python3 tools/meta_closes.py FILE.json --history history.json [--ledger ledger.js] [--seed seed.json] [--prices prices.json] [--check-only] [--fixture fx.json]"""
import datetime as dt, json, math, os, sys, time, urllib.request
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stats import parse_meta_divs

NY = ZoneInfo('America/New_York')
START = '2026-12-31'
BAND = 0.25
TOL = 0.0005
REFETCH = 3


def seed():
    return {'v': 1, 'symbol': 'META', 'start': START, 'end': None,
            'source': 'Yahoo Finance META daily close (unadjusted, ET dates)',
            'closes': {}, 'vendorDivs': {}, 'checks': {}}


def good(v, ref=None):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
        return False
    return ref is None or abs(v / ref - 1) <= BAND


def _get(u, headers=None):
    h = {'User-Agent': 'Mozilla/5.0 paperstreet-meta'}
    h.update(headers or {})
    with urllib.request.urlopen(urllib.request.Request(u, headers=h), timeout=20) as f:
        return json.load(f)


def yahoo(since):
    now = int(time.time())
    p1 = min(int(dt.datetime.fromisoformat(since).replace(tzinfo=dt.timezone.utc).timestamp()), now) - 35 * 86400
    r = _get(f'https://query1.finance.yahoo.com/v8/finance/chart/META?period1={p1}&period2={now + 86400}&interval=1d&events=div')['chart']['result'][0]
    day = lambda t: dt.datetime.fromtimestamp(int(t), NY).date().isoformat()
    bars = {day(t): round(float(c), 6) for t, c in zip(r.get('timestamp') or [], r['indicators']['quote'][0]['close']) if c is not None}
    m = r.get('meta') or {}
    if m.get('regularMarketPrice') and m.get('regularMarketTime'):
        mt = dt.datetime.fromtimestamp(int(m['regularMarketTime']), NY)
        if mt.hour >= 16:
            bars.setdefault(mt.date().isoformat(), round(float(m['regularMarketPrice']), 6))
    divs = {day(v['date']): round(float(v['amount']), 6) for v in ((r.get('events') or {}).get('dividends') or {}).values()}
    return bars, divs


def tiingo(since, until):
    key = os.environ.get('TIINGO_API_KEY')
    if not key:
        return {}
    rows = _get(f'https://api.tiingo.com/tiingo/daily/meta/prices?startDate={since}&endDate={until}',
                {'Authorization': 'Token ' + key, 'Content-Type': 'application/json'})
    return {str(x.get('date', ''))[:10]: round(float(x['close']), 6) for x in rows if good(x.get('close'))}


def validate(M, sessions):
    bad, S = [], set(sessions)
    prev = None
    for d in sorted(M.get('closes') or {}):
        x = M['closes'][d]
        if d < START or d not in S:
            bad.append(f'{d}: not a regime session')
        if not good(x, prev):
            bad.append(f'{d}: bad value {x!r}')
        prev = x
    want = max(M.get('closes') or {}, default=None)
    if M.get('end') != want:
        bad.append(f'end {M.get("end")} != {want}')
    return bad


def unscheduled(vendor, declared):
    known = [dt.date.fromisoformat(e['ex']) for e in declared]
    return [d for d in sorted(vendor) if d > START and not any(abs((dt.date.fromisoformat(d) - k).days) <= 3 for k in known)]


def update(M, sessions, fetch, check, declared, quote=None):
    want_all = [d for d in sessions if d >= START]
    if not want_all:
        return False
    C = M.setdefault('closes', {})
    missing = [d for d in want_all if d not in C]
    if not missing:
        for d in unscheduled(M.get('vendorDivs') or {}, declared):
            print(f'::warning::META ex-date {d} is not declared in ledger.js metaDivs; not applied')
        return False
    i = want_all.index(missing[0])
    want = want_all[max(0, i - REFETCH):]
    try:
        bars, divs = fetch(min(want[0], START) if not C else want[0])
    except Exception as e:
        print(f'::warning::META source failed ({type(e).__name__}); meta-closes unchanged')
        return False
    before = json.dumps(M, sort_keys=True)
    for d in want:
        x = bars.get(d)
        if x is None:
            continue
        prior = [C[p] for p in sorted(C) if p < d]
        if not good(x, prior[-1] if prior else None):
            print(f'::warning::META {d}: rejected {x!r}')
            continue
        C[d] = x
    M['closes'] = dict(sorted(C.items()))
    M['end'] = max(C, default=None)
    vd = dict(M.get('vendorDivs') or {})
    vd.update({d: a for d, a in divs.items() if d > START})
    M['vendorDivs'] = dict(sorted(vd.items()))
    checks = M.setdefault('checks', {})
    new = [d for d in missing if d in C]
    if new:
        try:
            ref = check(new[0], new[-1])
        except Exception as e:
            ref = {}
            print(f'::warning::META cross-check skipped ({type(e).__name__})')
        for d in new:
            r = ref.get(d)
            if good(r):
                diff = abs(r / C[d] - 1)
                checks[d] = {'ref': r, 'diff_pct': round(diff * 100, 4)}
                if diff > TOL:
                    print(f'::warning::META {d}: Yahoo {C[d]} vs cross-check {r} ({diff * 100:.3f}%)')
        q = (quote or {}).get('pc') if quote else None
        if good(q) and new[-1] in C and abs(q / C[new[-1]] - 1) <= TOL:
            checks.setdefault(new[-1], {})['quote_pc'] = q
    for d in unscheduled(M['vendorDivs'], declared):
        print(f'::warning::META ex-date {d} is not declared in ledger.js metaDivs; not applied')
    left = [d for d in want_all if d not in C]
    if left:
        print(f'::warning::META closes missing for {left[:5]}')
    return json.dumps(M, sort_keys=True) != before


def arg(a, k, default=None):
    return a[a.index(k) + 1] if k in a else default


def main(a):
    f = a[0]
    sessions = sorted(json.load(open(arg(a, '--history')))['closes'])
    src = f if os.path.isfile(f) else arg(a, '--seed')
    M = json.load(open(src)) if src and os.path.isfile(src) else seed()
    if '--check-only' in a:
        bad = validate(M, sessions)
        for b in bad:
            print('BAD', b)
        print('meta-closes', 'INVALID' if bad else 'OK', M.get('end'))
        return 1 if bad else 0
    led = arg(a, '--ledger')
    declared = parse_meta_divs(open(led).read()) if led else []
    fx = arg(a, '--fixture')
    if fx:
        F = json.load(open(fx))
        fetch = lambda s: (F.get('bars', {}), F.get('divs', {}))
        check = lambda s, u: F.get('ref', {})
    else:
        fetch, check = yahoo, tiingo
    quote = None
    pp = arg(a, '--prices')
    if pp and os.path.isfile(pp):
        quote = (json.load(open(pp)).get('stocks') or {}).get('META')
    if update(M, sessions, fetch, check, declared, quote) or (not os.path.isfile(f) and M.get('closes')):
        bad = validate(M, sessions)
        if bad:
            for b in bad:
                print('BAD', b)
            print('::warning::meta-closes invalid after update; not written')
            return 0
        with open(f + '.tmp', 'w') as o:
            o.write(json.dumps(M, indent=1) + '\n')
        os.replace(f + '.tmp', f)
    print('meta-closes end', M.get('end'))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
