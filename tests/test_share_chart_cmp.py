#!/usr/bin/env python3
import functools, http.server, socketserver, threading, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))

class Q(socketserver.TCPServer):
    allow_reuse_address = True

srv = Q(("127.0.0.1", 0), H)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
fails = 0
n = 0

def chk(name, ok, info=""):
    global fails, n
    n += 1
    if not ok:
        fails += 1
        print("FAIL", name, info)
    else:
        print("PASS", name)


def wait_state(pg, range_on, syms_on, bench_on, timeout=20000):
    pg.wait_for_function("""(want) => {
      const on = (sel, attr) => [...document.querySelectorAll(sel)]
        .filter(b => b.getAttribute('aria-pressed') === 'true')
        .map(b => b.getAttribute(attr)).sort().join(',');
      return on('#cmp-ranges button', 'data-cmp-range') === want[0]
        && on('#cmp-symbols button', 'data-cmp-symbol') === want[1]
        && on('#cmp-bench button', 'data-cmp-bench') === want[2];
    }""", arg=[range_on, syms_on, bench_on], timeout=timeout)

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1280, "height": 900})
    pg.goto(f"http://127.0.0.1:{port}/screener.html", wait_until="load")
    pg.wait_for_selector('.ps-share-chip[aria-label="Share the Desk comparison chart"]', timeout=15000)
    wait_state(pg, 'ytd', 'IBIT,MSTR', '')
    state = pg.evaluate("""() => ({
      rangeOn: [...document.querySelectorAll('#cmp-ranges button')].filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.dataset.cmpRange),
      rangeFalse: [...document.querySelectorAll('#cmp-ranges button')].filter(b => b.getAttribute('aria-pressed') === 'false').map(b => b.dataset.cmpRange),
      symsOn: [...document.querySelectorAll('#cmp-symbols button')].filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.dataset.cmpSymbol),
      benchOn: [...document.querySelectorAll('#cmp-bench button')].filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.dataset.cmpBench)
    })""")
    pg.click('.ps-share-chip[aria-label="Share the Desk comparison chart"]')
    pg.wait_for_function("""() => {
      const open = [...document.querySelectorAll('.ps-share-sheet')].find(s => !s.hidden);
      return !!open && open.querySelector('.ps-share-link').textContent.includes('share=cmp');
    }""", timeout=15000)
    link = pg.evaluate("""() => {
      const chip = document.querySelector('.ps-share-chip[aria-label="Share the Desk comparison chart"]');
      const sheets = [...document.querySelectorAll('.ps-share-sheet')];
      const open = sheets.find(s => !s.hidden);
      return open ? open.querySelector('.ps-share-link').textContent : '';
    }""")
    chk('default comparison range is ytd', state['rangeOn'] == ['ytd'], state)
    chk('aria-pressed=false ranges exist', len(state['rangeFalse']) >= 1, state)
    chk('comparison link omits inactive ranges', 'r=1M' not in link and 'r=3M' not in link and 'r=6M' not in link, link)
    chk('comparison link does not serialize every symbol', 'TSLA' not in link and 'NVDA' not in link, link)
    chk('comparison link does not serialize inactive benches', 'bench=' not in link, link)
    pg.goto("about:blank")
    pg.goto(f"http://127.0.0.1:{port}/screener.html#share=cmp&r=1M&sym=TSLA", wait_until="load")
    wait_state(pg, '1M', 'TSLA', '')
    restored = pg.evaluate("""() => ({
      rangeOn: [...document.querySelectorAll('#cmp-ranges button')].filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.dataset.cmpRange),
      symsOn: [...document.querySelectorAll('#cmp-symbols button')].filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.dataset.cmpSymbol)
    })""")
    chk('shared comparison link restores 1M', restored['rangeOn'] == ['1M'], restored)
    chk('shared comparison link restores TSLA only', restored['symsOn'] == ['TSLA'], restored)

    pg.goto("about:blank")
    pg.goto(f"http://127.0.0.1:{port}/screener.html#share=cmp&r=3M&sym=TSLA,NVDA&bench=SPY", wait_until="load")
    wait_state(pg, '3M', 'NVDA,TSLA', 'SPY')
    bench = pg.evaluate("""() => ({
      rangeOn: [...document.querySelectorAll('#cmp-ranges button')].filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.dataset.cmpRange),
      symsOn: [...document.querySelectorAll('#cmp-symbols button')].filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.dataset.cmpSymbol).sort(),
      benchOn: [...document.querySelectorAll('#cmp-bench button')].filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.dataset.cmpBench)
    })""")
    chk('shared comparison link restores 3M', bench['rangeOn'] == ['3M'], bench)
    chk('shared comparison link restores TSLA and NVDA', bench['symsOn'] == ['NVDA', 'TSLA'], bench)
    chk('shared comparison link restores bench SPY', bench['benchOn'] == ['SPY'], bench)
    pg.evaluate("() => localStorage.clear()")
    pg.goto("about:blank")
    pg.goto(f"http://127.0.0.1:{port}/screener.html#share=cmp", wait_until="load")
    wait_state(pg, 'ytd', 'IBIT,MSTR', '')
    # defaults already match before restore runs; also wait for the
    # comparison note so the restore pass has had its chance to click
    pg.wait_for_function("""() => (document.getElementById('cmp-note') || {}).textContent.includes('closes through')
      || (document.getElementById('cmp-summary') || {}).textContent.includes('closes through')""", timeout=20000)
    wait_state(pg, 'ytd', 'IBIT,MSTR', '')
    default_shared = pg.evaluate("""() => ({
      rangeOn: [...document.querySelectorAll('#cmp-ranges button')].filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.dataset.cmpRange),
      symsOn: [...document.querySelectorAll('#cmp-symbols button')].filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.dataset.cmpSymbol).sort(),
      benchOn: [...document.querySelectorAll('#cmp-bench button')].filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.dataset.cmpBench)
    })""")
    chk('default #share=cmp keeps ytd', default_shared['rangeOn'] == ['ytd'], default_shared)
    chk('default #share=cmp keeps MSTR and IBIT', default_shared['symsOn'] == ['IBIT', 'MSTR'], default_shared)
    chk('default #share=cmp keeps no benchmark', default_shared['benchOn'] == [], default_shared)

    pg.evaluate("() => localStorage.clear()")
    pg.goto("about:blank")
    pg.goto(f"http://127.0.0.1:{port}/screener.html#share=cmp&r=3M&sym=TSLA,NVDA&bench=SPY", wait_until="load")
    pg.wait_for_function("""() => {
      const on = (sel, attr) => [...document.querySelectorAll(sel)].filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.getAttribute(attr)).sort().join(',');
      return on('#cmp-ranges button', 'data-cmp-range') === '3M'
        && on('#cmp-symbols button', 'data-cmp-symbol') === 'NVDA,TSLA'
        && on('#cmp-bench button', 'data-cmp-bench') === 'SPY';
    }""", timeout=15000)
    pg.evaluate("() => { window.__psSamePage = 1; }")
    # cmp chip + Desk indicator chip attach async; count only once both exist
    pg.wait_for_function("() => document.querySelectorAll('.ps-share-chip').length >= 2", timeout=20000)
    chips_before = pg.evaluate("() => document.querySelectorAll('.ps-share-chip').length")
    pg.evaluate("() => { location.hash = '#share=cmp&r=1M&sym=MSTR&bench=BTC'; }")
    try:
        pg.wait_for_function("""() => {
          const on = (sel, attr) => [...document.querySelectorAll(sel)].filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.getAttribute(attr)).sort().join(',');
          return on('#cmp-ranges button', 'data-cmp-range') === '1M'
            && on('#cmp-symbols button', 'data-cmp-symbol') === 'MSTR'
            && on('#cmp-bench button', 'data-cmp-bench') === 'BTC';
        }""", timeout=8000)
        hash_ok = True
    except Exception:
        hash_ok = False
    hashed = pg.evaluate("""() => ({
      samePage: window.__psSamePage === 1,
      chips: document.querySelectorAll('.ps-share-chip').length,
      rangeOn: [...document.querySelectorAll('#cmp-ranges button')].filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.dataset.cmpRange),
      symsOn: [...document.querySelectorAll('#cmp-symbols button')].filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.dataset.cmpSymbol),
      benchOn: [...document.querySelectorAll('#cmp-bench button')].filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.dataset.cmpBench)
    })""")
    chk('same-page hashchange keeps the document', hashed['samePage'], hashed)
    chk('same-page hashchange restores 1M', hash_ok and hashed['rangeOn'] == ['1M'], hashed)
    chk('same-page hashchange restores MSTR only', hashed['symsOn'] == ['MSTR'], hashed)
    chk('same-page hashchange restores bench BTC', hashed['benchOn'] == ['BTC'], hashed)
    chk('same-page hashchange does not duplicate share chips', hashed['chips'] == chips_before, {'before': chips_before, 'after': hashed['chips']})

    pg.wait_for_function("""() => (document.getElementById('cmp-note') || {}).textContent.includes('closes through')
      || (document.getElementById('cmp-summary') || {}).textContent.includes('closes through')""", timeout=20000)
    labels = pg.evaluate("""() => ({
      aria: document.getElementById('screener-chart').getAttribute('aria-label') || '',
      note: (document.getElementById('cmp-note') || {}).textContent || '',
      summary: (document.getElementById('cmp-summary') || {}).textContent || ''
    })""")
    through = ''
    marker = 'closes through '
    src = labels['note'] if marker in labels['note'] else labels['summary']
    if marker in src:
        through = src.split(marker, 1)[1].rstrip('.')
    chk('comparison canvas aria-label uses closes through', bool(through) and labels['aria'] == 'Rebased performance comparison, ' + through, labels)
    b.close()
srv.shutdown()
print(('FAIL' if fails else 'PASS') + f' share_chart_cmp {n-fails}/{n}')
sys.exit(1 if fails else 0)
