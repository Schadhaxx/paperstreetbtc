#!/usr/bin/env python3
"""Pre-computed stats for the PaperStreet site (Python supercharge, slice 3).

Reads the published history.json (data branch) + the STRC dividend ledger
(assets/js/ledger.js) and writes two generated files:

  stats.json   monthly returns, best/worst days, drawdown from peak and
               volatility per sleeve/benchmark; Pulse context values;
               the STRC dividend calendar; price badges.
  history.csv  one-click CSV export of history.json closes.

CSV column order (fixed, NOT alphabetical — see CSV_COLUMNS below):
  date, BTC, MSTR, STRC, TSLA, PLTR, SPY, QQQ, BRK.B, GLD
(the 9 closes in history.json order).

Generate-after-validation contract: run this tool ONLY after slice 1's
validate gate has passed on the history being used, and only when that
validated history has changed (running it on every fetch-job run is
wasteful; the outputs only change when the history changes). The
stats.json records which history it was computed from — history_sha256
(SHA-256 of the history.json file read), history_first / history_last
(first and last sessions), as_of (last session) and generated (UTC time
of the run) — so a published stats.json can always be traced back to
its exact input history. The wiring that enforces this (a step in
prices.yml, after validation) is a proposal in REVIEW.md, NOT applied.

Labelling (Grok Bot review #2, confirmed by Sunil):
  * Spot note — the figures use the Spot BTC book, not the selected
    ETF vehicle. stats.json carries spot_note; the display renders it.
  * Modelled dividend — the per-day $/share (e.g. $0.0333) is
    MODELLED / APPROXIMATE, pending source-confirmed payable precision;
    it is never presented as a guaranteed daily payment. The declared
    monthly total (e.g. $1.00/share for November) is retained as
    declared. stats.json marks each upcoming payment
    per_share_modelled: true and carries per_share_note; the display
    renders the modelled label with the caveat visible.

The site DISPLAYS these numbers; it does not re-derive them in JS. All
stats come from the real published history — nothing is invented. A
Tiingo-final date (slice 2) is a published value and is used as published;
it is not special-cased here. Spot mode only: the stats describe the
book's default model ($100,000 sleeves at 2025-12-31, buy-and-hold).
Vehicle (IBIT/FBTC) stats are not in this slice.

Sleeve NAVs replicate assets/js/book.js exactly: initial units at the base
close, STRC cash dividends receivable from the ex-date until the pay
session, cash buying the sleeve's dividend assets at the pay session's
close. Benchmarks replicate book.js too: SPY/QQQ total return
(distributions reinvested at the ex-date close), BTC/BRK.B/MSTR/GLD
price return, all indexed to 100 at the base close.

Stdlib only. No network, no API key, no new data source.

Usage:
  python3 tools/stats.py --history <history.json> --ledger <ledger.js>
      --out-stats <stats.json> --out-csv <history.csv> [--now <ISO>]
Exit 0 = written, 1 = input unreadable, 2 = usage error.
"""

import argparse
import ast
import csv
import hashlib
import json
import math
import os
import re
import sys
from datetime import datetime, timezone

SESSIONS_PER_YEAR = 252  # annualised volatility from daily returns
# CSV column order, fixed (NOT alphabetical): date + the 9 closes in
# history.json order — BTC, MSTR, STRC, TSLA, PLTR, SPY, QQQ, BRK.B, GLD.
# Documented in proposals/python-supercharge-slice3/REVIEW.md; do not
# reorder without updating the review note and the tests.
CSV_COLUMNS = ["BTC", "MSTR", "STRC", "TSLA", "PLTR", "SPY", "QQQ",
               "BRK.B", "GLD"]
# Spot labelling (Grok Bot review #2): the figures use the Spot BTC
# book, not the selected ETF vehicle.
SPOT_NOTE = ("Spot BTC book — these figures use the Spot BTC book, not "
             "the selected ETF vehicle (IBIT/FBTC).")
# Modelled dividend label (confirmed by Sunil): the per-day $/share is
# approximate, pending source-confirmed payable precision. The declared
# monthly total stands.
MODELLED_NOTE = ("Modelled — the per-day $/share is approximate, pending "
                 "source-confirmed payable precision; the declared "
                 "monthly total stands.")
ROUND_LEVELS = [60000, 65000, 70000, 75000, 80000, 85000, 90000,
                95000, 100000, 110000, 120000, 150000, 200000]
BADGE_LOOKBACK = 30  # sessions to look back for a BTC round-number crossing


def fail(msg):
    print("stats: " + msg, file=sys.stderr)
    return 1


META_FILE = "meta-closes.json"


def _weights(txt):
    return {a: float(v) for a, v in re.findall(r"([A-Z.]+):\s*([0-9.]+)", txt)}


def parse_regimes(text):
    out = []
    for m in re.finditer(
            r"\{\s*sleeve:\s*'(\w+)',\s*effective:\s*'([\d-]+)',\s*"
            r"target:\s*\{([^}]*)\},\s*div:\s*\{([^}]*)\}\s*\}", text):
        out.append({"sleeve": m.group(1), "effective": m.group(2),
                    "target": _weights(m.group(3)), "div": _weights(m.group(4))})
    return out


def parse_meta_divs(text):
    m = re.search(r"metaDivs:\s*\[(.*?)\]", text, re.S)
    if not m:
        return []
    rows = []
    for body in re.findall(r"\{([^}]*)\}", m.group(1)):
        f = dict(re.findall(r"(\w+):\s*'?([\d.\-]+)'?", body))
        rows.append({"record": f.get("record", f["ex"]), "ex": f["ex"],
                     "pay": f["pay"], "dps": float(f["amt"])})
    return rows


def next_day(d):
    from datetime import date, timedelta
    return (date.fromisoformat(d) + timedelta(days=1)).isoformat()


def meta_from(sleeves):
    ds = [s["regime"]["effective"] for s in sleeves.values()
          if s.get("regime") and "META" in s["regime"]["target"]]
    return min(ds) if ds else None


def find_meta_closes(history_path, ledger_path=None, explicit=None):
    cands = [explicit] if explicit else [
        os.path.join(os.path.dirname(os.path.abspath(history_path)), META_FILE)]
    if ledger_path and not explicit:
        cands.append(os.path.join(os.path.dirname(os.path.abspath(ledger_path)),
                                  "..", "data", META_FILE))
    if not explicit:
        cands.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                  "assets", "data", META_FILE))
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


def merge_meta_closes(closes, sleeves, path):
    start = meta_from(sleeves)
    need = [d for d in closes if start and d >= start]
    if not need:
        return closes
    meta = {}
    if path:
        with open(path) as f:
            meta = json.load(f).get("closes") or {}
    out = dict(closes)
    for d in need:
        v = meta.get(d)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not (v > 0) or not math.isfinite(v):
            raise ValueError("META close missing on %s (%s)" % (d, path or META_FILE))
        out[d] = dict(closes[d], META=v)
    return out


def parse_ledger(text):
    """Parse the book out of assets/js/ledger.js.

    Returns (base, start, sleeves, strc) where sleeves is
    {key: {'w': {asset: weight}, 'div': {asset: share}}} and strc is a
    list of [record, ex, pay, $/share]. The ledger is a JS object literal;
    the strc array is valid Python literal syntax (single-quoted strings),
    the sleeve maps are small enough to regex.
    """
    m = re.search(r"base:\s*'([^']+)'", text)
    base = m.group(1) if m else None
    m = re.search(r"start:\s*([0-9]+(?:\.[0-9]+)?)", text)
    start = float(m.group(1)) if m else None
    if not base or not start:
        raise ValueError("ledger: base/start not found")

    sleeves = {}
    for sm in re.finditer(
            r"(\w+):\s*\{\s*w:\s*\{([^}]*)\},\s*div:\s*\{([^}]*)\}\s*\}",
            text):
        key, wtxt, dtxt = sm.group(1), sm.group(2), sm.group(3)
        w = {a: float(v) for a, v in re.findall(r"([A-Z.]+):\s*([0-9.]+)", wtxt)}
        div = {a: float(v) for a, v in
               re.findall(r"([A-Z.]+):\s*([0-9.]+)", dtxt)}
        if w:
            sleeves[key] = {"w": w, "div": div}
    if not sleeves:
        raise ValueError("ledger: no sleeves parsed")

    # strc: [ ... ] — bracket-match from the 'strc:' key, then literal_eval.
    i = text.find("strc:")
    if i < 0:
        raise ValueError("ledger: strc list not found")
    j = text.find("[", i)
    depth = 0
    k = j
    while k < len(text):
        c = text[k]
        if c == "[":
            depth += 1
        elif c == "]":
            depth -= 1
            if depth == 0:
                break
        k += 1
    if depth != 0:
        raise ValueError("ledger: strc list brackets do not balance")
    raw = text[j:k + 1]
    raw = re.sub(r"/\*.*?\*/", "", raw, flags=re.S)  # JS block comments
    strc = ast.literal_eval(raw)
    meta_divs = parse_meta_divs(text)
    for g in parse_regimes(text):
        if g["sleeve"] in sleeves:
            sleeves[g["sleeve"]]["regime"] = dict(g, meta_divs=meta_divs)
    return base, start, sleeves, strc


def sess_on_or_after(dates, d):
    """First session date >= d, or None if d is past the last session."""
    for x in dates:
        if x >= d:
            return x
    return None


def year_base_for(dates):
    """Last session on or before 31 Dec of the year before the latest
    session's year — the base a year view's return is measured against.
    The current year is the year of the latest session, never the wall
    clock. For 2026 that is the launch base (2025-12-31); for 2027 it
    is the last 2026 session."""
    last = dates[-1]
    cut = "%d-12-31" % (int(last[:4]) - 1)
    out = dates[0]
    for d in dates:
        if d <= cut:
            out = d
        else:
            break
    return out


def build_sleeve_navs(dates, closes, base, start, sleeves, strc, detail=None):
    """Daily NAV per sleeve, replicating assets/js/book.js.

    Returns {key: {date: nav}} on the $start scale. Events are STRC
    dividends: cash = STRC shares held at ex-date x $/share, receivable
    from the ex-date until the pay session, buying the sleeve's dividend
    assets at the pay session's close.
    """
    evs = []
    for rec, ex, pay, dps in strc:
        if ex <= base:
            continue
        evs.append({"record": rec, "ex": ex, "pay": pay, "dps": float(dps),
                    "pay_td": sess_on_or_after(dates, pay)})
    # pay order, as in book.js
    evs.sort(key=lambda e: e["pay_td"] or "9999-99-99")

    navs = {}
    sleeve_events = {}
    for key, s in sleeves.items():
        # initial units at the base close
        init = {a: start * w / closes[base][a] for a, w in s["w"].items()}
        cur = dict(init)
        # holdings snapshot after each pay session
        hist = []  # [(pay_td, holdings dict)]
        ev_recs = []
        g = s.get("regime")
        eff = g["effective"] if g else None
        state = {"reset": None}
        meta_recs = []

        def reset():
            if not g or state["reset"] or dates[-1] < eff:
                return
            settled = 0
            for a, u in cur.items():
                settled += u * closes[eff][a]
            after = {a: settled * w / closes[eff][a] for a, w in g["target"].items()}
            state["reset"] = {"date": eff, "settled": settled, "before": dict(cur),
                              "after": dict(after),
                              "btc_delta": after.get("BTC", 0) - cur.get("BTC", 0)}
            cur.clear()
            cur.update(after)
            hist.append((next_day(eff), dict(cur)))

        seq = evs
        if g:
            extra = [dict(m, pay_td=sess_on_or_after(dates, m["pay"]), src="META")
                     for m in g.get("meta_divs") or [] if m["ex"] > eff]
            if extra:
                seq = sorted(evs + extra, key=lambda e: e["pay_td"] or "9999-99-99")
        for e in seq:
            if g and (not e["pay_td"] or e["pay_td"] > eff):
                reset()
            # STRC shares held at the ex-date (holdings as of then).
            # STRC is never traded and no dividend route buys it, so this
            # is the initial holding — but it is read from the timeline,
            # not assumed, so a future route change stays correct.
            on = e["ex"]
            if g and e["record"] <= eff < on:
                on = eff
            elif g and e["record"] > eff >= on:
                on = next_day(eff)
            h = init
            for pay_td, snap in hist:
                if pay_td <= on:
                    h = snap
            src = e.get("src") or "STRC"
            cash = (h.get(src) or 0) * e["dps"]
            e2 = dict(e)
            e2["cash"] = cash
            if src == "META":
                e2["meta_shares"] = h.get("META") or 0
                meta_recs.append(e2)
            else:
                e2["strc_shares"] = h.get("STRC") or 0
                ev_recs.append(e2)
            route = g["div"] if state["reset"] else s["div"]
            if e["pay_td"]:
                for a, share in route.items():
                    px = closes[e["pay_td"]][a]
                    cur[a] = (cur.get(a) or 0) + cash * share / px
                    if a == "BTC" and detail is not None:
                        e2["btc_units"] = cash * share / px
                hist.append((e["pay_td"], dict(cur)))
        reset()
        sleeve_events[key] = ev_recs
        if detail is not None:
            sb = sum(x.get("btc_units", 0) for x in ev_recs)
            mb = sum(x.get("btc_units", 0) for x in meta_recs)
            rs = state["reset"]
            detail[key] = {"init": init, "hist": hist, "reset": rs, "meta_events": meta_recs,
                           "btc_stack": {"initial_btc": init.get("BTC", 0), "strc_div_btc": sb,
                                         "meta_div_btc": mb, "dividend_stacked_btc": sb + mb,
                                         "rebalance_btc_delta": rs["btc_delta"] if rs and dates[-1] > eff else 0,
                                         "total_btc_held": (rs["before"] if rs and dates[-1] <= eff else cur).get("BTC", 0)}}
        recv_evs = ev_recs + meta_recs if meta_recs else ev_recs
        # value each session: holdings as of then + receivable cash
        series = {}
        for d in dates:
            h = init
            for pay_td, snap in hist:
                if pay_td <= d:
                    h = snap
            cash = sum(e["cash"] for e in recv_evs
                       if e["ex"] <= d and (not e["pay_td"] or d < e["pay_td"]))
            v = cash
            for a, units in h.items():
                v += units * closes[d][a]
            series[d] = v
        navs[key] = series
    return navs, evs, sleeve_events


def build_benchmarks(dates, closes, divs, base):
    """Benchmark series indexed to 100 at the base close (book.js bench)."""
    out = {}
    for k, sym in (("btc", "BTC"), ("brk", "BRK.B"), ("mstr", "MSTR"),
                   ("gold", "GLD")):
        b = closes[base][sym]
        out[k] = {d: 100.0 * closes[d][sym] / b for d in dates}
    for k, sym in (("spy", "SPY"), ("qqq", "QQQ")):
        b = closes[base][sym]
        dv = divs.get(sym) or {}
        sh = 1.0 / b
        series = {}
        for d in dates:
            if d > base and dv.get(d):
                sh += sh * dv[d] / closes[d][sym]
            series[d] = 100.0 * sh * closes[d][sym]
        out[k] = series
    return out


def daily_returns(dates, series):
    """{date: pct return vs prior session} (first session has none)."""
    out = {}
    prev = None
    for d in dates:
        v = series[d]
        if prev is not None and prev > 0:
            out[d] = (v / prev - 1.0) * 100.0
        prev = v
    return out


def series_stats(dates, series, base, start_value):
    """Monthly returns, best/worst day, drawdowns, annualised volatility."""
    rets = daily_returns(dates, series)
    last = dates[-1]
    value = series[last]
    # monthly returns: last session of each month vs prior month-end
    monthly = {}
    months = sorted({d[:7] for d in dates if d > base})
    prev_end = series[base]
    for mo in months:
        mdays = [d for d in dates if d[:7] == mo]
        if not mdays:
            continue
        mend = series[mdays[-1]]
        monthly[mo] = (mend / prev_end - 1.0) * 100.0
        prev_end = mend
    # best / worst day
    best_d = max(rets, key=lambda d: rets[d]) if rets else None
    worst_d = min(rets, key=lambda d: rets[d]) if rets else None
    # drawdown: running max, current + worst
    peak = -1.0
    peak_d = None
    dd_now = 0.0
    max_dd = 0.0
    max_dd_d = None
    for d in dates:
        v = series[d]
        if v > peak:
            peak, peak_d = v, d
        dd = (v / peak - 1.0) * 100.0
        if d == last:
            dd_now = dd
        if dd < max_dd:
            max_dd, max_dd_d = dd, d
    # annualised volatility: sample std of daily returns x sqrt(252)
    rs = list(rets.values())
    vol = None
    if len(rs) > 1:
        mean = sum(rs) / len(rs)
        var = sum((x - mean) ** 2 for x in rs) / (len(rs) - 1)
        vol = math.sqrt(var) * math.sqrt(SESSIONS_PER_YEAR)
    # Year return vs the year base, plus the since-launch return.
    # (The old "ytd_pct" was value vs the launch base — the since-launch
    # return wearing a YTD label. It is now "since_launch_pct".)
    yb = year_base_for(dates)
    year_pct = (value / series[yb] - 1.0) * 100.0
    since_launch = (value / series[base] - 1.0) * 100.0
    cur_mo = last[:7]
    mtd = monthly.get(cur_mo)
    return {
        "value": round(value, 2),
        "year_pct": round(year_pct, 2),
        "year_base": yb,
        "since_launch_pct": round(since_launch, 2),
        "mtd_pct": round(mtd, 2) if mtd is not None else None,
        "mtd_month": cur_mo,
        "monthly": {mo: round(p, 2) for mo, p in monthly.items()},
        "best_day": ({"date": best_d, "pct": round(rets[best_d], 2)}
                     if best_d else None),
        "worst_day": ({"date": worst_d, "pct": round(rets[worst_d], 2)}
                      if worst_d else None),
        "drawdown_pct": round(dd_now, 2),
        "peak_value": round(peak, 2),
        "peak_date": peak_d,
        "max_drawdown_pct": round(max_dd, 2),
        "max_drawdown_date": max_dd_d,
        "vol_ann_pct": round(vol, 2) if vol is not None else None,
    }


def parse_schedule_csv(path):
    rows = []
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            rec = (row.get("record") or "").strip()
            rate = (row.get("rate") or "").strip()
            pay = (row.get("pay") or "").strip()
            if rec and rate and pay:
                rows.append({"record": rec, "ex": rec, "pay": pay,
                             "dps": float(rate)})
    return rows


def _sched_shares(key, record, latest, resets):
    r = (resets or {}).get(key)
    if not r:
        return latest[key]
    side = r["before"] if record <= r["date"] else r["after"]
    return side.get("STRC", 0.0)


def build_calendar(dates, sleeves, evs, sleeve_events, schedule=None, resets=None):
    """Upcoming STRC dividend calendar (STRC only).

    Upcoming = pay session after the last close, or pay date after the
    last close (pay session not yet known). Per-sleeve cash = STRC shares
    held at the ex-date x $/share, read from the timeline (see
    build_sleeve_navs), not assumed. Month totals are the FULL declared
    month (paid + upcoming) for any month with an upcoming event, so
    November reads $1.00/share — the declared aggregate — while the
    upcoming list shows what is still to come.

    Modelled label: the per-day $/share is MODELLED / APPROXIMATE,
    pending source-confirmed payable precision — never a guaranteed
    daily payment. Each upcoming entry carries per_share_modelled: true
    and the calendar carries per_share_note; month totals carry
    declared: true (the declared monthly aggregate stands).
    """
    last = dates[-1]
    latest_shares = {
        key: (sleeve_events[key][-1]["strc_shares"] if sleeve_events.get(key) else 0.0)
        for key in sleeves
    }
    cal_evs = []
    seen_records = set()
    for i, e in enumerate(evs):
        seen_records.add(e["record"])
        cal_evs.append({
            "record": e["record"], "ex": e["ex"], "pay": e["pay"],
            "pay_td": e["pay_td"], "dps": e["dps"],
            "cash": {key: sleeve_events[key][i]["cash"] for key in sleeves},
        })
    for s in (schedule or []):
        if s["record"] in seen_records:
            continue
        seen_records.add(s["record"])
        cal_evs.append({
            "record": s["record"], "ex": s["ex"], "pay": s["pay"],
            "pay_td": sess_on_or_after(dates, s["pay"]), "dps": s["dps"],
            "cash": {key: _sched_shares(key, s["record"], latest_shares, resets) * s["dps"] for key in sleeves},
        })
    cal_evs.sort(key=lambda e: (e["pay_td"] or "9999-99-99", e["pay"], e["record"]))
    upcoming = []
    for e in cal_evs:
        if e["pay_td"] and e["pay_td"] <= last:
            continue
        upcoming.append({
            "record": e["record"], "ex": e["ex"], "pay": e["pay"],
            "pay_session": e["pay_td"],
            "per_share": e["dps"],
            "per_share_modelled": True,
            "cash": {key: round(e["cash"][key], 2) for key in sleeves},
        })
    upcoming_months = {u["record"][:7] for u in upcoming}
    months = {}
    for e in cal_evs:
        mo = e["record"][:7]
        if mo not in upcoming_months:
            continue
        m = months.setdefault(mo, {"per_share": 0.0, "cash": {},
                                   "declared": True})
        m["per_share"] += e["dps"]
        for key in sleeves:
            c = e["cash"][key]
            m["cash"][key] = round(m["cash"].get(key, 0.0) + c, 2)
    for m in months.values():
        m["per_share"] = round(m["per_share"], 4)
    return {"upcoming": upcoming, "month_totals": months,
            "per_share_note": MODELLED_NOTE}


def build_badges(dates, closes, navs):
    """Price badges, from closes only (no intraday flicker).

    - BTC round-number crossing: the most recent session (within the
      lookback) where the BTC close crossed a round level, up or down.
    - Sleeve new high: a sleeve whose latest close is its all-time high.
    """
    badges = []
    # BTC round crossings, most recent first
    for i in range(len(dates) - 1, max(0, len(dates) - BADGE_LOOKBACK), -1):
        prev, cur = closes[dates[i - 1]]["BTC"], closes[dates[i]]["BTC"]
        for lvl in ROUND_LEVELS:
            if (prev < lvl <= cur) or (prev > lvl >= cur):
                direction = "up" if cur > prev else "down"
                badges.append({
                    "kind": "btc_round",
                    "level": lvl,
                    "direction": direction,
                    "date": dates[i],
                    "text": "BTC crossed %s $%s" % (
                        "above" if direction == "up" else "below",
                        "{:,}".format(lvl)),
                })
                break
        if badges:
            break
    # sleeve new highs
    for key, series in navs.items():
        last = dates[-1]
        if series[last] >= max(series.values()) - 1e-9:
            badges.append({
                "kind": "sleeve_high",
                "sleeve": key,
                "date": last,
                "text": "at a new high",
            })
    return badges


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--history", required=True)
    ap.add_argument("--ledger", required=True)
    ap.add_argument("--schedule", default=None)
    ap.add_argument("--out-stats", required=True)
    ap.add_argument("--out-csv", required=True)
    ap.add_argument("--now", default=None)
    ap.add_argument("--meta-closes", default=None)
    args = ap.parse_args(argv)

    try:
        with open(args.history, "rb") as f:
            hist_bytes = f.read()
        hist = json.loads(hist_bytes.decode("utf-8"))
    except (OSError, ValueError) as e:
        return fail("cannot read history.json: %s" % e)
    try:
        with open(args.ledger) as f:
            ledger_text = f.read()
    except OSError as e:
        return fail("cannot read ledger.js: %s" % e)
    try:
        base, start, sleeves, strc = parse_ledger(ledger_text)
    except ValueError as e:
        return fail(str(e))

    closes = hist.get("closes") or {}
    if not closes or base not in closes:
        return fail("history.json has no closes for base %s" % base)
    dates = sorted(closes.keys())
    divs = hist.get("divs") or {}

    try:
        closes = merge_meta_closes(closes, sleeves,
                                   find_meta_closes(args.history, args.ledger, args.meta_closes))
    except (OSError, ValueError) as e:
        return fail(str(e))
    detail = {}
    navs, evs, sleeve_events = build_sleeve_navs(
        dates, closes, base, start, sleeves, strc, detail=detail)
    resets = {k: v["reset"] for k, v in detail.items() if v["reset"]}
    benches = build_benchmarks(dates, closes, divs, base)

    names = {"berkshire": "Berkshire Killer", "hodlr": "Hodler Jam Sandwich",
             "hf": "Hedge Fund Killer", "saylor": "Saylor Moon",
             "btc": "Spot BTC", "spy": "S&P 500 (SPY, total return)",
             "qqq": "QQQ (total return)", "brk": "Berkshire (BRK.B)",
             "mstr": "MSTR", "gold": "Gold (GLD)"}
    series = {}
    for key, nav in navs.items():
        st = series_stats(dates, nav, base, start)
        st["name"] = names.get(key, key)
        st["kind"] = "sleeve"
        series[key] = st
    for key, bench in benches.items():
        st = series_stats(dates, bench, base, 100.0)
        st["name"] = names.get(key, key)
        st["kind"] = "benchmark"
        series[key] = st

    # Pulse context, per sleeve: $ above the Jan 1 start, $ below the peak.
    pulse = {}
    for key, st in series.items():
        if st["kind"] != "sleeve":
            continue
        pulse[key] = {
            "value": st["value"],
            "above_start": round(st["value"] - start, 2),
            "above_start_pct": st["since_launch_pct"],
            "below_peak": round(st["peak_value"] - st["value"], 2),
            "peak_value": st["peak_value"],
            "peak_date": st["peak_date"],
        }

    schedule = None
    sched_path = args.schedule
    if not sched_path:
        candidate = os.path.join(
            os.path.dirname(os.path.abspath(args.ledger)),
            "..", "data", "strc_declared_schedule.csv")
        if os.path.isfile(candidate):
            sched_path = candidate
    if sched_path:
        try:
            schedule = parse_schedule_csv(sched_path)
        except (OSError, ValueError) as e:
            print("stats: warning: cannot read schedule CSV (%s); using ledger only" % e, file=sys.stderr)
            schedule = None
    calendar = build_calendar(dates, sleeves, evs, sleeve_events, schedule=schedule, resets=resets)
    badges = build_badges(dates, closes, navs)

    now = args.now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    stats = {
        "v": 1,
        "generated": now,
        "as_of": dates[-1],
        "base": base,
        "year_base": year_base_for(dates),
        "start_value": start,
        "source": "history.json (data branch) + ledger.js (STRC dividends)",
        # Generate-after-validation: this run must be fed a history that
        # already passed slice 1's validate gate, and only when that
        # validated history changed. history_sha256 pins the exact
        # history file this output was computed from.
        "validation": ("Generate only after slice 1's validate gate "
                       "passes on the history used here, and only when "
                       "that validated history changes."),
        "history_sha256": hashlib.sha256(hist_bytes).hexdigest(),
        "history_sessions": len(dates),
        "history_first": dates[0],
        "history_last": dates[-1],
        "spot_note": SPOT_NOTE,
        "note": ("Pre-computed by Python; the site displays these numbers, "
                 "it does not re-derive them. Spot mode only."),
        "series": series,
        "pulse": pulse,
        "dividends": calendar,
        "badges": badges,
        "csv": "history.csv",
    }

    if resets:
        stats["regimes"] = {k: {"effective": r["date"], "settled": round(r["settled"], 2),
                                "target": sleeves[k]["regime"]["target"],
                                "btc_stack": detail[k]["btc_stack"]} for k, r in resets.items()}

    try:
        with open(args.out_stats + ".tmp", "w") as f:
            json.dump(stats, f, indent=1, sort_keys=True)
            f.write("\n")
        os.replace(args.out_stats + ".tmp", args.out_stats)
        with open(args.out_csv + ".tmp", "w", newline="") as f:
            w = csv.writer(f)
            # Fixed column order (CSV_COLUMNS): date + the 9 closes in
            # history.json order — BTC, MSTR, STRC, TSLA, PLTR, SPY,
            # QQQ, BRK.B, GLD. NOT alphabetical.
            w.writerow(["date"] + CSV_COLUMNS)
            for d in dates:
                w.writerow([d] + [closes[d].get(a, "") for a in CSV_COLUMNS])
        os.replace(args.out_csv + ".tmp", args.out_csv)
    except OSError as e:
        return fail("cannot write output: %s" % e)
    print("stats: %d closes through %s; %d series, %d upcoming STRC "
          "payments, %d badges" % (len(dates), dates[-1], len(series),
                                    len(calendar["upcoming"]), len(badges)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
