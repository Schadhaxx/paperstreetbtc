#!/usr/bin/env python3
"""Automated version-pin check (INFRA item 4).

Pins (?v=...) are hand-managed and have collided before (a bumped file
served under the old pin, or two pins for the same file). This test
scans every shipped file (*.html, *.js, *.css — outside tests/,
handback/, proposals/, worker/) and asserts:

1. One pin value per referenced file: every reference to the same file
   (keyed by its resolved repo-relative PATH, not its basename — r1
   review fix c) carries the same ?v= value. The invariant is PER FILE,
   not per prefix — the et/cr prefixes are shared across different
   files (et.js et3, s5.js et4, compare.js et36; nav.css cr030, ui5.js
   cr015), so grouping by prefix would false-positive.
2. Loader/panel pairs match: btcchart.js and btcchart-panel.js share
   the same wr pin (the panel is lazy-loaded by the loader's pin).
3. Every referenced file exists (resolved relative to the referencing
   file; root-relative /assets/... resolved against the repo root).
   A pin pointing at a missing file is a broken reference, not a bump.
4. Each *_V date-pin constant (CMP_V, DAILY_V, STOCK_V) is defined
   exactly once across the shipped JS (definitions, not uses).
5. A changed JS/CSS file must not keep a pin already served on main:
   each shipped .js/.css file changed vs the merge-base with main must carry a
   different ?v= pin than the one it had on main (a new file with no
   pin on main passes). Skipped when there is no git repo / main ref
   (the synthetic PINS_ROOT trees the selftest builds).

No live pin values are changed by this test — it only reads.
Usage: python3 tests/test_pins.py
"""
import os
import re
import sys

# PINS_ROOT lets tests/test_pins_selftest.py point the scan at a synthetic tree.
ROOT = os.environ.get('PINS_ROOT') or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {'tests', 'handback', 'proposals', 'worker', '.git', '__pycache__'}
PIN_RE = re.compile(r"([A-Za-z0-9_./-]+\.(?:js|css|json))\?v=([A-Za-z0-9]+)")
VDEF_RE = re.compile(r"\b(CMP_V|DAILY_V|STOCK_V)\s*=")

n = 0
fails = []


def chk(name, ok, info=""):
    global n
    n += 1
    if ok:
        print("PASS " + name)
    else:
        print("FAIL " + name + ((" — " + str(info)) if info else ""))
        fails.append(name)


def shipped_files():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for f in filenames:
            if f.endswith(('.html', '.js', '.css')):
                yield os.path.join(dirpath, f)


# (1) one pin value per referenced file + (3) referenced file exists
# Keyed by the RESOLVED repo-relative path, not the basename (r1 review
# fix c): two different files that share a basename (e.g. a clock/ copy
# and an assets/js/ copy) must not be merged, and one file referenced by
# different spellings (../assets/js/x.js, /assets/js/x.js) must still
# collapse to one key. Today every basename maps to exactly one path, so
# the check count is unchanged (84).
by_file = {}   # repo-relative resolved path -> {pin: [referencing files]}
for path in shipped_files():
    try:
        text = open(path, encoding='utf-8', errors='replace').read()
    except OSError:
        continue
    rel = os.path.relpath(path, ROOT)
    for ref, pin in PIN_RE.findall(text):
        if ref.startswith(('http://', 'https://', '//')):
            continue
        if ref.startswith('/'):
            resolved = os.path.normpath(os.path.join(ROOT, ref.lstrip('/')))
        elif path.endswith('.js'):
            # JS references resolve two ways in the browser: fetch() URLs
            # against the PAGE (site root — 'assets/data/x.json'), and
            # script-relative loads against the script's own directory
            # ('btcchart-panel.js', '../css/btcchart-ta.css' from
            # btcchart.js). A reference is valid if either resolves.
            cand_script = os.path.normpath(os.path.join(os.path.dirname(path), ref))
            cand_root = os.path.normpath(os.path.join(ROOT, ref))
            resolved = cand_script if os.path.exists(cand_script) else cand_root
        else:
            # HTML src/href and CSS url() resolve against the file.
            resolved = os.path.normpath(os.path.join(os.path.dirname(path), ref))
        key = os.path.relpath(resolved, ROOT)
        by_file.setdefault(key, {}).setdefault(pin, []).append(rel)

for key in sorted(by_file):
    pins = by_file[key]
    chk("one pin for %s (%s)" % (key, ", ".join(sorted(pins))),
        len(pins) == 1, {p: sorted(set(r))[:3] for p, r in pins.items()})
    chk("%s exists" % key, os.path.exists(os.path.join(ROOT, key)), key)

# (2) loader/panel pairs match (by full path)
wr = by_file.get('assets/js/btcchart.js', {})
wrp = by_file.get('assets/js/btcchart-panel.js', {})
if wr and wrp:
    chk("btcchart.js and btcchart-panel.js share one wr pin",
        set(wr) == set(wrp) and len(wr) == 1,
        (sorted(wr), sorted(wrp)))
else:
    chk("btcchart.js and btcchart-panel.js share one wr pin", False,
        "loader/panel pin not found in shipped files")
# Release pin for the BTC price line (13 Dec 2026): the real tree pins
# wr33. Synthetic PINS_ROOT trees (the selftest) use their own pins and
# are exempt, like the changed-JS check below.
if not os.environ.get('PINS_ROOT'):
    chk("btcchart wr pin is wr39 (desk pill charts + tlCandleIndices must-fix, 16 Dec 2026) -> wr40 (BTC 4h forming, 23 Dec 2026) -> wr41 (TA S2-5 on BTC 4h, 23 Dec 2026) -> wr50 (share polish fixes, 25 Dec 2026) -> wr51 (TA chips+hover, no squeeze, 26 Dec 2026) -> wr54 (#141 must-fixes, 26 Dec 2026) -> wr55 (share-chart redevelop, 30 Dec 2026) -> wr56 (share-for-X stacked on redevelop, 30 Dec 2026) -> wr57 (share live-review fixes, 30 Dec 2026) -> wr58 (share phone Desk modal header fix, 30 Dec 2026)",
        set(wr) == {'wr58'} and set(wrp) == {'wr58'},        (sorted(wr), sorted(wrp)))

# (4) each *_V constant defined exactly once across shipped JS
defs = {}
for path in shipped_files():
    if not path.endswith('.js'):
        continue
    try:
        text = open(path, encoding='utf-8', errors='replace').read()
    except OSError:
        continue
    for name in VDEF_RE.findall(text):
        defs.setdefault(name, []).append(os.path.relpath(path, ROOT))
for name in ('CMP_V', 'DAILY_V', 'STOCK_V'):
    found = defs.get(name, [])
    chk("%s defined exactly once" % name, len(found) == 1, found)

# (5) a changed JS/CSS file must not keep a pin already served on main.
# A file whose content changed vs main but whose ?v= pin is unchanged
# would reach visitors under the old cached URL — the fix never lands.
# For each shipped .js/.css file changed vs the merge-base with main, compare
# its current pin (from the scan above) with the pin it carried on main
# (git grep on the merge-base tree). A changed file keeping its main pin
# FAILS; a bumped pin, or a new file with no pin on main, passes.
# Skipped when there is no git repo / no main ref — e.g. the synthetic
# PINS_ROOT trees the selftest builds — so the selftest is unaffected.
# (Chief review, early-close chips: index.html kept s6.js?v=p12 while
# s6.js changed, and test_pins passed 84/0 without catching it.)
import subprocess


def _git_out(*args):
    try:
        r = subprocess.run(['git', '-C', ROOT] + list(args),
                           capture_output=True, text=True, timeout=60)
        return r.stdout if r.returncode == 0 else None
    except Exception:
        return None


def _resolve_ref(ref_file, ref):
    # Mirror of the scan's resolution above, for a reference found in ref_file.
    if ref.startswith('/'):
        return os.path.normpath(os.path.join(ROOT, ref.lstrip('/')))
    if ref_file.endswith('.js'):
        cand_script = os.path.normpath(
            os.path.join(os.path.dirname(os.path.join(ROOT, ref_file)), ref))
        cand_root = os.path.normpath(os.path.join(ROOT, ref))
        return cand_script if os.path.exists(cand_script) else cand_root
    return os.path.normpath(
        os.path.join(os.path.dirname(os.path.join(ROOT, ref_file)), ref))


_mb = _git_out('merge-base', 'HEAD', 'origin/main')
if _mb is None:
    _mb = _git_out('merge-base', 'HEAD', 'main')
if _mb is None:
    print("SKIP changed-JS/CSS pin-bump check — no merge-base with main")
else:
    _mb = _mb.strip()
    _changed = _git_out('diff', '--name-only', _mb, '--', '*.js', '*.css') or ''
    _changed_files = []
    for _f in _changed.splitlines():
        _f = _f.strip()
        if not _f or _f.split('/')[0] in SKIP_DIRS:
            continue
        if _f in by_file:
            _changed_files.append(_f)
    for _key in sorted(_changed_files):
        _base = os.path.basename(_key)
        _main_pins = set()
        _refs = _git_out('grep', '-n', '-E',
                         re.escape(_base) + r'\?v=[A-Za-z0-9]+', _mb,
                         '--', '*.html', '*.js', '*.css',
                         ':!tests', ':!handback', ':!proposals', ':!worker')
        if _refs:
            for _line in _refs.splitlines():
                # <tree>:<path>:<lineno>:<content>
                _parts = _line.split(':', 3)
                if len(_parts) < 4:
                    continue
                _ref_file = _parts[1]
                for _ref, _pin in PIN_RE.findall(_parts[3]):
                    if os.path.relpath(_resolve_ref(_ref_file, _ref), ROOT) == _key:
                        _main_pins.add(_pin)
        _cur_pins = set(by_file[_key])
        if not _main_pins:
            chk("pin bumped for changed %s (new file, no pin on main)" % _key,
                True, sorted(_cur_pins))
        else:
            _kept = sorted(_cur_pins & _main_pins)
            chk("pin bumped for changed %s (%s -> %s)" % (
                    _key, ",".join(sorted(_main_pins)), ",".join(sorted(_cur_pins))),
                not _kept,
                ("kept served pin %s" % ",".join(_kept)) if _kept else "")

print("PINS %d checks, %d FAIL" % (n, len(fails)))
sys.exit(1 if fails else 0)
