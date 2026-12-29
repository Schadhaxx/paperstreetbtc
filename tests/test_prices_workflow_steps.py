#!/usr/bin/env python3
"""Workflow-step tests for the STRC follow-ups in .github/workflows/prices.yml.

Follow-up #1 (Dec 9, 2026): the Stats + CSV step must rebuild stats.json /
history.csv not only when this run's candidate history.json differs from
the published one, but also when the published history.json differs from
the history.json stats.json was built from (its recorded history_sha256).
A direct data-branch push — a history.json heal — changes the published
history without producing a candidate diff, so the old cmp-only check
skipped the rebuild and the CSV stayed stale (Dec 8, 2026: history.csv
kept 47297.519531 after history.json was healed to 47287.280696).

Follow-up #2 (Dec 9, 2026): the recap job's STRC auto-add step must fail
visibly when tools/strc_autoadd.py exits non-zero (missing declared row,
guard trip, hold, drifted list). The old step had continue-on-error: true
and turned exit 1 into exit 0, so the run stayed green while a declared
row was missing. The tool already opens a deduped GitHub issue; the step
failure is in addition, not instead — and with no continue-on-error the
later recap steps (gen, commit) are skipped, so no half-fresh ledger is
published.

No network: the workflow YAML is read locally; the step scripts are
executed in temp dirs against the real tools/stats.py and stub tools.
Run: python3 tests/test_prices_workflow_steps.py
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
YML = open(os.path.join(ROOT, '.github/workflows/prices.yml')).read()
def _fixture_history():
    """A history.json the real stats.py accepts, with a Dec 8 BTC close.

    The frozen fixture tests/fixtures/history-2026-11-29.json (229 closes,
    2025-12-31..2026-11-27) plus a 2026-12-08 close carrying the healed
    BTC value 47287.280696. Skips the simulation tests if the fixture is
    missing rather than guessing at stats.py's input shape.
    """
    fixture = os.path.join(ROOT, 'tests', 'fixtures',
                           'history-2026-11-29.json')
    if not os.path.exists(fixture):
        raise unittest.SkipTest('frozen history fixture missing: %s'
                                % fixture)
    d = json.load(open(fixture))
    last = sorted(d['closes'])[-1]
    row = dict(d['closes'][last], BTC=47287.280696)
    d['closes']['2026-12-08'] = row
    d['updated'] = '2026-12-09T13:06:45Z'
    return json.dumps(d).encode()


def _step(text, name):
    """The workflow step whose `name:` line contains `name`, as text."""
    i = text.index(name)
    j = text.index('      - name:', i + 1)
    return text[i:j]


STATS_STEP = _step(YML, 'Stats + CSV')
AUTOADD_STEP = _step(YML, 'STRC dividend auto-add')


def _run_block(step_text):
    """The step's `run: |` literal block, dedented."""
    lines = step_text.split('\n')
    i0 = next(i for i, l in enumerate(lines) if l.strip() == 'run: |')
    body = []
    for l in lines[i0 + 1:]:
        if l == '' or l.startswith(' ' * 10):
            body.append(l[10:] if l.startswith(' ' * 10) else l)
        else:
            break
    return textwrap.dedent('\n'.join(body).rstrip('\n') + '\n')


STATS_RUN = _run_block(STATS_STEP)
AUTOADD_RUN = _run_block(AUTOADD_STEP)


class TestStepText(unittest.TestCase):
    def test_stats_step_checks_staleness_vs_recorded_sha(self):
        self.assertIn('history_sha256', STATS_RUN)
        self.assertIn('sha256sum work/history.json', STATS_RUN)
        # A missing stats.json is stale too: rebuild to create it.
        self.assertIn("! -f work/stats.json", STATS_RUN)

    def test_stats_step_keeps_cmp_fallback_and_stats_invocation(self):
        self.assertIn('cmp -s "$PREV/history.json" work/history.json',
                      STATS_RUN)
        self.assertIn('tools/stats.py', STATS_RUN)
        self.assertIn('--history work/history.json', STATS_RUN)
        self.assertIn('--out-stats work/stats.json', STATS_RUN)
        self.assertIn('--out-csv work/history.csv', STATS_RUN)
        self.assertIn('hist_changed=1', STATS_RUN)
        self.assertIn('hist_changed=0', STATS_RUN)

    def test_autoadd_step_has_no_continue_on_error(self):
        # The key lives in the step header (before `run: |`); the comment
        # prose itself mentions continue-on-error as the thing removed.
        header = AUTOADD_STEP.split('run: |')[0]
        self.assertNotIn('continue-on-error', header)

    def test_autoadd_step_fails_on_tool_error(self):
        self.assertIn('exit 1', AUTOADD_RUN)
        self.assertNotIn('exit 0', AUTOADD_RUN)
        self.assertIn('::error::', AUTOADD_RUN)

    def test_autoadd_step_name_and_comment_describe_current_behavior(self):
        # The step NAME must not promise "never blocks" any more; the
        # comment prose may still say a failed Yahoo fetch never blocks
        # a schedule-declared row (true — Yahoo is advisory only).
        name_line = AUTOADD_STEP.split('\n')[0]
        self.assertNotIn('never blocks', name_line)
        self.assertIn('The schedule is the source', AUTOADD_RUN)
        self.assertIn('advisory', AUTOADD_RUN)
        self.assertIn('--fetch-yahoo', AUTOADD_RUN)
        # The old comment said rows came from the Portfolio mirror and
        # Yahoo supplied the declared-through date; both are stale now
        # that the schedule is the source.
        self.assertNotIn('from the Portfolio mirror', AUTOADD_RUN)
        self.assertNotIn('declared-through date', AUTOADD_RUN)


class TestStatsGuardSimulation(unittest.TestCase):
    """Run the stats step's guard against temp work/ + prev/ dirs."""

    def _setup(self, history_bytes, stats_bytes):
        tmp = tempfile.mkdtemp(prefix='stats-guard-')
        self.addCleanup(shutil.rmtree, tmp, True)
        os.makedirs(os.path.join(tmp, 'work'))
        os.makedirs(os.path.join(tmp, 'prev'))
        src = os.path.join(tmp, 'src')
        os.makedirs(os.path.join(src, 'tools'))
        shutil.copy(os.path.join(ROOT, 'tools', 'stats.py'),
                    os.path.join(src, 'tools', 'stats.py'))
        shutil.copy(os.path.join(ROOT, 'assets', 'js', 'ledger.js'),
                    os.path.join(src, 'ledger.js'))
        with open(os.path.join(tmp, 'work', 'history.json'), 'wb') as f:
            f.write(history_bytes)
        with open(os.path.join(tmp, 'prev', 'history.json'), 'wb') as f:
            f.write(history_bytes)
        if stats_bytes is not None:
            with open(os.path.join(tmp, 'work', 'stats.json'), 'wb') as f:
                f.write(stats_bytes)
        out = os.path.join(tmp, 'github-output.txt')
        open(out, 'w').close()
        return tmp, src, out

    def _run(self, tmp, src, out):
        script = os.path.join(tmp, 'step.sh')
        with open(script, 'w') as f:
            f.write(STATS_RUN)
        env = dict(os.environ, PREV=os.path.join(tmp, 'prev'),
                   SRC=src, GITHUB_OUTPUT=out)
        r = subprocess.run(['bash', script], cwd=tmp, env=env,
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return open(out).read()

    def test_heal_case_rebuilds_even_with_no_candidate_diff(self):
        # The Dec 8, 2026 heal: published history carries the healed
        # close, the candidate is byte-identical to it (no diff), but
        # stats.json still records the pre-heal SHA — stats must run.
        hist = _fixture_history()
        stale_stats = json.dumps(
            {'history_sha256': '0' * 64,
             'generated': '2026-12-09T09:00:42Z'}).encode()
        tmp, src, out = self._setup(hist, stale_stats)
        outputs = self._run(tmp, src, out)
        self.assertIn('hist_changed=1', outputs)
        new_stats = json.load(open(os.path.join(tmp, 'work', 'stats.json')))
        self.assertEqual(
            new_stats['history_sha256'],
            hashlib.sha256(hist).hexdigest())
        csv_text = open(os.path.join(tmp, 'work', 'history.csv')).read()
        self.assertIn('2026-12-08,47287.280696,', csv_text)

    def test_unchanged_case_skips(self):
        hist = _fixture_history()
        matching_stats = json.dumps(
            {'history_sha256': hashlib.sha256(hist).hexdigest(),
             'generated': '2026-12-09T09:00:42Z'}).encode()
        tmp, src, out = self._setup(hist, matching_stats)
        with open(os.path.join(tmp, 'work', 'stats.json'), 'rb') as f:
            before = f.read()
        outputs = self._run(tmp, src, out)
        self.assertIn('hist_changed=0', outputs)
        self.assertFalse(os.path.exists(os.path.join(tmp, 'work',
                                                    'history.csv')))
        with open(os.path.join(tmp, 'work', 'stats.json'), 'rb') as f:
            after = f.read()
        self.assertEqual(before, after)

    def test_missing_stats_json_rebuilds(self):
        hist = _fixture_history()
        tmp, src, out = self._setup(hist, None)
        outputs = self._run(tmp, src, out)
        self.assertIn('hist_changed=1', outputs)
        self.assertTrue(os.path.exists(os.path.join(tmp, 'work',
                                                   'history.csv')))


class TestAutoAddStepSimulation(unittest.TestCase):
    """Run the auto-add step's script against a stub tool."""

    def _setup(self, stub_exit):
        tmp = tempfile.mkdtemp(prefix='autoadd-step-')
        self.addCleanup(shutil.rmtree, tmp, True)
        tools = os.path.join(tmp, 'tools')
        os.makedirs(tools)
        with open(os.path.join(tools, 'strc_autoadd.py'), 'w') as f:
            f.write('import sys; sys.exit(%d)\n' % stub_exit)
        for rel in ('assets/js/ledger.js', 'assets/js/compare.js',
                    'assets/data/strc_dividends_applied.csv'):
            p = os.path.join(tmp, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, 'w').write('')
        os.makedirs(os.path.join(tmp, 'recap'), exist_ok=True)
        subprocess.run(['git', 'init', '-q'], cwd=tmp, check=True)
        subprocess.run(['git', '-C', tmp, 'config', 'user.email',
                        't@t'], check=True)
        subprocess.run(['git', '-C', tmp, 'config', 'user.name',
                        't'], check=True)
        subprocess.run(['git', '-C', tmp, 'add', '-A'], check=True)
        subprocess.run(['git', '-C', tmp, 'commit', '-qm', 'init'],
                       check=True)
        out = os.path.join(tmp, 'github-output.txt')
        open(out, 'w').close()
        return tmp, out

    def _run(self, tmp, out):
        script = os.path.join(tmp, 'step.sh')
        with open(script, 'w') as f:
            f.write(AUTOADD_RUN)
        env = dict(os.environ, GITHUB_OUTPUT=out)
        return subprocess.run(['bash', script], cwd=tmp, env=env,
                              capture_output=True, text=True, timeout=60)

    def test_tool_failure_fails_the_step(self):
        tmp, out = self._setup(1)
        r = self._run(tmp, out)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn('::error::', r.stdout + r.stderr)
        self.assertIn('changed=0', open(out).read())

    def test_tool_success_passes_the_step(self):
        tmp, out = self._setup(0)
        r = self._run(tmp, out)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('changed=0', open(out).read())


class TestOpsHardening(unittest.TestCase):
    def test_friday_evening_cron_covers_est_tail(self):
        self.assertIn("'*/5 0-2 * * 6'", YML)

    def test_finalc_uses_local_git_show_not_raw_fetches(self):
        step = _step(YML, 'Final-close check')
        self.assertIn("git -C work fetch -q --depth 1 origin main", step)
        self.assertIn("'show', f'FETCH_HEAD:{path}'", step)
        self.assertNotIn('raw.githubusercontent', step)
        self.assertNotIn('urlopen', step)

    def test_ta_lines_refresh_main_only_and_freeze_guarded(self):
        yml = open(os.path.join(ROOT, '.github/workflows/ta-lines-refresh.yml')).read()
        self.assertIn('branches: [main]', yml)
        self.assertIn('tools/weekend_freeze_guard.py', yml)
        self.assertEqual(yml.count("steps.freeze.outputs.ok == '1'"), 3)

    def test_post_merge_smoke_pinned_cached_and_guarded(self):
        yml = open(os.path.join(ROOT, '.github/workflows/post-merge-smoke.yml')).read()
        for line in yml.splitlines():
            if 'uses:' in line:
                self.assertRegex(line, r'@[0-9a-f]{40}\b', line)
        self.assertIn('actions/cache@', yml)
        self.assertIn('[ -f smoke.txt ]', yml)

if __name__ == '__main__':
    unittest.main(verbosity=2)
