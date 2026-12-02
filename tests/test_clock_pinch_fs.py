#!/usr/bin/env python3
"""Clock chart on iPad: pinch-to-zoom + the pill-drag full-screen fix
(site-launch-pinch-to-zoom-r3, 2 Dec 2026).

Headless Chromium at an iPad-sized viewport (820x1180, hasTouch, isMobile),
real touch input through CDP Input.dispatchTouchEvent (so pointer + touch
events are trusted and carry user activation). The Fullscreen API does
not work headless, so it is stubbed: requestFullscreen / exitFullscreen /
fullscreenElement / fullscreenchange, and window.__fsBrowserExit() plays
the browser leaving full screen by itself (the iPad swipe). Each
requestFullscreen call records navigator.userActivation.isActive, so the
re-entry is checked to run inside a gesture.

Part F (clock/clock-v4.js, always runs):
  F1 mid-drag browser exit keeps chart mode, re-enters on the pointerup
  F2 pointercancel then exit inside the grace window: kept, re-entered
     when the finger lifts
  F3 pointercancel then exit AFTER the grace window: normal exit
  F4 browser exit with no drag (system X / swipe): normal exit, no re-entry
  F5 Esc: exit, no re-entry
  F6 pending re-entry + finger lifts on Exit: no re-entry, exits
  F7 mouse drag + exit (desktop Esc mid-drag): exits at drag end
Part Z (pinch-to-zoom; runs when the panel exposes window.__BTC_ZOOM,
otherwise prints SKIP and counts nothing):
  Z1 two-finger spread zooms in, the zoom readout shows
  Z2 a huge spread clamps at ZOOM_MINPTS (5) visible points
  Z3 two-finger pinch back out returns to the full range
  Z4 re-clicking the active range pill resets the zoom (Sunil, 1 Dec)
  Z5 pinch inside full-screen chart mode on iPad zooms too
Serves this checkout on localhost (or takes a base URL argv[1] and a shots
dir argv[2], as run_all.sh does); stubs the live-price and candle feeds.
"""
import json, math, os, sys, threading, functools, http.server, socketserver, urllib.parse, datetime as dt, time
from pathlib import Path

R = Path(__file__).resolve().parents[1]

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
FIXED = dt.datetime(2026, 12, 2, 20, tzinfo=dt.timezone.utc)
IPAD_UA = ('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 '
           '(KHTML, like Gecko) Version/18.0 Safari/605.1.15')
fails, n, skips = [], 0, []
U = ''

def chk(name, ok, detail=''):
    global n
    n += 1
    print('ok' if ok else 'FAIL', name, '' if ok else str(detail)[:240], flush=True)
    if not ok:
        fails.append(name)

def coinbase(route):
    u = urllib.parse.urlparse(route.request.url); q = urllib.parse.parse_qs(u.query)
    if 'spot' in u.path:
        return route.fulfill(status=200, content_type='application/json', body=json.dumps({'data': {'amount': '91500.00', 'currency': 'USD'}}))
    g = int(q.get('granularity', ['86400'])[0]); end = int(FIXED.timestamp())
    rows, t = [], end - end % g
    while len(rows) < 300:
        o = 91500 + 900 * math.sin(t / g / 5.0); c = o + 350 * math.cos(t / g / 3.0)
        rows.append([t, min(o, c) - 120, max(o, c) + 120, o, c, 10]); t -= g
    route.fulfill(status=200, content_type='application/json', body=json.dumps(rows))

def handler(route):
    url = route.request.url
    # never let the error / event beacons leave the box
    _path = urllib.parse.urlparse(url).path
    if _path.endswith('/ev') or _path.endswith('/err') or 'cloudflareinsights' in url or 'beacon.min.js' in url:
        return route.abort()
    if 'ta-lines.json' in url:
        return route.fulfill(status=404, content_type='application/json', body='{}')
    if 'coinbase.com' in url: return coinbase(route)
    if 'paperstreet-quotes' in url:
        return route.fulfill(status=200, content_type='application/json', body=json.dumps({'btc': {'usd': 91500, 'chg24h': 1.2}}))
    if 'coingecko.com' in url:
        if 'simple/price' in url:
            return route.fulfill(status=200, content_type='application/json', body=json.dumps({'bitcoin': {'usd': 91500, 'usd_24h_change': 1.2}}))
        return route.fulfill(status=200, content_type='application/json', body=json.dumps({'prices': [[int(FIXED.timestamp() * 1000) - i * 900000, 91500 + 40 * math.sin(i / 6.0) + i] for i in range(96, 0, -1)]}))
    if not url.startswith(U): return route.abort()
    route.continue_()

FS_STUB = r"""
(() => {
  let fsEl = null; window.__fsReq = []; window.__fsExitCalls = 0;
  const fire = () => document.dispatchEvent(new Event('fullscreenchange'));
  Object.defineProperty(Document.prototype, 'fullscreenElement', { configurable: true, get() { return fsEl; } });
  Object.defineProperty(Document.prototype, 'fullscreenEnabled', { configurable: true, get() { return true; } });
  Element.prototype.requestFullscreen = function () {
    const ua = navigator.userActivation;
    window.__fsReq.push({ active: ua ? ua.isActive : null, t: Date.now(), ev: (window.event && window.event.type) || null });
    fsEl = this; setTimeout(fire, 0); return Promise.resolve();
  };
  Document.prototype.exitFullscreen = function () { window.__fsExitCalls++; fsEl = null; setTimeout(fire, 0); return Promise.resolve(); };
  /* the browser leaving full screen by itself (iPad swipe / system X) */
  window.__fsBrowserExit = () => { fsEl = null; fire(); };
  /* last pointerdown id on the pill, for a synthetic pointercancel */
  document.addEventListener('pointerdown', e => { window.__lastPid = e.pointerId; window.__lastPtype = e.pointerType; }, true);
})();
"""

def open_page(b, ipad=True, light=False):
    if ipad:
        ctx = b.new_context(viewport={'width': 820, 'height': 1180}, has_touch=True, is_mobile=True,
                            device_scale_factor=2, user_agent=IPAD_UA, reduced_motion='reduce',
                            color_scheme='light' if light else 'dark')
    else:
        ctx = b.new_context(viewport={'width': 1280, 'height': 800}, reduced_motion='reduce')
    ctx.route('**/*', handler)
    ctx.add_init_script(FS_STUB)
    pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append('pageerror: ' + str(e)))
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text and 'ERR_FAILED' not in m.text else None)
    pg.clock.install(time=FIXED)   # time still flows (the grace window needs it)
    pg.goto(U + 'clock/index.html', wait_until='networkidle')
    if light:
        pg.evaluate("document.documentElement.setAttribute('data-theme','light')")
    pg.wait_for_selector('#bcC', timeout=10000)
    pg.wait_for_timeout(1500)
    cdp = ctx.new_cdp_session(pg) if ipad else None
    return ctx, pg, errs, cdp

def touch(cdp, kind, pts):
    cdp.send('Input.dispatchTouchEvent', {'type': kind,
             'touchPoints': [{'x': x, 'y': y, 'id': i, 'radiusX': 2, 'radiusY': 2, 'force': 1} for i, (x, y) in pts]})

def centre(pg, sel):
    return pg.evaluate("(s)=>{const r=document.querySelector(s).getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2];}", sel)

def st(pg):
    return pg.evaluate("""() => ({mode: window.__psClockFs.mode(), pending: window.__psClockFs.fsRestorePending(),
      fs: !!document.fullscreenElement, req: window.__fsReq.slice(), chart: document.documentElement.classList.contains('v4-fs-chart')})""")

def enter_chart(pg):
    pg.evaluate("window.__psClockFs.enter('chart')"); pg.wait_for_timeout(500)

def fresh(pg):
    pg.evaluate("window.__psClockFs.exit(); window.__fsReq.length = 0;"); pg.wait_for_timeout(300)

def pill_drag_start(pg, cdp):
    x, y = centre(pg, '#pxPill')
    touch(cdp, 'touchStart', [(0, (x, y))]); pg.wait_for_timeout(60)
    for k in range(1, 6):
        touch(cdp, 'touchMove', [(0, (x + 12 * k, y + 8 * k))]); pg.wait_for_timeout(30)
    return x + 60, y + 40

def part_f(b, shots):
    ctx, pg, errs, cdp = open_page(b)
    try:
        chk('F0 iPad 820x1180: page treats it as iPad (Macintosh UA + touch)',
            pg.evaluate("navigator.userAgent.indexOf('Macintosh')>=0 && navigator.maxTouchPoints>0"))
        # F1
        enter_chart(pg); s = st(pg)
        chk('F1 enter chart: native fs on, chart mode', s['fs'] and s['mode'] == 'chart', s)
        pg.evaluate("window.__fsReq.length = 0")
        ex, ey = pill_drag_start(pg, cdp)
        chk('F1 drag in progress', pg.evaluate("document.getElementById('pxPill').classList.contains('dragging')"))
        pg.evaluate("window.__fsBrowserExit()"); pg.wait_for_timeout(100); s = st(pg)
        chk('F1 browser exit mid-drag: chart mode kept', s['mode'] == 'chart' and s['chart'], s)
        chk('F1 browser exit mid-drag: re-entry pending, not yet requested', s['pending'] and not s['req'] and not s['fs'], s)
        pg.screenshot(path=str(shots / 'fs-F1-middrag-exit-kept.png'))
        touch(cdp, 'touchEnd', []); pg.wait_for_timeout(200); s = st(pg)
        chk('F1 pointerup: requestFullscreen called once', len(s['req']) == 1, s['req'])
        chk('F1 pointerup: called with user activation', bool(s['req'] and s['req'][0]['active']), s['req'])
        chk('F1 pointerup: native fs back, chart mode, nothing pending', s['fs'] and s['mode'] == 'chart' and not s['pending'], s)
        pg.screenshot(path=str(shots / 'fs-F1-reentered-on-pointerup.png'))
        # F2: pointercancel, then the exit inside the grace window
        pg.evaluate("window.__fsReq.length = 0")
        pill_drag_start(pg, cdp)
        pg.evaluate("document.getElementById('pxPill').dispatchEvent(new PointerEvent('pointercancel',{pointerId:window.__lastPid,pointerType:'touch',bubbles:true}))")
        pg.wait_for_timeout(250)
        pg.evaluate("window.__fsBrowserExit()"); pg.wait_for_timeout(100); s = st(pg)
        chk('F2 cancel then exit within %dms: chart mode kept, re-entry pending' % pg.evaluate("window.__psClockFs.graceMs"),
            s['mode'] == 'chart' and s['pending'] and not s['fs'], s)
        touch(cdp, 'touchEnd', []); pg.wait_for_timeout(200); s = st(pg)
        chk('F2 finger lifts: re-entered with activation', s['fs'] and len(s['req']) == 1 and s['req'][0]['active'] and not s['pending'], s)
        # F2b: the restore waits for the NEXT pointerup when the lift sends nothing
        pg.evaluate("window.__fsReq.length = 0")
        pill_drag_start(pg, cdp)
        pg.evaluate("document.getElementById('pxPill').dispatchEvent(new PointerEvent('pointercancel',{pointerId:window.__lastPid,pointerType:'touch',bubbles:true}))")
        # the cancelled finger lifts; Chromium still sends pointerup/touchend for it, so drop those here
        pg.evaluate("window.__swallow = e => { e.stopImmediatePropagation(); }; window.addEventListener('pointerup', window.__swallow, true); window.addEventListener('touchend', window.__swallow, true);")
        touch(cdp, 'touchEnd', []); pg.wait_for_timeout(100)
        pg.evaluate("window.removeEventListener('pointerup', window.__swallow, true); window.removeEventListener('touchend', window.__swallow, true);")
        pg.evaluate("window.__fsBrowserExit()"); pg.wait_for_timeout(100); s = st(pg)
        chk('F2b cancel, lift, exit within grace: pending, still chart mode', s['pending'] and s['mode'] == 'chart' and not s['req'], s)
        bx, by = centre(pg, '.bc-box')
        touch(cdp, 'touchStart', [(0, (bx, by + 120))]); touch(cdp, 'touchEnd', []); pg.wait_for_timeout(200); s = st(pg)
        chk('F2b next tap (pointerup): re-entered with activation', s['fs'] and len(s['req']) == 1 and s['req'][0]['active'], s)
        # F3: pointercancel, exit after the grace window = a real exit
        pg.evaluate("window.__fsReq.length = 0")
        pill_drag_start(pg, cdp)
        pg.evaluate("document.getElementById('pxPill').dispatchEvent(new PointerEvent('pointercancel',{pointerId:window.__lastPid,pointerType:'touch',bubbles:true}))")
        touch(cdp, 'touchEnd', [])
        pg.wait_for_timeout(pg.evaluate("window.__psClockFs.graceMs") + 400)
        pg.evaluate("window.__fsBrowserExit()"); pg.wait_for_timeout(200); s = st(pg)
        chk('F3 exit after the grace window: chart mode off, no re-entry', s['mode'] is None and not s['pending'] and not s['req'], s)
        touch(cdp, 'touchStart', [(0, (bx, by))]); touch(cdp, 'touchEnd', []); pg.wait_for_timeout(200); s = st(pg)
        chk('F3 a later tap does not re-enter', not s['req'] and not s['fs'], s)
        # F4: system exit with no drag
        fresh(pg); enter_chart(pg); pg.evaluate("window.__fsReq.length = 0")
        pg.evaluate("window.__fsBrowserExit()"); pg.wait_for_timeout(200); s = st(pg)
        chk('F4 browser exit with no drag: exits at once, nothing pending', s['mode'] is None and not s['pending'], s)
        touch(cdp, 'touchStart', [(0, (bx, by))]); touch(cdp, 'touchEnd', []); pg.wait_for_timeout(200); s = st(pg)
        chk('F4 a later tap does not re-enter', not s['req'], s)
        # F5: Esc
        enter_chart(pg); pg.evaluate("window.__fsReq.length = 0")
        pg.keyboard.press('Escape'); pg.wait_for_timeout(300); s = st(pg)
        chk('F5 Esc exits, no re-entry', s['mode'] is None and not s['fs'] and not s['req'], s)
        # F6: pending, finger lifts on Exit
        enter_chart(pg); pg.evaluate("window.__fsReq.length = 0")
        pill_drag_start(pg, cdp)
        pg.evaluate("document.getElementById('pxPill').dispatchEvent(new PointerEvent('pointercancel',{pointerId:window.__lastPid,pointerType:'touch',bubbles:true}))")
        pg.evaluate("window.__swallow = e => { e.stopImmediatePropagation(); }; window.addEventListener('pointerup', window.__swallow, true); window.addEventListener('touchend', window.__swallow, true);")
        touch(cdp, 'touchEnd', []); pg.wait_for_timeout(100)
        pg.evaluate("window.removeEventListener('pointerup', window.__swallow, true); window.removeEventListener('touchend', window.__swallow, true);")
        pg.evaluate("window.__fsBrowserExit()"); pg.wait_for_timeout(100)
        chk('F6 setup: re-entry pending', st(pg)['pending'])
        xx, xy = centre(pg, '.v4-fs-exit')
        touch(cdp, 'touchStart', [(0, (xx, xy))]); touch(cdp, 'touchEnd', []); pg.wait_for_timeout(400); s = st(pg)
        chk('F6 lift on Exit: no re-entry, full-screen mode exits', not s['req'] and s['mode'] is None and not s['pending'], s)
        chk('F (iPad): no console errors', not errs, '; '.join(errs[:3]))
    except Exception as e:
        chk('F iPad fs restore', False, repr(e)[:240])
    ctx.close()
    # F7: desktop mouse drag + exit = deliberate
    ctx, pg, errs, _ = open_page(b, ipad=False)
    try:
        enter_chart(pg); pg.evaluate("window.__fsReq.length = 0")
        x, y = centre(pg, '#pxPill')
        pg.mouse.move(x, y); pg.mouse.down(); pg.mouse.move(x + 40, y + 30, steps=4)
        pg.evaluate("window.__fsBrowserExit()"); pg.wait_for_timeout(100)
        chk('F7 mouse drag: mode kept until the button is up', st(pg)['mode'] == 'chart')
        pg.mouse.up(); pg.wait_for_timeout(300); s = st(pg)
        chk('F7 mouse drag: exits at drag end, no re-entry', s['mode'] is None and not s['req'], s)
        chk('F7 desktop: no console errors', not errs, '; '.join(errs[:3]))
    except Exception as e:
        chk('F7 desktop mouse', False, repr(e)[:240])
    ctx.close()

def zst(pg):
    return pg.evaluate("""() => { const z = window.__BTC_ZOOM, s = z.state(), g = z.geom();
      const n = g ? g.n : 0; const zb = document.getElementById('bcZoom'); const ro = document.getElementById('bcZoomRo');
      return {f0: s.f0, f1: s.f1, n: n, span: n ? (s.f1 - s.f0) * (n - 1) : null, full: z.isFull(),
              btns: zb ? getComputedStyle(zb).display : null, ro: ro ? ro.textContent : null}; }""")

def pinch(pg, cdp, cx, cy, d0, d1, steps=8):
    touch(cdp, 'touchStart', [(0, (cx - d0 / 2, cy)), (1, (cx + d0 / 2, cy))]); pg.wait_for_timeout(40)
    for k in range(1, steps + 1):
        d = d0 + (d1 - d0) * k / steps
        touch(cdp, 'touchMove', [(0, (cx - d / 2, cy)), (1, (cx + d / 2, cy))]); pg.wait_for_timeout(30)
    touch(cdp, 'touchEnd', []); pg.wait_for_timeout(350)

def part_z(b, shots, light=False):
    tag = 'light' if light else 'dark'
    ctx, pg, errs, cdp = open_page(b, light=light)
    try:
        if not pg.evaluate("!!window.__BTC_ZOOM"):
            skips.append('Z pinch-to-zoom (' + tag + '): panel has no window.__BTC_ZOOM in this build')
            print('SKIP Z pinch-to-zoom (%s): this build has no zoom in btcchart-panel.js' % tag); ctx.close(); return
        pg.click('#bcRg [data-r="1M"]'); pg.wait_for_timeout(1200)
        cx, cy = centre(pg, '#bcC')
        z = zst(pg)
        chk('Z0 %s 1M: starts at the full range' % tag, z['full'] and z['n'] > 10, z)
        pinch(pg, cdp, cx, cy, 80, 240); z = zst(pg)
        chk('Z1 %s spread 80->240px zooms in (~3x)' % tag, not z['full'] and 2.0 < (z['n'] - 1) / z['span'] < 4.0, z)
        chk('Z1 %s zoom controls + readout show' % tag, z['btns'] == 'flex' and '\u00d7' in (z['ro'] or ''), z)
        pg.screenshot(path=str(shots / ('pinch-Z1-zoomed-in-%s.png' % tag)))
        pinch(pg, cdp, cx, cy, 30, 700); pinch(pg, cdp, cx, cy, 30, 700); z = zst(pg)
        chk('Z2 %s huge spreads clamp at ZOOM_MINPTS=5 points (span 4)' % tag, z['span'] is not None and abs(z['span'] - 4) < 1e-6, z)
        # the window is fractional, so a 4-unit span can touch 5 or 6 whole points; never fewer than 5
        import re as _re
        _m = _re.search(r'(\d+)/(\d+)', z['ro'] or '')
        chk('Z2 %s readout: never fewer than 5 visible points (5 or 6 at the clamp)' % tag, bool(_m) and 5 <= int(_m.group(1)) <= 6, z)
        pg.screenshot(path=str(shots / ('pinch-Z2-min-points-clamp-%s.png' % tag)))
        for _ in range(4):
            pinch(pg, cdp, cx, cy, 600, 40)
        z = zst(pg)
        chk('Z3 %s pinch back out returns to the full range, controls hide' % tag, z['full'] and z['btns'] == 'none', z)
        pinch(pg, cdp, cx, cy, 80, 300); z = zst(pg)
        chk('Z4 %s setup: zoomed in again' % tag, not z['full'], z)
        pg.click('#bcRg [data-r="1M"]'); pg.wait_for_timeout(600); z = zst(pg)
        chk('Z4 %s re-click the active 1M pill resets the zoom' % tag, z['full'] and z['btns'] == 'none', z)
        pg.screenshot(path=str(shots / ('pinch-Z4-reclick-reset-%s.png' % tag)))
        # Z5: full-screen chart mode on iPad
        pg.evaluate("window.__psClockFs.enter('chart')"); pg.wait_for_timeout(900)
        cx, cy = centre(pg, '#bcC')
        pinch(pg, cdp, cx, cy, 100, 300); z = zst(pg)
        chk('Z5 %s full-screen chart: pinch zooms' % tag, not z['full'], z)
        chk('Z5 %s full-screen chart: pinch did not exit full screen' % tag, st(pg)['mode'] == 'chart')
        pg.screenshot(path=str(shots / ('pinch-Z5-fullscreen-zoomed-%s.png' % tag)))
        pg.evaluate("window.__psClockFs.exit()"); pg.wait_for_timeout(300)
        chk('Z %s: no console errors' % tag, not errs, '; '.join(errs[:3]))
    except Exception as e:
        chk('Z pinch %s' % tag, False, repr(e)[:240])
    ctx.close()

def main():
    global U
    srv = None
    if len(sys.argv) > 1 and sys.argv[1]:
        U = sys.argv[1].rstrip('/') + '/'
    else:
        class Q(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a): pass
        srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(Q, directory=str(R))); srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        U = 'http://127.0.0.1:%d/' % srv.server_address[1]
    shots = Path(sys.argv[2]) if len(sys.argv) > 2 else R / 'handback' / 'pinch'
    shots.mkdir(parents=True, exist_ok=True)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        launch = {'executable_path': CHROME} if CHROME else {}
        b = p.chromium.launch(**launch)
        part_f(b, shots)
        part_z(b, shots)
        part_z(b, shots, light=True)
        b.close()
    for s in skips: print('SKIPPED:', s)
    print('CLOCK PINCH/FS:', ('PASS (%d checks%s)' % (n, ', %d skipped parts' % len(skips) if skips else '')) if not fails else 'FAIL (%d/%d)' % (len(fails), n))
    sys.exit(1 if fails else 0)

if __name__ == '__main__':
    main()
