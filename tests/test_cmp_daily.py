#!/usr/bin/env python3
"""Offline checks for tools/cmp_daily.py, plus the shipped cmp-daily.json."""
import datetime as dt
import json, os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import cmp_daily as cd
import stock_weekly as sw

n = 0
f = 0

def chk(name, ok, info=''):
    global n, f
    n += 1
    if not ok:
        f += 1
        print('FAIL', name, info)

def run(args):
    p = subprocess.run([sys.executable, os.path.join(ROOT, 'tools/cmp_daily.py')] + args, capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr

# DST: noon rules are tested via closes_from_pairs.
pairs_et = [
    (int(dt.datetime(2026, 3, 9, 13, 30, tzinfo=dt.timezone.utc).timestamp()), 10),
    (int(dt.datetime(2026, 3, 9, 3, 30, tzinfo=dt.timezone.utc).timestamp()), 9),
]
got = cd.closes_from_pairs('TSLA', pairs_et, 'nyse')
chk('13:30Z 9 Mar is 9 Mar ET', dt.date(2026, 3, 9) in got and got[dt.date(2026, 3, 9)] == 10)
chk('03:30Z 9 Mar is still 8 Mar ET', dt.date(2026, 3, 8) in got and got[dt.date(2026, 3, 8)] == 9)
btc = cd.closes_from_pairs('BTC', [(int(dt.datetime(2026, 3, 9, 0, 0, tzinfo=dt.timezone.utc).timestamp()), 100)], 'utc')
chk('BTC stamp stays on the UTC day', dt.date(2026, 3, 9) in btc)

# Jan 2026 TSLA: base 31 Dec, sessions 2, 5, 6, 7, 8, 9. Now Saturday 10 Jan 18:00 ET.
sessions = ['2025-12-31', '2026-01-02', '2026-01-05', '2026-01-06', '2026-01-07', '2026-01-08', '2026-01-09']
bars = [{'date': d, 'close': 100 + i} for i, d in enumerate(sessions)]
bars[0]['close'] = 449.72
fx = {'now': '2026-01-10T18:00:00-05:00', 'symbols': {'TSLA': bars}}
pack = {'asOf': '2026-01-09', 'rows': [{'symbol': 'TSLA', 'baseClose': 449.72, 'price': 106}]}

td = tempfile.mkdtemp(prefix='cmpfix-')
try:
    fx_path = os.path.join(td, 'bars.json')
    pack_path = os.path.join(td, 'pack.json')
    out = os.path.join(td, 'cmp-daily.json')
    json.dump(fx, open(fx_path, 'w'))
    json.dump(pack, open(pack_path, 'w'))
    code, stdout, err = run(['--fixture', fx_path, '--pack', pack_path, '--out', out, '--weekly-dir', td])
    chk('fixture writes', code == 0, err)
    doc = json.load(open(out))
    s = doc['symbols']['TSLA']
    chk('fixture asOf Friday', doc['asOf'] == '2026-01-09', doc['asOf'])
    chk('fixture starts 2 Jan and keeps the base off the series', s['dates'][0] == '2026-01-02' and s['baseClose'] == 449.72)
    chk('fixture last is the Friday close', s['dates'][-1] == '2026-01-09' and s['closes'][-1] == 106)
    chk('Jan 1 holiday is not required', '2026-01-01' not in s['dates'])
    b1 = open(out, 'rb').read()
    code2, _, err2 = run(['--fixture', fx_path, '--pack', pack_path, '--out', out, '--weekly-dir', td])
    chk('idempotent', code2 == 0 and open(out, 'rb').read() == b1, err2)

    broken = json.loads(json.dumps(fx))
    broken['symbols']['TSLA'] = [b for b in broken['symbols']['TSLA'] if b['date'] != '2026-01-06']
    bad_fx = os.path.join(td, 'bad.json')
    bad_out = os.path.join(td, 'nope.json')
    json.dump(broken, open(bad_fx, 'w'))
    code3, _, err3 = run(['--fixture', bad_fx, '--pack', pack_path, '--out', bad_out])
    chk('missing session exits 1', code3 == 1 and 'missing' in err3.lower(), err3)
    chk('missing session writes nothing', not os.path.exists(bad_out))

    bad_base = json.loads(json.dumps(pack))
    bad_base['rows'][0]['baseClose'] = 1
    bad_pack = os.path.join(td, 'badpack.json')
    json.dump(bad_base, open(bad_pack, 'w'))
    code4, _, err4 = run(['--fixture', fx_path, '--pack', bad_pack, '--out', bad_out])
    chk('pack baseline mismatch exits 1', code4 == 1 and not os.path.exists(bad_out), err4)
finally:
    shutil.rmtree(td)

# BTC guard: last date must equal the UTC cutoff, not the NYSE asOf.
# now Sat Jan 10 18:00 ET (23:00 UTC) -> UTC cutoff Jan 9, NYSE asOf Jan 9.
chk('BTC guard passes when last == UTC cutoff',
    cd.check_btc_cutoff({'BTC': {'dates': ['2026-01-09']}}, '2026-01-10T18:00:00-05:00') is None)
chk('BTC guard fails when last is a day short',
    cd.check_btc_cutoff({'BTC': {'dates': ['2026-01-08']}}, '2026-01-10T18:00:00-05:00') is not None)
chk('BTC guard skips when BTC not built',
    cd.check_btc_cutoff({}, '2026-01-10T18:00:00-05:00') is None)
# A run before 00:15 UTC ends BTC a day behind asOf — correct by design.
chk('BTC guard uses the pre-midnight UTC cutoff',
    cd.check_btc_cutoff({'BTC': {'dates': ['2026-01-08']}}, '2026-01-10T00:05:00Z') is None)

# BTC fixture end-to-end: baseline Dec 31 plus bars Jan 1-9 2026 (every
# day), now Sat Jan 10 18:00 ET. The file writes with BTC ending Jan 9
# (UTC cutoff) and the NYSE asOf Jan 9 (Friday).
td2 = tempfile.mkdtemp(prefix='cmpbtc-')
try:
    btc_bars = [{'date': '2025-12-31', 'close': 90000}] + [
        {'date': f'2026-01-0{d}', 'close': 90000 + d} for d in range(1, 10)]
    btc_fx = {'now': '2026-01-10T18:00:00-05:00', 'symbols': {'BTC': btc_bars}}
    btc_fx_path = os.path.join(td2, 'btc.json')
    btc_pack = os.path.join(td2, 'pack.json')
    btc_out = os.path.join(td2, 'cmp-daily.json')
    json.dump(btc_fx, open(btc_fx_path, 'w'))
    json.dump(pack, open(btc_pack, 'w'))
    code_b, _, err_b = run(['--fixture', btc_fx_path, '--pack', btc_pack, '--out', btc_out, '--weekly-dir', td2])
    chk('BTC fixture writes', code_b == 0, err_b)
    btc_doc = json.load(open(btc_out))
    chk('BTC fixture ends on UTC cutoff Jan 9', btc_doc['symbols']['BTC']['dates'][-1] == '2026-01-09')
    chk('BTC fixture asOf is the Friday NYSE close', btc_doc['asOf'] == '2026-01-09')
finally:
    shutil.rmtree(td2)

# INFRA r1: the shipped-file checks run against a FROZEN snapshot of the
# published files (cmp-daily.json as regenerated to 2026-11-27 plus the
# pack / stock-daily / ind-daily / stock-weekly files from the same
# moment), not the live assets/data/, which main refreshes every few
# minutes and which therefore drifts out from under a data-independent
# suite. Refresh the fixture dir deliberately if the file formats change.
FROZEN = os.path.join(ROOT, 'tests', 'fixtures', 'site-data-2026-11-27')
shipped = os.path.join(FROZEN, 'cmp-daily.json')
code5, out5, err5 = run(['--check-only', '--out', shipped, '--pack', os.path.join(FROZEN, 'screener-pack.json'), '--weekly-dir', FROZEN])
chk('shipped file passes check-only', code5 == 0, err5 or out5)

doc = json.load(open(shipped))
chk('seven stocks plus three benchmarks', set(cd.ORDER) <= set(doc['symbols']))
spcx = doc['symbols']['SPCX']
chk('SPCX open week is the listing close', spcx['closes'][0] == 160.95 and spcx['dates'][0] == '2026-06-12')
# A Friday 15:00 ET clock drops that day; 16:15 keeps it.
early_closes = {dt.date.fromisoformat(d): (449.72 if d == '2025-12-31' else 10) for d in sessions}
early = cd.build_symbol('TSLA', early_closes, '2026-01-09T15:00:00-05:00', {'baseClose': 449.72, 'symbol': 'TSLA'})
chk('friday 15:00 drops the unfinished session', early['dates'][-1] == '2026-01-08', early['dates'][-1])
late_closes = {dt.date.fromisoformat(d): (449.72 if d == '2025-12-31' else 10) for d in sessions}
late = cd.build_symbol('TSLA', late_closes, '2026-01-09T16:15:00-05:00', {'baseClose': 449.72, 'symbol': 'TSLA'})
chk('friday 16:15 keeps the close', late['dates'][-1] == '2026-01-09')

# History fallback: a null Yahoo close is filled from the site's own
# records (history first, shipped cmp-daily second); a value in
# neither source still fails loud; the fixture path stays strict.
def _payload_tsla_null_jan6():
    sess = ['2025-12-31', '2026-01-02', '2026-01-05', '2026-01-06', '2026-01-07', '2026-01-08', '2026-01-09']
    ts, cl = [], []
    for i, d in enumerate(sess):
        y, m, dd = map(int, d.split('-'))
        ts.append(int(dt.datetime(y, m, dd, 12, tzinfo=sw.NY).timestamp()))
        cl.append(449.72 if i == 0 else 100 + i)
    cl[3] = None  # Jan 6 null
    return {'meta': {'currency': 'USD'}, 'indicators': {'quote': [{'close': cl}]}, 'timestamp': ts}

fb = []
got = cd.closes_from_yahoo_payload('TSLA', _payload_tsla_null_jan6(), 'nyse',
                                   history={'2026-01-06': {'TSLA': 103.0}}, shipped={}, fallbacks=fb)
chk('null close filled from history', got[dt.date(2026, 1, 6)] == 103.0)
chk('fallback recorded with source', len(fb) == 1 and fb[0][0] == 'TSLA' and fb[0][3] == 'site history', str(fb))
fb2 = []
got2 = cd.closes_from_yahoo_payload('TSLA', _payload_tsla_null_jan6(), 'nyse',
                                    history={}, shipped={'TSLA': {dt.date(2026, 1, 6): 104.5}}, fallbacks=fb2)
chk('null close filled from shipped file', got2[dt.date(2026, 1, 6)] == 104.5)
chk('shipped fallback recorded with source', len(fb2) == 1 and fb2[0][3] == 'shipped cmp-daily file', str(fb2))
try:
    cd.closes_from_yahoo_payload('TSLA', _payload_tsla_null_jan6(), 'nyse', history={}, shipped={}, fallbacks=[])
    chk('null close with no source fails loud', False)
except RuntimeError as e:
    chk('null close with no source fails loud', 'null close' in str(e), str(e))
try:
    cd.closes_from_yahoo_payload('TSLA', _payload_tsla_null_jan6(), 'nyse')
    chk('null close with no sources configured fails loud', False)
except RuntimeError as e:
    chk('null close with no sources configured fails loud', 'null close' in str(e), str(e))
try:
    cd.closes_from_yahoo_payload('TSLA', _payload_tsla_null_jan6(), 'nyse',
                                 history={'2026-01-06': {'TSLA': 0}}, shipped={}, fallbacks=[])
    chk('bad history value is no value', False)
except RuntimeError as e:
    chk('bad history value is no value', 'null close' in str(e), str(e))
fb3 = []
got3 = cd.closes_from_yahoo_payload('TSLA', _payload_tsla_null_jan6(), 'nyse',
                                    history={'2026-01-06': {'TSLA': 103.456}}, shipped={}, fallbacks=fb3)
chk('history value rounded to cents', got3[dt.date(2026, 1, 6)] == 103.46, str(got3.get(dt.date(2026, 1, 6))))

# Daily-file fallback (third tier): a null Yahoo close is filled from
# the published per-symbol daily files. This is what unblocks IBIT —
# history has no IBIT entry and the shipped cmp-daily ends Nov 25,
# but stock-daily-IBIT.json already published Nov 27 = 33.86.
def _payload_ibit_null_nov27():
    sess = ['2026-11-24', '2026-11-25', '2026-11-26', '2026-11-27']
    ts, cl = [], []
    for i, d in enumerate(sess):
        y, m, dd = map(int, d.split('-'))
        ts.append(int(dt.datetime(y, m, dd, 12, tzinfo=sw.NY).timestamp()))
        cl.append(34.0 + i * 0.1)
    cl[3] = None  # Nov 27 null (the Yahoo gap that stuck cmp-daily at Nov 25)
    return {'meta': {'currency': 'USD'}, 'indicators': {'quote': [{'close': cl}]}, 'timestamp': ts}

fb_d = []
got_d = cd.closes_from_yahoo_payload('IBIT', _payload_ibit_null_nov27(), 'nyse',
                                     history={}, shipped={}, fallbacks=fb_d,
                                     daily={'IBIT': {dt.date(2026, 11, 27): 33.86}})
chk('IBIT null close filled from stock-daily file', got_d[dt.date(2026, 11, 27)] == 33.86)
chk('daily fallback recorded with source', len(fb_d) == 1 and fb_d[0][0] == 'IBIT' and fb_d[0][3] == 'shipped stock-daily file', str(fb_d))
fb_d2 = []
got_d2 = cd.closes_from_yahoo_payload('IBIT', _payload_ibit_null_nov27(), 'nyse',
                                      history={}, shipped={'IBIT': {dt.date(2026, 11, 27): 33.90}}, fallbacks=fb_d2,
                                      daily={'IBIT': {dt.date(2026, 11, 27): 33.86}})
chk('shipped file beats daily file', got_d2[dt.date(2026, 11, 27)] == 33.90 and fb_d2[0][3] == 'shipped cmp-daily file', str(fb_d2))
try:
    cd.closes_from_yahoo_payload('IBIT', _payload_ibit_null_nov27(), 'nyse',
                                 history={}, shipped={}, fallbacks=[], daily={})
    chk('IBIT null close with no daily value fails loud', False)
except RuntimeError as e:
    chk('IBIT null close with no daily value fails loud', 'null close' in str(e), str(e))
# Loader: the real published daily files in this tree.
_real_daily = cd.load_shipped_daily(FROZEN)
chk('daily loader reads stock-daily-IBIT.json (Nov 27 = 33.86)',
    _real_daily.get('IBIT', {}).get(dt.date(2026, 11, 27)) == 33.86,
    _real_daily.get('IBIT', {}).get(dt.date(2026, 11, 27)))
chk('daily loader covers all sixteen stocks',
    all(s in _real_daily for s in ('TSLA', 'PLTR', 'MSTR', 'IBIT', 'MU', 'META', 'SPCX', 'BRK.B', 'AAPL', 'AMZN', 'MSFT', 'NFLX', 'SPOT', 'XYZ', 'GOOGL', 'NVDA')),
    sorted(_real_daily.keys()))
chk('daily loader maps ind-daily-gold to GOLD',
    _real_daily.get('GOLD', {}).get(dt.date(2026, 11, 27)) == 3668.5,
    _real_daily.get('GOLD', {}).get(dt.date(2026, 11, 27)))

# Frozen history wins over a Yahoo bar (P5: one canonical value).
# Dec 9, 2026: BTC 2026-12-08 — Yahoo says $47,297.52, the data-branch
# heal (Tiingo final $47,287.28) is the frozen value, so cmp-daily must
# keep $47,287.28 on the next run instead of re-pulling Yahoo's bar.
def _payload_btc_dec8():
    sess = ['2026-12-07', '2026-12-08', '2026-12-09']
    ts, cl = [], []
    for i, d in enumerate(sess):
        y, m, dd = map(int, d.split('-'))
        ts.append(int(dt.datetime(y, m, dd, 12, tzinfo=dt.timezone.utc).timestamp()))
        cl.append([47403.43, 47297.52, 47000.0][i])
    return {'meta': {'currency': 'USD'}, 'indicators': {'quote': [{'close': cl}]}, 'timestamp': ts}

fb_f = []
got_f = cd.closes_from_yahoo_payload('BTC-USD', _payload_btc_dec8(), 'utc',
                                     history={'2026-12-08': {'BTC': 47287.280696}},
                                     shipped={}, fallbacks=fb_f,
                                     frozen={('BTC', '2026-12-08')})
chk('frozen history overrides Yahoo bar', got_f[dt.date(2026, 12, 8)] == 47287.28,
    str(got_f.get(dt.date(2026, 12, 8))))
chk('frozen override recorded with source',
    len(fb_f) == 1 and fb_f[0][0] == 'BTC' and fb_f[0][3] == 'site history (frozen)', str(fb_f))
chk('non-frozen dates keep Yahoo bar',
    got_f[dt.date(2026, 12, 7)] == 47403.43 and got_f[dt.date(2026, 12, 9)] == 47000.0, str(got_f))
fb_f2 = []
got_f2 = cd.closes_from_yahoo_payload('BTC-USD', _payload_btc_dec8(), 'utc',
                                      history={'2026-12-08': {'BTC': 47287.280696}},
                                      shipped={}, fallbacks=fb_f2,
                                      frozen=set())
chk('no frozen set: Yahoo bar wins', got_f2[dt.date(2026, 12, 8)] == 47297.52 and not fb_f2,
    str(got_f2.get(dt.date(2026, 12, 8))))
fb_f3 = []
got_f3 = cd.closes_from_yahoo_payload('BTC-USD', _payload_btc_dec8(), 'utc',
                                      history={'2026-12-08': {'BTC': 47297.519531}},
                                      shipped={}, fallbacks=fb_f3,
                                      frozen={('BTC', '2026-12-08')})
chk('frozen value equal to Yahoo bar: no fallback logged',
    got_f3[dt.date(2026, 12, 8)] == 47297.52 and not fb_f3, str(fb_f3))

# load_history_frozen: frozen = in closes, not provisional, not a
# non-Yahoo fallback. A 'yahoo-unchecked-frozen' entry is a Yahoo value
# the rebuild froze, so it counts; a Coinbase fallback does not.
_frozen_doc = {'closes': {'2026-12-08': {'BTC': 47297.519531, 'MSTR': 64.4},
                          '2026-12-07': {'BTC': 47403.433594},
                          '2026-12-06': {'BTC': 46000.0}},
               'btc_provisional': ['2026-12-07'],
               'fallback_sources': {'2026-12-06': {'BTC': 'coinbase-unchecked'},
                                    '2026-12-08': {'MSTR': 'yahoo-unchecked-frozen'}}}
with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as _tf:
    json.dump(_frozen_doc, _tf)
    _frozen_path = _tf.name
_frozen_set = cd.load_history_frozen(_frozen_path)
chk('load_history_frozen: primary value frozen', ('BTC', '2026-12-08') in _frozen_set, _frozen_set)
chk('load_history_frozen: yahoo-unchecked-frozen counts', ('MSTR', '2026-12-08') in _frozen_set, _frozen_set)
chk('load_history_frozen: provisional BTC not frozen', ('BTC', '2026-12-07') not in _frozen_set, _frozen_set)
chk('load_history_frozen: coinbase fallback not frozen', ('BTC', '2026-12-06') not in _frozen_set, _frozen_set)
chk('load_history_frozen: unreadable file is empty set',
    cd.load_history_frozen('/nonexistent/history.json') == set())

# Yahoo-symbol mapping: the fallback sources are keyed by the SITE
# symbol, but the Yahoo path passes the Yahoo symbol. BTC-USD and
# BRK-B must be looked up as BTC and BRK.B, or the fallback silently
# misses and the tool fails loud even though the site holds the value
# (caught by the Nov 27 BTC e2e: Yahoo's BTC-USD Nov 27 bar was null).
def _payload_null_utc(sym, sessions, null_i):
    ts, cl = [], []
    for i, d in enumerate(sessions):
        y, m, dd = map(int, d.split('-'))
        ts.append(int(dt.datetime(y, m, dd, 12, tzinfo=dt.timezone.utc).timestamp()))
        cl.append(59000.0 + i)
    cl[null_i] = None
    return {'meta': {'currency': 'USD'}, 'indicators': {'quote': [{'close': cl}]}, 'timestamp': ts}

fb_btc = []
got_btc = cd.closes_from_yahoo_payload(
    'BTC-USD', _payload_null_utc('BTC-USD', ['2026-11-25', '2026-11-26', '2026-11-27'], 2), 'utc',
    history={'2026-11-27': {'BTC': 59858.49}}, shipped={}, fallbacks=fb_btc)
chk('BTC-USD null close filled from history as BTC', got_btc[dt.date(2026, 11, 27)] == 59858.49)
chk('BTC fallback recorded under site symbol', len(fb_btc) == 1 and fb_btc[0][0] == 'BTC' and fb_btc[0][3] == 'site history', str(fb_btc))
fb_btc2 = []
got_btc2 = cd.closes_from_yahoo_payload(
    'BTC-USD', _payload_null_utc('BTC-USD', ['2026-11-25', '2026-11-26', '2026-11-27'], 2), 'utc',
    history={}, shipped={'BTC': {dt.date(2026, 11, 27): 59858.49}}, fallbacks=fb_btc2)
chk('BTC-USD null close filled from shipped file as BTC', got_btc2[dt.date(2026, 11, 27)] == 59858.49)
chk('BTC shipped fallback recorded under site symbol', len(fb_btc2) == 1 and fb_btc2[0][3] == 'shipped cmp-daily file', str(fb_btc2))
fb_brk = []
got_brk = cd.closes_from_yahoo_payload('BRK-B', _payload_tsla_null_jan6(), 'nyse',
                                       history={'2026-01-06': {'BRK.B': 580.79}}, shipped={}, fallbacks=fb_brk)
chk('BRK-B null close filled from history as BRK.B', got_brk[dt.date(2026, 1, 6)] == 580.79)
chk('BRK.B fallback recorded under site symbol', len(fb_brk) == 1 and fb_brk[0][0] == 'BRK.B', str(fb_brk))
try:
    cd.closes_from_pairs('TSLA', [(None, 100)], 'nyse', history={'2026-01-06': {'TSLA': 103.0}}, shipped={}, fallbacks=[])
    chk('null timestamp fails even with history', False)
except RuntimeError as e:
    chk('null timestamp fails even with history', 'timestamp' in str(e), str(e))

td3 = tempfile.mkdtemp(prefix='cmpfb-')
try:
    hist_path = os.path.join(td3, 'history.json')
    json.dump({'closes': {'2026-01-06': {'TSLA': 103.0, 'BTC': 59740.871}}}, open(hist_path, 'w'))
    chk('load_history reads closes', cd.load_history(hist_path) == {'2026-01-06': {'TSLA': 103.0, 'BTC': 59740.871}})
    chk('load_history missing file is None', cd.load_history(os.path.join(td3, 'nope.json')) is None)
    ship_path = os.path.join(td3, 'cmp-daily.json')
    json.dump({'symbols': {'TSLA': {'dates': ['2026-01-06'], 'closes': [104.5]}}}, open(ship_path, 'w'))
    chk('load_shipped_cmp reads nested closes', cd.load_shipped_cmp(ship_path) == {'TSLA': {dt.date(2026, 1, 6): 104.5}})
    chk('load_shipped_cmp missing file is empty', cd.load_shipped_cmp(os.path.join(td3, 'nope.json')) == {})
finally:
    shutil.rmtree(td3)

# The fixture path does not use the fallback: a fixture is the
# operator's exact bars, so a null close in one still fails loud.
td4 = tempfile.mkdtemp(prefix='cmpfxnull-')
try:
    null_bars = [{'date': d, 'close': 100 + i} for i, d in enumerate(sessions)]
    null_bars[0]['close'] = 449.72
    null_bars[3]['close'] = None  # Jan 6 null in the fixture
    null_fx = {'now': '2026-01-10T18:00:00-05:00', 'symbols': {'TSLA': null_bars}}
    null_fx_path = os.path.join(td4, 'null.json')
    null_pack = os.path.join(td4, 'pack.json')
    null_out = os.path.join(td4, 'cmp-daily.json')
    json.dump(null_fx, open(null_fx_path, 'w'))
    json.dump(pack, open(null_pack, 'w'))
    code_n, _, err_n = run(['--fixture', null_fx_path, '--pack', null_pack, '--out', null_out, '--weekly-dir', td4])
    chk('fixture null close still fails loud', code_n == 1 and 'null close' in err_n, err_n)
    chk('fixture null close writes nothing', not os.path.exists(null_out))
finally:
    shutil.rmtree(td4)

# End-to-end through main() with the Yahoo path stubbed (offline): a
# null TSLA bar on Jan 6 is filled from --history and the file writes;
# without history the same run fails loud and writes nothing. The
# shipped source is pointed at a missing file so only history can
# fill the null (the real shipped file already holds Jan 6).
import io, contextlib
td5 = tempfile.mkdtemp(prefix='cmpe2e-')
try:
    e2e_now = '2026-06-30T18:00:00-05:00'
    e2e_cutoff = dt.date(2026, 6, 30)
    e2e_nyse_days = [dt.date(2025, 12, 31)] + sw.expected_sessions(dt.date(2026, 1, 2), e2e_cutoff)
    e2e_hist = os.path.join(td5, 'history.json')
    json.dump({'closes': {'2026-01-06': {'TSLA': 103.0}}}, open(e2e_hist, 'w'))
    e2e_pack = os.path.join(td5, 'pack.json')
    # the pack needs a price per row: write_pack (§4) recomputes
    # ytdPct against it when it rolls the base. The stub's last close
    # is 100 + the index of the last session.
    e2e_last = 100 + len(e2e_nyse_days) - 1
    e2e_rows = [{'symbol': s, 'baseClose': 100.0, 'price': float(e2e_last)} for s in cd.ORDER if cd.SPECS[s]['kind'] == 'stock']
    json.dump({'asOf': '2026-06-30', 'rows': e2e_rows}, open(e2e_pack, 'w'))
    e2e_ship_missing = os.path.join(td5, 'nonesuch.json')
    e2e_out = os.path.join(td5, 'cmp-daily.json')

    def _stub_fetch(spec, history=None, shipped=None, fallbacks=None, daily=None, frozen=None):
        pairs = []
        base_day = dt.date.fromisoformat(spec['base'])
        if spec['calendar'] == 'utc':
            d = dt.date(2025, 12, 31)
            j = 0
            while d <= e2e_cutoff:
                stamp = int(dt.datetime(d.year, d.month, d.day, 12, tzinfo=dt.timezone.utc).timestamp())
                pairs.append((stamp, 90000 + j))
                d += dt.timedelta(days=1); j += 1
        else:
            for i, d in enumerate(e2e_nyse_days):
                stamp = int(dt.datetime(d.year, d.month, d.day, 12, tzinfo=sw.NY).timestamp())
                close = 100.0 if d == base_day else 100 + i
                if spec['yahoo'] == 'TSLA' and d == dt.date(2026, 1, 6):
                    close = None
                pairs.append((stamp, close))
        return cd.closes_from_pairs(spec['yahoo'], pairs, spec['calendar'], history, shipped, fallbacks, daily, frozen)

    _real_fetch = cd.fetch_yahoo
    cd.fetch_yahoo = _stub_fetch
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            rc_e2e = cd.main(['--history', e2e_hist, '--shipped', e2e_ship_missing,
                              '--pack', e2e_pack, '--out', e2e_out, '--weekly-dir', td5, '--now', e2e_now])
        e2e_log = buf.getvalue()
        chk('e2e null filled from history writes', rc_e2e == 0, e2e_log)
        e2e_doc = json.load(open(e2e_out))
        chk('e2e TSLA Jan 6 is the history value',
            e2e_doc['symbols']['TSLA']['closes'][e2e_doc['symbols']['TSLA']['dates'].index('2026-01-06')] == 103.0)
        chk('e2e FALLBACK line printed', 'FALLBACK TSLA: 2026-01-06 close 103.0 from site history' in e2e_log, e2e_log)
        chk('e2e all 19 symbols built', set(cd.ORDER) <= set(e2e_doc['symbols']))
        # r1 fix (a): fallback counts surfaced outside the run log
        # (job summary + --status-out JSON); never fails the job.
        os.remove(e2e_out)
        e2e_sum = os.path.join(td5, 'summary.md')
        e2e_stat = os.path.join(td5, 'status.json')
        _old_sum = os.environ.get('GITHUB_STEP_SUMMARY')
        os.environ['GITHUB_STEP_SUMMARY'] = e2e_sum
        try:
            bufs = io.StringIO()
            with contextlib.redirect_stdout(bufs), contextlib.redirect_stderr(bufs):
                rc_s = cd.main(['--history', e2e_hist, '--shipped', e2e_ship_missing,
                                '--pack', e2e_pack, '--out', e2e_out, '--weekly-dir', td5, '--now', e2e_now,
                                '--status-out', e2e_stat])
            chk('e2e summary run still exits 0 with a fallback', rc_s == 0, bufs.getvalue())
            sum_txt = open(e2e_sum).read() if os.path.exists(e2e_sum) else ''
            chk('job summary reports 1 fallback', '1 fallback(s) used' in sum_txt, sum_txt)
            chk('job summary lists symbol, date, close, source',
                '| TSLA | 2026-01-06 | 103.0 | site history |' in sum_txt, sum_txt)
            chk('log carries the by-source count', 'fallbacks by source: site history=1' in bufs.getvalue(), bufs.getvalue())
            st = json.load(open(e2e_stat))
            chk('status JSON count + bySource', st['fallbacks']['count'] == 1
                and st['fallbacks']['bySource'] == {'site history': 1}, st)
            chk('status JSON item', st['fallbacks']['items'] == [{'symbol': 'TSLA', 'date': '2026-01-06',
                'close': 103.0, 'source': 'site history'}], st)
            os.remove(e2e_out)
            # reporting errors never fail the job: summary + status paths unwritable
            os.environ['GITHUB_STEP_SUMMARY'] = os.path.join(td5, 'no', 'such', 'dir', 's.md')
            bufu = io.StringIO()
            with contextlib.redirect_stdout(bufu), contextlib.redirect_stderr(bufu):
                rc_u = cd.main(['--history', e2e_hist, '--shipped', e2e_ship_missing,
                                '--pack', e2e_pack, '--out', e2e_out, '--weekly-dir', td5, '--now', e2e_now,
                                '--status-out', os.path.join(td5, 'no', 'such', 'st.json')])
            chk('unwritable summary/status paths do not fail the job', rc_u == 0 and os.path.exists(e2e_out), bufu.getvalue())
            chk('unwritable paths only warn', 'WARNING could not write job summary' in bufu.getvalue()
                and 'WARNING could not write status file' in bufu.getvalue(), bufu.getvalue())
        finally:
            if _old_sum is None:
                os.environ.pop('GITHUB_STEP_SUMMARY', None)
            else:
                os.environ['GITHUB_STEP_SUMMARY'] = _old_sum
        # zero fallbacks: summary still says so (an absent section = tool did not run)
        rep0 = cd.surface_fallbacks([], None, os.path.join(td5, 'sum0.md'))
        chk('zero-fallback report', rep0 == {'count': 0, 'bySource': {}, 'items': []}, rep0)
        chk('zero-fallback summary written', '0 fallbacks used' in open(os.path.join(td5, 'sum0.md')).read())
        if os.path.exists(e2e_out):
            os.remove(e2e_out)
        buf2 = io.StringIO()
        with contextlib.redirect_stdout(buf2), contextlib.redirect_stderr(buf2):
            rc_e2e2 = cd.main(['--shipped', e2e_ship_missing,
                               '--pack', e2e_pack, '--out', e2e_out, '--weekly-dir', td5, '--now', e2e_now])
        chk('e2e without history fails loud', rc_e2e2 == 1, buf2.getvalue())
        chk('e2e without history writes nothing', not os.path.exists(e2e_out))
    finally:
        cd.fetch_yahoo = _real_fetch
finally:
    shutil.rmtree(td5)

print('cmp daily checks', n, 'fail', f)
sys.exit(1 if f else 0)
