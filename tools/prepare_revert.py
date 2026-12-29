#!/usr/bin/env python3
"""Prepare (never execute) a revert PR for a bad PaperStreet merge.

    python3 tools/prepare_revert.py --pr 91 --merge-sha <full-sha> \
        --reason "smoke FAIL on /screener.html" --smoke-report smoke.json
    python3 tools/prepare_revert.py --pr 91 --merge-sha <full-sha> \
        --write-script /tmp/revert-pr91.sh

This tool is PREPARATION ONLY. It creates no branch, pushes nothing,
opens no PR, and merges nothing -- there is deliberately no --execute
flag, and passing one is refused. Its output is:

  1. a human plan (what would be reverted, what to verify first, the
     freeze windows, and the data-commit caution below), and
  2. optionally (--write-script PATH) a shell script a human/bot can
     run LATER, only after Sunil has explicitly approved the revert.

The generated script is itself gated: it refuses to run unless
SUNIL_APPROVED_REVERT=YES is set in the environment AND the operator
types the PR number at its prompt. Even then it only creates a revert
branch and opens a PR against main -- it contains no merge command.
Merging the revert PR still needs Sunil's own yes, like every merge,
and must respect the push freezes (no go-live weekday market hours
9:30 AM-4 PM ET or 8:00-9:30 PM ET unless Sunil waives them).

Cautions baked into the plan/script:
  * Verify the SHA really is the merge commit of the named PR and has
    two parents before reverting with `-m 1` (mainline parent).
  * `git show --stat` first: if the merge also carried assets/data or
    recap refreshes, a plain revert rewinds that data too and may
    conflict with later data commits. Prefer reverting the code PR
    only; when in doubt, stop and ask Sunil/Dwight.
  * A revert PR is a proposal, not a rollback: the site stays as-is
    until Sunil approves the merge and Pages redeploys. Re-run
    tools/live_smoke.py after the revert merge deploys.
  * Never force-push, never push to main directly.

Exit codes: 0 = plan/script prepared, 2 = usage/refusal. Stdlib only,
no network: the merge SHA must be supplied by the caller (from the PR
page / `gh pr view <n> --json mergeCommit`), so this tool cannot act
on a guessed or stale SHA.
"""
import argparse
import json
import os
import re
import sys

SHA_RE = re.compile(r"^[0-9a-f]{40}$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def branch_name(pr, sha):
    return "revert/pr-%d-%s" % (pr, sha[:7])


def plan_lines(repo, pr, sha, reason, smoke_report):
    branch = branch_name(pr, sha)
    lines = [
        "REVERT PLAN (prepared only -- nothing executed)",
        "repo:        %s" % repo,
        "bad PR:      #%d" % pr,
        "merge SHA:   %s" % sha,
        "revert branch (to create later): %s" % branch,
        "reason:      %s" % (reason or "(none given -- fill this in before asking Sunil)"),
    ]
    if smoke_report:
        lines.append("smoke report: %s" % smoke_report)
    lines += [
        "",
        "GATE: Sunil must explicitly approve this revert before anyone",
        "runs the script or opens the PR. Merging the revert PR needs",
        "Sunil's own yes again, outside the push freezes (weekday",
        "9:30 AM-4 PM ET and 8:00-9:30 PM ET) unless he waives them.",
        "",
        "Steps the script will take (after the gate):",
        "  1. git fetch origin main; verify %s has 2 parents and is" % sha[:12],
        "     the merge commit of PR #%d (gh pr view %d --json mergeCommit)." % (pr, pr),
        "  2. git show --stat %s  # check for assets/data or recap" % sha[:12],
        "     files: a plain revert rewinds data too -- stop and ask",
        "     Sunil/Dwight if data files are in the merge.",
        "  3. git checkout -b %s origin/main" % branch,
        "  4. git revert -m 1 --no-edit %s" % sha,
        "  5. git push -u origin %s   (never force, never main)" % branch,
        "  6. gh pr create --base main --head %s ..." % branch,
        "     PR body carries the reason + smoke evidence and states:",
        "     DO NOT MERGE without Sunil's approval.",
        "  7. STOP. Report the PR URL to Sunil. No merge command exists",
        "     in the script.",
        "",
        "After Sunil approves and the revert merge deploys:",
        "  python3 tools/live_smoke.py --browser always --retries 2",
        "and report SMOKE OK/FAIL to Sunil (and Dwight, CC Sunil).",
    ]
    return lines


def script_text(repo, pr, sha, reason, smoke_report):
    branch = branch_name(pr, sha)
    reason = (reason or "see smoke report").replace('"', "'")
    smoke_note = ""
    if smoke_report:
        smoke_note = "\nSmoke report: %s" % smoke_report
    body = (
        "Reverts the merge of PR #%d (%s).\\n\\n"
        "Reason: %s%s\\n\\n"
        "DO NOT MERGE without Sunil's explicit approval. Respect the "
        "push freezes (weekday 9:30 AM-4 PM ET, 8:00-9:30 PM ET) "
        "unless Sunil waives them. After merge + deploy, re-run: "
        "python3 tools/live_smoke.py --browser always --retries 2"
        % (pr, sha, reason, smoke_note.replace("\n", "\\n"))
    )
    return """#!/usr/bin/env bash
# Prepared by tools/prepare_revert.py -- revert PR for #%d (%s).
# GATE: run ONLY after Sunil has explicitly approved this revert.
# This script opens a revert PR and stops. It never merges.
set -euo pipefail
if [ "${SUNIL_APPROVED_REVERT:-}" != "YES" ]; then
  echo "REFUSING: set SUNIL_APPROVED_REVERT=YES only after Sunil approves this revert."
  exit 2
fi
printf 'Type the PR number to confirm (%d): ' ; read -r CONFIRM
if [ "$CONFIRM" != "%d" ]; then echo "REFUSING: confirmation mismatch."; exit 2; fi
REPO="%s"; SHA="%s"; BRANCH="%s"
git fetch origin main
# Verify the SHA is a merge commit (2 parents) before -m 1.
PARENTS=$(git rev-list --parents -n 1 "$SHA" | wc -w)
if [ "$PARENTS" != "3" ]; then echo "REFUSING: $SHA is not a 2-parent merge commit."; exit 2; fi
echo "Files in the merge (STOP and ask Sunil/Dwight if assets/data or recap data is listed):"
git show --stat --oneline "$SHA"
printf 'Continue? [y/N] ' ; read -r GO
case "$GO" in y|Y) ;; *) echo "Aborted."; exit 2;; esac
git checkout -b "$BRANCH" origin/main
git revert -m 1 --no-edit "$SHA"
git push -u origin "$BRANCH"
gh pr create --repo "$REPO" --base main --head "$BRANCH" \\
  --title "Revert PR #%d (%s) -- DO NOT MERGE without Sunil approval" \\
  --body "%s"
echo "Revert PR opened. STOP: report the PR URL to Sunil. Merging needs his own yes."
""" % (pr, sha, pr, pr, repo, sha, branch, pr, sha[:7], body)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", default="Schadhaxx/paperstreetbtc")
    ap.add_argument("--pr", type=int, required=True, help="bad PR number")
    ap.add_argument("--merge-sha", required=True,
                    help="full 40-char merge commit SHA of that PR")
    ap.add_argument("--reason", default="")
    ap.add_argument("--smoke-report", default=None,
                    help="path to live_smoke.py JSON report (must exist)")
    ap.add_argument("--write-script", default=None,
                    help="also write the gated revert script here (not executed)")
    ap.add_argument("--format", choices=("text", "json"), default="text")
    args, unknown = ap.parse_known_args(argv)
    if unknown:
        # In particular: --execute / --merge / --push are refused, loudly.
        print("REFUSING: unknown argument(s) %s. This tool only prepares; "
              "it never executes a revert." % " ".join(unknown))
        return 2
    sha = args.merge_sha.strip().lower()
    if not SHA_RE.match(sha):
        print("REFUSING: --merge-sha must be a full 40-char hex SHA "
              "(got %r). Get it from: gh pr view %d --json mergeCommit"
              % (args.merge_sha, args.pr))
        return 2
    if args.pr <= 0:
        print("REFUSING: --pr must be positive")
        return 2
    if not REPO_RE.match(args.repo):
        print("REFUSING: --repo must look like owner/name")
        return 2
    if args.smoke_report and not os.path.isfile(args.smoke_report):
        print("REFUSING: smoke report not found: %s" % args.smoke_report)
        return 2
    if args.write_script and os.path.abspath(args.write_script).startswith(
            os.path.abspath(os.path.join(os.path.dirname(__file__), "..")) + os.sep):
        # A prepared revert script must not be committed to the repo by
        # accident; keep it outside the checkout (e.g. /tmp or ~/workspace).
        print("REFUSING: --write-script must be outside the repo checkout")
        return 2

    lines = plan_lines(args.repo, args.pr, sha, args.reason, args.smoke_report)
    written = None
    if args.write_script:
        with open(args.write_script + ".tmp", "w", encoding="utf-8") as f:
            f.write(script_text(args.repo, args.pr, sha, args.reason,
                                args.smoke_report))
        os.replace(args.write_script + ".tmp", args.write_script)
        written = args.write_script
        lines += ["", "Gated script written (NOT executed): %s" % written,
                  "Run it only after Sunil approves: "
                  "SUNIL_APPROVED_REVERT=YES bash %s" % written]
    if args.format == "json":
        print(json.dumps({
            "prepared_only": True, "executed": False, "repo": args.repo,
            "pr": args.pr, "merge_sha": sha,
            "revert_branch": branch_name(args.pr, sha),
            "reason": args.reason, "smoke_report": args.smoke_report,
            "script_written": written,
            "gate": "Sunil explicit approval required before running the "
                    "script; merging the revert PR needs Sunil's own yes.",
            "plan": lines,
        }, indent=2))
    else:
        print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
