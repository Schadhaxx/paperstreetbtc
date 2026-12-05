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

print('YEAR ROLLOVER CHECKS', n, 'FAIL', f)
sys.exit(1 if f else 0)
