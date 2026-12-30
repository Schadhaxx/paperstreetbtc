#!/usr/bin/env python3
"""Decide whether the recap job's screener-daily fail-loud step should go red.

The step fires when the screener-daily step reports failed symbols or stale
ind-daily files. Left as-is it goes red on EVERY 5-minute run for as long as
the underlying gap lasts, emailing Sunil each time (the Nov 23-27 pattern:
Yahoo blanks a close, the run turns red after publish, and the same alert
repeats until Yahoo heals). Two guards, both from Grok Bot's plan
(Fri 27 Nov 2026, follow-up #1):

(a) Alert once. If this failure is identical to the most recent screener
    alert among earlier failed prices runs on this branch -- same failed
    symbols, same stale keys, same session date -- it is a repeat of an
    already-alerted incident. Stay quiet until the signature changes
    (i.e. until the files move). A new session failing the same way is a
    NEW alert, not a repeat.
(b) Stay quiet when the published files already hold that session's close.
    For each failed symbol, check its published daily file's asOf against
    the session date (the null-close date from the screener log). A symbol
    whose file already holds the session's close is not a miss. When the
    log has NO null-close date the session cannot be derived from the
    published files (their newest asOf is their own date, so the check
    would always say "already published" and a real outage would go
    silent) -- check (b) is skipped and the run is a real miss; the
    session date for the alert/dedupe is then derived independently
    (screener_daily.cutoff_date, now ET).

A real miss still goes red (exit 1). Quiet exits 0. When the repeat check
cannot run (no GitHub API credentials, or the lookup fails) the tool fails
OPEN and alerts -- a missed alert is noise, a suppressed real miss is not.

Run: python3 tools/screener_alert.py --failed "TSLA, DIA" --stale "" \
         --log /tmp/screener-daily.log --data-dir assets/data
The GitHub lookup reads GITHUB_REPOSITORY, GITHUB_RUN_ID and GH_TOKEN from
the environment (all three are set in the prices.yml recap job). Without
them the repeat check is skipped and the tool alerts on any real miss.
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import urllib.error

# Daily file for each screener key (mirrors tools/screener_daily.py ALL).
# A test pins this mapping against screener_daily.ALL so a rename in one
# place fails loudly in the other.
FILEMAP = {
    'TSLA': 'stock-daily-TSLA.json', 'PLTR': 'stock-daily-PLTR.json',
    'MSTR': 'stock-daily-MSTR.json', 'IBIT': 'stock-daily-IBIT.json',
    'MU': 'stock-daily-MU.json', 'META': 'stock-daily-META.json',
    'SPCX': 'stock-daily-SPCX.json', 'BRK.B': 'stock-daily-BRK.B.json',
    'AAPL': 'stock-daily-AAPL.json', 'AMZN': 'stock-daily-AMZN.json',
    'MSFT': 'stock-daily-MSFT.json', 'NFLX': 'stock-daily-NFLX.json',
    'SPOT': 'stock-daily-SPOT.json', 'XYZ': 'stock-daily-XYZ.json',
    'GOOGL': 'stock-daily-GOOGL.json', 'NVDA': 'stock-daily-NVDA.json',
    'WTI': 'ind-daily-wti.json', 'GOLD': 'ind-daily-gold.json',
    'US10Y': 'ind-daily-us10y.json', 'VIX': 'ind-daily-vix.json',
    'DIA': 'ind-daily-dia.json', 'QQQ': 'ind-daily-qqq.json',
    'USDCAD': 'ind-daily-usdcad.json', 'DXY': 'ind-daily-dxy.json',
}

NULL_RE = re.compile(r'null close on (\d{4}-\d{2}-\d{2})')
# Mirrors screener_daily.FUTURES; a test pins the two together.
FUTURES = {'WTI', 'GOLD'}
FUTURES_GRACE_END_HM = (21, 30)
# The alert line this tool prints (and the previous run's annotation
# carries). The session date is part of the signature so a new session
# failing the same way is a new alert, not a repeat.
ALERT_RE = re.compile(
    r'screener-daily failed for:\s*([^;]*);\s*ind-daily stale:\s*([^;.]*)'
    r'(?:;\s*session:\s*(\d{4}-\d{2}-\d{2}))?\.')


def parse_list(s):
    """Split a comma-separated step output into a sorted unique list."""
    if not s:
        return []
    return sorted({p.strip() for p in s.split(',') if p.strip()})


def session_date_from_log(log_path):
    """Newest null-close date in the screener log, or None.

    The gen step logs "FAILED TSLA: TSLA: null close on 2026-11-27 ..."
    for each symbol whose Yahoo bar had a null close. The date is the
    session the run was trying to fill.
    """
    try:
        with open(log_path) as f:
            text = f.read()
    except Exception:
        return None
    dates = NULL_RE.findall(text)
    if not dates:
        return None
    return dt.date.fromisoformat(max(dates))


def cutoff_session(now=None):
    """Last completed session date, derived independently of the
    published files (screener_daily.cutoff_date, now ET).

    Used only as the dedupe label and the alert's session date when the
    screener log has no null-close date -- never as the coverage
    criterion for check (b). Returns None when the derivation is
    unavailable; the caller then alerts with no session date (fail
    open, no dedupe).
    """
    try:
        import screener_daily as sd
    except Exception:
        return None
    if now is None:
        now = dt.datetime.now(sd.ET)
    try:
        return sd.cutoff_date(now)
    except Exception:
        return None


def file_asof(data_dir, key):
    """asOf date of a symbol's published daily file, or None."""
    fname = FILEMAP.get(key)
    if not fname:
        return None
    try:
        with open(os.path.join(data_dir, fname)) as f:
            doc = json.load(f)
        return dt.date.fromisoformat(doc['asOf'])
    except Exception:
        return None


def newest_asof(data_dir):
    """Newest asOf across all published daily files, or None."""
    best = None
    for key in FILEMAP:
        a = file_asof(data_dir, key)
        if a is not None and (best is None or a > best):
            best = a
    return best


def uncovered(failed, stale, session_date, data_dir):
    """Symbols/keys whose published file does NOT hold the session date.

    A failed symbol is covered when its daily file's asOf equals the
    session date (the close is already published, so the gen failure is
    not a data miss). A stale key is covered the same way. Returns the
    sorted list of uncovered keys; empty means nothing is actually
    missing and the step should stay quiet.
    """
    out = []
    for key in sorted(set(failed) | set(stale)):
        if file_asof(data_dir, key) != session_date:
            out.append(key)
    return out


def signature(failed, stale, session_date):
    """Canonical signature for repeat detection."""
    return 'failed=%s; stale=%s; session=%s' % (
        ','.join(parse_list(','.join(failed))),
        ','.join(parse_list(','.join(stale))),
        session_date or '')


def parse_alert_message(msg):
    """Parse a previous run's alert line into (failed, stale, session).

    Handles both the new format (with "; session: YYYY-MM-DD") and the
    old format (no session date) -- the old one predates this tool, so
    its session is None and the caller treats it as unmatchable.
    Returns None when the message is not an alert line at all.
    """
    if not msg:
        return None
    m = ALERT_RE.search(msg)
    if not m:
        return None
    return (parse_list(m.group(1)), parse_list(m.group(2)), m.group(3))


def gh_api(path, token):
    """GET a GitHub API path, returning the parsed JSON (or raising)."""
    req = urllib.request.Request(
        'https://api.github.com' + path,
        headers={'Authorization': 'token ' + token,
                 'Accept': 'application/vnd.github+json',
                 'User-Agent': 'paperstreet-screener-alert'})
    with urllib.request.urlopen(req, timeout=30) as f:
        return json.load(f)


def prev_alert_signature(repo, run_id, token, _gh_api=None, max_runs=30,
                         branch=None):
    """Signature of the most recent screener alert among earlier failed runs.

    A screener alert turns its run red, while a quiet repeat exits 0, so
    the earlier alert is always one of the failed prices runs on this
    branch, however many quiet or skipped runs came after it. Walks those
    failed runs (newest first) and returns the signature of the first
    screener alert line found. Failed runs from other causes carry no
    screener alert line and are skipped.
    Returns None when no alert is found (or the lookup fails); the caller
    treats None as "cannot confirm a repeat" and alerts (fails open).
    """
    gh = _gh_api or gh_api
    if branch is None:
        branch = os.environ.get('GITHUB_REF_NAME') or None
    try:
        path = ('/repos/%s/actions/workflows/prices.yml/runs'
                '?per_page=%d&status=failure' % (repo, max_runs))
        if branch:
            path += '&branch=' + urllib.parse.quote(branch, safe='')
        runs = gh(path, token)
        for r in runs.get('workflow_runs', []):
            if r.get('id', 0) >= run_id:
                continue
            jobs = gh('/repos/%s/actions/runs/%s/jobs?per_page=20'
                      % (repo, r['id']), token)
            recap = None
            for j in jobs.get('jobs', []):
                if j.get('name') == 'recap':
                    recap = j
                    break
            if recap is None:
                continue
            anns = gh('/repos/%s/check-runs/%s/annotations?per_page=100'
                      % (repo, recap['id']), token)
            for a in anns:
                parsed = parse_alert_message(a.get('message') or '')
                if parsed is None:
                    continue
                failed, stale, session = parsed
                if session is None:
                    # Old-format alert line (predates the session date):
                    # cannot confirm it is the same incident.
                    return None
                return signature(failed, stale, session)
        return None
    except Exception as e:
        print('::warning::repeat check failed (%s: %s); alerting'
              % (type(e).__name__, e))
        return None


def decide(failed, stale, log_path, data_dir, repo=None, run_id=None,
           token=None, _gh_api=None, now=None):
    """Return (exit_code, message). 0 = stay quiet, 1 = go red."""
    failed = parse_list(failed) if isinstance(failed, str) else sorted(failed)
    stale = parse_list(stale) if isinstance(stale, str) else sorted(stale)
    session = session_date_from_log(log_path)
    if session is None:
        # No null-close date in the log: the run failed for another
        # reason (Yahoo fetch error/outage, "missing N completed
        # session(s)", bad close). The session cannot be derived from
        # the published files -- newest_asof(data_dir) is the files'
        # own date, so check (b) would compare the files against
        # themselves and call every failed symbol "already published",
        # and a real outage would go silent (Grok Bot must-fix, Fri
        # 27 Nov). Skip check (b) entirely: every failed/stale key is
        # a real miss. The session date is derived independently
        # (cutoff_date, now ET) and is used ONLY as the dedupe label
        # and the alert's session date, never as the coverage
        # criterion.
        missing = list(failed) + list(stale)
        session = cutoff_session(now)
    else:
        # (b) Stay quiet when the published files already hold the session.
        missing = uncovered(failed, stale, session, data_dir)
    keys = set(failed) | set(stale)
    if keys and keys <= FUTURES and session is not None:
        now_et = now
        if now_et is None:
            try:
                import screener_daily as sd
                now_et = dt.datetime.now(sd.ET)
            except Exception:
                now_et = None
        if (now_et is not None and session == now_et.date()
                and (now_et.hour, now_et.minute) < FUTURES_GRACE_END_HM):
            return (0, '::warning::quiet: %s session %s not final from '
                       'Yahoo yet (futures grace until 21:30 ET); '
                       'failed: %s; stale: %s'
                       % (','.join(sorted(keys)), session,
                          ','.join(failed), ','.join(stale)))
    if not missing:
        return (0, 'quiet: published files already hold session %s '
                   '(failed: %s; stale: %s)'
                   % (session, ','.join(failed), ','.join(stale)))
    # Real miss. (a) Alert once: quiet if the previous completed run
    # alerted on the identical signature.
    if repo and run_id and token:
        prev = prev_alert_signature(repo, run_id, token, _gh_api=_gh_api)
        if prev is not None and prev == signature(failed, stale, session):
            return (0, 'quiet: repeat of previous alert (%s)' % prev)
    return (1, '::error::screener-daily failed for: %s; ind-daily stale: %s; '
               'session: %s. The recap still published; see the '
               'screener-daily step log.'
               % (', '.join(failed), ', '.join(stale), session or ''))


CMP_ISSUE_TITLE = 'cmp-daily is stale'
CMP_ALERT_STEP = 'cmp-daily repeated failure (run turns red AFTER the recap was published)'
CMP_FAILED_MARKER = 'cmp-daily status: failed'
CMP_REMINDER = dt.timedelta(hours=24)
CMP_TIME_RE = re.compile(r'<!-- cmp-daily-alerted: ([^ ]+) -->')


def cmp_gh_api(method, path, token, data=None):
    req = urllib.request.Request(
        'https://api.github.com' + path,
        data=json.dumps(data).encode() if data is not None else None,
        method=method,
        headers={'Authorization': 'Bearer ' + token,
                 'Accept': 'application/vnd.github+json',
                 'User-Agent': 'paperstreet-screener-alert'})
    with urllib.request.urlopen(req, timeout=30) as f:
        return json.load(f)


def cmp_dates(data_dir, now=None):
    session = cutoff_session(now)
    try:
        with open(os.path.join(data_dir, 'cmp-daily.json')) as f:
            asof = dt.date.fromisoformat(json.load(f)['asOf'])
    except Exception:
        asof = None
    return asof, session


def cmp_previous_failed(repo, run_id, token, api):
    from concurrent.futures import ThreadPoolExecutor

    def inspect(run):
        jobs = api('GET', '/repos/%s/actions/runs/%s/jobs?per_page=20' % (repo, run['id']), token)
        recap = next((j for j in jobs.get('jobs', []) if j.get('name') == 'recap'), None)
        if recap is None or recap.get('conclusion') == 'skipped':
            return None
        steps = recap.get('steps') or []
        alert = next((s for s in steps if s.get('name') == CMP_ALERT_STEP), None)
        cmp_step = next((s for s in steps if s.get('name') == 'Comparison daily closes (validated; never blocks the recap or prices)'), None)
        if alert is not None:
            if alert.get('conclusion') in (None, 'skipped'):
                return None
        elif cmp_step is None or cmp_step.get('conclusion') in (None, 'skipped'):
            return None
        anns = api('GET', '/repos/%s/check-runs/%s/annotations?per_page=100' % (repo, recap['id']), token)
        messages = [a.get('message') or '' for a in anns]
        if alert is not None:
            return any(CMP_FAILED_MARKER in m or 'cmp-daily update skipped;' in m for m in messages)
        return any('cmp-daily update skipped;' in m for m in messages)

    for page in range(1, 4):
        runs = api('GET', '/repos/%s/actions/workflows/prices.yml/runs?per_page=100&page=%d&status=completed'
                   % (repo, page), token).get('workflow_runs', [])
        candidates = [r for r in runs if r.get('id', 0) < run_id and r.get('conclusion') != 'skipped']
        with ThreadPoolExecutor(max_workers=8) as pool:
            for start in range(0, len(candidates), 8):
                for result in pool.map(inspect, candidates[start:start + 8]):
                    if result is not None:
                        return result
        if len(runs) < 100:
            break
    return None


def cmp_open_issues(repo, token, api):
    found = []
    page = 1
    while True:
        issues = api('GET', '/repos/%s/issues?state=open&per_page=100&page=%d' % (repo, page), token)
        for issue in issues:
            if issue.get('title') == CMP_ISSUE_TITLE and 'pull_request' not in issue:
                found.append(issue)
        if len(issues) < 100:
            return found
        page += 1


def decide_cmp(status, data_dir, repo=None, run_id=None, token=None, _api=None, now=None):
    api = _api or cmp_gh_api
    asof, session = cmp_dates(data_dir, now)
    now_utc = now.astimezone(dt.timezone.utc) if now is not None and now.tzinfo else dt.datetime.now(dt.timezone.utc)
    details = 'cmp-daily.json asOf %s; expected session %s' % (asof or 'unreadable', session or 'unknown')
    connected = bool(repo and run_id and token)

    if status == 'ok':
        if not connected:
            return 0, 'cmp-daily: current (%s)' % details
        try:
            issues = cmp_open_issues(repo, token, api)
            for issue in issues:
                n = issue['number']
                api('PATCH', '/repos/%s/issues/%s' % (repo, n), token,
                    {'state': 'closed', 'state_reason': 'completed'})
                api('POST', '/repos/%s/issues/%s/comments' % (repo, n), token,
                    {'body': 'cmp-daily recovered: %s.' % details})
            if issues:
                return 0, '::notice::cmp-daily recovered; incident closed (%s)' % details
            return 0, 'cmp-daily: current (%s)' % details
        except Exception as e:
            return 0, '::warning::cmp-daily recovered, but closing its incident failed (%s: %s)' % (type(e).__name__, e)

    alert = '::error::cmp-daily repeated failure; %s; %s. See the cmp-daily step log.' % (CMP_FAILED_MARKER, details)
    if not connected:
        return 1, alert

    try:
        issues = cmp_open_issues(repo, token, api)
        if issues:
            issue = issues[0]
            n = issue['number']
            m = CMP_TIME_RE.search(issue.get('body') or '')
            last = dt.datetime.fromisoformat(m.group(1)) if m else None
            if last is not None and now_utc - last < CMP_REMINDER:
                return 0, '::warning::%s; repeat of open incident #%s; %s' % (CMP_FAILED_MARKER, n, details)
            api('POST', '/repos/%s/issues/%s/comments' % (repo, n), token,
                {'body': 'cmp-daily is still failing: %s.' % details})
            api('PATCH', '/repos/%s/issues/%s' % (repo, n), token,
                {'body': '%s.\n\n<!-- cmp-daily-alerted: %s -->' % (details, now_utc.isoformat())})
            return 1, alert

        previous = cmp_previous_failed(repo, run_id, token, api)
        if not previous:
            return 0, '::warning::%s; first failure; %s' % (CMP_FAILED_MARKER, details)
    except Exception as e:
        print('::warning::cmp-daily repeat check failed (%s: %s); alerting' % (type(e).__name__, e))

    try:
        api('POST', '/repos/%s/issues' % repo, token,
            {'title': CMP_ISSUE_TITLE,
             'body': '%s.\n\n<!-- cmp-daily-alerted: %s -->' % (details, now_utc.isoformat())})
    except Exception as e:
        print('::warning::cmp-daily incident issue could not be opened (%s: %s)' % (type(e).__name__, e))
    return 1, alert


def cmp_main(argv):
    opts = {}
    if len(argv) % 2:
        print('cmp alert arguments require values', file=sys.stderr)
        return 2
    for i in range(0, len(argv), 2):
        if argv[i] not in ('--cmp', '--data-dir'):
            print('unknown arg %s' % argv[i], file=sys.stderr)
            return 2
        opts[argv[i]] = argv[i + 1]
    status = opts.get('--cmp')
    data_dir = opts.get('--data-dir')
    if status not in ('ok', 'failed', 'weekend') or not data_dir:
        print('--cmp ok|failed|weekend and --data-dir are required', file=sys.stderr)
        return 2
    if status == 'weekend':
        code, msg = decide_cmp_weekend(data_dir)
    else:
        repo = os.environ.get('GITHUB_REPOSITORY')
        token = os.environ.get('GH_TOKEN')
        try:
            run_id = int(os.environ.get('GITHUB_RUN_ID') or '')
        except ValueError:
            run_id = None
        code, msg = decide_cmp(status, data_dir, repo=repo, run_id=run_id, token=token)
    print(msg)
    return code


def decide_cmp_weekend(data_dir, now=None):
    asof, session = cmp_dates(data_dir, now)
    if asof is None or session is None or asof < session:
        return 1, ('::error::cmp-daily is stale over the weekend: cmp-daily.json asOf %s; '
                   'expected session %s.' % (asof or 'unreadable', session or 'unknown'))
    return 0, 'cmp-daily: current through %s' % asof


def main(argv):
    if '--cmp' in argv:
        return cmp_main(argv)
    failed = stale = log_path = data_dir = ''
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == '--failed':
            failed = argv[i + 1]; i += 2
        elif a == '--stale':
            stale = argv[i + 1]; i += 2
        elif a == '--log':
            log_path = argv[i + 1]; i += 2
        elif a == '--data-dir':
            data_dir = argv[i + 1]; i += 2
        else:
            print('unknown arg %s' % a, file=sys.stderr)
            return 2
    if not log_path or not data_dir:
        print('--log and --data-dir are required', file=sys.stderr)
        return 2
    repo = os.environ.get('GITHUB_REPOSITORY')
    run_id = os.environ.get('GITHUB_RUN_ID')
    token = os.environ.get('GH_TOKEN')
    try:
        run_id = int(run_id) if run_id else None
    except ValueError:
        run_id = None
    code, msg = decide(failed, stale, log_path, data_dir,
                       repo=repo, run_id=run_id, token=token)
    print(msg)
    return code


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
