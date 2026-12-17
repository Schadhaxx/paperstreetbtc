#!/usr/bin/env node
/* Desk caption intraday vs close (Dwight PR #85 review, 17 Dec 2026).
   Loads the real assets/js/et.js then assets/js/screener.js in a vm
   sandbox and drives window.__psDeskClock.quoteIsIntraday.
   US10Y's last stamp of a trading day is 2:59 PM ET (holds overnight),
   so US10Y closes at 3:00 PM ET; VIX (4:15 PM), stocks (4:00 PM) and
   futures/FX (5:00 PM) keep their own closes. Run:
   node tests/test_desk_caption_intraday.js */
const fs = require('fs'), path = require('path'), vm = require('vm');
const R = path.join(__dirname, '..');
let n = 0, f = 0;
const chk = (name, ok, info) => { n++; if (!ok) { f++; console.log('FAIL', name, info === undefined ? '' : JSON.stringify(info)); } else console.log('PASS', name); };
const src = (p) => fs.readFileSync(path.join(R, p), 'utf8');
const docStub = { addEventListener() {}, getElementById: () => null, querySelector: () => null,
  querySelectorAll: () => [], documentElement: { getAttribute: () => 'dark' }, hidden: false, createElement: () => ({}) };
const win = { addEventListener() {}, document: docStub, scrollY: 0, pageYOffset: 0,
  AbortController: undefined, requestAnimationFrame: undefined };
const sb = { window: win, document: docStub, history: {},
  sessionStorage: { getItem: () => null, setItem() {} },
  localStorage: { getItem: () => null, setItem() {} },
  setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {},
  fetch: () => Promise.resolve({ ok: false, json: () => Promise.resolve(null) }),
  console };
vm.createContext(sb);
vm.runInContext(src('assets/js/et.js'), sb);
vm.runInContext(src('assets/js/screener.js'), sb);
const C = win.__psDeskClock;
chk('exports quoteIsIntraday', C && typeof C.quoteIsIntraday === 'function');
const q = (sym, ms) => C.quoteIsIntraday({ symbol: sym }, Math.floor(ms / 1000));
// UTC ms. Dec 2026 is EST (UTC-5); Jul 2026 is EDT (UTC-4).
const EST = (d, h, mi) => Date.UTC(2026, 11, d, h + 5, mi);
const EDT = (d, h, mi) => Date.UTC(2026, 6, d, h + 4, mi);

// Wed 16 Dec 2026 (EST)
chk('US10Y 2:59 PM ET -> close', q('US10Y', EST(16, 14, 59)) === false);
chk('US10Y 3:00 PM ET -> close', q('US10Y', EST(16, 15, 0)) === false);
chk('US10Y 11:00 AM ET -> intraday', q('US10Y', EST(16, 11, 0)) === true);
chk('US10Y 8:40 AM ET -> intraday', q('US10Y', EST(16, 8, 40)) === true);
chk('US10Y 2:58 PM ET -> intraday', q('US10Y', EST(16, 14, 58)) === true);
chk('VIX 2:59 PM ET -> intraday', q('VIX', EST(16, 14, 59)) === true);
chk('VIX 4:15 PM ET -> close', q('VIX', EST(16, 16, 15)) === false);
chk('DIA 2:59 PM ET -> intraday', q('DIA', EST(16, 14, 59)) === true);
chk('DIA 4:00 PM ET -> close', q('DIA', EST(16, 16, 0)) === false);
chk('TSLA 2:59 PM ET -> intraday', q('TSLA', EST(16, 14, 59)) === true);
chk('DXY 4:30 PM ET -> intraday', q('DXY', EST(16, 16, 30)) === true);
chk('GOLD 5:00 PM ET -> close', q('GOLD', EST(16, 17, 0)) === false);
// DST: Wed 15 Jul 2026 (EDT)
chk('US10Y 2:59 PM EDT -> close', q('US10Y', EDT(15, 14, 59)) === false);
chk('US10Y 11:00 AM EDT -> intraday', q('US10Y', EDT(15, 11, 0)) === true);
chk('VIX 2:59 PM EDT -> intraday', q('VIX', EDT(15, 14, 59)) === true);
// Early close: Thu 24 Dec 2026 NYSE closes 1:00 PM ET
chk('US10Y early close 12:59 PM ET -> close', q('US10Y', EST(24, 12, 59)) === false);
chk('US10Y early close 11:00 AM ET -> intraday', q('US10Y', EST(24, 11, 0)) === true);
chk('VIX early close 12:59 PM ET -> close', q('VIX', EST(24, 12, 59)) === false);
// Weekend stamp = Friday close
chk('US10Y Sat -> close', q('US10Y', EST(19, 12, 0)) === false);

console.log('\n' + (n - f) + '/' + n + ' passed');
process.exit(f ? 1 : 0);
