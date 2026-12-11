#!/usr/bin/env node
/* Desk TA Phase 3 speed fixes (9 Dec 2026): the six fixes in
   assets/js/screener.js + screener.html, driven in a vm sandbox the
   same way as tests/test_desk_clock.js. Run:
   node tests/test_screener_speed.js
   (1) duplicate comparison-chart render gone: notifyChart dispatches
   the 'screener-rows' event only — no direct ScreenerChartUpdate call.
   (2) search input debounced ~150 ms (source audit: the handler lives
   behind DOMContentLoaded, so a live debounce needs a browser).
   (3) preconnects to raw.githubusercontent.com + the Worker origin.
   (4) tick-skip: an unchanged tick does not re-render — the signature
   covers every field the pill/status line and the chart's live-feel
   read can see, including _src, _closeDate and pricesFailed.
   (5) data fetches start at script-eval time, before DOMContentLoaded.
   (6) hidden tab: the 5-min timer is cleared on hide and restarted
   (with an at-once refresh) on show. */
const fs = require('fs'), path = require('path'), vm = require('vm');
const R = path.join(__dirname, '..');
let n = 0, f = 0;
const chk = (name, ok, info) => { n++; if (!ok) { f++; console.log('FAIL', name, info === undefined ? '' : JSON.stringify(info)); } else console.log('PASS', name); };
const src = (p) => fs.readFileSync(path.join(R, p), 'utf8');
const scr = src('assets/js/screener.js');
const page = fs.readFileSync(path.join(R, 'screener.html'), 'utf8');

// --- source audits (fixes 2, 3; structure of 1, 5, 6) ---
chk('fix1: notifyChart has one delivery path (no direct ScreenerChartUpdate call)',
  scr.indexOf('ScreenerChartUpdate(rows)') === -1 &&
  scr.indexOf("dispatchEvent(new CustomEvent('screener-rows'") !== -1);
chk('fix2: search input debounced ~150ms (clearTimeout + setTimeout(render, 150))',
  /clearTimeout\(searchTimer\)/.test(scr) && /searchTimer = setTimeout\(render, 150\)/.test(scr));
chk('fix2: search handler still updates state.q at once (no stale query)',
  /state\.q = e\.target\.value;/.test(scr));
chk('fix2: no bare per-keystroke render left in the search handler',
  scr.indexOf("addEventListener('input', function (e) { state.q = e.target.value; render(); })") === -1);
chk('fix3: preconnect to raw.githubusercontent.com',
  page.indexOf('<link rel="preconnect" href="https://raw.githubusercontent.com">') !== -1);
chk('fix3: preconnect to the Worker origin',
  page.indexOf('<link rel="preconnect" href="https://paperstreet-quotes.schadha08.workers.dev">') !== -1);
chk('fix5: data load starts at script-eval time, before DOMContentLoaded is wired',
  /startDataLoad\(\);[\s\S]{0,300}?document\.addEventListener\('DOMContentLoaded'/.test(scr));
chk('fix6: hide clears the interval, show refreshes + restarts it',
  /visibilitychange[\s\S]{0,200}?stopRefreshTimer/.test(scr) &&
  /visibilitychange[\s\S]{0,400}?refreshLive\(\)/.test(scr) &&
  /visibilitychange[\s\S]{0,400}?startRefreshTimer/.test(scr) &&
  /clearInterval\(refreshTimer\)/.test(scr));
chk('fix6: refresh timer is stored in a variable (no bare setInterval(refreshLive',
  !/^\s*setInterval\(refreshLive/m.test(scr) &&
  /refreshTimer = setInterval\(refreshLive/.test(scr));

// --- vm behaviour (fixes 1, 4, 5, 6) ---
const NOW_S = Math.floor(Date.now() / 1000);
const packRows = [
  { symbol: 'TSLA', name: 'Tesla', price: 400, prevClose: 390, dayChange: 10, dayChangePct: 2.56, ytdPct: 5, baseClose: 380, unit: 'usd', note: null, ytdBasis: 'ytd' },
  { symbol: 'AAPL', name: 'Apple', price: 200, prevClose: 198, dayChange: 2, dayChangePct: 1.01, ytdPct: 3, baseClose: 194, unit: 'usd', note: null, ytdBasis: 'ytd' },
];
const packInd = [
  { symbol: 'WTI', name: 'WTI Crude', price: 60, prevClose: 59, dayChange: 1, dayChangePct: 1.69, ytdPct: 0, baseClose: 60, unit: 'usd', note: null, ytdBasis: 'ytd' },
];
function effWith(t, cTsla) {
  return { updated: new Date().toISOString(), stocks: {
    TSLA: { c: cTsla, pc: 390, t: t },
    AAPL: { c: 201, pc: 198, t: t },
    WTI: { c: 61, pc: 59, t: t },
  } };
}
const workerJson = { asOf: new Date().toISOString(), stocks: {} };
const pricesJson = effWith(NOW_S, 405);

let fetchCalls = [], events = [], timers = [], clears = [];
const listeners = {};
const docStub = {
  addEventListener(t, fn) { (listeners[t] = listeners[t] || []).push(fn); },
  getElementById: () => null, querySelector: () => null,
  querySelectorAll: () => [], documentElement: { getAttribute: () => 'dark' },
  hidden: false, createElement: () => ({ setAttribute() {} }),
};
const win = {
  addEventListener() {}, document: docStub, scrollY: 0, pageYOffset: 0,
  AbortController: undefined, requestAnimationFrame: undefined,
  dispatchEvent(ev) { events.push(ev.type); },
  // Legacy hook left defined in screener-chart.js: if anything still
  // called it, this counter would see it. Nothing should.
  ScreenerChartUpdateCalls: 0,
};
const sb = { window: win, document: docStub, history: {},
  sessionStorage: { getItem: () => null, setItem() {} },
  localStorage: { getItem: () => null, setItem() {} },
  // Timers are recorded, never fired: the 2s scroll-restore and the
  // 5-min refresh must not run during the test.
  setTimeout(fn) { timers.push({ kind: 'timeout', fn }); return timers.length; },
  clearTimeout(id) { clears.push({ kind: 'timeout', id }); },
  setInterval(fn, ms) { timers.push({ kind: 'interval', fn, ms }); return timers.length; },
  clearInterval(id) { clears.push({ kind: 'interval', id }); },
  CustomEvent: function (t, o) { this.type = t; this.detail = (o && o.detail) || null; },
  fetch: (url) => {
    fetchCalls.push(String(url));
    let body = workerJson;
    if (String(url).indexOf('spark-pack') !== -1) body = { asOf: new Date().toISOString().slice(0, 10), symbols: {} };
    else if (String(url).indexOf('screener-pack') !== -1) body = { rows: packRows, indicators: packInd, asOf: '2026-12-09' };
    else if (String(url).indexOf('raw.githubusercontent') !== -1) body = pricesJson;
    return Promise.resolve({ ok: true, json: () => Promise.resolve(body) });
  },
  console };
vm.createContext(sb);
vm.runInContext(src('assets/js/et.js'), sb);
vm.runInContext(src('assets/js/screener.js'), sb);
const T = win.__psDeskTick;
chk('exports tick hooks', T && typeof T.signature === 'function' && typeof T.applyTick === 'function');

// Fix 5, behavioural: the pack fetches fired during script eval —
// the DOMContentLoaded handler never ran in this sandbox (it would
// have registered a document 'click' listener first thing), yet the
// fetches are already in flight.
chk('fix5: pack fetches start before DOMContentLoaded (fired at eval)',
  fetchCalls.some((u) => u.indexOf('screener-pack.json') !== -1) &&
  fetchCalls.some((u) => u.indexOf('spark-pack.json') !== -1) &&
  (listeners['click'] || []).length === 0);

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function main() {
  await sleep(10);
  await sleep(10);
  // The load chain has settled by now: one applyTick rendered once.
  chk('load chain rendered exactly once (one rows + one ind-rows event)',
    events.filter((e) => e === 'screener-rows').length === 1 &&
    events.filter((e) => e === 'screener-ind-rows').length === 1, events);
  chk('load chain started the 5-min timer once',
    timers.filter((t) => t.kind === 'interval' && t.ms === 5 * 60 * 1000).length === 1, timers);

  // --- fix 4: signature covers every painted field (pure checks) ---
  const rowA = [{ symbol: 'TSLA', price: 400, prevClose: 390, dayChange: 10, dayChangePct: 2.56, ytdPct: 5, _src: 'live', _closeDate: null, note: null, ytdBasis: 'ytd' }];
  const indA = [{ symbol: 'WTI', price: 60, prevClose: 59, dayChange: 1, dayChangePct: 1.69, ytdPct: 0, _src: 'close', _closeDate: '8 Dec 2026', note: null, ytdBasis: 'ytd' }];
  const clone = (o) => JSON.parse(JSON.stringify(o));
  const base = T.signature(rowA, indA, false);
  chk('sig: identical rows sign identically', T.signature(clone(rowA), clone(indA), false) === base);
  const flip = (mut) => { const r = clone(rowA); mut(r[0]); return T.signature(r, indA, false) !== base; };
  chk('sig: _src flip changes the signature', flip((r) => { r._src = 'close'; r._closeDate = '8 Dec 2026'; }));
  chk('sig: _closeDate change changes the signature', flip((r) => { r._src = 'close'; r._closeDate = '7 Dec 2026'; }));
  chk('sig: price change changes the signature', flip((r) => { r.price = 401; }));
  chk('sig: dayChangePct change changes the signature', flip((r) => { r.dayChangePct = 2.57; }));
  chk('sig: ytdPct change changes the signature', flip((r) => { r.ytdPct = 6; }));
  chk('sig: note change changes the signature', flip((r) => { r.note = 'hello'; }));
  chk('sig: indicator-row change changes the signature',
    T.signature(rowA, [{ symbol: 'WTI', price: 61, prevClose: 59, dayChange: 2, dayChangePct: 3.39, ytdPct: 0, _src: 'close', _closeDate: '8 Dec 2026', note: null, ytdBasis: 'ytd' }], false) !== base);
  chk('sig: pricesFailed flip changes the signature', T.signature(rowA, indA, true) !== base);

  // --- fix 4, behavioural: applyTick skips identical ticks ---
  events = [];
  win.ScreenerChartUpdate = function () { win.ScreenerChartUpdateCalls++; };
  // NB: the load chain already applied the stub prices (TSLA 405), so
  // the first manual tick must differ from those or it rightly skips.
  const effA = effWith(NOW_S, 407);
  chk('tick: first applyTick renders', T.applyTick(effA) === true && events.length === 2, events);
  chk('tick: identical applyTick skips (no render, no events)', T.applyTick(effWith(NOW_S, 407)) === false && events.length === 2, events);
  chk('tick: price change re-renders', T.applyTick(effWith(NOW_S, 408)) === true && events.length === 4, events);
  chk('tick: stale quote (new _closeDate) re-renders', T.applyTick(effWith(NOW_S - 2 * 86400, 408)) === true && events.length === 6, events);
  chk('tick: empty quote set (pricesFailed flip) re-renders', T.applyTick({ updated: new Date().toISOString(), stocks: {} }) === true && events.length === 8, events);
  chk('fix1: no direct ScreenerChartUpdate call on any tick', win.ScreenerChartUpdateCalls === 0);
  chk('fix1: each render dispatches rows + ind-rows exactly once', events.filter((e) => e === 'screener-rows').length === 4 && events.filter((e) => e === 'screener-ind-rows').length === 4, events);

  // --- fix 6, behavioural: hide clears, show refreshes + restarts ---
  chk('fix6: one visibilitychange handler registered', (listeners['visibilitychange'] || []).length === 1);
  const vis = listeners['visibilitychange'][0];
  const fetchBefore = fetchCalls.length, intervalsBefore = timers.filter((t) => t.kind === 'interval').length;
  docStub.hidden = true;
  vis();
  chk('fix6: hide clears the timer', clears.filter((c) => c.kind === 'interval').length === 1, clears);
  chk('fix6: hide fetches nothing', fetchCalls.length === fetchBefore);
  docStub.hidden = false;
  vis();
  await sleep(10);
  await sleep(10);
  chk('fix6: show refreshes at once (new prices fetch)', fetchCalls.length > fetchBefore, fetchCalls.slice(fetchBefore));
  chk('fix6: show restarts the timer', timers.filter((t) => t.kind === 'interval').length === intervalsBefore + 1, timers);

  console.log(`\nscreener-speed checks ${n - f}/${n} passed`);
  process.exit(f ? 1 : 0);
}
main().catch((e) => { console.log('FAIL main threw', e); process.exit(1); });
