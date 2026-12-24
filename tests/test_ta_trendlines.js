#!/usr/bin/env node
/* TA Stage 4 trendline unit tests (21 Nov 2026): the pure functions in
   assets/js/btcchart-ta.js — header validation + per-timeframe checks,
   per-timeframe staleness (pack rule 6: 2x interval + grace, measured
   from the last bar OPEN), the chart->timeframe map, sloped prices in
   candle-index space, the ref-port selector (tlSelectLines, run against
   the pack's cases in test_ta_pack_cases.js), the browser multi-tf
   selector (tlSelectLinesForChart, same-or-higher), and labels.
   Text output, no chart, no network. Run: node tests/test_ta_trendlines.js */
var M = require('../assets/js/btcchart-ta.js');
var fails = 0, n = 0;
function chk(name, ok, detail) { n++; if (ok) { console.log('ok', name); } else { fails++; console.log('FAIL', name, detail === undefined ? '' : String(detail).slice(0, 200)); } }
function close(a, b, tol) { if (a === null || b === null) return a === b; return Math.abs(a - b) <= (tol || 1e-9 * Math.max(1, Math.abs(b))); }

/* --- a minimal valid schema-1 file (same shape as the job emits) --- */
function tf(asOf, levels, sloped, missS, missR) {
  return {asOf: asOf, atr: 700, lastClose: 77500, levels: levels, sloped: sloped,
    missingSupport: !!missS, missingResistance: !!missR};
}
function lvl(price, kind, ext, brk) {
  return {price: price, kind: kind, score: 2.5, rawScore: 4.0, distAtr: 2.0,
    touches: 3, lastTouch: '2026-10-29T00:00:00Z', ageCandles: 5,
    broken: !!brk, held: false, extreme: !!ext};
}
function slp(kind, slope, anchorT, anchorP, priceNow) {
  return {kind: kind, slope: slope, anchor: {t: anchorT, price: anchorP},
    touches: 5, score: 5.0, rawScore: 6.0, distAtr: 1.0, priceNow: (priceNow === undefined ? anchorP : priceNow),
    broken: false, held: false};
}
function validFile() {
  return {v: 1, kind: 'ta-lines', asOf: '2026-10-30T20:00:00Z', timeframes: {
    '1h': tf('2026-10-30T19:00:00Z',
      [lvl(79200, 'resistance', false, false), lvl(78400, 'resistance', false, true), lvl(76300, 'support', false, false), lvl(74800, 'support', true, false)],
      [slp('support', 30, '2026-10-30T08:00:00Z', 75500), slp('resistance', -20, '2026-10-30T10:00:00Z', 79800)], false, false),
    '4h': tf('2026-10-30T16:00:00Z',
      [lvl(79500, 'resistance', false, false)],
      [slp('support', 120, '2026-10-30T00:00:00Z', 74000), slp('support', 90, '2026-10-29T20:00:00Z', 73000)], true, false),
    '1d': tf('2026-10-30T00:00:00Z',
      [lvl(81000, 'resistance', false, false), lvl(75000, 'support', false, false)],
      [slp('support', -35.2898, '2025-02-28T00:00:00Z', 78167.81, 56676)], false, false)}};
}

/* --- tlValidate: header only; partial files fail closed per timeframe --- */
chk('validate: real-shape file is valid', M.tlValidate(validFile()).ok);
chk('validate: null is invalid', !M.tlValidate(null).ok);
chk('validate: wrong version is invalid', !M.tlValidate({v: 2, kind: 'ta-lines', timeframes: validFile().timeframes}).ok);
chk('validate: wrong kind is invalid', !M.tlValidate({v: 1, kind: 'nope', timeframes: validFile().timeframes}).ok);
chk('validate: no timeframes object is invalid', !M.tlValidate({v: 1, kind: 'ta-lines'}).ok);
(function () { var f = validFile(); delete f.timeframes['4h']; chk('validate: partial file (missing 4h) is header-valid — per-tf fail-closed', M.tlValidate(f).ok); })();

/* --- tlTfOk: the ref's _tf_ok (keys + arrays); caps are the job's --- */
chk('tfOk: real timeframe is ok', M.tlTfOk(validFile().timeframes['1h']));
(function () { var f = validFile(); delete f.timeframes['1h'].sloped; chk('tfOk: missing sloped key is not ok', !M.tlTfOk(f.timeframes['1h'])); })();
(function () { var f = validFile(); f.timeframes['1h'].levels = 'nope'; chk('tfOk: levels not an array is not ok', !M.tlTfOk(f.timeframes['1h'])); })();
(function () { var f = validFile(); f.timeframes['1h'].levels.push(lvl(80000, 'resistance', false, false)); chk('tfOk: 5 levels is ok — caps are the job\u2019s validate(), the front end draws what is in the file', M.tlTfOk(f.timeframes['1h'])); })();
(function () { var f = validFile(); f.timeframes['1d'].asOf = 'junk'; chk('tfOk: bad asOf string is ok (staleness handles it, not validity)', M.tlTfOk(f.timeframes['1d'])); })();

/* --- tlIsStale: pack rule 6 — 2x the interval + grace, from the bar open --- */
var NOW = Date.parse('2026-10-30T20:00:00Z');
chk('stale: 1h at exactly 2h20m is fresh', !M.tlIsStale('1h', NOW - (2 * 3600 + 20 * 60) * 1000, NOW));
chk('stale: 1h at 2h20m + 1 s is stale', M.tlIsStale('1h', NOW - (2 * 3600 + 20 * 60) * 1000 - 1000, NOW));
chk('stale: 1h at 55 min is fresh (a fresh file\u2019s asOf is already 0-60 min old)', !M.tlIsStale('1h', NOW - 55 * 60 * 1000, NOW));
chk('stale: 1h at 10 min is fresh', !M.tlIsStale('1h', NOW - 10 * 60 * 1000, NOW));
chk('stale: 4h at exactly 8h30m is fresh', !M.tlIsStale('4h', NOW - (8 * 3600 + 30 * 60) * 1000, NOW));
chk('stale: 4h at 8h30m + 1 s is stale', M.tlIsStale('4h', NOW - (8 * 3600 + 30 * 60) * 1000 - 1000, NOW));
chk('stale: 4h at 5 h is fresh (a fresh 4h file is 4-8 h old — last complete bucket)', !M.tlIsStale('4h', NOW - 5 * 3600 * 1000, NOW));
chk('stale: 1d at exactly 50 h is fresh', !M.tlIsStale('1d', NOW - 50 * 3600 * 1000, NOW));
chk('stale: 1d at 50 h + 1 s is stale', M.tlIsStale('1d', NOW - 50 * 3600 * 1000 - 1000, NOW));
chk('stale: 1d at 5 h is fresh', !M.tlIsStale('1d', NOW - 5 * 3600 * 1000, NOW));
chk('stale: bad asOf is stale', M.tlIsStale('1h', NaN, NOW));
chk('stale: unknown tf is stale', M.tlIsStale('2h', NOW - 1000, NOW));

/* --- tlChartTf --- */
chk('chartTf: 1D line -> 1h', M.tlChartTf({rng: '1D', CT: 'line'}) === '1h');
chk('chartTf: 1D 1h candles -> 1h', M.tlChartTf({rng: '1D', CT: '1h'}) === '1h');
chk('chartTf: 1D 4h candles -> 4h', M.tlChartTf({rng: '1D', CT: '4h'}) === '4h');
chk('chartTf: 1W 4h candles -> 4h', M.tlChartTf({rng: '1W', RGCT: 'candles', RGGRAN: '4h'}) === '4h');
chk('chartTf: 1W line -> 1d', M.tlChartTf({rng: '1W', RGCT: 'line'}) === '1d');
chk('chartTf: 1W daily candles -> 1d', M.tlChartTf({rng: '1W', RGCT: 'candles', RGGRAN: 'daily'}) === '1d');
chk('chartTf: 1M weekly candles -> 1d', M.tlChartTf({rng: '1M', RGCT: 'candles', RGGRAN: 'weekly'}) === '1d');
chk('chartTf: 1M monthly candles -> 1d', M.tlChartTf({rng: '1M', RGCT: 'candles', RGGRAN: 'monthly'}) === '1d');
chk('chartTf: 3M line -> 1d', M.tlChartTf({rng: '3M', RGCT: 'line'}) === '1d');
chk('chartTf: 6M/YTD/1Y -> 1d', M.tlChartTf({rng: '6M', RGCT: 'line'}) === '1d' && M.tlChartTf({rng: 'YTD', RGCT: 'line'}) === '1d' && M.tlChartTf({rng: '1Y', RGCT: 'candles', RGGRAN: 'daily'}) === '1d');
chk('chartTf: 5Y/10Y/Max -> null', M.tlChartTf({rng: '5Y', RGCT: 'line'}) === null && M.tlChartTf({rng: '10Y', RGCT: 'line'}) === null && M.tlChartTf({rng: 'Max', RGCT: 'line'}) === null);
chk('chartTf: no state -> null', M.tlChartTf(null) === null && M.tlChartTf({}) === null);

/* --- tlSlopedPriceAt / tlCandleIndices: explicit candle-index array
   (item 9, 16 Dec 2026), not wall-clock elapsed time --- */
var sl1 = slp('support', -39.1838, '2026-10-31T21:00:00Z', 77283.19);
chk('sloped: price at anchor is the anchor price', close(M.tlSlopedPriceAt(sl1, [Date.parse('2026-10-31T21:00:00Z')], '1h'), 77283.19));
chk('sloped: 1h line 12 hourly candles after anchor', close(M.tlSlopedPriceAt(sl1, [Date.parse('2026-10-31T21:00:00Z'), Date.parse('2026-11-01T09:00:00Z')], '1h'), 77283.19 - 39.1838 * 12));
var slD = slp('support', -35.2898, '2025-02-28T00:00:00Z', 78167.81);
chk('sloped: 1d line 10 daily candles after anchor', close(M.tlSlopedPriceAt(slD, [Date.parse('2025-02-28T00:00:00Z'), Date.parse('2025-03-10T00:00:00Z')], '1d'), 78167.81 - 35.2898 * 10));
var slW = slp('support', -100, '2026-10-30T00:00:00Z', 70000);
chk('sloped: Friday anchor to Monday is 3 daily candles, not 1', close(M.tlSlopedPriceAt(slW, [Date.parse('2026-10-30T00:00:00Z'), Date.parse('2026-11-02T00:00:00Z')], '1d'), 69700));
chk('sloped: 4h line 8 h after anchor is 2 intervals', close(M.tlSlopedPriceAt(slp('resistance', -50, '2026-10-30T00:00:00Z', 80000), [Date.parse('2026-10-30T00:00:00Z'), Date.parse('2026-10-30T08:00:00Z')], '4h'), 79900));
/* The index array walks candle by candle: a hole between visible
   candles is ONE step, however long it lasted (pack rule 8). */
(function () {
  var t0 = Date.parse('2026-11-20T21:00:00Z'), H = 3600 * 1000;
  var times = [t0, t0 + H, t0 + 2 * H, t0 + 51 * H, t0 + 52 * H];
  var idx = M.tlCandleIndices(times, t0, '1h');
  chk('indices: weekend hole is one index step (0,1,2,3,4)',
    JSON.stringify(idx) === JSON.stringify([0, 1, 2, 3, 4]), JSON.stringify(idx));
  var sl = slp('support', -10, '2026-11-20T21:00:00Z', 100);
  chk('sloped: edge across the hole is 60 by index, not ~-420 by wall clock',
    close(M.tlSlopedPriceAt(sl, times, '1h'), 60));
  /* Finer visible candles under a coarser line: hourly points step
     1/24 of a daily candle; weekly candles step 7. */
  var hourly = []; for (var i = 0; i <= 24; i++) hourly.push(t0 + i * H);
  chk('indices: 24 hourly points = 1 daily candle',
    close(M.tlCandleIndices(hourly, t0, '1d')[24], 1));
  var weekly = [t0, t0 + 7 * 24 * H, t0 + 14 * 24 * H];
  chk('indices: weekly candles step 7 daily candles',
    JSON.stringify(M.tlCandleIndices(weekly, t0, '1d')) === JSON.stringify([0, 7, 14]));
  /* Anchor before the visible window: initial offset in line-candle
     units, then one step per visible candle. */
  var win = [t0 + 10 * H, t0 + 11 * H, t0 + 60 * H];
  chk('indices: anchor before window offsets, hole still one step',
    JSON.stringify(M.tlCandleIndices(win, t0, '1h')) === JSON.stringify([10, 11, 12]));
  /* Dwight's Stage 2 must-fix (16 Dec 2026): a hole BEFORE the
     anchor must not shift the indices. The anchor is the candle
     after a 49 h hole, so it is index 0 and its neighbours are
     -1/+1/+2 by array position — the old wall-clock offset from
     the first visible candle gave [-49,-48,-47,-46]. */
  var holeFirst = [t0, t0 + 49 * H, t0 + 50 * H, t0 + 51 * H];
  chk('indices: hole before anchor does not shift (anchor inside window)',
    JSON.stringify(M.tlCandleIndices(holeFirst, t0 + 49 * H, '1h')) === JSON.stringify([-1, 0, 1, 2]),
    JSON.stringify(M.tlCandleIndices(holeFirst, t0 + 49 * H, '1h')));
  var slHole = slp('support', -10, new Date(t0 + 49 * H).toISOString(), 100);
  chk('sloped: edge with hole before anchor is 80 by index, not wall-clock',
    close(M.tlSlopedPriceAt(slHole, holeFirst, '1h'), 80));
  /* Anchor between visible candles: fraction of that one step
     (daily anchor 3 days into a weekly candle = 3 of 7 units),
     and a hole before it still does not shift the count. */
  var wkHole = [t0, t0 + 30 * 24 * H, t0 + 37 * 24 * H];
  chk('indices: anchor inside a weekly candle after a hole',
    JSON.stringify(M.tlCandleIndices(wkHole, t0 + 33 * 24 * H, '1d')) === JSON.stringify([-7, 0, 7])  /* Dwight binary-search anchor: nearest candle is 0 */,
    JSON.stringify(M.tlCandleIndices(wkHole, t0 + 33 * 24 * H, '1d')));
  chk('indices: no times / bad anchor -> []',
    M.tlCandleIndices([], t0, '1h').length === 0 && M.tlCandleIndices(times, NaN, '1h').length === 0);
})();
/* Anchor-missing (item 10): no anchor / bad anchor -> NaN price, the
   selector omits the line cleanly, other lines still draw. */
chk('anchor-missing: tlSlopedPriceAt is NaN, never throws',
  isNaN(M.tlSlopedPriceAt({kind: 'support', slope: -10}, [0], '1h'))
  && isNaN(M.tlSlopedPriceAt({kind: 'support', slope: -10, anchor: null}, [0], '1h'))
  && isNaN(M.tlSlopedPriceAt({kind: 'support', slope: -10, anchor: {t: 'junk', price: 100}}, [0], '1h'))
  && isNaN(M.tlSlopedPriceAt(null, [0], '1h')));
(function () {
  var f = validFile();
  delete f.timeframes['1h'].sloped[0].anchor;
  var b = M.tlSelectLinesForChart(f, '1h', 77500, Date.parse('2026-10-30T20:00:00Z'), [Date.parse('2026-10-30T20:00:00Z')]);
  chk('anchor-missing: browser selector omits it, rest still draw',
    b.drawn.length === 11 && b.omitted.some(function (l) { return l.type === 'sloped' && l.omit === 'no live edge'; }),
    'drawn=' + b.drawn.length + ' omitted=' + JSON.stringify(b.omitted));
  var r = M.tlSelectLines(f, '1h', '1h', 77500, Date.parse('2026-10-30T20:00:00Z'), null);
  chk('anchor-missing: pack selector omits it cleanly (priceNow fallback needs an anchor too)',
    r.length === 5, JSON.stringify(r));
})();

/* --- tlSelectLines: the ref port — rules 1, 3, 4, 5, 6, 8 --- */
var LAST = Date.parse('2026-10-30T20:00:00Z'); /* last visible candle time */
var r = M.tlSelectLines(validFile(), '1h', '1h', 77500, NOW, null);
chk('select: all 6 1h lines draw when on the right side of live close', r.length === 6, JSON.stringify(r));
chk('select: broken:true resistance draws as a normal line', r.some(function (l) { return l.price === 78400 && l.kind === 'resistance' && l.style === 'ranked'; }));
chk('select: EXT draws with style ext + label range low', r.some(function (l) { return l.price === 74800 && l.style === 'ext' && l.label === 'range low'; }));
chk('select: sloped lines fall back to priceNow with no candles', (function () {
  var s = r.filter(function (l) { return l.price === 75500 || l.price === 79800; });
  return s.length === 2;
})(), JSON.stringify(r));
chk('select: 1d lines draw on a 1h chart, labelled 1d (rule 5 same-or-higher)', (function () {
  var d = M.tlSelectLines(validFile(), '1d', '1h', 77500, NOW, null);
  return d.length === 3 && d.every(function (l) { return l.tf_label === '1d'; });
})());
chk('select: 1h lines do NOT draw on a 1d chart (rule 5 lower tf)', M.tlSelectLines(validFile(), '1h', '1d', 77500, NOW, null).length === 0);
chk('select: support above a 76000 live close is omitted (rule 3)', M.tlSelectLines(validFile(), '1h', '1h', 76000, NOW, null).every(function (l) { return l.price !== 76300; }));
chk('select: resistance below an 80000 live close is omitted (rule 3)', M.tlSelectLines(validFile(), '1h', '1h', 80000, NOW, null).every(function (l) { return l.price !== 79200; }));
chk('select: line exactly at live close draws (rule 3, equal allowed)', M.tlSelectLines(validFile(), '1h', '1h', 76300, NOW, null).some(function (l) { return l.price === 76300; }));
chk('select: missingSupport=true does NOT hide sloped supports (rule 1)', (function () {
  var d = M.tlSelectLines(validFile(), '4h', '4h', 77500, NOW, null);
  return d.filter(function (l) { return l.kind === 'support'; }).length === 2;
})());
chk('select: stale timeframe draws nothing (rule 6)', (function () {
  var f = validFile(); f.timeframes['1h'].asOf = '2026-10-30T17:00:00Z'; /* 3 h old > 2h20m */
  return M.tlSelectLines(f, '1h', '1h', 77500, NOW, null).length === 0;
})());
chk('select: invalid header draws nothing', M.tlSelectLines({v: 2, kind: 'ta-lines', timeframes: {}}, '1h', '1h', 77500, NOW, null).length === 0);
chk('select: partial file — present fresh 1h still draws', (function () {
  var f = validFile(); delete f.timeframes['4h'];
  return M.tlSelectLines(f, '1h', '1h', 77500, NOW, null).length === 6;
})());
/* The pack's gap case, inline: five 1h candles with a weekend-sized hole. */
var gapFile = {v: 1, kind: 'ta-lines', asOf: '2026-11-23T01:30:00Z', timeframes: {
  '1h': {asOf: '2026-11-23T01:00:00Z', lastClose: 60, atr: 5, levels: [], sloped: [{kind: 'support', slope: -10, anchor: {t: '2026-11-20T21:00:00Z', price: 100}, touches: 3, score: 1, rawScore: 1, distAtr: 0.5, priceNow: 60, broken: false, held: false}], missingSupport: true, missingResistance: true},
  '4h': {asOf: '2026-11-23T00:00:00Z', lastClose: 55700, atr: 800, levels: [], sloped: [], missingSupport: false, missingResistance: false},
  '1d': {asOf: '2026-11-21T00:00:00Z', lastClose: 55700, atr: 800, levels: [], sloped: [], missingSupport: false, missingResistance: false}}};
var gapCandles = [[1795208400000, 100, 101, 99, 100], [1795212000000, 90, 101, 99, 90], [1795215600000, 80, 101, 99, 80], [1795392000000, 70, 101, 99, 70], [1795395600000, 60, 101, 99, 60]];
chk('select: gap case edge is 60 by index (4 steps), not wall-clock (~52 h)', (function () {
  var g = M.tlSelectLines(gapFile, '1h', '1h', 60, '2026-11-23T01:30:00Z', gapCandles);
  return g.length === 1 && g[0].endpoints && g[0].endpoints[0].price === 100 && g[0].endpoints[1].price === 60 && g[0].endpoints[1].t === '2026-11-23T01:00:00Z';
})());
chk('select: anchor not in the candle list omits the sloped line (spec rule 8)', (function () {
  var f = JSON.parse(JSON.stringify(gapFile)); f.timeframes['1h'].sloped[0].anchor.t = '2026-11-20T20:00:00Z';
  return M.tlSelectLines(f, '1h', '1h', 60, '2026-11-23T01:30:00Z', gapCandles).length === 0;
})());
chk('select: gap case with no candles falls back to priceNow', (function () {
  var g = M.tlSelectLines(gapFile, '1h', '1h', 60, '2026-11-23T01:30:00Z', null);
  return g.length === 1 && g[0].price === 60 && !g[0].endpoints;
})());

/* --- tlSelectLinesForChart: browser multi-tf selection --- */
var B = M.tlSelectLinesForChart(validFile(), '1h', 77500, NOW, LAST);
chk('browser: 1h chart draws 12 lines (1h 6 + 4h 3 + 1d 3)', B.drawn.length === 12 && B.omitted.length === 0, 'drawn=' + B.drawn.length);
chk('browser: 1h chart freshTfs are all three', B.freshTfs.join(',') === '1h,4h,1d' && B.perTf['1h'] === 'live' && B.perTf['4h'] === 'live' && B.perTf['1d'] === 'live');
chk('browser: 4h chart draws 6 lines (4h 3 + 1d 3), no 1h', (function () {
  var b4 = M.tlSelectLinesForChart(validFile(), '4h', 77500, NOW, LAST);
  return b4.drawn.length === 6 && b4.drawn.every(function (l) { return l.tf !== '1h'; }) && b4.freshTfs.join(',') === '4h,1d';
})());
chk('browser: 1d chart draws 3 lines (1d only)', (function () {
  var b1 = M.tlSelectLinesForChart(validFile(), '1d', 77500, NOW, LAST);
  return b1.drawn.length === 3 && b1.drawn.every(function (l) { return l.tf === '1d'; }) && b1.freshTfs.join(',') === '1d';
})());
chk('browser: stale 1h still draws 4h + 1d (6 lines), perTf 1h stale', (function () {
  var f = validFile(); f.timeframes['1h'].asOf = '2026-10-30T17:00:00Z';
  var b = M.tlSelectLinesForChart(f, '1h', 77500, NOW, LAST);
  return b.drawn.length === 6 && b.freshTfs.join(',') === '4h,1d' && b.perTf['1h'] === 'stale' && b.perTf['4h'] === 'live';
})());
chk('browser: all tfs stale draws nothing, freshTfs empty', (function () {
  var f = validFile();
  f.timeframes['1h'].asOf = '2026-10-30T17:00:00Z';
  f.timeframes['4h'].asOf = '2026-10-30T11:00:00Z'; /* 9 h > 8h30m */
  f.timeframes['1d'].asOf = '2026-10-28T17:00:00Z'; /* 51 h > 50h */
  var b = M.tlSelectLinesForChart(f, '1h', 77500, NOW, LAST);
  return b.drawn.length === 0 && b.freshTfs.length === 0;
})());
chk('browser: invalid header is fileOk false, reason bad schema', (function () {
  var b = M.tlSelectLinesForChart({v: 2, kind: 'ta-lines', timeframes: {}}, '1h', 77500, NOW, LAST);
  return !b.fileOk && b.fileReason === 'bad schema';
})());
chk('browser: partial file (missing 4h) still draws 1h + 1d (9 lines)', (function () {
  var f = validFile(); delete f.timeframes['4h'];
  var b = M.tlSelectLinesForChart(f, '1h', 77500, NOW, LAST);
  return b.drawn.length === 9 && b.perTf['4h'] === 'missing' && b.freshTfs.join(',') === '1h,1d';
})());
chk('browser: 1d sloped edge uses the 1d interval (Feb 2025 anchor, ~56647)', (function () {
  var s = B.drawn.filter(function (l) { return l.type === 'sloped' && l.tf === '1d'; });
  return s.length === 1 && close(s[0].edgePrice, 56646.88, 1);
})());

/* --- tlLabel --- */
chk('label: ranked support is S + price (item 4)', M.tlLabel({kind: 'support', price: 76300, extreme: false, tf: '1h'}, '1h') === 'S $76,300');
chk('label: ranked resistance is R + price (item 4)', M.tlLabel({kind: 'resistance', price: 79200, extreme: false, tf: '1h'}, '1h') === 'R $79,200');
chk('label: EXT support is "range low"', M.tlLabel({kind: 'support', price: 74800, extreme: true, tf: '1h'}, '1h') === 'S range low $74,800');
chk('label: EXT resistance is "range high"', M.tlLabel({kind: 'resistance', price: 81000, extreme: true, tf: '1d'}, '1d') === 'R range high $81,000');
chk('label: foreign timeframe + kind are prefixed', M.tlLabel({kind: 'resistance', price: 65286, extreme: false, tf: '1d'}, '1h') === '1d R $65,286');
chk('label: foreign EXT is prefixed and labelled', M.tlLabel({kind: 'support', price: 57655, extreme: true, tf: '1d'}, '1h') === '1d S range low $57,655');

/* --- tlLabel: anchored to the level's own USD price (Job 4, 22 Nov 2026) ---
   The old fmtP path converted USD->CAD at the LIVE rate, so the same fixed
   level drifted C$83,548 -> 83,637 -> 83,646 as the FX rate ticked. tlLabel
   no longer takes a formatter: the label is always the level's own USD
   price, so it changes only when the file changes. */
chk('label: a level ignores a live-rate CAD formatter (Job 4 anchor)', M.tlLabel({kind: 'support', price: 60000, extreme: false, tf: '1d'}, '1d', function (v) { return 'C$' + Math.round(v * 1.39247).toLocaleString('en-US'); }) === 'S $60,000');
chk('label: the same level labels identically at another FX rate (Job 4 anchor)', M.tlLabel({kind: 'support', price: 60000, extreme: false, tf: '1d'}, '1d', function (v) { return 'C$' + Math.round(v * 1.39410).toLocaleString('en-US'); }) === 'S $60,000');
chk('label: a sloped line ignores a live-rate CAD formatter (Job 4 anchor)', M.tlLabel({type: 'sloped', kind: 'resistance', edgePrice: 75860, extreme: false, tf: '1h'}, '1h', function (v) { return 'C$' + Math.round(v * 1.39410).toLocaleString('en-US'); }) === 'R $75,860');

/* --- tlLabel: sloped lines use edgePrice ($NaN fix, 21 Nov 2026) --- */
chk('label: every sloped line in the fixture labels its drawn right-edge value (within $1)', (function () {
  var s = B.drawn.filter(function (l) { return l.type === 'sloped'; });
  if (s.length !== 5) return false;
  return s.every(function (l) {
    var lab = M.tlLabel(l, '1h');
    if (!lab || lab.indexOf('NaN') >= 0) return false;
    var num = Number(lab.replace(/^(1h|4h|1d) /, '').replace(/^[RS] /, '').replace(/[$,]/g, ''));
    return isFinite(num) && Math.abs(num - l.edgePrice) <= 1;
  });
})());
chk('label: sloped line on its own tf labels S + price', M.tlLabel({type: 'sloped', kind: 'support', edgePrice: 75860, extreme: false, tf: '1h'}, '1h') === 'S $75,860');
chk('label: foreign-tf sloped line is prefixed', M.tlLabel({type: 'sloped', kind: 'support', edgePrice: 56646.88, extreme: false, tf: '1d'}, '1h') === '1d S $56,647');
chk('label: sloped line with NaN edgePrice hides its label (never $NaN)', M.tlLabel({type: 'sloped', kind: 'support', edgePrice: NaN, extreme: false, tf: '1h'}, '1h') === '');
chk('label: sloped line with missing edgePrice hides its label', M.tlLabel({type: 'sloped', kind: 'resistance', extreme: false, tf: '1h'}, '1h') === '');

/* --- tlPlaceLabels: items 5/6 (17 Dec 2026) --- */
chk('place: clear label stays at its line', M.tlPlaceLabels([{y:100,blockers:[]}],18,318)[0]===100);
chk('place: label on the LIVE pill stacks clear of it, nearest spot', (function(){
  var y=M.tlPlaceLabels([{y:100,blockers:[{y:100,h:16}]}],18,318)[0];
  return y===117; /* 16px pill + 1px gap, down first on a tie */
})());
chk('place: LIVE word blocker (h=12) needs only 15px clearance', (function(){
  var y=M.tlPlaceLabels([{y:80,blockers:[{y:80,h:12}]}],18,318)[0];
  return Math.abs(y-80)===15;
})());
chk('place: landscape short plot caps displacement (~18% of 125px = 23px, never 68)', (function(){
  /* Cluster of blockers around the ideal spot: old placer could go 68px. */
  var bl=[];for(var y=60;y<=110;y+=17)bl.push({y:y,h:16});
  var p=M.tlPlaceLabels([{y:85,blockers:bl}],18,143)[0];
  return p===null||Math.abs(p-85)<=23;
})());
chk('place: no clear spot inside the cap drops the pill (null), line still draws', (function(){
  var bl=[];for(var y=18;y<=318;y+=17)bl.push({y:y,h:16});
  return M.tlPlaceLabels([{y:160,blockers:bl}],18,318)[0]===null;
})());
chk('place: two labels 5px apart end at least 17px apart, both near their lines', (function(){
  var p=M.tlPlaceLabels([{y:100,blockers:[]},{y:105,blockers:[]}],18,318);
  return Math.abs(p[0]-p[1])>=17&&Math.abs(p[0]-100)<=17&&Math.abs(p[1]-105)<=17;
})());
chk('place: off-plot label is dropped', M.tlPlaceLabels([{y:5,blockers:[]},{y:400,blockers:[]}],18,318).join()===',');

/* --- tlCapCandleLines: item 7 (17 Dec 2026) --- */
chk('cap: broken hidden + 3 nearest kept, original order, reasons given', (function(){
  var lines=[{kind:'support',price:58000,broken:true},{kind:'support',price:50000},
    {kind:'support',price:60000},{kind:'resistance',price:65000},{kind:'resistance',price:70000}];
  var r=M.tlCapCandleLines(lines,62000);
  return r.drawn.map(function(l){return l.price;}).join() === '60000,65000,70000'
    && r.omitted.length===2 && /broken/.test(r.omitted[0].omit) && /3 nearest/.test(r.omitted[1].omit);
})());
chk('cap: 3 or fewer non-broken lines pass through untouched', (function(){
  var lines=[{kind:'support',price:60000},{kind:'resistance',price:65000}];
  var r=M.tlCapCandleLines(lines,62000);
  return r.drawn.length===2&&r.omitted.length===0;
})());
chk('cap: sloped lines rank by edgePrice', (function(){
  var lines=[{type:'sloped',kind:'support',edgePrice:61500},{kind:'support',price:40000},
    {kind:'resistance',price:90000},{kind:'resistance',price:63000}];
  var r=M.tlCapCandleLines(lines,62000);
  return r.drawn.length===3&&r.drawn[0].edgePrice===61500;
})());

chk('short: $41.9k style', M.tlShortFmt(41900) === '$41.9k' && M.tlShortFmt(76300) === '$76.3k');
chk('short: label keeps kind/tf, extreme shortened', M.tlShortLabel({kind:'support',price:57655,extreme:true,tf:'1d'},'1h') === '1d S low $57.7k');
chk('short: sloped uses edgePrice, NaN hides', M.tlShortLabel({type:'sloped',kind:'resistance',edgePrice:75860,tf:'1h'},'1h') === 'R $75.9k' && M.tlShortLabel({type:'sloped',kind:'support',edgePrice:NaN},'1h') === '');
chk('nearest: one support + one resistance nearest live', JSON.stringify(M.tlNearestSr([
  {kind:'support',price:70000},{kind:'support',price:76000},{kind:'resistance',price:80000},{kind:'resistance',price:90000}],78000)) === '[false,true,true,false]');
chk('place: two-line pill height respected', (function(){
  var p=M.tlPlaceLabels([{y:100,h:26,blockers:[]},{y:105,h:16,blockers:[]}],18,318);
  return Math.abs(p[0]-p[1])>=22;
})());

console.log('TA TRENDLINES:', fails ? 'FAIL (' + fails + '/' + n + ')' : 'PASS (' + n + ' checks)');
process.exit(fails ? 1 : 0);
