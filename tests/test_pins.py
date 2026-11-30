#!/usr/bin/env python3
"""Automated version-pin check (INFRA item 4).

Pins (?v=...) are hand-managed and have collided before (a bumped file
served under the old pin, or two pins for the same file). This test
scans every shipped file (*.html, *.js, *.css — outside tests/,
handback/, proposals/, worker/) and asserts:

1. One pin value per referenced file: every reference to the same file
   (by basename) carries the same ?v= value. The invariant is PER FILE,
   not per prefix — the et/cr prefixes are shared across different
   files (et.js et2, s5.js et4, compare.js et36; nav.css cr030, ui5.js
   cr015), so grouping by prefix would false-positive.
2. Loader/panel pairs match: btcchart.js and btcchart-panel.js share
   the same wr pin (the panel is lazy-loaded by the loader's pin).
3. Every referenced file exists (resolved relative to the referencing
   file; root-relative /assets/... resolved against the repo root).
   A pin pointing at a missing file is a broken reference, not a bump.
4. Each *_V date-pin constant (CMP_V, DAILY_V, STOCK_V) is defined
   exactly once across the shipped JS (definitions, not uses).

No live pin values are changed by this test — it only reads.
Usage: python3 tests/test_pins.py
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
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
by_file = {}   # basename -> {pin: [referencing files]}
by_path = {}   # basename -> set of resolved paths
for path in shipped_files():
    try:
        text = open(path, encoding='utf-8', errors='replace').read()
    except OSError:
        continue
    rel = os.path.relpath(path, ROOT)
    for ref, pin in PIN_RE.findall(text):
        if ref.startswith(('http://', 'https://', '//')):
            continue
        base = os.path.basename(ref)
        by_file.setdefault(base, {}).setdefault(pin, []).append(rel)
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
        by_path.setdefault(base, set()).add(resolved)

for base in sorted(by_file):
    pins = by_file[base]
    chk("one pin for %s (%s)" % (base, ", ".join(sorted(pins))),
        len(pins) == 1, {p: sorted(set(r))[:3] for p, r in pins.items()})
    for resolved in sorted(by_path.get(base, ())):
        chk("%s exists (%s)" % (base, os.path.relpath(resolved, ROOT)),
            os.path.exists(resolved), resolved)

# (2) loader/panel pairs match
wr = by_file.get('btcchart.js', {})
wrp = by_file.get('btcchart-panel.js', {})
if wr and wrp:
    chk("btcchart.js and btcchart-panel.js share one wr pin",
        set(wr) == set(wrp) and len(wr) == 1,
        (sorted(wr), sorted(wrp)))
else:
    chk("btcchart.js and btcchart-panel.js share one wr pin", False,
        "loader/panel pin not found in shipped files")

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

print("PINS %d checks, %d FAIL" % (n, len(fails)))
sys.exit(1 if fails else 0)
