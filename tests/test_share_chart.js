#!/usr/bin/env node
const path = require('path');
const fs = require('fs');
const SH = require(path.join(__dirname, '..', 'assets/js/ps-share-chart.js'));
let n = 0, f = 0;
const chk = (name, ok, info) => { n++; if (!ok) { f++; console.log('FAIL', name, info === undefined ? '' : JSON.stringify(info)); } };
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);

chk('btc round-trip', eq(SH.decode(SH.encode('btc', { r: '1Y', t: 'candles', g: 'monthly', ma: 'sma50,sma200', rsi: '1' })),
  { surface: 'btc', params: { g: 'monthly', ma: 'sma50,sma200', r: '1Y', rsi: '1', t: 'candles' } }));
chk('desk round-trip', eq(SH.decode(SH.encode('desk', { sym: 'MSTR', r: '52', enh: 'boll,ma', map: '20,50' })),
  { surface: 'desk', params: { enh: 'boll,ma', map: '20,50', r: '52', sym: 'MSTR' } }));
chk('defaults omitted', SH.encode('btc', { r: '', log: false, tl: null }) === '#share=btc');
chk('true becomes 1', SH.encode('btc', { log: true }) === '#share=btc&log=1');
chk('unknown surface rejected', SH.encode('nope', { r: '1Y' }) === '' && SH.decode('#share=nope&r=1Y') === null);
chk('non-share hash ignored', SH.decode('#benchmarks') === null && SH.decode('') === null && SH.decode(null) === null);
chk('unsafe values dropped', eq(SH.decode('#share=btc&r=<script>&t=candles'),
  { surface: 'btc', params: { t: 'candles' } }));
chk('duplicate keys first wins', SH.decode('#share=btc&r=1Y&r=5Y').params.r === '1Y');
chk('overlong hash rejected', SH.decode('#share=btc&r=' + 'x'.repeat(700)) === null);
chk('pick falls back', SH.pick({ r: 'bogus' }, 'r', ['1D', '1Y'], '1D') === '1D'
  && SH.pick({ r: '1Y' }, 'r', ['1D', '1Y'], '1D') === '1Y'
  && SH.pick({}, 'r', ['1D'], '1D') === '1D');
chk('pickList filters and dedupes', eq(SH.pickList({ ma: 'sma50,bogus,sma50,ema20' }, 'ma',
  ['sma20', 'sma50', 'ema20'], []), ['sma50', 'ema20']));
chk('pickList all-invalid falls back', eq(SH.pickList({ ma: 'bogus' }, 'ma', ['sma20'], ['sma20']), ['sma20']));
chk('flag only 1', SH.flag({ log: '1' }, 'log') === true && SH.flag({ log: 'yes' }, 'log') === false
  && SH.flag({}, 'log') === false);
chk('BRK.B symbol survives', SH.decode(SH.encode('desk', { sym: 'BRK.B' })).params.sym === 'BRK.B');

const phone = SH.layout(1230, 1000, false);
chk('phone chart uses rail layout', phone.mode === 'rail' && phone.rail.w >= 260, phone);
chk('phone chart fills card height', phone.chart.h >= 590 && phone.chart.w >= 720, phone.chart);
chk('phone chart area at least 2.5x old card', phone.chart.w * phone.chart.h >= 2.5 * 421 * 342,
  phone.chart.w * phone.chart.h);
const phoneRsi = SH.layout(1230, 1000, true);
chk('rail RSI strip below main chart', phoneRsi.mode === 'rail' && phoneRsi.extra
  && phoneRsi.extra.y > phoneRsi.chart.y && phoneRsi.extra.y + phoneRsi.extra.h <= 635, phoneRsi);
const wide = SH.layout(2600, 1000, false);
chk('wide chart fills card width', wide.mode === 'strip' && wide.chart.w === 1120, wide.chart);
const wideRsi = SH.layout(2600, 1000, true);
chk('strip RSI strip below main chart', wideRsi.mode === 'strip' && wideRsi.extra
  && wideRsi.extra.y >= wideRsi.chart.y + wideRsi.chart.h, wideRsi);
chk('no canvas falls back to strip', SH.layout(0, 0, false).mode === 'strip');
chk('chart stays inside card', [phone, phoneRsi, wide, wideRsi].every((L) =>
  L.chart.x >= 40 && L.chart.y >= 40 && L.chart.x + L.chart.w <= 1160
  && L.chart.y + L.chart.h <= 635));

chk('x text carries title, price, sub, link',
  SH.xText({ title: 'Bitcoin \u00b7 BTC/USD', price: '$87,123', sub: '1Y \u00b7 BTC -12.34%' },
    'https://paperstreetbtc.com/#share=btc&r=1Y') ===
    'Bitcoin \u00b7 BTC/USD \u2014 $87,123\n1Y \u00b7 BTC -12.34%\n\nMake your own chart: https://paperstreetbtc.com/#share=btc&r=1Y');
chk('x text falls back to pills', SH.xText({ title: 'BTC', pills: ['1Y', 'candles'] }, 'L')
  .indexOf('1Y \u00b7 candles') >= 0);
chk('x text caps long detail, keeps link',
  (() => { const x = SH.xText({ title: 'T', sub: 'y'.repeat(400) }, 'https://paperstreetbtc.com/#share=desk');
    return x.length <= 280 && x.endsWith('https://paperstreetbtc.com/#share=desk'); })());
chk('x intent url encodes',
  SH.xIntentUrl('a b&c\nd') === 'https://x.com/intent/post?text=a%20b%26c%0Ad');

const shareSrc = fs.readFileSync(path.join(__dirname, '..', 'assets/js/ps-share-chart.js'), 'utf8');
chk('rail domain always on its own line', shareSrc.includes(
  "ctx.fillText(fitText(ctx, 'paperstreetbtc.com', rw), rx, H - pad - 34);")
  && !shareSrc.includes('brandW + 12'));
chk('strip domain on its own line', shareSrc.includes(
  "ctx.fillText('paperstreetbtc.com', pad, 638);")
  && !shareSrc.includes('pad + bw + 12'));
chk('open sheet refreshes on outside click', shareSrc.includes('scheduleRefresh')
  && shareSrc.includes("document.addEventListener('click'")
  && shareSrc.includes("window.addEventListener('hashchange', scheduleRefresh)"));
chk('refresh treats sticky Desk header bottom as top limit',
  shareSrc.includes("sheet.closest('.ind-dialog')")
  && shareSrc.includes("dialog.querySelector('.ind-head')")
  && shareSrc.includes('topLimit = hr.bottom')
  && shareSrc.includes('r.top < topLimit')
  && shareSrc.includes('sheet.style.scrollMarginTop = margin')
  && shareSrc.includes("sheet.scrollIntoView({ block: 'start'"));
chk('sheet buttons not sticky, preview capped, dark button colors',
  !shareSrc.includes('.ps-share-btns{display:flex;flex-wrap:wrap;gap:8px;margin-top:9px;position:sticky')
  && shareSrc.includes('max-height:min(30vh,260px)')
  && shareSrc.includes('background:#0b1224;color:#e8eef7')
  && !shareSrc.includes('color-mix(in srgb,Canvas'));
const indSrc = fs.readFileSync(path.join(__dirname, '..', 'assets/js/screener-indicator-chart.js'), 'utf8');
chk('desk share sub carries range %', indSrc.includes('function shareSub()')
  && indSrc.includes('row.ytdPct') && indSrc.includes('sub: shareSub')
  && !indSrc.includes("state.cfg.symbol + ' \\u00b7 The Desk' : 'The Desk'"));

chk('desktop paste hint stays in sheet', shareSrc.includes('ps-share-hint')
  && shareSrc.includes('paste (Ctrl/Cmd+V) to attach it, then hit Post'));
chk('phone prompt says choose X', shareSrc.includes('choose X, then hit Post')
  && shareSrc.includes("say('Choose X in the share sheet, then hit Post.')"));
const panelSrc = fs.readFileSync(path.join(__dirname, '..', 'assets/js/btcchart-panel.js'), 'utf8');
chk('share sub uses selected range % not 24h', panelSrc.includes("rr.textContent.match(/BTC ([+-][\\d,.]+%)/)")
  && !panelSrc.includes("live.chg.toFixed(1)+'% 24h'):'')"));

console.log((f ? 'FAIL' : 'PASS') + ' share_chart ' + (n - f) + '/' + n);
process.exit(f ? 1 : 0);
