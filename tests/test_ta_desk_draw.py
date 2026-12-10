#!/usr/bin/env python3
"""Desk TA Stage 2 review (Site Launch, PR #63): headless modal drawing test.

Opens the screener modal for every tile with TA data, turns on Trendlines,
and asserts each sloped line draws at least 2 points inside the canvas and
its end label lands where the fixture says it should. TSLA's ends must land
near $300.66 / $374.51 (Site Launch's throwaway-copy values). SPCX has no
TA data, so it must show the "no TA data yet" note instead of lines. The
Pattern hints button must toggle on and its note must appear (Stage 2
restored it after the High/low and Drawdown buttons were removed).

Serves this checkout on localhost (self-contained, live assets/data). It
must NOT run from the run_all.sh stage: the frozen 2026-11-27 snapshot has
no ta-lines-desk.json and no backfilled weekly files, so the lines would
never load there. Register it as a `run` suite in tests/run_all.sh.

Usage: python3 tests/test_ta_desk_draw.py
Exit 1 on any failure.
"""
import http.server, json, os, socketserver, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = json.load(open(os.path.join(ROOT, 'assets/data/ta-lines-desk.json')))

# Page symbol -> fixture key (CADUSD is the TA-lines key for USDCAD).
STOCKS = ['TSLA', 'PLTR', 'MSTR', 'IBIT', 'MU', 'META', 'BRK.B', 'AAPL',
          'AMZN', 'MSFT', 'NFLX', 'SPOT', 'XYZ', 'GOOGL', 'NVDA']
INDICATORS = ['WTI', 'GOLD', 'US10Y', 'VIX', 'DIA', 'QQQ', 'USDCAD', 'DXY']
PAGE_TO_FIX = {s: ('CADUSD' if s == 'USDCAD' else s) for s in STOCKS + INDICATORS}
# TSLA end labels from Site Launch's throwaway copy (review of PR #63).
TSLA_ENDS = {'support': 300.66, 'resistance': 374.51}

def pattern_at(ws, i):
    """Python replica of enhPattern() in screener-indicator-chart.js."""
    cur, prev = ws[i], ws[i - 1]
    if (cur['close'] > cur['open'] and cur['close'] > prev['close']
            and cur['close'] > prev['open'] and cur['open'] < prev['close']):
        return 'Bullish engulfing'
    if (cur['close'] < cur['open'] and cur['close'] < prev['close']
            and cur['close'] < prev['open'] and cur['open'] > prev['close']):
        return 'Bearish engulfing'
    if (cur['close'] > cur['open']
            and (min(cur['open'], cur['close']) - cur['low'])
            > 2 * abs(cur['close'] - cur['open'])):
        return 'Hammer'
    if abs(cur['close'] - cur['open']) < 0.0001:
        return 'Doji'
    return None

fails = []
ends_report = {}

def ok(name, cond, detail=''):
    if cond:
        print('ok', name)
    else:
        print('FAIL', name, detail)
        fails.append(name)

class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)
    def log_message(self, *a):
        pass

httpd = socketserver.TCPServer(('127.0.0.1', 0), Handler)
port = httpd.server_address[1]
threading.Thread(target=httpd.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}'

def expected_end(entry, line, drawn_weeks, hook_weeks):
    """Fixture end value at the last drawn week, accounting for the
    weekOffset shift (fixture indexes the full series, the modal the
    sliced year) and for a possible live Monday week appended by the
    desk-live fetch. drawn_weeks is the hook's drawnWeeks."""
    offset = entry['weeks'] - hook_weeks
    anchor_i, anchor_v = line['anchor']
    last_i = drawn_weeks - 1
    return anchor_v + line['slope'] * (last_i - (anchor_i - offset))

def poll_drawn(page, timeout_ms=20000):
    drawn = None
    for _ in range(timeout_ms // 500):
        drawn = page.evaluate(
            "() => window.IndicatorChart && window.IndicatorChart._ta "
            "&& window.IndicatorChart._ta.drawn()")
        if drawn:
            return drawn
        page.wait_for_timeout(500)
    return None

def check_symbol(page, sym, sel):
    page.goto(BASE + '/screener.html')
    page.wait_for_selector(sel, timeout=20000)
    page.click(sel)
    page.wait_for_selector('#ind-modal.open', timeout=10000)
    page.click('button[data-enh="ta"]')
    drawn = poll_drawn(page)
    ok(f'{sym} drawn', drawn is not None, 'hook stayed null')
    if not drawn:
        return
    entry = FIX[PAGE_TO_FIX[sym]]
    ok(f'{sym} weeks', drawn['weeks'] > 0, str(drawn))
    fx_lines = entry['sloped']
    ok(f'{sym} sloped count', len(drawn['sloped']) == len(fx_lines),
       f"drawn {len(drawn['sloped'])} vs fixture {len(fx_lines)}")
    for line, dl in zip(fx_lines, drawn['sloped']):
        inside = sum(1 for (x, y) in dl['points']
                     if 0 <= x <= drawn['cssW'] and 0 <= y <= drawn['cssH'])
        ok(f"{sym} {line['type']} >=2 pts in canvas",
           inside >= 2, f'{inside} of {len(dl["points"])} inside')
        exp = expected_end(entry, line, drawn['drawnWeeks'], drawn['weeks'])
        ok(f"{sym} {line['type']} end value",
           dl['endValue'] is not None and abs(dl['endValue'] - exp) <= 0.50,
           f"drawn {dl['endValue']} vs expected {exp:.2f}")
        if sym in ('TSLA', 'GOLD', 'PLTR'):
            ends_report.setdefault(sym, []).append((line['type'], round(dl['endValue'], 2)))
    # Right-edge labels (levels, sloped ends, MA, baseline) must be
    # >= 16px apart — Site Launch saw them overlap at 1440px and 820px.
    ys = sorted(drawn.get('labelYs') or [])
    ok(f'{sym} labels spaced',
       all(b - a >= 16 for a, b in zip(ys, ys[1:])),
       f'ys={ys}')
    if sym == 'TSLA':
        for t, want in TSLA_ENDS.items():
            got = [v for (tt, v) in ends_report['TSLA'] if tt == t]
            ok(f'TSLA {t} end near ${want}',
               got and abs(got[0] - want) <= 2.0, f'got {got}')

def main():
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={'width': 1440, 'height': 900})
        # Abort off-host requests (worker / live feeds) — the modal only
        # needs local files, and the desk-live fetch fails silently.
        pg.route('**/*', lambda r: r.abort()
                 if not r.request.url.startswith(BASE) else r.continue_())
        for sym in STOCKS:
            check_symbol(pg, sym, f'#screener-body .card[data-symbol="{sym}"]')
        for sym in INDICATORS:
            check_symbol(pg, sym, f'#indicators-body .tile[data-symbol="{sym}"]')
        # 820px viewport (Site Launch saw right-edge labels overlap
        # there too): TSLA labels must still be >= 16px apart.
        pg820 = b.new_page(viewport={'width': 820, 'height': 900})
        pg820.route('**/*', lambda r: r.abort()
                    if not r.request.url.startswith(BASE) else r.continue_())
        pg820.goto(BASE + '/screener.html')
        pg820.wait_for_selector('#screener-body .card[data-symbol="TSLA"]', timeout=20000)
        pg820.click('#screener-body .card[data-symbol="TSLA"]')
        pg820.wait_for_selector('#ind-modal.open', timeout=10000)
        pg820.click('button[data-enh="ta"]')
        d820 = poll_drawn(pg820)
        ok('TSLA 820px drawn', d820 is not None)
        if d820:
            ys = sorted(d820.get('labelYs') or [])
            ok('TSLA 820px labels spaced',
               all(b - a >= 16 for a, b in zip(ys, ys[1:])), f'ys={ys}')
        # Pattern hints button: toggles on and its note appears (TSLA).
        pg.goto(BASE + '/screener.html')
        pg.wait_for_selector('#screener-body .card[data-symbol="TSLA"]', timeout=20000)
        pg.click('#screener-body .card[data-symbol="TSLA"]')
        pg.wait_for_selector('#ind-modal.open', timeout=10000)
        pg.click('button[data-enh="patterns"]')
        pg.wait_for_timeout(500)
        ok('patterns button toggles',
           pg.get_attribute('button[data-enh="patterns"]', 'aria-pressed') == 'true')
        note = pg.inner_text('#ind-enh-note')
        ok('patterns note', 'pattern hint' in note.lower(), note[:160])
        # Tooltip: tap the first pattern candle and the pill must show
        # "Pattern hint: ..." (a shape, not a prediction).
        ws26 = [w for w in json.load(open(os.path.join(
            ROOT, 'assets/data/stock-weekly-TSLA.json')))['weeks']
                if w['sunday'].startswith('2026')]
        pidx = next((i for i in range(1, len(ws26)) if pattern_at(ws26, i)), None)
        ok('patterns candle found', pidx is not None)
        if pidx is not None:
            plot = pg.evaluate("() => { const c = document.querySelector('#ind-canvas'); return c._plot; }")
            box = pg.locator('#ind-canvas').bounding_box()
            pg.mouse.click(box['x'] + plot['padL'] + plot['slot'] * pidx + plot['slot'] / 2,
                           box['y'] + 180)
            pg.wait_for_timeout(800)
            pill = pg.inner_text('#ind-pill')
            ok('patterns tooltip', 'Pattern hint:' in pill, pill[:200])
        # SPCX: no TA data, so Trendlines on must show the note and draw
        # no lines (hook stays null).
        pg.goto(BASE + '/screener.html')
        pg.wait_for_selector('#screener-body .card[data-symbol="SPCX"]', timeout=20000)
        pg.click('#screener-body .card[data-symbol="SPCX"]')
        pg.wait_for_selector('#ind-modal.open', timeout=10000)
        pg.click('button[data-enh="ta"]')
        pg.wait_for_timeout(2500)
        drawn = pg.evaluate(
            "() => window.IndicatorChart && window.IndicatorChart._ta "
            "&& window.IndicatorChart._ta.drawn()")
        ok('SPCX no lines', drawn is None, str(drawn)[:200])
        note = pg.inner_text('#ind-enh-note')
        ok('SPCX no-TA note', 'no TA data' in note, note[:160])
        b.close()
    print('END VALUES (rendered):', json.dumps(ends_report))
    if fails:
        print(f'{len(fails)} FAILURES: {fails}')
        raise SystemExit(1)
    print(f'PASS: {len(STOCKS) + len(INDICATORS)} tiles with TA data + SPCX note + patterns button')

if __name__ == '__main__':
    main()
