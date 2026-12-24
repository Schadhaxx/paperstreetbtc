#!/usr/bin/env python3
"""Playwright checks, Dwight Desk review cosmetics 4-7+9 (17 Dec 2026):
phone 390x844 light+dark and landscape 844x390, BTC popover, 1Y weekly
candles with Smart Trendlines + SMA 50 on, synthetic data throughout.
Asserts: R/S label prefix, candle cap (<=3, no broken), no label overlap
with the LIVE pill/word, MA tags or each other, bounded label
displacement (landscape cap), SMA 50 tag == 'SMA 50 ' + fmtP(last sma50),
header open/close + 2 decimals."""
import datetime, http.server, json, math, os, re, socketserver, threading, time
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
TODAY = datetime.datetime.now(datetime.timezone.utc)

def candles(gran, s, e):
    step = gran * 1000; out = []; t = s - (s % step)
    while t <= e:
        d = t / 86400000
        base = 30000 + 60000 / (1 + math.exp(-(d - 19500) / 500)) + 3000 * math.sin(d / 23)
        o = base; c = base + 500 * math.sin(d * 1.7)
        out.append([t // 1000, min(o, c) - 400, max(o, c) + 400, o, c, 1.0]); t += step
    return out

def lvl(price, kind, broken=False):
    return {"price": price, "kind": kind, "score": 2.5, "rawScore": 4.0,
            "distAtr": 2.0, "touches": 3, "lastTouch": "2026-12-01T00:00:00Z",
            "ageCandles": 5, "broken": broken, "held": False, "extreme": False}

def ta_lines():
    # 5 daily lines incl. a broken $58k support (item 7's case), fresh asOf.
    asof = TODAY.strftime('%Y-%m-%dT00:00:00Z')
    tf = {"asOf": asof, "atr": 700, "lastClose": 89500,
          "levels": [lvl(95000, 'resistance'), lvl(92000, 'resistance'),
                     lvl(88000, 'support'), lvl(80000, 'support'),
                     lvl(58000, 'support', broken=True)],
          "sloped": [], "missingSupport": False, "missingResistance": False}
    return {"v": 1, "kind": "ta-lines", "asOf": asof,
            "timeframes": {"1h": tf, "4h": tf, "1d": tf}}

def route(page):
    def h(rt):
        u = rt.request.url
        if 'cloudflareinsights' in u or 'beacon' in u: return rt.abort()
        if 'ta-lines.json' in u:
            return rt.fulfill(content_type='application/json', body=json.dumps(ta_lines()))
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
            return rt.fulfill(content_type='application/json',
                              body=json.dumps({"bitcoin": {"usd": 89500, "usd_24h_change": 1.2}}))
        if 'workers.dev' in u:
            return rt.fulfill(content_type='application/json',
                              body=json.dumps({"btc": {"usd": 89500, "chg24h": 1.2}}))
        if 'raw.githubusercontent.com' in u: return rt.abort()
        return rt.continue_()
    page.route('**/*', h)

MEASURE = """() => {
  const dbg = window.__TA_TL_DEBUG ? window.__TA_TL_DEBUG() : null;
  const last = dbg && dbg.last;
  return {
    header: document.getElementById('bcRr').textContent,
    labels: window.__TA_TL_LABELS || [],
    maTags: window.__TA_MA_TAGS || [],
    liveTag: window.__BTC_LIVE_TAG || null,
    liveWord: window.__BTC_LIVE_WORD || null,
    drawn: last ? last.lines.map(l => ({kind: l.kind, price: l.price, broken: !!l.broken, label: l.label})) : [],
    omitted: last ? last.omitted.map(l => l.omit || '') : [],
    sma50: window.__TA_DEBUG ? window.__TA_DEBUG().last.mas.sma50 : null,
    sma50Fmt: (window.__TA_DEBUG && window.__BTCP)
      ? 'SMA 50 ' + window.__BTCP.fmt(window.__TA_DEBUG().last.mas.sma50) : null,
  };
}"""

def overlaps(a, b):
    return a and b and a['x'] < b['x'] + b['w'] and a['x'] + a['w'] > b['x'] \
        and a['y'] < b['y'] + b['h'] and a['y'] + a['h'] > b['y']

def scenario(b, name, viewport, theme, max_disp):
    ctx = b.new_context(viewport=viewport)
    pg = ctx.new_page(); route(pg)
    pg.goto(BASE + '/index.html?ps-self=1' + ('&theme=light' if theme == 'light' else ''))
    pg.wait_for_timeout(1200)
    pg.click('.hdr-tick'); pg.wait_for_timeout(1500)
    pg.evaluate("() => document.querySelector('[data-r=\"1Y\"]').click()")
    pg.wait_for_timeout(1500)
    pg.click('#taTyp'); pg.wait_for_timeout(400)
    pg.evaluate("() => document.querySelector('[data-ta-pick=\"candles\"]').click()")
    pg.wait_for_timeout(2000)
    pg.click('#taTyp'); pg.wait_for_timeout(400)
    pg.evaluate("() => { const s=document.querySelector('[data-ta-size=\"weekly\"]'); if(s) s.click(); }")
    pg.wait_for_timeout(1500)
    pg.click('#taPill'); pg.wait_for_timeout(400)
    pg.evaluate("() => document.querySelector('[data-ta-key=\"tl\"]').click()")
    pg.wait_for_timeout(600)
    pg.evaluate("() => document.querySelector('[data-ta-ma=\"sma50\"]').click()")
    pg.wait_for_timeout(1500)
    pg.click('#taPill'); pg.wait_for_timeout(600)
    m = pg.evaluate(MEASURE)
    ok(f'{name}: candle cap keeps <=3 lines, none broken, broken omitted with reason',
       0 < len(m['drawn']) <= 3 and not any(l['broken'] for l in m['drawn'])
       and any('broken' in o for o in m['omitted']), str(m['drawn']) + str(m['omitted']))
    ok(f'{name}: labels carry R/S prefix',
       bool(m['labels']) and all(re.match(r'^(?:\d+[hd] )?[RS] (?:low |high )?\$', l['text']) for l in m['labels']),
       str(m['labels']))
    bad = []
    rects = [('tl:' + l['text'], l) for l in m['labels']] + \
            [('ma:' + t['text'], t) for t in m['maTags']]
    if m['liveTag']: rects.append(('LIVE pill', m['liveTag']))
    if m['liveWord']: rects.append(('LIVE word', m['liveWord']))
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            if overlaps(rects[i][1], rects[j][1]):
                bad.append((rects[i][0], rects[j][0]))
    ok(f'{name}: no right-edge label overlaps LIVE/MA/each other', not bad,
       str(bad) + str(rects))
    disp = [abs((l['y'] + 8) - l['idealY']) for l in m['labels']]
    ok(f'{name}: label displacement <= {max_disp}px (no floating)',
       all(d <= max_disp + 0.5 for d in disp), str(disp))
    tag = next((t for t in m['maTags'] if t['key'] == 'sma50'), None)
    ok(f'{name}: SMA 50 tag == fmtP(__TA_DEBUG().last.mas.sma50)',
       bool(tag) and tag['text'] == m['sma50Fmt'], f"{tag} vs {m['sma50Fmt']}")
    ok(f'{name}: candle header says open, 2 decimals',
       '(open $' in m['header'] and bool(re.search(r'[+-]\d+\.\d{2}%', m['header'])),
       m['header'])
    # line view header: close + same decimals
    pg.click('#taTyp'); pg.wait_for_timeout(400)
    pg.evaluate("() => document.querySelector('[data-ta-pick=\"line\"]').click()")
    pg.wait_for_timeout(1500)
    hdr = pg.evaluate("() => document.getElementById('bcRr').textContent")
    ok(f'{name}: line header says close, 2 decimals',
       '(close $' in hdr and bool(re.search(r'[+-]\d+\.\d{2}%', hdr)), hdr)
    ctx.close()

with sync_playwright() as p:
    b = p.chromium.launch()
    scenario(b, 'phone 390x844 dark', {'width': 390, 'height': 844}, 'dark', 34)
    scenario(b, 'phone 390x844 light', {'width': 390, 'height': 844}, 'light', 34)
    scenario(b, 'landscape 844x390 dark', {'width': 844, 'height': 390}, 'dark', 24)
    b.close()

print('FAILURES:', fails if fails else 'none')
raise SystemExit(1 if fails else 0)
