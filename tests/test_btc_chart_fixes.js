#!/usr/bin/env node
/* BTC chart fixes (28 Nov 2026, Grok Bot review, main @ 68a4d415):
   1. 1D 1H/4H candles aligned to real clock hours (aggCandles)
   2. Stale price shows its age and reads STALE (LiveFresh + live.at)
   3. First open does not wait on files 1D doesn't need; retry on failure
   4. Extended candle fetches have an 8s timeout; one failure no longer
      turns candles off for the visit
   5. Chart left open past 7 PM ET picks up the new day on line views
   Pure blocks are extracted and unit-tested the same way CmpIntraMath
   is in test_cmp_intraday.js; the wiring is source-shape checked. */
const fs = require('fs'), path = require('path');
const R = path.join(__dirname, '..');
let n = 0, f = 0;
const chk = (name, ok, info) => { n++; if (!ok) { f++; console.log('FAIL', name, info === undefined ? '' : JSON.stringify(info)); } };
const panel = fs.readFileSync(path.join(R, 'assets/js/btcchart-panel.js'), 'utf8');
const pill = fs.readFileSync(path.join(R, 'assets/js/btcchart.js'), 'utf8');

function extractBlock(src, marker) {
  const s = src.indexOf(marker);
  if (s < 0) return null;
  const e = src.indexOf('})();', s);
  if (e < 0) return null;
  return src.slice(s + marker.length, e + 5);
}
function extractFn(src, sig) {
  const s = src.indexOf(sig);
  if (s < 0) return null;
  let d = src.indexOf('{', s), depth = 0;
  for (let i = d; i < src.length; i++) {
    if (src[i] === '{') depth++;
    else if (src[i] === '}') { depth--; if (depth === 0) return src.slice(s, i + 1); }
  }
  return null;
}
const LiveFresh = eval(extractBlock(panel, 'var LiveFresh = '));
const DataRollover = eval(extractBlock(panel, 'var DataRollover = '));
const aggCandles = eval('(' + extractFn(panel, 'function aggCandles(pts,per){') + ')');

/* --- SHOULD 1: clock-aligned 1D candles --- */
function mkPts(startMs, count, base) {
  const out = [];
  for (let i = 0; i < count; i++) {
    const v = base + i * 10;
    out.push({ t: startMs + i * 900000, o: v - 2, h: v + 5, l: v - 5, v: v });
  }
  return out;
}
/* 10:45–13:30 UTC, 1H: leading partial 10:00 hour dropped, 11:00 and
   12:00 full, trailing partial 13:00 kept as the live hour. */
const c1 = aggCandles(mkPts(Date.UTC(2026, 10, 28, 10, 45), 12, 90000), 4);
chk('1H: 3 candles from a 10:45 start (leading partial dropped)', c1.length === 3, c1.map(c => c.t));
chk('1H: candles start on the hour', c1.every(c => c.t % 3600000 === 0), c1.map(c => new Date(c.t).toISOString()));
chk('1H: first candle is 11:00 UTC', c1[0] && c1[0].t === Date.UTC(2026, 10, 28, 11, 0));
chk('1H: last candle is the live 13:00 hour', c1[2] && c1[2].t === Date.UTC(2026, 10, 28, 13, 0));
chk('1H: 11:00 candle OHLC from its 4 segments', (function () {
  const k = c1[0];
  return k.o === 90000 + 10 - 2 && k.c === 90000 + 40 && k.h === 90000 + 40 + 5 && k.l === 90000 + 10 - 5;
})(), c1[0]);
/* 00:00–08:00 UTC, 4H: full 00:00 + 04:00 blocks, trailing 08:00 kept. */
const c4 = aggCandles(mkPts(Date.UTC(2026, 10, 28, 0, 0), 33, 90000), 16);
chk('4H: 3 candles from midnight (00/04/08 UTC)', c4.length === 3 && c4[0].t === Date.UTC(2026, 10, 28, 0, 0) && c4[1].t === Date.UTC(2026, 10, 28, 4, 0) && c4[2].t === Date.UTC(2026, 10, 28, 8, 0), c4.map(c => new Date(c.t).toISOString()));
chk('4H: candles start on UTC 4h boundaries', c4.every(c => c.t % 14400000 === 0));
/* Window starting mid-hour (10:30): no candle may start at :30. */
const cM = aggCandles(mkPts(Date.UTC(2026, 10, 28, 10, 30), 10, 90000), 4);
chk('1H: mid-hour window start never yields a :30 candle', cM.every(c => c.t % 3600000 === 0) && cM[0].t === Date.UTC(2026, 10, 28, 11, 0), cM.map(c => new Date(c.t).toISOString()));
/* CoinGecko fallback shape ({t,v} only): no crash, no NaN. */
const cG = aggCandles([{ t: Date.UTC(2026, 10, 28, 11, 0), v: 90000 }, { t: Date.UTC(2026, 10, 28, 11, 15), v: 90100 }, { t: Date.UTC(2026, 10, 28, 11, 30), v: 89900 }, { t: Date.UTC(2026, 10, 28, 11, 45), v: 90200 }], 4);
chk('1H: {t,v}-only points aggregate (o=h=l=c from v)', cG.length === 1 && cG[0].o === 90000 && cG[0].c === 90200 && cG[0].h === 90200 && cG[0].l === 89900, cG);
/* A single partial bucket still draws (no empty chart). */
const cS = aggCandles(mkPts(Date.UTC(2026, 10, 28, 13, 15), 2, 90000), 4);
chk('1H: single partial bucket is kept', cS.length === 1 && cS[0].t === Date.UTC(2026, 10, 28, 13, 0), cS);

/* --- SHOULD 2: stale price age + STALE --- */
chk('LiveFresh: STALE_MS is 120000 (two missed 60s polls)', LiveFresh.STALE_MS === 120000);
const NOW = Date.UTC(2026, 10, 28, 16, 0, 0);
chk('LiveFresh: fresh at 30s', LiveFresh.isStale(NOW - 30000, NOW) === false);
chk('LiveFresh: fresh at 119s', LiveFresh.isStale(NOW - 119000, NOW) === false);
chk('LiveFresh: stale at 121s', LiveFresh.isStale(NOW - 121000, NOW) === true);
chk('LiveFresh: stale at 10 min', LiveFresh.isStale(NOW - 600000, NOW) === true);
chk('LiveFresh: missing stamp is stale, never fresh', LiveFresh.isStale(null, NOW) === true && LiveFresh.isStale(undefined, NOW) === true && LiveFresh.isStale(NaN, NOW) === true);
chk('LiveFresh: future stamp clamps to fresh', LiveFresh.isStale(NOW + 60000, NOW) === false);
chk('LiveFresh: ageText seconds', LiveFresh.ageText(NOW - 5000, NOW) === '5s ago' && LiveFresh.ageText(NOW - 45000, NOW) === '45s ago');
chk('LiveFresh: ageText minutes', LiveFresh.ageText(NOW - 90000, NOW) === '1 min ago' && LiveFresh.ageText(NOW - 180000, NOW) === '3 min ago');
chk('LiveFresh: ageText empty without a stamp', LiveFresh.ageText(null, NOW) === '');
chk('panel: head() shows age and STALE, dims the price', /STALE/.test(panel) && /LiveFresh\.ageText\(live\.at/.test(panel) && /px\.style\.opacity=st\?'0\.55':''/.test(panel));
chk('panel: stale price does not extend the live candle bucket', /!LiveFresh\.isStale\(live\.at,Date\.now\(\)\)&&disp\.length/.test(panel));
chk('panel: range + 1D notes say "last known price (stale" when stale', (panel.match(/last point is the last known price \(stale/g) || []).length === 2);
chk('loader: live.at stamped on both fresh-price paths', (pill.match(/live\.at=Date\.now\(\)/g) || []).length === 2);
chk('loader: 30s staleness ticker greys the pill dot, head-only panel refresh', /setInterval\(markStale,30000\)/.test(pill) && /dot\.style\.background=stale\?'#9aa6bc':''/.test(pill) && /if\(P\.head\)P\.head\(\)/.test(pill));
chk('panel: P.head refreshes the header without redrawing', /P\.head=function\(\)\{if\(dlg&&!dlg\.hidden\)head\(\);\};/.test(panel));

/* --- SHOULD 3: first open does not wait on DATA; retry --- */
chk('panel: drawDaily shows a retry when DATA failed, loading state while pending', /function drawDaily\(\)\{ensureCompare\(\);if\(!DATA\)\{if\(dataFailed\)showDataError\(\);else \$\('bcRr'\)\.textContent='Loading chart data…';return;\}/.test(panel));
chk('panel: retry button re-runs getData and redraws', /id="bcRetry"/.test(panel) && /b\.onclick=function\(\)\{dataFailed=false;/.test(panel));
chk('panel: getData failure sets dataFailed only when DATA is still missing', /dataP\.catch\(function\(\)\{dataP=null;if\(!DATA\)dataFailed=true;\}\)/.test(panel));

/* --- SHOULD 4: extended fetches time out; failure is 5-min, not session --- */
function sliceFn(src, fromSig, toSig) {
  const s = src.indexOf(fromSig), e = src.indexOf(toSig, s);
  return s < 0 || e < 0 ? '' : src.slice(s, e);
}
const winFn = sliceFn(panel, 'function fetchDailyWindow(', 'function mergeDailyCandles(');
chk('SHOULD 4: daily-window fetch uses tf8 (8s abort), no raw fetch', /tf8\('https:\/\/api\.exchange\.coinbase\.com\/products\/BTC-USD\/candles\?granularity=86400/.test(winFn) && !/[^t]fetch\(/.test(winFn));
const h4Fn = sliceFn(panel, 'function load4h(days){', 'function syncCg(){');
chk('SHOULD 4: 4H fetch uses tf8 (8s abort), no raw fetch', /tf8\('https:\/\/api\.exchange\.coinbase\.com\/products\/BTC-USD\/candles\?granularity=3600/.test(h4Fn) && !/[^t]fetch\(/.test(h4Fn));
chk('SHOULD 4: failure timestamps recorded', /CBEXT_ERR_AT=0/.test(panel) && /CBEXT_ERR=true;CBEXT_ERR_AT=Date\.now\(\)/.test(panel) && /CB4H_ERR_AT=0/.test(panel) && /CB4H_ERR=true;CB4H_ERR_AT=Date\.now\(\)/.test(panel));
chk('SHOULD 4: candle fallback only inside the 5-minute window', /CBEXT_ERR&&Date\.now\(\)-CBEXT_ERR_AT<5\*60\*1000/.test(panel) && /CB4H_ERR&&Date\.now\(\)-CB4H_ERR_AT<5\*60\*1000/.test(panel));
chk('SHOULD 4: re-picking Candles clears the failure flags for an at-once retry', /if\(b\.dataset\.cg==='candles'\)\{CBEXT_ERR=false;CB4H_ERR=false;\}/.test(panel));
chk('panel: no raw Coinbase fetch remains (all candle fetches go through tf8)', (panel.match(/fetch\('https:\/\/api\.exchange\.coinbase\.com/g) || []).length === 0);

/* --- SHOULD 5: line views pick up the new day after 7 PM ET --- */
chk('DataRollover: refresh after midnight when DATA is a day short', DataRollover.needsRefresh('2026-11-27', '2026-11-26', Date.UTC(2026, 10, 28, 0, 5)) === true);
chk('DataRollover: no refresh during the same UTC day', DataRollover.needsRefresh('2026-11-28', '2026-11-27', Date.UTC(2026, 10, 28, 12, 0)) === false);
chk('DataRollover: refresh when last date is the provisional today close', DataRollover.needsRefresh('2026-11-27', '2026-11-27', Date.UTC(2026, 10, 28, 0, 5)) === true);
chk('DataRollover: no refresh when the last date is already today', DataRollover.needsRefresh('2026-11-27', '2026-11-28', Date.UTC(2026, 10, 28, 12, 0)) === false);
chk('DataRollover: bad inputs never refresh', DataRollover.needsRefresh(null, '2026-11-26', Date.UTC(2026, 10, 28, 0, 5)) === false && DataRollover.needsRefresh('2026-11-27', 'junk', Date.UTC(2026, 10, 28, 0, 5)) === false);
chk('panel: every draw checks the rollover', /function draw\(\)\{maybeRefreshData\(\);/.test(panel));
chk('panel: getData stamps the UTC load date', /DATA_AT_ISO=DataRollover\.utcDateISO\(Date\.now\(\)\)/.test(panel));
chk('panel: refresh is throttled (10 min) and keeps old DATA on failure', /DATA_REFRESH_AT=0,dataRefreshP=false/.test(panel) && /now-DATA_REFRESH_AT<10\*60\*1000/.test(panel));

/* --- scope guardrails --- */
chk('no STRF/STRK/STRD in the changed JS', !/\bSTR[FKD]\b/.test(pill + panel));
chk('TA js pinned once (TA chips+hover, no squeeze)', new Set([...panel.matchAll(/btcchart-ta\.js\?v=([A-Za-z0-9_-]+)/g)].map(m => m[1])).size === 1);
/* --- S2-7 (16 Dec 2026): remember range + chart type across refresh --- */
chk('view memory: panel owns ps-btc-view-v1', /VIEW_LSKEY='ps-btc-view-v1'/.test(panel));
chk('view memory: saveView persists rng/CT/RGCT/RGGRAN/last1DCT',
  /localStorage\.setItem\(VIEW_LSKEY,JSON\.stringify\(\{rng:rng,CT:CT,RGCT:RGCT,RGGRAN:RGGRAN,last1DCT:last1DCT\}\)\)/.test(panel));
chk('view memory: every user pick saves (1D type, range type, size, range)',
  (panel.match(/saveView\(\);/g) || []).length >= 5, (panel.match(/saveView\(\);/g) || []).length);
chk('view memory: open() restores instead of resetting to 1D Line',
  /function open\(from\)\{if\(INLINE\)return;if\(!dlg\)build\(\);opener=from\|\|pill;[\s\S]{0,200}restoreView\(\);LOG=false;/.test(panel)
  && !/rng='1D';CT='line';RGCT='line';RGGRAN=defaultGran\(rng\);LOG=false;clearCandState/.test(panel));
chk('view memory: /clock inline mount restores too',
  /function mountInline\(\)\{if\(!INLINE\)return;(if\(shareApplied\)\{shareApplied=false;\}else )?restoreView\(\);/.test(panel));
chk('view memory: restored values are validated against known sets',
  /RANGES\.indexOf\(o\.rng\)>=0\|\|isYearRng\(o\.rng\)/.test(panel)
  && /o\.RGCT==='line'\|\|o\.RGCT==='candles'/.test(panel));

/* --- Dwight Desk review cosmetics 4-9 (17 Dec 2026) --- */
const ta = fs.readFileSync(path.join(R, 'assets/js/btcchart-ta.js'), 'utf8');
const ind = fs.readFileSync(path.join(R, 'assets/js/screener-indicator-chart.js'), 'utf8');
chk('item 4: MA right-edge tag per active MA, fmtP value, test hook',
  /MA_LBL\[k\]\+' '\+fmtP\(v\)/.test(ta) && /__TA_MA_TAGS/.test(ta) && /maTagBlockers/.test(ta));
chk('item 5: panel publishes LIVE pill/word + right-edge tag rects; TA stacks clear',
  /liveTag:liveTagRect,liveWord:liveWordRect/.test(panel) && /TAGEOM\.rtTags=/.test(panel)
  && /rightEdgeBlockers/.test(ta) && /__TA_TL_LABELS/.test(ta));
chk('item 7: candle views cap trendlines via tlCapCandleLines',
  /g\.kind\.indexOf\('candles'\)===0/.test(ta) && /tlCapCandleLines\(sel\.drawn,liveClose\)/.test(ta));
chk('item 8: Desk MA/baseline tags left-clamped at padL+4; S/R chips below, no gutter squeeze',
  (ind.match(/Math\.max\(padL \+ 4,/g) || []).length >= 2
  && /padR = 24/.test(ind) && /drawSrLabels/.test(ind) && /srSyncChips/.test(ind),
  (ind.match(/Math\.max\(padL \+ 4,/g) || []).length);
chk('trendline labels: BTC chips below + nearest-only + hover expand, no gutter',
  /tlGutter/.test(ta) && /__TA_TL_GUTTER/.test(ta) && /tlNearestSr/.test(ta) && /tlRightPad/.test(panel));
chk('Desk gutter: pointerleave redraws when hover-expanded S/R labels were open',
  /var hadSr = srHover; srHover = false; srHoverSuppress = false;\s*if \(state\.hoverPrice != null \|\| hadSr\) \{ state\.hoverPrice = null; draw\(\); \}/.test(ind));
chk('item 9: candle header says open, line header says close, both 2 decimals',
  /\(open '\+fmt\(a0\)/.test(panel) && /\(close '\+pa\+/.test(panel)
  && /item 9: 2 decimals, same as the candle header/.test(panel));

chk('S2-5: phone panel docks in-flow under chart, never floats over candles',
  /panelDocked/.test(ta) && /insertBefore\(p,rsiEl\.nextSibling\)/.test(ta));
const taCssS25 = fs.readFileSync(path.join(R, 'assets/css/btcchart-ta.css'), 'utf8');
chk('S2-5: docked panel is static pill-slot width on phones, css pinned once',
  /@media \(max-width:640px\).*\{[^}]*\.bc-w \.ta-panel\{position:static;width:calc\(100% - 76px\)/s.test(taCssS25)
  && new Set([...panel.matchAll(/btcchart-ta\.css\?v=([A-Za-z0-9_-]+)/g)].map(m => m[1])).size === 1);

console.log('BTC CHART FIXES TESTS', n, 'FAIL', f);
process.exit(f ? 1 : 0);
