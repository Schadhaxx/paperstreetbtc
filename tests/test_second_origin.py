#!/usr/bin/env python3
"""Second-origin fallback (20 Dec 2026): Desk prices.json + shipped packs.

screener.js (scr23): prices.json primary is the raw.githubusercontent
data branch; on any failure (network/HTTP/bad shape) the same file is
fetched from api.github.com contents (raw media type) — same data
branch, different origin. Both down -> null exactly as before (Worker
quotes still merge). Shipped pack files (same origin) fall back to
their raw main-branch copies with the ?v= pin stripped.
Behaviour runs the extracted fetch functions in Node with mocked fetch.
book.js history mirror behaviour is covered in test_book_hardening.py.
"""
import json, os, re, subprocess, sys, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
n = f = 0
def chk(name, ok, extra=''):
    global n, f; n += 1
    if not ok: f += 1; print('FAIL', name, extra)
    else: print('PASS', name)
def src(p): return open(os.path.join(R, p)).read()

scr = src('assets/js/screener.js'); page = src('screener.html')
chk('one screener.js pin', len(set(re.findall(r'assets/js/screener\.js\?v=([A-Za-z0-9_-]+)', page))) == 1)
chk('mirror constants', 'api.github.com/repos/Schadhaxx/paperstreetbtc/contents/prices.json?ref=data' in scr
    and "PACK_MIRROR_BASE = 'https://raw.githubusercontent.com/Schadhaxx/paperstreetbtc/main/'" in scr)

NODE = r'''
const fs=require('fs'); const s=fs.readFileSync(process.argv[2],'utf8');
const scen=JSON.parse(process.argv[3]);
function extract(a,b){const i=s.indexOf(a), j=s.indexOf(b,i);
  if(i<0||j<0)throw new Error('extract '+a); return s.slice(i,j);}
global.window={AbortController:AbortController};
const PRICES_URL='https://raw.githubusercontent.com/Schadhaxx/paperstreetbtc/data/prices.json';
const PRICES_MIRROR_URL='https://api.github.com/repos/Schadhaxx/paperstreetbtc/contents/prices.json?ref=data';
const PACK_MIRROR_BASE='https://raw.githubusercontent.com/Schadhaxx/paperstreetbtc/main/';
const calls=[];
global.fetch=(url,opts)=>{ calls.push({url:url,accept:(opts&&opts.headers&&opts.headers.Accept)||null});
  const isMirror=url.includes('api.github.com');
  const isPackMirror=url.startsWith(PACK_MIRROR_BASE);
  const step=isMirror?(scen.mirror||'net'):isPackMirror?(scen.packMirror||'net'):(scen.primary||'ok');
  if(step==='ok')return Promise.resolve({ok:true,status:200,
    json:()=>Promise.resolve(url.includes('prices')||isMirror
      ? {updated:'2026-12-19T00:00:00Z',stocks:{BTC:{c:1,pc:1}}}
      : {rows:[],indicators:[],asOf:'2026-12-19'})});
  if(step==='badshape')return Promise.resolve({ok:true,status:200,json:()=>Promise.resolve({stocks:[]})});
  if(step==='404')return Promise.resolve({ok:false,status:404,json:()=>Promise.resolve({})});
  const e=new TypeError('fetch failed'); return Promise.reject(e); };
eval(extract('function fetchPricesOnce','  // CF-3: Worker fetch'));
eval(extract('function fetchPackOnce','  // Build the effective prices-shaped object'));
(async()=>{
  let prices=null, pricesErr=null, pack=null, packErr=null;
  try{ prices=await fetchPrices(); }catch(e){ pricesErr=String(e&&e.message||e); }
  try{ pack=await fetchPack('assets/data/screener-pack.json?v=dia3'); }
  catch(e){ packErr=String(e&&e.message||e); }
  console.log(JSON.stringify({prices:!!(prices&&prices.stocks&&prices.stocks.BTC),
    pricesNull:prices===null, pricesErr:pricesErr,
    pack:!!(pack&&pack.asOf), packErr:packErr, calls:calls}));
})();
'''
def run(scen):
    with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False) as t:
        t.write(NODE); path = t.name
    try:
        r = subprocess.run(['node', path, os.path.join(R, 'assets/js/screener.js'), json.dumps(scen)],
                           capture_output=True, text=True, timeout=30)
        return json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else {'err': r.stdout + r.stderr}
    finally: os.unlink(path)

x = run({'primary': 'ok'})
chk('prices primary ok: mirror untouched', x.get('prices') and len(x.get('calls', [])) == 2, x)

x = run({'primary': 'net', 'mirror': 'ok'})
chk('prices primary down, mirror ok: quotes served, raw Accept header',
    x.get('prices') and any(c['url'].startswith('https://api.github.com/')
      and c['accept'] == 'application/vnd.github.raw+json' for c in x.get('calls', [])), x)

x = run({'primary': 'badshape', 'mirror': 'ok'})
chk('prices primary bad shape, mirror ok: mirror rescues', x.get('prices'), x)

x = run({'primary': '404', 'mirror': '404'})
chk('prices both origins down: null as before', x.get('pricesNull') and not x.get('pricesErr'), x)

x = run({'primary': '404', 'packMirror': 'ok'})
# primary step drives both prices-primary and pack-primary in this harness
chk('pack same-origin down, raw main copy ok (pin stripped)',
    x.get('pack') and any(c['url'] == 'https://raw.githubusercontent.com/Schadhaxx/paperstreetbtc/main/assets/data/screener-pack.json'
      for c in x.get('calls', [])), x)

x = run({'primary': '404', 'packMirror': '404'})
chk('pack both origins down: rejects as before', not x.get('pack') and bool(x.get('packErr')), x)

print(f'{f}/{n} FAILED' if f else f'ALL {n} PASS'); sys.exit(1 if f else 0)
