#!/usr/bin/env node
/* Lazy BTC panel split (7 Nov 2026, rebuilt from main c9340ef7): btcchart.js is the eager pill only;
   the chart panel lives in btcchart-panel.js and loads on first   open (or on page load on /clock/). Forked from btcchart.js et15 —
   live-feel, 1W 4H candles, FLIP morph, CAD and inline mount must survive.
   s2.js / the YTD chart are NOT part of this split (separate candidate). */
const fs = require('fs');
const path = require('path');
const R = path.resolve(__dirname, '..');
let n = 0, f = 0;
function chk(name, ok) { n++; if (!ok) { f++; console.log('FAIL', name); } else console.log('ok', name); }

const pill = fs.readFileSync(path.join(R, 'assets/js/btcchart.js'), 'utf8');
const panel = fs.readFileSync(path.join(R, 'assets/js/btcchart-panel.js'), 'utf8');
const s2 = fs.readFileSync(path.join(R, 'assets/js/s2.js'), 'utf8');

// --- eager pill ---
chk('eager: decorate + paint present', /function decorate/.test(pill) && /function paint/.test(pill));
chk('eager: Variant A chip (SVG rising line + Chart, not bare chevron)',
  /<svg[^>]*>.*Chart<\/span>/.test(pill) && !/insertAdjacentHTML\('beforeend','<span class="lp-cv"[^>]*>▾/.test(pill));
chk('eager: CAD survives (CUR/curVal/fmt/BC_setCurrency via __BTCP)',
  /var CUR=window\.BC_CUR/.test(pill) && /window\.BC_setCurrency/.test(pill) &&
  /curVal=function/.test(pill) && /window\.__BTCP=\{[^}]*fmt/.test(pill));
chk('eager: no panel code (drawDaily/getData/build/CB4H/morph/mountInline)',
  !/function drawDaily/.test(pill) && !/function drawCandles1D/.test(pill) &&
  !/function getData/.test(pill) && !/function build\(/.test(pill) &&
  !/CB4H/.test(pill) && !/morphToPill/.test(pill) && !/function mountInline/.test(pill) &&
  !/bucketCloseCountdown/.test(pill) && !/new Chart\s*\(/.test(pill));
chk('eager: no bare early return killing the clock (inline host path kept)',
  !/if\s*\(!pill\)\s*return;/.test(pill) && /INLINEHOST/.test(pill) &&
  /if\(!pill&&!INLINEHOST\)return;/.test(pill) && /if\(INLINE\)loadPanel/.test(pill));
const panelPinSet = new Set([...pill.matchAll(/btcchart-panel\.js\?v=([A-Za-z0-9_-]+)/g)].map(m => m[1]));
chk('eager: lazy-loads panel pinned once', panelPinSet.size === 1);chk('eager: dedupes open while loading (pendingFrom + shared loadPanel)',
  /pendingFrom/.test(pill) && /loadPanel\(\)\.then/.test(pill) && /if\(P\.panelP\)return P\.panelP/.test(pill));
chk('eager: accessible load error (role=alert, tabindex -1, focus, retry)',
  /setAttribute\('role','alert'\)/.test(pill) && /setAttribute\('tabindex','-1'\)/.test(pill) &&
  /Chart unavailable/.test(pill) && /btcChartRetry/.test(pill) && /el\.focus\(\)/.test(pill));
chk('eager: Chart.js failure in panel surfaces the same retry alert',
  /P\.showErr=showErr/.test(pill));

// --- lazy panel ---
chk('panel: open/close/drawDaily/draw1D/drawRange present',
  /function open\b/.test(panel) && /function close\b/.test(panel) &&
  /function drawDaily/.test(panel) && /function draw1D/.test(panel) && /function drawRange/.test(panel));
chk('panel: getData + getIntraday present', /function getData/.test(panel) && /function getIntraday/.test(panel));
chk('panel: Chart.js removed (no needChart, no chart.umd inject, no window.Chart, no new Chart) (20 Nov 2026)',
  !/needChart/.test(panel) && !/chartP/.test(panel) && !/chart\.umd\.min\.js/.test(panel) &&
  !/window\.Chart/.test(panel) && !/new Chart\s*\(/.test(panel));
chk('panel: open() and mountInline() draw 1D at once; getData() loads in the background, retry on failure (BTC chart fixes, 28 Nov 2026, SHOULD 3)',
  !/getData\(\)\.then\(draw\)\.catch\(/.test(panel) && !/Promise\.all\(\[getData\(\)/.test(panel) &&
  (panel.match(/getData\(\)\.then\(function\(\)\{if\(dlg&&!dlg\.hidden\)draw\(\);\}\)/g) || []).length === 4 && /* 4th: S2-7 restored-candles wait in drawRange */
  /function showDataError/.test(panel) && /if\(dataFailed\)showDataError\(\)/.test(panel));
chk('panel: wires into __BTCP (open/close/onLive/redraw/panelReady)',
  /var P=window\.__BTCP/.test(panel) && /P\.open=open/.test(panel) &&
  /P\.close=close/.test(panel) && /P\.panelReady=true/.test(panel) && /P\.onLive=function/.test(panel));
chk('panel: uses bridge fmt, defines no own USD-only formatter',
  /fmt\(live\.usd\)/.test(panel) && !/function fmt/.test(panel) &&
  !/style:'currency',currency:'USD'/.test(panel));
chk('panel: FLIP morph survives (morphToPill, double rAF, resize on transitionend, reduced-motion)',
  /function morphToPill/.test(panel) && /requestAnimationFrame\(function\(\)\{requestAnimationFrame/.test(panel) &&
  /dlg\.classList\.remove\('bc-morph'\);nativeResize\(\);/.test(panel) && /reducedMotion/.test(panel));
chk('panel: live-feel survives (live last candle, countdown helper, EXPERIMENTAL, tick flash)',
  /bucketCloseCountdown/.test(panel) && /__BTC_CAND_LIVE/.test(panel) &&
  /Tap a candle for its Open, High, Low, Close and Change/.test(panel) && /EXPERIMENTAL/.test(panel) &&
  /RGLIVE/.test(panel) && /#22c55e/.test(panel));
chk('panel: 1W/1M 4H candles survive (CB4H, UTC buckets, forming bucket, last 42 on 1W)',
  /CB4H/.test(panel) && /agg4hFromHourly/.test(panel) && /slice\(-42\)/.test(panel) &&
  /CB4H_ERR/.test(panel));
chk('panel: inline mount survives (bcInline, mountInline on load)',
  /getElementById\('bcInline'\)/.test(panel) && /function mountInline/.test(panel) &&
  /if\(INLINE\)mountInline\(\);/.test(panel));
chk('panel: _needChart test hook removed with Chart.js', !/_needChart/.test(panel));

// --- s2.js: native only since the Chart.js removal (20 Nov 2026) ---
chk('s2.js has no Chart.js fallback (no new Chart, no typeof Chart)',
  !/new Chart\s*\(/.test(s2) && !/typeof Chart/.test(s2));

// --- pins: all 16 HTML refs on wr22 (TA 2.0 long-term lines, 28 Nov 2026) -> wr23 (live fixes 1, 28 Nov 2026) -> wr25 (BTC chart fixes, 28 Nov 2026) -> wr26 (pinch-to-zoom, 28 Nov 2026) -> wr27 (future-proofing YTD/Max, 4 Dec 2026) -> wr28 (year-pill More menu, 5 Dec 2026) -> wr29 (year-boundary one rule, 5 Dec 2026) -> wr32 (YTD pill label, 5 Dec 2026) -> wr32 (year pills all behind More, 13 Dec 2026) -> wr33 (BTC price line, 13 Dec 2026) -> wr34 (TA Stage 1 popover + candle overlays, 16 Dec 2026) -> wr35 (TA Stage 2, 16 Dec 2026) -> wr39 (desk pill charts + tlCandleIndices must-fix, 16 Dec 2026) -> wr40 (BTC 4h forming, 23 Dec 2026) -> wr49 (TA S2-5 on BTC 4h, 23 Dec 2026), panel pin wr49 ---
const htmls = [];
(function walk(d) {
  for (const e of fs.readdirSync(d, { withFileTypes: true })) {
    if (e.name === '.git' || e.name === 'node_modules' || e.name === 'fixtures') continue;   // go-live: frozen recap fixture pages are not site pages
    const p = path.join(d, e.name);
    if (e.isDirectory()) walk(p);
    else if (e.name.endsWith('.html')) htmls.push(p);
  }
})(R);
let bad = 0, refs = 0; const pagePinSet = new Set();
for (const h of htmls) {
  const t = fs.readFileSync(h, 'utf8');
  if (!/btcchart\.js/.test(t)) continue;
  refs++;
  const pagePins = [...t.matchAll(/btcchart\.js\?v=([A-Za-z0-9_-]+)/g)].map(m => m[1]); if (!pagePins.length) { bad++; console.log('FAIL unpinned btcchart', path.relative(R, h)); } pagePins.forEach(v => pagePinSet.add(v));
  if (/btcchart\.js\?v=et15/.test(t)) { bad++; console.log('FAIL still et15', path.relative(R, h)); }
}
chk('all btcchart.html refs use one pin matching panel pin (17 files)', bad === 0 && refs === 17 && pagePinSet.size === 1 && panelPinSet.has([...pagePinSet][0]));chk('no burned btcchart pins (et5/et6/et7/et8/et12/et13/et14/et15/et21/et22/et23) in new files',
  !/btcchart(?:-panel)?\.js\?v=et(?:5|6|7|8|12|13|14|15|21|22|23)\b/.test(pill + panel));

// --- no other Strategy preferreds ---
chk('no STRF/STRK/STRD in new files', !/\bSTR[FKD]\b/.test(pill + panel));

console.log('SPEED LAZY-PANEL TESTS', n, 'FAIL', f);
process.exit(f ? 1 : 0);
