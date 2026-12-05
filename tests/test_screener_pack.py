#!/usr/bin/env python3
"""Offline checks for tools/screener_pack.py (the screener-pack producer).

The pack had no producer: no tool or workflow step ever regenerated it,
so it sat at 23 Nov 2026 while every other daily file refreshed. These
checks run the tool against synthetic fixtures only (no network, no
shipped data) — the FX closes come from an --fx-fixture file.
"""
import json, os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, 'tools/screener_pack.py')

STOCKS = ['TSLA', 'PLTR', 'MSTR', 'IBIT', 'MU', 'SPCX', 'META', 'BRK.B',
          'AAPL', 'AMZN', 'MSFT', 'NFLX', 'SPOT', 'XYZ', 'GOOGL', 'NVDA']
INDS = ['WTI', 'GOLD', 'US10Y', 'VIX', 'DIA', 'QQQ', 'USDCAD', 'DXY']
DATES = ['2026-11-30', '2026-12-01', '2026-12-02']
BASE = {s: 100.0 + i for i, s in enumerate(STOCKS)}
BASE['QQQ'] = None
UNITS = {'WTI': 'usd-barrel', 'GOLD': 'usd-oz', 'US10Y': 'pct', 'VIX': 'pts',
         'DIA': 'usd', 'QQQ': 'usd', 'USDCAD': 'fx', 'DXY': 'pts'}

n = 0
f = 0


def chk(name, ok, info=''):
    global n, f
    n += 1
    if not ok:
        f += 1
        print('FAIL', name, info)


def run(args):
    p = subprocess.run([sys.executable, TOOL] + args, capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def make_fixtures(td, ind_end='2026-12-02', base_override=None,
                  stock_daily_close=None):
    """Write old pack + cmp-daily + ind-daily + stock-daily + FX fixture.
    ind_end is the last indicator day ('2026-12-02' normal, '2026-12-01'
    for the lag case). Returns (pack_path, cmp_path, daily_dir, fx_path,
    out_path)."""
    base = dict(BASE)
    if base_override:
        base.update(base_override)
    old = {'asOf': '2026-11-23', 'pack': 'maple-leaf-screener', 'removable': True,
           'version': 13, 'sources': 'old',
           'rows': [{'symbol': s, 'name': 'Test ' + s, 'baseClose': base[s],
                     'price': 1.0, 'prevClose': 1.0, 'dayChange': 0.0,
                     'dayChangePct': 0.0, 'ytdPct': 0.0} for s in STOCKS],
           'indicators': [{'symbol': s, 'name': 'Test ' + s,
                           'baseClose': 0.7302 if s == 'USDCAD' else None,
                           'unit': UNITS[s], 'price': 1.0, 'prevClose': 1.0,
                           'dayChange': 0.0, 'dayChangePct': 0.0, 'ytdPct': None}
                          for s in INDS]}
    pack_path = os.path.join(td, 'pack.json')
    json.dump(old, open(pack_path, 'w'))
    syms = {}
    for i, s in enumerate(STOCKS):
        # TSLA uses hand-checked values; the rest get distinct closes.
        if s == 'TSLA':
            closes = [400.10, 405.20, 410.30]
        else:
            closes = [100.0 + i, 101.0 + i, 102.0 + i]
        syms[s] = {'kind': 'stock', 'dates': list(DATES), 'closes': closes,
                   'baseClose': base[s],
                   # Faithful to the real cmp-daily shape: the guard
                   # resolves the pack base date from baseDate/basis.
                   'baseDate': '2026-06-12' if s == 'SPCX' else '2025-12-31',
                   'basis': 'listing' if s == 'SPCX' else 'launch'}
    syms['QQQ'] = {'kind': 'stock', 'dates': list(DATES),
                   'closes': [600.00, 608.45, 651.03], 'baseClose': 614.31}
    cmp_doc = {'asOf': '2026-12-02', 'symbols': syms}
    cmp_path = os.path.join(td, 'cmp-daily.json')
    json.dump(cmp_doc, open(cmp_path, 'w'))
    daily_dir = os.path.join(td, 'daily')
    os.makedirs(daily_dir, exist_ok=True)
    ind_series = {'WTI': [('2026-11-30', 78.5), ('2026-12-01', 79.0), ('2026-12-02', 80.25)],
                  'GOLD': [('2026-11-30', 3500.0), ('2026-12-01', 3515.4), ('2026-12-02', 3634.4)],
                  'US10Y': [('2026-11-30', 4.900), ('2026-12-01', 4.912), ('2026-12-02', 4.918)],
                  'VIX': [('2026-11-30', 20.00), ('2026-12-01', 19.26), ('2026-12-02', 18.38)],
                  'DIA': [('2026-11-30', 480.00), ('2026-12-01', 481.08), ('2026-12-02', 495.8)]}
    for s, fname in [('WTI', 'ind-daily-wti.json'), ('GOLD', 'ind-daily-gold.json'),
                     ('US10Y', 'ind-daily-us10y.json'), ('VIX', 'ind-daily-vix.json'),
                     ('DIA', 'ind-daily-dia.json')]:
        days = ind_series[s] if ind_end == '2026-12-02' else ind_series[s][:2]
        doc = {'asOf': ind_end, 'days': [{'date': d, 'close': c} for d, c in days]}
        json.dump(doc, open(os.path.join(daily_dir, fname), 'w'))
    for i, s in enumerate(STOCKS):
        last = 410.30 if s == 'TSLA' else 102.0 + i
        if stock_daily_close is not None and s in stock_daily_close:
            last = stock_daily_close[s]
        doc = {'asOf': '2026-12-02',
               'days': [{'date': '2026-12-01', 'close': 405.20 if s == 'TSLA' else 101.0 + i},
                        {'date': '2026-12-02', 'close': last}]}
        json.dump(doc, open(os.path.join(daily_dir, f'stock-daily-{s}.json'), 'w'))
    fx = {'USDCAD': [['2026-11-30', 0.6980], ['2026-12-01', 0.6972], ['2026-12-02', 0.6962]],
          'DXY': [['2026-11-30', 103.50], ['2026-12-01', 103.81], ['2026-12-02', 104.34]]}
    # Bars AFTER asOf: the tool must ignore them (FX trades weekends).
    fx['USDCAD'].append(['2026-12-03', 0.6900])
    fx['DXY'].append(['2026-12-05', 105.00])
    fx_path = os.path.join(td, 'fx.json')
    json.dump(fx, open(fx_path, 'w'))
    return pack_path, cmp_path, daily_dir, fx_path, os.path.join(td, 'out.json')


td = tempfile.mkdtemp(prefix='packfix-')
try:
    pack_path, cmp_path, daily_dir, fx_path, out = make_fixtures(td)
    code, stdout, err = run(['--out', out, '--pack', pack_path, '--cmp', cmp_path,
                             '--daily-dir', daily_dir, '--fx-fixture', fx_path])
    chk('regen writes', code == 0, err)
    doc = json.load(open(out))
    chk('asOf is the newest session', doc['asOf'] == '2026-12-02', doc['asOf'])
    chk('version bumps by one', doc['version'] == 14, doc['version'])
    chk('pack id preserved', doc['pack'] == 'maple-leaf-screener')
    tsla = [r for r in doc['rows'] if r['symbol'] == 'TSLA'][0]
    chk('TSLA price/prev', tsla['price'] == 410.30 and tsla['prevClose'] == 405.20, tsla)
    chk('TSLA dayChange', tsla['dayChange'] == 5.10, tsla)
    chk('TSLA dayChangePct', tsla['dayChangePct'] == 1.26, tsla)
    chk('TSLA ytdPct', tsla['ytdPct'] == 310.30, tsla)  # fixture baseClose is 100.0
    chk('TSLA baseClose preserved', tsla['baseClose'] == BASE['TSLA'], tsla)
    chk('row order is the Desk order', [r['symbol'] for r in doc['rows']] == STOCKS)
    chk('indicator order is the Desk order', [r['symbol'] for r in doc['indicators']] == INDS)
    qqq = [r for r in doc['indicators'] if r['symbol'] == 'QQQ'][0]
    chk('QQQ price/prev', qqq['price'] == 651.03 and qqq['prevClose'] == 608.45, qqq)
    chk('QQQ dayChangePct', qqq['dayChangePct'] == 7.0, qqq)
    chk('QQQ ytdPct stays null (no baseClose)', qqq['ytdPct'] is None, qqq)
    fx_row = [r for r in doc['indicators'] if r['symbol'] == 'USDCAD'][0]
    chk('USDCAD ignores the post-asOf bar', fx_row['price'] == 0.6962 and fx_row['prevClose'] == 0.6972, fx_row)
    chk('USDCAD dayChangePct', fx_row['dayChangePct'] == -0.14, fx_row)
    chk('USDCAD ytdPct vs baseClose', fx_row['ytdPct'] == -4.66, fx_row)
    dxy = [r for r in doc['indicators'] if r['symbol'] == 'DXY'][0]
    chk('DXY ignores the weekend bar', dxy['price'] == 104.34 and dxy['prevClose'] == 103.81, dxy)
    chk('US10Y keeps 3dp', [r for r in doc['indicators'] if r['symbol'] == 'US10Y'][0]['price'] == 4.918)
    chk('sources names the session', '2 Dec 2026 closes' in doc['sources'] and 'prev close 1 Dec 2026' in doc['sources'], doc['sources'])
    chk('sources names the old pack', 'was 23 Nov 2026 closes' in doc['sources'], doc['sources'])

    # check-only: passes on a just-written pack, fails after tampering.
    code, _, err = run(['--check-only', '--out', out, '--pack', pack_path,
                        '--cmp', cmp_path, '--daily-dir', daily_dir,
                        '--fx-fixture', fx_path])
    chk('check-only passes on a fresh pack', code == 0, err)

    # Idempotency: rerunning against the pack just written changes
    # nothing — no version bump, no sources rewrite, byte-identical
    # output. (Chief review: a version-only rerun would commit every
    # 5 minutes while WTI/GOLD lag.)
    out2 = os.path.join(td, 'out2.json')
    code, _, err = run(['--out', out2, '--pack', out, '--cmp', cmp_path,
                        '--daily-dir', daily_dir, '--fx-fixture', fx_path])
    chk('rerun with unchanged data succeeds', code == 0, err)
    doc2 = json.load(open(out2))
    chk('rerun does not bump the version', doc2['version'] == 14, doc2['version'])
    chk('rerun does not rewrite sources', doc2['sources'] == doc['sources'], doc2['sources'])
    chk('rerun output is byte-identical', open(out2, 'rb').read() == open(out, 'rb').read())
    code, _, err = run(['--check-only', '--out', out2, '--pack', out,
                        '--cmp', cmp_path, '--daily-dir', daily_dir,
                        '--fx-fixture', fx_path])
    chk('check-only passes on the rerun pack', code == 0, err)

    tampered = json.load(open(out))
    tampered['rows'][0]['price'] = 999.99
    json.dump(tampered, open(out, 'w'))
    code, _, err = run(['--check-only', '--out', out, '--pack', pack_path,
                        '--cmp', cmp_path, '--daily-dir', daily_dir,
                        '--fx-fixture', fx_path])
    chk('check-only fails on a tampered pack', code == 1, err)

    # Indicator files lagging a day do NOT refuse: the pack advances to
    # the slowest source's date (1 Dec), with every row priced on it.
    td2 = tempfile.mkdtemp(prefix='packfix2-')
    try:
        p2, c2, d2, fx2, out2 = make_fixtures(td2, ind_end='2026-12-01')
        code, _, err = run(['--out', out2, '--pack', p2, '--cmp', c2,
                            '--daily-dir', d2, '--fx-fixture', fx2])
        chk('lagging indicators advance the pack to 1 Dec', code == 0, err)
        doc2 = json.load(open(out2))
        chk('lag pack asOf is 1 Dec', doc2['asOf'] == '2026-12-01', doc2['asOf'])
        tsla2 = [r for r in doc2['rows'] if r['symbol'] == 'TSLA'][0]
        chk('lag pack prices stocks on 1 Dec', tsla2['price'] == 405.20 and tsla2['prevClose'] == 400.10, tsla2)
        wti2 = [r for r in doc2['indicators'] if r['symbol'] == 'WTI'][0]
        chk('lag pack prices WTI on 1 Dec', wti2['price'] == 79.0 and wti2['prevClose'] == 78.5, wti2)
        fx2row = [r for r in doc2['indicators'] if r['symbol'] == 'USDCAD'][0]
        chk('lag pack prices FX on 1 Dec', fx2row['price'] == 0.6972 and fx2row['prevClose'] == 0.6980, fx2row)
        chk('lag sources names 1 Dec', '1 Dec 2026 closes' in doc2['sources'] and 'prev close 30 Nov 2026' in doc2['sources'], doc2['sources'])
    finally:
        shutil.rmtree(td2)

    # cmp-daily baseClose disagreeing with the pack refuses.
    td3 = tempfile.mkdtemp(prefix='packfix3-')
    try:
        p3, c3, d3, fx3, out3 = make_fixtures(td3)
        # Override the CMP base so it disagrees with the pack's base.
        cmp_doc = json.load(open(c3))
        cmp_doc['symbols']['TSLA']['baseClose'] = 999.99
        json.dump(cmp_doc, open(c3, 'w'))
        code, _, err = run(['--out', out3, '--pack', p3, '--cmp', c3,
                            '--daily-dir', d3, '--fx-fixture', fx3])
        chk('baseClose mismatch refuses', code == 1, err)
        chk('baseClose refusal writes nothing', not os.path.exists(out3))
    finally:
        shutil.rmtree(td3)

    # stock-daily close disagreeing with cmp-daily refuses.
    td4 = tempfile.mkdtemp(prefix='packfix4-')
    try:
        p4, c4, d4, fx4, out4 = make_fixtures(td4, stock_daily_close={'TSLA': 999.99})
        code, _, err = run(['--out', out4, '--pack', p4, '--cmp', c4,
                            '--daily-dir', d4, '--fx-fixture', fx4])
        chk('stock-daily mismatch refuses', code == 1, err)
        chk('stock-daily refusal writes nothing', not os.path.exists(out4))
    finally:
        shutil.rmtree(td4)

    # Fewer than two FX bars on/before asOf refuses (never carry a stale
    # FX row forward under a new asOf).
    td5 = tempfile.mkdtemp(prefix='packfix5-')
    try:
        p5, c5, d5, fx5, out5 = make_fixtures(td5)
        fx_doc = json.load(open(fx5))
        fx_doc['DXY'] = [['2026-12-02', 104.34]]
        json.dump(fx_doc, open(fx5, 'w'))
        code, _, err = run(['--out', out5, '--pack', p5, '--cmp', c5,
                            '--daily-dir', d5, '--fx-fixture', fx5])
        chk('single FX bar refuses', code == 1, err)
        chk('FX refusal writes nothing', not os.path.exists(out5))
    finally:
        shutil.rmtree(td5)

    # January rollover (review item 2): cmp-daily asOf Mon 4 Jan 2027
    # whose series includes the Dec 31, 2026 close. The rolled pack
    # (baseClose = the Dec 31 close, ytdBasis added by the roll) must
    # pass the guard and keep ytdBasis; the pre-roll pack (baseClose =
    # the launch close, no ytdBasis — the 2026 state) must also pass
    # (one roll behind is legitimate) rather than refusing.
    def make_rollover_fixtures(td, pack_base, with_basis):
        D27 = ['2026-12-30', '2026-12-31', '2027-01-04']
        LAUNCH, DEC31, JAN4 = 90.0, 110.0, 112.0
        old = {'asOf': '2026-12-31', 'pack': 'maple-leaf-screener', 'removable': True,
               'version': 17, 'sources': 'old',
               'rows': [{'symbol': s, 'name': 'Test ' + s, 'baseClose': pack_base,
                         'price': DEC31, 'prevClose': DEC31, 'dayChange': 0.0,
                         'dayChangePct': 0.0, 'ytdPct': 0.0,
                         **({'ytdBasis': 'ytd'} if with_basis else {})} for s in STOCKS],
               'indicators': [{'symbol': s, 'name': 'Test ' + s,
                               'baseClose': 0.7302 if s == 'USDCAD' else None,
                               'unit': UNITS[s], 'price': 1.0, 'prevClose': 1.0,
                               'dayChange': 0.0, 'dayChangePct': 0.0, 'ytdPct': None}
                              for s in INDS]}
        pack_path = os.path.join(td, 'pack.json')
        json.dump(old, open(pack_path, 'w'))
        syms = {}
        for s in STOCKS:
            syms[s] = {'kind': 'stock', 'dates': list(D27),
                       'closes': [100.0, DEC31, JAN4], 'baseClose': LAUNCH,
                       'baseDate': '2026-06-12' if s == 'SPCX' else '2025-12-31',
                       'basis': 'listing' if s == 'SPCX' else 'launch'}
        syms['QQQ'] = {'kind': 'stock', 'dates': list(D27),
                       'closes': [600.0, 610.0, 615.0], 'baseClose': 614.31,
                       'baseDate': '2025-12-31', 'basis': 'launch'}
        cmp_doc = {'asOf': '2027-01-04', 'symbols': syms}
        cmp_path = os.path.join(td, 'cmp-daily.json')
        json.dump(cmp_doc, open(cmp_path, 'w'))
        daily_dir = os.path.join(td, 'daily')
        os.makedirs(daily_dir, exist_ok=True)
        ind_series = {'WTI': [('2026-12-30', 78.5), ('2026-12-31', 79.0), ('2027-01-04', 80.25)],
                      'GOLD': [('2026-12-30', 3500.0), ('2026-12-31', 3515.4), ('2027-01-04', 3634.4)],
                      'US10Y': [('2026-12-30', 4.900), ('2026-12-31', 4.912), ('2027-01-04', 4.918)],
                      'VIX': [('2026-12-30', 20.00), ('2026-12-31', 19.26), ('2027-01-04', 18.38)],
                      'DIA': [('2026-12-30', 480.00), ('2026-12-31', 481.08), ('2027-01-04', 495.8)]}
        for s, fname in [('WTI', 'ind-daily-wti.json'), ('GOLD', 'ind-daily-gold.json'),
                         ('US10Y', 'ind-daily-us10y.json'), ('VIX', 'ind-daily-vix.json'),
                         ('DIA', 'ind-daily-dia.json')]:
            doc = {'asOf': '2027-01-04', 'days': [{'date': d, 'close': c} for d, c in ind_series[s]]}
            json.dump(doc, open(os.path.join(daily_dir, fname), 'w'))
        for s in STOCKS:
            doc = {'asOf': '2027-01-04',
                   'days': [{'date': '2026-12-31', 'close': DEC31},
                            {'date': '2027-01-04', 'close': JAN4}]}
            json.dump(doc, open(os.path.join(daily_dir, f'stock-daily-{s}.json'), 'w'))
        fx = {'USDCAD': [['2026-12-30', 0.6980], ['2026-12-31', 0.6972], ['2027-01-04', 0.6962]],
              'DXY': [['2026-12-30', 103.50], ['2026-12-31', 103.81], ['2027-01-04', 104.34]]}
        fx['USDCAD'].append(['2027-01-05', 0.6900])  # after asOf: must be ignored
        fx_path = os.path.join(td, 'fx.json')
        json.dump(fx, open(fx_path, 'w'))
        return pack_path, cmp_path, daily_dir, fx_path, os.path.join(td, 'out.json')

    td6 = tempfile.mkdtemp(prefix='packfix6-')
    try:
        p6, c6, d6, fx6, out6 = make_rollover_fixtures(td6, 110.0, True)
        code, _, err = run(['--out', out6, '--pack', p6, '--cmp', c6,
                            '--daily-dir', d6, '--fx-fixture', fx6])
        chk('rolled pack: Jan 4 run exits 0', code == 0, err)
        doc6 = json.load(open(out6))
        chk('rolled pack: asOf advances to Jan 4', doc6['asOf'] == '2027-01-04', doc6['asOf'])
        tsla6 = [r for r in doc6['rows'] if r['symbol'] == 'TSLA'][0]
        chk('rolled pack: ytdPct vs the Dec 31 base', tsla6['ytdPct'] == 1.82, tsla6)
        chk('rolled pack: ytdBasis preserved', tsla6.get('ytdBasis') == 'ytd', tsla6)
        chk('rolled pack: baseClose stays the Dec 31 close', tsla6['baseClose'] == 110.0, tsla6)
    finally:
        shutil.rmtree(td6)

    td7 = tempfile.mkdtemp(prefix='packfix7-')
    try:
        p7, c7, d7, fx7, out7 = make_rollover_fixtures(td7, 90.0, False)
        code, _, err = run(['--out', out7, '--pack', p7, '--cmp', c7,
                            '--daily-dir', d7, '--fx-fixture', fx7])
        chk('pre-roll pack: Jan 4 run exits 0 (one roll behind)', code == 0, err)
        doc7 = json.load(open(out7))
        tsla7 = [r for r in doc7['rows'] if r['symbol'] == 'TSLA'][0]
        chk('pre-roll pack: ytdPct vs the launch base', tsla7['ytdPct'] == 24.44, tsla7)
        chk('pre-roll pack: no ytdBasis invented', 'ytdBasis' not in tsla7, tsla7)
    finally:
        shutil.rmtree(td7)
finally:
    shutil.rmtree(td)

print('screener pack checks', n, 'fail', f)
sys.exit(1 if f else 0)
