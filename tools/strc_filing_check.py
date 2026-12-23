#!/usr/bin/env python3
"""STRC filing-check verifier (stage 1, Dec 2026).

Verifies the site's STRC dividend schedule against Strategy's own SEC
filing (the 8-K that declares the month's daily rates) and reports any
mismatch as a deduplicated GitHub issue. Stage 1 writes nothing: it
reads two CSVs, fetches EDGAR, prints the comparison, and calls the
GitHub issues API only on a problem. No git commands, no file writes.

Source: Strategy Inc (CIK 1050446). The December 2026 rates are in the
8-K filed Nov 16, 2026 (accession 0001193125-26-462151), Item 8.01
"Cash Dividend Declaration" in the 8-K body (not an exhibit). The STRC
table is Record Date | Payment Date | Cash Dividend Per Share, 31 rows
split into two side-by-side columns (Dec 1-15 left, Dec 16-31 right),
with a total line ("Total Attributable to December 2026 Record Dates",
$1.00). The same 8-K also declares quarterly dividends on STRF, STRE,
STRK and STRD in a separate table — the parser reads ONLY the STRC
daily table (the quarterly table has neither Record Date nor Payment
Date headers), and this tool compares STRC only.

January 2027 changed the format (8-K filed Dec 15, 2026,
mstr-20261215.htm): one Record Date | Payment Date pair with four
per-series Cash Dividend Per Share columns side by side (the "Cash
Dividend Per Share" header sits in its own row above the series
tickers), split across two tables (Jan 1-25, then Jan 26-31 plus the
total line). The parser reads ONLY the STRC column of that layout and
merges rows across both tables; the other series' columns are never
read, compared, or reported. The December layout still parses.

Finder: pull the submissions feed, walk recent 8-Ks (last 60 days by
default) newest-first, take the first one containing a "Cash Dividend
Declaration" table for the target month. No 8-K with the table is a
loud failure, not a silent pass. The 60-day lookback (not 30) is
deliberate: the declaration 8-K is filed about two weeks before its
month, so it is up to ~45 days old by month-end and a 30-day window
would age it out mid-month (the Nov 16 filing is 31 days old on Dec 17).

Compares, for the target month:
  - EDGAR vs assets/data/strc_declared_schedule.csv (full month, every
    record date, both directions).
  - EDGAR vs assets/data/strc_dividends_applied.csv (only dates the
    mirror covers; a date EDGAR declares but the mirror doesn't hold
    yet is NOT a mismatch — the mirror lags the filing).
  - Monthly total: the schedule's rates for the month must sum to the
    8-K's own stated total (read from its total line, not hardcoded).
Compare (record date, pay date, amount) only — ex-date is out of scope
(the site uses record date as ex-date; the 8-K states the DTC/Nasdaq
rule in prose).

Vendor cross-check (advisory only): Yahoo's STRC dividend feed, using
the bundle logic from strc_autoadd (one Yahoo event covers every
record date sharing a pay date — the Dec 4 event of $0.10 covers Dec
4+5+6 = 0.03+0.03+0.04). Each Yahoo event amount is compared in integer
cents against the sum of EDGAR rates over the record dates it covers;
>= 2x or <= half is flagged. EDGAR is authoritative: a Yahoo
disagreement is reported in the issue body and never overrides EDGAR,
and a Yahoo failure never blocks the EDGAR comparison.

Exit codes: 0 match; 1 mismatch (EDGAR vs schedule/mirror, or the
monthly total); 2 EDGAR unreachable after retries; 3 declaration table
not found. Issues (deduplicated by title, label 'strc-verifier',
assigned to Schadhaxx):
  - "STRC filing check: EDGAR vs mirror mismatch"
  - "STRC filing check: EDGAR unreachable"
  - "STRC filing check: declaration table not found"
The workflow runs this daily at 13:00 UTC (8:00 AM ET) via
.github/workflows/strc-filing-check.yml, plus workflow_dispatch (the
cron-job.org trigger). EDGAR fair access: max 10 req/sec, declared
User-Agent naming the operator (cardshop@mail.grokbot.com).

Usage: python3 tools/strc_filing_check.py [--repo .] [--year YYYY]
       [--month M] [--lookback-days N] [--yahoo-file PATH] [--no-yahoo]
       [--filing-file PATH]
--year/--month default to the current UTC month. --filing-file reads an
8-K from disk instead of fetching EDGAR (offline verification and
tests); --yahoo-file reads a Yahoo chart JSON the same way. --no-yahoo
skips the vendor cross-check.
"""
import argparse
import datetime as dt
import gzip
import html as html_lib
import html.parser
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

try:
    import strc_autoadd
except ImportError:  # imported as a module from the tests
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import strc_autoadd

from strc_autoadd import (
    _cents, coverage_sum, fetch_yahoo_dividends, load_holidays,
    open_github_issue, parse_yahoo_dividends, read_csv, read_schedule,
)

CIK = '1050446'
SUBMISSIONS_URL = 'https://data.sec.gov/submissions/CIK0001050446.json'
EDGAR_UA = 'PaperStreet paperstreetbtc.com cardshop@mail.grokbot.com'
EDGAR_WORKER_URL = os.environ.get(
    'EDGAR_WORKER_URL',
    'https://paperstreet-quotes.schadha08.workers.dev/edgar')
_EDGAR_ARCHIVE_RE = re.compile(
    r'^https://www\.sec\.gov/Archives/edgar/data/1050446/'
    r'\d{10,20}/[A-Za-z0-9][A-Za-z0-9._-]*\.(?:htm|html|txt)$',
    re.IGNORECASE)
_EDGAR_MIN_INTERVAL = 0.15
_last_edgar_at = 0.0
ISSUE_LABELS = ['strc-verifier']
ISSUE_ASSIGNEES = ['Schadhaxx']
TITLE_MISMATCH = 'STRC filing check: EDGAR vs mirror mismatch'
TITLE_UNREACHABLE = 'STRC filing check: EDGAR unreachable'
TITLE_NOT_FOUND = 'STRC filing check: declaration table not found'
MONTHS = {name: i + 1 for i, name in enumerate(
    ['January', 'February', 'March', 'April', 'May', 'June', 'July',
     'August', 'September', 'October', 'November', 'December'])}


class FilingCheckError(Exception):
    """Base class for the verifier's own failures."""


class EdgarUnreachable(FilingCheckError):
    """EDGAR could not be reached (after retries)."""


class TableNotFound(FilingCheckError):
    """No 8-K in the window contains the target month's table."""


# ---------------------------------------------------------------- EDGAR

def _edgar_allowlisted(url):
    return url == SUBMISSIONS_URL or bool(_EDGAR_ARCHIVE_RE.match(url or ''))


def _pace_edgar():
    global _last_edgar_at
    wait = _EDGAR_MIN_INTERVAL - (time.monotonic() - _last_edgar_at)
    if _last_edgar_at and wait > 0:
        time.sleep(wait)
    _last_edgar_at = time.monotonic()


def _fetch_once(url, timeout, open_fn):
    req = urllib.request.Request(url, headers={
        'User-Agent': EDGAR_UA, 'Accept-Encoding': 'gzip'})
    with open_fn(req, timeout=timeout) as resp:
        raw = resp.read()
        try:
            encoding = resp.headers.get('Content-Encoding', '')
        except AttributeError:
            encoding = ''
        if ((encoding or '').strip().lower() == 'gzip'
                or raw[:2] == b'\x1f\x8b'):
            try:
                raw = gzip.decompress(raw)
            except (OSError, EOFError) as e:
                raise EdgarUnreachable(
                    'EDGAR %s -> bad gzip body: %s' % (url, e))
        return raw


def _fetch_via_worker(url, timeout, open_fn):
    worker_url = EDGAR_WORKER_URL + '?u=' + urllib.parse.quote(url, safe='')
    return _fetch_once(worker_url, timeout, open_fn)


def _fetch(url, timeout=30, tries=3, opener=None):
    # https://www.sec.gov/os/accessing-edgar-data
    open_fn = opener or urllib.request.urlopen
    last = None
    worker_error = None
    worker_tried = False
    for i in range(tries):
        try:
            _pace_edgar()
            return _fetch_once(url, timeout, open_fn)
        except urllib.error.HTTPError as e:
            last = e
            if e.code == 403 and _edgar_allowlisted(url) and not worker_tried:
                worker_tried = True
                try:
                    return _fetch_via_worker(url, timeout, open_fn)
                except Exception as we:
                    worker_error = we
            if e.code in (403, 429, 500, 502, 503, 504) and i < tries - 1:
                time.sleep(2 ** i)
                continue
            break
        except EdgarUnreachable:
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = e
            if i < tries - 1:
                time.sleep(2 ** i)
                continue
            break
    if _edgar_allowlisted(url) and not worker_tried:
        try:
            return _fetch_via_worker(url, timeout, open_fn)
        except Exception as we:
            worker_error = we
    detail = ('; worker fallback -> %s' % worker_error) if worker_error else ''
    if isinstance(last, urllib.error.HTTPError):
        raise EdgarUnreachable(
            'EDGAR %s -> HTTP %s%s' % (url, last.code, detail))
    raise EdgarUnreachable('EDGAR %s -> %s%s' % (url, last, detail))


# ---------------------------------------------------------------- parser

class _TableParser(html.parser.HTMLParser):
    """Collects every top-level <table> as a list of rows; each row is a
    list of cell texts (tags stripped, entities unescaped, whitespace
    collapsed). Nested tables do not break it (their text flows into
    the enclosing cell)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables = []
        self._stack = []
        self._row = None
        self._cell = None

    def handle_starttag(self, tag, attrs):
        if tag == 'table':
            self._stack.append([])
        elif tag == 'tr' and self._stack:
            self._row = []
            self._stack[-1].append(self._row)
        elif tag in ('td', 'th') and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self._cell is not None:
            self._row.append(' '.join(''.join(self._cell).split()))
            self._cell = None
        elif tag == 'tr':
            self._row = None
        elif tag == 'table' and self._stack:
            table = self._stack.pop()
            if not self._stack:
                self.tables.append(table)

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def _parse_date(text, year, target_month):
    """'December 1' or 'January 4, 2027' -> dt.date, or None. A date
    with no explicit year takes the target year, except a month earlier
    than the target month (Dec -> Jan) which rolls to the next year."""
    m = re.match(r'\s*([A-Za-z]+)\s+(\d{1,2})(?:,\s*(\d{4}))?\s*$', text)
    if not m:
        return None
    mon = MONTHS.get(m.group(1).capitalize())
    if not mon:
        return None
    if m.group(3):
        y = int(m.group(3))
    else:
        y = year + 1 if mon < target_month else year
    try:
        return dt.date(y, mon, int(m.group(2)))
    except ValueError:
        return None


def _parse_amount(text):
    """'$0.03' -> 3 (integer cents), or None when the cell holds no
    dollar amount."""
    m = re.search(r'\$?\s*([\d,]+(?:\.\d{1,4})?)', text or '')
    if not m:
        return None
    try:
        return _cents(float(m.group(1).replace(',', '')))
    except ValueError:
        return None


def parse_dividend_rate(html, year, month):
    """The STRC regular dividend rate per annum stated in the filing's
    rate announcement for (year, month), as a float percent (12.0 for
    January 2027), or None when the filing states no such rate. Reads
    only the STRC rate sentence."""
    text = ' '.join(html_lib.unescape(
        re.sub(r'<[^>]+>', ' ', html)).split())
    # EDGAR filings use curly quotes (&#8220;STRC&#8221;).
    text = text.replace('\u201c', '"').replace('\u201d', '"')
    month_name = [name for name, num in MONTHS.items() if num == month][0]
    m = re.search(
        r'STRC(?:"\)| Stock) for dividends with record dates from %s \d{1,2}, %d '
        r'through %s \d{1,2}, %d at ([\d]+(?:\.\d+)?)%%'
        % (month_name, year, month_name, year), text)
    if not m:
        return None
    return float(m.group(1))


def parse_declaration_table(html, year, month):
    """Parse the STRC daily declaration table for (year, month) from
    8-K HTML. Returns (rows, total_cents): rows is a sorted list of
    (record_date, pay_date, amount_cents); total_cents is the 8-K's own
    stated monthly total for STRC (None when the table has no total
    line). Raises TableNotFound when no table with the daily headers is
    found or it holds no rows in the target month.

    Two layouts are supported:
    - December 2026: Record Date | Payment Date | Cash Dividend Per
      Share, split into two side-by-side column groups in one table.
      The separate quarterly table is ignored — it has no Record Date
      or Payment Date header.
    - January 2027 on: one Record Date | Payment Date pair with one
      Cash Dividend Per Share column per series side by side, the
      "Cash Dividend Per Share" header in its own row above the series
      tickers, split across two tables. Only the STRC column is read;
      rows merge across tables (identical duplicates collapse, a
      conflicting duplicate is a loud FilingCheckError)."""
    parser = _TableParser()
    parser.feed(html)
    by_date = {}
    total = None

    def add(rec, pay, amt):
        if rec is None or pay is None or amt is None:
            return
        if rec.year != year or rec.month != month:
            return
        prev = by_date.get(rec)
        if prev is not None and prev != (pay, amt):
            raise FilingCheckError(
                'conflicting declaration rows for %s: (%s, %d) vs (%s, %d)'
                % (rec, prev[0], prev[1], pay, amt))
        by_date[rec] = (pay, amt)

    for table in parser.tables:
        legacy_hdr = None
        multi = None  # (header_row, record_idx, payment_idx, strc_idx)
        for i, row in enumerate(table):
            cells = [c.strip().lower() for c in row]
            has_rec = any('record date' in c for c in cells)
            has_pay = any('payment date' in c for c in cells)
            if not (has_rec and has_pay):
                continue
            if any('cash dividend per share' in c for c in cells):
                legacy_hdr = i
                break
            if 'strc' in cells and any(
                    'cash dividend per share' in c
                    for prev in table[max(0, i - 2):i]
                    for c in (cell.strip().lower() for cell in prev)):
                multi = (i,
                         next(j for j, c in enumerate(cells)
                              if 'record date' in c),
                         next(j for j, c in enumerate(cells)
                              if 'payment date' in c),
                         cells.index('strc'))
                break
        if multi is not None:
            hdr, rec_i, pay_i, amt_i = multi
            for row in table[hdr + 1:]:
                if row and row[0].strip().lower().startswith('total'):
                    # The real January total label is colspan="2" (Record
                    # + Payment) and _TableParser does not expand
                    # colspan, so the total row has fewer cells than the
                    # header row and STRC sits that many cells left of
                    # its header index.
                    idx = amt_i - max(0, len(table[hdr]) - len(row))
                    if 0 <= idx < len(row):
                        amt = _parse_amount(row[idx])
                        if amt is not None:
                            total = amt
                    continue
                if max(rec_i, pay_i, amt_i) >= len(row):
                    continue
                if not (row[rec_i].strip() and row[pay_i].strip()
                        and row[amt_i].strip()):
                    continue
                add(_parse_date(row[rec_i], year, month),
                    _parse_date(row[pay_i], year, month),
                    _parse_amount(row[amt_i]))
            continue
        if legacy_hdr is None:
            continue
        for row in table[legacy_hdr + 1:]:
            if row and row[0].strip().lower().startswith('total'):
                for cell in row[1:]:
                    amt = _parse_amount(cell)
                    if amt is not None:
                        total = amt
                        break
                continue
            groups = []
            if len(row) >= 3:
                groups.append(row[0:3])
            if len(row) >= 7:
                groups.append(row[4:7])
            for group in groups:
                if len(group) < 3 or not group[0].strip() \
                        or not group[1].strip() or not group[2].strip():
                    continue
                add(_parse_date(group[0], year, month),
                    _parse_date(group[1], year, month),
                    _parse_amount(group[2]))
    if by_date:
        rows = sorted((rec, pay, amt)
                      for rec, (pay, amt) in by_date.items())
        return rows, total
    raise TableNotFound(
        'no Cash Dividend Declaration table for %04d-%02d in this filing'
        % (year, month))


# ---------------------------------------------------------------- finder

def find_declaration_filing(year, month, lookback_days=60, opener=None,
                             today=None):
    """Newest 8-K in the last lookback_days containing the target
    month's declaration table. Returns (accession, filing_date, html,
    rows, total_cents). Raises EdgarUnreachable or TableNotFound."""
    today = today or dt.date.today()
    try:
        subs = json.loads(_fetch(SUBMISSIONS_URL, opener=opener))
    except ValueError as e:
        raise EdgarUnreachable(
            'EDGAR submissions feed is not valid JSON: %s' % e)
    recent = subs.get('filings', {}).get('recent', {})
    forms = recent.get('form', [])
    accs = recent.get('accessionNumber', [])
    dates = recent.get('filingDate', [])
    docs = recent.get('primaryDocument', [])
    cutoff = today - dt.timedelta(days=lookback_days)
    checked = []
    for form, acc, fdate, doc in zip(forms, accs, dates, docs):
        if form != '8-K':
            continue
        try:
            filed = dt.date.fromisoformat(fdate)
        except ValueError:
            continue
        if filed < cutoff:
            continue
        url = ('https://www.sec.gov/Archives/edgar/data/%s/%s/%s'
               % (CIK, acc.replace('-', ''), doc))
        html = _fetch(url, opener=opener).decode('utf-8', 'replace')
        checked.append(acc)
        try:
            rows, total = parse_declaration_table(html, year, month)
        except TableNotFound:
            continue
        return acc, fdate, html, rows, total
    raise TableNotFound(
        'no 8-K in the last %d days contains a Cash Dividend Declaration '
        'table for %04d-%02d (checked %s)'
        % (lookback_days, year, month, ', '.join(checked) or 'none'))


# ---------------------------------------------------------------- compare

def compare_schedule(edgar_rows, schedule, year, month):
    """Mismatches between EDGAR rows and the declared schedule for the
    target month, both directions. schedule is read_schedule's
    {date: (amount-string, pay-string)}. Returns a list of
    (date_iso, field, edgar_value, site_value)."""
    edgar = {rec: (pay, amt) for rec, pay, amt in edgar_rows}
    sched = {d: (pay, _cents(amt)) for d, (amt, pay) in schedule.items()
             if d.year == year and d.month == month}
    diffs = []
    for d in sorted(set(edgar) | set(sched)):
        if d not in sched:
            diffs.append((d.isoformat(), 'record date',
                          'in filing (%s, $%.2f)'
                          % (edgar[d][0], edgar[d][1] / 100.0),
                          'missing from schedule'))
        elif d not in edgar:
            diffs.append((d.isoformat(), 'record date',
                          'missing from filing',
                          'in schedule (%s, $%.2f)'
                          % (sched[d][0], sched[d][1] / 100.0)))
        else:
            ep, ea = edgar[d]
            sp, sa = sched[d]
            if ep.isoformat() != sp:
                diffs.append((d.isoformat(), 'pay date',
                              ep.isoformat(), sp))
            if ea != sa:
                diffs.append((d.isoformat(), 'amount',
                              '$%.2f' % (ea / 100.0),
                              '$%.2f' % (sa / 100.0)))
    return diffs


def compare_mirror(edgar_rows, mirror, year, month):
    """Mismatches between EDGAR and the mirror, only for dates the
    mirror covers in the target month. mirror is read_csv's list of
    (record, ex, pay, amount) strings. A date EDGAR declares but the
    mirror doesn't hold yet is NOT a mismatch — the mirror lags the
    filing. Returns a list of (date_iso, field, edgar_value, site_value)."""
    edgar = {rec: (pay, amt) for rec, pay, amt in edgar_rows}
    diffs = []
    for rec, _ex, pay, amt in mirror:
        if not rec.startswith('%04d-%02d-' % (year, month)):
            continue
        d = dt.date.fromisoformat(rec)
        if d not in edgar:
            diffs.append((rec, 'record date', 'missing from filing',
                          'in mirror (%s, $%s)' % (pay, amt)))
            continue
        ep, ea = edgar[d]
        if ep.isoformat() != pay:
            diffs.append((rec, 'pay date', ep.isoformat(), pay))
        if ea != _cents(amt):
            diffs.append((rec, 'amount', '$%.2f' % (ea / 100.0),
                          '$%s' % amt))
    return diffs


def vendor_cross_check(edgar_rows, yahoo_events, holidays):
    """Yahoo events whose amount disagrees with the EDGAR rates over
    the record dates they cover, using strc_autoadd's bundle logic.
    yahoo_events is {date: amount}; returns a list of
    (event_iso, yahoo_cents, edgar_sum_cents, end_iso). Flagged when
    the Yahoo amount is >= 2x or <= half the EDGAR sum — exactly 2x
    and exactly half both flag, matching the auto-add jump guard."""
    edgar_sched = {rec: ('%.2f' % (amt / 100.0), pay.isoformat())
                   for rec, pay, amt in edgar_rows}
    flagged = []
    for ev in sorted(yahoo_events):
        total, end = coverage_sum(edgar_sched, ev, holidays)
        if total is None:
            continue  # a covered date is missing from EDGAR; cannot verify
        y = _cents(yahoo_events[ev])
        if y >= 2 * total or 2 * y <= total:
            flagged.append((ev.isoformat(), y, total, end.isoformat()))
    return flagged


# ---------------------------------------------------------------- issues

def _run_link():
    server = os.environ.get('GITHUB_SERVER_URL', 'https://github.com')
    repo = os.environ.get('GITHUB_REPOSITORY', '')
    run_id = os.environ.get('GITHUB_RUN_ID', '')
    if repo and run_id:
        return '%s/%s/actions/runs/%s' % (server, repo, run_id)
    return 'local run (no Actions run link)'


def _mismatch_body(accession, filed, year, month, sched_diffs, mirror_diffs,
                   edgar_total, sched_total, yahoo_flagged, yahoo_note):
    lines = ['STRC filing check failed: EDGAR vs site mismatch.',
             '',
             'Filing: Strategy Inc 8-K, accession %s, filed %s.'
             % (accession, filed),
             'Target month: %04d-%02d.' % (year, month),
             'Run: %s' % _run_link(),
             '']
    if sched_diffs:
        lines.append('EDGAR vs declared schedule '
                     '(assets/data/strc_declared_schedule.csv):')
        for d, field, ev, sv in sched_diffs:
            lines.append('- %s: %s — EDGAR %s, schedule %s'
                         % (d, field, ev, sv))
        lines.append('')
    if mirror_diffs:
        lines.append('EDGAR vs mirror '
                     '(assets/data/strc_dividends_applied.csv):')
        for d, field, ev, sv in mirror_diffs:
            lines.append('- %s: %s — EDGAR %s, mirror %s'
                         % (d, field, ev, sv))
        lines.append('')
    if edgar_total is not None and sched_total is not None:
        lines.append('Monthly total: EDGAR $%.2f, schedule $%.2f — %s.'
                     % (edgar_total / 100.0, sched_total / 100.0,
                        'match' if edgar_total == sched_total else 'MISMATCH'))
        lines.append('')
    if yahoo_flagged:
        lines.append('Vendor cross-check (Yahoo, advisory only — EDGAR is '
                     'authoritative):')
        for ev, y, total, end in yahoo_flagged:
            lines.append('- Yahoo %s $%.2f vs EDGAR sum $%.2f for %s-%s — '
                         'flagged (>= 2x or <= half)'
                         % (ev, y / 100.0, total / 100.0, ev, end))
        lines.append('')
    elif yahoo_note:
        lines.append('Vendor cross-check (Yahoo, advisory only): %s'
                     % yahoo_note)
        lines.append('')
    return '\n'.join(lines)


# ---------------------------------------------------------------- main

def main(argv=None):
    ap = argparse.ArgumentParser(
        description='Verify the site STRC schedule against Strategy\'s '
                    'SEC filing (EDGAR). Stage 1 writes nothing.')
    ap.add_argument('--repo', default='.')
    ap.add_argument('--year', type=int, default=None)
    ap.add_argument('--month', type=int, default=None)
    ap.add_argument('--lookback-days', type=int, default=60)
    ap.add_argument('--yahoo-file', default=None)
    ap.add_argument('--no-yahoo', action='store_true')
    ap.add_argument('--filing-file', default=None)
    a = ap.parse_args(argv)
    now = dt.datetime.now(dt.timezone.utc)
    year = a.year or now.year
    month = a.month or now.month
    target = '%04d-%02d' % (year, month)
    sched_path = os.path.join(a.repo, 'assets/data/strc_declared_schedule.csv')
    mirror_path = os.path.join(a.repo, 'assets/data/strc_dividends_applied.csv')
    holidays = load_holidays()

    # --- EDGAR: find the filing and parse its declaration table.
    if a.filing_file:
        html = open(a.filing_file, encoding='utf-8', errors='replace').read()
        accession = os.path.basename(a.filing_file)
        filed = 'fixture'
        try:
            rows, edgar_total = parse_declaration_table(html, year, month)
        except TableNotFound as e:
            print('STRC filing check: declaration table not found: %s' % e,
                  file=sys.stderr)
            created, note = open_github_issue(
                TITLE_NOT_FOUND,
                'STRC filing check failed: declaration table not found.\n\n'
                'Target month: %s.\nRun: %s\n\n%s'
                % (target, _run_link(), e),
                labels=ISSUE_LABELS, assignees=ISSUE_ASSIGNEES)
            print('alert: %s' % note, file=sys.stderr)
            return 3
    else:
        try:
            accession, filed, html, rows, edgar_total = \
                find_declaration_filing(year, month, a.lookback_days)
        except EdgarUnreachable as e:
            print('STRC filing check: EDGAR unreachable: %s' % e,
                  file=sys.stderr)
            created, note = open_github_issue(
                TITLE_UNREACHABLE,
                'STRC filing check failed: EDGAR unreachable.\n\n'
                'Target month: %s.\nRun: %s\n\n%s\n\nThe check will '
                'retry on the next scheduled run. No mismatch was '
                'determined.' % (target, _run_link(), e),
                labels=ISSUE_LABELS, assignees=ISSUE_ASSIGNEES)
            print('alert: %s' % note, file=sys.stderr)
            return 2
        except TableNotFound as e:
            print('STRC filing check: declaration table not found: %s' % e,
                  file=sys.stderr)
            created, note = open_github_issue(
                TITLE_NOT_FOUND,
                'STRC filing check failed: declaration table not found.\n\n'
                'Target month: %s.\nRun: %s\n\n%s\n\nThe filing may not '
                'have landed yet, or the format may have drifted.'
                % (target, _run_link(), e),
                labels=ISSUE_LABELS, assignees=ISSUE_ASSIGNEES)
            print('alert: %s' % note, file=sys.stderr)
            return 3

    print('STRC filing check: %s declares %d daily records for %s '
          '(total $%s)' % (accession, len(rows), target,
                           ('%.2f' % (edgar_total / 100.0))
                           if edgar_total is not None else 'not stated'))
    rate = parse_dividend_rate(html, year, month)
    if rate is not None:
        print('STRC filing check: STRC regular dividend rate for %s '
              'is %.2f%% per annum' % (target, rate))

    # --- Schedule: load and validate its monthly total against EDGAR.
    declared = {target: edgar_total} if edgar_total is not None else {}
    try:
        schedule = read_schedule(sched_path, holidays, declared)
    except ValueError as e:
        if 'rates sum to' in str(e):
            # the schedule's monthly total disagrees with the 8-K's own
            # stated total — that is a mismatch, not a loader error
            print('STRC filing check: MISMATCH — %s' % e, file=sys.stderr)
            created, note = open_github_issue(
                TITLE_MISMATCH,
                _mismatch_body(accession, filed, year, month,
                               [(target + '-01', 'monthly total',
                                 '$%.2f' % (edgar_total / 100.0),
                                 str(e))], [], edgar_total, None, [], None),
                labels=ISSUE_LABELS, assignees=ISSUE_ASSIGNEES)
            print('alert: %s' % note, file=sys.stderr)
            return 1
        raise
    sched_total = sum(_cents(amt) for d, (amt, _p) in schedule.items()
                      if d.year == year and d.month == month)

    # --- Mirror (read-only).
    mirror = read_csv(mirror_path)

    # --- Compare.
    sched_diffs = compare_schedule(rows, schedule, year, month)
    mirror_diffs = compare_mirror(rows, mirror, year, month)

    # --- Vendor cross-check (advisory only; never blocks the EDGAR verdict).
    yahoo_flagged = []
    yahoo_note = None
    if a.no_yahoo:
        yahoo_note = 'skipped (--no-yahoo).'
    elif a.yahoo_file:
        yahoo_flagged = vendor_cross_check(
            rows, parse_yahoo_dividends(json.load(open(a.yahoo_file))),
            holidays)
        if not yahoo_flagged:
            yahoo_note = 'Yahoo agrees with EDGAR for all events checked.'
    else:
        events, err = fetch_yahoo_dividends()
        if err:
            yahoo_note = 'Yahoo cross-check skipped: %s' % err
            print('STRC filing check: %s' % yahoo_note, file=sys.stderr)
        else:
            yahoo_flagged = vendor_cross_check(rows, events, holidays)
            if not yahoo_flagged:
                yahoo_note = ('Yahoo agrees with EDGAR for all events '
                              'checked.')

    if sched_diffs or mirror_diffs:
        print('STRC filing check: MISMATCH — %d schedule difference(s), '
              '%d mirror difference(s)' % (len(sched_diffs),
                                           len(mirror_diffs)), file=sys.stderr)
        for d, field, ev, sv in sched_diffs + mirror_diffs:
            print('  %s: %s — EDGAR %s, site %s' % (d, field, ev, sv),
                  file=sys.stderr)
        created, note = open_github_issue(
            TITLE_MISMATCH,
            _mismatch_body(accession, filed, year, month, sched_diffs,
                           mirror_diffs, edgar_total, sched_total,
                           yahoo_flagged, yahoo_note),
            labels=ISSUE_LABELS, assignees=ISSUE_ASSIGNEES)
        print('alert: %s' % note, file=sys.stderr)
        return 1

    print('STRC filing check: MATCH — EDGAR agrees with the schedule '
          '(%d records) and the mirror for %s; monthly total $%.2f'
          % (len(rows), target, sched_total / 100.0))
    if yahoo_flagged:
        print('STRC filing check: warning — Yahoo disagrees with EDGAR '
              '(advisory only):', file=sys.stderr)
        for ev, y, total, end in yahoo_flagged:
            print('  Yahoo %s $%.2f vs EDGAR sum $%.2f for %s-%s'
                  % (ev, y / 100.0, total / 100.0, ev, end), file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
