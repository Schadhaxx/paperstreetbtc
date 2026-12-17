#!/usr/bin/env python3
"""Playwright checks, TA Stage 1 (16 Dec 2026): S2-1 desktop popover RSI
clip at 800px height + trend-support/200W MA overlays on 5Y candles.
Deterministic: Coinbase candles and the ta-floor/ta-ma200 fixtures are
routed to synthetic data relative to today."""
import datetime, http.server, json, math, os, socketserver, threading, time
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = []
def ok(name, cond, detail=''):
    print(('ok  ' if cond else 'FAIL'), name, detail if not cond else '')
    if not cond: fails.append(name)

class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw): super().__init__(*a, directory=ROOT, **kw)
    def log_message(self, *a): pass
httpd = socketserver.TCPServer(('127.0.0.1', 0), H)
port = httpd.server_address[1]
threading.Thread(target=httpd.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}'
NOW = int(time.time() * 1000)
TODAY = datetime.datetime.now(datetime.timezone.utc).date()
MON = TODAY - datetime.timedelta(days=TODAY.weekday())

def candles(gran, s, e):
    step = gran * 1000; out = []; t = s - (s % step)
    while t <= e:
        d = t / 86400000
        base = 30000 + 60000 / (1 + math.exp(-(d - 19500) / 500)) + 3000 * math.sin(d / 23)
        o = base; c = base + 500 * math.sin(d * 1.7)
        out.append([t // 1000, min(o, c) - 400, max(o, c) + 400, o, c, 1.0]); t += step
    return out

def floor_doc():
    weeks = []
    for i in range(261, -1, -1):
        m = MON - datetime.timedelta(weeks=i)
        weeks.append([m.isoformat(), 90000.0])
    anchor = MON - datetime.timedelta(weeks=260)
    return {"v": 1, "asOf": (MON - datetime.timedelta(days=1)).isoformat(),
            "anchor": {"date": anchor.isoformat(), "low": 20000.0},
            "slopePerWeek": 100.0, "floorNow": 46000.0, "breakTrigger": 45080.0,
            "broken": False, "weeks": weeks}

def ma_doc():
    weeks = []
    for i in range(300, -1, -1):
        m = MON - datetime.timedelta(weeks=i)
        weeks.append([m.isoformat(), 90000.0, 88000.0, 50000.0 + (300 - i) * 50.0])
    return {"v": 1, "asOf": TODAY.isoformat(), "maNow": 65000.0,
            "priceVsMaNowPct": 38.5,
            "lastWeek": {"monday": MON.isoformat(), "close": 90000.0, "ma": 65000.0},
            "weeks": weeks}

def route(page):
    def h(rt):
        u = rt.request.url
        if 'cloudflareinsights' in u or 'beacon' in u: return rt.abort()
        if 'ta-floor.json' in u:
            return rt.fulfill(content_type='application/json', body=json.dumps(floor_doc()))
        if 'ta-ma200.json' in u:
            return rt.fulfill(content_type='application/json', body=json.dumps(ma_doc()))
        if 'api.exchange.coinbase.com' in u:
            q = parse_qs(urlparse(u).query); gran = int(q.get('granularity', ['86400'])[0])
            if 'start' in q:
                s = int(datetime.datetime.fromisoformat(q['start'][0].replace('Z', '+00:00')).timestamp() * 1000)
                e = int(datetime.datetime.fromisoformat(q['end'][0].replace('Z', '+00:00')).timestamp() * 1000)
            elif gran == 900: s, e = NOW - 86400000, NOW
            elif gran == 3600: s, e = NOW - 8 * 86400000, NOW
            else: s, e = NOW - 300 * 86400000, NOW
            return rt.fulfill(content_type='application/json', body=json.dumps(candles(gran, s, e)))
        if 'api.coingecko.com' in u:
            return rt.fulfill(content_type='application/json', body=json.dumps({"bitcoin": {"usd": 91000, "usd_24h_change": 1.2}}))
        if 'workers.dev' in u:
            return rt.fulfill(content_type='application/json', body=json.dumps({"btc": {"usd": 91000, "chg24h": 1.2}}))
        if 'raw.githubusercontent.com' in u: return rt.abort()
        return rt.continue_()
    page.route('**/*', h)

MEASURE = """() => { const d=document.querySelector('.bc-w'); const r=d.getBoundingClientRect();
  const rsi=document.querySelector('.ta-rsi'); const rr=rsi?rsi.getBoundingClientRect():null;
  const box=document.querySelector('.bc-box').getBoundingClientRect();
  return {top:r.top,bottom:r.bottom,scrollH:d.scrollHeight,clientH:d.clientHeight,
          rsiBottom:rr?rr.bottom:null,rsiH:rr?rr.height:0,boxH:box.height,innerH:innerHeight}; }"""
HOOKS = """() => ({floor:window.__BTC_FLOOR, ma:window.__BTC_MA200,
  tags:(window.__BTC_LTL_TAGS||[]).map(t=>t.kind),
  chips:[document.getElementById('bcFloor').style.display,
         document.getElementById('bcMA200').style.display],
  pressed:[document.getElementById('bcFloor').getAttribute('aria-pressed'),
           document.getElementById('bcMA200').getAttribute('aria-pressed')],
  note:document.getElementById('bcNt').textContent})"""
PIXELS = """() => { const c=document.getElementById('bcC'); const x=c.getContext('2d');
  const img=x.getImageData(0,0,c.width,c.height).data; let green=0,orange=0;
  for(let i=0;i<img.length;i+=4){ const r=img[i],g=img[i+1],b=img[i+2];
    if(g>150&&r<90&&b<130)green++; if(r>200&&g>80&&g<170&&b<60)orange++; }
  return {green,orange}; }"""

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={'width': 1280, 'height': 800}); route(pg)
    pg.goto(BASE + '/index.html?ps-self=1'); pg.wait_for_timeout(1200)
    pg.click('.hdr-tick'); pg.wait_for_timeout(1500)
    # S2-1: RSI on at 800px — strip inside the popover, popover in viewport
    pg.click('#taPill'); pg.wait_for_timeout(500)
    pg.evaluate("""() => { const it=[...document.querySelectorAll('.ta-panel .ta-it')]
      .find(i=>/RSI/.test(i.innerText)); it.querySelector('.ta-sw').click(); }""")
    pg.wait_for_timeout(800)
    m = pg.evaluate(MEASURE)
    ok('S2-1 box shrinks to 300 with RSI on at 800px', m['boxH'] == 300, str(m))
    ok('S2-1 popover bottom inside 800px viewport', m['bottom'] <= 800, str(m))
    ok('S2-1 RSI strip fully inside popover', m['rsiH'] == 76 and m['rsiBottom'] <= m['bottom'], str(m))
    ok('S2-1 no internal scroll needed at 800px', m['scrollH'] <= m['clientH'] + 1, str(m))
    # 5Y line: both overlays on
    pg.evaluate("() => document.querySelector('[data-r=\"5Y\"]').click()"); pg.wait_for_timeout(1200)
    pg.evaluate("() => { document.getElementById('bcFloor').click(); document.getElementById('bcMA200').click(); }")
    pg.wait_for_timeout(1200)
    h = pg.evaluate(HOOKS)
    ok('5Y line floor+MA shown', h['floor']['shown'] and h['ma']['shown'], str(h))
    ok('5Y line tags support/trigger/btc/ma',
       set(h['tags']) == {'support', 'trigger', 'btc', 'ma'}, str(h['tags']))
    m = pg.evaluate(MEASURE)
    ok('S2-1 5Y+RSI popover still fits 800px', m['bottom'] <= 800 and m['scrollH'] <= m['clientH'] + 1, str(m))
    # switch to candles: same overlays, chips stay
    pg.click('#taTyp'); pg.wait_for_timeout(500)
    pg.evaluate("() => document.querySelector('[data-ta-pick=\"candles\"]').click()")
    pg.wait_for_timeout(2500)
    h = pg.evaluate(HOOKS)
    ok('5Y candles chips visible + pressed', h['chips'] == ['', ''] and h['pressed'] == ['true', 'true'], str(h))
    ok('5Y candles floor+MA shown', h['floor']['shown'] and h['ma']['shown'], str(h))
    ok('5Y candles tags support/trigger/btc/ma',
       set(h['tags']) == {'support', 'trigger', 'btc', 'ma'}, str(h['tags']))
    ok('5Y candles note names both lines',
       'Trend support (weekly closes)' in h['note'] and '200-week MA' in h['note'], h['note'][-200:])
    px = pg.evaluate(PIXELS)
    ok('5Y candles green+orange overlay pixels drawn', px['green'] > 50 and px['orange'] > 50, str(px))
    # price line still works on candles with overlays on
    box = pg.evaluate("""() => { const r=document.getElementById('bcC').getBoundingClientRect();
      return {x:r.x,y:r.y,w:r.width,h:r.height}; }""")
    pg.mouse.move(box['x'] + box['w'] / 2, box['y'] + box['h'] / 2); pg.wait_for_timeout(600)
    st = pg.evaluate("() => window.__BTC_PRICE_LINE.state()")
    ok('price line hover visible on 5Y candles',
       bool(st and st.get('last') and st['last'].get('visible') and st['last'].get('source') == 'hover'), str(st))
    # weekly + monthly granularity keep the overlays
    for gran in ('weekly', 'monthly'):
        pg.click('#taTyp'); pg.wait_for_timeout(400)
        pg.evaluate(f"() => document.querySelector('[data-ta-size=\"{gran}\"]').click()")
        pg.wait_for_timeout(1500)
        h = pg.evaluate(HOOKS)
        ok(f'5Y {gran} candles floor+MA shown', h['floor']['shown'] and h['ma']['shown'], str(h))
    # toggle floor off on candles: MA stays
    pg.evaluate("() => document.getElementById('bcFloor').click()"); pg.wait_for_timeout(800)
    h = pg.evaluate(HOOKS)
    ok('candle floor toggle off, MA stays', not h['floor']['shown'] and h['ma']['shown'], str(h))
    pg.evaluate("() => document.getElementById('bcFloor').click()"); pg.wait_for_timeout(800)
    # 1Y candles: chips hidden, hooks off
    pg.evaluate("() => document.querySelector('[data-r=\"1Y\"]').click()"); pg.wait_for_timeout(2000)
    h = pg.evaluate(HOOKS)
    ok('1Y candles chips hidden', h['chips'] == ['none', 'none'], str(h['chips']))
    # RSI off restores the 380 box at 800px
    pg.click('#taPill'); pg.wait_for_timeout(500)
    pg.evaluate("""() => { const it=[...document.querySelectorAll('.ta-panel .ta-it')]
      .find(i=>/RSI/.test(i.innerText)); it.querySelector('.ta-sw').click(); }""")
    pg.wait_for_timeout(800)
    m = pg.evaluate(MEASURE)
    ok('RSI off restores 380 box', m['boxH'] == 380, str(m))
    pg.close(); b.close()

print('FAILURES:', fails if fails else 'none')
raise SystemExit(1 if fails else 0)
