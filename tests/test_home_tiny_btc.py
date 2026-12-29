#!/usr/bin/env python3
"""Home tiny BTC summary (19 Dec 2026): home reads btc-meta.json (end
date only) instead of the full btc-daily.json, with fallback to the
full file when the meta is missing/invalid. The btc_daily pipeline
writes both in the same run; workflows stage/commit both."""
import json, os, re, subprocess, sys, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
n = f = 0
def chk(name, ok, extra=''):
    global n, f; n += 1
    if not ok: f += 1; print('FAIL', name, extra)
    else: print('PASS', name)
def src(p): return open(os.path.join(R, p)).read()

daily = json.load(open(os.path.join(R, 'assets/data/btc-daily.json')))
meta = json.load(open(os.path.join(R, 'assets/data/btc-meta.json')))
chk('shipped meta end == daily end', meta == {'end': daily['end']}, (meta, daily['end']))
chk('meta tiny vs daily', os.path.getsize(os.path.join(R, 'assets/data/btc-meta.json')) < 100
    and os.path.getsize(os.path.join(R, 'assets/data/btc-daily.json')) > 100000)
book = src('assets/js/book.js')
chk('book meta-first, daily fallback', "btcEndFrom('assets/data/btc-meta.json','meta')" in book
    and "btcEndFrom('assets/data/btc-daily.json','daily')" in book)
chk('one book.js pin', len(set(re.findall(r'assets/js/book\.js\?v=([A-Za-z0-9_-]+)', src('index.html')))) == 1)
tool = src('tools/btc_daily.py')
chk('pipeline syncs meta same run (write + up-to-date self-heal)',
    tool.count('sync_meta(') >= 3 and "'btc-meta.json'" in tool)
prices = src('.github/workflows/prices.yml'); weekend = src('.github/workflows/weekend-btc-refresh.yml')
chk('prices stages+commits meta', prices.count('assets/data/btc-meta.json') >= 2)
chk('weekend adds+guards meta', 'git add assets/data/btc-daily.json assets/data/btc-meta.json' in weekend
    and '(btc-daily|btc-meta|ta-floor|ta-ma200)' in weekend)

# Behaviour: run book.js in Node with mocked fetch/window per scenario.
NODE = r'''
const fs=require('fs'); const book=fs.readFileSync(process.argv[2],'utf8');
const scen=JSON.parse(process.argv[3]); const calls=[];
global.window={dispatchEvent:()=>{},PSLEDGER:{sleeves:{berkshire:{w:{},div:{}},hodlr:{w:{},div:{}},hf:{w:{},div:{}},saylor:{w:{},div:{}}},strc:[],base:'2025-12-31',start:100000}}; global.Event=class{constructor(t){this.type=t}};
global.location={search:''};
global.fetch=(url)=>{calls.push(url);
  if(url.includes('history.json')){const row={BTC:1,MSTR:1,STRC:1,TSLA:1,PLTR:1,SPY:1,QQQ:1,'BRK.B':1,GLD:1};
    return Promise.resolve({ok:true,json:()=>Promise.resolve({closes:{'2025-12-31':row,'2026-12-31':row},divs:{}})});}
  const s=url.includes('btc-meta')?scen.meta:scen.daily;
  if(s==='404')return Promise.resolve({ok:false,status:404,json:()=>Promise.resolve({})});
  if(s==='throw')return Promise.reject(new Error('net'));
  return Promise.resolve({ok:true,json:()=>Promise.resolve(s)});};
eval(book);
setTimeout(()=>{const B=global.window.PSBook;
  console.log(JSON.stringify({end:B.btcEnd,source:B.btcEndSource,calls:calls.filter(c=>c.includes('btc-'))}));},50);
'''
def run(scen):
    with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False) as t:
        t.write(NODE); path = t.name
    try:
        r = subprocess.run(['node', path, os.path.join(R, 'assets/js/book.js'), json.dumps(scen)],
                           capture_output=True, text=True, timeout=30)
        return json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else {'err': r.stdout + r.stderr}
    finally: os.unlink(path)

x = run({'meta': {'end': '2027-01-03'}, 'daily': {'end': '2026-12-31'}})
chk('meta ok: uses meta, never fetches daily', x.get('end') == '2027-01-03' and x.get('source') == 'meta'
    and x.get('calls') == ['assets/data/btc-meta.json'], x)
x = run({'meta': '404', 'daily': {'end': '2027-01-02'}})
chk('meta 404: falls back to daily', x.get('end') == '2027-01-02' and x.get('source') == 'daily'
    and len(x.get('calls', [])) == 2, x)
x = run({'meta': {'end': '2027-02-30'}, 'daily': {'end': '2027-01-02'}})
chk('meta invalid date: falls back to daily', x.get('end') == '2027-01-02' and x.get('source') == 'daily', x)
x = run({'meta': 'throw', 'daily': 'throw'})
chk('both fail: btcEnd null (curYear fallback)', x.get('end') is None and x.get('source') is None, x)

print(f'{f}/{n} FAILED' if f else f'ALL {n} PASS'); sys.exit(1 if f else 0)
