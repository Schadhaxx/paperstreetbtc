window.psC=window.psC||function(d,l){return document.documentElement.getAttribute('data-theme')==='light'?l:d;};
// Comparison chart for the Maple Leaf screener.
// Lines are rebased daily closes (assets/data/cmp-daily.json). The last
// point of a stock uses the merged row from screener.js when that row is
// the same session or a newer one. Older snapshots do not erase a newer
// close. Day-change and YTD bars read those rows directly, so they cannot
// drift from the cards.
// Rendering is native canvas (no chart library): the line view draws
// rebased lines with end labels and a hover crosshair, the bar view draws
// horizontal day/YTD bars. A desk-live.json point (5-min current-week
// close) fills today's point when the card row does not cover today and
// the entry is fresh; see fetchDeskLive. The 5-min re-check calls
// window.ScreenerChartRefreshDeskLive() to re-fetch it; no timer lives
// in this file.
// Signed zero uses the muted text colour (#94a3b8 dark / #475569 light):
// pure black was the original rule, but black is invisible on the dark
// card, so the closest visible neutral is used. See screener.html .flat.
(function () {
  var CmpMath = (function () {
    var LAUNCH_BASE = '2025-12-31';
    var LISTING = '2026-06-12';
    /* Year base (§4): the prior year-end close for the year of asOf
       (the latest session in the daily file). The daily file keeps the
       launch base in its own baseClose, but the YTD view anchors at
       the year base — 31 Dec 2025 in 2026, 31 Dec 2026 in 2027 — so
       the line view is the year's return, not since launch. Derive
       from asOf, never the wall clock: before the first session of a
       new year lands, the data is still the old year. */
    function yearBase(asOf) {
      var y = asOf ? +String(asOf).slice(0, 4) : 2026;
      if (!isFinite(y) || y < 2026) y = 2026;
      return (y - 1) + '-12-31';
    }
    function isNum(v) { return typeof v === 'number' && isFinite(v); }
    function pad(n) { return (n < 10 ? '0' : '') + n; }
    function fmtPct(v) {
      if (!isNum(v)) return '\u2014';
      return (v > 0 ? '+' : '') + v.toFixed(2) + '%';
    }
    function sign(v) {
      if (!isNum(v)) return '';
      if (v > 0) return 'up';
      if (v < 0) return 'down';
      return 'flat';
    }
    function cmpMoney(v) {
      if (!isNum(v)) return '\u2014';
      var s = Math.abs(v).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
      return (v < 0 ? '-$' : '$') + s;
    }
    function shiftMonths(iso, months) {
      var y = +iso.slice(0, 4), m = +iso.slice(5, 7) - 1, day = +iso.slice(8, 10);
      var dt = new Date(Date.UTC(y, m + months, 1));
      var dim = new Date(Date.UTC(dt.getUTCFullYear(), dt.getUTCMonth() + 1, 0)).getUTCDate();
      var d = Math.min(day, dim);
      return dt.getUTCFullYear() + '-' + pad(dt.getUTCMonth() + 1) + '-' + pad(d);
    }
    function lastOnOrBefore(dates, iso) {
      var found = null;
      for (var i = 0; i < dates.length; i++) {
        if (dates[i] <= iso) found = dates[i];
        else break;
      }
      return found;
    }
    function commonTarget(range, asOf) {
      if (range === 'ytd') return yearBase(asOf);
      if (range === 'listing') return LISTING;
      var months = range === '1M' ? -1 : range === '3M' ? -3 : range === '6M' ? -6 : null;
      if (months === null) return yearBase(asOf);
      return shiftMonths(asOf, months);
    }
    // anchorDate is the common start. explicitBase is the 31 Dec close for
    // a YTD name, because that session is not in the daily series. Returns
    // null when the symbol was not listed yet (do not invent a line).
    function cmpRebase(dates, closes, anchorDate, explicitBase) {
      if (!dates || !dates.length || !anchorDate || dates.length !== closes.length) return null;
      var startAt = -1;
      for (var i = 0; i < dates.length; i++) {
        if (dates[i] <= anchorDate) startAt = i;
        else break;
      }
      var outD = [], outP = [], base;
      if (startAt === -1) {
        if (!isNum(explicitBase) || !(explicitBase > 0)) return null;
        base = explicitBase;
        outD.push(anchorDate);
        outP.push(0);
        for (var j = 0; j < dates.length; j++) {
          if (dates[j] <= anchorDate) continue;
          outD.push(dates[j]);
          outP.push((closes[j] / base - 1) * 100);
        }
      } else {
        base = closes[startAt];
        if (!isNum(base) || !(base > 0)) return null;
        for (var k = startAt; k < dates.length; k++) {
          outD.push(dates[k]);
          outP.push((closes[k] / base - 1) * 100);
        }
      }
      if (outD.length < 2) return null;
      if (Math.abs(outP[0]) > 1e-9) return null;
      return { dates: outD, pcts: outP, base: base };
    }
    function rankDesc(rows) {
      return rows.slice().sort(function (a, b) {
        var av = isNum(a.pct) ? a.pct : -Infinity;
        var bv = isNum(b.pct) ? b.pct : -Infinity;
        if (bv !== av) return bv - av;
        return String(a.sym).localeCompare(String(b.sym));
      });
    }
    // Live fixes 1 (28 Nov 2026): the last CLOSE the chart draws. base is
    // the daily file's asOf; lastDates are the last plotted date of each
    // drawn series (the rows add the latest session on top of the file).
    // A point dated today (ET) is a close only once the session is over
    // (afterClose); before that it is the live price, so the close date
    // falls back to that series' previous date and live is set.
    // Returns {date, live}.
    function throughDate(base, series, today, afterClose) {
      var last = base || null, live = false;
      (series || []).forEach(function (ds) {
        if (!ds || !ds.length) return;
        var d = ds[ds.length - 1];
        if (today && d === today && !afterClose) { live = true; d = ds.length > 1 ? ds[ds.length - 2] : null; }
        if (d && (!last || d > last)) last = d;
      });
      return { date: last, live: live };
    }
    return {
      YTD_BASE: LAUNCH_BASE, LAUNCH_BASE: LAUNCH_BASE, LISTING: LISTING, yearBase: yearBase, isNum: isNum, fmtPct: fmtPct, sign: sign,
      cmpMoney: cmpMoney, shiftMonths: shiftMonths, lastOnOrBefore: lastOnOrBefore,
      commonTarget: commonTarget, cmpRebase: cmpRebase, rankDesc: rankDesc,
      throughDate: throughDate
    };
  })();

  var STOCKS = ['TSLA', 'PLTR', 'MSTR', 'IBIT', 'MU', 'META', 'SPCX', 'BRK.B', 'AAPL', 'AMZN', 'MSFT', 'NFLX', 'SPOT', 'XYZ', 'GOOGL', 'NVDA'];
  var BENCH = ['BTC', 'SPY', 'QQQ'];
  var COLOR = {
    TSLA: psC('#22d3ee','#0891b2'), PLTR: psC('#a78bfa','#7c3aed'), MSTR: psC('#fb923c','#ea580c'), IBIT: psC('#38bdf8','#0284c7'),
    MU: psC('#facc15','#ca8a04'), META: psC('#fb7185','#e11d48'), SPCX: psC('#2dd4bf','#0d9488'),
    'BRK.B': psC('#c084fc','#7e22ce'), AAPL: psC('#60a5fa','#2563eb'), AMZN: psC('#fbbf24','#d97706'),
    MSFT: psC('#34d399','#059669'), NFLX: psC('#f87171','#dc2626'), SPOT: psC('#4ade80','#16a34a'),
    XYZ: psC('#e879f9','#a21caf'), GOOGL: psC('#f472b6','#0369a1'), NVDA: psC('#a3e635','#65a30d'),
    BTC: psC('#94a3b8','#475569'), SPY: psC('#64748b','#334155'), QQQ: psC('#cbd5e1','#64748b')
  };
  var CMP_V = '20261128b';
  var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var MN = { Jan: '01', Feb: '02', Mar: '03', Apr: '04', May: '05', Jun: '06', Jul: '07', Aug: '08', Sep: '09', Oct: '10', Nov: '11', Dec: '12' };

  var daily = null;
  var dailyError = false;
  var rows = [];
  var deskLive = null; // {asOfMs, bySym:{sym:{close, monday}}} or null
  var deskLiveAt = 0;
  var deskLiveToken = 0;
  var view = 'lines';
  var range = 'ytd';
  var barMetric = 'day';
  var on = {};
  var benchOn = { BTC: false, SPY: false, QQQ: false };
  var hi = null;
  var native = null; // native line geometry for hover/click/redraw, or null
  STOCKS.forEach(function (s) { on[s] = (s === 'IBIT' || s === 'MSTR'); });
  /* Batch B bug 8: persist the comparison selection in localStorage so a
     fresh Desk tab shows the same selection as the tab it came from.
     First visit keeps the IBIT+MSTR default; a saved selection wins.
     render() syncs the chips from on[], so restoring here is enough. */
  var SEL_KEY = 'ps-desk-sel';
  var BENCH_KEY = 'ps-desk-bench';
  function saveSel() { try { localStorage.setItem(SEL_KEY, JSON.stringify(STOCKS.filter(function (s) { return on[s]; }))); } catch (e) {} }
  function saveBench() { try { localStorage.setItem(BENCH_KEY, JSON.stringify(BENCH.filter(function (s) { return benchOn[s]; }))); } catch (e) {} }
  try {
    var savedSel = JSON.parse(localStorage.getItem(SEL_KEY) || 'null');
    if (Array.isArray(savedSel) && savedSel.length && savedSel.every(function (s) { return STOCKS.indexOf(s) !== -1; })) {
      STOCKS.forEach(function (s) { on[s] = savedSel.indexOf(s) !== -1; });
    }
  } catch (e) {}
  // Benchmark toggles persist too (an empty saved list means all off,
  // which is also the first-visit default, so no length check here).
  try {
    var savedBench = JSON.parse(localStorage.getItem(BENCH_KEY) || 'null');
    if (Array.isArray(savedBench) && savedBench.every(function (s) { return BENCH.indexOf(s) !== -1; })) {
      BENCH.forEach(function (s) { benchOn[s] = savedBench.indexOf(s) !== -1; });
    }
  } catch (e) {}

  function motionOK() {
    return !(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  }
  function rowBy(sym) {
    for (var i = 0; i < rows.length; i++) if (rows[i].symbol === sym) return rows[i];
    return null;
  }
  // No hardcoded fallback date: if the daily file has not loaded, the
  // note says "date unknown" instead of a stale October date. asOf()
  // is only used by lineModel, which runs only when daily exists.
  function asOf() { return (daily && daily.asOf) || null; }
  function asOfLabel() { return (daily && daily.asOfLabel) || 'date unknown'; }
  /* Year labels for the YTD view (§4): the year of the latest session
     in the daily file, never the wall clock. */
  function ytdYear() { var a = asOf(); return a ? +a.slice(0, 4) : null; }
  function ytdLbl() { var y = ytdYear(); return y ? y + ' YTD' : 'YTD'; }
  function ytdBaseLbl() { var y = ytdYear(); return y ? '31 Dec ' + (y - 1) : '31 Dec 2025'; }
  // Live fixes 1 (28 Nov 2026): the caption names the last close actually
  // drawn (it said 25 Nov while the lines ran to 27 Nov). BTC is left out:
  // it trades every day, so its today point is never a session close.
  function etMinutesNow() {
    try {
      var parts = new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).formatToParts(new Date());
      var h = null, m = null;
      parts.forEach(function (p) { if (p.type === 'hour') h = +p.value; if (p.type === 'minute') m = +p.value; });
      return (h === null || m === null) ? null : h * 60 + m;
    } catch (e) { return null; }
  }
  function closesThrough() {
    if (!daily || !asOf()) return asOfLabel();
    var names = selectedStocks().concat(BENCH.filter(function (s) { return benchOn[s] && s !== 'BTC'; }));
    var series = [];
    names.forEach(function (sym) { var ser = seriesFor(sym); if (ser && ser.dates) series.push(ser.dates); });
    var mins = etMinutesNow();
    var r = CmpMath.throughDate(asOf(), series, todayET(), mins !== null && mins >= 960);
    var lab = (!r.date || r.date === asOf()) ? asOfLabel() : (+r.date.slice(8, 10) + ' ' + MONTHS[+r.date.slice(5, 7) - 1] + ' ' + r.date.slice(0, 4));
    return lab + (r.live ? ' (last point is the live price)' : '');
  }
  function todayET() {
    try {
      return new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
    } catch (e) { return null; }
  }
  function parsePretty(label) {
    var p = String(label || '').split(' ');
    if (p.length !== 3 || !MN[p[1]] || !/^\d{4}$/.test(p[2])) return null;
    var day = ('0' + p[0]).slice(-2);
    return p[2] + '-' + MN[p[1]] + '-' + day;
  }
  function rowSession(row) {
    if (!row || row._src === 'snapshot') return null;
    if (row._src === 'live') return todayET();
    if (row._closeDate) return parsePretty(row._closeDate);
    return null;
  }
  // --- desk-live.json overlay (5-min current-week close) ---
  // Same source and freshness rule as the weekly-modal overlay in
  // screener-indicator-chart.js (asOf < ~20 min old, Monday matches the
  // week being drawn), adapted to daily closes: the entry's close is
  // today's point for a stock whose daily series does not reach today.
  // A missing or stale file is a silent fallback, never an error: the
  // shipped daily file is the source of truth and the overlay is a
  // freshness bonus.
  var DESK_LIVE_URL = 'https://raw.githubusercontent.com/Schadhaxx/paperstreetbtc/data/desk-live.json';
  var DESK_LIVE_MAX_AGE_MS = 20 * 60 * 1000; // ~20 min
  var DESK_LIVE_MIN_REFETCH_MS = 4 * 60 * 1000; // throttle repeat fetches
  function deskLiveFresh(asOfMs, nowMs) {
    if (typeof asOfMs !== 'number' || !isFinite(asOfMs)) return false;
    var t = (nowMs === undefined) ? Date.now() : nowMs;
    if (typeof t !== 'number' || !isFinite(t)) return false;
    // Allow up to 60s of clock skew the other way; the entry must not
    // be from the future beyond that, nor older than ~20 min.
    return asOfMs <= t + 60000 && (t - asOfMs) < DESK_LIVE_MAX_AGE_MS;
  }
  function mondayOf(iso) {
    // Monday (UTC) of the week containing an ISO date.
    var d = new Date(iso + 'T12:00:00Z');
    if (isNaN(d.getTime())) return null;
    var back = (d.getUTCDay() + 6) % 7;
    return new Date(d.getTime() - back * 86400000).toISOString().slice(0, 10);
  }
  function deskLivePointFor(sym, today) {
    if (!deskLive || !deskLive.bySym) return null;
    var e = deskLive.bySym[sym];
    if (!e) return null;
    if (!deskLiveFresh(deskLive.asOfMs)) return null;
    if (e.monday !== mondayOf(today)) return null;
    if (typeof e.close !== 'number' || !isFinite(e.close) || !(e.close > 0)) return null;
    return Math.round(e.close * 100) / 100;
  }
  function fetchDeskLive(force) {
    var now = Date.now();
    if (!force && deskLiveAt && now - deskLiveAt < DESK_LIVE_MIN_REFETCH_MS) return;
    var token = ++deskLiveToken;
    fetch(DESK_LIVE_URL + '?t=' + now, { cache: 'no-store' })
      .then(function (res) { if (!res.ok) throw new Error('no desk-live file'); return res.json(); })
      .then(function (data) {
        if (token !== deskLiveToken) return; // stale response: ignore
        var asOfMs = (data && typeof data.asOf === 'string') ? Date.parse(data.asOf) : NaN;
        var bySym = {};
        if (deskLiveFresh(asOfMs) && data && data.symbols && typeof data.symbols === 'object') {
          var syms = data.symbols, k, en;
          for (k in syms) {
            en = syms[k];
            if (!en || en.status !== 'ok') continue;
            if (typeof en.close !== 'number' || !isFinite(en.close)) continue;
            if (typeof en.monday !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(en.monday)) continue;
            bySym[k] = { close: en.close, monday: en.monday };
          }
        }
        deskLive = { asOfMs: asOfMs, bySym: bySym };
        deskLiveAt = Date.now();
        render();
      })
      .catch(function () {
        if (token !== deskLiveToken) return;
        // Silent fallback: no desk-live file (or a bad one) just means
        // the shipped daily file stands. No error is shown.
        deskLive = null;
        deskLiveAt = Date.now();
      });
  }
  // --- Cloudflare Worker live point (CF-3, Nov 2026) ---
  // The comparison chart's live point takes the Worker's last price
  // first (near-1-min Finnhub quote), then desk-live.json. The Worker
  // covers the 16 Desk stocks; a symbol it omits (or a stale quote)
  // falls back silently to desk-live.json, then to the shipped daily
  // file. The Worker never supplies OHLC — it only patches the
  // close (today's point), exactly like the desk-live point below.
  // Freshness mirrors the desk-live rule (payload asOf < ~20 min)
  // plus the screener's 30-min quote rule: on a weekend the Worker
  // still refreshes (fresh asOf) but Finnhub returns Friday's close,
  // whose t is days old — that must never become a point.
  var WORKER_URL = 'https://paperstreet-quotes.schadha08.workers.dev/';
  var WORKER_MAX_AGE_MS = 20 * 60 * 1000; // same ~20 min as desk-live
  var WORKER_QUOTE_MAX_AGE_MS = 30 * 60 * 1000; // same 30 min as screener.js
  var workerLive = null; // {asOfMs, bySym:{sym:{close, t}}} or null
  var workerLiveAt = 0;
  function workerPointFor(sym) {
    if (!workerLive || !workerLive.bySym) return null;
    var e = workerLive.bySym[sym];
    if (!e) return null;
    if (typeof workerLive.asOfMs !== 'number' || !isFinite(workerLive.asOfMs)) return null;
    var now = Date.now();
    if (workerLive.asOfMs > now + 60000 || (now - workerLive.asOfMs) >= WORKER_MAX_AGE_MS) return null;
    if (typeof e.t !== 'number' || !(e.t > 0)) return null;
    if ((now - e.t * 1000) >= WORKER_QUOTE_MAX_AGE_MS) return null;
    if (typeof e.close !== 'number' || !isFinite(e.close) || !(e.close > 0)) return null;
    return Math.round(e.close * 100) / 100;
  }
  function fetchWorkerDirect() {
    var c = (typeof AbortController !== 'undefined') ? new AbortController() : null;
    var t = c ? setTimeout(function () { c.abort(); }, 8000) : 0;
    return fetch(WORKER_URL, { cache: 'no-store', signal: c ? c.signal : undefined })
      .then(function (res) { if (t) clearTimeout(t); if (!res.ok) throw new Error('no worker'); return res.json(); })
      .catch(function (e) { if (t) clearTimeout(t); throw e; });
  }
  function fetchWorkerLive() {
    // One shared Worker fetch (SHOULD #7): screener.js owns the shared
    // promise (window.__psWorkerFetch, 55s memo) — on the Desk page
    // this call reuses the fetch screener.js / btcchart.js already
    // made instead of a third network fetch. Without screener.js
    // (or if it failed to load) fall back to a direct fetch.
    var p = (typeof window !== 'undefined' && window.__psWorkerFetch) ? window.__psWorkerFetch() : fetchWorkerDirect();
    p
      .then(function (data) {
        var asOfMs = (data && typeof data.asOf === 'string') ? Date.parse(data.asOf) : NaN;
        var bySym = {};
        if (data && data.stocks && typeof data.stocks === 'object') {
          var syms = data.stocks, k, q;
          for (k in syms) {
            q = syms[k];
            if (!q || typeof q.c !== 'number' || !isFinite(q.c) || !(q.c > 0)) continue;
            bySym[k] = { close: q.c, t: (typeof q.t === 'number' ? q.t : 0) };
          }
        }
        // BTC is not in the Worker's stocks map — it arrives as a
        // separate `btc` object (Coinbase spot). Capture it the same
        // way so the BTC benchmark line gets a today point too; its
        // `time` is the quote time for the freshness check.
        if (data && data.btc && typeof data.btc.usd === 'number' && isFinite(data.btc.usd) && data.btc.usd > 0) {
          var btcT = (typeof data.btc.time === 'string') ? Date.parse(data.btc.time) / 1000 : 0;
          bySym['BTC'] = { close: data.btc.usd, t: btcT };
        }
        workerLive = { asOfMs: asOfMs, bySym: bySym };
        workerLiveAt = Date.now();
        render();
      })
      .catch(function () {
        // Silent fallback: no Worker (or a bad one) just means the
        // desk-live point below stands. Re-render so the fallback is
        // visible instead of a stale Worker point.
        workerLive = null;
        workerLiveAt = Date.now();
        render();
      });
  }
  // Update hook for the 5-min re-check (polling while a chart is open +
  // refresh on tab return, wired by the caller): re-fetches desk-live.json
  // and re-renders. No timer lives in this file.
  window.ScreenerChartRefreshDeskLive = function () { fetchDeskLive(true); fetchWorkerLive(); };
  // Desk fix 2 (17 Dec 2026, Portfolio review): BTC trades every day
  // on UTC days, so its own file / the Worker spot could run a day past
  // the other drawn series (tooltip "17 Dec" at the live price while
  // the caption said "Closes through 16 Dec"). The BTC benchmark stops
  // at the last date the other drawn series reach (asOf when it is the
  // only line) and uses the chart's own stored daily closes; it gets a
  // today point only when another drawn line has one (live session).
  function btcCapDate() {
    var names = selectedStocks().concat(BENCH.filter(function (b) { return benchOn[b] && b !== 'BTC'; }));
    var last = null;
    names.forEach(function (n) {
      var ser = seriesFor(n);
      if (ser && ser.dates && ser.dates.length) {
        var d = ser.dates[ser.dates.length - 1];
        if (!last || d > last) last = d;
      }
    });
    return last || asOf();
  }
  function seriesFor(sym) {
    var s = daily && daily.symbols && daily.symbols[sym];
    if (!s || !s.dates || !s.closes) return null;
    var dates = s.dates.slice();
    var closes = s.closes.slice();
    var btcCap = (sym === 'BTC') ? btcCapDate() : null;
    if (btcCap) {
      while (dates.length > 1 && dates[dates.length - 1] > btcCap) { dates.pop(); closes.pop(); }
    }
    var row = rowBy(sym);
    if (row && CmpMath.isNum(row.price) && s.kind === 'stock') {
      var session = rowSession(row);
      var last = dates[dates.length - 1];
      if (session && session > last) {
        dates.push(session);
        closes.push(Math.round(row.price * 100) / 100);
      } else if (session && session === last) {
        closes[closes.length - 1] = Math.round(row.price * 100) / 100;
      }
    }
    // 5-min desk-live point: only when the row above did not already put
    // a point on today, the entry is fresh, and its Monday is the Monday
    // of the week containing today. Otherwise the shipped daily file
    // stands (desk-live.json does not exist yet on some loads; a missing
    // or stale file is a silent fallback, never an error).
    // CF-3: the Worker's last price is tried first (near-1-min, fresh
    // quote only); desk-live.json is the fallback when the Worker
    // fails, omits the symbol, or its quote is stale.
    var lastD = dates[dates.length - 1];
    var today = todayET();
    // Benchmarks get a today point too (QQQ via the Worker/desk-live,
    // BTC via the Worker's btc price, SPY via the prices.json bridge
    // from screener.js) — previously only stocks did, so the benchmark
    // lines stopped at yesterday's close while the note claimed closes
    // through today. BTC's daily file runs on UTC days, so without this
    // its line ended a day early.
    if (today && lastD < today && (!btcCap || btcCap === today)) {
      var wp = workerPointFor(sym);
      var dl = (wp !== null) ? wp : deskLivePointFor(sym, today);
      if (dl === null && sym === 'SPY' && window.__psSpy && CmpMath.isNum(window.__psSpy.c)) {
        var spyT = window.__psSpy.t;
        if (typeof spyT === 'number' && spyT > 0 && (Date.now() - spyT * 1000) < 30 * 60 * 1000) dl = Math.round(window.__psSpy.c * 100) / 100;
      }
      if (dl !== null) {
        dates.push(today);
        closes.push(dl);
      }
    }
    return { dates: dates, closes: closes, baseClose: s.baseClose, basis: s.basis, kind: s.kind };
  }
  function selectedStocks() {
    return STOCKS.filter(function (s) { return on[s]; });
  }
  function lineModel() {
    var target = CmpMath.commonTarget(range, asOf());
    var names = selectedStocks().concat(BENCH.filter(function (s) { return benchOn[s]; }));
    var models = [], excluded = [];
    names.forEach(function (sym) {
      var ser = seriesFor(sym);
      if (!ser) { excluded.push(sym); return; }
      var anchor = target, explicit = null;
      if (range === 'ytd') {
        /* SPCX (basis 'listing') is off the YTD view only while the
           year base predates its listing (2026: base 31 Dec 2025 <
           12 Jun 2026). From the first 2027 session the base is
           31 Dec 2026, after its listing, so it joins the view.
           Only listing-basis symbols are excluded this way: any
           other symbol whose series starts after the base is
           rebased on its explicit baseClose by cmpRebase instead
           (startAt -1 branch) — the old blanket exclusion blanked
           the whole YTD view. */
        if (ser.basis === 'listing' && ser.dates[0] > target) { excluded.push(sym); return; }
        explicit = ser.baseClose;
      } else {
        var hit = CmpMath.lastOnOrBefore(ser.dates, target);
        if (!hit) { excluded.push(sym); return; }
        anchor = hit;
      }
      var rb = CmpMath.cmpRebase(ser.dates, ser.closes, anchor, explicit);
      if (!rb) { excluded.push(sym); return; }
      models.push({
        sym: sym, kind: ser.kind, dates: rb.dates, pcts: rb.pcts,
        pct: rb.pcts[rb.pcts.length - 1]
      });
    });
    return { models: models, excluded: excluded, target: target };
  }
  function dayPct(sym) {
    var r = rowBy(sym);
    return r && CmpMath.isNum(r.dayChangePct) ? r.dayChangePct : null;
  }
  function ytdPct(sym) {
    var r = rowBy(sym);
    if (!r || !CmpMath.isNum(r.ytdPct)) return null;
    if (isListingBasis(sym)) return null;
    return r.ytdPct;
  }
  /* A row is listing-basis while its first close postdates the year
     base (SPCX: listed 12 Jun 2026). The shipped pack has no ytdBasis
     field, so derive it from the cmp-daily series basis when the pack
     row lacks it; once the pack rolls (2027) the pack field is
     authoritative and the fallback never fires. */
  function isListingBasis(sym) {
    var r = rowBy(sym);
    if (r && r.ytdBasis) return r.ytdBasis === 'listing';
    var ser = seriesFor(sym);
    return !!(ser && ser.basis === 'listing');
  }
  function listingPct(sym) {
    var r = rowBy(sym);
    if (r && isListingBasis(sym) && CmpMath.isNum(r.ytdPct)) return r.ytdPct;
    var ser = seriesFor(sym);
    if (!ser || ser.basis !== 'listing') return null;
    var rb = CmpMath.cmpRebase(ser.dates, ser.closes, ser.dates[0], null);
    return rb ? rb.pcts[rb.pcts.length - 1] : null;
  }
  function priceOf(sym) {
    var r = rowBy(sym);
    if (r && CmpMath.isNum(r.price)) return r.price;
    var s = daily && daily.symbols && daily.symbols[sym];
    if (s && s.closes && s.closes.length) return s.closes[s.closes.length - 1];
    return null;
  }

  function destroyChart() {
    native = null;
    var canvas = document.getElementById('screener-chart');
    if (canvas) {
      var g = canvas.getContext('2d');
      if (g) g.clearRect(0, 0, canvas.width, canvas.height);
    }
  }
  function hexAlpha(hex, a) {
    var n = parseInt(hex.slice(1), 16);
    return 'rgba(' + ((n >> 16) & 255) + ',' + ((n >> 8) & 255) + ',' + (n & 255) + ',' + a + ')';
  }
  function fade(hex, dim) {
    return dim ? hexAlpha(hex, 0.28) : hex;
  }

  // --- native canvas line view ---
  // Chart.js linear-scale tick generation, replicated the way the Stage 2
  // BTC native line does it: step = niceNum(span/(maxTicks-1)), widened
  // once if the tick count would exceed the limit.
  function cmpNiceNum(x) {
    if (!(x > 0)) return 1;
    var r = Math.round(x);
    if (Math.abs(x - r) < x / 1e3) x = r;
    var p = Math.pow(10, Math.floor(Math.log10(x)));
    var s = x / p;
    return (s <= 1 ? 1 : s <= 2 ? 2 : s <= 5 ? 5 : 10) * p;
  }
  function cmpNiceTicks(min, max, maxTicks) {
    if (!(max > min)) { max = min + 1; }
    var mt = Math.max(2, maxTicks || 6);
    var span = max - min, step = cmpNiceNum(span / (mt - 1));
    var k = Math.ceil(max / step) - Math.floor(min / step);
    if (k > mt - 1) step = cmpNiceNum(k * step / (mt - 1));
    var t0 = Math.floor(min / step) * step, t1 = Math.ceil(max / step) * step, out = [];
    for (var v = t0; v <= t1 + step * 0.01; v += step) out.push(Math.round(v * 1000) / 1000);
    return out;
  }
  function nativeSpline(ctx, xs, ys, tension, b) {
    // Chart.js splineCurve (Catmull-Rom), as in the Stage 2 BTC native
    // line: control points clamped to the plot bounds.
    var n = xs.length;
    if (n < 1) return;
    ctx.moveTo(xs[0], ys[0]);
    if (n === 1) return;
    if (!tension || n === 2) { for (var i = 1; i < n; i++) ctx.lineTo(xs[i], ys[i]); return; }
    function spline(pX, pY, cX, cY, nX, nY, t) {
      var d01 = Math.sqrt(Math.pow(cX - pX, 2) + Math.pow(cY - pY, 2));
      var d12 = Math.sqrt(Math.pow(nX - cX, 2) + Math.pow(nY - cY, 2));
      var s01 = d01 / (d01 + d12), s12 = d12 / (d01 + d12);
      if (isNaN(s01)) s01 = 0;
      if (isNaN(s12)) s12 = 0;
      var fa = t * s01, fb = t * s12;
      return { prev: { x: cX - fa * (nX - pX), y: cY - fa * (nY - pY) },
               next: { x: cX + fb * (nX - pX), y: cY + fb * (nY - pY) } };
    }
    function clamp(v, lo, hi) { return Math.max(Math.min(v, hi), lo); }
    var cp1x = [], cp1y = [], cp2x = [], cp2y = [], j;
    for (j = 0; j < n; j++) {
      var p = Math.max(0, j - 1), q = Math.min(n - 1, j + 1);
      var c = spline(xs[p], ys[p], xs[j], ys[j], xs[q], ys[q], tension);
      cp1x[j] = c.prev.x; cp1y[j] = c.prev.y; cp2x[j] = c.next.x; cp2y[j] = c.next.y;
    }
    if (b) {
      for (j = 0; j < n; j++) {
        cp1x[j] = clamp(cp1x[j], b.l, b.r); cp1y[j] = clamp(cp1y[j], b.t, b.b);
        cp2x[j] = clamp(cp2x[j], b.l, b.r); cp2y[j] = clamp(cp2y[j], b.t, b.b);
      }
    }
    for (var i = 0; i < n - 1; i++) {
      ctx.bezierCurveTo(cp2x[i], cp2y[i], cp1x[i + 1], cp1y[i + 1], xs[i + 1], ys[i + 1]);
    }
  }
  function setupCanvas(canvas, wrap) {
    // Size the backing store to the wrap (CSS pixels x devicePixelRatio,
    // capped at 2) and return a context already scaled to CSS pixels.
    var w = (wrap && wrap.clientWidth) || canvas.clientWidth || 0;
    var h = (wrap && wrap.clientHeight) || canvas.clientHeight || 0;
    if (w < 10 || h < 10) return null;
    var dpr = Math.min(window.devicePixelRatio || 1, 2);
    var bw = Math.round(w * dpr), bh = Math.round(h * dpr);
    if (canvas.width !== bw || canvas.height !== bh) { canvas.width = bw; canvas.height = bh; }
    canvas.style.width = '100%';
    canvas.style.height = '100%';
    var ctx = canvas.getContext('2d');
    if (!ctx) return null;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx: ctx, w: w, h: h };
  }
  // 1-D label stacker: wants[] are ideal centre Ys; returns Ys (same
  // order) at least `gap` apart, clamped to [lo, hi], with each
  // cluster of colliding labels centred on its members' ideal Ys so
  // every label stays as close to its own line as the stack allows.
  function stackTagYs(wants, lo, hi, gap) {
    var idx = wants.map(function (w, i) { return i; }).sort(function (a, b) { return wants[a] - wants[b]; });
    var blocks = [];
    idx.forEach(function (i) {
      var b = { ids: [i], sum: wants[i], start: wants[i] };
      blocks.push(b);
      while (blocks.length > 1) {
        var cur = blocks[blocks.length - 1], prev = blocks[blocks.length - 2];
        clampBlock(prev); clampBlock(cur);
        if (prev.start + prev.ids.length * gap <= cur.start) break;
        prev.ids = prev.ids.concat(cur.ids);
        prev.sum = 0;
        prev.ids.forEach(function (id, k) { prev.sum += wants[id] - k * gap; });
        prev.start = prev.sum / prev.ids.length;
        blocks.pop();
      }
      clampBlock(blocks[blocks.length - 1]);
    });
    function clampBlock(b) {
      var span = (b.ids.length - 1) * gap;
      b.start = Math.max(lo, Math.min(hi - span, b.start));
      if (b.start < lo) b.start = lo;
    }
    var out = [];
    blocks.forEach(function (b) { b.ids.forEach(function (id, k) { out[id] = b.start + k * gap; }); });
    return out;
  }
  function paintNativeLines() {
    if (!native || native.kind !== 'lines') return;
    var canvas = document.getElementById('screener-chart');
    var wrap = document.getElementById('cmp-canvas-wrap');
    if (!canvas) return;
    var s = setupCanvas(canvas, wrap);
    if (!s) return;
    var ctx = s.ctx, W = s.w, H = s.h;
    ctx.clearRect(0, 0, W, H);
    var labels = native.labels, rows = native.tipRows, ordered = native.ordered;
    var n = labels.length;
    var vmin = Infinity, vmax = -Infinity;
    rows.forEach(function (r) {
      r.vals.forEach(function (v) { if (CmpMath.isNum(v)) { if (v < vmin) vmin = v; if (v > vmax) vmax = v; } });
    });
    if (!isFinite(vmin)) return;
    if (vmax - vmin < 1e-9) { vmax = vmin + 1; vmin = vmin - 1; }
    var ticks = cmpNiceTicks(vmin, vmax, 6);
    var tMin = ticks[0], tMax = ticks[ticks.length - 1];
    var phone = W < 520;
    // Plot area: left from the widest y-tick label, right 96 (8 on phone)
    // for the end labels, top 8, bottom room for the month ticks.
    ctx.font = '11px -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif';
    var yW = 0;
    ticks.forEach(function (t) { yW = Math.max(yW, ctx.measureText(CmpMath.fmtPct(t)).width); });
    var padL = Math.ceil(yW) + 8, padR = phone ? 8 : 96, padT = 8, padB = 18;
    var x0 = padL, x1 = W - padR, y0 = padT, y1 = H - padB;
    function X(i) { return n <= 1 ? (x0 + x1) / 2 : x0 + (x1 - x0) * i / (n - 1); }
    function Y(v) { return y1 - (y1 - y0) * (v - tMin) / (tMax - tMin); }
    var sets = rows.map(function (r, ri) {
      var m = ordered[ri];
      var dim = native.hi && r.sym !== native.hi;
      var col = COLOR[r.sym] || psC('#94a3b8', '#475569');
      var pts = r.vals.map(function (v, i) { return CmpMath.isNum(v) ? { x: X(i), y: Y(v), v: v } : null; });
      return { sym: r.sym, kind: r.kind, col: col, dim: dim, end: m.pct, pts: pts };
    });
    native.sets = sets;
    native.geom = { x0: x0, x1: x1, y0: y0, y1: y1, n: n };
    // Y gridlines (dashed) + tick labels; the 0 line is stronger.
    ctx.textBaseline = 'middle';
    ctx.textAlign = 'right';
    ticks.forEach(function (t) {
      var py = Y(t);
      if (py < y0 - 1 || py > y1 + 1) return;
      ctx.save();
      ctx.setLineDash([2, 4]);
      ctx.lineWidth = 1;
      ctx.strokeStyle = t === 0 ? psC('rgba(238,242,251,.42)', 'rgba(15,23,42,.35)') : psC('rgba(148,163,184,.16)', 'rgba(15,23,42,.10)');
      ctx.beginPath();
      ctx.moveTo(x0, py);
      ctx.lineTo(x1, py);
      ctx.stroke();
      ctx.restore();
      ctx.fillStyle = '#94a3b8';
      ctx.fillText(CmpMath.fmtPct(t), x0 - 6, py);
    });
    // X month ticks (autoSkip: every ceil(n/limit)-th label from index 0).
    var maxTicks = phone ? 4 : 7;
    var step = Math.max(1, Math.ceil(n / maxTicks));
    ctx.textAlign = 'center';
    ctx.fillStyle = '#94a3b8';
    var lastMonth = null;
    for (var i = 0; i < n; i += step) {
      var lab = labels[i];
      if (!lab || lab.length < 7) continue;
      var mo = MONTHS[+lab.slice(5, 7) - 1];
      if (mo === lastMonth) continue; // same month twice on short ranges
      lastMonth = mo;
      ctx.fillText(mo, X(i), y1 + 10);
    }
    // Highlight fill under the highlighted line, down to the 0 line.
    var hiSet = null;
    sets.forEach(function (st) { if (st.sym === native.hi) hiSet = st; });
    if (hiSet) {
      var hx = [], hy = [];
      hiSet.pts.forEach(function (p) { if (p) { hx.push(p.x); hy.push(p.y); } });
      if (hx.length > 1) {
        var yZero = Math.max(y0, Math.min(y1, Y(0)));
        ctx.save();
        ctx.beginPath();
        nativeSpline(ctx, hx, hy, 0.3, { l: x0, r: x1, t: y0, b: y1 });
        ctx.lineTo(hx[hx.length - 1], yZero);
        ctx.lineTo(hx[0], yZero);
        ctx.closePath();
        var g = ctx.createLinearGradient(0, y0, 0, y1);
        g.addColorStop(0, hexAlpha(hiSet.col, 0.38));
        g.addColorStop(1, hexAlpha(hiSet.col, 0));
        ctx.fillStyle = g;
        ctx.fill();
        ctx.restore();
      }
    }
    // Lines (spanGaps: connect across missing dates).
    // Desk fix 2a (17 Dec 2026): benchmarks draw LAST, over the stock
    // lines, and fade less when another line is highlighted — the
    // dashed BTC line tracks IBIT almost exactly and was painted under
    // the highlighted IBIT line at 28% alpha, so toggling BTC on looked
    // like it drew nothing.
    var drawOrder = sets.filter(function (st) { return st.kind !== 'benchmark'; })
      .concat(sets.filter(function (st) { return st.kind === 'benchmark'; }));
    drawOrder.forEach(function (st) {
      var xs = [], ys = [];
      st.pts.forEach(function (p) { if (p) { xs.push(p.x); ys.push(p.y); } });
      if (xs.length < 2) return;
      ctx.save();
      ctx.beginPath();
      nativeSpline(ctx, xs, ys, 0.3, { l: x0, r: x1, t: y0, b: y1 });
      ctx.strokeStyle = st.kind === 'benchmark' ? (st.dim ? hexAlpha(st.col, 0.75) : st.col) : fade(st.col, st.dim);
      ctx.lineWidth = st.sym === native.hi ? 3 : (st.kind === 'benchmark' ? 2 : 2);
      ctx.setLineDash(st.kind === 'benchmark' ? [5, 4] : []);
      ctx.lineJoin = 'round';
      ctx.lineCap = 'round';
      ctx.stroke();
      ctx.restore();
    });
    // End labels (same placement/collision rules as the old plugin:
    // highlight first, then stocks, then benchmarks; a label that would
    // collide with a placed label or cross another line is skipped).
    ctx.font = '700 11px -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif';
    ctx.textBaseline = 'middle';
    ctx.textAlign = 'left';
    var placed = [];
    var cands = [];
    sets.forEach(function (st) {
      var last = null;
      for (var i = st.pts.length - 1; i >= 0; i--) { if (st.pts[i]) { last = st.pts[i]; break; } }
      if (!last) return;
      var label = st.sym + ' ' + CmpMath.fmtPct(st.end);
      var dim = st.dim && st.kind !== 'benchmark';
      if (dim && phone) return;
      var tw = ctx.measureText(label).width;
      var x = last.x + 6;
      if (x + tw > W - 4) x = Math.max(x0, last.x - tw - 6);
      var y = Math.max(y0 + 6, Math.min(y1 - 6, last.y));
      cands.push({ st: st, last: last, label: label, dim: dim, x: x, y: y, w: tw,
        pri: st.sym === native.hi ? 0 : (st.kind === 'benchmark' ? 2 : 1) });
    });
    cands.sort(function (a, b) { return a.pri - b.pri; });
    function crossesLine(cd) {
      for (var k = 0; k < sets.length; k++) {
        var pts = sets[k].pts;
        for (var j = 0; j < pts.length; j++) {
          var pt = pts[j];
          if (!pt || pt === cd.last) continue;
          if (pt.x >= cd.x - 2 && pt.x <= cd.x + cd.w + 2 && Math.abs(pt.y - cd.y) < 7) return true;
        }
      }
      return false;
    }
    // Desk fix 2a / A (17 Dec 2026): end labels STACK (13px minimum
    // pitch, clamped inside the plot, each as close to its line's end
    // as the stack allows) instead of dropping a label that collides —
    // the BTC label sat 0.4pp from IBIT's and was silently skipped.
    // On phones (labels drawn over the plot) a non-highlight label
    // that would cross another line is still skipped.
    var stackY = stackTagYs(cands.map(function (cd) { return cd.y; }), y0 + 6, y1 - 6, 13);
    cands.forEach(function (cd, ci) { cd.y = stackY[ci]; });
    cands.forEach(function (cd) {
      if (phone && cd.pri > 0 && crossesLine(cd)) return;
      placed.push(cd);
      ctx.fillStyle = fade(cd.st.col, cd.dim);
      ctx.fillText(cd.label, cd.x, cd.y);
    });
    // Hover crosshair + dots at the hovered index (only after a hover;
    // the first paint shows the tip text but no crosshair, as before).
    if (native.tipIndex !== null && native.tipIndex !== undefined && native.tipIndex >= 0 && native.tipIndex < n) {
      var hx2 = X(native.tipIndex);
      ctx.save();
      ctx.strokeStyle = psC('rgba(148,163,184,.55)', 'rgba(15,23,42,.35)');
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      ctx.moveTo(hx2, y0);
      ctx.lineTo(hx2, y1);
      ctx.stroke();
      ctx.restore();
      sets.forEach(function (st) {
        var p = st.pts[native.tipIndex];
        if (!p) return;
        ctx.save();
        ctx.beginPath();
        ctx.arc(p.x, p.y, 3.5, 0, Math.PI * 2);
        ctx.fillStyle = fade(st.col, st.dim);
        ctx.fill();
        ctx.restore();
      });
    }
  }

  function showTip(labels, idx) {
    var tip = document.getElementById('cmp-tip');
    if (!tip) return;
    if (view !== 'lines' || !native || native.kind !== 'lines' || idx === null || idx === undefined) { tip.hidden = true; return; }
    var items = [];
    native.tipRows.forEach(function (r) {
      var v = r.vals[idx];
      if (!CmpMath.isNum(v)) return;
      items.push({ sym: r.sym, pct: v, kind: r.kind });
    });
    if (!items.length) { tip.hidden = true; return; }
    items = CmpMath.rankDesc(items);
    var date = labels[idx] || '';
    var pretty = date.length >= 10 ? (+date.slice(8, 10) + ' ' + MONTHS[+date.slice(5, 7) - 1] + ' ' + date.slice(0, 4)) : date;
    var html = '<div class="cmp-tip-row"><b>' + pretty + '</b><span></span></div>';
    items.forEach(function (it) {
      html += '<div class="cmp-tip-row"><span><i class="cmp-dot" style="background:' + (COLOR[it.sym] || psC('#94a3b8','#475569')) + '"></i> ' + it.sym + '</span><b class="' + CmpMath.sign(it.pct) + '">' + CmpMath.fmtPct(it.pct) + '</b></div>';
    });
    tip.innerHTML = html;
    tip.hidden = false;
  }

  function renderLines(model) {
    var canvas = document.getElementById('screener-chart');
    var wrap = document.getElementById('cmp-canvas-wrap');
    if (!canvas) return;
    if (wrap) wrap.hidden = false;
    if (!model.models.length) {
      destroyChart();
      showTip([], null);
      return;
    }
    var seen = {}, labels = [];
    model.models.forEach(function (m) {
      m.dates.forEach(function (d) { if (!seen[d]) { seen[d] = 1; labels.push(d); } });
    });
    labels.sort();
    var ordered = model.models.slice().sort(function (a, b) {
      if (a.sym === hi) return 1;
      if (b.sym === hi) return -1;
      return 0;
    });
    var tipRows = ordered.map(function (m) {
      var map = {};
      m.dates.forEach(function (d, i) { map[d] = m.pcts[i]; });
      return { sym: m.sym, kind: m.kind, vals: labels.map(function (d) { return map[d] === undefined ? null : map[d]; }) };
    });
    native = { kind: 'lines', labels: labels, tipRows: tipRows, ordered: ordered, hi: hi, tipIndex: null };
    paintNativeLines();
    showTip(labels, labels.length - 1);
  }

  function paintNativeBars() {
    if (!native || native.kind !== 'bars') return;
    var canvas = document.getElementById('screener-chart');
    var wrap = document.getElementById('cmp-canvas-wrap');
    if (!canvas) return;
    var s = setupCanvas(canvas, wrap);
    if (!s) return;
    var ctx = s.ctx, W = s.w, H = s.h;
    ctx.clearRect(0, 0, W, H);
    var rows = native.rows;
    if (!rows.length) return;
    var vals = rows.map(function (r) { return r.pct; });
    var vmin = Math.min.apply(null, [0].concat(vals));
    var vmax = Math.max.apply(null, [0].concat(vals));
    if (vmax - vmin < 1e-9) { vmax = vmin + 1; }
    var ticks = cmpNiceTicks(vmin, vmax, 11);
    var tMin = ticks[0], tMax = ticks[ticks.length - 1];
    // Left pad from the widest symbol label (bold, as the old y ticks).
    ctx.font = '700 12px -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif';
    var yW = 0;
    rows.forEach(function (r) { yW = Math.max(yW, ctx.measureText(r.sym).width); });
    var padL = Math.ceil(yW) + 10, padR = 8, padT = 8, padB = 18;
    var x0 = padL, x1 = W - padR, y0 = padT, y1 = H - padB;
    function X(v) { return x0 + (x1 - x0) * (v - tMin) / (tMax - tMin); }
    var zeroX = X(0);
    var slotH = (y1 - y0) / rows.length;
    var barH = 16;
    var slots = rows.map(function (r, i) {
      var cy = y0 + slotH * (i + 0.5);
      var bx0 = Math.min(zeroX, X(r.pct)), bx1 = Math.max(zeroX, X(r.pct));
      return { sym: r.sym, yTop: cy - slotH / 2, yBottom: cy + slotH / 2, cy: cy, bx0: bx0, bx1: bx1 };
    });
    native.geom = { x0: x0, x1: x1, y0: y0, y1: y1, n: rows.length, slots: slots };
    // X tick labels along the bottom (no gridlines, as before).
    ctx.font = '11px -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif';
    ctx.textBaseline = 'middle';
    ctx.textAlign = 'center';
    ctx.fillStyle = '#94a3b8';
    ticks.forEach(function (t) { ctx.fillText(CmpMath.fmtPct(t), X(t), y1 + 10); });
    // Zero baseline (the old view drew no gridlines; a bare 1px zero line
    // keeps negative bars anchored without changing the look).
    ctx.save();
    ctx.strokeStyle = psC('rgba(238,242,251,.35)', 'rgba(15,23,42,.30)');
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(zeroX, y0);
    ctx.lineTo(zeroX, y1);
    ctx.stroke();
    ctx.restore();
    // Bars: green up, red down, muted grey at exactly zero (pure black
    // was the original rule, but black is invisible on this dark card;
    // the muted colour is the closest visible neutral, theme-aware via psC).
    slots.forEach(function (sl, i) {
      var r = rows[i];
      var base = r.pct > 0 ? '#22c55e' : (r.pct < 0 ? '#ef4444' : psC('#94a3b8', '#475569'));
      var col = (native.hi && r.sym !== native.hi) ? hexAlpha(base, 0.35) : base;
      var bx0 = sl.bx0, bx1 = sl.bx1;
      if (bx1 - bx0 < 1) bx1 = bx0 + 1; // a zero bar still shows a sliver
      var by = sl.cy - barH / 2;
      ctx.save();
      ctx.fillStyle = col;
      if (typeof ctx.roundRect === 'function') {
        ctx.beginPath();
        ctx.roundRect(bx0, by, bx1 - bx0, barH, 8);
        ctx.fill();
      } else {
        ctx.fillRect(bx0, by, bx1 - bx0, barH);
      }
      if (native.hoverBar === i) {
        ctx.strokeStyle = psC('rgba(238,242,251,.8)', 'rgba(15,23,42,.6)');
        ctx.lineWidth = 1.5;
        ctx.stroke();
      }
      ctx.restore();
      // Symbol label, bold. Theme-aware: the old hard-coded near-white
      // is unreadable where this section goes light.
      ctx.font = '700 12px -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif';
      ctx.textAlign = 'right';
      ctx.textBaseline = 'middle';
      ctx.fillStyle = psC('#eef2fb', '#0f172a');
      ctx.fillText(r.sym, x0 - 6, sl.cy);
    });
    // Hovered bar's value, just past the bar end (inside the bar when
    // it would run off the canvas edge).
    if (native.hoverBar !== null && native.hoverBar !== undefined && rows[native.hoverBar]) {
      var hr = rows[native.hoverBar], hsl = slots[native.hoverBar];
      var text = (native.metric === 'ytd' ? ytdLbl() + ' ' : 'Day ') + CmpMath.fmtPct(hr.pct);
      ctx.font = '700 12px -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif';
      ctx.textBaseline = 'middle';
      var tw = ctx.measureText(text).width;
      var tx, align, inside = false;
      if (hr.pct >= 0) {
        tx = hsl.bx1 + 6; align = 'left';
        if (tx + tw > W - 4) { tx = hsl.bx1 - 6; align = 'right'; inside = true; }
      } else {
        tx = hsl.bx0 - 6; align = 'right';
        if (tx - tw < 4) { tx = hsl.bx0 + 6; align = 'left'; inside = true; }
      }
      ctx.textAlign = align;
      ctx.fillStyle = inside ? '#ffffff' : psC('#eef2fb', '#0f172a');
      ctx.fillText(text, tx, hsl.cy);
    }
  }

  function renderBars() {
    var canvas = document.getElementById('screener-chart');
    var wrap = document.getElementById('cmp-canvas-wrap');
    if (!canvas) return;
    if (wrap) wrap.hidden = false;
    var tip = document.getElementById('cmp-tip');
    if (tip) tip.hidden = true;
    var list = [];
    selectedStocks().forEach(function (sym) {
      var v = barMetric === 'ytd' ? ytdPct(sym) : dayPct(sym);
      /* No explicit SPCX skip: ytdPct returns null while its basis is
         'listing' (pack ytdBasis, or the cmp-daily series basis when
         the pack lacks the field), so the isNum check below drops it;
         once the pack rolls it to 'ytd' (2027) it joins the bars. */
      if (!CmpMath.isNum(v)) return;
      list.push({ sym: sym, pct: v });
    });
    list = CmpMath.rankDesc(list);
    native = { kind: 'bars', rows: list, metric: barMetric, hi: hi, hoverBar: null };
    paintNativeBars();
  }

  function heatColor(v, mode) {
    if (!CmpMath.isNum(v)) return psC('rgba(255,255,255,.06)','rgba(15,23,42,.06)');
    var t = Math.tanh(v / (mode === 'ytd' ? 25 : 2.5));
    if (t > 0) return 'rgba(34,197,94,' + (0.16 + t * 0.74).toFixed(3) + ')';
    if (t < 0) return 'rgba(239,68,68,' + (0.16 + (-t) * 0.74).toFixed(3) + ')';
    return psC('rgba(255,255,255,.06)','rgba(15,23,42,.06)');
  }
  function renderHeat() {
    var box = document.getElementById('cmp-heat');
    var wrap = document.getElementById('cmp-canvas-wrap');
    if (wrap) wrap.hidden = true;
    destroyChart();
    var tip = document.getElementById('cmp-tip');
    if (tip) tip.hidden = true;
    if (!box) return;
    box.hidden = false;
    box.innerHTML = selectedStocks().map(function (sym) {
      /* 'Since listing' is 2026-only: SPCX is a listing-basis row
         until the pack rolls it to 'ytd' (first 2027 session), after
         which it shows the year YTD like every other stock. */
      var r = rowBy(sym);
      var listing = sym === 'SPCX' && isListingBasis(sym);
      var v = barMetric === 'ytd' ? (listing ? listingPct(sym) : ytdPct(sym)) : dayPct(sym);
      var cap = barMetric === 'day' ? 'Day' : (listing ? 'Since listing' : ytdLbl());
      var cls = 'cmp-tile' + (sym === hi ? ' is-hi' : '');
      return '<button type="button" class="' + cls + '" data-cmp-hit="' + sym + '" style="background:' + heatColor(v, barMetric) + '">' +
        '<span class="cmp-sym">' + sym + '</span>' +
        '<span class="cmp-px">' + CmpMath.cmpMoney(priceOf(sym)) + '</span>' +
        '<span class="cmp-ret ' + CmpMath.sign(v) + '">' + CmpMath.fmtPct(v) + '</span>' +
        '<span class="cmp-px">' + cap + '</span></button>';
    }).join('');
  }

  function spark(pcts, color) {
    if (!pcts || pcts.length < 2) return '';
    var step = Math.max(1, Math.floor(pcts.length / 28));
    var pts = [];
    for (var i = 0; i < pcts.length; i += step) pts.push(pcts[i]);
    if (pts[pts.length - 1] !== pcts[pcts.length - 1]) pts.push(pcts[pcts.length - 1]);
    var min = Math.min.apply(null, pts), max = Math.max.apply(null, pts);
    var span = (max - min) || 1, w = 72, h = 28;
    var d = pts.map(function (p, i) {
      var x = (i / (pts.length - 1)) * w;
      var y = h - ((p - min) / span) * (h - 4) - 2;
      return x.toFixed(1) + ',' + y.toFixed(1);
    }).join(' ');
    return '<svg class="cmp-spark" viewBox="0 0 72 28" aria-hidden="true"><polyline points="' + d + '" fill="none" stroke="' + color + '" stroke-width="1.6" /></svg>';
  }

  function renderBoard(model) {
    var board = document.getElementById('cmp-board');
    if (!board) return;
    var items;
    if (view === 'lines' && model) {
      items = CmpMath.rankDesc(model.models.filter(function (m) { return m.kind !== 'benchmark'; }));
    } else if (barMetric === 'day') {
      items = CmpMath.rankDesc(selectedStocks().map(function (sym) { return { sym: sym, pct: dayPct(sym), dates: [], pcts: [] }; }));
    } else {
      /* SPCX is off the YTD board only while it is listing-basis
         (2026); from the first 2027 session it joins like any stock. */
      items = CmpMath.rankDesc(selectedStocks().filter(function (s) { return !(s === 'SPCX' && isListingBasis(s)); }).map(function (sym) {
        return { sym: sym, pct: ytdPct(sym), dates: [], pcts: [] };
      }));
    }
    var dayTwice = view !== 'lines' && barMetric === 'day';
    board.innerHTML = items.map(function (it) {
      var day = dayPct(it.sym);
      return '<li class="cmp-row' + (it.sym === hi ? ' is-hi' : '') + '"><button type="button" data-cmp-hit="' + it.sym + '">' +
        '<i class="cmp-swatch" style="background:' + (COLOR[it.sym] || psC('#94a3b8','#475569')) + '"></i>' +
        '<span class="cmp-sym">' + it.sym + '</span>' +
        spark(it.pcts, COLOR[it.sym] || psC('#94a3b8','#475569')) +
        '<span class="cmp-ret ' + CmpMath.sign(it.pct) + '">' + CmpMath.fmtPct(it.pct) + '</span>' +
        (dayTwice ? '<span class="cmp-day"></span>' : '<span class="cmp-day ' + CmpMath.sign(day) + '">' + CmpMath.fmtPct(day) + '</span>') +
        '</button></li>';
    }).join('');
  }

  function renderStats(model) {
    var box = document.getElementById('cmp-stats');
    if (!box) return;
    var stocks = (model && view === 'lines')
      ? model.models.filter(function (m) { return m.kind !== 'benchmark'; })
      : selectedStocks().map(function (sym) {
          /* ytdPct already returns null for a listing-basis row, so no
             SPCX special case here; it joins the stats in 2027. */
          var pct = barMetric === 'day' ? dayPct(sym) : ytdPct(sym);
          return { sym: sym, pct: pct };
        }).filter(function (m) { return CmpMath.isNum(m.pct); });
    var ranked = CmpMath.rankDesc(stocks.filter(function (m) { return CmpMath.isNum(m.pct); }));
    var best = ranked[0], worst = ranked[ranked.length - 1];
    var spread = best && worst ? best.pct - worst.pct : null;
    // "Up today" counts the SELECTED stocks only, matching Best/Worst/
    // Spread in this same row — counting all 16 while the chart shows
    // two was an unlabeled scope mismatch.
    var up = 0, known = 0;
    selectedStocks().forEach(function (sym) {
      var d = dayPct(sym);
      if (!CmpMath.isNum(d)) return;
      known++;
      if (d > 0) up++;
    });
    function cell(k, text, cls) {
      return '<div class="cmp-stat"><span>' + k + '</span><b class="' + (cls || '') + '">' + text + '</b></div>';
    }
    box.innerHTML =
      cell('Best', best ? best.sym + ' ' + CmpMath.fmtPct(best.pct) : '\u2014', best ? CmpMath.sign(best.pct) : '') +
      cell('Worst', worst ? worst.sym + ' ' + CmpMath.fmtPct(worst.pct) : '\u2014', worst ? CmpMath.sign(worst.pct) : '') +
      cell('Spread', spread === null ? '\u2014' : CmpMath.fmtPct(spread).replace('%', ' pp')) +
      cell('Up today', known ? (up + ' of ' + known) : '\u2014');
  }

  function renderNote(model) {
    var note = document.getElementById('cmp-note');
    if (!note) return;
    if (dailyError) {
      note.textContent = 'Daily history did not load. Bars and the heat map still use the cards.';
      return;
    }
    var spcxOut = model && model.excluded.indexOf('SPCX') !== -1;
    // A selected stock with no daily series (not in cmp-daily.json) is
    // dropped silently by lineModel — name it here instead of leaving
    // a blank canvas under the generic "Rebased to 0%" note.
    var otherOut = (model ? model.excluded.filter(function (s) { return s !== 'SPCX'; }) : []);
    var line;
    if (view !== 'lines') {
      if (barMetric === 'ytd') {
        /* SPCX exception is 2026-only: from the first 2027 session it
           uses the 31 Dec 2026 base, so the clause drops out. */
        line = ytdLbl() + ' vs ' + ytdBaseLbl() + '.';
        if (!ytdYear() || ytdYear() <= 2026) line += ' SPCX is since 12 Jun 2026, not YTD.';
        line += ' Closes through ' + closesThrough() + '.';
      } else {
        line = 'Day change vs the prior close. Closes through ' + closesThrough() + '.';
      }
    } else if (otherOut.length) {
      line = 'No daily history for ' + otherOut.join(', ') + ' — left off this view.'
        + (spcxOut ? ' SPCX listed 12 Jun 2026, after this window starts, so it is left off too.' : '')
        + ' Closes through ' + closesThrough() + '.';
    } else if (range === 'ytd' && spcxOut) {
      line = 'SPCX is off this ' + ytdLbl() + ' view (since 12 Jun 2026, not ' + ytdBaseLbl() + '). Closes through ' + closesThrough() + '.';
    } else if (range === 'listing') {
      line = 'Every line starts at 0% on 12 Jun 2026, the day SPCX first traded. Closes through ' + closesThrough() + '.';
    } else if (spcxOut) {
      line = 'SPCX listed 12 Jun 2026, after this window starts, so it is left off. Closes through ' + closesThrough() + '.';
    } else {
      line = 'Rebased to 0% at the start of this window. Closes through ' + closesThrough() + '.';
    }
    note.textContent = line;
  }

  function renderSummary(model) {
    var el = document.getElementById('cmp-summary');
    if (!el) return;
    // Desk polish (17 Dec 2026): Bars/Heat summarise the same metric the
    // visible Best/Worst cells show (day change or YTD, renderStats),
    // not the hidden line model — it read "Best: IBIT -50.13%" while the
    // visible BEST said "IBIT -3.54%".
    var stocks = (model && view === 'lines')
      ? model.models.filter(function (m) { return m.kind !== 'benchmark' && CmpMath.isNum(m.pct); })
      : selectedStocks().map(function (sym) {
          return { sym: sym, pct: barMetric === 'day' ? dayPct(sym) : ytdPct(sym) };
        }).filter(function (m) { return CmpMath.isNum(m.pct); });
    var ranked = CmpMath.rankDesc(stocks);
    var metricTxt = view === 'lines' ? '' : (barMetric === 'day' ? 'Day change. ' : ytdLbl() + '. ');
    if (!ranked.length) {
      el.textContent = 'Comparison chart, closes through ' + closesThrough() + '.';
      return;
    }
    var best = ranked[0], worst = ranked[ranked.length - 1];
    el.textContent = metricTxt + 'Best: ' + best.sym + ' ' + CmpMath.fmtPct(best.pct) + ', worst: ' + worst.sym + ' ' + CmpMath.fmtPct(worst.pct) + ', closes through ' + closesThrough() + '.';
  }

  function renderFail() {
    var fail = document.getElementById('cmp-fail');
    var heat = document.getElementById('cmp-heat');
    if (fail) fail.hidden = !(dailyError && view === 'lines');
    if (heat && view !== 'heat') heat.hidden = true;
  }

  function render() {
    paintChips();
    var metric = document.getElementById('cmp-metric');
    if (metric) metric.hidden = view === 'lines';
    var model = (!dailyError && daily) ? lineModel() : { models: [], excluded: [], target: null };
    if (!hi && view === 'lines' && model.models.length) {
      var ranked0 = CmpMath.rankDesc(model.models.filter(function (m) { return m.kind !== 'benchmark'; }));
      if (ranked0[0]) hi = ranked0[0].sym;
    }
    if (!selectedStocks().length) {
      destroyChart();
      ['cmp-canvas-wrap', 'cmp-heat', 'cmp-tip'].forEach(function (id) { var el = document.getElementById(id); if (el) el.hidden = true; });
      renderStats(model);
      renderNote(model);
      renderSummary(model);
      var board0 = document.getElementById('cmp-board');
      if (board0) board0.innerHTML = '<li class="cmp-fail">Pick at least one stock above to compare.</li>';
      return;
    }
    renderStats(model);
    renderNote(model);
    renderBoard(model);
    renderSummary(model);
    renderFail();
    var canvasLabel = document.getElementById('screener-chart');
    if (view === 'heat') {
      if (canvasLabel) canvasLabel.setAttribute('aria-label', 'Comparison heat map is shown as tiles');
      renderHeat();
    } else if (view === 'bars') {
      var heat = document.getElementById('cmp-heat');
      if (heat) heat.hidden = true;
      if (canvasLabel) canvasLabel.setAttribute('aria-label', (barMetric === 'ytd' ? ytdLbl() : 'Day change') + ' comparison bars');
      renderBars();
    } else {
      var heat2 = document.getElementById('cmp-heat');
      if (heat2) heat2.hidden = true;
      if (canvasLabel) canvasLabel.setAttribute('aria-label', 'Rebased performance comparison, ' + asOfLabel());
      if (dailyError || !daily) {
        destroyChart();
        var wrap = document.getElementById('cmp-canvas-wrap');
        if (wrap) wrap.hidden = true;
      } else renderLines(model);
    }
  }

  function paintChips() {
    /* Year in the YTD chips (§4): the range and metric chips read the
       year's label once the daily file lands (asOf); before that they
       keep the shipped "YTD". */
    var ytdChip = document.querySelector('[data-cmp-range="ytd"]');
    if (ytdChip) ytdChip.textContent = ytdLbl();
    var ytdMetric = document.querySelector('[data-cmp-metric="ytd"]');
    if (ytdMetric) ytdMetric.textContent = ytdLbl();
    document.querySelectorAll('[data-cmp-range]').forEach(function (b) {
      var onR = b.getAttribute('data-cmp-range') === range;
      b.classList.toggle('is-on', onR);
      b.setAttribute('aria-pressed', onR ? 'true' : 'false');
    });
    document.querySelectorAll('[data-cmp-symbol]').forEach(function (b) {
      var sym = b.getAttribute('data-cmp-symbol');
      var onS = !!on[sym];
      b.classList.toggle('is-on', onS);
      b.setAttribute('aria-pressed', onS ? 'true' : 'false');
      var dot = b.querySelector('.cmp-dot');
      if (dot) dot.style.background = COLOR[sym] || psC('#94a3b8','#475569');
    });
    document.querySelectorAll('[data-cmp-bench]').forEach(function (b) {
      var sym = b.getAttribute('data-cmp-bench');
      var onB = !!benchOn[sym];
      b.classList.toggle('is-on', onB);
      b.setAttribute('aria-pressed', onB ? 'true' : 'false');
    });
    document.querySelectorAll('[data-cmp-view]').forEach(function (b) {
      var onV = b.getAttribute('data-cmp-view') === view;
      b.classList.toggle('is-on', onV);
      b.setAttribute('aria-selected', onV ? 'true' : 'false');
    });
    document.querySelectorAll('[data-cmp-metric]').forEach(function (b) {
      var onM = b.getAttribute('data-cmp-metric') === barMetric;
      b.classList.toggle('is-on', onM);
      b.setAttribute('aria-pressed', onM ? 'true' : 'false');
    });
  }

  function highlightCard(sym, scroll) {
    var body = document.getElementById('screener-body');
    if (!body) return;
    var found = null;
    body.querySelectorAll('.card').forEach(function (card) {
      card.classList.remove('row-highlight');
      if (card.getAttribute('data-symbol') === sym) found = card;
    });
    if (found && scroll) {
      found.classList.add('row-highlight');
      found.scrollIntoView({ block: 'center', behavior: motionOK() ? 'smooth' : 'auto' });
    } else if (found) found.classList.add('row-highlight');
  }
  function setHighlight(sym, scrollCard) {
    if (!sym) return;
    if (STOCKS.indexOf(sym) !== -1 && !on[sym]) { on[sym] = true; saveSel(); }
    if (BENCH.indexOf(sym) !== -1) benchOn[sym] = true;
    hi = sym;
    highlightCard(sym, scrollCard);
    render();
  }

  function loadDaily() {
    dailyError = false;
    var fail = document.getElementById('cmp-fail');
    if (fail) fail.hidden = true;
    fetch('assets/data/cmp-daily.json?v=' + CMP_V, { cache: 'no-cache' })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (doc) {
        if (!doc || !doc.symbols || !doc.symbols.TSLA) throw new Error('bad file');
        daily = doc;
        dailyError = false;
        render();
      })
      .catch(function () {
        daily = null;
        dailyError = true;
        render();
      });
  }

  window.ScreenerChartUpdate = function (next) {
    rows = next || [];
    render();
  };
  window.addEventListener('screener-rows', function (e) {
    rows = (e && e.detail) || [];
    render();
  });

  document.addEventListener('DOMContentLoaded', function () {
    document.querySelectorAll('[data-cmp-range]').forEach(function (b) {
      b.addEventListener('click', function () { range = b.getAttribute('data-cmp-range'); render(); });
    });
    document.querySelectorAll('[data-cmp-symbol]').forEach(function (b) {
      b.addEventListener('click', function () {
        var sym = b.getAttribute('data-cmp-symbol');
        on[sym] = !on[sym];
        if (!on[sym] && hi === sym) hi = null;
        saveSel();
        render();
      });
    });
    document.querySelectorAll('[data-cmp-bench]').forEach(function (b) {
      b.addEventListener('click', function () {
        var sym = b.getAttribute('data-cmp-bench');
        benchOn[sym] = !benchOn[sym];
        saveBench();
        render();
      });
    });
    document.querySelectorAll('[data-cmp-view]').forEach(function (b) {
      b.addEventListener('click', function () { view = b.getAttribute('data-cmp-view'); render(); });
    });
    document.querySelectorAll('[data-cmp-metric]').forEach(function (b) {
      b.addEventListener('click', function () { barMetric = b.getAttribute('data-cmp-metric'); render(); });
    });
    var chartCard = document.querySelector('.chart-card');
    if (chartCard) chartCard.addEventListener('click', function (e) {
      var hit = e.target.closest && e.target.closest('[data-cmp-hit]');
      if (!hit) return;
      setHighlight(hit.getAttribute('data-cmp-hit'), true);
    });
    var retry = document.getElementById('cmp-retry');
    if (retry) retry.addEventListener('click', loadDaily);
    // Native canvas hover/click (line view) + redraw on wrap resize.
    // touch-action pan-y keeps vertical page scroll working on touch.
    var cmpCanvas = document.getElementById('screener-chart');
    if (cmpCanvas) {
      cmpCanvas.style.touchAction = 'pan-y';
      cmpCanvas.addEventListener('pointermove', function (e) {
        if (!native || !native.geom) return;
        var r = cmpCanvas.getBoundingClientRect();
        var px = e.clientX - r.left, py = e.clientY - r.top;
        var g = native.geom;
        if (native.kind === 'lines') {
          if (px < g.x0 || px > g.x1 || py < g.y0 || py > g.y1) return;
          var idx = Math.round((px - g.x0) / (g.x1 - g.x0) * (g.n - 1));
          idx = Math.max(0, Math.min(g.n - 1, idx));
          if (native.tipIndex !== idx) {
            native.tipIndex = idx;
            paintNativeLines();
            showTip(native.labels, idx);
          }
        } else if (native.kind === 'bars') {
          var row = null;
          (g.slots || []).forEach(function (sl, i) {
            if (py >= sl.yTop && py < sl.yBottom) row = i;
          });
          if (native.hoverBar !== row) {
            native.hoverBar = row;
            paintNativeBars();
          }
        }
      });
      cmpCanvas.addEventListener('pointerleave', function () {
        if (!native) return;
        if (native.kind === 'lines') {
          native.tipIndex = null;
          paintNativeLines();
          showTip(native.labels, null);
        } else if (native.kind === 'bars' && native.hoverBar !== null) {
          native.hoverBar = null;
          paintNativeBars();
        }
      });
      cmpCanvas.addEventListener('click', function (e) {
        if (!native || !native.geom) return;
        var r = cmpCanvas.getBoundingClientRect();
        var px = e.clientX - r.left, py = e.clientY - r.top;
        var g = native.geom;
        if (native.kind === 'bars') {
          var brow = null;
          (g.slots || []).forEach(function (sl, i) {
            if (py >= sl.yTop && py < sl.yBottom) brow = i;
          });
          if (brow !== null && native.rows[brow]) {
            var bsym = native.rows[brow].sym;
            setTimeout(function () { setHighlight(bsym, true); }, 0);
          }
          return;
        }
        if (native.kind !== 'lines' || !native.sets) return;
        var idx = Math.round((px - g.x0) / (g.x1 - g.x0) * (g.n - 1));
        idx = Math.max(0, Math.min(g.n - 1, idx));
        var best = null, bestD = 28;
        native.sets.forEach(function (st) {
          var p = st.pts[idx];
          if (!p) return;
          var d = Math.abs(p.y - py);
          if (d < bestD) { bestD = d; best = st.sym; }
        });
        if (best) setTimeout(function () { setHighlight(best, true); }, 0);
      });
    }
    var cmpWrap = document.getElementById('cmp-canvas-wrap');
    if (cmpWrap) {
      if (window.ResizeObserver) {
        var cmpRO = new ResizeObserver(function () {
          if (!native) return;
          render();
        });
        cmpRO.observe(cmpWrap);
      } else {
        window.addEventListener('resize', function () {
          if (!native) return;
          render();
        });
      }
    }
    loadDaily();
    fetchDeskLive();
    fetchWorkerLive();
    var body = document.getElementById('screener-body');
    if (body) body.addEventListener('click', function (e) {
      if (e.target.closest && e.target.closest('.note-btn')) return;
      var card = e.target.closest ? e.target.closest('.card') : null;
      if (!card) return;
      var sym = card.getAttribute('data-symbol');
      if (sym) setHighlight(sym, false);
    });
    // Keyboard: cards are tabindex="0" with an "Open X chart" label —
    // Enter/Space must do what a click does. (Tiles get the same
    // treatment in screener-indicator-chart.js.)
    if (body) body.addEventListener('keydown', function (e) {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      if (e.target.closest && e.target.closest('.note-btn')) return;
      var card = e.target.closest ? e.target.closest('.card') : null;
      if (!card) return;
      e.preventDefault();
      var sym = card.getAttribute('data-symbol');
      if (sym) setHighlight(sym, false);
    });
  });
})();
