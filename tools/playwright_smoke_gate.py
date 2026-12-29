#!/usr/bin/env python3
"""Playwright smoke gate: 0 console errors, CLS < 0.10, Escape order.

Serves this checkout locally (or --base-url), stubs every external feed
with the frozen fixtures, and checks /, /compare/, /clock/,
/screener.html and /recap/ at desktop, tablet, phone and Light.
Exit 0 = pass, 1 = gate failure, 2 = setup error.
https://web.dev/articles/cls
"""
import argparse
import functools
import http.server
import json
import os
import sys
import threading
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = ["/", "/compare/", "/clock/", "/screener.html", "/recap/"]
CONFIGS = [
    ("desktop", {"width": 1280, "height": 900}, False),
    ("tablet", {"width": 820, "height": 1180}, False),
    ("phone", {"width": 390, "height": 844}, False),
    ("light", {"width": 1280, "height": 900}, True),
]
CLS_MAX = 0.10
INIT = """
window.__shifts = [];
try {
  new PerformanceObserver((list) => {
    for (const e of list.getEntries()) {
      if (!e.hadRecentInput) {
        const sources = (e.sources || []).map(s => {
          const n = s.node;
          let desc = null;
          if (n) {
            const cls = (typeof n.className === 'string') ? n.className.trim().replace(/\s+/g, '.') : '';
            desc = (n.nodeName || '') + (n.id ? '#' + n.id : '') + (cls ? '.' + cls : '');
          }
          const pr = s.previousRect, cr = s.currentRect;
          return {node: desc,
            prev: pr ? [Math.round(pr.x), Math.round(pr.y), Math.round(pr.width), Math.round(pr.height)] : null,
            cur: cr ? [Math.round(cr.x), Math.round(cr.y), Math.round(cr.width), Math.round(cr.height)] : null};
        });
        window.__shifts.push({v: e.value, t: e.startTime, sources});
      }
    }
  }).observe({type: 'layout-shift', buffered: true});
} catch (err) {}
"""
STATE = """() => {
  const vis = (e) => !!e && !e.hidden && getComputedStyle(e).display !== 'none';
  const dlg = document.querySelector('.bc-w:not(.bc-inline)');
  return {
    dlg: vis(dlg),
    more: vis(document.querySelector('#bcMoreMenu')),
    share: vis(dlg && dlg.querySelector('.ps-share-sheet')),
  };
}"""


def session_cls(shifts):
    best = cur = 0.0
    first = prev = None
    for s in shifts:
        if first is None or s["t"] - prev > 1000 or s["t"] - first > 5000:
            first = s["t"]
            cur = 0.0
        cur += s["v"]
        prev = s["t"]
        best = max(best, cur)
    return best


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve(root):
    srv = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Handler, directory=root))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]


def make_route(base_host, prices, history, worker):
    def route(r):
        url = r.request.url
        host = urllib.parse.urlsplit(url).netloc
        if host == base_host:
            return r.continue_()
        if "cloudflareinsights" in url or url.split("?")[0].endswith(".js"):
            return r.fulfill(status=200, body="",
                             headers={"content-type": "application/javascript",
                                      "access-control-allow-origin": "*"})
        if "/err" in url or "/ev" in url:
            return r.fulfill(status=204, body="")
        body = b"{}"
        if "workers.dev" in url:
            body = worker
        elif "prices.json" in url:
            body = prices
        elif "history.json" in url:
            body = history
        elif "coinbase" in url or "mempool.space/api/blocks" in url:
            body = b"[]"
        return r.fulfill(status=200, body=body,
                         headers={"content-type": "application/json",
                                  "access-control-allow-origin": "*"})
    return route


def escape_order(browser, base, route, name, viewport, problems):
    ctx = browser.new_context(viewport=viewport)
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("**/*", route)
    try:
        page.goto(base + "/", wait_until="load", timeout=30000)
        page.wait_for_timeout(2500)
        page.click("#hdrTick", timeout=10000)
        page.wait_for_timeout(1500)
        st = page.evaluate(STATE)
        if not st["dlg"]:
            problems.append("%s escape: chart dialog did not open" % name)
            return
        page.evaluate(
            "document.querySelector('.bc-w:not(.bc-inline) [data-more]').click()")
        page.wait_for_timeout(500)
        st = page.evaluate(STATE)
        if not (st["dlg"] and st["more"]):
            problems.append("%s escape: More menu did not open %s" % (name, st))
            return
        page.keyboard.press("Escape")
        page.wait_for_timeout(400)
        st = page.evaluate(STATE)
        if not (st["dlg"] and not st["more"]):
            problems.append("%s escape: first Escape must close More only %s"
                            % (name, st))
            return
        page.click(".bc-w:not(.bc-inline) .ps-share-chip", timeout=10000)
        page.wait_for_timeout(1200)
        st = page.evaluate(STATE)
        if not (st["dlg"] and st["share"]):
            problems.append("%s escape: share sheet did not open %s" % (name, st))
            return
        page.keyboard.press("Escape")
        page.wait_for_timeout(400)
        st = page.evaluate(STATE)
        if not (st["dlg"] and not st["share"]):
            problems.append("%s escape: Escape must close share only %s"
                            % (name, st))
            return
        page.keyboard.press("Escape")
        page.wait_for_timeout(1500)
        st = page.evaluate(STATE)
        if st["dlg"]:
            problems.append("%s escape: final Escape must close dialog %s"
                            % (name, st))
    except Exception as e:
        problems.append("%s escape: %s: %s" % (name, type(e).__name__, e))
    finally:
        if errors:
            problems.append("%s escape console errors: %s" % (name, errors[:3]))
        ctx.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("--base-url", default=None)
    ap.add_argument("--settle-ms", type=int, default=2200)
    ap.add_argument("--json-out", default=None)
    args = ap.parse_args(argv)
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:
        print("SMOKE GATE SETUP FAIL playwright not importable: %s" % e)
        return 2
    root = os.path.abspath(args.root)
    prices = open(os.path.join(
        root, "tests/fixtures/prices-2026-11-29.json"), "rb").read()
    history = open(os.path.join(
        root, "tests/fixtures/history-2026-11-29.json"), "rb").read()
    worker = json.dumps({"btc": json.loads(prices)["btc"]}).encode()
    srv = None
    base = args.base_url
    if not base:
        srv, base = serve(root)
    base = base.rstrip("/")
    route = make_route(urllib.parse.urlsplit(base).netloc,
                       prices, history, worker)
    problems = []
    rows = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                for name, viewport, light in CONFIGS:
                    for path in PAGES:
                        ctx = browser.new_context(
                            viewport=viewport,
                            color_scheme="light" if light else "dark")
                        page = ctx.new_page()
                        errors = []
                        failed = []
                        page.on("console", lambda m, errors=errors:
                                errors.append(m.text) if m.type == "error" else None)
                        page.on("pageerror", lambda e, errors=errors:
                                errors.append(str(e)))
                        page.on("response", lambda r, failed=failed:
                                failed.append("%s %s" % (r.status, r.url))
                                if r.status >= 400
                                and urllib.parse.urlsplit(r.url).netloc
                                == urllib.parse.urlsplit(base).netloc else None)
                        page.add_init_script(INIT)
                        page.route("**/*", route)
                        url = base + path + ("?theme=light" if light else "")
                        try:
                            page.goto(url, wait_until="load", timeout=30000)
                            page.wait_for_timeout(args.settle_ms)
                            shifts = page.evaluate("window.__shifts || []")
                            theme = page.evaluate(
                                "document.documentElement.getAttribute('data-theme')")
                        except Exception as e:
                            problems.append("%s %s load failed: %s"
                                            % (name, path, e))
                            ctx.close()
                            continue
                        cls = session_cls(shifts)
                        total = sum(s["v"] for s in shifts)
                        rows.append({"config": name, "path": path,
                                     "cls": round(cls, 4),
                                     "cls_total": round(total, 4),
                                     "shifts": shifts,
                                     "console_errors": errors,
                                     "failed": failed, "theme": theme})
                        print("%s %-16s CLS %.4f (total %.4f) console=%d failed=%d theme=%s"
                              % (name, path, cls, total, len(errors),
                                 len(failed), theme))
                        if cls >= CLS_MAX:
                            problems.append("%s %s CLS %.4f >= %.2f"
                                            % (name, path, cls, CLS_MAX))
                        if errors:
                            problems.append("%s %s console errors: %s"
                                            % (name, path, errors[:3]))
                        if failed:
                            problems.append("%s %s same-origin failures: %s"
                                            % (name, path, failed[:3]))
                        if light and theme != "light":
                            problems.append("%s %s data-theme=%r, want light"
                                            % (name, path, theme))
                        ctx.close()
                escape_order(browser, base, route, "desktop",
                             CONFIGS[0][1], problems)
                escape_order(browser, base, route, "phone",
                             CONFIGS[2][1], problems)
            finally:
                browser.close()
    finally:
        if srv:
            srv.shutdown()
    report = {"ok": not problems, "base": base, "rows": rows,
              "problems": problems}
    if args.json_out:
        with open(args.json_out, "w") as f:
            json.dump(report, f, indent=1)
            f.write("\n")
    for p in problems:
        print("FAIL " + p)
    print("SMOKE GATE %s pages=%d problems=%d"
          % ("OK" if not problems else "FAIL", len(rows), len(problems)))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
