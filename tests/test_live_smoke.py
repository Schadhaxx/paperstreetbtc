#!/usr/bin/env python3
"""Offline tests for tools/live_smoke.py + tools/prepare_revert.py.

Spins a throwaway localhost server with PaperStreet-shaped pages; no
live site, no network beyond 127.0.0.1. Browser console checks run
when Playwright/Chromium is present (as in run_all) and are reported
as SKIP otherwise -- never silently counted as passed.

Run: python3 tests/test_live_smoke.py
"""
import http.server
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


smoke = load("live_smoke", "tools/live_smoke.py")
revert = load("prepare_revert", "tools/prepare_revert.py")

CHECKS = []


def check(name, cond, detail=""):
    CHECKS.append((name, bool(cond), detail))
    print("%s %s %s" % ("PASS" if cond else "FAIL", name, detail if not cond else ""))


def page(title, markers, extra=""):
    body = "".join('<div %s></div>' % m if m.startswith("id=") else "<p>%s</p>" % m
                   for m in markers)
    return ("<!doctype html><html><head><title>%s</title></head>"
            "<body>%s%s%s</body></html>"
            % (title, body, extra, "<p>padding padding padding</p>" * 30))


GOOD = {
    "/": page("Paperstreet BTC — Bitcoin made simple.",
              ["Paperstreet BTC", 'id="tracker"', 'id="sleeves"']),
    "/compare/": page("Portfolio Lab · Paperstreet BTC",
                      ["Paperstreet BTC", 'id="pvChart"', 'id="calculator"']),
    "/clock/": page("Live BTC Chart — Paperstreet BTC",
                    ["Paperstreet BTC", 'id="price"', 'id="hero"']),
    "/screener.html": page("The Desk — Paperstreet BTC",
                           ["The Desk", 'id="screener-body"', 'id="indicators-body"']),
    "/recap/": page("Monthly recaps · Paperstreet BTC",
                    ["Monthly recaps", 'id="list"']),
    "/recap/2026-12/": page("December 2026 Recap · Paperstreet BTC",
                            ["Recap", "Paperstreet BTC"]),
    "/sitemap.xml": ("<urlset><url><loc>https://paperstreetbtc.com/recap/2026-11/</loc></url>"
                     "<url><loc>https://paperstreetbtc.com/recap/2026-12/</loc></url></urlset>"),
}


def make_server(pages, statuses=None):
    statuses = statuses or {}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            path = self.path.split("?")[0]
            if "ps-self=1" not in self.path:
                body = b"missing ps-self"
                self.send_response(418)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            body = pages.get(path)
            if body is None:
                self.send_response(404)
                self.end_headers()
                return
            data = body.encode()
            self.send_response(statuses.get(path, 200))
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]


def run_cli(script, *args):
    return subprocess.run([sys.executable, os.path.join(ROOT, script)] + list(args),
                          capture_output=True, text=True, timeout=180)


def main():
    # --- unit: URL / deny / sitemap helpers ---
    check("ps-self appended", smoke.with_ps_self("https://x.test/a")
          == "https://x.test/a?ps-self=1")
    check("ps-self replaced, other params kept",
          smoke.with_ps_self("https://x.test/a?ps-self=0&b=2")
          == "https://x.test/a?b=2&ps-self=1")
    check("hidden video denied", smoke.denied("/video.html") and smoke.denied("/Video/"))
    check("me/custom denied", smoke.denied("/me/") and smoke.denied("/custom/"))
    check("public pages not denied",
          not any(smoke.denied(p["path"]) for p in smoke.PAGES))
    check("latest recap from sitemap",
          smoke.latest_recap_path(GOOD["/sitemap.xml"]) == "/recap/2026-12/")
    check("no recap in sitemap -> None", smoke.latest_recap_path("<urlset/>") is None)

    # --- HTTP layer against a good local site (server 418s without ps-self) ---
    srv, base = make_server(GOOD)
    try:
        r = run_cli("tools/live_smoke.py", "--base-url", base, "--browser", "never", "--retries", "0")
        check("good site exits 0", r.returncode == 0, r.stdout + r.stderr)
        check("good site SMOKE OK headline", r.stdout.startswith("SMOKE OK"), r.stdout[:200])
        check("latest recap month checked", "PASS /recap/2026-12/" in r.stdout, r.stdout)
        check("all 6 pages pass", r.stdout.count("\nPASS ") + r.stdout.startswith("PASS") == 6
              or r.stdout.count("PASS /") == 6, r.stdout)

        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "smoke.json")
            r = run_cli("tools/live_smoke.py", "--base-url", base, "--browser", "never",
                        "--json-out", out, "--retries", "0")
            rep = json.load(open(out))
            check("json report ok + alert fields",
                  rep["ok"] is True and rep["base_url"] == base
                  and len(rep["pages"]) == 6
                  and all(p["status"] == 200 for p in rep["pages"])
                  and all("ps-self=1" in p["url"] for p in rep["pages"]))
    finally:
        srv.shutdown()

    # --- broken site: 500 on Desk, marker gone on home ---
    broken = dict(GOOD)
    broken["/"] = page("Paperstreet BTC", ["Paperstreet BTC"])  # markers missing
    srv, base = make_server(broken, statuses={"/screener.html": 500})
    try:
        r = run_cli("tools/live_smoke.py", "--base-url", base, "--browser", "never",
                    "--annotations", "--retries", "0")
        check("broken site exits 1", r.returncode == 1, r.stdout + r.stderr)
        check("broken site SMOKE FAIL headline", r.stdout.startswith("SMOKE FAIL"))
        check("500 reported", "FAIL /screener.html status=500" in r.stdout, r.stdout)
        check("missing marker reported", "marker missing" in r.stdout, r.stdout)
        check("annotation emitted", "::error title=PaperStreet smoke /screener.html::" in r.stdout)
        check("no auto-revert instruction, Sunil gate stated",
              "Do NOT auto-revert" in r.stdout and "Sunil" in r.stdout, r.stdout)
    finally:
        srv.shutdown()

    # --- denied page via CLI is a usage error, never fetched ---
    r = run_cli("tools/live_smoke.py", "--base-url", "http://127.0.0.1:1",
                "--page", "/video.html", "--browser", "never", "--retries", "0")
    check("video page refused exit 2", r.returncode == 2 and "REFUSING" in r.stdout,
          r.stdout + r.stderr)

    # --- browser layer: console + page errors (skip honestly if absent) ---
    if smoke.browser_available():
        noisy = dict(GOOD)
        noisy["/clock/"] = page(
            "Live BTC Chart — Paperstreet BTC",
            ["Paperstreet BTC", 'id="price"', 'id="hero"'],
            extra="<script>console.error('boom-smoke-test');"
                  "fetch('/nope-missing.json?ps-self=1');</script>")
        srv, base = make_server(noisy)
        try:
            r = run_cli("tools/live_smoke.py", "--base-url", base,
                        "--browser", "always", "--settle-ms", "800", "--retries", "0")
            check("browser console error fails smoke", r.returncode == 1, r.stdout)
            check("console error captured", "boom-smoke-test" in r.stdout, r.stdout)
            check("same-origin 404 captured", "failed-request: 404" in r.stdout, r.stdout)
        finally:
            srv.shutdown()
        srv, base = make_server(GOOD)
        try:
            r = run_cli("tools/live_smoke.py", "--base-url", base,
                        "--browser", "always", "--settle-ms", "300", "--retries", "0")
            check("clean browser run exits 0", r.returncode == 0, r.stdout + r.stderr)
        finally:
            srv.shutdown()
    else:
        print("SKIP browser checks: playwright not importable in this env")

    # --- prepare_revert: preparation only, gated, no merge anywhere ---
    sha = "4d7905eeec355d81a294e4258a86a8ed6f09e2a3"
    r = run_cli("tools/prepare_revert.py", "--pr", "91", "--merge-sha", sha,
                "--reason", "smoke FAIL test")
    check("revert plan exits 0", r.returncode == 0, r.stdout + r.stderr)
    check("plan says prepared only + Sunil gate",
          "prepared only" in r.stdout and "Sunil must explicitly approve" in r.stdout)
    check("plan branch name", "revert/pr-91-4d7905e" in r.stdout, r.stdout)
    check("plan has no merge command", "gh pr merge" not in r.stdout
          and "git push origin main" not in r.stdout)
    r = run_cli("tools/prepare_revert.py", "--pr", "91", "--merge-sha", sha, "--execute")
    check("--execute refused exit 2", r.returncode == 2 and "REFUSING" in r.stdout, r.stdout)
    r = run_cli("tools/prepare_revert.py", "--pr", "91", "--merge-sha", "abc123")
    check("short SHA refused", r.returncode == 2 and "40-char" in r.stdout, r.stdout)
    with tempfile.TemporaryDirectory() as td:
        script = os.path.join(td, "revert.sh")
        r = run_cli("tools/prepare_revert.py", "--pr", "91", "--merge-sha", sha,
                    "--write-script", script)
        text = open(script).read() if os.path.exists(script) else ""
        check("gated script written, not executed",
              r.returncode == 0 and "SUNIL_APPROVED_REVERT" in text
              and "NOT executed" in r.stdout, r.stdout)
        check("script reverts -m 1 and opens PR",
              "git revert -m 1" in text and "gh pr create" in text)
        check("script contains no merge/force-push",
              "gh pr merge" not in text and "--force" not in text
              and "push origin main" not in text)
        # The gate actually refuses without Sunil approval env.
        r2 = subprocess.run(["bash", script], capture_output=True, text=True, timeout=30)
        check("script refuses without SUNIL_APPROVED_REVERT=YES",
              r2.returncode == 2 and "REFUSING" in r2.stdout, r2.stdout + r2.stderr)
    r = run_cli("tools/prepare_revert.py", "--pr", "91", "--merge-sha", sha,
                "--write-script", os.path.join(ROOT, "revert.sh"))
    check("script inside repo refused", r.returncode == 2 and "outside the repo" in r.stdout,
          r.stdout)
    check("no revert.sh leaked into repo", not os.path.exists(os.path.join(ROOT, "revert.sh")))

    failed = [c for c in CHECKS if not c[1]]
    print("\n%d/%d checks passed" % (len(CHECKS) - len(failed), len(CHECKS)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
