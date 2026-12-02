#!/usr/bin/env python3
"""Refresh the current month's recap page (recap/YYYY-MM/index.html) and its card in recap/months.js
from history.json, using FINAL closes only (dates listed in btc_provisional are ignored — except
Tiingo-confirmed dates, see tools/tiingo_unstall.py, which count as final: Tiingo confirmed the
published fallback value, Yahoo's final bar is still pending, and the date is still listed as
provisional in the recap note / btc-daily.json so it is never presented as Yahoo-final).

- Only the month of the newest final close is written. Completed months are never rewritten
  (exceptions: when a new month starts, the previous page's "All recaps ->" link becomes "<Month> 2026 ->";
  and a completed month whose closes were healed after it was finalized is rebuilt on the healed values).
- The month's page is "month to date" until its last NYSE trading day has a final close; then it is finalized.
  A month MAY finalize on a Tiingo-confirmed close (Sunil's decision, Nov 2026): the page then says so
  explicitly — the month is final on a Tiingo-confirmed close and Yahoo's final bar is still pending.
- Idempotent: if nothing changes, nothing is written. Writes go to *.tmp, are validated, then moved into place.
- Exit 0 = ok (changed or not), exit 1 = validation failed (nothing written).

usage: recap_gen.py [--history PATH_OR_URL] [--repo DIR] [--dry-run]
"""
import argparse, calendar, datetime as dt, glob, html as _html, json, os, re, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from recap_lib import SL, ledger as _ledger

HOL = {"2026-01-01","2026-01-19","2026-02-16","2026-04-03","2026-05-25","2026-06-19","2026-07-03","2026-09-07","2026-11-26","2026-12-25",
       "2027-01-01","2027-01-18","2027-02-15","2027-03-26","2027-05-31","2027-06-18","2027-07-05","2027-09-06","2027-11-25","2027-12-24",
       "2028-01-17","2028-02-21","2028-04-14","2028-05-29","2028-06-19","2028-07-04","2028-09-04","2028-11-23","2028-12-25"}
BASE = '2025-12-31'
URL = 'https://raw.githubusercontent.com/Schadhaxx/paperstreetbtc/data/history.json'
SITE = 'https://paperstreetbtc.com'

def load(src):
    if re.match(r'https?://', src):
        r = urllib.request.Request(src + ('&' if '?' in src else '?') + 't=%d' % dt.datetime.now().timestamp(), headers={'User-Agent': 'paperstreet-recap'})
        return json.load(urllib.request.urlopen(r, timeout=30))
    return json.load(open(src))

def trading(d): return d.weekday() < 5 and d.isoformat() not in HOL
def next_trading(d):
    d += dt.timedelta(days=1)
    while not trading(d): d += dt.timedelta(days=1)
    return d
nice = lambda d: dt.date.fromisoformat(d).strftime('%b %-d')
nicey = lambda d: dt.date.fromisoformat(d).strftime('%b %-d, %Y')
pc = lambda a, b: (b / a - 1) * 100

def ledger(C, D, strc): return _ledger(C, D, strc)

def sub1(s, pat, rep, flags=0):
    s2, n = re.subn(pat, lambda m: rep, s, count=1, flags=flags)
    if n != 1: raise ValueError('pattern not found: ' + pat[:60])
    return s2

def static_list(mj):
    """Static archive list for recap/index.html #list, built from months.js
    (the same data the JS cards use). One link per month, newest first —
    this is the no-JS fallback; the inline script replaces it with the
    richer BTC/sleeve cards when JS is on."""
    ents = re.findall(r"\{slug:'([^']+)',title:'([^']*)',blurb:'([^']*)'", mj)
    return '\n'.join('<a class="rc" href="%s/index.html"><h2>%s</h2><p>%s</p></a>' % (
        slug, _html.escape(title), _html.escape(blurb)) for slug, title, blurb in ents)

def sitemap_update(cur, month, me, archive_changed):
    """Keep sitemap.xml in sync when a month is added or refreshed (21 Nov 2026):
    the month URL's lastmod is the recap's through date (ME), inserting the
    URL if the month is new; /recap/'s lastmod moves to ME when the archive
    list changed. All other entries are untouched."""
    s = cur
    url = SITE + '/recap/' + month + '/'
    pat = re.compile(r'(<loc>' + re.escape(url) + r'</loc>\n    <lastmod>)[^<]*(</lastmod>)')
    if pat.search(s):
        s = pat.sub(lambda mm: mm.group(1) + me + mm.group(2), s, count=1)
    else:
        s = s.replace('</urlset>', '  <url>\n    <loc>' + url + '</loc>\n    <lastmod>' + me + '</lastmod>\n  </url>\n</urlset>', 1)
    if archive_changed:
        pat2 = re.compile(r'(<loc>' + re.escape(SITE + '/recap/') + r'</loc>\n    <lastmod>)[^<]*(</lastmod>)')
        s = pat2.sub(lambda mm: mm.group(1) + me + mm.group(2), s, count=1)
    return s

def stale_finalized(H):
    """Finalized month pages whose embedded closes no longer match history.json's
    FINAL closes (or whose BTC differs from btc-daily.json) through the page's own
    through date, e.g. after a provisional (fallback) close was healed to Yahoo's
    final bar AFTER the month was finalized (Nov 30 2026: 59539.50 -> 59535.66).
    Returns [(month, ME, first bad dates)]."""
    prov = set(H.get('btc_provisional') or []); tf = set(H.get('tiingo_final') or {})
    C = {d: v for d, v in H['closes'].items() if d not in prov or d in tf}
    B = dict(json.load(open('assets/data/btc-daily.json'))['d']); out = []
    for pf in sorted(glob.glob('recap/20[0-9][0-9]-[0-9][0-9]/index.html')):
        s = open(pf).read()
        if 'month to date' in s.split('</title>')[0]: continue
        mm = re.search(r"const ME='([\d-]+)'", s); cm = re.search(r'const CL=(\{.*?\}\}),', s, re.S)
        if not mm or not cm: continue
        me = mm.group(1); cl = json.loads(cm.group(1))
        bad = [d for d in sorted(C) if d <= me and (d not in cl or any(abs(cl[d][k] - C[d][k]) > 1e-6 for k in cl[d] if k in C[d])
                                                    or (d in B and abs(cl[d]['BTC'] - B[d]) > 0.01))]
        if bad: out.append((pf.split('/')[1], me, bad))
    return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--history', default=URL); ap.add_argument('--repo', default='.'); ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args(); os.chdir(a.repo)
    H = load(a.history)
    # Heal pass: a finalized month is rebuilt (same code, history cut at its own
    # through date) only when its data went stale; otherwise it is never touched.
    for m_, me_, bad_ in stale_finalized(H):
        print(f'{m_} is finalized but its closes differ from history.json/btc-daily.json on {bad_[:3]} (healed close); rebuilding it through {me_}')
        rc_ = build(a, dict(H, closes={d: v for d, v in H['closes'].items() if d <= me_}), heal=True)
        if rc_: return rc_
    return build(a, H)

def build(a, H, heal=False):
    prov = set(H.get('btc_provisional') or [])
    tf = set(H.get('tiingo_final') or {})   # Tiingo-confirmed (Yahoo's final bar pending): final for the recap, still provisional in the note
    C = {d: v for d, v in H['closes'].items() if d not in prov or d in tf}; D = sorted(C); LASTF = D[-1]
    m = LASTF[:7]; y, mo = map(int, m.split('-')); full = calendar.month_name[mo]
    pfile = f'recap/{m}/index.html'
    final = next_trading(dt.date.fromisoformat(LASTF)).month != mo
    prev_m = (dt.date(y, mo, 1) - dt.timedelta(days=1)).strftime('%Y-%m')
    if os.path.exists(pfile):
        cur = open(pfile).read()
        if 'month to date' not in cur.split('</title>')[0] and not heal:
            print(f'{m} already finalized; nothing to do'); return 0
        mme = re.search(r"const ME='([\d-]+)'", cur).group(1)
        if mme > LASTF:
            print(f'{m} page is through {mme}, which is not a final close yet; rebuilding it on the newest final close {LASTF}')
        src = cur; new_month = False
    else:
        src = open(f'recap/{prev_m}/index.html').read(); new_month = True
    # data
    ledjs = open('assets/js/ledger.js').read()
    strc = [(x, z, float(w)) for _, x, z, w in re.findall(r"\['(\d{4}-\d\d-\d\d)',\s*'(\d{4}-\d\d-\d\d)',\s*'(\d{4}-\d\d-\d\d)',\s*([\d.]+)\]", ledjs)]
    if not strc:  # fallback: page's own ledger constants
        strc = [(x, z, float(w)) for x, z, w in re.findall(r"\['(\d{4}-\d\d-\d\d)','(\d{4}-\d\d-\d\d)',([\d.]+)\]", src)]
    VAL, EV = ledger(C, D, strc)
    ME = LASTF; pm_cal = (dt.date(y, mo, 1) - dt.timedelta(days=1)).isoformat(); PM = max(d for d in D if d <= pm_cal)
    B = {k: v for k, v in json.load(open('assets/data/btc-daily.json'))['d']}
    BPROV = set(json.load(open('assets/data/btc-daily.json')).get('provisional') or [])   # v10: fallback-source dates, re-synced to Yahoo's final bar later
    for d in D:
        if d not in B: B[d] = C[d]['BTC']
    bdays = sorted(k for k in B if k.startswith(m) and k <= (f'{m}-{calendar.monthrange(y, mo)[1]:02d}' if final else ME))
    bopen = max(k for k in B if k <= pm_cal); bo, bc = B[bopen], B[bdays[-1]]; hi = max(bdays, key=B.get); lo = min(bdays, key=B.get); chg = pc(bo, bc)
    ndays = (dt.date.fromisoformat(bdays[-1]) - dt.date(y, mo, 1)).days + 1
    title = f'{full} {y}' + ('' if final else f' (month to date, through {nicey(ME)})')
    s = src
    s = sub1(s, r'<title>[^<]*</title>', f'<title>{title} Recap · Paperstreet BTC</title>')
    # self-canonical (26 Nov 2026): every month page points at its own directory URL,
    # so /recap/YYYY-MM/ and /recap/YYYY-MM/index.html are not two pages to Google.
    # Insert after <title> if missing (old pages, new-month clone); correct it if
    # the clone carried the previous month's URL.
    canon = f'<link rel="canonical" href="{SITE}/recap/{m}/">'
    if 'rel="canonical"' in s:
        s = sub1(s, r'<link rel="canonical" href="[^"]*">', canon)
    else:
        s = s.replace('</title>', '</title>\n' + canon, 1)
    s = sub1(s, r'<h1>[^<]*</h1>', f'<h1>{title}</h1>')
    s = sub1(s, r'(<p class="sub">)How the four sleeves did in [A-Za-z]+ against spot BTC, (?:latest|month-end) close [A-Za-z]+ \d+, \d{4}\.',
             f'<p class="sub">How the four sleeves did in {full} against spot BTC, {"month-end" if final else "latest"} close {nicey(ME)}.')
    days_txt = (f'all {ndays} calendar days{"" if final else " so far"} incl. weekends' if len(bdays) == ndays
                else f'{len(bdays)} daily closes; weekend closes after {nice(max(k for k in B if k <= ME and k in dict(json.load(open("assets/data/btc-daily.json"))["d"])))} not yet in the site history')
    card = ('<section><h2>Bitcoin in %s</h2><div class="card"><div style="overflow-x:auto"><table class="btcm">'
            '<tr><th>Open (%s close)</th><th>Close (%s)</th><th>Change</th><th>High close (in %s)</th><th>Low close (in %s)</th></tr>'
            '<tr><td>$%s</td><td>$%s</td><td class="%s">%+.2f%%</td><td>$%s · %s</td><td>$%s · %s</td></tr></table></div>'
            '<p class="note">BTC-USD daily closes (UTC day, %s) from the site\'s BTC history (Yahoo Finance). High/low are the highest and lowest daily closes, not intraday extremes.%s</p></div>'
            '<div class="card" style="margin-top:16px"><h3>Bitcoin daily closes</h3><div class="chartbox" style="height:260px"><canvas id="recapChart" style="width:100%%;height:100%%;display:block"></canvas></div>'
            '<p class="note">Daily closes %s → %s, from the site\'s BTC history (Yahoo Finance).</p></div></section>\n') % (
        full + ('' if final else ' (to date)'), nicey(bopen) if mo == 1 else nice(bopen), nice(bdays[-1]), full, full, f'{bo:,.2f}', f'{bc:,.2f}', 'pos' if chg >= 0 else 'neg', chg,
        f'{B[hi]:,.2f}', nice(hi) + (' (provisional)' if hi in BPROV or hi in tf else ''), f'{B[lo]:,.2f}', nice(lo) + (' (provisional)' if lo in BPROV or lo in tf else ''), days_txt,
        ('' if final else f' Static snapshot through {nicey(bdays[-1])}; the month is not complete.') +
        ((' Provisional (fallback source until Yahoo\'s final bar arrives): ' + ', '.join(nice(x) for x in sorted(BPROV) if x in bdays and x not in tf) + '.') if any(x in bdays and x not in tf for x in BPROV) else '') +
        ((' Tiingo-confirmed (Yahoo\'s final bar pending): ' + ', '.join(nice(x) for x in sorted(tf) if x in bdays) + '.') if any(x in bdays for x in tf) else '') +
        ((' This month is final on a Tiingo-confirmed close; Yahoo\'s final bar is still pending.') if final and ME in tf else ''), nice(PM), nice(ME))
    s = sub1(s, r'<section><h2>Bitcoin in .*?</section>\n(?=<section><h2>Sleeves vs spot BTC</h2>)', card, re.S)
    s = sub1(s, r'<p class="note" style="margin-bottom:12px">Month = [^<]*',
             f'<p class="note" style="margin-bottom:12px">Month = {nicey(PM) if PM < "2026-01-01" else nice(PM)} → {nice(ME)} close. YTD = Dec 31, 2025 → {nice(ME)} close.')
    s = sub1(s, r'STRC dividends paid in [A-Za-z]+(?: \(to date\))?', f'STRC dividends paid in {full}' + ('' if final else ' (to date)'))
    s = re.sub(r'<span>[A-Z][a-z]+(?: MTD)?</span>', f'<span>{full}{"" if final else " MTD"}</span>', s)
    s = sub1(s, r'through \d{4}-\d\d-\d\d; live BTC', f'through {ME}; live BTC')
    cl = {d: {k: C[d][k] for k in ['BTC', 'MSTR', 'STRC', 'TSLA', 'PLTR', 'GLD']} for d in D}
    s = sub1(s, r'const CL=\{.*?\}\},', 'const CL=' + json.dumps(cl, separators=(',', ':')) + ',', re.S)
    s = sub1(s, r"const ME='[\d-]+',PM='[\d-]+';", f"const ME='{ME}',PM='{PM}';")
    if 'recap-chart.js' not in s:  # chart script loads after the inline CL script (enhancements 5); new months inherit it from the previous page
        anchor = '</script><a href="../../index.html" style="position:fixed'
        if anchor in s:
            s = s.replace(anchor, '</script><script src="../../assets/js/recap-chart.js?v=rcp1"></script><a href="../../index.html" style="position:fixed', 1)
    s = sub1(s, r"e\.payD>='\d{4}-\d\d-01'", f"e.payD>='{m}-01'")
    pfull = calendar.month_name[int(prev_m[5:])]
    if not heal: s = sub1(s, r'<nav class="pn"[^>]*>.*?</nav>', f'<nav class="pn" style="display:flex;justify-content:space-between;gap:12px;margin:24px 0 8px;font-weight:600"><a href="../{prev_m}/index.html">← {pfull} {prev_m[:4]}</a><a href="../index.html">All recaps →</a></nav>', re.S)
    # months.js card
    best = None; sl = []
    for k, (n, _, _) in SL.items():
        mm, yy = pc(VAL[k][PM], VAL[k][ME]), pc(VAL[k][BASE], VAL[k][ME]); sl.append((n, mm, yy))
        if best is None or mm > best[1]: best = (n, mm)
    ent = "  {slug:'%s',title:'%s',blurb:'%s led with %+.2f%% for the %s; sleeves vs spot BTC, STRC dividends.',btc:{open:%.2f,close:%.2f,chg:%.2f,hi:%.2f,hid:'%s',lo:%.2f,lod:'%s'},sl:[%s]}" % (
        m, title, best[0], best[1], 'month' if final else 'month to date', bo, bc, chg, B[hi], hi, B[lo], lo, ','.join("{n:'%s',m:%.2f,y:%.2f}" % x for x in sl))
    mj = open('recap/months.js').read()
    if re.search(r"^  \{slug:'%s'.*$" % m, mj, re.M): mj2 = re.sub(r"^  \{slug:'%s'.*?(?=,?\n)" % m, lambda _: ent, mj, count=1, flags=re.M)
    else: mj2 = mj.replace('window.RECAP_MONTHS=[\n', 'window.RECAP_MONTHS=[\n' + ent + ',\n', 1)
    # validate
    err = []
    if 'pollPX(' not in s or 'assets/js/et.js' not in s: err.append('live ticker / et.js missing')
    if 'recap-chart.js' not in s: err.append('recap chart script missing')
    if '<canvas id="recapChart"' not in s: err.append('recap chart canvas missing')
    if 'NaN' in s or 'undefined' in s.split('<script>')[0] or 'NaN' in ent: err.append('NaN/undefined in output')
    if not (0.5 * len(src) < len(s) < 2 * len(src)): err.append('page size out of range')
    if f"const ME='{ME}'" not in s or ME != LASTF: err.append('through date mismatch')
    if f'<link rel="canonical" href="{SITE}/recap/{m}/">' not in s: err.append('self-canonical missing/wrong')
    if mj2.count('{slug:') != mj.count('{slug:') + (1 if new_month else 0): err.append('months.js entry count wrong')
    for txt in (s,):
        if txt.count('<html') != 1 or txt.count('</html>') != 1: err.append('html not well-formed')
    if err: print('VALIDATION FAILED:', err); return 1
    writes = {}
    if s != (open(pfile).read() if os.path.exists(pfile) else None): writes[pfile] = s
    if mj2 != mj: writes['recap/months.js'] = mj2
    if new_month:  # link the previous page forward (nav only)
        pp = f'recap/{prev_m}/index.html'; ps = open(pp).read()
        ps2 = ps.replace('<a href="../index.html">All recaps →</a></nav>', f'<a href="../{m}/index.html">{full} {y} →</a></nav>', 1)
        if ps2 != ps: writes[pp] = ps2
    # keep sitemap.xml + the archive's static list in sync (21 Nov 2026)
    sm = open('sitemap.xml').read()
    sm2 = sm if heal else sitemap_update(sm, m, ME, mj2 != mj)   # heal rebuild: same month, same through date; nav + sitemap stay as they are
    if sm2 != sm: writes['sitemap.xml'] = sm2
    if mj2 != mj:  # archive list changed: rewrite the static #list from the same data
        ai = open('recap/index.html').read()
        ai2, n = re.subn(r'(<div id="list">).*?(</div>)', lambda mm: mm.group(1) + '\n' + static_list(mj2) + '\n' + mm.group(2), ai, count=1, flags=re.S)
        if n != 1: raise ValueError('recap #list not found')
        if ai2 != ai: writes['recap/index.html'] = ai2
    if not writes: print(f'{m}: up to date (through {ME}{", final" if final else ""})'); return 0
    if a.dry_run: print('would write', list(writes)); return 0
    for f, txt in writes.items():
        os.makedirs(os.path.dirname(f) or '.', exist_ok=True); open(f + '.tmp', 'w').write(txt)
    for f in writes: os.replace(f + '.tmp', f)
    print(f'{m}: wrote {list(writes)} (through {ME}{", FINAL" if final else ", month to date"}; best {best[0]} {best[1]:+.2f}%)')
    return 0

if __name__ == '__main__':
    try: sys.exit(main())
    except Exception as e:
        print('RECAP GENERATION FAILED (nothing written):', type(e).__name__, e); sys.exit(1)
