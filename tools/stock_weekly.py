#!/usr/bin/env python3
"""Weekly OHLC candles for the Maple Leaf screener stock cards.

Writes one file per symbol: assets/data/stock-weekly-<SYM>.json
(TSLA, PLTR, MSTR, IBIT, MU, META, SPCX, AAPL, AMZN, MSFT, NFLX, SPOT, XYZ, GOOGL, NVDA).

Source: Yahoo chart API, unadjusted daily OHLC (quote open/high/low/close,
never adjclose). Weeks are Monday-Sunday on the calendar date of each
session in America/New_York. YTD names start at the 2 Jan 2026 session
(week of Mon 29 Dec 2025, one trading day). The 31 Dec 2025 close is the
baseline, not a candle. SPCX starts at its first session (12 Jun 2026);
the baseline is that session's close, not an IPO print.

Fails loud. A missing session, a bad OHLC print, a Yahoo error, or a
baseline that disagrees with the pack by more than one cent aborts with
exit 1 and does not write a file. Candles are never invented, never
interpolated, and a failed run never exits 0 while leaving stale data
looking fresh.

Backfill guard: a full rebuild starts from first_session and rewrites
each whole file, which would drop the backfilled pre-2026 weeks (the
200-week averages and the TA lines depend on them). So a rebuild
refuses to overwrite a file that holds backfilled weeks unless
--force is given. --check-only is read-only and never triggers it.

usage:
  python3 tools/stock_weekly.py [--out-dir assets/data] [--pack assets/data/screener-pack.json] [--force]
  python3 tools/stock_weekly.py --fixture bars.json --pack pack.json --out-dir DIR [--now ISO]
  python3 tools/stock_weekly.py --check-only [--out-dir assets/data] [--pack assets/data/screener-pack.json]
"""
import json, math, os, sys, time, datetime as dt, urllib.request
from zoneinfo import ZoneInfo

try:
    NY = ZoneInfo('America/New_York')
except Exception:
    # tzdata missing (a minimal container): do not crash on import — the
    # intraday gate (tools/desk_intraday.py) must still be able to run and
    # skip. parse_now raises a clear error if it is ever called without one.
    NY = None
# NYSE full closures. A weekday that is not in this set and has no Yahoo
# bar is a hard error (the script will not skip it or invent a candle).
HOLIDAYS = {
    '2026-01-01', '2026-01-19', '2026-02-16', '2026-04-03', '2026-05-25',
    '2026-06-19', '2026-07-03', '2026-09-07', '2026-11-26', '2026-12-25',
    '2027-01-01', '2027-01-18', '2027-02-15', '2027-03-26', '2027-05-31',
    '2027-06-18', '2027-07-05', '2027-09-06', '2027-11-25', '2027-12-24',
    '2028-01-17', '2028-02-21', '2028-04-14', '2028-05-29', '2028-06-19',
    '2028-07-04', '2028-09-04', '2028-11-23', '2028-12-25',
}
# Session is final only at/after 16:15 ET, so a 4:00 p.m. print that Yahoo
# has not settled yet is not shipped as a completed close.
FINAL_HM = (16, 15)
MN = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
SYMS = ['TSLA', 'PLTR', 'MSTR', 'IBIT', 'MU', 'META', 'SPCX',
        'AAPL', 'AMZN', 'MSFT', 'NFLX', 'SPOT', 'XYZ', 'GOOGL', 'NVDA']
# BRK.B omitted from SYMS: Yahoo symbol is BRK-B (hyphen), so a pure list
# add would 404. Generate stock-weekly-BRK.B.json with an explicit Yahoo map.
# YAHOO_MAP is the display-ticker -> Yahoo-symbol map; the intraday refresh
# (tools/desk_intraday.py) fetches all 16 Desk stocks through it, BRK.B included.
YAHOO_MAP = {'BRK.B': 'BRK-B'}
SPECS = {
    'TSLA': {'basis': 'launch', 'base_session': '2025-12-31', 'first_session': '2026-01-02', 'base_label': '31 Dec close'},
    'PLTR': {'basis': 'launch', 'base_session': '2025-12-31', 'first_session': '2026-01-02', 'base_label': '31 Dec close'},
    'MSTR': {'basis': 'launch', 'base_session': '2025-12-31', 'first_session': '2026-01-02', 'base_label': '31 Dec close'},
    'IBIT': {'basis': 'launch', 'base_session': '2025-12-31', 'first_session': '2026-01-02', 'base_label': '31 Dec close'},
    'MU': {'basis': 'launch', 'base_session': '2025-12-31', 'first_session': '2026-01-02', 'base_label': '31 Dec close'},
    'META': {'basis': 'launch', 'base_session': '2025-12-31', 'first_session': '2026-01-02', 'base_label': '31 Dec close'},
    'SPCX': {'basis': 'listing', 'base_session': '2026-06-12', 'first_session': '2026-06-12', 'base_label': 'Listing close'},
    'AAPL': {'basis': 'launch', 'base_session': '2025-12-31', 'first_session': '2026-01-02', 'base_label': '31 Dec close'},
    'AMZN': {'basis': 'launch', 'base_session': '2025-12-31', 'first_session': '2026-01-02', 'base_label': '31 Dec close'},
    'MSFT': {'basis': 'launch', 'base_session': '2025-12-31', 'first_session': '2026-01-02', 'base_label': '31 Dec close'},
    'NFLX': {'basis': 'launch', 'base_session': '2025-12-31', 'first_session': '2026-01-02', 'base_label': '31 Dec close'},
    'SPOT': {'basis': 'launch', 'base_session': '2025-12-31', 'first_session': '2026-01-02', 'base_label': '31 Dec close'},
    'XYZ': {'basis': 'launch', 'base_session': '2025-12-31', 'first_session': '2026-01-02', 'base_label': '31 Dec close'},
    'GOOGL': {'basis': 'launch', 'base_session': '2025-12-31', 'first_session': '2026-01-02', 'base_label': '31 Dec close'},
    'NVDA': {'basis': 'launch', 'base_session': '2025-12-31', 'first_session': '2026-01-02', 'base_label': '31 Dec close'},
    # BRK.B is in SPECS (same YTD baseline as the other stocks) so the
    # intraday refresh can build/validate its candle; it stays out of
    # SYMS, so this file's full-rebuild loop is unchanged.
    'BRK.B': {'basis': 'launch', 'base_session': '2025-12-31', 'first_session': '2026-01-02', 'base_label': '31 Dec close'},
}

def cents(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(float(x)):
        raise ValueError(f'bad price {x!r}')
    return float(format(float(x), '.2f'))

def dlabel(d):
    return f'{d.day} {MN[d.month - 1]} {d.year}'

def parse_now(now):
    if NY is None:
        raise RuntimeError('America/New_York time zone data unavailable — cannot parse times')
    if now is None:
        return dt.datetime.now(NY)
    if isinstance(now, dt.datetime):
        return now.astimezone(NY) if now.tzinfo else now.replace(tzinfo=NY)
    parsed = dt.datetime.fromisoformat(now)
    return parsed.astimezone(NY) if parsed.tzinfo else parsed.replace(tzinfo=NY)

def week_monday(d):
    return d - dt.timedelta(days=d.weekday())

def is_session_day(d):
    return d.weekday() < 5 and d.isoformat() not in HOLIDAYS

def session_complete(day, now):
    if day < now.date():
        return True
    if day > now.date():
        return False
    return (now.hour, now.minute) >= FINAL_HM

def cutoff_date(now):
    d = now.date()
    if is_session_day(d) and not session_complete(d, now):
        d -= dt.timedelta(days=1)
    while not is_session_day(d):
        d -= dt.timedelta(days=1)
    return d

def expected_sessions(first, last):
    d, out = first, []
    while d <= last:
        if is_session_day(d):
            out.append(d)
        d += dt.timedelta(days=1)
    return out

def remaining_in_week(last_session, now):
    sun = week_monday(last_session) + dt.timedelta(days=6)
    d, rem = last_session + dt.timedelta(days=1), []
    while d <= sun:
        if is_session_day(d) and not session_complete(d, now):
            rem.append(d)
        d += dt.timedelta(days=1)
    return rem

def _check_values(sym, day, o, h, l, c):
    for name, v in (('open', o), ('high', h), ('low', l), ('close', c)):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
            raise RuntimeError(f'{sym}: bad {name} {v!r} on {day}')

def _check_raw(sym, day, o, h, l, c):
    _check_values(sym, day, o, h, l, c)
    if h < max(o, c) - 1e-6 or l > min(o, c) + 1e-6 or l > h:
        raise RuntimeError(f'{sym}: OHLC inconsistent on {day}: o={o} h={h} l={l} c={c}')

# Envelope repair (desk-intraday current week only, Sunil 17 Dec 2026).
# Yahoo sometimes serves an in-progress daily bar whose envelope is
# impossible by cents — low above open (DIA 2 Dec +$0.03, XYZ +$0.01,
# BRK.B 1 Dec +$0.20, SPOT/WTI 8 Dec, DIA 17 Dec) — and the strict
# check then fails the whole symbol closed, freezing its Desk pill on
# last week's candle until Yahoo revises the bar or the week closes.
# The held daily files are closes-only, so the bar cannot be rebuilt
# exactly; instead, for a current-week bar only, the envelope is
# repaired from the bar's own open/close prints (real prints, never
# invented): low = min(low, open, close), high = max(high, open,
# close). Weekly open/close stay exact; only if the bad day is itself
# the week's extreme can that extreme sit a few cents short of the
# true intraday extreme. Every repair logs a FALLBACK line so a
# persistently broken Yahoo feed stays visible in run logs.
# Sanity bound: repair only when the inconsistency is at most 1% of
# the close. Observed glitches are at most ~0.04% of price, so 1% is
# ~25x headroom; a grossly corrupt bar (decimal shift, wrong symbol,
# unadjusted split) violates by far more and still fails closed —
# beyond the bound the open/close prints themselves are not trusted.
# Historical bars and full-rebuild paths never repair: callers opt in
# per bar (repair=True / repair_from=<current Monday>) and the
# defaults stay strict.
REPAIR_MAX_FRAC = 0.01

def envelope_violation(o, h, l, c):
    """How far the (rounded) envelope misses open/close; 0 = consistent."""
    return max(l - min(o, c), max(o, c) - h, 0.0)

FALLBACKS = []

def repair_envelope(sym, day, o, h, l, c):
    """Repair a rounded bar's envelope; return (high, low).

    A consistent bar returns (h, l) untouched and logs nothing. A
    small inconsistency is repaired and logged as a FALLBACK line
    naming Yahoo's values vs the repaired ones. An inconsistency
    beyond REPAIR_MAX_FRAC of the close raises, exactly like the
    strict check.
    """
    v = envelope_violation(o, h, l, c)
    if v <= 1e-9:
        return h, l
    if v > REPAIR_MAX_FRAC * c:
        raise RuntimeError(f'{sym}: OHLC inconsistent on {day}: o={o} h={h} l={l} c={c} '
                           f'(inconsistency {v:g} exceeds the {REPAIR_MAX_FRAC:.0%} envelope-repair bound)')
    nh, nl = max(h, o, c), min(l, o, c)
    FALLBACKS.append(sym)
    print(f'FALLBACK {sym}: {day} daily bar envelope repaired '
          f'(Yahoo o={o} h={h} l={l} c={c} -> h={nh} l={nl}; '
          f'inconsistency {v:g}, {v / c:.3%} of close, within the {REPAIR_MAX_FRAC:.0%} bound)')
    return nh, nl

def resolve_null_skips(sym, null_days, bars, repair_from):
    if not null_days:
        return
    valid = sorted(d for d in bars if week_monday(d) == repair_from)
    for day in null_days:
        if not valid or day > valid[-1]:
            raise RuntimeError(f'{sym}: null OHLC on {day} — refusing to skip or fill')
    for day in null_days:
        FALLBACKS.append(sym)
        suffix = '; weekly open shifts to the first valid bar' if day < valid[0] else ''
        print(f'FALLBACK {sym}: {day} null OHLC bar skipped; '
              f'weekly candle aggregated from the remaining current-week bars{suffix}')

def bar_from_raw(sym, day, o, h, l, c, repair=False):
    if repair:
        # Current-week desk-intraday path: round first, then check the
        # rounded bar (rounding is monotonic, so a raw-consistent bar
        # stays consistent and untouched), repairing a small envelope
        # inconsistency instead of failing the symbol. Bad values
        # (null / non-finite / non-positive) still raise.
        _check_values(sym, day, o, h, l, c)
        b = {'open': cents(o), 'high': cents(h), 'low': cents(l), 'close': cents(c)}
        b['high'], b['low'] = repair_envelope(sym, day, b['open'], b['high'], b['low'], b['close'])
        return b
    _check_raw(sym, day, o, h, l, c)
    b = {'open': cents(o), 'high': cents(h), 'low': cents(l), 'close': cents(c)}
    # Rounding to the cent can nudge high/low by a cent. Pull them back
    # out only when the unrounded bar already satisfied the inequality.
    b['high'] = max(b['high'], b['open'], b['close'])
    b['low'] = min(b['low'], b['open'], b['close'])
    return b

def bars_from_yahoo_payload(sym, payload, repair_from=None, since=None):
    """Pure parser. `payload` is the chart.result[0] object. Dates are ET.

    `repair_from` (a Monday date) opts the current week's bars into
    envelope repair (see repair_envelope) and bracketed null-bar
    skipping (see resolve_null_skips); bars from any other week stay
    strict. Default None: every bar strict (full rebuilds).
    """
    res_meta = payload.get('meta') or {}
    cur = res_meta.get('currency')
    if cur not in (None, 'USD'):
        raise RuntimeError(f'{sym}: currency {cur!r} is not USD')
    try:
        q = payload['indicators']['quote'][0]
        ts = payload['timestamp']
    except (KeyError, IndexError, TypeError) as e:
        raise RuntimeError(f'{sym}: Yahoo payload missing OHLC ({type(e).__name__})')
    if 'adjclose' in (payload.get('indicators') or {}):
        pass  # present, deliberately unused
    out = {}
    null_days = []
    seen_older = False
    for t, o, h, l, c in zip(ts, q['open'], q['high'], q['low'], q['close']):
        if t is None:
            raise RuntimeError(f'{sym}: null OHLC on ? — refusing to skip or fill')
        day = dt.datetime.fromtimestamp(int(t), NY).date()
        if since is not None and day < since:
            seen_older = True
            continue
        if any(v is None for v in (o, h, l, c)):
            if repair_from is not None and week_monday(day) == repair_from:
                null_days.append(day)
                continue
            raise RuntimeError(f'{sym}: null OHLC on {day} — refusing to skip or fill')
        if day in out:
            raise RuntimeError(f'{sym}: duplicate bar {day}')
        repair = repair_from is not None and week_monday(day) == repair_from
        out[day] = bar_from_raw(sym, day, float(o), float(h), float(l), float(c), repair=repair)
    resolve_null_skips(sym, null_days, out, repair_from)
    if not out and not seen_older:
        raise RuntimeError(f'{sym}: Yahoo returned no daily bars')
    return out

def fetch_yahoo(sym, since):
    p1 = int(dt.datetime(since.year, since.month, since.day, tzinfo=dt.timezone.utc).timestamp()) - 5 * 86400
    p2 = int(time.time()) + 2 * 86400
    url = f'https://query1.finance.yahoo.com/v8/finance/chart/{sym}?period1={p1}&period2={p2}&interval=1d'
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 paperstreet-stock-weekly'})
    try:
        with urllib.request.urlopen(req, timeout=30) as f:
            j = json.load(f)
    except Exception as e:
        raise RuntimeError(f'{sym}: Yahoo fetch failed ({type(e).__name__}: {e})')
    err = (j.get('chart') or {}).get('error')
    res = (j.get('chart') or {}).get('result') or []
    if not res:
        raise RuntimeError(f'{sym}: Yahoo returned no result ({err})')
    return bars_from_yahoo_payload(sym, res[0])

def bars_from_fixture_rows(sym, rows):
    out = {}
    for row in rows:
        day = dt.date.fromisoformat(row['date'])
        if day in out:
            raise RuntimeError(f'{sym}: duplicate fixture bar {day}')
        out[day] = bar_from_raw(sym, day, row['open'], row['high'], row['low'], row['close'])
    return out

# Legacy basis name (future-proofing r3): files written before the
# launch rename say 'ytd' for the same since-launch series, and that
# 'ytd' is read as 'launch'. The nightly daily/cmp writers emit
# 'launch'; the weekly files are migrated in place by desk_intraday
# (MIGRATE_BASIS). Until then the old files still validate because
# 'ytd' is read as launch. Never hand-edit the data JSONs.
LEGACY_BASIS = {'ytd': 'launch'}


def norm_basis(b):
    """'ytd' (pre-rename name) -> 'launch'; anything else unchanged."""
    return LEGACY_BASIS.get(b, b)


def pack_base_date(sym, cutoff, closes=None):
    """The date whose close the pack's baseClose must equal (the MUST
    in report §4): the last close of the prior year for the year of
    the latest session (cutoff), or the listing date for a symbol
    listed after that date. Same rule as tools/cmp_daily.py
    pack_base_date (this file's SPECS use base_session). The pack's
    baseClose is the tile-YTD base — it rolls every January — while
    the weekly file keeps the launch base (2025-12-31)."""
    spec = SPECS[sym]
    year_base = dt.date(cutoff.year - 1, 12, 31)
    if spec['basis'] == 'listing':
        listing = dt.date.fromisoformat(spec['base_session'])
        if listing > year_base:
            return listing
    # 31 Dec is not always a session (Sun 31 Dec 2028 -> the Jan 2029
    # roll): the base is the last session on or before it.
    if closes:
        cand = [d for d in closes if d <= year_base]
        if cand and (year_base - max(cand)).days <= 10:
            return max(cand)
    d = year_base
    while not is_session_day(d):
        d -= dt.timedelta(days=1)
    return d


# One roll behind is legitimate only on the first runs of a year: the
# nightly cmp_daily write_pack rolls the pack right after the checks.
# Past this many days into January a lagging pack means the roll keeps
# failing, so the run says so loudly (a GitHub ::warning:: plus stderr).
# It does not raise: raising here would stop write_pack too and turn a
# failing roll into the deadlock the one-behind rule exists to avoid.
# Review fix (Dec 9, Portfolio #3): the window is 1-7 Jan inclusive and
# the warning first appears on 8 Jan ("past Jan 7"), as the r3 commit
# said. The old test, (d - 1 Jan).days > 7, stayed silent through 8 Jan
# and first warned on 9 Jan. One helper, used by screener_pack too.
PACK_ROLL_GRACE_DAYS = 7


def pack_roll_grace_over(d):
    """True from 8 Jan (past the 1-7 Jan grace window) of d's year."""
    return d > dt.date(d.year, 1, PACK_ROLL_GRACE_DAYS)


def pack_roll_behind_warning(sym, closes, pack_base, cutoff, base_date_fn):
    """Returns (and prints) a warning when pack_base matches only the
    previous year's pack base close and cutoff is past the January
    grace window; '' otherwise. `closes` maps date -> close;
    base_date_fn is the tool's pack_base_date."""
    if pack_base is None:
        return ''
    pbd = base_date_fn(sym, cutoff, closes)
    if pbd in closes and abs(closes[pbd] - float(pack_base)) <= 0.01:
        return ''
    if not pack_roll_grace_over(cutoff):
        return ''
    msg = (f'{sym}: screener pack baseClose {pack_base} is still on the '
           f'{cutoff.year - 1} base on {cutoff.isoformat()} — the January '
           f'pack roll (cmp_daily write_pack) has not run; tile YTD is stale')
    print(f'::warning::{msg}')
    print(f'WARNING {msg}', file=sys.stderr)
    return msg


def pack_close_matches(sym, bars, pack_base, cutoff):
    """True when the pack's baseClose equals the close on the pack base
    date for the cutoff's year, or on the previous year's pack base
    date. The second case is the legitimate January transition: the
    pack is rolled by the nightly run (cmp_daily write_pack) after
    this check, so on the first run of a new year the stored pack is
    exactly one roll behind. A pack matching neither is a data error
    and still fails loud (the MUST in report §4). `bars` maps date ->
    bar dict with a 'close'; the launch-base close must be present
    under the base date."""
    closes = {d: b['close'] for d, b in bars.items()}
    pbd = pack_base_date(sym, cutoff, closes)
    if pbd in closes and abs(closes[pbd] - float(pack_base)) <= 0.01:
        return True
    prev = pack_base_date(sym, dt.date(cutoff.year - 1, 1, 15), closes)
    if prev != pbd and prev in closes and abs(closes[prev] - float(pack_base)) <= 0.01:
        return True
    return False


def build_doc(sym, bars, now, pack_row):
    spec = SPECS[sym]
    now = parse_now(now)
    cutoff = cutoff_date(now)
    first = dt.date.fromisoformat(spec['first_session'])
    base_day = dt.date.fromisoformat(spec['base_session'])
    if base_day not in bars:
        raise RuntimeError(f'{sym}: missing baseline session {base_day} — not writing')
    if first > cutoff:
        raise RuntimeError(f'{sym}: no completed session yet (first {first}, cutoff {cutoff})')
    missing = [d.isoformat() for d in expected_sessions(first, cutoff) if d not in bars]
    if missing:
        sample = ', '.join(missing[:12])
        more = '' if len(missing) <= 12 else f' (+{len(missing) - 12} more)'
        raise RuntimeError(f'{sym}: missing {len(missing)} completed session(s): {sample}{more} — not writing')
    base_close = bars[base_day]['close']
    pack_base = pack_row.get('baseClose')
    if not isinstance(pack_base, (int, float)) or isinstance(pack_base, bool):
        raise RuntimeError(f'{sym}: pack baseClose missing')
    # MUST (§4): the pack's baseClose is the tile-YTD base — the
    # current year's base-date close — not the launch close the
    # weekly file keeps in its own baseClose. One roll behind is
    # legitimate (the pack is rolled by the nightly run after this
    # check); anything else is a data error.
    pbd = pack_base_date(sym, cutoff, {d: b['close'] for d, b in bars.items()})
    if pbd not in bars:
        raise RuntimeError(f'{sym}: missing pack base session {pbd} — not writing')
    if not pack_close_matches(sym, bars, pack_base, cutoff):
        raise RuntimeError(f'{sym}: pack base {pbd} close {bars[pbd]["close"]} != pack baseClose {pack_base} — not writing')
    pack_roll_behind_warning(sym, {d: b['close'] for d, b in bars.items()}, pack_base, cutoff, pack_base_date)
    groups = {}
    for d in sorted(bars):
        if first <= d <= cutoff:
            groups.setdefault(week_monday(d), []).append(d)
    start_mon, end_mon = week_monday(first), week_monday(cutoff)
    weeks, cur = [], start_mon
    while cur <= end_mon:
        ds = groups.get(cur)
        if not ds:
            raise RuntimeError(f'{sym}: empty week of {cur} — not writing')
        rows = [bars[d] for d in ds]
        o, c = rows[0]['open'], rows[-1]['close']
        h, l = max(r['high'] for r in rows), min(r['low'] for r in rows)
        h, l = max(h, o, c), min(l, o, c)
        sun = cur + dt.timedelta(days=6)
        weeks.append({
            'monday': cur.isoformat(),
            'sunday': sun.isoformat(),
            'label': f'{dlabel(cur)} \u2013 {dlabel(sun)}',
            'days': len(ds),
            'open': o, 'high': h, 'low': l, 'close': c,
        })
        cur += dt.timedelta(days=7)
    rem = remaining_in_week(cutoff, now)
    in_progress = None
    if rem:
        in_progress = f'in progress, through last completed session {dlabel(cutoff)} — week not finished'
    if spec['basis'] == 'listing':
        head = ('Weekly candles since listing, UTC Monday-Sunday weeks. '
                'First week is partial: 1 trading day (12 Jun 2026), week starting Mon 8 Jun 2026. '
                'Nothing before listing is included. The baseline is the first trading close, not an IPO print. '
                'The first candle open is the first trade and is not that baseline.')
    else:
        # Launch-based (§4 item 17): the file is cumulative since
        # launch, so the note names the launch week, not the current
        # year's first week — "YTD {yr}" would be wrong once the file
        # spans two years. The baseline stays the launch base
        # (31 Dec 2025) — the weekly file keeps it by design.
        fmon = week_monday(first)
        fdays = len(groups.get(fmon, []))
        head = (f'Weekly candles since launch, UTC Monday-Sunday weeks. '
                f'First week is partial: {fdays} trading day{"s" if fdays != 1 else ""} ({dlabel(first)}), week starting Mon {dlabel(fmon)}. '
                'The 31 Dec 2025 close is the baseline, not a candle.')
    tail = (f' Latest week is in progress as of {dlabel(cutoff)}.' if in_progress
            else f' Latest week is a final close through {dlabel(cutoff)}.')
    return {
        'source': f'Yahoo {sym} unadjusted daily OHLC',
        'asOf': cutoff.isoformat(),
        'asOfLabel': dlabel(cutoff),
        'unit': 'usd',
        'basis': spec['basis'],
        'baseClose': base_close,
        'baseSession': base_day.isoformat(),
        'baseLabel': spec['base_label'],
        'lastSession': cutoff.isoformat(),
        'inProgress': in_progress,
        'note': head + tail + ' Dated snapshot shipped with the screener — not a live quote.',
        'weeks': weeks,
    }

def validate_doc(doc, pack_row):
    """Structural checks. Returns a list of error strings (empty == ok)."""
    bad = []
    sym = (doc.get('source') or '').split(' ')
    sym = sym[1] if len(sym) > 1 else '?'
    def err(m):
        bad.append(f'{sym}: {m}')
    if doc.get('unit') != 'usd':
        err(f'unit {doc.get("unit")!r}')
    basis = norm_basis(doc.get('basis'))
    if basis not in ('launch', 'listing'):
        err(f'basis {basis!r}')
    weeks = doc.get('weeks')
    if not isinstance(weeks, list) or not weeks:
        err('no weeks'); return bad
    prev = None
    for i, w in enumerate(weeks):
        try:
            mon = dt.date.fromisoformat(w['monday'])
            sun = dt.date.fromisoformat(w['sunday'])
        except Exception:
            err(f'week {i} bad dates'); continue
        if mon.weekday() != 0:
            err(f'{w["monday"]} is not a Monday')
        if sun != mon + dt.timedelta(days=6) or sun.weekday() != 6:
            err(f'{w["monday"]} sunday {w.get("sunday")} is not +6')
        if prev is not None and mon != prev + dt.timedelta(days=7):
            err(f'{w["monday"]} is not contiguous (previous {prev})')
        if prev is not None and mon <= prev:
            err(f'{w["monday"]} not ascending')
        prev = mon
        for k in ('open', 'high', 'low', 'close'):
            v = w.get(k)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                err(f'{w["monday"]} bad {k}')
                v = None
        if all(isinstance(w.get(k), (int, float)) and not isinstance(w.get(k), bool) for k in ('open', 'high', 'low', 'close')):
            if w['high'] < max(w['open'], w['close']) or w['low'] > min(w['open'], w['close']) or w['low'] > w['high']:
                err(f'{w["monday"]} OHLC invariant failed')
        if not isinstance(w.get('days'), int) or isinstance(w.get('days'), bool) or w['days'] < 1:
            err(f'{w["monday"]} bad days')
        expect = f'{dlabel(mon)} \u2013 {dlabel(sun)}'
        if w.get('label') != expect:
            err(f'{w["monday"]} label {w.get("label")!r} != {expect!r}')
    if basis == 'launch':
        # The launch series starts at the week of 2025-12-29, which is
        # weeks[0] on a fresh build — but a backfilled file (TA 2.0
        # test branch, Nov 2026) holds earlier history too, so find
        # the launch week by its Monday instead of assuming it is first.
        ytd0 = next((w for w in weeks if w['monday'] == '2025-12-29'), None)
        if ytd0 is None or ytd0.get('days') != 1:
            err('launch first week missing or not 1 day (want 2025-12-29 x1)')
        if doc.get('baseSession') != '2025-12-31':
            err(f'baseSession {doc.get("baseSession")}')
    if basis == 'listing':
        list0 = next((w for w in weeks if w['monday'] == '2026-06-08'), None)
        if list0 is None or list0.get('days') != 1:
            err('listing first week missing or not 1 day (want 2026-06-08 x1)')
        if doc.get('baseSession') != '2026-06-12':
            err(f'baseSession {doc.get("baseSession")}')
        if any(w['monday'] < '2026-06-08' for w in weeks):
            err('candle before listing')
        if list0 is not None and abs(list0['close'] - doc.get('baseClose', 0)) > 0.01:
            err('first candle close is not the listing-close baseline')
    pb = pack_row.get('baseClose') if pack_row else None
    if not (isinstance(pb, (int, float)) and not isinstance(pb, bool)):
        err('pack baseClose missing')
    # No value comparison here: the weekly file keeps the launch base
    # in its own baseClose while the pack holds the current year's
    # base-date close, so they legitimately differ from 2027. The
    # exact pack check (against the year-base close from the daily
    # bars) lives in build_doc, which has the bars; cmp_daily.py
    # validate_doc does the same check from its daily closes.
    last = weeks[-1]['close']
    if doc.get('lastSession') != doc.get('asOf'):
        err('lastSession != asOf')
    if pack_row and doc.get('asOf') == (pack_row.get('_packAsOf')):
        price = pack_row.get('price')
        if isinstance(price, (int, float)) and not isinstance(price, bool) and abs(last - float(price)) > 0.01:
            err(f'last close {last} != pack price {price} on shared asOf {doc.get("asOf")}')
    if doc.get('inProgress') not in (None,) and not (isinstance(doc.get('inProgress'), str) and doc['inProgress'].strip()):
        err('inProgress must be null or a non-empty string')
    return bad

def load_pack(path):
    pack = json.load(open(path))
    rows = {}
    for r in pack.get('rows') or []:
        rows[r['symbol']] = dict(r)
        rows[r['symbol']]['_packAsOf'] = pack.get('asOf')
    return pack, rows

def write_doc(path, doc):
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(doc, f, indent=2)
        f.write('\n')
    os.replace(tmp, path)

def main(argv):
    out_dir, pack_path, fixture, now, check_only, only, force = 'assets/data', 'assets/data/screener-pack.json', None, None, False, None, False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == '--out-dir':
            out_dir = argv[i + 1]; i += 2
        elif a == '--pack':
            pack_path = argv[i + 1]; i += 2
        elif a == '--fixture':
            fixture = argv[i + 1]; i += 2
        elif a == '--now':
            now = argv[i + 1]; i += 2
        elif a == '--symbol':
            only = argv[i + 1]; i += 2
        elif a == '--check-only':
            check_only = True; i += 1
        elif a == '--force':
            force = True; i += 1
        else:
            print(f'unknown arg {a}', file=sys.stderr); return 2
    try:
        pack, rows = load_pack(pack_path)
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
    if only:
        syms = [only]
    elif fx is not None and fx.get('symbols'):
        syms = [s for s in SYMS if s in fx['symbols']]
        if not syms:
            print('fixture has none of the screener symbols', file=sys.stderr); return 1
    else:
        syms = list(SYMS)
    for s in syms:
        if s not in SPECS:
            print(f'unknown symbol {s}', file=sys.stderr); return 2
        if s not in rows:
            print(f'{s}: not in pack — refusing', file=sys.stderr); return 1
    if check_only:
        bad = []
        for s in syms:
            path = os.path.join(out_dir, f'stock-weekly-{s}.json')
            try:
                doc = json.load(open(path))
            except Exception as e:
                bad.append(f'{s}: cannot read {path} ({type(e).__name__})'); continue
            bad.extend(validate_doc(doc, rows[s]))
        for b in bad:
            print('BAD', b)
        print('stock-weekly', 'OK' if not bad else 'INVALID', len(syms), 'files')
        return 1 if bad else 0
    docs = {}
    for s in syms:
        try:
            if fx is not None:
                if s not in fx.get('symbols', {}):
                    raise RuntimeError(f'{s}: missing from fixture')
                bars = bars_from_fixture_rows(s, fx['symbols'][s])
            else:
                since = dt.date.fromisoformat(SPECS[s]['base_session'])
                bars = fetch_yahoo(s, since)
            docs[s] = build_doc(s, bars, now, rows[s])
            bad = validate_doc(docs[s], rows[s])
            if bad:
                raise RuntimeError('; '.join(bad))
        except Exception as e:
            print(f'FAILED {s}: {e}', file=sys.stderr)
            print('stock-weekly: no files written', file=sys.stderr)
            return 1
    # Backfill guard: refuse to overwrite a file that holds backfilled
    # weeks (before the Monday of the week holding first_session:
    # 2025-12-29 for most symbols, 2026-06-08 for SPCX) unless --force
    # was given. The partial first week itself is shipped, not backfill,
    # so a plain re-run into the same directory is not refused. Refuses
    # before writing anything, matching the fail-loud pattern above.
    if not force:
        threatened = []
        for s in docs:
            path = os.path.join(out_dir, f'stock-weekly-{s}.json')
            if not os.path.exists(path):
                continue
            try:
                existing = json.load(open(path))
            except Exception:
                continue
            first = dt.date.fromisoformat(SPECS[s]['first_session'])
            week_start = (first - dt.timedelta(days=first.weekday())).isoformat()
            old_weeks = [w for w in existing.get('weeks', [])
                         if w.get('monday', '') < week_start]
            if old_weeks:
                threatened.append((s, path, len(old_weeks), week_start,
                                   old_weeks[0]['monday'], old_weeks[-1]['monday']))
        if threatened:
            for s, path, n_old, week_start, first_old, last_old in threatened:
                print(f'REFUSE {s}: {path} holds {n_old} backfilled week(s) '
                      f'before {week_start} ({first_old}..{last_old}) — a full '
                      f'rebuild would drop them. Re-run with --force to overwrite.',
                      file=sys.stderr)
            print('stock-weekly: no files written', file=sys.stderr)
            return 1
    os.makedirs(out_dir, exist_ok=True)
    for s, doc in docs.items():
        path = os.path.join(out_dir, f'stock-weekly-{s}.json')
        write_doc(path, doc)
        last = doc['weeks'][-1]['close']
        flag = ' IN PROGRESS' if doc['inProgress'] else ''
        print(f'{s} weeks={len(doc["weeks"])} sessions_end={doc["asOf"]} base={doc["baseClose"]} last={last}{flag}')
        prow = rows[s]
        if doc['asOf'] != prow.get('_packAsOf'):
            print(f'  NOTE {s}: chart close {last} as of {doc["asOf"]} vs pack price {prow.get("price")} as of {prow.get("_packAsOf")} (dates differ; not an error)')
    print('stock-weekly wrote', len(docs), 'file(s) ->', out_dir)
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
