"""Shared helpers for recap generation and tests (pure Python, no browser)."""
import json, os, re, datetime as dt, calendar, urllib.request
BASE_DATE = '2025-12-31'
SL = {'berkshire': ('Berkshire Killer', {'BTC': .4, 'STRC': .2, 'TSLA': .3, 'PLTR': .1}, {'BTC': 1}),
      'hodlr': ('Hodler Jam Sandwich', {'BTC': .7, 'STRC': .1, 'MSTR': .2}, {'BTC': 1}),
      'hf': ('Hedge Fund Killer', {'BTC': .55, 'MSTR': .35, 'STRC': .1}, {'BTC': .5, 'MSTR': .5}),
      'saylor': ('Saylor Moon', {'MSTR': .5, 'STRC': .5}, {'MSTR': 1})}
REGIMES = {'berkshire': {'effective': '2026-12-31', 'target': {'BTC': .40, 'TSLA': .20, 'STRC': .20, 'META': .10, 'PLTR': .10}, 'div': {'BTC': 1}}}
META_FROM = REGIMES['berkshire']['effective']
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
META_URL = 'https://raw.githubusercontent.com/Schadhaxx/paperstreetbtc/data/meta-closes.json'
pc = lambda a, b: (b / a - 1) * 100
def fetch_json(u):
    r = urllib.request.Request(u + ('&' if '?' in u else '?') + 't=%d' % dt.datetime.now().timestamp(), headers={'User-Agent': 'paperstreet-test'})
    return json.load(urllib.request.urlopen(r, timeout=30))
def strc_from_ledger(js):
    return [(x, z, float(w)) for _, x, z, w in re.findall(r"\['(\d{4}-\d\d-\d\d)',\s*'(\d{4}-\d\d-\d\d)',\s*'(\d{4}-\d\d-\d\d)',\s*([\d.]+)\]", js)]
def target_on(k, d):
    g = REGIMES.get(k)
    return g['target'] if g and d > g['effective'] else SL[k][1]
def meta_divs_from_ledger(js):
    m = re.search(r"metaDivs:\s*\[(.*?)\]", js, re.S)
    out = []
    for body in re.findall(r"\{([^}]*)\}", m.group(1) if m else ''):
        f = dict(re.findall(r"(\w+):\s*'?([\d.\-]+)'?", body))
        out.append((f['ex'], f['pay'], float(f['amt'])))
    return out
def _repo_file(rel):
    for base in (os.getcwd(), ROOT):
        p = os.path.join(base, rel)
        if os.path.isfile(p): return p
    return None
def load_meta_closes(src=None):
    if src and not re.match(r'https?://', src):
        p = os.path.join(os.path.dirname(os.path.abspath(src)), 'meta-closes.json')
        if os.path.isfile(p): return json.load(open(p)).get('closes') or {}
    p = _repo_file('assets/data/meta-closes.json')
    local = (json.load(open(p)).get('closes') or {}) if p else {}
    if src and re.match(r'https?://', src):
        try: return fetch_json(META_URL).get('closes') or local
        except Exception: return local
    return local
def with_meta(C, src=None, meta=None):
    need = [d for d in C if d >= META_FROM and 'META' not in C[d]]
    if not need: return C
    meta = load_meta_closes(src) if meta is None else meta
    out = dict(C)
    for d in need:
        v = meta.get(d)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not v > 0: raise ValueError('META close missing on %s' % d)
        out[d] = dict(C[d], META=v)
    return out
def ledger(C, D, strc, meta_divs=None):
    fo = lambda d: next((x for x in D if x >= d), None)
    VAL, EV = {}, []
    if D and D[-1] > META_FROM:
        C = with_meta(C)
        if meta_divs is None:
            lp = _repo_file('assets/js/ledger.js')
            meta_divs = meta_divs_from_ledger(open(lp).read()) if lp else []
    for k, (n, w, dv) in SL.items():
        h = {a: 100000 * w[a] / C[BASE_DATE][a] for a in w}; rec = []; v = {}
        evs = [dict(ex=fo(ex), pay=fo(pay), amt=amt) for ex, pay, amt in strc if fo(ex)]
        g = REGIMES.get(k); eff = g['effective'] if g else None
        if g: evs += [dict(ex=fo(ex), pay=fo(pay), amt=amt, src='META') for ex, pay, amt in meta_divs or [] if ex > eff and fo(ex)]
        for d in D:
            for e in evs:
                if e['ex'] == d: e['cash'] = h[e.get('src', 'STRC')] * e['amt']; rec.append(e)
            keep = []
            for e in rec:
                if e['pay'] == d:
                    for a in dv: h[a] = h.get(a, 0) + e['cash'] * dv[a] / C[d][a]
                    if 'src' not in e: EV.append((k, e['ex'], d, e['cash']))
                else: keep.append(e)
            rec = keep; v[d] = sum(e['cash'] for e in rec) + sum(h[a] * C[d][a] for a in h)
            if d == eff and D[-1] > eff:
                settled = sum(h[a] * C[d][a] for a in h)
                h = {a: settled * x / C[d][a] for a, x in g['target'].items()}; dv = g['div']
        VAL[k] = v
    return VAL, EV
def expected_months(C, prov, tf=None):
    """Months Jan 2026 .. month of the newest FINAL close.

    A Tiingo-confirmed date (Yahoo's final bar pending, see
    tools/tiingo_unstall.py) counts as final here, same as in recap_gen.py;
    `tf` is the tiingo_final key set.
    """
    tf = set(tf or [])
    last = max(d for d in C if d not in set(prov or []) or d in tf)
    y, m = 2026, 1; out = []
    while f'{y}-{m:02d}' <= last[:7]:
        out.append(f'{y}-{m:02d}'); m += 1
        if m == 13: y, m = y + 1, 1
    return out
def page_dates(html):
    """(ME, PM, is_month_to_date) as stated by the page itself."""
    me, pm = re.search(r"const ME='([\d-]+)',PM='([\d-]+)'", html).groups()
    return me, pm, 'month to date' in html.split('</title>')[0]
