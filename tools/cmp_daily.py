#!/usr/bin/env python3
"""Daily closes for the Maple Leaf comparison chart.

Writes one combined file, assets/data/cmp-daily.json: the sixteen screener
stocks plus three benchmarks (SPY, QQQ, BTC-USD).

Source: Yahoo chart API, unadjusted close (quote.close, never adjclose).
Equity and ETF dates are the America/New_York session date. BTC-USD dates
are the UTC day, because that is how the crypto daily bar is stamped.
YTD names keep the 31 Dec 2025 close as baseClose and start the series on
the next session. SPCX starts on its first session (12 Jun 2026); that
close is the baseline, not an IPO print.

Fails loud. A missing session, a null close, a Yahoo error, or a stock
baseline that disagrees with the pack by more than one cent aborts with
exit 1 and does not write. Closes are never invented or interpolated.

Pack roll (future-proofing §4, one-time build). After the daily file
is written, this tool also rolls the pack (assets/data/screener-pack.json,
the Desk tiles' YTD base) to the current year: each stock row's
baseClose becomes the close on the pack base date — the last close of
the prior year, or the listing close for a symbol listed after it —
ytdPct is recomputed against the row's stored price, and ytdBasis is
set: 'listing' while the year base predates the listing (SPCX in
2026), 'ytd' otherwise — so write_pack already writes 'ytd' for every
other stock row today, not only from 2027.
Only baseClose/ytdPct/ytdBasis are touched. The year is derived from
the latest session (the daily file's asOf), so the roll happens on
the first run of the new year, once the Dec 31 close is final. The
daily file itself keeps the launch base (31 Dec 2025) — only the
pack rolls. The pack check (build_symbol and validate_doc) compares
the pack's baseClose against the current year's base-date close, not
the launch close. A pack exactly one roll behind (the stored baseClose
is the previous year's base-date close) is also accepted — the roll
happens later in this run — so the first 2027 pack write does not stop
the daily and weekly jobs; anything else still fails loud. The pack
write is atomic and only happens
when something changed. --no-pack-write disables it; --check-only
and --fixture never write the pack. prices.yml already adds the pack
to its git-add list (the "Commit and push (fast-forward only,
retries)" step), so the rolled pack is committed.

History fallback (never invents a number). When Yahoo's close for a
bar is null, the Yahoo parser first looks the value up in the site's
own history (--history history.json, the ledger engine's daily closes,
keyed by date then symbol), then in the already shipped
cmp-daily.json (--shipped assets/data/cmp-daily.json, the value the
site already published for that symbol and date), and then in the
published per-symbol daily files in the weekly dir (stock-daily-<SYM>.json
for the sixteen stocks, ind-daily-*.json for the indicators — the same
directory as the weekly files, no new flag). A value found in any
source is used and logged as a FALLBACK line; a value in no source
still fails loud for that symbol. Every fallback value goes through
the same validation as a Yahoo close (finite, positive, rounded to
cents). History covers BTC, BRK.B, MSTR, PLTR, QQQ, SPY and TSLA of
the nineteen symbols (it also holds GLD and STRC, which this tool
does not carry); the other twelve symbols have no history entry, so
for them only the shipped file or the daily files can fill a null bar
— and only for a date already shipped. A null bar on a new session
with no site-held value still fails loud, as before. The fixture path
does not use the fallback: a fixture is the operator's exact bars.
For BTC the lookup uses the bar's UTC date, the same date the PR #19
fixture took from history for the null 24 Nov 2026 bar.

Frozen history wins over a Yahoo bar (P5: one canonical value). A
history.json value that is a FROZEN final close — present in closes,
not provisional, and not a non-Yahoo fallback — is the site's canonical
value for that symbol and date, even when Yahoo's fresh pull disagrees
(e.g. a data-branch heal correcting a close Yahoo got wrong, as with
BTC 2026-12-08: Yahoo $47,297.52, Tiingo final $47,287.28). When
--history is given, a Yahoo bar whose (symbol, date) is frozen in
history is replaced by the frozen value and logged as a FALLBACK line
with source 'site history (frozen)'. Measured Dec 9, 2026: Yahoo's
fresh pull agrees with history at cents precision on every date for
all seven history symbols, so the rule changes nothing today except a
healed date. A non-Yahoo fallback value (Coinbase etc.) is never
frozen and never overrides a Yahoo bar; a provisional BTC date is
never frozen either.

Visibility (never a failure). Fallback use is counted in the run log
AND surfaced outside it: a section in the GitHub job summary
($GITHUB_STEP_SUMMARY, written whenever the variable is set; "0
fallbacks" is written too, so an absent section means the tool did not
run) and, with --status-out FILE, a small JSON file
{"tool": "cmp_daily", "fallbacks": {"count", "bySource", "items"}}.
Writing either never changes the exit code: a fallback is by design.

usage:
  python3 tools/cmp_daily.py [--out assets/data/cmp-daily.json] [--pack assets/data/screener-pack.json] [--history history.json] [--shipped assets/data/cmp-daily.json] [--status-out FILE] [--no-pack-write]
  python3 tools/cmp_daily.py --fixture bars.json --pack pack.json --out FILE [--now ISO]
  python3 tools/cmp_daily.py --check-only [--out assets/data/cmp-daily.json] [--pack ...] [--weekly-dir assets/data]
"""
import json, math, os, sys, time, datetime as dt, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stock_weekly as sw

# kind stock|benchmark, calendar nyse|utc, basis launch|listing.
# 'launch' is the 31 Dec 2025 base (since launch); 'listing' is the first session.
SPECS = {
    'TSLA': {'kind': 'stock', 'yahoo': 'TSLA', 'calendar': 'nyse', 'basis': 'launch', 'base': '2025-12-31', 'first': '2026-01-02'},
    'PLTR': {'kind': 'stock', 'yahoo': 'PLTR', 'calendar': 'nyse', 'basis': 'launch', 'base': '2025-12-31', 'first': '2026-01-02'},
    'MSTR': {'kind': 'stock', 'yahoo': 'MSTR', 'calendar': 'nyse', 'basis': 'launch', 'base': '2025-12-31', 'first': '2026-01-02'},
    'IBIT': {'kind': 'stock', 'yahoo': 'IBIT', 'calendar': 'nyse', 'basis': 'launch', 'base': '2025-12-31', 'first': '2026-01-02'},
    'MU':   {'kind': 'stock', 'yahoo': 'MU',   'calendar': 'nyse', 'basis': 'launch', 'base': '2025-12-31', 'first': '2026-01-02'},
    'META': {'kind': 'stock', 'yahoo': 'META', 'calendar': 'nyse', 'basis': 'launch', 'base': '2025-12-31', 'first': '2026-01-02'},
    'SPCX': {'kind': 'stock', 'yahoo': 'SPCX', 'calendar': 'nyse', 'basis': 'listing', 'base': '2026-06-12', 'first': '2026-06-12'},
    # New Desk stocks added 9 Nov 2026 (same YTD baseline as the original
    # seven). BRK.B's Yahoo symbol is BRK-B (hyphen) — a raw 'BRK.B'
    # fetch would 404, same as tools/stock_weekly.py YAHOO_MAP.
    'BRK.B': {'kind': 'stock', 'yahoo': 'BRK-B', 'calendar': 'nyse', 'basis': 'launch', 'base': '2025-12-31', 'first': '2026-01-02'},
    'AAPL': {'kind': 'stock', 'yahoo': 'AAPL', 'calendar': 'nyse', 'basis': 'launch', 'base': '2025-12-31', 'first': '2026-01-02'},
    'AMZN': {'kind': 'stock', 'yahoo': 'AMZN', 'calendar': 'nyse', 'basis': 'launch', 'base': '2025-12-31', 'first': '2026-01-02'},
    'MSFT': {'kind': 'stock', 'yahoo': 'MSFT', 'calendar': 'nyse', 'basis': 'launch', 'base': '2025-12-31', 'first': '2026-01-02'},
    'NFLX': {'kind': 'stock', 'yahoo': 'NFLX', 'calendar': 'nyse', 'basis': 'launch', 'base': '2025-12-31', 'first': '2026-01-02'},
    'SPOT': {'kind': 'stock', 'yahoo': 'SPOT', 'calendar': 'nyse', 'basis': 'launch', 'base': '2025-12-31', 'first': '2026-01-02'},
    'XYZ':  {'kind': 'stock', 'yahoo': 'XYZ', 'calendar': 'nyse', 'basis': 'launch', 'base': '2025-12-31', 'first': '2026-01-02'},
    'GOOGL': {'kind': 'stock', 'yahoo': 'GOOGL', 'calendar': 'nyse', 'basis': 'launch', 'base': '2025-12-31', 'first': '2026-01-02'},
    'NVDA': {'kind': 'stock', 'yahoo': 'NVDA', 'calendar': 'nyse', 'basis': 'launch', 'base': '2025-12-31', 'first': '2026-01-02'},
    'SPY':  {'kind': 'benchmark', 'yahoo': 'SPY', 'calendar': 'nyse', 'basis': 'launch', 'base': '2025-12-31', 'first': '2026-01-02'},
    'QQQ':  {'kind': 'benchmark', 'yahoo': 'QQQ', 'calendar': 'nyse', 'basis': 'launch', 'base': '2025-12-31', 'first': '2026-01-02'},
    'BTC':  {'kind': 'benchmark', 'yahoo': 'BTC-USD', 'calendar': 'utc', 'basis': 'launch', 'base': '2025-12-31', 'first': '2026-01-01'},
}
ORDER = ['TSLA', 'PLTR', 'MSTR', 'IBIT', 'MU', 'META', 'SPCX', 'BRK.B', 'AAPL', 'AMZN', 'MSFT', 'NFLX', 'SPOT', 'XYZ', 'GOOGL', 'NVDA', 'SPY', 'QQQ', 'BTC']

# Reverse map: Yahoo symbol -> site symbol. Only two differ (BTC-USD
# vs BTC, BRK-B vs BRK.B); the rest are identical. The fallback
# sources (history.json, shipped cmp-daily.json) are keyed by the SITE
# symbol, so a null Yahoo close must be looked up under it -- without
# this the fallback silently misses for BTC and BRK.B and the tool
# fails loud even though the site already holds the value.
YAHOO_TO_SITE = {spec['yahoo']: key for key, spec in SPECS.items()}


def closes_from_pairs(sym, pairs, calendar, history=None, shipped=None, fallbacks=None, daily=None, frozen=None):
    """pairs: iterable of (unix_seconds, close). Dates follow `calendar`.
    `history` is the history.json closes dict ({date: {symbol: close}});
    `shipped` is the already shipped cmp-daily.json as {sym: {date: close}};
    `daily` is the published per-symbol daily files as {sym: {date: close}}.
    When a close is null and fallback sources are given, the value is
    looked up there (history first, shipped second, daily files third) and
    each use is recorded in `fallbacks` (a list of (sym, date, close, source));
    with no source holding the value it raises, as before. Callers that
    pass no sources (the fixture path) keep the old strict behaviour:
    any null close raises. A null timestamp always raises — there is no
    date to look a value up under. `frozen` is the set of (symbol,
    date-str) pairs whose history value is a frozen final close: when a
    non-null Yahoo bar disagrees with a frozen history value, the frozen
    value wins and the use is recorded in `fallbacks` with source
    'site history (frozen)' — see the module docstring."""
    out = {}
    for t, c in pairs:
        if t is None:
            raise RuntimeError(f'{sym}: null timestamp — refusing to skip')
        if calendar == 'utc':
            day = dt.datetime.fromtimestamp(int(t), dt.timezone.utc).date()
        else:
            day = dt.datetime.fromtimestamp(int(t), sw.NY).date()
        if day in out:
            raise RuntimeError(f'{sym}: duplicate close {day}')
        if c is None:
            # A null Yahoo close on a real bar date. The site may already
            # hold that symbol and date (history first, shipped file
            # second, daily files third). A fallback value is logged by the
            # caller; a value in no source still fails loud. No holiday/weekend skip
            # is needed here (unlike the screener's indicators): Yahoo
            # returns bars only for equity sessions, and BTC trades every
            # day, so a null in a returned bar is always a real gap.
            v, src = _fallback_value(sym, day, history, shipped, daily)
            if v is None:
                raise RuntimeError(f'{sym}: null close on {day} — refusing to skip or fill')
            if fallbacks is not None:
                fallbacks.append((sym, day, v, src))
            out[day] = v
            continue
        if isinstance(c, bool) or not isinstance(c, (int, float)) or not math.isfinite(float(c)) or float(c) <= 0:
            raise RuntimeError(f'{sym}: bad close {c!r}')
        v = sw.cents(c)
        if frozen is not None and history is not None and (sym, day.isoformat()) in frozen:
            # Frozen final close: the site's canonical value wins over
            # Yahoo's fresh bar (P5). Only a differing value is logged.
            hv = (history.get(day.isoformat()) or {}).get(sym)
            if isinstance(hv, bool) or not isinstance(hv, (int, float)) or not math.isfinite(hv) or hv <= 0:
                hv = None
            if hv is not None and sw.cents(hv) != v:
                if fallbacks is not None:
                    fallbacks.append((sym, day, sw.cents(hv), 'site history (frozen)'))
                v = sw.cents(hv)
        out[day] = v
    if not out:
        raise RuntimeError(f'{sym}: no closes')
    return out


def closes_from_yahoo_payload(sym, payload, calendar, history=None, shipped=None, fallbacks=None, daily=None, frozen=None):
    meta = payload.get('meta') or {}
    cur = meta.get('currency')
    if cur not in (None, 'USD'):
        raise RuntimeError(f'{sym}: currency {cur!r} is not USD')
    try:
        q = payload['indicators']['quote'][0]
        ts = payload['timestamp']
    except (KeyError, IndexError, TypeError) as e:
        raise RuntimeError(f'{sym}: Yahoo payload missing closes ({type(e).__name__})')
    # `sym` is the Yahoo symbol (BTC-USD, BRK-B); the fallback sources
    # are keyed by the site symbol (BTC, BRK.B). Map it so the lookup
    # hits and the FALLBACK line names the site symbol.
    return closes_from_pairs(YAHOO_TO_SITE.get(sym, sym), zip(ts, q.get('close') or []), calendar, history, shipped, fallbacks, daily, frozen)


def fetch_yahoo(spec, history=None, shipped=None, fallbacks=None, daily=None, frozen=None):
    sym = spec['yahoo']
    since = dt.date.fromisoformat(spec['base'])
    p1 = int(dt.datetime(since.year, since.month, since.day, tzinfo=dt.timezone.utc).timestamp()) - 5 * 86400
    p2 = int(time.time()) + 2 * 86400
    url = f'https://query1.finance.yahoo.com/v8/finance/chart/{sym}?period1={p1}&period2={p2}&interval=1d'
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 paperstreet-cmp-daily'})
    try:
        with urllib.request.urlopen(req, timeout=30) as f:
            body = json.load(f)
    except Exception as e:
        raise RuntimeError(f'{sym}: Yahoo fetch failed ({type(e).__name__}: {e})')
    err = (body.get('chart') or {}).get('error')
    res = (body.get('chart') or {}).get('result') or []
    if not res:
        raise RuntimeError(f'{sym}: Yahoo returned no result ({err})')
    return closes_from_yahoo_payload(spec['yahoo'], res[0], spec['calendar'], history, shipped, fallbacks, daily, frozen)


def load_history(path):
    """Load the site's history.json (the ledger engine's daily closes).
    Returns {date_str: {symbol: close}} or None if the file cannot be
    read. Values are validated on use (finite, positive); a bad value
    is treated as no value, never used. History covers BTC, BRK.B,
    MSTR, PLTR, QQQ, SPY and TSLA of the nineteen symbols here (it
    also holds GLD and STRC, which this tool does not carry); the
    other twelve symbols have no entry."""
    try:
        with open(path) as f:
            doc = json.load(f)
    except Exception as e:
        print(f'WARNING history unreadable ({path}): {type(e).__name__}: {e}; continuing without history fallback', file=sys.stderr)
        return None
    closes = doc.get('closes')
    if not isinstance(closes, dict):
        print(f'WARNING history has no closes dict ({path}); continuing without history fallback', file=sys.stderr)
        return None
    return closes


def load_history_frozen(path):
    """The set of (site_symbol, date_str) pairs whose history.json value
    is a FROZEN final close — the site's canonical value for that symbol
    and date (P5). A value is frozen when it is present in closes, is
    not provisional, and is not a non-Yahoo fallback: a fallback_sources
    entry whose source does not start with 'yahoo' (e.g.
    'coinbase-unchecked') is a provisional stand-in, never frozen; a
    'yahoo-unchecked-frozen' entry is a Yahoo value the rebuild froze,
    so it counts. Returns an empty set (never None) when the file cannot
    be read, so the caller simply has no frozen overrides."""
    try:
        with open(path) as f:
            doc = json.load(f)
    except Exception as e:
        print(f'WARNING history unreadable for frozen set ({path}): {type(e).__name__}: {e}; continuing without frozen overrides', file=sys.stderr)
        return set()
    closes = doc.get('closes')
    if not isinstance(closes, dict):
        return set()
    prov = set(doc.get('btc_provisional') or [])
    fb = doc.get('fallback_sources') or {}
    out = set()
    for d, per in closes.items():
        if not isinstance(per, dict):
            continue
        for sym in per:
            if sym == 'BTC' and d in prov:
                continue
            src = ((fb.get(d) or {}).get(sym)) if isinstance(fb, dict) else None
            if src is not None and not str(src).startswith('yahoo'):
                continue
            out.add((sym, d))
    return out


def load_shipped_cmp(path):
    """Load the already shipped cmp-daily.json (the combined file, the
    value the site already published for each symbol and date).
    Returns {sym: {date: close}} or an empty dict if the file is
    missing or unreadable. Used as the second fallback source for a
    null Yahoo bar, after history."""
    try:
        with open(path) as f:
            doc = json.load(f)
    except Exception:
        return {}
    out = {}
    for sym, s in (doc.get('symbols') or {}).items():
        per = {}
        for d, c in zip(s.get('dates') or [], s.get('closes') or []):
            try:
                day = dt.date.fromisoformat(d)
            except Exception:
                continue
            if isinstance(c, bool) or not isinstance(c, (int, float)) or not math.isfinite(c) or c <= 0:
                continue
            per[day] = c
        if per:
            out[sym] = per
    return out


def load_shipped_daily(weekly_dir):
    """Load the published per-symbol daily files from the weekly dir
    (the same directory as the weekly files, no new flag):
    stock-daily-<SYM>.json for the sixteen stocks (days: [{date, close}])
    and ind-daily-*.json for the indicators (dia->DIA, gold->GOLD,
    us10y->US10Y, vix->VIX, wti->WTI; none are cmp symbols, loaded for
    completeness). Returns {sym: {date: close}} or an empty dict if the
    directory is missing. Used as the third fallback source for a null
    Yahoo bar, after history and the shipped cmp-daily file — this is
    what fills IBIT (and the other eleven non-history stocks) for a
    date the daily files already published."""
    out = {}
    if not weekly_dir:
        return out
    files = [(sym, f'stock-daily-{sym}.json') for sym in ORDER if SPECS[sym]['kind'] == 'stock']
    files += [('DIA', 'ind-daily-dia.json'), ('GOLD', 'ind-daily-gold.json'),
              ('US10Y', 'ind-daily-us10y.json'), ('VIX', 'ind-daily-vix.json'),
              ('WTI', 'ind-daily-wti.json')]
    for sym, name in files:
        try:
            doc = json.load(open(os.path.join(weekly_dir, name)))
        except Exception:
            continue
        per = {}
        for row in doc.get('days') or []:
            try:
                day = dt.date.fromisoformat(row['date'])
                c = row['close']
            except Exception:
                continue
            if isinstance(c, bool) or not isinstance(c, (int, float)) or not math.isfinite(c) or c <= 0:
                continue
            per[day] = c
        if per:
            out[sym] = per
    return out


def _fallback_value(sym, day, history, shipped, daily=None):
    """Look up a null Yahoo close in the site's own records. History
    first (the ledger), then the shipped cmp-daily file, then the
    published per-symbol daily files. Returns the rounded close and a
    source label, or (None, None) if no source holds a valid value for
    that symbol and date. Never invents a number: a missing or invalid
    value is no value."""
    if history is not None:
        try:
            v = (history.get(day.isoformat()) or {}).get(sym)
        except Exception:
            v = None
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
            v = None
        if v is not None:
            return sw.cents(v), 'site history'
    if shipped is not None:
        v = (shipped.get(sym) or {}).get(day)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
            v = None
        if v is not None:
            return sw.cents(v), 'shipped cmp-daily file'
    if daily is not None:
        v = (daily.get(sym) or {}).get(day)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
            v = None
        if v is not None:
            return sw.cents(v), 'shipped stock-daily file'
    return None, None


def closes_from_fixture(sym, rows, calendar):
    pairs = []
    for row in rows:
        day = dt.date.fromisoformat(row['date'])
        # Stamp noon UTC / noon ET so the calendar split is unambiguous.
        if calendar == 'utc':
            stamp = int(dt.datetime(day.year, day.month, day.day, 12, tzinfo=dt.timezone.utc).timestamp())
        else:
            stamp = int(dt.datetime(day.year, day.month, day.day, 12, tzinfo=sw.NY).timestamp())
        pairs.append((stamp, row['close']))
    return closes_from_pairs(sym, pairs, calendar)


def expected_days(spec, first, last):
    if spec['calendar'] == 'utc':
        d, out = first, []
        while d <= last:
            out.append(d)
            d += dt.timedelta(days=1)
        return out
    return sw.expected_sessions(first, last)


def pack_base_date(sym, cutoff, closes=None):
    """The date whose close the pack's baseClose must equal (the MUST
    in report §4): the last close of the prior year for the year of
    the latest session (cutoff), or the listing date for a symbol
    listed after that date. The pack's baseClose is the tile-YTD
    base — it rolls every January — while the daily file keeps the
    launch base (2025-12-31) in its own baseClose. The year is
    derived from the latest session, so the roll happens on the
    first run of the new year, once the Dec 31 close is final."""
    spec = SPECS[sym]
    year_base = dt.date(cutoff.year - 1, 12, 31)
    if spec['basis'] == 'listing':
        listing = dt.date.fromisoformat(spec['base'])
        if listing > year_base:
            return listing
    # 31 Dec is not always a session (Sun 31 Dec 2028 -> the Jan 2029
    # roll): the base is the last session on or before it.
    if closes:
        cand = [d for d in closes if d <= year_base]
        if cand and (year_base - max(cand)).days <= 10:
            return max(cand)
    d = year_base
    while not sw.is_session_day(d):
        d -= dt.timedelta(days=1)
    return d


def pack_close_matches(sym, closes, pack_base, cutoff):
    """True when the pack's baseClose equals the close on the pack base
    date for the cutoff's year, or on the previous year's pack base
    date. The second case is the legitimate January transition: the
    pack is rolled by write_pack, which runs AFTER this check, so on
    the first run of a new year the stored pack is exactly one roll
    behind. A pack matching neither is a data error and still fails
    loud (the MUST in report §4). `closes` maps date -> close and
    must include the launch-base close under the base date (the daily
    file keeps it in baseClose, not in the series)."""
    pbd = pack_base_date(sym, cutoff, closes)
    if pbd in closes and abs(closes[pbd] - float(pack_base)) <= 0.01:
        return True
    prev = pack_base_date(sym, dt.date(cutoff.year - 1, 1, 15), closes)
    if prev != pbd and prev in closes and abs(closes[prev] - float(pack_base)) <= 0.01:
        return True
    return False


def build_symbol(sym, closes, now, pack_row):
    spec = SPECS[sym]
    now = sw.parse_now(now)
    cutoff = sw.cutoff_date(now) if spec['calendar'] == 'nyse' else _utc_cutoff(now)
    first = dt.date.fromisoformat(spec['first'])
    base_day = dt.date.fromisoformat(spec['base'])
    if base_day not in closes:
        raise RuntimeError(f'{sym}: missing baseline session {base_day} — not writing')
    if first > cutoff:
        raise RuntimeError(f'{sym}: no completed session yet (first {first}, cutoff {cutoff})')
    missing = [d.isoformat() for d in expected_days(spec, first, cutoff) if d not in closes]
    if missing:
        sample = ', '.join(missing[:12])
        more = '' if len(missing) <= 12 else f' (+{len(missing) - 12} more)'
        raise RuntimeError(f'{sym}: missing {len(missing)} session(s): {sample}{more} — not writing')
    base_close = closes[base_day]
    if pack_row is not None:
        pack_base = pack_row.get('baseClose')
        if not isinstance(pack_base, (int, float)) or isinstance(pack_base, bool):
            raise RuntimeError(f'{sym}: pack baseClose missing')
        # MUST (§4): the pack's baseClose is the tile-YTD base — the
        # current year's base-date close — not the launch close the
        # daily file keeps in its own baseClose. One roll behind is
        # legitimate (the pack is rolled by write_pack later in this
        # run); anything else is a data error.
        pbd = pack_base_date(sym, cutoff, closes)
        if pbd not in closes:
            raise RuntimeError(f'{sym}: missing pack base session {pbd} — not writing')
        if not pack_close_matches(sym, closes, pack_base, cutoff):
            raise RuntimeError(f'{sym}: pack base {pbd} close {closes[pbd]} != pack baseClose {pack_base} — not writing')
        sw.pack_roll_behind_warning(sym, closes, pack_base, cutoff, pack_base_date)
    dates, vals = [], []
    for d in sorted(closes):
        if first <= d <= cutoff:
            dates.append(d.isoformat())
            vals.append(closes[d])
    if not dates:
        raise RuntimeError(f'{sym}: empty series')
    if dates != sorted(dates) or len(dates) != len(set(dates)):
        raise RuntimeError(f'{sym}: dates not strictly ascending')
    return {
        'kind': spec['kind'],
        'yahoo': spec['yahoo'],
        'calendar': spec['calendar'],
        'basis': spec['basis'],
        'baseDate': spec['base'],
        'baseClose': base_close,
        'firstSession': spec['first'],
        'dates': dates,
        'closes': vals,
    }


def _utc_cutoff(now):
    """Last completed UTC day. A calendar day is final at 00:15 UTC the next day."""
    now = sw.parse_now(now).astimezone(dt.timezone.utc)
    day = now.date()
    if (now.hour, now.minute) < (0, 15):
        day -= dt.timedelta(days=1)
    day -= dt.timedelta(days=1)
    return day


def check_btc_cutoff(built, now):
    """BTC is UTC-calendar: its last date must equal the UTC cutoff, not
    the NYSE asOf. A run before 00:15 UTC ends BTC a day behind asOf —
    correct by design (the still-forming UTC bar is dropped, never
    written). Returns an error string, or None when the invariant
    holds (or BTC was not built, e.g. a fixture run without it)."""
    if 'BTC' not in built:
        return None
    utc_cut = _utc_cutoff(now).isoformat()
    last = built['BTC']['dates'][-1]
    if last != utc_cut:
        return f'BTC: last {last} != UTC cutoff {utc_cut}'
    return None


def build_doc(symbols, now):
    now = sw.parse_now(now)
    # asOf is the equity cutoff (what the page labels). BTC may end the same UTC day.
    as_of = sw.cutoff_date(now)
    return {
        'source': 'Yahoo chart API unadjusted daily close',
        'asOf': as_of.isoformat(),
        'asOfLabel': sw.dlabel(as_of),
        'unit': 'usd',
        'note': 'Dated snapshot of daily closes. Not a live quote.',
        'symbols': symbols,
    }


def validate_doc(doc, pack_rows, weekly_dir=None, require_all=False):
    bad = []
    if doc.get('unit') != 'usd':
        bad.append(f'unit {doc.get("unit")!r}')
    if not doc.get('asOf') or not doc.get('asOfLabel'):
        bad.append('missing asOf')
    symbols = doc.get('symbols')
    if not isinstance(symbols, dict) or not symbols:
        return bad + ['no symbols']
    for sym in ORDER:
        if sym not in symbols:
            if require_all and SPECS[sym]['kind'] == 'stock':
                bad.append(f'{sym}: missing')
            continue
        s = symbols[sym]
        spec = SPECS[sym]
        dates, closes = s.get('dates') or [], s.get('closes') or []
        if len(dates) != len(closes) or len(dates) < 2:
            bad.append(f'{sym}: dates/closes length'); continue
        if dates != sorted(set(dates)):
            bad.append(f'{sym}: dates not strictly ascending unique')
        if sw.norm_basis(s.get('basis')) != spec['basis'] or s.get('baseDate') != spec['base'] or s.get('firstSession') != spec['first']:
            bad.append(f'{sym}: basis/base/first mismatch {s.get("basis")} {s.get("baseDate")} {s.get("firstSession")}')
        if s.get('kind') != spec['kind']:
            bad.append(f'{sym}: kind {s.get("kind")}')
        try:
            first = dt.date.fromisoformat(dates[0])
            last = dt.date.fromisoformat(dates[-1])
            want_first = dt.date.fromisoformat(spec['first'])
        except Exception:
            bad.append(f'{sym}: bad date'); continue
        if first != want_first:
            bad.append(f'{sym}: first date {dates[0]} != {spec["first"]}')
        if last.isoformat() != doc.get('asOf') and spec['calendar'] == 'nyse':
            bad.append(f'{sym}: last {dates[-1]} != asOf {doc.get("asOf")}')
        for c in closes:
            if isinstance(c, bool) or not isinstance(c, (int, float)) or not math.isfinite(c) or c <= 0:
                bad.append(f'{sym}: bad close {c!r}'); break
        # Gap check against the calendar between first and last.
        have = set(dates)
        end = last
        missing = [d.isoformat() for d in expected_days(spec, want_first, end) if d.isoformat() not in have]
        if missing:
            bad.append(f'{sym}: gap {missing[:6]}')
        base = s.get('baseClose')
        if not isinstance(base, (int, float)) or isinstance(base, bool):
            bad.append(f'{sym}: bad baseClose')
        elif spec['basis'] == 'listing' and abs(closes[0] - float(base)) > 0.01:
            bad.append(f'{sym}: first close {closes[0]} != listing base {base}')
        if sym in (pack_rows or {}):
            pb = pack_rows[sym].get('baseClose')
            if isinstance(pb, (int, float)) and not isinstance(pb, bool):
                # MUST (§4): the pack holds the current year's
                # base-date close, not the launch base the file keeps.
                # The launch base date's close is the file's baseClose
                # (the series starts at firstSession); a later year
                # base is a date in the series. One roll behind is
                # legitimate (see pack_close_matches) — the run rolls
                # the pack after this check.
                cd = {dt.date.fromisoformat(d): c for d, c in zip(dates, closes)}
                cd[dt.date.fromisoformat(s['baseDate'])] = s['baseClose']
                if not pack_close_matches(sym, cd, pb, dt.date.fromisoformat(doc['asOf'])):
                    ybd = pack_base_date(sym, dt.date.fromisoformat(doc['asOf']), cd)
                    bad.append(f'{sym}: pack base {ybd} close {cd.get(ybd)} != pack {pb}')
        if weekly_dir and spec['kind'] == 'stock':
            path = os.path.join(weekly_dir, f'stock-weekly-{sym}.json')
            if os.path.exists(path):
                try:
                    w = json.load(open(path))
                    wlast = w['weeks'][-1]['close']
                    if abs(closes[-1] - float(wlast)) > 0.01:
                        bad.append(f'{sym}: daily last {closes[-1]} != weekly last {wlast}')
                except Exception as e:
                    bad.append(f'{sym}: weekly unreadable ({type(e).__name__})')
    return bad


def write_doc(path, doc):
    tmp = path + '.tmp'
    os.makedirs(os.path.dirname(os.path.abspath(path)) or '.', exist_ok=True)
    with open(tmp, 'w') as f:
        json.dump(doc, f, indent=2)
        f.write('\n')
    os.replace(tmp, path)


def fallback_report(fallbacks):
    """Structured view of the fallbacks used in this run (r1 review fix a):
    {'count': N, 'bySource': {label: n}, 'items': [{symbol, date, close,
    source}]}. Pure; the caller decides where to surface it."""
    by = {}
    for _sym, _day, _v, src in fallbacks:
        by[src] = by.get(src, 0) + 1
    return {
        'count': len(fallbacks),
        'bySource': by,
        'items': [{'symbol': sym, 'date': day.isoformat(), 'close': v, 'source': src}
                  for sym, day, v, src in fallbacks],
    }


def surface_fallbacks(fallbacks, status_path=None, summary_path=None):
    """Make fallback use visible outside the run log (r1 review fix a):
    a GitHub job-summary section (when GITHUB_STEP_SUMMARY is set, or
    summary_path is given) and an optional --status-out JSON file. This
    is reporting only and NEVER fails the job: a fallback is the
    designed behaviour, and any error while writing is swallowed with a
    warning on stderr. Returns the report dict."""
    rep = fallback_report(fallbacks)
    summary_path = summary_path or os.environ.get('GITHUB_STEP_SUMMARY')
    if summary_path:
        try:
            lines = []
            if rep['count']:
                lines.append(f"### :information_source: cmp-daily: {rep['count']} fallback(s) used")
                lines.append('Filled from the site\'s own records (never invented). The job is not failed by design.')
                lines.append('')
                lines.append('| source | count |')
                lines.append('|---|---|')
                for src, c in sorted(rep['bySource'].items()):
                    lines.append(f'| {src} | {c} |')
                lines.append('')
                lines.append('| symbol | date | close | source |')
                lines.append('|---|---|---|---|')
                for it in rep['items']:
                    lines.append(f"| {it['symbol']} | {it['date']} | {it['close']} | {it['source']} |")
            else:
                lines.append('### cmp-daily: 0 fallbacks used')
            with open(summary_path, 'a') as fh:
                fh.write('\n'.join(lines) + '\n')
        except Exception as e:
            print(f'WARNING could not write job summary: {type(e).__name__}: {e}', file=sys.stderr)
    if status_path:
        try:
            tmp = status_path + '.tmp'
            with open(tmp, 'w') as fh:
                json.dump({'tool': 'cmp_daily', 'fallbacks': rep}, fh, indent=2)
                fh.write('\n')
            os.replace(tmp, status_path)
        except Exception as e:
            print(f'WARNING could not write status file: {type(e).__name__}: {e}', file=sys.stderr)
    return rep


def write_pack(pack_path, pack, built, as_of, validate=None):
    """Roll the pack's tile-YTD base to the current year (§4 item 1).
    For each stock row, baseClose becomes the close on the pack base
    date (the last close of the prior year, or the listing close for
    a symbol listed after it), ytdPct is recomputed against the
    row's stored price, and ytdBasis is set ('listing' while the
    year base predates the listing, 'ytd' otherwise). Only
    baseClose/ytdPct/ytdBasis are touched — price, prevClose,
    dayChange, name and symbol are preserved, as are the indicators
    and the pack's top-level fields. The write is atomic (temp file
    + rename) and only happens when something actually changed, so
    a run in the same year is a no-op. Every number is checked
    finite and positive before writing. Returns a list of change
    descriptions (empty when nothing changed). Raises on a bad
    number or a missing base session — the caller fails loud and
    does not publish a half-updated state.
    Review fix (Dec 9, Ping Bot #2): validate BEFORE the pack file
    changes. The roll is applied to a copy, written to a temp file,
    the temp file is read back and checked (JSON parses, same rows,
    plus `validate(rows)` — the caller's validate_doc against the
    rolled rows — which returns a list of problems), and only a clean
    temp file is renamed over the pack. A failed check removes the
    temp file and raises, so the committed pack is never a rolled
    pack that failed validation."""
    import copy
    as_of_d = dt.date.fromisoformat(as_of)
    pack = copy.deepcopy(pack)
    rows = pack.get('rows') or []
    by_sym = {r['symbol']: r for r in rows if isinstance(r, dict) and 'symbol' in r}
    changes = []
    for sym in ORDER:
        spec = SPECS[sym]
        if spec['kind'] != 'stock':
            continue
        if sym not in built or sym not in by_sym:
            continue
        s = built[sym]
        _closes = {dt.date.fromisoformat(d): c for d, c in zip(s['dates'], s['closes'])}
        if s.get('baseDate'):
            _closes[dt.date.fromisoformat(s['baseDate'])] = s.get('baseClose')
        pbd = pack_base_date(sym, as_of_d, _closes)
        # The pack base close: the launch base date's close lives in
        # the file's baseClose (the series starts at firstSession),
        # any later year base is a date in the series.
        if pbd.isoformat() == s.get('baseDate'):
            new_base = s.get('baseClose')
        elif pbd.isoformat() in s['dates']:
            new_base = s['closes'][s['dates'].index(pbd.isoformat())]
        else:
            raise RuntimeError(f'{sym}: pack base session {pbd} not in daily series — not writing pack')
        row = by_sym[sym]
        price = row.get('price')
        if not isinstance(price, (int, float)) or isinstance(price, bool) or not math.isfinite(price) or price <= 0:
            raise RuntimeError(f'{sym}: pack price missing or bad — not writing pack')
        if not (isinstance(new_base, (int, float)) and math.isfinite(new_base) and new_base > 0):
            raise RuntimeError(f'{sym}: bad pack baseClose {new_base} — not writing pack')
        new_ytd = round((price / new_base - 1) * 100, 2)
        if not math.isfinite(new_ytd):
            raise RuntimeError(f'{sym}: bad pack ytdPct — not writing pack')
        # pbd == the listing date exactly when the year base predates
        # the listing (pack_base_date takes the max), so 'listing'
        # applies to 2026 only; from the first 2027 session pbd is
        # the Dec 31 2026 close and the basis flips to 'ytd'.
        new_basis = 'listing' if (spec['basis'] == 'listing' and pbd == dt.date.fromisoformat(spec['base'])) else 'ytd'
        old_base, old_ytd, old_basis = row.get('baseClose'), row.get('ytdPct'), row.get('ytdBasis')
        if old_base != new_base or old_ytd != new_ytd or old_basis != new_basis:
            changes.append(f'{sym}: baseClose {old_base} -> {new_base}, ytdPct {old_ytd} -> {new_ytd}, ytdBasis {old_basis!r} -> {new_basis!r}')
            row['baseClose'] = new_base
            row['ytdPct'] = new_ytd
            row['ytdBasis'] = new_basis
    if not changes:
        return []
    tmp = pack_path + '.tmp'
    try:
        with open(tmp, 'w') as f:
            json.dump(pack, f, indent=2)
            f.write('\n')
        with open(tmp) as f:
            back = json.load(f)
        back_rows = back.get('rows') or []
        if [r.get('symbol') for r in back_rows if isinstance(r, dict)] != \
           [r.get('symbol') for r in rows if isinstance(r, dict)]:
            raise RuntimeError('rolled pack rows changed on write — not writing pack')
        bad = validate(back_rows) if validate else []
        if bad:
            raise RuntimeError('rolled pack failed validation: ' + '; '.join(bad) + ' — not writing pack')
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    os.replace(tmp, pack_path)
    return changes


def main(argv):
    out, pack_path, fixture, now, check_only, weekly_dir, history_path, shipped_path, no_pack_write = (
        'assets/data/cmp-daily.json', 'assets/data/screener-pack.json', None, None, False, 'assets/data',
        None, 'assets/data/cmp-daily.json', False)
    status_out = None
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == '--out':
            out = argv[i + 1]; i += 2
        elif a == '--pack':
            pack_path = argv[i + 1]; i += 2
        elif a == '--fixture':
            fixture = argv[i + 1]; i += 2
        elif a == '--now':
            now = argv[i + 1]; i += 2
        elif a == '--weekly-dir':
            weekly_dir = argv[i + 1]; i += 2
        elif a == '--history':
            history_path = argv[i + 1]; i += 2
        elif a == '--shipped':
            shipped_path = argv[i + 1]; i += 2
        elif a == '--status-out':
            status_out = argv[i + 1]; i += 2
        elif a == '--check-only':
            check_only = True; i += 1
        elif a == '--no-pack-write':
            no_pack_write = True; i += 1
        else:
            print(f'unknown arg {a}', file=sys.stderr); return 2
    try:
        pack, rows = sw.load_pack(pack_path)
    except Exception as e:
        print(f'pack unreadable: {type(e).__name__}: {e}', file=sys.stderr); return 1
    fx = None
    if fixture:
        try:
            fx = json.load(open(fixture))
        except Exception as e:
            print(f'fixture unreadable: {type(e).__name__}: {e}', file=sys.stderr); return 1
        if now is None:
            now = fx.get('now')
    if check_only:
        try:
            doc = json.load(open(out))
        except Exception as e:
            print(f'cannot read {out}: {type(e).__name__}: {e}', file=sys.stderr); return 1
        bad = validate_doc(doc, rows, weekly_dir, require_all=True)
        for b in bad:
            print('BAD', b)
        print('cmp-daily', 'OK' if not bad else 'INVALID', out)
        return 1 if bad else 0
    want = [s for s in ORDER if (fx is None or s in (fx.get('symbols') or {}))]
    if not want:
        print('fixture has no symbols', file=sys.stderr); return 1
    history = load_history(history_path) if history_path else None
    frozen = load_history_frozen(history_path) if history_path else None
    shipped = load_shipped_cmp(shipped_path) if shipped_path else {}
    daily = load_shipped_daily(weekly_dir)
    fallbacks = []
    built = {}
    for sym in want:
        spec = SPECS[sym]
        pack_row = rows.get(sym) if spec['kind'] == 'stock' else None
        if spec['kind'] == 'stock' and pack_row is None:
            print(f'{sym}: not in pack — refusing', file=sys.stderr)
            print('cmp-daily: no file written', file=sys.stderr)
            return 1
        try:
            if fx is not None:
                closes = closes_from_fixture(sym, fx['symbols'][sym], spec['calendar'])
            else:
                closes = fetch_yahoo(spec, history, shipped, fallbacks, daily, frozen)
            built[sym] = build_symbol(sym, closes, now, pack_row)
        except Exception as e:
            print(f'FAILED {sym}: {e}', file=sys.stderr)
            print('cmp-daily: no file written', file=sys.stderr)
            return 1
    for sym, day, v, src in fallbacks:
        why = ('Yahoo bar overridden by frozen history' if src == 'site history (frozen)'
               else 'Yahoo null')
        print(f'FALLBACK {sym}: {day} close {v} from {src} ({why})')
    if fallbacks:
        print(f'cmp-daily: {len(fallbacks)} fallback(s) used (see FALLBACK lines above)')
    # Visible outside the run log (job summary + optional --status-out
    # JSON). Reporting only: never changes the exit code.
    rep = surface_fallbacks(fallbacks, status_out)
    if rep['count']:
        print('cmp-daily: fallbacks by source: ' + ', '.join(f'{k}={v}' for k, v in sorted(rep['bySource'].items())))
    doc = build_doc(built, now)
    # NYSE names must share the equity cutoff. A benchmark may end on asOf
    # or, for BTC, on the UTC cutoff, which can be the next calendar day.
    for sym, s in built.items():
        if SPECS[sym]['calendar'] == 'nyse' and s['dates'][-1] != doc['asOf']:
            print(f'FAILED {sym}: last {s["dates"][-1]} != asOf {doc["asOf"]}', file=sys.stderr)
            print('cmp-daily: no file written', file=sys.stderr)
            return 1
    btc_err = check_btc_cutoff(built, now)
    if btc_err:
        print(f'FAILED {btc_err}', file=sys.stderr)
        print('cmp-daily: no file written', file=sys.stderr)
        return 1
    bad = validate_doc(doc, rows, None if fx is not None else weekly_dir)
    if bad:
        print('FAILED validation: ' + '; '.join(bad), file=sys.stderr)
        print('cmp-daily: no file written', file=sys.stderr)
        return 1
    write_doc(out, doc)
    # Pack roll (§4 item 1): the tile-YTD base follows the current
    # year. Only in the real run — never on a fixture or --check-only
    # (a fixture is the operator's exact bars, and a check must not
    # write anything). A pack-write failure fails loud: the daily
    # file is already on disk, but the run returns 1 so the workflow
    # does not publish a half-updated state. (prices.yml's git-add
    # already includes assets/data/screener-pack.json, so the rolled
    # pack is committed.)
    if fx is None and not no_pack_write:
        try:
            changes = write_pack(pack_path, pack, built, doc['asOf'],
                                 validate=lambda r: validate_doc(doc, r, None if fx is not None else weekly_dir))
        except Exception as e:
            print(f'FAILED pack write: {e}', file=sys.stderr)
            print('cmp-daily: daily file written, pack NOT written', file=sys.stderr)
            return 1
        if changes:
            print('pack rolled:')
            for c in changes:
                print('  ' + c)
        else:
            print('pack unchanged (already on the current year base)')
    for sym in want:
        s = built[sym]
        print(f'{sym} days={len(s["dates"])} {s["dates"][0]}..{s["dates"][-1]} base={s["baseClose"]} last={s["closes"][-1]}')
    print('cmp-daily wrote', out)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
