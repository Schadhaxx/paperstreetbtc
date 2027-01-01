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

usage: recap_gen.py [--history PATH_OR_URL] [--repo DIR] [--dry-run] [--allow-year-page]
"""
import argparse, calendar, datetime as dt, glob, html as _html, json, os, re, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from recap_lib import SL, REGIMES, META_FROM, with_meta, meta_divs_from_ledger, ledger as _ledger

HOL = {"2026-01-01","2026-01-19","2026-02-16","2026-04-03","2026-05-25","2026-06-19","2026-07-03","2026-09-07","2026-11-26","2026-12-25",
       "2027-01-01","2027-01-18","2027-02-15","2027-03-26","2027-05-31","2027-06-18","2027-07-05","2027-09-06","2027-11-25","2027-12-24",
       "2028-01-17","2028-02-21","2028-04-14","2028-05-29","2028-06-19","2028-07-04","2028-09-04","2028-11-23","2028-12-25"}
BASE = '2025-12-31'  # launch base (the $100,000 start); the funding base in recap_lib.py stays as-is
def year_base(D, year):
    """The year base for a recap of `year` (§6): the last session on
    or before 31 Dec of (year - 1). In 2026 that is the launch base
    (2025-12-31); from 2027 it is the prior year-end. D is the
    sorted list of final-close dates. Past-year months are frozen,
    so each month's YTD is its own year's."""
    cutoff = f'{year - 1}-12-31'
    yb = max((d for d in D if d <= cutoff), default=None)
    return yb if yb is not None else BASE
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

def ledger(C, D, strc, meta_divs=None): return _ledger(C, D, strc, meta_divs)

OLD_LOOP = (" const evs=L.strc.map(([ex,pay,amt])=>({ex:firstOn(ex),pay:firstOn(pay),payS:pay,amt})).filter(e=>e.ex&&e.ex<=LAST);\n"
            " for(const d of D){for(const e of evs){if(e.ex===d){e.cash=h.STRC*e.amt;e.sh=h.STRC;rec.push(e)}}\n"
            "  rec=rec.filter(e=>{if(e.pay&&e.pay===d){e.buys={};for(const a in s.div){const q=e.cash*s.div[a]/CL[d][a];h[a]=(h[a]||0)+q;e.buys[a]=q}EV.push({k,...e,payD:d});return false}return true});\n"
            "  let t=rec.reduce((x,e)=>x+e.cash,0);for(const a in h)t+=h[a]*CL[d][a];v[d]=t}VAL[k]=v}")
NEW_LOOP = (" const G=RG[k],evs=L.strc.map(([ex,pay,amt])=>({ex:firstOn(ex),pay:firstOn(pay),payS:pay,amt})).concat(G?MD.filter(m=>m.ex>G.effective).map(m=>({ex:firstOn(m.ex),pay:firstOn(m.pay),payS:m.pay,amt:m.amt,src:'META'})):[]).filter(e=>e.ex&&e.ex<=LAST);let dv=s.div;\n"
            " for(const d of D){for(const e of evs){if(e.ex===d){e.sh=h[e.src||'STRC'];e.cash=e.sh*e.amt;rec.push(e)}}\n"
            "  rec=rec.filter(e=>{if(e.pay&&e.pay===d){e.buys={};for(const a in dv){const q=e.cash*dv[a]/CL[d][a];h[a]=(h[a]||0)+q;e.buys[a]=q}if(!e.src)EV.push({k,...e,payD:d});return false}return true});\n"
            "  let t=rec.reduce((x,e)=>x+e.cash,0);for(const a in h)t+=h[a]*CL[d][a];v[d]=t;\n"
            "  if(G&&d===G.effective){let st=0;for(const a in h){st+=h[a]*CL[d][a];delete h[a]}for(const a in G.target)h[a]=st*G.target[a]/CL[d][a];dv=G.div}}VAL[k]=v}")

def regime_loop(s, meta_divs):
    md = [{'ex': ex, 'pay': pay, 'amt': amt} for ex, pay, amt in meta_divs]
    decl = 'const RG=' + json.dumps(REGIMES, separators=(',', ':')) + ',MD=' + json.dumps(md, separators=(',', ':')) + ';\n'
    if OLD_LOOP in s:
        return s.replace(OLD_LOOP, NEW_LOOP, 1).replace('const VAL={},EV=[];\n', decl + 'const VAL={},EV=[];\n', 1)
    if NEW_LOOP not in s: raise ValueError('recap ledger loop not found')
    return sub1(s, r'const RG=\{.*?\},MD=\[.*?\];\n', decl)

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
    years = [e for e in ents if len(e[0]) == 4]
    months = [e for e in ents if len(e[0]) != 4]
    return '\n'.join('<a class="rc%s" href="%s/index.html"><h2>%s</h2><p>%s</p></a>' % (
        ' rc-year' if len(slug) == 4 else '', slug, _html.escape(title), _html.escape(blurb)) for slug, title, blurb in years + months)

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


def year_page_due(year):
    """A year page for `year` is due when its December page exists and
    is finalized (no 'month to date' in the title) and the year page
    itself does not exist yet. A completed year never changes, so an
    existing year page is never rebuilt (delete it to regenerate)."""
    dec = f'recap/{year}-12/index.html'
    if not os.path.exists(dec) or os.path.exists(f'recap/{year}/index.html'):
        return False
    cur = open(dec).read()
    return 'month to date' not in cur.split('</title>')[0]

def build_year_page(year, history_url):
    """Generate recap/{year}/index.html — "{year} in review" (§6 item 2).
    Built from the finalized December page's shell, with the year's
    aggregates computed here in Python (no client-side ledger): the
    year's return per sleeve and for BTC, best/worst months, the year's
    high/low closes, STRC dividends paid in the year, year-end dollar
    values. The year page is static; the monthly CL/ledger/card script
    is replaced by a minimal live ticker. Also adds a RECAP_YEARS entry
    to months.js and the year URL to sitemap.xml. Returns the list of
    files written."""
    H = load(history_url); prov = set(H.get('btc_provisional') or [])
    tf = set(H.get('tiingo_final') or {})
    C = {d: v for d, v in H['closes'].items() if d not in prov or d in tf}; D = sorted(C)
    ledjs = open('assets/js/ledger.js').read()
    strc = [(x, z, float(w)) for _, x, z, w in re.findall(r"\['(\d{4}-\d\d-\d\d)',\s*'(\d{4}-\d\d-\d\d)',\s*'(\d{4}-\d\d-\d\d)',\s*([\d.]+)\]", ledjs)]
    if year >= 2027:
        C = with_meta(C, history_url)
        VAL, EV = ledger(C, D, strc, meta_divs_from_ledger(ledjs))
    else:
        C = {d: v for d, v in C.items() if d <= f'{year}-12-31'}; D = sorted(C)
        VAL, EV = ledger(C, D, strc)
    B = {k: v for k, v in json.load(open('assets/data/btc-daily.json'))['d']}
    for d in D:
        if d not in B: B[d] = C[d]['BTC']
    YB = year_base(D, year)
    dec_days = [d for d in D if d.startswith(f'{year}-12')]
    YE = dec_days[-1]
    bo, bc = B[YB], B[YE]; chg = pc(bo, bc)
    ydays = sorted(d for d in B if d.startswith(str(year)) and d <= YE)
    hi = max(ydays, key=B.get); lo = min(ydays, key=B.get)
    # per sleeve: year's return, year-end value, vs BTC, since launch
    sl = []
    for k, (n, _, _) in SL.items():
        yr = pc(VAL[k][YB], VAL[k][YE]); v = VAL[k][YE]; sl.append((n, yr, v, yr - chg, pc(VAL[k][BASE], VAL[k][YE])))
    best = max(sl, key=lambda x: x[1]); worst = min(sl, key=lambda x: x[1])
    # month by month
    months = []
    for mo in range(1, 13):
        mslug = f'{year}-{mo:02d}'
        mes = [d for d in D if d.startswith(mslug)]
        if not mes: continue
        me_m = mes[-1]; pm_cal = (dt.date(year, mo, 1) - dt.timedelta(days=1)).isoformat()
        pm_m = max(d for d in D if d <= pm_cal)
        me_cal = max(d for d in B if d <= f'{year}-{mo:02d}-{calendar.monthrange(year, mo)[1]:02d}')
        pm_btc = max(d for d in B if d <= pm_cal)
        btc_m = pc(B[pm_btc], B[me_cal])
        sl_m = [(n, pc(VAL[k][pm_m], VAL[k][me_m])) for k, (n, _, _) in SL.items()]
        months.append((calendar.month_name[mo], me_m, btc_m, sl_m, max(sl_m, key=lambda x: x[1])))
    # STRC dividends paid in the year (lump-sum rule: one lump per
    # record day at the declared rate). EV is (sleeve, ex, payD, cash)
    # tuples; the $/share total dedupes the record across sleeves.
    ev_y = [e for e in EV if e[2].startswith(str(year))]
    div_cash = {k: sum(e[3] for e in ev_y if e[0] == k) for k in SL}
    fo = lambda d: next((x for x in D if x >= d), None)
    amt_by = {}
    for ex, pay, amt in strc:
        fx, fp = fo(ex), fo(pay)
        if fx and fp: amt_by[(fx, fp)] = amt
    dps_total = sum(amt_by[e] for e in {(x[1], x[2]) for x in ev_y})
    # --- build the page from the December page's shell ---
    dec = open(f'recap/{year}-12/index.html').read()
    s = dec
    s = sub1(s, r'<title>[^<]*</title>', f'<title>{year} in Review · Paperstreet BTC</title>')
    s = sub1(s, r'<link rel="canonical" href="[^"]*">', f'<link rel="canonical" href="{SITE}/recap/{year}/">')
    def cls(x): return 'pos' if x >= 0 else 'neg'
    def fp(x): return ('+' if x >= 0 else '') + f'{x:.2f}%'
    def usd(x, m=0): return '$' + f'{x:,.{m}f}'
    cards = ''.join(
        f'<div class="card sl"><h3>{n}</h3><div class="big">{usd(v)}</div>'
        f'<div class="row"><span>{year} return</span><span class="{cls(yr)}">{fp(yr)}</span></div>'
        f'<div class="row"><span>vs spot BTC ({year})</span><span class="{cls(vs)}">{("+" if vs >= 0 else "")}{vs:.2f} pts</span></div>'
        f'<div class="row"><span>Since launch</span><span class="{cls(since)}">{fp(since)}</span></div></div>'
        for n, yr, v, vs, since in sl)
    cards += (f'<div class="card sl" style="border-color:var(--orange)"><h3>Spot BTC (hurdle)</h3><div class="big">{usd(bc)}</div>'
              f'<div class="row"><span>{year} return</span><span class="{cls(chg)}">{fp(chg)}</span></div>'
              f'<div class="row"><span>Open (Dec 31, {year - 1} close)</span><span>{usd(bo)}</span></div></div>')
    div_rows = ''.join(
        f'<tr><td>{n}</td><td>{usd(div_cash[k], 2)}</td></tr>'
        for k, (n, _, _) in SL.items())
    month_rows = ''.join(
        f'<tr><td>{mn}</td><td class="{cls(btc_m)}">{fp(btc_m)}</td>'
        + ''.join(f'<td class="{cls(r)}">{fp(r)}</td>' for _, r in sl_m)
        + f'<td>{bn}</td></tr>'
        for mn, _, btc_m, sl_m, (bn, _) in months)
    main = (f'<main class="c">\n<div class="hero"><div class="eyebrow">Year in review</div><h1>{year} in Review</h1>\n'
            f'<p class="sub">How the four sleeves did in {year} against spot BTC, year-end close {nicey(YE)}. $100,000 per sleeve funded at the Dec 31, 2025 close, buy-and-hold, STRC dividends DCA\'d per the site ledger. Sleeves run continuously from launch; {year} is a window onto that series, not a reset.</p></div>\n'
            f'<div class="banner"><img src="../assets/owl-220.png" alt=""><p>Four sleeves for passive Bitcoin stacking. Spot BTC is the hurdle. DCA dividends into Bitcoin. Leave it alone.</p></div>\n'
            f'\n<section><h2>Bitcoin in {year}</h2><div class="card"><div style="overflow-x:auto"><table class="btcm">'
            f'<tr><th>Open (Dec 31, {year - 1} close)</th><th>Close ({nice(YE)})</th><th>Change</th><th>High close (in {year})</th><th>Low close (in {year})</th></tr>'
            f'<tr><td>{usd(bo)}</td><td>{usd(bc)}</td><td class="{cls(chg)}">{fp(chg)}</td><td>{usd(B[hi])} · {nice(hi)}</td><td>{usd(B[lo])} · {nice(lo)}</td></tr></table></div>'
            f'<p class="note">BTC-USD daily closes (UTC day) from the site\'s BTC history (Yahoo Finance). High/low are the highest and lowest daily closes, not intraday extremes. The year\'s return is vs the Dec 31, {year - 1} close.</p></div></section>\n'
            f'\n<section><h2>Sleeves in {year}</h2><p class="note" style="margin-bottom:12px">{year} return is vs the Dec 31, {year - 1} close; Since launch is vs the Dec 31, 2025 close ($100,000 start). The dollar value is continuous from launch.</p><div class="grid">{cards}</div>\n'
            f'<div class="card" style="margin-top:16px"><h3>STRC dividends paid in {year}</h3><p class="note">Cash = STRC shares held at ex-date × $/share, buying the sleeve\'s dividend assets at the pay-date close. Total declared in {year}: ${dps_total:.2f} per share.</p><div style="overflow-x:auto"><table><tr><th>Sleeve</th><th>Cash received</th></tr>{div_rows}</table></div></div></section>\n'
            f'\n<section><h2>Month by month in {year}</h2><div class="card"><div style="overflow-x:auto"><table>'
            f'<tr><th>Month</th><th>Spot BTC</th>' + ''.join(f'<th>{n}</th>' for n, _, _, _, _ in sl) + '<th>Best sleeve</th></tr>'
            f'{month_rows}</table></div><p class="note">Month returns are vs the prior month-end close; {year} returns above are vs the Dec 31, {year - 1} close.</p></div></section>\n'
            f'\n<nav class="pn" style="display:flex;justify-content:space-between;gap:12px;margin:24px 0 8px;font-weight:600"><a href="../{year}-12/index.html">← December {year}</a><a href="../index.html">All recaps →</a></nav>\n</main>')
    s = re.sub(r'<main class="c">.*?</main>', lambda _: main, s, count=1, flags=re.S)
    s = sub1(s, r'through \d{4}-\d\d-\d\d; live BTC', f'through {YE}; live BTC')
    # the monthly page's inline ledger/cards script is month machinery;
    # the year page is static, so replace it (and the recap chart) with
    # a minimal live ticker (BTC + MSTR/STRC from prices.json).
    ticker = ('<script>\nconst tk=document.getElementById(\'ticker\');\nlet PXL=null,live=null,lastT=\'\';\n'
              'const pct=(a,b)=>(b/a-1)*100,fp=x=>(x>=0?\'+\':\'\')+x.toFixed(2)+\'%\',cls=x=>x>=0?\'pos\':\'neg\',usd=(x,m=0)=>\'$\'+x.toLocaleString(\'en-US\',{minimumFractionDigits:m,maximumFractionDigits:m});\n'
              'function rT(){const S=(PXL&&PXL.stocks)||{};const one=a=>{const q=S[a];if(!q||!q.c)return `<span class="tk"><b>${a}</b>—<small>no data</small></span>`;const ch=(q.pc>0)?` <span class="${cls(q.c-q.pc)}">${fp(pct(q.pc,q.c))}</span>`:``;return `<span class="tk"><b>${a}</b>${usd(q.c,2)}${ch}<small>${PXL.u?\'as of \'+ET.stamp(new Date(PXL.u)):\'saved\'}</small></span>`};tk.innerHTML=`<span class="tk"><b>BTC</b>${live?usd(live,2):\'…\'}<small>${live?\'live · Coinbase · \'+lastT:\'loading\'}</small></span>`+[\'MSTR\',\'STRC\'].map(one).join(\'\')}\n'
              'async function pollPX(){try{const r=await fetch(\'https://raw.githubusercontent.com/Schadhaxx/paperstreetbtc/data/prices.json?t=\'+Date.now(),{cache:\'no-store\'});if(!r.ok)throw 0;const j=await r.json();const u=Date.parse(j&&j.updated);if(!j||!j.stocks||!(u>0))throw 0;PXL={stocks:j.stocks,u}}catch(e){}rT()}\n'
              'async function poll(){try{const r=await fetch(\'https://api.coinbase.com/v2/prices/BTC-USD/spot\');const j=await r.json();live=+j.data.amount;rT(lastT=ET.time(new Date(),true))}catch(e){rT()}}\n'
              'rT();pollPX();poll();setInterval(pollPX,300000);setInterval(poll,15000);\n</script>')
    s2 = re.sub(r'<script>\nconst CL=.*?</script><script src="../../assets/js/recap-chart\.js[^>]*></script>', lambda _: ticker, s, count=1, flags=re.S)
    if s2 == s: print(f'WARNING: year {year}: monthly script block not replaced (template drift)'); return []
    s = s2
    if 'const CL=' in s or 'recap-chart.js' in s or 'id="cards"' in s: print(f'WARNING: year {year}: monthly machinery left in page'); return []
    s = sub1(s, '</style>', '@media (min-width:641px) and (max-width:1100px){.ticker .c{min-height:67px}}@media (max-width:640px){a[style*="position:fixed"][style*="bottom:18px"]{position:static!important;display:inline-block;margin:16px 8px 8px 18px}}\n</style>')
    # validate
    err = []
    if f'<title>{year} in Review · Paperstreet BTC</title>' not in s: err.append('title')
    if f'<link rel="canonical" href="{SITE}/recap/{year}/">' not in s: err.append('canonical')
    if 'NaN' in s or 'undefined' in s: err.append('NaN/undefined')
    if s.count('<html') != 1 or s.count('</html>') != 1: err.append('html not well-formed')
    if err: print(f'Year {year} VALIDATION FAILED:', err); return []
    writes = {}
    yfile = f'recap/{year}/index.html'
    os.makedirs(f'recap/{year}', exist_ok=True)
    writes[yfile] = s
    # months.js: a separate RECAP_YEARS list (the archive groups by year
    # later; §6 item 3 is a follow-on, so this is data only for now).
    ent = "  {slug:'%s',title:'%s in Review',blurb:'%s led the year at %+.2f%%; sleeves vs spot BTC, STRC dividends.',btc:{open:%.2f,close:%.2f,chg:%.2f,hi:%.2f,hid:'%s',lo:%.2f,lod:'%s'},sl:[%s]}" % (
        year, year, best[0], best[1], bo, bc, chg, B[hi], hi, B[lo], lo, ','.join("{n:'%s',y:%.2f,v:%.0f}" % (n, yr, v) for n, yr, v, _, _ in sl))
    mj = open('recap/months.js').read()
    if 'window.RECAP_YEARS=[' in mj:
        if re.search(r"^  \{slug:'%s'.*$" % year, mj, re.M): mj2 = mj
        else: mj2 = mj.replace('window.RECAP_YEARS=[\n', 'window.RECAP_YEARS=[\n' + ent + ',\n', 1)
    else:
        mj2 = mj.rstrip() + '\n\n// Year summaries: one entry per completed year, newest first.\nwindow.RECAP_YEARS=[\n' + ent + '\n];\n'
    if mj2 != mj: writes['recap/months.js'] = mj2
    # sitemap: the year URL, lastmod = the year-end close
    sm = open('sitemap.xml').read()
    yurl = SITE + f'/recap/{year}/'
    if yurl + '</loc>' not in sm:
        sm2 = sm.replace('</urlset>', '  <url>\n    <loc>' + yurl + '</loc>\n    <lastmod>' + YE + '</lastmod>\n  </url>\n</urlset>', 1)
        if sm2 != sm: writes['sitemap.xml'] = sm2
    for p, txt in writes.items():
        os.makedirs(os.path.dirname(p) or '.', exist_ok=True)
        open(p + '.tmp', 'w').write(txt); os.replace(p + '.tmp', p)
    print(f'Year {year} page built: {yfile} ({len(s)} bytes)')
    return list(writes)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--history', default=URL); ap.add_argument('--repo', default='.'); ap.add_argument('--dry-run', action='store_true'); ap.add_argument('--allow-year-page', action='store_true')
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
    # Yearly summary (§6 item 2): when a December finalizes, its year
    # page appears automatically. Checked before the monthly early
    # return, so a year page is not missed when the current month is
    # already finalized. Writes directly (idempotent: an existing year
    # page is never rebuilt); --dry-run skips it.
    if not a.dry_run:
        for yr in (y - 1, y):
            if year_page_due(yr):
                if a.allow_year_page:
                    build_year_page(yr, a.history)
                else:
                    print(f'recap/{yr}/index.html held pending explicit --allow-year-page approval')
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
        # §6: the clone carries the previous month's card JS. It must
        # compute YTD from the year base (YB=lastOn((YR-1)+'-12-31')),
        # not from the launch start — a source that still computes
        # YTD as since-launch would make the new month's cards
        # disagree with months.js from the first January session.
        # Fails loud so the bad clone is never published; heal the
        # source month page first. (The heal path does not clone, so
        # the frozen 2026-01…2026-10 pages are unaffected.)
        if "YB=lastOn((YR-1)+'-12-31')" not in src:
            raise RuntimeError(f'recap/{prev_m}/index.html lacks the year-base card calculation (YB=lastOn((YR-1)+\'-12-31\')) — cannot clone a new month from it')
    # data
    ledjs = open('assets/js/ledger.js').read()
    strc = [(x, z, float(w)) for _, x, z, w in re.findall(r"\['(\d{4}-\d\d-\d\d)',\s*'(\d{4}-\d\d-\d\d)',\s*'(\d{4}-\d\d-\d\d)',\s*([\d.]+)\]", ledjs)]
    if not strc:  # fallback: page's own ledger constants
        strc = [(x, z, float(w)) for x, z, w in re.findall(r"\['(\d{4}-\d\d-\d\d)','(\d{4}-\d\d-\d\d)',([\d.]+)\]", src)]
    if y >= 2027:
        C = with_meta(C, a.history); mdivs = meta_divs_from_ledger(ledjs)
        VAL, EV = ledger(C, D, strc, mdivs)
    else:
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
             f'<p class="note" style="margin-bottom:12px">Month = {nicey(PM) if PM < "2026-01-01" else nice(PM)} → {nice(ME)} close. YTD = Dec 31, {y - 1} → {nice(ME)} close.')
    s = sub1(s, r'STRC dividends paid in [A-Za-z]+(?: \(to date\))?', f'STRC dividends paid in {full}' + ('' if final else ' (to date)'))
    s = re.sub(r'<span>[A-Z][a-z]+(?: MTD)?</span>', f'<span>{full}{"" if final else " MTD"}</span>', s)
    s = sub1(s, r'through \d{4}-\d\d-\d\d; live BTC', f'through {ME}; live BTC')
    cl = {d: {k: C[d][k] for k in ['BTC', 'MSTR', 'STRC', 'TSLA', 'PLTR', 'GLD']} for d in D}
    if y >= 2027:
        for d in D:
            if d >= META_FROM: cl[d]['META'] = C[d]['META']
        s = regime_loop(s, mdivs)
    s = sub1(s, r'const CL=\{.*?\}\},', 'const CL=' + json.dumps(cl, separators=(',', ':')) + ',', re.S)
    s = sub1(s, r"const ME='[\d-]+',PM='[\d-]+';", f"const ME='{ME}',PM='{PM}';")
    if 'recap-chart.js' not in s:  # chart script loads after the inline CL script (enhancements 5); new months inherit it from the previous page
        anchor = '</script><a href="../../index.html" style="position:fixed'
        if anchor in s:
            s = s.replace(anchor, '</script><script src="../../assets/js/recap-chart.js?v=rcp1"></script><a href="../../index.html" style="position:fixed', 1)
    s = sub1(s, r"e\.payD>='\d{4}-\d\d-01'", f"e.payD>='{m}-01'")
    pfull = calendar.month_name[int(prev_m[5:])]
    if not heal: s = sub1(s, r'<nav class="pn"[^>]*>.*?</nav>', f'<nav class="pn" style="display:flex;justify-content:space-between;gap:12px;margin:24px 0 8px;font-weight:600"><a href="../{prev_m}/index.html">← {pfull} {prev_m[:4]}</a><a href="../index.html">All recaps →</a></nav>', re.S)
    # months.js card — `y` is the year's return (§6): the sleeve's
    # value at ME vs its value at the year base, not vs the launch
    # base. In 2026 the two are the same; from 2027 they differ.
    YB = year_base(D, y)
    best = None; sl = []
    for k, (n, _, _) in SL.items():
        mm, yy = pc(VAL[k][PM], VAL[k][ME]), pc(VAL[k][YB], VAL[k][ME]); sl.append((n, mm, yy))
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
