#!/usr/bin/env node
/* Desk speed "big two" (audit candidates 7 + 8, 16 Dec 2026):
   (7) weekly-file per-load cache in screener-indicator-chart.js —
       each weekly URL is fetched once per page load (concurrent
       opens share the promise), a failure is evicted so Retry
       refetches, and the first fetch still uses cache:'no-store'
       (per-load only: nothing is persisted across loads).
   (8) patch-render cards in screener.js — patchCards keeps the
       exact DOM node for an unchanged card, syncs a changed card
       in place (node identity/focus survive, loser class flips),
       reorders by moving nodes, removes filtered-out symbols and
       non-card children, and prunes its HTML cache.
   Run: node tests/test_desk_speed_big_two.js */
const fs = require('fs'), path = require('path'), vm = require('vm');
const R = path.join(__dirname, '..');
let n = 0, f = 0;
const chk = (name, ok, info) => { n++; if (!ok) { f++; console.log('FAIL', name, info === undefined ? '' : JSON.stringify(info)); } else console.log('PASS', name); };
const src = (p) => fs.readFileSync(path.join(R, p), 'utf8');
const ind = src('assets/js/screener-indicator-chart.js');
const scr = src('assets/js/screener.js');
const page = src('screener.html');

// --- source audits ---
chk('7: loadData goes through fetchWeekly, no direct weekly fetch left',
  ind.indexOf('fetchWeekly(cfg.dataUrl)') !== -1 &&
  ind.indexOf('fetch(cfg.dataUrl') === -1);
chk('7: first fetch is cache:no-store (per-load only, never across loads)',
  /entry\.promise = fetch\(url, \{ cache: 'no-store' \}\)/.test(ind) &&
  !/localStorage\./.test(ind));
chk('7: failure evicts the cache entry (Retry really retries)',
  /if \(weeklyCache\[url\] === entry\) delete weeklyCache\[url\]; throw e;/.test(ind));
chk('16: weekly cache expires after 15 min, 200-with-no-weeks rejected + evicted',
  ind.indexOf('WEEKLY_CACHE_MAX_AGE_MS = 15 * 60 * 1000') !== -1 &&
  ind.indexOf("throw new Error('no static weeks')") !== -1);
chk('17: ta-lines cached per load, skipped while Trendlines off, fetched on turn-on',
  ind.indexOf('function fetchTaLinesFile()') !== -1 &&
  ind.indexOf('if (!state.cfg || !ENH.ta) return;') !== -1 &&
  ind.indexOf("if (k === 'ta' && ENH.ta) fetchTaLines();") !== -1);
chk('8: render patch-renders both grids, no whole-grid innerHTML left',
  scr.indexOf('patchCards(body,') !== -1 &&
  scr.indexOf('patchCards(itbody,') !== -1 &&
  scr.indexOf('body.innerHTML = list.map') === -1 &&
  scr.indexOf('itbody.innerHTML = indRows.map') === -1);
chk('pins: screener + lazy loader pinned once, engine pinned in loader, not eager',
  new Set([...page.matchAll(/assets\/js\/screener\.js\?v=([A-Za-z0-9_-]+)/g)].map(m => m[1])).size === 1 &&
  new Set([...page.matchAll(/assets\/js\/desk-lazy-loader\.js\?v=([A-Za-z0-9_-]+)/g)].map(m => m[1])).size === 1 &&
  page.indexOf('<script src="assets/js/screener-indicator-chart.js') === -1 &&
  new Set([...src('assets/js/desk-lazy-loader.js').matchAll(/screener-indicator-chart\.js\?v=([A-Za-z0-9_-]+)/g)].map(m => m[1])).size === 1);
// --- (7) behavioural: fetchWeekly in a vm sandbox ---
const fetchCalls = [];
let failNext = false, emptyNext = false;
// Fake clock so the 15-min weekly expiry is testable without waiting.
let fakeNow = Date.now();
const RealDate = Date;
function FakeDate(...a) { return a.length ? new RealDate(...a) : new RealDate(fakeNow); }
FakeDate.now = () => fakeNow;
FakeDate.parse = RealDate.parse;
FakeDate.UTC = RealDate.UTC;
FakeDate.prototype = RealDate.prototype;
const docStub = { addEventListener() {}, documentElement: { getAttribute: () => 'dark' },
  getElementById: () => null, querySelectorAll: () => [], querySelector: () => null,
  createElement: () => ({ appendChild() {}, setAttribute() {}, style: {} }),
  createTextNode: () => ({}), body: { appendChild() {} } };
const winInd = { addEventListener() {}, psC: (d) => d, document: docStub };
const sbInd = { window: winInd, document: docStub, console, Date: FakeDate,
  fetch: (url, opts) => {
    fetchCalls.push([String(url), opts && opts.cache]);
    if (failNext) { failNext = false; return Promise.resolve({ ok: false, json: () => Promise.resolve({}) }); }
    if (emptyNext) { emptyNext = false; return Promise.resolve({ ok: true, json: () => Promise.resolve({ weeks: [] }) }); }
    if (String(url).indexOf('ta-lines-desk') !== -1) {
      return Promise.resolve({ ok: true, json: () => Promise.resolve({ TSLA: { levels: [1], sloped: [] } }) });
    }
    return Promise.resolve({ ok: true, json: () => Promise.resolve({ weeks: [1], url: String(url) }) });
  } };
vm.createContext(sbInd); vm.runInContext(ind, sbInd);
const fetchWeekly = winInd.IndicatorChart.fetchWeekly;
chk('7: fetchWeekly exported for the harness', typeof fetchWeekly === 'function');

// --- (8) behavioural: patchCards against a minimal fake DOM ---
// Just enough DOM for patchCards: children, attributes, innerHTML
// parsing of one top-level element (the card/tile strings render()
// builds), insertBefore/removeChild/replaceChild.
class FakeEl {
  constructor(tag) {
    this.tagName = String(tag).toUpperCase();
    this.children = []; this.attributes = []; this._inner = ''; this.id = '';
  }
  get firstChild() { return this.children[0] || null; }
  get firstElementChild() { return this.children[0] || null; }
  getAttribute(name) { const a = this.attributes.find((x) => x.name === name); return a ? a.value : null; }
  hasAttribute(name) { return this.getAttribute(name) !== null; }
  setAttribute(name, value) {
    const a = this.attributes.find((x) => x.name === name);
    if (a) a.value = String(value); else this.attributes.push({ name, value: String(value) });
  }
  removeAttribute(name) { this.attributes = this.attributes.filter((x) => x.name !== name); }
  set innerHTML(html) {
    this._inner = html;
    const m = /^<(\w+)((?:\s+[\w-]+="[^"]*")*)>([\s\S]*)<\/\1>$/.exec(html);
    if (m) {
      const el = new FakeEl(m[1]);
      for (const am of m[2].matchAll(/([\w-]+)="([^"]*)"/g)) el.setAttribute(am[1], am[2]);
      el._inner = m[3];
      this.children = [el];
    } else this.children = [];
  }
  get innerHTML() { return this._inner; }
  insertBefore(node, ref) {
    const cur = this.children.indexOf(node);
    if (cur !== -1) this.children.splice(cur, 1);
    const i = ref ? this.children.indexOf(ref) : -1;
    if (i === -1) this.children.push(node); else this.children.splice(i, 0, node);
    return node;
  }
  removeChild(node) {
    const i = this.children.indexOf(node);
    if (i === -1) throw new Error('not a child');
    this.children.splice(i, 1); return node;
  }
  replaceChild(fresh, old) {
    const i = this.children.indexOf(old);
    if (i === -1) throw new Error('not a child');
    this.children[i] = fresh; return old;
  }
}
const docScr = {
  addEventListener() {}, getElementById: () => null, querySelector: () => null,
  querySelectorAll: () => [], documentElement: { getAttribute: () => 'dark' },
  hidden: false, createElement: (t) => new FakeEl(t),
};
const winScr = { addEventListener() {}, document: docScr, scrollY: 0, pageYOffset: 0,
  dispatchEvent() {} };
const sbScr = { window: winScr, document: docScr, history: {},
  sessionStorage: { getItem: () => null, setItem() {} },
  localStorage: { getItem: () => null, setItem() {} },
  setTimeout: () => 1, clearTimeout() {}, setInterval: () => 1, clearInterval() {},
  CustomEvent: function (t, o) { this.type = t; this.detail = (o && o.detail) || null; },
  fetch: () => Promise.resolve({ ok: true, json: () => Promise.resolve({}) }),
  console };
vm.createContext(sbScr);
vm.runInContext(src('assets/js/et.js'), sbScr);
vm.runInContext(scr, sbScr);
const patchCards = winScr.__psDeskPatch && winScr.__psDeskPatch.patchCards;
chk('8: patchCards exported for the harness', typeof patchCards === 'function');

const card = (sym, price, loser) => ({
  symbol: sym,
  html: '<article class="card' + (loser ? ' loser' : '') + '" data-symbol="' + sym +
    '" tabindex="0" aria-label="Open ' + sym + ' chart"><div class="price">$' + price + '</div></article>',
});

async function main() {
  // (7) same URL twice + concurrent: one network fetch, same object.
  const u1 = 'assets/data/stock-weekly-TSLA.json?v=20261210';
  const [a, b] = await Promise.all([fetchWeekly(u1), fetchWeekly(u1)]);
  const c = await fetchWeekly(u1);
  chk('7: same weekly URL fetched once per load', fetchCalls.filter((x) => x[0] === u1).length === 1, fetchCalls);
  chk('7: concurrent + later opens share the parsed file', a === b && b === c);
  chk('7: the one fetch used cache:no-store', fetchCalls[0][1] === 'no-store', fetchCalls);
  const d = await fetchWeekly('assets/data/stock-weekly-AAPL.json?v=20261210');
  chk('7: a different URL fetches separately', d.url.indexOf('AAPL') !== -1 && fetchCalls.length === 2, fetchCalls);
  // (7) failure evicted: next call refetches and can succeed.
  failNext = true;
  let threw = false;
  try { await fetchWeekly('assets/data/gold-weekly.json?v=ta2d10'); } catch (e) { threw = true; }
  const g = await fetchWeekly('assets/data/gold-weekly.json?v=ta2d10');
  chk('7: failed fetch rejects, is evicted, retry refetches',
    threw && g.url.indexOf('gold') !== -1 &&
    fetchCalls.filter((x) => x[0].indexOf('gold') !== -1).length === 2, fetchCalls);
  // (16) still cached at 14 min, refetched once past 15 min.
  fakeNow += 14 * 60 * 1000;
  await fetchWeekly(u1);
  chk('16: weekly entry still cached at 14 min',
    fetchCalls.filter((x) => x[0] === u1).length === 1, fetchCalls);
  fakeNow += 2 * 60 * 1000;
  const c2 = await fetchWeekly(u1);
  chk('16: weekly entry refetched after 15-min expiry',
    fetchCalls.filter((x) => x[0] === u1).length === 2 && c2 !== c, fetchCalls);
  // (16) a 200 with no weeks rejects, is not cached, retry refetches.
  emptyNext = true;
  let emptyThrew = false;
  try { await fetchWeekly('assets/data/stock-weekly-MU.json?v=20261210'); } catch (e) { emptyThrew = true; }
  const muW = await fetchWeekly('assets/data/stock-weekly-MU.json?v=20261210');
  chk('16: 200 with no weeks rejects, evicted, retry refetches',
    emptyThrew && muW.weeks.length === 1 &&
    fetchCalls.filter((x) => x[0].indexOf('MU') !== -1).length === 2, fetchCalls);
  // (17) ta-lines file fetched once per load, shared object; a
  // failure is evicted so the next turn-on retries.
  const fetchTaLinesFile = winInd.IndicatorChart.fetchTaLinesFile;
  chk('17: fetchTaLinesFile exported for the harness', typeof fetchTaLinesFile === 'function');
  failNext = true;
  let taThrew = false;
  try { await fetchTaLinesFile(); } catch (e) { taThrew = true; }
  const [t1, t2] = await Promise.all([fetchTaLinesFile(), fetchTaLinesFile()]);
  const t3 = await fetchTaLinesFile();
  chk('17: ta-lines failure evicted, success cached once per load',
    taThrew && t1 === t2 && t2 === t3 && t1.TSLA.levels.length === 1 &&
    fetchCalls.filter((x) => x[0].indexOf('ta-lines-desk') !== -1).length === 2, fetchCalls);

  // (8) first render creates nodes; unchanged re-render keeps them.
  const body = new FakeEl('div'); body.id = 'screener-body';
  patchCards(body, [card('TSLA', '400.00'), card('AAPL', '200.00'), card('MU', '100.00', true)]);
  chk('8: first render creates 3 cards in order',
    body.children.map((x) => x.getAttribute('data-symbol')).join(',') === 'TSLA,AAPL,MU');
  const [tsla, aapl, mu] = body.children;
  chk('8: loser highlight carried in the class', mu.getAttribute('class') === 'card loser');
  patchCards(body, [card('TSLA', '400.00'), card('AAPL', '200.00'), card('MU', '100.00', true)]);
  chk('8: unchanged tick keeps every node identical',
    body.children[0] === tsla && body.children[1] === aapl && body.children[2] === mu);
  // Changed card: same node, synced in place; neighbours untouched.
  patchCards(body, [card('TSLA', '401.50'), card('AAPL', '200.00'), card('MU', '99.00')]);
  chk('8: changed cards keep their nodes (focus survives)',
    body.children[0] === tsla && body.children[1] === aapl && body.children[2] === mu);
  chk('8: changed price painted, loser class dropped when it recovers',
    tsla.innerHTML.indexOf('$401.50') !== -1 && mu.getAttribute('class') === 'card' &&
    mu.innerHTML.indexOf('$99.00') !== -1);
  chk('8: aria-label attribute synced', tsla.getAttribute('aria-label') === 'Open TSLA chart');
  // Reorder (sort) moves nodes; filter removes; return re-creates.
  patchCards(body, [card('MU', '99.00'), card('TSLA', '401.50')]);
  chk('8: reorder + filter moves/removes existing nodes',
    body.children.length === 2 && body.children[0] === mu && body.children[1] === tsla);
  patchCards(body, [card('MU', '99.00'), card('TSLA', '401.50'), card('AAPL', '200.00')]);
  chk('8: filtered-out symbol returning is parsed fresh (cache pruned)',
    body.children.length === 3 && body.children[2] !== aapl &&
    body.children[2].getAttribute('data-symbol') === 'AAPL');
  // Empty list clears; non-card children (error <p>/skeleton) removed.
  const it = new FakeEl('div'); it.id = 'indicators-body';
  const errP = new FakeEl('p'); it.children = [errP];
  patchCards(it, [{ symbol: 'WTI', html: '<div class="tile" data-symbol="WTI" tabindex="0" role="button" aria-label="Open WTI chart"><div class="v">$60.00</div></div>' }]);
  chk('8: non-card child removed, tile rendered',
    it.children.length === 1 && it.children[0].getAttribute('data-symbol') === 'WTI');
  patchCards(it, []);
  chk('8: empty render clears the grid', it.children.length === 0);

  console.log('\ndesk-speed-big-two checks ' + (n - f) + '/' + n + ' passed');
  process.exit(f ? 1 : 0);
}
main().catch((e) => { console.log('FAIL main threw', e); process.exit(1); });
