#!/usr/bin/env python3
"""Freshness watchdog: stale dataset -> capped re-dispatch -> alert only
if the self-heal fails (19 Dec 2026, final Wednesday job, test branch).

The gap this closes: every publish pipeline already fails loudly in its
own run, but a workflow that simply never fires (dropped cron, stuck
queue, disabled schedule) produces no run and no alert -- the site just
quietly ages. This tool is the outside check. It reads the published
datasets (main checkout) plus health.json from the data branch, applies
one stale rule per dataset, and for a stale dataset re-dispatches the
owning workflow -- capped, with a cooldown, and only when no run of
that workflow is already queued/in progress.

Alert policy (Sunil, 19 Dec): alert ONLY when self-heal fails. A stale
dataset that gets a re-dispatch (or is inside the cooldown after one,
or already has a run in flight) exits 0 with a ::warning::. Exit 1
(::error::, red run, GitHub email) happens only when a dataset is stale
AND the heal could not be attempted or has been exhausted: dispatch
API failure, no token in --execute mode, or the per-workflow daily cap
already spent. Fresh everything exits 0 quietly.

Caps: at most MAX_PER_DAY (2) re-dispatches per workflow per ET day,
at least COOLDOWN_MIN (45) minutes apart. desk-intraday.yml is the
exception: it can only heal inside its final window (once per ET day),
so its cap is DESK_ROLLING_MAX (2) dispatches over the last
DESK_ROLLING_WEEKDAYS (3) ET weekdays -- still stale after two
final-window heals = stop and alert. Malformed state entries are
ignored, never fatal. Dispatch history lives in the --state file (the
ONLY file this tool writes; the workflow's scope guard refuses any
other change). The default, assets/data/freshness-watchdog-state.json,
matches the workflow currently on main, so this tool is safe to merge
before the workflow patch in proposals/jan-workflows-dec28/ is applied;
that patch passes --state data-branch/freshness-watchdog-state.json
explicitly, moving state commits to the data branch (no Pages build,
no push freeze) and seeding it from the assets/data copy. A
"kill_switch": true in that file disables dispatching (report only).

Stale rules (deliberately holiday-tolerant; a false dispatch is capped
but a false ALERT trains everyone to ignore red runs):
- health.json (data branch, validate.py/stall_alert.py): inside the
  prices fetch window (weekday 03:55-21:30 ET, same gate as prices.yml)
  last_run older than 75 min = stale -> prices.yml. Outside the window
  an old health.json is normal. A validation "hold" status and
  severity-error alerts already in health.json are surfaced as
  warnings, never re-dispatched (a re-run does not fix a hold; the
  hold is already visible by design).
- Session datasets (screener-pack, cmp-daily, ind-daily-*, min asOf of
  stock-weekly-*): stale when asOf is more than one session behind the
  expected latest session (weekday >=17:30 ET expects today, earlier
  expects the previous weekday, weekend expects Friday). The one-
  session grace absorbs market holidays without a holiday calendar:
  a stall is caught the next day instead of false-alarming on
  Thanksgiving. Owners: prices.yml (recap) for pack/cmp/ind-daily,
  desk-intraday.yml for stock-weekly.
- BTC datasets (btc-meta end, ta-ma200/ta-floor dataThrough): BTC
  closes daily (UTC); stale when the date is older than UTC today-2.
  Owners: weekend-btc-refresh.yml on Sat/Sun ET, else prices.yml;
  ta-lines-refresh.yml for the TA pair.
- opens.json updated: stale when older than 4 days (nightly job;
  4 days covers a long weekend). Owner: prices.yml.
Missing/unparseable dataset files count as stale (that is the failure
mode that matters); missing health.json only when --health is given.

Dispatch: POST /repos/{repo}/actions/workflows/{file}/dispatches,
ref main, allowlisted workflow files only; prices.yml gets
inputs.force=true so its market-hours gate does not eat the heal
(its final-close check still decides whether the recap runs).
Default mode is dry-run (report would-dispatch, write nothing);
--execute performs dispatches and persists state. Stdlib only.

CLI: python3 tools/freshness_watchdog.py [--execute] [--now ISO]
     [--data-dir assets/data] [--health PATH] [--state PATH]
     [--repo OWNER/REPO] [--json-out PATH]
Exit 0 = fresh, or stale but heal dispatched/in flight/cooling down.
Exit 1 = stale and self-heal failed/exhausted (the alert).
Exit 2 = usage/setup error.
"""
import argparse
import datetime as dt
import glob
import json
import os
import sys
import urllib.error
import urllib.request
import zoneinfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import desk_intraday  # desk_intraday.final_run: the ONLY time desk-intraday.yml commits stock-weekly-*.json

ET = zoneinfo.ZoneInfo('America/New_York')
UTC = dt.timezone.utc
API = 'https://api.github.com'
UA = {'User-Agent': 'paperstreet-freshness-watchdog'}

MAX_PER_DAY = 2
COOLDOWN_MIN = 45
HEALTH_STALE_MIN = 75
FETCH_START_MIN = 235    # 03:55 ET (prices.yml gate)
FETCH_END_MIN = 1290     # 21:30 ET
BTC_MAX_AGE_DAYS = 2
OPENS_MAX_AGE_DAYS = 4
DESK_ROLLING_MAX = 2       # desk-intraday.yml: max dispatches ...
DESK_ROLLING_WEEKDAYS = 3  # ... over the last N ET weekdays (incl. today)

# The only workflows this tool may ever dispatch, with their inputs.
ALLOWLIST = {
    'prices.yml': {'force': 'true'},
    'desk-intraday.yml': {},
    'weekend-btc-refresh.yml': {},
    'ta-lines-refresh.yml': {},
}


def parse_now(s):
    if s is None:
        return dt.datetime.now(UTC)
    return dt.datetime.fromisoformat(s.replace('Z', '+00:00'))


def prev_weekday(d):
    d -= dt.timedelta(days=1)
    while d.weekday() >= 5:
        d -= dt.timedelta(days=1)
    return d


def expected_session(now):
    """Latest session whose closes should be published by `now`."""
    et = now.astimezone(ET)
    d = et.date()
    if d.weekday() >= 5:                    # weekend: Friday's closes
        while d.weekday() >= 5:
            d -= dt.timedelta(days=1)
        return d
    if et.hour * 60 + et.minute >= 17 * 60 + 30:
        return d                            # today's recap should be out
    return prev_weekday(d)


def session_stale(asof, now):
    """True when asof is >1 session behind expected (holiday grace)."""
    if asof is None:
        return True
    return asof < prev_weekday(expected_session(now))


def _load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _iso_date(v):
    try:
        return dt.date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def _min_asof(data_dir, pattern):
    dates = []
    for p in sorted(glob.glob(os.path.join(data_dir, pattern))):
        d = _load(p)
        if isinstance(d, dict):
            dates.append(_iso_date(d.get('asOf')))
    if not dates or any(d is None for d in dates):
        return None
    return min(dates)


def check_datasets(data_dir, health_path, now):
    """Return findings: [{dataset, stale, detail, workflow|None}].
    workflow None = surface only, never dispatch (health hold/alerts)."""
    out = []
    et = now.astimezone(ET)

    # --- health.json (data branch) ---
    if health_path:
        health = _load(health_path)
        mins = et.hour * 60 + et.minute
        in_window = et.weekday() < 5 and FETCH_START_MIN <= mins <= FETCH_END_MIN
        if health is None:
            out.append({'dataset': 'health.json', 'stale': in_window,
                        'workflow': 'prices.yml' if in_window else None,
                        'detail': 'health.json missing/unparseable'
                                  + ('' if in_window else ' (outside fetch window, ignored)')})
        else:
            last = health.get('last_run')
            try:
                last_dt = parse_now(last) if last else None
            except ValueError:
                last_dt = None
            age = None if last_dt is None else (now - last_dt).total_seconds() / 60.0
            stale = bool(in_window and (age is None or age > HEALTH_STALE_MIN))
            out.append({'dataset': 'health.json', 'stale': stale,
                        'workflow': 'prices.yml' if stale else None,
                        'detail': 'last_run %s (%s min old, status %s)'
                                  % (last, '?' if age is None else int(age),
                                     health.get('status'))})
            if health.get('status') not in (None, 'ok', 'pass'):
                out.append({'dataset': 'health.json status', 'stale': False,
                            'workflow': None,
                            'detail': 'status=%s hold_reason=%s (visible by design, no dispatch)'
                                      % (health.get('status'), health.get('hold_reason'))})
            for a in health.get('alerts') or []:
                if isinstance(a, dict) and a.get('severity') == 'error':
                    out.append({'dataset': 'health.json alert', 'stale': False,
                                'workflow': None,
                                'detail': '%s since %s (already alerted upstream)'
                                          % (a.get('type'), a.get('since'))})

    # --- session datasets ---
    def session(name, asof, workflow):
        stale = session_stale(asof, now)
        out.append({'dataset': name, 'stale': stale,
                    'workflow': workflow if stale else None,
                    'detail': 'asOf %s, expected %s (1-session grace)'
                              % (asof, expected_session(now))})

    pack = _load(os.path.join(data_dir, 'screener-pack.json')) or {}
    session('screener-pack.json', _iso_date(pack.get('asOf')), 'prices.yml')
    cmpd = _load(os.path.join(data_dir, 'cmp-daily.json')) or {}
    session('cmp-daily.json', _iso_date(cmpd.get('asOf')), 'prices.yml')
    session('ind-daily-*.json', _min_asof(data_dir, 'ind-daily-*.json'), 'prices.yml')
    session('stock-weekly-*.json', _min_asof(data_dir, 'stock-weekly-*.json'),
            'desk-intraday.yml')

    # --- BTC daily datasets ---
    btc_wf = 'weekend-btc-refresh.yml' if et.weekday() >= 5 else 'prices.yml'
    cutoff = now.astimezone(UTC).date() - dt.timedelta(days=BTC_MAX_AGE_DAYS)
    meta = _load(os.path.join(data_dir, 'btc-meta.json')) or {}
    end = _iso_date(meta.get('end'))
    out.append({'dataset': 'btc-meta.json', 'stale': end is None or end < cutoff,
                'workflow': btc_wf if (end is None or end < cutoff) else None,
                'detail': 'end %s, cutoff %s' % (end, cutoff)})
    for name in ('ta-ma200.json', 'ta-floor.json'):
        d = _load(os.path.join(data_dir, name)) or {}
        thru = _iso_date(d.get('dataThrough'))
        stale = thru is None or thru < cutoff
        out.append({'dataset': name, 'stale': stale,
                    'workflow': 'ta-lines-refresh.yml' if stale else None,
                    'detail': 'dataThrough %s, cutoff %s' % (thru, cutoff)})

    # --- opens.json ---
    opens = _load(os.path.join(data_dir, 'opens.json')) or {}
    upd = opens.get('updated')
    try:
        upd_dt = parse_now(upd) if upd else None
    except ValueError:
        upd_dt = None
    stale = upd_dt is None or (now - upd_dt) > dt.timedelta(days=OPENS_MAX_AGE_DAYS)
    out.append({'dataset': 'opens.json', 'stale': stale,
                'workflow': 'prices.yml' if stale else None,
                'detail': 'updated %s (max %dd)' % (upd, OPENS_MAX_AGE_DAYS)})
    return out


# ------------------------------------------------------------------ state
def _aware_ts(ts):
    """Parsed timezone-aware timestamp, or None for anything malformed
    (non-string, unparseable, or naive -- naive vs aware comparison
    would raise TypeError)."""
    if not isinstance(ts, str):
        return None
    try:
        t = parse_now(ts)
    except (ValueError, TypeError):
        return None
    if t.tzinfo is None or t.tzinfo.utcoffset(t) is None:
        return None
    return t


def _dispatches(state):
    """The state's dispatch map, always a dict of lists (malformed
    entries dropped)."""
    disp = state.get('dispatches') if isinstance(state, dict) else None
    if not isinstance(disp, dict):
        return {}
    return {wf: rows for wf, rows in disp.items() if isinstance(rows, list)}


def load_state(path):
    s = _load(path)
    if not isinstance(s, dict):
        s = {}
    s.setdefault('kill_switch', False)
    clean = {}
    for wf, rows in _dispatches(s).items():
        clean[wf] = [ts for ts in rows if _aware_ts(ts) is not None]
    s['dispatches'] = clean
    return s


def prune_state(state, now):
    if not isinstance(state, dict):
        state = {}
    if not isinstance(state.get('dispatches'), dict):
        state['dispatches'] = {}
    keep = now - dt.timedelta(days=7)
    for wf in list(state['dispatches']):
        entries = state['dispatches'][wf]
        if not isinstance(entries, list):
            del state['dispatches'][wf]   # malformed: ignore
            continue
        rows = []
        for ts in entries:
            t = _aware_ts(ts)
            if t is not None and t >= keep:
                rows.append(ts)
        state['dispatches'][wf] = rows
    return state


def _recent_weekdays(today, n):
    """The last n ET weekdays counting back from `today` (today itself
    only if it is a weekday)."""
    out = set()
    d = today
    while len(out) < n:
        if d.weekday() < 5:
            out.add(d)
        d -= dt.timedelta(days=1)
    return out


def cap_status(state, workflow, now):
    """('ok'|'cooldown'|'capped', detail) for dispatching `workflow`.
    Same-day cap of MAX_PER_DAY, except desk-intraday.yml which uses a
    rolling cap of DESK_ROLLING_MAX over the last DESK_ROLLING_WEEKDAYS
    ET weekdays (it dispatches at most once per final window)."""
    rows = []
    raw = _dispatches(state).get(workflow, [])
    for ts in raw:
        t = _aware_ts(ts)
        if t is not None:
            rows.append(t)
    today_et = now.astimezone(ET).date()
    if rows:
        since = (now - max(rows)).total_seconds() / 60.0
        if since < COOLDOWN_MIN:
            return 'cooldown', 'last dispatch %d min ago (cooldown %d)' % (since, COOLDOWN_MIN)
    if workflow == 'desk-intraday.yml':
        window = _recent_weekdays(today_et, DESK_ROLLING_WEEKDAYS)
        recent = [r for r in rows if r.astimezone(ET).date() in window]
        if len(recent) >= DESK_ROLLING_MAX:
            return 'capped', ('%d dispatches in the last %d ET weekdays '
                              '(rolling cap %d; final-window heals did not fix it)'
                              % (len(recent), DESK_ROLLING_WEEKDAYS, DESK_ROLLING_MAX))
        return 'ok', ('%d/%d dispatches in the last %d ET weekdays'
                      % (len(recent), DESK_ROLLING_MAX, DESK_ROLLING_WEEKDAYS))
    todays = [r for r in rows if r.astimezone(ET).date() == today_et]
    if len(todays) >= MAX_PER_DAY:
        return 'capped', '%d dispatches today (cap %d/day)' % (len(todays), MAX_PER_DAY)
    return 'ok', '%d/%d dispatches today' % (len(todays), MAX_PER_DAY)


# ------------------------------------------------------------------ github
def _request(method, url, token, payload=None):
    headers = dict(UA)
    headers['Accept'] = 'application/vnd.github+json'
    if token:
        headers['Authorization'] = 'Bearer ' + token
    data = None
    if payload is not None:
        data = json.dumps(payload).encode()
        headers['Content-Type'] = 'application/json'
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as r:
        body = r.read()
        return r.status, (json.loads(body) if body else None)


def active_run(repo, workflow, token):
    """True if a run of workflow is queued/in_progress. Fail open
    (False) on API trouble -- the cap still bounds dispatch volume."""
    try:
        _, data = _request(
            'GET', '%s/repos/%s/actions/workflows/%s/runs?per_page=10'
            % (API, repo, workflow), token)
    except Exception:
        return False
    for run in (data or {}).get('workflow_runs', []):
        if run.get('status') in ('queued', 'in_progress'):
            return True
    return False


def dispatch(repo, workflow, token):
    if workflow not in ALLOWLIST:
        raise ValueError('workflow not allowlisted: %s' % workflow)
    payload = {'ref': 'main'}
    if ALLOWLIST[workflow]:
        payload['inputs'] = ALLOWLIST[workflow]
    status, _ = _request(
        'POST', '%s/repos/%s/actions/workflows/%s/dispatches'
        % (API, repo, workflow), token, payload)
    return status


# ------------------------------------------------------------------ main
def run(args, token=None, dispatch_fn=dispatch, active_fn=active_run):
    now = parse_now(args.now)
    findings = check_datasets(args.data_dir, args.health, now)
    state = prune_state(load_state(args.state), now)
    stale = [f for f in findings if f['stale']]
    actions, failures = [], []

    # One dispatch decision per workflow, however many datasets map to it.
    workflows = sorted({f['workflow'] for f in stale if f['workflow']})
    for wf in workflows:
        names = ', '.join(f['dataset'] for f in stale if f['workflow'] == wf)
        # desk-intraday.yml only commits stock-weekly-*.json on its final
        # run (4:15-4:45 PM ET, 1:15-1:30 PM ET on early closes). Outside
        # that window a re-dispatch cannot heal anything, so wait: no
        # dispatch, no cap/cooldown use, no alert. Reuse desk_intraday's
        # own final_run so the two can never drift.
        if wf == 'desk-intraday.yml' and not desk_intraday.final_run(now.astimezone(ET)):
            actions.append('%s: waiting for final window (%s)' % (wf, names))
            continue
        if state.get('kill_switch'):
            actions.append('%s: kill_switch on, report only (%s stale)' % (wf, names))
            continue
        cap, detail = cap_status(state, wf, now)
        if cap == 'cooldown':
            actions.append('%s: heal already dispatched, %s (%s)' % (wf, detail, names))
            continue
        if cap == 'capped':
            failures.append('%s: stale (%s) and self-heal exhausted -- %s'
                            % (wf, names, detail))
            continue
        if not args.execute:
            actions.append('%s: would re-dispatch (%s stale; %s)' % (wf, names, detail))
            continue
        if not token:
            failures.append('%s: stale (%s) but no GH_TOKEN to re-dispatch'
                            % (wf, names))
            continue
        if active_fn(args.repo, wf, token):
            actions.append('%s: run already queued/in progress (%s stale)'
                           % (wf, names))
            continue
        try:
            dispatch_fn(args.repo, wf, token)
        except Exception as e:  # HTTPError, URLError, ValueError...
            failures.append('%s: re-dispatch failed for stale %s: %s'
                            % (wf, names, e))
            continue
        state['dispatches'].setdefault(wf, []).append(
            now.astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%SZ'))
        actions.append('%s: re-dispatched (%s stale; %s)' % (wf, names, detail))

    if args.execute and not state.get('kill_switch'):
        # The ONLY write this tool makes. Atomic rename, allow_nan off.
        # Written only when the content actually changes, so a fresh run
        # (or one that dispatched nothing) leaves the committed file
        # byte-identical and the workflow's scope-guard step sees no diff.
        text = json.dumps(state, indent=1, sort_keys=True,
                          allow_nan=False) + '\n'
        try:
            with open(args.state) as f:
                current = f.read()
        except OSError:
            current = None
        if current != text:
            tmp = args.state + '.tmp'
            with open(tmp, 'w') as f:
                f.write(text)
            os.replace(tmp, args.state)

    report = {'now': now.astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%SZ'),
              'execute': bool(args.execute), 'findings': findings,
              'actions': actions, 'failures': failures}
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--execute', action='store_true',
                    help='actually dispatch + persist state (default dry-run)')
    ap.add_argument('--now')
    ap.add_argument('--data-dir', default='assets/data')
    ap.add_argument('--health', help='health.json from the data branch')
    # Default matches the workflow on main; the jan-workflows patch
    # passes --state data-branch/freshness-watchdog-state.json.
    ap.add_argument('--state',
                    default='assets/data/freshness-watchdog-state.json')
    ap.add_argument('--repo', default=os.environ.get('GITHUB_REPOSITORY',
                                                      'Schadhaxx/paperstreetbtc'))
    ap.add_argument('--json-out')
    args = ap.parse_args(argv)
    if not os.path.isdir(args.data_dir):
        print('error: --data-dir %s not a directory' % args.data_dir, file=sys.stderr)
        return 2
    token = os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN')
    report = run(args, token=token)
    in_actions = bool(os.environ.get('GITHUB_ACTIONS'))
    for f in report['findings']:
        mark = 'STALE' if f['stale'] else 'ok   '
        print('%s %-24s %s' % (mark, f['dataset'], f['detail']))
        if f['stale'] and in_actions:
            print('::warning::freshness: %s stale (%s)' % (f['dataset'], f['detail']))
    for a in report['actions']:
        print('action: ' + a)
    for fail in report['failures']:
        print(('::error::freshness watchdog: ' if in_actions else 'ALERT: ') + fail)
    stale_n = sum(1 for f in report['findings'] if f['stale'])
    if report['failures']:
        print('FRESHNESS ALERT stale=%d failures=%d' % (stale_n, len(report['failures'])))
    elif stale_n:
        print('FRESHNESS STALE stale=%d heal=%s'
              % (stale_n, 'dispatched/in-flight' if args.execute else 'dry-run'))
    else:
        print('FRESHNESS OK stale=0')
    if args.json_out:
        with open(args.json_out + '.tmp', 'w') as fh:
            fh.write(json.dumps(report, indent=1, sort_keys=True) + '\n')
        os.replace(args.json_out + '.tmp', args.json_out)
    return 1 if report['failures'] else 0


if __name__ == '__main__':
    sys.exit(main())
