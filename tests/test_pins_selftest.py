#!/usr/bin/env python3
"""Self-test for tests/test_pins.py (r1 review fix c: pins keyed by full path).

Builds tiny synthetic site trees and runs the real pin check against them
(PINS_ROOT), proving the check is keyed by resolved path, not basename:
  A. two DIFFERENT files with the same basename and different pins -> PASS
     (a basename key would false-positive here)
  B. one file referenced as ../x and /x with the same pin -> PASS (one key)
  C. the SAME path referenced with two pins -> FAIL (caught)
  D. a pin pointing at a missing file -> FAIL (caught)
  E. loader/panel pins differ -> FAIL (caught)
Usage: python3 tests/test_pins_selftest.py
"""
import os, subprocess, sys, tempfile, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
PINS = os.path.join(HERE, 'test_pins.py')
n = 0
fails = []

def tree(files):
    root = tempfile.mkdtemp(prefix='pinself-')
    for rel, txt in files.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'w').write(txt)
    return root

def run(files):
    root = tree(files)
    try:
        r = subprocess.run([sys.executable, PINS], env=dict(os.environ, PINS_ROOT=root), capture_output=True, text=True)
        return r.returncode, r.stdout
    finally:
        shutil.rmtree(root)

def chk(name, ok, info=''):
    global n
    n += 1
    if ok:
        print('PASS ' + name)
    else:
        print('FAIL ' + name + ' ' + str(info)[:300])
        fails.append(name)

BASE = {'assets/js/btcchart.js': '', 'assets/js/btcchart-panel.js': '',
        'assets/js/consts.js': 'var CMP_V=1;var DAILY_V=1;var STOCK_V=1;'}
LOADER = '<script src="/assets/js/btcchart.js?v=wr1"></script><script src="/assets/js/btcchart-panel.js?v=wr1"></script>'

# A: same basename, two different files, different pins
rc, out = run(dict(BASE, **{'assets/js/util.js': '', 'clock/util.js': '',
    'index.html': LOADER + '<script src="assets/js/util.js?v=a1"></script>',
    'clock/index.html': '<script src="util.js?v=c9"></script>'}))
chk('A: same basename in two dirs with different pins passes (path-keyed)', rc == 0, out)
chk('A: both paths reported separately', 'one pin for assets/js/util.js (a1)' in out and 'one pin for clock/util.js (c9)' in out, out)

# B: one file, two spellings, same pin
rc, out = run(dict(BASE, **{'clock/index.html': '<script src="../assets/js/btcchart.js?v=wr1"></script><script src="/assets/js/btcchart-panel.js?v=wr1"></script>',
    'index.html': LOADER}))
chk('B: ../x and /x spellings collapse to one key and pass', rc == 0 and out.count('one pin for assets/js/btcchart.js') == 1, out)

# C: same path, two pins
rc, out = run(dict(BASE, **{'index.html': LOADER, 'clock/index.html': '<script src="../assets/js/btcchart.js?v=wr2"></script>'}))
chk('C: same path with two pins fails', rc == 1 and 'FAIL one pin for assets/js/btcchart.js' in out, out)

# D: pin on a missing file
rc, out = run(dict(BASE, **{'index.html': LOADER + '<script src="/assets/js/gone.js?v=g1"></script>'}))
chk('D: pin on a missing file fails', rc == 1 and 'FAIL assets/js/gone.js exists' in out, out)

# E: loader/panel pair mismatch
rc, out = run(dict(BASE, **{'index.html': '<script src="/assets/js/btcchart.js?v=wr1"></script><script src="/assets/js/btcchart-panel.js?v=wr2"></script>'}))
chk('E: loader/panel pin mismatch fails', rc == 1 and 'FAIL btcchart.js and btcchart-panel.js share one wr pin' in out, out)

print('PINS SELFTEST %d checks, %d FAIL' % (n, len(fails)))
sys.exit(1 if fails else 0)
