#!/usr/bin/env python3
"""Append newly declared daily STRC records to the site's dividend lists.

Source of truth: PaperStreet Portfolio's strc_dividends_applied.csv, mirrored
in this repo at assets/data/strc_dividends_applied.csv (columns:
record,ex,pay,amount — one row per applied record). When Portfolio applies a
new record the mirror gains a row; this tool appends every mirror row that
is missing from the lists below, so the site picks up each newly declared
daily record automatically (e.g. from the daily recap job in
.github/workflows/prices.yml).

Updater design (Dec 2026, revised Dec 9):
The per-record-date rate comes from the DECLARED SCHEDULE, a CSV in this
repo at assets/data/strc_declared_schedule.csv (columns record,rate,pay —
one row per record date), transcribed from Strategy's dividend declaration
(8-K filed Nov 16, 2026, mstr-20261116). December 2026: $0.04 on Dec 3, 6,
9, 12, 15, 23 and 31, $0.03 on every other date ($1.00 total); pay dates
are the next business day (Dec 4/5/6 pay Dec 7; Dec 31 pays Jan 4, 2027).
Why a schedule file and not a rate: the rate is NOT flat inside a month
(Dec 1-2 are $0.03, Dec 3-4 were first written $0.04 — Dec 4 is really
$0.03 — and the declared rate alternates after that), so extending any
single rate (the old flat-month design, then the latest-row design) writes
wrong rates on the days the declared rate differs. The schedule is the
only per-date source, and the tool validates it on load (strictly
increasing dates, rates in (0, 1], pay == next NYSE session, December
total $1.00). A mirror row whose date is in the schedule must agree with
it (rate and pay) or the tool refuses — a human reconciles first.
The schedule is also the source for WHICH rows must exist: every schedule
date with record date <= today (America/New_York) must be in the lists.
derive_due_rows() computes them from the ledger's last record — no Yahoo
needed. Yahoo is an ADVISORY cross-check only: when --fetch-yahoo (what
the workflow passes) succeeds, each Yahoo event covering a due date is
verified against the schedule sum over its covered dates (the amount-jump
guard, integer cents, exactly 2x / exactly half fails). When the Yahoo
fetch fails (429, late event, any error) the tool warns and continues —
a Yahoo problem must never again block rows the schedule declares.
Yahoo's amounts are NEVER copied and a row is never invented past what
the schedule declares. Yahoo's amounts are per-PAYMENT totals, not
per-record-date rates: one event bundles every record date sharing a pay
date (the Dec 4 event of $0.10 covers Dec 4+5+6 = 0.03+0.03+0.04), which
is why copying them would break the unit match with Portfolio's books.
Pay for each new record comes from the schedule (which the loader already
verified is the next NYSE session after the ex date). Guards, all fail-safe
(warn, append nothing new):
  - missing-date hold: every calendar date being written must be in the
    schedule. If a date INSIDE the schedule is missing (a gap) the tool
    holds: it writes nothing and raises the alert below, instead of
    guessing a rate.
  - schedule run-out (review fix, Dec 9): when today is simply past the
    schedule's last record date (a new month's rates are added by hand,
    e.g. 2 Jan 2027 with the schedule ending at the 31 Dec record), the
    tool still writes every declared row up to the end, prints a
    ::warning::, opens the deduped issue (title names only the schedule
    end) and exits 0 — the recap keeps publishing. A due declared row
    that is missing, or a guard trip, still fails loudly (exit 1).
  - amount jump: for each Yahoo event whose payment covers a record date
    being written, compare the event's amount against the SUM of the
    schedule rates over the record dates that payment covers (an event
    on ex-date E covers E through the day before the next NYSE session
    after E). TRIP (skip + alert) when the amount is >= 2x or <= half
    that sum — exactly 2x (and exactly half) fails. Compared in integer
    cents, so the boundary is exact. The old comparison against a
    per-date flat rate false-tripped on legitimate bundles (the Dec 4
    $0.10 event vs a $0.03/$0.04 daily rate), so it is gone.
  - fail loudly on a missing declared row: after the tool's attempt, if
    the schedule declares any row with record date <= today that is
    still missing from the ledger and nothing is about to write it, the
    tool opens a GitHub issue (deduped by title) and exits 1. It never
    logs "up to date" and passes green while a declared row is missing.
    (Dec 8, 2026: the old code did exactly that — the mirror lagged,
    the Yahoo fetch was skipped, and the run passed green with Dec 8
    undeclared in the lists.) The same due-check runs on the exception
    path (best-effort), so a block of any kind alerts instead of
    passing silently.
Alert: on a hold, a guard trip, or a missing declared row the tool opens
a GitHub issue (deduped by title — an already-open issue with the same
title is left alone), so a human sees it even with every bot offline. It
only runs in the workflow context: GitHub Actions sets GITHUB_ACTIONS and
provides GITHUB_TOKEN + GITHUB_REPOSITORY automatically, so no workflow
change and no new secret is needed. Anywhere else (local runs, tests) it
does nothing and never touches the network, and any alert failure is
non-fatal — the alert must never break the tool.
The mirror is the record of what was applied. The tool writes every new
row to the mirror CSV as well as the three lists, and it backfills ledger
rows the mirror lacks (each verified against the schedule first) — a
hand-added ledger row belongs in the mirror too. The Yahoo extension is
opt-in (--fetch-yahoo, what the workflow passes); without it the tool is
schedule-driven and fully testable offline. A MIRROR STALE warning
(stderr) means the mirror itself lags today by 2+ days; it never changes
the exit code.

Lists updated — all must stay identical (tools/datatest.py DIV-NOV checks
compare.js and recap/2026-10 against ledger.js):
  assets/js/ledger.js          [record, ex, pay, $], one record per line
  assets/js/compare.js         [ex, pay, $] on the single strc line — or
                               derived from ledger.js (window.PSLEDGER,
                               §8 de-dup), in which case the tool appends
                               nothing there; the list follows the ledger
  recap/2026-*/index.html      [ex, pay, $] inline list, every live page
  carrying one (a frozen month page keeps its as-of list — a historical
  snapshot — and is left alone; a new month page clones the previous
  month's page, so it joins the live chain automatically)

Fail-safe: on ANY problem the tool prints a warning, changes nothing, and
exits 1 — and the workflow step fails visibly on that exit (no
continue-on-error), so a missing declared row or a bad mirror blocks the
recap until a human fixes it. Rules:
  - the three lists must agree with each other before appending; if they
    have drifted, refuse (a human reconciles them first)
  - new rows must be strictly after the last record already in the lists
    (record-date order; no backfill, no duplicates, no reordering)
  - record < pay and ex < pay, amount in (0, 1]
  - writes are all-or-nothing: everything is validated first, then each
    file is rewritten via a .tmp file + os.replace

usage: python3 tools/strc_autoadd.py [--repo .] [--csv assets/data/strc_dividends_applied.csv] [--schedule assets/data/strc_declared_schedule.csv] [--dry-run] [--fetch-yahoo] [--yahoo-file PATH] [--today YYYY-MM-DD]
  exit 0: lists already complete, or new rows appended
  exit 1: nothing written (see the warning) — hold, guard trip, missing
          declared row, or any other failure
  exit 2 (dry-run only): rows are pending — the lists lag the schedule
  A MIRROR STALE warning (stderr) means the mirror itself lags today by
  2+ days; it never changes the exit code.
  --fetch-yahoo is an advisory cross-check only (the amount-jump guard
  over Yahoo events covering due dates); a failed fetch never blocks a
  row the schedule declares. --yahoo-file PATH reads Yahoo chart JSON
  from a file instead of the network, for tests. --today YYYY-MM-DD
  overrides today's date for the due check; tests only — the workflow
  never passes it.
"""
import argparse
import calendar
import csv
import datetime as dt
import glob
import json
import os
import re
import sys
import urllib.request

LEDGER_4 = re.compile(
    r"\['(\d{4}-\d\d-\d\d)',\s*'(\d{4}-\d\d-\d\d)',\s*'(\d{4}-\d\d-\d\d)',\s*([\d.]+)\]")
STRCLIST_3 = re.compile(r"strc:\[\[(.*?)\]\]", re.S)
ENTRY_3 = re.compile(
    r"\['(\d{4}-\d\d-\d\d)','(\d{4}-\d\d-\d\d)',([\d.]+)\]")
DERIVED_COMPARE = re.compile(r"strc:\s*\(P\.strc\|\|\[\]\)\.map\(")
# The 4->3 mapping: ledger.js tuples are [record, ex, pay, dps] and
# compare.js works in [ex, pay, amt] form, so the map must return
# [e[1],e[2],e[3]] in that order. A regex that only sees ".map(" would
# still pass if someone reordered the indices (and the derivation would
# silently pay the wrong amounts), so check the mapping, not just the shape.
DERIVED_MAP = re.compile(
    r"\.map\(\s*function\s*\(\s*e\s*\)\s*\{\s*return\s*\[\s*e\[1\]\s*,\s*e\[2\]\s*,\s*e\[3\]\s*\]\s*;\s*\}\s*\)")


def is_derived_compare(text):
    """True when compare.js derives its STRC list from ledger.js
    (window.PSLEDGER) instead of carrying a literal strc:[[...]] list
    (§8 de-dup), AND the derivation maps the ledger's 4-element
    [record, ex, pay, dps] tuples to compare.js's 3-element
    [ex, pay, amt] form ([e[1],e[2],e[3]]). The derived list is in sync
    with the ledger by construction and needs no append; a compare.js
    whose mapping is wrong (or missing) is NOT treated as derived, so
    the tool falls back to maintaining its literal list."""
    return ('window.PSLEDGER' in text
            and bool(DERIVED_COMPARE.search(text))
            and bool(DERIVED_MAP.search(text)))


def _parse_date(s, where):
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        raise ValueError('%s: bad date %r' % (where, s))


def _cents(amount):
    """Integer cents for an amount (string or float) — exact 2-decimal
    math, so a guard boundary like exactly 2x is not lost to floats."""
    return int(round(float(amount) * 100))


def _daterange(start, end):
    d = start
    while d <= end:
        yield d
        d += dt.timedelta(days=1)


def mirror_lag_days(rows, today=None):
    """Calendar days between today and the mirror's latest record.

    Records are declared daily (including weekends), so a lag of 0-1 days
    is fresh — the newest record is today or yesterday. A lag of 2+ days
    means Portfolio has not published a newer record and the site is
    falling behind; the workflow log carries that as a MIRROR STALE
    warning (see main). Pure function, for the test.
    """
    if not rows:
        return 0
    today = today or dt.date.today()
    latest = max(dt.date.fromisoformat(r[0]) for r in rows)
    return max(0, (today - latest).days)


def load_holidays():
    """NYSE holiday set, reused from tools/stock_weekly.py (same pattern
    as tools/anomaly.py); embedded copy as fallback so the tool still runs
    without the weekly tool present."""
    try:
        from stock_weekly import HOLIDAYS
        return set(HOLIDAYS)
    except Exception:
        pass
    return {
        '2026-01-01', '2026-01-19', '2026-02-16', '2026-04-03',
        '2026-05-25', '2026-06-19', '2026-07-03', '2026-09-07',
        '2026-11-26', '2026-12-25',
        '2027-01-01', '2027-01-18', '2027-02-15', '2027-03-26',
        '2027-05-31', '2027-06-18', '2027-07-05', '2027-09-06',
        '2027-11-25', '2027-12-24',
        '2028-01-17', '2028-02-21', '2028-04-14', '2028-05-29',
        '2028-06-19', '2028-07-04', '2028-09-04', '2028-11-23',
        '2028-12-25',
    }


def next_session(d, holidays):
    """First NYSE session strictly after date d (weekday, not a holiday).

    This is the ledger's pay convention: Nov 25 (Wed) ex -> Nov 27 (Fri)
    pay, skipping Thanksgiving Nov 26; Nov 27 (Fri) ex -> Nov 30 (Mon).
    """
    nxt = d + dt.timedelta(days=1)
    while nxt.weekday() >= 5 or nxt.isoformat() in holidays:
        nxt += dt.timedelta(days=1)
    return nxt


def read_schedule(path, holidays, declared_totals=None):
    """Declared schedule as {date: (amount-string, pay-string)}.

    File columns: record,rate,pay — one row per record date, from the
    issuer's declaration. Validated on load: header exactly
    record,rate,pay; dates strictly increasing; rates in (0, 1]; pay ==
    next_session(record). Monthly-total validation: for every month whose
    rows cover the full calendar month, the rates must sum to that
    month's declared total, read from the 8-K's own total line
    (declared_totals is {'YYYY-MM': total_cents}); December 2026
    defaults to $1.00 when no declared total is given, for backwards
    compatibility. A full month with no declared total is skipped, and a
    partial month (rows do not cover the whole calendar month) is
    reported incomplete, not failed. A bad file is a hard failure — the
    caller refuses to write anything.
    """
    rows = []
    with open(path, newline='') as f:
        rdr = csv.DictReader(f)
        if rdr.fieldnames != ['record', 'rate', 'pay']:
            raise ValueError('%s: expected header record,rate,pay, got %r'
                             % (path, rdr.fieldnames))
        for i, row in enumerate(rdr, start=2):
            rec = _parse_date(row.get('record') or '', '%s:%d' % (path, i))
            pay = _parse_date(row.get('pay') or '', '%s:%d' % (path, i))
            amt = row.get('rate') or ''
            try:
                a = float(amt)
            except ValueError:
                raise ValueError('%s:%d: bad rate %r' % (path, i, amt))
            if not 0 < a <= 1:
                raise ValueError('%s:%d: rate %r out of (0, 1]' % (path, i, amt))
            rows.append((rec, amt, pay))
    if not rows:
        raise ValueError('%s: no rows' % path)
    for (r1, _, _), (r2, _, _) in zip(rows, rows[1:]):
        if r2 <= r1:
            raise ValueError('%s: record dates not strictly increasing at %s'
                             % (path, r2))
    for rec, amt, pay in rows:
        if pay != next_session(rec, holidays):
            raise ValueError('%s: pay %s for %s is not the next NYSE session '
                             '(expected %s)' % (path, pay, rec,
                                                next_session(rec, holidays)))
    by_month = {}
    for rec, amt, pay in rows:
        by_month.setdefault(rec.strftime('%Y-%m'), []).append(amt)
    declared_totals = declared_totals or {}
    for month, amts in by_month.items():
        y, m = int(month[:4]), int(month[5:7])
        if len(amts) != calendar.monthrange(y, m)[1]:
            continue  # partial month: incomplete, not failed
        expected = declared_totals.get(month)
        if expected is None and month == '2026-12':
            expected = 100
        if expected is None:
            continue  # full month, no declared total: skip
        total = sum(_cents(a) for a in amts)
        if total != expected:
            raise ValueError('%s: %s rates sum to $%.2f, expected $%.2f'
                             % (path, month, total / 100, expected / 100))
    return {rec: (amt, pay.isoformat()) for rec, amt, pay in rows}


def check_mirror_vs_schedule(mirror, schedule, where='mirror'):
    """Mirror rows whose date is in the schedule must agree with it
    (rate and pay). Rows before the schedule's first date are untouched
    — no schedule exists for their month."""
    for rec, ex, pay, amt in mirror:
        d = dt.date.fromisoformat(rec)
        if d in schedule:
            sched_amt, sched_pay = schedule[d]
            if float(amt) != float(sched_amt) or pay != sched_pay:
                raise ValueError(
                    '%s row %s disagrees with the declared schedule '
                    '(%s %s vs %s %s); reconcile by hand first'
                    % (where, rec, amt, pay, sched_amt, sched_pay))


def coverage_sum(schedule, event_date, holidays):
    """(sum-cents, end-date) for the record dates one Yahoo payment covers.

    A Yahoo dividend event on ex-date E is the payment for the record
    dates sharing E's pay date: E through the day before the next NYSE
    session after E (e.g. the Dec 4 event covers Dec 4+5+6, all paid
    Dec 7). Returns (None, end) when any covered date is missing from
    the schedule — the guard cannot verify that event.
    """
    end = next_session(event_date, holidays) - dt.timedelta(days=1)
    total = 0
    for d in _daterange(event_date, end):
        if d not in schedule:
            return None, end
        total += _cents(schedule[d][0])
    return total, end


def today_et():
    """Today's date in America/New_York (the market calendar)."""
    try:
        import zoneinfo
        return dt.datetime.now(dt.timezone.utc).astimezone(
            zoneinfo.ZoneInfo('America/New_York')).date()
    except Exception:
        return dt.date.today()


def guard_check(events, schedule, latest, holidays):
    """(warnings, tripped) — the amount-jump guard over Yahoo events.

    Each event whose payment covers a record date after `latest` is
    verified against the SUM of the schedule rates over the record dates
    it covers (integer cents; exactly 2x and exactly half both fail).
    Pure function; the caller decides what a trip means (hold + alert).
    """
    for e in sorted(events):
        cov_end = next_session(e, holidays) - dt.timedelta(days=1)
        if cov_end <= latest:
            continue  # this payment covers only dates already written
        total, _end = coverage_sum(schedule, e, holidays)
        if total is None:
            continue  # cannot verify this event; the missing-date hold
            # already covers every date being written.
        amt_c = _cents(events[e])
        if amt_c >= 2 * total or 2 * amt_c <= total:
            return (['Yahoo STRC amount $%s on %s is >= 2x or <= half '
                     'the scheduled $%.2f for the record dates it covers; '
                     'skipping the extension — the rate may have changed '
                     'or the feed may be wrong'
                     % (events[e], e, total / 100)], True)
    return [], False


def derive_due_rows(schedule, latest, today, holidays):
    """New STRC records from the declared schedule, through `today`.
    Pure function — the schedule is the source for which rows must exist,
    so no Yahoo fetch is needed. `latest` is the last record date already
    in the ledger (a date). Returns (new_rows, warnings, held) like
    derive_schedule_rows: held is None, or 'missing' when a date in the
    range is absent from the schedule — including `today` being past the
    schedule's last date, i.e. a new month's schedule is needed before
    the auto-add can continue.
    """
    if today <= latest:
        return [], [], None
    missing = [d for d in _daterange(latest + dt.timedelta(days=1), today)
               if d not in schedule]
    last_sched = max(schedule)
    if missing and missing[0] <= last_sched:
        # A gap INSIDE the declared schedule: hold (fail loudly).
        msg = ('schedule missing rate for %s; holding — the declared '
               'schedule has a gap' % missing[0])
        return [], [msg], 'missing'
    # Review fix (Dec 9, Portfolio #1): the schedule having simply RUN
    # OUT (today past its last record date, e.g. 2 Jan 2027 with the
    # schedule ending at the 31 Dec record) is not a failure. Every
    # declared date up to the schedule end is still derived; the caller
    # warns (::warning::) and opens the deduped issue (schedule_ended),
    # and the recap still publishes. held stays None.
    end = min(today, last_sched)
    rows = []
    for d in _daterange(latest + dt.timedelta(days=1), end):
        amt_str, pay_str = schedule[d]
        rows.append((d.isoformat(), d.isoformat(), pay_str, amt_str))
    return rows, [], None


def schedule_ended(schedule, today):
    """The run-out notice, or None. Pure function: when `today` is past
    the declared schedule's last record date, a new month's rates are
    needed (added by hand). Not a failure — the recap still publishes
    with every declared row; the caller warns and opens a deduped issue
    whose title names only the schedule end, so it is opened once."""
    last_sched = max(schedule)
    if today <= last_sched:
        return None
    return ('declared schedule ends %s; today (%s) is past it — the next '
            'month\'s rates must be added to assets/data/'
            'strc_declared_schedule.csv by hand. Records after %s are not '
            'auto-added until then; the recap still publishes.'
            % (last_sched, today, last_sched))


def due_pending(schedule, led_rows, writing, today):
    """Record dates the schedule declares through `today` that are still
    missing from the ledger AND not about to be written. Pure function —
    the fail-loudly check: a non-empty result means the tool must alert
    and exit 1, never log "up to date" and pass green."""
    have = {r[0] for r in led_rows}
    return [d.isoformat() for d in sorted(schedule)
            if d <= today and d.isoformat() not in have
            and d.isoformat() not in writing]


def derive_schedule_rows(mirror_rows, schedule, events, holidays):
    """New STRC records from the declared schedule, up to Yahoo's
    declared-through date. Pure function.

    Yahoo is used ONLY as the "declared through" date — the last record
    date any Yahoo payment covers (an event on ex-date E covers E
    through the day before the next NYSE session after E — see
    coverage_sum). Yahoo posts ONE event per payment, and a payment
    covers every record date sharing its pay date (the Dec 4 event of
    $0.10 covers Dec 4+5+6 = 0.03+0.03+0.04), so the max EVENT date
    understates what Yahoo has declared: the Dec 4 event alone declares
    through Dec 6, not Dec 4. Reading the max event date hid Dec 5-6
    until the NEXT event (dated Dec 7) appeared — the site fell behind
    by a whole payment group after every weekend/holiday. The coverage
    end is exactly as trustworthy as the event date: the jump guard
    below verifies each event's amount against the schedule sum over
    the record dates its payment covers. Each new record takes its rate
    AND pay date from the schedule file. Returns (new_rows, warnings,
    held): new_rows are 4-tuples (record, ex, pay, amount-string); held
    is None when rows were derived (or nothing was due), 'missing' when
    a date in the range is absent from the schedule, 'guard' when the
    amount-jump guard tripped. On a hold the caller writes nothing,
    warns visibly and raises the alert.
    Guard: for each Yahoo event whose payment covers a record date being
    written, compare the event's amount (integer cents) against the sum
    of the schedule rates over the record dates that payment covers.
    TRIP when the amount is >= 2x or <= half that sum — exactly 2x (and
    exactly half) fails.
    """
    if not mirror_rows:
        return [], ['no mirror rows; cannot determine where to resume'], 'missing'
    latest = max(dt.date.fromisoformat(r[0]) for r in mirror_rows)
    if not events:
        return [], ['no Yahoo dividend events found; skipping the Yahoo extension'], 'missing'
    # Declared-through is the last record date any Yahoo payment covers
    # (next session after the event date, minus one day) — NOT the max
    # event date. Yahoo posts one event per payment: the Dec 4 event of
    # $0.10 covers Dec 4+5+6, so it declares through Dec 6, and Dec 5-6
    # are derivable as soon as that event is in the feed instead of
    # waiting for the next event (dated Dec 7) to appear. The guard
    # below verifies each event's amount against the schedule sum over
    # its covered dates, so the coverage end carries the same trust as
    # the event date.
    declared = max(next_session(e, holidays) - dt.timedelta(days=1)
                   for e in events)
    if declared <= latest:
        return [], [], None
    # missing-date hold: every calendar date being written must be in
    # the schedule (a new month's schedule is added by hand; until then
    # the tool holds rather than guessing a rate).
    missing = [d for d in _daterange(latest + dt.timedelta(days=1), declared)
               if d not in schedule]
    if missing:
        first = missing[0]
        last_sched = max(schedule)
        if first > last_sched:
            msg = ('schedule ends %s; %s is beyond it — a new month\'s '
                   'schedule is needed before the auto-add can continue'
                   % (last_sched, first))
        else:
            msg = ('schedule missing rate for %s; holding — the declared '
                   'schedule has a gap' % first)
        return [], [msg], 'missing'
    # jump guard (integer cents; exactly 2x and exactly half both fail).
    warns, tripped = guard_check(events, schedule, latest, holidays)
    if tripped:
        return [], warns, 'guard'
    rows = []
    for d in _daterange(latest + dt.timedelta(days=1), declared):
        amt_str, pay_str = schedule[d]
        rows.append((d.isoformat(), d.isoformat(), pay_str, amt_str))
    return rows, [], None


def parse_yahoo_dividends(data):
    """{date: amount} from a Yahoo chart v8 payload (events.dividends)."""
    out = {}
    try:
        divs = data['chart']['result'][0].get('events', {}).get('dividends') or {}
        for ts, v in divs.items():
            d = dt.datetime.fromtimestamp(int(ts), dt.timezone.utc).date()
            out[d] = float(v['amount'])
    except Exception:
        return {}
    return out


def fetch_yahoo_dividends(days=120):
    """STRC dividend events from Yahoo: ({date: amount}, error-or-None).

    Never raises: a fetch problem means the Yahoo extension is skipped,
    never a broken run.
    """
    now = dt.datetime.now(dt.timezone.utc)
    p1 = int((now - dt.timedelta(days=days)).timestamp())
    p2 = int(now.timestamp()) + 86400
    url = ('https://query1.finance.yahoo.com/v8/finance/chart/STRC'
           '?period1=%d&period2=%d&interval=1d&events=div' % (p1, p2))
    try:
        req = urllib.request.Request(url, headers={'User-Agent':
            'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 '
            '(KHTML, like Gecko) Chrome/120.0 Safari/537.36'})
        with urllib.request.urlopen(req, timeout=30) as r:
            return parse_yahoo_dividends(json.load(r)), None
    except Exception as e:
        return {}, 'Yahoo fetch failed (%s)' % e


def _gh_api(method, path, token, data=None, opener=None):
    """One GitHub API call; returns parsed JSON. opener is injectable
    for tests (defaults to urllib.request.urlopen)."""
    url = 'https://api.github.com' + path
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, method=method, headers={
        'Authorization': 'Bearer ' + token,
        'Accept': 'application/vnd.github+json',
        'User-Agent': 'paperstreet-strc-autoadd'})
    open_fn = opener or urllib.request.urlopen
    with open_fn(req, timeout=30) as r:
        return json.load(r)


def open_github_issue(title, body, opener=None, labels=None, assignees=None):
    """Open a GitHub issue, deduplicated by title. Returns (created, note).

    Only runs in the workflow context: GitHub Actions sets GITHUB_ACTIONS
    and provides GITHUB_TOKEN + GITHUB_REPOSITORY automatically, so no
    workflow change and no new secret is needed. Anywhere else (local
    runs, tests) it does nothing and never touches the network. Any
    failure is non-fatal (returns False with a note) — the alert must
    never break the tool. labels/assignees are attached when given (the
    STRC filing-check verifier labels its issues 'strc-verifier' and
    assigns them to Schadhaxx).
    """
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        return False, 'alert disabled (not in the workflow context)'
    token = os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN') or ''
    repo = os.environ.get('GITHUB_REPOSITORY') or ''
    if not token or not repo:
        return False, 'alert disabled (no GH_TOKEN/GITHUB_TOKEN/GITHUB_REPOSITORY)'
    try:
        open_issues = _gh_api('GET', '/repos/%s/issues?state=open&per_page=100'
                              % repo, token, opener=opener)
        for issue in open_issues:
            if isinstance(issue, dict) and issue.get('title') == title:
                return False, ('an open issue with this title already exists '
                               '(#%s)' % issue.get('number'))
        created = _gh_api('POST', '/repos/%s/issues' % repo, token,
                          _issue_payload(title, body, labels, assignees),
                          opener=opener)
        return True, 'opened issue #%s' % created.get('number')
    except Exception as e:
        return False, 'alert failed (%s)' % e


def _issue_payload(title, body, labels=None, assignees=None):
    """Issue payload, with optional labels/assignees."""
    payload = {'title': title, 'body': body}
    if labels:
        payload['labels'] = list(labels)
    if assignees:
        payload['assignees'] = list(assignees)
    return payload


def read_csv(path):
    """Mirror rows as (record, ex, pay, amount-string), in file order."""
    rows = []
    with open(path, newline='') as f:
        rdr = csv.DictReader(f)
        if rdr.fieldnames != ['record', 'ex', 'pay', 'amount']:
            raise ValueError('%s: expected header record,ex,pay,amount, got %r'
                             % (path, rdr.fieldnames))
        for i, row in enumerate(rdr, start=2):
            rec, ex, pay, amt = (row.get(k) or '' for k in
                                 ('record', 'ex', 'pay', 'amount'))
            _parse_date(rec, '%s:%d' % (path, i))
            _parse_date(ex, '%s:%d' % (path, i))
            _parse_date(pay, '%s:%d' % (path, i))
            try:
                a = float(amt)
            except ValueError:
                raise ValueError('%s:%d: bad amount %r' % (path, i, amt))
            if not 0 < a <= 1:
                raise ValueError('%s:%d: amount %r out of (0, 1]' % (path, i, amt))
            rows.append((rec, ex, pay, amt))
    if not rows:
        raise ValueError('%s: no rows' % path)
    return rows


def read_ledger(path):
    text = open(path).read()
    rows = LEDGER_4.findall(text)
    if not rows:
        raise ValueError('%s: no STRC records found' % path)
    return text, [(r, e, p, a) for r, e, p, a in rows]


def read_list3(path):
    """(ex, pay, amount) triples from a file's strc:[[...]] list.

    The findall runs on the list span INCLUDING its brackets (a capture
    group without them would hide the first and last entries, whose
    brackets are the list's own).
    """
    text = open(path).read()
    m = STRCLIST_3.search(text)
    if not m:
        raise ValueError('%s: no strc:[[...]] list found' % path)
    rows = ENTRY_3.findall(text[m.start():m.end()])
    if not rows:
        raise ValueError('%s: strc list is empty' % path)
    return text, [(e, p, a) for e, p, a in rows]


def check_rows(rows, where):
    """Shared shape rules for a 4-tuple list: ordered, unique, record<pay."""
    seen = set()
    prev = None
    for rec, ex, pay, amt in rows:
        if rec in seen:
            raise ValueError('%s: duplicate record date %s' % (where, rec))
        seen.add(rec)
        if prev is not None and rec <= prev:
            raise ValueError('%s: records out of order at %s' % (where, rec))
        prev = rec
        if not (rec < pay and ex < pay):
            raise ValueError('%s: pay %s not after record/ex for %s'
                             % (where, pay, rec))
        if not 0 < float(amt) <= 1:
            raise ValueError('%s: bad amount %r for %s' % (where, amt, rec))


def append_ledger(text, new_rows):
    """new_rows: 4-tuples (record, ex, pay, amount-string)."""
    m = re.search(r"(\['\d{4}-\d\d-\d\d',\s*'\d{4}-\d\d-\d\d',\s*'\d{4}-\d\d-\d\d',\s*[\d.]+\],?)\n  \]\n\};",
                  text)
    if not m:
        raise ValueError('ledger.js: cannot find the end of the strc list')
    last = m.group(1).rstrip(',')
    add = ',\n'.join(["    ['%s', '%s', '%s', %s]" % r for r in new_rows])
    return text[:m.start(1)] + last + ',\n' + add + '\n  ]\n};' + text[m.end():]


def append_list3(text, new_rows):
    """new_rows: 4-tuples; the 3-tuple lists drop the record column.

    The regex's ``]]`` terminator shares its first bracket with the last
    entry's closing bracket, so group(1) ends WITHOUT it. The splice
    puts it back (``],``) before the appended entries — and the remainder
    after group(1) must therefore skip that same first bracket, or it is
    written twice: once by the splice, once by the remainder. That
    duplicated bracket was the bug: every append left one extra ``]``
    (``0.03]]]};``), and each further run added another. The remainder
    keeps only the terminator's second bracket, which closes the list.
    """
    m = STRCLIST_3.search(text)
    if not m:
        raise ValueError('cannot find the strc list')
    inner = m.group(1).rstrip()
    add = ','.join(["['%s','%s',%s]" % (e, p, a) for _, e, p, a in new_rows])
    return text[:m.start(1)] + inner + '],' + add + text[m.end(1) + 1:]


def write_all_or_nothing(writes):
    """writes: [(path, new_text)] — .tmp + os.replace per file."""
    tmps = []
    try:
        for path, new_text in writes:
            tmp = path + '.tmp'
            with open(tmp, 'w') as f:
                f.write(new_text)
            tmps.append((tmp, path))
        for tmp, path in tmps:
            os.replace(tmp, path)
    except Exception:
        for tmp, _ in tmps:
            try:
                os.unlink(tmp)
            except OSError:
                pass
        raise


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--repo', default='.')
    ap.add_argument('--csv', default='assets/data/strc_dividends_applied.csv')
    ap.add_argument('--schedule',
                    default='assets/data/strc_declared_schedule.csv')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--fetch-yahoo', action='store_true',
                    help='advisory Yahoo cross-check: run the amount-jump '
                         'guard over Yahoo events covering due dates '
                         '(workflow)')
    ap.add_argument('--yahoo-file',
                    help='read Yahoo chart JSON from a file instead of the network (tests)')
    ap.add_argument('--today', default=None,
                    help='override today (YYYY-MM-DD) for the due check; '
                         'tests only — the workflow never passes it')
    a = ap.parse_args(argv)
    repo = a.repo
    csv_path = os.path.join(repo, a.csv)
    sched_path = os.path.join(repo, a.schedule)
    led_path = os.path.join(repo, 'assets/js/ledger.js')
    cmp_path = os.path.join(repo, 'assets/js/compare.js')
    try:
        today = (_parse_date(a.today, '--today') if a.today
                 else today_et())
    except ValueError as e:
        print('strc_autoadd: WARNING %s' % e, file=sys.stderr)
        return 3
    try:
        mirror = read_csv(csv_path)
        lag = mirror_lag_days(mirror)
        if lag > 1:
            # Lag signal, not a failure: the mirror itself is behind
            # Portfolio. The site no longer falls behind with it — the
            # schedule-driven derive appends due rows regardless, and
            # backfills the mirror. The exit code is unchanged.
            print('strc_autoadd: WARNING MIRROR STALE — latest record %s '
                  'is %d day(s) old; the mirror lags Portfolio'
                  % (max(r[0] for r in mirror), lag),
                  file=sys.stderr)
        check_rows(mirror, 'mirror')
        schedule = read_schedule(sched_path, load_holidays())
        check_mirror_vs_schedule(mirror, schedule)
        # Read the lists first: the schedule-driven derive resumes from
        # the ledger's last record.
        led_text, led_rows = read_ledger(led_path)
        check_rows(led_rows, 'ledger.js')
        cmp_text = open(cmp_path).read()
        led3 = [(e, p, a) for _, e, p, a in led_rows]
        if is_derived_compare(cmp_text):
            # §8 de-dup: compare.js derives its STRC list from ledger.js
            # (window.PSLEDGER) at runtime, so it is in sync by
            # construction and the tool has nothing to append there.
            cmp_rows = None
        else:
            _, cmp_rows = read_list3(cmp_path)
            if [(e, p, float(x)) for e, p, x in cmp_rows] != \
               [(e, p, float(x)) for e, p, x in led3]:
                raise ValueError('compare.js strc list != ledger.js strc '
                                 'list; reconcile by hand first')
        recap_paths = sorted(
            p for p in glob.glob(os.path.join(repo, 'recap', '20*', 'index.html'))
            if 'strc:[[' in open(p).read())
        recap = []
        for p in recap_paths:
            t, rows = read_list3(p)
            rows3 = [(e, p2, float(x)) for e, p2, x in rows]
            led3f = [(e, p2, float(x)) for e, p2, x in led3]
            if rows3 == led3f:
                recap.append((p, t))  # live page: its list is current
            elif rows3 == led3f[:len(rows3)]:
                pass  # frozen month page: its list is the ledger as of that
                # month — a historical snapshot, left alone
            else:
                raise ValueError('%s strc list is neither the ledger list '
                                 'nor a prefix of it; reconcile by hand first'
                                 % os.path.relpath(p, repo))
        # The declared schedule is the source for which rows must exist.
        last = led_rows[-1][0]
        last_d = dt.date.fromisoformat(last)
        due, warns, held = derive_due_rows(schedule, last_d, today,
                                           load_holidays())
        for w in warns:
            print('strc_autoadd: WARNING %s' % w, file=sys.stderr)
        ended = schedule_ended(schedule, today)
        if ended and not held:
            # Run-out, not a failure: warn in the Actions log, open (or
            # keep) the deduped issue, and carry on — the recap publishes.
            print('::warning::strc auto-add: %s' % ended)
            title = ('STRC auto-add: declared schedule ends %s — add the '
                     'next month\'s rates' % max(schedule))
            body = (ended + '\n\nTool: tools/strc_autoadd.py (prices.yml '
                    'recap job). The recap keeps publishing; rows after the '
                    'schedule end are added once the rates are in the '
                    'schedule file.')
            created, note = open_github_issue(title, body)
            print('strc_autoadd: alert %s' % note, file=sys.stderr)
        if held:
            title = ('STRC auto-add HOLD: %s' % (warns[0] if warns else held))
            body = ('\n'.join(warns) +
                    '\n\nTool: tools/strc_autoadd.py (prices.yml '
                    'recap job). No records were written. A human '
                    'needs to reconcile the declared schedule and the '
                    'mirror.')
            created, note = open_github_issue(title, body)
            print('strc_autoadd: alert %s' % note, file=sys.stderr)
            return 1
        # Yahoo is advisory only: run the amount-jump guard over events
        # covering due dates. A failed fetch never blocks a row the
        # schedule declares; a trip holds and alerts.
        if a.fetch_yahoo or a.yahoo_file:
            if a.yahoo_file:
                try:
                    with open(a.yahoo_file) as f:
                        events = parse_yahoo_dividends(json.load(f))
                    fetch_err = None
                except Exception as e:
                    events, fetch_err = {}, 'cannot read %s (%s)' % (a.yahoo_file, e)
            else:
                events, fetch_err = fetch_yahoo_dividends()
            if fetch_err:
                print('strc_autoadd: WARNING Yahoo advisory cross-check '
                      'skipped (%s); schedule-driven' % fetch_err,
                      file=sys.stderr)
            else:
                warns, tripped = guard_check(events, schedule, last_d,
                                             load_holidays())
                for w in warns:
                    print('strc_autoadd: WARNING %s' % w, file=sys.stderr)
                if tripped:
                    title = ('STRC auto-add guard trip: %s'
                             % (warns[0] if warns else 'guard'))
                    body = ('\n'.join(warns) +
                            '\n\nTool: tools/strc_autoadd.py (prices.yml '
                            'recap job). No records were written. A human '
                            'needs to reconcile the declared schedule, the '
                            'mirror and the Yahoo feed.')
                    created, note = open_github_issue(title, body)
                    print('strc_autoadd: alert %s' % note, file=sys.stderr)
                    return 1
        have = {r: (e, p, a) for r, e, p, a in led_rows}
        for r in mirror:
            if r[0] in have and have[r[0]] != (r[1], r[2], r[3]):
                raise ValueError(
                    'mirror row %s disagrees with ledger.js (%s vs %s); '
                    'reconcile by hand first' % (r[0], r[1:], have[r[0]]))
        missing = [r for r in mirror if r[0] not in have]
        for r in missing:
            if r[0] <= last:
                raise ValueError('mirror row %s is not after the last ledger '
                                 'record %s; no backfill' % (r[0], last))
        # New rows to write to the lists: due schedule rows first, then
        # mirror rows the ledger lacks (a shared record date must agree
        # — both already agree with the schedule, so this is a safety
        # net, not a new rule).
        to_write = list(due)
        by_rec = {r[0]: r for r in to_write}
        for r in missing:
            if r[0] in by_rec:
                if by_rec[r[0]][1:] != r[1:]:
                    raise ValueError(
                        'mirror row %s disagrees with the declared schedule '
                        '(%s vs %s); reconcile by hand first'
                        % (r[0], r[1:], by_rec[r[0]][1:]))
            else:
                to_write.append(r)
                by_rec[r[0]] = r
        check_rows(led_rows + to_write, 'ledger+new')
        # The mirror gains every row being written, plus ledger rows it
        # lacks (hand-added rows belong in the mirror too — each verified
        # against the schedule first). The CSV is rebuilt sorted, so a
        # backfilled older row can never land out of order.
        mirror_recs = {r[0] for r in mirror}
        csv_new = [r for r in to_write if r[0] not in mirror_recs]
        for r in led_rows:
            if r[0] in mirror_recs or r[0] in by_rec:
                continue
            d = dt.date.fromisoformat(r[0])
            if d in schedule and schedule[d] == (r[3], r[2]):
                csv_new.append(r)
        # Fail loudly: a schedule-declared row <= today that is still
        # missing from the ledger and nothing is about to write must
        # never pass green as "up to date".
        pending = due_pending(schedule, led_rows,
                              {r[0] for r in to_write}, today)
        if pending:
            msg = ('declared STRC row(s) missing from the ledger: %s'
                   % ', '.join(pending))
            print('strc_autoadd: WARNING %s' % msg, file=sys.stderr)
            if a.dry_run:
                return 2
            title = ('STRC auto-add: declared row(s) missing: %s'
                     % ', '.join(pending))
            body = (msg + '\n\nThe schedule declares these record dates '
                    'on or before %s, but the ledger lacks them after the '
                    'tool\'s attempt (guard trip, hold, or another block). '
                    'A human needs to reconcile the declared schedule, the '
                    'mirror and the ledger.' % today)
            created, note = open_github_issue(title, body)
            print('strc_autoadd: alert %s' % note, file=sys.stderr)
            return 1
        if not to_write and not csv_new:
            print('strc_autoadd: up to date (%d records)' % len(led_rows))
            return 0
        if a.dry_run:
            print('strc_autoadd: would append %d record(s)%s: %s'
                  % (len(to_write),
                     ' (%d to the mirror)' % len(csv_new) if csv_new else '',
                     ', '.join(r[0] for r in to_write)))
            return 2
        writes = []
        if to_write:
            writes += [(led_path, append_ledger(led_text, to_write))]
            if cmp_rows is not None:
                # literal list: append to it; a derived compare.js picks
                # the new rows up from ledger.js on its own
                writes.append((cmp_path, append_list3(cmp_text, to_write)))
            writes += [(p, append_list3(t, to_write)) for p, t in recap]
        if csv_new:
            all_csv = sorted(mirror + csv_new, key=lambda r: r[0])
            writes.append((csv_path,
                           'record,ex,pay,amount\n' +
                           ''.join('%s,%s,%s,%s\n' % r for r in all_csv)))
        write_all_or_nothing(writes)
        print('strc_autoadd: appended %d record(s)%s: %s'
              % (len(to_write),
                 ' (%d to the mirror)' % len(csv_new) if csv_new else '',
                 ', '.join(r[0] for r in to_write)))
        return 0
    except Exception as e:  # fail-safe: warn, change nothing
        print('strc_autoadd: WARNING skipped (%s); lists unchanged' % e,
              file=sys.stderr)
        # Best-effort fail-loudly: if a declared row <= today is missing
        # from the ledger, alert even though the run failed — a block of
        # any kind must not pass silently.
        try:
            sched = read_schedule(sched_path, load_holidays())
            _t, _rows = read_ledger(led_path)
            pend = due_pending(sched, _rows, set(), today)
            if pend:
                title = ('STRC auto-add: declared row(s) missing: %s'
                         % ', '.join(pend))
                body = ('The tool failed (%s) and the schedule declares '
                        'these record dates on or before %s that the ledger '
                        'lacks: %s. A human needs to reconcile the declared '
                        'schedule, the mirror and the ledger.'
                        % (e, today, ', '.join(pend)))
                _c, note = open_github_issue(title, body)
                print('strc_autoadd: alert %s' % note, file=sys.stderr)
        except Exception:
            pass
        return 1


if __name__ == '__main__':
    sys.exit(main())
