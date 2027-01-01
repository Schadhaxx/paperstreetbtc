#!/usr/bin/env node
/* Review fixes (Dec 9 2026, Market God's year-rollover findings).
   Runs the real source in vm sandboxes (no browser):
   1  s2.js hero: the default year is PSBook.dataYear() (same as the cards),
      not curYear(); a psdatayear listener rebuilds; the single-point chart
      (a new year with only the 31 Dec base) draws with finite coordinates.
   2  btcchart-panel.js series(): the YTD line window is the DATA year —
      on 1 Jan UTC with the data still in the old year the window is the
      old year (the new-year live point is not in it); once the data year
      rolls, it is the new year from the 31 Dec base.
   3c compare.js parseStartDate(): 1 Jan of the year after the latest close
      (1 Jan 2027 while the last close is 31 Dec 2026) is accepted and
      starts at the 31 Dec close; other dates after the last close still
      fail; 1 Jan 2026 / in-year dates are unchanged.
   3d tools/screener_pack.py imports PACK_ROLL_GRACE_DAYS from stock_weekly
      (one definition). */
const fs = require('fs'), path = require('path'), vm = require('vm');
const R = path.join(__dirname, '..');
let n = 0, f = 0;
const chk = (name, ok, info) => { n++; if (!ok) { f++; console.log('FAIL', name, info === undefined ? '' : JSON.stringify(info)); } else console.log('PASS', name); };

/* ---------- 1: s2.js ---------- */
const s2 = fs.readFileSync(path.join(R, 'assets/js/s2.js'), 'utf8');
chk('s2: liveYear uses the last sleeve session year (curYear), as the cards and /compare/ do', /function liveYear\(B\)\{ return B\.curYear && B\.last \? B\.curYear\(\) : /.test(s2));
chk('s2: buildFromBook defaults to liveYear', /dispYear = year \|\| liveYear\(B\)/.test(s2));
chk('s2: no curYear() default left in buildFromBook', !/dispYear = year \|\| B\.curYear\(\)/.test(s2));
chk('s2: psdatayear listener registered', /addEventListener\('psdatayear'/.test(s2));
const coords = [];
function makeCtx(){
  return { font: '12px Inter', fillStyle: '', strokeStyle: '', textAlign: 'left', textBaseline: 'alphabetic', lineWidth: 1,
    setTransform(){}, clearRect(){}, save(){}, restore(){}, beginPath(){}, closePath(){}, fill(){}, stroke(){}, setLineDash(){}, fillRect(){},
    moveTo(x, y){ coords.push([x, y]); }, lineTo(x, y){ coords.push([x, y]); }, arcTo(){}, bezierCurveTo(a, b, c, d, x, y){ coords.push([x, y]); },
    arc(x, y){ coords.push([x, y]); }, measureText(t){ return { width: String(t).length * 6 }; }, fillText(t, x, y){ coords.push([x, y]); } };
}
const cv = { clientWidth: 300, clientHeight: 220, width: 0, height: 0, style: {}, getContext(){ return makeCtx(); }, addEventListener(){},
  getBoundingClientRect(){ return { left: 0, top: 0, width: 300, height: 220 }; } };
const winEvents = {};
const el = () => ({ textContent: '', className: '', classList: { toggle(){}, add(){}, remove(){} }, dataset: {}, style: {}, addEventListener(){} });
const sb = { console, devicePixelRatio: 1, addEventListener(t, fn){ (winEvents[t] = winEvents[t] || []).push(fn); },
  document: { documentElement: { getAttribute(){ return 'dark'; }, classList: { add(){}, remove(){} } },
    getElementById(id){ return id === 'ytdChart' ? cv : el(); }, querySelectorAll(){ return []; }, addEventListener(){},
    fonts: { ready: { then(){ return { catch(){} }; } } } } };
sb.window = sb;
const c2 = vm.createContext(sb);
vm.runInContext(fs.readFileSync(path.join(R, 'assets/js/ps-chart-math.js'), 'utf8'), c2); /* page loads shared chart math before s2.js */
vm.runInContext(s2, c2);
chk('s2: psdatayear handler attached at load', (winEvents.psdatayear || []).length === 1);
chk('s2: liveYear(dataYear 2027, curYear 2026) stays 2026 until the first 2027 session',
  vm.runInContext("liveYear({dataYear:()=>2027,curYear:()=>2026,last:'2026-12-31'})", c2) === 2026);
chk('s2: liveYear falls back to curYear without dataYear',
  vm.runInContext("liveYear({curYear:()=>2026,last:'2026-12-31'})", c2) === 2026);
sb.__T_L = ['31 Dec'];
sb.__T_DS = [{ label: 'Berkshire Killer', data: [100], borderColor: '#22d3ee', backgroundColor: '#22d3ee18', borderWidth: 2.5, tension: 0.3, fill: true, pointRadius: 3, pointHoverRadius: 5 },
             { label: 'Spot BTC', data: [100], borderColor: '#64748b', borderWidth: 1.5, borderDash: [5, 4], tension: 0.25, fill: false, pointRadius: 0 }];
let ok1 = false, err1 = null;
try { ok1 = vm.runInContext('drawNativeYTD(__T_L, __T_DS)', c2) === true; } catch (e) { err1 = String(e); }
chk('s2: single-point chart draws (no throw)', ok1 && !err1, err1);
chk('s2: single-point chart coordinates are all finite', coords.length > 0 && coords.every(p => Number.isFinite(p[0]) && Number.isFinite(p[1])), coords.filter(p => !Number.isFinite(p[0]) || !Number.isFinite(p[1])).slice(0, 3));
coords.length = 0;
try { ok1 = vm.runInContext("drawNativeYTD(['31 Dec','4 Jan'], [{label:'A',data:[100,101],borderColor:'#fff',borderWidth:2,tension:.3,fill:false,pointRadius:3}])", c2) === true; } catch (e) { ok1 = false; err1 = String(e); }
chk('s2: two-point chart still draws', ok1 && coords.every(p => Number.isFinite(p[0]) && Number.isFinite(p[1])), err1);

/* ---------- 2: btcchart-panel.js series() ---------- */
const pan = fs.readFileSync(path.join(R, 'assets/js/btcchart-panel.js'), 'utf8');
const m = /function series\(\)\{[\s\S]*?\n  return d\.filter\([^\n]*\n/.exec(pan);
chk('panel: series() found', !!m);
function runSeries(o){
  const RealDate = Date, now = RealDate.parse(o.now);
  class FDate extends RealDate { constructor(...a){ if (a.length) super(...a); else super(now); } static now(){ return now; } }
  const ctx = vm.createContext({ Date: FDate, DATA: o.data, live: o.live, rng: o.rng, DAYS: { '1W': 7, '1M': 30 },
    isYearRng: r => /^\d{4}$/.test(r), dataYear: () => o.dy });
  vm.runInContext(m[0], ctx);
  return vm.runInContext('series()', ctx);
}
const D26 = [['2026-12-29', 90000], ['2026-12-30', 91000], ['2026-12-31', 92000]];
let s = runSeries({ now: '2027-01-01T05:00:00Z', data: D26.slice(), live: { usd: 95000 }, rng: 'YTD', dy: '2026' });
chk('panel: 1 Jan UTC, data year 2026 — YTD window stays in 2026', s.length && s.every(p => p[0] <= '2026-12-31') && s[0][0] >= '2025-12-31', s.slice(-2));
chk('panel: 1 Jan UTC, data year 2026 — new-year live point not in the 2026 window', !s.some(p => p[0] === '2027-01-01'));
s = runSeries({ now: '2027-01-02T15:00:00Z', data: D26.concat([['2027-01-01', 94000]]), live: { usd: 95000 }, rng: 'YTD', dy: '2027' });
chk('panel: data year 2027 — window is 31 Dec 2026 base + 2027 points', s.length === 3 && s[0][0] === '2026-12-31' && s[2][0] === '2027-01-02', s);
s = runSeries({ now: '2026-12-09T15:00:00Z', data: D26.slice(0, 1).concat([['2025-12-31', 87500], ['2026-06-01', 100000]]).sort(), live: { usd: null }, rng: 'YTD', dy: '2026' });
chk('panel: in-year (Dec 9 2026) YTD unchanged — 2025-12-31 base kept', s.length === 3 && s[0][0] === '2025-12-31', s);
chk('panel: candle YTD capped at 31 Dec of the data year', /if\(rng==='YTD'\)\{need=[^}]*cutEnd=Date\.UTC\(lastY,11,31\);\}/.test(pan));

/* ---------- 3c: compare.js parseStartDate() ---------- */
const cmp = fs.readFileSync(path.join(R, 'assets/js/compare.js'), 'utf8');
const pm = /function parseStartDate\(raw\)\{[\s\S]*?\n\}\n/.exec(cmp), fm = /function fmtDate\(iso\)\{[^\n]*\}/.exec(cmp);
chk('compare: parseStartDate + fmtDate found', !!pm && !!fm);
function parse(days, raw){
  const ctx = vm.createContext({});
  vm.runInContext(fm[0] + '\n' + pm[0] + '\nvar D=' + JSON.stringify(days) + ',LAST=D[D.length-1],L={base:"2025-12-31"},lastOn=function(d){return D.slice().reverse().find(function(x){return x<=d;});};', ctx);
  return vm.runInContext('parseStartDate(' + JSON.stringify(raw) + ')', ctx);
}
const DD = ['2025-12-31', '2026-06-01', '2026-12-30', '2026-12-31'];
let r = parse(DD, '2027-01-01');
chk('compare: 1 Jan 2027 before the first 2027 close is accepted', r.ok === true && r.s0 === '2026-12-31', r);
chk('compare: 1 Jan 2027 message says no 2027 close yet', /No 2027 close yet/.test(r.msg) && /31 Dec 2026/.test(r.msg), r.msg);
r = parse(DD, '2027-01-02');
chk('compare: 2 Jan 2027 (after the last close) still rejected', r.ok === false && /after the latest close/.test(r.msg), r);
r = parse(DD, '2028-01-01');
chk('compare: 1 Jan 2028 (two years on) still rejected', r.ok === false, r);
r = parse(DD.concat(['2027-01-04']), '2027-01-01');
chk('compare: 1 Jan 2027 after the first close maps silently to 31 Dec', r.ok === true && r.s0 === '2026-12-31' && r.msg === '', r);
r = parse(DD, '2026-01-01');
chk('compare: 1 Jan 2026 unchanged (launch base, silent)', r.ok === true && r.s0 === '2025-12-31' && r.msg === '', r);

/* ---------- 3d: one grace constant ---------- */
const sp = fs.readFileSync(path.join(R, 'tools/screener_pack.py'), 'utf8');
chk('grace: screener_pack imports PACK_ROLL_GRACE_DAYS from stock_weekly', /from stock_weekly import PACK_ROLL_GRACE_DAYS/.test(sp));
chk('grace: screener_pack no longer defines its own value', !/^PACK_ROLL_GRACE_DAYS\s*=/m.test(sp));
chk('grace: stock_weekly holds the one definition', /^PACK_ROLL_GRACE_DAYS = 7$/m.test(fs.readFileSync(path.join(R, 'tools/stock_weekly.py'), 'utf8')));

console.log('REVIEW FIXES DEC9 CHECKS', n, 'FAIL', f);
process.exit(f ? 1 : 0);
