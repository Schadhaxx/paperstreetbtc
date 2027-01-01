#!/usr/bin/env python3
"""Nightly assertion: published stats.json reconciles with book.js.

Executes assets/js/book.js in Node against the same history.json the
stats were computed from, recomputes every series stat from the JS
sleeve NAVs / benchmark indexes, and fails on any mismatch, a stale
history_sha256, or a wrong as_of/base. Exit 0 = reconciled,
1 = mismatch or unreadable input, 2 = usage/setup error.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats as stats_mod

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOL = 0.011
NODE_HARNESS = r"""
const fs = require('fs');
const [ledgerPath, bookPath, historyPath, metaPath] = process.argv.slice(1);
const history = JSON.parse(fs.readFileSync(historyPath, 'utf8'));
const meta = metaPath ? JSON.parse(fs.readFileSync(metaPath, 'utf8')) : null;
global.window = globalThis;
global.location = {search: ''};
global.fetch = (url) => {
  if (String(url).includes('history.json')) {
    return Promise.resolve({ok: true, status: 200,
                            json: () => Promise.resolve(history)});
  }
  if (meta && String(url).includes('meta-closes.json')) {
    return Promise.resolve({ok: true, status: 200,
                            json: () => Promise.resolve(meta)});
  }
  return Promise.resolve({ok: false, status: 404,
                          json: () => Promise.reject(new Error('404'))});
};
eval(fs.readFileSync(ledgerPath, 'utf8'));
eval(fs.readFileSync(bookPath, 'utf8'));
window.PSBook.ready.then((B) => {
  const sleeves = {}, benches = {};
  for (const k of B.KEYS) {
    sleeves[k] = {};
    for (const d of B.dates) sleeves[k][d] = B.nav(k, d);
  }
  for (const k of Object.keys(B.BM)) {
    benches[k] = {};
    for (const d of B.dates) benches[k][d] = B.bench(k, d);
  }
  process.stdout.write(JSON.stringify({
    dates: B.dates, last: B.last,
    base: window.PSLEDGER.base, start: window.PSLEDGER.start,
    sleeves, benches,
    stacks: Object.fromEntries(B.KEYS.map((k) => [k, B.btcStack ? B.btcStack(k, B.last) : null]))}));
}).catch((e) => { console.error(String(e && e.stack || e)); process.exit(1); });
"""


def book_series(ledger, book, history, node="node", meta=None):
    meta = stats_mod.find_meta_closes(history, ledger, meta)
    proc = subprocess.run(
        [node, "-e", NODE_HARNESS, ledger, book, history, meta or ""],
        capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        raise RuntimeError("book.js harness failed: %s"
                           % (proc.stderr.strip()[:500] or proc.stdout[:500]))
    return json.loads(proc.stdout)


def compare(label, got, want, problems):
    if isinstance(want, float) or isinstance(got, float):
        if got is None or want is None or abs(float(got) - float(want)) > TOL:
            problems.append("%s: stats=%r book=%r" % (label, got, want))
    elif got != want:
        problems.append("%s: stats=%r book=%r" % (label, got, want))


def reconcile(history_path, stats_path, ledger_path, book_path, node="node", meta=None):
    problems = []
    with open(history_path, "rb") as f:
        hist_bytes = f.read()
    with open(stats_path) as f:
        published = json.load(f)
    book = book_series(ledger_path, book_path, history_path, node=node, meta=meta)
    dates = book["dates"]
    sha = hashlib.sha256(hist_bytes).hexdigest()
    compare("history_sha256", published.get("history_sha256"), sha, problems)
    compare("as_of", published.get("as_of"), book["last"], problems)
    compare("history_first", published.get("history_first"), dates[0], problems)
    compare("history_last", published.get("history_last"), dates[-1], problems)
    compare("history_sessions", published.get("history_sessions"),
            len(dates), problems)
    compare("base", published.get("base"), book["base"], problems)
    compare("year_base", published.get("year_base"),
            stats_mod.year_base_for(dates), problems)
    compare("start_value", published.get("start_value"), book["start"], problems)
    expected = {}
    for key, nav in book["sleeves"].items():
        expected[key] = stats_mod.series_stats(
            dates, nav, book["base"], book["start"])
    for key, bench in book["benches"].items():
        expected[key] = stats_mod.series_stats(
            dates, bench, book["base"], 100.0)
    got_series = published.get("series") or {}
    if set(got_series) != set(expected):
        problems.append("series keys: stats=%s book=%s"
                        % (sorted(got_series), sorted(expected)))
    for key in sorted(set(got_series) & set(expected)):
        got, want = got_series[key], expected[key]
        for field in ("value", "year_pct", "year_base", "since_launch_pct",
                      "mtd_pct", "mtd_month", "drawdown_pct", "peak_value",
                      "peak_date", "max_drawdown_pct", "max_drawdown_date",
                      "vol_ann_pct"):
            compare("%s.%s" % (key, field), got.get(field),
                    want.get(field), problems)
        for field in ("best_day", "worst_day"):
            g, w = got.get(field) or {}, want.get(field) or {}
            compare("%s.%s.date" % (key, field), g.get("date"),
                    w.get("date"), problems)
            compare("%s.%s.pct" % (key, field), g.get("pct"),
                    w.get("pct"), problems)
        gmo, wmo = got.get("monthly") or {}, want.get("monthly") or {}
        if set(gmo) != set(wmo):
            problems.append("%s.monthly keys: stats=%s book=%s"
                            % (key, sorted(gmo), sorted(wmo)))
        for mo in sorted(set(gmo) & set(wmo)):
            compare("%s.monthly.%s" % (key, mo), gmo[mo], wmo[mo], problems)
    pulse = published.get("pulse") or {}
    for key in book["sleeves"]:
        want = expected[key]
        got = pulse.get(key) or {}
        compare("pulse.%s.value" % key, got.get("value"),
                want["value"], problems)
        compare("pulse.%s.above_start" % key, got.get("above_start"),
                round(want["value"] - book["start"], 2), problems)
        compare("pulse.%s.above_start_pct" % key, got.get("above_start_pct"),
                want["since_launch_pct"], problems)
        compare("pulse.%s.below_peak" % key, got.get("below_peak"),
                round(want["peak_value"] - want["value"], 2), problems)
        compare("pulse.%s.peak_value" % key, got.get("peak_value"),
                want["peak_value"], problems)
        compare("pulse.%s.peak_date" % key, got.get("peak_date"),
                want["peak_date"], problems)
    for key, reg in (published.get("regimes") or {}).items():
        got, want = reg.get("btc_stack") or {}, (book.get("stacks") or {}).get(key) or {}
        for field in ("initial_btc", "strc_div_btc", "meta_div_btc", "dividend_stacked_btc",
                      "rebalance_btc_delta", "total_btc_held"):
            a, b = got.get(field), want.get(field)
            if a is None or b is None or abs(a - b) > 1e-9:
                problems.append("%s.btc_stack.%s: stats=%r book=%r" % (key, field, a, b))
    return problems, book


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--history", required=True)
    ap.add_argument("--stats", required=True)
    ap.add_argument("--ledger", default=os.path.join(ROOT, "assets/js/ledger.js"))
    ap.add_argument("--book", default=os.path.join(ROOT, "assets/js/book.js"))
    ap.add_argument("--node", default="node")
    ap.add_argument("--meta-closes", default=None)
    args = ap.parse_args(argv)
    try:
        problems, book = reconcile(args.history, args.stats, args.ledger,
                                   args.book, node=args.node, meta=args.meta_closes)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as e:
        print("RECONCILE FAIL unreadable: %s" % e)
        return 1
    for p in problems:
        print("RECONCILE MISMATCH " + p)
    if problems:
        print("RECONCILE FAIL problems=%d as_of=%s"
              % (len(problems), book["last"]))
        return 1
    print("RECONCILE OK as_of=%s sessions=%d series=%d"
          % (book["last"], len(book["dates"]),
             len(book["sleeves"]) + len(book["benches"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
