#!/usr/bin/env node
/* Desk YTD across a cross-year week (28 Dec 2026 - 3 Jan 2027).
   Loads the real assets/js/screener-indicator-chart.js in a vm sandbox.
   Run: node tests/test_desk_ytd_cross_year.js */
const fs = require('fs'), path = require('path'), vm = require('vm');
const R = path.join(__dirname, '..');
let n = 0, f = 0;
const chk = (name, ok, info) => { n++; if (!ok) { f++; console.log('FAIL', name, info === undefined ? '' : JSON.stringify(info)); } else console.log('PASS', name); };
const src = fs.readFileSync(path.join(R, 'assets/js/screener-indicator-chart.js'), 'utf8');
const doc = { addEventListener() {}, documentElement: { getAttribute: () => 'dark' }, getElementById: () => null,
  querySelectorAll: () => [], querySelector: () => null, createElement: () => ({ appendChild() {}, setAttribute() {}, style: {} }),
  createTextNode: () => ({}), body: { appendChild() {} } };
const win = { addEventListener() {}, psC: (d) => d, document: doc };
const sb = { window: win, document: doc, fetch: () => Promise.reject(new Error('no net')), console };
vm.createContext(sb); vm.runInContext(src, sb);
const IC = win.IndicatorChart;
chk('exports weekYear, modalYear, sliceRange, setYtdState, fileSessionISO',
  ['weekYear', 'modalYear', 'sliceRange', 'setYtdState', 'fileSessionISO'].every(k => typeof IC[k] === 'function'));

const load = (name) => JSON.parse(fs.readFileSync(path.join(R, 'assets/data', name), 'utf8'));
const SD = (iso) => vm.runInContext('new Date(' + JSON.stringify(iso) + ')', sb);
const toDates = (weeks) => weeks.map(w => Object.assign({}, w, { monday: SD(w.monday), sunday: SD(w.sunday) }));
const mon = (w) => (typeof w.monday === 'string' ? w.monday : w.monday.toISOString()).slice(0, 10);

const aapl = load('stock-weekly-AAPL.json');
const gold = load('gold-weekly.json');
chk('AAPL file session is 2026-12-28', IC.fileSessionISO(aapl) === '2026-12-28', IC.fileSessionISO(aapl));
chk('gold asOf "28 Dec 2026, ..." parses to 2026-12-28', IC.fileSessionISO(gold) === '2026-12-28', IC.fileSessionISO(gold));

for (const [name, file] of [['AAPL', aapl], ['GOLD', gold], ['SPCX', load('stock-weekly-SPCX.json')]]) {
  const last = file.weeks[file.weeks.length - 1];
  chk(name + ': last week is 2026-12-28 / 2027-01-03', last.monday === '2026-12-28' && last.sunday === '2027-01-03', last);
  const through = IC.fileSessionISO(file);
  for (const [kind, weeks] of [['strings', file.weeks], ['Dates', toDates(file.weeks)]]) {
    const shown = IC.setYtdState(weeks, through);
    chk(name + ' (' + kind + '): modalYear is 2026', IC.modalYear() === 2026, IC.modalYear());
    const expect = weeks.filter(w => mon(w) >= (name === 'SPCX' ? '2026-06-08' : '2025-12-29')).length;
    chk(name + ' (' + kind + '): YTD starts at the first 2026 week and keeps the cross-year week',
      shown.length === expect && mon(shown[shown.length - 1]) === '2026-12-28' &&
      mon(shown[0]) === (name === 'SPCX' ? '2026-06-08' : '2025-12-29'),
      { len: shown.length, expect, first: mon(shown[0]), last: mon(shown[shown.length - 1]) });
    if (name !== 'SPCX') chk(name + ' (' + kind + '): YTD has 53 weeks (52 through 27 Dec plus 28 Dec)', shown.length === 53, shown.length);
  }
}

chk('cross-year week 2026-12-28 / 2027-01-03 is 2026', IC.weekYear({ monday: '2026-12-28', sunday: '2027-01-03' }) === 2026);
chk('cross-year week 2025-12-29 / 2026-01-04 (2 Jan session) is 2026', IC.weekYear({ monday: '2025-12-29', sunday: '2026-01-04' }) === 2026);
chk('cross-year week 2021-12-27 / 2022-01-02 (all sessions in 2021) is 2021', IC.weekYear({ monday: '2021-12-27', sunday: '2022-01-02' }) === 2021);
chk('cross-year week 2024-12-30 / 2025-01-05 is 2025', IC.weekYear({ monday: '2024-12-30', sunday: '2025-01-05' }) === 2025);
chk('same-year week keeps its year', IC.weekYear({ monday: '2026-12-21', sunday: '2026-12-27' }) === 2026);

const next = aapl.weeks.concat([{ monday: '2027-01-04', sunday: '2027-01-10', label: '4 Jan 2027 - 10 Jan 2027', days: 1, open: 1, high: 1, low: 1, close: 1 }]);
for (const [kind, weeks] of [['strings', next], ['Dates', toDates(next)]]) {
  const shown = IC.setYtdState(weeks, '2027-01-04');
  chk('first 2027 week (' + kind + '): modalYear rolls to 2027', IC.modalYear() === 2027, IC.modalYear());
  chk('first 2027 week (' + kind + '): YTD is the single 2027-01-04 week', shown.length === 1 && mon(shown[0]) === '2027-01-04', shown.map(mon));
}

const early = aapl.weeks.map(w => w);
const shownEarly = IC.setYtdState(toDates(early.filter(w => w.monday <= '2026-01-02' || w.monday === '2025-12-29')), '2026-01-02');
chk('early Jan 2026: YTD is the 29 Dec 2025 week only', shownEarly.length === 1 && mon(shownEarly[0]) === '2025-12-29' && IC.modalYear() === 2026,
  { len: shownEarly.length, year: IC.modalYear() });

console.log(f ? f + '/' + n + ' FAILED' : 'ALL ' + n + ' PASS');
process.exit(f ? 1 : 0);
