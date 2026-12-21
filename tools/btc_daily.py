#!/usr/bin/env python3
"""Append FINAL daily BTC-USD closes (UTC day, weekends included) to assets/data/btc-daily.json.
Source: Yahoo Finance BTC-USD daily bars (same source as the file and as history.json); Coinbase BTC-USD daily candles fill any day Yahoo leaves empty. A UTC day counts as final
20 minutes after it ends. Only dates after the file's last date are added (backfills any gap); nothing is rewritten.
Exit 0 = ok (changed or not), 1 = fetch/validation failed (file untouched),
1 also = STALE (freshness, no-history/weekend runs only): ANY final UTC day
    (ended + 20 min) is missing from the file (no final Yahoo bar and no
    usable Coinbase bar; file untouched) — the run fails so the workflow alerts instead of
    silently no-op'ing on "up to date". The weekday run (history.json) is
    excluded (it fills from history.json and has its own stall/hold
    alarms); a stall (exit 3) takes precedence over this check.
3 = STALLED: a BTC day is still on a fallback source (Coinbase/CoinGecko) more than 48 h after its UTC day ended, because Yahoo never
    published its final bar. Days before it are still appended; the recap job turns RED (::error::) but keeps publishing.
    Manual way out (BP; the manual-correction path is paused until Tiingo): see bp/ROLLOUT.md "Stall" (reviewed PR, Code Owners).
BP HEAL (generic, no hard-coded dates/values): every EXISTING date is re-synced to history.json's final BTC close when history.json's provenance for it is
    Yahoo (the single source of truth), e.g. a date the pre-v5 code wrote from Coinbase/an early Yahoo bar. A date whose history.json
    provenance is a fallback (coinbase/coingecko/...) keeps its value but is listed in "provisional" (not final) until Yahoo's final bar replaces it.
    Without history.json, provisional dates heal from Yahoo's own final bar. With history.json, a provisional date history.json never covers
    (e.g. a market holiday) heals the same way, before the stall check runs.
    Weekend (no-history) runs write newly fetched days as PROVISIONAL until
    the weekday run confirms them from history.json — a weekend-written FINAL
    row has no fallback record, so a Monday Yahoo revision would refuse the
    heal (exit 4); as provisional it heals outside R-s. A no-history run never
    clears the provisional flag (it may only update the value from Yahoo).
    Provisional heals (both paths) are capped at 2% of the STORED value (in
    cents, PROV_HEAL_MAX_PER_MILLE) on top of the R-q neighbour band; beyond
    that ::error:: + exit 4, row kept, file byte-identical.
R-s: a FINAL (non-provisional) row is rewritten only if ALL hold: (1) the date is on record as fallback-sourced: history.json revisions_ignored has a
    'fallback (...) replaced by primary' BTC entry for it, or it is in the one-time heal list kept in DATA (--heal-list PATH: a JSON list of dates,
    no values; data branch btc-heal-once.json); (2) a revision-log record counts only if src starts with 'fallback (', date and symbol match and kept == today's history value, and
    only within 7 days of the date (ET); (3) the change is at most 0.5% (compared in cents).
    Otherwise ::error:: and exit 4 (recap job red, like a stall) with the file byte-identical.
    One-time-list dates are exempt from the 7-day window; log dates must be within 7 days (ET) of the date. Provisional rows are not final: they heal from
    Yahoo's bar outside R-s (R-q band only). The no-history path applies the same rules (final rows only via the one-time list)."""
import json, sys, time, datetime as dt, urllib.request, os, re, zoneinfo
STALL_H = 48; STALL = []
HEAL_DAYS = 7; HEAL_MAX_PER_MILLE = 5   # R-s: <= 7 days (log dates only), <= 0.5% compared in cents
PROV_HEAL_MAX_PER_MILLE = 20   # GB weekend fixes: a PROVISIONAL row heals only within 2% of its STORED value (in cents); beyond that exit 4, row kept
HLIST = set(); FBREC = set()
if '--heal-list' in sys.argv:                 # R-s (1): one-time heal list from DATA (dates only, never values)
    i_ = sys.argv.index('--heal-list'); hp_ = sys.argv[i_ + 1]; del sys.argv[i_:i_ + 2]
    try:
        L_ = json.load(open(hp_))
        if not (isinstance(L_, list) and all(isinstance(x, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', x) for x in L_)): raise ValueError('must be a JSON list of YYYY-MM-DD dates (no values)')
        HLIST = set(L_)
    except FileNotFoundError: pass
    except Exception as e: print(f'::error title=btc-daily heal list ignored::{hp_}: {type(e).__name__}: {e}'); HLIST = set()
CHECK = '--check-only' in sys.argv          # v7 (SL v6c1-4): weekend stall alarm; reads history.json only, never fetches or writes
if CHECK: sys.argv.remove('--check-only')
F = sys.argv[1] if len(sys.argv) > 1 else 'assets/data/btc-daily.json'
# Tiny home summary (19 Dec 2026): home needs only btc-daily's end date
# for its live-year label, not 16 years of closes. This tool is the one
# writer of btc-daily.json, so it writes btc-meta.json ({"end": ...})
# beside it in the same run — the two can never be generated apart.
# book.js falls back to the full file if the meta is missing/invalid.
META = os.path.join(os.path.dirname(F), 'btc-meta.json') if os.path.basename(F) == 'btc-daily.json' else (F[:-5] + '-meta.json' if F.endswith('.json') else F + '.meta.json')
def sync_meta(end):
    try:
        if json.load(open(META)).get('end') == end: return
    except Exception: pass
    tmp = META + '.tmp'; json.dump({'end': end}, open(tmp, 'w'), separators=(',', ':')); json.load(open(tmp)); os.replace(tmp, META)
def fetch(u, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 paperstreet'}), timeout=20) as r: return json.load(r)
        except Exception as e:
            if i == tries - 1: raise
            time.sleep([5, 15, 30][min(i, 2)])
try:
    j = json.load(open(F)); last = j['d'][-1][0]
    now = dt.datetime.now(dt.timezone.utc)
    PROV0 = sorted(set(j.get('provisional') or [])); PROV = set(PROV0); HEAL = {}; YB = {}   # v10 heal state
    p0 = int((dt.datetime.fromisoformat(min([last] + PROV0)).replace(tzinfo=dt.timezone.utc) - dt.timedelta(days=3)).timestamp())
    final = lambda d: now >= dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc) + dt.timedelta(days=1, minutes=20)
    bars = {}
    try:
        if CHECK: raise RuntimeError('check-only: no fetch')
        r = fetch(f'https://query1.finance.yahoo.com/v8/finance/chart/BTC-USD?period1={p0}&period2={int(now.timestamp())+86400}&interval=1d')['chart']['result'][0]
        for t, c in zip(r.get('timestamp') or [], r['indicators']['quote'][0]['close']):
            if c is None: continue
            d = dt.datetime.fromtimestamp(t, dt.timezone.utc).date()
            if final(d): bars[d.isoformat()] = YB[d.isoformat()] = round(float(c), 2)
    except Exception as e: print('Yahoo failed, trying Coinbase:', type(e).__name__, e)
    # Coinbase backup (CR-008): fill any final UTC day Yahoo left empty (Yahoo often returns null closes just after 00:00 UTC)
    need = []; d = dt.date.fromisoformat(last) + dt.timedelta(days=1)
    while final(d): need.append(d.isoformat()); d += dt.timedelta(days=1)
    if any(x not in bars for x in need) and not CHECK:
        try:
            cb = fetch(f'https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=86400&start={dt.datetime.fromtimestamp(p0, dt.timezone.utc).isoformat()}&end={now.isoformat()}')
            for t, lo, hi, op, cl, vol in cb:
                k = dt.datetime.fromtimestamp(t, dt.timezone.utc).date()
                if not final(k): continue   # in-progress / future-day bar: write only completed days
                if cl is None or (vol or 0) == 0 or (lo == hi == op == cl):
                    # Coinbase returns a degenerate placeholder bar for
                    # future days (O=H=L=C, volume 0 — the Dec 6 UTC bar
                    # repeats Dec 3's close 52753.08): never write it.
                    print('Coinbase degenerate bar skipped for', k.isoformat()); continue
                if k.isoformat() in need and k.isoformat() not in bars: bars[k.isoformat()] = round(float(cl), 2); PROV.add(k.isoformat()); print('Coinbase close used for', k.isoformat(), bars[k.isoformat()], '(provisional)')
        except Exception as e: print('Coinbase backup failed:', type(e).__name__, e)
    # P5: one source of truth. Where history.json (data branch) already has the FINAL close for a day, use it (frozen, cross-checked)
    if len(sys.argv) > 2:
        try:
            H = json.load(open(sys.argv[2])); pv = set(H.get('btc_provisional') or [])
            tf = set((H.get('tiingo_final') or {}).keys())   # S2: Tiingo-confirmed dates (Yahoo's final bar pending) — confirmed, not stalled
            for d_, r_ in H['closes'].items():
                if d_ > last and d_ not in pv and final(dt.date.fromisoformat(d_)) and r_.get('BTC'): bars[d_] = round(float(r_['BTC']), 2)
            for d_ in sorted(tf):   # S2: a Tiingo-confirmed date takes history.json's frozen value, so btc-daily.json and history.json agree (one canonical value) — unless Yahoo's own bar is present, which wins; the date stays provisional (waiting for Yahoo)
                if d_ > last and d_ not in YB and d_ in H['closes'] and H['closes'][d_].get('BTC'):
                    bars[d_] = round(float(H['closes'][d_]['BTC']), 2); PROV.add(d_)
            fsrc = H.get('fallback_sources') or {}
            fb = sorted(d_ for d_, s_ in fsrc.items() if d_ not in tf and s_.get('BTC', 'yahoo').split('-')[0] not in ('yahoo', 'ffill'))   # fallback value not yet replaced by Yahoo (Tiingo-confirmed excluded: confirmed)
            hold_from = fb
            for d_ in fb:   # a fallback Yahoo never replaces must not stall silently
                if d_ > last and now - (dt.datetime.fromisoformat(d_).replace(tzinfo=dt.timezone.utc) + dt.timedelta(days=1)) > dt.timedelta(hours=STALL_H): STALL.append(d_)
            Bd = dict(j['d'])
            for d_, r_ in H['closes'].items():   # v10 HEAL: existing dates follow history.json's final close when its provenance is Yahoo
                if d_ > last or d_ not in Bd or d_ in pv or not r_.get('BTC') or not final(dt.date.fromisoformat(d_)): continue
                base_ = str(fsrc.get(d_, {}).get('BTC', 'yahoo')).split('-')[0]
                if base_ == 'yahoo':
                    PROV.discard(d_); t_ = round(float(r_['BTC']), 2)
                    if Bd[d_] != t_: HEAL[d_] = t_
                elif base_ != 'ffill' and not CHECK: PROV.add(d_)                    # fallback in history.json: not final here either; check-only skips this (weekend history.json is stale — a Yahoo-final date would be a phantom provisional tripping the 48h stall rule)
            # Yahoo heal (Nov 26 stall): a provisional date history.json never
            # covers (e.g. a market holiday, so no closes row exists for it)
            # heals from Yahoo's own final bar, the same way the no-history
            # path does. Runs before the stall loop below, so a healed date
            # never lands in STALL. Provisional rows heal outside R-s (R-q
            # band only, like the no-history path).
            for d_ in sorted(PROV):
                if d_ <= last and d_ in YB and d_ not in tf:
                    PROV.discard(d_)
                    if dict(j['d']).get(d_) != YB[d_]: HEAL[d_] = YB[d_]
            for d_ in sorted(tf):
                if d_ <= last and d_ in Bd and H['closes'].get(d_, {}).get('BTC'):
                    t_ = round(float(H['closes'][d_]['BTC']), 2)
                    if Bd[d_] != t_: HEAL[d_] = t_
                    else: HEAL.pop(d_, None)
                    PROV.add(d_)
            for d_ in sorted(PROV - tf):   # S2: a Tiingo-confirmed date is still provisional (waiting for Yahoo) but is confirmed, so it does not stall
                if d_ <= last and now - (dt.datetime.fromisoformat(d_).replace(tzinfo=dt.timezone.utc) + dt.timedelta(days=1)) > dt.timedelta(hours=STALL_H): STALL.append(d_)
            HC = {d_: r_.get('BTC') for d_, r_ in H['closes'].items()}
            for r_ in (H.get('revisions_ignored') or []):   # R-s (1b): a log entry counts only if it is a fallback replacement of THIS date+symbol to TODAY's history value
                try:
                    d_ = str(r_.get('date')); hv_ = HC.get(d_)
                    if r_.get('sym') == 'BTC' and str(r_.get('src', '')).startswith('fallback (') and isinstance(hv_, (int, float)) and round(float(r_.get('kept')) * 100) == round(float(hv_) * 100): FBREC.add(d_)
                except Exception: pass
            if hold_from:
                for d_ in [x for x in bars if x >= hold_from[0]]: del bars[d_]
                print(f'::warning::btc-daily paused at {hold_from[0]} (BTC value pending: fallback source); later days wait so the file stays gap-free')
            if tf: print('Tiingo-confirmed (Yahoo\'s final bar pending, confirmed value kept, no stall):', sorted(tf))
        except Exception as e: print('history.json not used:', type(e).__name__, e); HEAL.clear()
    else:                                                    # no history.json: provisional dates follow Yahoo's own final bar (value only, 2% cap)
        # GB weekend fixes: provisional rows STAY provisional here — only the weekday history.json run confirms them (a weekend run must never make a row FINAL, or Monday's R-s heal would refuse)
        for d_ in sorted(PROV):
            if d_ <= last and d_ in YB and dict(j['d']).get(d_) != YB[d_]: HEAL[d_] = YB[d_]
        for d_, v_ in j['d']:                                # R-s (6): a FINAL row heals here only via the one-time DATA list, same cap
            if d_ in HLIST and d_ not in PROV0 and d_ in YB and v_ != YB[d_]: HEAL[d_] = YB[d_]
        for d_ in bars:   # weekend: a Yahoo-filled day is PROVISIONAL until the weekday run confirms it from history.json. A weekend-written FINAL row has no history.json fallback record, so if Monday's Yahoo print differed, the R-s heal of a FINAL row would refuse (exit 4) and turn the recap red. As provisional it heals outside R-s (R-q band only) — Monday confirms it (PROV.discard) or corrects it without a refusal.
            if d_ > last: PROV.add(d_)
        for d_ in sorted(PROV):   # a provisional date Yahoo never replaces stalls (same 48 h rule as the history path). Without this the no-history run exits 0 on a stale provisional, so the weekend workflow's "stall fails loudly" claim would be false.
            if d_ <= last and d_ not in YB and now - (dt.datetime.fromisoformat(d_).replace(tzinfo=dt.timezone.utc) + dt.timedelta(days=1)) > dt.timedelta(hours=STALL_H): STALL.append(d_)   # GB: a row Yahoo HAS published is waiting for the weekday confirm, not stalled
    today_et = now.astimezone(zoneinfo.ZoneInfo('America/New_York')).date(); Bd0 = dict(j['d'])
    for d_ in sorted(HEAL):   # R-s: rewriting a FINAL row needs a record (DATA list, or a matching fallback log entry within 7 days of the date) AND <= 0.5% in cents
        if d_ in PROV0:                                                   # R-s (5): provisional rows heal outside R-s, but only within PROV_HEAL_MAX_PER_MILLE of the STORED value (GB weekend fixes; the R-q neighbour band below still applies)
            po_, pn_ = round(Bd0[d_] * 100), round(HEAL[d_] * 100)
            if abs(pn_ - po_) * 1000 <= PROV_HEAL_MAX_PER_MILLE * po_ or d_ in HLIST: continue   # manual way out for a bad fallback value: the reviewed one-time DATA heal list (--heal-list) lifts the 2% cap (R-q band still applies)
            print(f'::error title=btc-daily heal refused::{d_} {Bd0[d_]} -> {HEAL[d_]}: provisional change {abs(pn_ - po_) / po_:.4%} (> {PROV_HEAL_MAX_PER_MILLE / 10:g}% of the stored value, in cents; not in the one-time heal list); row kept, file unchanged (byte-identical)')
            sys.exit(4)
        lst_ = d_ in HLIST; log_ = d_ in FBREC; age_ = (today_et - dt.date.fromisoformat(d_)).days
        co_, cn_ = round(Bd0[d_] * 100), round(HEAL[d_] * 100); cap_ok = abs(cn_ - co_) * 1000 <= HEAL_MAX_PER_MILLE * co_
        rec_ok = lst_ or (log_ and 0 <= age_ <= HEAL_DAYS)
        if not (rec_ok and cap_ok):
            why_ = [w for w, c in (('no fallback record (one-time DATA list / matching revision-log entry)', not (lst_ or log_)), (f'log record but {age_} days after the date (> {HEAL_DAYS})', log_ and not lst_ and not 0 <= age_ <= HEAL_DAYS), (f'change {abs(cn_ - co_) / co_:.4%} (> 0.5%, in cents)', not cap_ok)) if c]
            print(f'::error title=btc-daily heal refused::{d_} {Bd0[d_]} -> {HEAL[d_]}: ' + '; '.join(why_) + ' (R-s); file unchanged (byte-identical), recap job turns red')
            sys.exit(4)
    def done(code=0):
        if STALL and code == 0:
            print(f'::error title=btc-daily stalled::BTC {STALL[0]} still on a fallback source more than {STALL_H} h after its UTC day ended (Yahoo final bar never arrived). See tools/btc_daily.py header / bp ROLLOUT "Stall".')
            sys.exit(3)
        sys.exit(code)
    if CHECK: print('btc-daily check-only: no stall' if not STALL else ''); done(0)
    new = sorted(d for d in bars if d > last)
    # no gaps allowed: every calendar day from last+1 to the newest added must be present
    want = []; d = dt.date.fromisoformat(last) + dt.timedelta(days=1)
    while new and d.isoformat() <= new[-1]: want.append(d.isoformat()); d += dt.timedelta(days=1)
    if new and want != new: print('gap in Yahoo bars, not appending:', sorted(set(want) - set(new))); sys.exit(1)
    PROV = {d_ for d_ in PROV if d_ <= (new[-1] if new else last)}
    if len(sys.argv) <= 2 and need and (new[-1] if new else last) < need[-1]:   # GB freshness (no-history/weekend runs only): EVERY final UTC day (ended + 20 min, final()) must be in the file. Missing = both sources lacked it -> fail (file untouched) so the workflow alerts. Weekday (history.json) runs are excluded: their hold_from pause leaves days out on purpose and has its own alarms. A stall (exit 3) takes precedence.
        miss_ = [x for x in need if x > (new[-1] if new else last)]
        print(f'::error title=btc-daily stale::final UTC day(s) {", ".join(miss_)} missing from {F} (no final Yahoo bar and no usable Coinbase bar); last date {new[-1] if new else last}; file unchanged')
        done(0) if STALL else sys.exit(1)   # done(0) exits 3 when STALL
    if not new and not HEAL and sorted(PROV) == PROV0:
        sync_meta(j.get('end') or last)
        print(f'btc-daily up to date (through {last})' + (f'; provisional (fallback, waiting for Yahoo): {sorted(PROV)}' if PROV else '')); done(0)
    for d_, v_ in HEAL.items():                               # sanity: a heal is never a large jump vs. the neighbouring stored closes
        nb = [v for x, v in j['d'] if x != d_ and abs((dt.date.fromisoformat(x) - dt.date.fromisoformat(d_)).days) == 1]
        if not v_ > 0 or any(not (0.5 * n_ < v_ < 2 * n_) for n_ in nb): print('implausible heal', d_, v_); sys.exit(1)
    j['d'] = [[x, HEAL.get(x, v)] for x, v in j['d']]
    prev = j['d'][-1][1]
    for d in new:
        if not (0.5 * prev < bars[d] < 2 * prev): print('implausible close', d, bars[d]); sys.exit(1)
        prev = bars[d]
    j['d'] += [[d, bars[d]] for d in new]
    if new: j['end'] = new[-1]
    if PROV: j['provisional'] = sorted(PROV)
    else: j.pop('provisional', None)
    tmp = F + '.tmp'; json.dump(j, open(tmp, 'w'), separators=(',', ':')); json.load(open(tmp)); os.replace(tmp, F); sync_meta(j.get('end') or j['d'][-1][0])
    if HEAL: print('btc-daily HEALED to the final close:', ', '.join(f'{d} {v}' for d, v in sorted(HEAL.items())))
    if new: print('btc-daily appended:', ', '.join(f'{d} {bars[d]}' for d in new))
    print('btc-daily provisional (fallback, waiting for Yahoo):', sorted(PROV) if PROV else 'none')
    done(0)
except SystemExit: raise
except Exception as e:
    print('btc-daily update failed (file untouched):', type(e).__name__, e); sys.exit(1)
