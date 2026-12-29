#!/usr/bin/env node
/* Dedupe slice 1: ps-chart-math.js is the single definition of the
   trace/roundRect/niceNum/niceTicks helpers compare.js, s2.js and
   screener-chart.js used to copy verbatim. Equivalence is checked
   against the old formulas; wiring checks pin + load order per page. */
const fs = require('fs'), path = require('path'), vm = require('vm');
const R = path.join(__dirname, '..');
let n = 0, f = 0;
const chk = (name, ok, info) => { n++; if (!ok) { f++; console.log('FAIL', name, info === undefined ? '' : JSON.stringify(info)); } };
const src = p => fs.readFileSync(path.join(R, p), 'utf8');

const sandbox = { window: {} };
vm.runInNewContext(src('assets/js/ps-chart-math.js'), sandbox);
const M = sandbox.window.PSChartMath;
chk('PSChartMath exposed', !!M && ['clamp', 'spline', 'traceLine', 'roundRect', 'niceNum', 'niceTicks'].every(k => typeof M[k] === 'function'));

/* old compare/s2 niceNum (unguarded) — shared adds only the x<=0 guard */
const oldNiceNum = x => { const r = Math.round(x); if (Math.abs(x - r) < x / 1e3) x = r; const p = Math.pow(10, Math.floor(Math.log10(x))); const s = x / p; return (s <= 1 ? 1 : s <= 2 ? 2 : s <= 5 ? 5 : 10) * p; };
chk('niceNum matches old copy for x>0', [0.003, 0.07, 0.5, 1, 1.4, 2.9, 7, 13, 99.9, 250, 1000, 4321].every(x => M.niceNum(x) === oldNiceNum(x)));
chk('niceNum guard x<=0 returns 1 (screener copy)', M.niceNum(0) === 1 && M.niceNum(-5) === 1 && M.niceNum(NaN) === 1);

/* old compare/s2 niceTicks (plot-height form) */
const oldNiceTicks = (min, max, plotH) => { if (!(max > min)) max = min + 1; let mt = Math.min(11, Math.ceil((plotH || 320) / 14.4)); if (mt < 2) mt = 2; const g = mt - 1, span = max - min; let step = oldNiceNum(span / g); const k = Math.ceil(max / step) - Math.floor(min / step); if (k > g) step = oldNiceNum(k * step / g); const t0 = Math.floor(min / step) * step, t1 = Math.ceil(max / step) * step, out = []; for (let v = t0; v <= t1 + step * 0.01; v += step) out.push(Math.round(v * 1000) / 1000); return out; };
chk('niceTicks matches old copy', [[-12, 34, 300], [0, 100, 160], [98.2, 101.7, 420], [5, 5, 200], [-3, -1, 90]].every(a => JSON.stringify(M.niceTicks(...a)) === JSON.stringify(oldNiceTicks(...a))));

chk('clamp', M.clamp(5, 0, 10) === 5 && M.clamp(-1, 0, 10) === 0 && M.clamp(99, 0, 10) === 10);

/* traceLine: record canvas calls; compare against the old inline spline math */
function record(fn) {
  const calls = [];
  const ctx = { moveTo: (x, y) => calls.push(['m', x, y]), lineTo: (x, y) => calls.push(['l', x, y]), bezierCurveTo: (...a) => calls.push(['b', ...a]) };
  fn(ctx); return calls;
}
const xs = [0, 10, 20, 30, 40], ys = [5, 15, 8, 22, 12], bounds = { l: 0, t: 0, r: 40, b: 25 };
const got = record(ctx => M.traceLine(ctx, xs, ys, 0.4, bounds));
chk('traceLine moveTo + 4 beziers', got.length === 5 && got[0][0] === 'm' && got.slice(1).every(c => c[0] === 'b'), got);
chk('traceLine ends at last point', got[4][5] === 40 && got[4][6] === 12);
chk('traceLine control points clamped to bounds', got.slice(1).every(c => c[1] >= 0 && c[1] <= 40 && c[2] >= 0 && c[2] <= 25 && c[3] >= 0 && c[3] <= 40 && c[4] >= 0 && c[4] <= 25));
chk('traceLine no tension = lineTo chain', JSON.stringify(record(ctx => M.traceLine(ctx, xs, ys, 0, bounds)).map(c => c[0])) === '["m","l","l","l","l"]');
chk('traceLine empty/single are no-ops beyond moveTo', record(ctx => M.traceLine(ctx, [], [], 0.4, bounds)).length === 0 && record(ctx => M.traceLine(ctx, [1], [2], 0.4, bounds)).length === 1);
chk('traceLine coincident points do not NaN', record(ctx => M.traceLine(ctx, [5, 5, 5], [5, 5, 5], 0.4, bounds)).every(c => c.slice(1).every(Number.isFinite)));

/* consumers alias, no local copies left */
const consumers = [
  ['assets/js/compare.js', ['cmpNiceNum', 'cmpNiceTicks', 'cmpTraceLine', 'cmpRoundRect']],
  ['assets/js/s2.js', ['s2NiceNum', 's2NiceTicks', 's2TraceLine', 's2RoundRect']],
  ['assets/js/screener-chart.js', ['cmpNiceNum', 'nativeSpline']],
];
for (const [file, names] of consumers) {
  const t = src(file);
  chk(file + ' aliases shared helpers', names.every(nm => t.includes('= window.PSChartMath.')));
  chk(file + ' has no local spline/clamp copy', !/function spline\(/.test(t) && !/function clamp\(/.test(t));
}
/* screener keeps its maxTicks cmpNiceTicks (different semantics) */
chk('screener cmpNiceTicks stays local', /function cmpNiceTicks\(min, max, maxTicks\)/.test(src('assets/js/screener-chart.js')));

const pages = [
  ['index.html', 'assets/js/ps-chart-math.js', 'assets/js/s2.js'],
  ['compare/index.html', '../assets/js/ps-chart-math.js', '../assets/js/compare.js'],
  ['screener.html', 'assets/js/ps-chart-math.js', 'assets/js/screener-chart.js'],
];
const pinOf = (t, name) => [...t.matchAll(new RegExp(name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '\\?v=([A-Za-z0-9_-]+)', 'g'))].map(m => m[1]);
const sharedPins = new Set();
for (const [page, shared, consumer] of pages) {
  const t = src(page);
  pinOf(t, shared).forEach(v => sharedPins.add(v));
  chk(page + ' loads pinned ps-chart-math before pinned consumer',
    pinOf(t, shared).length === 1 && pinOf(t, consumer).length === 1 &&
    t.search(new RegExp(shared.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '\\?v=')) < t.search(new RegExp(consumer.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '\\?v=')));
}
chk('ps-chart-math pin consistent across pages', sharedPins.size === 1, [...sharedPins]);

console.log((f ? 'FAIL' : 'PASS') + ' chart_math_dedupe ' + (n - f) + '/' + n);
process.exit(f ? 1 : 0);
