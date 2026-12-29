#!/usr/bin/env python3
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import book_stats_reconcile as rec
import stats as stats_mod

HISTORY = os.path.join(ROOT, "tests/fixtures/history-2026-11-29.json")
LEDGER = os.path.join(ROOT, "assets/js/ledger.js")
BOOK = os.path.join(ROOT, "assets/js/book.js")


@unittest.skipUnless(shutil.which("node"), "node not available")
class BookStatsReconcile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="ps-reconcile-")
        cls.stats_path = os.path.join(cls.tmp, "stats.json")
        rc = stats_mod.main([
            "--history", HISTORY, "--ledger", LEDGER,
            "--out-stats", cls.stats_path,
            "--out-csv", os.path.join(cls.tmp, "history.csv"),
            "--now", "2026-12-28T00:00:00Z"])
        assert rc == 0, rc
        with open(cls.stats_path) as f:
            cls.published = json.load(f)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_rec(self, published):
        path = os.path.join(self.tmp, "tampered.json")
        with open(path, "w") as f:
            json.dump(published, f)
        return rec.reconcile(HISTORY, path, LEDGER, BOOK)[0]

    def test_generated_stats_reconcile_with_book_js(self):
        self.assertEqual(self.run_rec(self.published), [])

    def test_cli_ok(self):
        proc = subprocess.run(
            [sys.executable,
             os.path.join(ROOT, "tools/book_stats_reconcile.py"),
             "--history", HISTORY, "--stats", self.stats_path],
            capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("RECONCILE OK", proc.stdout)

    def test_tampered_value_fails(self):
        bad = copy.deepcopy(self.published)
        bad["series"]["berkshire"]["value"] += 100.0
        problems = self.run_rec(bad)
        self.assertTrue(any("berkshire.value" in p for p in problems),
                        problems)

    def test_tampered_monthly_fails(self):
        bad = copy.deepcopy(self.published)
        mo = sorted(bad["series"]["hf"]["monthly"])[0]
        bad["series"]["hf"]["monthly"][mo] += 1.0
        problems = self.run_rec(bad)
        self.assertTrue(any("hf.monthly" in p for p in problems), problems)

    def test_stale_sha_and_as_of_fail(self):
        bad = copy.deepcopy(self.published)
        bad["history_sha256"] = "0" * 64
        bad["as_of"] = "2020-01-01"
        problems = self.run_rec(bad)
        self.assertTrue(any(p.startswith("history_sha256") for p in problems),
                        problems)
        self.assertTrue(any(p.startswith("as_of") for p in problems), problems)

    def test_tampered_pulse_fails(self):
        bad = copy.deepcopy(self.published)
        bad["pulse"]["saylor"]["below_peak"] += 50.0
        problems = self.run_rec(bad)
        self.assertTrue(any("pulse.saylor.below_peak" in p for p in problems),
                        problems)


class NewToolsExecutable(unittest.TestCase):
    # Dwight review, PR #149: new tools carry a shebang, so they must
    # carry the exec bit too. Pepper's snapshot push cannot carry file
    # modes; see proposals/jan-workflows-dec28/README.md for the
    # git update-index --chmod=+x line Chief applies with the patch.
    def test_new_tools_are_executable(self):
        for rel in ("tools/book_stats_reconcile.py",
                    "tools/playwright_smoke_gate.py"):
            path = os.path.join(ROOT, rel)
            with open(path) as f:
                self.assertTrue(f.readline().startswith("#!"), rel)
            self.assertTrue(os.access(path, os.X_OK),
                            rel + " is not executable (chmod +x)")


if __name__ == "__main__":
    unittest.main()
