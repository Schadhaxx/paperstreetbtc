# Post-merge smoke check + prepared revert (19 Dec 2026, NOT live)

Purpose: after a merge deploys, prove the public site still loads —
and if it does not, alert a human with evidence and a prepared (not
executed) revert path. **Nothing here auto-rolls-back, auto-merges, or
deploys.** A smoke failure means "tell Sunil"; any revert needs
Sunil's explicit approval, and merging a revert PR needs his own yes
again, outside the push freezes (weekday 9:30 AM–4 PM ET and
8:00–9:30 PM ET) unless he waives them.

## What is in this proposal

| File | What |
|---|---|
| `tools/live_smoke.py` | Read-only smoke check (below) |
| `tools/prepare_revert.py` | Prepares a revert plan + gated script; never executes |
| `tests/test_live_smoke.py` | Offline tests (localhost fixture server) |
| this README | Runbook + the exact workflow file to add by hand |

## Smoke check

```bash
python3 tools/live_smoke.py --browser always --retries 2   # post-merge
python3 tools/live_smoke.py --browser never                # HTTP layer only
python3 tools/live_smoke.py --format json --json-out smoke.json
```

Pages (public only, from sitemap/nav): `/`, `/compare/`, `/clock/`,
`/screener.html` (The Desk), `/recap/`, plus the latest recap month
discovered from `sitemap.xml`. The hidden video page is on a hard
deny list (any path containing `video`, plus `/me/`, `/custom/`,
`/handback/`, `/proposals/`) and is never fetched. Every request
carries `?ps-self=1`, so smoke traffic stays out of Cloudflare Web
Analytics.

Per page it checks: HTTP 200, no off-host redirect, `<title>`
mentions Paperstreet, key server-rendered markers present; and with
a browser (Playwright/Chromium): rendered title/body, no uncaught
page errors, no console errors (narrow allowlist: analytics beacon,
favicon probe), no same-origin response ≥ 400. Third-party request
failures are warnings only.

Alert-ready output: first line `SMOKE OK|FAIL base=… pages=… failed=…`,
one `PASS|FAIL` line per page with status/ms/problems, full JSON via
`--format json` / `--json-out`, GitHub `::error::` annotations and a
step-summary append in Actions. Exit 0 pass / 1 smoke failure /
2 usage-or-setup error. `--wait-seconds` + `--retries` absorb Pages
propagation delay so a slow deploy is not a false alarm.

## Prepared revert (Sunil-gated)

```bash
python3 tools/prepare_revert.py --pr <N> --merge-sha <full-40-char-sha> \
    --reason "smoke FAIL: <page/problem>" --smoke-report smoke.json \
    --write-script /tmp/revert-pr<N>.sh
```

This only prints a plan and optionally writes a script **outside**
the repo. There is no `--execute` (passing one is refused). The
script itself refuses unless `SUNIL_APPROVED_REVERT=YES` is set after
Sunil approves **and** the operator types the PR number; it verifies
the SHA is a 2-parent merge commit, shows `git show --stat` (stop and
ask Sunil/Dwight if `assets/data`/recap data is in the merge — a
plain revert rewinds data too), creates `revert/pr-<N>-<sha7>` from
`origin/main`, `git revert -m 1`, pushes that branch, opens a PR
whose body says DO NOT MERGE without Sunil's approval, and stops.
It contains no merge command and no force-push. After Sunil approves
the revert merge and it deploys, re-run the smoke check and report.

## Workflow file — add by hand (permission limit)

The GitHub App cannot push workflow files (403, as noted in the
existing workflows), so this branch deliberately does **not** contain
`.github/workflows/post-merge-smoke.yml`. Sunil (web edit) or Dwight
adds exactly this file, after this proposal is approved and merged —
the job is useless before `tools/live_smoke.py` is on main, and
merging this proposal without the workflow is safe (manual smoke
still works):

```yaml
name: post-merge-smoke
# Post-merge live page smoke check: after a human merge to main
# deploys to Pages, verify the public pages load (status, markers,
# console/page errors) with ?ps-self=1 so analytics stay clean.
# Alert only: a failure fails this run and opens an issue. It never
# reverts, merges, or deploys -- a revert needs Sunil's approval
# (tools/prepare_revert.py). Data-only commits are ignored; pushes
# made with GITHUB_TOKEN do not trigger workflows anyway.
on:
  push:
    branches: [main]
    paths-ignore:
      - 'assets/data/**'
      - 'tests/**'
      - 'proposals/**'
  workflow_dispatch:
permissions: {}
concurrency:
  group: post-merge-smoke
  cancel-in-progress: false
jobs:
  smoke:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    permissions:
      contents: read
      issues: write
    steps:
      - uses: actions/checkout@v4
        with:
          persist-credentials: false
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
      - name: Install Playwright + Chromium
        run: |
          python3 -m pip install playwright
          python3 -m playwright install --with-deps chromium
      - name: Live smoke (wait for Pages, retry propagation)
        run: |
          set -o pipefail
          python3 tools/live_smoke.py --browser always \
            --wait-seconds 45 --retries 2 --retry-delay 30 \
            --json-out smoke.json --annotations | tee smoke.txt
      - name: Upload smoke report
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: smoke-report
          path: |
            smoke.json
            smoke.txt
          if-no-files-found: ignore
      - name: Open alert issue on failure (no auto-revert)
        if: failure()
        env:
          GH_TOKEN: ${{ github.token }}
        run: |
          gh issue create --repo "${{ github.repository }}" \
            --title "SMOKE FAIL after ${{ github.sha }}" \
            --body-file smoke.txt
```

Notes: `issues: write` is only for the alert issue; checkout stores
no credentials and the job cannot push. If issue alerts are unwanted,
drop the last step and `issues: write` — the failed run itself (plus
`::error::` annotations and the step summary) is still the alert.

## run_all wiring — add by hand (mode limit)

Snapshot pushes drop file modes (PR #89 dropped `tests/run_all.sh`
100755 → 100644; Dwight restored it in PR #90), so this branch does
not edit `tests/run_all.sh`. Whoever applies this line must preserve
the executable bit (`git update-index --chmod=+x tests/run_all.sh`):

```bash
run live_smoke python3 tests/test_live_smoke.py                            # Post-merge smoke + prepared revert: ps-self, deny list, markers/console, Sunil gate, no merge command
```

Place it next to the `home_tiny_btc` line. Until then run the test
directly: `python3 tests/test_live_smoke.py`.

## Manual post-merge runbook (until the workflow exists)

1. Merge approved by Sunil → wait ~1–2 min for Pages.
2. `python3 tools/live_smoke.py --browser always --retries 2 --json-out smoke.json`
3. `SMOKE OK` → report one line to Sunil/Dwight. Done.
4. `SMOKE FAIL` → alert Sunil immediately with the full output;
   prepare (do not run) the revert with `tools/prepare_revert.py`
   using the bad PR's merge SHA; wait for Sunil's decision.
