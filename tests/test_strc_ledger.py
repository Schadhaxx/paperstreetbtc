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

    print('STRC-LEDGER %d checks, %d FAIL' % (n[0], len(fails)))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
