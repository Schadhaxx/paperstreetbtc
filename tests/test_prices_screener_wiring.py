#!/usr/bin/env python3
"""Wiring tests for the screener-daily fail-loud step and the final-close
lag check, both embedded in .github/workflows/prices.yml.

Follow-up #1: the recap job's screener_daily step must set the failed=
output when the gen wrote nothing (wrote=0) or the post-write check
failed, with failed=unknown when the log has no FAILED line -- otherwise
the trailing fail-loud step never fires and a total write failure stays
silent. The --stale-check must run only in the recap job (it is already
deduped once per incident by tools/screener_alert.py).
Follow-up #4: the final-close check must retrigger the recap when an
ind-daily file lags history's newest final close, only after the 18:00 ET
indicator finality time; the lag predicate is extracted from the workflow
and unit-tested (same pattern as tests/test_history_stale_fallback.py).
No network: the workflow YAML is read locally.
Run: python3 tests/test_prices_screener_wiring.py
"""
import os
import textwrap
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
YML = open(os.path.join(ROOT, '.github/workflows/prices.yml')).read()


def _step(text, name):
    """The workflow step whose `name:` line contains `name`, as text."""
    i = text.index(name)
    j = text.index('      - name:', i + 1)
    return text[i:j]


SCREENER_STEP = _step(
    YML, 'Screener daily closes (validated; never blocks the recap or prices)')
FINALC_STEP = _step(YML, 'Final-close check (decides whether the recap job runs)')
IND_FILES = ('ind-daily-wti.json', 'ind-daily-gold.json',
             'ind-daily-us10y.json', 'ind-daily-vix.json', 'ind-daily-dia.json',
             'ind-daily-qqq.json', 'ind-daily-usdcad.json', 'ind-daily-dxy.json')

# Extract lagged() (defined in the finalc heredoc) and exec it.
_L = YML.split('\n')
_i0 = next(i for i, l in enumerate(_L) if 'def lagged(' in l)
_body = [_L[_i0]]
for _l in _L[_i0 + 1:]:
    if _l.strip() == '' or _l.startswith(' ' * 14):
        _body.append(_l)
    else:
        break
_G = {}
exec(textwrap.dedent('\n'.join(_body)), _G)
lagged = _G['lagged']


def _finalc_heredoc():
    """The finalc step's inline Python block (dedented source)."""
    lines = YML.split('\n')
    i0 = next(i for i, l in enumerate(lines)
              if "<<'PY' >> \"$GITHUB_OUTPUT\"" in l)
    i1 = next(i for i in range(i0 + 1, len(lines))
              if lines[i].strip() == 'PY')
    return textwrap.dedent('\n'.join(lines[i0 + 1:i1]))


class TestFailLoudWiring(unittest.TestCase):
    def test_wrote_zero_branch_sets_failed_unknown(self):
        # The early-exit branch (wrote=0, or gen ok but check failed)
        # must set the failed= output before exiting, or the trailing
        # fail-loud step never fires.
        branch = SCREENER_STEP.split('if [ "$wrote" -eq 0 ]')[1].split('exit 0')[0]
        self.assertIn('echo "failed=${failed:-unknown}" >> $GITHUB_OUTPUT', branch)

    def test_gen_failed_branch_sets_failed_unknown(self):
        # A gen failure with no FAILED line in the log must still go red:
        # an empty failed= output would skip the fail-loud step entirely.
        branch = SCREENER_STEP.split('if [ "$gen_rc" -ne 0 ]; then')[1].split('else')[0]
        self.assertIn('failed=${failed:-unknown}', branch)

    def test_success_still_clears_failed(self):
        # A clean gen must leave failed= empty so the fail-loud step stays
        # skipped -- "unknown" is only for the failure paths.
        branch = SCREENER_STEP.split('if [ "$gen_rc" -ne 0 ]; then')[1]
        self.assertIn('failed=""', branch)

    def test_stale_check_runs_only_in_recap(self):
        # The staleness check runs only in the recap job (once in the
        # whole workflow), never on the 5-minute fetch ticks; repeats are
        # quieted by tools/screener_alert.py's once-per-incident dedupe.
        self.assertEqual(YML.count('--stale-check'), 1)
        self.assertIn('--stale-check', SCREENER_STEP)

    def test_fail_loud_step_gated_on_failed_or_stale(self):
        self.assertIn("steps.screener_daily.outputs.failed != ''", YML)
        self.assertIn("steps.screener_daily.outputs.stale != ''", YML)
        self.assertIn('tools/screener_alert.py', YML)


class TestLagged(unittest.TestCase):
    def test_behind(self):
        self.assertTrue(lagged(['2026-11-25'], [], '2026-11-27'))

    def test_current(self):
        self.assertFalse(lagged(['2026-11-27'], [], '2026-11-27'))

    def test_ahead(self):
        self.assertFalse(lagged(['2026-11-28'], [], '2026-11-27'))

    def test_one_miss(self):
        self.assertTrue(lagged(['2026-11-27'], ['ind-daily-vix.json'], '2026-11-27'))

    def test_all_failed_no_retrigger(self):
        # Every fetch failing means raw.githubusercontent is down, not
        # that a file lags -- no retrigger (avoids false retriggers).
        self.assertFalse(lagged([], ['a', 'b'], '2026-11-27'))

    def test_no_newest(self):
        self.assertFalse(lagged(['2026-11-25'], [], ''))


class TestIndLagWiring(unittest.TestCase):
    def test_all_eight_ind_files_fetched(self):
        for f in IND_FILES:
            self.assertIn(f, FINALC_STEP, f)

    def test_ind_lag_feeds_flag(self):
        flag_line = [l for l in FINALC_STEP.split('\n')
                     if l.strip().startswith('flag = ')][0]
        self.assertIn('ind_lag', flag_line)

    def test_ind_lag_gated_on_18_et(self):
        # Before the 18:00 ET indicator finality time (IND_FINAL_HM in
        # tools/screener_daily.py) an ind file at yesterday's asOf is
        # expected, not a lag -- without this gate the recap would re-run
        # every 5 min from the 4 PM stock close until 6 PM on every
        # normal day.
        ind_line = [l for l in FINALC_STEP.split('\n') if 'ind_lag =' in l][0]
        self.assertIn('now_et.hour >= 18', ind_line)

    def test_stock_lag_uses_same_predicate(self):
        sd_line = [l for l in FINALC_STEP.split('\n') if 'sd_lag =' in l][0]
        self.assertIn('lagged(sd_asofs, sd_miss, new)', sd_line)

    def test_finalc_block_compiles(self):
        compile(_finalc_heredoc(), '<finalc>', 'exec')


if __name__ == '__main__':
    unittest.main(verbosity=1)
