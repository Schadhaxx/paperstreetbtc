#!/usr/bin/env python3
"""STRC filing-check verifier tests (stage 1, Dec 2026).

Offline fixtures only — no network. The December fixture is the real
STRC declaration section from Strategy's 8-K filed Nov 16, 2026
(accession 0001193125-26-462151): the daily table, the quarterly table
(STRF/STRE/STRK/STRD) and the DTC/Nasdaq paragraph. The January
fixture reproduces the structure of the 8-K filed Dec 15, 2026
(mstr-20261215.htm) — one Record/Payment pair, four per-series amount
columns, split across two tables — with the real STRC amounts/pay
dates and placeholder amounts in the other columns, proving only the
STRC column is read. The synthetic legacy-layout January fixture in
section (3) keeps the December layout covered.

Usage: python3 tests/test_strc_filing_check.py [--repo .]
"""
import argparse
import datetime as dt
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import strc_autoadd
import strc_filing_check as sfc

DEC_FIXTURE = os.path.join(ROOT, 'tests/fixtures/strc-dec-8k-2026-11-16.htm')
JAN_FIXTURE = os.path.join(ROOT, 'tests/fixtures/strc-jan-8k-2026-12-15.htm')
JAN_REAL = os.path.join(
    ROOT, 'tests/fixtures/strc-jan-8k-2026-12-15-real.htm')
DEC_REAL = os.path.join(
    ROOT, 'tests/fixtures/strc-dec-8k-2026-11-16-real.htm')
TOOL = os.path.join(ROOT, 'tools/strc_filing_check.py')
WORKFLOW = os.path.join(ROOT, '.github/workflows/strc-filing-check.yml')
D = dt.date


def _yahoo_fixture(amounts):
    """amounts: {date: amount} -> chart v8 payload dict."""
    divs = {}
    for d, a in amounts.items():
        ts = int(dt.datetime(d.year, d.month, d.day, 15, 0,
                             tzinfo=dt.timezone.utc).timestamp())
        divs[str(ts)] = {'amount': a, 'date': ts}
    return {'chart': {'result': [{'events': {'dividends': divs}}]}}


def _jan_html(rates, total_cents):
    """Minimal January 8-K-like HTML with a two-column daily table.
    rates: {day: amount_cents}; total_cents: the total-line amount (or
    None to omit the total row). Pay dates are the next NYSE session."""
    holidays = strc_autoadd.load_holidays()

    def fmt(d):
        if d.year == 2027 and d.month == 1:
            return d.strftime('%B ') + str(d.day)
        return d.strftime('%B ') + str(d.day) + ', %d' % d.year

    rows = []
    for i in range(16):
        left = None
        right = None
        if i < 15:
            rec = D(2027, 1, i + 1)
            left = (fmt(rec), fmt(strc_autoadd.next_session(rec, holidays)),
                    '$%.2f' % (rates[i + 1] / 100.0))
        if i < 16:
            rec = D(2027, 1, i + 16)
            right = (fmt(rec), fmt(strc_autoadd.next_session(rec, holidays)),
                     '$%.2f' % (rates[i + 16] / 100.0))
        cells = list(left or ('', '', ''))
        cells.append('')
        cells.extend(right or ('', '', ''))
        rows.append('<tr>' + ''.join('<td>%s</td>' % c for c in cells) + '</tr>')
    total_row = ''
    if total_cents is not None:
        total_row = ('<tr><td>Total Attributable to January 2027 Record '
                     'Dates</td><td>$%.2f</td></tr>' % (total_cents / 100.0))
    return ('<html><body><h1>Item 8.01 Other Events</h1>'
            '<p>Cash Dividend Declaration</p>'
            '<table><tr><th>Record Date</th><th>Payment Date</th>'
            '<th>Cash Dividend Per Share</th><th></th>'
            '<th>Record Date</th><th>Payment Date</th>'
            '<th>Cash Dividend Per Share</th></tr>'
            + ''.join(rows) + total_row + '</table></body></html>')


def _jan_schedule_csv(rates):
    """January schedule CSV text (record,rate,pay) for rates {day: cents}."""
    holidays = strc_autoadd.load_holidays()
    lines = ['record,rate,pay']
    for day in sorted(rates):
        rec = D(2027, 1, day)
        pay = strc_autoadd.next_session(rec, holidays)
        lines.append('%s,%.2f,%s' % (rec, rates[day] / 100.0, pay))
    return '\n'.join(lines) + '\n'


def _temp_repo():
    """Temp dir holding the two CSVs the tool reads."""
    tmp = tempfile.mkdtemp(prefix='strc-filing-check-')
    for f in ('assets/data/strc_declared_schedule.csv',
              'assets/data/strc_dividends_applied.csv'):
        dst = os.path.join(tmp, f)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(os.path.join(ROOT, f), dst)
    return tmp


def _run_tool(repo, *extra):
    return subprocess.run(
        [sys.executable, TOOL, '--repo', repo, '--year', '2026',
         '--month', '12', '--filing-file', DEC_FIXTURE] + list(extra),
        capture_output=True, text=True, timeout=120)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--repo', default=ROOT)
    a = ap.parse_args()
    repo = a.repo
    fails = []
    n = [0]

    def chk(name, ok, info=''):
        n[0] += 1
        print(('PASS ' if ok else 'FAIL ') + name
              + ((' — ' + str(info)) if info and not ok else ''))
        if not ok:
            fails.append(name)

    html = open(DEC_FIXTURE, encoding='utf-8', errors='replace').read()
    rows, total = sfc.parse_declaration_table(html, 2026, 12)
    schedule = strc_autoadd.read_schedule(
        os.path.join(repo, 'assets/data/strc_declared_schedule.csv'),
        strc_autoadd.load_holidays(), {'2026-12': total})
    mirror = strc_autoadd.read_csv(
        os.path.join(repo, 'assets/data/strc_dividends_applied.csv'))

    # (1) Real Dec 8-K fixture parses to exactly the 31 schedule rows.
    chk('Dec 8-K fixture parses to 31 rows, merging two side-by-side '
        'columns', len(rows) == 31, rows)
    chk('Dec 8-K rows sum to $1.00', sum(r[2] for r in rows) == 100,
        sum(r[2] for r in rows))
    chk('Dec 8-K total line reads $1.00', total == 100, total)
    chk('Dec 8-K rows match the declared schedule exactly',
        sfc.compare_schedule(rows, schedule, 2026, 12) == [],
        sfc.compare_schedule(rows, schedule, 2026, 12))
    chk('Dec 8-K last row rolls Dec 31 pay to Jan 4, 2027',
        rows[-1] == (D(2026, 12, 31), D(2027, 1, 4), 4), rows[-1])

    # (2) Mismatch detection, naming the exact date and both values.
    altered = {d: (amt, pay) for d, (amt, pay) in schedule.items()}
    altered[D(2026, 12, 9)] = ('0.03', altered[D(2026, 12, 9)][1])
    diffs = sfc.compare_schedule(rows, altered, 2026, 12)
    chk('altered rate (Dec 9 $0.03 vs $0.04) is a mismatch naming Dec 9 '
        'and both values',
        any(d == '2026-12-09' and f == 'amount' and e == '$0.04'
            and s == '$0.03' for d, f, e, s in diffs), diffs)
    altered_pay = {d: (amt, pay) for d, (amt, pay) in schedule.items()}
    altered_pay[D(2026, 12, 9)] = (
        altered_pay[D(2026, 12, 9)][0], '2026-12-11')
    diffs = sfc.compare_schedule(rows, altered_pay, 2026, 12)
    chk('altered pay date (Dec 9) is a mismatch naming Dec 9 and both '
        'pay dates',
        any(d == '2026-12-09' and f == 'pay date' and e == '2026-12-10'
            and s == '2026-12-11' for d, f, e, s in diffs), diffs)
    missing = {d: v for d, v in schedule.items() if d != D(2026, 12, 9)}
    diffs = sfc.compare_schedule(rows, missing, 2026, 12)
    chk('missing record date (Dec 9) is a mismatch naming Dec 9',
        any(d == '2026-12-09' and 'missing from schedule' in s
            for d, f, e, s in diffs), diffs)
    # end to end: an altered rate in the schedule CSV fails the tool
    # (rc 1) and names Dec 9 with both values; an unaltered run passes.
    try:
        tmp = _temp_repo()
        p = os.path.join(tmp, 'assets/data/strc_declared_schedule.csv')
        text = open(p).read()
        # Dec 9 $0.04 -> $0.03 and Dec 10 $0.03 -> $0.04, so the monthly
        # total stays $1.00 and the rate mismatch (not the total) fires.
        text = text.replace('2026-12-09,0.04,2026-12-10',
                            '2026-12-09,0.03,2026-12-10')
        text = text.replace('2026-12-10,0.03,2026-12-11',
                            '2026-12-10,0.04,2026-12-11')
        open(p, 'w').write(text)
        r = _run_tool(tmp, '--no-yahoo')
        chk('tool exits 1 on an altered Dec 9 rate and names Dec 9 with '
            'both values',
            r.returncode == 1 and '2026-12-09' in r.stderr
            and '$0.04' in r.stderr and '$0.03' in r.stderr,
            (r.returncode, (r.stdout + r.stderr)[:300]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    try:
        tmp = _temp_repo()
        r = _run_tool(tmp, '--no-yahoo')
        chk('no differences = no issue (tool exits 0 on the unaltered '
            'schedule)', r.returncode == 0, (r.returncode, r.stderr[:200]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # (3) Rate-change handling: a January fixture with a different $0.04
    # pattern parses cleanly; the total is the 8-K's own stated total.
    jan_rates = {d: (4 if d in (2, 5, 9, 12, 16, 20, 23, 27, 30) else 3)
                 for d in range(1, 32)}
    jan_rows, jan_total = sfc.parse_declaration_table(
        _jan_html(jan_rates, 102), 2027, 1)
    chk('January fixture (different $0.04 pattern) parses to 31 rows',
        len(jan_rows) == 31, len(jan_rows))
    chk('January total is the 8-K stated $1.02, not hardcoded $1.00',
        jan_total == 102 and sum(r[2] for r in jan_rows) == 102,
        (jan_total, sum(r[2] for r in jan_rows)))
    chk('January $0.04 days are the fixture pattern, not December\'s',
        sorted(d.day for d, _, amt in jan_rows if amt == 4)
        == [2, 5, 9, 12, 16, 20, 23, 27, 30],
        sorted(d.day for d, _, amt in jan_rows if amt == 4))

    # (3b) gzip regression (Dec 8 2026: the first live run failed because
    # _fetch asks EDGAR for gzip but handed the raw gzipped bytes to the
    # JSON parser). A gzipped body must come back decompressed, whether
    # the header says gzip or only the magic bytes do.
    class _GzipOpener:
        def __init__(self, body, encoding):
            self.body = body
            self.encoding = encoding

        def __call__(self, req, timeout=30):
            outer = self

            class _Resp:
                headers = {'Content-Encoding': outer.encoding} \
                    if outer.encoding is not None else {}

                def __enter__(self):
                    return self

                def __exit__(self, *exc):
                    return False

                def read(self):
                    return outer.body

            return _Resp()

    _payload = b'{"cik": "1050446"}'
    _gz = gzip.compress(_payload)
    chk('_fetch decompresses a gzip body with Content-Encoding: gzip',
        sfc._fetch('https://data.sec.gov/x',
                   opener=_GzipOpener(_gz, 'gzip')) == _payload)
    chk('_fetch decompresses a gzip body by magic bytes without the header',
        sfc._fetch('https://data.sec.gov/x',
                   opener=_GzipOpener(_gz, None)) == _payload)
    chk('_fetch passes a plain body through unchanged',
        sfc._fetch('https://data.sec.gov/x',
                   opener=_GzipOpener(_payload, None)) == _payload)

    class _403ThenOk:
        def __init__(self): self.calls = 0
        def __call__(self, req, timeout=30):
            self.calls += 1
            if self.calls == 1:
                raise sfc.urllib.error.HTTPError(req.full_url, 403, 'Forbidden', {}, None)
            return _GzipOpener(_payload, None)(req, timeout=timeout)
    _o = _403ThenOk()
    chk('_fetch retries a transient EDGAR 403', sfc._fetch('https://data.sec.gov/x', opener=_o) == _payload and _o.calls == 2)

    class _403ThenWorker:
        def __init__(self): self.urls = []
        def __call__(self, req, timeout=30):
            self.urls.append(req.full_url)
            if len(self.urls) == 1:
                raise sfc.urllib.error.HTTPError(req.full_url, 403, 'Forbidden', {}, None)
            return _GzipOpener(_payload, None)(req, timeout=timeout)
    _w = _403ThenWorker()
    chk('allowlisted EDGAR 403 falls back to the Worker route',
        sfc._fetch(sfc.SUBMISSIONS_URL, opener=_w) == _payload
        and len(_w.urls) == 2
        and _w.urls[1].startswith(sfc.EDGAR_WORKER_URL + '?u=')
        and 'data.sec.gov' in sfc.urllib.parse.unquote(_w.urls[1]), _w.urls)
    chk('EDGAR allowlist is Strategy submissions + archive docs only',
        sfc._edgar_allowlisted(sfc.SUBMISSIONS_URL)
        and sfc._edgar_allowlisted('https://www.sec.gov/Archives/edgar/data/1050446/000119312526498519/mstr-20261215.htm')
        and not sfc._edgar_allowlisted('https://www.sec.gov/Archives/edgar/data/9999999/000119312526498519/x.htm')
        and not sfc._edgar_allowlisted('https://data.sec.gov/submissions/CIK0000000001.json')
        and not sfc._edgar_allowlisted('https://evil.example/x.htm'))

    # (4) EDGAR down: retries, then a loud failure that opens only the
    # "EDGAR unreachable" issue, never a mismatch issue.
    class _FailingOpener:
        def __init__(self):
            self.calls = 0

        def __call__(self, req, timeout=30):
            self.calls += 1
            raise sfc.urllib.error.HTTPError(
                req.full_url if hasattr(req, 'full_url') else str(req),
                500, 'Internal Server Error', {}, None)

    failing = _FailingOpener()
    try:
        sfc.find_declaration_filing(2026, 12, opener=failing,
                                     today=D(2026, 12, 7))
        chk('EDGAR 500 raises EdgarUnreachable', False, 'no raise')
    except sfc.EdgarUnreachable:
        chk('EDGAR 500 raises EdgarUnreachable after 3 direct tries + worker fallback',
            failing.calls == 4, failing.calls)
    except Exception as e:  # noqa: BLE001 - report the wrong exception
        chk('EDGAR 500 raises EdgarUnreachable', False, repr(e))
    # the tool routes that failure to the unreachable issue only
    captured = []
    real_fetch = sfc._fetch
    real_issue = sfc.open_github_issue
    try:
        tmp = _temp_repo()

        def _boom(*args, **kwargs):
            raise sfc.EdgarUnreachable('EDGAR https://data.sec.gov -> '
                                       'HTTP 500')

        def _capture(title, body, **kwargs):
            captured.append(title)
            return False, 'captured (test)'

        sfc._fetch = _boom
        sfc.open_github_issue = _capture
        rc = sfc.main(['--repo', tmp, '--year', '2026', '--month', '12',
                       '--no-yahoo'])
        chk('tool exits 2 on EDGAR unreachable and opens only the '
            '"EDGAR unreachable" issue',
            rc == 2 and captured == [sfc.TITLE_UNREACHABLE], (rc, captured))
    finally:
        sfc._fetch = real_fetch
        sfc.open_github_issue = real_issue
        shutil.rmtree(tmp, ignore_errors=True)

    # (5) No-write proof: the tool runs against a temp copy of the repo
    # and every file hash is unchanged afterwards; the workflow file's
    # permissions are exactly contents: read + issues: write.
    try:
        tmp = _temp_repo()
        fx = os.path.join(tmp, 'yahoo.json')
        with open(fx, 'w') as f:
            json.dump(_yahoo_fixture({D(2026, 12, 3): 0.04,
                                      D(2026, 12, 4): 0.10,
                                      D(2026, 12, 6): 0.04}), f)

        def _hashes(root):
            out = {}
            for base, _dirs, files in os.walk(root):
                for name in files:
                    path = os.path.join(base, name)
                    out[os.path.relpath(path, root)] = hashlib.sha256(
                        open(path, 'rb').read()).hexdigest()
            return out

        before = _hashes(tmp)
        r = _run_tool(tmp, '--yahoo-file', fx)
        after = _hashes(tmp)
        chk('tool runs against a temp repo copy without changing any '
            'file (no-write proof)',
            r.returncode == 0 and before == after,
            (r.returncode, [k for k in before if before.get(k) != after.get(k)]))
        # workflow permissions: exactly one permissions block, exactly
        # contents: write + issues: write (stage 2 shadow commits its
        # two state/audit files)
        wf = open(WORKFLOW).read()
        blocks = re.findall(r'(?m)^permissions:\s*\n((?:^[ \t]+\S.*\n)+)',
                            wf)
        perms = []
        for block in blocks:
            perms.extend(re.findall(r'(?m)^[ \t]+(\w+):\s*(\S+)\s*$', block))
        chk('workflow permissions are exactly contents: write + issues: '
            'write', len(blocks) == 1
            and sorted(perms) == [('contents', 'write'),
                                  ('issues', 'write')], perms)
        chk('workflow checkout sets persist-credentials: true',
            'persist-credentials: true' in wf
            and 'persist-credentials: false' not in wf, wf[:400])
        chk('workflow never runs on push (schedule + dispatch only)',
            'on: push' not in wf and 'push:' not in wf, wf[:400])
        chk('workflow alert dedupes the generic failure title too',
            '.title == "STRC filing check failed"' in wf)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # (6) Monthly-total validation via the generalized read_schedule.
    jan_full = {d: (4 if d in (3, 6, 9, 12, 15, 23, 31) else 3)
                for d in range(1, 32)}  # 7 x $0.04 + 24 x $0.03 = $1.00
    holidays = strc_autoadd.load_holidays()
    try:
        tmp = tempfile.mkdtemp(prefix='strc-jan-sched-')
        p = os.path.join(tmp, 'jan.csv')
        open(p, 'w').write(_jan_schedule_csv(jan_full))
        sched = strc_autoadd.read_schedule(p, holidays, {'2027-01': 100})
        chk('January fixture summing to $1.00 passes the loader',
            len(sched) == 31, len(sched))
        jan_short = dict(jan_full)
        jan_short[3] = 3  # one $0.04 -> $0.03: total $0.99
        open(p, 'w').write(_jan_schedule_csv(jan_short))
        try:
            strc_autoadd.read_schedule(p, holidays, {'2027-01': 100})
            chk('January fixture summing to $0.99 fails the loader',
                False, 'no raise')
        except ValueError as e:
            chk('January fixture summing to $0.99 fails the loader',
                'rates sum to $0.99' in str(e), str(e))
        jan_part = {d: jan_full[d] for d in range(1, 16)}
        open(p, 'w').write(_jan_schedule_csv(jan_part))
        try:
            sched = strc_autoadd.read_schedule(p, holidays, {'2027-01': 100})
            chk('partial January month is reported incomplete, not failed',
                len(sched) == 15, len(sched))
        except ValueError as e:
            chk('partial January month is reported incomplete, not failed',
                False, str(e))
        open(p, 'w').write(_jan_schedule_csv(jan_full))
        sched = strc_autoadd.read_schedule(p, holidays)
        chk('full January month with no declared total is skipped, not '
            'failed', len(sched) == 31, len(sched))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # (7) Vendor cross-check: Yahoo Dec 4 $0.10 matches the EDGAR sum
    # for Dec 4-6; $0.20 (2x) and $0.05 (half) are flagged; a Yahoo 429
    # fails only the cross-check, never the EDGAR comparison.
    holidays = strc_autoadd.load_holidays()
    chk('Yahoo Dec 4 $0.10 matches the EDGAR sum for Dec 4-6',
        sfc.vendor_cross_check(rows, {D(2026, 12, 4): 0.10}, holidays) == [],
        sfc.vendor_cross_check(rows, {D(2026, 12, 4): 0.10}, holidays))
    chk('Yahoo Dec 4 $0.20 (exactly 2x) is flagged',
        len(sfc.vendor_cross_check(rows, {D(2026, 12, 4): 0.20},
                                   holidays)) == 1,
        sfc.vendor_cross_check(rows, {D(2026, 12, 4): 0.20}, holidays))
    chk('Yahoo Dec 4 $0.05 (exactly half) is flagged',
        len(sfc.vendor_cross_check(rows, {D(2026, 12, 4): 0.05},
                                   holidays)) == 1,
        sfc.vendor_cross_check(rows, {D(2026, 12, 4): 0.05}, holidays))
    real_yahoo = sfc.fetch_yahoo_dividends
    try:
        tmp = _temp_repo()
        sfc.fetch_yahoo_dividends = lambda *a, **k: (
            {}, 'Yahoo fetch failed (HTTP 429)')
        rc = sfc.main(['--repo', tmp, '--year', '2026', '--month', '12',
                       '--filing-file', DEC_FIXTURE])
        chk('Yahoo 429 fails only the cross-check — the EDGAR comparison '
            'still passes (rc 0)',
            rc == 0, rc)
    finally:
        sfc.fetch_yahoo_dividends = real_yahoo
        shutil.rmtree(tmp, ignore_errors=True)

    # (8) Format drift: a reworded table header or an absent table fails
    # loudly "declaration table not found" — never a silent pass.
    reworded = html.replace('Record Date', 'Date of Record')
    try:
        sfc.parse_declaration_table(reworded, 2026, 12)
        chk('reworded table header fails loudly', False, 'parsed anyway')
    except sfc.TableNotFound as e:
        chk('reworded table header fails loudly "declaration table not '
            'found"', 'declaration table' in str(e).lower(), str(e))
    try:
        sfc.parse_declaration_table(
            '<html><body><p>Cash Dividend Declaration</p>'
            '<p>No table in this filing.</p></body></html>', 2026, 12)
        chk('absent table fails loudly', False, 'parsed anyway')
    except sfc.TableNotFound as e:
        chk('absent table fails loudly "declaration table not found"',
            'declaration table' in str(e).lower(), str(e))
    # end to end: the tool exits 3 on a filing with no table
    try:
        tmp = _temp_repo()
        fx = os.path.join(tmp, 'nodrift.htm')
        open(fx, 'w').write(
            '<html><body><p>Cash Dividend Declaration</p></body></html>')
        r = subprocess.run(
            [sys.executable, TOOL, '--repo', tmp, '--year', '2026',
             '--month', '12', '--filing-file', fx, '--no-yahoo'],
            capture_output=True, text=True, timeout=120)
        chk('tool exits 3 on a filing with no declaration table',
            r.returncode == 3
            and 'declaration table not found' in (r.stdout + r.stderr),
            (r.returncode, (r.stdout + r.stderr)[:200]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # (9) Quarterly table ignored: the same Dec fixture's STRF/STRK/STRD
    # quarterly rows ($2.50/$2.00) are never picked up as STRC records.
    chk('fixture contains the quarterly table (STRF $2.50, STRK $2.00)',
        'STRF' in html and '$2.50' in html and 'STRK' in html
        and '$2.00' in html, 'quarterly table missing from fixture')
    chk('no parsed STRC row carries a quarterly amount ($2.50/$2.00)',
        all(amt not in (250, 200) for _, _, amt in rows),
        [r for r in rows if r[2] in (250, 200)])
    chk('parsed rows are exactly the 31 STRC daily records',
        len(rows) == 31 and all(amt in (3, 4) for _, _, amt in rows),
        len(rows))

    # (10) Ex-date out of scope: a fixture whose DTC paragraph states an
    # ex-date different from the record date produces no mismatch.
    ex_html = html.replace(
        'Nasdaq generally sets the ex-dividend date on the record date',
        'Nasdaq generally sets the ex-dividend date on the record date. '
        'For the avoidance of doubt, the ex-dividend date for the '
        'December 5 and December 6, 2026 record dates is December 4, '
        '2026, not December 5 or 6.')
    ex_rows, _ = sfc.parse_declaration_table(ex_html, 2026, 12)
    chk('fixture with an explicit different ex-date still parses to the '
        'same 31 rows', ex_rows == rows, len(ex_rows))
    chk('ex-date is out of scope: no mirror mismatch even though the '
        'filing states a different ex-date',
        sfc.compare_mirror(ex_rows, mirror, 2026, 12) == [],
        sfc.compare_mirror(ex_rows, mirror, 2026, 12))

    # (11) January 2027 four-column layout (8-K filed Dec 15, 2026):
    # one Record/Payment pair, one amount column per series, split
    # across two tables. Only the STRC column is read — the fixture's
    # other columns carry placeholder amounts ($0.09/$0.08/$0.07, total
    # row $9.99/$8.88/$7.77) that must never appear in the parse.
    jan_html = open(JAN_FIXTURE, encoding='utf-8', errors='replace').read()
    jrows, jtotal = sfc.parse_declaration_table(jan_html, 2027, 1)
    chk('Jan 8-K fixture parses to 31 rows across both tables',
        len(jrows) == 31, len(jrows))
    chk('Jan $0.04 days are 3, 6, 9, 12, 15, 23, 31 and every other '
        'day is $0.03',
        sorted(d.day for d, _, amt in jrows if amt == 4)
        == [3, 6, 9, 12, 15, 23, 31]
        and all(amt == 3 for d, _, amt in jrows
                if d.day not in (3, 6, 9, 12, 15, 23, 31)),
        [(d.day, amt) for d, _, amt in jrows if amt not in (3, 4)])
    chk('Jan rows sum to $1.00 and the STRC total line reads $1.00',
        sum(r[2] for r in jrows) == 100 and jtotal == 100,
        (sum(r[2] for r in jrows), jtotal))
    chk('Jan parse reads the STRC column only (no placeholder amounts)',
        all(amt in (3, 4) for _, _, amt in jrows),
        [r for r in jrows if r[2] not in (3, 4)])
    chk('Jan first/last rows: Jan 1 -> Jan 4 $0.03, Jan 31 -> Feb 1 '
        '$0.04',
        jrows[0] == (D(2027, 1, 1), D(2027, 1, 4), 3)
        and jrows[-1] == (D(2027, 1, 31), D(2027, 2, 1), 4),
        (jrows[0], jrows[-1]))
    chk('Jan STRC dividend rate reads 12.00% per annum',
        sfc.parse_dividend_rate(jan_html, 2027, 1) == 12.0,
        sfc.parse_dividend_rate(jan_html, 2027, 1))
    jan_schedule = strc_autoadd.read_schedule(
        os.path.join(repo, 'assets/data/strc_declared_schedule.csv'),
        strc_autoadd.load_holidays(), {'2027-01': jtotal})
    chk('Jan 8-K rows match the declared schedule exactly',
        sfc.compare_schedule(jrows, jan_schedule, 2027, 1) == [],
        sfc.compare_schedule(jrows, jan_schedule, 2027, 1))
    # end to end: the tool exits 0 (not 3) on the January filing
    try:
        tmp = _temp_repo()
        r = subprocess.run(
            [sys.executable, TOOL, '--repo', tmp, '--year', '2027',
             '--month', '1', '--filing-file', JAN_FIXTURE, '--no-yahoo'],
            capture_output=True, text=True, timeout=120)
        chk('tool exits 0 on the January four-column filing and prints '
            'the 12.00% rate',
            r.returncode == 0 and 'MATCH' in r.stdout
            and '12.00%' in r.stdout,
            (r.returncode, (r.stdout + r.stderr)[:300]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # December still parses after the January change (legacy layout)
    drows, dtotal = sfc.parse_declaration_table(html, 2026, 12)
    chk('December legacy layout still parses to 31 rows, total $1.00',
        len(drows) == 31 and dtotal == 100
        and sum(r[2] for r in drows) == 100,
        (len(drows), dtotal))

    # (12) Real filings from SEC EDGAR (verbatim copies): the January
    # 2027 8-K (mstr-20261215.htm, accession 0001193125-26-498519) has a
    # colspan="2" total label, so its total row has 5 cells and STRC is
    # one cell left of its header index, and curly quotes around "STRC"
    # in the rate sentence. The synthetic fixture must not drift from
    # that structure again.
    jr_html = open(JAN_REAL, encoding='utf-8', errors='replace').read()
    jr_rows, jr_total = sfc.parse_declaration_table(jr_html, 2027, 1)
    chk('real Jan 8-K parses to 31 rows', len(jr_rows) == 31, len(jr_rows))
    chk('real Jan 8-K $0.04 days are 3, 6, 9, 12, 15, 23, 31 and every '
        'other day is $0.03',
        sorted(d.day for d, _, amt in jr_rows if amt == 4)
        == [3, 6, 9, 12, 15, 23, 31]
        and all(amt == 3 for d, _, amt in jr_rows
                if d.day not in (3, 6, 9, 12, 15, 23, 31)),
        [(d.day, amt) for d, _, amt in jr_rows])
    chk('real Jan 8-K STRC total line reads $1.00 (not another series)',
        jr_total == 100 and sum(r[2] for r in jr_rows) == 100,
        (jr_total, sum(r[2] for r in jr_rows)))
    chk('real Jan 8-K STRC dividend rate reads 12.00% (curly quotes)',
        sfc.parse_dividend_rate(jr_html, 2027, 1) == 12.0,
        sfc.parse_dividend_rate(jr_html, 2027, 1))
    jr_schedule = strc_autoadd.read_schedule(
        os.path.join(repo, 'assets/data/strc_declared_schedule.csv'),
        strc_autoadd.load_holidays(), {'2027-01': jr_total})
    chk('real Jan 8-K rows match the declared schedule exactly',
        sfc.compare_schedule(jr_rows, jr_schedule, 2027, 1) == [],
        sfc.compare_schedule(jr_rows, jr_schedule, 2027, 1))
    for label, fixture, year, month in (
            ('real January 8-K', JAN_REAL, '2027', '1'),
            ('real December 8-K', DEC_REAL, '2026', '12')):
        try:
            tmp = _temp_repo()
            r = subprocess.run(
                [sys.executable, TOOL, '--repo', tmp, '--year', year,
                 '--month', month, '--filing-file', fixture, '--no-yahoo'],
                capture_output=True, text=True, timeout=120)
            want_rate = '12.00%' in r.stdout if month == '1' else True
            chk('tool exits 0 with MATCH on the %s' % label,
                r.returncode == 0 and 'MATCH' in r.stdout
                and 'MISMATCH' not in r.stdout + r.stderr and want_rate,
                (r.returncode, (r.stdout + r.stderr)[:300]))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    dr_rows, dr_total = sfc.parse_declaration_table(
        open(DEC_REAL, encoding='utf-8', errors='replace').read(), 2026, 12)
    chk('real December 8-K still parses to 31 rows, total $1.00',
        len(dr_rows) == 31 and dr_total == 100
        and sum(r[2] for r in dr_rows) == 100,
        (len(dr_rows), dr_total))

    print('STRC-FILING-CHECK %d checks, %d FAIL' % (n[0], len(fails)))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
