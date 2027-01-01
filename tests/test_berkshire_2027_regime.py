#!/usr/bin/env python3
import contextlib, copy, datetime as dt, hashlib, io, json, math, os, re, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import stats as S, backtest as BT, book_stats_reconcile as REC, recap_lib as RL, recap_gen as RG, meta_closes as MC

n = f = 0
def chk(name, ok, info=''):
    global n, f
    n += 1
    if ok: print('PASS', name)
    else: f += 1; print('FAIL', name, str(info)[:400])
near = lambda a, b, t=1e-6: abs(a - b) <= t
P = lambda *x: os.path.join(ROOT, *x)
src = lambda p: open(P(p), encoding='utf-8').read()

LEDGER, BOOK = P('assets/js/ledger.js'), P('assets/js/book.js')
LJ = src('assets/js/ledger.js')
EFF = '2026-12-31'
T27 = {'BTC': .40, 'TSLA': .20, 'STRC': .20, 'META': .10, 'PLTR': .10}
base, start, sleeves, strc = S.parse_ledger(LJ)

chk('2026 launch weights immutable', sleeves['berkshire']['w'] == {'BTC': .40, 'STRC': .20, 'TSLA': .30, 'PLTR': .10})
g = sleeves['berkshire'].get('regime') or {}
chk('regime declared', g.get('effective') == EFF and g.get('target') == T27 and g.get('div') == {'BTC': 1}, g)
chk('only Berkshire Killer has a regime', [k for k, s in sleeves.items() if 'regime' in s] == ['berkshire'])
chk('recap_lib regime matches ledger', RL.REGIMES == {'berkshire': {'effective': EFF, 'target': T27, 'div': {'BTC': 1}}})
chk('strc stays the last ledger key', LJ.rstrip().endswith(']\n};') and LJ.index('regimes:') < LJ.index('strc:') and LJ.index('metaDivs:') < LJ.index('strc:'))

tmp = tempfile.mkdtemp(prefix='bk27-')
def dump(name, obj):
    p = os.path.join(tmp, name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'w').write(obj if isinstance(obj, str) else json.dumps(obj))
    return p

HARNESS = r"""
const fs=require('fs');const [lp,bp,hp,mp,vp]=process.argv.slice(1);
const H=JSON.parse(fs.readFileSync(hp,'utf8')),M=mp?JSON.parse(fs.readFileSync(mp,'utf8')):null;
global.window=globalThis;global.location={search:''};const calls=[];
global.fetch=u=>{u=String(u);calls.push(u);
 if(u.includes('history.json'))return Promise.resolve({ok:true,status:200,json:()=>Promise.resolve(JSON.parse(JSON.stringify(H)))});
 if(M&&u.includes('meta-closes.json'))return Promise.resolve({ok:true,status:200,json:()=>Promise.resolve(M)});
 return Promise.resolve({ok:false,status:404,json:()=>Promise.reject(new Error('404'))});};
console.warn=()=>{};
eval(fs.readFileSync(lp,'utf8'));eval(fs.readFileSync(bp,'utf8'));
window.PSBook.ready.then(B=>{
 const out={dates:B.dates,calls:calls.filter(c=>c.includes('meta-closes')),nav:{},at:{},ev:B.events('berkshire'),reset:B.tl.berkshire.reset||null,stack:{},warn:B.metaWarnings||[]};
 for(const k of B.KEYS){out.nav[k]={};for(const d of B.dates)out.nav[k][d]=B.nav(k,d);}
 for(const d of B.dates.concat(['2027-01-01'])){out.at[d]=B.at('berkshire',d);out.stack[d]=B.btcStack('berkshire',d);}
 out.req26=B.requiredAssets('2026-12-30');out.req27=B.requiredAssets('2026-12-31');
 out.yb27=B.yearBase(2027);out.t26=B.targetOn('berkshire','2026-12-31');out.t27=B.targetOn('berkshire','2027-01-01');
 if(vp){B.loadVehicleData(JSON.parse(fs.readFileSync(vp,'utf8')));out.v={};
  for(const v of ['IBIT','FBTC']){const t=B.tlV[v].berkshire;out.v[v]={reset:t.reset,nav:Object.fromEntries(B.dates.map(d=>[d,B.navV('berkshire',d,v)])),ev:t.evs.filter(e=>e.src),stack:B.btcStack('berkshire',B.last,v),map:B.vehicleMaps[v]};}}
 process.stdout.write(JSON.stringify(out));
}).catch(e=>{process.stdout.write(JSON.stringify({err:String(e.message||e)}));});
"""
def book(lp, hp, mp='', vp=''):
    r = subprocess.run(['node', '-e', HARNESS, lp, BOOK, hp, mp, vp], capture_output=True, text=True, timeout=120)
    if r.returncode: raise RuntimeError(r.stderr)
    return json.loads(r.stdout)

BL = json.load(open(P('tests/fixtures/berkshire-2026-baseline.json')))
D0 = BL['dates']
D0_PRE = [d for d in D0 if d < EFF]
C0 = {d: dict(zip(BL['assets'], row)) for d, row in zip(D0, BL['closes'])}
h0 = dump('base/history.json', {'closes': C0, 'divs': BL['divs']})
h0_pre = dump('base/history-pre.json', {'closes': {d: C0[d] for d in D0_PRE}, 'divs': BL['divs']})
C0M = S.merge_meta_closes(C0, sleeves, P('assets/data/meta-closes.json'))
navs0, _, _ = S.build_sleeve_navs(D0, C0M, base, start, sleeves, strc)
b0 = book(LEDGER, h0, P('assets/data/meta-closes.json'))
b0_pre = book(LEDGER, h0_pre)
for k, want in BL['navs'].items():
    chk(f'{k}: 2026 stats.py NAVs identical to baseline', [navs0[k][d] for d in D0] == want)
    chk(f'{k}: 2026 book.js NAVs identical to baseline', [b0['nav'][k][d] for d in D0] == want)
chk('pre-Dec-31 2026 history never fetches meta-closes', b0_pre['calls'] == [] and b0_pre['reset'] is None)
chk('META required only from 2026-12-31', 'META' not in b0['req26'] and 'META' in b0['req27'])
sj = BL['stats_json']
for k, want in sj['series'].items():
    if k in navs0:
        got = S.series_stats(D0, navs0[k], base, start)
        chk(f'{k}: 2026 stats.json values identical', all(got[x] == want[x] for x in got), [x for x in got if got[x] != want[x]])
for p, hsh in BL['recap_sha256'].items():
    chk(f'{p} SHA-256 unchanged', hashlib.sha256(open(P(p), 'rb').read()).hexdigest() == hsh)
chk('recap guard covers 2026-01..2026-12 and recap/2026', len(BL['recap_sha256']) == 13)
dec = src('recap/2026-12/index.html')
chk('recap/2026-12 keeps the 2026 ledger', '"META"' not in dec and 'const RG=' not in dec)

def sessions(a, b):
    d, out = dt.date.fromisoformat(a), []
    while d.isoformat() <= b:
        if RG.trading(d): out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out
C = copy.deepcopy(C0); M = {EFF: json.load(open(P('assets/data/meta-closes.json')))['closes'][EFF]}
last = C0[D0[-1]]
nxt = (dt.date.fromisoformat(D0[-1]) + dt.timedelta(days=1)).isoformat()
for i, d in enumerate(sessions(nxt, '2027-04-02')):
    C[d] = {a: round(v * (1 + 0.002 * i + 0.01 * math.sin(i + j)), 6) for j, (a, v) in enumerate(last.items())}
    if d >= EFF: M[d] = round(700 * (1 + 0.001 * i + 0.02 * math.cos(i)), 6)
D = sorted(C)
extra = [('2026-12-29', '2026-12-30', 0.03), ('2026-12-30', '2026-12-31', 0.03), ('2026-12-31', '2027-01-04', 0.04), ('2027-01-01', '2027-01-04', 0.03),
         ('2027-01-02', '2027-01-04', 0.03), ('2027-01-03', '2027-01-04', 0.04), ('2027-03-15', '2027-03-16', 0.03)]
frozen = re.sub(r",\n\s*\['(\d{4}-\d\d-\d\d)',[^\]]*\]", lambda m: '' if m.group(1) > D0[-1] else m.group(0), LJ)
rows = ''.join(f",\n    ['{r}', '{r}', '{p}', {a}]" for r, p, a in extra if r > D0[-1])
SL_ = frozen.replace('\n  ]\n};', rows + '\n  ]\n};')
MDIV = "metaDivs: [{ ex: '2026-12-14', pay: '2026-12-22', amt: 0.525 }, { ex: '2027-03-15', pay: '2027-03-27', amt: 0.525 }]"
SL_ = re.sub(r'metaDivs:\s*\[.*?\]', MDIV, SL_, count=1, flags=re.S)
lp = dump('syn/ledger.js', SL_)
hp = dump('syn/history.json', {'closes': C, 'divs': BL['divs']})
mp = dump('syn/meta-closes.json', {'closes': M, 'vendorDivs': {'2027-03-16': 0.525, '2027-02-01': 0.5}})
vd = json.load(open(P('assets/data/vehicle-daily.json')))
for v in ('IBIT', 'FBTC'):
    m = dict(vd['vehicles'][v]); lv = vd['vehicles'][v][-1][1]
    vd['vehicles'][v] = [[d, m.get(d, round(lv * C[d]['BTC'] / last['BTC'] * 1.001, 4))] for d in D]
vp = dump('syn/vehicle.json', vd)

chk('metaDivs never parsed as STRC', len(S.parse_ledger(SL_)[3]) == len(RL.strc_from_ledger(SL_)))
chk('missing META sidecar rejected from 2026-12-31', 'META' in book(lp, hp).get('err', ''))
B = book(lp, hp, mp, vp)
chk('synthetic 2027 book loads', 'err' not in B, B.get('err'))
_, _, sl2, st2 = S.parse_ledger(SL_)
CM = S.merge_meta_closes(C, sl2, mp)
det = {}
navs, evs, sev = S.build_sleeve_navs(D, CM, base, start, sl2, st2, detail=det)
for k in navs:
    chk(f'{k}: book.js == stats.py through 2027', max(abs(navs[k][d] - B['nav'][k][d]) for d in D) < 1e-6)
chk('2026 NAVs unchanged inside a 2027 history', all(navs[k][d] == BL['navs'][k][i] for k in navs for i, d in enumerate(D0)))

pre_sl = {k: {x: y for x, y in s.items() if x != 'regime'} for k, s in sl2.items()}
old, _, _ = S.build_sleeve_navs(D, C, base, start, pre_sl, st2)
chk('zero NAV jump at the Dec 31 close', navs['berkshire'][EFF] == old['berkshire'][EFF] and B['nav']['berkshire'][EFF] == old['berkshire'][EFF])
chk('other sleeves untouched', all(navs[k] == old[k] for k in navs if k != 'berkshire'))
rs = B['reset']
chk('Dec 31 close row stays pre-reset', B['at'][EFF]['h'] == rs['before'] and 'META' not in B['at'][EFF]['h'])
after = B['at']['2027-01-01']['h']
val = {a: u * CM[EFF][a] for a, u in after.items()}; tot = sum(val.values())
chk('exact 40/20/20/10/10 post-reset weights', set(val) == set(T27) and all(near(val[a] / tot, w, 1e-12) for a, w in T27.items()), val)
chk('reset on settled holdings only', near(tot, rs['settled']) and near(tot + B['at'][EFF]['cash'], B['nav']['berkshire'][EFF]) and B['at'][EFF]['cash'] > 0)
chk('target weights switch after Dec 31', B['t26'] == sleeves['berkshire']['w'] and B['t27'] == T27)
ev = {e['record']: e for e in B['ev'] if not e.get('src')}
pre_s, post_s = rs['before']['STRC'], rs['after']['STRC']
chk('pre/post STRC share counts differ', abs(pre_s - post_s) > 1e-6)
for r in ('2026-12-29', '2026-12-30', '2026-12-31'):
    chk(f'STRC record {r} on pre-rebalance shares', ev[r]['strc'] == pre_s)
for r in ('2027-01-01', '2027-01-02', '2027-01-03'):
    chk(f'STRC record {r} on post-rebalance shares', ev[r]['strc'] == post_s and ev[r]['payTd'] == '2027-01-04')
se = {e['record']: e for e in sev['berkshire']}
chk('stats.py STRC share split matches', all(se[r]['strc_shares'] == ev[r]['strc'] for r in ev))
cal = S.build_calendar([d for d in D if d <= EFF], sl2, [], {k: [] for k in sl2},
                       schedule=[{'record': '2027-01-01', 'ex': '2027-01-01', 'pay': '2027-01-04', 'dps': 1.0}],
                       resets={'berkshire': det['berkshire']['reset']})
chk('calendar uses post-reset shares for 2027 records', near(cal['upcoming'][0]['cash']['berkshire'], round(post_s, 2), 0.011))

me = [e for e in B['ev'] if e.get('src') == 'META']
chk('only post-reset META dividends apply', len(me) == 1 and me[0]['ex'] == '2027-03-15')
e = me[0]
chk('META cash = shares x declared amount', near(e['cash'], after['META'] * 0.525))
chk('weekend META pay date rolls to next session', e['payTd'] == '2027-03-29')
chk('META receivable held between ex and pay', near(B['at']['2027-03-25']['cash'], e['cash']))
chk('META dividend buys BTC at the pay-session close', list(e['buy']) == ['BTC'] and near(e['buy']['BTC']['units'], e['cash'] / C['2027-03-29']['BTC'], 1e-12))
chk('no META BTC before pay date', B['stack']['2027-03-25']['meta_div_btc'] == 0)
s = B['stack'][D[-1]]
chk('dividend_stacked_btc = strc_div_btc + meta_div_btc', s['meta_div_btc'] > 0 and s['strc_div_btc'] > 0 and near(s['dividend_stacked_btc'], s['strc_div_btc'] + s['meta_div_btc'], 1e-12))
chk('rebalance delta separate from stacked BTC', near(s['rebalance_btc_delta'], after['BTC'] - rs['before']['BTC'], 1e-12) and B['stack'][EFF]['rebalance_btc_delta'] == 0)
chk('total BTC = initial + stacked + rebalance delta', near(s['initial_btc'] + s['dividend_stacked_btc'] + s['rebalance_btc_delta'], s['total_btc_held'], 1e-9))
chk('stats.py BTC stack matches book.js', all(near(det['berkshire']['btc_stack'][x], s[x], 1e-9) for x in s))
chk('unscheduled vendor META ex-date flagged', B['warn'] == ['2027-02-01'], B['warn'])

for v in ('IBIT', 'FBTC'):
    V = B['v'][v]; vm = V['map']; vr = V['reset']
    px = lambda a, d: vm[d] if a == 'BTC' else CM[d][a]
    vv = {a: u * px(a, EFF) for a, u in vr['after'].items()}; vt = sum(vv.values())
    chk(f'{v}: exact post-reset weights in vehicle units', all(near(vv[a] / vt, w, 1e-12) for a, w in T27.items()))
    chk(f'{v}: zero NAV jump', near(vt, sum(u * px(a, EFF) for a, u in vr['before'].items())))
    chk(f'{v}: META dividend buys the vehicle', near(V['ev'][0]['buy']['BTC']['px'], vm['2027-03-29']) and V['stack']['meta_div_btc'] > 0)
    eng = BT.Engine(D, CM, base, start, sl2, st2, px, px)
    ser, _ = eng.run('berkshire', [])
    chk(f'{v}: backtest.py matches book.js vehicle NAV', max(abs(ser[d] - V['nav'][d]) for d in D) < 1e-6)

sp = lambda a, d: CM[d][a]
ser, _ = BT.Engine(D, CM, base, start, sl2, st2, sp, sp).run('berkshire', [])
chk('backtest.py matches stats.py', max(abs(ser[d] - navs['berkshire'][d]) for d in D) < 1e-6)
ser2, sm = BT.Engine(D, CM, base, start, sl2, st2, sp, sp).run('berkshire', [{'date': '2027-02-01', 'amount': 1000}])
chk('backtest.py 2027 contribution accepted', sm['contributed'] == 1000 and ser2['2027-02-01'] > ser['2027-02-01'])

st = S.series_stats(D, navs['berkshire'], base, start)
chk('2027 YTD chains from the Dec 31 close', B['yb27'] == EFF and st['year_base'] == EFF and st['year_pct'] == round((navs['berkshire'][D[-1]] / navs['berkshire'][EFF] - 1) * 100, 2), st['year_pct'])

os_ = os.path.join(tmp, 'syn', 'stats.json')
with contextlib.redirect_stdout(io.StringIO()):
    rc = S.main(['--history', hp, '--ledger', lp, '--out-stats', os_, '--out-csv', os.path.join(tmp, 'syn', 'h.csv'), '--now', '2027-04-03T00:00:00Z'])
probs, _ = REC.reconcile(hp, os_, lp, BOOK)
chk('2027 stats reconcile with book.js', rc == 0 and probs == [] and 'berkshire' in json.load(open(os_)).get('regimes', {}), probs)

s3 = RL.strc_from_ledger(SL_); m3 = RL.meta_divs_from_ledger(SL_)
RV, REV = RL.ledger(CM, D, s3, m3)
chk('recap_lib matches stats.py', max(abs(RV[k][d] - navs[k][d]) for k in RV for d in D) < 1e-6)
chk('META events stay out of recap EV', len([x for x in REV if x[0] == 'berkshire']) == len([x for x in sev['berkshire'] if x['pay_td']]))
chk('recap_lib target_on', RL.target_on('berkshire', EFF) == RL.SL['berkshire'][1] and RL.target_on('berkshire', '2027-01-04') == T27)

page = RG.regime_loop(dec, m3)
chk('2027 recap loop rewrite is idempotent', RG.regime_loop(page, m3) == page and 'const RG=' in page)
cl = {d: {a: CM[d][a] for a in ['BTC', 'MSTR', 'STRC', 'TSLA', 'PLTR', 'GLD'] + (['META'] if d >= EFF else [])} for d in D}
body = page[page.index('const L={'):page.index('const SER=')]
body = re.sub(r'strc:\[\[.*?\]\]', 'strc:' + json.dumps([list(x) for x in s3]), body, flags=re.S)
js = 'const CL=' + json.dumps(cl) + ';\n' + body + '\nprocess.stdout.write(JSON.stringify(VAL));'
r = subprocess.run(['node', '-'], input=js, capture_output=True, text=True)
PV = json.loads(r.stdout) if r.returncode == 0 else {}
chk('2027 recap inline ledger matches stats.py', PV and max(abs(PV[k][d] - navs[k][d]) for k in navs for d in D) < 1e-6, r.stderr)

stage = os.path.join(tmp, 'stage')
shutil.copytree(P('recap'), os.path.join(stage, 'recap'), ignore=lambda d, names: [x for x in names if re.fullmatch(r'20\d\d(-\d\d)?', x) and x >= '2026-12' and x != '2026'])
late = lambda m: '' if m.group(1) >= '2026-12' else m.group(0)
dump('stage/recap/months.js', re.sub(r"^  \{slug:'([\d-]+)'.*\n", late, src('recap/months.js').split('\n\n// Year summaries')[0], flags=re.M))
dump('stage/sitemap.xml', re.sub(r'\s*<url>\s*<loc>[^<]*/recap/(\d{4}-\d\d)/</loc>.*?</url>', late, src('sitemap.xml'), flags=re.S))
dump('stage/assets/data/btc-daily.json', {'d': [[d, C[d]['BTC']] for d in D0]})
os.makedirs(os.path.join(stage, 'assets/js')); shutil.copy(lp, os.path.join(stage, 'assets/js/ledger.js'))
for upto in (EFF, '2027-01-29', '2027-02-01'):
    hq = dump('syn/cut.json', {'closes': {d: C[d] for d in D if d <= upto}, 'divs': BL['divs']})
    r = subprocess.run([sys.executable, P('tools/recap_gen.py'), '--history', hq, '--repo', stage], capture_output=True, text=True)
    chk(f'recap_gen builds through {upto}', r.returncode == 0, r.stdout + r.stderr)
feb = open(os.path.join(stage, 'recap/2027-02/index.html')).read()
fcl = json.loads(re.search(r'const CL=(\{.*?\}\}),', feb, re.S).group(1))
chk('2027 recap page embeds META from 2026-12-31', all(('META' in fcl[d]) == (d >= EFF) for d in fcl) and 'const RG=' in feb)
chk('staged 2026-12 page has no META', '"META"' not in open(os.path.join(stage, 'recap/2026-12/index.html')).read())

CJ = src('assets/js/compare.js')
def cut(a, b): i = CJ.index(a); return CJ[i:CJ.index(b, i)]
cjs = ('const CL=' + json.dumps(CM) + ';const L={base:"2025-12-31",start:100000,sleeves:' + json.dumps({k: {'w': s['w'], 'div': s['div'], 'n': k} for k, s in sl2.items()}) +
       ',strc:' + json.dumps([list(x) for x in s3]) + '};const RG={berkshire:' + json.dumps(RL.REGIMES['berkshire']) + '};const MD=' +
       json.dumps([{'ex': x, 'pay': y, 'amt': z} for x, y, z in m3]) + ';'
       'const D=Object.keys(CL).sort(),LAST=D[D.length-1],firstOn=d=>D.find(x=>x>=d);let OP=null,VEHMAP=null,VEH="SPOT",VEHGAP=null;'
       'const vehPx=d=>VEHMAP[d];const VM0=' + json.dumps(B['v']['IBIT']['map']) + ';const buildVehMap=()=>VM0;\n' +
       cut('function metaEvs', 'const SER=') + cut('function lumpSeries', '/* Movable launch date') + cut('function vehicleVals', 'function dates()') +
       cut('let LFB=0;', 'function addRow') +
       'const out={VAL,V:vehicleVals({},"IBIT").berkshire,l1:lumpSeries("berkshire","2026-06-01",1000),v1:lumpVal("berkshire","2026-06-01",1000),'
       'l2:lumpSeries("berkshire","2027-01-04",1000),v2:lumpVal("berkshire","2027-01-04",1000),l3:lumpSeries("berkshire","2026-12-31",1000),v3:lumpVal("berkshire","2026-12-31",1000)};'
       'VEHMAP=VM0;VEH="IBIT";out.l4=lumpSeries("berkshire","2026-06-01",1000);out.v4=lumpVal("berkshire","2026-06-01",1000);process.stdout.write(JSON.stringify(out));')
r = subprocess.run(['node', '-'], input=cjs, capture_output=True, text=True)
O = json.loads(r.stdout) if r.returncode == 0 else None
chk('compare.js ledger loop matches stats.py', O and max(abs(O['VAL'][k][d] - navs[k][d]) for k in navs for d in D) < 1e-6, r.stderr)
chk('compare.js vehicleVals matches book.js IBIT', O and max(abs(O['V'][d] - B['v']['IBIT']['nav'][d]) for d in D) < 1e-6)
if O:
    for i in '1234':
        chk(f'compare.js lumpSeries == lumpVal ({i})', near(O['l' + i][D[-1]], O['v' + i]))
    d1 = '2027-01-05'
    exp = sum(1000 * w / CM['2027-01-04'][a] * CM[d1][a] for a, w in T27.items())
    chk('2027 lump start buys the 2027 targets', near(O['l2'][d1], exp), (O['l2'][d1], exp))
chk('compare.js regime marker text', '2027 allocation: 40% BTC / 20% TSLA / 20% STRC / 10% META / 10% PLTR' in CJ)

W27 = '40% BTC · 20% TSLA · 20% STRC · 10% META · 10% PLTR'
HIST = '2026: 40% BTC · 20% STRC · 30% TSLA · 10% PLTR → 2027: ' + W27 + ' (effective at the Dec 31, 2026 close)'
for p in ('index.html', 'compare/index.html', 'assets/js/ui5.js'):
    t = src(p)
    chk(f'{p} collapsed allocation history', '<summary>Allocation history</summary>' in t and HIST in t and '<details class="alloc-history">' in t)
chk('weights copy updated', src('index.html').count(f'<p class="weights">{W27}</p>') == 1 and src('compare/index.html').count(W27) == 3)
s6 = src('assets/js/s6.js')
chk('s6 launch string untouched', "start:'$40k BTC / $20k STRC / $30k TSLA / $10k PLTR'" in s6 and 'Launched January 2026 with $100,000 (priced at the 31 Dec 2025 close): ' in s6)
chk('rebalance monthly copy untouched', 'Rebalance monthly.' in src('compare/index.html'))

seed = json.load(open(P('assets/data/meta-closes.json')))
chk('meta-closes seed schema', isinstance(seed.get('closes'), dict) and seed.get('start') == EFF)
doc = MC.seed(); buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    ch = MC.update(doc, D, lambda s: (dict(M), {'2027-02-01': 0.5}), lambda a, b: {EFF: M[EFF] * 1.01}, [])
chk('meta_closes writes regime sessions only', ch and min(doc['closes']) == EFF and doc['end'] == D[-1] and not MC.validate(doc, D))
chk('meta_closes cross-check and ex-date warnings', 'cross-check' in buf.getvalue() and 'META ex-date 2027-02-01' in buf.getvalue(), buf.getvalue())
with contextlib.redirect_stdout(io.StringIO()):
    chk('meta_closes idle before 2026-12-31', not MC.update(MC.seed(), D0_PRE, lambda s: 1 / 0, lambda a, b: {}, []))
Y = src('.github/workflows/prices.yml')
chk('prices.yml refreshes meta-closes before stats', Y.index('tools/meta_closes.py') < Y.index('tools/stats.py') and 'backtest-report.json meta-closes.json' in Y and 'assets/data/meta-closes.json assets/data/stock-daily' in Y)

shutil.rmtree(tmp, ignore_errors=True)
print('BERKSHIRE 2027 REGIME', n, 'FAIL', f)
sys.exit(1 if f else 0)
