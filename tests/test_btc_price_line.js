#!/usr/bin/env node
/* BTC chart price line (13 Dec 2026): pure-helper unit tests.
   Loads the REAL loader (assets/js/btcchart.js, for the bridge fmt()
   CAD conversion) and the REAL panel (assets/js/btcchart-panel.js) in
   a vm sandbox, then checks window.__BTC_PRICE_LINE:
   - linear + log price<->Y round-trips to 1e-9 (relative),
   - log across ~6 decades ($0.05 .. $150,000) with the exact inverse
     10^(llo + f*(lhi-llo)) (mid-plot = geometric mean),
   - linear $0 floor, lo<=0 / v<=0 / hi<=lo log guards fail closed,
   - right-label clamp T+9 .. T+ih-9,
   - CAD fmt parity (bridge fmt, stored USD) on linear and log reads,
   - tap state machine: place / second-tap-within-tolerance clears /
     far second tap moves / outside clears / compare never places,
   - draw: compare hidden, tapped out-of-plot hidden but retained,
     chip label clamped, LIVE-tag avoidance, hover wins over tap.
   Run: node tests/test_btc_price_line.js */
const fs = require('fs'), path = require('path'), vm = require('vm');
const R = path.join(__dirname, '..');
let n = 0, f = 0;
const chk = (name, ok, info) => { n++; if (!ok) { f++; console.log('FAIL', name, info === undefined ? '' : JSON.stringify(info)); } else console.log('PASS', name); };
const rel = (a, b) => Math.abs(a - b) / Math.max(Math.abs(b), 1e-12);

/* --- sandbox: loader first (real fmt/CUR), then the panel --- */
function el() {
  return { style: {}, children: [], classList: { add() {}, remove() {}, toggle() {} },
    querySelector: () => null, querySelectorAll: () => [],
    setAttribute() {}, getAttribute: () => null, addEventListener() {},
    insertAdjacentHTML() {}, appendChild() {}, getBoundingClientRect: () => ({ left: 0, top: 0, width: 0, height: 0 }) };
}
const pill = el(), btcLive = el();
const doc = { addEventListener() {}, documentElement: { getAttribute: () => 'dark', classList: { add() {}, remove() {} } },
  currentScript: { src: 'http://localhost/assets/js/btcchart.js?v=wr33' },
  getElementById: (id) => (id === 'hdrTick' ? pill : id === 'btcLive' ? btcLive : null),
  querySelectorAll: () => [], querySelector: () => null,
  createElement: () => el(), body: el(), head: el() };
const sb = { window: null, document: doc, console, location: { href: 'http://localhost/', hash: '' },
  fetch: () => Promise.reject(new Error('no net')), addEventListener() {}, setInterval: () => 0, setTimeout };
sb.window = sb;
sb.BC_CUR = { code: 'CAD', rate: 1.37 }; /* /clock/ sets this before the loader */
vm.createContext(sb);
vm.runInContext(fs.readFileSync(path.join(R, 'assets/js/btcchart.js'), 'utf8'), sb);
chk('loader bridge present with CAD fmt', sb.__BTCP && sb.__BTCP.fmt(100000) === 'C$137,000', sb.__BTCP && sb.__BTCP.fmt(100000));
vm.runInContext(fs.readFileSync(path.join(R, 'assets/js/btcchart-panel.js'), 'utf8'), sb);
const PL = sb.__BTC_PRICE_LINE;
chk('panel exposes __BTC_PRICE_LINE helpers', !!PL && ['priceAtY', 'yAtPrice', 'clampLabelY', 'format', 'tapAt', 'draw', 'clear', 'state'].every((k) => typeof PL[k] === 'function'));

/* --- linear round-trip --- */
const lin = { lo: 50000, hi: 150000, log: false, T: 18, ih: 238, L: 62, iw: 500, sx: false };
for (const v of [50000, 54321.09, 100000, 149999.99, 150000]) {
  const y = PL.yAtPrice(lin, v), back = PL.priceAtY(lin, y);
  chk('linear round-trip $' + v, rel(back, v) < 1e-9, [y, back]);
}
chk('linear top = hi, bottom = lo', PL.priceAtY(lin, lin.T) === 150000 && PL.priceAtY(lin, lin.T + lin.ih) === 50000);
chk('linear mid-plot = midpoint', rel(PL.priceAtY(lin, lin.T + lin.ih / 2), 100000) < 1e-12);
chk('priceAtY outside plot = null', PL.priceAtY(lin, lin.T - 1) === null && PL.priceAtY(lin, lin.T + lin.ih + 1) === null);

/* --- log round-trip across ~6 decades: $0.05 .. $150,000 --- */
const log = { lo: 0.05, hi: 150000, log: true, T: 18, ih: 238, L: 62, iw: 500, sx: false };
for (const v of [0.05, 0.5, 5, 50, 500, 5000, 50000, 150000]) {
  const y = PL.yAtPrice(log, v), back = PL.priceAtY(log, y);
  chk('log round-trip $' + v, rel(back, v) < 1e-9, [y, back]);
}
chk('log mid-plot = geometric mean (exact inverse)', rel(PL.priceAtY(log, log.T + log.ih / 2), Math.sqrt(0.05 * 150000)) < 1e-12,
  PL.priceAtY(log, log.T + log.ih / 2));
chk('log top = hi, bottom = lo', rel(PL.priceAtY(log, log.T), 150000) < 1e-12 && rel(PL.priceAtY(log, log.T + log.ih), 0.05) < 1e-12);
const log6 = { lo: 0.1, hi: 100000, log: true, T: 0, ih: 600, L: 0, iw: 100, sx: false }; /* exactly 6 decades */
chk('log 6-decade decades land evenly', [0.1, 1, 10, 100, 1000, 10000, 100000].every((v, i) => Math.abs(PL.yAtPrice(log6, v) - (600 - i * 100)) < 1e-9),
  [0.1, 1, 10, 100, 1000, 10000, 100000].map((v) => PL.yAtPrice(log6, v)));

/* --- $0 floor + guards --- */
const neg = { lo: -20000, hi: 100000, log: false, T: 18, ih: 238, L: 62, iw: 500, sx: false };
chk('linear $0 floor at plot bottom', PL.priceAtY(neg, neg.T + neg.ih) === 0, PL.priceAtY(neg, neg.T + neg.ih));
chk('linear $0 floor below zero crossing', PL.priceAtY(neg, neg.T + neg.ih * 0.99) === 0);
chk('log lo<=0 guard: priceAtY null', PL.priceAtY({ lo: 0, hi: 100, log: true, T: 0, ih: 100 }, 50) === null &&
  PL.priceAtY({ lo: -5, hi: 100, log: true, T: 0, ih: 100 }, 50) === null);
chk('log lo<=0 / v<=0 guard: yAtPrice null', PL.yAtPrice({ lo: 0, hi: 100, log: true, T: 0, ih: 100 }, 10) === null &&
  PL.yAtPrice(log, 0) === null && PL.yAtPrice(log, -1) === null);
chk('hi<=lo guard fails closed', PL.priceAtY({ lo: 100, hi: 100, log: false, T: 0, ih: 100 }, 50) === null &&
  PL.yAtPrice({ lo: 100, hi: 50, log: true, T: 0, ih: 100 }, 75) === null &&
  PL.priceAtY(null, 50) === null && PL.yAtPrice(undefined, 1) === null);

/* --- label clamp --- */
chk('label clamp top T+9', PL.clampLabelY(lin, lin.T) === lin.T + 9);
chk('label clamp bottom T+ih-9', PL.clampLabelY(lin, lin.T + lin.ih) === lin.T + lin.ih - 9);
chk('label clamp middle untouched', PL.clampLabelY(lin, 137) === 137);

/* --- CAD fmt parity: stored USD, label through bridge fmt --- */
const linPrice = PL.priceAtY(lin, lin.T + lin.ih / 2); /* $100,000 USD */
chk('CAD fmt linear read', PL.format(linPrice) === 'C$137,000' && linPrice === 100000, PL.format(linPrice));
const logPrice = PL.priceAtY({ lo: 100, hi: 1000000, log: true, T: 18, ih: 238, L: 62, iw: 500 }, 18 + 119); /* $10,000 USD */
chk('CAD fmt log read', rel(logPrice, 10000) < 1e-12 && PL.format(logPrice) === 'C$13,700', [logPrice, PL.format(logPrice)]);
sb.BC_setCurrency('USD', 1);
chk('USD fmt after currency switch back', PL.format(100000) === '$100,000', PL.format(100000));
sb.BC_setCurrency('CAD', 1.37);
chk('CAD fmt restored, tapped USD unchanged by currency', PL.format(100000) === 'C$137,000');

/* --- tap state machine --- */
PL.clear();
chk('tap places at exact Y price', PL.tapAt(lin, lin.T + lin.ih / 2) === 'placed' && PL.state().tapUsd === 100000, PL.state());
chk('second tap within tolerance clears', PL.tapAt(lin, lin.T + lin.ih / 2 + PL.tolerance - 1) === 'cleared' && PL.state().tapUsd === null);
PL.tapAt(lin, lin.T + 20);
const firstTap = PL.state().tapUsd;
chk('far second tap moves (not clears)', PL.tapAt(lin, lin.T + lin.ih - 20) === 'placed' &&
  PL.state().tapUsd !== null && PL.state().tapUsd < firstTap, [firstTap, PL.state().tapUsd]);
chk('outside-plot tap clears', PL.tapAt(lin, lin.T - 5) === 'outside' && PL.state().tapUsd === null);
chk('compare tap never places', PL.tapAt(Object.assign({}, lin, { sx: true }), lin.T + 50) === 'none' && PL.state().tapUsd === null);

/* --- draw with a recording ctx stub --- */
function ctxStub() {
  const calls = { texts: [], rects: [] };
  return { calls, save() {}, restore() {}, beginPath() {}, moveTo() {}, lineTo() {}, stroke() {}, fill() {},
    setLineDash() {}, measureText: (t) => ({ width: t.length * 7 }),
    rect(x, y, w, h) { calls.rects.push({ x, y, w, h }); },
    fillText(t, x, y) { calls.texts.push({ t, x, y }); } };
}
PL.clear(); PL.setTapUsd(100000);
let c = ctxStub(), drawn = PL.draw(c, lin);
chk('draw tapped: visible, exact Y, CAD chip text', !!drawn && drawn.visible && drawn.source === 'tap' &&
  Math.abs(drawn.y - (lin.T + lin.ih / 2)) < 1e-9 && drawn.text === 'C$137,000' && c.calls.texts[0].t === 'C$137,000', drawn);
c = ctxStub(); drawn = PL.draw(c, Object.assign({}, lin, { sx: true }));
chk('draw compare: hidden, nothing painted', drawn === null && c.calls.texts.length === 0 && PL.state().last.reason === 'compare');
PL.setTapUsd(200000); /* above hi: rescale pushed it out of the plot */
c = ctxStub(); drawn = PL.draw(c, lin);
chk('draw tapped out-of-plot: hidden not clamped, USD retained', drawn === null && c.calls.texts.length === 0 &&
  PL.state().tapUsd === 200000 && PL.state().last.reason === 'out-of-plot', PL.state());
PL.setTapUsd(150000);
drawn = PL.draw(ctxStub(), lin);
chk('draw chip label clamped at top', drawn.labelY === lin.T + 9 && drawn.y === lin.T, drawn);
PL.setTapUsd(50000);
drawn = PL.draw(ctxStub(), lin);
chk('draw chip label clamped at bottom', drawn.labelY === lin.T + lin.ih - 9 && drawn.y === lin.T + lin.ih, drawn);
PL.setHoverY(lin.T + 30);
drawn = PL.draw(ctxStub(), lin);
chk('hover wins over tap at exact pointer Y', drawn.source === 'hover' && drawn.y === lin.T + 30 &&
  rel(drawn.price, PL.priceAtY(lin, lin.T + 30)) < 1e-12, drawn);
PL.clear();
chk('clear drops hover + tap', PL.state().hoverY === null && PL.state().tapUsd === null);
/* LIVE-tag avoidance: chip steps aside, line Y stays exact */
const liveGeom = Object.assign({}, lin, { liveTag: { x: lin.L + lin.iw - 90, y: lin.T + lin.ih / 2 - 8, w: 82, h: 16 } });
PL.setTapUsd(100000);
drawn = PL.draw(ctxStub(), liveGeom);
chk('chip avoids LIVE tag, line exact', drawn.y === lin.T + lin.ih / 2 &&
  (drawn.chip.y + drawn.chip.h <= liveGeom.liveTag.y || drawn.chip.y >= liveGeom.liveTag.y + liveGeom.liveTag.h), drawn);
PL.clear();

console.log('BTC PRICE LINE TESTS', n, 'FAIL', f);
process.exit(f ? 1 : 0);
