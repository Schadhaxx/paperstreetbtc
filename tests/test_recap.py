#!/usr/bin/env python3
"""Static recap checks (no browser). Each recap is validated against the 'through' date the page itself states.
usage: python3 tests/test_recap.py [--history PATH_OR_URL] [--repo DIR]   exit 0 = all pass"""
import argparse, json, os, re, sys, calendar, datetime as dt, shutil, subprocess, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
from recap_lib import SL, META_FROM, ledger, strc_from_ledger, expected_months, page_dates, pc, fetch_json, with_meta, meta_divs_from_ledger
ap = argparse.ArgumentParser(); ap.add_argument('--history', default='https://raw.githubusercontent.com/Schadhaxx/paperstreetbtc/data/history.json'); ap.add_argument('--repo', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
a = ap.parse_args(); os.chdir(a.repo)
H = fetch_json(a.history) if a.history.startswith('http') else json.load(open(a.history))
C = H['closes']; D = sorted(C); prov = H.get('btc_provisional') or []
tf = set(H.get('tiingo_final') or {})   # S2: a Tiingo-confirmed date counts as final (Yahoo's final bar pending)
LEDJS = open('assets/js/ledger.js').read()
if D[-1] > META_FROM: C = with_meta(C, a.history)
VAL, EV = ledger(C, D, strc_from_ledger(LEDJS), meta_divs_from_ledger(LEDJS))
BD = dict(json.load(open('assets/data/btc-daily.json'))['d']); BD_RAW = dict(BD)
for d in D: BD.setdefault(d, C[d]['BTC'])
num = lambda s: float(re.sub(r'[^\d.\-]', '', s.replace('−', '-')))
R = []
def chk(name, ok, detail=''): R.append((name, bool(ok), detail))
months = expected_months(C, prov, tf)
mj = open('recap/months.js').read()
ents = {m: e for m, e in re.findall(r"^  (\{slug:'(\d{4}-\d\d)'.*?\})(?=,?\n)", mj, re.M) and [(x[1], x[0]) for x in re.findall(r"^  (\{slug:'(\d{4}-\d\d)'.*?\})(?=,?\n)", mj, re.M)]}
chk('months.js lists exactly the expected months %s..%s (%d)' % (months[0], months[-1], len(months)), sorted(ents) == months, sorted(ents))
for m in months:
    f = f'recap/{m}/index.html'
    if not os.path.exists(f): chk(f'{m} page exists', False); continue
    s = open(f).read(); ME, PM, mtd = page_dates(s)
    y, mo = map(int, m.split('-')); mend = f'{m}-{calendar.monthrange(y, mo)[1]:02d}'
    YB = max(d for d in D if d <= f'{y - 1}-12-31')  # §6: the year's return is vs the prior year-end, not the launch base
    pend = (dt.date(y, mo, 1) - dt.timedelta(days=1)).isoformat()
    chk(f'{m} through date {ME} is a history close', ME in C)
    chk(f'{m} through date inside month', ME.startswith(m))
    chk(f'{m} BTC table headers say High/Low close (in Month)', bool(re.search(r'<th>High close \(in (\w+)\)</th><th>Low close \(in \1\)</th>', s)))
    btc_i = s.index('<h2>Bitcoin in'); slv_i = s.index('<h2>Sleeves vs spot BTC</h2>')
    chk(f'{m} monthly chart canvas inside the Bitcoin section', btc_i < s.index('<canvas id="recapChart"') < slv_i)
    chk(f'{m} monthly chart script loaded with one pin', len(set(re.findall(r'assets/js/recap-chart\.js\?v=([A-Za-z0-9_-]+)', s))) == 1)
    chk(f'{m} live ticker (pollPX) and et.js present', 'pollPX(' in s and 'assets/js/et.js' in s)
    chk(f'{m} self-canonical https://paperstreetbtc.com/recap/{m}/', f'<link rel="canonical" href="https://paperstreetbtc.com/recap/{m}/">' in s)
    chk(f'{m} through date {ME} is a FINAL close (not provisional, or Tiingo-confirmed)', ME not in prov or ME in tf)
    nav = re.search(r'<nav class="pn"[^>]*>(.*?)</nav>', s, re.S).group(1)
    i = months.index(m); nxt = months[i + 1] if i + 1 < len(months) else None
    chk(f'{m} next link -> ' + (nxt or 'All recaps'), (f'href="../{nxt}/index.html"' in nav) if nxt else ('href="../index.html">All recaps' in nav), nav[-120:])
    if i > 0: chk(f'{m} previous link -> {months[i-1]}', f'href="../{months[i-1]}/index.html"' in nav)
    if mtd: chk(f'{m} only the newest month may be month-to-date', m == months[-1])
    else: chk(f'{m} completed month ends on last session {max(d for d in D if d <= mend)}', ME == max(d for d in D if d <= mend))
    if mtd: chk(f'{m} title states through {ME}', dt.date.fromisoformat(ME).strftime('%b %-d, %Y') in s.split('</title>')[0])
    chk(f'{m} PM is last session of previous month', PM == max(d for d in D if d <= pend))
    cl = json.loads(re.search(r'const CL=(\{.*?\}\}),', s, re.S).group(1))
    bad = [d for d in D if d <= ME and (d not in cl or any(abs(cl[d][k] - C[d][k]) > 1e-6 for k in cl[d]))]
    chk(f'{m} embedded closes match history through {ME}', not bad, bad[:3])
    if y >= 2027:
        chk(f'{m} embeds META closes and the regime ledger', all('META' in cl[d] for d in cl if d >= META_FROM) and 'const RG=' in s)
    else:
        chk(f'{m} 2026 page carries no META closes', not any('META' in r for r in cl.values()))
    xb = [(d, cl[d]['BTC'], BD_RAW[d]) for d in cl if d in BD_RAW and d <= ME and abs(cl[d]['BTC'] - BD_RAW[d]) > 0.01]   # btc-daily is rounded to cents
    chk(f'{m} card BTC closes agree with the BTC table (btc-daily.json) (P5: one canonical value)', not xb, xb[:3])
    cells = re.search(r'<table class="btcm">.*?</tr><tr>(.*?)</tr>', s).group(1)
    td = re.findall(r'<td[^>]*>(.*?)</td>', cells)
    days = sorted(d for d in BD if d.startswith(m) and (d <= ME if mtd else d <= mend))
    bo = BD[max(d for d in BD if d <= pend)]
    exp = [bo, BD[days[-1]], pc(bo, BD[days[-1]]), max(BD[d] for d in days), min(BD[d] for d in days)]
    got = [num(td[0]), num(td[1]), num(td[2]), num(td[3].split('·')[0]), num(td[4].split('·')[0])]
    for lab, e, g in zip(['open', 'close', 'change %', 'high', 'low'], exp, got): chk(f'{m} BTC table {lab}', abs(e - g) <= 0.006, (e, g))
    e = ents.get(m, '')
    for k, (n, _, _) in SL.items():
        mm = re.search(r"\{n:'%s',m:(-?[\d.]+),y:(-?[\d.]+)\}" % re.escape(n), e)
        chk(f'{m} index card {n} month %', mm and abs(float(mm.group(1)) - pc(VAL[k][PM], VAL[k][ME])) <= 0.006)
        chk(f'{m} index card {n} year %', mm and abs(float(mm.group(2)) - pc(VAL[k][YB], VAL[k][ME])) <= 0.006)
    chk(f'{m} note states the year base (Dec 31, {y - 1})', f'YTD = Dec 31, {y - 1} → ' in s)
    chk(f'{m} no NaN/undefined', 'NaN' not in s and 'NaN' not in e)
yp_hist = a.history if a.history.startswith('http') else os.path.abspath(a.history)
yp_root = os.path.abspath('.')
def yp_stage(final):
    d = tempfile.mkdtemp(prefix='year-page-gate-')
    shutil.copytree(yp_root, d, dirs_exist_ok=True, ignore=shutil.ignore_patterns('.git'))
    shutil.rmtree(os.path.join(d, 'recap', '2026'), ignore_errors=True)
    mjf = os.path.join(d, 'recap', 'months.js')
    open(mjf, 'w').write(open(mjf).read().split('\n\n// Year summaries')[0] + '\n')
    smf = os.path.join(d, 'sitemap.xml')
    open(smf, 'w').write(re.sub(r'\s*<url>\s*<loc>[^<]*/recap/2026/</loc>.*?</url>', '', open(smf).read(), flags=re.S))
    dec = os.path.join(d, 'recap', '2026-12', 'index.html')
    t = open(dec).read()
    head, sep, tail = t.partition('</title>')
    if final:
        open(dec, 'w').write(head.replace('month to date, ', '') + sep + tail)
    else:
        head = re.sub(r'<title>December 2026(?: \(month to date[^)]*\))? Recap',
                      '<title>December 2026 (month to date, through Dec 30, 2026) Recap', head)
        open(dec, 'w').write(head + sep + tail)
        mh = dict(H, closes={x: v for x, v in H['closes'].items() if x <= '2026-12-30'})
        for k in ('btc_provisional', 'tiingo_final'):
            if isinstance(mh.get(k), list): mh[k] = [x for x in mh[k] if x <= '2026-12-30']
        json.dump(mh, open(os.path.join(d, '.yp-history.json'), 'w'))
    return d
def yp_run(d, *extra, hist=None):
    return subprocess.run([sys.executable, os.path.join(yp_root, 'tools', 'recap_gen.py'), '--history', hist or yp_hist, '--repo', d, *extra], capture_output=True, text=True)
def yp_snap(d):
    out = {}
    for base in ('recap', 'sitemap.xml'):
        pth = os.path.join(d, base)
        if os.path.isfile(pth): out[base] = open(pth, 'rb').read(); continue
        for root, _, files in os.walk(pth):
            for f in files:
                fp = os.path.join(root, f); out[os.path.relpath(fp, d)] = open(fp, 'rb').read()
    return out
yp_dirs = []
if os.path.exists('recap/2026-12/index.html'):
    try:
      d = yp_stage(True); yp_dirs.append(d)
      before = yp_snap(d)
      due = 'month to date' not in open(os.path.join(d, 'recap', '2026-12', 'index.html')).read().split('</title>')[0]
      p0 = yp_run(d)
      after = yp_snap(d)
      chk('year page gate: staged December 2026 page reads as finalized', due)
      chk('year page gate: default run exits 0 when December is finalized', p0.returncode == 0, (p0.returncode, p0.stdout, p0.stderr))
      chk('year page gate: default run does not write recap/2026/index.html', not os.path.exists(os.path.join(d, 'recap', '2026', 'index.html')))
      chk('year page gate: default run logs the hold', 'recap/2026/index.html held pending explicit --allow-year-page approval' in p0.stdout, p0.stdout)
      chk('year page gate: default run leaves monthly recap, months.js and sitemap unchanged', before == after, sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k)))
      p1 = yp_run(d, '--allow-year-page')
      yp = os.path.join(d, 'recap', '2026', 'index.html')
      chk('year page gate: --allow-year-page exits 0', p1.returncode == 0, (p1.returncode, p1.stdout, p1.stderr))
      chk('year page gate: --allow-year-page builds recap/2026/index.html', os.path.exists(yp) and '<title>2026 in Review · Paperstreet BTC</title>' in open(yp).read(), p1.stdout)
      chk('year page gate: approved build leaves the December page unchanged', open(os.path.join(d, 'recap', '2026-12', 'index.html'), 'rb').read() == before['recap/2026-12/index.html'])
      d2 = yp_stage(False); yp_dirs.append(d2)
      p2 = yp_run(d2, hist=os.path.join(d2, '.yp-history.json'))
      chk('year page gate: December still month to date writes no year page and logs no hold', p2.returncode == 0 and not os.path.exists(os.path.join(d2, 'recap', '2026', 'index.html')) and 'held pending' not in p2.stdout, (p2.returncode, p2.stdout))
    finally:
        for d in yp_dirs: shutil.rmtree(d, ignore_errors=True)
fails = [r for r in R if not r[1]]
for r in R: print('PASS' if r[1] else 'FAIL', r[0], '' if r[1] else r[2])
print('RECAP STATIC CHECKS', len(R), 'FAIL', len(fails))
sys.exit(1 if fails else 0)
