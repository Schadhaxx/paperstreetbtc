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
     which must be a strict prefix of the ledger. compare.js may instead
     derive its list from ledger.js (window.PSLEDGER, §8 de-dup); the
     derived list is in sync by construction and the auto-add appends
     nothing there.
  3. record dates are unique and strictly increasing; record < pay and
     ex < pay; amounts in (0, 1]
  4. tools/strc_autoadd.py --dry-run reports up to date — i.e. the
     auto-add has nothing left to append. Pinned with --today <ledger
     last date> so the check is deterministic whenever it runs: without
     the pin, the schedule-driven derive would find the next day due
     the morning after this lands.
  5. the auto-add appends cleanly: on a temp copy of the lists + mirror
     with one extra mirror row, the tool appends exactly that row to
     ledger.js, compare.js and the live recap pages (frozen pages
     untouched), and the result still parses. Pinned with --today
     <ledger last date> (same determinism as (4)). A derived
     compare.js is left untouched by the append (it follows ledger.js).
  6. the mirror-staleness signal: tools/strc_autoadd.mirror_lag_days
     reports the lag in days — fresh at 0-1 (latest record today or
     yesterday), stale at 2+. The lag is the signal the workflow log
     carries when Portfolio has not published a newer record; the check
     uses relative dates so it is deterministic whenever it runs.
  7. the Yahoo advisory cross-check, end to end on a temp copy with a
     fixture Yahoo chart JSON (deterministic, no network): with a Dec 10
     event of $0.03 and --today 2026-12-10, the tool appends Dec 10
     (pay Dec 11, $0.03) to ledger.js, compare.js, the live recap pages
     AND the mirror CSV — at the rates in the declared schedule, never
     Yahoo's amounts. (The Dec 5+6 bundle case lives at (9)(b)/(e):
     the Dec 4 event of $0.10 covers Dec 4+5+6.) A derived compare.js
     (window.PSLEDGER) is left untouched.
  8. the amount-jump guard: with a fixture declaring a Dec 10 event of
     $0.06 — exactly 2x the scheduled $0.03 for Dec 10 — the tool holds
     (rc 1), warns, and the ledger is unchanged; exactly half ($0.02
     on Dec 15, whose scheduled rate is $0.04) trips too.
  9. the derive pure function + the schedule loader: the December
     schedule (31 dates, $1.00 total, pay dates incl. Dec 4/5/6 → Dec 7
     and Dec 31 → Jan 4, 2027), the Dec 4-6 bundle (schedule
     0.03/0.03/0.04 = $0.10, so a Yahoo Dec 4 event of $0.10 does NOT
     trip), a missing-date hold (a gap in the schedule, and the month
     boundary), and exact 2x failing. Declared-through is the last
     record date any Yahoo payment covers, not the max event date: a
     lone Dec 4 event of $0.10 already declares through Dec 6 (e), and
     the live Dec 4+Dec 7 events declare through Dec 7 (f).
  10. every file the tool writes parses as valid JS. The bracket bug
     (Dec 3, live): append_list3 left one extra ``]`` in compare.js and
     the live recap pages (``0.03]]]};`` — a SyntaxError) while all 36
     checks above still passed, because they parse the lists back with
     ENTRY_3, which is blind to a stray bracket. So the written files
     are now checked as JS, not just as rows: node --check where node
     exists, plus a tail check that pins the exact ``]]};`` ending.
  11. a Yahoo 0.05 day never changes the written rate: with a fixture
     declaring Dec 10 at $0.05 (inside the jump guard's band, so no
     skip), the tool still appends Dec 10 at the schedule's $0.03 —
     Yahoo's amounts are never copied.
  12. the alert path, offline with a stubbed opener: disabled outside
     the workflow context (no network), dedup by title (an already-open
     issue is left alone), creates once, and any failure is non-fatal.
  13. the schedule drives the append with no Yahoo at all: on a temp
     copy, with --today 2026-12-10 and no --yahoo-file/--fetch-yahoo,
     the tool appends Dec 10 (pay Dec 11, $0.03) to the lists and the
     mirror. A Yahoo 429 or a late Yahoo event must no longer block
     rows the schedule declares (Dec 8, 2026: the old code passed
     green with Dec 8 undeclared because the Yahoo fetch was skipped).
  14. fail loudly on a missing declared row: (a) end to end, a guard
     trip alerts and exits 1, and the run never logs "up to date";
     (b) the due_pending pure function: a schedule-declared date <=
     today that is missing from the ledger and not about to be written
     is pending, and it clears once the row is in the ledger or in the
     write set; (c) the derive_due_rows pure function: due rows come
     from the schedule through today, a gap holds, and a today past
     the schedule's last date holds as a new-month schedule is needed.
  15. the mirror backfill: on a temp copy whose mirror CSV lacks a row
     the ledger already has (the Dec 5–7 hand-add case), the tool
     backfills that row into the mirror — verified against the schedule
     first — without touching the ledger.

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
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import strc_autoadd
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

    cmp_text = open(os.path.join(repo, 'assets/js/compare.js')).read()
    cmp_rows = list3(os.path.join(repo, 'assets/js/compare.js'))
    # §8 de-dup: compare.js may derive its STRC list from ledger.js
    # (window.PSLEDGER) instead of carrying a literal list; the derived
    # list is in sync by construction.
    chk('compare.js list == ledger.js list (or derived from ledger.js)',
        cmp_rows == led3 or strc_autoadd.is_derived_compare(cmp_text))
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
    # while the lists under test come from --repo. --today is pinned to
    # the ledger's last record: the derive is schedule-driven, so
    # without the pin the next calendar day would be due the morning
    # after this lands and the check would go red for a correct tree.
    tool = os.path.join(ROOT, 'tools/strc_autoadd.py')
    r = subprocess.run([sys.executable, tool, '--repo', repo, '--dry-run',
                        '--today', led[-1][0]],
                       capture_output=True, text=True, timeout=60)
    chk('strc_autoadd --dry-run reports up to date',
        r.returncode == 0, (r.stdout + r.stderr).strip()[:200])

    # (5) the auto-add appends cleanly on a temp copy (regression guard
    # for the bracket handling: the last entry's closing bracket is the
    # first half of the list's own ``]]`` terminator). The tool is
    # imported here (it is also used by (6) and (9) below); the temp
    # mirror row's pay comes from next_session, which is what the
    # declared schedule says — the tool refuses a mirror row that
    # disagrees with the schedule. --today is pinned to the ledger's
    # last record so the schedule-driven derive adds nothing of its
    # own and exactly the one mirror row is appended.
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import strc_autoadd
    import datetime as dt
    import shutil
    import tempfile
    try:
        tmp = tempfile.mkdtemp(prefix='strc-ledger-')
        for sub in ('assets/js', 'assets/data', 'recap'):
            os.makedirs(os.path.join(tmp, sub), exist_ok=True)
        for f in ('assets/js/ledger.js', 'assets/js/compare.js',
                  'assets/data/strc_dividends_applied.csv',
                  'assets/data/strc_declared_schedule.csv'):
            shutil.copy2(os.path.join(repo, f), os.path.join(tmp, f))
        shutil.copytree(os.path.join(repo, 'recap'),
                        os.path.join(tmp, 'recap'), dirs_exist_ok=True)
        last_rec = dt.date.fromisoformat(led[-1][0])
        nxt = last_rec + dt.timedelta(days=1)
        pay = strc_autoadd.next_session(nxt, strc_autoadd.load_holidays())
        _sched5 = strc_autoadd.read_schedule(
            os.path.join(repo, 'assets/data/strc_declared_schedule.csv'),
            strc_autoadd.load_holidays())
        with open(os.path.join(tmp, 'assets/data/strc_dividends_applied.csv'),
                  'a') as f:
            f.write('%s,%s,%s,%s\n' % (nxt, nxt, pay, _sched5[nxt][0]))
        r = subprocess.run([sys.executable, tool, '--repo', tmp,
                            '--today', led[-1][0]],
                           capture_output=True, text=True, timeout=60)
        chk('strc_autoadd appends one extra mirror row (temp copy)',
            r.returncode == 0, (r.stdout + r.stderr).strip()[:200])
        if r.returncode == 0:
            led2 = LEDGER_4.findall(
                open(os.path.join(tmp, 'assets/js/ledger.js')).read())
            chk('appended ledger parses with the new row last',
                len(led2) == len(led) + 1 and led2[-1][0] == str(nxt) and
                led2[:-1] == led)
            cmp2_text = open(os.path.join(tmp, 'assets/js/compare.js')).read()
            if strc_autoadd.is_derived_compare(cmp2_text):
                # derived compare.js: the tool leaves it alone (it picks
                # the new rows up from ledger.js on its own)
                chk('derived compare.js untouched by the append',
                    cmp2_text == open(os.path.join(
                        repo, 'assets/js/compare.js')).read())
            else:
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

    # (7)+(8) the Yahoo advisory cross-check, end to end on temp copies
    # with a fixture Yahoo chart JSON (deterministic, no network).
    import json as _json

    def _yahoo_fixture(amounts):
        """amounts: {date: amount} -> chart v8 payload dict."""
        divs = {}
        for d, a in amounts.items():
            ts = int(_dt.datetime(d.year, d.month, d.day, 15, 0,
                                  tzinfo=_dt.timezone.utc).timestamp())
            divs[str(ts)] = {'amount': a, 'date': ts}
        return {'chart': {'result': [{'events': {'dividends': divs}}]}}

    # Frozen inputs (Desk review, 17 Dec 2026): sections (7) onward
    # are written against the Dec 9 2026 state (ledger ends Dec 9,
    # December-only schedule ending Dec 31). The live files have
    # moved on (ledger through Dec 16, schedule now 62 dates incl.
    # January), which stale-dated 20 checks. Freeze led/mirror here
    # and truncate every temp tree to the same state; sections
    # (1)-(6) above still test the live files.
    led = [r for r in led if r[0] <= '2026-12-09']
    mirror = [r for r in mirror if r[0] <= '2026-12-09']
    chk('frozen inputs: ledger + mirror end 2026-12-09 (53 rows)',
        len(led) == 53 and led[-1][0] == '2026-12-09'
        and len(mirror) == 53 and mirror[-1][0] == '2026-12-09',
        (len(led), led[-1:] , len(mirror), mirror[-1:]))

    def _freeze_tree(tmp):
        # ledger.js: drop 4-field rows after the freeze.
        lp = os.path.join(tmp, 'assets/js/ledger.js')
        text = open(lp).read()
        text = LEDGER_4.sub(
            lambda m: m.group(0) if m.group(1) <= '2026-12-09' else '',
            text)
        # Removing a row leaves its trailing comma/line; collapse the
        # blank lines and any ',,' or '[,' the removal created.
        text = re.sub(r'\n[ \t]*,', '\n', text)
        text = re.sub(r',\s*,', ',', text)
        text = re.sub(r'\[\s*,', '[', text)
        # The frozen last row keeps its trailing comma and blank
        # lines where rows were removed; the tool's list-end finder
        # needs "last row\n  ]\n};" exactly.
        text = re.sub(r'(\]),?\s*\n\s*\]\n\};', r'\1\n  ]\n};', text)
        open(lp, 'w').write(text)
        # mirror + schedule CSVs: December/frozen rows only.
        mp = os.path.join(tmp, 'assets/data/strc_dividends_applied.csv')
        lines = open(mp).read().splitlines()
        open(mp, 'w').write('\n'.join(
            [lines[0]] + [ln for ln in lines[1:]
                          if ln.split(',')[0] <= '2026-12-09']) + '\n')
        sp = os.path.join(tmp, 'assets/data/strc_declared_schedule.csv')
        lines = open(sp).read().splitlines()
        open(sp, 'w').write('\n'.join(
            [lines[0]] + [ln for ln in lines[1:]
                          if ln.startswith('2026-12-')]) + '\n')
        # compare.js + recap pages: drop 3-field entries after the
        # freeze (ex date == record date for these rows), with the
        # comma that precedes each entry.
        entry3 = re.compile(
            r",?\['(\d{4}-\d\d-\d\d)','\d{4}-\d\d-\d\d',[\d.]+\]")
        for path in [os.path.join(tmp, 'assets/js/compare.js')] + \
                sorted(glob.glob(os.path.join(tmp, 'recap', '20*',
                                              'index.html'))):
            if not os.path.exists(path):
                continue
            text = open(path).read()
            if 'strc:[[' not in text:
                continue
            text = entry3.sub(
                lambda m: m.group(0) if m.group(1) <= '2026-12-09' else '',
                text)
            open(path, 'w').write(text)

    def _temp_tree():
        tmp = tempfile.mkdtemp(prefix='strc-yahoo-')
        for sub in ('assets/js', 'assets/data', 'recap'):
            os.makedirs(os.path.join(tmp, sub), exist_ok=True)
        for f in ('assets/js/ledger.js', 'assets/js/compare.js',
                  'assets/data/strc_dividends_applied.csv',
                  'assets/data/strc_declared_schedule.csv'):
            shutil.copy2(os.path.join(repo, f), os.path.join(tmp, f))
        shutil.copytree(os.path.join(repo, 'recap'),
                        os.path.join(tmp, 'recap'), dirs_exist_ok=True)
        _freeze_tree(tmp)
        return tmp

    # (7) the Yahoo advisory cross-check, end to end on a temp copy
    # with a fixture Yahoo chart JSON (deterministic, no network). The
    # schedule drives the append; Yahoo only verifies the amount. With
    # a Dec 10 event of $0.03 and --today 2026-12-10, the tool appends
    # Dec 10 (pay Dec 11, $0.03) to the lists and the mirror.
    D = _dt.date
    try:
        tmp = _temp_tree()
        fx = os.path.join(tmp, 'yahoo.json')
        with open(fx, 'w') as f:
            _json.dump(_yahoo_fixture({D(2026, 12, 10): 0.03}), f)
        r = subprocess.run([sys.executable, tool, '--repo', tmp,
                            '--yahoo-file', fx, '--today', '2026-12-10'],
                           capture_output=True, text=True, timeout=60)
        chk('Yahoo advisory present: schedule appends Dec 10 (temp copy)',
            r.returncode == 0, (r.stdout + r.stderr).strip()[:200])
        if r.returncode == 0:
            led3 = LEDGER_4.findall(
                open(os.path.join(tmp, 'assets/js/ledger.js')).read())
            chk('appended ledger ends Dec 10 at 0.03 (pay Dec 11)',
                len(led3) == len(led) + 1 and
                led3[-1] == ('2026-12-10', '2026-12-10', '2026-12-11', '0.03'),
                led3[-1:])
            csv3 = read_csv(os.path.join(
                tmp, 'assets/data/strc_dividends_applied.csv'))
            chk('appended mirror CSV gains Dec 10 too',
                len(csv3) == len(mirror) + 1 and csv3[-1][0] == '2026-12-10',
                csv3[-1:])
            cmp3_text = open(os.path.join(tmp, 'assets/js/compare.js')).read()
            if strc_autoadd.is_derived_compare(cmp3_text):
                chk('derived compare.js untouched by the append',
                    cmp3_text == open(os.path.join(
                        repo, 'assets/js/compare.js')).read())
            else:
                cmp3 = list3(os.path.join(tmp, 'assets/js/compare.js'))
                chk('appended compare.js == appended ledger',
                    cmp3 == [(e, p, float(x)) for _, e, p, x in led3])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # (8) the amount-jump guard, end to end: the Dec 10 event of $0.06
    # is exactly 2x the scheduled $0.03 for Dec 10, and the Dec 15
    # event of $0.02 is exactly half the scheduled $0.04 for Dec 15 —
    # both trip, the tool holds (rc 1), warns, and the ledger is
    # unchanged.
    for amt, day, today, label in (
            (0.06, D(2026, 12, 10), '2026-12-10',
             'exactly 2x ($0.06 vs $0.03)'),
            (0.02, D(2026, 12, 15), '2026-12-15',
             'exactly half ($0.02 vs $0.04)')):
        try:
            tmp = _temp_tree()
            fx = os.path.join(tmp, 'yahoo.json')
            with open(fx, 'w') as f:
                _json.dump(_yahoo_fixture({day: amt}), f)
            r = subprocess.run([sys.executable, tool, '--repo', tmp,
                                '--yahoo-file', fx, '--today', today],
                               capture_output=True, text=True, timeout=60)
            led4 = LEDGER_4.findall(
                open(os.path.join(tmp, 'assets/js/ledger.js')).read())
            chk('amount jump %s trips the guard, ledger unchanged' % label,
                r.returncode == 1 and led4 == led and
                'is >= 2x or <= half' in r.stderr,
                (r.stdout + r.stderr).strip()[:200])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # (9) the schedule loader + the derive pure function.
    hol = strc_autoadd.load_holidays()
    sched = strc_autoadd.read_schedule(
        os.path.join(repo, 'assets/data/strc_declared_schedule.csv'), hol)
    # Frozen December schedule (see _freeze_tree): the live file now
    # also carries January (62 dates); these checks pin December.
    sched = {d: v for d, v in sched.items()
             if d.year == 2026 and d.month == 12}
    chk('December schedule loads: 31 dates, $1.00 total, $0.04 on 3/6/9/12/15/23/31',
        len(sched) == 31 and
        sum(int(round(float(v[0]) * 100)) for v in sched.values()) == 100 and
        all(sched[D(2026, 12, d)][0] == '0.04'
            for d in (3, 6, 9, 12, 15, 23, 31)) and
        all(sched[D(2026, 12, d)][0] == '0.03'
            for d in range(1, 32) if d not in (3, 6, 9, 12, 15, 23, 31)) and
        all(sched[D(2026, 12, d)][1] == '2026-12-07' for d in (4, 5, 6)) and
        sched[D(2026, 12, 31)][1] == '2027-01-04',
        'dates: %d' % len(sched))
    # (b) the Dec 4-6 bundle: schedule 0.03/0.03/0.04 = $0.10, so a Yahoo
    # Dec 4 event of $0.10 does NOT trip the guard, and the tool writes
    # Dec 5 at 0.03 and Dec 6 at 0.04.
    rows_b, warns_b, held_b = strc_autoadd.derive_schedule_rows(
        [('2026-12-04', '2026-12-04', '2026-12-07', '0.03')],
        sched, {D(2026, 12, 4): 0.10, D(2026, 12, 6): 0.04}, hol)
    chk('Dec 4-6 bundle: $0.10 event matches the scheduled sum, writes Dec 5 at 0.03 and Dec 6 at 0.04',
        held_b is None and rows_b == [
            ('2026-12-05', '2026-12-05', '2026-12-07', '0.03'),
            ('2026-12-06', '2026-12-06', '2026-12-07', '0.04')],
        (rows_b, warns_b, held_b))
    # (c) missing-date hold: a gap in the schedule, and the month boundary.
    sched_gap = {d: v for d, v in sched.items() if d != D(2026, 12, 5)}
    rows_g, warns_g, held_g = strc_autoadd.derive_schedule_rows(
        [('2026-12-04', '2026-12-04', '2026-12-07', '0.03')],
        sched_gap, {D(2026, 12, 6): 0.04}, hol)
    chk('missing-date hold: schedule gap (Dec 5) writes nothing',
        rows_g == [] and held_g == 'missing' and
        any('schedule missing rate for 2026-12-05' in w for w in warns_g),
        (rows_g, warns_g, held_g))
    rows_m, warns_m, held_m = strc_autoadd.derive_schedule_rows(
        [('2026-12-29', '2026-12-29', '2026-12-30', '0.03'),
         ('2026-12-30', '2026-12-30', '2026-12-31', '0.03')],
        sched, {D(2026, 12, 31): 0.03, D(2027, 1, 1): 0.03, D(2027, 1, 2): 0.03},
        hol)
    chk('month boundary hold: mirror ends Dec 30, declared Jan 2 — nothing written, new-month warning',
        rows_m == [] and held_m == 'missing' and
        any('new month' in w for w in warns_m), (rows_m, warns_m, held_m))
    # (d) exact 2x failing, at the derive level.
    rows_x, warns_x, held_x = strc_autoadd.derive_schedule_rows(
        [('2026-12-04', '2026-12-04', '2026-12-07', '0.03')],
        sched, {D(2026, 12, 4): 0.20, D(2026, 12, 6): 0.04}, hol)
    chk('exact 2x failing: Yahoo $0.20 vs scheduled $0.10 trips the guard',
        rows_x == [] and held_x == 'guard', (rows_x, warns_x, held_x))
    # (e) declared-through is the payment coverage end, not the max event
    # date — the live Dec 8 stall: Yahoo posts ONE event per payment, so
    # the real feed has no Dec 5 or Dec 6 event, only Dec 4 ($0.10,
    # covering Dec 4+5+6). The old max-event-date rule read that as
    # declared-through Dec 4 and derived nothing; the coverage end
    # (Dec 6) derives Dec 5 and Dec 6.
    rows_e, warns_e, held_e = strc_autoadd.derive_schedule_rows(
        [('2026-12-04', '2026-12-04', '2026-12-07', '0.03')],
        sched, {D(2026, 12, 4): 0.10}, hol)
    chk('coverage-end rule: lone Dec 4 event ($0.10) declares through Dec 6, writes Dec 5+6',
        held_e is None and rows_e == [
            ('2026-12-05', '2026-12-05', '2026-12-07', '0.03'),
            ('2026-12-06', '2026-12-06', '2026-12-07', '0.04')],
        (rows_e, warns_e, held_e))
    # (f) the live Dec 8 case: Dec 4 + Dec 7 events, mirror ends Dec 4.
    rows_f, warns_f, held_f = strc_autoadd.derive_schedule_rows(
        [('2026-12-04', '2026-12-04', '2026-12-07', '0.03')],
        sched, {D(2026, 12, 4): 0.10, D(2026, 12, 7): 0.03}, hol)
    chk('live Dec 8 case: Dec 4+Dec 7 events write Dec 5, 6 and 7',
        held_f is None and rows_f == [
            ('2026-12-05', '2026-12-05', '2026-12-07', '0.03'),
            ('2026-12-06', '2026-12-06', '2026-12-07', '0.04'),
            ('2026-12-07', '2026-12-07', '2026-12-08', '0.03')],
        (rows_f, warns_f, held_f))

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
        # no node: the strc-list tail check; a derived compare.js has no
        # literal list, so there is no tail to check
        return (bool(re.search(r"strc:\[\[.*?\]\]\};", text, re.S))
                if 'strc:[[' in text else True)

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
        pay10 = strc_autoadd.next_session(nxt10, strc_autoadd.load_holidays())
        _sched10 = strc_autoadd.read_schedule(
            os.path.join(repo, 'assets/data/strc_declared_schedule.csv'),
            strc_autoadd.load_holidays())
        with open(os.path.join(tmp, 'assets/data/strc_dividends_applied.csv'),
                  'a') as f:
            f.write('%s,%s,%s,%s\n' % (nxt10, nxt10, pay10, _sched10[nxt10][0]))
        r = subprocess.run([sys.executable, tool, '--repo', tmp,
                            '--today', led[-1][0]],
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

    # (11) a Yahoo 0.05 day never changes the written rate. Dec 10 at
    # $0.05 is inside the jump guard's band (not 2x or half the scheduled
    # $0.03 for Dec 10), so the guard does NOT trip — but the
    # written rate must still be the schedule's $0.03, never Yahoo's $0.05.
    # Dec 11 has no Yahoo event at all: it is appended from the schedule
    # alone, at $0.03.
    try:
        tmp = _temp_tree()
        fx = os.path.join(tmp, 'yahoo.json')
        with open(fx, 'w') as f:
            _json.dump(_yahoo_fixture({D(2026, 12, 10): 0.05}), f)
        r = subprocess.run([sys.executable, tool, '--repo', tmp,
                            '--yahoo-file', fx, '--today', '2026-12-11'],
                           capture_output=True, text=True, timeout=60)
        chk('Yahoo 0.05 day appends at the schedule rate, not 0.05 (temp copy)',
            r.returncode == 0, (r.stdout + r.stderr).strip()[:200])
        if r.returncode == 0:
            led5 = LEDGER_4.findall(
                open(os.path.join(tmp, 'assets/js/ledger.js')).read())
            chk('appended ledger ends Dec 10 at 0.03, Dec 11 at 0.03, never 0.05',
                len(led5) == len(led) + 2 and
                led5[-2] == ('2026-12-10', '2026-12-10', '2026-12-11', '0.03') and
                led5[-1] == ('2026-12-11', '2026-12-11', '2026-12-14', '0.03'),
                led5[-2:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # (12) the alert path, offline with a stubbed opener: disabled
    # outside the workflow context (no network), dedup by title, creates
    # once, and any failure is non-fatal.
    class _FakeResp:
        def __init__(self, payload):
            self._payload = payload

        def read(self):
            return _json.dumps(self._payload).encode()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def _fake_opener(calls, open_issues, fail=False):
        def opener(req, timeout=30):
            calls.append((req.get_method(), req.full_url, req.data))
            if fail:
                raise RuntimeError('network down')
            if req.get_method() == 'GET':
                return _FakeResp(open_issues)
            return _FakeResp({'number': 123})
        return opener

    _saved_env = {k: os.environ.get(k) for k in
                  ('GITHUB_ACTIONS', 'GH_TOKEN', 'GITHUB_TOKEN', 'GITHUB_REPOSITORY')}
    try:
        # (12a) outside the workflow context: disabled, no network.
        for k in _saved_env:
            os.environ.pop(k, None)
        calls = []
        created, note = strc_autoadd.open_github_issue(
            'STRC auto-add HOLD: test', 'body',
            opener=_fake_opener(calls, []))
        chk('alert disabled outside the workflow context (no network)',
            created is False and calls == [] and 'not in the workflow' in note,
            (created, note, calls))
        # (12b) dedup: an already-open issue with the same title is left alone.
        os.environ['GITHUB_ACTIONS'] = 'true'
        os.environ['GITHUB_TOKEN'] = 'fake'
        os.environ['GITHUB_REPOSITORY'] = 'owner/repo'
        calls = []
        created, note = strc_autoadd.open_github_issue(
            'STRC auto-add HOLD: test', 'body',
            opener=_fake_opener(calls, [{'title': 'STRC auto-add HOLD: test',
                                         'number': 7}]))
        chk('alert dedups by title (already-open issue left alone)',
            created is False and len(calls) == 1 and
            calls[0][0] == 'GET' and 'already exists' in note,
            (created, note, calls))
        # (12c) creates once when no matching open issue exists.
        calls = []
        created, note = strc_autoadd.open_github_issue(
            'STRC auto-add HOLD: test', 'body',
            opener=_fake_opener(calls, []))
        chk('alert creates the issue when none is open',
            created is True and len(calls) == 2 and
            calls[1][0] == 'POST' and
            _json.loads(calls[1][2])['title'] == 'STRC auto-add HOLD: test' and
            'opened issue #123' in note,
            (created, note, calls))
        # (12c2) GH_TOKEN fallback when GITHUB_TOKEN is unset; token never logged.
        os.environ.pop('GITHUB_TOKEN', None)
        os.environ['GH_TOKEN'] = 'gh-secret-token-xyz'
        calls = []
        created, note = strc_autoadd.open_github_issue(
            'STRC auto-add HOLD: test', 'body',
            opener=_fake_opener(calls, []))
        chk('alert uses GH_TOKEN when GITHUB_TOKEN is unset and never leaks token',
            created is True and len(calls) == 2 and 'gh-secret-token-xyz' not in note,
            (created, note, calls))
        os.environ.pop('GH_TOKEN', None)
        os.environ['GITHUB_TOKEN'] = 'fake'
        # (12d) any alert failure is non-fatal.
        calls = []
        created, note = strc_autoadd.open_github_issue(
            'STRC auto-add HOLD: test', 'body',
            opener=_fake_opener(calls, [], fail=True))
        chk('alert failure is non-fatal (returns False, never raises)',
            created is False and 'alert failed' in note,
            (created, note))
    finally:
        for k, v in _saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    # (13) the schedule drives the append with no Yahoo at all (Dec 9,
    # 2026: the old code passed green with Dec 8 undeclared because the
    # Yahoo fetch was skipped). On a temp copy, --today 2026-12-10 and
    # no --yahoo-file/--fetch-yahoo appends Dec 10 from the schedule.
    try:
        tmp = _temp_tree()
        r = subprocess.run([sys.executable, tool, '--repo', tmp,
                            '--today', '2026-12-10'],
                           capture_output=True, text=True, timeout=60)
        chk('schedule-driven append with no Yahoo (temp copy)',
            r.returncode == 0, (r.stdout + r.stderr).strip()[:200])
        if r.returncode == 0:
            led6 = LEDGER_4.findall(
                open(os.path.join(tmp, 'assets/js/ledger.js')).read())
            chk('schedule appends Dec 10 at 0.03 (pay Dec 11) without Yahoo',
                len(led6) == len(led) + 1 and
                led6[-1] == ('2026-12-10', '2026-12-10', '2026-12-11', '0.03'),
                led6[-1:])
            csv6 = read_csv(os.path.join(
                tmp, 'assets/data/strc_dividends_applied.csv'))
            chk('schedule append gains the mirror CSV too',
                len(csv6) == len(mirror) + 1 and csv6[-1][0] == '2026-12-10',
                csv6[-1:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # (14) fail loudly on a missing declared row.
    # (14a) end to end: a guard trip alerts and exits 1, and the run
    # never logs "up to date".
    try:
        tmp = _temp_tree()
        fx = os.path.join(tmp, 'yahoo.json')
        with open(fx, 'w') as f:
            _json.dump(_yahoo_fixture({D(2026, 12, 10): 0.06}), f)
        r = subprocess.run([sys.executable, tool, '--repo', tmp,
                            '--yahoo-file', fx, '--today', '2026-12-10'],
                           capture_output=True, text=True, timeout=60)
        led7 = LEDGER_4.findall(
            open(os.path.join(tmp, 'assets/js/ledger.js')).read())
        chk('guard trip alerts, exits 1, never logs up to date',
            r.returncode == 1 and led7 == led and
            'alert' in r.stderr and 'up to date' not in r.stdout,
            (r.stdout + r.stderr).strip()[:200])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # (14b) the due_pending pure function: Dec 9 is pending when the
    # ledger ends Dec 8 and nothing is about to write it; it clears
    # once the row is in the ledger, or in the write set.
    _led8 = led[:-1]  # ledger through Dec 8
    _pend = strc_autoadd.due_pending(sched, _led8, set(), D(2026, 12, 9))
    chk('due_pending: Dec 9 pending when ledger ends Dec 8',
        _pend == ['2026-12-09'], _pend)
    chk('due_pending: clears when Dec 9 is about to be written',
        strc_autoadd.due_pending(sched, _led8, {'2026-12-09'},
                                 D(2026, 12, 9)) == [])
    chk('due_pending: nothing pending when the ledger is current',
        strc_autoadd.due_pending(sched, led, set(), D(2026, 12, 9)) == [])
    # (14c) the derive_due_rows pure function: due rows come from the
    # schedule through today; a gap holds; a today past the schedule's
    # last date holds as a new-month schedule is needed.
    _rows_d, _warns_d, _held_d = strc_autoadd.derive_due_rows(
        sched, D(2026, 12, 7), D(2026, 12, 9), hol)
    chk('derive_due_rows: ledger ends Dec 7, today Dec 9 -> Dec 8 + Dec 9',
        _held_d is None and _rows_d == [
            ('2026-12-08', '2026-12-08', '2026-12-09', '0.03'),
            ('2026-12-09', '2026-12-09', '2026-12-10', '0.04')],
        (_rows_d, _warns_d, _held_d))
    _sched_gap2 = {d: v for d, v in sched.items() if d != D(2026, 12, 8)}
    _rows_g2, _warns_g2, _held_g2 = strc_autoadd.derive_due_rows(
        _sched_gap2, D(2026, 12, 7), D(2026, 12, 9), hol)
    chk('derive_due_rows: schedule gap (Dec 8) holds, writes nothing',
        _rows_g2 == [] and _held_g2 == 'missing' and
        any('schedule missing rate for 2026-12-08' in w for w in _warns_g2),
        (_rows_g2, _warns_g2, _held_g2))
    # Review fix (Dec 9, Portfolio #1): today past the schedule's last
    # date is a RUN-OUT, not a hold — nothing to derive past the end,
    # held stays None, and schedule_ended() carries the notice.
    _rows_j, _warns_j, _held_j = strc_autoadd.derive_due_rows(
        sched, D(2026, 12, 31), D(2027, 1, 1), hol)
    chk('derive_due_rows: today past the schedule end is not a hold',
        _rows_j == [] and _held_j is None and _warns_j == [],
        (_rows_j, _warns_j, _held_j))
    _rows_k, _warns_k, _held_k = strc_autoadd.derive_due_rows(
        sched, D(2026, 12, 29), D(2027, 1, 2), hol)
    chk('derive_due_rows: run-out still derives the declared Dec 30 + 31',
        _held_k is None and [r[0] for r in _rows_k] == ['2026-12-30', '2026-12-31'],
        (_rows_k, _warns_k, _held_k))
    _sched_gap3 = {d: v for d, v in sched.items() if d != D(2026, 12, 30)}
    _rows_g3, _warns_g3, _held_g3 = strc_autoadd.derive_due_rows(
        _sched_gap3, D(2026, 12, 29), D(2027, 1, 2), hol)
    chk('derive_due_rows: a gap inside the schedule still holds past the end',
        _rows_g3 == [] and _held_g3 == 'missing', (_rows_g3, _warns_g3, _held_g3))
    chk('schedule_ended: None on the last schedule day',
        strc_autoadd.schedule_ended(sched, max(sched)) is None)
    _end_msg = strc_autoadd.schedule_ended(sched, D(2027, 1, 2))
    chk('schedule_ended: notice on 2 Jan 2027 names the schedule end',
        _end_msg and 'ends %s' % max(sched) in _end_msg and 'still publishes' in _end_msg, _end_msg)

    # (14d) simulate 2 Jan 2027 end to end (temp copy): the schedule ends
    # at the 31 Dec record. The run appends every declared row through
    # 31 Dec, prints a ::warning::, opens the deduped run-out issue (title
    # names only the schedule end, so it is the same every night), and
    # exits 0 — the recap step publishes.
    import io, contextlib
    try:
        tmp = _temp_tree()
        _issues = []
        _orig_open = strc_autoadd.open_github_issue
        strc_autoadd.open_github_issue = lambda t, b, **k: (_issues.append(t) or (True, 'opened issue #1'))
        _out, _err = io.StringIO(), io.StringIO()
        try:
            with contextlib.redirect_stdout(_out), contextlib.redirect_stderr(_err):
                _rc = strc_autoadd.main(['--repo', tmp, '--today', '2027-01-02'])
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                _rc2 = strc_autoadd.main(['--repo', tmp, '--today', '2027-01-03'])
        finally:
            strc_autoadd.open_github_issue = _orig_open
        _ledj = LEDGER_4.findall(open(os.path.join(tmp, 'assets/js/ledger.js')).read())
        chk('2 Jan 2027: run-out exits 0 (recap publishes)', _rc == 0,
            (_out.getvalue() + _err.getvalue())[-300:])
        chk('2 Jan 2027: ledger ends at the 31 Dec declared record',
            _ledj and _ledj[-1][0] == max(sched).isoformat() and
            len(_ledj) == len(led) + sum(1 for d in sched if d.isoformat() > led[-1][0]),
            _ledj[-1:])
        chk('2 Jan 2027: ::warning:: printed for the run-out',
            '::warning::strc auto-add: declared schedule ends %s' % max(sched) in _out.getvalue(),
            _out.getvalue()[-300:])
        chk('2 Jan 2027: run-out issue opened, title stable night to night',
            len(_issues) == 2 and _issues[0] == _issues[1] and
            _issues[0] == "STRC auto-add: declared schedule ends %s — add the next month's rates" % max(sched),
            _issues)
        chk('3 Jan 2027: the next night also exits 0', _rc2 == 0, _rc2)
        with contextlib.redirect_stdout(io.StringIO()) as _o3, contextlib.redirect_stderr(io.StringIO()):
            _rc3 = strc_autoadd.main(['--repo', tmp, '--dry-run', '--today', '2027-01-01'])
        chk('1 Jan 2027 dry run (ledger current to 31 Dec): exits 0 with the ::warning::',
            _rc3 == 0 and '::warning::strc auto-add: declared schedule ends' in _o3.getvalue(), (_rc3, _o3.getvalue()[-200:]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # (14e) 2 Jan 2027 with a declared row due but missing (a gap at
    # 30 Dec): still fails loudly — exit 1, nothing written.
    try:
        tmp = _temp_tree()
        _sp = os.path.join(tmp, 'assets/data/strc_declared_schedule.csv')
        _sl = open(_sp).read().splitlines()
        # dropping one row breaks the month-sum validation (loud failure
        # by design); either way the run must exit 1 and write nothing.
        open(_sp, 'w').write('\n'.join(ln for ln in _sl if not ln.startswith('2026-12-30,')) + '\n')
        r = subprocess.run([sys.executable, tool, '--repo', tmp, '--today', '2027-01-02'],
                           capture_output=True, text=True, timeout=60)
        _ledg = LEDGER_4.findall(open(os.path.join(tmp, 'assets/js/ledger.js')).read())
        chk('2 Jan 2027 with a declared row missing: exits 1, writes nothing',
            r.returncode == 1 and _ledg == led and '::warning::strc auto-add: declared schedule ends' not in r.stdout,
            (r.stdout + r.stderr).strip()[-300:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # (14f) 2 Jan 2027 with a guard trip on a due date still fails loudly.
    try:
        tmp = _temp_tree()
        fx = os.path.join(tmp, 'yahoo.json')
        with open(fx, 'w') as f:
            _json.dump(_yahoo_fixture({D(2026, 12, 10): 0.06}), f)
        r = subprocess.run([sys.executable, tool, '--repo', tmp,
                            '--yahoo-file', fx, '--today', '2027-01-02'],
                           capture_output=True, text=True, timeout=60)
        _ledf = LEDGER_4.findall(open(os.path.join(tmp, 'assets/js/ledger.js')).read())
        chk('2 Jan 2027 with a guard trip: exits 1, writes nothing',
            r.returncode == 1 and _ledf == led and '>= 2x or <= half' in r.stderr,
            (r.stdout + r.stderr).strip()[-300:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # (15) the mirror backfill: on a temp copy whose mirror CSV lacks a
    # row the ledger already has (the Dec 5–7 hand-add case), the tool
    # backfills that row into the mirror — verified against the schedule
    # first — without touching the ledger.
    try:
        tmp = _temp_tree()
        _csv_path = os.path.join(tmp,
                                 'assets/data/strc_dividends_applied.csv')
        _lines = open(_csv_path).read().splitlines()
        _kept = [ln for ln in _lines if not ln.startswith('2026-12-09,')]
        assert len(_kept) == len(_lines) - 1, _lines[-3:]
        open(_csv_path, 'w').write('\n'.join(_kept) + '\n')
        r = subprocess.run([sys.executable, tool, '--repo', tmp,
                            '--today', '2026-12-09'],
                           capture_output=True, text=True, timeout=60)
        chk('mirror backfill runs clean (temp copy)',
            r.returncode == 0, (r.stdout + r.stderr).strip()[:200])
        if r.returncode == 0:
            _csv8 = read_csv(_csv_path)
            _led8b = LEDGER_4.findall(
                open(os.path.join(tmp, 'assets/js/ledger.js')).read())
            chk('mirror backfill restores Dec 9 to the mirror CSV',
                len(_csv8) == len(mirror) and _csv8[-1] == (
                    '2026-12-09', '2026-12-09', '2026-12-10', '0.04'),
                _csv8[-1:])
            chk('mirror backfill leaves the ledger untouched',
                _led8b == led)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print('STRC-LEDGER %d checks, %d FAIL' % (n[0], len(fails)))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
