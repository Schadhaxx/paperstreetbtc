#!/usr/bin/env python3
"""STRC ledger lag test (STRC dividend fix, Dec 2026).

Fails when the site's dividend lists fall behind the latest declared record
in PaperStreet Portfolio's strc_dividends_applied.csv (mirrored in this repo
at assets/data/strc_dividends_applied.csv — same columns record,ex,pay,
amount; the mirror gains a row when Portfolio applies a new record):

  1. every mirror row is present in assets/js/ledger.js, with the same
     record, ex-date, pay date and amount
  2. assets/js/compare.js and every live recap page carrying an inline strc
     list agree with ledger.js (ex, pay, amount) — the three lists stay in
     sync (tools/datatest.py DIV-NOV checks the same as served; this checks
     it in the tree, offline). A frozen month page keeps its as-of list,
     which must be a strict prefix of the ledger.
  3. record dates are unique and strictly increasing; record < pay and
     ex < pay; amounts in (0, 1]
  4. tools/strc_autoadd.py --dry-run reports up to date — i.e. the
     auto-add has nothing left to append
  5. the auto-add appends cleanly: on a temp copy of the lists + mirror
     with one extra mirror row, the tool appends exactly that row to
     ledger.js, compare.js and the live recap pages (frozen pages
     untouched), and the result still parses
  6. the mirror-staleness signal: tools/strc_autoadd.mirror_lag_days
     reports the lag in days — fresh at 0-1 (latest record today or
     yesterday), stale at 2+. The lag is the signal the workflow log
     carries when Portfolio has not published a newer record; the check
     uses relative dates so it is deterministic whenever it runs.
  7. the Yahoo extension appends: on a temp copy, with a fixture Yahoo
     chart JSON declaring through Dec 6, the tool appends Dec 5 (pay
     Dec 7) and Dec 6 (pay Dec 7) to ledger.js, compare.js, the live
     recap pages AND the mirror CSV — at the mirror's latest-row rate
     ($0.04), never Yahoo's amounts.
  8. the amount-jump guard: with a fixture declaring Dec 5 at $0.10
     (far off the $0.04 latest rate), the tool skips the Yahoo extension
     with a warning and the ledger is unchanged (rc 0).
  9. the derive pure function: month boundary (mirror ends Dec 30, Yahoo
     declares through Jan 2 — only Dec 31 is extended, pay Jan 4 past
     the New Year holiday, with a new-month warning) and a mid-month
     rate change (mirror Dec 1-2 at 0.03 + Dec 3 at 0.04 extends Dec 4
     at the latest rate 0.04, pay Dec 7).
  10. every file the tool writes parses as valid JS. The bracket bug
     (Dec 3, live): append_list3 left one extra ``]`` in compare.js and
     the live recap pages (``0.03]]]};`` — a SyntaxError) while all 36
     checks above still passed, because they parse the lists back with
     ENTRY_3, which is blind to a stray bracket. So the written files
     are now checked as JS, not just as rows: node --check where node
     exists, plus a tail check that pins the exact ``]]};`` ending.
  11. a Yahoo 0.06/0.10 day never changes the written rate: with a
     fixture declaring Dec 5 at $0.06 (inside the jump guard's band, so
     no skip), the tool still appends Dec 5 at the mirror's $0.04 —
     Yahoo's amounts are never copied.

When check 1 fails, the fix is to add the missing row(s) to the mirror and
let the auto-add (or a hand edit of the three lists) catch the ledger up;
the test stays red until the ledger matches the mirror again.

Usage: python3 tests/test_strc_ledger.py [--repo .]
"""
import argparse
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER_4 = re.compile(
    r"\['(\d{4}-\d\d-\d\d)',\s*'(\d{4}-\d\d-\d\d)',\s*'(\d{4}-\d\d-\d\d)',\s*([\d.]+)\]")
STRCLIST_3 = re.compile(r"strc:\[\[(.*?)\]\]", re.S)
ENTRY_3 = re.compile(
    r"\['(\d{4}-\d\d-\d\d)','(\d{4}-\d\d-\d\d)',([\d.]+)\]")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--repo', default=ROOT)
    a = ap.parse_args()
    repo = a.repo
    fails = []
    n = [0]

    def chk(name, ok, info=''):
        n[0] += 1
        print(('PASS ' if ok else 'FAIL ') + name + ((' — ' + str(info)) if info and not ok else ''))
        if not ok:
            fails.append(name)

    def read_csv(path):
        import csv
        with open(path, newline='') as f:
            rdr = csv.DictReader(f)
            if rdr.fieldnames != ['record', 'ex', 'pay', 'amount']:
                raise ValueError('bad header %r' % (rdr.fieldnames,))
            return [(r['record'], r['ex'], r['pay'], r['amount']) for r in rdr]

    try:
        mirror = read_csv(os.path.join(repo, 'assets/data/strc_dividends_applied.csv'))
    except Exception as e:
        print('FAIL mirror unreadable: %s' % e)
        return 1
    try:
        led_text = open(os.path.join(repo, 'assets/js/ledger.js')).read()
    except OSError as e:
        print('FAIL ledger.js unreadable: %s' % e)
        return 1
    led = LEDGER_4.findall(led_text)
    led = [(r, e, p, x) for r, e, p, x in led]

    # (3) shape of the ledger list
    recs = [r for r, _, _, _ in led]
    chk('ledger record dates unique', len(recs) == len(set(recs)))
    chk('ledger record dates strictly increasing', recs == sorted(recs))
    chk('ledger record < pay and ex < pay for every row',
        all(r < p and e < p for r, e, p, _ in led))
    chk('ledger amounts in (0, 1]',
        all(0 < float(x) <= 1 for *_, x in led))

    # (1) ledger covers the mirror
    led_by_rec = {r: (e, p, x) for r, e, p, x in led}
    missing = [r for r in mirror if r[0] not in led_by_rec]
    chk('ledger has every mirror row (%d rows)' % len(mirror),
        not missing, 'missing: %s' % ', '.join(r[0] for r in missing))
    disagree = [r for r in mirror
                if r[0] in led_by_rec and led_by_rec[r[0]] != (r[1], r[2], r[3])]
    chk('ledger agrees with the mirror on shared rows', not disagree,
        'disagree: %s' % ', '.join(r[0] for r in disagree))
    if mirror:
        chk('ledger last record is the mirror last record (%s)' % mirror[-1][0],
            bool(led) and led[-1][0] == mirror[-1][0],
            'ledger last: %s' % (led[-1][0] if led else None))

    # (2) the three lists agree
    led3 = [(e, p, float(x)) for _, e, p, x in led]

    def list3(path):
        text = open(path).read()
        m = STRCLIST_3.search(text)
        if not m:
            return None
        # findall on the span INCLUDING its brackets (a capture group
        # without them would hide the first and last entries, whose
        # brackets are the list's own)
        return [(e, p, float(x)) for e, p, x in
                ENTRY_3.findall(text[m.start():m.end()])]

    cmp_rows = list3(os.path.join(repo, 'assets/js/compare.js'))
    chk('compare.js list == ledger.js list', cmp_rows == led3)
    import glob
    n_live = 0
    n_frozen = 0
    for p in sorted(glob.glob(os.path.join(repo, 'recap', '20*', 'index.html'))):
        if 'strc:[[' not in open(p).read():
            continue
        rows = list3(p)
        rel = os.path.relpath(p, repo)
        if rows == led3:
            n_live += 1
            chk('%s list == ledger.js list (live page)' % rel, True)
        elif rows == led3[:len(rows)]:
            # frozen month page: its list is the ledger as of that month
            n_frozen += 1
            chk('%s list is a prefix of ledger.js (frozen page)' % rel, True)
        else:
            chk('%s list == ledger.js list or a prefix of it' % rel, False,
                'neither live nor a frozen prefix')
    chk('at least one live recap page carries the list', n_live >= 1,
        'found %d live, %d frozen' % (n_live, n_frozen))

    # (4) the auto-add has nothing left to append. The tool ships with
    # this test, so it is resolved against the test's own repo root,
    # while the lists under test come from --repo.
    tool = os.path.join(ROOT, 'tools/strc_autoadd.py')
    r = subprocess.run([sys.executable, tool, '--repo', repo, '--dry-run'],
                       capture_output=True, text=True, timeout=60)
    chk('strc_autoadd --dry-run reports up to date',
        r.returncode == 0, (r.stdout + r.stderr).strip()[:200])

    # (5) the auto-add appends cleanly on a temp copy (regression guard
    # for the bracket handling: the last entry's closing bracket is the
    # first half of the list's own ``]]`` terminator).
    import datetime as dt
    import shutil
    import tempfile
    try:
        tmp = tempfile.mkdtemp(prefix='strc-ledger-')
        for sub in ('assets/js', 'assets/data', 'recap'):
            os.makedirs(os.path.join(tmp, sub), exist_ok=True)
        for f in ('assets/js/ledger.js', 'assets/js/compare.js',
                  'assets/data/strc_dividends_applied.csv'):
            shutil.copy2(os.path.join(repo, f), os.path.join(tmp, f))
        shutil.copytree(os.path.join(repo, 'recap'),
                        os.path.join(tmp, 'recap'), dirs_exist_ok=True)
        last_rec = dt.date.fromisoformat(led[-1][0])
        nxt = last_rec + dt.timedelta(days=1)
        pay = nxt + dt.timedelta(days=1)
        with open(os.path.join(tmp, 'assets/data/strc_dividends_applied.csv'),
                  'a') as f:
            f.write('%s,%s,%s,0.03\n' % (nxt, nxt, pay))
        r = subprocess.run([sys.executable, tool, '--repo', tmp],
                           capture_output=True, text=True, timeout=60)
        chk('strc_autoadd appends one extra mirror row (temp copy)',
            r.returncode == 0, (r.stdout + r.stderr).strip()[:200])
        if r.returncode == 0:
            led2 = LEDGER_4.findall(
                open(os.path.join(tmp, 'assets/js/ledger.js')).read())
            chk('appended ledger parses with the new row last',
                len(led2) == len(led) + 1 and led2[-1][0] == str(nxt) and
                led2[:-1] == led)
            cmp2 = list3(os.path.join(tmp, 'assets/js/compare.js'))
            chk('appended compare.js == appended ledger',
                cmp2 == [(e, p, float(x)) for _, e, p, x in led2])
            ok_live = ok_frozen = True
            for p in sorted(glob.glob(os.path.join(tmp, 'recap', '20*',
                                                   'index.html'))):
                if 'strc:[[' not in open(p).read():
                    continue
                rows = list3(p)
                was_live = list3(os.path.join(
                    repo, os.path.relpath(p, tmp))) == led3
                if was_live:
                    ok_live &= (rows == [(e, p, float(x))
                                         for _, e, p, x in led2])
                else:
                    ok_frozen &= (rows == list3(os.path.join(
                        repo, os.path.relpath(p, tmp))))
            chk('appended live recap pages == appended ledger', ok_live)
            chk('frozen recap pages untouched by the append', ok_frozen)
    except Exception as e:  # pragma: no cover - the temp-copy harness
        chk('strc_autoadd appends cleanly (temp copy)', False, repr(e)[:200])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # (6) the mirror-staleness signal (relative dates, deterministic).
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import strc_autoadd
    import datetime as _dt
    _today = _dt.date.today()

    def _rows(end):
        d1 = end - _dt.timedelta(days=1)
        return [(str(d1), str(d1), str(end), '0.03'),
                (str(end), str(end), str(end + _dt.timedelta(days=1)), '0.03')]

    chk('mirror lag is 1 day when the latest record is yesterday',
        strc_autoadd.mirror_lag_days(_rows(_today - _dt.timedelta(days=1)),
                                     _today) == 1)
    chk('mirror lag is 3 days when the latest record is 3 days ago',
        strc_autoadd.mirror_lag_days(_rows(_today - _dt.timedelta(days=3)),
                                     _today) == 3)

    # (7)+(8) the Yahoo extension, end to end on temp copies with a
    # fixture Yahoo chart JSON (deterministic, no network).
    import json as _json

    def _yahoo_fixture(amounts):
        """amounts: {date: amount} -> chart v8 payload dict."""
        divs = {}
        for d, a in amounts.items():
            ts = int(_dt.datetime(d.year, d.month, d.day, 15, 0,
                                  tzinfo=_dt.timezone.utc).timestamp())
            divs[str(ts)] = {'amount': a, 'date': ts}
        return {'chart': {'result': [{'events': {'dividends': divs}}]}}

    def _temp_tree():
        tmp = tempfile.mkdtemp(prefix='strc-yahoo-')
        for sub in ('assets/js', 'assets/data', 'recap'):
            os.makedirs(os.path.join(tmp, sub), exist_ok=True)
        for f in ('assets/js/ledger.js', 'assets/js/compare.js',
                  'assets/data/strc_dividends_applied.csv'):
            shutil.copy2(os.path.join(repo, f), os.path.join(tmp, f))
        shutil.copytree(os.path.join(repo, 'recap'),
                        os.path.join(tmp, 'recap'), dirs_exist_ok=True)
        return tmp

    D = _dt.date
    try:
        tmp = _temp_tree()
        fx = os.path.join(tmp, 'yahoo.json')
        with open(fx, 'w') as f:
            _json.dump(_yahoo_fixture({D(2026, 12, 3): 0.04,
                                       D(2026, 12, 4): 0.04,
                                       D(2026, 12, 5): 0.04,
                                       D(2026, 12, 6): 0.04}), f)
        r = subprocess.run([sys.executable, tool, '--repo', tmp,
                            '--yahoo-file', fx],
                           capture_output=True, text=True, timeout=60)
        chk('Yahoo extension appends Dec 5+6 at the mirror rate (temp copy)',
            r.returncode == 0, (r.stdout + r.stderr).strip()[:200])
        if r.returncode == 0:
            led3 = LEDGER_4.findall(
                open(os.path.join(tmp, 'assets/js/ledger.js')).read())
            chk('appended ledger ends Dec 5 (pay Dec 7), Dec 6 (pay Dec 7)',
                len(led3) == len(led) + 2 and
                led3[-2] == ('2026-12-05', '2026-12-05', '2026-12-07', '0.04') and
                led3[-1] == ('2026-12-06', '2026-12-06', '2026-12-07', '0.04'),
                led3[-2:])
            csv3 = read_csv(os.path.join(
                tmp, 'assets/data/strc_dividends_applied.csv'))
            chk('appended mirror CSV gains Dec 5+6 too',
                len(csv3) == len(mirror) + 2 and
                csv3[-2][0] == '2026-12-05' and csv3[-1][0] == '2026-12-06',
                csv3[-2:])
            cmp3 = list3(os.path.join(tmp, 'assets/js/compare.js'))
            chk('appended compare.js == appended ledger',
                cmp3 == [(e, p, float(x)) for _, e, p, x in led3])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    try:
        tmp = _temp_tree()
        fx = os.path.join(tmp, 'yahoo.json')
        with open(fx, 'w') as f:
            _json.dump(_yahoo_fixture({D(2026, 12, 5): 0.10,
                                       D(2026, 12, 6): 0.04}), f)
        r = subprocess.run([sys.executable, tool, '--repo', tmp,
                            '--yahoo-file', fx],
                           capture_output=True, text=True, timeout=60)
        led4 = LEDGER_4.findall(
            open(os.path.join(tmp, 'assets/js/ledger.js')).read())
        chk('amount jump skips the Yahoo extension, ledger unchanged',
            r.returncode == 0 and led4 == led and
            'far off the latest rate' in r.stderr,
            (r.stdout + r.stderr).strip()[:200])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # (9) the derive pure function: month boundary + mid-month rate change.
    hol = {'2027-01-01'}
    rows_dec, warns = strc_autoadd.derive_yahoo_rows(
        [('2026-12-29', '2026-12-29', '2026-12-30', '0.03'),
         ('2026-12-30', '2026-12-30', '2026-12-31', '0.03')],
        {D(2026, 12, 31): 0.03, D(2027, 1, 1): 0.03, D(2027, 1, 2): 0.03},
        hol)
    chk('month boundary extends only Dec 31 (pay Jan 4), warns new month',
        rows_dec == [('2026-12-31', '2026-12-31', '2027-01-04', '0.03')] and
        any('new month' in w for w in warns), (rows_dec, warns))
    rows_mid, warns_mid = strc_autoadd.derive_yahoo_rows(
        [('2026-12-01', '2026-12-01', '2026-12-02', '0.03'),
         ('2026-12-02', '2026-12-02', '2026-12-03', '0.03'),
         ('2026-12-03', '2026-12-03', '2026-12-04', '0.04')],
        {D(2026, 12, 4): 0.04}, hol)
    chk('mid-month rate change extends Dec 4 at the latest rate 0.04',
        rows_mid == [('2026-12-04', '2026-12-04', '2026-12-07', '0.04')],
        (rows_mid, warns_mid))

    # (10) every file the tool writes parses as valid JS. The bracket bug
    # (Dec 3, live): append_list3 left one extra ``]`` in compare.js and
    # the live recap pages (``0.03]]]};`` — a SyntaxError) while every
    # check above still passed, because they parse the lists back with
    # ENTRY_3, which is blind to a stray bracket. So the written files
    # are now checked as JS, not just as rows.
    import shutil as _shutil
    import tempfile as _tempfile

    def _js_parses(path, html=False):
        """True when path is valid JS. node --check where node exists;
        without node, the strc-list tail must be exactly ``]]};`` with
        no ``]]]};`` anywhere — the tail check alone catches the
        bracket bug; node is the full parse."""
        text = open(path).read()
        if ']]]};' in text:
            return False
        if html:
            scripts = re.findall(r'<script>(.*?)</script>', text, re.S)
            bodies = [s for s in scripts if 'strc:[[' in s]
            if len(bodies) != 1:
                return False
            text = bodies[0]
        if _shutil.which('node'):
            with _tempfile.NamedTemporaryFile('w', suffix='.js',
                                              delete=False) as tf:
                tf.write(text)
                tmp_js = tf.name
            try:
                return subprocess.run(['node', '--check', tmp_js],
                                      capture_output=True, text=True,
                                      timeout=60).returncode == 0
            finally:
                os.unlink(tmp_js)
        return bool(re.search(r"strc:\[\[.*?\]\]\};", text, re.S))

    # (10a) the splice itself, on a minimal snippet: one row appended,
    # exactly two closing brackets at the end of the list.
    out = strc_autoadd.append_list3(
        "const L={strc:[['2026-12-01','2026-12-02',0.03]]};",
        [('2026-12-02', '2026-12-02', '2026-12-03', '0.03')])
    chk('append_list3 appends one row with exactly two closing brackets',
        out == "const L={strc:[['2026-12-01','2026-12-02',0.03],"
              "['2026-12-02','2026-12-03',0.03]]};",
        out)
    # (10b) end to end: the files the tool writes on a temp copy parse.
    try:
        tmp = _temp_tree()
        nxt10 = dt.date.fromisoformat(led[-1][0]) + dt.timedelta(days=1)
        pay10 = nxt10 + dt.timedelta(days=1)
        with open(os.path.join(tmp, 'assets/data/strc_dividends_applied.csv'),
                  'a') as f:
            f.write('%s,%s,%s,0.03\n' % (nxt10, nxt10, pay10))
        r = subprocess.run([sys.executable, tool, '--repo', tmp],
                           capture_output=True, text=True, timeout=60)
        chk('temp-copy append for the JS check runs clean',
            r.returncode == 0, (r.stdout + r.stderr).strip()[:200])
        if r.returncode == 0:
            chk('appended compare.js parses as valid JS',
                _js_parses(os.path.join(tmp, 'assets/js/compare.js')))
            led3f = [(e, p, float(x)) for _, e, p, x in led]
            ok_js = True
            for p in sorted(glob.glob(os.path.join(tmp, 'recap', '20*',
                                                   'index.html'))):
                if 'strc:[[' not in open(p).read():
                    continue
                was_live = list3(os.path.join(
                    repo, os.path.relpath(p, tmp))) == led3f
                if was_live:
                    ok_js &= _js_parses(p, html=True)
            chk('appended live recap pages parse as valid JS', ok_js)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # (11) a Yahoo 0.06/0.10 day never changes the written rate. Dec 5 at
    # $0.06 is inside the jump guard's band (not over twice $0.04), so the
    # extension is NOT skipped — but the written rate must still be the
    # mirror's $0.04, never Yahoo's $0.06.
    try:
        tmp = _temp_tree()
        fx = os.path.join(tmp, 'yahoo.json')
        with open(fx, 'w') as f:
            _json.dump(_yahoo_fixture({D(2026, 12, 5): 0.06,
                                       D(2026, 12, 6): 0.04}), f)
        r = subprocess.run([sys.executable, tool, '--repo', tmp,
                            '--yahoo-file', fx],
                           capture_output=True, text=True, timeout=60)
        chk('Yahoo 0.06 day appends at the mirror rate, not 0.06 (temp copy)',
            r.returncode == 0, (r.stdout + r.stderr).strip()[:200])
        if r.returncode == 0:
            led5 = LEDGER_4.findall(
                open(os.path.join(tmp, 'assets/js/ledger.js')).read())
            chk('appended ledger ends Dec 5+6 at 0.04, never 0.06',
                len(led5) == len(led) + 2 and
                led5[-2] == ('2026-12-05', '2026-12-05', '2026-12-07', '0.04') and
                led5[-1] == ('2026-12-06', '2026-12-06', '2026-12-07', '0.04'),
                led5[-2:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print('STRC-LEDGER %d checks, %d FAIL' % (n[0], len(fails)))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
