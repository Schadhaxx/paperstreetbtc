#!/usr/bin/env python3
import argparse
import contextlib
import datetime as dt
import io
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import desk_watchdog
import freshness_watchdog as fw
import live_smoke
import screener_alert as screener
import stall_alert
import strc_autoadd
import strc_automation as automation
import strc_filing_check as filing


def capture():
    calls = []

    def fake(title, body, **kwargs):
        calls.append((title, body, kwargs))
        return True, "opened issue #1"

    return calls, fake


def copy_tree(tmp, files):
    for rel in files:
        dst = os.path.join(tmp, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(os.path.join(ROOT, rel), dst)
    return tmp


class StrcAlertSites(unittest.TestCase):
    def test_exactly_thirteen_call_sites(self):
        counts = {}
        for rel in ("tools/strc_autoadd.py", "tools/strc_automation.py",
                    "tools/strc_filing_check.py"):
            text = pathlib.Path(ROOT, rel).read_text()
            counts[rel] = len(re.findall(r"(?<!def )(?<!\w)open_github_issue\(", text))
        self.assertEqual(counts, {"tools/strc_autoadd.py": 5,
                                  "tools/strc_automation.py": 3,
                                  "tools/strc_filing_check.py": 5})

    def test_open_issue_gh_token_precedence_and_payload(self):
        calls = []

        class Resp:
            def __init__(self, payload):
                self.payload = payload

            def read(self):
                return json.dumps(self.payload).encode()

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def opener(req, timeout=30):
            calls.append(req)
            return Resp([] if req.get_method() == "GET" else {"number": 9})

        env = {"GITHUB_ACTIONS": "true", "GH_TOKEN": "gh-token",
               "GITHUB_TOKEN": "github-token",
               "GITHUB_REPOSITORY": "owner/repo"}
        with mock.patch.dict(os.environ, env, clear=False):
            created, note = strc_autoadd.open_github_issue(
                "T", "B", opener=opener, labels=["strc-verifier"],
                assignees=["Schadhaxx"])
        self.assertTrue(created)
        self.assertEqual(note, "opened issue #9")
        self.assertEqual([r.get_method() for r in calls], ["GET", "POST"])
        self.assertEqual(calls[0].headers.get("Authorization"), "Bearer gh-token")
        self.assertEqual(json.loads(calls[1].data),
                         {"title": "T", "body": "B",
                          "labels": ["strc-verifier"],
                          "assignees": ["Schadhaxx"]})

    def autoadd_tree(self):
        tmp = tempfile.mkdtemp(prefix="alert-autoadd-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        return copy_tree(tmp, (
            "assets/js/ledger.js", "assets/js/compare.js",
            "assets/data/strc_dividends_applied.csv",
            "assets/data/strc_declared_schedule.csv"))

    def run_autoadd(self, tmp, args, patches=None):
        calls, fake = capture()
        out, err = io.StringIO(), io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(
                strc_autoadd, "open_github_issue", fake))
            for name, value in (patches or {}).items():
                stack.enter_context(mock.patch.object(strc_autoadd, name, value))
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = strc_autoadd.main(["--repo", tmp] + args)
        return rc, calls, out.getvalue(), err.getvalue()

    def test_autoadd_schedule_ended_fires(self):
        tmp = self.autoadd_tree()
        rc, calls, out, _ = self.run_autoadd(
            tmp, ["--today", "2027-02-02"],
            {"derive_due_rows": lambda *a: ([], [], None),
             "schedule_ended": lambda *a: "declared schedule ends 2027-01-31; recap still publishes",
             "due_pending": lambda *a: []})
        self.assertEqual(rc, 0)
        self.assertIn("::warning::strc auto-add:", out)
        self.assertEqual(len(calls), 1)
        self.assertIn("declared schedule ends 2027-01-31", calls[0][0])

    def test_autoadd_hold_fires(self):
        tmp = self.autoadd_tree()
        rc, calls, _, _ = self.run_autoadd(
            tmp, ["--today", "2026-12-29"],
            {"derive_due_rows": lambda *a: ([], ["schedule missing rate"], "missing")})
        self.assertEqual(rc, 1)
        self.assertTrue(calls[0][0].startswith("STRC auto-add HOLD:"))

    def test_autoadd_guard_trip_fires(self):
        tmp = self.autoadd_tree()
        yahoo = os.path.join(tmp, "yahoo.json")
        with open(yahoo, "w") as f:
            json.dump({"chart": {"result": [{"events": {"dividends": {}}}]}}, f)
        rc, calls, _, _ = self.run_autoadd(
            tmp, ["--today", "2026-12-29", "--yahoo-file", yahoo],
            {"derive_due_rows": lambda *a: ([], [], None),
             "schedule_ended": lambda *a: None,
             "guard_check": lambda *a: (["amount jump"], True)})
        self.assertEqual(rc, 1)
        self.assertTrue(calls[0][0].startswith("STRC auto-add guard trip:"))

    def test_autoadd_pending_after_attempt_fires(self):
        tmp = self.autoadd_tree()
        rc, calls, _, _ = self.run_autoadd(
            tmp, ["--today", "2026-12-29"],
            {"derive_due_rows": lambda *a: ([], [], None),
             "schedule_ended": lambda *a: None,
             "due_pending": lambda *a: ["2026-12-29"]})
        self.assertEqual(rc, 1)
        self.assertIn("declared row(s) missing: 2026-12-29", calls[0][0])

    def test_autoadd_exception_with_pending_fires(self):
        tmp = self.autoadd_tree()

        def boom(path):
            raise RuntimeError("mirror unreadable")

        rc, calls, _, _ = self.run_autoadd(
            tmp, ["--today", "2026-12-29"], {"read_csv": boom})
        self.assertEqual(rc, 1)
        self.assertIn("declared row(s) missing: 2026-12-29", calls[0][0])
        self.assertIn("mirror unreadable", calls[0][1])

    def automation_repo(self, last_rate=10.0):
        tmp = tempfile.mkdtemp(prefix="alert-automation-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        os.makedirs(os.path.join(tmp, "assets/data"))
        lines = pathlib.Path(ROOT, "assets/data/strc_declared_schedule.csv").read_text().splitlines()
        dec = "\n".join([lines[0]] + [x for x in lines[1:]
                                      if x.startswith("2026-12-")]) + "\n"
        with open(os.path.join(tmp, automation.SCHED), "w") as f:
            f.write(dec)
        with open(os.path.join(tmp, automation.STATE), "w") as f:
            json.dump({"processed": {}, "last_rate_percent": last_rate}, f)
        return tmp

    def test_automation_rate_change_auto_applied_fires(self):
        tmp = self.automation_repo()
        calls, fake = capture()
        fixture = os.path.join(
            ROOT, "tests/fixtures/strc-jan-8k-2026-12-15-real.htm")
        with mock.patch.object(automation, "open_github_issue", fake):
            entry = automation.run(
                tmp, 2027, 1, "auto", fixture, accession="rate-1",
                today=dt.date(2026, 12, 19), alert=True)
        self.assertTrue(entry["applied"])
        self.assertEqual(len(calls), 1)
        self.assertIn("rate change auto-applied", calls[0][0])
        self.assertEqual(calls[0][2]["labels"], ["strc-verifier"])
        self.assertEqual(calls[0][2]["assignees"], ["Schadhaxx"])

    def test_automation_amber_and_red_fire(self):
        fixture = os.path.join(
            ROOT, "tests/fixtures/strc-jan-8k-2026-12-15-real.htm")
        for gate in ("amber", "red"):
            tmp = self.automation_repo(last_rate=12.0)
            calls, fake = capture()
            with mock.patch.object(automation, "open_github_issue", fake), \
                    mock.patch.object(automation, "validate",
                                      return_value=(
                                          ["bad"] if gate == "red" else [],
                                          ["ambiguous"] if gate == "amber" else [])), \
                    mock.patch.object(automation, "classify",
                                      return_value="rate_change"), \
                    mock.patch.object(automation, "gate",
                                      return_value=(gate, ["reason"])):
                automation.run(tmp, 2027, 1, "shadow", fixture,
                               accession=gate + "-1",
                               today=dt.date(2026, 12, 19), alert=True)
            self.assertEqual(len(calls), 1, gate)
            self.assertIn("STRC automation %s: rate_change" % gate, calls[0][0])

    def test_automation_declaration_missing_fires(self):
        calls, fake = capture()

        def missing(*args, **kwargs):
            raise filing.TableNotFound("no declaration table")

        with mock.patch.object(automation, "open_github_issue", fake), \
                mock.patch.object(automation, "run", missing), \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            rc = automation.main(["--year", "2027", "--month", "2",
                                  "--filing-file", "fixture.htm"])
        self.assertEqual(rc, 3)
        self.assertEqual(calls[0][0],
                         "STRC automation: declaration missing 2027-02")

    def filing_repo(self):
        tmp = tempfile.mkdtemp(prefix="alert-filing-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        return copy_tree(tmp, (
            "assets/data/strc_declared_schedule.csv",
            "assets/data/strc_dividends_applied.csv"))

    def run_filing(self, tmp, args, patches=None):
        calls, fake = capture()
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(
                filing, "open_github_issue", fake))
            for name, value in (patches or {}).items():
                stack.enter_context(mock.patch.object(filing, name, value))
            with contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                rc = filing.main(["--repo", tmp, "--year", "2026",
                                  "--month", "12", "--no-yahoo"] + args)
        return rc, calls

    def assert_filing_alert(self, calls, title):
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], title)
        self.assertEqual(calls[0][2]["labels"], filing.ISSUE_LABELS)
        self.assertEqual(calls[0][2]["assignees"], filing.ISSUE_ASSIGNEES)

    def test_filing_file_table_not_found_fires(self):
        tmp = self.filing_repo()
        path = os.path.join(tmp, "filing.htm")
        with open(path, "w") as f:
            f.write("<html><body>no table</body></html>")
        rc, calls = self.run_filing(tmp, ["--filing-file", path])
        self.assertEqual(rc, 3)
        self.assert_filing_alert(calls, filing.TITLE_NOT_FOUND)

    def test_filing_edgar_unreachable_fires(self):
        tmp = self.filing_repo()

        def boom(*args, **kwargs):
            raise filing.EdgarUnreachable("HTTP 500")

        rc, calls = self.run_filing(tmp, [], {"find_declaration_filing": boom})
        self.assertEqual(rc, 2)
        self.assert_filing_alert(calls, filing.TITLE_UNREACHABLE)

    def test_filing_live_table_not_found_fires(self):
        tmp = self.filing_repo()

        def boom(*args, **kwargs):
            raise filing.TableNotFound("format drift")

        rc, calls = self.run_filing(tmp, [], {"find_declaration_filing": boom})
        self.assertEqual(rc, 3)
        self.assert_filing_alert(calls, filing.TITLE_NOT_FOUND)
        self.assertIn("format may have drifted", calls[0][1])

    def test_filing_monthly_total_mismatch_fires(self):
        tmp = self.filing_repo()
        sched = os.path.join(tmp, "assets/data/strc_declared_schedule.csv")
        text = pathlib.Path(sched).read_text().replace(
            "2026-12-01,0.03,", "2026-12-01,0.04,", 1)
        with open(sched, "w") as f:
            f.write(text)
        fixture = os.path.join(ROOT, "tests/fixtures/strc-dec-8k-2026-11-16.htm")
        rc, calls = self.run_filing(tmp, ["--filing-file", fixture])
        self.assertEqual(rc, 1)
        self.assert_filing_alert(calls, filing.TITLE_MISMATCH)
        self.assertIn("monthly total", calls[0][1])

    def test_filing_schedule_mirror_mismatch_fires(self):
        tmp = self.filing_repo()
        mirror = os.path.join(tmp, "assets/data/strc_dividends_applied.csv")
        text = pathlib.Path(mirror).read_text().replace(
            "2026-12-01,2026-12-01,2026-12-02,0.03",
            "2026-12-01,2026-12-01,2026-12-02,0.04", 1)
        with open(mirror, "w") as f:
            f.write(text)
        fixture = os.path.join(ROOT, "tests/fixtures/strc-dec-8k-2026-11-16.htm")
        rc, calls = self.run_filing(tmp, ["--filing-file", fixture])
        self.assertEqual(rc, 1)
        self.assert_filing_alert(calls, filing.TITLE_MISMATCH)


class ScreenerAndCmpAlerts(unittest.TestCase):
    def daily(self, tmp, key, asof):
        with open(os.path.join(tmp, screener.FILEMAP[key]), "w") as f:
            json.dump({"asOf": asof}, f)

    def log(self, tmp, text):
        path = os.path.join(tmp, "screener.log")
        with open(path, "w") as f:
            f.write(text)
        return path

    def test_screener_real_miss_repeat_covered_and_fail_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.daily(tmp, "TSLA", "2026-11-25")
            log = self.log(tmp, "FAILED TSLA: null close on 2026-11-27\n")
            code, msg = screener.decide("TSLA", "", log, tmp)
            self.assertEqual(code, 1)
            self.assertIn("::error::screener-daily failed for: TSLA", msg)
            self.daily(tmp, "TSLA", "2026-11-27")
            code, msg = screener.decide("TSLA", "", log, tmp)
            self.assertEqual(code, 0)
            self.assertIn("already hold session", msg)
            self.daily(tmp, "TSLA", "2026-11-25")
            sig = screener.signature(["TSLA"], [], dt.date(2026, 11, 27))
            code, msg = screener.decide(
                "TSLA", "", log, tmp, repo="o/r", run_id=2, token="x",
                _gh_api=lambda *a: None)
            self.assertEqual(code, 1)
            with mock.patch.object(screener, "prev_alert_signature",
                                   return_value=sig):
                code, msg = screener.decide(
                    "TSLA", "", log, tmp, repo="o/r", run_id=2, token="x",
                    _gh_api=lambda *a: None)
            self.assertEqual(code, 0)
            self.assertIn("repeat of previous alert", msg)
            fetch_log = self.log(tmp, "FAILED TSLA: Yahoo fetch failed\n")
            now = dt.datetime(2026, 11, 27, 21, 9,
                              tzinfo=dt.timezone(dt.timedelta(hours=-5)))
            code, msg = screener.decide("TSLA", "", fetch_log, tmp, now=now)
            self.assertEqual(code, 1)
            self.assertIn("session: 2026-11-27", msg)

    def cmp_api(self, issues=None, fail=False):
        calls = []

        def api(method, path, token, data=None):
            calls.append((method, path, data))
            if fail:
                raise RuntimeError("api down")
            if method == "GET":
                return issues or []
            return {"number": 44}

        return calls, api

    def decide_cmp(self, tmp, api, previous=False, status="failed",
                   now=None, connected=True):
        with open(os.path.join(tmp, "cmp-daily.json"), "w") as f:
            json.dump({"asOf": "2026-11-25"}, f)
        now = now or dt.datetime(2026, 11, 27, 22, 0,
                                 tzinfo=dt.timezone.utc)
        with mock.patch.object(screener, "cmp_previous_failed",
                               return_value=previous):
            return screener.decide_cmp(
                status, tmp, repo="o/r" if connected else None,
                run_id=10 if connected else None,
                token="x" if connected else None, _api=api, now=now)

    def test_cmp_first_then_repeated_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            calls, api = self.cmp_api()
            code, msg = self.decide_cmp(tmp, api, previous=False)
            self.assertEqual(code, 0)
            self.assertIn("first failure", msg)
            self.assertFalse(any(c[0] == "POST" for c in calls))
            calls, api = self.cmp_api()
            code, msg = self.decide_cmp(tmp, api, previous=True)
            self.assertEqual(code, 1)
            self.assertIn("::error::cmp-daily repeated failure", msg)
            posts = [c for c in calls if c[0] == "POST"]
            self.assertEqual(posts[0][2]["title"], "cmp-daily is stale")

    def test_cmp_open_incident_reminder_window(self):
        now = dt.datetime(2026, 11, 27, 22, 0, tzinfo=dt.timezone.utc)
        for age_hours, want_code, want_methods in (
                (1, 0, ["GET"]), (25, 1, ["GET", "POST", "PATCH"])):
            with tempfile.TemporaryDirectory() as tmp:
                stamp = (now - dt.timedelta(hours=age_hours)).isoformat()
                issue = {"number": 7,
                         "title": "cmp-daily is stale",
                         "body": "<!-- cmp-daily-alerted: %s -->" % stamp}
                calls, api = self.cmp_api([issue])
                code, msg = self.decide_cmp(tmp, api, now=now)
                self.assertEqual(code, want_code)
                self.assertEqual([c[0] for c in calls], want_methods)

    def test_cmp_weekend_api_failure_not_connected_and_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "cmp-daily.json"), "w") as f:
                json.dump({"asOf": "2026-11-25"}, f)
            code, msg = screener.decide_cmp_weekend(
                tmp, now=dt.datetime(2026, 11, 28, 17, 0,
                                     tzinfo=dt.timezone.utc))
            self.assertEqual(code, 1)
            self.assertIn("stale over the weekend", msg)
            calls, api = self.cmp_api(fail=True)
            with contextlib.redirect_stdout(io.StringIO()):
                code, msg = self.decide_cmp(tmp, api, previous=True)
            self.assertEqual(code, 1)
            self.assertIn("repeated failure", msg)
            code, msg = self.decide_cmp(tmp, api, connected=False)
            self.assertEqual(code, 1)
            issue = {"number": 8, "title": "cmp-daily is stale", "body": ""}
            calls, api = self.cmp_api([issue])
            code, msg = self.decide_cmp(tmp, api, status="ok")
            self.assertEqual(code, 0)
            self.assertIn("recovered", msg)
            self.assertEqual([c[0] for c in calls], ["GET", "PATCH", "POST"])


class FreshnessSmokeStallDeskAlerts(unittest.TestCase):
    def freshness_args(self, tmp, state):
        state_path = os.path.join(tmp, "state.json")
        with open(state_path, "w") as f:
            json.dump(state, f)
        return argparse.Namespace(
            execute=True, now="2026-12-22T23:00:00Z", data_dir=tmp,
            health=None, state=state_path, repo="o/r", json_out=None)

    def run_freshness(self, state, token="x", dispatch=None,
                      workflow="prices.yml"):
        tmp = tempfile.mkdtemp(prefix="alert-fresh-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        finding = [{"dataset": "screener-pack.json", "stale": True,
                    "detail": "old", "workflow": workflow}]
        with mock.patch.object(fw, "check_datasets", return_value=finding):
            return fw.run(self.freshness_args(tmp, state), token=token,
                          dispatch_fn=dispatch or (lambda *a: None),
                          active_fn=lambda *a: False)

    def test_freshness_capped_dispatch_failure_and_no_token_alert(self):
        capped = {"kill_switch": False, "dispatches": {"prices.yml": [
            "2026-12-22T14:00:00Z", "2026-12-22T20:00:00Z"]}}
        rep = self.run_freshness(capped)
        self.assertTrue(any("exhausted" in x for x in rep["failures"]))

        def boom(*args):
            raise RuntimeError("HTTP 403")

        rep = self.run_freshness({"kill_switch": False, "dispatches": {}},
                                 dispatch=boom)
        self.assertTrue(any("re-dispatch failed" in x
                            for x in rep["failures"]))
        rep = self.run_freshness({"kill_switch": False, "dispatches": {}},
                                 token=None)
        self.assertTrue(any("no GH_TOKEN" in x for x in rep["failures"]))

    def test_freshness_cooldown_kill_and_waiting_do_not_alert(self):
        cooldown = {"kill_switch": False, "dispatches": {"prices.yml": [
            "2026-12-22T22:50:00Z"]}}
        rep = self.run_freshness(cooldown)
        self.assertEqual(rep["failures"], [])
        self.assertTrue(any("cooldown" in x for x in rep["actions"]))
        rep = self.run_freshness({"kill_switch": True, "dispatches": {}})
        self.assertEqual(rep["failures"], [])
        self.assertTrue(any("kill_switch" in x for x in rep["actions"]))
        rep = self.run_freshness({"kill_switch": False, "dispatches": {}},
                                 workflow="desk-intraday.yml")
        self.assertEqual(rep["failures"], [])
        self.assertTrue(any("waiting for final window" in x
                            for x in rep["actions"]))

    def test_smoke_missing_marker_http_fetch_small_and_title(self):
        page = {"path": "/", "markers": ["REQUIRED_MARKER"]}
        cases = [
            ((200, "https://example.test/", "<title>Paperstreet BTC</title>" + "x" * 600),
             "marker missing"),
            ((503, "https://example.test/", "<title>Paperstreet BTC</title>REQUIRED_MARKER" + "x" * 600),
             "HTTP 503"),
            ((200, "https://example.test/", "<title>Paperstreet BTC</title>REQUIRED_MARKER"),
             "suspiciously small"),
            ((200, "https://example.test/", "<title>Other</title>REQUIRED_MARKER" + "x" * 600),
             "does not mention Paperstreet"),
        ]
        for fetched, needle in cases:
            with mock.patch.object(live_smoke, "fetch", return_value=fetched):
                result = live_smoke.check_http("https://example.test", page, 1)
            self.assertTrue(any(needle in p for p in result["problems"]),
                            result)
        with mock.patch.object(live_smoke, "fetch",
                               side_effect=OSError("dns down")):
            result = live_smoke.check_http("https://example.test", page, 1)
        self.assertIn("fetch failed", result["problems"][0])
        report = {"ok": False, "base_url": "https://example.test",
                  "checked_at": "2026-12-28T00:00:00Z", "pages": [result],
                  "warnings": []}
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            live_smoke.emit(report, "text", True)
        text = out.getvalue()
        self.assertIn("SMOKE FAIL", text)
        self.assertIn("::error title=PaperStreet smoke /::", text)
        self.assertIn("alert Sunil", text)
        self.assertIn("Do NOT auto-revert", text)

    def test_smoke_browser_always_unavailable_is_setup_error(self):
        with mock.patch.object(live_smoke, "discover_pages",
                               return_value=([], [])), \
                mock.patch.object(live_smoke, "browser_available",
                                  return_value=False):
            report, error, _ = live_smoke.run_once(
                "https://example.test", 1, "always", 0, [], False, [])
        self.assertIsNone(report)
        self.assertIn("playwright not importable", error)

    def test_stall_alert_all_types_and_health_update(self):
        now = dt.datetime(2026, 12, 22, 15, 0, tzinfo=dt.timezone.utc)
        history = {"btc_provisional": ["2026-12-18", "2026-12-21"],
                   "tiingo_final": {"2026-12-21": 1}}
        prices = {"updated": "2026-12-22T12:00:00Z"}
        alerts = stall_alert.detect(history, prices, now)
        self.assertEqual([a["type"] for a in alerts],
                         ["recap_stalled", "recap_tiingo_final",
                          "prices_stale"])
        health = stall_alert.update_health({"status": "ok"}, alerts, now)
        self.assertEqual(health["alerts"], alerts)
        self.assertEqual(health["status"], "ok")

    def test_desk_watchdog_stuck_warning_cancel_dry_and_no_token(self):
        created = (dt.datetime.now(dt.timezone.utc)
                   - dt.timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        runs = [{"id": 5, "name": "desk-intraday", "status": "in_progress",
                 "created_at": created},
                {"id": 6, "name": "prices", "status": "queued",
                 "created_at": created}]
        cancelled = []
        env = {"GH_TOKEN": "x"}
        with mock.patch.dict(os.environ, env, clear=False), \
                mock.patch.object(desk_watchdog, "list_runs",
                                  return_value=runs), \
                mock.patch.object(desk_watchdog, "cancel_run",
                                  side_effect=lambda r, i, t:
                                  cancelled.append(i) or (True, "HTTP 202")):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = desk_watchdog.main([])
        self.assertEqual(rc, 0)
        self.assertEqual(cancelled, [5, 6])
        self.assertIn("::warning::watchdog: STUCK", out.getvalue())
        cancelled.clear()
        with mock.patch.dict(os.environ, env, clear=False), \
                mock.patch.object(desk_watchdog, "list_runs",
                                  return_value=runs), \
                mock.patch.object(desk_watchdog, "cancel_run",
                                  side_effect=lambda *a:
                                  cancelled.append(a) or (True, "")):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                desk_watchdog.main(["--dry-run"])
        self.assertEqual(cancelled, [])
        self.assertIn("would cancel", out.getvalue())
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(desk_watchdog, "list_runs",
                                  return_value=runs):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                desk_watchdog.main([])
        self.assertIn("no token", out.getvalue())


class WorkflowAlertWiring(unittest.TestCase):
    def text(self, rel):
        return pathlib.Path(ROOT, rel).read_text()

    def test_workflow_alert_steps_are_wired(self):
        checks = [
            (".github/workflows/post-merge-smoke.yml",
             ["if: failure()", "gh issue create", "SMOKE FAIL after"]),
            (".github/workflows/strc-filing-check.yml",
             ["if: failure()", "STRC filing check:", "strc-verifier",
              "Schadhaxx"]),
            (".github/workflows/weekend-btc-refresh.yml",
             ["if: failure()", "weekend-btc-refresh failed", "gh api"]),
            (".github/workflows/freshness-watchdog.yml",
             ["steps.check.outputs.code == '1'",
              "::error::freshness watchdog"]),
            (".github/workflows/cmp-intraday.yml",
             ["::error::cmp-intraday.json was not published", "exit 1"]),
            (".github/workflows/desk-intraday.yml",
             ["::error::desk-live.json was not published", "exit 1"]),
            (".github/workflows/ta-lines.yml",
             ["::error::ta-lines.json was computed but NOT published",
              "exit 1"]),
            (".github/workflows/prices.yml",
             ["btc-daily is paused", "screener_alert.py",
              "cmp-daily repeated failure", "::error::strc auto-add failed"]),
        ]
        for rel, needles in checks:
            text = self.text(rel)
            for needle in needles:
                self.assertIn(needle, text, rel + " missing " + needle)

    def test_freshness_state_path_is_consistent(self):
        # Pepper cannot push .github/workflows/*, so the data-branch
        # state workflow lives in proposals/jan-workflows-dec28/ until
        # Chief applies it. Either workflow version is acceptable, but
        # tool default, workflow, and patch must agree on the state
        # path in whichever combination is actually in the tree.
        tool = self.text("tools/freshness_watchdog.py")
        wf = self.text(".github/workflows/freshness-watchdog.yml")
        patch = self.text(
            "proposals/jan-workflows-dec28/ps-jan-workflows.patch")
        # The patch is the destination: explicit data-branch state.
        self.assertIn("--state data-branch/freshness-watchdog-state.json",
                      patch)
        self.assertIn("HEAD:data", patch)
        # Tool default matches the workflow on main, so merging before
        # the patch is applied cannot strand state at the repo root.
        self.assertIn(
            "default='assets/data/freshness-watchdog-state.json'", tool)
        if "data-branch/freshness-watchdog-state.json" in wf:
            # Patched workflow: explicit --state, data-branch commit.
            self.assertIn(
                "--state data-branch/freshness-watchdog-state.json", wf)
            self.assertIn("HEAD:data", wf)
        else:
            # Workflow on main: no --state, so the tool default above
            # is the path its scope guard commits to main.
            self.assertIn("assets/data/freshness-watchdog-state.json", wf)
            self.assertIn("HEAD:main", wf)
            self.assertTrue(pathlib.Path(
                ROOT, "assets/data/freshness-watchdog-state.json"
            ).exists(), "seed state file missing for main workflow")


if __name__ == "__main__":
    unittest.main()
