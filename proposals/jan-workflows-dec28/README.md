# January stack workflow patch (28 Dec 2026, for Chief/Dwight to apply)

Pepper's GitHub App cannot push `.github/workflows/*` (403), so the
workflow half of the January stack (PRs #147/#148/#149) is not in any
of those PRs. It is in `ps-jan-workflows.patch` in this directory,
verbatim, so it can be reviewed and applied by someone whose token
can push workflows. Nothing here is live until that happens and Sunil
gives the merge go.

## Apply

From a checkout whose `.github/workflows/` matches `main` (verified:
`git apply --check` passes on `main`, and the applied result is
byte-identical to the workflow files in Pepper's local stack):

```sh
git apply proposals/jan-workflows-dec28/ps-jan-workflows.patch
git update-index --chmod=+x tools/book_stats_reconcile.py tools/playwright_smoke_gate.py
```

The second line is the exec-bit fix for the two new tools in #149.
Pepper's snapshot push carries file contents only, no file modes, so
the `chmod +x` done locally cannot reach GitHub through it; the tools
are invoked as `python3 tools/...` everywhere, so nothing breaks
meanwhile, but the bit should land with the workflow patch.

## What the patch changes (6 workflow files)

- `freshness-watchdog.yml` — state moves to the data branch:
  `--state data-branch/freshness-watchdog-state.json`, seeded from
  `assets/data/freshness-watchdog-state.json` if the data branch has
  none yet, committed to `HEAD:data` only, main checkout scope-guarded.
  Until this is applied, `tools/freshness_watchdog.py` defaults to
  `assets/data/freshness-watchdog-state.json`, matching the workflow
  on `main`, and that seed file stays in the tree — so #149 is safe
  to merge in either order. After the first data-branch state commit,
  the `assets/data` seed can be deleted in a follow-up.
- `nightly-book-stats.yml` (new) — nightly `tools/book_stats_reconcile.py`
  against data-branch `history.json`/`stats.json`.
- `playwright-smoke-gate.yml` (new) — PR/push gate running
  `tools/playwright_smoke_gate.py`.
- `post-merge-smoke.yml` — pinned actions, Playwright 1.66.1 +
  Chromium cache, `smoke.txt` fallback for the failure issue.
- `prices.yml` — Saturday cron widened to `0-2` UTC; final-close lag
  check reads `main` via `git fetch`/`git show` instead of raw URLs.
- `ta-lines-refresh.yml` — push trigger limited to `main`; freeze
  guard (`tools/weekend_freeze_guard.py`) gates regenerate/validate/push.

## Order of operations

1. Apply the patch + exec-bit line on the stack (or on `main` after
   the stack merges — it applies to `main`'s workflows as-is).
2. First `freshness-watchdog` run seeds data-branch state from
   `assets/data/freshness-watchdog-state.json`.
3. Follow-up: delete the `assets/data` seed once data-branch state
   exists.
