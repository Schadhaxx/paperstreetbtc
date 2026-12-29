#!/usr/bin/env python3
"""The January rollover (§4/§10): the first 2027 session rolls the
pack's tile-YTD base to the Dec 31, 2026 close, the daily file keeps
the launch base, and the weekly note says since launch. No network;
synthetic bars.

The first 2027 session is Mon 4 Jan 2027 (Jan 1 is a holiday, Jan 2-3
are the weekend); a session is final at 16:15 ET, so the run is at
16:30 ET. A run at 16:00 on Jan 4 still has cutoff Dec 31, 2026 and
does NOT roll."""
import datetime as dt, json, os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import cmp_daily as cd
import stock_weekly as sw

n = 0; f = 0
def chk(name, ok, info=''):
    global n, f
    n += 1
    if not ok:
        f += 1
        print('FAIL', name, info)

def run_cd(args):
    p = subprocess.run([sys.executable, os.path.join(ROOT, 'tools/cmp_daily.py')] + args,
                       capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr

def run_sw(args):
    p = subprocess.run([sys.executable, os.path.join(ROOT, 'tools/stock_weekly.py')] + args,
                       capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr

NOW = '2027-01-04T16:30:00-05:00'
FIRST = dt.date(2026, 1, 2)
CUTOFF = dt.date(2027, 1, 4)
LAUNCH_BASE = 449.72   # Dec 31, 2025 close (the daily file keeps this)
DEC31_2026 = 500.00    # Dec 31, 2026 close (the pack's new tile-YTD base)
JAN4_2027 = 510.00     # Jan 4, 2027 close (the first 2027 session)

sessions = sw.expected_sessions(FIRST, CUTOFF)
chk('first 2027 session is Mon 4 Jan 2027', CUTOFF in sessions and dt.date(2027, 1, 1) not in sessions)
chk('Dec 31 2026 is a session', dt.date(2026, 12, 31) in sessions)
# a run at 16:00 on Jan 4 is still on the Dec 31, 2026 cutoff (not final yet)
chk('16:00 run does not roll (cutoff still Dec 31, 2026)',
    sw.cutoff_date(sw.parse_now('2027-01-04T16:00:00-05:00')) == dt.date(2026, 12, 31))
chk('16:30 run rolls (cutoff Jan 4, 2027)',
    sw.cutoff_date(sw.parse_now(NOW)) == CUTOFF)

closes = {}
for i, d in enumerate(sessions):
    closes[d] = round(400.0 + i * 0.1, 2)
closes[dt.date(2025, 12, 31)] = LAUNCH_BASE
closes[dt.date(2026, 12, 31)] = DEC31_2026
closes[dt.date(2027, 1, 4)] = JAN4_2027
bars = [{'date': d.isoformat(), 'close': closes[d]} for d in sorted(closes)]
ohlc = [{'date': d.isoformat(), 'open': closes[d], 'high': closes[d], 'low': closes[d], 'close': closes[d]}
        for d in sorted(closes)]

# the pre-roll pack: still on the launch base (the state on Dec 31, 2026)
pre_pack = {'asOf': '2026-12-31', 'rows': [
    {'symbol': 'TSLA', 'baseClose': LAUNCH_BASE, 'price': JAN4_2027,
     'prevClose': DEC31_2026, 'dayChange': 2.0, 'ytdPct': 13.40, 'ytdBasis': 'ytd', 'name': 'Tesla'},
]}
# the rolled pack: baseClose is the Dec 31, 2026 close, ytdPct vs it
rolled_pack = {'asOf': '2027-01-04', 'rows': [
    {'symbol': 'TSLA', 'baseClose': DEC31_2026, 'price': JAN4_2027,
     'prevClose': DEC31_2026, 'dayChange': 2.0, 'ytdPct': 2.00, 'ytdBasis': 'ytd', 'name': 'Tesla'},
]}

td = tempfile.mkdtemp(prefix='rollover-')
try:
    fx = {'now': NOW, 'symbols': {'TSLA': bars}}
    fx_path = os.path.join(td, 'bars.json')
    json.dump(fx, open(fx_path, 'w'))
    out = os.path.join(td, 'cmp-daily.json')

    # (1) THE REAL ORDER (review item 1): the full daily run against
    # the PRE-ROLL pack must succeed. The pack check runs BEFORE
    # write_pack, so a pre-roll pack used to deadlock the first 2027
    # run (exit 1, nothing written). One roll behind is now accepted
    # — the roll happens later in the same run — so the nightly run
    # proceeds. (A fixture run does not itself write the pack; the
    # roll is exercised in step (2).)
    pre_path = os.path.join(td, 'pack-pre.json')
    json.dump(pre_pack, open(pre_path, 'w'))
    code, _, err = run_cd(['--fixture', fx_path, '--pack', pre_path, '--out', out, '--weekly-dir', td])
    chk('pre-roll pack: daily run exits 0 in the real order', code == 0, err)
    doc = json.load(open(out))
    s = doc['symbols']['TSLA']
    chk('pre-roll pack: daily asOf is the first 2027 session', doc['asOf'] == '2027-01-04', doc['asOf'])
    chk('pre-roll pack: daily file keeps the launch baseClose', s['baseClose'] == LAUNCH_BASE and s['baseDate'] == '2025-12-31', s)

    # (1b) The MUST, preserved: a pack whose baseClose matches NEITHER
    # roll still fails loud and writes nothing.
    wrong = json.loads(json.dumps(pre_pack)); wrong['rows'][0]['baseClose'] = 1.0
    wrong_path = os.path.join(td, 'pack-wrong.json')
    json.dump(wrong, open(wrong_path, 'w'))
    out2 = os.path.join(td, 'cmp-daily-2.json')
    code, _, err = run_cd(['--fixture', fx_path, '--pack', wrong_path, '--out', out2, '--weekly-dir', td])
    chk('wrong pack baseClose still fails the pack check (MUST)', code == 1 and 'pack base' in err.lower(), err)
    chk('failed run writes nothing', not os.path.exists(out2))

    # (2) write_pack rolls the pre-roll pack to the Dec 31, 2026 base.
    built = cd.build_symbol('TSLA', closes, NOW, rolled_pack['rows'][0])
    pack_path = os.path.join(td, 'pack.json')
    json.dump(pre_pack, open(pack_path, 'w'))
    pack = json.load(open(pack_path))
    changes = cd.write_pack(pack_path, pack, {'TSLA': built}, '2027-01-04')
    rolled = json.load(open(pack_path))
    row = rolled['rows'][0]
    chk('write_pack reports the roll', len(changes) == 1 and 'TSLA' in changes[0], changes)
    chk('pack baseClose is now the Dec 31, 2026 close', row['baseClose'] == DEC31_2026, row)
    chk('pack ytdPct is vs the Dec 31, 2026 base', row['ytdPct'] == 2.00, row)
    chk('pack ytdBasis is ytd', row['ytdBasis'] == 'ytd', row)
    chk('pack price/prevClose/name preserved',
        row['price'] == JAN4_2027 and row['prevClose'] == DEC31_2026 and row['name'] == 'Tesla', row)
    # idempotent: a second roll in the same year is a no-op
    chk('second roll in the same year is a no-op',
        cd.write_pack(pack_path, json.load(open(pack_path)), {'TSLA': built}, '2027-01-04') == [])

    # (2b) Review fix (Dec 9, Ping Bot #2): validate BEFORE writing — a
    # rolled pack that fails validation never replaces the pack file
    # and leaves no temp file behind.
    json.dump(pre_pack, open(pack_path, 'w'))
    _before = open(pack_path).read()
    try:
        cd.write_pack(pack_path, json.load(open(pack_path)), {'TSLA': built}, '2027-01-04', validate=lambda r: ['boom'])
        _raised = False
    except RuntimeError as e:
        _raised = 'failed validation' in str(e)
    chk('write_pack: failed validation raises', _raised)
    chk('write_pack: failed validation leaves the pack file unchanged', open(pack_path).read() == _before)
    chk('write_pack: failed validation leaves no temp file', not os.path.exists(pack_path + '.tmp'))
    _seen = []
    cd.write_pack(pack_path, json.load(open(pack_path)), {'TSLA': built}, '2027-01-04', validate=lambda r: (_seen.append(r[0]['baseClose']) or []))
    chk('write_pack: validator sees the ROLLED rows before the rename', _seen == [DEC31_2026], _seen)
    chk('write_pack: clean validation writes the roll', json.load(open(pack_path))['rows'][0]['baseClose'] == DEC31_2026)

    # (3) with the rolled pack, the daily run succeeds and the daily
    # file keeps the launch base (only the pack rolls).
    code, _, err = run_cd(['--fixture', fx_path, '--pack', pack_path, '--out', out, '--weekly-dir', td])
    chk('rolled pack: daily run exits 0', code == 0, err)
    doc = json.load(open(out))
    s = doc['symbols']['TSLA']
    chk('daily asOf is the first 2027 session', doc['asOf'] == '2027-01-04', doc['asOf'])
    chk('daily file keeps the launch baseClose', s['baseClose'] == LAUNCH_BASE and s['baseDate'] == '2025-12-31', s)
    chk('daily series starts at firstSession 2026-01-02', s['dates'][0] == '2026-01-02')
    chk('daily last close is the Jan 4 close', s['closes'][-1] == JAN4_2027 and s['dates'][-1] == '2027-01-04')

    # (4) the weekly file: note is launch-based (since launch, not
    # YTD 2027 — the file is cumulative since launch) and the
    # pack check passes against the rolled pack.
    wfx = {'now': NOW, 'symbols': {'TSLA': ohlc}}
    wfx_path = os.path.join(td, 'bars-w.json')
    json.dump(wfx, open(wfx_path, 'w'))
    code, _, err = run_sw(['--fixture', wfx_path, '--pack', pack_path, '--out-dir', td])
    chk('weekly run exits 0', code == 0, err)
    wdoc = json.load(open(os.path.join(td, 'stock-weekly-TSLA.json')))
    chk('weekly note says since launch (not YTD 2027)', 'since launch' in wdoc['note'] and 'YTD' not in wdoc['note'], wdoc['note'])
    chk('weekly file keeps the launch baseClose', wdoc['baseClose'] == LAUNCH_BASE and wdoc['baseSession'] == '2025-12-31', wdoc)
    chk('weekly last candle is the Jan 4 week', wdoc['weeks'][-1]['close'] == JAN4_2027, wdoc['weeks'][-1])

    # (5) The weekly job tolerates the pre-roll pack too (the same
    # one-roll rule as the daily job): in the nightly order it runs
    # after cmp_daily, but standalone it must not fail on the
    # un-rolled pack.
    td2 = os.path.join(td, 'weekly-pre')
    os.makedirs(td2, exist_ok=True)
    code, _, err = run_sw(['--fixture', wfx_path, '--pack', pre_path, '--out-dir', td2])
    chk('weekly run against the pre-roll pack exits 0', code == 0, err)
    wdoc2 = json.load(open(os.path.join(td2, 'stock-weekly-TSLA.json')))
    chk('weekly pre-roll file keeps the launch baseClose', wdoc2['baseClose'] == LAUNCH_BASE and wdoc2['baseSession'] == '2025-12-31', wdoc2)
finally:
    shutil.rmtree(td)

# (6) r3: legacy basis alias. Files written before the rename say 'ytd'
# for the same since-launch series; the validators read it as launch,
# so the existing data still validates (never hand-edited).
chk("norm_basis('ytd') == 'launch'", sw.norm_basis('ytd') == 'launch')
chk("norm_basis keeps 'launch'/'listing'", sw.norm_basis('launch') == 'launch' and sw.norm_basis('listing') == 'listing')
_fx = os.path.join(ROOT, 'tests/fixtures/site-data-2026-11-27/stock-weekly-TSLA.json')
_d = json.load(open(_fx)); _d['basis'] = 'ytd'
_bad = [b for b in sw.validate_doc(_d, None) if 'basis' in b]
chk('weekly doc with legacy basis ytd validates', not _bad, _bad)
_d['basis'] = 'bogus'
chk('weekly doc with an unknown basis still fails', any('basis' in b for b in sw.validate_doc(_d, None)))

# (7) r3: a pack still one roll behind past the January grace window
# warns loudly (and never raises — raising would block write_pack and
# deadlock the roll).
import contextlib, io
_cl = {dt.date(2025, 12, 31): LAUNCH_BASE, dt.date(2026, 12, 31): DEC31_2026}
_buf = io.StringIO()
with contextlib.redirect_stdout(_buf), contextlib.redirect_stderr(io.StringIO()):
    w_early = sw.pack_roll_behind_warning('TSLA', _cl, LAUNCH_BASE, dt.date(2027, 1, 4), cd.pack_base_date)
    w_late = sw.pack_roll_behind_warning('TSLA', _cl, LAUNCH_BASE, dt.date(2027, 1, 20), cd.pack_base_date)
    w_rolled = sw.pack_roll_behind_warning('TSLA', _cl, DEC31_2026, dt.date(2027, 1, 20), cd.pack_base_date)
chk('one roll behind on Jan 4 2027: no warning (the roll runs later this run)', w_early == '')
chk('one roll behind on Jan 20 2027: warning', 'has not run' in w_late and '::warning::' in _buf.getvalue(), w_late)
chk('rolled pack on Jan 20 2027: no warning', w_rolled == '')
# Review fix (Dec 9, Portfolio #3): "past Jan 7" — silent on 7 Jan,
# warns from 8 Jan (the old rule first warned on 9 Jan).
with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
    w_j7 = sw.pack_roll_behind_warning('TSLA', _cl, LAUNCH_BASE, dt.date(2027, 1, 7), cd.pack_base_date)
    w_j8 = sw.pack_roll_behind_warning('TSLA', _cl, LAUNCH_BASE, dt.date(2027, 1, 8), cd.pack_base_date)
chk('grace: one roll behind on Jan 7 2027: no warning', w_j7 == '', w_j7)
chk('grace: one roll behind on Jan 8 2027: warning (past Jan 7)', 'has not run' in w_j8, w_j8)
import screener_pack as _sp0
_sq = {'basis': 'launch', 'baseDate': '2025-12-31', 'baseClose': 600.0, 'dates': ['2026-12-31', '2027-01-07', '2027-01-08'], 'closes': [610.0, 611.0, 612.0]}
for _day, _want in (('2027-01-07', False), ('2027-01-08', True)):
    _b = io.StringIO()
    with contextlib.redirect_stdout(_b):
        _sp0.pack_base_close_ok(600.0, _sq, _day)
    chk('grace: screener_pack one roll behind on %s warns=%s' % (_day, _want), ('::warning::' in _b.getvalue()) == _want, _b.getvalue())
chk('grace: screener_pack shares stock_weekly constant', _sp0.PACK_ROLL_GRACE_DAYS is sw.PACK_ROLL_GRACE_DAYS and _sp0.pack_roll_grace_over is sw.pack_roll_grace_over)

# (8) r3: indicator tile bases (USDCAD; QQQ if it ever gets one) roll
# like the stock rows, so the QQQ guard cannot deadlock in 2028.
import screener_pack as sp
_ps = [(dt.date(2025, 12, 31), 0.7302), (dt.date(2026, 12, 31), 0.7411), (dt.date(2027, 1, 4), 0.7420)]
chk('USDCAD base unchanged in 2026', sp.roll_indicator_base('USDCAD', 0.7302, _ps[:1], dt.date(2026, 12, 8)) == 0.7302)
chk('USDCAD base rolls to the Dec 31 2026 close in 2027', sp.roll_indicator_base('USDCAD', 0.7302, _ps, dt.date(2027, 1, 4)) == 0.7411)
chk('null indicator base stays null', sp.roll_indicator_base('QQQ', None, _ps, dt.date(2027, 1, 4)) is None)
# Review fix (Dec 9, Portfolio #2): a missing 31 Dec bar is never taken
# silently — the earlier bar is used and a ::warning:: names its date.
_b = io.StringIO()
with contextlib.redirect_stdout(_b):
    _r = sp.roll_indicator_base('USDCAD', 0.7302, [(dt.date(2025, 12, 31), 0.7302), (dt.date(2026, 12, 30), 0.7400), (dt.date(2027, 1, 4), 0.7420)], dt.date(2027, 1, 4))
chk('USDCAD missing Dec 31 bar: rolls to the Dec 30 close', _r == 0.74, _r)
chk('USDCAD missing Dec 31 bar: ::warning:: names 2026-12-30', '::warning::USDCAD: no 2026-12-31 bar (missing)' in _b.getvalue() and '2026-12-30' in _b.getvalue(), _b.getvalue())
_b = io.StringIO()
with contextlib.redirect_stdout(_b):
    sp.roll_indicator_base('USDCAD', 0.7302, _ps, dt.date(2027, 1, 4))
chk('USDCAD with the Dec 31 bar: no warning', _b.getvalue() == '', _b.getvalue())
_s = {'basis': 'launch', 'baseDate': '2025-12-31', 'baseClose': 600.0,
      'dates': ['2026-12-31', '2027-12-31', '2028-01-03'], 'closes': [610.0, 700.0, 705.0]}
chk('QQQ base rolled each year passes the 2028 guard', sp.pack_base_close_ok(700.0, _s, '2028-01-03'))
chk('QQQ base one roll behind passes the 2028 guard', sp.pack_base_close_ok(610.0, _s, '2028-01-03'))
chk('QQQ base two rolls behind fails the 2028 guard (data error)', not sp.pack_base_close_ok(600.0, _s, '2028-01-03'))

# Jan 2029: 31 Dec 2028 is a Sunday, so the pack base is the last
# session on or before it (Fri 29 Dec 2028), not a missing session.
chk('Jan 2029 pack base is 2028-12-29 (cmp_daily)',
    cd.pack_base_date('TSLA', dt.date(2029, 1, 3)) == dt.date(2028, 12, 29))
chk('Jan 2029 pack base is 2028-12-29 (stock_weekly)',
    sw.pack_base_date('TSLA', dt.date(2029, 1, 3)) == dt.date(2028, 12, 29))
_cl29 = {dt.date(2028, 12, 29): 111.0, dt.date(2029, 1, 2): 112.0}
chk('Jan 2029 pack close matches the 2028-12-29 close',
    cd.pack_close_matches('TSLA', _cl29, 111.0, dt.date(2029, 1, 3)))
_s29 = {'basis': 'launch', 'baseDate': '2025-12-31', 'baseClose': 600.0,
        'dates': ['2028-12-28', '2028-12-29', '2029-01-02'],
        'closes': [110.0, 111.0, 112.0]}
chk('Jan 2029 screener-pack guard accepts the 2028-12-29 base',
    sp.pack_base_close_ok(111.0, _s29, '2029-01-03'))
chk('Jan 2029 screener-pack guard rejects the 2028-12-28 close',
    not sp.pack_base_close_ok(110.0, _s29, '2029-01-03'))

print('YEAR ROLLOVER CHECKS', n, 'FAIL', f)
sys.exit(1 if f else 0)
