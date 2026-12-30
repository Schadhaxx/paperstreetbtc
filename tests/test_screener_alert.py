#!/usr/bin/env python3
"""Tests for tools/screener_alert.py — the recap job's fail-loud step.

Fixture-based, no network: the GitHub lookup takes a stub _gh_api.
Run: python3 tests/test_screener_alert.py
"""
import contextlib
import datetime as dt
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
import screener_alert as sa
import screener_daily as sd

LOG_NULL = (
    'FAILED TSLA: TSLA: null close on 2026-11-27 — refusing to skip or fill\n'
    'FAILED DIA: DIA: null close on 2026-11-27 — refusing to skip or fill\n'
    'screener-daily: skipped TSLA, DIA (2 failed, 19 written)\n'
)
LOG_CLEAN = 'screener-daily wrote 21 file(s) -> /tmp/screener-daily\n'
LOG_FETCH_FAIL = (
    'FAILED TSLA: Yahoo fetch failed (URLError: timeout)\n'
    'FAILED DIA: Yahoo fetch failed (URLError: timeout)\n'
    'FAILED AAPL: Yahoo fetch failed (URLError: timeout)\n'
    'screener-daily: skipped TSLA, DIA, AAPL (3 failed, 18 written)\n'
)
LOG_MISSING_SESSIONS = (
    'screener-daily: missing 1 completed session(s)\n'
    'FAILED TSLA: TSLA: missing 1 completed session(s)\n'
)
# Fixed "now" for the no-null-close path: Fri 27 Nov 2026 21:09 ET, so
# cutoff_date is 2026-11-27.
NOW = dt.datetime(2026, 11, 27, 21, 9, tzinfo=sd.ET)


def write_daily(tmp, key, asof, close=100.0):
    fname = sa.FILEMAP[key]
    doc = {'asOf': asof, 'days': [{'date': asof, 'close': close}]}
    with open(os.path.join(tmp, fname), 'w') as f:
        json.dump(doc, f)


def write_log(tmp, text):
    path = os.path.join(tmp, 'screener-daily.log')
    with open(path, 'w') as f:
        f.write(text)
    return path


class TestParse(unittest.TestCase):
    def test_parse_list(self):
        self.assertEqual(sa.parse_list('TSLA, PLTR,TSLA'), ['PLTR', 'TSLA'])
        self.assertEqual(sa.parse_list(''), [])
        self.assertEqual(sa.parse_list(None), [])

    def test_session_date_from_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = write_log(tmp, LOG_NULL)
            self.assertEqual(sa.session_date_from_log(p),
                             dt.date(2026, 11, 27))
            p2 = write_log(tmp, LOG_CLEAN)
            self.assertIsNone(sa.session_date_from_log(p2))
            self.assertIsNone(sa.session_date_from_log('/nonexistent.log'))

    def test_filemap_matches_screener_daily(self):
        # The alert tool's filename map must stay in sync with the
        # screener's ALL dict; a rename in one place fails here.
        for key, spec in sd.ALL.items():
            self.assertEqual(sa.FILEMAP[key], spec[5], key)
        self.assertEqual(set(sa.FILEMAP), set(sd.ALL))


class TestCoverage(unittest.TestCase):
    def test_covered_when_file_holds_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_daily(tmp, 'TSLA', '2026-11-27')
            write_daily(tmp, 'DIA', '2026-11-27')
            log = write_log(tmp, LOG_NULL)
            self.assertEqual(
                sa.uncovered(['TSLA', 'DIA'], [], dt.date(2026, 11, 27), tmp),
                [])

    def test_uncovered_when_file_behind(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_daily(tmp, 'TSLA', '2026-11-25')
            write_daily(tmp, 'DIA', '2026-11-27')
            self.assertEqual(
                sa.uncovered(['TSLA', 'DIA'], [], dt.date(2026, 11, 27), tmp),
                ['TSLA'])

    def test_uncovered_when_file_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(
                sa.uncovered(['TSLA'], [], dt.date(2026, 11, 27), tmp),
                ['TSLA'])

    def test_stale_key_covered_same_way(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_daily(tmp, 'VIX', '2026-11-27')
            self.assertEqual(
                sa.uncovered([], ['VIX'], dt.date(2026, 11, 27), tmp), [])
            write_daily(tmp, 'VIX', '2026-11-25')
            self.assertEqual(
                sa.uncovered([], ['VIX'], dt.date(2026, 11, 27), tmp),
                ['VIX'])

    def test_newest_asof(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_daily(tmp, 'TSLA', '2026-11-27')
            write_daily(tmp, 'VIX', '2026-11-25')
            self.assertEqual(sa.newest_asof(tmp), dt.date(2026, 11, 27))
            self.assertIsNone(sa.newest_asof('/nonexistent-dir'))


class TestSignature(unittest.TestCase):
    def test_signature_canonical(self):
        s1 = sa.signature(['TSLA', 'DIA'], [], dt.date(2026, 11, 27))
        s2 = sa.signature(['DIA', 'TSLA'], [], dt.date(2026, 11, 27))
        self.assertEqual(s1, s2)
        self.assertIn('session=2026-11-27', s1)
        s3 = sa.signature(['TSLA', 'DIA'], [], dt.date(2026, 11, 30))
        self.assertNotEqual(s1, s3)

    def test_parse_alert_message_new_format(self):
        msg = ('::error::screener-daily failed for: DIA, TSLA; '
               'ind-daily stale: ; session: 2026-11-27. The recap still '
               'published; see the screener-daily step log.')
        parsed = sa.parse_alert_message(msg)
        self.assertEqual(parsed, (['DIA', 'TSLA'], [], '2026-11-27'))

    def test_parse_alert_message_old_format(self):
        msg = ('screener-daily failed for: TSLA, DIA; ind-daily stale: . '
               'The recap still published; see the screener-daily step log.')
        parsed = sa.parse_alert_message(msg)
        self.assertEqual(parsed[0], ['DIA', 'TSLA'])
        self.assertEqual(parsed[1], [])
        self.assertIsNone(parsed[2])

    def test_parse_alert_message_not_an_alert(self):
        self.assertIsNone(sa.parse_alert_message('Process completed.'))
        self.assertIsNone(sa.parse_alert_message(''))


class mock_env:
    def __init__(self, **kw):
        self.kw = kw
        self.old = {}

    def __enter__(self):
        for k, v in self.kw.items():
            self.old[k] = os.environ.get(k)
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def __exit__(self, *a):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def stub_gh_api_factory(runs, per_run, completed_runs=None, paths=None):
    """Fake gh_api: `runs` is the failed workflow-runs list (what
    status=failure returns); `per_run` maps a run id to (jobs,
    annotations) for that run. `completed_runs`, when given, is what a
    status=completed query returns. Requested paths are appended to
    `paths` when provided."""
    def fake(path, token):
        if 'workflows/prices.yml/runs' in path:
            if paths is not None:
                paths.append(path)
            if 'status=failure' not in path:
                return {'workflow_runs': list(completed_runs or [])}
            return {'workflow_runs': runs}
        if '/jobs?' in path:
            rid = int(path.split('/actions/runs/')[1].split('/')[0])
            return {'jobs': per_run.get(rid, ([], []))[0]}
        if '/annotations' in path:
            cid = int(path.split('/check-runs/')[1].split('/')[0])
            for rid, (jobs, anns) in per_run.items():
                if any(j.get('id') == cid for j in jobs):
                    return anns
            return []
        raise AssertionError('unexpected path %s' % path)
    return fake


def alert_ann(failed='DIA, TSLA', stale='', session='2026-11-27'):
    return [{'message': (
        'screener-daily failed for: %s; ind-daily stale: %s; '
        'session: %s. The recap still published.' % (failed, stale, session))}]


class TestDecide(unittest.TestCase):
    def _setup(self, tmp, asof='2026-11-27'):
        write_daily(tmp, 'TSLA', asof)
        write_daily(tmp, 'DIA', asof)
        return write_log(tmp, LOG_NULL)

    def test_quiet_when_files_hold_session(self):
        # (b) Tonight's case, once the fallback has run: the gen failed
        # but the published files already hold Nov 27 -- stay quiet.
        with tempfile.TemporaryDirectory() as tmp:
            log = self._setup(tmp)
            code, msg = sa.decide('TSLA, DIA', '', log, tmp)
            self.assertEqual(code, 0)
            self.assertIn('quiet', msg)

    def test_red_when_real_miss_and_no_previous(self):
        # Files behind the session, no previous run to compare -- alert.
        with tempfile.TemporaryDirectory() as tmp:
            write_daily(tmp, 'TSLA', '2026-11-25')
            write_daily(tmp, 'DIA', '2026-11-25')
            log = write_log(tmp, LOG_NULL)
            fake = stub_gh_api_factory([], {})
            code, msg = sa.decide('TSLA, DIA', '', log, tmp,
                                  repo='o/r', run_id=100, token='t',
                                  _gh_api=fake)
            self.assertEqual(code, 1)
            self.assertIn('::error::', msg)

    def test_quiet_on_identical_repeat(self):
        # (a) Previous run alerted on the identical signature -- repeat.
        with tempfile.TemporaryDirectory() as tmp:
            write_daily(tmp, 'TSLA', '2026-11-25')
            write_daily(tmp, 'DIA', '2026-11-25')
            log = write_log(tmp, LOG_NULL)
            fake = stub_gh_api_factory(
                [{'id': 99, 'status': 'completed'}],
                {99: ([{'id': 7, 'name': 'recap'}], alert_ann())})
            code, msg = sa.decide('TSLA, DIA', '', log, tmp,
                                  repo='o/r', run_id=100, token='t',
                                  _gh_api=fake)
            self.assertEqual(code, 0)
            self.assertIn('repeat', msg)

    def test_quiet_when_previous_run_quiet_but_earlier_alert_matches(self):
        # The walk-back must skip quiet runs: run 99 is quiet (no alert
        # line), run 98 alerted on the identical signature -- still a
        # repeat. Without the walk-back the chain would break here.
        with tempfile.TemporaryDirectory() as tmp:
            write_daily(tmp, 'TSLA', '2026-11-25')
            write_daily(tmp, 'DIA', '2026-11-25')
            log = write_log(tmp, LOG_NULL)
            fake = stub_gh_api_factory(
                [{'id': 99, 'status': 'completed'},
                 {'id': 98, 'status': 'completed'}],
                {99: ([{'id': 7, 'name': 'recap'}], []),
                 98: ([{'id': 6, 'name': 'recap'}], alert_ann())})
            code, msg = sa.decide('TSLA, DIA', '', log, tmp,
                                  repo='o/r', run_id=100, token='t',
                                  _gh_api=fake)
            self.assertEqual(code, 0)
            self.assertIn('repeat', msg)

    def test_red_when_most_recent_alert_differs(self):
        # The most recent alert (run 98) was for a different session;
        # run 99 was quiet. This is a new incident -- alert.
        with tempfile.TemporaryDirectory() as tmp:
            write_daily(tmp, 'TSLA', '2026-11-25')
            write_daily(tmp, 'DIA', '2026-11-25')
            log = write_log(tmp, LOG_NULL)
            fake = stub_gh_api_factory(
                [{'id': 99, 'status': 'completed'},
                 {'id': 98, 'status': 'completed'}],
                {99: ([{'id': 7, 'name': 'recap'}], []),
                 98: ([{'id': 6, 'name': 'recap'}],
                      alert_ann(session='2026-11-26'))})
            code, _ = sa.decide('TSLA, DIA', '', log, tmp,
                                repo='o/r', run_id=100, token='t',
                                _gh_api=fake)
            self.assertEqual(code, 1)

    def test_red_when_new_session_same_symbols(self):
        # Same symbols failing, but a NEW session date -- not a repeat.
        with tempfile.TemporaryDirectory() as tmp:
            write_daily(tmp, 'TSLA', '2026-11-27')
            write_daily(tmp, 'DIA', '2026-11-27')
            log = write_log(tmp, LOG_NULL.replace('2026-11-27',
                                                  '2026-11-30'))
            fake = stub_gh_api_factory(
                [{'id': 99, 'status': 'completed'}],
                {99: ([{'id': 7, 'name': 'recap'}], alert_ann())})
            code, msg = sa.decide('TSLA, DIA', '', log, tmp,
                                  repo='o/r', run_id=100, token='t',
                                  _gh_api=fake)
            # Files hold Nov 27 but the failing session is Nov 30, so the
            # files do NOT hold the session -- a real miss, and the
            # previous alert was for a different session, so it goes red.
            self.assertEqual(code, 1)

    def test_red_when_previous_alert_old_format(self):
        # Previous alert predates the session date: cannot confirm a
        # repeat, so fail open and alert.
        with tempfile.TemporaryDirectory() as tmp:
            write_daily(tmp, 'TSLA', '2026-11-25')
            log = write_log(tmp, LOG_NULL)
            anns = [{'message': (
                'screener-daily failed for: TSLA, DIA; ind-daily stale: . '
                'The recap still published.')}]
            fake = stub_gh_api_factory(
                [{'id': 99, 'status': 'completed'}],
                {99: ([{'id': 7, 'name': 'recap'}], anns)})
            code, _ = sa.decide('TSLA, DIA', '', log, tmp,
                                repo='o/r', run_id=100, token='t',
                                _gh_api=fake)
            self.assertEqual(code, 1)

    def test_red_when_api_lookup_fails(self):
        # Lookup error -> fail open and alert.
        with tempfile.TemporaryDirectory() as tmp:
            write_daily(tmp, 'TSLA', '2026-11-25')
            log = write_log(tmp, LOG_NULL)

            def boom(path, token):
                raise RuntimeError('network down')

            code, _ = sa.decide('TSLA, DIA', '', log, tmp,
                                repo='o/r', run_id=100, token='t',
                                _gh_api=boom)
            self.assertEqual(code, 1)

    def test_red_when_no_api_credentials(self):
        # No repo/run/token (e.g. local run): no repeat check, alert on
        # a real miss.
        with tempfile.TemporaryDirectory() as tmp:
            write_daily(tmp, 'TSLA', '2026-11-25')
            log = write_log(tmp, LOG_NULL)
            code, _ = sa.decide('TSLA, DIA', '', log, tmp)
            self.assertEqual(code, 1)

    def test_red_when_all_fail_fetch_error_files_at_prior_session(self):
        # Grok Bot must-fix (1): every symbol fails with a non-null-close
        # error while the files sit at the prior session. The old code
        # fell back to newest_asof (the files' own date) and called them
        # "already published" -- exit 0, a real outage going silent.
        # Must go red.
        with tempfile.TemporaryDirectory() as tmp:
            write_daily(tmp, 'TSLA', '2026-11-25')
            write_daily(tmp, 'DIA', '2026-11-25')
            write_daily(tmp, 'AAPL', '2026-11-25')
            log = write_log(tmp, LOG_FETCH_FAIL)
            code, msg = sa.decide('TSLA, DIA, AAPL', '', log, tmp, now=NOW)
            self.assertEqual(code, 1)
            self.assertIn('::error::', msg)

    def test_red_when_missing_sessions_files_unchanged(self):
        # Grok Bot must-fix (2): a "missing N completed session(s)"
        # failure with the files unchanged at the current session. The
        # old code fell back to newest_asof and went quiet because every
        # asOf equalled it. Must go red.
        with tempfile.TemporaryDirectory() as tmp:
            write_daily(tmp, 'TSLA', '2026-11-27')
            log = write_log(tmp, LOG_MISSING_SESSIONS)
            code, msg = sa.decide('TSLA', '', log, tmp, now=NOW)
            self.assertEqual(code, 1)
            self.assertIn('::error::', msg)

    def test_quiet_on_identical_repeat_without_null_close(self):
        # The dedupe still limits noise on the no-null-close path: the
        # previous run alerted on the identical signature (same symbols,
        # session from cutoff_date) -- a repeat, stay quiet.
        with tempfile.TemporaryDirectory() as tmp:
            write_daily(tmp, 'TSLA', '2026-11-27')
            write_daily(tmp, 'DIA', '2026-11-27')
            write_daily(tmp, 'AAPL', '2026-11-27')
            log = write_log(tmp, LOG_FETCH_FAIL)
            fake = stub_gh_api_factory(
                [{'id': 99, 'status': 'completed'}],
                {99: ([{'id': 7, 'name': 'recap'}],
                      alert_ann(failed='AAPL, DIA, TSLA',
                                session='2026-11-27'))})
            code, msg = sa.decide('TSLA, DIA, AAPL', '', log, tmp,
                                  repo='o/r', run_id=100, token='t',
                                  _gh_api=fake, now=NOW)
            self.assertEqual(code, 0)
            self.assertIn('repeat', msg)

    def test_red_when_failed_unknown_files_behind(self):
        # Follow-up #1: the recap step records failed=unknown when the
        # screener gen wrote nothing (or the post-write check failed) and
        # the log has no FAILED line. "unknown" matches no published
        # file, so check (b) can never cover it -- a real miss alerts.
        with tempfile.TemporaryDirectory() as tmp:
            write_daily(tmp, 'TSLA', '2026-11-25')
            log = write_log(tmp, LOG_FETCH_FAIL)
            code, msg = sa.decide('unknown', '', log, tmp, now=NOW)
            self.assertEqual(code, 1)
            self.assertIn('::error::', msg)
            self.assertIn('unknown', msg)

    def test_red_when_failed_unknown_files_current(self):
        # "unknown" stays a real miss even when every published file is
        # current: there is no file to check it against, so it must fail
        # open rather than go quiet.
        with tempfile.TemporaryDirectory() as tmp:
            write_daily(tmp, 'TSLA', '2026-11-27')
            log = write_log(tmp, LOG_FETCH_FAIL)
            code, _ = sa.decide('unknown', '', log, tmp, now=NOW)
            self.assertEqual(code, 1)

    def test_quiet_on_identical_repeat_of_unknown(self):
        # The dedupe still limits noise for the unknown case: the
        # previous run alerted on the identical signature.
        with tempfile.TemporaryDirectory() as tmp:
            write_daily(tmp, 'TSLA', '2026-11-25')
            log = write_log(tmp, LOG_FETCH_FAIL)
            fake = stub_gh_api_factory(
                [{'id': 99, 'status': 'completed'}],
                {99: ([{'id': 7, 'name': 'recap'}],
                      alert_ann(failed='unknown',
                                session='2026-11-27'))})
            code, msg = sa.decide('unknown', '', log, tmp,
                                  repo='o/r', run_id=100, token='t',
                                  _gh_api=fake, now=NOW)
            self.assertEqual(code, 0)
            self.assertIn('repeat', msg)


class TestFailedRunLookup(unittest.TestCase):
    """Repeat detection reads earlier FAILED prices runs, so an alert
    stays deduped however many quiet or skipped runs follow it."""

    def decide(self, tmp, fake, failed='TSLA, DIA', log_text=LOG_NULL, now=None):
        log = write_log(tmp, log_text)
        return sa.decide(failed, '', log, tmp, repo='o/r', run_id=200,
                         token='t', _gh_api=fake, now=now)

    def behind(self, tmp):
        write_daily(tmp, 'TSLA', '2026-11-25')
        write_daily(tmp, 'DIA', '2026-11-25')

    def test_query_asks_for_failed_runs_on_branch(self):
        paths = []
        fake = stub_gh_api_factory([], {}, paths=paths)
        with mock_env(GITHUB_REF_NAME='main'):
            sa.prev_alert_signature('o/r', 200, 't', _gh_api=fake)
        self.assertEqual(len(paths), 1)
        self.assertIn('status=failure', paths[0])
        self.assertIn('per_page=30', paths[0])
        self.assertIn('branch=main', paths[0])
        self.assertNotIn('status=completed', paths[0])
        paths.clear()
        with mock_env(GITHUB_REF_NAME=None):
            sa.prev_alert_signature('o/r', 200, 't', _gh_api=fake)
        self.assertNotIn('branch=', paths[0])

    def test_quiet_when_identical_alert_is_over_25_runs_back(self):
        # Dec 28 pattern: the prior alert, then 25+ quiet/skipped runs.
        # status=failure returns the prior alert directly.
        completed = [{'id': i, 'status': 'completed', 'conclusion': 'success'}
                     for i in range(199, 160, -1)]
        fake = stub_gh_api_factory(
            [{'id': 150, 'status': 'completed', 'conclusion': 'failure'}],
            {150: ([{'id': 7, 'name': 'recap'}], alert_ann())},
            completed_runs=completed)
        with tempfile.TemporaryDirectory() as tmp:
            self.behind(tmp)
            code, msg = self.decide(tmp, fake)
            self.assertEqual(code, 0)
            self.assertIn('repeat', msg)

    def test_quiet_when_other_failures_sit_between(self):
        # A failed run from another cause carries no screener alert line.
        fake = stub_gh_api_factory(
            [{'id': 190, 'conclusion': 'failure'},
             {'id': 150, 'conclusion': 'failure'}],
            {190: ([{'id': 9, 'name': 'recap'}],
                   [{'message': 'cmp-daily update skipped; the comparison chart keeps yesterday file'}]),
             150: ([{'id': 7, 'name': 'recap'}], alert_ann())})
        with tempfile.TemporaryDirectory() as tmp:
            self.behind(tmp)
            code, msg = self.decide(tmp, fake)
            self.assertEqual(code, 0)
            self.assertIn('repeat', msg)

    def test_current_run_is_skipped(self):
        fake = stub_gh_api_factory(
            [{'id': 200, 'conclusion': 'failure'}],
            {200: ([{'id': 7, 'name': 'recap'}], alert_ann())})
        with tempfile.TemporaryDirectory() as tmp:
            self.behind(tmp)
            code, msg = self.decide(tmp, fake)
            self.assertEqual(code, 1)
            self.assertIn('::error::', msg)

    def test_red_when_prior_alert_has_different_symbols(self):
        fake = stub_gh_api_factory(
            [{'id': 150, 'conclusion': 'failure'}],
            {150: ([{'id': 7, 'name': 'recap'}], alert_ann(failed='TSLA'))})
        with tempfile.TemporaryDirectory() as tmp:
            self.behind(tmp)
            code, msg = self.decide(tmp, fake)
            self.assertEqual(code, 1)
            self.assertIn('::error::', msg)

    def test_red_when_prior_alert_has_new_session(self):
        fake = stub_gh_api_factory(
            [{'id': 150, 'conclusion': 'failure'}],
            {150: ([{'id': 7, 'name': 'recap'}],
                   alert_ann(session='2026-11-26'))})
        with tempfile.TemporaryDirectory() as tmp:
            self.behind(tmp)
            code, msg = self.decide(tmp, fake)
            self.assertEqual(code, 1)
            self.assertIn('::error::', msg)

    def test_red_when_lookup_raises(self):
        def boom(path, token):
            raise RuntimeError('network down')
        with tempfile.TemporaryDirectory() as tmp:
            self.behind(tmp)
            with contextlib.redirect_stdout(io.StringIO()):
                code, msg = self.decide(tmp, boom)
            self.assertEqual(code, 1)
            self.assertIn('::error::', msg)

    def test_red_when_credentials_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.behind(tmp)
            log = write_log(tmp, LOG_NULL)
            code, msg = sa.decide('TSLA, DIA', '', log, tmp)
            self.assertEqual(code, 1)
            self.assertIn('::error::', msg)


class FakeCmpGitHub:
    def __init__(self):
        self.runs = []
        self.jobs = {}
        self.annotations = {}
        self.issues = []
        self.comments = []
        self.next_id = 1
        self.broken = False

    def __call__(self, method, path, token, data=None):
        if self.broken:
            raise RuntimeError('GitHub unavailable')
        if method == 'GET' and '/issues?' in path:
            return [dict(i) for i in self.issues if i['state'] == 'open']
        if method == 'GET' and '/workflows/prices.yml/runs?' in path:
            return {'workflow_runs': list(reversed(self.runs))}
        if method == 'GET' and '/actions/runs/' in path and '/jobs?' in path:
            rid = int(path.split('/actions/runs/')[1].split('/')[0])
            return {'jobs': self.jobs.get(rid, [])}
        if method == 'GET' and '/check-runs/' in path:
            cid = int(path.split('/check-runs/')[1].split('/')[0])
            return self.annotations.get(cid, [])
        if method == 'POST' and path.endswith('/issues'):
            issue = dict(data, number=len(self.issues) + 1, state='open')
            self.issues.append(issue)
            return issue
        if '/issues/' in path:
            number = int(path.split('/issues/')[1].split('/')[0])
            issue = self.issues[number - 1]
            if method == 'PATCH':
                issue.update(data)
                return issue
            if method == 'POST' and path.endswith('/comments'):
                self.comments.append((number, data['body']))
                return {}
        raise AssertionError((method, path))

    def skip(self):
        rid = self.next_id
        self.next_id += 1
        self.runs.append({'id': rid, 'conclusion': 'success'})
        self.jobs[rid] = [{'id': rid, 'name': 'recap', 'conclusion': 'skipped'}]

    def run(self, status, data_dir, now):
        rid = self.next_id
        self.next_id += 1
        code, msg = sa.decide_cmp(status, data_dir, repo='o/r', run_id=rid,
                                  token='t', _api=self, now=now)
        self.runs.append({'id': rid, 'conclusion': 'failure' if code else 'success'})
        self.jobs[rid] = [{
            'id': rid, 'name': 'recap', 'conclusion': 'success',
            'steps': [{'name': sa.CMP_ALERT_STEP, 'conclusion': 'failure' if code else 'success'}],
        }]
        self.annotations[rid] = [{'message': msg.split('::', 2)[-1]}]
        return code, msg


class TestCmpAlerts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.gh = FakeCmpGitHub()
        self.now = dt.datetime(2026, 12, 24, 20, 0, tzinfo=sd.ET)
        self.set_asof('2026-12-23')

    def tearDown(self):
        self.tmp.cleanup()

    def set_asof(self, day):
        with open(os.path.join(self.dir, 'cmp-daily.json'), 'w') as f:
            json.dump({'asOf': day}, f)

    def run_cmp(self, status, hours=0):
        return self.gh.run(status, self.dir, self.now + dt.timedelta(hours=hours))

    def test_repeated_failure_alerts_reminds_and_clears_on_recovery(self):
        code, _ = self.run_cmp('ok')
        self.assertEqual(code, 0)
        code, msg = self.run_cmp('failed')
        self.assertEqual(code, 0)
        self.assertIn('first failure', msg)
        self.assertEqual(self.gh.issues, [])

        self.gh.skip()
        code, msg = self.run_cmp('failed')
        self.assertEqual(code, 1)
        self.assertIn('::error::cmp-daily repeated failure', msg)
        self.assertEqual(len(self.gh.issues), 1)
        self.assertEqual(self.gh.issues[0]['state'], 'open')

        code, msg = self.run_cmp('failed', hours=1)
        self.assertEqual(code, 0)
        self.assertIn('repeat of open incident', msg)
        self.assertEqual(len(self.gh.issues), 1)

        weekend = self.now + dt.timedelta(days=2)
        self.assertEqual(sa.decide_cmp_weekend(self.dir, weekend)[0], 1)
        code, _ = self.run_cmp('failed', hours=25)
        self.assertEqual(code, 1)
        self.assertEqual(len(self.gh.comments), 1)
        self.assertEqual(self.run_cmp('failed', hours=26)[0], 0)

        self.set_asof('2026-12-24')
        code, msg = self.run_cmp('ok', hours=27)
        self.assertEqual(code, 0)
        self.assertIn('recovered', msg)
        self.assertEqual(self.gh.issues[0]['state'], 'closed')
        self.assertEqual(sa.decide_cmp_weekend(self.dir, weekend)[0], 0)

        self.assertEqual(self.run_cmp('failed', hours=28)[0], 0)
        self.assertEqual(len(self.gh.issues), 1)
        self.assertEqual(self.run_cmp('failed', hours=29)[0], 1)
        self.assertEqual(len(self.gh.issues), 2)

    def test_success_between_failures_resets_consecutive_count(self):
        self.assertEqual(self.run_cmp('failed')[0], 0)
        self.assertEqual(self.run_cmp('ok')[0], 0)
        self.assertEqual(self.run_cmp('failed')[0], 0)
        self.assertEqual(self.gh.issues, [])

    def test_github_lookup_failure_alerts(self):
        self.gh.broken = True
        with contextlib.redirect_stdout(io.StringIO()):
            code, msg = self.run_cmp('failed')
        self.assertEqual(code, 1)
        self.assertIn('::error::', msg)

    def test_weekend_holiday_and_missing_file(self):
        self.set_asof('2026-12-31')
        saturday = dt.datetime(2027, 1, 2, 10, 17, tzinfo=sd.ET)
        self.assertEqual(sa.decide_cmp_weekend(self.dir, saturday)[0], 0)
        os.remove(os.path.join(self.dir, 'cmp-daily.json'))
        self.assertEqual(sa.decide_cmp_weekend(self.dir, saturday)[0], 1)

    def test_workflow_wiring(self):
        root = os.path.join(os.path.dirname(__file__), '..')
        with open(os.path.join(root, '.github/workflows/prices.yml')) as f:
            yml = f.read()
        recap = yml.split('\n  recap:\n', 1)[1]
        weekend = yml.split('\n  btcd-stall-check:\n', 1)[1].split('\n  recap:\n', 1)[0]
        self.assertLess(recap.index('tools/desk_intraday.py --reconcile-latest-week'),
                        recap.index('tools/screener_daily.py --out-dir'))
        self.assertIn('assets/data/stock-weekly-*.json', recap)
        self.assertIn("steps.reconcile_weekly.outputs.changed == '1'", recap)
        self.assertIn('name: ' + sa.CMP_ALERT_STEP, recap)
        self.assertLess(recap.index('id: push'), recap.index('name: ' + sa.CMP_ALERT_STEP))
        self.assertIn('tools/screener_alert.py --cmp "$status"', recap)
        self.assertIn('tools/screener_alert.py --cmp weekend', weekend)
        self.assertIn('or cmp_lag', yml)


if __name__ == '__main__':
    unittest.main(verbosity=1)


class TestFuturesGrace(unittest.TestCase):
    def test_futures_keys_pinned_to_screener_daily(self):
        self.assertEqual(sa.FUTURES, sd.FUTURES)

    def test_gold_wti_stale_evening_quiet_next_morning_red(self):
        log = ('screener-daily wrote 22 file(s) -> /tmp/screener-daily\n')
        with tempfile.TemporaryDirectory() as tmp:
            p = write_log(tmp, log)
            write_daily(tmp, 'GOLD', '2026-12-28')
            write_daily(tmp, 'WTI', '2026-12-28')
            evening = dt.datetime(2026, 12, 29, 19, 20, tzinfo=sd.ET)
            code, msg = sa.decide('', 'GOLD, WTI', p, tmp, now=evening)
            self.assertEqual(code, 0, msg)
            morning = dt.datetime(2026, 12, 30, 8, 0, tzinfo=sd.ET)
            code, msg = sa.decide('', 'GOLD, WTI', p, tmp, now=morning)
            self.assertEqual(code, 1, msg)
            late = dt.datetime(2026, 12, 29, 21, 35, tzinfo=sd.ET)
            code, msg = sa.decide('GOLD, WTI', 'GOLD, WTI', p, tmp, now=late)
            self.assertEqual(code, 1, msg)

    def test_non_futures_stale_evening_still_red(self):
        log = ('screener-daily wrote 22 file(s) -> /tmp/screener-daily\n')
        with tempfile.TemporaryDirectory() as tmp:
            p = write_log(tmp, log)
            write_daily(tmp, 'GOLD', '2026-12-28')
            write_daily(tmp, 'DIA', '2026-12-28')
            evening = dt.datetime(2026, 12, 29, 19, 20, tzinfo=sd.ET)
            code, msg = sa.decide('', 'DIA, GOLD', p, tmp, now=evening)
            self.assertEqual(code, 1, msg)
