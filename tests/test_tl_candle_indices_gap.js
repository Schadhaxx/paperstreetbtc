#!/usr/bin/env node
/* Stage 2 must-fix (16 Dec 2026): tlCandleIndices mapped the anchor to
   candle indices with a wall-clock offset from the first visible candle,
   so a hole (missing candles) BEFORE the anchor shifted every index.
   The anchor is now found by its own candle timestamp (binary search).
   Fails on the old code, passes on the fix.
   Run: node tests/test_tl_candle_indices_gap.js */
var fs = require('fs'), path = require('path');
var M = require('../assets/js/btcchart-ta.js');
var fails = 0, n = 0;
function chk(name, ok, detail) { n++; if (ok) console.log('ok', name); else { fails++; console.log('FAIL', name, detail === undefined ? '' : JSON.stringify(detail)); } }
function eq(a, b) { return JSON.stringify(a) === JSON.stringify(b); }
function close(a, b) { return typeof a === 'number' && Math.abs(a - b) < 1e-9; }
var H = 3600 * 1000, D = 24 * H, t0 = Date.parse('2026-11-20T21:00:00Z');

/* 1h candles with a 48 h weekend-sized hole before the anchor. */
var gap = [t0, t0 + H, t0 + 2 * H, t0 + 51 * H, t0 + 52 * H, t0 + 53 * H];
var idx = M.tlCandleIndices(gap, t0 + 51 * H, '1h');
chk('gap before anchor: anchor candle is index 0, one step per candle', eq(idx, [-3, -2, -1, 0, 1, 2]), idx);

/* Sloped price at the live edge: anchor + slope x 2 (two candles after the anchor). */
var sl = {kind: 'support', slope: -10, anchor: {t: new Date(t0 + 51 * H).toISOString(), price: 100}};
chk('gap fixture anchor timestamp matches', Date.parse(sl.anchor.t) === t0 + 51 * H, Date.parse(sl.anchor.t) - t0);
var edge = M.tlSlopedPriceAt(sl, gap, '1h');
chk('gap before anchor: edge price = anchor + slope x 2', close(edge, 80), edge);

/* Hole before AND after the anchor. */
var gap2 = [t0, t0 + H, t0 + 50 * H, t0 + 51 * H, t0 + 100 * H, t0 + 101 * H];
idx = M.tlCandleIndices(gap2, t0 + 50 * H, '1h');
chk('holes before and after anchor each count as one step', eq(idx, [-2, -1, 0, 1, 2, 3]), idx);

/* Daily line over weekly candles (step 7) with a missing week before the anchor. */
var wk = [t0, t0 + 7 * D, t0 + 21 * D, t0 + 28 * D];
idx = M.tlCandleIndices(wk, t0 + 21 * D, '1d');
chk('weekly candles, missing week before anchor: step 7, anchor 0', eq(idx, [-14, -7, 0, 7]), idx);

/* Anchor inside a gap snaps to the nearer candle; a tie keeps the earlier one. */
idx = M.tlCandleIndices(gap, t0 + 51 * H - 2 * H, '1h');
chk('anchor in a gap, nearer to the later candle -> that candle is 0', eq(idx, [-3, -2, -1, 0, 1, 2]), idx);
idx = M.tlCandleIndices(gap, t0 + 3 * H, '1h');
chk('anchor in a gap, nearer to the earlier candle -> that candle is 0', eq(idx, [-2, -1, 0, 1, 2, 3]), idx);
var even = [t0, t0 + H, t0 + 5 * H, t0 + 6 * H];
idx = M.tlCandleIndices(even, t0 + 3 * H, '1h');
chk('anchor mid-gap tie -> earlier candle is 0', eq(idx, [-1, 0, 1, 2]), idx);

/* Unchanged behaviour: no gap, anchor before the window, anchor past the live edge. */
var nogap = [t0, t0 + H, t0 + 2 * H, t0 + 3 * H];
chk('no gap: same as before', eq(M.tlCandleIndices(nogap, t0 + H, '1h'), [-1, 0, 1, 2]), M.tlCandleIndices(nogap, t0 + H, '1h'));
chk('anchor before window keeps timestamp offset', eq(M.tlCandleIndices(nogap, t0 - 10 * H, '1h'), [10, 11, 12, 13]));
var past = M.tlCandleIndices(nogap, t0 + 6 * H, '1h');
chk('anchor past live edge: every index negative (line not drawn)', past.length === 4 && past.every(function (v) { return v < 0; }), past);
chk('no times / bad anchor -> []', M.tlCandleIndices([], t0, '1h').length === 0 && M.tlCandleIndices(nogap, NaN, '1h').length === 0);

/* Pin: btcchart-ta.js loaded at the fresh ta37 pin. */
var panel = fs.readFileSync(path.join(__dirname, '..', 'assets/js/btcchart-panel.js'), 'utf8');
chk('pin: panel loads btcchart-ta.js pinned once, not ta22', new Set([...panel.matchAll(/btcchart-ta\.js\?v=([A-Za-z0-9_-]+)/g)].map(m => m[1])).size === 1 && panel.indexOf('btcchart-ta.js?v=ta22') === -1);
console.log('TL CANDLE INDICES GAP: ' + (fails ? 'FAIL' : 'PASS') + ' (' + (n - fails) + '/' + n + ' checks)');
process.exit(fails ? 1 : 0);
