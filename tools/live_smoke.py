#!/usr/bin/env python3
"""Post-merge live page smoke check for PaperStreet (read-only, alert-ready).

Run AFTER a merge has had time to deploy (GitHub Pages), e.g.:

    python3 tools/live_smoke.py                      # live site, browser if available
    python3 tools/live_smoke.py --browser always     # fail if Playwright/Chromium missing
    python3 tools/live_smoke.py --base-url http://127.0.0.1:8781 --browser never
    python3 tools/live_smoke.py --wait-seconds 60 --retries 2 --json-out smoke.json

What it checks, for each PUBLIC page below (plus the latest recap month
discovered from sitemap.xml):

  * HTTP status is 200 (after redirects) and the final URL stays on the
    same host;
  * the HTML <title> contains "Paperstreet BTC" and every key marker for
    the page is present in the served HTML;
  * with a browser: the rendered title/markers are present, there are no
    uncaught page errors, no console errors (minus a narrow allowlist),
    and no same-origin response with status >= 400. Third-party failures
    are warnings, not failures -- a dead CDN/font must not page anyone
    for a site that still renders.

Every request carries ?ps-self=1 so smoke traffic is excluded from
Cloudflare Web Analytics (the site's self-exclusion switch, PR #76).

The hidden video page is NEVER checked: any path containing "video",
plus /me/ and /custom/ (not in the sitemap/nav), is on a hard deny list
and asking for one is a usage error. This tool only issues GETs. It
never merges, reverts, deploys, or writes anything except the optional
--json-out file and a $GITHUB_STEP_SUMMARY append in Actions.

Alert-ready output:
  * first stdout line is `SMOKE OK ...` or `SMOKE FAIL ...` (grep-able);
  * one line per page: `PASS|FAIL <path> status=<n> ms=<n> [problems]`;
  * `--format json` (or --json-out) emits the full machine-readable
    report: {ok, base_url, checked_at, pages:[{path,url,status,ms,
    title,problems,warnings,console_errors,page_errors,failed_requests}]};
  * in GitHub Actions (or with --annotations) failures also print
    ::error:: lines and the summary is appended to $GITHUB_STEP_SUMMARY,
    so a failed run is itself the alert. There is deliberately NO
    auto-rollback: a failure means "tell Sunil", and the prepared
    revert path is tools/prepare_revert.py, which needs his approval.

Exit codes: 0 = all pages pass, 1 = smoke failure (site problem),
2 = usage/setup error (bad args, denied page, --browser always but
Playwright/Chromium unavailable). Stdlib only; Playwright is optional
unless --browser always.
"""
import argparse
import datetime as dt
import html as html_mod
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_BASE = "https://paperstreetbtc.com"
USER_AGENT = "paperstreet-live-smoke/1 (+ps-self=1; read-only)"

# Public pages only (sitemap.xml + main nav). Markers are stable,
# server-rendered strings/ids -- present in HTML before any JS runs, so
# the HTTP layer alone catches a blank/broken deploy.
PAGES = [
    {"path": "/", "markers": ["Paperstreet BTC", 'id="tracker"', 'id="sleeves"']},
    {"path": "/compare/", "markers": ["Paperstreet BTC", 'id="pvChart"', 'id="calculator"']},
    {"path": "/clock/", "markers": ["Paperstreet BTC", 'id="price"', 'id="hero"']},
    {"path": "/screener.html", "markers": ["The Desk", 'id="screener-body"', 'id="indicators-body"']},
    {"path": "/recap/", "markers": ["Monthly recaps", 'id="list"']},
]
RECAP_MONTH_MARKERS = ["Recap", "Paperstreet BTC"]

# Never smoke these: the hidden maple-leaf video page and non-public
# utility pages. Substring match on the path, case-insensitive.
DENY_SUBSTRINGS = ("video", "/me/", "/custom/", "/handback/", "/proposals/")

# Console errors matching these are warnings, not failures. Keep this
# list narrow and justified; --allow-console adds more per run.
DEFAULT_CONSOLE_ALLOW = [
    r"cloudflareinsights\.com",   # analytics beacon blocked/absent is fine (ps-self)
    r"favicon\.ico.*404",         # browsers probe; pages link their own icons
]

TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
RECAP_MONTH_RE = re.compile(r"/recap/(\d{4}-\d{2})/")


def denied(path):
    p = path.lower()
    return any(d in p for d in DENY_SUBSTRINGS)


def with_ps_self(url):
    """Return url with ps-self=1 set (replacing any existing value)."""
    parts = urllib.parse.urlsplit(url)
    q = [(k, v) for k, v in urllib.parse.parse_qsl(parts.query) if k != "ps-self"]
    q.append(("ps-self", "1"))
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(q)))


def page_url(base, path):
    return with_ps_self(urllib.parse.urljoin(base.rstrip("/") + "/", path.lstrip("/")))


def latest_recap_path(sitemap_text):
    months = sorted(set(RECAP_MONTH_RE.findall(sitemap_text or "")))
    return "/recap/%s/" % months[-1] if months else None


def fetch(url, timeout):
    """GET url; return (status, final_url, text). HTTP errors are data."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(2_000_000)
            return r.status, r.geturl(), body.decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        body = e.read(200_000) if e.fp else b""
        return e.code, e.geturl() or url, body.decode("utf-8", "replace")


def check_http(base, page, timeout):
    url = page_url(base, page["path"])
    t0 = time.monotonic()
    result = {"path": page["path"], "url": url, "status": None, "ms": None,
              "title": None, "problems": [], "warnings": [],
              "console_errors": [], "page_errors": [], "failed_requests": []}
    try:
        status, final_url, text = fetch(url, timeout)
    except Exception as e:  # DNS/connect/TLS/timeout: a smoke failure
        result["ms"] = int((time.monotonic() - t0) * 1000)
        result["problems"].append("fetch failed: %s: %s" % (type(e).__name__, e))
        return result
    result["ms"] = int((time.monotonic() - t0) * 1000)
    result["status"] = status
    if status != 200:
        result["problems"].append("HTTP %s (expected 200)" % status)
    base_host = urllib.parse.urlsplit(base).netloc
    final_host = urllib.parse.urlsplit(final_url).netloc
    if base_host and final_host and base_host != final_host:
        result["problems"].append("redirected off-host to %s" % final_url)
    m = TITLE_RE.search(text or "")
    result["title"] = html_mod.unescape(m.group(1).strip()) if m else None
    if not result["title"]:
        result["problems"].append("no <title> in served HTML")
    elif "paperstreet" not in result["title"].lower():
        result["problems"].append("title %r does not mention Paperstreet" % result["title"])
    for marker in page["markers"]:
        if marker not in text:
            result["problems"].append("marker missing from HTML: %s" % marker)
    if len(text) < 500:
        result["problems"].append("suspiciously small HTML body (%d chars)" % len(text))
    return result


def _proxy_from_env():
    """Chromium proxy from HTTPS_PROXY/HTTP_PROXY (sandbox egress).

    Returns a Playwright proxy dict or None. Credentials are passed to
    Chromium only, never printed. In GitHub Actions these are unset.
    """
    raw = (os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
           or os.environ.get("HTTP_PROXY") or os.environ.get("http_proxy"))
    if not raw:
        return None
    parts = urllib.parse.urlsplit(raw if "://" in raw else "http://" + raw)
    if not parts.hostname:
        return None
    proxy = {"server": "%s://%s%s" % (parts.scheme or "http", parts.hostname,
                                      ":%d" % parts.port if parts.port else "")}
    bypass = os.environ.get("NO_PROXY") or os.environ.get("no_proxy") or ""
    hosts = [h.strip() for h in bypass.split(",") if h.strip()]
    for h in ("127.0.0.1", "localhost"):
        if h not in hosts:
            hosts.append(h)
    proxy["bypass"] = ",".join(hosts)
    if parts.username:
        proxy["username"] = urllib.parse.unquote(parts.username)
    if parts.password:
        proxy["password"] = urllib.parse.unquote(parts.password)
    return proxy


def browser_available():
    try:
        import playwright.sync_api  # noqa: F401
        return True
    except Exception:
        return False


def check_browser(base, pages, results, timeout_ms, settle_ms, allow_res):
    """Fill console/page-error/failed-request fields in results in place.

    Returns None on success, or an error string if the browser could not
    run at all (caller decides whether that is fatal).
    """
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:
        return "playwright not importable: %s" % e
    base_host = urllib.parse.urlsplit(base).netloc
    by_path = {r["path"]: r for r in results}
    try:
        with sync_playwright() as pw:
            proxy = _proxy_from_env()
            browser = pw.chromium.launch(proxy=proxy) if proxy else pw.chromium.launch()
            try:
                for page in pages:
                    r = by_path[page["path"]]
                    ctx = browser.new_context(user_agent=USER_AGENT)
                    pg = ctx.new_page()
                    pg.set_default_timeout(timeout_ms)
                    console, page_errors, failed = [], [], []

                    def on_console(msg, console=console):
                        if msg.type == "error":
                            console.append(msg.text[:500])

                    def on_page_error(err, page_errors=page_errors):
                        page_errors.append(str(err)[:500])

                    def on_response(resp, failed=failed):
                        if resp.status >= 400:
                            failed.append({"url": resp.url[:300], "status": resp.status})

                    def on_request_failed(req, failed=failed):
                        failed.append({"url": req.url[:300], "status": None,
                                       "error": (req.failure or "")[:200]})

                    pg.on("console", on_console)
                    pg.on("pageerror", on_page_error)
                    pg.on("response", on_response)
                    pg.on("requestfailed", on_request_failed)
                    try:
                        pg.goto(r["url"], wait_until="load", timeout=timeout_ms)
                        if settle_ms:
                            pg.wait_for_timeout(settle_ms)
                        title = pg.title()
                        if title and "paperstreet" not in title.lower():
                            r["problems"].append("rendered title %r" % title)
                        body_text = pg.evaluate("() => document.body ? document.body.innerText.length : 0")
                        if not body_text:
                            r["problems"].append("rendered body is empty")
                    except Exception as e:
                        first = str(e).splitlines()[0] if str(e) else ""
                        r["problems"].append("browser load failed: %s: %s"
                                              % (type(e).__name__, first[:300]))
                    finally:
                        ctx.close()
                    for text in console:
                        if any(rx.search(text) for rx in allow_res):
                            r["warnings"].append("console (allowlisted): %s" % text)
                        else:
                            r["console_errors"].append(text)
                    r["page_errors"] = page_errors
                    for f in failed:
                        host = urllib.parse.urlsplit(f["url"]).netloc
                        if host == base_host:
                            r["failed_requests"].append(f)
                        else:
                            r["warnings"].append("third-party request failed: %s %s"
                                                  % (f.get("status"), f["url"]))
                    if r["console_errors"]:
                        r["problems"].append("%d console error(s)" % len(r["console_errors"]))
                    if r["page_errors"]:
                        r["problems"].append("%d uncaught page error(s)" % len(r["page_errors"]))
                    if r["failed_requests"]:
                        r["problems"].append("%d same-origin failed request(s)"
                                              % len(r["failed_requests"]))
            finally:
                browser.close()
    except Exception as e:
        return "browser run failed: %s: %s" % (type(e).__name__, e)
    return None


def discover_pages(base, timeout, include_latest_recap, extra_paths):
    pages = [dict(p) for p in PAGES]
    warnings = []
    if include_latest_recap:
        try:
            status, _final, text = fetch(page_url(base, "/sitemap.xml"), timeout)
            latest = latest_recap_path(text) if status == 200 else None
            if latest:
                pages.append({"path": latest, "markers": list(RECAP_MONTH_MARKERS)})
            else:
                warnings.append("latest recap month not discovered (sitemap HTTP %s)" % status)
        except Exception as e:
            warnings.append("sitemap fetch failed: %s" % e)
    for path in extra_paths:
        if not path.startswith("/"):
            path = "/" + path
        pages.append({"path": path, "markers": ["Paperstreet BTC"]})
    return pages, warnings


def run_once(base, timeout, browser_mode, settle_ms, allow_res,
             include_latest_recap, extra_paths):
    pages, warnings = discover_pages(base, timeout, include_latest_recap, extra_paths)
    results = [check_http(base, p, timeout) for p in pages]
    browser_error = None
    if browser_mode != "never":
        if browser_available():
            browser_error = check_browser(base, pages, results,
                                          int(timeout * 1000), settle_ms, allow_res)
        else:
            browser_error = "playwright not importable"
        if browser_error and browser_mode == "always":
            return None, browser_error, warnings
        if browser_error:
            warnings.append("browser checks skipped: %s" % browser_error)
    ok = all(not r["problems"] for r in results)
    report = {
        "ok": ok,
        "base_url": base,
        "checked_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "browser": browser_mode != "never" and not browser_error,
        "warnings": warnings,
        "pages": results,
    }
    return report, None, warnings


def summary_lines(report):
    pages = report["pages"]
    failed = [p for p in pages if p["problems"]]
    head = "SMOKE %s base=%s pages=%d failed=%d at=%s" % (
        "OK" if report["ok"] else "FAIL", report["base_url"],
        len(pages), len(failed), report["checked_at"])
    lines = [head]
    for p in pages:
        line = "%s %s status=%s ms=%s" % (
            "FAIL" if p["problems"] else "PASS", p["path"], p["status"], p["ms"])
        if p["problems"]:
            line += " :: " + "; ".join(p["problems"])
        lines.append(line)
        for ce in p["console_errors"]:
            lines.append("  console: %s" % ce)
        for pe in p["page_errors"]:
            lines.append("  pageerror: %s" % pe)
        for fr in p["failed_requests"]:
            lines.append("  failed-request: %s %s" % (fr.get("status"), fr["url"]))
    for w in report["warnings"]:
        lines.append("WARN %s" % w)
    if not report["ok"]:
        lines.append("NEXT: alert Sunil with this output. Do NOT auto-revert; "
                     "a revert PR needs Sunil's approval "
                     "(tools/prepare_revert.py).")
    return lines


def emit(report, fmt, annotations):
    lines = summary_lines(report)
    if fmt == "json":
        print(json.dumps(report, indent=2))
    else:
        for line in lines:
            print(line)
    if annotations:
        for p in report["pages"]:
            for prob in p["problems"]:
                print("::error title=PaperStreet smoke %s::%s" % (p["path"], prob))
        for w in report["warnings"]:
            print("::warning title=PaperStreet smoke::%s" % w)
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        try:
            with open(summary_path, "a", encoding="utf-8") as f:
                f.write("## PaperStreet live smoke: %s\n\n```\n%s\n```\n"
                        % ("OK" if report["ok"] else "FAIL", "\n".join(lines)))
        except OSError:
            pass


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base-url", default=os.environ.get("PS_SMOKE_BASE", DEFAULT_BASE))
    ap.add_argument("--browser", choices=("auto", "always", "never"), default="auto")
    ap.add_argument("--timeout", type=float, default=20.0, help="per-request seconds")
    ap.add_argument("--settle-ms", type=int, default=1500,
                    help="browser wait after load for async errors")
    ap.add_argument("--wait-seconds", type=float, default=0,
                    help="sleep before first check (Pages propagation)")
    ap.add_argument("--retries", type=int, default=1,
                    help="extra full attempts if a check fails (propagation)")
    ap.add_argument("--retry-delay", type=float, default=20.0)
    ap.add_argument("--no-latest-recap", action="store_true")
    ap.add_argument("--page", action="append", default=[],
                    help="extra public path to check (repeatable)")
    ap.add_argument("--allow-console", action="append", default=[],
                    help="regex for console errors to downgrade to warnings")
    ap.add_argument("--format", choices=("text", "json"), default="text")
    ap.add_argument("--json-out", default=None, help="also write JSON report here")
    ap.add_argument("--annotations", action="store_true",
                    help="print GitHub ::error::/::warning:: lines")
    args = ap.parse_args(argv)

    for path in args.page:
        if denied(path):
            print("REFUSING: %s is on the smoke deny list (hidden/non-public page)" % path)
            return 2
    if any(denied(p["path"]) for p in PAGES):  # belt and braces
        print("REFUSING: built-in page list contains a denied path")
        return 2
    try:
        allow_res = [re.compile(p, re.I)
                     for p in DEFAULT_CONSOLE_ALLOW + args.allow_console]
    except re.error as e:
        print("REFUSING: bad --allow-console regex: %s" % e)
        return 2

    annotations = args.annotations or os.environ.get("GITHUB_ACTIONS") == "true"
    if args.wait_seconds > 0:
        time.sleep(args.wait_seconds)
    report = None
    for attempt in range(args.retries + 1):
        report, setup_error, _warnings = run_once(
            args.base_url, args.timeout, args.browser, args.settle_ms,
            allow_res, not args.no_latest_recap, args.page)
        if setup_error:
            print("SMOKE SETUP-ERROR %s" % setup_error)
            return 2
        if report["ok"] or attempt == args.retries:
            break
        print("attempt %d failed; retrying in %ss (deploy propagation?)"
              % (attempt + 1, args.retry_delay), file=sys.stderr)
        time.sleep(args.retry_delay)
    emit(report, args.format, annotations)
    if args.json_out:
        with open(args.json_out + ".tmp", "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
            f.write("\n")
        os.replace(args.json_out + ".tmp", args.json_out)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
