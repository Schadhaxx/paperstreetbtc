#!/usr/bin/env python3
"""Clock bundle (19 Dec 2026): one shared price poll between the inline
Clock and btcchart.js, in-flight guard, mempool stagger (block/fees/
mempool 2 min, difficulty 5 min, price 60s), below-fold hashrate defer
+ latest-range-wins, last-good stale-labelled paint, CAD sync kept.

Self-contained: local server + stubbed feeds, request counting.
Usage: python3 tests/test_clock_bundle_dec19.py
"""
import asyncio, http.server, json, os, socketserver, threading, time
from playwright.async_api import async_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def _find_chrome():
    for c in ['/usr/bin/google-chrome', '/usr/bin/chromium']:
        if os.path.exists(c):
            return c
    import glob
    for pat in ('~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome',
                '~/.cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell'):
        hits = sorted(glob.glob(os.path.expanduser(pat)))
        if hits:
            return hits[0]
    return None
CHROME = os.environ.get('CHROME_PATH') or _find_chrome()
fails = []

def ok(name, cond, detail=''):
    print(('ok ' if cond else 'FAIL ') + name + ('' if cond else ' ' + str(detail)))
    if not cond:
        fails.append(name)

class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)
    def log_message(self, *a):
        pass

httpd = socketserver.TCPServer(('127.0.0.1', 0), Handler)
port = httpd.server_address[1]
threading.Thread(target=httpd.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}/'

counts = {}
gate_price = None  # asyncio.Event, created in main
gate_1y = None
conc = {'cur': 0, 'max': 0}
lock = threading.Lock()

def bump(k):
    with lock:
        counts[k] = counts.get(k, 0) + 1
        return counts[k]

async def worker(route):
    bump('worker')
    with lock:
        conc['cur'] += 1; conc['max'] = max(conc['max'], conc['cur'])
    await asyncio.wait_for(gate_price.wait(), 20)
    await asyncio.sleep(0.3)
    with lock:
        conc['cur'] -= 1
    await route.fulfill(status=200, content_type='application/json',
                  body=json.dumps({'btc': {'usd': 80000, 'chg24h': 1.5, 'src': 'T'}}))

async def coingecko(route):
    bump('cg')
    await asyncio.wait_for(gate_price.wait(), 20)
    await route.fulfill(status=200, content_type='application/json',
                  body=json.dumps({'bitcoin': {'usd': 80000, 'cad': 112000,
                                                'usd_24h_change': 1.5,
                                                'cad_24h_change': 1.4}}))

def simple(key, body):
    async def h(route):
        bump(key)
        await route.fulfill(status=200, content_type='application/json', body=json.dumps(body))
    return h

async def hashrate(route):
    url = route.request.url
    rng = url.rsplit('/', 1)[-1]
    bump('hash_' + rng)
    if rng == '1y':
        await asyncio.wait_for(gate_1y.wait(), 20)
    n = {'1m': 30, '1y': 365}.get(rng, 10)
    now = int(time.time())
    pts = [{'timestamp': now - (n - i) * 86400, 'avgHashrate': 8e20} for i in range(n)]
    await route.fulfill(status=200, content_type='application/json',
                  body=json.dumps({'hashrates': pts, 'currentHashrate': 8.5e20}))

async def stub(page):
    await page.route('**paperstreet-quotes.schadha08.workers.dev/**', worker)
    await page.route('**/api.coingecko.com/**', lambda r: r.abort())
    await page.route('**/api.coingecko.com/api/v3/simple/price*', coingecko)
    await page.route('**/api.coinbase.com/**', lambda r: r.abort())
    await page.route('**/mempool.space/api/blocks', simple('blocks', [{'height': 974900, 'timestamp': int(time.time()) - 300}]))
    await page.route('**/mempool.space/api/v1/fees/recommended', simple('fees', {'fastestFee': 5, 'economyFee': 2}))
    await page.route('**/mempool.space/api/mempool', simple('mempool', {'count': 50000}))
    await page.route('**/mempool.space/api/v1/difficulty-adjustment', simple('diff', {'progressPercent': 50.0, 'difficultyChange': 1.5}))
    await page.route('**/mempool.space/api/v1/mining/hashrate/*', hashrate)
    await page.route('**raw.githubusercontent.com/**', lambda r: r.abort())

async def main():
    global gate_price, gate_1y
    gate_price = asyncio.Event(); gate_price.set()
    gate_1y = asyncio.Event(); gate_1y.set()
    async with async_playwright() as p:
        browser = await p.chromium.launch(**({'executable_path': CHROME} if CHROME else {}), args=['--no-sandbox', '--disable-gpu'])

        # --- page 1: last-good paint, shared poll, hash defer/race, CAD ---
        ctx = await browser.new_context(viewport={'width': 900, 'height': 600})
        page = await ctx.new_page()
        await stub(page)
        old = int(time.time() * 1000) - 2 * 3600 * 1000
        await page.add_init_script(
            "localStorage.setItem('ps-self','1');"
            f"localStorage.setItem('ps-clock-lg', JSON.stringify({{usd:70000,chg:9.9,block:974000,blockTs:{old},fees:7,econ:3,mempool:41000,diff:{{progressPercent:42.0,difficultyChange:-1.0}},t:{old}}}));")
        gate_price.clear()
        await page.goto(BASE + 'clock/index.html', wait_until='domcontentloaded', timeout=60000)
        await page.wait_for_function("document.getElementById('price').textContent.includes('70,000')", timeout=15000)
        upd = await page.locator('#updated').text_content()
        ok('last-good hero paints before fresh poll, labelled', 'Last good' in upd and 'refreshing' in upd, upd)
        ok('expired (>10min) last-good change not restored', (await page.locator('#chg').text_content()).strip() == '',
           await page.locator('#chg').text_content())
        ok('last-good block/fees paint', '974,000' in (await page.locator('#height').text_content())
           and (await page.locator('#fees').text_content()).strip() == '7')
        ok('hashrate deferred below fold (no fetch yet)', counts.get('hash_1m', 0) == 0, counts)
        gate_price.set()
        await page.wait_for_function("document.getElementById('price').textContent.includes('80,000')", timeout=20000)
        await page.wait_for_timeout(1500)
        ok('one shared Worker fetch (Clock poll only, btcchart inline has none)',
           counts.get('worker') == 1, counts)
        ok('one CoinGecko fetch', counts.get('cg') == 1, counts)
        upd = await page.locator('#updated').text_content()
        ok('fresh poll clears stale label', upd.startswith('Updated'), upd)
        seed = await page.evaluate("window.__psLastBtcPrice && window.__psLastBtcPrice.usd")
        ok('shared price published for chart', seed == 80000, seed)
        # CAD sync preserved
        await page.click('.cur-toggle button[data-cur="CAD"]')
        await page.wait_for_timeout(800)
        hero = await page.locator('#price').text_content()
        rate = await page.evaluate("window.BC_CUR ? window.BC_CUR.rate : null")
        ok('CAD hero + chart rate sync (1.40)', 'C$112,000' in hero and rate and abs(rate - 1.4) < 0.005,
           (hero, rate))
        await page.click('.cur-toggle button[data-cur="USD"]')
        # hashrate loads when scrolled near
        await page.locator('.hash-card').scroll_into_view_if_needed()
        await page.wait_for_function("document.getElementById('hashNote').textContent.includes('30 points')", timeout=20000)
        ok('hashrate fetches once scrolled into view', counts.get('hash_1m', 0) >= 1, counts)
        # latest-range-wins: slow 1Y must not overwrite the 1M chosen after it
        gate_1y.clear()
        await page.click('#hashRg button[data-h="1y"]')
        await page.wait_for_timeout(400)
        await page.click('#hashRg button[data-h="1m"]')
        await page.wait_for_timeout(800)
        gate_1y.set()
        await page.wait_for_timeout(1200)
        note = await page.locator('#hashNote').text_content()
        ok('latest hash range wins (slow 1Y dropped)', '30 points' in note, note)
        await ctx.close()

        # --- page 2: stagger under a fake clock ---
        counts.clear()
        ctx = await browser.new_context(viewport={'width': 900, 'height': 600})
        page = await ctx.new_page()
        await stub(page)
        await page.add_init_script("localStorage.setItem('ps-self','1');")
        await page.clock.install()
        await page.goto(BASE + 'clock/index.html', wait_until='domcontentloaded', timeout=60000)
        await page.wait_for_function("document.getElementById('price').textContent.includes('80,000')", timeout=20000)
        base = dict(counts)
        await page.clock.fast_forward(61000)
        await page.wait_for_timeout(1200)
        ok('at +61s price polls again', counts.get('worker', 0) > base.get('worker', 0), (base, counts))
        ok('at +61s mempool does NOT poll (2min stagger)',
           counts.get('blocks') == base.get('blocks') and counts.get('fees') == base.get('fees'),
           (base, counts))
        await page.clock.fast_forward(61000)
        await page.wait_for_timeout(1200)
        ok('at +122s block/fees poll', counts.get('blocks', 0) > base.get('blocks', 0), (base, counts))
        ok('at +122s difficulty does NOT poll (5min stagger)', counts.get('diff') == base.get('diff'),
           (base, counts))
        await page.clock.fast_forward(190000)
        await page.wait_for_timeout(1500)
        ok('by +312s difficulty polls', counts.get('diff', 0) > base.get('diff', 0), (base, counts))
        await ctx.close()

        # --- page 3: in-flight guard under Refresh spam ---
        counts.clear(); conc['max'] = 0
        ctx = await browser.new_context(viewport={'width': 900, 'height': 600})
        page = await ctx.new_page()
        await stub(page)
        await page.add_init_script("localStorage.setItem('ps-self','1');")
        gate_price.clear()
        await page.goto(BASE + 'clock/index.html', wait_until='domcontentloaded', timeout=60000)
        await page.wait_for_timeout(800)
        await page.evaluate("for(var i=0;i<5;i++)document.getElementById('refreshBtn').click();")
        gate_price.set()
        await page.wait_for_function("document.getElementById('price').textContent.includes('80,000')", timeout=20000)
        await page.wait_for_timeout(2500)
        ok('refresh spam never overlaps cycles (max concurrent Worker = 1)', conc['max'] == 1, conc)
        ok('refresh spam collapses to initial + one queued rerun (Worker <= 2)',
           counts.get('worker', 0) <= 2, counts)
        await ctx.close()
        await browser.close()
    httpd.shutdown()
    print('PASS' if not fails else 'FAIL: ' + ', '.join(fails))
    raise SystemExit(1 if fails else 0)

if __name__ == '__main__':
    asyncio.run(main())
