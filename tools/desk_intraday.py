#!/usr/bin/env python3
"""Desk intraday refresh: keep the current week's Desk candle up to date.

Re-pulls ONLY the in-progress weekly candle for the 16 Desk stock pills
and the 8 indicator tiles on screener.html, every 15 minutes while NYSE
is open (plus one final run after the close). The candle is in progress,
not a live quote: the Pages CDN can lag ~10 min behind a push, so the
Desk shows the latest published candle, not a tick. Run by the
`desk-intraday` job in .github/workflows/desk-intraday.yml — never by
hand on main, never as a full rebuild (that is tools/stock_weekly.py /
tools/indicator_weekly.py).

For each symbol: load the shipped weekly file, fetch the current week's
daily bars from Yahoo, recompute ONLY the current week candle (open =
first bar's open in the week, high = max high to date, low = min low to
date, close = last bar's close to date, days = bars so far). If the
file's last week IS the current week, replace it in place; if it is a
past week, append the new current week. Past weeks that are final are
NEVER modified — the shipped weeks (including gold's flagged 30 Oct
close and WTI's 26 Oct week close, preserved pending review) stay
byte-identical. The one exception: a past week still marked in progress
is re-fetched and replaced with its final values before the new week is
appended, so a stale in-progress candle never freezes as a final week;
if it cannot be re-fetched and validated, the symbol is not appended
at all (the next 15-min tick retries).

Weeks follow each tool's existing convention: stocks by America/New_York
date, indicators by UTC date. Stocks fetch through the Yahoo map in
stock_weekly.YAHOO_MAP (BRK.B -> BRK-B); indicators through
indicator_weekly.SPECS (CADUSD is CADUSD=X, USD per 1 CAD, NOT
USDCAD=X).

Fails closed per symbol. A Yahoo error, empty bars, a null/inconsistent
bar, or a candle that fails validation keeps the last good file, warns,
and moves on to the next symbol. One narrow exception (Sunil, 17 Dec
2026): a daily bar in the CURRENT week whose envelope is impossible by
a small amount (Yahoo glitch: low above open by cents — DIA/XYZ/SPOT/
BRK.B all froze this way) is envelope-repaired from its own open/close
prints and logged as a FALLBACK line, instead of freezing the pill on
last week's candle; the inconsistency must be at most 1% of the close
or the symbol still fails closed, and historical bars (previous-week
finalisation, gap backfill) stay strict. See
stock_weekly.repair_envelope. A second narrow exception: a null-OHLC
bar inside the current week is skipped and logged as a FALLBACK line
when a later valid bar in that week proves the week continued; the
weekly candle aggregates the remaining bars, so the skipped day's
open/high/low/volume are absent until Yahoo restores it. A trailing
null, a current week with no valid bars, and historical nulls still
fail closed. See stock_weekly.resolve_null_skips. Every failure is named: the run prints a
::warning:: listing the stale symbols (and a plain log line with the same
names), so a run never passes quietly with part of the Desk stale. The
run FAILS (exit 1) if more than 3 symbols fail, if every symbol fails,
if a shipped file cannot be loaded, or if Yahoo rate-limits twice in a
row: a single HTTP 429 fails closed for that symbol only, but two
consecutive 429s abort the run (stop fetching, keep all last good files)
instead of hammering Yahoo. A transient Yahoo failure (HTTP 429, HTTP
5xx, network error or timeout) is retried once, after ~10 s, before the
symbol fails closed — so a single blip no longer loses a 15-minute
tick. The retry lives inside the one fetch call, so a symbol that fails
twice still counts once toward the two-consecutive-429 abort: the abort
still means two consecutive SYMBOLS failing, not two attempts. The file
is written ONLY if something changed (no empty writes, no timestamp-only writes).

Exit 0: every symbol processed (refreshed, appended, already up-to-date,
or skipped with no bars yet), with at most 3 failures (all named). A
--check-only run prints what would change and writes nothing.

The market-hours gate lives here too (--gate): the workflow's first
step asks this tool whether now (America/New_York) is inside a NYSE
session, so the cron alone is never trusted. Window: Mon-Fri
9:30 AM-4:45 PM ET (the 4:15-4:45 PM after-close final window; a late
Friday run still finalises the week for the weekend); on an early-close day
9:30 AM-1:30 PM ET.
Holidays come from stock_weekly.HOLIDAYS (2026-2028); early closes are
the official NYSE list in EARLY_CLOSES below (2026-2028). If the
America/New_York zone data is missing or stale (wrong DST offsets) the
gate skips the run — it never fetches with untrusted ET times.

usage:
  python3 tools/desk_intraday.py [--out-dir assets/data] [--now ISO]
  python3 tools/desk_intraday.py --check-only [--out-dir assets/data]
  python3 tools/desk_intraday.py --symbol TSLA [--out-dir assets/data]
  python3 tools/desk_intraday.py --fixture bars.json [--out-dir DIR] [--now ISO]
  python3 tools/desk_intraday.py --gate   # prints run=1|0 and final=1|0 for the workflow
  python3 tools/desk_intraday.py [--out-dir assets/data] --live-json desk-live.json
  python3 tools/desk_intraday.py --validate-live desk-live.json

--live-json PATH (5-minute Desk, option b): also writes ONE small file
with the current-week candle of every Desk symbol (the same validated
candle_for_week() result the weekly files get), for the `data` branch
next to prices.json, outside the Pages build. With --check-only the
weekly files are left untouched and only the live file is written.
The file is validated (finite, positive, consistent OHLC, right week)
before it is written; an invalid document is never written. See
LIVE_SCHEMA below for the format. --validate-live re-checks a file
(exit 1 if invalid), for the workflow before it publishes.
"""
import copy, datetime as dt, json, math, os, re, sys, time, urllib.error, urllib.request
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stock_weekly as SW
import indicator_weekly as IW

try:
    NY = ZoneInfo('America/New_York')
except Exception:
    # tzdata missing (a minimal container): do not crash on import — the
    # gate must still be able to run and skip. tz_healthy() reports False
    # and in_window() / main() fail safe (skip, never fetch).
    NY = None
UTC = dt.timezone.utc

STOCK_SYMS = ['TSLA', 'PLTR', 'MSTR', 'IBIT', 'MU', 'META', 'SPCX',
              'AAPL', 'AMZN', 'MSFT', 'NFLX', 'SPOT', 'XYZ', 'GOOGL', 'NVDA', 'BRK.B']
INDICATOR_KEYS = ['WTI', 'GOLD', 'US10Y', 'VIX', 'DIA', 'QQQ', 'CADUSD', 'DXY']
STOCK_FILES = {s: f'stock-weekly-{s}.json' for s in STOCK_SYMS}

# NYSE early closes (1:00 PM ET), from the official NYSE holiday calendar
# (nyse.com/trade/hours-calendars, NYSE Group release 23 Dec 2025).
# 2026 has two: Fri 27 Nov (day after Thanksgiving) and Thu 24 Dec
# (Christmas Eve). 2027 has one: Fri 26 Nov (day after Thanksgiving).
# 2028 has two: Mon 3 Jul (day before Independence Day) and Fri 24 Nov
# (day after Thanksgiving). There is NO stock early close on Thu 2 Jul
# 2026, Fri 2 Jul 2027, or on 31 Dec in either year — those are full
# sessions — and 24 Dec 2027 is a full holiday (Christmas observed),
# covered by HOLIDAYS, not an early close. An earlier draft of this list
# had 25 Nov 2026 / 24 Nov 2027 (the day BEFORE Thanksgiving) and the
# July-2 / Dec-31 dates; all were wrong and are corrected here.
EARLY_CLOSES = {
    '2026-11-27', '2026-12-24',
    '2027-11-26',
    '2028-07-03', '2028-11-24',
}

# Fail the run if more than a few symbols fail. A few isolated failures
# are expected (a symbol's Yahoo bar can be delayed); 4+ of 24 (more than
# 1 in 6) signals a systemic problem (Yahoo outage, bad deploy, broken
# file), so the run fails to surface it instead of passing quietly with
# most of the Desk stale. The failing symbols are named in a ::warning::
# (see main) either way.
MAX_SYMBOL_FAILURES = 3

# Backoff between the two attempts of one Yahoo fetch (see
# fetch_yahoo_payload). One retry only; a blip costs ~10 s, a sustained
# outage still aborts after two consecutive symbols (not attempts).
FETCH_RETRY_BACKOFF_S = 10
MIN_YAHOO_LOOKBACK_DAYS = 35

# --- live current-week file (desk-live.json, option b) ---
#
# LIVE_SCHEMA (v1). One object; keys:
#   v          1
#   kind       "desk-live"
#   asOf       ISO UTC time the file was built, e.g. "2026-11-13T19:40:12Z"
#   asOfLabel  same instant in ET, e.g. "13 Nov 2026, 2:40 PM ET"
#   sessionOpen  true while the NYSE session is open
#   symbols    {SYM: entry} for every Desk symbol (16 stocks + 8 tiles),
#              keyed like the tool (CADUSD, not USDCAD). An entry is
#              {"kind": "stock"|"indicator", "file": "<weekly file name>",
#               "status": "ok"|"skipped"|"failed"} and, only when
#              status is "ok", the current-week candle:
#               monday, sunday (ISO dates; stocks = ET weeks, indicators
#               = UTC weeks, as in their weekly files), days, open, high,
#               low, close, optional volume, inProgress (bool) and, for
#               stocks, lastSession (ISO date of the last daily bar).
#   failed     sorted list of symbols whose status is "failed".
# A consumer must ignore the file when asOf is too old, and any entry
# whose monday is not the week it is drawing (it then keeps the Pages
# weekly file's candle).
LIVE_VERSION = 1
LIVE_KIND = 'desk-live'
LIVE_MAX_BYTES = 16 * 1024
LIVE = {}   # (kind, sym) -> current-week entry, filled by refresh_stock / refresh_indicator

def _live_entry(kind, sym, candle, in_progress, last_session=None):
    e = {'kind': kind, 'file': STOCK_FILES[sym] if kind == 'stock' else IW.FILES[sym],
         'status': 'ok', 'monday': candle['monday'], 'sunday': candle['sunday'],
         'days': candle['days'], 'open': candle['open'], 'high': candle['high'],
         'low': candle['low'], 'close': candle['close'], 'inProgress': bool(in_progress)}
    if 'volume' in candle:
        e['volume'] = candle['volume']
    if last_session is not None:
        e['lastSession'] = last_session
    return e

def _finite_pos(v):
    return (not isinstance(v, bool)) and isinstance(v, (int, float)) and math.isfinite(v) and v > 0

def validate_live_doc(doc, expected=None):
    """Error strings for a desk-live document (empty == ok). Fail closed.

    `expected` is the set of symbols that must all be present (default:
    every Desk symbol). Every "ok" entry must carry a finite, positive,
    consistent OHLC candle for a Monday-Sunday week.
    """
    bad = []
    if not isinstance(doc, dict):
        return ['not an object']
    if doc.get('v') != LIVE_VERSION:
        bad.append(f"bad v {doc.get('v')!r}")
    if doc.get('kind') != LIVE_KIND:
        bad.append(f"bad kind {doc.get('kind')!r}")
    a = doc.get('asOf')
    try:
        if not (isinstance(a, str) and re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', a)):
            raise ValueError
        dt.datetime.strptime(a, '%Y-%m-%dT%H:%M:%SZ')
    except Exception:
        bad.append(f'bad asOf {a!r}')
    if not isinstance(doc.get('sessionOpen'), bool):
        bad.append('bad sessionOpen')
    syms = doc.get('symbols')
    if not isinstance(syms, dict) or not syms:
        return bad + ['no symbols']
    want = set(expected) if expected is not None else set(STOCK_SYMS) | set(INDICATOR_KEYS)
    missing = sorted(want - set(syms))
    extra = sorted(set(syms) - want)
    if missing:
        bad.append(f'missing symbols {missing}')
    if extra:
        bad.append(f'unknown symbols {extra}')
    failed = []
    for sym, e in syms.items():
        if not isinstance(e, dict):
            bad.append(f'{sym}: not an object'); continue
        st = e.get('status')
        if st not in ('ok', 'skipped', 'failed'):
            bad.append(f'{sym}: bad status {st!r}'); continue
        if e.get('kind') not in ('stock', 'indicator'):
            bad.append(f"{sym}: bad kind {e.get('kind')!r}")
        if st == 'failed':
            failed.append(sym)
        if st != 'ok':
            if any(k in e for k in ('open', 'high', 'low', 'close')):
                bad.append(f'{sym}: {st} entry must not carry a candle')
            continue
        for k in ('open', 'high', 'low', 'close'):
            if not _finite_pos(e.get(k)):
                bad.append(f'{sym}: bad {k} {e.get(k)!r}')
        if all(_finite_pos(e.get(k)) for k in ('open', 'high', 'low', 'close')):
            o, h, l, c = e['open'], e['high'], e['low'], e['close']
            if h < max(o, c) or l > min(o, c) or l > h:
                bad.append(f'{sym}: OHLC inconsistent o={o} h={h} l={l} c={c}')
        d = e.get('days')
        if isinstance(d, bool) or not isinstance(d, int) or not 1 <= d <= 7:
            bad.append(f'{sym}: bad days {d!r}')
        try:
            mon = dt.date.fromisoformat(e.get('monday'))
            sun = dt.date.fromisoformat(e.get('sunday'))
            if mon.weekday() != 0 or sun != mon + dt.timedelta(days=6):
                bad.append(f'{sym}: bad week {mon}..{sun}')
        except Exception:
            bad.append(f"{sym}: bad monday/sunday {e.get('monday')!r}/{e.get('sunday')!r}")
        if 'volume' in e:
            v = e['volume']
            if isinstance(v, bool) or not isinstance(v, int) or v < 0:
                bad.append(f'{sym}: bad volume {v!r}')
        if not isinstance(e.get('inProgress'), bool):
            bad.append(f'{sym}: bad inProgress')
    if sorted(doc.get('failed') or []) != sorted(failed) or not isinstance(doc.get('failed'), list):
        bad.append('failed list does not match the failed entries')
    return bad

def build_live_doc(now_et, statuses):
    """desk-live document from the LIVE collector and per-symbol statuses.

    `statuses` maps (kind, sym) -> 'ok'|'skipped'|'failed' for every
    target. A symbol whose refresh did not reach a validated current-week
    candle is "skipped" (no bars yet) or "failed" — never given a candle.
    """
    symbols = {}
    for (kind, sym), st in statuses.items():
        e = LIVE.get((kind, sym))
        if st == 'ok' and e is not None:
            symbols[sym] = dict(e)
        else:
            symbols[sym] = {'kind': kind,
                            'file': STOCK_FILES[sym] if kind == 'stock' else IW.FILES[sym],
                            'status': 'failed' if st == 'failed' else 'skipped'}
    now_utc = now_et.astimezone(UTC)
    return {
        'v': LIVE_VERSION, 'kind': LIVE_KIND,
        'asOf': now_utc.strftime('%Y-%m-%dT%H:%M:%SZ'),
        'asOfLabel': et_label(now_et.astimezone(NY)),
        'sessionOpen': session_open(now_et.astimezone(NY)),
        'symbols': {k: symbols[k] for k in sorted(symbols)},
        'failed': sorted(k for k, e in symbols.items() if e['status'] == 'failed'),
    }

def write_live_doc(path, doc, expected=None):
    """Validate, then write atomically. Raises (and writes nothing) if invalid."""
    bad = validate_live_doc(doc, expected)
    if bad:
        raise RuntimeError('desk-live document invalid: ' + '; '.join(bad))
    text = json.dumps(doc, separators=(',', ':'), sort_keys=False, allow_nan=False) + '\n'
    if len(text.encode()) > LIVE_MAX_BYTES:
        raise RuntimeError(f'desk-live document too big ({len(text)} bytes > {LIVE_MAX_BYTES})')
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)
    with open(path + '.tmp', 'w') as f:
        f.write(text)
    os.replace(path + '.tmp', path)
    return len(text.encode())

# --- market-hours gate (pure function; the workflow's first step) ---

_DEFAULT_ZONE = object()  # sentinel: tz_healthy() with no arg tests the module zone

def tz_healthy(zone=_DEFAULT_ZONE):
    """True only if the America/New_York zone loads AND its DST offsets are right.

    Guards against missing tzdata (ZoneInfo fails to load, NY is None) and
    stale tzdata (a zone whose rules are wrong). ET is UTC-5 in January and
    UTC-4 in July; anything else means the zone data cannot be trusted, so
    the gate skips the run instead of fetching with wrong times.
    """
    z = NY if zone is _DEFAULT_ZONE else zone
    if z is None:
        return False
    try:
        y = dt.datetime.now(dt.timezone.utc).year
        jan = dt.datetime(y, 1, 15, 12, 0, tzinfo=z).utcoffset()
        jul = dt.datetime(y, 7, 15, 12, 0, tzinfo=z).utcoffset()
        return jan == dt.timedelta(hours=-5) and jul == dt.timedelta(hours=-4)
    except Exception:
        return False

def in_window(now_et):
    """(inside, reason). `now_et` is an aware datetime in America/New_York.

    The gate is deliberately NYSE-only: the weekly files are stocks plus
    the eight indicators, and the stocks set the schedule. Consequence,
    documented rather than silently fixed: on an NYSE holiday when CME
    is open (MLK Day, Presidents Day, Juneteenth, Labor Day — CME runs
    a full or shortened session), the WTI/GOLD weekly candles lag one
    day and catch up on the next run. The live prices are unaffected —
    the prices.yml pipeline has no market-hours gate. A CME-aware
    gate (indicators-only runs on NYSE holidays) was considered and
    not built: it would need a third run type through the workflow and
    the final-run logic, for a one-day lag on two weekly candles.
    """
    if not tz_healthy():
        return False, 'America/New_York time zone data unavailable or stale — skipping run'
    now_et = now_et.astimezone(NY)
    d = now_et.date()
    if d.weekday() >= 5:
        return False, f'{d.isoformat()} is a weekend'
    if d.isoformat() in SW.HOLIDAYS:
        return False, f'{d.isoformat()} is an NYSE holiday'
    mins = now_et.hour * 60 + now_et.minute
    if d.isoformat() in EARLY_CLOSES:
        if 570 <= mins <= 810:  # 9:30 AM-1:30 PM ET
            return True, f'{d.isoformat()} is an early-close day, inside 9:30 AM-1:30 PM ET'
        return False, f'{d.isoformat()} is an early-close day, outside 9:30 AM-1:30 PM ET'
    # Every weekday's window runs to 4:45 PM ET (1005 min; widened from
    # 4:30 PM Mon-Thu on 13 Nov 2026, stage 3, so the :37 GitHub backup
    # cron also lands in the 4:15-4:45 PM final window). The Friday final run
    # marks the week as final for the weekend, so a GitHub run delayed
    # past 4:30 PM still gets in instead of leaving the week "in progress"
    # over the weekend.
    # Early-close days are unaffected (their window is separate, above).
    end = 1005
    if 570 <= mins <= end:  # 9:30 AM-4:45 PM ET
        return True, 'inside 9:30 AM-4:45 PM ET'
    return False, 'outside 9:30 AM-4:45 PM ET'

def final_run(now_et):
    """True only for the after-close FINAL run(s) of a session (stage 3).

    Inside the existing gate window (in_window) AND at/after the settle,
    15 minutes past the close: 4:15 PM ET (1:15 PM on an early-close
    day). So the final window is 4:15-4:45 PM ET Mon-Fri and 1:15-1:30 PM
    on an early-close day. The GitHub backup cron covers it with a :22
    tick at 17:22/18:22 UTC (1:22 PM ET in EDT/EST); cron-job.org also
    dispatches ticks there. Weekends, holidays,
    out-of-hours and a bad time zone are never final (in_window is
    False). Only a final run commits the weekly files to main and
    requests a Pages build; every other run publishes desk-live.json only.
    """
    inside, _ = in_window(now_et)
    if not inside:
        return False
    now_et = now_et.astimezone(NY)
    mins = now_et.hour * 60 + now_et.minute
    close_mins = 780 if now_et.date().isoformat() in EARLY_CLOSES else 960
    return mins >= close_mins + 15

def run_type(now_et):
    """'skip' | 'intraday' | 'final' for the workflow (see final_run)."""
    if not in_window(now_et)[0]:
        return 'skip'
    return 'final' if final_run(now_et) else 'intraday'

def session_open(now_et):
    """True if the NYSE session is open right now.

    9:30 AM to the close (4:00 PM, or 1:00 PM on an early-close day),
    on a weekday that is not an NYSE holiday. Used only for the
    in-progress label: while the session is open, the candle's close is
    today's in-progress print, not a completed session — so the label
    must not say "through last completed session".
    """
    d = now_et.date()
    if d.weekday() >= 5 or d.isoformat() in SW.HOLIDAYS:
        return False
    mins = now_et.hour * 60 + now_et.minute
    close_mins = 780 if d.isoformat() in EARLY_CLOSES else 960  # 1 PM / 4 PM
    return 570 <= mins < close_mins

# --- Yahoo fetch (windowed; parsing/validation reused from the existing tools) ---

class YahooRateLimited(RuntimeError):
    """Yahoo returned HTTP 429 (rate limit) for this symbol."""

def yahoo_symbol(sym):
    """Display ticker -> Yahoo symbol (BRK.B -> BRK-B; everything else unchanged)."""
    return SW.YAHOO_MAP.get(sym, sym)

def yahoo_url(ysym, since):
    now_s = int(time.time())
    since_p1 = int(dt.datetime(since.year, since.month, since.day, tzinfo=UTC).timestamp()) - 2 * 86400
    p1 = min(since_p1, now_s - MIN_YAHOO_LOOKBACK_DAYS * 86400)
    p2 = now_s + 2 * 86400
    return (f'https://query1.finance.yahoo.com/v8/finance/chart/{ysym}'
            f'?period1={p1}&period2={p2}&interval=1d')

def fetch_yahoo_payload(ysym, since, futures_intraday=False):
    """Fetch one symbol's Yahoo daily bars, with ONE retry on a transient failure.

    A transient failure (HTTP 429, HTTP 5xx, network error or timeout) is
    retried once after FETCH_RETRY_BACKOFF_S before the symbol fails
    closed. The retry lives inside this one call, so a symbol that fails
    twice still raises a single exception: main()'s consecutive-429
    counter counts the SYMBOL, not the attempt, and its meaning (two
    consecutive symbols failing aborts the run) is unchanged. Non-transient
    failures (other HTTP errors, a Yahoo response with no result) are not
    retried — retrying those cannot help.
    """
    url = yahoo_url(ysym, since)
    if futures_intraday:
        url = f'https://query1.finance.yahoo.com/v8/finance/chart/{ysym}?range=14d&interval=60m'
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 paperstreet-desk-intraday'})
    last_err = None
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(req, timeout=30) as f:
                j = json.load(f)
        except urllib.error.HTTPError as e:
            # HTTPError is a URLError subclass: it must be caught first.
            if e.code == 429:
                last_err = YahooRateLimited(f'Yahoo rate-limited {ysym} (HTTP 429)')
            elif e.code >= 500:
                last_err = RuntimeError(f'Yahoo fetch failed (HTTPError {e.code}: {e})')
            else:
                raise RuntimeError(f'Yahoo fetch failed (HTTPError {e.code}: {e})')
        except (urllib.error.URLError, TimeoutError) as e:
            last_err = RuntimeError(f'Yahoo fetch failed ({type(e).__name__}: {e})')
        except Exception as e:
            raise RuntimeError(f'Yahoo fetch failed ({type(e).__name__}: {e})')
        else:
            err = (j.get('chart') or {}).get('error')
            res = (j.get('chart') or {}).get('result') or []
            if not res:
                raise RuntimeError(f'Yahoo returned no result ({err})')
            return res[0]
        # Transient failure: one retry after a short backoff, then give up.
        if attempt == 1:
            print(f'{ysym}: transient Yahoo failure ({last_err}) — retrying once after {FETCH_RETRY_BACKOFF_S}s', file=sys.stderr)
            time.sleep(FETCH_RETRY_BACKOFF_S)
    raise last_err

def volumes_from_payload(payload, tz):
    """date -> summed-daily volume, from the same payload the OHLC came from.

    Returns {} when Yahoo carries no volume (indexes, FX): callers then
    keep the old candle's volume, or omit the field if it never had one.
    A volume entry that is missing or invalid for a bar in the current
    week also falls back to the old volume — volume is display-only and
    must never fail a candle.
    """
    try:
        q = payload['indicators']['quote'][0]
        vols = q.get('volume') or []
        ts = payload['timestamp']
    except (KeyError, IndexError, TypeError):
        return {}
    out = {}
    for t, v in zip(ts, vols):
        if t is None or v is None:
            continue
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0:
            continue
        out[dt.datetime.fromtimestamp(int(t), tz).date()] = int(v)
    return out

# --- fixture bars (offline tests; same shape as stock_weekly fixtures) ---

def bars_from_fixture_rows(sym, rows, nd, repair_from=None):
    """Validate fixture rows exactly like the Yahoo parsers do.

    `nd` is the rounding (2 for stocks, the SPECS decimals for indicators).
    A null / non-finite / non-positive / inconsistent row raises — the
    caller treats that as a per-symbol failure and keeps the last good file.
    `repair_from` (a Monday date) mirrors the Yahoo parsers: current-week
    rows with a small envelope inconsistency are repaired and logged,
    bracketed current-week null rows are skipped and logged, and
    everything else stays strict.
    """
    out = {}
    vols = {}
    null_days = []
    for row in rows:
        day = dt.date.fromisoformat(row['date'])
        vals = [row.get(k) for k in ('open', 'high', 'low', 'close')]
        if any(v is None for v in vals):
            if repair_from is not None and SW.week_monday(day) == repair_from:
                null_days.append(day)
                continue
            raise RuntimeError(f'{sym}: null OHLC on {day} — refusing to skip or fill')
        if day in out:
            raise RuntimeError(f'{sym}: duplicate fixture bar {day}')
        for name, v in zip(('open', 'high', 'low', 'close'), vals):
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
                raise RuntimeError(f'{sym}: bad {name} {v!r} on {day}')
        o, h, l, c = (float(format(float(v), f'.{nd}f')) for v in vals)
        if h < max(o, c) - 1e-9 or l > min(o, c) + 1e-9 or l > h:
            if repair_from is not None and SW.week_monday(day) == repair_from:
                h, l = SW.repair_envelope(sym, day, o, h, l, c)
            else:
                raise RuntimeError(f'{sym}: OHLC inconsistent on {day}: o={o} h={h} l={l} c={c}')
        out[day] = {'open': o, 'high': max(h, o, c), 'low': min(l, o, c), 'close': c}
        if row.get('volume') is not None:
            v = row['volume']
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0:
                raise RuntimeError(f'{sym}: bad volume {v!r} on {day}')
            vols[day] = int(v)
    SW.resolve_null_skips(sym, null_days, out, repair_from)
    if not out:
        raise RuntimeError(f'{sym}: fixture has no daily bars')
    return out, vols

# --- candle build + validation ---

def candle_for_week(bars, monday, vols=None, old_volume=None):
    """Current-week candle from daily bars, or None when the week has no bars yet."""
    ds = sorted(d for d in bars if SW.week_monday(d) == monday)
    if not ds:
        return None
    rows = [bars[d] for d in ds]
    sun = monday + dt.timedelta(days=6)
    candle = {
        'monday': monday.isoformat(), 'sunday': sun.isoformat(),
        'label': f"{SW.dlabel(monday)} \u2013 {SW.dlabel(sun)}",
        'days': len(ds), 'open': rows[0]['open'],
        'high': max(r['high'] for r in rows), 'low': min(r['low'] for r in rows),
        'close': rows[-1]['close'],
    }
    # Volume is display-only and only where the shipped file already has
    # it (stocks, WTI, gold). Sum the week's daily volumes when Yahoo /
    # the fixture has all of them; otherwise keep the old week's volume.
    # Yahoo returns zero volumes for indexes/FX (US10Y, VIX, CADUSD,
    # DXY) — a zero sum is NOT a volume, so those files keep no volume
    # field at all rather than gaining a bogus "volume": 0.
    if vols is not None and all(d in vols for d in ds):
        total = sum(vols[d] for d in ds)
        if total > 0:
            candle['volume'] = total
        elif old_volume is not None:
            candle['volume'] = old_volume
    elif old_volume is not None:
        candle['volume'] = old_volume
    return candle

def validate_candle(candle):
    """Error strings for a recomputed candle (empty == ok). Fail closed."""
    bad = []
    if candle is None:
        return ['no bars for the current week']
    for k in ('open', 'high', 'low', 'close'):
        v = candle.get(k)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
            bad.append(f'bad {k} {v!r}')
    if not bad:
        o, h, l, c = candle['open'], candle['high'], candle['low'], candle['close']
        if h < max(o, c) or l > min(o, c) or l > h:
            bad.append(f'OHLC inconsistent: o={o} h={h} l={l} c={c}')
    if not isinstance(candle.get('days'), int) or isinstance(candle.get('days'), bool) or candle.get('days', 0) < 1:
        bad.append(f"bad days {candle.get('days')!r}")
    return bad

# --- note handling: replace the one "Latest week ..." sentence, never bloat ---

_STOCK_TAIL = re.compile(r" Latest week (?:is in progress as of|is a final close through)[^.]*\.")
_IND_TAIL = re.compile(r" Latest week \([^)]*\) (?:refreshed in progress|is in progress) as of [^;]*; its close is not a final close\.")
# A gap sentence names weeks that could not be backfilled (below). It is
# stripped and re-added on each run, so it never accumulates — and it is
# cleared once the gap is healed.
_GAP_RE = re.compile(r" Week\(s\) [^ ]+(?:, [^ ]+)* missing from this file[^.]*\.")
def _set_gap(note, sentence):
    note = _GAP_RE.sub('', note or '').rstrip()
    return (note + ' ' + sentence) if sentence else note

def refresh_note(note, tail, pattern):
    """Swap the existing latest-week sentence for `tail`, in place if one
    exists, appended if the file never had one. Everything else — the
    head, the preserved-weeks sentences, the dated-snapshot line — is
    left untouched. A carried-over 'YTD YYYY' in the head becomes
    'since launch' (§4 item 17): the files are cumulative since launch,
    so the year would be wrong once the file spans two years."""
    note = note or ''
    note = re.sub(r'YTD \d{4}', 'since launch', note)
    if pattern.search(note):
        return pattern.sub(' ' + tail.strip(), note, count=1)
    return (note + ' ' + tail) if note else tail

# --- per-symbol refresh ---

def et_label(now_et):
    return now_et.strftime('%-d %b %Y, %-I:%M %p ET')

def refresh_stock(sym, out_dir, now, fixture_bars, check_only):
    """Returns (status, changed). status: refreshed|appended|unchanged|skipped|failed."""
    now_et = SW.parse_now(now)
    path = os.path.join(out_dir, STOCK_FILES[sym])
    try:
        old = json.load(open(path))
    except Exception as e:
        raise RuntimeError(f'{sym}: cannot load {path} ({type(e).__name__}: {e})')
    weeks = old.get('weeks') or []
    if not weeks:
        raise RuntimeError(f'{sym}: shipped file has no weeks — refusing to build from scratch')
    today_et = now_et.date()
    cur_mon = SW.week_monday(today_et)
    last = weeks[-1]
    last_mon = dt.date.fromisoformat(last['monday'])
    if last_mon > cur_mon:
        print(f'{sym}: shipped file is ahead of the current week ({last_mon} > {cur_mon}) — skipping')
        return 'skipped', False
    # If the last shipped week is a past week that was still in progress,
    # it must be finalised before a new week is appended — otherwise its
    # stale in-progress values would freeze as a final week (the 2 Nov
    # week was stuck at Thursday's close). Fetch from its Monday so its
    # bars are in the payload too.
    # Live fixes 1 (28 Nov 2026): re-verify the previous week on EVERY
    # rollover, not only when it was still flagged in progress. The
    # after-close final run can read a bar Yahoo has not settled yet — on
    # the 27 Nov 2026 early close the 1:15-1:30 PM ET runs stored BRK.B
    # 582.73, SPOT 619.43 and XYZ 77.37 while the official closes are
    # 580.79, 620.38 and 77.68 — and marked the week final, so nothing
    # ever re-fetched it and the wrong close froze into the weekly file
    # and the spark pack. The first run of the new week now rebuilds the
    # previous week from the settled daily bars (same payload, fetched
    # from its Monday) before appending.
    finalize_last = last_mon < cur_mon
    # A week already marked final is only re-verified: if its settled bars
    # cannot be rebuilt (no bars, invalid, fewer days), the shipped week
    # stands and the new week still appends. A week still in progress keeps
    # the old hard rule (no append until it can be finalised).
    verify_only = finalize_last and not bool(old.get('inProgress'))
    # A missed week (or weeks) between the last shipped week and the
    # current week: backfill them from the same Yahoo payload instead
    # of leaving a permanent gap in the file. The chart plots
    # consecutive weeks with no visual gap indicator, so a missing week
    # silently distorts the series. Fetch from the last shipped Monday
    # so the missing weeks' bars are in the payload too.
    gap_mondays = []
    _m = last_mon + dt.timedelta(days=7)
    while _m < cur_mon:
        gap_mondays.append(_m)
        _m += dt.timedelta(days=7)
    fetch_since = last_mon if (finalize_last or gap_mondays) else cur_mon
    if fixture_bars is not None:
        bars, vols = fixture_bars
    else:
        payload = fetch_yahoo_payload(yahoo_symbol(sym), fetch_since)
        try:
            # Current-week bars may envelope-repair (logged); the
            # previous-week/gap bars in the same payload stay strict.
            bars = SW.bars_from_yahoo_payload(yahoo_symbol(sym), payload, repair_from=cur_mon, since=fetch_since)
        except RuntimeError as e:
            # A null row for TODAY before the first trade is "no bar yet",
            # not a failure: the market has not printed today. Any other
            # null row is a data problem and still fails closed.
            if f'null OHLC on {today_et.isoformat()}' in str(e):
                print(f'{sym}: no bar for today yet — file unchanged')
                return 'skipped', False
            raise
        vols = volumes_from_payload(payload, NY)
    old_volume = last.get('volume') if last_mon == cur_mon else None
    candle = candle_for_week(bars, cur_mon, vols, old_volume)
    if candle is None:
        print(f'{sym}: no bars for the current week yet — file unchanged')
        return 'skipped', False
    bad = validate_candle(candle)
    if bad:
        print(f'{sym}: recomputed candle invalid ({ "; ".join(bad) }) — keeping last good file', file=sys.stderr)
        return 'failed', False
    # Finalise the previous in-progress week before appending: re-fetch
    # (already in the payload) and validate it, replace it, then append.
    # If it cannot be finalised, do NOT append — the file stays as-is and
    # the next 15-min tick retries, rather than freezing stale values.
    if finalize_last:
        prev = candle_for_week(bars, last_mon, vols, last.get('volume'))
        prev_bad = validate_candle(prev) if prev is not None else ['no bars']
        if prev is None or prev_bad:
            why = 'no bars' if prev is None else '; '.join(prev_bad)
            if verify_only:
                print(f'{sym}: WARNING cannot re-verify final previous week {last_mon} ({why}) — keeping the shipped week, appending')
                prev = None
            else:
                print(f'{sym}: cannot finalise previous week {last_mon} ({why}) — keeping last good file, not appending', file=sys.stderr)
                return 'failed', False
        elif prev['days'] < last['days']:
            if verify_only:
                print(f'{sym}: WARNING re-fetched final previous week {last_mon} has fewer days ({prev["days"]}) than shipped ({last["days"]}) — keeping the shipped week, appending')
                prev = None
            else:
                print(f'{sym}: re-fetched previous week {last_mon} has fewer days ({prev["days"]}) than shipped ({last["days"]}) — keeping last good file, not appending', file=sys.stderr)
                return 'failed', False
        if prev is not None:
            if verify_only and prev != last:
                print(f'{sym}: corrected final previous week {last_mon} from settled bars (close {last.get("close")} -> {prev["close"]})')
            weeks = weeks[:-1] + [prev]
            print(f'{sym}: finalised previous week {last_mon} (close {prev["close"]}, {prev["days"]} days) before appending')
    # Backfill any missed weeks from the same payload. A week that cannot
    # be built (no bars, or an invalid candle) does NOT block the current
    # week — the file still appends it and the gap is named in the note
    # (below), so the hole is visible instead of silent. A stale gap
    # sentence is cleared once the gap is healed.
    gap_candles, gap_missing = [], []
    for gm in gap_mondays:
        gc = candle_for_week(bars, gm, vols, None)
        gbad = validate_candle(gc) if gc is not None else ['no bars']
        if gc is None or gbad:
            print(f'{sym}: WARNING cannot backfill missing week {gm} ({ "; ".join(gbad) }) — appending current week only, gap named in the note')
            gap_missing.append(gm)
            continue
        gap_candles.append(gc)
    if gap_candles:
        print(f'{sym}: backfilled {len(gap_candles)} missed week(s) {[c["monday"] for c in gap_candles]}')
    last_bar = max(d for d in bars if SW.week_monday(d) == cur_mon)
    # Week finished only on the weekend, or Friday after the close has
    # settled (4:15 PM, or 1:15 PM on an early-close Friday).
    if today_et.weekday() >= 5:
        finished = True
    elif today_et.weekday() == 4:
        close_hm = (13, 15) if today_et.isoformat() in EARLY_CLOSES else (16, 15)
        finished = (now_et.hour, now_et.minute) >= close_hm
    else:
        finished = False
    LIVE[('stock', sym)] = _live_entry('stock', sym, candle, not finished, last_bar.isoformat())
    doc = dict(old)
    if last_mon == cur_mon:
        if candle == last and old.get('lastSession') == last_bar.isoformat():
            print(f'{sym}: current week unchanged — file unchanged')
            return 'unchanged', False
        doc['weeks'] = weeks[:-1] + [candle]
        action = 'refreshed'
    else:
        doc['weeks'] = weeks + gap_candles + [candle]
        action = 'appended'
    doc['asOf'] = last_bar.isoformat()
    doc['asOfLabel'] = SW.dlabel(last_bar)
    doc['lastSession'] = last_bar.isoformat()
    if finished:
        doc['inProgress'] = None
        tail = f'Latest week is a final close through {SW.dlabel(last_bar)}.'
    elif session_open(now_et):
        # The session is open: today's close is an in-progress print, not
        # a completed session — say so, and never say "completed" here.
        doc['inProgress'] = f'in progress, as of {et_label(now_et)} (session open), week not finished'
        tail = f'Latest week is in progress as of {SW.dlabel(last_bar)}, {now_et.strftime("%-I:%M %p ET")}; its close is not a final close.'
    else:
        doc['inProgress'] = f'in progress, through last completed session {SW.dlabel(last_bar)} — week not finished'
        tail = f'Latest week is in progress as of {SW.dlabel(last_bar)}, {now_et.strftime("%-I:%M %p ET")}; its close is not a final close.'
    note = refresh_note(old.get('note', ''), tail, _STOCK_TAIL)
    if gap_missing:
        note = _set_gap(note, f'Week(s) {", ".join(m.isoformat() for m in gap_missing)} missing from this file — no Yahoo bars to backfill; the chart jumps over them.')
    else:
        note = _set_gap(note, None)
    doc['note'] = note
    # Basis rename (future-proofing r3): the weekly files are only ever
    # rewritten here, so the legacy 'ytd' basis is migrated to 'launch'
    # on the same write that turns the note's 'YTD YYYY' into 'since
    # launch'. 'listing' (SPCX) is untouched.
    if 'basis' in doc:
        doc['basis'] = SW.norm_basis(doc['basis'])
    if check_only:
        print(f'{sym}: would {action} current week to {candle}')
        return action, True
    SW.write_doc(path, doc)
    print(f'{sym}: {action} current week -> {path}')
    return action, True

def _positive_price(v):
    return not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v) and v > 0


def rebuild_futures_daily(key, ysym, payload, now_et, cur_mon, fetch_since):
    if not isinstance(payload, dict):
        return payload
    meta = payload.get('meta') or {}
    if ysym not in ('CL%3DF', 'GC%3DF', 'CL=F', 'GC=F') and not (isinstance(meta, dict) and meta.get('isCMEFuture') is True):
        return payload
    try:
        q = payload['indicators']['quote'][0]
        ts = payload['timestamp']
        fields = ('open', 'high', 'low', 'close')
        if any(len(q[k]) != len(ts) for k in fields):
            return payload
    except (KeyError, IndexError, TypeError):
        return payload

    today = now_et.astimezone(NY).date()
    candidates = []
    for i, t in enumerate(ts):
        if t is None:
            continue
        day = dt.datetime.fromtimestamp(int(t), UTC).date()
        if day < max(cur_mon, fetch_since) or day > today or day.weekday() >= 5:
            continue
        vals = [q[k][i] for k in ('open', 'high', 'low')]
        if _positive_price(q['close'][i]) and any(
                not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v) and v <= 0
                for v in vals):
            candidates.append((i, day))
    if not candidates:
        return payload

    intraday = fetch_yahoo_payload(ysym, fetch_since, futures_intraday=True)
    result = copy.deepcopy(payload)
    rq = result['indicators']['quote'][0]
    try:
        im = intraday.get('meta') or {}
        if im.get('dataGranularity') not in ('1h', '60m'):
            raise ValueError(f"unexpected intraday granularity {im.get('dataGranularity')!r}")
        expected_symbol = ysym.replace('%3D', '=')
        if im.get('symbol') not in (None, expected_symbol):
            raise ValueError(f"intraday symbol {im.get('symbol')!r} does not match {expected_symbol}")
        it = intraday['timestamp']
        iq = intraday['indicators']['quote'][0]
        if not it or any(len(iq[k]) != len(it) for k in ('open', 'high', 'low', 'close')):
            raise ValueError('intraday bars are missing or ragged')
    except (KeyError, IndexError, TypeError, AttributeError, ValueError) as e:
        raise RuntimeError(f'{key}: cannot rebuild futures daily bar ({e}) — keeping last good file')

    for i, day in candidates:
        # CME futures session: https://www.cmegroup.com/trading-hours.html
        start = dt.datetime.combine(day - dt.timedelta(days=1), dt.time(18), tzinfo=NY).timestamp()
        end = dt.datetime.combine(day, dt.time(17), tzinfo=NY).timestamp()
        cutoff = min(end, now_et.timestamp() + 1)
        rows = []
        try:
            previous = None
            for j, t in enumerate(it):
                if t is None or isinstance(t, bool) or not isinstance(t, (int, float)) or not math.isfinite(t):
                    raise ValueError(f'invalid intraday timestamp {t!r}')
                if not (start <= t < cutoff):
                    continue
                vals = [iq[k][j] for k in ('open', 'high', 'low', 'close')]
                if not all(_positive_price(v) for v in vals):
                    raise ValueError(f'invalid intraday OHLC {vals!r}')
                o, h, l, c = (IW.rnd(v, IW.SPECS[key][1]) for v in vals)
                if h < max(o, c) or l > min(o, c) or l > h:
                    raise ValueError(f'inconsistent intraday OHLC {vals!r}')
                if previous is not None and t <= previous:
                    raise ValueError('intraday timestamps are not increasing')
                if previous is not None and t - previous > 3600:
                    raise ValueError('gap in intraday bars')
                previous = t
                rows.append((t, o, h, l, c))
            if not rows:
                raise ValueError('no intraday bars for the futures session')
            prev_day = day - dt.timedelta(days=1)
            if rows[0][0] > start and prev_day.isoformat() not in SW.HOLIDAYS:
                raise ValueError('intraday bars do not cover the futures session open')
            close = q['close'][i]
            high = max(r[2] for r in rows)
            low = min(r[3] for r in rows)
            rc = IW.rnd(close, IW.SPECS[key][1])
            deviation = max(rc - high, low - rc, 0)
            if deviation > 0:
                if deviation > SW.REPAIR_MAX_FRAC * rc:
                    raise ValueError(f'daily close {rc} is outside intraday range {low}-{high}')
                high = max(high, rc)
                low = min(low, rc)
        except (ValueError, TypeError, KeyError, IndexError) as e:
            raise RuntimeError(f'{key}: cannot rebuild futures daily bar on {day} ({e}) — keeping last good file')
        rq['open'][i] = rows[0][1]
        rq['high'][i] = high
        rq['low'][i] = low
        rq['close'][i] = close
        SW.FALLBACKS.append(key)
        print(f'FALLBACK {key}: {day} daily bar rebuilt from {len(rows)} intraday bars '
              f'(o={rq["open"][i]} h={high} l={low} c={rc})')
    return result


def refresh_indicator(key, out_dir, now, fixture_bars, check_only):
    """Returns (status, changed). Same contract as refresh_stock."""
    now_et = SW.parse_now(now)
    path = os.path.join(out_dir, IW.FILES[key])
    try:
        old = json.load(open(path))
    except Exception as e:
        raise RuntimeError(f'{key}: cannot load {path} ({type(e).__name__}: {e})')
    weeks = old.get('weeks') or []
    if not weeks:
        raise RuntimeError(f'{key}: shipped file has no weeks — refusing to build from scratch')
    today_utc = now_et.astimezone(UTC).date()
    cur_mon = SW.week_monday(today_utc)
    last = weeks[-1]
    last_mon = dt.date.fromisoformat(last['monday'])
    if last_mon > cur_mon:
        print(f'{key}: shipped file is ahead of the current week ({last_mon} > {cur_mon}) — skipping')
        return 'skipped', False
    # If the last shipped week is a past week that was still in progress,
    # finalise it before appending — otherwise its stale in-progress
    # values would freeze as a final week. Fetch from its Monday so its
    # bars are in the payload too.
    finalize_last = last_mon < cur_mon and bool(old.get('inProgress'))
    # Missed week(s) between the last shipped week and the current week:
    # backfill them from the same Yahoo payload (see refresh_stock).
    gap_mondays = []
    _m = last_mon + dt.timedelta(days=7)
    while _m < cur_mon:
        gap_mondays.append(_m)
        _m += dt.timedelta(days=7)
    fetch_since = last_mon if (finalize_last or gap_mondays) else cur_mon
    if fixture_bars is not None:
        bars, vols = fixture_bars
    else:
        ysym = IW.SPECS[key][0]
        payload = fetch_yahoo_payload(ysym, fetch_since)
        payload = rebuild_futures_daily(key, ysym, payload, now_et, cur_mon, fetch_since)
        try:
            # Current-week bars may envelope-repair (logged); the
            # previous-week/gap bars in the same payload stay strict.
            bars = IW.bars_from_payload(key, payload, repair_from=cur_mon, since=fetch_since)
        except RuntimeError as e:
            # A null row for TODAY before the first trade is "no bar yet",
            # not a failure. Any other null row still fails closed.
            if f'null OHLC on {today_utc.isoformat()}' in str(e):
                print(f'{key}: no bar for today yet — file unchanged')
                return 'skipped', False
            raise
        vols = volumes_from_payload(payload, UTC)
    old_volume = last.get('volume') if last_mon == cur_mon else None
    candle = candle_for_week(bars, cur_mon, vols, old_volume)
    if candle is None:
        print(f'{key}: no bars for the current week yet — file unchanged')
        return 'skipped', False
    bad = validate_candle(candle)
    if bad:
        print(f'{key}: recomputed candle invalid ({ "; ".join(bad) }) — keeping last good file', file=sys.stderr)
        return 'failed', False
    # Finalise the previous in-progress week before appending; if it
    # cannot be finalised, do NOT append — the file stays as-is and the
    # next 15-min tick retries.
    if finalize_last:
        prev = candle_for_week(bars, last_mon, vols, last.get('volume'))
        prev_bad = validate_candle(prev)
        if prev is None or prev_bad:
            why = 'no bars' if prev is None else '; '.join(prev_bad)
            print(f'{key}: cannot finalise previous week {last_mon} ({why}) — keeping last good file, not appending', file=sys.stderr)
            return 'failed', False
        if prev['days'] < last['days']:
            print(f'{key}: re-fetched previous week {last_mon} has fewer days ({prev["days"]}) than shipped ({last["days"]}) — keeping last good file, not appending', file=sys.stderr)
            return 'failed', False
        weeks = weeks[:-1] + [prev]
        print(f'{key}: finalised previous week {last_mon} (close {prev["close"]}, {prev["days"]} days) before appending')
    # Backfill any missed weeks (same rule as refresh_stock: a week that
    # cannot be built does not block the current week; the gap is named
    # in the note instead of left silent).
    gap_candles, gap_missing = [], []
    for gm in gap_mondays:
        gc = candle_for_week(bars, gm, vols, None)
        gbad = validate_candle(gc) if gc is not None else ['no bars']
        if gc is None or gbad:
            print(f'{key}: WARNING cannot backfill missing week {gm} ({ "; ".join(gbad) }) — appending current week only, gap named in the note')
            gap_missing.append(gm)
            continue
        gap_candles.append(gc)
    if gap_candles:
        print(f'{key}: backfilled {len(gap_candles)} missed week(s) {[c["monday"] for c in gap_candles]}')
    asof_label = et_label(now_et)
    finished = today_utc >= cur_mon + dt.timedelta(days=6)
    LIVE[('indicator', key)] = _live_entry('indicator', key, candle, not finished)
    doc = dict(old)
    if last_mon == cur_mon:
        # No write when the candle is unchanged: asOf is the time the
        # candle was last (re)computed, not a heartbeat — otherwise
        # every 15-minute run would commit a file whose candle never moved.
        if candle == last:
            print(f'{key}: current week unchanged — file unchanged')
            return 'unchanged', False
        doc['weeks'] = weeks[:-1] + [candle]
        action = 'refreshed'
    else:
        doc['weeks'] = weeks + gap_candles + [candle]
        action = 'appended'
    doc['asOf'] = asof_label
    if finished:
        doc['inProgress'] = None
        tail = f'Latest week ({candle["label"]}) is a final close as of {asof_label}.'
    else:
        doc['inProgress'] = f'in progress, as of {asof_label}'
        tail = f'Latest week ({candle["label"]}) refreshed in progress as of {asof_label}; its close is not a final close.'
    note = refresh_note(old.get('note', ''), tail, _IND_TAIL)
    if gap_missing:
        note = _set_gap(note, f'Week(s) {", ".join(m.isoformat() for m in gap_missing)} missing from this file — no Yahoo bars to backfill; the chart jumps over them.')
    else:
        note = _set_gap(note, None)
    doc['note'] = note
    if check_only:
        print(f'{key}: would {action} current week to {candle}')
        return action, True
    with open(path + '.tmp', 'w') as f:
        json.dump(doc, f, indent=2)
        f.write('\n')
    os.replace(path + '.tmp', path)
    print(f'{key}: {action} current week -> {path}')
    return action, True

# --- CLI ---

def load_fixture(path, now=None):
    """Fixture -> {(kind, sym): ('ok', bars, vols) | ('error', message)}.

    A bad fixture entry for one symbol is a per-symbol failure (fail
    closed, keep its last good file), never a load-time abort: an empty
    bars list or a null/inconsistent row must behave exactly like the
    same bad data arriving from Yahoo. That includes envelope repair:
    rows in the current week (per `now`, else the fixture's own 'now';
    ET weeks for stocks, UTC weeks for indicators, as in the refresh
    paths) may repair, historical rows stay strict.
    """
    try:
        fx = json.load(open(path))
    except Exception as e:
        raise RuntimeError(f'fixture unreadable: {type(e).__name__}: {e}')
    now_et = SW.parse_now(now if now is not None else fx.get('now'))
    repair_mon = {'stock': SW.week_monday(now_et.date()),
                  'indicator': SW.week_monday(now_et.astimezone(UTC).date())}
    out = {}
    def _add(kind, sym, rows, nd):
        try:
            out[(kind, sym)] = ('ok',) + bars_from_fixture_rows(sym, rows, nd, repair_from=repair_mon[kind])
        except Exception as e:
            out[(kind, sym)] = ('error', str(e))
    for sym, rows in (fx.get('stocks') or {}).items():
        _add('stock', sym, rows, 2)
    for sym, rows in (fx.get('symbols') or {}).items():  # stock_weekly fixture shape
        if ('stock', sym) not in out:
            _add('stock', sym, rows, 2)
    for key, rows in (fx.get('indicators') or {}).items():
        if key not in IW.SPECS:
            raise RuntimeError(f'fixture has unknown indicator {key}')
        _add('indicator', key, rows, IW.SPECS[key][1])
    return fx, out

def write_reconciled_doc(path, raw, doc):
    original = raw.decode('utf-8')
    old = json.loads(original)
    if original != json.dumps(old, indent=2) + '\n':
        raise RuntimeError('weekly file serialization is not canonical; refusing to rewrite frozen history')
    SW.write_doc(path, doc)


def settled_stock_bars(sym, payload, first, cutoff):
    if not isinstance(payload, dict):
        raise RuntimeError(f'{sym}: invalid Yahoo payload')
    cur = (payload.get('meta') or {}).get('currency')
    if cur not in (None, 'USD'):
        raise RuntimeError(f'{sym}: currency {cur!r} is not USD')
    q = payload['indicators']['quote'][0]
    ts = payload['timestamp']
    fields = ('open', 'high', 'low', 'close')
    if any(len(q[k]) != len(ts) for k in fields):
        raise RuntimeError(f'{sym}: Yahoo OHLC lengths differ')
    bars, vols = {}, {}
    volumes = q.get('volume')
    for i, t in enumerate(ts):
        if t is None or isinstance(t, bool) or not isinstance(t, (int, float)) or not math.isfinite(t):
            raise RuntimeError(f'{sym}: invalid Yahoo timestamp {t!r}')
        day = dt.datetime.fromtimestamp(t, NY).date()
        if day < first or day > cutoff:
            continue
        vals = [q[k][i] for k in fields]
        if not SW.is_session_day(day):
            if all(v is None for v in vals):
                continue
            raise RuntimeError(f'{sym}: bar on non-session day {day}')
        if day in bars:
            raise RuntimeError(f'{sym}: duplicate bar {day}')
        bars[day] = SW.bar_from_raw(sym, day, *vals)
        if isinstance(volumes, list) and len(volumes) == len(ts):
            v = volumes[i]
            if not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v) and v >= 0:
                vols[day] = int(v)
    expected = SW.expected_sessions(first, cutoff)
    missing = [d.isoformat() for d in expected if d not in bars]
    if missing:
        raise RuntimeError(f'{sym}: missing settled sessions {missing}')
    return bars, vols


def reconcile_stock(sym, out_dir, now=None, check_only=False):
    now_et = SW.parse_now(now)
    cutoff = SW.cutoff_date(now_et)
    target_mon = SW.week_monday(cutoff)
    path = os.path.join(out_dir, STOCK_FILES[sym])
    with open(path, 'rb') as f:
        raw = f.read()
    old = json.loads(raw)
    weeks = old.get('weeks')
    if not isinstance(weeks, list) or not weeks:
        raise RuntimeError(f'{sym}: shipped file has no weeks')
    last = weeks[-1]
    last_mon = dt.date.fromisoformat(last['monday'])
    if last_mon.weekday() != 0:
        raise RuntimeError(f'{sym}: latest week {last_mon} is not a Monday')
    stored = old.get('lastSession') or old.get('asOf')
    if last_mon > target_mon or (stored and dt.date.fromisoformat(stored) > cutoff):
        print(f'{sym}: weekly file is ahead of settled session {cutoff} — file unchanged')
        return False
    if last_mon not in (target_mon, target_mon - dt.timedelta(days=7)):
        raise RuntimeError(f'{sym}: latest week {last_mon} is too far behind {target_mon}')

    first = max(last_mon, dt.date.fromisoformat(SW.SPECS[sym]['first_session']))
    payload = fetch_yahoo_payload(yahoo_symbol(sym), last_mon)
    bars, vols = settled_stock_bars(sym, payload, first, cutoff)
    tail = []
    mondays = [last_mon] if last_mon == target_mon else [last_mon, target_mon]
    for mon in mondays:
        old_volume = last.get('volume') if mon == last_mon else None
        candle = candle_for_week(bars, mon, vols, old_volume)
        bad = validate_candle(candle)
        if bad:
            raise RuntimeError(f'{sym}: invalid candle for {mon}: ' + '; '.join(bad))
        if mon == last_mon and candle['days'] < last['days']:
            raise RuntimeError(f'{sym}: settled week {mon} has fewer days than shipped')
        tail.append(candle)

    doc = dict(old)
    doc['weeks'] = weeks[:-1] + tail
    doc['asOf'] = cutoff.isoformat()
    doc['asOfLabel'] = SW.dlabel(cutoff)
    doc['lastSession'] = cutoff.isoformat()
    if SW.remaining_in_week(cutoff, now_et):
        doc['inProgress'] = f'in progress, through last completed session {SW.dlabel(cutoff)} — week not finished'
        note_tail = f'Latest week is in progress as of {SW.dlabel(cutoff)}.'
    else:
        doc['inProgress'] = None
        note_tail = f'Latest week is a final close through {SW.dlabel(cutoff)}.'
    old_note = old.get('note', '')
    if _STOCK_TAIL.search(old_note):
        doc['note'] = _STOCK_TAIL.sub(lambda _: ' ' + note_tail, old_note, count=1)
    else:
        doc['note'] = (old_note + ' ' + note_tail).strip()
    if doc == old:
        print(f'{sym}: reconciled week unchanged')
        return False
    if not check_only:
        write_reconciled_doc(path, raw, doc)
    print(f'{sym}: reconciled through {cutoff} -> {path}')
    return True


def reconcile_latest_week(out_dir, now=None, only=None, check_only=False):
    if only and only not in STOCK_SYMS:
        print(f'unknown stock symbol {only}', file=sys.stderr)
        return 2
    if not tz_healthy():
        print('::warning::stock-weekly reconciliation skipped: America/New_York time zone unavailable')
        return 1
    try:
        now_et = SW.parse_now(now)
    except Exception as e:
        print(f'stock-weekly reconciliation: invalid time ({e})', file=sys.stderr)
        return 1
    targets = [only] if only else STOCK_SYMS
    failed = []
    consecutive_429 = 0
    started = time.monotonic()
    for idx, sym in enumerate(targets):
        if consecutive_429 >= 2 or time.monotonic() - started > 90:
            failed.extend(targets[idx:])
            break
        try:
            reconcile_stock(sym, out_dir, now_et, check_only)
            consecutive_429 = 0
        except YahooRateLimited as e:
            consecutive_429 += 1
            failed.append(sym)
            print(f'{sym}: FAILED reconciliation: {e} — file unchanged', file=sys.stderr)
        except Exception as e:
            consecutive_429 = 0
            failed.append(sym)
            print(f'{sym}: FAILED reconciliation: {e} — file unchanged', file=sys.stderr)
    if failed:
        print(f'::warning::stock-weekly reconciliation failed; last good files kept: {", ".join(failed)}')
        return 1
    return 0


def main(argv):
    SW.FALLBACKS.clear()
    out_dir, now, check_only, only, fixture, gate = 'assets/data', None, False, None, None, False
    live_json = validate_live = None
    reconcile = False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == '--reconcile-latest-week':
            reconcile = True; i += 1; continue
        if a == '--out-dir':
            out_dir = argv[i + 1]; i += 2
        elif a == '--now':
            now = argv[i + 1]; i += 2
        elif a == '--symbol':
            only = argv[i + 1]; i += 2
        elif a == '--check-only':
            check_only = True; i += 1
        elif a == '--fixture':
            fixture = argv[i + 1]; i += 2
        elif a == '--gate':
            gate = True; i += 1
        elif a == '--live-json':
            live_json = argv[i + 1]; i += 2
        elif a == '--validate-live':
            validate_live = argv[i + 1]; i += 2
        else:
            print(f'unknown arg {a}', file=sys.stderr); return 2
    if reconcile:
        if gate or fixture or live_json or validate_live:
            print('--reconcile-latest-week cannot be combined with --gate, --fixture, --live-json or --validate-live', file=sys.stderr)
            return 2
        return reconcile_latest_week(out_dir, now, only, check_only)
    if gate:
        try:
            inside, reason = in_window(SW.parse_now(now))
        except Exception as e:
            # Cannot determine ET time (tzdata missing, bad --now): fail safe
            # — skip the run, do not fetch. The workflow treats run=0 as a
            # clean skip, so this never pages anyone at 3 a.m.
            print('run=0')
            print('final=0')
            print(f'desk-intraday gate: cannot determine ET time ({type(e).__name__}: {e}) — skipping run')
            return 0
        final = inside and final_run(SW.parse_now(now))
        print(f'run={"1" if inside else "0"}')
        print(f'final={"1" if final else "0"}')
        print(f'desk-intraday gate: {reason} ({"inside" if inside else "outside"} window; '
              f'{"FINAL run: commits weekly files to main" if final else ("intraday run: desk-live.json only" if inside else "skip")})')
        return 0
    if validate_live:
        try:
            with open(validate_live) as f:
                vdoc = json.load(f, parse_constant=lambda c: (_ for _ in ()).throw(ValueError(f'non-finite {c}')))
        except Exception as e:
            print(f'desk-live: cannot read {validate_live} ({type(e).__name__}: {e})', file=sys.stderr); return 1
        vbad = validate_live_doc(vdoc)
        if vbad:
            print('desk-live INVALID: ' + '; '.join(vbad), file=sys.stderr); return 1
        ok_n = sum(1 for e in vdoc['symbols'].values() if e['status'] == 'ok')
        print(f"desk-live OK: {ok_n}/{len(vdoc['symbols'])} symbols with a candle, asOf {vdoc['asOf']}, failed {vdoc['failed'] or 'none'}")
        return 0
    if only and only not in STOCK_SYMS and only not in INDICATOR_KEYS:
        print(f'unknown symbol {only}', file=sys.stderr); return 2
    if not tz_healthy():
        # Belt and braces: the workflow's gate step already skips when the
        # zone is bad, but a direct invocation must fail safe too — never
        # fetch (and so never mis-assign a week) with untrusted ET times.
        print('desk-intraday: America/New_York time zone data unavailable or stale — skipping run (fail safe, no fetch)', file=sys.stderr)
        return 0
    fx = fx_bars = None
    if fixture:
        try:
            fx, fx_bars = load_fixture(fixture, now)
        except Exception as e:
            print(str(e), file=sys.stderr); return 1
        if now is None:
            now = fx.get('now')
    targets = []
    if only:
        targets = [('stock', only)] if only in STOCK_SYMS else [('indicator', only)]
    else:
        targets = [('stock', s) for s in STOCK_SYMS] + [('indicator', k) for k in INDICATOR_KEYS]
    failed = skipped = changed = 0
    failed_names = []
    critical = []
    consecutive_429 = 0
    aborted_429 = False
    never_tried = []
    LIVE.clear()
    statuses = {t: 'failed' for t in targets}   # every target is failed until proven otherwise
    for idx, (kind, sym) in enumerate(targets):
        try:
            fb = fx_bars.get((kind, sym)) if fx_bars is not None else None
            if fx_bars is not None and fb is None:
                # A fixture only covers the symbols it lists; the rest are
                # not attempted (a test artifact, not a Yahoo failure), so
                # they count as skipped and never touch the failure
                # threshold. A fixture skip is not a fetch, so it neither
                # breaks nor continues a 429 streak.
                print(f'{sym}: not in fixture — skipping (not attempted)')
                skipped += 1
                statuses[(kind, sym)] = 'skipped'
                continue
            if fb is not None and fb[0] == 'error':
                print(f'{sym}: bad fixture data ({fb[1]}) — keeping last good file', file=sys.stderr)
                failed += 1
                failed_names.append(sym)
                consecutive_429 = 0
                continue
            fixture_bars = fb[1:] if fb is not None else None
            if kind == 'stock':
                status, did = refresh_stock(sym, out_dir, now, fixture_bars, check_only)
            else:
                status, did = refresh_indicator(sym, out_dir, now, fixture_bars, check_only)
            # A completed refresh (any outcome) breaks a 429 streak: only
            # consecutive failed *fetches* count toward the abort.
            consecutive_429 = 0
            if status == 'failed':
                failed += 1
                failed_names.append(sym)
            elif status == 'skipped':
                skipped += 1
                statuses[(kind, sym)] = 'skipped'
            else:
                statuses[(kind, sym)] = 'ok' if (kind, sym) in LIVE else 'failed'
                if did:
                    changed += 1
        except YahooRateLimited as e:
            # A single 429 fails closed for that symbol only (keep its last
            # good file, warn, carry on). Two in a row means Yahoo is
            # throttling us, so stop the run instead of hammering it: the
            # symbols already refreshed stay refreshed, the rest keep their
            # last good files, and the run fails so it surfaces.
            consecutive_429 += 1
            failed += 1
            failed_names.append(sym)
            print(f'{sym}: Yahoo rate-limited (HTTP 429) — keeping last good file', file=sys.stderr)
            if consecutive_429 >= 2:
                never_tried = [s for _, s in targets[idx + 1:]]
                never = f' Never tried: {", ".join(never_tried)}.' if never_tried else ''
                print(f'desk-intraday: ABORTING — two Yahoo 429s in a row ({", ".join(failed_names[-2:])}); '
                      f'stopping the run instead of hammering Yahoo. Last good files kept.{never}', file=sys.stderr)
                aborted_429 = True
                break
        except Exception as e:
            consecutive_429 = 0
            print(f'{sym}: FAILED: {e}', file=sys.stderr)
            if 'cannot load' in str(e) or 'no weeks' in str(e):
                critical.append(str(e))
            failed += 1
            failed_names.append(sym)
    attempted = len(targets)
    if live_json:
        # Written even when the run then fails below (failed symbols are
        # marked "failed" and carry no candle); the workflow publishes it
        # only when the whole step succeeds.
        try:
            live_doc = build_live_doc(SW.parse_now(now), statuses)
            nbytes = write_live_doc(live_json, live_doc, expected={s for _, s in targets})
            ok_n = sum(1 for e in live_doc['symbols'].values() if e['status'] == 'ok')
            print(f'desk-live: wrote {live_json} ({nbytes} bytes, {ok_n}/{len(targets)} symbols with a candle)')
        except Exception as e:
            print(f'desk-live: NOT written: {e}', file=sys.stderr)
            return 1
    print(f'desk-intraday: {changed} changed, {skipped} skipped, {failed} failed of {attempted}'
          + (' (check-only, nothing written)' if check_only else f' -> {out_dir}'))
    if failed_names:
        # Name the stale symbols, both as a GitHub Actions annotation and
        # as a plain log line — a run must never pass quietly with part of
        # the Desk stale and nobody able to see which part. The ::warning::
        # goes on stdout so it is picked up as an annotation.
        stale = ', '.join(failed_names)
        print(f'::warning::desk-intraday: {len(failed_names)} symbol(s) failed and kept their last good file (stale): {stale}')
        print(f'desk-intraday: stale symbols (kept last good file): {stale}', file=sys.stderr)
    if SW.FALLBACKS:
        fb_syms = ', '.join(dict.fromkeys(SW.FALLBACKS))
        print(f'::warning::desk-intraday: {len(SW.FALLBACKS)} fallback(s) used ({fb_syms}) — see FALLBACK lines above')
    if aborted_429:
        print('desk-intraday: run aborted on consecutive Yahoo 429s — no further symbols fetched', file=sys.stderr)
        if never_tried:
            print(f'desk-intraday: never tried after the abort: {", ".join(never_tried)}', file=sys.stderr)
        return 1
    if critical:
        print('desk-intraday: critical failure — ' + '; '.join(critical), file=sys.stderr)
        return 1
    if attempted and failed == attempted:
        print('desk-intraday: every symbol failed — keeping all last good files', file=sys.stderr)
        return 1
    if failed > MAX_SYMBOL_FAILURES:
        print(f'desk-intraday: {failed} symbols failed (more than {MAX_SYMBOL_FAILURES} allowed) — failing the run', file=sys.stderr)
        return 1
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
