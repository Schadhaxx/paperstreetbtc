#!/usr/bin/env node
/* Skunkworks 200-week MA prototype (test branch only): the panel's MA maths.
   Loads the real assets/js/btcchart-panel.js in a vm sandbox and checks
   the P._ma200 test hook against the shipped assets/data/ta-ma200.json
   fixture. The fixture's MA values are rounded to 2dp, so the hook's
   lookups are compared exactly.
   Run: node tests/test_ta_ma200.js */
const fs = require('fs'), path = require('path'), vm = require('vm');
const R = path.join(__dirname, '..');
let n = 0, f = 0;
const chk = (name, ok, info) => { n++; if (!ok) { f++; console.log('FAIL', name, info === undefined ? '' : JSON.stringify(info)); } else console.log('PASS', name); };

const fix = JSON.parse(fs.readFileSync(path.join(R, 'assets/data/ta-ma200.json'), 'utf8'));
const src = fs.readFileSync(path.join(R, 'assets/js/btcchart-panel.js'), 'utf8');
const doc = { addEventListener() {}, documentElement: { getAttribute: () => 'dark' }, getElementById: () => null,
  querySelectorAll: () => [], querySelector: () => null, createElement: () => ({ appendChild() {}, setAttribute() {}, style: {} }),
  createTextNode: () => ({}), body: { appendChild() {} } };
const P = { $: (id) => null, U: (p) => p, RAW: '', pill: null, menu: null,
  live: { usd: null, chg: null }, fmt: (v) => '$' + Math.round(v),
  curVal: (v) => v, curSym: () => '$', cadTag: () => '', CUR: { code: 'USD', rate: 1 },
  mp: null, panelReady: false };
const sb = { window: null, document: doc, console, fetch: () => Promise.reject(new Error('no net')), addEventListener() {} };
sb.window = sb; sb.window.__BTCP = P;
vm.createContext(sb); vm.runInContext(src, sb);

chk('panel exposes P._ma200 test hook', P._ma200 && typeof P._ma200.at === 'function' && typeof P._ma200.key === 'function' && typeof P._ma200.map === 'function');
const M = P._ma200;

chk('MA now = $68,349.48 (in-progress week)', M.at(fix, '2026-11-23') === 68349.48, M.at(fix, '2026-11-23'));
chk('MA last completed week = $68,165.88', M.at(fix, '2026-11-16') === 68165.88, M.at(fix, '2026-11-16'));
chk('MA mid-week uses its Monday', M.at(fix, '2026-11-25') === 68349.48, M.at(fix, '2026-11-25'));
chk('MA at Dec 2018 touch = $3,197.67', M.at(fix, '2018-12-10') === 3197.67, M.at(fix, '2018-12-10'));
chk('MA at Nov 2022 break = $24,091.15', M.at(fix, '2022-11-21') === 24091.15, M.at(fix, '2022-11-21'));
chk('MA first week = $125.51', M.at(fix, '2014-06-09') === 125.51, M.at(fix, '2014-06-09'));
chk('MA before the first MA week = null', M.at(fix, '2014-06-02') === null, M.at(fix, '2014-06-02'));
chk('MA in 2010 (no window yet) = null', M.at(fix, '2010-08-18') === null, M.at(fix, '2010-08-18'));
chk('Monday key of a Wednesday', M.key('2026-11-25') === '2026-11-23', M.key('2026-11-25'));
chk('Monday key of a Sunday is the previous Monday', M.key('2026-11-22') === '2026-11-16', M.key('2026-11-22'));
chk('Monday key of a Monday is itself', M.key('2026-11-23') === '2026-11-23', M.key('2026-11-23'));
chk('map holds all 651 weeks', Object.keys(M.map(fix)).length === 651, Object.keys(M.map(fix)).length);
chk('MA lookup matches every fixture week row', fix.weeks.every(function (w) { return M.at(fix, w[0]) === w[3]; }));
chk('fixture headline numbers', fix.maNow === 68349.48 && fix.priceVsMaNowPct === -11.49 && fix.weeksBelow === 58 && fix.weeksTotal === 651 && fix.longestBelowWeeks === 30);
chk('null / bad input fails closed', M.at(null, '2026-11-23') === null && M.at(fix, 'not-a-date') === null && M.key('not-a-date') === null);

/* Live fixes 1 (28 Nov 2026): below-MA shading covers completed weeks only,
   right-edge tags never overlap, lines default off, no projection-end tag. */
chk('hook exposes belowCompleted + spreadTags', typeof M.belowCompleted === 'function' && typeof M.spreadTags === 'function');
const below = M.belowCompleted(fix);
const allBelow = fix.weeks.filter(function (w) { return w[1] < w[3]; }).map(function (w) { return w[0]; });
chk('in-progress week 2026-11-23 (close < MA) is NOT shaded', fix.weeks[fix.weeks.length - 1][1] < fix.weeks[fix.weeks.length - 1][3] && !below['2026-11-23'], below['2026-11-23']);
chk('last completed week 2026-11-16 (close < MA) IS shaded', below['2026-11-16'] === true);
chk('shaded weeks = every below-MA week except the in-progress one', Object.keys(below).length === allBelow.length - 1 && allBelow.slice(0, -1).every(function (k) { return below[k]; }), [Object.keys(below).length, allBelow.length]);
chk('Jun 13 2022 week (first 2022 close under the MA) is shaded', below['2022-06-13'] === true);
const noAsOf = { weeks: [['2026-11-09', 1, 1, 2], ['2026-11-16', 1, 1, 2], ['2026-11-23', 1, 1, 2]] };
const b2 = M.belowCompleted(noAsOf);
chk('no asOf: the last fixture week counts as in progress', b2['2026-11-09'] && b2['2026-11-16'] && !b2['2026-11-23'], b2);
const sunAsOf = { asOf: '2026-11-29', weeks: [['2026-11-16', 1, 1, 2], ['2026-11-23', 1, 1, 2]] };
chk('asOf on the Sunday: that week is complete', M.belowCompleted(sunAsOf)['2026-11-23'] === true);
chk('belowCompleted fails closed on bad input', Object.keys(M.belowCompleted(null)).length === 0 && Object.keys(M.belowCompleted({ weeks: 'x' })).length === 0);
const sp = M.spreadTags([100, 110], 27, 0, 300);
chk('2 close tags: 27px apart around their midpoint (old rule)', Math.abs(sp[0] - 91.5) < 1e-9 && Math.abs(sp[1] - 118.5) < 1e-9, sp);
const sp2 = M.spreadTags([100, 200], 27, 0, 300);
chk('2 far tags: untouched', sp2[0] === 100 && sp2[1] === 200, sp2);
const ys4 = [150, 140, 146, 155]; // BTC, MA, support, trigger-like cluster
const sp4 = M.spreadTags(ys4, 21, 9, 291);
const ord = ys4.map(function (y, i) { return i; }).sort(function (a, b) { return ys4[a] - ys4[b]; });
let okGap = true, okOrder = true;
for (let k = 1; k < ord.length; k++) { if (sp4[ord[k]] - sp4[ord[k - 1]] < 21 - 1e-9) okGap = false; if (sp4[ord[k]] < sp4[ord[k - 1]]) okOrder = false; }
chk('4 clustered tags: every pair >= 21px apart', okGap, sp4);
chk('4 clustered tags: screen order kept (tag above = value above)', okOrder, sp4);
chk('4 clustered tags: cluster centred on the mean', Math.abs(sp4.reduce(function (a, b) { return a + b; }, 0) / 4 - ys4.reduce(function (a, b) { return a + b; }, 0) / 4) < 1e-9, sp4);
const spEdge = M.spreadTags([10, 12, 14], 21, 9, 291);
chk('tags near the top are shifted inside the plot', Math.min.apply(null, spEdge) >= 9 - 1e-9 && spEdge[1] - spEdge[0] >= 21 - 1e-9 && spEdge[2] - spEdge[1] >= 21 - 1e-9, spEdge);
chk('trigger above support swaps nothing (stable on ties)', JSON.stringify(M.spreadTags([50, 50], 27, 0, 300)) === JSON.stringify([36.5, 63.5]));
chk('lines default OFF (TA plan: overlays off by default)', /MA200_ON=false,ma200FailAt=0;/.test(src) && /FLOOR_ON=false,floorFailAt=0;/.test(src));
chk('no tag on the projection end (projTag:false); support + trigger tags named', /projTag:false/.test(src) && /pre:'Support '/.test(src) && /pre:'Trigger '/.test(src));
chk('shading never runs past the last data point', /_x1=_bi<=v1\?X\(_bi\):X\(v1\);/.test(src) && !/_x1=_bi<=v1\?X\(_bi\):L\+iw;/.test(src)); /* Pinch-to-zoom: the shading loop runs over absolute daily indices in the visible window [v0,v1], so the flush is X(v1), not X(n-1). */
chk('note carries a one-line shading legend', /Red shading = completed weeks that closed below the 200-week MA\./.test(src));
chk('note is tagged bc-nt-ltl when the lines draw (clock shows it)', /classList\.toggle\('bc-nt-ltl'/.test(src));
const clockCss = fs.readFileSync(path.join(R, 'clock/clock-v4.css'), 'utf8');
chk('clock CSS shows .bc-nt.bc-nt-ltl outside full screen', /html:not\(\.v4-fs-on\) body\.ps-clock \.v4-stage \.bc-nt\.bc-nt-ltl\{display:block !important/.test(clockCss));
chk('no STRF/STRK/STRD in the panel', !/\bSTR[FKD]\b/.test(src));

/* Site Launch follow-ups (live fixes 1): chips in view, spacing, freeze-safe cron. */
const taCss = fs.readFileSync(path.join(R, 'assets/css/btcchart-ta.css'), 'utf8');
chk('5Y/10Y chip row wraps (no side-scroll) via bc-row2-ltl', /#bcRow2\.bc-row2-ltl\{flex-wrap:wrap;row-gap:6px;column-gap:8px\}/.test(taCss) && /#bcRow2\.bc-row2-ltl #bcLg\{display:contents!important\}/.test(taCss));
chk('panel toggles bc-row2-ltl via the shared ltl hook (line + candles, 16 Dec 2026) and clears it on 1D', /classList\.toggle\('bc-row2-ltl',!!show\)/.test(src) && (src.match(/classList\.remove\('bc-row2-ltl'\)/g) || []).length === 1);
chk('trend + MA chips moved right after BTC', /_lg\.insertBefore\(_mb0,_bk\.nextSibling\);_lg\.insertBefore\(flBtn,_bk\.nextSibling\);/.test(src));
chk('panel loads btcchart-ta.css pinned once', new Set([...src.matchAll(/btcchart-ta\.css\?v=([A-Za-z0-9_-]+)/g)].map(m => m[1])).size === 1);
const wf = fs.readFileSync(path.join(R, '.github/workflows/ta-lines-refresh.yml'), 'utf8');
chk("ta-lines-refresh runs at 02:45 UTC (outside the 8:00-9:30 PM ET freeze)", /- cron: '45 2 \* \* \*'/.test(wf) && !/- cron: '30 1 \* \* \*'/.test(wf));
// 02:45 UTC in ET: 21:45 EST / 22:45 EDT, both after 21:30
chk('02:45 UTC is after 9:30 PM ET in both EST and EDT', (2 * 60 + 45 - 5 * 60 + 1440) % 1440 > 21 * 60 + 30 && (2 * 60 + 45 - 4 * 60 + 1440) % 1440 > 21 * 60 + 30);

console.log('TA MA200 JS TESTS', n, 'FAIL', f);
process.exit(f ? 1 : 0);
