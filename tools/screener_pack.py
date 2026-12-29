#!/usr/bin/env python3
"""Regenerate the Maple Leaf screener pack (assets/data/screener-pack.json).

The pack is the Desk tile baseline: one row per symbol (price, prev
close, day change, YTD %) plus the displayed asOf. screener.js fetches
it with cache:'no-store' on every load and merges live Worker /
prices.json quotes on top, so the tiles are only as fresh as this file.

ROOT CAUSE (Dec 2026): the pack had NO producer. Nothing in the repo
ever wrote it — tools/cmp_daily.py and tools/stock_weekly.py only READ
it (baseClose validation), and no workflow step regenerated it. The
last two refreshes (20 Nov, 23 Nov 2026) were hand commits. Meanwhile
the recap job refreshed every other daily file nightly, so the pack
sat at 23 Nov 2026 while cmp-daily / stock-daily / ind-daily /
spark-pack all advanced. A second gap: the recap job's "Commit and
push" git-add list (prices.yml line 970) omits screener-pack.json, so
even a regenerated pack could never have reached main through the
recap job. This tool closes the producer gap; the workflow change
closes the publisher gap.

Sources (all already fresh by the time this runs in the recap job,
which runs it after the cmp_daily step):
  - 16 stocks + QQQ: assets/data/cmp-daily.json (Yahoo unadjusted
    closes, ET dates) — the source the pack's own `sources` text
    names. Cross-checked against the stock-daily file's last close
    (same Yahoo bars; a mismatch over one cent is a hard error).
  - WTI/GOLD/US10Y/VIX/DIA: assets/data/ind-daily-*.json (the
    screener_daily step's fresh files).
  - USDCAD/DXY: Yahoo chart API (CADUSD=X, DX-Y.NYB) — daily files
    now exist (ind-daily-usdcad.json, ind-daily-dxy.json) but the pack
    still takes the live Yahoo close, never the file. The close taken
    is the last bar dated on or before asOf, never a later bar (FX
    trades into the weekend; a Sunday bar must not become the pack's
    Friday close).

Rules. asOf is the newest date every source covers: the indicator
files lag by a day in practice (WTI/GOLD were a day behind the
stocks on 2 Dec 2026), so the pack advances to the slowest source's
date rather than publishing a newer pack with older futures prices
in it. Idempotency: when the derived data (asOf, rows, indicators)
is unchanged, derive() returns the old pack untouched — no version
bump, no sources rewrite — so a rerun writes a byte-identical file
and the recap job commits nothing. baseClose / name / unit are preserved from the old pack
(the 31 Dec 2025 baseline, except SPCX listing 12 Jun 2026) and a
cmp-daily baseClose that disagrees with the pack's is a hard error
— the baseline never moves silently. A failed run never exits 0
while leaving stale data looking fresh: on any failure (missing FX
bar, baseClose mismatch, stock-daily mismatch, failed Yahoo fetch)
the tool exits 1 and writes nothing; the workflow step then skips
the pack update for the night with a warning.

usage:
  python3 tools/screener_pack.py --out /tmp/screener-pack.json --pack assets/data/screener-pack.json --cmp assets/data/cmp-daily.json --daily-dir assets/data [--fx-fixture fx.json]
  python3 tools/screener_pack.py --check-only --out /tmp/screener-pack.json --pack assets/data/screener-pack.json --cmp assets/data/cmp-daily.json --daily-dir assets/data [--fx-fixture fx.json]
    (--check-only re-derives the expected pack from the same sources
    and compares it field by field with --out; exit 1 on any diff.
    --fx-fixture is a JSON file {"USDCAD": [[date, close], ...],
    "DXY": [...]} for offline tests; without it the tool fetches
    Yahoo.)
"""
import json, math, os, sys, time, datetime as dt, urllib.request

MN = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

# (pack order) rows: the 16 Desk stocks; indicators: the 8 tiles.
STOCK_SYMS = ['TSLA', 'PLTR', 'MSTR', 'IBIT', 'MU', 'SPCX', 'META', 'BRK.B',
              'AAPL', 'AMZN', 'MSFT', 'NFLX', 'SPOT', 'XYZ', 'GOOGL', 'NVDA']
IND_SYMS = ['WTI', 'GOLD', 'US10Y', 'VIX', 'DIA', 'QQQ', 'USDCAD', 'DXY']
# Price decimals, mirroring tools/screener_daily.py's ALL table (stocks
# and QQQ 2, US10Y 3, USDCAD 4, the rest 2). Pcts are always 2dp.
DECIMALS = {s: 2 for s in STOCK_SYMS}
DECIMALS.update({'WTI': 2, 'GOLD': 2, 'US10Y': 3, 'VIX': 2, 'DIA': 2,
                 'QQQ': 2, 'USDCAD': 4, 'DXY': 2})
IND_DAILY_FILE = {'WTI': 'ind-daily-wti.json', 'GOLD': 'ind-daily-gold.json',
                  'US10Y': 'ind-daily-us10y.json', 'VIX': 'ind-daily-vix.json',
                  'DIA': 'ind-daily-dia.json'}
FX_YAHOO = {'USDCAD': 'CADUSD%3DX', 'DXY': 'DX-Y.NYB'}


def rnd(x, nd):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(float(x)):
        raise ValueError(f'bad close {x!r}')
    return float(format(float(x), f'.{nd}f'))


def dlabel(d):
    return f'{d.day} {MN[d.month - 1]} {d.year}'


def load_json(path, what):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception as e:
        raise RuntimeError(f'{what} unreadable ({path}): {type(e).__name__}: {e}')


def fetch_fx(ysym):
    p1 = int(dt.datetime(2025, 12, 20, tzinfo=dt.timezone.utc).timestamp())
    p2 = int(time.time()) + 2 * 86400
    url = (f'https://query1.finance.yahoo.com/v8/finance/chart/{ysym}'
           f'?period1={p1}&period2={p2}&interval=1d')
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 paperstreet-screener-pack'})
    try:
        with urllib.request.urlopen(req, timeout=30) as f:
            j = json.load(f)
    except Exception as e:
        raise RuntimeError(f'Yahoo fetch failed for {ysym} ({type(e).__name__}: {e})')
    err = (j.get('chart') or {}).get('error')
    res = (j.get('chart') or {}).get('result') or []
    if not res:
        raise RuntimeError(f'Yahoo returned no result for {ysym} ({err})')
    r = res[0]
    ts = r.get('timestamp') or []
    closes = ((r.get('indicators') or {}).get('quote') or [{}])[0].get('close') or []
    out = []
    for t, c in zip(ts, closes):
        if c is None:
            continue
        if isinstance(c, bool) or not isinstance(c, (int, float)) or not math.isfinite(c) or c <= 0:
            continue
        out.append((dt.datetime.fromtimestamp(t, dt.timezone.utc).date(), c))
    out.sort()
    return out


def load_fx_fixture(path):
    doc = load_json(path, 'fx fixture')
    out = {}
    for sym in ('USDCAD', 'DXY'):
        rows = doc.get(sym)
        if not isinstance(rows, list):
            raise RuntimeError(f'fx fixture: {sym} missing or not a list')
        bars = []
        for row in rows:
            try:
                d = dt.date.fromisoformat(row[0])
                c = row[1]
            except Exception:
                raise RuntimeError(f'fx fixture: bad row {row!r} for {sym}')
            if isinstance(c, bool) or not isinstance(c, (int, float)) or not math.isfinite(c) or c <= 0:
                raise RuntimeError(f'fx fixture: bad close {c!r} for {sym}')
            bars.append((d, c))
        bars.sort()
        out[sym] = bars
    return out


# One shared grace window (tools/stock_weekly.py, also used by
# cmp_daily): a pack still one roll behind past 7 Jan (from 8 Jan) warns.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stock_weekly import PACK_ROLL_GRACE_DAYS, pack_roll_grace_over  # noqa: E402,F401


def _close_on(s, d):
    """Close on date d (a dt.date) from a cmp-daily symbol, or None.
    The launch base date's close is the file's baseClose (the series
    starts at firstSession)."""
    if d.isoformat() == s.get('baseDate'):
        return s.get('baseClose')
    dates, closes = s.get('dates') or [], s.get('closes') or []
    if d.isoformat() in dates:
        return closes[dates.index(d.isoformat())]
    return None


def _close_on_or_before(s, d):
    dates, closes = s.get('dates') or [], s.get('closes') or []
    cand = [(dt.date.fromisoformat(x), c) for x, c in zip(dates, closes)
            if x <= d.isoformat()]
    if s.get('baseDate') and s['baseDate'] <= d.isoformat():
        cand.append((dt.date.fromisoformat(s['baseDate']), s.get('baseClose')))
    if not cand:
        return None
    used, c = max(cand)
    return c if (d - used).days <= 10 else None


def pack_base_close_ok(base, s, asof):
    """The pack's baseClose must equal the close on the pack base date
    for asOf's year — or on the previous year's pack base date (the
    pack is exactly one roll behind; cmp_daily's write_pack rolls it
    later in the nightly run). cmp-daily's own baseClose is the launch
    base (31 Dec 2025), not the tile-YTD base, so comparing the two
    directly fails from the first 2027 session. Returns True when base
    matches either roll, or when base is None (no pack value to check).
    A base that matches neither is a data error."""
    if base is None:
        return True
    asof_d = dt.date.fromisoformat(asof)
    for year in (asof_d.year, asof_d.year - 1):
        yb = dt.date(year - 1, 12, 31)
        if s.get('basis') == 'listing':
            pbd = max(yb, dt.date.fromisoformat(s['baseDate']))
        else:
            pbd = yb
        c = _close_on_or_before(s, pbd)
        if c is not None and abs(float(c) - float(base)) <= 0.01:
            if year != asof_d.year and pack_roll_grace_over(asof_d):
                print(f'::warning::pack baseClose {base} is still on the {year - 1} year-end base on {asof} — the January pack roll (cmp_daily write_pack) has not run; tile YTD is stale')
            return True
    return False


def roll_indicator_base(sym, base, ps, asof):
    """Indicator tiles with a numeric baseClose (USDCAD today; QQQ if it
    ever gets one) roll their tile-YTD base here, the same rule the
    stock rows follow in cmp_daily write_pack: from 2027 the base is the
    last close on or before 31 Dec of the prior year. cmp_daily only
    rolls kind 'stock' rows, so without this the indicator base would
    stay on the launch close forever — wrong YTD from 2027 and, for
    QQQ (checked by pack_base_close_ok), a guard failure in 2028.
    A null base stays null. In 2026 the base is the launch close and is
    left exactly as shipped. If the year-end bar is missing the old base
    is kept and a warning printed (a stale tile beats no pack)."""
    if base is None or isinstance(base, bool) or not isinstance(base, (int, float)):
        return base
    if asof.year <= 2026:
        return base
    yend = dt.date(asof.year - 1, 12, 31)
    at = [c for d, c in ps if d <= yend]
    if not at:
        print(f'::warning::{sym}: no close on or before {yend} — indicator baseClose {base} not rolled')
        return base
    # Review fix (Dec 9, Portfolio #2): never take an earlier bar
    # silently — if there is no bar ON the year-end date, say which
    # date was used.
    used = [d for d, c in ps if d <= yend][-1]
    if used != yend:
        why = 'a weekend' if yend.weekday() >= 5 else 'missing'
        print(f'::warning::{sym}: no {yend} bar ({why}) — indicator baseClose rolled to the {used} close {rnd(at[-1], DECIMALS[sym])}')
    return rnd(at[-1], DECIMALS[sym])


def build_row(sym, price_raw, prev_raw, base_close):
    nd = DECIMALS[sym]
    price = rnd(price_raw, nd)
    prev = rnd(prev_raw, nd)
    day_change = rnd(price - prev, nd)
    day_pct = rnd((price - prev) / prev * 100, 2) if prev else None
    if base_close is None:
        ytd = None
    else:
        ytd = rnd((price - base_close) / base_close * 100, 2)
    return {'price': price, 'prevClose': prev, 'dayChange': day_change,
            'dayChangePct': day_pct, 'ytdPct': ytd}


def derive(pack_path, cmp_path, daily_dir, fx_fixture):
    old = load_json(pack_path, 'pack')
    if not isinstance(old.get('rows'), list) or not isinstance(old.get('indicators'), list):
        raise RuntimeError('pack: rows/indicators missing or not lists')
    old_rows = {r['symbol']: r for r in old['rows']}
    old_inds = {r['symbol']: r for r in old['indicators']}
    if [r['symbol'] for r in old['rows']] != STOCK_SYMS:
        raise RuntimeError('pack: rows are not the 16 Desk stocks in pack order')
    if [r['symbol'] for r in old['indicators']] != IND_SYMS:
        raise RuntimeError('pack: indicators are not the 8 Desk tiles in pack order')
    cmp_doc = load_json(cmp_path, 'cmp-daily')
    cmp_syms = cmp_doc.get('symbols') or {}
    if cmp_doc.get('asOf') is None:
        raise RuntimeError('cmp-daily: no asOf')
    # Per-source (date, close) pairs, ascending. asOf is the NEWEST date
    # every source covers: the indicator files lag by a day in practice
    # (WTI/GOLD were a day behind the stocks on 2 Dec 2026), so the pack
    # advances to the slowest source's date rather than publishing a
    # Dec 2 pack with Dec 1 futures prices in it. Every row's price is
    # then the close ON asOf and prevClose the session before it.
    pairs = {}
    last_dates = []
    for sym in STOCK_SYMS + ['QQQ']:
        s = cmp_syms.get(sym)
        if not s or not isinstance(s.get('dates'), list) or not isinstance(s.get('closes'), list):
            raise RuntimeError(f'cmp-daily: {sym} missing dates/closes')
        if len(s['dates']) < 2 or len(s['dates']) != len(s['closes']):
            raise RuntimeError(f'cmp-daily: {sym} has fewer than 2 closes')
        if s['dates'][-1] != cmp_doc['asOf']:
            raise RuntimeError(f'cmp-daily: {sym} last {s["dates"][-1]} != asOf {cmp_doc["asOf"]}')
        # Baseline guard: the pack's baseClose must agree with cmp-daily.
        # The pack holds the tile-YTD base (the prior year-end close,
        # rolled every January); cmp-daily's own baseClose is the launch
        # base (31 Dec 2025). Comparing the two directly fails from the
        # first 2027 session, so compare against the close on the pack
        # base date derived from cmp-daily's series instead (one roll
        # behind is also accepted — the pack may not have rolled yet).
        base = old_rows[sym]['baseClose'] if sym in old_rows else old_inds[sym]['baseClose']
        if not pack_base_close_ok(base, s, cmp_doc['asOf']):
            raise RuntimeError(f'{sym}: pack baseClose {base} matches neither the current nor the prior pack base close in cmp-daily — not writing')
        pairs[sym] = [(dt.date.fromisoformat(d), c) for d, c in zip(s['dates'], s['closes'])]
        last_dates.append(pairs[sym][-1][0])
    for sym, fname in IND_DAILY_FILE.items():
        doc = load_json(os.path.join(daily_dir, fname), fname)
        days = doc.get('days') or []
        if len(days) < 2:
            raise RuntimeError(f'{fname}: fewer than 2 daily closes')
        ps = [(dt.date.fromisoformat(r['date']), r['close']) for r in days]
        pairs[sym] = ps
        last_dates.append(ps[-1][0])
    asof = min(last_dates)
    # USDCAD/DXY from Yahoo (or the fixture): last bar on/before asOf.
    # A bar more than 4 days before asOf means the FX feed is stuck;
    # fail rather than carry a stale FX row forward under a new asOf.
    if fx_fixture:
        fx = load_fx_fixture(fx_fixture)
    else:
        fx = {}
        for sym, ysym in FX_YAHOO.items():
            fx[sym] = fetch_fx(ysym)
    for sym in ('USDCAD', 'DXY'):
        bars = [b for b in fx[sym] if b[0] <= asof]
        if len(bars) < 2:
            raise RuntimeError(f'{sym}: fewer than 2 FX bars on or before {asof} — not writing')
        if (asof - bars[-1][0]).days > 4:
            raise RuntimeError(f'{sym}: latest FX bar {bars[-1][0]} is more than 4 days before {asof} — not writing')
        pairs[sym] = bars

    def on_or_before(sym):
        ps = pairs[sym]
        idx = max(i for i, (d, _) in enumerate(ps) if d <= asof)
        if idx < 1:
            raise RuntimeError(f'{sym}: no previous close on or before {asof} — not writing')
        return ps[idx][0], ps[idx][1], ps[idx - 1][0], ps[idx - 1][1]

    closes = {}
    for sym in STOCK_SYMS + IND_SYMS:
        _, price, _, prev = on_or_before(sym)
        closes[sym] = (prev, price)
    # The NYSE prev-close dates must agree (they share one calendar).
    prev_dates = {on_or_before(sym)[2] for sym in STOCK_SYMS + ['QQQ']}
    if len(prev_dates) != 1:
        raise RuntimeError(f'cmp-daily: prev-close dates disagree: {sorted(prev_dates)} — not writing')
    prev_date = prev_dates.pop().isoformat()
    # Cross-check stocks against their stock-daily files (same Yahoo
    # bars; a mismatch over one cent is a hard error, mirroring the
    # weekly-consistency check in tools/screener_daily.py).
    for sym in STOCK_SYMS:
        path = os.path.join(daily_dir, f'stock-daily-{sym}.json')
        try:
            doc = load_json(path, f'stock-daily-{sym}')
        except RuntimeError:
            continue  # file missing: the cmp-daily value stands alone
        days = doc.get('days') or []
        sd = [(dt.date.fromisoformat(r['date']), r['close']) for r in days if r.get('date')]
        at = [c for d, c in sd if d <= asof]
        if at and abs(float(at[-1]) - closes[sym][1]) > 0.01:
            raise RuntimeError(f'{sym}: stock-daily close {at[-1]} != cmp-daily close {closes[sym][1]} on {asof} — not writing')
    rows = []
    for sym in STOCK_SYMS:
        old_row = old_rows[sym]
        r = build_row(sym, closes[sym][1], closes[sym][0], old_row.get('baseClose'))
        row = {'baseClose': old_row.get('baseClose'), 'dayChange': r['dayChange'],
               'dayChangePct': r['dayChangePct'], 'name': old_row.get('name'),
               'prevClose': r['prevClose'], 'price': r['price'],
               'symbol': sym, 'ytdPct': r['ytdPct']}
        # ytdBasis is owned by the nightly pack roll (cmp_daily
        # write_pack); this tool only carries it through so a rewrite
        # does not drop it (review item 2). Appended last, matching
        # write_pack's key order.
        if old_row.get('ytdBasis') is not None:
            row['ytdBasis'] = old_row['ytdBasis']
        rows.append(row)
    inds = []
    for sym in IND_SYMS:
        old_row = old_inds[sym]
        ind_base = roll_indicator_base(sym, old_row.get('baseClose'), pairs.get(sym) or [], asof)
        r = build_row(sym, closes[sym][1], closes[sym][0], ind_base)
        inds.append({'baseClose': ind_base, 'dayChange': r['dayChange'],
                     'dayChangePct': r['dayChangePct'], 'name': old_row.get('name'),
                     'prevClose': r['prevClose'], 'price': r['price'],
                     'symbol': sym, 'unit': old_row.get('unit'), 'ytdPct': r['ytdPct']})
    old_asof = old.get('asOf')
    # Idempotency: when the derived data is unchanged, return the old
    # pack untouched — no version bump, no sources rewrite — so a rerun
    # writes a byte-identical file and the recap job's cmp sees no
    # diff and commits nothing. Without this, every recap re-trigger
    # (every 5 minutes after 6 PM ET while WTI/GOLD lag) would commit
    # a version-only change.
    if (old_asof == asof.isoformat() and old.get('rows') == rows
            and old.get('indicators') == inds):
        return old
    sources = (f"{dlabel(asof)} closes (latest completed session; prev close {dlabel(dt.date.fromisoformat(prev_date))}). "
               f"Stocks and QQQ from the site's comparison daily file (Yahoo unadjusted closes, ET dates). "
               f"WTI/Gold/US10Y/VIX/DIA from the site's indicator daily files (Yahoo unadjusted closes). "
               f"CAD/USD (USD per CAD) from Yahoo CADUSD=X and DXY from Yahoo DX-Y.NYB (unadjusted closes). "
               f"Base closes are the tile-YTD bases rolled by the nightly pack step (the prior year-end close, or the listing close for a symbol listed after it). "
               f"Regenerated {dlabel(asof)} by the recap job (was {dlabel(dt.date.fromisoformat(old_asof))} closes).")
    doc = {'asOf': asof.isoformat(), 'indicators': inds, 'pack': old.get('pack'),
           'removable': old.get('removable'), 'rows': rows, 'sources': sources,
           'version': (old.get('version') or 0) + 1}
    return doc


def write_doc(path, doc):
    with open(path + '.tmp', 'w') as f:
        json.dump(doc, f, indent=2)
        f.write('\n')
    os.replace(path + '.tmp', path)


def main(argv):
    out, pack_path, cmp_path, daily_dir, fx_fixture, check_only = (
        None, 'assets/data/screener-pack.json', 'assets/data/cmp-daily.json',
        'assets/data', None, False)
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == '--out':
            out = argv[i + 1]; i += 2
        elif a == '--pack':
            pack_path = argv[i + 1]; i += 2
        elif a == '--cmp':
            cmp_path = argv[i + 1]; i += 2
        elif a == '--daily-dir':
            daily_dir = argv[i + 1]; i += 2
        elif a == '--fx-fixture':
            fx_fixture = argv[i + 1]; i += 2
        elif a == '--check-only':
            check_only = True; i += 1
        else:
            print(f'unknown arg {a}', file=sys.stderr); return 2
    if not out:
        print('--out is required', file=sys.stderr); return 2
    try:
        doc = derive(pack_path, cmp_path, daily_dir, fx_fixture)
    except Exception as e:
        print(f'FAILED {e}', file=sys.stderr)
        print('screener-pack: no file written', file=sys.stderr)
        return 1
    if check_only:
        try:
            got = load_json(out, 'pack to check')
        except Exception as e:
            print(f'FAILED {e}', file=sys.stderr); return 1
        bad = []
        if got != doc:
            for k in sorted(set(doc) | set(got)):
                if doc.get(k) != got.get(k):
                    bad.append(k)
        if bad:
            print('FAILED check-only: fields differ: ' + ', '.join(bad), file=sys.stderr)
            return 1
        print(f'screener-pack check-only OK asOf {doc["asOf"]} version {doc["version"]}')
        return 0
    write_doc(out, doc)
    print(f'screener-pack wrote {out} asOf {doc["asOf"]} version {doc["version"]}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
