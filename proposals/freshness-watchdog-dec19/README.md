# Freshness watchdog (19 Dec 2026; fixes + workflow applied by Dwight 20 Dec 2026, Sunil go)

Final Wednesday job, pulled forward by Sunil 19 Dec ("one at a time":
STRC live shadow, Desk lazy-load live, this last). **Live on `main`:
merged as PR #102 on 20 Dec 2026 (merge `a2b5b9b74`, fix commit
`ce929cc46`) after Dwight's pre-review and Sunil's go.**

## The gap

Every publish pipeline fails loudly inside its own run. A workflow that
never fires (dropped cron, stuck queue, disabled schedule) produces no
run and no alert — the site just quietly ages. This is the outside
check: read the published datasets + data-branch `health.json`, apply
one stale rule per dataset, re-dispatch the owning workflow (capped),
and **alert only if the self-heal fails** (Sunil's rule, 19 Dec).

## What is in this proposal

| File | What |
|---|---|
| `tools/freshness_watchdog.py` | Checker + capped re-dispatch (dry-run default) |
| `tests/test_freshness_watchdog.py` | 44 offline checks, injected dispatch |
| `assets/data/freshness-watchdog-state.json` | Dispatch history + kill switch (only file the tool writes; pretty-printed, rewritten only on change) |
| `tests/run_all.sh` | One new suite line (`freshness_watchdog`) |
| this README | Rules, runbook, exact workflow file to hand-apply |

## Stale rules (holiday-tolerant by design)

- **health.json** (data branch): weekday 03:55–21:30 ET (prices gate),
  `last_run` >75 min old → `prices.yml`. Outside the window old is
  normal. Validation `hold` status and severity-error `alerts` are
  surfaced as warnings, never dispatched (a re-run does not fix a hold;
  it is already visible by design).
- **Session datasets** (`screener-pack`, `cmp-daily`, `ind-daily-*`,
  min `asOf` of `stock-weekly-*`): stale when `asOf` is more than one
  session behind expected (weekday ≥17:30 ET expects today, earlier the
  previous weekday, weekend Friday). One-session grace absorbs market
  holidays without a holiday calendar — a stall is caught next day
  instead of false-alarming on Thanksgiving. Owners: `prices.yml`
  (recap) / `desk-intraday.yml` (stock-weekly).
- **BTC datasets** (`btc-meta` end, `ta-ma200`/`ta-floor`
  dataThrough): stale when older than UTC today−2. Owners:
  `weekend-btc-refresh.yml` Sat/Sun ET else `prices.yml`;
  `ta-lines-refresh.yml` for the TA pair.
- **opens.json**: `updated` older than 4 days → `prices.yml`.
- Missing/unparseable dataset = stale. Missing health.json counts only
  inside the fetch window.

## Self-heal caps + alert policy

- `desk-intraday.yml` is only re-dispatched inside its final window
  (`desk_intraday.final_run`: 4:15–4:45 PM ET, 1:15–1:30 PM ET on
  early-close days), the only time it commits `stock-weekly-*.json`.
  Outside it, stale stock-weekly is reported as
  `desk-intraday.yml: waiting for final window (...)`: no dispatch, no
  cap/cooldown use, no alert. The `'22 17,18 * * 1-5'` tick puts a
  watchdog run inside the early-close final window (1:22 PM ET).
- Allowlisted workflows only: `prices.yml` (inputs `force=true`, so its
  market-hours gate does not eat the heal; its final-close check still
  decides the recap), `desk-intraday.yml`, `weekend-btc-refresh.yml`,
  `ta-lines-refresh.yml`. One dispatch decision per workflow per run.
- Cap **2 dispatches/workflow/ET day**, **45-min cooldown**, skip when a
  run of that workflow is already queued/in progress. Exception:
  `desk-intraday.yml` heals at most once per final window, so its cap is
  **2 dispatches over the last 3 ET weekdays** — still stale on a third
  trading day after two final-window heals = alert. Malformed state
  entries are ignored, never fatal. History in the
  state file, pruned to 7 days. `"kill_switch": true` = report only.
- Exit 0: fresh, or stale but dispatched / in flight / cooling down /
  kill-switched (`::warning::` only). Exit 1 (`::error::`, red run =
  the alert): stale AND dispatch failed, no token, or cap exhausted.
  Exit 2: setup error.

## Workflow file — hand-apply (permission limit)

The GitHub App cannot push workflow files, so the original proposal
branch deliberately did **not** contain
`.github/workflows/freshness-watchdog.yml`. Dwight hand-applied it on
this branch (20 Dec 2026) with the deploy-key checkout and the
early-close tick below, so it goes live with the merge of PR #102.
Also confirm `tests/run_all.sh` is mode `100755` after the snapshot
push (it drops to `100644`; same fix as PRs #92/#101).

```yaml
name: freshness-watchdog
# Outside freshness check: stale dataset -> capped re-dispatch of the
# owning workflow -> red run ONLY if the self-heal fails/exhausts.
# Tool + rules: tools/freshness_watchdog.py,
# proposals/freshness-watchdog-dec19/README.md.
on:
  schedule:
    - cron: '7,37 13-22 * * 1-5'  # weekday market/evening ET (EST+EDT)
    - cron: '22 17,18 * * 1-5'    # 1:22 PM ET early-close desk final window (1:15-1:30 PM ET), as desk-intraday.yml
    - cron: '7 14 * * 0,6'        # weekend late morning ET
    - cron: '7 4 * * *'           # nightly catch (after ta-lines-refresh 02:45 UTC)
  workflow_dispatch:
permissions:
  actions: write   # re-dispatch owning workflows (the self-heal)
  contents: read   # state push uses the DATA_DEPLOY_KEY checkout, not GITHUB_TOKEN
concurrency:
  group: freshness-watchdog
  cancel-in-progress: false
jobs:
  freshness:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683  # v4.2.2, pinned
        with:
          ref: main
          fetch-depth: 1
          ssh-key: ${{ secrets.DATA_DEPLOY_KEY }}   # push state to protected main (as prices.yml)
          persist-credentials: true
      - name: Checkout data branch (health.json only)
        uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683  # v4.2.2, pinned
        with:
          ref: data
          path: data-branch
          fetch-depth: 1
      - name: Freshness check + capped self-heal
        id: check
        env:
          GH_TOKEN: ${{ github.token }}
        run: |
          set +e
          python3 tools/freshness_watchdog.py --execute \
            --health data-branch/health.json
          echo "code=$?" >> "$GITHUB_OUTPUT"
      - name: Commit state file only (scope guard, always)
        if: always()
        run: |
          rm -rf data-branch
          changed=$(git status --porcelain | awk '{print $2}')
          for f in $changed; do
            if [ "$f" != "assets/data/freshness-watchdog-state.json" ]; then
              echo "::error::scope guard: unexpected change $f"; exit 1
            fi
          done
          if [ -z "$changed" ]; then echo "state unchanged"; exit 0; fi
          git config user.name "freshness-watchdog"
          git config user.email "actions@github.com"
          git add assets/data/freshness-watchdog-state.json
          git commit -m "freshness-watchdog: dispatch state"
          for i in 1 2 3; do
            git pull --rebase origin main && git push origin HEAD:main && exit 0
            sleep 5
          done
          echo "::error::state push failed after retries"; exit 1
      - name: Alert only if self-heal failed
        if: always() && steps.check.outputs.code == '1'
        run: |
          echo "::error::freshness watchdog: stale dataset, self-heal failed/exhausted (see check step)"
          exit 1
```

Note the check step never fails the job itself: state is committed
first (so the cap survives an alert), then the final step turns the
run red only on exit code 1. A setup error (exit 2) also stays green —
Dwight: consider alerting on 2 as well; left green so a typo in this
hand-applied file cannot spam red runs before it is proven.

## Rollout / rollback

1. Done: Dwight pre-review, Sunil go, merged live (PR #102, 20 Dec).
2. Done: workflow hand-applied with the deploy-key checkout and
   `run_all.sh` restored to 100755.
3. First scheduled runs are the proof: expect `FRESHNESS OK` green.
   No manual `workflow_dispatch` is needed.
4. Rollback: set `"kill_switch": true` in the state file (report
   only, instant), or delete/disable the workflow. The tool itself is
   inert without the workflow. No site files, pins, or data values are
   touched by any of this.

## Known limits (for Dwight)

- One-session grace means a same-day recap miss is caught the next
  day, not that evening. Tightening needs a market-holiday calendar.
- `strc-filing-check` is not watched (own daily alerting; shadow state
  has no heartbeat timestamp to check honestly).
- Dispatching `prices.yml` with `force=true` outside market hours runs
  its fetch; the final-close check still gates the recap, so a heal
  cannot publish a partial session — but please confirm that reading.
- State commits to main will trigger post-merge-smoke on each dispatch
  day (max ~4/day, only when a heal actually fires).
