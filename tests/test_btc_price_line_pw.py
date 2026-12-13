#!/usr/bin/env python3
"""Playwright checks for the BTC price line (wr33): 37 checks, popup + /clock/."""
import http.server, json, math, os, socketserver, threading, time
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import tempfile
OUT = tempfile.mkdtemp(prefix='ps-price-line-shots-')
os.makedirs(OUT, exist_ok=True)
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

def candles(gran, start_ms, end_ms):
    step = gran * 1000
    out, t = [], start_ms - (start_ms % step)
    while t <= end_ms:
        days = t / 86400000
        base = 88000 + 6000 * math.sin(days / 9.0) + (t % 86400000) / 86400000 * 800
        o = base; c = base + 300 * math.sin(days * 3.1)
        out.append([t // 1000, min(o, c) - 250, max(o, c) + 250, o, c, 1.0])
        t += step
    return out

def route(page, fixed_now=None):
    def handler(rt):
        u = rt.request.url
        if 'cloudflareinsights' in u or 'beacon' in u:
            return rt.abort()
        if 'cmp-intraday.json' in u:
            # Friday 2026-12-11 session, bars 14:30..19:00 UTC
            t0 = 1765463400000  # 2025? replaced below
            import datetime
            t0 = int(datetime.datetime(2026, 12, 11, 14, 30, tzinfo=datetime.timezone.utc).timestamp() * 1000)
            bars = lambda base, step: [[t0 + i * 900000, base + i * step - 1, base + i * step + 1, base + i * step - 2, base + i * step] for i in range(19)]
            doc = {"v": 1, "kind": "cmp-intraday", "asOf": "2026-12-11T18:45:00Z", "session": "2026-12-11",
                   "symbols": {"SPX": {"bars": bars(6800, 1.5)}, "GOLD": {"bars": bars(4200, -0.5)}, "MSTR": {"bars": bars(180, 0.8)}}, "failed": []}
            return rt.fulfill(content_type='application/json', body=json.dumps(doc))
        if 'history.json' in u:
            return rt.fulfill(content_type='application/json', body=json.dumps({"closes": {}, "btc_provisional": []}))
        if 'api.exchange.coinbase.com' in u:
            q = parse_qs(urlparse(u).query)
            gran = int(q.get('granularity', ['86400'])[0])
            now = fixed_now or NOW
            if 'start' in q:
                import datetime
                s = int(datetime.datetime.fromisoformat(q['start'][0].replace('Z', '+00:00')).timestamp() * 1000)
                e = int(datetime.datetime.fromisoformat(q['end'][0].replace('Z', '+00:00')).timestamp() * 1000)
            elif gran == 900:
                s, e = now - 24 * 3600 * 1000, now
            elif gran == 3600:
                s, e = now - 8 * 86400000, now
            else:
                s, e = now - 300 * 86400000, now
            return rt.fulfill(content_type='application/json', body=json.dumps(candles(gran, s, e)))
        if 'api.coingecko.com' in u:
            return rt.fulfill(content_type='application/json', body=json.dumps({"bitcoin": {"usd": 91000, "usd_24h_change": 1.2}}))
        if 'workers.dev' in u:
            return rt.fulfill(content_type='application/json', body=json.dumps({"btc": {"usd": 91000, "chg24h": 1.2}}))
        return rt.continue_()
    page.route('**/*', handler)

def state(page):
    return page.evaluate("() => window.__BTC_PRICE_LINE && window.__BTC_PRICE_LINE.state()")
def geom(page):
    return page.evaluate("() => window.__BTC_PRICE_LINE && window.__BTC_PRICE_LINE.geom()")
def canvas_box(page):
    return page.evaluate("""() => { const c=document.getElementById('bcC'); const r=c.getBoundingClientRect();
      return {x:r.x,y:r.y,w:r.width,h:r.height}; }""")

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    # ---------- popup, desktop dark ----------
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
    page = ctx.new_page(); route(page)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(BASE + '/index.html')
    page.wait_for_selector('#hdrTick')
    page.wait_for_timeout(800)
    page.click('#hdrTick')
    page.wait_for_selector('#bcC')
    page.wait_for_function("() => window.__BTC_PRICE_LINE && window.__BTC_PRICE_LINE.geom()")
    page.wait_for_timeout(600)
    g = geom(page); box = canvas_box(page)
    print('1D geom', g, 'box', box)
    ok('popup 1D geom stored (linear, not compare)', g and g['log'] is False and not g.get('sx') and g['hi'] > g['lo'])
    cx = box['x'] + g['L'] + g['iw'] / 2
    y1 = box['y'] + g['T'] + 40; y2 = box['y'] + g['T'] + 120
    page.mouse.move(cx, y1); page.wait_for_timeout(250)
    s1 = state(page); hov1 = page.evaluate("() => window.__BTC_LINE_HOVER")
    page.mouse.move(cx, y2); page.wait_for_timeout(250)
    s2 = state(page); hov2 = page.evaluate("() => window.__BTC_LINE_HOVER")
    print('hover1', s1, hov1); print('hover2', s2, hov2)
    ok('vertical hover: same index, Y+price move exact',
       hov1 == hov2 and s1['last']['visible'] and s2['last']['visible'] and
       abs(s1['hoverY'] - (g['T'] + 40)) < 1.5 and abs(s2['hoverY'] - (g['T'] + 120)) < 1.5 and
       s2['last']['price'] < s1['last']['price'])
    exp = page.evaluate(f"() => window.__BTC_PRICE_LINE.priceAtY(window.__BTC_PRICE_LINE.geom(), {g['T'] + 120})")
    ok('hover price = exact inverse (not snapped close)', abs(s2['last']['price'] - exp) < 1e-6, (s2['last']['price'], exp))
    page.screenshot(path=f'{OUT}/popup-1440-dark-hover.png')

    # tap place, mouse-leave keeps tap, second tap within tol clears, far moves, outside clears
    page.mouse.click(cx, y2); page.wait_for_timeout(250)
    s = state(page); ok('click places tapped USD', s['tapUsd'] is not None and abs(s['tapUsd'] - exp) < 1e-6, s)
    page.mouse.move(30, 30); page.wait_for_timeout(250)
    s = state(page); ok('mouse-leave: tapped line remains', s['last'] and s['last']['visible'] and s['last']['source'] == 'tap', s)
    page.mouse.click(cx, y2 + 3); page.wait_for_timeout(250)
    s = state(page); ok('second tap within tolerance clears', s['tapUsd'] is None, s)
    page.mouse.click(cx, y1); page.wait_for_timeout(200)
    page.mouse.click(cx, y2); page.wait_for_timeout(250)
    s = state(page); ok('far second tap moves', s['tapUsd'] is not None and abs(s['tapUsd'] - exp) < 1e-6, s)
    page.mouse.click(cx, box['y'] + 4); page.wait_for_timeout(250)  # above plot (T=18)
    s = state(page); ok('outside-plot tap clears', s['tapUsd'] is None, s)

    # OOB hide retained
    page.evaluate("() => { window.__BTC_PRICE_LINE.setTapUsd(999999); window.__BTCP.redraw(); }")
    page.wait_for_timeout(400); s = state(page)
    ok('OOB tapped hidden, USD retained', s['tapUsd'] == 999999 and s['last']['reason'] == 'out-of-plot', s)
    page.evaluate("() => window.__BTC_PRICE_LINE.clear()")

    # range change clears; 1M daily hover; compare hides (daily)
    page.mouse.click(cx, y1); page.wait_for_timeout(200)
    page.evaluate("() => document.querySelector('#bcRgs [data-r=\"1M\"]').click()")
    page.wait_for_timeout(700); s = state(page); g = geom(page); box = canvas_box(page)
    ok('range change clears + daily geom', s['tapUsd'] is None and g and g['hi'] > g['lo'], (s, g))
    cx = box['x'] + g['L'] + g['iw'] / 2
    page.mouse.move(cx, box['y'] + g['T'] + 60); page.wait_for_timeout(250)
    s = state(page); ok('daily hover visible', s['last'] and s['last']['visible'], s)
    page.evaluate("() => document.getElementById('bcSpx').click()")
    page.wait_for_timeout(700); g = geom(page); box = canvas_box(page)
    cx = box['x'] + g['L'] + g['iw'] / 2
    page.mouse.move(cx, box['y'] + g['T'] + 60); page.wait_for_timeout(250)
    s = state(page); ok('daily compare hover hidden (% axis)', g.get('sx') and s['last']['reason'] == 'compare' and s['hoverY'] is None, (g, s))
    page.mouse.click(cx, box['y'] + g['T'] + 60); page.wait_for_timeout(250)
    s = state(page); ok('daily compare tap places nothing', s['tapUsd'] is None, s)
    # 10Y compare auto-log still hidden
    page.evaluate("() => document.querySelector('#bcRgs [data-r=\"10Y\"]').click()")
    page.wait_for_timeout(900); g = geom(page); box = canvas_box(page)
    cx = box['x'] + g['L'] + g['iw'] / 2
    page.mouse.move(cx, box['y'] + g['T'] + 60); page.wait_for_timeout(250)
    s = state(page)
    ok('10Y compare auto-log hidden', g.get('sx') and g.get('log') and s['last']['reason'] == 'compare', (g, s))
    # compare off -> log scale price line exact inverse; static tags no jitter with MA+floor
    page.evaluate("() => document.getElementById('bcSpx').click()")
    page.wait_for_timeout(700)
    page.evaluate("() => { const b=document.querySelector('#bcSc [data-s=\"log\"]'); if(b) b.click(); }")
    page.wait_for_timeout(700); g = geom(page); box = canvas_box(page)
    cx = box['x'] + g['L'] + g['iw'] / 2
    page.mouse.move(cx, box['y'] + g['T'] + 80); page.wait_for_timeout(250)
    s = state(page)
    exp = page.evaluate(f"() => window.__BTC_PRICE_LINE.priceAtY(window.__BTC_PRICE_LINE.geom(), {g['T'] + 80})")
    ok('10Y log hover exact inverse', g.get('log') and s['last']['visible'] and abs(s['last']['price'] - exp) / exp < 1e-9, (g, s, exp))
    page.evaluate("() => document.querySelector('#bcRgs [data-r=\"5Y\"]').click()")
    page.wait_for_timeout(900)
    page.evaluate("() => { document.getElementById('bcMA200').click(); document.getElementById('bcFloor').click(); }")
    page.wait_for_timeout(1200); g = geom(page); box = canvas_box(page)
    cx = box['x'] + g['L'] + g['iw'] / 2
    page.mouse.move(cx, box['y'] + g['T'] + 40); page.wait_for_timeout(250)
    tags1 = page.evaluate("() => window.__BTC_LTL_TAGS")
    page.mouse.move(cx, box['y'] + g['T'] + 140); page.wait_for_timeout(250)
    tags2 = page.evaluate("() => window.__BTC_LTL_TAGS")
    s = state(page)
    print('static tags', tags1, tags2)
    ok('static tag Y identical under hover (no jitter)', tags1 and tags1 == tags2 and s['last']['visible'], (tags1, tags2, s))
    page.screenshot(path=f'{OUT}/popup-1440-dark-5y-tags.png')

    # candles: 1M candles, tap inside plot above wicks, hover vertical
    page.evaluate("() => document.querySelector('#bcRgs [data-r=\"1M\"]').click()")
    page.wait_for_timeout(700)
    page.evaluate("() => document.querySelector('#bcCg [data-cg=\"candles\"]').click()")
    page.wait_for_timeout(900); g = geom(page); box = canvas_box(page)
    print('candle geom', g, box)
    ok('candle axis stored linear', g and g['log'] is False and g['hi'] > g['lo'])
    cx = box['x'] + g['L'] + g['iw'] / 2
    page.mouse.move(cx, box['y'] + g['T'] + 50); page.wait_for_timeout(250)
    s1 = state(page)
    page.mouse.move(cx, box['y'] + g['T'] + 110); page.wait_for_timeout(250)
    s2 = state(page)
    ok('candle vertical hover redraws exact Y', s1['last']['visible'] and s2['last']['visible'] and s2['last']['price'] < s1['last']['price'], (s1, s2))
    page.mouse.click(cx, box['y'] + g['T'] + 4); page.wait_for_timeout(300)
    s = state(page)
    pill = page.evaluate("() => { const e=document.getElementById('bcSel'); return e ? e.style.display : 'absent'; }")
    ok('candle tap inside plot outside wick: line placed, no OHLC select', s['tapUsd'] is not None and pill in ('none', 'absent', ''), (s, pill))
    page.screenshot(path=f'{OUT}/popup-1440-dark-candles.png')
    # outside plot vertically clears
    page.mouse.click(cx, box['y'] + 4); page.wait_for_timeout(300)
    s = state(page); ok('candle outside-plot tap clears', s['tapUsd'] is None, s)
    # theme change clears
    page.mouse.click(cx, box['y'] + g['T'] + 4); page.wait_for_timeout(250)
    page.evaluate("() => document.documentElement.setAttribute('data-theme','light')")
    page.wait_for_timeout(400); s = state(page)
    ok('theme observer clears', s['tapUsd'] is None and s['hoverY'] is None, s)
    # light hover visible + screenshot
    box = canvas_box(page); g = geom(page); cx = box['x'] + g['L'] + g['iw'] / 2
    page.mouse.move(cx, box['y'] + g['T'] + 70); page.wait_for_timeout(300)
    s = state(page); ok('light theme hover visible', s['last'] and s['last']['visible'], s)
    page.screenshot(path=f'{OUT}/popup-1440-light-candles.png')
    # type change clears (candles -> line via hidden type buttons)
    page.mouse.click(cx, box['y'] + g['T'] + 4); page.wait_for_timeout(250)
    page.evaluate('() => document.querySelector("#bcCg [data-cg=line]").click()')
    page.wait_for_timeout(700); s = state(page)
    ok('type change clears', s['tapUsd'] is None, s)
    # scale change clears on 5Y
    page.evaluate("() => document.querySelector('#bcRgs [data-r=\"5Y\"]').click()")
    page.wait_for_timeout(900); g = geom(page); box = canvas_box(page)
    cx = box['x'] + g['L'] + g['iw'] / 2
    page.mouse.click(cx, box['y'] + g['T'] + 60); page.wait_for_timeout(250)
    page.evaluate('() => document.querySelector("#bcSc [data-s=log]").click()')
    page.wait_for_timeout(700); s = state(page)
    ok('scale change clears', s['tapUsd'] is None, s)
    # wheel zoom retains tapped USD (may hide OOB, never clears); dblclick reset clears
    g = geom(page); box = canvas_box(page); cx = box['x'] + g['L'] + g['iw'] / 2
    page.mouse.click(cx, box['y'] + g['T'] + 30); page.wait_for_timeout(250)
    tap_before = state(page)['tapUsd']
    page.mouse.move(cx, box['y'] + g['T'] + g['ih'] - 30)
    for _ in range(6):
        page.mouse.wheel(0, -600); page.wait_for_timeout(120)
    s = state(page)
    ok('wheel zoom retains tapped USD', s['tapUsd'] == tap_before, (tap_before, s))
    page.mouse.dblclick(cx, box['y'] + g['T'] + 60); page.wait_for_timeout(400)
    s = state(page)
    ok('double-click zoom reset clears', s['tapUsd'] is None, s)
    # dialog close clears
    g = geom(page); box = canvas_box(page); cx = box['x'] + g['L'] + g['iw'] / 2
    page.mouse.click(cx, box['y'] + g['T'] + 30); page.wait_for_timeout(250)
    page.evaluate("() => document.getElementById('bcX').click()")
    page.wait_for_timeout(700); s = state(page)
    ok('dialog close clears', s['tapUsd'] is None, s)
    ok('no page errors (popup desktop)', not errors, errors[:3])
    ctx.close()

    # ---------- 1D compare with fixed Friday clock ----------
    import datetime
    fixed = int(datetime.datetime(2026, 12, 11, 19, 0, tzinfo=datetime.timezone.utc).timestamp() * 1000)
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
    page = ctx.new_page(); route(page, fixed_now=fixed)
    page.clock.install(time=datetime.datetime(2026, 12, 11, 19, 0, tzinfo=datetime.timezone.utc))
    page.goto(BASE + '/index.html'); page.wait_for_timeout(800)
    page.click('#hdrTick'); page.wait_for_timeout(900)
    page.evaluate("() => document.getElementById('bcSpx').click()")
    page.wait_for_timeout(1200); g = geom(page); box = canvas_box(page)
    print('1D cmp geom', g)
    if g:
        cx = box['x'] + g['L'] + g['iw'] / 2
        page.mouse.move(cx, box['y'] + g['T'] + 60); page.wait_for_timeout(300)
        s = state(page)
        ok('1D compare hover hidden (% axis)', bool(g.get('sx')) and s['last']['reason'] == 'compare', (g, s))
    else:
        ok('1D compare hover hidden (% axis)', False, 'no geom')
    ctx.close()

    # ---------- clock inline + CAD, phone 390 light/dark ----------
    for theme, w, h in [('dark', 390, 844), ('light', 390, 844), ('dark', 1440, 900)]:
        ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=(w == 390), is_mobile=(w == 390))
        page = ctx.new_page(); route(page)
        errs = []; page.on('pageerror', lambda e: errs.append(str(e)))
        page.goto(BASE + '/clock/index.html')
        page.wait_for_selector('#bcC')
        page.wait_for_function("() => window.__BTC_PRICE_LINE && window.__BTC_PRICE_LINE.geom()")
        page.wait_for_timeout(900)
        if theme == 'light':
            page.evaluate("() => document.documentElement.setAttribute('data-theme','light')")
            page.wait_for_timeout(500)
        g = geom(page); box = canvas_box(page)
        print(f'clock {theme} {w} geom', g, box)
        cx = box['x'] + g['L'] + g['iw'] / 2; cy = box['y'] + g['T'] + g['ih'] / 2
        if w == 390:
            page.touchscreen.tap(cx, cy)
        else:
            page.mouse.move(cx, cy)
        page.wait_for_timeout(400); s = state(page)
        ok(f'clock {theme} {w}: marker visible', s['last'] and s['last']['visible'], s)
        page.screenshot(path=f'{OUT}/clock-{w}-{theme}.png')
        if theme == 'dark' and w == 390:
            page.evaluate("() => window.scrollTo(0, 600)")
            page.wait_for_timeout(500); s = state(page)
            ok('clock scroll clears tapped line', s['tapUsd'] is None, s)
        if w == 1440:
            page.evaluate("() => window.BC_setCurrency && window.BC_setCurrency('CAD', 1.37)")
            page.wait_for_timeout(700)
            box = canvas_box(page); g = geom(page)
            page.mouse.move(box['x'] + g['L'] + g['iw'] / 2, box['y'] + g['T'] + 60)
            page.wait_for_timeout(300); s = state(page)
            ok('clock CAD chip via bridge fmt', s['last'] and s['last']['text'].startswith('C$'), s)
        ok(f'clock {theme} {w}: no page errors', not errs, errs[:3])
        ctx.close()
    browser.close()

print('FAILS', fails)
raise SystemExit(1 if fails else 0)
