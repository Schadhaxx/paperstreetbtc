#!/usr/bin/env node
/* Desk clock rules (Desk follow-ups, Nov 2026): CME Globex hours for
   WTI/Gold around Thanksgiving, the FX/overnight rule for USDCAD/DXY,
   and fail-closed market hours when et.js did not load. Loads the real
   assets/js/et.js then assets/js/screener.js in a vm sandbox and drives
   the exposed window.__psDeskClock hooks with explicit timestamps.
   Also covers the shared Worker fetch (one network fetch for the three
   load-time callers) and the pack-fetch timeout. Run:
   node tests/test_desk_clock.js */
const fs = require('fs'), path = require('path'), vm = require('vm');
const R = path.join(__dirname, '..');
let n = 0, f = 0;
const chk = (name, ok, info) => { n++; if (!ok) { f++; console.log('FAIL', name, info === undefined ? '' : JSON.stringify(info)); } else console.log('PASS', name); };
const src = (p) => fs.readFileSync(path.join(R, p), 'utf8');

const workerJson = { asOf: '2026-11-28T14:00:00Z', stocks: { TSLA: { c: 400, pc: 390, t: 1790000000 } }, btc: { usd: 90000, chg24h: 1.5 } };
let fetchCalls = [];
const docStub = { addEventListener() {}, getElementById: () => null, querySelector: () => null,
  querySelectorAll: () => [], documentElement: { getAttribute: () => 'dark' }, hidden: false, createElement: () => ({}) };
const win = { addEventListener() {}, document: docStub, scrollY: 0, pageYOffset: 0,
  AbortController: undefined, requestAnimationFrame: undefined };
const sb = { window: win, document: docStub, history: {},
  sessionStorage: { getItem: () => null, setItem() {} },
  localStorage: { getItem: () => null, setItem() {} },
  // Phase 3 speed: data fetches now start at script-eval time, so the
  // load chain's 2s scroll-restore timer and 5-min refresh timer run in
  // this sandbox too — stub them on the vm global (never scheduled).
  setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {},
  fetch: (url) => { fetchCalls.push(url); return Promise.resolve({ ok: true, json: () => Promise.resolve(workerJson) }); },
  console };
vm.createContext(sb);
vm.runInContext(src('assets/js/et.js'), sb);
vm.runInContext(src('assets/js/screener.js'), sb);
const C = win.__psDeskClock;
chk('exports clock hooks', C && ['marketOpenNow', 'futuresOpenNow', 'fxOpenNow', 'indicatorLiveFn'].every((k) => typeof C[k] === 'function'));
chk('exports shared Worker fetch', typeof win.__psWorkerFetch === 'function');

// All timestamps are UTC ms; Nov 2026 is EST (UTC-5), so ET = UTC-5.
const T = (y, mo, d, h, mi) => Date.UTC(y, mo, d, h, mi || 0);
const MON_1000 = T(2026, 10, 23, 15, 0);   // Mon 23 Nov 10:00 AM ET
const MON_0200 = T(2026, 10, 23, 7, 0);    // Mon 23 Nov 2:00 AM ET
const MON_0929 = T(2026, 10, 23, 14, 29);  // Mon 23 Nov 9:29 AM ET
const MON_1600 = T(2026, 10, 23, 21, 0);   // Mon 23 Nov 4:00 PM ET
const SAT_1000 = T(2026, 10, 28, 15, 0);   // Sat 28 Nov 10:00 AM ET
const SUN_1000 = T(2026, 10, 29, 15, 0);   // Sun 29 Nov 10:00 AM ET
const SUN_1900 = T(2026, 10, 29, 24, 0);   // Sun 29 Nov 7:00 PM ET (= Mon 00:00 UTC)
const THU_TG_1000 = T(2026, 10, 26, 15, 0);  // Thu 26 Nov (Thanksgiving) 10:00 AM ET
const THU_TG_1429 = T(2026, 10, 26, 19, 29); // Thu 26 Nov 2:29 PM ET
const THU_TG_1430 = T(2026, 10, 26, 19, 30); // Thu 26 Nov 2:30 PM ET (halt)
const THU_TG_1600 = T(2026, 10, 26, 21, 0);  // Thu 26 Nov 4:00 PM ET (halted)
const THU_TG_1800 = T(2026, 10, 26, 23, 0);  // Thu 26 Nov 6:00 PM ET (reopen)
const THU_TG_2300 = T(2026, 10, 27, 4, 0);   // Thu 26 Nov 11:00 PM ET (reopened)
const FRI_TG_1000 = T(2026, 10, 27, 15, 0);  // Fri 27 Nov 10:00 AM ET
const FRI_TG_1444 = T(2026, 10, 27, 19, 44); // Fri 27 Nov 2:44 PM ET
const FRI_TG_1445 = T(2026, 10, 27, 19, 45); // Fri 27 Nov 2:45 PM ET (early close)
const FRI_TG_1600 = T(2026, 10, 27, 21, 0);  // Fri 27 Nov 4:00 PM ET (closed)
const FRI_TG_1200 = T(2026, 10, 27, 17, 0);  // Fri 27 Nov 12:00 PM ET (NYSE early close 1 PM)
const FRI_TG_1300 = T(2026, 10, 27, 18, 0);  // Fri 27 Nov 1:00 PM ET (NYSE closed)
const WED_1730 = T(2026, 10, 25, 22, 30);     // Wed 25 Nov 5:30 PM ET (daily break)
const WED_1830 = T(2026, 10, 25, 23, 30);     // Wed 25 Nov 6:30 PM ET (reopened)
const XMAS_1000 = T(2026, 11, 25, 15, 0);     // Fri 25 Dec 10:00 AM ET (Christmas)
const GF_1000 = T(2026, 3, 3, 14, 0);         // Fri 3 Apr 10:00 AM ET (Good Friday)
const TG27_THU_1400 = T(2027, 10, 25, 19, 0); // Thu 25 Nov 2027 2:00 PM ET
const TG27_THU_1500 = T(2027, 10, 25, 20, 0); // Thu 25 Nov 2027 3:00 PM ET
const TG27_FRI_1444 = T(2027, 10, 26, 19, 44); // Fri 26 Nov 2027 2:44 PM ET
const TG27_FRI_1500 = T(2027, 10, 26, 20, 0);  // Fri 26 Nov 2027 3:00 PM ET

// --- marketOpenNow (NYSE hours, holiday/early-close aware) ---
chk('stocks: Mon 10 AM open', C.marketOpenNow(MON_1000) === true);
chk('stocks: Mon 9:29 AM closed', C.marketOpenNow(MON_0929) === false);
chk('stocks: Mon 4 PM closed', C.marketOpenNow(MON_1600) === false);
chk('stocks: Sat closed', C.marketOpenNow(SAT_1000) === false);
chk('stocks: Thanksgiving (NYSE holiday) closed', C.marketOpenNow(THU_TG_1000) === false);
chk('stocks: Fri after Thanksgiving 12 PM open (early close 1 PM)', C.marketOpenNow(FRI_TG_1200) === true);
chk('stocks: Fri after Thanksgiving 1 PM closed', C.marketOpenNow(FRI_TG_1300) === false);

// --- futuresOpenNow (CME Globex, Thanksgiving halt/reopen/early close) ---
chk('futures: normal Wed 10 AM open', C.futuresOpenNow(T(2026, 10, 25, 15, 0)) === true);
chk('futures: Wed 5:30 PM daily break closed', C.futuresOpenNow(WED_1730) === false);
chk('futures: Wed 6:30 PM reopened', C.futuresOpenNow(WED_1830) === true);
chk('futures: Thanksgiving Thu 10 AM OPEN (not closed all day)', C.futuresOpenNow(THU_TG_1000) === true);
chk('futures: Thanksgiving Thu 2:29 PM open', C.futuresOpenNow(THU_TG_1429) === true);
chk('futures: Thanksgiving Thu 2:30 PM halted', C.futuresOpenNow(THU_TG_1430) === false);
chk('futures: Thanksgiving Thu 4 PM halted', C.futuresOpenNow(THU_TG_1600) === false);
chk('futures: Thanksgiving Thu 6 PM reopened', C.futuresOpenNow(THU_TG_1800) === true);
chk('futures: Thanksgiving Thu 11 PM open', C.futuresOpenNow(THU_TG_2300) === true);
chk('futures: Fri after Thanksgiving 10 AM open', C.futuresOpenNow(FRI_TG_1000) === true);
chk('futures: Fri after Thanksgiving 2:44 PM open', C.futuresOpenNow(FRI_TG_1444) === true);
chk('futures: Fri after Thanksgiving 2:45 PM early close', C.futuresOpenNow(FRI_TG_1445) === false);
chk('futures: Fri after Thanksgiving 4 PM closed', C.futuresOpenNow(FRI_TG_1600) === false);
chk('futures: Christmas Day closed all day', C.futuresOpenNow(XMAS_1000) === false);
chk('futures: Good Friday closed all day', C.futuresOpenNow(GF_1000) === false);
chk('futures: Sat closed', C.futuresOpenNow(SAT_1000) === false);
chk('futures: Sun 10 AM closed, 7 PM open', C.futuresOpenNow(SUN_1000) === false && C.futuresOpenNow(SUN_1900) === true);
chk('futures: 2027 Thanksgiving Thu 2 PM open, 3 PM halted', C.futuresOpenNow(TG27_THU_1400) === true && C.futuresOpenNow(TG27_THU_1500) === false);
chk('futures: 2027 Fri after Thanksgiving 2:44 PM open, 3 PM closed', C.futuresOpenNow(TG27_FRI_1444) === true && C.futuresOpenNow(TG27_FRI_1500) === false);

// --- fxOpenNow (USDCAD/DXY: ~24h, Sun 5 PM ET - Fri 5 PM ET) ---
chk('fx: Mon 2 AM open (overnight, NYSE hours would say closed)', C.fxOpenNow(MON_0200) === true);
chk('fx: Wed 3 AM open', C.fxOpenNow(T(2026, 10, 25, 8, 0)) === true);
chk('fx: Sat closed', C.fxOpenNow(SAT_1000) === false);
chk('fx: Sun 10 AM closed, 7 PM open', C.fxOpenNow(SUN_1000) === false && C.fxOpenNow(SUN_1900) === true);
chk('fx: Fri 4 PM open, 5 PM closed', C.fxOpenNow(FRI_TG_1600) === true && C.fxOpenNow(T(2026, 10, 27, 22, 0)) === false);
chk('fx: Thanksgiving Thu 10 AM open (FX trades through)', C.fxOpenNow(THU_TG_1000) === true);

// --- indicatorLiveFn routes each symbol to its own clock ---
chk('liveFn: WTI Thanksgiving 10 AM live', C.indicatorLiveFn({ symbol: 'WTI' }, THU_TG_1000) === true);
chk('liveFn: GOLD Thanksgiving 4 PM not live (halted)', C.indicatorLiveFn({ symbol: 'GOLD' }, THU_TG_1600) === false);
chk('liveFn: USDCAD Mon 2 AM live (FX overnight)', C.indicatorLiveFn({ symbol: 'USDCAD' }, MON_0200) === true);
chk('liveFn: DXY Mon 2 AM live (FX overnight)', C.indicatorLiveFn({ symbol: 'DXY' }, MON_0200) === true);
chk('liveFn: USDCAD Sat not live', C.indicatorLiveFn({ symbol: 'USDCAD' }, SAT_1000) === false);
chk('liveFn: US10Y Mon 2 AM not live (stock hours)', C.indicatorLiveFn({ symbol: 'US10Y' }, MON_0200) === false);
chk('liveFn: US10Y Mon 10 AM live', C.indicatorLiveFn({ symbol: 'US10Y' }, MON_1000) === true);
chk('liveFn: VIX Thanksgiving 10 AM not live (NYSE holiday)', C.indicatorLiveFn({ symbol: 'VIX' }, THU_TG_1000) === false);

// --- fail closed when et.js is missing ---
const savedET = win.ET;
delete win.ET;
chk('fail closed: marketOpenNow false without ET at Mon 10 AM', C.marketOpenNow(MON_1000) === false);
chk('fail closed: futuresOpenNow false without ET at Wed 10 AM', C.futuresOpenNow(T(2026, 10, 25, 15, 0)) === false);
chk('fail closed: futuresOpenNow false without ET on Thanksgiving morning', C.futuresOpenNow(THU_TG_1000) === false);
chk('fail closed: liveFn WTI false without ET', C.indicatorLiveFn({ symbol: 'WTI' }, THU_TG_1000) === false);
win.ET = savedET;
chk('ET restored: marketOpenNow true again at Mon 10 AM', C.marketOpenNow(MON_1000) === true);

// --- source audits ---
const scr = src('assets/js/screener.js');
const chart = src('assets/js/screener-chart.js');
const btc = src('assets/js/btcchart.js');
chk('no fail-open fallback window left in screener.js', scr.indexOf('return mins >= 570 && mins < 960;') === -1);
chk('Thanksgiving out of CME_CLOSED', /var CME_CLOSED = \{[^}]*\}/.test(scr) && !/CME_CLOSED = \{[^}]*11-26/.test(scr) && !/CME_CLOSED = \{[^}]*11-25/.test(scr));
chk('pill scroll ignores in-page scrolls', /e\.target !== document/.test(scr));
chk('pill refresh is rAF-throttled', /queuePillRefresh/.test(scr) && /requestAnimationFrame/.test(scr));
chk('visibilitychange calls refreshLive()', /visibilitychange[\s\S]{0,300}?refreshLive\(\)/.test(scr));
chk('visibilitychange no longer calls only the chart refresh', !/visibilitychange[\s\S]{0,300}?ScreenerChartRefreshDeskLive/.test(scr));
chk('pack fetch has 8s abort', /function fetchPack[\s\S]{0,400}?8000/.test(scr));
chk('pack fetches use fetchPack (no bare pack fetch)', scr.indexOf("fetch('assets/data/screener-pack.json") === -1 && scr.indexOf("fetch('assets/data/spark-pack.json") === -1);
chk('pack fetch uses no-store', /fetchPack[\s\S]{0,200}?no-store/.test(scr) || /cache: 'no-store', signal/.test(scr));
chk('screener-chart.js uses the shared Worker fetch', chart.indexOf('window.__psWorkerFetch') !== -1);
chk('btcchart.js uses the shared Worker fetch', btc.indexOf('window.__psWorkerFetch') !== -1);
chk('screener-chart.js keeps a direct fallback', chart.indexOf('fetchWorkerDirect') !== -1);
chk('optional #3: pill overlap check untouched (no 390px change)', scr.indexOf('pillOverlapsTile') !== -1 && scr.indexOf("tr.bottom <= 0 || tr.top >= window.innerHeight") !== -1);

// --- shared Worker fetch: one network fetch for concurrent callers ---
async function sharedChecks() {
  // Phase 3 speed: the load chain starts fetching at script-eval time,
  // so its pack + prices fetches are already in flight when these checks
  // run — count Worker-URL fetches only; the shared-fetch assertions
  // are about the Worker fetch, not the pack/prices fetches.
  const workerCalls = () => fetchCalls.filter((u) => String(u).indexOf('workers.dev') !== -1).length;
  fetchCalls = [];
  const p1 = win.__psWorkerFetch(), p2 = win.__psWorkerFetch(), p3 = win.__psWorkerFetch();
  chk('shared: three concurrent calls return the same promise', p1 === p2 && p2 === p3);
  const d = await p1;
  chk('shared: resolves to the Worker JSON', d === workerJson);
  chk('shared: one network fetch for three callers', workerCalls() === 1, fetchCalls);
  await win.__psWorkerFetch();
  chk('shared: repeat call within TTL reuses (still one fetch)', workerCalls() === 1, fetchCalls);
}
// A failed fetch is cached for the same 55s window (every caller falls
// back on null; the next fetch is at most 55s away), so a down Worker is
// not hammered once per caller. A fresh sandbox proves it: the first
// call fails (null) and the immediate second call re-serves null without
// a second network fetch.
async function sharedFailChecks() {
  let calls = 0;
  const win2 = { addEventListener() {}, document: docStub, scrollY: 0, pageYOffset: 0,
    AbortController: undefined, requestAnimationFrame: undefined };
  const sb2 = { window: win2, document: docStub, history: {},
    sessionStorage: { getItem: () => null, setItem() {} },
    localStorage: { getItem: () => null, setItem() {} },
    // Phase 3 speed: same timer stubs as the first sandbox — the load
    // chain starts at script-eval time (its pack fetches fail here, so
    // the timers never fire, but the stubs must exist).
    setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {},
    // Count Worker-URL fetches only (Phase 3 speed: the load chain's
    // pack fetches also hit this stub at script-eval time).
    fetch: (url) => { if (String(url).indexOf('workers.dev') !== -1) calls++; return Promise.resolve({ ok: false, json: () => Promise.resolve(null) }); },
    console };
  vm.createContext(sb2);
  vm.runInContext(src('assets/js/et.js'), sb2);
  vm.runInContext(src('assets/js/screener.js'), sb2);
  const first = await win2.__psWorkerFetch();
  chk('shared: failed fetch resolves null (caller falls back)', first === null);
  const second = await win2.__psWorkerFetch();
  chk('shared: failure cached within TTL — no second network fetch', second === null && calls === 1, calls);
}
sharedChecks().then(sharedFailChecks).then(() => {
  console.log(`\n${n - f}/${n} passed`);
  process.exit(f ? 1 : 0);
}).catch((e) => { console.log('FAIL sharedChecks threw', e); process.exit(1); });
