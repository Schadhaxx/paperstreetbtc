#!/usr/bin/env python3
"""Freeze gate for the weekend BTC refresh workflow (8:00-9:30 PM ET, EST and EDT).

Writes ok=1 (proceed) or ok=0 (inside the freeze) to $GITHUB_OUTPUT and ALWAYS
exits 0 when it decides, so a refused manual run ends cleanly: the later steps
are skipped by `if: steps.freeze.outputs.ok == '1'` and the failure-alert step
(`if: failure()`) does not open an issue. Exit 2 only on its own error (bad
--now), which does fail the run (and alert), as it should.
Testing: --now 2026-12-05T20:30:00-05:00 (any ISO time with an offset, or UTC if none).
"""
import datetime as dt, os, sys, zoneinfo
ET = zoneinfo.ZoneInfo('America/New_York')


def in_freeze(now):
    t = now.astimezone(ET).time()
    return dt.time(20, 0) <= t < dt.time(21, 30)


def main(argv):
    now = dt.datetime.now(dt.timezone.utc)
    if '--now' in argv:
        try:
            now = dt.datetime.fromisoformat(argv[argv.index('--now') + 1])
            if now.tzinfo is None: now = now.replace(tzinfo=dt.timezone.utc)
        except Exception as e:
            print(f'::error::freeze guard: bad --now: {e}'); return 2
    et = now.astimezone(ET)
    refused = in_freeze(now)
    out = os.environ.get('GITHUB_OUTPUT')
    if out:
        with open(out, 'a') as f: f.write(f"ok={'0' if refused else '1'}\n")
    if refused:
        print(f'::notice::8:00-9:30 PM ET freeze (now {et:%Y-%m-%d %H:%M %Z}) - skipping this run (no change, no alert)')
    else:
        print(f'outside the freeze (now {et:%Y-%m-%d %H:%M %Z}) - proceeding')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
