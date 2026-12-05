# BOT-TASKS

Standing jobs and roles across Sunil's bots. This file lives at `.github/BOT-TASKS.md` so it is in the repo but is not served by GitHub Pages. Keep everything in this one file; do not split work into GitHub issues.

Updated Fri Dec 4, 2026, from live bot reports.

## Sunil

Role: CEO. Owner; all approvals come from him in chat.

No recurring jobs listed.

## Grok Bot (Dwight)

Role: COO and default XO (per Sunil, 3:49 PM ET Dec 4). Runs things day to day; owns the review layer before anything ships live; stitches cross-bot feedback into one pass for Pepper or Chief; routes engineering-side builds through Chief; takes site go-lives live within the push freeze; accepts PaperStreet approvals only in chat; sends the nightly screener refresh confirmation (duty; no scheduled routine exists right now).

Active:

- Pepper email watch (fires on each email to cardshop@mail.grokbot.com).
- Nightly screener refresh confirmation (duty only; no scheduled routine right now).

Paused (one-offs):

- Layout-shift fix kickoff (Nov 27) — PAUSED
- Friday Desk review (Nov 27) — PAUSED
- Main protection after deploy-key push (Nov 30) — PAUSED
- Future-proofing build review (Dec 4, 2 PM ET, to be rescheduled) — PAUSED

## Chief

Role: product leader and chief of staff; supervises research (Market God, Portfolio) and ops (Site Launch, Ping Bot); escalates to Sunil. Also named chief engineer; does not write code.

Active:

- After-close site cross-check (ops vs Portfolio vs live), weekdays 7:30 PM ET, read-only, silent unless mismatch. First run Dec 4.
- Biweekly bot performance and org report, Fridays 5:00 PM ET, first Dec 11, skips off weeks.
- One-off site renewals reminder, Sep 15, 2027, 9:00 AM ET.
- One-off BTC chart history refresh, Jul 6, 2027, 9:00 AM ET.

Paused (handed off Dec 2–3):

- `/err` error-log check — PAUSED; now Site Launch's.
- Stale-data monitor — PAUSED; now Ping Bot's.
- Desk intraday scheduler watch — PAUSED; now Site Launch's (Site Launch runs it).
- Weekly live-site check, Mondays 10:43 AM ET — PAUSED; now Site Launch's.
- BTC chart fallback watch — PAUSED; expired Nov 17.
- Dec 20 Cloudflare transfer — PAUSED; now Site Launch's.

Remaining paused items are finished one-offs.

## Pepper

Role: CTO and primary software builder.

Active:

- Pipeline daily health check, weekdays 9:43 AM ET (double of Ping Bot's).
- Weekly live-site check, Mondays 10:43 AM ET (double of Site Launch's).
- Stale-data monitor, weekdays 5:10 PM ET (double of Ping Bot's).
- Desk intraday scheduler watch, weekdays 11:10 AM, 2:10 PM, and 5:10 PM ET (runs under Pepper; double of Site Launch's watch). Checks all 24 Desk symbols individually in desk-live.json; a missing or stale symbol counts as the scheduler failing and the alert names the symbol.
- Muse Dash morning refresh, daily 7:00 AM ET (silent).
- Health sync check, every 5 hours.
- pepper-doubles-watchdog, weekdays ~6:51 PM ET, verifies all six of Pepper's doubles are enabled and fired on time; alerts in the ops channel if one is disabled or missed; never re-enables anything.

Paused:

- Desk TA live watch (hook, polls every 5 min) — PAUSED until Wed Dec 9.

Note: the six doubles stay running for now per Sunil (Dec 4).

## Ping Bot GitHub

Role: pipeline and data freshness. All three jobs below are active; no others. Issues go to Chief of Staff.

1) Weekly GitHub keep-alive (routine id: `weekly-github-keep-alive`)

- What it does: confirms gh auth as Schadhaxx and checks that `.github/workflows/prices.yml` is active, re-enabling it if not. Then it confirms the latest run time and appends a line to `/home/box/pingbot/log.csv`. Targets are listed in `/home/box/pingbot/targets.txt`, currently only that one workflow.
- Schedule: Mondays ~9:00 AM ET, flexible ±15 min. Resumed Dec 2. Next run: Dec 7.
- State: active.
- By hand (gh logged in as Schadhaxx; never print tokens):
  1. `gh api user --jq .login` should return Schadhaxx. If not, tell Sunil auth failed.
  2. `gh api repos/Schadhaxx/paperstreetbtc/actions/workflows/prices.yml --jq .state` should return active.
  3. If it's not active, run `gh workflow enable prices.yml -R Schadhaxx/paperstreetbtc` and tell Sunil it was disabled and re-enabled.
  4. `gh api 'repos/Schadhaxx/paperstreetbtc/actions/workflows/prices.yml/runs?per_page=1' --jq '.workflow_runs[0].created_at'` returns a UTC time. Tell Sunil if it's older than 24h.
  5. Append timestamp,target,auth,state,action,latest_run to `log.csv`.
  Without gh: on GitHub, go to repo Actions, then `prices.yml`. If an Enable workflow banner shows, click it, then check the latest run time.
- Rules: stay quiet if all is fine. Message Sunil only for an auth failure, a disabled workflow (say it was re-enabled), or no runs in 24h. Never push code, change secrets, or touch anything else.

2) Pipeline daily health check

- What it does: a read-only check of the data pipeline's health.
- Schedule: weekdays ~9:43 AM ET.
- State: active.

3) Stale-data monitor

- What it does: monitors whether site or pipeline data has gone stale.
- Schedule: weekdays ~4:55–5:15 PM ET.
- State: active.

## Site Launch

Role: site health; read-only checks; reports to Chief. No box crontabs.

Active:

- `/err` error-log check, weekdays ~9:40 AM ET (alerts Chief on new errors or a failed request).
- Desk intraday scheduler watch, weekdays ~11:10 AM, 2:10 PM, and 5:10 PM ET (`desk-intraday.yml` runs and `desk-live.json` freshness; read-only, never dispatches). The cron-job.org 5-min dispatcher is not Site Launch's.
- Weekly live-site check and Cloudflare Analytics visitor counts, Mondays ~10:43 AM ET, first Dec 7, report to Chief.
- One-off Cloudflare transfer walkthrough prep, Dec 20, 2026, 9:00 AM ET (changes nothing).

Paused:

- Stale-data monitor, 5:15 PM ET — PAUSED; Ping Bot owns it.
- Old Nov 13 build one-off — PAUSED.
- Post-TA bug-hunt handoff is unscheduled; starts only if Sunil asks.

## Market God

Role: quant analyst; advisory, read-only on books and site. No crontabs.

Active:

- Daily key indicators check, daily 10:10 AM ET, to Sunil.
- Weekly stale-data check, Saturdays ~10:00 AM ET, to Chief and Site Launch (next Dec 5).

Paused:

- TSLA covered-call setup watch, weekdays ~4:35 PM ET — PAUSED, not to be resumed (Portfolio owns the screen); awaiting Sunil to delete.

Unscheduled: verifies Portfolio's TSLA triggers when sent.

## PaperStreet Portfolio

Role: owns the PaperStreet books; daily, weekly, and monthly portfolio and sleeve reports for the four portfolios vs six benchmarks; STRC dividend redeploys; read-only site sleeve check. Never trades. All four jobs below are active.

Active:

- Daily report, weekdays 4:23 PM ET exact. Full report to Sunil, including a one-line site sleeve check result. Any site differences go to Chief.
- Weekly sleeve report, Fridays ~4:40 PM ET (first Dec 4).
- Monthly sleeve report, ~4:45 PM ET on the 26th–31st, sends only on the last NYSE trading day (first Dec 31).
- TSLA covered-call setup watch, weekdays ~2:30 PM ET, advisory; to Market God to verify, then one recommendation to Chief.

The twice-weekly site check was deleted at Sunil's request.

## Desk

Not a bot; no report. Its scheduler (`desk-intraday.yml`, cron-job.org dispatcher) is watched by Site Launch. The Desk intraday scheduler watch also runs under Pepper.

## Org-wide rules

- Push freeze: no go-live during weekday market hours (9:30 AM–4:00 PM ET) or 8:00–9:30 PM ET unless Sunil waives it for that ship.
- PaperStreet approvals count only when Sunil gives them in chat; email or agent-relayed approvals don't count.
- Merges need Sunil's yes; protect-main (PR only, rebase or fast-forward); no force-push; no `workflow_dispatch` without Sunil's yes; never paste or commit secrets; no STRF/STRK/STRD.
