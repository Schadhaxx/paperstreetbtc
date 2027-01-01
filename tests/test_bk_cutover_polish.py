#!/usr/bin/env python3
"""Berkshire cutover polish checks (1 Jan 2027): year-page month basis, /recap/ year link,
stats-display month-to-date note, Home heading/cards year. usage: python3 tests/test_bk_cutover_polish.py"""
import calendar, json, os, re, subprocess, sys

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
n = f = 0
def chk(name, ok, info=''):
    global n, f
    n += 1
    if not ok:
        f += 1
        print('FAIL', name, info)
    else:
        print('PASS', name)

def src(p):
    return open(os.path.join(R, p), encoding='utf-8').read()

def table_rows(html, header):
    for m in re.finditer(r'<table.*?</table>', html, re.S):
        if header in m.group(0):
            return [[re.sub('<[^>]+>', '', c).strip() for c in re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', r, re.S)]
                    for r in re.findall(r'<tr>(.*?)</tr>', m.group(0), re.S)]
    return []

year = src('recap/2026/index.html')
yrows = {r[0]: r for r in table_rows(year, '>Month<')[1:]}
names = list(calendar.month_name)[1:]
bd = {d: v for d, v in json.load(open(os.path.join(R, 'assets/data/btc-daily.json')))['d']}
for i, mn in enumerate(names, 1):
    page = src(f'recap/2026-{i:02d}/index.html')
    cells = re.search(r'<table class="btcm">.*?</tr><tr>(.*?)</tr>', page, re.S).group(1)
    tds = re.findall(r'<td[^>]*>(.*?)</td>', cells)
    want = re.sub('<[^>]+>', '', tds[2]).strip()
    got = yrows.get(mn, ['', ''])[1]
    chk(f'year page {mn} Spot BTC equals the {mn} recap BTC change ({want})', got == want, (got, want))
    mend = f'2026-{i:02d}-{calendar.monthrange(2026, i)[1]:02d}'
    prev = f'2025-12-31' if i == 1 else f'2026-{i-1:02d}-{calendar.monthrange(2026, i-1)[1]:02d}'
    ce = max(d for d in bd if d <= mend); cp = max(d for d in bd if d <= prev)
    calc = (bd[ce] / bd[cp] - 1) * 100
    chk(f'year page {mn} Spot BTC on calendar month-end closes', abs(float(got.rstrip('%')) - calc) <= 0.006, (got, round(calc, 4)))
chk('year page year total stays -43.64%', '-43.64%' in year)

idx = src('recap/index.html')
lst = idx.split('<div id="list">', 1)[1].split('</div>', 1)[0]
chk('recap/index static list links recap/2026/ first', lst.find('href="2026/index.html"') >= 0 and lst.find('href="2026/index.html"') < lst.find('href="2026-12/index.html"'))
chk('recap/index script renders RECAP_YEARS cards', 'window.RECAP_YEARS||[]' in idx and 'class="rc rc-year"' in idx)
sys.path.insert(0, os.path.join(R, 'tools'))
import recap_gen as RG
sl = RG.static_list(src('recap/months.js'))
chk('recap_gen static_list puts the year card before the months', 'href="2026/index.html"' in sl and sl.find('href="2026/index.html"') < sl.find('href="2026-12/index.html"'))

node = r"""
const fs = require('fs');
global.window = {};
global.document = {readyState: 'complete', getElementById: () => null, addEventListener: () => {}};
global.fetch = () => Promise.reject(new Error('no network'));
eval(fs.readFileSync(process.argv[1] + '/assets/js/stats-display.js', 'utf8'));
const base = JSON.parse(fs.readFileSync(process.argv[1] + '/tests/fixtures/stats-2026-11-29.json', 'utf8'));
const out = {};
for (const d of ['2026-12-31', '2026-12-30', '2026-11-30', '2026-11-27', '2027-01-29']) {
  const S = JSON.parse(JSON.stringify(base)); S.as_of = d;
  const mo = d.slice(0, 7);
  for (const k of Object.keys(S.series)) if (S.series[k].monthly && !(mo in S.series[k].monthly)) S.series[k].monthly[mo] = 0;
  const h = window.PSStats.render(S);
  out[d] = {note: h.includes('month-to-date'), star: /<td>[^<]* \*<\/td>/.test(h)};
}
console.log(JSON.stringify(out));
"""
r = subprocess.run(['node', '-e', node, R], capture_output=True, text=True)
res = json.loads(r.stdout or '{}')
chk('stats-display final December (as_of 2026-12-31): no month-to-date note', res.get('2026-12-31') == {'note': False, 'star': False}, (res, r.stderr))
chk('stats-display December in progress (as_of 2026-12-30): month-to-date note', res.get('2026-12-30') == {'note': True, 'star': True}, res)
chk('stats-display final November (as_of 2026-11-30): no month-to-date note', res.get('2026-11-30') == {'note': False, 'star': False}, res)
chk('stats-display November in progress (as_of 2026-11-27, month ends on a weekend): month-to-date note', res.get('2026-11-27') == {'note': True, 'star': True}, res)
chk('stats-display final January (as_of 2027-01-29, Jan 31 is Sunday): no month-to-date note', res.get('2027-01-29') == {'note': False, 'star': False}, res)

s2 = src('assets/js/s2.js'); s6 = src('assets/js/s6.js')
chk('Home heading year is the last sleeve session year', "function liveYear(B){ return B.curYear && B.last ? B.curYear() : " in s2)
chk('Home cards year is the last sleeve session year', "function dispYear(){return mode==='me'?+ME_D.slice(0,4):+ASOF.slice(0,4);}" in s6 and 'ASOF=BK.last' in s6)
marker_js = r'''
const fs=require('fs'),vm=require('vm');
const R=process.argv[1];
const w={window:null};w.window=w;vm.createContext(w);
vm.runInContext(fs.readFileSync(R+'/assets/js/ps-chart-math.js','utf8'),w);
function run(width,series,mx,split){
 const p={l:30,r:30+width,t:30,b:200};
 const xs=series[0].map((_,i)=>p.l+(series[0].length===1?0.5:i/(series[0].length-1))*width);
 const ds=series.map(()=>({tension:0.4,pointRadius:2.5}));
 const mw=width<500?92:248,mh=width<500?20:34;
 const m=xs[mx];
 const b=w.PSChartMath.markerLabelPos(ds,xs,series,xs.length,p,m,mw,mh,split);
 let hits=0;
 ds.forEach((d,di)=>{
  let last=null;
  const check=(x,y)=>{if(x>b.x&&x<b.x+mw&&y>b.y&&y<b.y+mh)hits++;};
  const line=(x,y)=>{if(last){for(let k=1;k<=10;k++)check(last[0]+(x-last[0])*k/10,last[1]+(y-last[1])*k/10);}last=[x,y];};
  const rec={moveTo:(x,y)=>{last=[x,y];check(x,y);},lineTo:line,bezierCurveTo:(a,c,d,e,x,y)=>{
   const q=last.slice();for(let k=1;k<=20;k++){const t=k/20,u=1-t;check(u*u*u*q[0]+3*u*u*t*a+3*u*t*t*d+t*t*t*x,u*u*u*q[1]+3*u*u*t*c+3*u*t*t*e+t*t*t*y);}last=[x,y];}};
  let px=[],py=[];
  const flush=()=>{if(px.length)w.PSChartMath.traceLine(rec,px,py,d.tension,p);px=[];py=[];};
  series[di].forEach((y,i)=>{if(y!=null){px.push(xs[i]);py.push(y);}else if(split)flush();});flush();
 });
 return {inside:b.x>=p.l&&b.x+mw<=p.r&&b.y>=p.t&&b.y+mh<=p.b,hits,crosses:b.x<m&&b.x+mw>m};
}
const a=[34,42,65,62,48,70,75,40,35,45,55,58], c=[34,50,100,80,55,120,125,45,36,90,150,185];
const out={
 wide:run(990,[a,c],10,false),
 narrow:run(270,[a,c],10,false),
 middle:run(990,[a,c],5,false),
 gaps:run(270,[a.map((v,i)=>i===4?null:v),c],11,true)
};
console.log(JSON.stringify(out));
'''
r = subprocess.run(['node', '-e', marker_js, R], capture_output=True, text=True)
mr = json.loads(r.stdout or '{}')
chk('marker label: wide, narrow, middle and gapped charts place the label inside the plot without covering series',
    len(mr) == 4 and all(v == {'inside': True, 'hits': 0, 'crosses': False} for v in mr.values()), (mr, r.stderr))
cmp = src('assets/js/compare.js')
chk('Home marker label is short on narrow charts and full on wide charts',
    "var mtext = W - padL - padR < 500 ? '2027 allocation' : '2027 allocation: 40% BTC / 20% TSLA / 20% STRC / 10% META / 10% PLTR';" in s2)
chk('Compare marker label is short on narrow charts', "(W - padL - padR < 500 ? '2027 allocation' : cmpMarker.text)" in cmp)
chk('Home and Compare marker labels use a mostly transparent background',
    "s2C('rgba(7,11,24,.2)', 'rgba(255,255,255,.2)')" in s2 and "psC('rgba(7,11,24,.2)', 'rgba(255,255,255,.2)')" in cmp)
print('BK CUTOVER POLISH', n, 'FAIL', f)
sys.exit(1 if f else 0)
