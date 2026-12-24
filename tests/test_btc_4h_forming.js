#!/usr/bin/env node
/* BTC 4h forming candle + 1M 4H size (23 Dec 2026). Pure blocks are
   extracted from the panel and unit-tested; wiring is source-shape
   checked, same pattern as test_btc_chart_fixes.js. */
const fs = require('fs'), path = require('path');
const R = path.join(__dirname, '..');
let n = 0, f = 0;
const chk = (name, ok, info) => { n++; if (!ok) { f++; console.log('FAIL', name, info === undefined ? '' : JSON.stringify(info)); } };
const panel = fs.readFileSync(path.join(R, 'assets/js/btcchart-panel.js'), 'utf8');
const M = require('../assets/js/btcchart-ta.js');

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
const agg4hFromHourly = eval('(' + extractFn(panel, 'function agg4hFromHourly(hourly,limit,nowMs){') + ')');
const finestGran = eval('(' + extractFn(panel, 'function finestGran(r){') + ')');
const defaultGran = eval('(' + extractFn(panel, 'function defaultGran(r){') + ')');

/* Hourly bars from a UTC start; bar i: o=base+i, h=o+5, l=o-5, c=o+2. */
function mkHourly(startMs, count, base) {
  const out = [];
  for (let i = 0; i < count; i++) {
    const o = base + i;
    out.push({ t: startMs + i * 3600000, o: o, h: o + 5, l: o - 5, c: o + 2 });
  }
  return out;
}
const T0 = Date.UTC(2026, 11, 23, 0, 0); /* Wed 23 Dec 2026 00:00 UTC */

/* 00:00 bucket complete (4 bars), 04:00 bucket forming with 1/2/3 bars. */
[1, 2, 3].forEach(function (k) {
  const bars = agg4hFromHourly(mkHourly(T0, 4 + k, 90000), 42, T0 + (4 + k) * 3600000 + 600000);
  chk('forming bucket kept with ' + k + ' hourly bar(s)', bars.length === 2 && bars[1].t === T0 + 14400000, bars.map(b => b.t));
  chk('forming bucket OHLC from its ' + k + ' bar(s)', bars[1].o === 90004 && bars[1].c === 90004 + (k - 1) + 2 &&
    bars[1].h === 90004 + (k - 1) + 5 && bars[1].l === 90004 - 5 && bars[1].end === T0 + 28800000, bars[1]);
});
/* Closed buckets unchanged by the forming rule. */
const closed = agg4hFromHourly(mkHourly(T0, 8, 90000), 42, T0 + 8 * 3600000 + 600000);
chk('two complete buckets, exact OHLC', closed.length === 2 &&
  closed[0].o === 90000 && closed[0].h === 90008 && closed[0].l === 89995 && closed[0].c === 90005 &&
  closed[1].o === 90004 && closed[1].h === 90012 && closed[1].l === 89999 && closed[1].c === 90009, closed);
/* A trailing incomplete bucket that already ENDED (stale feed) is dropped. */
const stale = agg4hFromHourly(mkHourly(T0, 6, 90000), 42, T0 + 9 * 3600000);
chk('ended incomplete bucket dropped (stale feed)', stale.length === 1 && stale[0].t === T0, stale.map(b => b.t));
/* An interior incomplete bucket (gap) is still dropped. */
const gap = agg4hFromHourly(mkHourly(T0, 3, 90000).concat(mkHourly(T0 + 14400000, 4, 90100)), 42, T0 + 9 * 3600000);
chk('interior incomplete bucket dropped', gap.length === 1 && gap[0].t === T0 + 14400000, gap.map(b => b.t));
/* Limit honoured (1W 42, 1M window larger); default stays 42. */
const many = agg4hFromHourly(mkHourly(T0, 4 * 60, 90000), 186, T0 + 4 * 60 * 3600000);
chk('limit 186 keeps 60 buckets', many.length === 60, many.length);
chk('default limit 42', agg4hFromHourly(mkHourly(T0, 4 * 60, 90000), null, T0 + 4 * 60 * 3600000).length === 42);
/* Unsorted hourly input still buckets in time order. */
const shuffled = mkHourly(T0, 6, 90000).reverse();
const sh = agg4hFromHourly(shuffled, 42, T0 + 6 * 3600000 + 600000);
chk('unsorted input: open is first hour, close is last hour', sh.length === 2 && sh[0].o === 90000 && sh[1].o === 90004 && sh[1].c === 90007, sh);

/* 1M 4H size: finest is 4h, explicit Line->Candles default stays daily. */
chk('finestGran 1W/1M = 4h', finestGran('1W') === '4h' && finestGran('1M') === '4h');
chk('finestGran others unchanged', finestGran('3M') === 'daily' && finestGran('1Y') === 'weekly' && finestGran('5Y') === 'daily');
chk('defaultGran 1M stays daily, 1W stays 4h', defaultGran('1M') === 'daily' && defaultGran('1W') === '4h');
chk('panel allowed lists offer 4h on 1M (syncCg + drawRange)',
  (panel.match(/rng==='1M'\?\['weekly','daily','4h'\]/g) || []).length === 2);
chk('TA menu offers 4h on 1M', JSON.stringify(M.allowedSizes('1M')) === JSON.stringify(['weekly', 'daily', '4h']));
chk('TA trendline tf: 1M 4h candles -> 4h', M.tlChartTf({ rng: '1M', RGCT: 'candles', RGGRAN: '4h' }) === '4h');
chk('TA trendline tf: 1M daily/line -> 1d', M.tlChartTf({ rng: '1M', RGCT: 'candles', RGGRAN: 'daily' }) === '1d' &&
  M.tlChartTf({ rng: '1M', RGCT: 'line', RGGRAN: '4h' }) === '1d');

/* Live extension wiring (range 4h + 1D): fresh price only, current bucket only. */
chk('range 4h live extension: fresh + bucket contains now',
  /lb4\.t<=Date\.now\(\)&&Date\.now\(\)<lb4\.end/.test(panel) &&
  /h:Math\.max\(lb4\.h,live\.usd\),l:Math\.min\(lb4\.l,live\.usd\),c:live\.usd/.test(panel) &&
  /RGLIVE=live4;/.test(panel));
chk('1D live extension: fresh + bucket contains now',
  /lb1\.t<=Date\.now\(\)&&Date\.now\(\)<lb1\.t\+per\*900000/.test(panel) &&
  /h:Math\.max\(lb1\.h,live\.usd\),l:Math\.min\(lb1\.l,live\.usd\),c:live\.usd/.test(panel));
chk('4h countdown to next UTC 4h boundary', /gran==='4h'/.test(panel) &&
  /Math\.floor\(Date\.now\(\)\/14400000\)\*14400000\+14400000/.test(panel));
chk('load4h batched hourly fetch, cache keyed by days',
  /function load4h\(days\)/.test(panel) && /CB4H_DAYS/.test(panel) && /mergeDailyCandles\(\[all\.filter/.test(panel));
chk('1M 4h window is 31 days, 1W keeps last 42',
  /cut4=Date\.now\(\)-31\*864e5/.test(panel) && /cand4=cand4\.slice\(-42\)/.test(panel));
chk('warm-up hourly fetch widened to 75 days for 1M 4h TA', /s=now-75\*864e5/.test(panel));


/* Stale-cache refresh (PR #125 must-fix, 23 Dec 2026): the real load4h runs in a
   vm with a fake Coinbase, and drawRange's 4h refresh branch drives it. */
const vm = require('vm');
const load4hSrc = extractFn(panel, 'function load4h(days){');
const rs = panel.indexOf("  if(RGGRAN==='4h'&&(rng==='1W'||rng==='1M')){");
const re = panel.indexOf('    var cand4=CB4H.slice();', rs);
const refreshSrc = rs >= 0 && re > rs ? panel.slice(rs, re) : '';
chk('drawRange 4h refresh branch found', refreshSrc.length > 0);

async function run4h(agedMs, endedBucket) {
  let fetches = 0, draws = 0;
  const realNow = Date.now;
  const ctx = {
    Promise, Error, Array, Math, Date, isFinite,
    $: () => ({ textContent: '' }), dlg: { hidden: false }, rng: '1W', RGCT: 'candles', RGGRAN: '4h',
    CB4H_ERR: false, CB4H_ERR_AT: 0,
    clearCandState() {}, fallback() {},
    mergeDailyCandles: (chunks) => chunks[0].slice().sort((a, b) => a.t - b.t),
    agg4hFromHourly: (hourly) => {
      const out = [];
      for (let i = 0; i + 4 <= hourly.length; i += 4)
        out.push({ t: hourly[i].t, end: hourly[i].t + 14400000, o: hourly[i].o, h: hourly[i].h, l: hourly[i].l, c: hourly[i + 3].c });
      if (!endedBucket && out.length) out[out.length - 1].end = Date.now() + 3600000;
      if (endedBucket) out.forEach(b => { b.end = Math.min(b.end, Date.now() - 1000); });
      return out;
    },
    tf8: (u) => {
      fetches++;
      const end = Math.floor(new URL(u).searchParams.get('end') ? new Date(new URL(u).searchParams.get('end')).getTime() / 1000 : 0);
      const start = Math.floor(new Date(new URL(u).searchParams.get('start')).getTime() / 1000);
      const rows = [];
      for (let t = Math.ceil(start / 3600) * 3600; t < end; t += 3600) rows.push([t, 1, 2, 1, 1.5, 1]);
      return Promise.resolve({ ok: true, json: () => Promise.resolve(rows) });
    },
  };
  vm.createContext(ctx);
  vm.runInContext('var CB4H=null,CB4H_AT=0,CB4H_DAYS=0,CB4H_P=null,CB4H_P_DAYS=0;\n' + load4hSrc +
    '\nfunction draw(){if(++draws>50)return;drawRange();}\nvar draws=0;\nfunction drawRange(){' + refreshSrc + '\n  }\n}\nthis.api={load4h,draw,get draws(){return draws;},get CB4H_AT(){return CB4H_AT;}};', ctx);
  await ctx.api.load4h(8);
  const first = fetches;
  const loadedAt = ctx.api.CB4H_AT;
  Date.now = () => realNow() + agedMs;
  try {
    ctx.api.draw();
    for (let i = 0; i < 200; i++) await Promise.resolve();
    await new Promise(r => setImmediate(r));
    for (let i = 0; i < 200; i++) await Promise.resolve();
  } finally { Date.now = realNow; }
  return { first, refetch: fetches - first, draws: ctx.api.draws, refreshed: ctx.api.CB4H_AT > loadedAt };
}

(async () => {
  const fresh = await run4h(60000, false);
  chk('fresh 4h cache (<5 min): draw does not refetch', fresh.refetch === 0, fresh);
  const aged = await run4h(6 * 60000, false);
  chk('4h cache older than 5 min: load4h refetches', aged.refetch > 0 && aged.refreshed, aged);
  chk('4h cache older than 5 min: no redraw loop', aged.draws <= 3, aged);
  const closed = await run4h(2 * 60000, true);
  chk('last 4h bucket closed and cache older than 90s: load4h refetches', closed.refetch > 0 && closed.refreshed, closed);
  chk('last 4h bucket closed: no redraw loop', closed.draws <= 3, closed);

  console.log('BTC 4H FORMING TESTS', n, 'FAIL', f);
  process.exit(f ? 1 : 0);
})();
