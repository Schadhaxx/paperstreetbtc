#!/usr/bin/env python3
"""Desk TA Stage 2 review (Site Launch, PR #63) + ranges/line job (Dec 10,
2026): headless modal drawing test.

Opens the screener modal for every tile with TA data, turns on Trendlines,
and asserts each sloped line draws at least 2 points inside the canvas and
its end label lands where the fixture says it should (expected ends are
derived from the fixture and the shipped weekly file, so a weekly refresh
does not break the test; rendered TSLA/PLTR/GOLD ends are printed). The
default view is YTD = the weeks whose Sunday falls in the last week's
Sunday year (Sunil, 15 Dec 2026), derived from the shipped file, so
there is no year-rollover skip. SPCX has no TA data, so it must show
the "no TA data yet" note instead of lines. The Pattern hints button
must toggle on and its note must appear (Stage 2 restored it after the
High/low and Drawdown buttons were removed).

Ranges + line (Dec 10, 2026; YTD default Dec 16): the Range control
(YTD / 6M / 1Y / 2Y / All)
re-slices the shipped file, so the same end-value checks run at All
(full file), 2Y (104) and 6M (26) with the offset recomputed per range.
The Line/Candles type switch draws a polyline through weekly closes
in Line mode (test hook: linePoints) and candles in Candles mode.
The Zoom toggle (last 12 weeks) was removed — the Range control covers
time periods now — so the test asserts the Zoom button is gone.

Post-live review fixes (Grok Bot, Dec 10, 2026): the same-symbol
reopen re-slices to YTD, MA buttons re-enable after a symbol switch,
Bollinger (weekly + daily) is rebuilt per range with bands from the
first shown week, the candle pill hides on a range change, Line mode
renames the title/labels and disables Pattern hints, SPCX disables
ranges longer than its file, and the Type/Range groups stay on one
row at 390px.

Desk pill RSI (Dec 10, 2026): a toggle labelled "RSI (14)", off by
default, shows a strip below the main chart with 30/70 bands and the
legend "RSI (14) · weekly". Wilder's RSI(14) is computed in the
browser from weekly closes over the FULL shipped series (like the
MA), not just the shown window — the test checks the strip starts at
the first shown week at 6M and the last value matches an
independent Python calculation at YTD/6M/All and on SPCX.

Desk pill charts (16 Dec 2026): YTD is the default range (button
first, pressed, week count from the file), 1Y still shows 52, the
Bollinger Weekly/Daily switch sits immediately after the Bollinger
pill in the DOM, and moving-average periods toggle independently
(20+50+200 at once, then 50 off leaves 20+200, zero selected says so).

MA integration (13 Dec 2026): Moving averages on the FULL shipped
series — SMA 50/200 last values match an independent Python recompute
from the weekly file at YTD/6M/All (Dec 10 reference: TSLA SMA200
$300.94, SMA50 $386.13; values move with the file, so the test
recomputes dynamically), EMA 50 matches its twin, buttons enable by
file length (TSLA both, SPCX neither, IBIT 50 only), switching to
GOLD/USDCAD re-syncs, and live redraws do not reapply/reset the
chosen type/period (maWeeksSynced).

Serves this checkout on localhost (self-contained, live assets/data), not
the run_all.sh frozen stage (the 2026-11-27 snapshot has no
ta-lines-desk.json and no backfilled weekly files). It is registered as a
`run` suite (ta_desk_draw) in tests/run_all.sh.

Usage: python3 tests/test_ta_desk_draw.py
Exit 1 on any failure.
"""
import http.server, json, os, socketserver, threading
from datetime import date, timedelta
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = json.load(open(os.path.join(ROOT, 'assets/data/ta-lines-desk.json')))

# Page symbol -> fixture key (CADUSD is the TA-lines key for USDCAD).
STOCKS = ['TSLA', 'PLTR', 'MSTR', 'IBIT', 'MU', 'META', 'BRK.B', 'AAPL',
          'AMZN', 'MSFT', 'NFLX', 'SPOT', 'XYZ', 'GOOGL', 'NVDA']
INDICATORS = ['WTI', 'GOLD', 'US10Y', 'VIX', 'DIA', 'QQQ', 'USDCAD', 'DXY']
PAGE_TO_FIX = {s: ('CADUSD' if s == 'USDCAD' else s) for s in STOCKS + INDICATORS}

def weekly_file(sym):
    """Shipped weekly file for a page symbol (same names as CONFIGS)."""
    if sym in INDICATORS:
        return os.path.join(ROOT, 'assets/data', sym.lower() + '-weekly.json')
    return os.path.join(ROOT, 'assets/data', f'stock-weekly-{sym}.json')

def range_split(sym, n):
    """(full week count, shown week count) of the shipped weekly file
    for a Range — the Python twin of sliceRange: for a numeric n the
    shown window is the last n weeks, capped at the file length;
    for 'ytd' it is the weeks whose Sunday falls in the last week's
    Sunday year."""
    ws = json.load(open(weekly_file(sym)))['weeks']
    if n == 'ytd':
        y = ws[-1]['sunday'][:4]
        return len(ws), sum(1 for w in ws if w['sunday'][:4] == y)
    return len(ws), min(n, len(ws))

def ytd_n(sym):
    return range_split(sym, 'ytd')[1]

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

# Port (Desk review, 17 Dec 2026): honour $PORT within 8781-8784
# when set (run_all exports it; this suite runs before its server).
# Standalone with no PORT: random free port, as before.
_env_port = os.environ.get('PORT')
if _env_port and int(_env_port) not in (8781, 8782, 8783, 8784):
    raise SystemExit(f'REFUSING: PORT={_env_port} is outside 8781-8784')
httpd = socketserver.TCPServer(('127.0.0.1', int(_env_port) if _env_port else 0), Handler)
port = httpd.server_address[1]
threading.Thread(target=httpd.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}'

def expected_end(line, drawn_weeks, offset):
    """Fixture end value at the last drawn week. Anchors index the full
    shipped weekly series; the modal draws only the selected range, so
    shift by offset = len(weekly file) - shown weeks (the modal's
    weekOffset). drawn_weeks is the hook's drawnWeeks (it includes a
    possible live Monday week appended by the desk-live fetch)."""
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

def view_state(page):
    return page.evaluate(
        "() => window.IndicatorChart && window.IndicatorChart._view "
        "&& window.IndicatorChart._view.view()")

def poll_view(page, want_weeks, timeout_ms=10000):
    for _ in range(timeout_ms // 250):
        v = view_state(page)
        if v and v['weeks'] == want_weeks:
            return v
        page.wait_for_timeout(250)
    return view_state(page)

def wait_plot(page, timeout_ms=10000):
    """Wait until the canvas has a _plot (draw ran). resetModalVisuals
    deletes _plot on every open, so reading it right after
    #ind-modal.open appears races the draw and throws TypeError
    (the check_fix_items flake, ~2 runs in 3)."""
    for _ in range(timeout_ms // 250):
        p = page.evaluate("() => { const c = document.querySelector('#ind-canvas'); return c._plot || null; }")
        if p:
            return p
        page.wait_for_timeout(250)
    return None

def check_ends(page, sym, offset, tag):
    """Sloped-line end values at the current range (TA must be on)."""
    drawn = poll_drawn(page)
    ok(f'{sym} {tag} drawn', drawn is not None, 'hook stayed null')
    if not drawn:
        return
    entry = FIX[PAGE_TO_FIX[sym]]
    fx_lines = entry['sloped']
    ok(f'{sym} {tag} sloped count', len(drawn['sloped']) == len(fx_lines),
       f"drawn {len(drawn['sloped'])} vs fixture {len(fx_lines)}")
    for line, dl in zip(fx_lines, drawn['sloped']):
        inside = sum(1 for (x, y) in dl['points']
                     if 0 <= x <= drawn['cssW'] and 0 <= y <= drawn['cssH'])
        ok(f"{sym} {tag} {line['type']} >=2 pts in canvas",
           inside >= 2, f'{inside} of {len(dl["points"])} inside')
        exp = expected_end(line, drawn['drawnWeeks'], offset)
        ok(f"{sym} {tag} {line['type']} end value",
           dl['endValue'] is not None and abs(dl['endValue'] - exp) <= 0.50,
           f"drawn {dl['endValue']} vs expected {exp:.2f}")
        if sym in ('TSLA', 'GOLD', 'PLTR') and dl['endValue'] is not None:
            ends_report.setdefault(sym + ' ' + tag, []).append(
                (line['type'], round(dl['endValue'], 2)))
    ys = sorted(drawn.get('labelYs') or [])
    ok(f'{sym} {tag} labels spaced',
       all(b - a >= 16 for a, b in zip(ys, ys[1:])),
       f'ys={ys}')
    return drawn

def check_symbol(page, sym, sel):
    page.goto(BASE + '/screener.html')
    page.wait_for_selector(sel, timeout=20000)
    page.click(sel)
    page.wait_for_selector('#ind-modal.open', timeout=10000)
    page.click('button[data-enh="ta"]')
    full_n, shown_n = range_split(sym, 'ytd')
    drawn = poll_drawn(page)
    ok(f'{sym} drawn', drawn is not None, 'hook stayed null')
    if not drawn:
        return
    entry = FIX[PAGE_TO_FIX[sym]]
    offset = full_n - shown_n
    ok(f'{sym} weeks', drawn['weeks'] == shown_n,
       f"hook weeks {drawn['weeks']} vs YTD weeks {shown_n}")
    check_ends(page, sym, offset, 'YTD')

def check_ranges_and_type(page, sym, sel):
    """Range + Line/Candles coverage on one tile (TA must be on)."""
    page.goto(BASE + '/screener.html')
    page.wait_for_selector(sel, timeout=20000)
    page.click(sel)
    page.wait_for_selector('#ind-modal.open', timeout=10000)
    page.click('button[data-enh="ta"]')
    full_n, _ = range_split(sym, 9999)
    _, shown_ytd = range_split(sym, 'ytd')
    v = poll_view(page, shown_ytd)
    ok(f'{sym} default Candles+YTD',
       v and v['type'] == 'candles' and v['range'] == 'ytd'
       and v['weeks'] == shown_ytd,
       str(v))
    ok(f'{sym} YTD pressed by default',
       page.get_attribute('button[data-range="ytd"]', 'aria-pressed') == 'true')
    ok(f'{sym} default linePoints null',
       v and v['linePoints'] is None, str(v))
    # All: every week in the file, offset 0.
    page.click('button[data-range="9999"]')
    v = poll_view(page, full_n)
    ok(f'{sym} All weeks', v and v['weeks'] == full_n, str(v))
    ok(f'{sym} All offset 0', v and v['weekOffset'] == 0, str(v))
    check_ends(page, sym, 0, 'All')
    # 2Y: 104 weeks.
    _, shown_2y = range_split(sym, 104)
    page.click('button[data-range="104"]')
    v = poll_view(page, shown_2y)
    ok(f'{sym} 2Y weeks', v and v['weeks'] == shown_2y, str(v))
    check_ends(page, sym, full_n - shown_2y, '2Y')
    # 6M: 26 weeks.
    _, shown_6m = range_split(sym, 26)
    page.click('button[data-range="26"]')
    v = poll_view(page, shown_6m)
    ok(f'{sym} 6M weeks', v and v['weeks'] == shown_6m, str(v))
    check_ends(page, sym, full_n - shown_6m, '6M')
    # Back to 1Y, then Line mode: a polyline through the closes, TA
    # ends unchanged, pattern dots hidden (note stays out of the way).
    _, shown_1y = range_split(sym, 52)
    page.click('button[data-range="52"]')
    v = poll_view(page, shown_1y)
    ok(f'{sym} back to 1Y', v and v['weeks'] == shown_1y, str(v))
    page.click('button[data-charttype="line"]')
    page.wait_for_timeout(500)
    v = view_state(page)
    ok(f'{sym} Line type', v and v['type'] == 'line', str(v))
    ok(f'{sym} Line points', v and v['linePoints'] is not None
       and len(v['linePoints']) in (shown_1y, shown_1y + 1),
       f"points {len(v['linePoints']) if v and v['linePoints'] else None} vs weeks {shown_1y}")
    if v and v['linePoints']:
        vw = view_state(page)
        ok(f'{sym} Line points in canvas',
           all(0 <= x <= 1440 and 0 <= y <= 900 for (x, y) in v['linePoints']),
           'a line point fell outside the canvas')
    check_ends(page, sym, full_n - shown_1y, '1Y Line')
    # Back to Candles: the line hook clears.
    page.click('button[data-charttype="candles"]')
    page.wait_for_timeout(500)
    v = view_state(page)
    ok(f'{sym} back to Candles', v and v['type'] == 'candles'
       and v['linePoints'] is None, str(v))

def check_fix_items(pg, b):
    """Post-live review fixes (Grok Bot, Dec 10): same-symbol reopen,
    MA buttons after a symbol switch, Bollinger after a range change,
    pill after a range change, Line-mode labels, SPCX ranges, 390px
    Type/Range groups, PLTR All label spacing. Follow-up (Grok Bot
    PR #65 review): calendar-month ticks with every January labelled
    at 390px on 2Y/All, disabled button styles, SPCX All pressed,
    GOLD modal label uses the range, and the _plot wait (flake fix)."""
    # 1. Same-symbol reopen: TSLA, pick All, close, reopen -> YTD.
    pg.goto(BASE + '/screener.html')
    pg.wait_for_selector('#screener-body .card[data-symbol="TSLA"]', timeout=20000)
    pg.click('#screener-body .card[data-symbol="TSLA"]')
    pg.wait_for_selector('#ind-modal.open', timeout=10000)
    pg.click('button[data-range="9999"]')
    tsla_n = range_split('TSLA', 9999)[0]
    v = poll_view(pg, tsla_n)
    ok('reopen All weeks', v and v['weeks'] == tsla_n, str(v))
    pg.click('#ind-close')
    pg.wait_for_timeout(300)
    pg.click('#screener-body .card[data-symbol="TSLA"]')
    pg.wait_for_selector('#ind-modal.open', timeout=10000)
    v = poll_view(pg, ytd_n('TSLA'))
    ok('reopen back to YTD', v and v['weeks'] == ytd_n('TSLA') and v['range'] == 'ytd', str(v))
    ok('reopen YTD pressed',
       pg.get_attribute('button[data-range="ytd"]', 'aria-pressed') == 'true')
    title = pg.inner_text('#ind-title')
    ok('YTD title says YTD', 'YTD' in title, title)
    # Clicking 1Y still shows exactly 52 weeks.
    pg.click('button[data-range="52"]')
    v = poll_view(pg, 52)
    ok('click 1Y still 52', v and v['weeks'] == 52 and v['range'] == 52, str(v))
    ok('1Y title says 1Y', '1Y' in pg.inner_text('#ind-title')
       and '2026' not in pg.inner_text('#ind-title'), pg.inner_text('#ind-title'))
    pg.click('button[data-range="ytd"]')
    poll_view(pg, ytd_n('TSLA'))
    # 3. MA buttons after switching symbols with MAs on: TSLA -> PLTR
    # -> GOLD. The 200-week button must be enabled once the new file
    # loads (both files hold the same week count, so the old code never
    # re-synced and left the "this chart has 0" disabled state).
    pg.click('button[data-enh="ma"]')
    pg.wait_for_timeout(500)
    ok('MA 200 enabled TSLA', pg.is_enabled('button[data-maperiod="200"]'))
    for sym, sel in (('PLTR', '#screener-body .card[data-symbol="PLTR"]'),
                     ('GOLD', '#indicators-body .tile[data-symbol="GOLD"]')):
        pg.click('#ind-close')
        pg.wait_for_timeout(300)
        pg.click(sel)
        pg.wait_for_selector('#ind-modal.open', timeout=10000)
        v = poll_view(pg, ytd_n(sym))
        ok(f'{sym} switched weeks', v and v['weeks'] == ytd_n(sym), str(v))
        enabled = False
        for _ in range(20):
            if pg.is_enabled('button[data-maperiod="200"]'):
                enabled = True
                break
            pg.wait_for_timeout(250)
        ok(f'MA 200 enabled {sym}', enabled)
        t = pg.get_attribute('button[data-maperiod="200"]', 'title')
        ok(f'MA 200 no stale title {sym}',
           t is None or 'this chart has 0' not in t, str(t))
    # 5 (follow-up). GOLD modal aria-label uses the range label like
    # the title ("Indicator YTD weekly ..."), not the calendar year.
    lab = pg.get_attribute('#ind-modal', 'aria-label') or ''
    ok('GOLD modal label uses range',
       'YTD' in lab and '2026' not in lab, lab)
    # 2. Bollinger after a range change (GOLD still open, MAs on):
    # weekly bands must start at the first shown week at any range,
    # and the daily bands must be rebuilt to the new window length.
    pg.click('button[data-enh="boll"]')
    pg.wait_for_timeout(500)
    # Weekly/Daily switch immediately after the Bollinger pill.
    ok('Bollinger mode right after Bollinger pill',
       pg.evaluate("() => { const b = document.querySelector('button[data-enh=\"boll\"]');"
                   " return !!(b && b.nextElementSibling && b.nextElementSibling.id === 'ind-boll-mode'); }"))
    ok('Bollinger mode visible', pg.is_visible('#ind-boll-mode'))
    v = view_state(pg)
    ok('Bollinger YTD len', v and v['bollLen'] == ytd_n('GOLD'), str(v))
    ok('Bollinger YTD first', v and v['bollFirst'] == 0, str(v))
    pg.click('button[data-range="26"]')
    pg.wait_for_timeout(500)
    v = view_state(pg)
    ok('Bollinger 6M len', v and v['bollLen'] == 26, str(v))
    ok('Bollinger 6M first', v and v['bollFirst'] == 0, str(v))
    pg.click('button[data-bollmode="daily"]')
    for _ in range(40):
        if 'daily' in pg.inner_text('#ind-enh-note').lower():
            break
        pg.wait_for_timeout(250)
    ok('daily Bollinger note', 'daily' in pg.inner_text('#ind-enh-note').lower(),
       pg.inner_text('#ind-enh-note')[:160])
    pg.click('button[data-range="52"]')
    pg.wait_for_timeout(500)
    v = view_state(pg)
    ok('daily Bollinger 1Y len', v and v['bollLen'] == 52, str(v))
    ok('daily Bollinger note kept',
       'daily' in pg.inner_text('#ind-enh-note').lower(),
       pg.inner_text('#ind-enh-note')[:160])
    # 5. Pill after a range change: tap a candle, switch range, the
    # pill must go with the old window.
    pg.goto(BASE + '/screener.html')
    pg.wait_for_selector('#screener-body .card[data-symbol="TSLA"]', timeout=20000)
    pg.click('#screener-body .card[data-symbol="TSLA"]')
    pg.wait_for_selector('#ind-modal.open', timeout=10000)
    plot = wait_plot(pg)
    box = pg.locator('#ind-canvas').bounding_box()
    pg.mouse.click(box['x'] + plot['padL'] + plot['slot'] * 5 + plot['slot'] / 2,
                   box['y'] + 180)
    pg.wait_for_timeout(800)
    ok('pill shown', pg.is_visible('#ind-pill'))
    pg.click('button[data-range="26"]')
    pg.wait_for_timeout(500)
    ok('pill hidden after range change', not pg.is_visible('#ind-pill'))
    # 6. Line-mode labels: title + aria-labels say "line", Pattern
    # hints is disabled; back to Candles restores both.
    pg.click('button[data-charttype="line"]')
    pg.wait_for_timeout(500)
    title = pg.inner_text('#ind-title')
    ok('Line title', 'line' in title.lower() and 'candles' not in title.lower(), title)
    ok('Line modal label',
       'line' in (pg.get_attribute('#ind-modal', 'aria-label') or '').lower(),
       pg.get_attribute('#ind-modal', 'aria-label'))
    ok('Line canvas label',
       'line' in (pg.get_attribute('#ind-canvas', 'aria-label') or '').lower(),
       pg.get_attribute('#ind-canvas', 'aria-label'))
    ok('Patterns disabled in Line',
       not pg.is_enabled('button[data-enh="patterns"]'))
    op = pg.evaluate("() => getComputedStyle(document.querySelector('button[data-enh=\"patterns\"]')).opacity")
    ok('Patterns disabled style in Line', op == '0.4', str(op))
    pg.click('button[data-charttype="candles"]')
    pg.wait_for_timeout(500)
    title = pg.inner_text('#ind-title')
    ok('Candles title back', 'candles' in title.lower(), title)
    ok('Patterns enabled in Candles',
       pg.is_enabled('button[data-enh="patterns"]'))
    # 7. SPCX (short file): ranges longer than the file are disabled,
    # except All.
    pg.goto(BASE + '/screener.html')
    pg.wait_for_selector('#screener-body .card[data-symbol="SPCX"]', timeout=20000)
    pg.click('#screener-body .card[data-symbol="SPCX"]')
    pg.wait_for_selector('#ind-modal.open', timeout=10000)
    spcx_n = range_split('SPCX', 9999)[0]
    v = poll_view(pg, spcx_n)
    ok('SPCX weeks', v and v['weeks'] == spcx_n, str(v))
    ok('SPCX 6M enabled', pg.is_enabled('button[data-range="26"]'))
    ok('SPCX 1Y disabled', not pg.is_enabled('button[data-range="52"]'))
    ok('SPCX 2Y disabled', not pg.is_enabled('button[data-range="104"]'))
    ok('SPCX All enabled', pg.is_enabled('button[data-range="9999"]'))
    # 7 (follow-up). The YTD default is never disabled (SPCX YTD is
    # its whole listing year) and is the pressed button; the
    # disabled overlong 1Y must look disabled and stay unpressed.
    ok('SPCX YTD enabled', pg.is_enabled('button[data-range="ytd"]'))
    ok('SPCX YTD pressed',
       pg.get_attribute('button[data-range="ytd"]', 'aria-pressed') == 'true')
    ok('SPCX 1Y not pressed',
       pg.get_attribute('button[data-range="52"]', 'aria-pressed') == 'false')
    ok('SPCX All not pressed',
       pg.get_attribute('button[data-range="9999"]', 'aria-pressed') == 'false')
    op = pg.evaluate("() => getComputedStyle(document.querySelector('button[data-range=\"52\"]')).opacity")
    ok('SPCX 1Y disabled style', op == '0.4', str(op))
    # 12. 390px: each Type/Range label stays on the same row as its
    # buttons, and the groups carry role + aria-label.
    ok('Type group role', pg.get_attribute('#ind-type-mode', 'role') == 'group')
    ok('Type group label',
       pg.get_attribute('#ind-type-mode', 'aria-label') == 'Chart type')
    ok('Range group label',
       pg.get_attribute('#ind-range-mode', 'aria-label') == 'Range')
    pg390 = b.new_page(viewport={'width': 390, 'height': 844})
    pg390.route('**/*', lambda r: r.abort()
                if not r.request.url.startswith(BASE) else r.continue_())
    pg390.goto(BASE + '/screener.html')
    pg390.wait_for_selector('#screener-body .card[data-symbol="TSLA"]', timeout=20000)
    pg390.click('#screener-body .card[data-symbol="TSLA"]')
    pg390.wait_for_selector('#ind-modal.open', timeout=10000)
    rows = pg390.evaluate("""() => {
      // One row = the label vertically overlaps its buttons (it is
      // centre-aligned, so its top is NOT the buttons' top) and the
      // group is a single row tall (~50px, not ~two rows).
      return Array.from(document.querySelectorAll('.ind-seg-group')).map(g => {
        const lab = g.querySelector('.ind-seg-label').getBoundingClientRect();
        const btns = g.querySelector('.ind-boll-mode').getBoundingClientRect();
        const gh = g.getBoundingClientRect().height;
        return { sameRow: lab.top < btns.bottom - 2 && lab.bottom > btns.top + 2, groupH: gh };
      });
    }""")
    ok('390px Type group one row',
       rows[0]['sameRow'] and rows[0]['groupH'] < 70, str(rows))
    ok('390px Range group one row',
       rows[1]['sameRow'] and rows[1]['groupH'] < 70, str(rows))
    pg390.close()
    # 13. PLTR All: right-edge labels must still be >= 16px apart
    # (the reported overlap — verify, don't assume).
    pg.goto(BASE + '/screener.html')
    pg.wait_for_selector('#screener-body .card[data-symbol="PLTR"]', timeout=20000)
    pg.click('#screener-body .card[data-symbol="PLTR"]')
    pg.wait_for_selector('#ind-modal.open', timeout=10000)
    pg.click('button[data-enh="ta"]')
    pg.click('button[data-range="9999"]')
    pltr_n = range_split('PLTR', 9999)[0]
    v = poll_view(pg, pltr_n)
    ok('PLTR All weeks', v and v['weeks'] == pltr_n, str(v))
    check_ends(pg, 'PLTR', 0, 'All')
    # 1 (follow-up). 2Y/All at 390px: ticks are chosen by calendar
    # month, so every January in the shown window gets its year
    # label, and no two labels overlap.
    ws_all = json.load(open(weekly_file('TSLA')))['weeks']
    pg390 = b.new_page(viewport={'width': 390, 'height': 844})
    pg390.route('**/*', lambda r: r.abort()
                if not r.request.url.startswith(BASE) else r.continue_())
    pg390.goto(BASE + '/screener.html')
    pg390.wait_for_selector('#screener-body .card[data-symbol="TSLA"]', timeout=20000)
    pg390.click('#screener-body .card[data-symbol="TSLA"]')
    pg390.wait_for_selector('#ind-modal.open', timeout=10000)
    for tag, n in (('2Y', 104), ('All', 9999)):
        pg390.click(f'button[data-range="{n}"]')
        want = 104 if n == 104 else len(ws_all)
        v = poll_view(pg390, want)
        ok(f'390px {tag} weeks', v and v['weeks'] == want, str(v))
        labs = []
        for _ in range(40):
            v = view_state(pg390)
            if v and v.get('axisLabels') and any(
                    'Jan 20' in (l.get('text') or '') for l in v['axisLabels']):
                labs = v['axisLabels']
                break
            pg390.wait_for_timeout(250)
        else:
            v = view_state(pg390)
            labs = (v or {}).get('axisLabels') or []
        texts = [l['text'] for l in labs]
        shown = ws_all[-want:] if n != 9999 else ws_all
        jan_years = set()
        for w in shown:
            d = date.fromisoformat(w['monday']) + timedelta(days=3)
            if d.month == 1:
                jan_years.add(d.year)
        for y in sorted(jan_years):
            ok(f'390px {tag} Jan {y} labelled', f'Jan {y}' in texts, str(texts))
        xs = sorted((l['x'], l['x'] + l['w']) for l in labs)
        ok(f'390px {tag} labels spaced',
           all(b0 >= a1 - 1 for (_, a1), (b0, _) in zip(xs, xs[1:])),
           str(texts))
    pg390.close()

def rsi_wilder(closes, period=14):
    """Python twin of enhRSI() in screener-indicator-chart.js (Wilder's
    RSI): seeded on the simple average gain/loss of the first `period`
    changes, then Wilder-smoothed. First value at index `period`."""
    out = [None] * len(closes)
    if len(closes) < 2:
        return out
    gains, losses = [], []
    for i in range(1, len(closes)):
        ch = closes[i] - closes[i - 1]
        gains.append(max(ch, 0.0))
        losses.append(max(-ch, 0.0))
    if len(gains) < period:
        return out
    avg_g = sum(gains[:period]) / period
    avg_l = sum(losses[:period]) / period

    def val(ag, al):
        if al == 0:
            return 50.0 if ag == 0 else 100.0
        return 100 - 100 / (1 + ag / al)
    out[period] = val(avg_g, avg_l)
    for i in range(period + 1, len(closes)):
        avg_g = (avg_g * (period - 1) + gains[i - 1]) / period
        avg_l = (avg_l * (period - 1) + losses[i - 1]) / period
        out[i] = val(avg_g, avg_l)
    return out

def strip_pixels(pg, top, h):
    """Non-background pixels inside the RSI strip (x from padL to the
    right edge, y top..top+h): the 30/70 dashed bands, the 50 line and
    the cyan RSI line all draw there, so a drawn strip has thousands.
    The canvas background is #0b1226."""
    return pg.evaluate("""([top, h]) => {
      const c = document.querySelector('#ind-canvas');
      const ctx = c.getContext('2d');
      const p = c._plot || { padL: 62 };
      const w = c.clientWidth, dpr = window.devicePixelRatio || 1;
      const x0 = Math.round(p.padL * dpr), x1 = Math.round((w - 24) * dpr);
      const y0 = Math.round(top * dpr), y1 = Math.round((top + h) * dpr);
      const img = ctx.getImageData(x0, y0, x1 - x0, y1 - y0).data;
      let n = 0;
      for (let i = 0; i < img.length; i += 4) {
        if (Math.abs(img[i] - 11) > 12 || Math.abs(img[i + 1] - 18) > 12 || Math.abs(img[i + 2] - 38) > 12) n++;
      }
      return n;
    }""", [top, h])

def label_cyan(pg, top, h, level):
    """Cyan pixels inside a right-edge band label's box (x inside the
    backing chip, y level +/- 6): the chip is drawn after the RSI
    line, so a clean label has none — the line passes behind the
    digits instead of striking through them."""
    return pg.evaluate("""([top, h, level]) => {
      const c = document.querySelector('#ind-canvas');
      const ctx = c.getContext('2d');
      const dpr = window.devicePixelRatio || 1;
      const w = c.clientWidth;
      const ry = top + (100 - level) / 100 * h;
      const x0 = Math.round((w - 38) * dpr), x1 = Math.round((w - 23) * dpr);
      const y0 = Math.round((ry - 6) * dpr), y1 = Math.round((ry + 6) * dpr);
      const img = ctx.getImageData(x0, y0, x1 - x0, y1 - y0).data;
      let n = 0;
      for (let i = 0; i < img.length; i += 4) {
        if (Math.abs(img[i] - 34) <= 30 && Math.abs(img[i + 1] - 211) <= 30 && Math.abs(img[i + 2] - 238) <= 30) n++;
      }
      return n;
    }""", [top, h, level])


def strip_treatment(pg, top, h):
    """Full-send treatment probes (11 Dec 2026): counts inside the RSI
    strip of orange-stroke pixels (curve at/above 70), near-white
    crossing-dot pixels, cyan value-chip pixels near the right end,
    and the average colour of the shaded top zone (above 70, right
    side where the curve sits mid-range, so only the zone shading
    paints there)."""
    return pg.evaluate("""([top, h]) => {
      const c = document.querySelector('#ind-canvas');
      const ctx = c.getContext('2d');
      const p = c._plot || { padL: 62 };
      const w = c.clientWidth, dpr = window.devicePixelRatio || 1;
      const ry = (v) => top + (100 - v) / 100 * h;
      const grab = (x0, y0, x1, y1) => ctx.getImageData(
        Math.round(x0 * dpr), Math.round(y0 * dpr),
        Math.round((x1 - x0) * dpr), Math.round((y1 - y0) * dpr)).data;
      let orange = 0, white = 0;
      const all = grab(p.padL, top, w - 24, top + h);
      for (let i = 0; i < all.length; i += 4) {
        if (all[i] > 200 && all[i + 1] > 80 && all[i + 1] < 170 && all[i + 2] < 90) orange++;
        if (all[i] > 235 && all[i + 1] > 235 && all[i + 2] > 235) white++;
      }
      // Value chip: zone-coloured (cyan for a mid-range last value),
      // just left of the end dot, clear of the band labels.
      let chip = 0;
      const chipImg = grab(w - 110, ry(62), w - 40, ry(30));
      for (let i = 0; i < chipImg.length; i += 4) {
        if (Math.abs(chipImg[i] - 34) <= 40 && Math.abs(chipImg[i + 1] - 211) <= 40 && Math.abs(chipImg[i + 2] - 238) <= 40) chip++;
      }
      // Shaded top zone average (orange tint: R above B, unlike the
      // blue-grey canvas background where B is well above R).
      const zone = grab(p.padL + (w - 24 - p.padL) * 0.7, ry(96), p.padL + (w - 24 - p.padL) * 0.85, ry(76));
      let sr = 0, sb = 0, cnt = 0;
      for (let i = 0; i < zone.length; i += 4) { sr += zone[i]; sb += zone[i + 2]; cnt++; }
      return { orange, white, chip, zoneR: sr / cnt, zoneB: sb / cnt };
    }""", [top, h])

def sma_series(closes, period):
    """Python twin of enhMA(weeks, 'sma', period)."""
    return [None if i < period - 1 else sum(closes[i - period + 1:i + 1]) / period
            for i in range(len(closes))]

def ema_series(closes, period):
    """Python twin of enhMA(weeks, 'ema', period): SMA seed, k=2/(p+1)."""
    out = [None] * len(closes)
    if len(closes) < period:
        return out
    prev = sum(closes[:period]) / period
    out[period - 1] = prev
    k = 2 / (period + 1)
    for i in range(period, len(closes)):
        prev = closes[i] * k + prev * (1 - k)
        out[i] = prev
    return out

def ma_last_ok(name, v, expected, tol=0.01):
    ok(name, v and v['maLast'] is not None and abs(v['maLast'] - expected) <= tol,
       f"drawn {v and v['maLast']} vs python {expected:.4f}")

def open_tile(pg, sel, weeks=None):
    # Default open is YTD; callers that know the symbol pass its
    # YTD count, others just wait for the file to land.
    pg.goto(BASE + '/screener.html')
    pg.wait_for_selector(sel, timeout=20000)
    pg.click(sel)
    pg.wait_for_selector('#ind-modal.open', timeout=10000)
    if weeks is not None:
        return poll_view(pg, weeks)
    for _ in range(40):
        v = view_state(pg)
        if v and v['weeks'] > 0 and v['range'] == 'ytd':
            return v
        pg.wait_for_timeout(250)
    return view_state(pg)

def check_ma(pg, b):
    """MA integration (13 Dec 2026): full-series SMA/EMA vs Python twin,
    button enablement by file length, symbol switching, no reset on
    live redraw."""
    ws = json.load(open(weekly_file('TSLA')))['weeks']
    closes = [w['close'] for w in ws]
    sma50, sma200 = sma_series(closes, 50)[-1], sma_series(closes, 200)[-1]
    ema50 = ema_series(closes, 50)[-1]
    print(f'MA reference TSLA SMA50 {sma50:.2f} SMA200 {sma200:.2f} EMA50 {ema50:.2f}')
    v = open_tile(pg, '#screener-body .card[data-symbol="TSLA"]', ytd_n('TSLA'))
    ok('MA off by default', v and v['maLen'] is None, str(v))
    pg.click('button[data-enh="ma"]')
    pg.wait_for_timeout(500)
    ok('MA 50 enabled TSLA', pg.is_enabled('button[data-maperiod="50"]'))
    ok('MA 200 enabled TSLA', pg.is_enabled('button[data-maperiod="200"]'))
    # Periods toggle independently now: isolate 200 by adding it
    # and toggling the default 20 off.
    pg.click('button[data-maperiod="200"]')
    pg.click('button[data-maperiod="20"]')
    pg.wait_for_timeout(500)
    v = view_state(pg)
    ok('MA TSLA 200 period', v and v['maPeriod'] == 200 and v['maType'] == 'sma'
       and v['maPeriods'] == [200], str(v))
    ok('MA TSLA 200 YTD len/first', v and v['maLen'] == ytd_n('TSLA') and v['maFirst'] == 0, str(v))
    ma_last_ok('MA TSLA SMA200 last', v, sma200)
    ok('MA note SMA 200', 'SMA 200 (weekly closes)' in pg.inner_text('#ind-enh-note'),
       pg.inner_text('#ind-enh-note')[:160])
    pg.click('button[data-maperiod="50"]')
    pg.click('button[data-maperiod="200"]')
    pg.wait_for_timeout(500)
    ma_last_ok('MA TSLA SMA50 last', view_state(pg), sma50)
    pg.click('button[data-matype="ema"]')
    pg.wait_for_timeout(500)
    v = view_state(pg)
    ok('MA TSLA EMA type', v and v['maType'] == 'ema', str(v))
    ma_last_ok('MA TSLA EMA50 last', v, ema50)
    # Live redraws (desk-live tick) must not reapply/reset the choice:
    # maWeeksSynced only re-syncs when the week count changes.
    pg.wait_for_timeout(2500)
    v = view_state(pg)
    ok('MA no reset on live redraw',
       v and v['maType'] == 'ema' and v['maPeriod'] == 50
       and pg.get_attribute('button[data-matype="ema"]', 'aria-pressed') == 'true', str(v))
    ma_last_ok('MA EMA50 stable after redraw', v, ema50)
    pg.click('button[data-matype="sma"]')
    pg.click('button[data-maperiod="200"]')
    pg.click('button[data-maperiod="50"]')
    pg.click('button[data-range="26"]')
    v = poll_view(pg, 26)
    pg.wait_for_timeout(500)
    v = view_state(pg)
    ok('MA TSLA 200 6M len/first', v and v['maLen'] == 26 and v['maFirst'] == 0, str(v))
    ma_last_ok('MA TSLA SMA200 6M last', v, sma200)
    pg.click('button[data-range="9999"]')
    v = poll_view(pg, len(ws))
    pg.wait_for_timeout(500)
    v = view_state(pg)
    ok('MA TSLA 200 All len/first',
       v and v['maLen'] == len(ws) and v['maFirst'] == 199, str(v))
    ma_last_ok('MA TSLA SMA200 All last', v, sma200)
    # SPCX: both long periods disabled with reason; SMA20 still works.
    ws_s = json.load(open(weekly_file('SPCX')))['weeks']
    v = open_tile(pg, '#screener-body .card[data-symbol="SPCX"]', len(ws_s))
    pg.click('button[data-enh="ma"]')
    pg.wait_for_timeout(500)
    ok('MA 50 disabled SPCX', not pg.is_enabled('button[data-maperiod="50"]'))
    ok('MA 200 disabled SPCX', not pg.is_enabled('button[data-maperiod="200"]'))
    t50 = pg.get_attribute('button[data-maperiod="50"]', 'title') or ''
    ok('MA SPCX disabled reason', 'Needs 50 weeks' in t50, t50)
    v = view_state(pg)
    ok('MA SPCX SMA20 first', v and v['maPeriod'] == 20 and v['maFirst'] == 19, str(v))
    ma_last_ok('MA SPCX SMA20 last', v,
               sma_series([w['close'] for w in ws_s], 20)[-1])
    # IBIT: 50 on, 200 off (file between 50 and 200 weeks).
    ws_i = json.load(open(weekly_file('IBIT')))['weeks']
    assert 50 <= len(ws_i) < 200, len(ws_i)
    open_tile(pg, '#screener-body .card[data-symbol="IBIT"]', ytd_n('IBIT'))
    pg.click('button[data-enh="ma"]')
    pg.wait_for_timeout(500)
    ok('MA 50 enabled IBIT', pg.is_enabled('button[data-maperiod="50"]'))
    ok('MA 200 disabled IBIT', not pg.is_enabled('button[data-maperiod="200"]'))
    pg.click('button[data-maperiod="50"]')
    pg.click('button[data-maperiod="20"]')
    pg.wait_for_timeout(500)
    ma_last_ok('MA IBIT SMA50 last', view_state(pg),
               sma_series([w['close'] for w in ws_i], 50)[-1])
    # Switching to GOLD then USDCAD (CADUSD) re-syncs buttons + values.
    for sym, sel, tol in (('GOLD', '#indicators-body .tile[data-symbol="GOLD"]', 0.05),
                          ('USDCAD', '#indicators-body .tile[data-symbol="USDCAD"]', 0.0002)):
        ws_x = json.load(open(weekly_file(sym)))['weeks']
        open_tile(pg, sel, ytd_n(sym))
        pg.click('button[data-enh="ma"]')
        enabled = False
        for _ in range(20):
            if pg.is_enabled('button[data-maperiod="200"]'):
                enabled = True
                break
            pg.wait_for_timeout(250)
        ok(f'MA 200 enabled {sym}', enabled)
        pg.click('button[data-maperiod="200"]')
        pg.click('button[data-maperiod="20"]')
        pg.wait_for_timeout(500)
        v = view_state(pg)
        ok(f'MA {sym} 200 len/first', v and v['maLen'] == ytd_n(sym) and v['maFirst'] == 0, str(v))
        ma_last_ok(f'MA {sym} SMA200 last', v,
                   sma_series([w['close'] for w in ws_x], 200)[-1], tol)


def check_pill_charts(pg, b):
    """Desk pill charts (16 Dec 2026): multi-MA selection. 20+50+200
    all pressed at once with three last values matching the Python
    SMA twins, toggling 50 off leaves [20, 200], and zero selected
    is allowed with an honest note."""
    ws = json.load(open(weekly_file('TSLA')))['weeks']
    closes = [w['close'] for w in ws]
    exp = {per: sma_series(closes, per)[-1] for per in (20, 50, 200)}
    open_tile(pg, '#screener-body .card[data-symbol="TSLA"]', ytd_n('TSLA'))
    pg.click('button[data-enh="ma"]')
    pg.wait_for_timeout(500)
    v = view_state(pg)
    ok('multi-MA default [20]', v and v['maPeriods'] == [20], str(v))
    pg.click('button[data-maperiod="50"]')
    pg.click('button[data-maperiod="200"]')
    pg.wait_for_timeout(500)
    for per in (20, 50, 200):
        ok(f'multi-MA {per} pressed',
           pg.get_attribute(f'button[data-maperiod="{per}"]', 'aria-pressed') == 'true')
    v = view_state(pg)
    ok('multi-MA periods [20,50,200]', v and v['maPeriods'] == [20, 50, 200], str(v))
    ok('multi-MA three lasts', v and v['maLasts'] is not None
       and len(v['maLasts']) == 3
       and all(abs(got - exp[per]) <= 0.01
               for got, per in zip(v['maLasts'], (20, 50, 200))),
       f"drawn {v and v['maLasts']} vs python {[round(exp[p], 4) for p in (20, 50, 200)]}")
    ok('multi-MA first-period hook compat',
       v and v['maPeriod'] == 20 and abs(v['maLast'] - exp[20]) <= 0.01, str(v))
    note = pg.inner_text('#ind-enh-note')
    ok('multi-MA note lines', all(f'SMA {per} (weekly closes)' in note
                                  for per in (20, 50, 200)), note[:240])
    pg.click('button[data-maperiod="50"]')
    pg.wait_for_timeout(500)
    v = view_state(pg)
    ok('multi-MA 50 off leaves [20,200]', v and v['maPeriods'] == [20, 200]
       and pg.get_attribute('button[data-maperiod="50"]', 'aria-pressed') == 'false'
       and pg.get_attribute('button[data-maperiod="20"]', 'aria-pressed') == 'true'
       and pg.get_attribute('button[data-maperiod="200"]', 'aria-pressed') == 'true',
       str(v))
    # Zero selected: allowed, no line, note says how to bring one back.
    pg.click('button[data-maperiod="20"]')
    pg.click('button[data-maperiod="200"]')
    pg.wait_for_timeout(500)
    v = view_state(pg)
    ok('multi-MA zero selected', v and v['maPeriods'] == []
       and v['maPeriod'] is None and v['maLasts'] == [], str(v))
    ok('multi-MA zero note', 'No moving average selected' in pg.inner_text('#ind-enh-note'),
       pg.inner_text('#ind-enh-note')[:200])

def check_rsi(pg, b):
    """Desk pill RSI (Dec 10, 2026): toggle off by default, strip below
    the chart with 30/70 bands, legend 'RSI (14) · weekly', computed
    in the browser from weekly closes over the FULL shipped series
    (not just the shown window)."""
    ws = json.load(open(weekly_file('TSLA')))['weeks']
    closes = [w['close'] for w in ws]
    rsi_full = rsi_wilder(closes)
    pg.goto(BASE + '/screener.html')
    pg.wait_for_selector('#screener-body .card[data-symbol="TSLA"]', timeout=20000)
    pg.click('#screener-body .card[data-symbol="TSLA"]')
    pg.wait_for_selector('#ind-modal.open', timeout=10000)
    v = poll_view(pg, ytd_n('TSLA'))
    # Off by default: no strip, button unpressed.
    ok('RSI off by default',
       pg.get_attribute('button[data-enh="rsi"]', 'aria-pressed') == 'false')
    ok('RSI no strip by default', v and v['rsiLen'] is None, str(v))
    # Turn it on: strip covers the shown YTD weeks from the first week
    # (full-series computation), last value matches the independent
    # calculation, and the note carries the legend.
    pg.click('button[data-enh="rsi"]')
    pg.wait_for_timeout(500)
    v = view_state(pg)
    ok('RSI on', pg.get_attribute('button[data-enh="rsi"]', 'aria-pressed') == 'true')
    ok('RSI YTD len', v and v['rsiLen'] == ytd_n('TSLA'), str(v))
    ok('RSI YTD first', v and v['rsiFirst'] == 0, str(v))
    ok('RSI YTD last value',
       v and v['rsiLast'] is not None and abs(v['rsiLast'] - rsi_full[-1]) <= 0.05,
       f"drawn {v and v['rsiLast']} vs python {rsi_full[-1]:.2f}")
    ok('RSI strip height', v and v['rsiH'] == 56, str(v))
    note = pg.inner_text('#ind-enh-note')
    ok('RSI legend', 'RSI (14) · weekly:' in note, note[:160])
    # The strip actually draws: bands + line pixels inside it.
    px = strip_pixels(pg, v['rsiTop'], v['rsiH'])
    ok('RSI strip pixels', px > 100, f'{px} non-background pixels')
    # 6M: still first-week RSI and the same last value — the strip is
    # computed on the full shipped series, not re-seeded on the
    # 26-week window (a window-only RSI would start at index 14 and
    # end at a different value).
    pg.click('button[data-range="26"]')
    v = poll_view(pg, 26)
    pg.wait_for_timeout(500)
    v = view_state(pg)
    ok('RSI 6M weeks', v and v['weeks'] == 26, str(v))
    ok('RSI 6M len', v and v['rsiLen'] == 26, str(v))
    ok('RSI 6M first', v and v['rsiFirst'] == 0, str(v))
    ok('RSI 6M last value',
       v and v['rsiLast'] is not None and abs(v['rsiLast'] - rsi_full[-1]) <= 0.05,
       f"drawn {v and v['rsiLast']} vs python {rsi_full[-1]:.2f}")
    # All: every week in the file, same last value.
    pg.click('button[data-range="9999"]')
    v = poll_view(pg, len(ws))
    pg.wait_for_timeout(500)
    v = view_state(pg)
    ok('RSI All len', v and v['rsiLen'] == len(ws), str(v))
    ok('RSI All last value',
       v and v['rsiLast'] is not None and abs(v['rsiLast'] - rsi_full[-1]) <= 0.05,
       f"drawn {v and v['rsiLast']} vs python {rsi_full[-1]:.2f}")
    # Full-send treatment (11 Dec 2026): TSLA All crosses above 70
    # early on, so the strip must show orange stroke pixels, white
    # crossing dots, the cyan value chip at the right end (last
    # value mid-range), and orange-tinted shading in the top zone.
    tr = strip_treatment(pg, v['rsiTop'], v['rsiH'])
    ok('RSI Full-send orange stroke >70', tr['orange'] > 5, str(tr))
    ok('RSI Full-send crossing dots', tr['white'] > 10, str(tr))
    ok('RSI Full-send value chip', tr['chip'] > 50, str(tr))
    ok('RSI Full-send zone shading', tr['zoneR'] > tr['zoneB'] - 10, str(tr))
    # Band labels are backed, so no cyan shows inside either box.
    ok('RSI 30 label chip clean', label_cyan(pg, v['rsiTop'], v['rsiH'], 30) == 0, str(v))
    ok('RSI 70 label chip clean', label_cyan(pg, v['rsiTop'], v['rsiH'], 70) == 0, str(v))
    # Tap a mid-chart week: the pill shows that week's RSI, and a
    # marker extends down into the strip (vertical line + ring).
    box = pg.locator('#ind-canvas').bounding_box()
    pg.mouse.click(box['x'] + box['width'] * 0.5, box['y'] + box['height'] * 0.35)
    pg.wait_for_timeout(500)
    v = view_state(pg)
    pill = pg.inner_text('#ind-pill')
    ok('RSI tap pill shows value', 'RSI (14)' in pill, pill[:200])
    ok('RSI tap selRsi matches twin',
       v and v['selRsi'] is not None and v['selIdx'] is not None and abs(v['selRsi'] - rsi_full[v['selIdx']]) <= 0.05,
       str(v))
    mark = pg.evaluate("""() => {
      const c = document.querySelector('#ind-canvas');
      const ctx = c.getContext('2d');
      const p = c._plot || { padL: 62, slot: 10 };
      const v = window.IndicatorChart._view.view();
      const dpr = window.devicePixelRatio || 1;
      const sx = Math.round((p.padL + p.slot * v.selIdx + p.slot / 2) * dpr);
      let n = 0;
      const img = ctx.getImageData(sx - 1, Math.round(v.rsiTop * dpr), 3, Math.round(v.rsiH * dpr)).data;
      for (let i = 0; i < img.length; i += 4) { if (img[i] > 200 && img[i + 1] > 200 && img[i + 2] > 200) n++; }
      return n;
    }""")
    ok('RSI tap strip marker', mark > 20, f'{mark} near-white pixels in the selected column')
    # Toggle off: the strip goes away and the button unpresses.
    pg.click('button[data-enh="rsi"]')
    pg.wait_for_timeout(500)
    v = view_state(pg)
    ok('RSI off again',
       pg.get_attribute('button[data-enh="rsi"]', 'aria-pressed') == 'false')
    ok('RSI no strip after off', v and v['rsiLen'] is None, str(v))
    # SPCX: the first RSI lands at index 14 of the file, because
    # RSI(14) needs 14 changes and SPCX has no pre-range prefix
    # (its whole file is the shown window). The last value matches
    # the independent calculation. Lengths come from the file, not
    # a hardcoded count — they move on the weekly roll.
    ws_s = json.load(open(weekly_file('SPCX')))['weeks']
    rsi_s = rsi_wilder([w['close'] for w in ws_s])
    pg.goto(BASE + '/screener.html')
    pg.wait_for_selector('#screener-body .card[data-symbol="SPCX"]', timeout=20000)
    pg.click('#screener-body .card[data-symbol="SPCX"]')
    pg.wait_for_selector('#ind-modal.open', timeout=10000)
    v = poll_view(pg, len(ws_s))
    pg.click('button[data-enh="rsi"]')
    pg.wait_for_timeout(500)
    v = view_state(pg)
    ok('RSI SPCX len', v and v['rsiLen'] == len(ws_s), str(v))
    ok('RSI SPCX first', v and v['rsiFirst'] == 14, str(v))
    ok('RSI SPCX last value',
       v and v['rsiLast'] is not None and abs(v['rsiLast'] - rsi_s[-1]) <= 0.05,
       f"drawn {v and v['rsiLast']} vs python {rsi_s[-1]:.2f}")
    # Fallback note: 15+ weeks but a bad final close must NOT say
    # "needs 15 weeks". Serve SPCX with its last close nulled on a
    # fresh page and read the note — the RSI chain breaks at the end,
    # so the last value is null while the file still holds its full week count.
    ws_bad = json.load(open(weekly_file('SPCX')))
    ws_bad['weeks'][-1]['close'] = None
    pg_bad = b.new_page(viewport={'width': 1440, 'height': 900})
    # The SPCX route is registered AFTER the catch-all: routes are
    # consulted in reverse registration order, so a catch-all
    # registered after it would continue the file request to the
    # network and this one would never fire (the note then reads
    # the real file's RSI). The glob ends in "*" because the stock
    # file URL carries a ?v= cache-bust query (?v=20261210).
    pg_bad.route('**/*', lambda r: r.abort()
                 if not r.request.url.startswith(BASE) else r.continue_())
    pg_bad.route('**/stock-weekly-SPCX.json*',
                 lambda r: r.fulfill(status=200, content_type='application/json',
                                     body=json.dumps(ws_bad)))
    pg_bad.goto(BASE + '/screener.html')
    pg_bad.wait_for_selector('#screener-body .card[data-symbol="SPCX"]', timeout=20000)
    pg_bad.click('#screener-body .card[data-symbol="SPCX"]')
    pg_bad.wait_for_selector('#ind-modal.open', timeout=10000)
    pg_bad.click('button[data-enh="rsi"]')
    pg_bad.wait_for_timeout(500)
    note = pg_bad.inner_text('#ind-enh-note')
    ok('RSI bad-final-close note', 'no value for the latest week' in note, note[:200])
    ok('RSI bad-final-close note not needs-15', 'needs 15 weeks' not in note, note[:200])
    pg_bad.close()
    # 390px: the strip renders at phone width too.
    pg390 = b.new_page(viewport={'width': 390, 'height': 844})
    pg390.route('**/*', lambda r: r.abort()
                if not r.request.url.startswith(BASE) else r.continue_())
    pg390.goto(BASE + '/screener.html')
    pg390.wait_for_selector('#screener-body .card[data-symbol="TSLA"]', timeout=20000)
    pg390.click('#screener-body .card[data-symbol="TSLA"]')
    pg390.wait_for_selector('#ind-modal.open', timeout=10000)
    pg390.click('button[data-enh="rsi"]')
    pg390.wait_for_timeout(500)
    v = view_state(pg390)
    ok('RSI 390px strip', v and v['rsiLen'] == ytd_n('TSLA') and v['rsiH'] == 56, str(v))
    # IBIT 6M at 390px: the last RSI sits below 30, so the cyan line
    # runs right through the "30" band label's box — with the backing
    # chip no cyan pixel may show inside the label box. Frozen pin
    # (Desk review, 17 Dec 2026): serve the IBIT file sliced to the
    # Dec 7 2026 week (RSI 26.1, below 30) instead of the live file,
    # whose RSI will recover above 30 eventually and stale-date the
    # premise. The twin below is computed on the same frozen slice.
    ibit_frozen = json.load(open(weekly_file('IBIT')))
    ibit_frozen['weeks'] = [w for w in ibit_frozen['weeks']
                            if w['monday'] <= '2026-12-07']
    pg390.route('**/stock-weekly-IBIT.json*',
                lambda r: r.fulfill(status=200,
                                    content_type='application/json',
                                    body=json.dumps(ibit_frozen)))
    pg390.goto(BASE + '/screener.html')
    pg390.wait_for_selector('#screener-body .card[data-symbol="IBIT"]', timeout=20000)
    pg390.click('#screener-body .card[data-symbol="IBIT"]')
    pg390.wait_for_selector('#ind-modal.open', timeout=10000)
    pg390.click('button[data-range="26"]')
    v = poll_view(pg390, 26)
    pg390.click('button[data-enh="rsi"]')
    pg390.wait_for_timeout(500)
    v = view_state(pg390)
    ibit_rsi = rsi_wilder([w['close'] for w in ibit_frozen['weeks']])[-1]
    ok('RSI IBIT 6M last matches twin, below 30',
       v and v['rsiLast'] is not None and abs(v['rsiLast'] - ibit_rsi) <= 0.05
       and v['rsiLast'] < 30, f"drawn {v and v['rsiLast']} vs python {ibit_rsi:.2f}")
    ok('RSI IBIT 30 label chip clean 390px', label_cyan(pg390, v['rsiTop'], v['rsiH'], 30) == 0, str(v))
    # 844x390 landscape with Volume + RSI + MA + Trendlines: the
    # panes shrink to 40px so the price plot keeps ~104px, and the
    # right-edge price labels stay inside the plot (above the strip).
    pgL = b.new_page(viewport={'width': 844, 'height': 390})
    pgL.route('**/*', lambda r: r.abort()
               if not r.request.url.startswith(BASE) else r.continue_())
    pgL.goto(BASE + '/screener.html')
    pgL.wait_for_selector('#screener-body .card[data-symbol="TSLA"]', timeout=20000)
    pgL.click('#screener-body .card[data-symbol="TSLA"]')
    pgL.wait_for_selector('#ind-modal.open', timeout=10000)
    for enh in ('volume', 'rsi', 'ma', 'ta'):
        pgL.click('button[data-enh="%s"]' % enh)
    pgL.wait_for_timeout(500)
    v = view_state(pgL)
    drawn = poll_drawn(pgL)
    ok('RSI landscape panes 40px', v and v['rsiH'] == 40, str(v))
    labs = drawn.get('labelYs') if drawn else []
    ok('RSI landscape labels above strip',
       v and labs and all(y < v['rsiTop'] for y in labs),
       f"labels={labs} rsiTop={v and v['rsiTop']}")
    pgL.close()
    pg390.close()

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
        # Toolbar: Type + Range controls exist with the Spaces defaults,
        # and the Zoom toggle is gone.
        pg.goto(BASE + '/screener.html')
        pg.wait_for_selector('#screener-body .card[data-symbol="TSLA"]', timeout=20000)
        pg.click('#screener-body .card[data-symbol="TSLA"]')
        pg.wait_for_selector('#ind-modal.open', timeout=10000)
        ok('toolbar Type buttons',
           pg.locator('button[data-charttype]').count() == 2)
        ok('toolbar Type default Candles',
           pg.get_attribute('button[data-charttype="candles"]', 'aria-pressed') == 'true')
        ok('toolbar Range buttons',
           pg.locator('button[data-range]').count() == 5)
        ok('toolbar Range default YTD',
           pg.get_attribute('button[data-range="ytd"]', 'aria-pressed') == 'true')
        ok('toolbar Range YTD first',
           pg.evaluate("() => document.querySelector('button[data-range]').dataset.range === 'ytd'"))
        ok('toolbar Zoom gone',
           pg.locator('button[data-enh="zoom"]').count() == 0)
        # Ranges + Line/Candles on TSLA and GOLD.
        check_ranges_and_type(pg, 'TSLA', '#screener-body .card[data-symbol="TSLA"]')
        check_ranges_and_type(pg, 'GOLD', '#indicators-body .tile[data-symbol="GOLD"]')
        # Post-live review fixes (Grok Bot, Dec 10).
        check_fix_items(pg, b)
        # Desk pill RSI (Dec 10, 2026).
        check_rsi(pg, b)
        # MA integration (13 Dec 2026).
        check_ma(pg, b)
        # Desk pill charts: multi-MA (16 Dec 2026).
        check_pill_charts(pg, b)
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
        # "Pattern hint: ..." (a shape, not a prediction). The shown
        # window is the YTD weeks.
        wsT = json.load(open(weekly_file('TSLA')))['weeks']
        ws52 = wsT[-ytd_n('TSLA'):]
        pidx = next((i for i in range(1, len(ws52)) if pattern_at(ws52, i)), None)
        if len(ws52) >= 2:
            ok('patterns candle found', pidx is not None)
        if pidx is not None:
            plot = wait_plot(pg)
            box = pg.locator('#ind-canvas').bounding_box()
            pg.mouse.click(box['x'] + plot['padL'] + plot['slot'] * pidx + plot['slot'] / 2,
                           box['y'] + 180)
            pg.wait_for_timeout(800)
            pill = pg.inner_text('#ind-pill')
            ok('patterns tooltip', 'Pattern hint:' in pill, pill[:200])
        # Hover price line (19 Dec 2026, Dwight live-review must-fix):
        # mouse hover must not blank the chart (the first cut called
        # fmt() before it was assigned, throwing after clearRect),
        # candles must remain drawn, and the hover label must match
        # the price under the cursor in the FINAL y-range.
        plot = wait_plot(pg)
        box = pg.locator('#ind-canvas').bounding_box()
        hover_y = plot['padT'] + plot['plotH'] * 0.35
        pg.mouse.move(box['x'] + box['width'] * 0.5, box['y'] + hover_y)
        pg.wait_for_timeout(600)
        hov = pg.evaluate(
            "() => window.IndicatorChart._view.view().hover")
        ok('hover line drawn', hov is not None, str(hov))
        if hov:
            expect = plot['hi'] - 0.35 * (plot['hi'] - plot['lo'])
            ok('hover price matches cursor',
               abs(hov['price'] - expect) < 0.01 * (plot['hi'] - plot['lo']),
               f"hov={hov} expect~{expect:.2f} plot={plot}")
            ok('hover label matches price',
               hov['label'] == f"${hov['price']:,.2f}", str(hov))
            ok('hover y matches cursor', abs(hov['y'] - hover_y) < 2,
               f"hov={hov} hover_y={hover_y}")
        candle_px = pg.evaluate("""() => {
          const c = document.querySelector('#ind-canvas');
          const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
          let n = 0;
          for (let i = 0; i < d.length; i += 4) {
            const r = d[i], g = d[i+1], b = d[i+2];
            if ((g > 150 && r < 110 && b < 130) || (r > 190 && g < 110 && b < 110)) n++;
          }
          return n;
        }""")
        ok('hover keeps candles drawn', candle_px > 500, f'candle_px={candle_px}')
        pg.mouse.move(box['x'] + 5, box['y'] - 20)
        pg.wait_for_timeout(400)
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
        spcx_fix = json.load(open(os.path.join(R, 'assets', 'data', 'ta-lines-desk.json'))).get('SPCX', {})
        note = pg.inner_text('#ind-enh-note')
        if spcx_fix.get('levels') or spcx_fix.get('sloped'):
            ok('SPCX drawn matches fixture', drawn is not None and len(drawn.get('levels', [])) == len(spcx_fix.get('levels', [])), str(drawn)[:200])
            ok('SPCX TA note present', 'Trendlines:' in note, note[:160])
        else:
            ok('SPCX no lines', drawn is None, str(drawn)[:200])
            ok('SPCX no-TA note', 'no TA data' in note, note[:160])
        b.close()
    print('END VALUES (rendered):', json.dumps(ends_report))
    if fails:
        print(f'{len(fails)} FAILURES: {fails}')
        raise SystemExit(1)
    print(f'PASS: {len(STOCKS) + len(INDICATORS)} tiles with TA data + ranges/line on TSLA+GOLD + SPCX note + patterns button + post-live review fixes')

if __name__ == '__main__':
    main()
