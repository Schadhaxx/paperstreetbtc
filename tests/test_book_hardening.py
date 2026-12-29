#!/usr/bin/env python3
"""book.js history-load hardening (19 Dec 2026, bk5): 8s AbortController
timeout, up to 3 attempts with 500/1500ms backoff on network/timeout/5xx
only, closes validated before use, last-good history in localStorage
(ps-history-last-good-v1, silent quota failure) served stale-labelled
(B.stale/B.asOf/B.asOfLabel + 'pshistorystale' event, s6 label) when the
live load fails, and rejection exactly as before when no cache exists.
Behaviour runs book.js in Node with mocked fetch/localStorage/timers;
the timer mock records requested delays and fires them immediately, so
the 8s/500/1500 values are asserted without waiting them out."""
import json, os, re, subprocess, sys, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
n = f = 0
def chk(name, ok, extra=''):
    global n, f; n += 1
    if not ok: f += 1; print('FAIL', name, extra)
    else: print('PASS', name)
def src(p): return open(os.path.join(R, p)).read()
def pin(text, name): return re.findall(re.escape(name) + r'\?v=([A-Za-z0-9_-]+)', text)

book = src('assets/js/book.js'); s6 = src('assets/js/s6.js'); idx = src('index.html')
chk('one book.js pin', len(set(pin(idx, 'assets/js/book.js'))) == 1, pin(idx, 'assets/js/book.js'))
chk('one s6.js pin', len(set(pin(idx, 'assets/js/s6.js'))) == 1, pin(idx, 'assets/js/s6.js'))
chk('cache key + timeout + attempts constants',
    "HISTORY_CACHE_KEY:'ps-history-last-good-v1'" in book
    and 'HISTORY_TIMEOUT_MS:8000' in book and 'HISTORY_ATTEMPTS:3' in book)
chk('s6 labels stale history', 'BK.stale' in s6 and 'last saved closes as of' in s6)

NODE = r'''
const fs=require('fs'); const book=fs.readFileSync(process.argv[2],'utf8');
const scen=JSON.parse(process.argv[3]);
const realSetTimeout=setTimeout, realClearTimeout=clearTimeout;
const delays=[]; let timerId=0; const pending={};
global.setTimeout=(fn,ms)=>{delays.push(ms); const id=++timerId;
  pending[id]=realSetTimeout(()=>{delete pending[id]; fn();},0); return id;};
global.clearTimeout=(id)=>{if(pending[id]){realClearTimeout(pending[id]); delete pending[id];}};
const ROW={BTC:100,MSTR:10,STRC:90,TSLA:20,PLTR:30,SPY:40,QQQ:50,'BRK.B':60,GLD:70};
const HIST={closes:{'2025-12-31':ROW,'2026-12-18':ROW},divs:{SPY:{},QQQ:{}}};
const store={}; let quotaFail=false;
if(scen.cache==='good')store['ps-history-last-good-v1']=JSON.stringify({savedAt:'2026-12-18T00:00:00.000Z',history:HIST});
if(scen.cache==='bad')store['ps-history-last-good-v1']=JSON.stringify({savedAt:'2026-12-18T00:00:00.000Z',history:{closes:{'2025-12-31':{BTC:1}}}});
if(scen.cache==='garbage')store['ps-history-last-good-v1']='not json{';
if(scen.quota)quotaFail=true;
const events=[];
global.window={dispatchEvent:(e)=>{events.push({type:e.type,detail:e.detail||null});},
  localStorage:{getItem:(k)=>(k in store?store[k]:null),
    setItem:(k,v)=>{if(quotaFail){const e=new Error('quota');e.name='QuotaExceededError';throw e;} store[k]=v;}},
  PSLEDGER:{sleeves:{berkshire:{w:{BTC:.4,STRC:.2,TSLA:.3,PLTR:.1},div:{BTC:1}},
                     hodlr:{w:{BTC:.7,STRC:.1,MSTR:.2},div:{BTC:1}},
                     hf:{w:{BTC:.55,MSTR:.35,STRC:.1},div:{BTC:.5,MSTR:.5}},
                     saylor:{w:{MSTR:.5,STRC:.5},div:{MSTR:1}}},
            strc:[],base:'2025-12-31',start:100000}};
global.Event=class{constructor(t){this.type=t}};
global.CustomEvent=class{constructor(t,o){this.type=t;this.detail=o&&o.detail}};
global.location={search:scen.search||''};
let calls=0, mirrorCalls=0, mirrorAccept=null; const queue=scen.queue.slice(); let lastStep='ok';
global.fetch=(url,opts)=>{
  if(url.includes('btc-meta')||url.includes('btc-daily'))
    return Promise.resolve({ok:true,json:()=>Promise.resolve({end:'2026-12-18'})});
  if(url.includes('api.github.com')){ mirrorCalls++;
    mirrorAccept=(opts&&opts.headers&&opts.headers.Accept)||null;
    const m=scen.mirror||'net';
    if(m==='ok')return Promise.resolve({ok:true,status:200,json:()=>Promise.resolve(HIST)});
    if(m==='badcloses'){const h=JSON.parse(JSON.stringify(HIST)); h.closes['2026-12-18'].BTC=0;
      return Promise.resolve({ok:true,status:200,json:()=>Promise.resolve(h)});}
    if(m==='404')return Promise.resolve({ok:false,status:404,json:()=>Promise.resolve({})});
    const e=new TypeError('fetch failed'); return Promise.reject(e); }
  calls++;
  const step=queue.length?(lastStep=queue.shift()):lastStep;
  if(step==='ok')return Promise.resolve({ok:true,status:200,json:()=>Promise.resolve(HIST)});
  if(step==='badcloses'){const h=JSON.parse(JSON.stringify(HIST)); h.closes['2026-12-18'].BTC=0;
    return Promise.resolve({ok:true,status:200,json:()=>Promise.resolve(h)});}
  if(step==='nobase'){const h=JSON.parse(JSON.stringify(HIST)); delete h.closes['2025-12-31'];
    return Promise.resolve({ok:true,status:200,json:()=>Promise.resolve(h)});}
  if(step==='badjson')return Promise.resolve({ok:true,status:200,json:()=>Promise.reject(new SyntaxError('bad json'))});
  if(step==='net'){const e=new TypeError('fetch failed'); return Promise.reject(e);}
  if(step==='hang')return new Promise((res,rej)=>{
    if(opts&&opts.signal)opts.signal.addEventListener('abort',()=>{
      const e=new Error('aborted'); e.name='AbortError'; rej(e);});});
  const status=parseInt(step,10);
  return Promise.resolve({ok:false,status:status,json:()=>Promise.resolve({})});};
eval(book);
const B=global.window.PSBook;
B.ready.then(()=>({ok:true})).catch(e=>({ok:false,err:String(e&&e.message||e),status:e&&e.status||null,timeout:!!(e&&e.timeout)}))
 .then(out=>{realSetTimeout(()=>{
   let saved=null; try{saved=store['ps-history-last-good-v1']?JSON.parse(store['ps-history-last-good-v1']):null;}catch(e){}
   console.log(JSON.stringify(Object.assign(out,{calls:calls,mirrorCalls:mirrorCalls,mirrorAccept:mirrorAccept,delays:delays,
     stale:B.stale,asOf:B.asOf,label:B.asOfLabel,source:B.historySource,cachedAt:B.cachedAt,
     last:B.last,events:events.filter(e=>e.type==='pshistorystale'),
     savedHistory:!!(saved&&saved.history&&saved.history.closes&&saved.history.closes['2026-12-18']),
     savedAt:saved?saved.savedAt:null})));},20);});
'''
def run(scen):
    with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False) as t:
        t.write(NODE); path = t.name
    try:
        r = subprocess.run(['node', path, os.path.join(R, 'assets/js/book.js'), json.dumps(scen)],
                           capture_output=True, text=True, timeout=30)
        return json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else {'err': r.stdout + r.stderr}
    finally: os.unlink(path)

x = run({'queue': ['ok']})
chk('live ok: resolves fresh, cache saved', x.get('ok') and x.get('calls') == 1 and x.get('stale') is False
    and x.get('source') == 'live' and x.get('asOf') == '2026-12-18' and x.get('savedHistory') and x.get('savedAt'), x)

x = run({'queue': ['500', '503', 'ok']})
chk('5xx twice then ok: 3 attempts, 500/1500 backoff', x.get('ok') and x.get('calls') == 3
    and x.get('stale') is False and 500 in x.get('delays', []) and 1500 in x.get('delays', []), x)

x = run({'queue': ['net', 'net', 'net'], 'cache': 'good'})
chk('network x3 + cache: stale fallback, label + event', x.get('ok') and x.get('calls') == 3
    and x.get('stale') is True and x.get('source') == 'cache' and x.get('asOf') == '2026-12-18'
    and 'last saved closes as of 2026-12-18' in (x.get('label') or '')
    and len(x.get('events', [])) == 1 and x['events'][0]['detail']['asOf'] == '2026-12-18', x)

x = run({'queue': ['hang', 'hang', 'hang']})
chk('timeout x3 + mirror fail, no cache: rejects, 8s timer each attempt incl mirror', x.get('ok') is False and x.get('calls') == 3
    and x.get('mirrorCalls') == 1 and x.get('timeout') is True and x.get('delays', []).count(8000) == 4, x)

x = run({'queue': ['hang', 'ok']})
chk('timeout then ok: retries and resolves fresh', x.get('ok') and x.get('calls') == 2 and x.get('stale') is False, x)

x = run({'queue': ['404'], 'cache': 'good'})
chk('404: no retry, stale fallback', x.get('ok') and x.get('calls') == 1 and x.get('stale') is True, x)

x = run({'queue': ['404']})
chk('404, no cache: rejects as before', x.get('ok') is False and x.get('calls') == 1 and x.get('status') == 404, x)

x = run({'queue': ['badcloses'], 'cache': 'good'})
chk('invalid close (BTC 0): rejected whole, no retry, stale fallback',
    x.get('ok') and x.get('calls') == 1 and x.get('stale') is True, x)

x = run({'queue': ['nobase']})
chk('missing base session, no cache: rejects', x.get('ok') is False and x.get('calls') == 1
    and 'bad history' in (x.get('err') or ''), x)

x = run({'queue': ['badjson'], 'cache': 'good'})
chk('bad JSON: no retry, stale fallback', x.get('ok') and x.get('calls') == 1 and x.get('stale') is True, x)

x = run({'queue': ['net', 'net', 'net'], 'cache': 'bad'})
chk('invalid cache ignored: rejects', x.get('ok') is False and x.get('calls') == 3, x)

x = run({'queue': ['net', 'net', 'net'], 'cache': 'garbage'})
chk('garbage cache ignored: rejects', x.get('ok') is False and x.get('calls') == 3, x)

x = run({'queue': ['ok'], 'quota': True})
chk('quota failure on save: silent, live still resolves', x.get('ok') and x.get('stale') is False, x)

x = run({'queue': ['net'], 'cache': 'good', 'search': '?psdata=/local/data/'})
chk('?psdata= override: cache neither read nor served', x.get('ok') is False and x.get('calls') == 3, x)

# --- second origin (20 Dec 2026, bk6) ---
x = run({'queue': ['net', 'net', 'net'], 'mirror': 'ok'})
chk('primary down x3, mirror ok: fresh mirror adopt, cache saved, raw Accept header',
    x.get('ok') and x.get('calls') == 3 and x.get('mirrorCalls') == 1
    and x.get('stale') is False and x.get('source') == 'mirror'
    and x.get('mirrorAccept') == 'application/vnd.github.raw+json'
    and x.get('savedHistory') and not x.get('events'), x)

x = run({'queue': ['404'], 'mirror': 'ok', 'cache': 'good'})
chk('primary 404, mirror ok: mirror beats stale cache',
    x.get('ok') and x.get('mirrorCalls') == 1 and x.get('source') == 'mirror' and x.get('stale') is False, x)

x = run({'queue': ['badcloses'], 'mirror': 'ok'})
chk('primary bad closes, mirror ok: validated mirror rescues',
    x.get('ok') and x.get('source') == 'mirror' and x.get('stale') is False, x)

x = run({'queue': ['net', 'net', 'net'], 'mirror': 'badcloses', 'cache': 'good'})
chk('mirror bad closes rejected whole: stale cache serves',
    x.get('ok') and x.get('mirrorCalls') == 1 and x.get('source') == 'cache' and x.get('stale') is True, x)

x = run({'queue': ['net', 'net', 'net'], 'mirror': '404'})
chk('both origins down, no cache: rejects with primary error',
    x.get('ok') is False and x.get('mirrorCalls') == 1, x)

x = run({'queue': ['net'], 'mirror': 'ok', 'search': '?psdata=/local/data/'})
chk('?psdata= override: mirror never touched',
    x.get('ok') is False and x.get('mirrorCalls') == 0, x)

x = run({'queue': ['net', 'net', 'net'], 'mirror': 'ok', 'search': '?psdata=//attacker.tld/fake/'})
chk('?psdata= protocol-relative URL rejected (falls back to RAW + mirror)',
    x.get('ok') and x.get('mirrorCalls') == 1 and x.get('source') == 'mirror', x)

x = run({'queue': ['net', 'net', 'net'], 'mirror': 'ok', 'search': '?psdata=/%5Cattacker.tld/fake/'})
chk('?psdata= backslash URL rejected (falls back to RAW + mirror)',
    x.get('ok') and x.get('mirrorCalls') == 1 and x.get('source') == 'mirror', x)

x = run({'queue': ['ok'], 'mirror': 'ok', 'search': '?psdata=%E0%A4%A'})
chk('?psdata= malformed percent-encoding does not throw URIError',
    x.get('ok') and x.get('source') == 'live', x)

x = run({'queue': ['ok'], 'mirror': 'ok'})
chk('primary ok: mirror never touched',
    x.get('ok') and x.get('source') == 'live' and x.get('mirrorCalls') == 0, x)

print(f'{f}/{n} FAILED' if f else f'ALL {n} PASS'); sys.exit(1 if f else 0)
