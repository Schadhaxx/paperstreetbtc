#!/usr/bin/env node
const path = require('path');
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

chk('x text carries title, price, pills, link',
  SH.xText({ title: 'BTC', price: '$87,123', pills: ['1Y', 'candles'] },
    'https://paperstreetbtc.com/#share=btc&r=1Y') ===
    'BTC \u2014 $87,123\n1Y \u00b7 candles\n\nMake your own chart: https://paperstreetbtc.com/#share=btc&r=1Y');
chk('x text prefers sub over pills',
  SH.xText({ title: 'The Desk \u2014 comparison', sub: 'note here', pills: ['YTD'] }, 'L')
    .indexOf('note here') >= 0);
chk('x text caps long detail, keeps link',
  (() => { const x = SH.xText({ title: 'T', sub: 'y'.repeat(400) }, 'https://paperstreetbtc.com/#share=desk');
    return x.length <= 280 && x.endsWith('https://paperstreetbtc.com/#share=desk'); })());
chk('x text defaults title', SH.xText({}, 'L').indexOf('PaperStreet chart') === 0);
chk('x intent url encodes',
  SH.xIntentUrl('a b&c\nd') === 'https://x.com/intent/post?text=a%20b%26c%0Ad');

console.log((f ? 'FAIL' : 'PASS') + ' share_chart ' + (n - f) + '/' + n);
process.exit(f ? 1 : 0);
