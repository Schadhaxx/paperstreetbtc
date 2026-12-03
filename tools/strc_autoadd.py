#!/usr/bin/env python3
"""Append newly declared daily STRC records to the site's dividend lists.

Source of truth: PaperStreet Portfolio's strc_dividends_applied.csv, mirrored
in this repo at assets/data/strc_dividends_applied.csv (columns:
record,ex,pay,amount — one row per applied record). When Portfolio applies a
new record the mirror gains a row; this tool appends every mirror row that
is missing from the lists below, so the site picks up each newly declared
daily record automatically (e.g. from the daily recap job in
.github/workflows/prices.yml).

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

usage: python3 tools/strc_autoadd.py [--repo .] [--csv assets/data/strc_dividends_applied.csv] [--dry-run]
  exit 0: lists already complete, or new rows appended
  exit 1: nothing written (see the warning)
  exit 2 (dry-run only): rows are pending — the lists lag the mirror
"""
import argparse
import csv
import datetime as dt
import glob
import os
import re
import sys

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
    entry's closing bracket, so group(1) ends WITHOUT it — put it back
    (``],``) before the appended entries, or the last old entry would
    lose its bracket.
    """
    m = STRCLIST_3.search(text)
    if not m:
        raise ValueError('cannot find the strc list')
    inner = m.group(1).rstrip()
    add = ','.join(["['%s','%s',%s]" % (e, p, a) for _, e, p, a in new_rows])
    return text[:m.start(1)] + inner + '],' + add + text[m.end(1):]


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
    a = ap.parse_args(argv)
    repo = a.repo
    try:
        mirror = read_csv(os.path.join(repo, a.csv))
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
        if not missing:
            print('strc_autoadd: up to date (%d records)' % len(led_rows))
            return 0
        if a.dry_run:
            print('strc_autoadd: would append %d record(s): %s'
                  % (len(missing), ', '.join(r[0] for r in missing)))
            return 2
        writes = [(led_path, append_ledger(led_text, missing)),
                  (cmp_path, append_list3(cmp_text, missing))]
        writes += [(p, append_list3(t, missing)) for p, t in recap]
        write_all_or_nothing(writes)
        print('strc_autoadd: appended %d record(s): %s'
              % (len(missing), ', '.join(r[0] for r in missing)))
        return 0
    except Exception as e:  # fail-safe: warn, change nothing
        print('strc_autoadd: WARNING skipped (%s); lists unchanged' % e,
              file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
