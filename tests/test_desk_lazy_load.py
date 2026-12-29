#!/usr/bin/env python3
"""Desk lazy-load (19 Dec 2026): pill-chart engine loads on first tap /
intent / idle, never eagerly. Headless Chromium against the real
screener.html with the engine request delayed, aborted, and counted.

Covers: no eager engine fetch (idle suppressed), first tap shows the
reserved-height placeholder then the real chart, shared promise (one
engine request across hover+tap+reopens), Enter key, touch tap,
close-while-loading + latest-symbol-wins, failed load -> Retry ->
success, latest rows replayed into the engine (card line), and idle
prefetch loading the engine with no tap at all.
Run: python3 tests/test_desk_lazy_load.py"""
import http.server, os, re, socketserver, threading, time
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = []
def ok(name, cond, detail=''):
    print(('ok  ' if cond else 'FAIL'), name, detail if not cond else '')
    if not cond: fails.append(name)

# Static audits: stub in page, engine not eager, fresh pins, reserve CSS.
page = open(os.path.join(ROOT, 'screener.html')).read()
loader = open(os.path.join(ROOT, 'assets/js/desk-lazy-loader.js')).read()
engine = open(os.path.join(ROOT, 'assets/js/screener-indicator-chart.js')).read()
ok('page loads one pinned loader, not the engine', len(set(re.findall(r'desk-lazy-loader\.js\?v=([A-Za-z0-9_-]+)', page))) == 1
   and '<script src="assets/js/screener-indicator-chart.js' not in page)
ok('loader points at one pinned engine', len(set(re.findall(r'screener-indicator-chart\.js\?v=([A-Za-z0-9_-]+)', loader))) == 1)
ok('reserved canvas height while loading', '.ind-modal.lazy-loading #ind-canvas { height:280px; }' in page)
ok('engine inits when injected after DOMContentLoaded',
   "document.readyState === 'loading'" in engine and 'initModalBindings' in engine)
ok('loader is tiny vs engine', len(loader) < len(engine) // 10, f'{len(loader)} vs {len(engine)}')

class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw): super().__init__(*a, directory=ROOT, **kw)
    def log_message(self, *a): pass
httpd = socketserver.TCPServer(('127.0.0.1', 0), H)
port = httpd.server_address[1]
threading.Thread(target=httpd.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}'

MODE = {'engine': 'ok', 'delay': 0.0, 'count': 0}
def route(pg):
    def h(rt):
        u = rt.request.url
        if 'screener-indicator-chart.js' in u:
            MODE['count'] += 1
            if MODE['delay']: time.sleep(MODE['delay'])
            if MODE['engine'] == 'abort': return rt.abort()
            return rt.continue_()
        if u.startswith(BASE): return rt.continue_()
        return rt.abort()  # no external network in the harness
    pg.route('**/*', h)

NO_IDLE = "window.requestIdleCallback = function () { return 0; };"
def fresh(b, idle=True, touch=False):
    MODE.update(engine='ok', delay=0.0, count=0)
    kw = {'viewport': {'width': 390, 'height': 844}}
    if touch: kw.update(has_touch=True, is_mobile=True)
    ctx = b.new_context(**kw)
    pg = ctx.new_page(); route(pg)
    if not idle: pg.add_init_script(NO_IDLE)
    pg.goto(BASE + '/screener.html?ps-self=1')
    pg.wait_for_selector('.tile[data-symbol="GOLD"]', timeout=15000)
    return ctx, pg

def modal(pg):
    return pg.evaluate("""() => { const m = document.getElementById('ind-modal');
      const c = document.getElementById('ind-canvas');
      return { open: m.classList.contains('open'), lazy: m.classList.contains('lazy-loading'),
        title: document.getElementById('ind-title').textContent,
        status: document.getElementById('ind-status').textContent,
        retry: document.getElementById('ind-retry').style.display,
        canvasH: Math.round(c.getBoundingClientRect().height),
        engine: !!window.IndicatorChart,
        lazyState: window.__psDeskLazy && window.__psDeskLazy.state(),
        cardline: document.getElementById('ind-cardline').textContent }; }""")

with sync_playwright() as pw:
    b = pw.chromium.launch()

    # 1) Not eager + first tap placeholder -> real chart, one request.
    ctx, pg = fresh(b, idle=False)
    pg.wait_for_timeout(600)
    ok('engine not fetched eagerly', MODE['count'] == 0 and not modal(pg)['engine'], MODE)
    MODE['delay'] = 0.9
    pg.evaluate("document.querySelector('.tile[data-symbol=\"GOLD\"]').click()")
    pg.wait_for_timeout(250)
    d = modal(pg)
    ok('first tap opens reserved-height placeholder', d['open'] and d['lazy']
       and d['canvasH'] == 280 and 'loading chart' in d['title'], d)
    pg.wait_for_function("window.IndicatorChart && !document.getElementById('ind-modal').classList.contains('lazy-loading')", timeout=10000)
    pg.wait_for_timeout(700)
    d = modal(pg)
    ok('chart opens after engine load', d['open'] and 'Gold' in d['title'] and MODE['count'] == 1, (d, MODE))
    # Repeated opens reuse the loaded engine.
    pg.click('#ind-close'); pg.wait_for_timeout(200)
    pg.evaluate("document.querySelector('.tile[data-symbol=\"WTI\"]').click()")
    pg.wait_for_timeout(700)
    d = modal(pg)
    ok('reopen other pill, still one engine request', d['open'] and 'WTI' in d['title'] and MODE['count'] == 1, (d, MODE))
    ctx.close()

    # 2) Enter key + rows replay (card line from cached latest rows).
    ctx, pg = fresh(b, idle=False)
    pg.evaluate("""() => { window.dispatchEvent(new CustomEvent('screener-rows',
      { detail: [{ symbol: 'TSLA', price: 123.45, ytdPct: 1.23 }] })); }""")
    pg.evaluate("document.querySelector('.card[data-symbol=\"TSLA\"]').focus()")
    pg.keyboard.press('Enter')
    pg.wait_for_function("window.IndicatorChart", timeout=10000)
    pg.wait_for_timeout(900)
    d = modal(pg)
    ok('Enter opens stock chart', d['open'] and 'TSLA' in d['title'], d)
    ok('latest rows replayed into engine', 'Current $123.45' in d['cardline'], d)
    ctx.close()

    # 3) Touch tap.
    ctx, pg = fresh(b, idle=False, touch=True)
    pg.tap('.tile[data-symbol="VIX"]')
    pg.wait_for_function("window.IndicatorChart", timeout=10000)
    pg.wait_for_timeout(700)
    d = modal(pg)
    ok('touch tap opens chart', d['open'] and 'VIX' in d['title'], d)
    ctx.close()

    # 4) Close while loading, then another pill: latest symbol wins.
    ctx, pg = fresh(b, idle=False)
    MODE['delay'] = 1.0
    pg.evaluate("document.querySelector('.tile[data-symbol=\"GOLD\"]').click()")
    pg.wait_for_timeout(200)
    pg.click('#ind-close')
    pg.evaluate("document.querySelector('.tile[data-symbol=\"WTI\"]').click()")
    pg.wait_for_function("window.IndicatorChart", timeout=10000)
    pg.wait_for_timeout(800)
    d = modal(pg)
    ok('latest symbol wins after close-while-loading', d['open'] and 'WTI' in d['title']
       and MODE['count'] == 1, (d, MODE))
    ctx.close()

    # 5) Failed load keeps modal + Retry; retry succeeds.
    ctx, pg = fresh(b, idle=False)
    MODE['engine'] = 'abort'
    pg.evaluate("document.querySelector('.tile[data-symbol=\"GOLD\"]').click()")
    pg.wait_for_timeout(900)
    d = modal(pg)
    ok('failed load shows failure + Retry', d['open'] and not d['engine']
       and 'could not load' in d['status'] and d['retry'] == 'inline-block', d)
    MODE['engine'] = 'ok'
    pg.click('#ind-retry')
    pg.wait_for_function("window.IndicatorChart", timeout=10000)
    pg.wait_for_timeout(700)
    d = modal(pg)
    ok('Retry loads engine and opens chart', d['open'] and 'Gold' in d['title'], d)
    ctx.close()

    # 6) Idle prefetch: engine arrives with no tap; tap then instant.
    ctx, pg = fresh(b, idle=True)
    pg.wait_for_function("window.IndicatorChart", timeout=15000)
    ok('idle prefetch loads engine, modal stays closed', MODE['count'] == 1 and not modal(pg)['open'], MODE)
    pg.evaluate("document.querySelector('.tile[data-symbol=\"DXY\"]').click()")
    pg.wait_for_timeout(700)
    d = modal(pg)
    ok('tap after idle prefetch opens chart', d['open'] and 'DXY' in d['title'] and MODE['count'] == 1, (d, MODE))
    ctx.close()

    b.close()
httpd.shutdown()
print(f'\n{len(fails)} FAILED: {fails}' if fails else '\nALL PASS')
raise SystemExit(1 if fails else 0)
