#!/usr/bin/env node
/* Desk pill RSI (Dec 2026): the modal's Wilder's RSI(14) in
   assets/js/screener-indicator-chart.js (enhRSI), checked against a
   fixed known-answer vector computed independently in Python (the
   rsi_wilder twin in tests/test_ta_desk_draw.py) plus edge cases:
   null/NaN re-seed, flat series = 50, all-gain = 100, all-loss = 0,
   fewer than 15 bars. Loads the real chart file in a vm sandbox
   and checks the IndicatorChart.enhRSI test hook, like
   test_ta_lines_desk_ma.js does for enhMA.
   Run: node tests/test_ta_lines_desk_rsi.js */
const fs = require('fs'), path = require('path'), vm = require('vm');
const R = path.join(__dirname, '..');
let n = 0, f = 0;
const chk = (name, ok, info) => { n++; if (!ok) { f++; console.log('FAIL', name, info === undefined ? '' : JSON.stringify(info)); } else console.log('PASS', name); };
const close = (a, b, tol) => a != null && b != null && Math.abs(a - b) <= (tol || 1e-9);
const W = (closes) => closes.map((c) => ({ close: c }));
const allNull = (arr) => Array.isArray(arr) && arr.every((v) => v === null);

const src = fs.readFileSync(path.join(R, 'assets/js/screener-indicator-chart.js'), 'utf8');
const doc = { addEventListener() {}, documentElement: { getAttribute: () => 'dark' }, getElementById: () => null,
  querySelectorAll: () => [], querySelector: () => null, createElement: () => ({ appendChild() {}, setAttribute() {}, style: {} }),
  createTextNode: () => ({}), body: { appendChild() {} } };
const win = { addEventListener() {}, psC: (d) => d, document: doc };
const sb = { window: win, document: doc, fetch: () => Promise.reject(new Error('no net')), console };
vm.createContext(sb); vm.runInContext(src, sb);
const IC = win.IndicatorChart;
const rsi = IC && IC.enhRSI;

chk('panel exposes enhRSI hook', typeof rsi === 'function');

// Known-answer vector: 40 closes, RSI(14) values computed
// independently in Python (rsi_wilder twin). First value at index 14.
var C = [67210.5, 68115.25, 67980.0, 69420.75, 70110.0, 69850.5, 71230.25, 72480.0, 71900.5, 73150.75, 74200.0, 73890.25, 75120.5, 76340.0, 75880.75, 77100.5, 78450.25, 77920.0, 79100.75, 80320.5, 79840.25, 78650.0, 77420.75, 76210.5, 75300.0, 74180.25, 72950.5, 71840.0, 70920.75, 70110.5, 69480.0, 68920.25, 69480.0, 68920.25, 69480.0, 68920.25, 69480.0, 68920.25, 69480.0, 70110.5];
var want = [null, null, null, null, null, null, null, null, null, null, null, null, null, null, 85.66022991342258, 87.05859174795883, 88.4059406865998, 84.67625516867376, 86.08412718241112, 87.37457871796973, 84.06899373333579, 76.35859784691476, 69.29051948696122, 63.09785482876337, 58.83748419520013, 54.007837309001694, 49.22859380700692, 45.32779641786023, 42.33719970891976, 39.84200460110925, 37.966847522456824, 36.331992006019576, 39.15358592632493, 37.37005098323887, 40.29877214639917, 38.36665020158862, 41.392720182277, 39.314004187494135, 42.42765422949758, 45.80090788415297];
var got = rsi(W(C), 14);
chk('rsi14 known-answer vector length', Array.isArray(got) && got.length === want.length, got && got.length);
var vecOk = got.length === want.length;
for (var i = 0; i < want.length && vecOk; i++) {
  if (want[i] === null) vecOk = got[i] === null;
  else vecOk = close(got[i], want[i], 1e-9);
}
chk('rsi14 known-answer vector values', vecOk, got);

// Flat series reads 50 (neutral), from the first value on.
var flat = rsi(W(new Array(20).fill(100)), 14);
chk('rsi14 flat series first value at index 14', flat[13] === null && flat[14] === 50, flat);
chk('rsi14 flat series all 50 after seed', flat.slice(14).every(function (v) { return v === 50; }));

// All gains read 100, all losses read 0.
var up = []; for (var u = 0; u < 20; u++) up.push(100 + u);
var ru = rsi(W(up), 14);
chk('rsi14 all-gain series is 100', ru[14] === 100 && ru.slice(14).every(function (v) { return v === 100; }), ru);
var dn = []; for (var d = 0; d < 20; d++) dn.push(100 - d);
var rd = rsi(W(dn), 14);
chk('rsi14 all-loss series is 0', rd[14] === 0 && rd.slice(14).every(function (v) { return v === 0; }), rd);

// Fewer than 15 bars: no value yet. Exactly 15 bars: one value,
// at index 14.
chk('rsi14 on 14 bars is all null', allNull(rsi(W(C.slice(0, 14)), 14)));
var r15 = rsi(W(C.slice(0, 15)), 14);
chk('rsi14 on 15 bars has one value at index 14', r15.length === 15 && r15.slice(0, 14).every(function (v) { return v === null; }) && r15[14] != null, r15);

// Null / NaN re-seed: a bad close breaks the smoothing chain and
// the next valid run re-seeds after 14 changes — no value leaks
// across the break, and the last value is null when the final close
// itself is bad (that is what the note's fallback reads).
var seq = [];
for (var s = 0; s < 15; s++) seq.push(100 + s);
seq.push(null);
for (var t = 0; t < 15; t++) seq.push(115 + t);
var rn = rsi(W(seq), 14);
chk('rsi14 null breaks chain (value before, nulls after)', rn[14] === 100 && rn[15] === null && rn[16] === null, rn);
chk('rsi14 null re-seeds after 14 changes', rn.slice(17, 30).every(function (v) { return v === null; }) && rn[30] === 100, rn);
var seqNaN = seq.slice(); seqNaN[15] = NaN;
var rnan = rsi(W(seqNaN), 14);
chk('rsi14 NaN breaks chain like null', rnan[14] === 100 && rnan[15] === null && rnan[30] === 100, rnan);
var seqBadEnd = C.slice(0, 20); seqBadEnd.push(null);
var rbe = rsi(W(seqBadEnd), 14);
chk('rsi14 bad final close gives null last value', rbe[rbe.length - 1] === null && rbe[14] != null, rbe);

// Empty input and a bad period fail closed, never a made-up value.
chk('rsi14 on empty input is empty', Array.isArray(rsi([], 14)) && rsi([], 14).length === 0);
chk('rsi14 period 1 is all null', allNull(rsi(W(C), 1)));

console.log('TA RSI:', f ? 'FAIL (' + f + '/' + n + ')' : 'PASS (' + n + ' checks)');
process.exit(f ? 1 : 0);
