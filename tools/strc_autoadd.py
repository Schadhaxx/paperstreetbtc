#!/usr/bin/env python3
"""Append newly declared daily STRC records to the site's dividend lists.

Source of truth: PaperStreet Portfolio's strc_dividends_applied.csv, mirrored
in this repo at assets/data/strc_dividends_applied.csv (columns:
record,ex,pay,amount — one row per applied record). When Portfolio applies a
new record the mirror gains a row; this tool appends every mirror row that
is missing from the lists below, so the site picks up each newly declared
daily record automatically (e.g. from the daily recap job in
.github/workflows/prices.yml).

Updater design (Dec 2026, Sunil's call, Grok Bot's second reply):
PREFERRED was for the job to copy the rows Portfolio has actually applied
— publish Portfolio's strc_dividends_applied.csv somewhere the workflow
can read and append its rows as they are. Checked Dec 3: NOT feasible
without a new write path or new secrets. Evidence: the data branch holds
only the 12 pipeline JSONs (no Portfolio file); main holds no dividend or
Portfolio file anywhere in the tree; Schadhaxx's GitHub holds only the
paperstreetbtc repo; the repo's only copy of the CSV is the mirror added
by this branch, transcribed from the ledger itself. Portfolio is a Grok
bot with no GitHub write access — publishing would need a new secret (a
token/key for Portfolio) or a new relay write path (someone committing its
file for it). So the FALLBACK below is what is built. (Portfolio's weekday
4:23 PM sleeve-vs-books check is the backstop for any drift.)
FALLBACK — latest-row rate, Yahoo only as the "declared through" date.
The tool extends the mirror's latest row's rate — the amount Portfolio
last applied — for one record per calendar day after the mirror's
latest record, up to the latest date Yahoo's STRC dividend feed
declares (its events.dividends). A mid-month rate change is seeded by
hand in the mirror (Dec 3 at 0.04 after Dec 1-2 at 0.03); from there
the tool extends the new rate on its own. (The old design required the
whole month flat; a month with two rates had no determinable rate, so
the extension died for the rest of that month — that is the bug fixed
Dec 4.) Yahoo's amounts are NEVER copied and a row is never invented
past what Yahoo declares: Yahoo only says how far the declarations
run. Pay for each new record is the next NYSE session after the ex
date (weekday, not a NYSE holiday — the holiday set is reused from
tools/stock_weekly.py). Guards, both fail-safe (warn, append nothing
new):
  - new-month guard: the rate is only extended within the latest row's
    month. On the first declared day of a new month the extension stops
    at the month-end with a warning instead of carrying the old rate
    forward, so a rate change can't slip in unnoticed — someone adds
    the new month's first row from Portfolio's books, then the job
    takes over again from there.
  - amount jump: if Yahoo's amounts in the window jump far off the
    latest rate (under half or over twice it), the Yahoo extension is
    skipped — the rate may have changed or the feed may be wrong, and a
    human must look first. (Yahoo's November feed is the reason its
    amounts are never copied: its events split the $1.00 monthly total
    across trading days in its own allocation — 0.03/0.04/0.06/0.10,
    Fridays 0.10 — instead of Portfolio's 0.0333333333/day, so copying
    its amounts would break the unit match with Portfolio's books. Its
    December daily events match 0.03; the feed is inconsistent, not a
    source.)
The mirror itself is still hand-updated by Portfolio. The Yahoo extension
is opt-in (--fetch-yahoo, what the workflow passes); without it the tool
is mirror-only, exactly as before, and fully testable offline. New Yahoo
rows are written to the mirror CSV as well as the three lists, so the CSV
stays the record of what was applied. A MIRROR STALE warning (stderr)
means the mirror itself lags today by 2+ days; it never changes the exit
code.

Lists updated — all must stay identical (tools/datatest.py DIV-NOV checks
compare.js and recap/2026-10 against ledger.js):
  assets/js/ledger.js          [record, ex, pay, $], one record per line
  assets/js/compare.js         [ex, pay, $] on the single strc line
  recap/2026-*/index.html      [ex, pay, $] inline list, every live page
  carrying one (a frozen month page keeps its as-of list — a historical
  snapshot — and is left alone; a new month page clones the previous
  month's page, so it joins the live chain automatically)

Fail-safe: on ANY problem the tool prints a warning, changes nothing, and
exits 1 — the workflow wraps it with continue-on-error, so a bad mirror or
a transient failure never blocks the recap or the prices. Rules:
  - the three lists must agree with each other before appending; if they
    have drifted, refuse (a human reconciles them first)
  - new rows must be strictly after the last record already in the lists
    (record-date order; no backfill, no duplicates, no reordering)
  - record < pay and ex < pay, amount in (0, 1]
  - writes are all-or-nothing: everything is validated first, then each
    file is rewritten via a .tmp file + os.replace

usage: python3 tools/strc_autoadd.py [--repo .] [--csv assets/data/strc_dividends_applied.csv] [--dry-run] [--fetch-yahoo] [--yahoo-file PATH]
  exit 0: lists already complete, or new rows appended
  exit 1: nothing written (see the warning)
  exit 2 (dry-run only): rows are pending — the lists lag the mirror
  A MIRROR STALE warning (stderr) means the mirror itself lags today by
  2+ days; it never changes the exit code.
  --fetch-yahoo extends the mirror from Yahoo's declared-through date
  (see above); --yahoo-file PATH reads Yahoo chart JSON from a file
  instead of the network, for tests.
"""
import argparse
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


def _parse_date(s, where):
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        raise ValueError('%s: bad date %r' % (where, s))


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


def latest_rate(rows):
    """(month 'YYYY-MM', amount-string) of the mirror's latest row, or None.

    The updater extends the latest row's rate: the amount Portfolio last
    applied. A mid-month rate change is seeded by hand in the mirror and
    the tool extends the new rate from there — requiring the whole month
    flat (the old design) left no determinable rate once a month held
    two rates, and the extension died for the rest of that month. None
    when there are no rows.
    """
    if not rows:
        return None
    latest = max(rows, key=lambda r: r[0])
    return latest[0][:7], latest[3]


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


def derive_yahoo_rows(mirror_rows, events, holidays):
    """New STRC records from Yahoo's declared-through date. Pure function.

    Yahoo is used ONLY as the "declared through" date — it never invents
    a row and its amounts are never copied. Each new record extends the
    mirror's latest row's rate for one calendar day after the mirror's
    latest record, up to the declared-through date; pay is the next NYSE
    session after the ex date.
    Returns (new_rows, warnings): new_rows are 4-tuples
    (record, ex, pay, amount-string); warnings are strings to print.
    An amount jump (any Yahoo event in the window under half or over
    twice the latest rate) skips the extension entirely — the rate may
    have changed or the feed may be wrong, and a human must look first.
    """
    if not mirror_rows:
        return [], ['no mirror rows; cannot determine the rate']
    month, amt_str = latest_rate(mirror_rows)
    amt = float(amt_str)
    latest = max(dt.date.fromisoformat(r[0]) for r in mirror_rows)
    if not events:
        return [], ['no Yahoo dividend events found; skipping the Yahoo extension']
    declared = max(events)
    if declared <= latest:
        return [], []
    for d in sorted(events):
        if latest < d <= declared:
            a = events[d]
            if a < amt / 2 or a > amt * 2:
                return [], ['Yahoo STRC amount $%s on %s is far off the latest '
                            'rate $%s; skipping the Yahoo extension — the rate '
                            'may have changed or the feed may be wrong'
                            % (a, d, amt_str)]
    import calendar as _cal
    last_day = dt.date(int(month[:4]), int(month[5:7]),
                       _cal.monthrange(int(month[:4]), int(month[5:7]))[1])
    warnings = []
    through = min(declared, last_day)
    if declared > last_day:
        warnings.append('Yahoo declares through %s, past the %s month-end; '
                        'only %s is extended — the new month needs a human '
                        'to set its rate' % (declared, month, month))
    rows = []
    d = latest + dt.timedelta(days=1)
    while d <= through:
        pay = next_session(d, holidays)
        rows.append((d.isoformat(), d.isoformat(), pay.isoformat(), amt_str))
        d += dt.timedelta(days=1)
    return rows, warnings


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
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--fetch-yahoo', action='store_true',
                    help='extend the mirror from Yahoo declared-through (workflow)')
    ap.add_argument('--yahoo-file',
                    help='read Yahoo chart JSON from a file instead of the network (tests)')
    a = ap.parse_args(argv)
    repo = a.repo
    csv_path = os.path.join(repo, a.csv)
    try:
        mirror = read_csv(csv_path)
        lag = mirror_lag_days(mirror)
        if lag > 1:
            # Lag signal, not a failure: the mirror itself is behind
            # Portfolio, so the site will fall behind until a human (or the
            # Yahoo extension below) adds the row. The exit code is
            # unchanged; the step still appends whatever the mirror has,
            # and the workflow still commits the lists.
            print('strc_autoadd: WARNING MIRROR STALE — latest record %s '
                  'is %d day(s) old; Portfolio has not published a newer '
                  'record, so the site will fall behind until the mirror '
                  'gains a row' % (max(r[0] for r in mirror), lag),
                  file=sys.stderr)
        check_rows(mirror, 'mirror')
        yahoo_rows = []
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
                print('strc_autoadd: WARNING Yahoo extension skipped (%s); '
                      'mirror-only' % fetch_err, file=sys.stderr)
            else:
                yahoo_rows, warns = derive_yahoo_rows(mirror, events, load_holidays())
                for w in warns:
                    print('strc_autoadd: WARNING %s' % w, file=sys.stderr)
                if yahoo_rows:
                    check_rows(mirror + yahoo_rows, 'mirror+Yahoo')
                    mirror = mirror + yahoo_rows
        led_path = os.path.join(repo, 'assets/js/ledger.js')
        led_text, led_rows = read_ledger(led_path)
        check_rows(led_rows, 'ledger.js')
        cmp_path = os.path.join(repo, 'assets/js/compare.js')
        cmp_text, cmp_rows = read_list3(cmp_path)
        led3 = [(e, p, a) for _, e, p, a in led_rows]
        if [(e, p, float(x)) for e, p, x in cmp_rows] != \
           [(e, p, float(x)) for e, p, x in led3]:
            raise ValueError('compare.js strc list != ledger.js strc list; '
                             'reconcile by hand first')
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
        have = {r: (e, p, a) for r, e, p, a in led_rows}
        for r in mirror:
            if r[0] in have and have[r[0]] != (r[1], r[2], r[3]):
                raise ValueError(
                    'mirror row %s disagrees with ledger.js (%s vs %s); '
                    'reconcile by hand first' % (r[0], r[1:], have[r[0]]))
        missing = [r for r in mirror if r[0] not in have]
        last = led_rows[-1][0]
        for r in missing:
            if r[0] <= last:
                raise ValueError('mirror row %s is not after the last ledger '
                                 'record %s; no backfill' % (r[0], last))
        # Yahoo rows the ledger already has (hand-added): they still belong
        # in the mirror CSV, unless they disagree with the ledger.
        csv_new = []
        for r in yahoo_rows:
            if r[0] in have and have[r[0]] != (r[1], r[2], r[3]):
                raise ValueError(
                    'Yahoo row %s disagrees with ledger.js (%s vs %s); '
                    'reconcile by hand first' % (r[0], r[1:], have[r[0]]))
            if r[0] not in have:
                csv_new.append(r)
        if not missing and not csv_new:
            print('strc_autoadd: up to date (%d records)' % len(led_rows))
            return 0
        if a.dry_run:
            print('strc_autoadd: would append %d record(s)%s: %s'
                  % (len(missing),
                     ' (%d from Yahoo)' % len(csv_new) if csv_new else '',
                     ', '.join(r[0] for r in missing)))
            return 2
        writes = []
        if missing:
            writes += [(led_path, append_ledger(led_text, missing)),
                       (cmp_path, append_list3(cmp_text, missing))]
            writes += [(p, append_list3(t, missing)) for p, t in recap]
        if csv_new:
            csv_text = open(csv_path).read()
            if not csv_text.endswith('\n'):
                csv_text += '\n'
            writes.append((csv_path,
                           csv_text + ''.join('%s,%s,%s,%s\n' % r
                                              for r in csv_new)))
        write_all_or_nothing(writes)
        print('strc_autoadd: appended %d record(s)%s: %s'
              % (len(missing),
                 ' (%d from Yahoo)' % len(csv_new) if csv_new else '',
                 ', '.join(r[0] for r in missing)))
        return 0
    except Exception as e:  # fail-safe: warn, change nothing
        print('strc_autoadd: WARNING skipped (%s); lists unchanged' % e,
              file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
