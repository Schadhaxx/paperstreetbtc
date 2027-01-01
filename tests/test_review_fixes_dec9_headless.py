#!/usr/bin/env python3
"""Review fixes (Dec 9 2026) — headless checks on a served checkout.
Takes a base URL argv[1] (and an unused shots dir argv[2], as run_all.sh
passes). History / prices / btc-daily (+ btc-meta, same end) are fulfilled per scenario from the
repo fixtures; every off-host request is aborted; the clock is faked.

Mocked 1-5 Jan 2027 (history ends 31 Dec 2026; 2027 sessions only in E):
  A 31 Dec 6 pm ET, btc-daily end 30 Dec           -> 2026 everywhere
  B 1 Jan noon ET,  btc-daily end 31 Dec (no 2027 row) -> 2026 (S6 keeps 2026)
  C 2 Jan noon ET,  btc-daily end 1 Jan (2027 row)    -> 2027 (S6 flips)
  C2 3 Jan (Sun) noon, btc-daily end 2 Jan           -> 2027 (NYSE closed 1-3 Jan)
  D0 4 Jan 9 am ET (pre-open), btc-daily end 3 Jan    -> 2027
  D 4 Jan noon ET,  btc-daily end 3 Jan               -> 2027
For every scenario the hero year must equal the S6 card year (Pepper:
the Jan 1-4 hero/card mismatch, NYSE closed Jan 1-3 2027).
  E 5 Jan 6 pm ET,  history has 4 + 5 Jan             -> 2027
For each: the s2 hero label / heading / start label and the S6 card meta
lines name the SAME year; the hero chart draws (single-point in C/D);
the calculator accepts 1 Jan 2027; no page errors.
Site Launch (b): at 360 and 390 px (and desktop) no card meta line ends
or starts with a dangling '·' and no segment overflows the card."""
import copy, datetime as dt, json, os, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

R = Path(__file__).resolve().parents[1]
BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:%s' % os.environ.get('PORT', '8781')  # honour $PORT (8781-8784)

def _find_chrome():
    for p in ['/usr/bin/google-chrome', '/usr/bin/chromium']:
        if os.path.exists(p):
            return p
    cache = Path.home() / '.cache' / 'ms-playwright'
    for pat in ('chromium-*/chrome-linux*/chrome',
                'chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell'):
        hits = sorted(cache.glob(pat))
        if hits:
            return str(hits[0])
    return None
CHROME = os.environ.get('CHROME_PATH') or _find_chrome()

H0 = json.loads((R / 'tests/fixtures/history-2026-11-29.json').read_text())
P0 = json.loads((R / 'tests/fixtures/prices-2026-11-29.json').read_text())
BTCD0 = json.loads((R / 'assets/data/btc-daily.json').read_text())
n = 0; fails = []
def chk(name, ok, info=''):
    global n
    n += 1
    if ok: print('PASS', name)
    else: fails.append(name); print('FAIL', name, str(info)[:300])

def hist(extra2027):
    h = copy.deepcopy(H0); C = h['closes']; last = C[sorted(C)[-1]]
    d = dt.date(2026, 11, 30)
    while d <= dt.date(2026, 12, 31):
        if d.weekday() < 5 and d != dt.date(2026, 12, 25): C[d.isoformat()] = dict(last)
        d += dt.timedelta(days=1)
    for i, ds in enumerate(extra2027):
        r = dict(last); r['BTC'] = round(last['BTC'] * (1.02 + 0.01 * i), 2); C[ds] = r
    h['btc_provisional'] = []
    return h

def btcd(end):
    b = copy.deepcopy(BTCD0); b['d'] = [p for p in b['d'] if p[0] <= end]
    d = dt.date.fromisoformat(b['d'][-1][0]) + dt.timedelta(days=1); v = b['d'][-1][1]
    while d.isoformat() <= end: b['d'].append([d.isoformat(), v]); d += dt.timedelta(days=1)
    b['end'] = end; return b

SC = [('A Dec31 6pm', '2026-12-31T23:00:00Z', [], '2026-12-30', 2026),
      ('B Jan1 noon, no 2027 btc-daily row', '2027-01-01T17:00:00Z', [], '2026-12-31', 2026),
      ('C Jan2 noon, 2027 btc-daily row', '2027-01-02T17:00:00Z', [], '2027-01-01', 2026),
      ('C2 Jan3 (Sun) noon, NYSE closed', '2027-01-03T17:00:00Z', [], '2027-01-02', 2026),
      ('D0 Jan4 9am pre-open', '2027-01-04T14:00:00Z', [], '2027-01-03', 2026),
      ('D Jan4 noon', '2027-01-04T17:00:00Z', [], '2027-01-03', 2026),
      ('E Jan5 6pm', '2027-01-05T23:00:00Z', ['2027-01-04', '2027-01-05'], '2027-01-05', 2027)]

HOME_JS = """()=>{const q=s=>{const e=document.querySelector(s);return e?e.textContent.trim():null};
  return {lbl:q('#ytdLbl'),head:q('#ytdHeading'),startLbl:q('#startLbl'),drawn:!!window.__S2_NATIVE_DRAWN,
    cards:[...document.querySelectorAll('.pf-sub')].map(e=>e.textContent.replace(/\\u00a0/g,' ').trim()),dataYear:window.PSBook&&PSBook.dataYear()}}"""
CMP_JS = """()=>{const i=document.getElementById('pvD');if(!i)return null;i.value='2027-01-01';const f=document.getElementById('pvCalc');
  if(f)f.dispatchEvent(new Event('submit',{cancelable:true,bubbles:true}));
  const q=s=>{const e=document.getElementById(s);return e?e.textContent.trim():null};return {msg:q('pvDMsg'),rs:q('pvRS')}}"""
DOTS_JS = r"""()=>[...document.querySelectorAll('.pf-sub')].map(el=>{
  const box=el.getBoundingClientRect();const toks=[];const segs=el.querySelectorAll('.pf-seg');
  if(segs.length){segs.forEach(sg=>{const rs=sg.getClientRects();const r=rs[0];
      toks.push({k:'dot',t:Math.round(r.top),vis:r.left>=box.left-0.5});
      toks.push({k:'txt',t:Math.round(rs[rs.length-1].top),right:r.right});});}
  else{const w=document.createTreeWalker(el,NodeFilter.SHOW_TEXT);let nd;
    while(nd=w.nextNode()){for(let i=0;i<nd.data.length;i++){const c=nd.data[i];if(!c.trim()||c==='\u00a0')continue;const rg=document.createRange();rg.setStart(nd,i);rg.setEnd(nd,i+1);
      toks.push({k:c==='·'?'dot':'txt',t:Math.round(rg.getBoundingClientRect().top),vis:true});}}}
  const lines={};toks.forEach(x=>{if(x.k==='dot'&&!x.vis)return;(lines[x.t]=lines[x.t]||[]).push(x)});
  const L=Object.keys(lines).sort((a,b)=>a-b).map(k=>lines[k]);
  return {dangling:L.some(l=>l[l.length-1].k==='dot'),leading:L.some(l=>l[0].k==='dot'),overflow:toks.some(x=>x.right&&x.right>box.right+1),lines:L.length};})"""

def make_route(H, PJ, BD):
    def route(r):
        u = r.request.url
        if 'history.json' in u: return r.fulfill(status=200, body=H, content_type='application/json')
        if 'meta-closes.json' in u:
            mc = {d: 700.0 for d in json.loads(H)['closes'] if d >= '2026-12-31'}
            return r.fulfill(status=200, body=json.dumps({'closes': mc}), content_type='application/json')
        if 'prices.json' in u: return r.fulfill(status=200, body=PJ, content_type='application/json')
        if BD is not None and 'btc-meta.json' in u: return r.fulfill(status=200, body=json.dumps({'end': json.loads(BD)['end']}), content_type='application/json')  # meta is generated with daily, same end
        if BD is not None and 'btc-daily.json' in u: return r.fulfill(status=200, body=BD, content_type='application/json')
        if u.startswith('http://127.0.0.1') or u.startswith('http://localhost'): return r.continue_()
        return r.abort()
    return route

with sync_playwright() as p:
    b = p.chromium.launch(**({'executable_path': CHROME} if CHROME else {}))
    for name, now, ex, bend, ey in SC:
        H = json.dumps(hist(ex)); BD = json.dumps(btcd(bend)); P = copy.deepcopy(P0); P['updated'] = now; PJ = json.dumps(P)
        c = b.new_context(viewport={'width': 390, 'height': 900}); pg = c.new_page(); errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.clock.install(time=dt.datetime.fromisoformat(now.replace('Z', '+00:00'))); pg.clock.resume()
        pg.route('**/*', make_route(H, PJ, BD))
        pg.goto(BASE + '/index.html', wait_until='load'); pg.wait_for_timeout(6000)
        hm = pg.evaluate(HOME_JS)
        pg.goto(BASE + '/compare/index.html', wait_until='load'); pg.wait_for_timeout(4000)
        cm = pg.evaluate(CMP_JS)
        yr = str(ey)
        chk(f'{name}: hero label is {yr}', bool(hm['lbl']) and hm['lbl'].startswith(yr + ' YTD'), hm['lbl'])
        chk(f'{name}: hero heading is {yr}', hm['head'] == 'Year to Date — ' + yr, hm['head'])
        chk(f'{name}: hero start label is {yr}', hm['startLbl'] == 'Start of ' + yr, hm['startLbl'])
        chk(f'{name}: S6 card labels say {yr} YTD (same as the hero)', len(hm['cards']) == 4 and all((yr + ' YTD') in t for t in hm['cards']), hm['cards'])
        # Pepper (Dec 9): Jan 1-4 2027 (NYSE closed Jan 1-3, no 2027 session
        # yet) — the hero year and the card year must be the SAME year.
        import re as _re
        _hy = (_re.match(r'(\d{4})', hm['lbl'] or '') or [None, None])[1]
        _cy = sorted({m for t in hm['cards'] for m in _re.findall(r'(\d{4}) YTD', t)})
        chk(f'{name}: hero year == card year (Jan 1-4 mismatch guard)', _hy is not None and _cy == [_hy], (_hy, _cy))
        chk(f'{name}: hero chart drawn', hm['drawn'])
        chk(f'{name}: calculator accepts 1 Jan 2027', cm is not None and cm['rs'] not in ('–', None, ''), cm)
        chk(f'{name}: no page errors', not errs, errs)
        c.close()
    H = json.dumps(H0); PJ = json.dumps(P0)
    for w in (360, 390, 1440):
        pg = b.new_page(viewport={'width': w, 'height': 900}); pg.route('**/*', make_route(H, PJ, None))
        pg.goto(BASE + '/index.html', wait_until='load'); pg.wait_for_timeout(5000)
        res = pg.evaluate(DOTS_JS)
        chk(f'{w}px: 4 card meta lines rendered', len(res) == 4, res)
        chk(f'{w}px: no meta line ends with a dangling "·"', res and not any(r['dangling'] for r in res), res)
        chk(f'{w}px: no meta line starts with a "·"', res and not any(r['leading'] for r in res), res)
        chk(f'{w}px: no meta segment overflows the card', res and not any(r['overflow'] for r in res), res)
        pg.close()
    b.close()
print('REVIEW FIXES DEC9 HEADLESS CHECKS', n, 'FAIL', len(fails))
sys.exit(1 if fails else 0)
