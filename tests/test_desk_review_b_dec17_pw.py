#!/usr/bin/env python3
"""Dwight Desk review items 10-15 (17 Dec 2026), Playwright + static.

10 sticky Extended-Coinbase fallback note on 1D after Max 429s
11 'Stocks: cached, updated ...' beside a later timestamp: label whose
12 Candles/Line menu partly covering the + S&P 500 chip at 390 (scrolled sheet)
13 RSI strip below the fold on phones (390 5Y/10Y, 844x390; 390x844 scroll)
14 mobile candle tap moved the price line but showed no candle info pill
15 Desk 200-week MA labelled 200W

Standalone (not yet wired into run_all.sh — integrator wires it with
the pin bumps). Screenshots: $PS_SHOTS or a temp dir.
"""
import http.server, json, math, os, socketserver, tempfile, threading, time
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.environ.get('PS_SHOTS') or tempfile.mkdtemp(prefix='ps-desk-review-b-shots-')
os.makedirs(OUT, exist_ok=True)
fails = []
def ok(name, cond, detail=''):
    print(('ok  ' if cond else 'FAIL'), name, detail if not cond else '')
    if not cond: fails.append(name)

# ---------- static: 11 + 15 + async guards (10) ----------
s6 = open(os.path.join(ROOT, 'assets/js/s6.js')).read()
ok('11 stock-cache time labelled', 'Stocks: cached · stock cache updated ' in s6)
ok('11 BTC time labelled', "'BTC updated '" in s6 and 'Live market value · stocks updated ' in s6)
ok('11 no bare ambiguous updated pair', 'Stocks: cached · updated ' not in s6)
panel = open(os.path.join(ROOT, 'assets/js/btcchart-panel.js')).read()
ok('10 note tagged with its range', 'FALLBACK_RNG=rng' in panel and 'FALLBACK_RNG===rng' in panel)
ok('10 intraday catch guarded to 1D', "rng==='1D'){ /* item 10" in panel)
ok('10 extended catch guarded', "catch(function(){if(dlg&&!dlg.hidden&&(isExtRange(rng))&&RGCT==='candles')draw();})" in panel)
scr = open(os.path.join(ROOT, 'screener.html')).read()
ind = open(os.path.join(ROOT, 'assets/js/screener-indicator-chart.js')).read()
ok('15 Desk period button is 200W', 'data-maperiod="200" aria-pressed="false" title="200-week moving average">200W</button>' in scr)
ok('15 Desk end tag + note say 200W', "'200W'" in ind and 'tap 20, 50 or 200W' in ind)

class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw): super().__init__(*a, directory=ROOT, **kw)
    def log_message(self, *a): pass
httpd = socketserver.TCPServer(('127.0.0.1', 0), H)
port = httpd.server_address[1]
threading.Thread(target=httpd.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}'
NOW = int(time.time() * 1000)
MODE = {'coinbase': 'ok'}

def candles(gran, s, e):
    step = gran * 1000; out = []; t = s - (s % step)
    while t <= e:
        d = t / 86400000
        base = 88000 + 6000 * math.sin(d / 9.0) + (t % 86400000) / 86400000 * 800
        o = base; c = base + 300 * math.sin(d * 3.1)
        out.append([t // 1000, min(o, c) - 250, max(o, c) + 250, o, c, 1.0]); t += step
    return out

def route(page):
    def h(rt):
        u = rt.request.url
        if 'cloudflareinsights' in u or 'beacon' in u: return rt.abort()
        if 'cmp-intraday.json' in u: return rt.fulfill(status=404, body='{}')
        if 'history.json' in u:
            return rt.fulfill(content_type='application/json',
                              body=json.dumps({"closes": {}, "btc_provisional": []}))
        if 'api.exchange.coinbase.com' in u:
            if MODE['coinbase'] == '429':
                return rt.fulfill(status=429, content_type='application/json', body='{"message":"rate"}')
            q = parse_qs(urlparse(u).query); gran = int(q.get('granularity', ['86400'])[0])
            if 'start' in q:
                import datetime
                s = int(datetime.datetime.fromisoformat(q['start'][0].replace('Z', '+00:00')).timestamp() * 1000)
                e = int(datetime.datetime.fromisoformat(q['end'][0].replace('Z', '+00:00')).timestamp() * 1000)
            elif gran == 900: s, e = NOW - 24 * 3600 * 1000, NOW
            elif gran == 3600: s, e = NOW - 8 * 86400000, NOW
            else: s, e = NOW - 300 * 86400000, NOW
            return rt.fulfill(content_type='application/json', body=json.dumps(candles(gran, s, e)))
        if 'api.coingecko.com' in u:
            return rt.fulfill(content_type='application/json',
                              body=json.dumps({"bitcoin": {"usd": 91000, "usd_24h_change": 1.2}}))
        if 'workers.dev' in u:
            return rt.fulfill(content_type='application/json',
                              body=json.dumps({"btc": {"usd": 91000, "chg24h": 1.2}}))
        return rt.continue_()
    page.route('**/*', h)

def info(page):
    return page.evaluate("""() => { const q = s => document.querySelector(s);
      const r = e => e ? (() => { const b = e.getBoundingClientRect();
        return {x: Math.round(b.x), y: Math.round(b.y), w: Math.round(b.width),
                h: Math.round(b.height), bottom: Math.round(b.bottom)}; })() : null;
      const dlg = q('.bc-w'), c = q('#bcC');
      return {rr: q('#bcRr')?.textContent, nt: q('#bcNt')?.textContent, ta: q('#taPill')?.textContent,
        dlg: r(dlg), scrollH: dlg?.scrollHeight, clientH: dlg?.clientHeight, scrollTop: dlg?.scrollTop,
        rsi: r(q('#taRsi')), rsiHidden: q('#taRsi')?.hidden, box: r(q('.bc-box')),
        canvasH: c ? Math.round(c.getBoundingClientRect().height) : null,
        spx: r(q('#bcSpx')), menu: r(q('.ta-menu')), menuHidden: q('.ta-menu')?.hidden,
        selDisp: q('#bcSel')?.style.display, selTxt: q('#bcSel')?.textContent,
        vh: innerHeight, state: window.__BCTA?.state()}; }""")

def open_btc(p):
    p.goto(BASE + '/index.html'); p.wait_for_selector('#hdrTick'); p.wait_for_timeout(700)
    p.click('#hdrTick'); p.wait_for_selector('#bcC'); p.wait_for_timeout(1100)

with sync_playwright() as pw:
    b = pw.chromium.launch()
    # ---------- 10: Coinbase forced 429, Max candles -> 1D ----------
    MODE['coinbase'] = '429'
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
    p = ctx.new_page(); route(p); open_btc(p)
    p.evaluate("() => document.querySelector('#bcRgs [data-r=\"Max\"]').click()"); p.wait_for_timeout(600)
    p.evaluate("() => document.querySelector('#bcCg [data-cg=\"candles\"]').click()"); p.wait_for_timeout(1600)
    d = info(p)
    ok('10 Max 429 fallback note in header + note',
       'Extended Coinbase candles unavailable' in (d['rr'] or '') and
       'Extended Coinbase candles unavailable' in (d['nt'] or ''), d)
    p.evaluate("() => document.querySelector('#bcRgs [data-r=\"1D\"]').click()"); p.wait_for_timeout(1600)
    d = info(p)
    ok('10 no sticky Extended note on 1D',
       'Extended Coinbase' not in (d['rr'] or '') and 'Extended Coinbase' not in (d['nt'] or ''), d)
    p.screenshot(path=f'{OUT}/10-390-1d-after-max429.png')
    ctx.close(); MODE['coinbase'] = 'ok'

    # ---------- 12 + 13: RSI on, both phone shapes ----------
    for (w, h, label) in [(390, 844, '390x844'), (844, 390, '844x390')]:
        ctx = b.new_context(viewport={'width': w, 'height': h}, has_touch=True, is_mobile=True)
        p = ctx.new_page(); route(p)
        p.add_init_script("localStorage.setItem('ps-ta-v1', JSON.stringify("
                          "{tl:false,bb:true,ma:true,maSet:{sma20:true,sma50:true,sma200:true},rsi:true}))")
        open_btc(p); d = info(p)
        ok(f'13 {label} 1D RSI fully visible, canvas fits box',
           not d['rsiHidden'] and d['rsi'] and d['rsi']['bottom'] <= d['vh'] and
           abs(d['canvasH'] - d['box']['h']) <= 2, d)
        if label == '390x844':
            ok('13 390x844 1D sheet no internal scroll', d['scrollH'] <= d['clientH'] + 2, d)
        p.screenshot(path=f'{OUT}/13-{label}-1d-rsi.png')
        for rng in ['5Y', '10Y']:
            p.evaluate(f"() => document.querySelector('#bcRgs [data-r=\"{rng}\"]').click()")
            p.wait_for_timeout(1000); d = info(p)
            ok(f'13 {label} {rng} RSI visible without scrolling',
               not d['rsiHidden'] and d['rsi'] and d['scrollTop'] == 0 and
               d['rsi']['y'] >= 0 and d['rsi']['bottom'] <= d['vh'], d)
            p.screenshot(path=f'{OUT}/13-{label}-{rng}-rsi.png')
        # 12: scroll the sheet as far as it goes, then open the type menu
        p.evaluate("() => document.querySelector('#bcRgs [data-r=\"1D\"]').click()"); p.wait_for_timeout(800)
        p.evaluate("() => { const d = document.querySelector('.bc-w'); d.scrollTop = d.scrollHeight; }")
        p.wait_for_timeout(300)
        p.evaluate("() => document.getElementById('taTyp').click()"); p.wait_for_timeout(500)
        d = info(p)
        ok(f'12 {label} menu does not cover + S&P 500 chip',
           not d['menuHidden'] and d['menu'] and d['spx'] and d['menu']['y'] >= d['spx']['bottom'] - 1, d)
        p.screenshot(path=f'{OUT}/12-{label}-menu.png')
        ctx.close()

    # ---------- 14: mobile tap off-wick selects + pill; mouse keeps dismiss ----------
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
    p = ctx.new_page(); route(p); open_btc(p)
    p.evaluate("() => document.querySelector('#bcRgs [data-r=\"1M\"]').click()"); p.wait_for_timeout(700)
    p.evaluate("() => document.querySelector('#bcCg [data-cg=\"candles\"]').click()"); p.wait_for_timeout(1000)
    g = p.evaluate("() => window.__BTC_PRICE_LINE.geom()")
    box = p.evaluate("() => { const r = document.getElementById('bcC').getBoundingClientRect();"
                     " return {x: r.x, y: r.y}; }")
    cx = box['x'] + g['L'] + g['iw'] / 2; cy = box['y'] + g['T'] + 4
    p.mouse.click(cx, cy); p.wait_for_timeout(500); d = info(p)
    ok('14 mouse off-wick click: price line only, no pill',
       d['selDisp'] in ('none', None, ''), d)
    p.touchscreen.tap(cx, cy); p.wait_for_timeout(600); d = info(p)
    ok('14 touch tap off-wick: candle info pill shows',
       d['selDisp'] not in ('none', None, '') and bool(d['selTxt']), d)
    p.touchscreen.tap(cx, box['y'] + g['T'] + g['ih'] - 6); p.wait_for_timeout(600); d = info(p)
    pl = p.evaluate("() => window.__BTC_PRICE_LINE.state()")
    ok('14 touch tap far: price line moved + pill stays',
       pl and pl['tapUsd'] is not None and d['selDisp'] not in ('none', None, ''), (pl, d))
    p.screenshot(path=f'{OUT}/14-390-tap-pill.png')
    ctx.close()
    b.close()

print('shots in', OUT)
print('FAILURES:', fails if fails else 'none')
raise SystemExit(1 if fails else 0)
