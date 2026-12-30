#!/usr/bin/env python3
"""Tests for tools/screener_daily.py — daily closes for the screener
Bollinger Weekly/Daily switch. Fixture-based, no network.

Run: python3 tests/test_screener_daily.py
"""
import json, os, sys, tempfile, unittest, datetime as dt

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
import screener_daily as sd

# TSLA, Jan 2-30 2026: 20 sessions. Last session of each week matches
# the shipped weekly close for that week (438.07 / 445.01 / 437.50 /
# 449.06 / 430.41). Jan 19 is MLK Day (no session).
TSLA_ROWS = [
    ('2026-01-02', 438.07), ('2026-01-05', 440.00), ('2026-01-06', 442.50),
    ('2026-01-07', 441.00), ('2026-01-08', 443.25), ('2026-01-09', 445.01),
    ('2026-01-12', 446.00), ('2026-01-13', 444.00), ('2026-01-14', 440.00),
    ('2026-01-15', 438.00), ('2026-01-16', 437.50),
    ('2026-01-20', 442.00), ('2026-01-21', 445.00), ('2026-01-22', 447.50),
    ('2026-01-23', 449.06),
    ('2026-01-26', 447.00), ('2026-01-27', 444.00), ('2026-01-28', 438.00),
    ('2026-01-29', 433.00), ('2026-01-30', 430.41),
]
TSLA_WEEKS = [
    {'monday': '2025-12-29', 'sunday': '2026-01-04', 'close': 438.07},
    {'monday': '2026-01-05', 'sunday': '2026-01-11', 'close': 445.01},
    {'monday': '2026-01-12', 'sunday': '2026-01-18', 'close': 437.50},
    {'monday': '2026-01-19', 'sunday': '2026-01-25', 'close': 449.06},
    {'monday': '2026-01-26', 'sunday': '2026-02-01', 'close': 430.41},
]
NOW = '2026-01-30T17:00:00-05:00'  # Friday, after the 16:15 ET final cutoff


def rows(pairs):
    return [{'date': d, 'close': c} for d, c in pairs]


class TestStockBuild(unittest.TestCase):
    def test_tsla_doc_shape(self):
        closes = sd.closes_from_fixture_rows('TSLA', rows(TSLA_ROWS))
        doc, mism = sd.build_doc('TSLA', closes, NOW, TSLA_WEEKS)
        self.assertEqual(mism, [])
        self.assertEqual(doc['asOf'], '2026-01-30')
        self.assertEqual(doc['unit'], 'usd')
        self.assertEqual(doc['basis'], 'launch')
        self.assertEqual(doc['firstSession'], '2026-01-02')
        self.assertEqual(len(doc['days']), 20)
        self.assertEqual(doc['days'][0], {'date': '2026-01-02', 'close': 438.07})
        self.assertEqual(doc['days'][-1], {'date': '2026-01-30', 'close': 430.41})
        # Dates strictly ascending, all closes finite and positive.
        dates = [r['date'] for r in doc['days']]
        self.assertEqual(dates, sorted(dates))
        self.assertTrue(all(isinstance(r['close'], float) and r['close'] > 0 for r in doc['days']))

    def test_tsla_before_cutoff_excludes_today(self):
        # 15:00 ET on Friday 30 Jan: today is not final, so asOf is 29 Jan.
        closes = sd.closes_from_fixture_rows('TSLA', rows(TSLA_ROWS))
        doc, _ = sd.build_doc('TSLA', closes, '2026-01-30T15:00:00-05:00', TSLA_WEEKS)
        self.assertEqual(doc['asOf'], '2026-01-29')
        self.assertEqual(len(doc['days']), 19)

    def test_stock_weekly_mismatch_is_hard_error(self):
        # Mismatch on a completed prior week (16 Jan, week of 12 Jan),
        # not the in-progress week containing NOW (30 Jan).
        bad = [('2026-01-16', 438.00)] + [p for p in TSLA_ROWS if p[0] != '2026-01-16']
        closes = sd.closes_from_fixture_rows('TSLA', rows(bad))
        with self.assertRaises(RuntimeError) as cm:
            sd.build_doc('TSLA', closes, NOW, TSLA_WEEKS)
        self.assertIn('weekly-consistency', str(cm.exception))
        self.assertIn('2026-01-12', str(cm.exception))

    def test_in_progress_week_mismatch_is_skipped(self):
        # NOW is Friday 30 Jan, still inside the week of 26 Jan.
        # A desk-intraday weekly close that does not match the official
        # daily bar on 30 Jan must not fail the build.
        bad = [('2026-01-30', 431.00)] + [p for p in TSLA_ROWS if p[0] != '2026-01-30']
        closes = sd.closes_from_fixture_rows('TSLA', rows(bad))
        doc, mism = sd.build_doc('TSLA', closes, NOW, TSLA_WEEKS)
        self.assertEqual(mism, [])
        self.assertEqual(doc['asOf'], '2026-01-30')
        self.assertEqual(doc['days'][-1], {'date': '2026-01-30', 'close': 431.00})

    def test_missing_session_is_hard_error(self):
        short = [p for p in TSLA_ROWS if p[0] != '2026-01-14']
        closes = sd.closes_from_fixture_rows('TSLA', rows(short))
        with self.assertRaises(RuntimeError) as cm:
            sd.build_doc('TSLA', closes, NOW, TSLA_WEEKS)
        self.assertIn('missing 1 completed session', str(cm.exception))

    def test_short_doc_builds_under_20_days(self):
        # Fewer than 20 closes is NOT an error: the daily file is still
        # written (it grows daily), and the JS draws no bands until 20
        # daily closes are available. 11 sessions, Jan 2-16.
        closes = sd.closes_from_fixture_rows('TSLA', rows(TSLA_ROWS[:11]))
        doc, mism = sd.build_doc('TSLA', closes, '2026-01-16T17:00:00-05:00', TSLA_WEEKS)
        self.assertEqual(mism, [])
        self.assertEqual(len(doc['days']), 11)
        self.assertEqual(doc['asOf'], '2026-01-16')

    def test_spcx_listing_basis(self):
        # SPCX from listing (12 Jun 2026). 20 sessions, 12 Jun - 13 Jul.
        # 19 Jun and 3 Jul are NYSE holidays (not sessions). The last
        # session of each week matches that week's close.
        pairs = [
            ('2026-06-12', 160.95),
            ('2026-06-15', 162.00), ('2026-06-16', 161.00), ('2026-06-17', 163.50),
            ('2026-06-18', 164.00),
            ('2026-06-22', 159.00), ('2026-06-23', 160.00), ('2026-06-24', 161.00),
            ('2026-06-25', 162.00), ('2026-06-26', 165.25),
            ('2026-06-29', 166.00), ('2026-06-30', 167.00), ('2026-07-01', 168.00),
            ('2026-07-02', 169.00),
            ('2026-07-06', 171.00), ('2026-07-07', 172.00), ('2026-07-08', 173.50),
            ('2026-07-09', 174.00), ('2026-07-10', 175.25),
            ('2026-07-13', 176.00),
        ]
        self.assertEqual(len(pairs), 20)
        weeks = [
            {'monday': '2026-06-08', 'sunday': '2026-06-14', 'close': 160.95},
            {'monday': '2026-06-15', 'sunday': '2026-06-21', 'close': 164.00},
            {'monday': '2026-06-22', 'sunday': '2026-06-28', 'close': 165.25},
            {'monday': '2026-06-29', 'sunday': '2026-07-05', 'close': 169.00},
            {'monday': '2026-07-06', 'sunday': '2026-07-12', 'close': 175.25},
            {'monday': '2026-07-13', 'sunday': '2026-07-19', 'close': 176.00},
        ]
        closes = sd.closes_from_fixture_rows('SPCX', rows(pairs))
        doc, mism = sd.build_doc('SPCX', closes, '2026-07-13T17:00:00-05:00', weeks)
        self.assertEqual(mism, [])
        self.assertEqual(doc['basis'], 'listing')
        self.assertEqual(doc['firstSession'], '2026-06-12')
        self.assertEqual(len(doc['days']), 20)


class TestIndicatorBuild(unittest.TestCase):
    def test_gold_mismatch_reported_not_fatal(self):
        # GOLD, Jan 2026. Weekly close for week of 5 Jan is 4320.00 in the
        # fixture weekly list, but the daily close on 9 Jan is 4320.50 —
        # a flagged shipped value. The build must SUCCEED and report it.
        pairs = [
            ('2026-01-02', 4300.00), ('2026-01-05', 4310.00), ('2026-01-06', 4315.00),
            ('2026-01-07', 4312.00), ('2026-01-08', 4318.00), ('2026-01-09', 4320.50),
            ('2026-01-12', 4322.00), ('2026-01-13', 4325.00), ('2026-01-14', 4328.00),
            ('2026-01-15', 4330.00), ('2026-01-16', 4335.00),
            ('2026-01-19', 4336.00), ('2026-01-20', 4340.00), ('2026-01-21', 4342.00),
            ('2026-01-22', 4345.00), ('2026-01-23', 4350.00),
            ('2026-01-26', 4352.00), ('2026-01-27', 4355.00), ('2026-01-28', 4358.00),
            ('2026-01-29', 4360.00),
        ]
        weeks = [
            {'monday': '2025-12-29', 'sunday': '2026-01-04', 'close': 4300.00},
            {'monday': '2026-01-05', 'sunday': '2026-01-11', 'close': 4320.00},
            {'monday': '2026-01-12', 'sunday': '2026-01-18', 'close': 4335.00},
            {'monday': '2026-01-19', 'sunday': '2026-01-25', 'close': 4350.00},
            {'monday': '2026-01-26', 'sunday': '2026-02-01', 'close': 4360.00},
        ]
        closes = sd.closes_from_fixture_rows('GOLD', rows(pairs))
        doc, mism = sd.build_doc('GOLD', closes, NOW, weeks)
        self.assertEqual(len(mism), 1)
        self.assertIn('4320.5', mism[0])
        self.assertIn('4320', mism[0])
        self.assertEqual(len(doc['days']), 20)
        self.assertIn('preserved shipped value', doc['note'])

    def test_us10y_three_decimals(self):
        pairs = [(f'2026-01-{d:02d}', 4.100 + i * 0.001) for i, d in enumerate(
            [2, 5, 6, 7, 8, 9, 12, 13, 14, 15, 16, 20, 21, 22, 23, 26, 27, 28, 29, 30])]
        closes = sd.closes_from_fixture_rows('US10Y', rows(pairs))
        doc, _ = sd.build_doc('US10Y', closes, NOW, [])
        self.assertEqual(doc['unit'], 'pct')
        self.assertTrue(all(abs(c['close'] - round(c['close'], 3)) < 1e-9 for c in doc['days']))

    def test_indicator_in_progress_bar_is_dropped_until_2100_et(self):
        # Yahoo serves today's bar while the session is still trading.
        # GOLD (futures) must not be written as a close until 21:00 ET.
        pairs = [('2026-11-09', 4114.5), ('2026-11-10', 4030.2), ('2026-11-11', 4062.0)]
        closes = sd.closes_from_fixture_rows('GOLD', rows(pairs))
        for now in ('2026-11-11T05:15:00-05:00', '2026-11-11T17:59:00-05:00',
                    '2026-11-11T09:30:00Z'):
            doc, _ = sd.build_doc('GOLD', closes, now, [])
            self.assertEqual(doc['asOf'], '2026-11-10', now)
            self.assertEqual(doc['days'][-1], {'date': '2026-11-10', 'close': 4030.2}, now)
        doc, _ = sd.build_doc('GOLD', closes, '2026-11-11T20:59:00-05:00', [])
        self.assertEqual(doc['asOf'], '2026-11-10')
        doc, _ = sd.build_doc('GOLD', closes, '2026-11-11T21:00:00-05:00', [])
        self.assertEqual(doc['asOf'], '2026-11-11')
        self.assertEqual(doc['days'][-1]['close'], 4062.0)

    def test_indicator_next_day_bar_excluded_after_utc_midnight(self):
        # 19:30 ET on 11 Nov is already 12 Nov in UTC; a 12 Nov bar (the
        # next futures session) must not be included.
        pairs = [('2026-11-10', 86.04), ('2026-11-11', 86.91), ('2026-11-12', 87.30)]
        closes = sd.closes_from_fixture_rows('WTI', rows(pairs))
        doc, _ = sd.build_doc('WTI', closes, '2026-11-11T19:30:00-05:00', [])
        self.assertEqual(doc['asOf'], '2026-11-10')
        doc, _ = sd.build_doc('WTI', closes, '2026-11-11T21:00:00-05:00', [])
        self.assertEqual(doc['asOf'], '2026-11-11')
        self.assertEqual([r['date'] for r in doc['days']], ['2026-11-10', '2026-11-11'])

    def test_indicator_rerun_same_day_is_byte_identical(self):
        # A recap rerun before 18:00 ET with a moved in-progress price
        # must produce the same file (so the workflow commits nothing).
        base = [('2026-11-09', 19.92), ('2026-11-10', 19.46)]
        a, _ = sd.build_doc('VIX', sd.closes_from_fixture_rows('VIX', rows(base + [('2026-11-11', 18.64)])), '2026-11-11T05:15:00-05:00', [])
        b, _ = sd.build_doc('VIX', sd.closes_from_fixture_rows('VIX', rows(base + [('2026-11-11', 18.20)])), '2026-11-11T10:40:00-05:00', [])
        self.assertEqual(json.dumps(a, indent=2), json.dumps(b, indent=2))

    def test_indicator_payload_skips_holiday_nulls(self):
        # Null close on a Saturday and on 2026-01-01 (holiday) is skipped;
        # a null close on a weekday is a hard error.
        # Timestamps are UTC midnights: Jan 1 (Thu, holiday), Jan 2 (Fri),
        # Jan 3 (Sat), Jan 5 (Mon).
        payload = {
            'timestamp': [1767225600, 1767312000, 1767398400, 1767571200],
            'indicators': {'quote': [{'close': [None, 100.0, None, 101.0]}]},
        }
        out = sd.closes_from_payload('GOLD', payload, False)
        self.assertEqual(sorted(out), [dt.date(2026, 1, 2), dt.date(2026, 1, 5)])
        bad = {
            'timestamp': [1767312000, 1767571200],
            'indicators': {'quote': [{'close': [100.0, None]}]},
        }
        with self.assertRaises(RuntimeError):
            sd.closes_from_payload('GOLD', bad, False)

    def test_indicator_payload_skips_null_before_first_session(self):
        # PR #15 dropped 2025-12-25 from IND_HOLIDAYS; ^VIX has a null
        # bar on Christmas, and the Yahoo fetch starts 2025-12-20, so
        # the null bar reached the parser and failed every run. A null
        # bar dated before firstSession (2026-01-02) is outside the
        # shipped series and must be skipped, not fail the symbol.
        # Timestamps are UTC midnights: Dec 25 2025 (Thu, null),
        # Jan 1 2026 (Thu, holiday, null), Jan 2 (Fri), Jan 5 (Mon).
        payload = {
            'timestamp': [1766620800, 1767225600, 1767312000, 1767571200],
            'indicators': {'quote': [{'close': [None, None, 100.0, 101.0]}]},
        }
        out = sd.closes_from_payload('VIX', payload, False)
        self.assertEqual(sorted(out), [dt.date(2026, 1, 2), dt.date(2026, 1, 5)])

    def test_indicator_null_close_on_today_before_1800_is_skipped(self):
        # US10Y, 7 Dec 2026: the 08:30 ET prices run failed on a null
        # ^TNX close for today's bar, which Yahoo serves from the
        # early session until it ticks. A null close on today's bar
        # before 18:00 ET — or on a future-dated bar — is skipped,
        # not failed: build_doc never ships an unfinal bar.
        # Timestamps are UTC midnights: Dec 4 (Fri), Dec 7 (Mon),
        # Dec 8 (Tue) 2026.
        payload = {
            'timestamp': [1796342400, 1796601600],
            'indicators': {'quote': [{'close': [4.100, None]}]},
        }
        out = sd.closes_from_payload('US10Y', payload, False, {}, {}, [],
                                     '2026-12-07T08:30:00-05:00')
        self.assertEqual(out, {dt.date(2026, 12, 4): 4.1})
        future = {
            'timestamp': [1796342400, 1796688000],
            'indicators': {'quote': [{'close': [4.100, None]}]},
        }
        out = sd.closes_from_payload('US10Y', future, False, {}, {}, [],
                                     '2026-12-07T08:30:00-05:00')
        self.assertEqual(out, {dt.date(2026, 12, 4): 4.1})

    def test_indicator_null_close_still_fails_on_finished_bar_or_after_1800(self):
        # The skip is narrow: a null on a finished bar, or on today's
        # bar at/after 18:00 ET, still fails loud (after the
        # fallback). With now=None the old behaviour is kept. This
        # is what keeps the recurring WTI/GOLD nightly nulls — which
        # land after 18:00 ET on the just-finished UTC day — failing
        # hard.
        # Timestamps are UTC midnights: Dec 4 (Fri), Dec 7 (Mon) 2026.
        finished = {
            'timestamp': [1796342400, 1796601600],
            'indicators': {'quote': [{'close': [None, 4.100]}]},
        }
        with self.assertRaises(RuntimeError):
            sd.closes_from_payload('US10Y', finished, False, {}, {}, [],
                                   '2026-12-07T08:30:00-05:00')
        today_late = {
            'timestamp': [1796342400, 1796601600],
            'indicators': {'quote': [{'close': [4.100, None]}]},
        }
        for now in ('2026-12-07T18:00:00-05:00', '2026-12-07T19:30:00-05:00'):
            with self.assertRaises(RuntimeError, msg=now):
                sd.closes_from_payload('US10Y', today_late, False, {}, {}, [], now)
        with self.assertRaises(RuntimeError):
            sd.closes_from_payload('US10Y', today_late, False, {}, {}, [])

    def test_stock_payload_null_close_is_hard_error(self):
        payload = {
            'timestamp': [1767312000, 1767398400],
            'indicators': {'quote': [{'close': [100.0, None]}]},
        }
        with self.assertRaises(RuntimeError):
            sd.closes_from_payload('TSLA', payload, True)


class TestMainPassesNow(unittest.TestCase):
    def test_main_without_now_uses_current_clock(self):
        # The live prices run calls the tool with no --now. main()
        # must still pass a real clock to the parser, or the
        # unfinal-null skip would be dead in production. A null on
        # today's bar is skipped before 18:00 ET (run succeeds) and
        # fails the run at/after 18:00 ET. The expectation is read
        # off the same clock the tool uses, so the test is
        # deterministic whenever it runs.
        now_et = sd.parse_now(None)
        today = now_et.date()
        done_today = (now_et.hour, now_et.minute) >= sd.IND_FINAL_HM
        prior = today - dt.timedelta(days=1)
        while prior.weekday() >= 5 or prior.isoformat() in sd.HOLIDAYS:
            prior -= dt.timedelta(days=1)

        def ts(d):
            return int(dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc).timestamp())

        payload = {
            'timestamp': [ts(prior), ts(today)],
            'indicators': {'quote': [{'close': [4.100, None]}]},
        }
        mon = prior - dt.timedelta(days=prior.weekday())
        weeks = [{'monday': mon.isoformat(),
                  'sunday': (mon + dt.timedelta(days=6)).isoformat(),
                  'close': 4.1}]
        orig = sd.fetch_yahoo
        try:
            sd.fetch_yahoo = lambda ysym: payload
            with tempfile.TemporaryDirectory() as td:
                with open(os.path.join(td, 'us10y-weekly.json'), 'w') as f:
                    json.dump({'weeks': weeks, 'asOf': prior.isoformat()}, f)
                rc = sd.main(['--symbol', 'US10Y', '--out-dir', td, '--weekly-dir', td])
                out_path = os.path.join(td, 'ind-daily-us10y.json')
                if done_today:
                    self.assertEqual(rc, 1)
                    self.assertFalse(os.path.exists(out_path))
                else:
                    self.assertEqual(rc, 0)
                    with open(out_path) as f:
                        doc = json.load(f)
                    self.assertEqual(doc['asOf'], prior.isoformat())
                    self.assertEqual([r['date'] for r in doc['days']], [prior.isoformat()])
        finally:
            sd.fetch_yahoo = orig


class TestCheckOnly(unittest.TestCase):
    def test_check_only_roundtrip(self):
        closes = sd.closes_from_fixture_rows('TSLA', rows(TSLA_ROWS))
        doc, _ = sd.build_doc('TSLA', closes, NOW, TSLA_WEEKS)
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, 'stock-daily-TSLA.json'), 'w') as f:
                json.dump(doc, f)
            # Weekly file the tool can read for the consistency check.
            with open(os.path.join(td, 'stock-weekly-TSLA.json'), 'w') as f:
                json.dump({'weeks': TSLA_WEEKS, 'asOf': '2026-01-30'}, f)
            rc = sd.main(['--check-only', '--symbol', 'TSLA',
                          '--out-dir', td, '--weekly-dir', td, '--now', NOW])
            self.assertEqual(rc, 0)


class TestIndStaleCheck(unittest.TestCase):
    def _write(self, td, key, asof):
        with open(os.path.join(td, f'ind-daily-{key}.json'), 'w') as f:
            json.dump({'asOf': asof, 'days': []}, f)

    def test_stale_check_flags_lagging_file(self):
        # VIX at Nov 20 while the other seven are at Nov 23: exactly the
        # silent lag the recap job committed without noticing.
        with tempfile.TemporaryDirectory() as td:
            for k in ('wti', 'gold', 'us10y', 'dia', 'qqq', 'usdcad', 'dxy'):
                self._write(td, k, '2026-11-23')
            self._write(td, 'vix', '2026-11-20')
            self.assertEqual(sd.check_ind_stale(td), ['VIX'])

    def test_stale_check_ok_when_all_agree(self):
        with tempfile.TemporaryDirectory() as td:
            for k in ('wti', 'gold', 'us10y', 'vix', 'dia', 'qqq', 'usdcad', 'dxy'):
                self._write(td, k, '2026-11-23')
            self.assertEqual(sd.check_ind_stale(td), [])

    def test_stale_check_missing_file_counts_as_lagging(self):
        with tempfile.TemporaryDirectory() as td:
            for k in ('wti', 'gold', 'us10y', 'dia', 'qqq', 'usdcad', 'dxy'):
                self._write(td, k, '2026-11-23')
            self.assertEqual(sd.check_ind_stale(td), ['VIX'])

    def test_stale_check_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as td:
            for k in ('wti', 'gold', 'us10y', 'vix', 'dia', 'qqq', 'usdcad', 'dxy'):
                self._write(td, k, '2026-11-23')
            self.assertEqual(sd.main(['--stale-check', '--out-dir', td]), 0)
            self._write(td, 'vix', '2026-11-20')
            self.assertEqual(sd.main(['--stale-check', '--out-dir', td]), 1)


class TestPartialWrite(unittest.TestCase):
    def test_one_stock_failure_still_writes_the_rest(self):
        # TSLA builds; AAPL fails a completed-week consistency check.
        # The run must write TSLA, skip AAPL, and exit 1.
        aapl_rows = list(TSLA_ROWS)
        aapl_rows = [('2026-01-16', 438.00) if d == '2026-01-16' else (d, c) for d, c in aapl_rows]
        fx = {
            'now': NOW,
            'symbols': {
                'TSLA': rows(TSLA_ROWS),
                'AAPL': rows(aapl_rows),
            },
        }
        with tempfile.TemporaryDirectory() as td:
            fxpath = os.path.join(td, 'fx.json')
            with open(fxpath, 'w') as f:
                json.dump(fx, f)
            for k in ('TSLA', 'AAPL'):
                with open(os.path.join(td, f'stock-weekly-{k}.json'), 'w') as f:
                    json.dump({'weeks': TSLA_WEEKS, 'asOf': '2026-01-30'}, f)
            rc = sd.main(['--fixture', fxpath, '--out-dir', td, '--weekly-dir', td, '--now', NOW])
            self.assertEqual(rc, 1)
            tsla_path = os.path.join(td, 'stock-daily-TSLA.json')
            aapl_path = os.path.join(td, 'stock-daily-AAPL.json')
            self.assertTrue(os.path.exists(tsla_path))
            self.assertFalse(os.path.exists(aapl_path))
            with open(tsla_path) as f:
                doc = json.load(f)
            self.assertEqual(doc['asOf'], '2026-01-30')
            self.assertEqual(len(doc['days']), 20)


class TestNewDeskStockCoverage(unittest.TestCase):
    """The nine Desk stocks added 9 Nov 2026 must be in the daily
    generator the same way TSLA/MU are: STOCKS entry, weekly file
    map, ytd from 2 Jan 2026, and BRK.B fetched as Yahoo BRK-B."""

    NEW = ('BRK.B', 'AAPL', 'AMZN', 'MSFT', 'NFLX', 'SPOT', 'XYZ', 'GOOGL', 'NVDA')

    def test_new_stocks_are_in_STOCKS_like_tsla(self):
        for k in ('TSLA', 'MU') + self.NEW:
            self.assertIn(k, sd.STOCKS)
            ysym, nd, unit, basis, first, fname = sd.STOCKS[k]
            self.assertEqual(nd, 2)
            self.assertEqual(unit, 'usd')
            self.assertEqual(basis, 'launch' if k != 'SPCX' else 'listing')
            self.assertEqual(first, '2026-01-02')
            self.assertEqual(fname, f'stock-daily-{k}.json')
            self.assertEqual(sd.WEEKLY_FILES[k], f'stock-weekly-{k}.json')

    def test_brk_b_yahoo_symbol_is_hyphenated(self):
        self.assertEqual(sd.STOCKS['BRK.B'][0], 'BRK-B')
        self.assertEqual(sd.STOCKS['AAPL'][0], 'AAPL')
        self.assertEqual(sd.STOCKS['TSLA'][0], 'TSLA')

    def test_new_indicators_are_not_in_daily_tool(self):
        # QQQ, USDCAD and DXY joined INDICATORS (Dec 2026 backfill);
        # DJIA and the CADUSD alias stay out.
        for k in ('DJIA', 'CADUSD'):
            self.assertNotIn(k, sd.STOCKS)
            self.assertNotIn(k, sd.INDICATORS)

    def test_backfilled_indicators_in_daily_tool(self):
        self.assertEqual(sd.INDICATORS['QQQ'], ('QQQ', 2, 'usd', 'launch', '2026-01-02', 'ind-daily-qqq.json'))
        self.assertEqual(sd.INDICATORS['USDCAD'], ('CADUSD%3DX', 4, 'usd', 'launch', '2026-01-02', 'ind-daily-usdcad.json'))
        self.assertEqual(sd.INDICATORS['DXY'], ('DX-Y.NYB', 2, 'pts', 'launch', '2026-01-02', 'ind-daily-dxy.json'))
        self.assertEqual(sd.WEEKLY_FILES['QQQ'], 'qqq-weekly.json')
        self.assertEqual(sd.WEEKLY_FILES['USDCAD'], 'usdcad-weekly.json')
        self.assertEqual(sd.WEEKLY_FILES['DXY'], 'dxy-weekly.json')
        root = os.path.join(os.path.dirname(__file__), '..', 'assets', 'data')
        for fname, unit in (('ind-daily-qqq.json', 'usd'), ('ind-daily-usdcad.json', 'usd'), ('ind-daily-dxy.json', 'pts')):
            with open(os.path.join(root, fname)) as f:
                doc = json.load(f)
            self.assertEqual(doc['firstSession'], '2026-01-02')
            self.assertEqual(doc['unit'], unit)
            self.assertTrue(all(isinstance(r['close'], (int, float)) and r['close'] > 0 for r in doc['days']))

    def test_dia_daily_is_an_indicator_like_vix(self):
        # DIA (SPDR Dow Jones Industrial Average ETF) replaced the DJIA
        # index tile on 13 Nov 2026 and gets daily closes for the
        # Bollinger Daily switch, same pipeline as the other tiles.
        self.assertEqual(sd.INDICATORS['DIA'], ('DIA', 2, 'usd', 'launch', '2026-01-02', 'ind-daily-dia.json'))
        self.assertEqual(sd.WEEKLY_FILES['DIA'], 'dia-weekly.json')
        root = os.path.join(os.path.dirname(__file__), '..', 'assets', 'data')
        with open(os.path.join(root, 'ind-daily-dia.json')) as f:
            doc = json.load(f)
        self.assertEqual(doc['firstSession'], '2026-01-02')
        self.assertEqual(doc['unit'], 'usd')
        self.assertTrue(all(isinstance(r['close'], (int, float)) and r['close'] > 0 for r in doc['days']))

    def test_shipped_daily_files_match_tsla_calendar(self):
        root = os.path.join(os.path.dirname(__file__), '..', 'assets', 'data')
        with open(os.path.join(root, 'stock-daily-TSLA.json')) as f:
            tsla = json.load(f)
        tsla_dates = [r['date'] for r in tsla['days']]
        self.assertTrue(tsla_dates)
        # asOf is the last completed session in the shipped daily file,
        # not a pinned calendar date — files advance after each recap.
        self.assertEqual(tsla['asOf'], tsla_dates[-1])
        for k in self.NEW:
            with open(os.path.join(root, f'stock-daily-{k}.json')) as f:
                doc = json.load(f)
            self.assertEqual(doc['asOf'], tsla['asOf'])
            self.assertEqual(doc['firstSession'], '2026-01-02')
            # shipped files may still carry the legacy 'ytd' name until the
            # nightly rewrites them as 'launch' (same series, renamed basis)
            self.assertIn(doc['basis'], ('launch', 'ytd'))
            self.assertEqual([r['date'] for r in doc['days']], tsla_dates)
            self.assertTrue(all(isinstance(r['close'], float) and r['close'] > 0 for r in doc['days']))
        with open(os.path.join(root, 'stock-daily-BRK.B.json')) as f:
            brk = json.load(f)
        self.assertIn('BRK-B', brk['source'])


class TestHistoryFallback(unittest.TestCase):
    """Null-close fallback: when Yahoo's close for a trading day is
    null, the parser uses the site's own records (history.json first,
    the already shipped daily file second) and logs the use. A value
    in neither source still fails loud. Nothing is ever invented."""

    # UTC midnights: Jan 6 (Tue) and Jan 7 (Wed) 2026. Stocks read
    # them as ET Jan 5 (Mon) and Jan 6 (Tue); indicators as UTC Jan 6
    # and Jan 7. The null is on a trading day in both readings.
    TS = [1767657600, 1767744000]

    def test_stock_null_close_falls_back_to_history(self):
        payload = {
            'timestamp': self.TS,
            'indicators': {'quote': [{'close': [100.0, None]}]},
        }
        history = {'2026-01-06': {'TSLA': 102.25}}
        fb = []
        out = sd.closes_from_payload('TSLA', payload, True, history, {}, fb)
        self.assertEqual(out, {dt.date(2026, 1, 5): 100.0, dt.date(2026, 1, 6): 102.25})
        self.assertEqual(fb, [('TSLA', dt.date(2026, 1, 6), 102.25, 'site history')])

    def test_stock_null_close_falls_back_to_shipped(self):
        # No history entry: the already shipped daily file fills it.
        payload = {
            'timestamp': self.TS,
            'indicators': {'quote': [{'close': [100.0, None]}]},
        }
        shipped = {dt.date(2026, 1, 6): 103.75}
        fb = []
        out = sd.closes_from_payload('TSLA', payload, True, {}, shipped, fb)
        self.assertEqual(out[dt.date(2026, 1, 6)], 103.75)
        self.assertEqual(fb, [('TSLA', dt.date(2026, 1, 6), 103.75, 'shipped daily file')])

    def test_stock_null_close_fails_loud_with_no_source(self):
        payload = {
            'timestamp': self.TS,
            'indicators': {'quote': [{'close': [100.0, None]}]},
        }
        fb = []
        with self.assertRaises(RuntimeError):
            sd.closes_from_payload('TSLA', payload, True, {}, {}, fb)
        self.assertEqual(fb, [])

    def test_history_preferred_over_shipped(self):
        # Both sources hold the date with different values: history
        # (the ledger) wins, and the source is recorded.
        payload = {
            'timestamp': self.TS,
            'indicators': {'quote': [{'close': [100.0, None]}]},
        }
        history = {'2026-01-06': {'TSLA': 102.25}}
        shipped = {dt.date(2026, 1, 6): 103.75}
        fb = []
        out = sd.closes_from_payload('TSLA', payload, True, history, shipped, fb)
        self.assertEqual(out[dt.date(2026, 1, 6)], 102.25)
        self.assertEqual(fb[0][3], 'site history')

    def test_fallback_bad_value_is_rejected(self):
        # A history value of 0 (or negative, or non-numeric) is not a
        # value: the parser fails loud instead of writing it.
        payload = {
            'timestamp': self.TS,
            'indicators': {'quote': [{'close': [100.0, None]}]},
        }
        for bad in (0, -5.0, 'x', None):
            history = {'2026-01-06': {'TSLA': bad}}
            with self.assertRaises(RuntimeError):
                sd.closes_from_payload('TSLA', payload, True, history, {}, [])
        shipped = {dt.date(2026, 1, 6): 0}
        with self.assertRaises(RuntimeError):
            sd.closes_from_payload('TSLA', payload, True, {}, shipped, [])

    def test_indicator_null_close_falls_back_to_shipped(self):
        # Indicators have no history entry (history.json holds no
        # indicator), so only the shipped file can fill a null bar.
        payload = {
            'timestamp': self.TS,
            'indicators': {'quote': [{'close': [100.0, None]}]},
        }
        shipped = {dt.date(2026, 1, 7): 19.5}
        fb = []
        out = sd.closes_from_payload('VIX', payload, False, {}, shipped, fb)
        self.assertEqual(out, {dt.date(2026, 1, 6): 100.0, dt.date(2026, 1, 7): 19.5})
        self.assertEqual(fb, [('VIX', dt.date(2026, 1, 7), 19.5, 'shipped daily file')])

    def test_indicator_null_close_fails_loud_with_no_source(self):
        payload = {
            'timestamp': self.TS,
            'indicators': {'quote': [{'close': [100.0, None]}]},
        }
        with self.assertRaises(RuntimeError):
            sd.closes_from_payload('VIX', payload, False, {}, {}, [])

    def test_load_history_reads_closes_by_date(self):
        hist = {'v': 1, 'closes': {'2026-01-06': {'TSLA': 102.25, 'MSTR': 77.55}}}
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, 'history.json')
            with open(path, 'w') as f:
                json.dump(hist, f)
            loaded = sd.load_history(path)
        self.assertEqual(loaded['2026-01-06']['TSLA'], 102.25)
        self.assertIsNone(sd.load_history(os.path.join(td, 'missing.json')))

    def test_load_shipped_daily_reads_days(self):
        doc = {'days': [{'date': '2026-01-05', 'close': 100.0},
                         {'date': '2026-01-06', 'close': 102.25}]}
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, 'stock-daily-TSLA.json'), 'w') as f:
                json.dump(doc, f)
            out = sd.load_shipped_daily(td, 'TSLA')
        self.assertEqual(out, {dt.date(2026, 1, 5): 100.0, dt.date(2026, 1, 6): 102.25})
        self.assertEqual(sd.load_shipped_daily(td, 'AAPL'), {})
class TestSparkPack(unittest.TestCase):
    """Sparkline pack (enhancements 6, 21 Nov 2026): last 12 weekly
    closes per Desk symbol, from the shipped weekly files."""

    def _weekly_doc(self, closes, last_sunday='2026-11-22'):
        weeks = []
        mon = dt.date(2026, 9, 7)
        for i, c in enumerate(closes):
            m = mon + dt.timedelta(days=7 * i)
            weeks.append({'monday': m.isoformat(), 'sunday': (m + dt.timedelta(days=6)).isoformat(),
                          'close': c, 'open': c, 'high': c, 'low': c, 'days': 5})
        weeks[-1]['sunday'] = last_sunday
        return {'weeks': weeks, 'asOf': '2026-11-20'}

    def test_build_spark_pack_slices_last_12_and_skips_bad(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, 'stock-weekly-TSLA.json'), 'w') as f:
                json.dump(self._weekly_doc(list(range(100, 115))), f)
            with open(os.path.join(d, 'gold-weekly.json'), 'w') as f:
                json.dump(self._weekly_doc([3900.5, 3901.2]), f)
            with open(os.path.join(d, 'wti-weekly.json'), 'w') as f:
                json.dump({'weeks': [{'monday': '2026-11-16', 'sunday': '2026-11-22', 'close': 104.24}]}, f)
            syms, asof, skipped = sd.build_spark_pack(d)
            self.assertEqual(syms['TSLA'], list(range(103, 115)))
            self.assertEqual(syms['GOLD'], [3900.5, 3901.2])
            # Live fixes 1: asOf is the last session covered (weekly asOf
            # 2026-11-20), not the week-ending Sunday 2026-11-22.
            self.assertEqual(asof, '2026-11-20')
            self.assertIn('WTI', skipped)   # 1 close is not a series
            self.assertIn('NVDA', skipped)  # no weekly file in the fixture dir

    def test_spark_pack_asof_never_in_the_future(self):
        # Live fixes 1 (28 Nov 2026): Friday 27 Nov data must not read
        # asOf 2026-11-29 (the week-ending Sunday).
        with tempfile.TemporaryDirectory() as d:
            doc = self._weekly_doc(list(range(100, 115)), last_sunday='2026-11-29')
            doc['asOf'] = '2026-11-27'
            with open(os.path.join(d, 'stock-weekly-TSLA.json'), 'w') as f:
                json.dump(doc, f)
            ind = self._weekly_doc([3900.5, 3901.2], last_sunday='2026-11-29')
            ind['asOf'] = '27 Nov 2026, 1:30 PM ET'   # indicator asOf format
            with open(os.path.join(d, 'gold-weekly.json'), 'w') as f:
                json.dump(ind, f)
            syms, asof, skipped = sd.build_spark_pack(d)
            self.assertEqual(asof, '2026-11-27')
            noasof = self._weekly_doc([1.0, 2.0], last_sunday='2026-11-22')
            del noasof['asOf']
            with open(os.path.join(d, 'stock-weekly-TSLA.json'), 'w') as f:
                json.dump(noasof, f)
            os.remove(os.path.join(d, 'gold-weekly.json'))
            syms, asof, skipped = sd.build_spark_pack(d)
            self.assertEqual(asof, '2026-11-22')   # no asOf: falls back to the Sunday
        root = os.path.join(os.path.dirname(__file__), '..', 'assets', 'data')
        with open(os.path.join(root, 'spark-pack.json')) as f:
            shipped = json.load(f)
        with open(os.path.join(root, 'stock-weekly-TSLA.json')) as f:
            self.assertLessEqual(shipped['asOf'], json.load(f)['asOf'])   # shipped pack: no future date

    def test_spark_keys_are_exactly_the_desk_symbols(self):
        root = os.path.join(os.path.dirname(__file__), '..', 'assets', 'data')
        with open(os.path.join(root, 'screener-pack.json')) as f:
            pack = json.load(f)
        want = [r['symbol'] for r in pack['rows']] + [i['symbol'] for i in pack['indicators']]
        self.assertEqual(sd.SPARK_KEYS, want)
        self.assertEqual(len(sd.SPARK_KEYS), 24)

    def test_shipped_spark_pack_matches_weekly_files(self):
        root = os.path.join(os.path.dirname(__file__), '..', 'assets', 'data')
        with open(os.path.join(root, 'spark-pack.json')) as f:
            shipped = json.load(f)
        want, skipped = sd.spark_pack_doc(root)
        self.assertEqual(skipped, [])
        self.assertEqual(shipped, want)
        self.assertEqual(shipped['version'], 1)
        self.assertEqual(shipped['weeks'], sd.SPARK_WEEKS)
        self.assertRegex(shipped['asOf'], r'^\d{4}-\d\d-\d\d$')
        for k, closes in shipped['symbols'].items():
            self.assertEqual(len(closes), 12, k)
            self.assertTrue(all(isinstance(c, (int, float)) and c > 0 for c in closes), k)



class TestFuturesFinalityAndAbsentBar(unittest.TestCase):
    def test_futures_null_today_before_2100_skipped_after_fails(self):
        # Dec 29 2026: GOLD/WTI null at 19:20 ET recap, landed 21:06 ET.
        # Timestamps UTC midnights Dec 28, Dec 29 2026.
        payload = {'timestamp': [1798416000, 1798502400],
                   'indicators': {'quote': [{'close': [3603.1, None]}]}}
        for key in ('GOLD', 'WTI'):
            out = sd.closes_from_payload(key, payload, False, {}, {}, [],
                                         '2026-12-29T19:20:00-05:00')
            self.assertEqual(out, {dt.date(2026, 12, 28): 3603.1}, key)
            with self.assertRaises(RuntimeError, msg=key):
                sd.closes_from_payload(key, payload, False, {}, {}, [],
                                       '2026-12-29T21:05:00-05:00')

    def test_futures_today_bar_not_shipped_before_2100(self):
        # Dec 28 2026: provisional GOLD close shipped 19:01 ET, revised
        # 21:06 ET. build_doc must hold asOf at the prior day before 21:00.
        closes = {dt.date(2026, 12, 28): 3616.9, dt.date(2026, 12, 29): 3564.2}
        doc, _ = sd.build_doc('GOLD', dict(closes), '2026-12-29T19:20:00-05:00', [])
        self.assertEqual(doc['asOf'], '2026-12-28')
        doc, _ = sd.build_doc('GOLD', dict(closes), '2026-12-29T21:06:00-05:00', [])
        self.assertEqual(doc['asOf'], '2026-12-29')

    def test_stock_absent_bar_filled_from_shipped(self):
        # Dec 28 2026: BRK.B/SPOT/XYZ failed the recap while their
        # shipped files already held the Dec 24 session. An absent
        # Yahoo bar must use the same shipped/history fallback as a
        # null bar, logged; with no source it still fails loud.
        closes = {}
        d = dt.date(2026, 1, 2)
        while d <= dt.date(2026, 12, 23):
            if sd.is_session_day(d):
                closes[d] = 100.0
            d += dt.timedelta(days=1)
        shipped = {dt.date(2026, 12, 24): 587.84}
        fallbacks = []
        doc, _ = sd.build_doc('BRK.B', dict(closes), '2026-12-28T03:55:00-05:00',
                              [], None, None, shipped, fallbacks)
        self.assertEqual(doc['asOf'], '2026-12-24')
        self.assertEqual(doc['days'][-1], {'date': '2026-12-24', 'close': 587.84})
        self.assertEqual(fallbacks, [('BRK.B', dt.date(2026, 12, 24), 587.84,
                                      'shipped daily file')])
        with self.assertRaises(RuntimeError):
            sd.build_doc('BRK.B', dict(closes), '2026-12-28T03:55:00-05:00', [])

if __name__ == '__main__':
    unittest.main(verbosity=2)
