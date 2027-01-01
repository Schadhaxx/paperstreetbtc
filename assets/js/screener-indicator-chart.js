window.psC=window.psC||function(d,l){return document.documentElement.getAttribute('data-theme')==='light'?l:d;};
// Shared indicator candle chart — Maple Leaf Screener (first built
// 30 Oct 2026; Desk TA Stage 2, PR #63, Dec 2026).
// ONE generic module for every Market Indicator candle chart. Do NOT
// copy this file per indicator: add a config entry in CONFIGS below
// and a shipped weekly JSON file, and wire the tile in screener.html.
// Stock cards use the same modal: add an entry to STOCKS (not a copy
// of this file) plus assets/data/stock-weekly-<SYM>.json. Indicator
// configs, colours, month axis and current-line placement are unchanged.
// This module replaces assets/js/screener-gold.js (deleted on this
// branch): gold now runs through this module with the same data,
// values, "+" behaviour, month x-axis and left current line as before.
// EXPERIMENTAL LIVE FEEL (branch pepper-live-feel-exp, Nov 2026, NOT live):
// when a tile row's _src is 'live' (fresh quote + market hours, as judged
// by screener.js), the modal's dashed line moves to that live price and,
// ONLY when the shipped file marks its last week in progress, that last
// candle's close/high/low follow the live price for display. The shipped
// weeks are never mutated and no price is ever invented: a stale or
// out-of-hours quote keeps the shipped close line and a "Market closed"
// status. See proposals/live-feel-experimental/REVIEW.md.
// Data is SHIPPED WITH the screener only. There is NO Yahoo browser
// fetch fallback in this module: that fallback failed live for gold
// on 30 Oct 2026 (load error, Retry failed), so it was dropped. If
// the shipped file is missing or unreadable, the modal says so
// plainly with a Retry button; it never invents candles and never
// labels a failure as live.
// Pattern, copied from gold: tap the indicator tile itself (not its
// "+" button) opens "SYMBOL — YTD weekly candles"; weekly candles,
// UTC Monday-Sunday weeks; candle colours green #22c55e /
// red #ef4444; one x-axis label per month (3-letter month, first
// candle of that month by Thursday); a dashed cyan current line
// spans the chart at the latest weekly close, labelled at its LEFT
// end, by the y-axis; the top description blurb and the bottom
// source blurb each hide behind a small "+" button that opens a
// popup pill INSIDE the modal with the blurb's text word for word;
// tap a candle for its week + O/H/L/C in a pill; dismiss by close
// button, tap outside, or Escape (Escape dismisses the info popup
// first, the modal second). iPhone-first: one-column modal.
(function () {
  function fmtMoney(v) {
    if (typeof v !== 'number' || !isFinite(v)) return '—';
    return (v < 0 ? '-$' : '$') + Math.abs(v).toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  }
  // Yields are in percent, never dollars: 3 decimals, so displayed
  // values match the shipped JSON exactly (the screener tile rounds
  // to 2 decimals — a display rounding difference, not a data one).
  function fmtYield(v) {
    return v.toFixed(3) + '%';
  }
  // VIX is an index level in points, never a dollar value: 2
  // decimals with a "pts" unit, so a bare number can
  // never be misread as a dollar value.
  function fmtPoints(v) {
    return v.toFixed(2) + ' pts';
  }
  function fmtFx(v) {
    return v.toFixed(4);
  }
  function fmtDateUTC(d) {
    var MN = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    return d.getUTCDate() + ' ' + MN[d.getUTCMonth()] + ' ' + d.getUTCFullYear();
  }
  function el(id) { return document.getElementById(id); }

  // CONFIGS: one entry per indicator chart. "format" formats a price
  // level in that indicator's unit. "lastInProgress" (WTI only) is
  // the label for a latest week built from an intraday bar, not a
  // final close — it must never be called a daily close.
  // "dailyUrl" is the daily-closes file for the Bollinger Weekly/Daily
  // switch (Nov 2026): 20 daily closes ending on each week's last
  // session. DAILY_V is bumped when the daily files are regenerated.
  var DAILY_V = '20261127';
  var CONFIGS = {
    GOLD: {
      symbol: 'GOLD',
      title: 'Gold — YTD weekly candles',
      dataUrl: 'assets/data/gold-weekly.json?v=ta2d10',
      dailyUrl: 'assets/data/ind-daily-gold.json?v=' + DAILY_V,
      format: fmtMoney,
      currentPrefix: 'Current ',
      subBlurb: 'Weekly candles. Tap a candle for its week.',
      lastInProgress: null
    },
    WTI: {
      symbol: 'WTI',
      title: 'WTI — YTD weekly candles',
      dataUrl: 'assets/data/wti-weekly.json?v=ta2d10',
      dailyUrl: 'assets/data/ind-daily-wti.json?v=' + DAILY_V,
      format: fmtMoney,
      currentPrefix: 'Current ',
      subBlurb: 'Weekly candles. Tap a candle for its week.',
      lastInProgress: null
    },
    US10Y: {
      symbol: 'US10Y',
      title: '10-Year — YTD weekly candles',
      dataUrl: 'assets/data/us10y-weekly.json?v=ta2d10',
      dailyUrl: 'assets/data/ind-daily-us10y.json?v=' + DAILY_V,
      format: fmtYield,
      currentPrefix: 'Current ',
      subBlurb: 'Weekly candles. Tap a candle for its week.',
      lastInProgress: null,
      ppChange: true,
    },
    VIX: {
      symbol: 'VIX',
      title: 'VIX — YTD weekly candles',
      dataUrl: 'assets/data/vix-weekly.json?v=ta2d10',
      dailyUrl: 'assets/data/ind-daily-vix.json?v=' + DAILY_V,
      format: fmtPoints,
      currentPrefix: 'Current ',
      subBlurb: 'Weekly candles. Tap a candle for its week.',
      lastInProgress: null,
      ptsChange: true,
    },
    // DIA (SPDR Dow Jones Industrial Average ETF, USD) replaced the
    // DJIA index tile (points) on 13 Nov 2026.
    DIA: {
      symbol: 'DIA',
      title: 'DIA — YTD weekly candles',
      dataUrl: 'assets/data/dia-weekly.json?v=ta2d10',
      dailyUrl: 'assets/data/ind-daily-dia.json?v=' + DAILY_V,
      format: fmtMoney,
      currentPrefix: 'Current ',
      subBlurb: 'SPDR Dow Jones Industrial Average ETF. Weekly candles. Tap a candle for its week.',
      lastInProgress: null
    },
    QQQ: {
      symbol: 'QQQ',
      title: 'QQQ — YTD weekly candles',
      dataUrl: 'assets/data/qqq-weekly.json?v=5',
      dailyUrl: 'assets/data/ind-daily-qqq.json?v=' + DAILY_V,
      format: fmtMoney,
      currentPrefix: 'Current ',
      subBlurb: 'Weekly candles. Tap a candle for its week.',
      lastInProgress: null
    },
    USDCAD: {
      symbol: 'USDCAD',
      title: 'CAD/USD — YTD weekly candles',
      dataUrl: 'assets/data/usdcad-weekly.json?v=ta2d10',
      dailyUrl: 'assets/data/ind-daily-usdcad.json?v=' + DAILY_V,
      format: fmtFx,
      currentPrefix: 'Current ',
      subBlurb: 'USD per 1 CAD. Weekly candles. Tap a candle for its week.',
      lastInProgress: null
    },
    DXY: {
      symbol: 'DXY',
      title: 'DXY — YTD weekly candles',
      dataUrl: 'assets/data/dxy-weekly.json?v=6',
      dailyUrl: 'assets/data/ind-daily-dxy.json?v=' + DAILY_V,
      format: fmtPoints,
      currentPrefix: 'Current ',
      subBlurb: 'Weekly candles. Tap a candle for its week.',
      lastInProgress: null,
      ptsChange: true,
    }
  };

  // Stock cards (not indicator tiles). The dashed line is the shipped
  // weekly close ("Close $…"), never the live card price. "Current $…
  // YTD …" is drawn from the card's own merged row. Cache-bust STOCK_V
  // whenever the JSON is regenerated.
  var STOCK_V = '20261210';
  function stockCfg(sym, basis) {
    var listing = basis === 'listing';
    return {
      symbol: sym,
      stock: true,
      basis: basis,
      title: listing ? (sym + ' — since listing') : (sym + ' — YTD weekly candles'),
      dataUrl: 'assets/data/stock-weekly-' + sym + '.json?v=' + STOCK_V,
      dailyUrl: 'assets/data/stock-daily-' + sym + '.json?v=' + DAILY_V,
      format: fmtMoney,
      currentPrefix: 'Close ',
      subBlurb: 'Weekly candles. Tap a candle for its week.',
      lastInProgress: null
    };
  }
  var STOCKS = {
    TSLA: stockCfg('TSLA', 'ytd'),
    PLTR: stockCfg('PLTR', 'ytd'),
    MSTR: stockCfg('MSTR', 'ytd'),
    IBIT: stockCfg('IBIT', 'ytd'),
    MU: stockCfg('MU', 'ytd'),
    META: stockCfg('META', 'ytd'),
    SPCX: stockCfg('SPCX', 'listing'),
    'BRK.B': stockCfg('BRK.B', 'ytd'),
    AAPL: stockCfg('AAPL', 'ytd'),
    AMZN: stockCfg('AMZN', 'ytd'),
    MSFT: stockCfg('MSFT', 'ytd'),
    NFLX: stockCfg('NFLX', 'ytd'),
    SPOT: stockCfg('SPOT', 'ytd'),
    XYZ: stockCfg('XYZ', 'ytd'),
    GOOGL: stockCfg('GOOGL', 'ytd'),
    NVDA: stockCfg('NVDA', 'ytd')
  };
  function cardMoney(v) {
    if (typeof v !== 'number' || !isFinite(v)) return '—';
    return (v < 0 ? '-$' : '$') + Math.abs(v).toFixed(2);
  }
  function cardPct(v) {
    if (typeof v !== 'number' || !isFinite(v)) return '—';
    return (v > 0 ? '+' : '') + v.toFixed(2) + '%';
  }

  var state = { cfg: null, weeks: [], fullWeeks: [], weekOffset: 0, loading: false, selected: -1, footerText: '', infoOpen: false, infoText: '', loadedSymbol: '', loadToken: 0, rows: [], indRows: [], base: null, baseSession: null, progressNote: null, resolvedSub: '', livePrice: null, liveOn: false, livePrev: null, tilePrice: null, drawStart: 0, pulseTimer: null, dailyDays: null, dailyBoll: null, dailyError: null, dailyLoading: false, loadedDailySymbol: '', deskLive: null, deskLiveToken: 0, deskLiveTimer: null, deskLiveAt: 0, dataThrough: null, savedScrollY: 0, scrollLocked: false, taData: null, taToken: 0, taLoadedSymbol: '', taNoEntry: false, taUnavail: false, maPrefix: [] };


  // --- Experimental live feel: pure helpers (also exposed for harness) ---
  // Display copy of the last week with the live price applied, or the
  // week unchanged. Never mutates the shipped week object.
  function applyLiveWeek(w, price) {
    if (!w || typeof price !== 'number' || !isFinite(price)) return w;
    return { monday: w.monday, sunday: w.sunday, label: w.label, days: w.days,
      open: w.open, high: Math.max(w.high, price), low: Math.min(w.low, price), close: price,
      volume: (typeof w.volume === 'number' ? w.volume : null) };
  }
  // Candle date guardrail (9 Nov 2026, Sunil): a live price may only be
  // painted onto a candle whose Monday-Sunday range contains TODAY, so a
  // stale file (last week 2-8 Nov, today 9 Nov) can never bend last
  // week's candle or mark it live / in progress.
  // TIMEZONE: "today" is the calendar date in America/New_York (ET,
  // DST-correct via nyOffsetHours) - market weeks and the live quote are
  // ET. The file's monday/sunday are plain YYYY-MM-DD dates (UTC-midnight
  // Dates once loaded), compared as dates.
  // Indicator weeks are UTC Monday-Sunday, not ET (SHOULD #6): on
  // Sunday evening ET the UTC date is already Monday, so an ET "today"
  // would paint a new-week live WTI/Gold price onto last week's candle.
  // When the open modal is an indicator, "today" is the UTC date
  // (utcTodayISO); stocks keep ET. The utc argument overrides the
  // modal-based default (the harness drives it explicitly).
  // Fails closed: unknown today or candle dates -> false (no live price).
  function isoDay(v) {
    if (v instanceof Date) { var tv = v.getTime(); return isFinite(tv) ? v.toISOString().slice(0, 10) : null; }
    if (typeof v === 'string' && /^\d{4}-\d{2}-\d{2}/.test(v)) return v.slice(0, 10);
    return null;
  }
  function etTodayISO(nowMs) {
    var t = (nowMs === undefined) ? Date.now() : nowMs;
    if (typeof t !== 'number' || !isFinite(t)) return null;
    return new Date(t + nyOffsetHours(t) * 3600000).toISOString().slice(0, 10);
  }
  function utcTodayISO(nowMs) {
    var t = (nowMs === undefined) ? Date.now() : nowMs;
    if (typeof t !== 'number' || !isFinite(t)) return null;
    return new Date(t).toISOString().slice(0, 10);
  }
  function indWeeksUtc() { return !!(state.cfg && !state.cfg.stock); }
  function weekCoversToday(w, nowMs, utc) {
    if (!w) return false;
    var m = isoDay(w.monday), s = isoDay(w.sunday);
    var useUtc = (utc === undefined) ? indWeeksUtc() : !!utc;
    var t = useUtc ? utcTodayISO(nowMs) : etTodayISO(nowMs);
    if (!m || !s || !t || m > s) return false;
    return t >= m && t <= s;
  }
  // The only way the live price reaches a candle: guarded copy, or the
  // week unchanged.
  function liveWeekFor(w, price, nowMs, utc) {
    return weekCoversToday(w, nowMs, utc) ? applyLiveWeek(w, price) : w;
  }
  function displayWeeks() {
    if (!state.weeks.length) return [];
    if (!state.liveOn || !state.progressNote && !(state.cfg && state.cfg.lastInProgress)) return state.weeks;
    if (!state.liveOn) return state.weeks;
    var out = state.weeks.slice();
    out[out.length - 1] = liveWeekFor(out[out.length - 1], state.livePrice);
    return out;
  }
  function isInProgress() {
    // A desk-live new week is in progress too: on the first trading day
    // of the week the shipped file is Friday's final (inProgress null
    // for stocks), so without this the appended candle would draw with
    // no LIVE tag and no live-price paint.
    return !!(state.progressNote || (state.cfg && state.cfg.lastInProgress) ||
      deskLiveNewWeek(state.weeks, state.deskLive));
  }
  // --- desk-live.json overlay (5-min current-week candle, stage 2) ---
  // The 5-min Desk job publishes desk-live.json to the data branch
  // (next to prices.json) with the current week's candle per symbol,
  // refreshed every 5 min in market hours. The modal overlays that
  // candle on the last week from the Pages weekly file — but ONLY when
  // the entry is fresh (asOf < ~20 min old) AND its monday is the week
  // being drawn. Otherwise it is ignored and the modal silently falls
  // back to the Pages candle (which the final run keeps current).
  // A missing/unreadable desk-live.json is also a silent fallback,
  // never an error: the Pages file is the source of truth and the
  // overlay is a freshness bonus. The existing applyLiveWeek still
  // patches the close from prices.json on top (see draw()).
  var DESK_LIVE_URL = 'https://raw.githubusercontent.com/Schadhaxx/paperstreetbtc/data/desk-live.json';
  var DESK_LIVE_MAX_AGE_MS = 20 * 60 * 1000; // ~20 min
  var DESK_LIVE_POLL_MS = 5 * 60 * 1000; // re-poll every 5 min while open
  // Skunkworks TA 2.0: Python-computed Stage 3a
  // trendlines for all 24 Desk assets, shipped as a static fixture.
  // Same silent-fallback rule as desk-live: a missing or bad file
  // draws nothing and shows no error.
  var TA_LINES_URL = 'assets/data/ta-lines-desk.json';
  function deskLiveFileFor(cfg) {
    // Basename of the weekly file, e.g. "dia-weekly.json" or
    // "stock-weekly-TSLA.json". Matching by file (not by symbol key)
    // is what maps the overlay key CADUSD to the page's USDCAD, whose
    // file is usdcad-weekly.json.
    if (!cfg || typeof cfg.dataUrl !== 'string') return null;
    var u = cfg.dataUrl.split('?')[0];
    var i = u.lastIndexOf('/');
    return i >= 0 ? u.slice(i + 1) : u;
  }
  function deskLiveEntryFor(data, cfg) {
    if (!data || typeof data !== 'object' || !data.symbols || typeof data.symbols !== 'object') return null;
    var file = deskLiveFileFor(cfg);
    var syms = data.symbols, entry = null, k;
    if (file) {
      for (k in syms) {
        if (syms[k] && syms[k].file === file) { entry = syms[k]; break; }
      }
    }
    if (!entry && cfg && typeof cfg.symbol === 'string') {
      // Fallback: direct symbol key, with the CADUSD -> USDCAD map.
      var key = cfg.symbol === 'USDCAD' ? 'CADUSD' : cfg.symbol;
      if (syms[key]) entry = syms[key];
    }
    if (!entry || entry.status !== 'ok') return null;
    if (typeof entry.open !== 'number' || !isFinite(entry.open) ||
        typeof entry.high !== 'number' || !isFinite(entry.high) ||
        typeof entry.low !== 'number' || !isFinite(entry.low) ||
        typeof entry.close !== 'number' || !isFinite(entry.close)) return null;
    if (typeof entry.monday !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(entry.monday)) return null;
    if (entry.high < Math.max(entry.open, entry.close) || entry.low > Math.min(entry.open, entry.close)) return null;
    return entry;
  }
  function deskLiveFresh(asOfMs, nowMs) {
    if (typeof asOfMs !== 'number' || !isFinite(asOfMs)) return false;
    var t = (nowMs === undefined) ? Date.now() : nowMs;
    if (typeof t !== 'number' || !isFinite(t)) return false;
    // Allow up to 60s of clock skew the other way; the entry must not
    // be from the future beyond that, nor older than ~20 min.
    return asOfMs <= t + 60000 && (t - asOfMs) < DESK_LIVE_MAX_AGE_MS;
  }
  // The overlaid week: the desk-live candle, or the shipped week
  // unchanged. Never mutates the input week. The shipped label/days
  // are kept; the desk-live OHLC (and volume when present) win.
  function deskLiveWeekFor(w, nowMs) {
    var ov = state.deskLive;
    if (!ov || !w) return w;
    if (!deskLiveFresh(ov.asOfMs, nowMs)) return w;
    if (isoDay(ov.monday) !== isoDay(w.monday)) return w;
    return { monday: w.monday, sunday: w.sunday, label: w.label, days: (typeof ov.days === 'number' ? ov.days : w.days),
      open: ov.open, high: ov.high, low: ov.low, close: ov.close,
      volume: (typeof ov.volume === 'number' ? ov.volume : (typeof w.volume === 'number' ? w.volume : null)) };
  }
  // Monday-candle append (16 Nov 2026): the desk-live candle as a NEW
  // week, for the first trading day of the week. The shipped file still
  // ends at last week on that morning (weekly files only reach main on
  // the after-close final run), and deskLiveWeekFor above can only patch
  // a week that is already there — so without this, no current-week
  // candle appears at all until after the close.
  // The fresh-candle day is the FIRST TRADING DAY, not calendar Monday
  // (Sunil, 16 Nov 2026): a holiday Monday shifts it to Tuesday, Mon+Tue
  // closed shifts it to Wednesday. There is NO holiday calendar here:
  // the desk-live feed is the signal — the job skips holidays, so on a
  // closed day there is no fresh publish and the freshness guard below
  // fails closed; on the first trading day the fresh entry appears and
  // the week it names (still dated to that week's Monday) appends.
  // Guards, all fail closed: fresh asOf (< ~20 min); monday/sunday valid
  // YYYY-MM-DD with sunday after monday; today (ET) inside the new
  // week; monday exactly 7 days after the last shipped monday (the
  // patch path owns a matching monday; a bigger gap means the file is
  // stale and a candle must not be invented across it); days 1-5;
  // OHLC finite and high/low consistent. Never mutates the input weeks.
  function deskLiveNewWeek(weeks, ov, nowMs) {
    if (!weeks || !weeks.length || !ov) return null;
    if (!deskLiveFresh(ov.asOfMs, nowMs)) return null;
    if (typeof ov.monday !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(ov.monday)) return null;
    if (typeof ov.sunday !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(ov.sunday)) return null;
    if (ov.sunday <= ov.monday) return null;
    if (!weekCoversToday({ monday: ov.monday, sunday: ov.sunday }, nowMs)) return null;
    var lastMon = isoDay(weeks[weeks.length - 1].monday);
    if (!lastMon) return null;
    if (Date.parse(ov.monday) - Date.parse(lastMon) !== 7 * 86400000) return null;
    if (typeof ov.days !== 'number' || !isFinite(ov.days) || ov.days < 1 || ov.days > 5 || ov.days !== Math.floor(ov.days)) return null;
    if (typeof ov.open !== 'number' || !isFinite(ov.open) ||
        typeof ov.high !== 'number' || !isFinite(ov.high) ||
        typeof ov.low !== 'number' || !isFinite(ov.low) ||
        typeof ov.close !== 'number' || !isFinite(ov.close)) return null;
    if (ov.high < Math.max(ov.open, ov.close) || ov.low > Math.min(ov.open, ov.close)) return null;
    var monD = new Date(ov.monday), sunD = new Date(ov.sunday);
    if (isNaN(monD) || isNaN(sunD)) return null;
    return { monday: monD, sunday: sunD,
      label: fmtDateUTC(monD) + ' – ' + fmtDateUTC(sunD),
      days: ov.days, open: ov.open, high: ov.high, low: ov.low, close: ov.close,
      volume: (typeof ov.volume === 'number' ? ov.volume : null) };
  }
  function fetchDeskLive() {
    if (!state.cfg) return;
    var token = ++state.deskLiveToken;
    var cfg = state.cfg;
    fetch(DESK_LIVE_URL + '?t=' + Date.now(), { cache: 'no-store' })
      .then(function (res) { if (!res.ok) throw new Error('no desk-live file'); return res.json(); })
      .then(function (data) {
        if (token !== state.deskLiveToken || !state.cfg || state.cfg.symbol !== cfg.symbol) return; // stale response: ignore
        var asOfMs = (typeof data.asOf === 'string') ? Date.parse(data.asOf) : NaN;
        var entry = deskLiveEntryFor(data, cfg);
        if (!entry || !deskLiveFresh(asOfMs)) { state.deskLive = null; }
        else {
          state.deskLive = { monday: entry.monday, sunday: (typeof entry.sunday === 'string' ? entry.sunday : null),
            open: entry.open, high: entry.high, low: entry.low, close: entry.close,
            volume: (typeof entry.volume === 'number' ? entry.volume : null),
            days: (typeof entry.days === 'number' ? entry.days : null), asOfMs: asOfMs };
        }
        state.deskLiveAt = Date.now();
        var m = el('ind-modal');
        if (m && m.classList.contains('open') && state.weeks.length && state.loadedSymbol === cfg.symbol) draw();
      })
      .catch(function () {
        if (token !== state.deskLiveToken || !state.cfg || state.cfg.symbol !== cfg.symbol) return; // stale failure: ignore
        // Silent fallback: no desk-live file (or a bad one) just means
        // the Pages weekly candle stands. No error is shown.
        state.deskLive = null;
        state.deskLiveAt = Date.now();
      });
  }
  // Desk review (17 Dec 2026): ta-lines-desk.json is a static file
  // for every symbol, so it is fetched once per page load and the
  // parsed copy is shared by every dialog open (like fetchWeekly
  // below) instead of re-downloaded on each open. A failed or
  // malformed fetch is evicted so turning Trendlines on again (or
  // Retry) really retries. Per-load only, first fetch no-store.
  var taLinesCache = null;
  function fetchTaLinesFile() {
    if (!taLinesCache) {
      var p = fetch(TA_LINES_URL, { cache: 'no-store' })
        .then(function (res) { if (!res.ok) throw new Error('no ta-lines file'); return res.json(); })
        .then(function (data) {
          if (!data || typeof data !== 'object' || Array.isArray(data) || !Object.keys(data).length) {
            throw new Error('no ta-lines entries');
          }
          return data;
        })
        .catch(function (e) { if (taLinesCache === p) taLinesCache = null; throw e; });
      taLinesCache = p;
    }
    return taLinesCache;
  }
  // Skunkworks TA 2.0: fetch the Python-computed
  // Stage 3a trendlines for the open symbol. Token-guarded like
  // loadData: a response that arrives after the symbol changed is
  // ignored. A missing or malformed file draws no lines and, while
  // Trendlines is on, shows a short "Trendline data unavailable" note
  // (like the no-entry note for SPCX). Skipped entirely while
  // Trendlines is off — the toggle handler fetches on turn-on.
  function fetchTaLines() {
    if (!state.cfg || !ENH.ta) return;
    var token = ++state.taToken;
    state.taNoEntry = false; state.taUnavail = false;
    var cfg = state.cfg;
    fetchTaLinesFile()
      .then(function (data) {
        if (token !== state.taToken || !state.cfg || state.cfg.symbol !== cfg.symbol) return; // stale response: ignore
        // Stage 1 renamed the TA-lines key to CADUSD (USD per CAD); the
        // page symbol is USDCAD. Same map as deskLiveEntryFor below.
        var key = cfg.symbol === 'USDCAD' ? 'CADUSD' : cfg.symbol;
        var entry = (data && typeof data === 'object') ? data[key] : null;
        if (!entry || !Array.isArray(entry.levels) || !Array.isArray(entry.sloped) || (!entry.levels.length && !entry.sloped.length)) {
          // No TA entry for this symbol (SPCX has an entry with empty
          // levels and sloped — that is no TA data yet). Record it so
          // the note can say so when Trendlines is on (Site Launch,
          // PR #63 review), and redraw so the note appears.
          state.taData = null; state.taLoadedSymbol = ''; state.taNoEntry = true; state.taUnavail = false;
          var m0 = el('ind-modal');
          if (m0 && m0.classList.contains('open') && state.weeks.length && state.loadedSymbol === cfg.symbol) draw();
          return;
        }
        state.taData = entry;
        state.taLoadedSymbol = cfg.symbol;
        state.taNoEntry = false;
        state.taUnavail = false;
        var m = el('ind-modal');
        if (m && m.classList.contains('open') && state.weeks.length && state.loadedSymbol === cfg.symbol) draw();
      })
      .catch(function () {
        if (token !== state.taToken || !state.cfg || state.cfg.symbol !== cfg.symbol) return; // stale failure: ignore
        state.taData = null;
        state.taLoadedSymbol = '';
        state.taNoEntry = false;
        state.taUnavail = true; /* 404 or bad JSON: say so when Trendlines is on */
        var mf = el('ind-modal');
        if (mf && mf.classList.contains('open') && state.weeks.length && state.loadedSymbol === cfg.symbol) draw();
      });
  }
  // The TA entry for the symbol the modal is showing, or null when
  // Trendlines is off, the file has not loaded, or it holds no entry
  // for this symbol. The draw guard lives here, not in draw().
  // Sloped-line anchors are indices into the FULL backfilled series
  // the Python job ran on (entry.weeks, 267 weeks), but the modal
  // shows only the selected range in state.weeks (default YTD). Subtract state.weekOffset (full weeks minus displayed
  // weeks, set in loadData and on every range change) from anchor[0] so every call site (y-range,
  // draw, end label) works in displayed-index space and the fixture
  // itself is never rewritten. Levels are prices and need no shift.
  // The old state.weeks.length - n shift is dropped: it only ran
  // when the chart had more weeks than the fixture, which never
  // happens here, and it would drift one week per new Monday row
  // because nothing regenerates ta-lines-desk.json. The offset is
  // recomputed from the actual file lengths on every load, so a new
  // week cannot shift the lines. Assumes the fixture covers the
  // same full series as the shipped weekly file (it does — Stage 1
  // regenerates both from the same data).
  function taForSymbol() {
    if (!ENH.ta || !state.taData || state.taLoadedSymbol !== (state.cfg && state.cfg.symbol)) return null;
    var entry = state.taData;
    var off = typeof state.weekOffset === 'number' ? state.weekOffset : 0;
    if (!off) return entry;
    var sloped = (entry.sloped || []).map(function (ln) {
      var cp = {};
      for (var k in ln) if (Object.prototype.hasOwnProperty.call(ln, k)) cp[k] = ln[k];
      if (Array.isArray(ln.anchor) && typeof ln.anchor[0] === 'number') cp.anchor = [ln.anchor[0] - off, ln.anchor[1]];
      return cp;
    });
    var out = {};
    for (var k2 in entry) if (Object.prototype.hasOwnProperty.call(entry, k2)) out[k2] = entry[k2];
    out.sloped = sloped;
    return out;
  }
  // Value of a sloped trendline at shipped week index idx: the anchor
  // price plus slope per week. Pure maths, exposed for the harness.
  function taClassifySide(price, ref, fallback) {
    if (typeof price === 'number' && isFinite(price) && typeof ref === 'number' && isFinite(ref)) {
      return price < ref ? 'support' : 'resistance';
    }
    return fallback;
  }
  function taSlopedValue(line, idx) {
    if (!line || !Array.isArray(line.anchor) || typeof line.anchor[1] !== 'number' ||
        typeof line.slope !== 'number' || typeof idx !== 'number' || !isFinite(idx)) return null;
    return line.anchor[1] + line.slope * (idx - line.anchor[0]);
  }
  // Throttled re-fetch: only when > ~4 min since the last fetch, so a
  // burst of visibilitychange events cannot hammer the file.
  function deskLiveMaybeRefresh() {
    if (!state.cfg) return;
    var now = Date.now();
    if (state.deskLiveAt && now - state.deskLiveAt < 4 * 60 * 1000) return;
    fetchDeskLive();
  }
  function startDeskLiveTimer() {
    stopDeskLiveTimer();
    state.deskLiveTimer = setInterval(function () {
      var m = el('ind-modal');
      if (!m || !m.classList.contains('open')) { stopDeskLiveTimer(); return; }
      fetchDeskLive();
    }, DESK_LIVE_POLL_MS);
  }
  function stopDeskLiveTimer() { if (state.deskLiveTimer) { clearInterval(state.deskLiveTimer); state.deskLiveTimer = null; } }
  // US daylight saving time (post-2007 rules): second Sunday of March
  // 07:00 UTC to first Sunday of November 06:00 UTC. Returns the
  // America/New_York UTC offset in hours (-4 EDT, -5 EST) for a UTC instant.
  function nyOffsetHours(utcMs) {
    var d = new Date(utcMs), y = d.getUTCFullYear();
    var mar1Dow = new Date(Date.UTC(y, 2, 1)).getUTCDay();
    var secondSunMar = 1 + ((7 - mar1Dow) % 7) + 7;
    var dstStart = Date.UTC(y, 2, secondSunMar, 7, 0, 0);
    var nov1Dow = new Date(Date.UTC(y, 10, 1)).getUTCDay();
    var firstSunNov = 1 + ((7 - nov1Dow) % 7);
    var dstEnd = Date.UTC(y, 10, firstSunNov, 6, 0, 0);
    return (utcMs >= dstStart && utcMs < dstEnd) ? -4 : -5;
  }
  // Week close, anchored to the DISPLAYED week (the last week in
  // state.weeks), not to "next Friday". Stocks: that week's Friday at
  // 4 p.m. New York time (DST-correct via nyOffsetHours — the old code
  // hardcoded 21:00 UTC, which is an hour late during daylight saving
  // time). Indicators: that week's Sunday midnight UTC. Once the target
  // has passed the week is closed — the countdown never rolls forward
  // to next week. Holidays and early closes are NOT adjusted: there is
  // no holiday calendar in this file, so the target is the REGULAR
  // scheduled Friday close, not a guaranteed exchange close on a
  // holiday week — and the UI says so (see countdownText), not just
  // this comment, per Grok Bot's final correction 6 Nov 2026.
  function nextWeekClose(isStock) {
    var last = state.weeks && state.weeks.length ? state.weeks[state.weeks.length - 1] : null;
    // Monday-candle append: on the first trading day the displayed week
    // is the desk-live new week, so the countdown targets THIS week's
    // close — otherwise it would say "Week closed" all Monday.
    var nw = deskLiveNewWeek(state.weeks, state.deskLive);
    if (nw) last = nw;
    var now = Date.now(), target;
    if (isStock) {
      var monday = last && last.monday ? new Date(last.monday) : null;
      if (!monday || isNaN(monday)) {
        // No displayed week yet (harness / before load): fall back to the
        // current week's Monday from now, DST-correct below.
        var nd = new Date(now), dow = nd.getUTCDay();
        monday = new Date(Date.UTC(nd.getUTCFullYear(), nd.getUTCMonth(), nd.getUTCDate() - (dow === 0 ? 6 : dow - 1)));
      }
      var friday = new Date(monday.getTime() + 4 * 86400000);
      // NY offset for that Friday (noon UTC is safely past the 2 a.m. DST switch).
      var refMs = Date.UTC(friday.getUTCFullYear(), friday.getUTCMonth(), friday.getUTCDate(), 12, 0, 0);
      var off = nyOffsetHours(refMs);
      target = new Date(Date.UTC(friday.getUTCFullYear(), friday.getUTCMonth(), friday.getUTCDate(), 16 - off, 0, 0));
      return { t: target, label: 'regular scheduled Friday 4 p.m. ET', closed: now >= target.getTime() };
    }
    var sunday = last && last.sunday ? new Date(last.sunday) : null;
    if (!sunday || isNaN(sunday)) {
      var nd2 = new Date(now), dow2 = nd2.getUTCDay();
      sunday = new Date(Date.UTC(nd2.getUTCFullYear(), nd2.getUTCMonth(), nd2.getUTCDate() + ((7 - dow2) % 7)));
    }
    target = new Date(Date.UTC(sunday.getUTCFullYear(), sunday.getUTCMonth(), sunday.getUTCDate() + 1, 0, 0, 0));
    return { t: target, label: 'Sunday midnight UTC', closed: now >= target.getTime() };
  }
  function countdownText() {
    var isStock = !!(state.cfg && state.cfg.stock);
    var nc = nextWeekClose(isStock);
    if (nc.closed) {
      // The week has closed. If the data file still says the week is in
      // progress (state.progressNote set — the pipeline only clears
      // inProgress once the final close arrives), the final bar hasn't
      // landed yet: say the final weekly data is pending, instead of
      // implying the week isn't finished (the in-progress note) or that
      // everything is final (a bare "Week closed"). Grok Bot's final
      // correction, 6 Nov 2026 (optional copy improvement).
      if (state.progressNote) return 'Week closed — final weekly data pending';
      return 'Week closed';
    }
    var ms = Math.max(0, nc.t - Date.now());
    var dd = Math.floor(ms / 86400000), hh = Math.floor(ms / 3600000) % 24, mm = Math.floor(ms / 60000) % 60;
    // Stocks: the target is the REGULAR scheduled close. There is no
    // holiday calendar here, so the limitation is stated in the visible
    // text (not just in a comment): on a holiday/early-close week the
    // actual close differs. Indicators close on a Sunday-midnight UTC
    // data cutoff, not an exchange close, so no caveat applies there.
    var caveat = isStock ? '; holidays/early closes not covered' : '';
    return 'Week closes in ' + dd + 'd ' + hh + 'h ' + mm + 'm (' + nc.label + caveat + ')';
  }
  function refreshLiveStatus() {
    var modal = el('ind-modal');
    if (!modal || !modal.classList.contains('open') || !state.weeks.length || state.loading) return;
    var liveEl = el('ind-liveprice');
    if (state.liveOn) {
      var f = state.cfg.format(state.livePrice);
      if (liveEl) {
        liveEl.textContent = 'Live ' + f;
        liveEl.style.display = 'inline-block';
        if (state.livePrev !== null && state.livePrice !== state.livePrev) {
          liveEl.style.color = state.livePrice >= state.livePrev ? '#22c55e' : '#ef4444';
          setTimeout(function () { if (liveEl) liveEl.style.color = ''; }, 700);
        }
      }
      setStatus('LIVE · ' + countdownText() + ' · Tap a candle for its week.');
    } else {
      if (liveEl) liveEl.style.display = 'none';
      var last = state.weeks[state.weeks.length - 1];
      /* Modal "Last close" vs tile (24 Nov 2026): when the row isn't Live
         the tile keeps moving overnight from prices.json (USDCAD/DXY trade
         overnight) while the last shipped weekly candle is frozen at the
         cash close — so show the tile's price here, not the weekly close.
         Falls back to the weekly close when no tile price is available
         (rows not loaded yet). The candle itself still uses the weekly
         close; only this displayed value changes. When the tile price
         differs from the weekly close the label reads "Latest", not
         "Last close" (optional #5) — the value is the tile's latest
         price, not a close. */
      var closeVal = (typeof state.tilePrice === 'number' && isFinite(state.tilePrice)) ? state.tilePrice : last.close;
      var closeLabel = (typeof state.tilePrice === 'number' && isFinite(state.tilePrice)
        && state.cfg.format(state.tilePrice) !== state.cfg.format(last.close)) ? 'Latest ' : 'Last close ';
      setStatus('Market closed · ' + closeLabel + state.cfg.format(closeVal) + ' · ' + countdownText() + ' · Tap a candle for its week.');
    }
  }
  function refreshLive() {
    if (!state.cfg) return;
    var list = state.cfg.stock ? state.rows : state.indRows, row = null;
    (list || []).forEach(function (r) { if (r.symbol === state.cfg.symbol) row = r; });
    var wasOn = state.liveOn, wasPrice = state.livePrice;
    state.liveOn = !!(row && row._src === 'live' && typeof row.price === 'number' && isFinite(row.price));
    state.livePrice = state.liveOn ? row.price : null;
    /* Tile price, live or not: the modal's "Last close" uses this when the
       row isn't Live, so it always agrees with the tile (see
       refreshLiveStatus). row.price is the prices.json quote either way. */
    state.tilePrice = (row && typeof row.price === 'number' && isFinite(row.price)) ? row.price : null;
    if (state.liveOn) state.livePrev = wasPrice;
    var modal = el('ind-modal');
    var open = !!(modal && modal.classList.contains('open'));
    if (open && state.weeks.length) {
      if (state.liveOn && !wasOn) state.drawStart = performance.now();
      draw();
      refreshLiveStatus();
    }
    // Pulse: redraw on a slow tick only while the modal is open, live,
    // and the user has not asked for reduced motion. Stopped on close.
    // The status line (with its week-close countdown) refreshes on the
    // same tick, throttled to every 30s, so the countdown counts down
    // between 5-minute feed refreshes instead of freezing.
    var reduced = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (open && state.liveOn && !reduced && !state.pulseTimer) {
      state.pulseTimer = setInterval(function () {
        var m = el('ind-modal');
        if (!m || !m.classList.contains('open') || !state.liveOn) { stopPulse(); return; }
        draw();
        var now = Date.now();
        if (!state.lastStatusAt || now - state.lastStatusAt >= 30000) {
          state.lastStatusAt = now;
          refreshLiveStatus();
        }
      }, 700);
    } else if ((!open || !state.liveOn) && state.pulseTimer) stopPulse();
  }
  function stopPulse() { if (state.pulseTimer) { clearInterval(state.pulseTimer); state.pulseTimer = null; } }

  // Candle enhancements (first added 4 Nov 2026): Bollinger, volume,
  // moving averages, Trendlines and Pattern hints. RSI (14) joined
  // Dec 2026 (Spaces desk-pill-chart-redesign parity): a strip below
  // the main chart with 30/70 bands. The Zoom toggle
  // (last 12 weeks) was removed Dec 2026 — the Range control covers
  // time periods now. Drawdown shading and high/low lines were
  // removed 19 Nov 2026 (TA 2.0 cleanup) and stay removed. Pattern
  // hints were restored in the Stage 2 review (PR #63, owner
  // decision): the button and the tooltip hint stay. All OFF by
  // default; the modal's toggle row flips them. Nothing here invents
  // a value: everything is computed from the shipped weekly candles
  // only.
  var ENH = { boll: false, volume: false, ta: false, ma: false, patterns: false, rsi: false };
  function fmtVol(v) {
    if (typeof v !== 'number' || !isFinite(v)) return '—';
    if (v >= 1e6) return (v / 1e6).toFixed(1) + 'M';
    if (v >= 1e3) return Math.round(v / 1e3) + 'K';
    return String(Math.round(v));
  }
  function enhBoll(weeks) {
    var sma = [], up = [], lo = [], i, j, w, m, sd, sum;
    for (i = 0; i < weeks.length; i++) {
      if (i < 19) { sma.push(null); up.push(null); lo.push(null); continue; }
      sum = 0; for (j = i - 19; j <= i; j++) sum += weeks[j].close;
      m = sum / 20; sd = 0;
      for (j = i - 19; j <= i; j++) sd += (weeks[j].close - m) * (weeks[j].close - m);
      sd = Math.sqrt(sd / 20); /* Batch B finding 4: population SD (÷20), the standard 20,2σ recipe */
      sma.push(m); up.push(m + 2 * sd); lo.push(m - 2 * sd);
    }
    return { sma: sma, up: up, lo: lo };
  }
  // Bollinger Weekly/Daily switch (Nov 2026): the DAILY bands use the
  // same 20-close, +/-2 sigma recipe, but from DAILY closes instead of
  // weekly closes. For each week, the 20 daily closes ending on that
  // week's last session (the last daily close on or before the week's
  // Sunday). The in-progress latest week uses the daily closes as of
  // the latest completed session. Returns {sma, up, lo} aligned to
  // weeks, null where fewer than 20 daily closes are available up to
  // that week. One set at a time — this REPLACES the weekly bands when
  // the Daily mode is selected, it never draws alongside them.
  // dailyDays: [{date: 'YYYY-MM-DD', close: number}] ascending.
  // weeks: state.weeks (sunday is a Date) or raw weeks (sunday a string).
  function enhBollDaily(weeks, dailyDays) {
    var sma = [], up = [], lo = [], i, j, m, sd, sum, idx;
    function sunStr(w) {
      var s = w.sunday;
      if (s instanceof Date) return s.toISOString().slice(0, 10);
      return String(s).slice(0, 10);
    }
    function lastIdx(sunday) {
      var loI = 0, hiI = dailyDays.length - 1, ans = -1, mid;
      while (loI <= hiI) {
        mid = (loI + hiI) >> 1;
        if (dailyDays[mid].date <= sunday) { ans = mid; loI = mid + 1; }
        else hiI = mid - 1;
      }
      return ans;
    }
    for (i = 0; i < weeks.length; i++) {
      idx = lastIdx(sunStr(weeks[i]));
      if (idx < 19) { sma.push(null); up.push(null); lo.push(null); continue; }
      sum = 0; for (j = idx - 19; j <= idx; j++) sum += dailyDays[j].close;
      m = sum / 20; sd = 0;
      for (j = idx - 19; j <= idx; j++) sd += (dailyDays[j].close - m) * (dailyDays[j].close - m);
      sd = Math.sqrt(sd / 20); /* Batch B finding 4: population SD (÷20) */
      sma.push(m); up.push(m + 2 * sd); lo.push(m - 2 * sd);
    }
    return { sma: sma, up: up, lo: lo };
  }
  // Weekly moving averages (skunkworks TA 2.0, 19 Nov 2026): SMA or EMA
  // over the shipped weekly closes — the same set Bollinger uses, so the
  // in-progress week's live price is never used as a close. Returns an
  // array aligned to weeks, null where fewer than `period` closes are
  // available. EMA seeds on the SMA of the first `period` closes, then
  // EMA[i] = close[i]*k + EMA[i-1]*(1-k), k = 2/(period+1). A 200-week
  // MA needs 200 weeks and a 50-week MA needs 50. The modal shows
  // only the selected range (state.weeks), so draw() runs this on
  // the FULL shipped series (state.maPrefix + state.weeks, 267 weeks
  // after the backfill) and slices to the shown weeks; short files
  // (SPCX 27)
  // still disable the too-long periods — no partial-period line is
  // ever labelled 50 or 200. Unknown
  // type falls back to SMA; bad input fails closed (empty array / all
  // nulls, never a made-up value).
  function enhMA(weeks, type, period) {
    var out = [], i, j, sum, m, k, prev;
    if (!Array.isArray(weeks) || !weeks.length) return out;
    if (typeof period !== 'number' || !isFinite(period) || period < 2) {
      for (i = 0; i < weeks.length; i++) out.push(null);
      return out;
    }
    period = Math.floor(period);
    var ema = type === 'ema';
    k = 2 / (period + 1);
    prev = null;
    for (i = 0; i < weeks.length; i++) {
      if (typeof weeks[i].close !== 'number' || !isFinite(weeks[i].close)) { out.push(null); continue; }
      if (i < period - 1) { out.push(null); continue; }
      if (!ema || prev == null) {
        sum = 0; var ok = true;
        for (j = i - period + 1; j <= i; j++) {
          if (typeof weeks[j].close !== 'number' || !isFinite(weeks[j].close)) { ok = false; break; }
          sum += weeks[j].close;
        }
        if (!ok) { out.push(null); continue; }
        m = sum / period;
        out.push(m);
        if (ema) prev = m;
      } else {
        prev = weeks[i].close * k + prev * (1 - k);
        out.push(prev);
      }
    }
    return out;
  }
  // RSI (Dec 2026, Spaces desk-pill-chart-redesign parity): Wilder's
  // RSI over weekly closes, period 14. Seeded on the simple average
  // gain/loss of the first `period` changes, then smoothed Wilder
  // style: avg = (prevAvg * (period - 1) + change) / period. Returns
  // an array aligned to weeks, null where fewer than `period`
  // changes are available (the first value lands at index `period`).
  // Like the MA, draw() runs this on the FULL shipped series
  // (state.maPrefix + state.weeks) and slices to the shown window,
  // so the strip is continuous at any range and a 6M window still
  // shows real RSI, not a re-seeded one. A flat run (no gain and no
  // loss) reads 50, the neutral middle; all gains with no loss read
  // 100. Bad input fails closed (nulls, never a made-up value); a
  // bad close breaks the smoothing chain and the next valid run
  // re-seeds.
  function enhRSI(weeks, period) {
    var out = [], i, ch, gain, loss, sumG, sumL, avgG, avgL, rs, changes;
    if (!Array.isArray(weeks) || !weeks.length) return out;
    if (typeof period !== 'number' || !isFinite(period) || period < 2) {
      for (i = 0; i < weeks.length; i++) out.push(null);
      return out;
    }
    period = Math.floor(period);
    sumG = 0; sumL = 0; changes = 0; avgG = null; avgL = null;
    for (i = 0; i < weeks.length; i++) {
      if (typeof weeks[i].close !== 'number' || !isFinite(weeks[i].close)) { out.push(null); sumG = 0; sumL = 0; changes = 0; avgG = null; avgL = null; continue; }
      if (i === 0) { out.push(null); continue; }
      if (typeof weeks[i - 1].close !== 'number' || !isFinite(weeks[i - 1].close)) { out.push(null); sumG = 0; sumL = 0; changes = 0; avgG = null; avgL = null; continue; }
      ch = weeks[i].close - weeks[i - 1].close;
      gain = ch > 0 ? ch : 0;
      loss = ch < 0 ? -ch : 0;
      if (avgG == null) {
        // Seeding: average the first `period` changes, so the first
        // value lands at index `period`.
        sumG += gain; sumL += loss; changes++;
        if (changes < period) { out.push(null); continue; }
        avgG = sumG / period; avgL = sumL / period;
      } else {
        avgG = (avgG * (period - 1) + gain) / period;
        avgL = (avgL * (period - 1) + loss) / period;
      }
      if (avgL === 0) out.push(avgG === 0 ? 50 : 100);
      else { rs = avgG / avgL; out.push(100 - 100 / (1 + rs)); }
    }
    return out;
  }
  // Bollinger mode: 'weekly' (20 weekly closes, the original) or
  // 'daily' (20 daily closes ending on each week's last session).
  // Default weekly — the switch only appears while Bollinger is on,
  // and a symbol change resets it to weekly.
  var bollMode = 'weekly';
  // Chart type and range: the modal opens on Candles + YTD
  // (Sunil, 15 Dec 2026; YTD replaced the 1Y default). Type is
  // 'candles' or 'line' (line draws weekly closes); rangeWeeks is
  // 'ytd' (the weeks of the calendar year of the last week's
  // last session — derived from the data, never the wall clock) or the number of trailing weeks shown — 26 (6M),
  // 52 (1Y), 104 (2Y) or 9999 (All: every week in the shipped
  // file, capped per asset). Every open resets both to the
  // defaults (see openModal).
  var chartType = 'candles';
  var rangeWeeks = 'ytd';
  // 'line' in Line mode, 'candles' otherwise — the title and the
  // modal/canvas labels are built from this, so switching type
  // renames the chart instead of leaving it "weekly candles".
  function chartNoun() { return chartType === 'line' ? 'line' : 'candles'; }
  function axisFont(px) {
    var big = typeof window !== 'undefined' && window.innerWidth >= 900;
    return (big ? px + 2 : px) + 'px -apple-system, system-ui, sans-serif';
  }
  function axisColor() {
    var big = typeof window !== 'undefined' && window.innerWidth >= 900;
    return big ? psC('#cbd5e1', '#334155') : psC('#94a3b8', '#475569');
  }
  function rangeLabel() {
    if (rangeWeeks === 'ytd') return 'YTD';
    if (rangeWeeks === 26) return '6M';
    if (rangeWeeks === 104) return '2Y';
    if (rangeWeeks === 9999) return 'All';
    return '1Y';
  }
  var MONTHS3 = { jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6, jul: 7, aug: 8, sep: 9, oct: 10, nov: 11, dec: 12 };
  function fileSessionISO(data) {
    if (!data) return null;
    var ls = isoDay(data.lastSession);
    if (ls) return ls;
    var a = isoDay(data.asOf);
    if (a) return a;
    if (typeof data.asOf === 'string') {
      var m = /^(\d{1,2}) ([A-Za-z]{3})[a-z]* (\d{4})/.exec(data.asOf);
      var mo = m && MONTHS3[m[2].toLowerCase()];
      if (mo) return m[3] + '-' + (mo < 10 ? '0' : '') + mo + '-' + (m[1].length < 2 ? '0' : '') + m[1];
    }
    return null;
  }
  function weekYear(w, through) {
    var m = isoDay(w && w.monday), s = isoDay(w && w.sunday);
    if (!m || !s || m > s) return null;
    var end = s;
    if (through && through >= m && through < s) end = through;
    var t = Date.parse(end + 'T00:00:00Z');
    var lo = Date.parse(m + 'T00:00:00Z');
    for (; t >= lo; t -= 86400000) {
      var d = new Date(t), dow = d.getUTCDay();
      if (dow === 0 || dow === 6) continue;
      if (d.getUTCMonth() === 0 && d.getUTCDate() === 1) continue;
      return d.getUTCFullYear();
    }
    return +m.slice(0, 4);
  }
  function sliceRange(weeks, n) {
    if (!weeks.length) return weeks;
    if (n === 'ytd') {
      var y = weekYear(weeks[weeks.length - 1], state.dataThrough);
      if (y == null) return weeks.slice();
      var i = weeks.length - 1;
      while (i > 0 && weekYear(weeks[i - 1]) === y) i--;
      return weeks.slice(i);
    }
    if (n >= weeks.length) return weeks.slice();
    return weeks.slice(weeks.length - n);
  }
  // Apply the selected range to the full shipped series: state.weeks
  // is the shown window, state.weekOffset is how many weeks were cut
  // off the front (TA anchors index the full series — taForSymbol
  // shifts them by this offset), and state.maPrefix is the cut-off
  // head, so the moving averages keep their full-series history.
  // The daily Bollinger bands are built from the shown weeks, so a
  // range change must rebuild them from the cached daily file — the
  // bands built at load belong to the old window (wrong length and
  // wrong values). No refetch: the daily file is per-symbol and
  // already cached by loadDailyBoll.
  function rebuildDailyBoll() {
    if (!state.dailyDays || !state.cfg || state.loadedDailySymbol !== state.cfg.symbol) return;
    state.dailyBoll = enhBollDaily(state.weeks, state.dailyDays);
  }
  function applyRange() {
    var full = state.fullWeeks || [];
    state.weeks = sliceRange(full, rangeWeeks);
    state.weekOffset = full.length - state.weeks.length;
    state.maPrefix = full.slice(0, state.weekOffset);
    rebuildDailyBoll();
  }
  /* Year for the modal (§4): the year of the loaded weeks' last
     session. Derived from the data, never the wall clock. Before the
     file loads there is no year and the title keeps the shipped
     "YTD". Every range names itself in the title (YTD / 6M / 1Y /
     2Y / All) — 52 weeks is not the calendar year, so the 1Y title
     must say 1Y, not the year. */
  function modalYear() {
    if (!state.weeks.length) return null;
    var last = state.weeks[state.weeks.length - 1];
    return weekYear(last, state.dataThrough);
  }
  function rangeTitleWord() {
    // Every range names itself: 52 weeks is not the calendar year,
    // so the 1Y title must say 1Y, not the year.
    return rangeLabel();
  }
  /* SPCX is "since listing" only while the modal year is its listing
     year. From the first session of the next year the year base is
     after its listing, so it takes the year title like every stock. */
  function listingRolled() {
    if (!state.cfg || state.cfg.basis !== 'listing') return false;
    var y = modalYear();
    var ly = state.baseSession ? +String(state.baseSession).slice(0, 4) : null;
    return !!(y && ly && y > ly);
  }
  function yearTitle() {
    if (!state.cfg) return '';
    var y = modalYear();
    if (!y) return state.cfg.title;
    if (state.cfg.basis === 'listing') {
      return listingRolled() ? (state.cfg.symbol + ' — ' + rangeTitleWord() + ' weekly ' + chartNoun()) : state.cfg.title;
    }
    return state.cfg.title.replace('YTD', rangeTitleWord()).replace('weekly candles', 'weekly ' + chartNoun());
  }
  /* Batch B bug 7: the dialog title is the candle mode (e.g. '1Y weekly
     candles'), but the Daily switch only changes the Bollinger bands to
     daily closes — the candles stay weekly. Say so in the title, so the
     mode and the title cannot disagree. */
  function syncTitle() {
    var t = el('ind-title');
    // The "daily Bollinger" suffix only applies while Bollinger is
    // on — bollMode can stay 'daily' after the toggle is switched
    // off, and the title must not keep claiming daily bands then.
    if (t && state.cfg) t.textContent = yearTitle() + ((ENH.boll && bollMode === 'daily') ? ' \u00b7 daily Bollinger' : '');
  }
  // Modal + canvas labels follow the chart type, so Line mode never
  // calls itself "weekly candles". The modal label is the title
  // (yearTitle), the canvas label is the short form.
  function modalAriaLabel() {
    if (!state.cfg) return '';
    if (state.cfg.stock) return yearTitle();
    // The range label, not the calendar year: the title says YTD /
    // 1Y, so the label must too ("Indicator 2026 weekly" disagrees).
    return 'Indicator ' + rangeTitleWord() + ' weekly ' + (chartType === 'line' ? 'line chart' : 'candle chart');
  }
  function canvasAriaLabel() {
    if (!state.cfg) return '';
    var noun = chartType === 'line' ? 'line chart' : 'candle chart';
    return state.cfg.stock ? (state.cfg.symbol + ' weekly ' + noun) : ('Indicator weekly ' + noun);
  }
  function syncModalLabels() {
    var m = el('ind-modal');
    if (m) m.setAttribute('aria-label', modalAriaLabel());
    var canvas = el('ind-canvas');
    if (canvas) canvas.setAttribute('aria-label', canvasAriaLabel());
  }
  // Chart type / range switches (Dec 2026, Spaces parity): same
  // one-set-at-a-time pattern as the Bollinger switch. Both groups
  // are always visible (unlike the Bollinger/MA mode switches,
  // which only show while their toggle is on).
  function syncTypeUI() {
    document.querySelectorAll('[data-charttype]').forEach(function (b) {
      var on = b.getAttribute('data-charttype') === chartType;
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
      b.classList.toggle('active', on);
    });
    // Pattern hints are candle shapes — in Line mode the pill stays
    // on but does nothing, so disable it (and say why) until Candles
    // is back. The dots and the note are already gated on candles in
    // draw().
    var patBtn = document.querySelector('button[data-enh="patterns"]');
    if (patBtn) {
      patBtn.disabled = chartType === 'line';
      patBtn.title = chartType === 'line' ? 'Pattern hints need candles — switch to Candles to use them.' : '';
    }
  }
  function syncRangeUI() {
    var full = state.fullWeeks ? state.fullWeeks.length : 0;
    // A chosen numeric range longer than the file shows every week
    // in it — the same chart as All — so All is the pressed button,
    // not the disabled overlong one (SPCX: 1Y pressed while
    // disabled). YTD is never overlong: it is a calendar window,
    // however short the file (SPCX YTD is its whole listing year).
    var overlong = full > 0 && typeof rangeWeeks === 'number' && rangeWeeks !== 9999 && rangeWeeks > full;
    document.querySelectorAll('[data-range]').forEach(function (b) {
      var raw = b.getAttribute('data-range');
      var n = raw === 'ytd' ? 'ytd' : parseInt(raw, 10);
      var on = overlong ? (n === 9999) : (n === rangeWeeks);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
      b.classList.toggle('active', on);
      // A numeric range longer than the shipped file shows the same
      // chart as All — disable it (except All itself, the
      // show-everything option, and YTD, which is always a real
      // calendar view), so a short file like SPCX does not offer
      // 1Y/2Y as if they were different views. While the file has
      // not loaded yet there is nothing to compare against, so the
      // buttons stay as they are.
      if (full > 0 && typeof n === 'number' && n !== 9999 && n > full) {
        b.disabled = true;
        b.title = 'Only ' + full + ' weeks in the file — use All to see them.';
      } else {
        b.disabled = false;
        b.removeAttribute('title');
      }
    });
  }
  function syncBollModeUI() {
    var sw = el('ind-boll-mode');
    if (sw) sw.style.display = ENH.boll ? 'inline-flex' : 'none';
    document.querySelectorAll('[data-bollmode]').forEach(function (b) {
      var on = b.getAttribute('data-bollmode') === bollMode;
      var isDaily = b.getAttribute('data-bollmode') === 'daily';
      // No daily file for this symbol (QQQ, USDCAD, DXY): the Daily
      // button is disabled, so it can never draw weekly bands under a
      // "daily Bollinger" title. loadDailyBoll keeps a fallback for
      // the same case as a safety net.
      var noDaily = isDaily && (!state.cfg || !state.cfg.dailyUrl);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
      b.classList.toggle('active', on);
      b.disabled = noDaily;
      b.title = noDaily ? 'No daily history for this symbol' : '';
    });
  }
  // Moving averages: SMA or EMA over weekly closes, periods
  // 20/50/200, MULTIPLE at once (Sunil, 15 Dec 2026) — the period
  // buttons toggle independently, the SMA/EMA type applies to all
  // selected, and zero selected is allowed (the note says so).
  // Default SMA + [20] when first enabled; a new symbol resets to
  // it (like Bollinger's weekly default). Any period longer than
  // the loaded file is disabled with the reason in its title —
  // the Desk files hold 267+ weeks after the Nov 2026 backfill
  // (SPCX short, IBIT mid), so 50 and 200 are greyed out only on
  // the short files, never partial lines mislabelled 50 or 200.
  // The selector only appears while Moving averages is on.
  var maType = 'sma';
  var maPeriods = [20];
  // One colour per period, readable on dark and light: 20 keeps
  // the original orange, 50 magenta, 200 blue (distinct from the
  // green/red candles and the cyan current-price line).
  function maColour(period) {
    if (period === 50) return psC('#e879f9', '#c026d3');
    if (period === 200) return psC('#60a5fa', '#2563eb');
    return '#f97316';
  }
  // Last week-count syncMAUI ran with, so draw() refreshes the
  // 200-week disabled state once a symbol's weeks have loaded.
  var maWeeksSynced = -1;
  function syncMAUI() {
    var sw = el('ind-ma-mode');
    if (sw) sw.style.display = ENH.ma ? 'inline-flex' : 'none';
    document.querySelectorAll('[data-matype]').forEach(function (b) {
      var on = b.getAttribute('data-matype') === maType;
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
      b.classList.toggle('active', on);
    });
    var have = (state.weeks ? state.weeks.length : 0) + (state.maPrefix ? state.maPrefix.length : 0);
    document.querySelectorAll('[data-maperiod]').forEach(function (b) {
      var p = parseInt(b.getAttribute('data-maperiod'), 10);
      var on = maPeriods.indexOf(p) !== -1;
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
      b.classList.toggle('active', on);
      var dis = have < p;
      b.disabled = dis;
      if (dis) b.setAttribute('title', 'Needs ' + p + ' weeks — this chart has ' + have + '.');
      else if (p === 200) b.setAttribute('title', '200-week moving average');
      else b.removeAttribute('title');
    });
  }
  function loadDailyBoll() {
    var cfg = state.cfg;
    if (!cfg || !state.weeks.length) return;
    // No daily file for this symbol (QQQ, USDCAD, DXY): route through
    // the same fallback as a failed fetch — show weekly bands with an
    // honest note, and reset the mode — instead of silently drawing
    // weekly bands under a "daily Bollinger" title.
    if (!cfg.dailyUrl) {
      state.dailyDays = null; state.dailyBoll = null;
      state.dailyError = 'No daily history for this symbol — showing weekly bands.';
      bollMode = 'weekly';
      syncBollModeUI();
      syncTitle();
      draw();
      return;
    }
    if (state.dailyLoading) return;
    if (state.dailyDays && state.loadedDailySymbol === cfg.symbol) {
      rebuildDailyBoll();
      state.dailyError = null;
      draw();
      return;
    }
    state.dailyLoading = true;
    state.dailyError = null;
    // cache:'no-store' — the daily file is regenerated on final closes
    // (like vehicle-daily.json, book.js B.loadVehicle), so a cached copy
    // would draw yesterday's bands. The ?v= pin only changes on a shape
    // change, not on each regeneration.
    fetch(cfg.dailyUrl, { cache: 'no-store' })
      .then(function (res) { if (!res.ok) throw new Error('no daily file'); return res.json(); })
      .then(function (data) {
        state.dailyLoading = false;
        if (!state.cfg || state.cfg.symbol !== cfg.symbol) return; // stale response: ignore
        var days = (data && data.days) || [];
        if (!days.length) throw new Error('empty daily file');
        // Freshness: the daily file's last close should be within 10 days
        // of the weekly file's last session. A much older file would draw
        // stale bands — fall back to weekly instead.
        var lastDaily = days[days.length - 1].date;
        var lastWeek = state.weeks[state.weeks.length - 1];
        var lastSun = lastWeek ? (lastWeek.sunday instanceof Date ? lastWeek.sunday.toISOString().slice(0, 10) : String(lastWeek.sunday).slice(0, 10)) : null;
        if (lastSun) {
          var gap = (new Date(lastSun + 'T00:00:00Z') - new Date(lastDaily + 'T00:00:00Z')) / 86400000;
          // Only reject a daily file that is too OLD (gap > 10). A
          // negative gap means the daily file is NEWER than the weekly
          // file's last Sunday — harmless, because enhBollDaily only
          // uses closes on or before each week's Sunday.
          if (gap > 10) throw new Error('stale daily file');
        }
        state.dailyDays = days;
        state.loadedDailySymbol = cfg.symbol;
        state.dailyBoll = enhBollDaily(state.weeks, days);
        state.dailyError = null;
        draw();
      })
      .catch(function () {
        state.dailyLoading = false;
        if (!state.cfg || state.cfg.symbol !== cfg.symbol) return; // stale failure: ignore
        state.dailyDays = null; state.dailyBoll = null;
        state.dailyError = 'Daily data could not be loaded — showing weekly bands.';
        bollMode = 'weekly';
        syncBollModeUI();
        syncTitle();
        draw();
      });
  }
  // Pattern hints (mockup 9): the shape of one weekly candle against
  // the previous one. Restored in the Stage 2 review (Site Launch,
  // PR #63) after the 19 Nov 2026 TA 2.0 cleanup removed it. Pure
  // shape maths on the shipped weekly candles — a hint, not a
  // prediction, and the pill/tooltip say so plainly.
  function enhPattern(weeks, i) {
    if (i <= 0 || i >= weeks.length) return null;
    var w = weeks[i], p = weeks[i - 1];
    var body = Math.abs(w.close - w.open), range = w.high - w.low;
    if (!(range > 0)) return null;
    var upSh = w.high - Math.max(w.open, w.close), loSh = Math.min(w.open, w.close) - w.low;
    var prevBodyUp = p.close >= p.open;
    var eps = 1e-9;
    // Minimum-body filter (19 Dec 2026): engulfing a near-doji is
    // not a meaningful pattern (IBIT Dec 2026: prior body $0.04 on a
    // ~$26 price labelled bearish engulfing). Both bodies must be
    // at least 0.5% of price, and the engulfing body at least a
    // quarter of its own range, or no engulfing hint is shown.
    var prevBody = Math.abs(p.close - p.open);
    var engulfOk = body >= 0.25 * range && body >= 0.005 * Math.abs(w.close) && prevBody >= 0.005 * Math.abs(p.close);
    if (engulfOk && !prevBodyUp && w.close >= w.open && w.open <= p.close + eps && w.close >= p.open - eps) return 'Bullish engulfing';
    if (engulfOk && prevBodyUp && w.close < w.open && w.open >= p.close - eps && w.close <= p.open + eps) return 'Bearish engulfing';
    if (loSh >= 2 * body - eps && upSh <= 0.5 * body + eps) return 'Hammer';
    if (body <= 0.10 * range + eps) return 'Doji';
    return null;
  }
  // Nudge a right-edge label clear of every label already placed in
  // labelYs (16px minimum gap), clamped to [14, maxY]. The level,
  // sloped-line end, MA and baseline labels share one right-edge
  // column, and without this they overlap at 1440px and 820px
  // (Site Launch, PR #63 review). Finds the nearest clear spot to
  // `want` (each placed label blocks 16px either side); the old
  // single-pass +/-16 nudge could be truncated by the 14/maxY clamp
  // and land on another label (DIA, GOLD, META all did).
  function nudgeLabelY(want, labelYs, maxY) {
    want = Math.max(14, Math.min(maxY, want));
    var blocked = (labelYs || []).map(function (ey) { return [ey - 16, ey + 16]; });
    function clear(y) { return blocked.every(function (b) { return y < b[0] || y > b[1]; }); }
    if (clear(want)) return want;
    var d;
    for (d = 1; d <= 400; d++) {
      if (want + d <= maxY && clear(want + d)) return want + d;
      if (want - d >= 14 && clear(want - d)) return want - d;
    }
    return want;
  }
  // Desk fix A (17 Dec 2026, Portfolio + Market God): right-edge tags
  // are QUEUED while the chart draws and laid out together at the end
  // (flushRightTags) — a 1-D stack with an 18px pitch (16px box + 2px),
  // clamped inside the price plot, each cluster centred on its members'
  // ideal Ys so every tag stays as close to its own line as possible.
  // The old greedy nudge placed tags one at a time in draw order, so a
  // later tag could be pushed far from its line (MSTR 390 SMA20 vs
  // trendline, TSLA 844x390 three tags touching).
  var pendingTags = null;
  var liveObstacle = null;
  var TAG_PITCH = 18;
  function stackTagYs(wants, lo, hi, gap) {
    var idx = wants.map(function (w, i) { return i; }).sort(function (a, b) { return wants[a] - wants[b]; });
    var blocks = [];
    function clampBlock(b) {
      var span = (b.ids.length - 1) * gap;
      b.start = Math.max(lo, Math.min(hi - span, b.start));
    }
    idx.forEach(function (i) {
      blocks.push({ ids: [i], start: wants[i] });
      clampBlock(blocks[blocks.length - 1]);
      while (blocks.length > 1) {
        var cur = blocks[blocks.length - 1], prev = blocks[blocks.length - 2];
        if (prev.start + prev.ids.length * gap <= cur.start + 1e-6) break;
        prev.ids = prev.ids.concat(cur.ids);
        var sum = 0;
        prev.ids.forEach(function (id, k) { sum += wants[id] - k * gap; });
        prev.start = sum / prev.ids.length;
        clampBlock(prev);
        blocks.pop();
      }
    });
    var out = [];
    blocks.forEach(function (b) { b.ids.forEach(function (id, k) { out[id] = b.start + k * gap; }); });
    return out;
  }
  // tag: {want, x, w, text, color, bg, font, boxTop, boxH, fitR}
  function queueRightTag(ctx, tag) {
    if (pendingTags) { pendingTags.push(tag); return null; }
    drawRightTag(ctx, tag, tag.want);
    return tag.want;
  }
  function drawRightTag(ctx, t, by) {
    ctx.save();
    ctx.font = t.font;
    ctx.fillStyle = t.bg;
    var bw = t.w + 8;
    if (t.fitR) bw = Math.min(bw, t.fitR - t.x + 4);
    ctx.fillRect(t.x - 4, by - t.boxTop, bw, t.boxH);
    ctx.fillStyle = t.color; ctx.fillText(t.text, t.x, by);
    ctx.restore();
  }
  function flushRightTags(ctx, lo, hi) {
    var tags = pendingTags || [];
    pendingTags = null;
    if (!tags.length) return [];
    // A short plot (844x390 with Volume + RSI) may not fit every tag at
    // 18px: tighten to the 16px box height before giving up room.
    var pitch = tags.length > 1 ? Math.max(16, Math.min(TAG_PITCH, (hi - lo) / (tags.length - 1))) : TAG_PITCH;
    var wants = tags.map(function (t) {
      var w = t.want;
      if (liveObstacle && t.x < liveObstacle.right && t.x + t.w > liveObstacle.left && w > liveObstacle.top - 10 && w < liveObstacle.bottom + 10) {
        w = (liveObstacle.bottom + 14 <= hi) ? liveObstacle.bottom + 14 : liveObstacle.top - 14;
      }
      return w;
    });
    var ys = stackTagYs(wants, lo, hi, pitch);
    tags.forEach(function (t, i) { drawRightTag(ctx, t, ys[i]); });
    return ys;
  }
  var srExpanded = false, srHover = false, srHoverSuppress = false;
  function srShort(v, exact) {
    if (exact && exact.charAt(0) === '$' && isFinite(v)) {
      var a = Math.abs(v);
      if (a >= 10000) return '$' + (v / 1000).toFixed(1) + 'k';
      if (a >= 1000) return '$' + (v / 1000).toFixed(2).replace(/0+$/, '').replace(/\.$/, '') + 'k';
      if (a >= 100) return '$' + Math.round(v);
    }
    return exact;
  }
  var srChipsAll = false, srChipsCache = '';
  function srSyncChips(items, far) {
    var canvas = el('ind-canvas');
    var host = el('ind-sr-chips');
    if (!items.length) {
      if (host) { host.hidden = true; host.style.display = 'none'; host.innerHTML = ''; }
      srChipsCache = ''; srChipsAll = false; return;
    }
    if (!host) {
      if (!canvas || !canvas.parentNode) return;
      host = document.createElement('div'); host.id = 'ind-sr-chips';
      host.style.cssText = 'display:flex;flex-wrap:wrap;gap:6px;margin:6px 2px 0;font:11px -apple-system,system-ui,sans-serif';
      canvas.parentNode.insertBefore(host, canvas.nextSibling);
    }
    var show = (srChipsAll ? items.slice() : items.filter(function (it) { return it.nearest; }))
      .sort(function (a, b) { return b.price - a.price; });
    var html = show.map(function (it) {
      return '<span style="border:1px solid ' + it.col + ';color:' + it.col + ';border-radius:999px;padding:2px 8px">' + it.exact + '</span>';
    }).join('');
    if (far.length) html += '<button type="button" id="ind-sr-more" aria-expanded="' + srChipsAll + '" aria-label="' + (srChipsAll ? 'Show fewer trendline levels' : 'Show all trendline levels') + '" style="border:1px solid rgba(148,163,184,.7);background:none;color:inherit;border-radius:999px;padding:2px 8px;font:inherit;cursor:pointer">' + (srChipsAll ? '\u00d7' : '+' + far.length + ' lines') + '</button>';
    host.hidden = false; host.style.display = 'flex';
    if (html !== srChipsCache) {
      srChipsCache = html; host.innerHTML = html;
      var b = el('ind-sr-more');
      if (b) b.addEventListener('click', function () { srChipsAll = !srChipsAll; srChipsCache = ''; srSyncChips(items, far); });
    }
  }
  function drawSrLabels(ctx, items, gutterX, avail, top, bottom, ref) {
    var expanded = srExpanded || srHover;
    var inPlot = items.filter(function (it) { return isFinite(it.y) && it.y >= top && it.y <= bottom; });
    var best = { support: null, resistance: null };
    inPlot.forEach(function (it) {
      if (!(it.kind in best)) return;
      var b = best[it.kind];
      if (b === null || Math.abs(it.price - ref) < Math.abs(b.price - ref)) best[it.kind] = it;
    });
    inPlot.forEach(function (it) { it.nearest = it === best.support || it === best.resistance; });
    var far = inPlot.filter(function (it) { return !it.nearest; });
    srSyncChips(inPlot, far);
    inPlot.forEach(function (it) {
      ctx.save(); ctx.strokeStyle = it.col; ctx.lineWidth = 2; ctx.setLineDash([]);
      ctx.beginPath(); ctx.moveTo(gutterX - 8, it.y); ctx.lineTo(gutterX - 1, it.y); ctx.stroke();
      ctx.restore();
    });
    var drawn = [], placed = [];
    if (expanded) {
      var vis = inPlot.slice().sort(function (a, b) { return Math.abs(a.price - ref) - Math.abs(b.price - ref); });
      vis.forEach(function (it) {
        ctx.font = 'bold 11px -apple-system, system-ui, sans-serif';
        var w = ctx.measureText(it.exact).width + 12, h = 16, x = gutterX - 4 - w;
        var blockers = placed.slice();
        if (liveObstacle && liveObstacle.right > x && liveObstacle.left < x + w)
          blockers.push({ y: (liveObstacle.top + liveObstacle.bottom) / 2, h: liveObstacle.bottom - liveObstacle.top });
        var y0 = Math.min(Math.max(it.y, top + h / 2), bottom - h / 2), y = null;
        for (var d = 0; d <= 34 && y === null; d++) {
          var cands = d === 0 ? [y0] : [y0 + d, y0 - d];
          for (var ci = 0; ci < cands.length; ci++) {
            var yy = cands[ci];
            if (yy < top + h / 2 || yy > bottom - h / 2) continue;
            if (!blockers.some(function (b) { return Math.abs(yy - b.y) < (h + b.h) / 2 + 1; })) { y = yy; break; }
          }
        }
        if (y === null) return;
        placed.push({ y: y, h: h });
        ctx.save();
        ctx.fillStyle = psC('#0b1226', '#f1f5f9'); ctx.fillRect(x, y - h / 2, w, h);
        ctx.fillStyle = it.col; ctx.textAlign = 'right'; ctx.textBaseline = 'middle';
        ctx.fillText(it.exact, x + w - 6, y);
        ctx.restore();
        drawn.push({ text: it.exact, short: it.short, exact: it.exact, kind: it.kind, nearest: !!it.nearest, price: it.price, x: x, y: y - h / 2, w: w, h: h, idealY: it.y, gutterX: gutterX, expanded: true });
      });
    }
    return { labels: drawn, expanded: expanded, far: far.length, chip: null, gutterX: gutterX, gutterW: avail };
  }

  // Reset EVERYTHING the previous symbol left on screen, before the
  // new symbol's title is shown. This is the stale-state fix (Grok
  // Bot review, 30 Oct 2026): a candle pill, info popup, source "+",
  // selection or canvas from the old symbol must never survive a
  // symbol switch, even while the new symbol is still loading.
  function resetModalVisuals() {
    state.selected = -1;
    var pill = el('ind-pill');
    if (pill) pill.style.display = 'none';
    hideInfo();
    state.footerText = '';
    var canvas = el('ind-canvas');
    if (canvas) {
      var ctx = canvas.getContext('2d');
      if (ctx) ctx.clearRect(0, 0, canvas.width, canvas.height);
      delete canvas._plot;
    }
    var cardLine = el('ind-cardline');
    if (cardLine) { cardLine.style.display = 'none'; cardLine.textContent = ''; }
    var liveEl = el('ind-liveprice');
    if (liveEl) liveEl.style.display = 'none';
    srSyncChips([], []);
  }

  function showInfo(text) {
    var pill = el('ind-info-pill'), span = el('ind-info-text');
    if (!pill || !span) return;
    span.textContent = text;
    pill.style.display = 'block';
    state.infoOpen = true; state.infoText = text;
  }
  function hideInfo() {
    var pill = el('ind-info-pill');
    if (pill) pill.style.display = 'none';
    state.infoOpen = false; state.infoText = '';
  }
  function toggleInfo(text) {
    if (state.infoOpen && state.infoText === text) hideInfo();
    else showInfo(text);
  }
  function setStatus(text, isError) {
    var s = el('ind-status');
    if (s) { s.textContent = text; s.style.color = isError ? '#ef4444' : '#94a3b8'; s.style.display = 'block'; }
  }
  function weeksFromStatic(data) {
    if (!data || !data.weeks || !data.weeks.length) throw new Error('no static weeks');
    return data.weeks.map(function (w) {
      return { monday: new Date(w.monday), sunday: new Date(w.sunday), label: w.label, days: w.days, open: w.open, high: w.high, low: w.low, close: w.close, volume: (typeof w.volume === 'number' ? w.volume : null) };
    });
  }

  function renderCardLine() {
    var node = el('ind-cardline');
    if (!node) return;
    if (!state.cfg || !state.cfg.stock) { node.style.display = 'none'; node.textContent = ''; return; }
    var row = null;
    (state.rows || []).forEach(function (r) { if (r.symbol === state.cfg.symbol) row = r; });
    if (!row || typeof row.price !== 'number' || !isFinite(row.price)) { node.style.display = 'none'; node.textContent = ''; return; }
    var ytdLabel = row.ytdBasis === 'listing' ? 'Since listing' : (modalYear() ? modalYear() + ' YTD' : 'YTD');
    var ytd = cardPct(row.ytdPct);
    node.textContent = '';
    node.appendChild(document.createTextNode('Current ' + cardMoney(row.price) + '  ' + ytdLabel + ' '));
    var b = document.createElement('b');
    b.className = (typeof row.ytdPct === 'number' && row.ytdPct > 0) ? 'up' : ((typeof row.ytdPct === 'number' && row.ytdPct < 0) ? 'down' : 'flat');
    b.textContent = ytd;
    node.appendChild(b);
    node.style.display = 'block';
  }
  function applyStockMeta(cfg, data) {
    var node = el('ind-cardline');
    if (!cfg.stock) {
      // Do NOT clear state.progressNote here: loadData already set it
      // from the file's inProgress for every symbol (indicator files
      // carry it too when their last week is partial), and clearing it
      // killed the LIVE tag + live-price paint on indicator charts
      // (17 Nov 2026 fix — stock modals showed LIVE, indicators did
      // not, though both were live in header/status/data).
      state.base = null; state.resolvedSub = '';
      if (node) { node.style.display = 'none'; node.textContent = ''; }
      return;
    }
    state.base = (typeof data.baseClose === 'number' && isFinite(data.baseClose))
      ? { value: data.baseClose, label: data.baseLabel || 'Baseline' } : null;
    state.progressNote = data.inProgress || null;
    var asOf = data.asOfLabel || data.asOf || '';
    /* "Since listing" is 2026-only: once the modal year is past the
       listing year the line is the plain YTD line, like every stock. */
    var line = (cfg.basis === 'listing' && !listingRolled())
      ? 'Since listing 12 Jun 2026, not 31 Dec 2025. Data to ' + asOf + '. Tap a candle for its week.'
      : 'Weekly candles, data to ' + asOf + '. Tap a candle for its week.';
    if (state.progressNote && Array.isArray(data.weeks) && weekCoversToday(data.weeks[data.weeks.length - 1])) line = line.replace('Tap a candle for its week.', 'Latest week in progress. Tap a candle for its week.');
    state.resolvedSub = line;
    var sub = el('ind-sub');
    if (sub) sub.textContent = line;
    renderCardLine();
  }

  function openModal(cfg) {
    var m = el('ind-modal');
    if (!m) return;
    var switched = !state.cfg || state.cfg.symbol !== cfg.symbol;
    state.cfg = cfg;
    // Every open starts on the defaults (Candles + YTD) — a range
    // or type picked on one symbol does not carry over to the
    // next open.
    rangeWeeks = 'ytd'; chartType = 'candles'; srExpanded = false; srHover = false;
    syncTypeUI(); syncRangeUI();
    syncTitle();
    var sub = el('ind-sub');
    if (sub) sub.textContent = (!switched && state.resolvedSub) ? state.resolvedSub : cfg.subBlurb;
    syncModalLabels();
    if (!m.classList.contains('open')) state.lastFocus = document.activeElement;
    m.classList.add('open');
    var closeBtn = el('ind-close');
    if (closeBtn) { try { closeBtn.focus({ preventScroll: true }); } catch (e) { closeBtn.focus(); } }
    var dlg=m.querySelector('.ind-dialog'); if(dlg) dlg.scrollTop=0;
    m.setAttribute('aria-hidden', 'false');
    // Scroll lock (25 Nov 2026, Sunil): the modal used to leave the
    // page scrollable behind it, so swipes chained through to the page
    // and it drifted down invisibly while the chart was open; on tab
    // return Safari restored the drifted spot (chart / heat map).
    // Lock with the iOS-safe pattern — plain overflow:hidden does not
    // stop background scrolling on iOS Safari, which is exactly how
    // this happened. Save the position first, and stash it in
    // sessionStorage too, so a tab evicted while the modal is open
    // still restores the pre-modal spot instead of the drifted one.
    // Guarded on scrollLocked so reopening for another symbol while
    // already open never re-saves (the saved spot stays pre-modal).
    if (!state.scrollLocked) {
      state.savedScrollY = window.scrollY || window.pageYOffset || 0;
      state.scrollLocked = true;
      try { sessionStorage.setItem('ps-desk-scroll-y', String(state.savedScrollY)); } catch (e) {}
      document.body.style.position = 'fixed';
      document.body.style.top = (-state.savedScrollY) + 'px';
      document.body.style.left = '0';
      document.body.style.width = '100%';
    }
    // A different symbol always starts blank: clear the old pill,
    // popup, source "+" and canvas, and invalidate any load still
    // in flight for the old symbol (its response is ignored below).
    // A same-symbol reopen keeps its loaded weeks but still clears
    // the old candle selection/pill so it cannot linger either.
    resetModalVisuals();
    // 5-min desk-live overlay: fetch the current-week candle in
    // parallel with the weekly file, and re-poll every 5 min while
    // the modal is open. A missing/stale file is a silent fallback.
    fetchDeskLive();
    // Skunkworks TA 2.0: fetch the Python trendlines in parallel —
    // but only when Trendlines is on (fetchTaLines skips otherwise;
    // the toggle handler fetches on turn-on, and the file is cached
    // per page load after that). Also a silent fallback.
    fetchTaLines();
    startDeskLiveTimer();
    if (switched) {
      state.resolvedSub = '';
      state.base = null;
      state.progressNote = null;
      state.loadToken++;
      state.weeks = [];
      state.fullWeeks = [];
      state.weekOffset = 0; state.maPrefix = [];
      state.loadedSymbol = '';
      // A new symbol starts on weekly Bollinger with no daily data:
      // the daily file is per-symbol and is fetched on demand.
      bollMode = 'weekly';
      // A new symbol starts on SMA + [20] moving averages, same as Bollinger.
      maType = 'sma'; maPeriods = [20];
      // Reset the sync marker too: draw() only re-runs syncMAUI when
      // the week count changes, so switching between two 267-week
      // files (TSLA -> PLTR) would otherwise leave the period buttons
      // disabled with "this chart has 0" from the switch-time sync
      // that ran on empty weeks.
      maWeeksSynced = -1;
      syncMAUI();
      state.dailyDays = null; state.dailyBoll = null; state.dailyError = null;
      state.dailyLoading = false; state.loadedDailySymbol = '';
      syncBollModeUI();
      syncTitle(); // the title follows this symbol's mode, not the last one's
      loadData();
    } else if (state.weeks.length && state.loadedSymbol === cfg.symbol) {
      // Same symbol, reopened: openModal reset the range to YTD
      // above, but state.weeks still holds the old window (e.g.
      // All, 267 weeks) — re-slice before drawing, or the YTD
      // button is highlighted over the wrong chart. applyRange
      // also rebuilds
      // the daily Bollinger bands for the new window.
      applyRange();
      syncTitle();
      state.drawStart = performance.now();
      draw();
      refreshLiveStatus();
      if (cfg.stock) renderCardLine();
    } else {
      state.weeks = [];
      state.fullWeeks = [];
      loadData();
    }
  }
  function closeModal() {
    var m = el('ind-modal');
    if (!m) return;
    stopPulse();
    stopDeskLiveTimer();
    var wasOpen = m.classList.contains('open');
    m.classList.remove('open');
    m.setAttribute('aria-hidden', 'true');
    if (wasOpen && state.lastFocus && document.contains(state.lastFocus)) {
      try { state.lastFocus.focus({ preventScroll: true }); } catch (e) { state.lastFocus.focus(); }
    }
    state.lastFocus = null;
    var sh = m.querySelector('.ps-share-sheet');
    if (sh) sh.hidden = true;
    var sc = m.querySelector('.ps-share-chip');
    if (sc) sc.setAttribute('aria-expanded', 'false');
    // Unlock and restore the exact pre-modal position (see openModal).
    // Only when this module locked it: a close with no lock (e.g. an
    // Escape keypress with the modal already closed) must not scroll.
    if (state.scrollLocked) {
      state.scrollLocked = false;
      document.body.style.position = '';
      document.body.style.top = '';
      document.body.style.left = '';
      document.body.style.width = '';
      window.scrollTo(0, state.savedScrollY);
    }
  }

  // Desk speed (candidate 7, 16 Dec 2026): per-load weekly-file cache.
  // Every modal open used to re-download the weekly file
  // (cache:'no-store', ~67 KB raw / ~10 KB gz each) — opening TSLA,
  // closing, and opening TSLA again fetched the same bytes twice.
  // The parsed file is now cached in memory, keyed by its full URL
  // (pin included), so each weekly file is fetched once per page
  // load and concurrent opens share the one in-flight promise.
  // PER-LOAD ONLY, deliberately: the weekly file is regenerated by
  // the Desk intraday refresh, so a copy cached across page loads
  // (localStorage / Cache Storage / HTTP cache) would draw a stale
  // candle — the first fetch of a load still uses cache:'no-store',
  // and a fresh page load always refetches. A failed fetch is evicted
  // so the Retry button really retries instead of replaying the
  // rejection. The cached object is never mutated by callers
  // (weeksFromStatic maps it into fresh week objects).
  // Desk review (17 Dec 2026): entries expire after 15 min — the
  // intraday refresh regenerates the file on that cadence, so a
  // long-lived tab reopening a modal must not draw a candle that is
  // a refresh cycle (or more) old. A 200 with no weeks is not
  // cached either: it rejects like a failed fetch (weeksFromStatic
  // would throw on it anyway) and is evicted, so Retry refetches
  // instead of replaying the empty file for the rest of the load.
  var WEEKLY_CACHE_MAX_AGE_MS = 15 * 60 * 1000;
  var weeklyCache = {};
  function fetchWeekly(url) {
    var hit = weeklyCache[url];
    if (hit && Date.now() - hit.at < WEEKLY_CACHE_MAX_AGE_MS) return hit.promise;
    var entry = { at: Date.now(), promise: null };
    entry.promise = fetch(url, { cache: 'no-store' })
      .then(function (res) { if (!res.ok) throw new Error('no static file'); return res.json(); })
      .then(function (data) {
        if (!data || !Array.isArray(data.weeks) || !data.weeks.length) throw new Error('no static weeks');
        return data;
      })
      .catch(function (e) { if (weeklyCache[url] === entry) delete weeklyCache[url]; throw e; });
    weeklyCache[url] = entry;
    return entry.promise;
  }

  // Shipped file ONLY — no browser fetch fallback (see header).
  function loadData() {
    var cfg = state.cfg;
    // Token-guard the async load: a response that arrives after the
    // symbol has changed (slow connection, or a retry for the old
    // symbol) is ignored entirely — it must not draw, must not set
    // the current line, and must not leave the old chart on screen.
    var token = ++state.loadToken;
    state.loading = true;
    setStatus('Loading ' + cfg.symbol + ' weekly candles…');
    var r = el('ind-retry');
    if (r) r.style.display = 'none';
    // fetchWeekly above: first fetch of the load is cache:'no-store'
    // (the weekly file is regenerated by the Desk intraday refresh
    // every 15 min during market hours, like the daily file above,
    // so a copy cached ACROSS loads would draw a stale candle; the
    // ?v= pin only changes on a shape change, not on each
    // regeneration). Reopens within the load reuse the parsed file.
    fetchWeekly(cfg.dataUrl)
      .then(function (data) {
        if (token !== state.loadToken || !state.cfg || state.cfg.symbol !== cfg.symbol) return; // stale response: ignore
        // The modal shows the selected range (default YTD),
        // but the TA-line anchors index the FULL backfilled series.
        // applyRange() records how many weeks were sliced off the
        // front in state.weekOffset so taForSymbol() can shift
        // anchors into displayed-index space (Site Launch blocker,
        // PR #63 review). Without this the anchors point past (or at
        // the wrong place in) the shown array and the sloped lines
        // draw nothing or in the wrong place. The offset is
        // recomputed from the actual file lengths on every load and
        // every range change, so a new week cannot shift the lines.
        var fullWeeks = weeksFromStatic(data);
        state.fullWeeks = fullWeeks;
        state.baseSession = data.baseSession || null;
        state.dataThrough = fileSessionISO(data);
        applyRange();
        state.loadedSymbol = cfg.symbol;
        syncTitle(); /* the year is known only once the file lands */
        syncRangeUI(); /* the file length is known now — disable ranges longer than it */
        syncModalLabels();
        // In-progress marking is not stock-only: indicator files carry
        // inProgress too when their last week is partial (see the
        // current-week-candle branch). Set it here for every symbol,
        // clearing it when the file has none, so a stale value cannot
        // survive a reload. applyStockMeta must not clear it either
        // (17 Nov 2026 fix: it used to null it for indicators, which
        // killed their LIVE tag + live-price paint).
        state.progressNote = (typeof data.inProgress === 'string' && data.inProgress) ? data.inProgress : null;
        applyStockMeta(cfg, data);
        state.drawStart = performance.now();
        // Loading is done: clear the flag BEFORE refreshLive() so
        // refreshLiveStatus() actually runs (it returns early while
        // loading) and the status line shows the LIVE / Market-closed
        // state with its week-close countdown on first open — instead
        // of the old code, which set the status here and then clobbered
        // it with a plain "Tap a candle" line below.
        state.loading = false;
        refreshLive();
        draw();
      })
      .catch(function () {
        if (token !== state.loadToken || !state.cfg || state.cfg.symbol !== cfg.symbol) return; // stale failure: ignore
        // A failed load for the NEW symbol must clear the previous
        // chart, not leave it drawn under the new title.
        state.weeks = [];
        state.fullWeeks = [];
        state.weekOffset = 0; state.maPrefix = [];
        state.loadedSymbol = '';
        state.base = null;
        state.progressNote = null;
        state.resolvedSub = '';
        resetModalVisuals();
        state.loading = false;
        setStatus(cfg.symbol + ' weekly candles could not be loaded. Check your connection and tap Retry — no chart is shown until real data arrives.', true);
        var rr = el('ind-retry');
        if (rr) rr.style.display = 'inline-block';
      });
  }

  // The 31 Dec base line only belongs in the y-range (and on the
  // chart) when the shown window covers the base session. On 6M the
  // window starts months after 31 Dec 2025, and forcing the line in
  // squashes the candles. No base session recorded means the old
  // behaviour (always include it).
  function baseInRange() {
    if (!state.base || typeof state.base.value !== 'number' || !isFinite(state.base.value)) return false;
    if (!state.baseSession || !state.weeks.length) return true;
    var bd = new Date(String(state.baseSession).slice(0, 10) + 'T00:00:00Z');
    if (isNaN(bd.getTime())) return true;
    var first = state.weeks[0].monday, last = state.weeks[state.weeks.length - 1].sunday;
    var f = first instanceof Date ? first : new Date(first);
    var l = last instanceof Date ? last : new Date(last);
    return bd >= f && bd <= l;
  }

  function draw() {
    var canvas = el('ind-canvas');
    if (!canvas || !state.weeks.length) return;
    // Never draw weeks that belong to a different symbol than the
    // one the modal is currently showing.
    if (state.loadedSymbol && state.cfg && state.loadedSymbol !== state.cfg.symbol) return;
    var dpr = window.devicePixelRatio || 1;
    var cssW = canvas.clientWidth || 320;
    /* Short landscape (iPhone landscape, viewport <500px tall, 8 Nov 2026,
       round 3): the dialog is bottom-anchored and only ~227px of the
       280px canvas was visible. A 240px canvas fits fully inside the
       taller dialog (max-height raised to 100vh-24px in screener.html),
       so the whole chart — including the date axis — is visible without
       scrolling. The dialog is already full width (812px), so the chart
       stays wide. */
    var shortLand = window.innerWidth > window.innerHeight && window.innerHeight < 500;
    var cssH = shortLand ? 240 : ((window.innerWidth > window.innerHeight && window.innerHeight >= 600) ? 360 : 280);
    canvas.width = Math.round(cssW * dpr);
    canvas.height = Math.round(cssH * dpr);
    canvas.style.height = cssH + 'px';
    var ctx = canvas.getContext('2d');
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, cssW, cssH);
    // The Range control picks the shown window, so viewStart is
    // always 0 (the Zoom toggle is gone). Computations that need
    // history (moving averages and weekly Bollinger) still use the
    // full series, then are sliced to the shown window.
    var viewStart = 0, viewWeeks = state.weeks;
    var hasVol = ENH.volume && viewWeeks.some(function (w) { return typeof w.volume === 'number' && w.volume > 0; });
    // Short landscape phone (844x390): both panes shrink to 40px so
    // the price plot keeps ~104px instead of ~72px when Volume and
    // RSI are both on.
    var volH = hasVol ? (shortLand ? 40 : 56) : 0;
    // RSI strip (Dec 2026): same pane as volume, stacked below
    // it when both are on. The strip is NOT part of the price plot,
    // so it takes its own height out of plotH like the volume pane.
    var rsiH = ENH.rsi ? (shortLand ? 40 : 56) : 0;
    var enhLabelYs = [];
    pendingTags = [];
    liveObstacle = null;
    // Right margin 24, not 8: the in-progress last candle sits at the
    // far right of the plot, and its live dashed outline extends 5px
    // past the body on each side. With an 8px margin the outline ran
    // to the canvas edge and read as clipped; 24px leaves it (and the
    // LIVE tag) visibly clear of the edge.
    var padL = 62, padR = 24, padT = 10, padB = 30;
    var plotW = cssW - padL - padR, plotH = cssH - padT - padB - (volH ? volH + 8 : 0) - (rsiH ? rsiH + 8 : 0);
    // Right-edge price labels (MA end tag, trendline ends, baseline)
    // clamp to the bottom of the PRICE plot, not the canvas — the
    // panes below the plot are not label space, and the old
    // cssH - padB - 4 clamp let labels drift into the volume pane
    // and the RSI strip on a short landscape phone. Identical to the
    // old clamp when no pane is on (plotH is then cssH - padT - padB).
    var labelMaxY = padT + plotH - 4;
    var volTop = padT + plotH + 8;
    var rsiTop = volTop + (volH ? volH + 8 : 0);
    // Display copy: the shown weeks with the in-progress last week
    // extended to the live price (display only — the shipped week is
    // never mutated). When not live, dw is exactly viewWeeks.
    var dw = viewWeeks.slice();
    // Monday-candle append (16 Nov 2026): on the first trading day of
    // the week the shipped file still ends at last week, so the new
    // week's candle comes from desk-live (display only — the shipped
    // weeks are never mutated). The patch lines below then run on the
    // appended week exactly as they would on a shipped current week.
    var nw = deskLiveNewWeek(viewWeeks, state.deskLive);
    if (nw) dw.push(nw);
    // 5-min desk-live overlay first (fresh + monday-matching only),
    // then the live-price close patch on top, as before.
    if (dw.length) dw[dw.length - 1] = deskLiveWeekFor(dw[dw.length - 1]);
    if (state.liveOn && isInProgress() && typeof state.livePrice === 'number' && isFinite(state.livePrice) && dw.length) {
      dw[dw.length - 1] = liveWeekFor(dw[dw.length - 1], state.livePrice);
    }
    var lo = Infinity, hi = -Infinity;
    dw.forEach(function (w) { lo = Math.min(lo, w.low); hi = Math.max(hi, w.high); });
    if (baseInRange()) {
      lo = Math.min(lo, state.base.value); hi = Math.max(hi, state.base.value);
    }
    // Skunkworks TA 2.0: keep every shown trendline inside the y-range,
    // the same way Bollinger bands extend it below. Levels are prices;
    // sloped lines are valued at the first and last shown shipped
    // index (one past the end, to cover the appended desk-live week) —
    // but only from the line's anchor forward: valuing it before the
    // anchor extrapolates the trend into history where it never
    // existed, and on a backfilled 200+ week file that blows the
    // y-range out (a pre-backfill fixture's anchor shifted 217 weeks
    // in valued gold at $11,710 at index 0) and squashes the candles.
    var ta = taForSymbol();
    if (ta) {
      ta.levels.forEach(function (lv) { if (typeof lv.price === 'number' && isFinite(lv.price)) { lo = Math.min(lo, lv.price); hi = Math.max(hi, lv.price); } });
      ta.sloped.forEach(function (ln) {
        var first = viewStart;
        if (Array.isArray(ln.anchor) && typeof ln.anchor[0] === 'number') first = Math.max(viewStart, ln.anchor[0]);
        [first, viewStart + viewWeeks.length].forEach(function (si) {
          var v = taSlopedValue(ln, si);
          if (v != null && isFinite(v)) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
        });
      });
    }
    var fullBands = null;
    if (ENH.boll) {
      if (bollMode === 'daily' && state.dailyBoll) fullBands = state.dailyBoll;
      // Weekly bands are computed on the full shipped series (the
      // pre-range prefix plus the shown window), then sliced to the
      // shown window, like the MA — computing them on the shown
      // window alone leaves the first 19 weeks unbanded on 6M.
      else {
        var bollSrc = (state.maPrefix || []).concat(state.weeks);
        var bollAll = enhBoll(bollSrc);
        var bollPre = state.maPrefix ? state.maPrefix.length : 0;
        fullBands = { sma: bollAll.sma.slice(bollPre), up: bollAll.up.slice(bollPre), lo: bollAll.lo.slice(bollPre) };
      }
    }
    var bands = fullBands ? { sma: fullBands.sma.slice(viewStart), up: fullBands.up.slice(viewStart), lo: fullBands.lo.slice(viewStart) } : null;
    // Test hook: band coverage of the shown window (length + first
    // non-null index), so the headless test can assert the bands
    // start at the first shown week at any range.
    state.bollDrawn = null;
    if (bands) {
      var bollFirst = -1;
      for (var bbi = 0; bbi < bands.up.length; bbi++) { if (bands.up[bbi] != null) { bollFirst = bbi; break; } }
      state.bollDrawn = { len: bands.up.length, first: bollFirst };
    }
    if (bands) {
      bands.up.forEach(function (v) { if (v != null) hi = Math.max(hi, v); });
      bands.lo.forEach(function (v) { if (v != null) lo = Math.min(lo, v); });
    }
    // Weekly moving averages (multiple periods at once): each
    // selected period is computed on the full shipped series (the
    // pre-range prefix plus the shown window), then sliced to the
    // shown window, so MA 50/200 have their history and the lines
    // stay continuous at any range. Refresh the 50/200-week
    // disabled state once a symbol's weeks have loaded (the
    // switch-time sync ran on empty).
    var maHave = (state.maPrefix ? state.maPrefix.length : 0) + state.weeks.length;
    if (maHave !== maWeeksSynced) { maWeeksSynced = maHave; syncMAUI(); }
    var maSeries = [];
    if (ENH.ma) {
      var maSrc = (state.maPrefix || []).concat(state.weeks);
      var maPre = (state.maPrefix ? state.maPrefix.length : 0) + viewStart;
      maPeriods.slice().sort(function (a, b) { return a - b; }).forEach(function (period) {
        maSeries.push({ period: period, values: enhMA(maSrc, maType, period).slice(maPre) });
      });
    }
    // Test hook: MA coverage of the shown window. len/first/last/
    // period/type describe the FIRST selected period (backward
    // compatible with the single-select hook); periods + lasts
    // carry every selected period and its last value. MA on with
    // zero selected: period null, periods [], lasts [].
    state.maDrawn = null;
    if (ENH.ma) {
      var maLasts = maSeries.map(function (ser) {
        var lv = null;
        ser.values.forEach(function (v) { if (v != null) lv = v; });
        return lv == null ? null : Math.round(lv * 10000) / 10000;
      });
      if (maSeries.length) {
        var ma0 = maSeries[0].values, maFirst = -1;
        for (var mii = 0; mii < ma0.length; mii++) { if (ma0[mii] != null) { maFirst = mii; break; } }
        state.maDrawn = { len: ma0.length, first: maFirst, last: maLasts[0], period: maSeries[0].period, type: maType, periods: maSeries.map(function (ser) { return ser.period; }), lasts: maLasts };
      } else {
        state.maDrawn = { len: 0, first: -1, last: null, period: null, type: maType, periods: [], lasts: [] };
      }
    }
    maSeries.forEach(function (ser) {
      ser.values.forEach(function (v) { if (v != null) { lo = Math.min(lo, v); hi = Math.max(hi, v); } });
    });
    // RSI (14): computed on the full shipped series (the pre-range
    // prefix plus the shown window), then sliced to the shown window,
    // like the MA — a 6M window still shows real RSI, not a re-seeded
    // one. RSI lives on its own 0–100 strip below the plot, so it
    // never touches the price y-range above.
    var fullRSI = null;
    if (ENH.rsi) fullRSI = enhRSI((state.maPrefix || []).concat(state.weeks), 14);
    var rsi = fullRSI ? fullRSI.slice((state.maPrefix ? state.maPrefix.length : 0) + viewStart) : null;
    // Kept on state so a tap can read the selected week's RSI for
    // the pill (the tap handler runs before the redraw that follows
    // it, so it reads the values from the last draw — they only
    // change on a range or symbol change, which redraws).
    state.rsiValues = rsi || null;
    // Test hook: strip coverage of the shown window (length, first
    // non-null index, last value), so the headless test can assert
    // the strip starts at the first computable week and matches an
    // independent RSI calculation.
    state.rsiDrawn = null;
    if (rsi) {
      var rsiFirst = -1, rsiLast = null;
      for (var rii = 0; rii < rsi.length; rii++) { if (rsi[rii] != null) { if (rsiFirst < 0) rsiFirst = rii; rsiLast = rsi[rii]; } }
      state.rsiDrawn = { len: rsi.length, first: rsiFirst, last: rsiLast == null ? null : Math.round(rsiLast * 100) / 100, top: rsiTop, h: rsiH };
    }
    var span = hi - lo || 1;
    lo -= span * 0.05; hi += span * 0.05;
    var fmt = state.cfg.format;
    if (state.cfg && state.cfg.stock) {
      ctx.font = axisFont(11);
      var axisW = Math.max(ctx.measureText(fmt(lo)).width, ctx.measureText(fmt(hi)).width);
      padL = Math.max(62, Math.ceil(axisW) + 8);
      plotW = cssW - padL - padR;
    }
    function y(v) { return padT + (hi - v) / (hi - lo) * plotH; }
    ctx.font = axisFont(11);
    ctx.fillStyle = axisColor();
    ctx.strokeStyle = psC('rgba(255,255,255,0.08)','rgba(15,23,42,.10)');
    for (var g = 0; g <= 4; g++) {
      var v = lo + (hi - lo) * g / 4;
      var yy = y(v);
      ctx.beginPath(); ctx.moveTo(padL, yy); ctx.lineTo(cssW - padR, yy); ctx.stroke();
      ctx.fillText(fmt(v), 4, yy + 4);
    }
    var n = dw.length;
    var slot = plotW / n;
    var bw = Math.max(2, Math.min(14, slot * 0.6));
    var seenMonths = {};
    // X labels are one per month; with 200+ weeks they would land
    // ~5px apart and smear into each other, so a label too close to
    // the previous drawn one is skipped (same idea as the comparison
    // chart's collision rule). The month is still recorded as seen.
    var lastLabX = -1e9;
    // Draw-in: candles grow body-first over ~450ms from drawStart
    // (open, fresh load, or the moment the chart goes live). Reduced
    // motion draws instantly. The live candle never grows: it is
    // already moving with the price.
    var reducedM = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
    var prog = reducedM || !state.drawStart ? 1 : Math.min(1, (performance.now() - state.drawStart) / 450);
    // Line mode (Dec 2026, Spaces parity): one polyline through the
    // weekly closes, cyan like the current-price line. No wicks,
    // bodies, grow animation or LIVE outline — the last point is the
    // live price when live, and the dashed current line still shows
    // it. The selected week gets a ring on its close; the pill still
    // shows that week's OHLC. state.lineDrawn is the test hook: the
    // polyline points in Line mode, null in Candles mode.
    state.lineDrawn = null;
    if (chartType === 'line') {
      var linePts = [];
      ctx.save();
      ctx.strokeStyle = psC('#22d3ee', '#0891b2'); ctx.lineWidth = 2; ctx.lineJoin = 'round';
      ctx.beginPath();
      var lineStarted = false;
      dw.forEach(function (w, i) {
        var cx = padL + slot * i + slot / 2, yy = y(w.close);
        linePts.push([cx, yy]);
        if (!lineStarted) { ctx.moveTo(cx, yy); lineStarted = true; } else ctx.lineTo(cx, yy);
      });
      ctx.stroke();
      ctx.restore();
      if (state.selected >= 0 && state.selected < dw.length) {
        var sx = padL + slot * state.selected + slot / 2;
        ctx.save(); ctx.strokeStyle = psC('#ffffff', '#0f172a'); ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(sx, y(dw[state.selected].close), 6, 0, 2 * Math.PI); ctx.stroke(); ctx.restore();
      }
      state.lineDrawn = { points: linePts };
    } else {
      dw.forEach(function (w, i) {
        var cx = padL + slot * i + slot / 2;
        var up = w.close >= w.open;
        var col = up ? '#22c55e' : '#ef4444';
        ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.moveTo(cx, y(w.high)); ctx.lineTo(cx, y(w.low)); ctx.stroke();
        var top = y(Math.max(w.open, w.close)), bot = y(Math.min(w.open, w.close));
        var isLiveCandle = state.liveOn && isInProgress() && i === n - 1 && weekCoversToday(w);
        var grow = (reducedM || isLiveCandle) ? 1 : Math.max(0, Math.min(1, prog * n - i));
        var mid = (top + bot) / 2, half = (bot - top) / 2 * grow;
        ctx.fillRect(cx - bw / 2, mid - half, bw, Math.max(1, half * 2));
        if (isLiveCandle) {
          // Dashed outline + LIVE tag on the live candle only. The
          // pulsing dot sits to the LEFT of the LIVE text (dot, gap,
          // text — centred on the candle), not on top of it: the old
          // code drew the dot at the candle centre, where it covered
          // the V in LIVE.
          ctx.save();
          ctx.strokeStyle = '#22d3ee'; ctx.lineWidth = 1.5; ctx.setLineDash([4, 4]);
          ctx.strokeRect(cx - bw / 2 - 5, y(w.high) - 8, bw + 10, y(w.low) - y(w.high) + 16);
          ctx.setLineDash([]);
          var pulse = reducedM ? 0 : (0.5 + 0.5 * Math.sin(Date.now() / 300));
          ctx.globalAlpha = 0.35 + 0.65 * pulse;
          ctx.fillStyle = '#22c55e';
          ctx.beginPath(); ctx.arc(cx - 17, y(w.high) - 24, 5, 0, 2 * Math.PI); ctx.fill();
          ctx.globalAlpha = 1;
          ctx.font = 'bold 11px -apple-system, system-ui, sans-serif';
          ctx.fillStyle = '#22c55e';
          ctx.fillText('LIVE', cx - 8, y(w.high) - 20);
          liveObstacle = { left: cx - 24, right: cx + 24, top: y(w.high) - 32, bottom: y(w.high) - 14 };
          ctx.restore();
        }
        if (i === state.selected) {
          ctx.strokeStyle = psC('#ffffff','#0f172a'); ctx.lineWidth = 1.5;
          ctx.strokeRect(cx - bw / 2 - 3, y(w.high) - 3, bw + 6, y(w.low) - y(w.high) + 6);
        }
      });
    }
    // Month labels: one per month, in both modes. On long ranges
    // (2Y/All) the months would smear into each other and read with
    // no year ("Nov Aug Mar Oct May Dec Jul Feb Sep"), so ticks are
    // chosen by calendar month instead of week index: every month
    // start is a candidate, every January is always labelled with
    // its year, and the other months fill in only where their label
    // does not overlap a neighbour — week-index stepping skipped
    // most Januaries, so their year never showed. Positions are the
    // clamped label boxes, so edge labels cannot collide either.
    var longRange = rangeWeeks >= 104;
    var tickLabs = null;
    if (longRange) {
      ctx.font = axisFont(10);
      var monNames = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
      var starts = [];
      var lastKey = null;
      dw.forEach(function (w, i) {
        var thu = new Date(w.monday.getTime() + 3 * 86400000);
        var key = thu.getUTCFullYear() + '-' + thu.getUTCMonth();
        if (key !== lastKey) {
          var lab = monNames[thu.getUTCMonth()];
          if (thu.getUTCMonth() === 0) lab += ' ' + thu.getUTCFullYear();
          var cx0 = padL + slot * i + slot / 2;
          var tw0 = ctx.measureText(lab).width;
          // No left floor: the y-axis labels sit above the plot
          // bottom (padB), so the x-label row is free left of padL.
          // Flooring at padL pushed the first label right into its
          // neighbour (Jan 2022 into Jan 2023 at 390px All); the
          // right clamp stays, and 2px keeps labels on-canvas.
          starts.push({ i: i, thu: thu, lab: lab, lx: Math.max(2, Math.min(cx0 - tw0 / 2, cssW - padR - tw0)), tw: tw0 });
          lastKey = key;
        }
      });
      var picked = [];
      starts.forEach(function (s) { if (s.thu.getUTCMonth() === 0) picked.push(s); });
      starts.forEach(function (s) {
        if (s.thu.getUTCMonth() === 0) return;
        var clear = picked.every(function (t) { return s.lx >= t.lx + t.tw + 4 || t.lx >= s.lx + s.tw + 4; });
        if (clear) picked.push(s);
      });
      picked.sort(function (a, b) { return a.i - b.i; });
      tickLabs = {};
      picked.forEach(function (s) { tickLabs[s.i] = { text: s.lab, x: s.lx, w: s.tw }; });
    }
    var axisLabs = [];
    dw.forEach(function (w, i) {
      var cx = padL + slot * i + slot / 2;
      var thu = new Date(w.monday.getTime() + 3 * 86400000);
      var mkey = thu.getUTCFullYear() + '-' + thu.getUTCMonth();
      var monName = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][thu.getUTCMonth()];
      ctx.fillStyle = axisColor();
      ctx.font = axisFont(10);
      if (longRange) {
        var tl = tickLabs[i];
        if (!tl) return;
        ctx.fillText(tl.text, tl.x, cssH - 10);
        axisLabs.push(tl);
      } else if (!seenMonths[mkey]) {
        seenMonths[mkey] = true;
        var labW = ctx.measureText(monName).width;
        var lx2 = Math.max(padL, Math.min(cx - labW / 2, cssW - padR - labW));
        if (lx2 >= lastLabX + labW + 6) { ctx.fillText(monName, lx2, cssH - 10); lastLabX = lx2; axisLabs.push({ text: monName, x: lx2, w: labW }); }
      }
      ctx.font = axisFont(11);
    });
    state.axisLabels = axisLabs;
    // Enhancements, drawn over the candles: Bollinger bands (mockup 3).
    // Bands are computed on the shipped weeks only, so index the last
    // shipped shown week — not n - 1, which is the appended desk-live
    // week on the first trading day (it has no band value).
    if (bands && bands.up[viewWeeks.length - 1] != null) {
      ctx.save();
      ctx.fillStyle = 'rgba(196,181,253,0.10)';
      ctx.beginPath();
      var started = false;
      viewWeeks.forEach(function (w, i) {
        if (bands.up[i] == null) return;
        var x = padL + slot * i + slot / 2;
        if (!started) { ctx.moveTo(x, y(bands.up[i])); started = true; } else ctx.lineTo(x, y(bands.up[i]));
      });
      for (var bi = n - 1; bi >= 0; bi--) { if (bands.lo[bi] == null) continue; ctx.lineTo(padL + slot * bi + slot / 2, y(bands.lo[bi])); }
      ctx.closePath(); ctx.fill();
      function bandLine(arr) {
        ctx.beginPath(); var st = false;
        viewWeeks.forEach(function (w, i) {
          if (arr[i] == null) return;
          var x = padL + slot * i + slot / 2;
          if (!st) { ctx.moveTo(x, y(arr[i])); st = true; } else ctx.lineTo(x, y(arr[i]));
        });
        ctx.stroke();
      }
      ctx.strokeStyle = psC('#c4b5fd','#7c3aed'); ctx.lineWidth = 1.4;
      bandLine(bands.up); bandLine(bands.lo);
      ctx.strokeStyle = psC('#facc15','#ca8a04'); ctx.setLineDash([5, 4]);
      bandLine(bands.sma);
      ctx.restore();
    }
    // Weekly moving averages (skunkworks TA 2.0): SMA/EMA over the
    // shipped weekly closes, one line per selected period, drawn
    // on the shown window, each in its period colour (maColour)
    // with an end tag naming the period ("20 $x") so simultaneous
    // lines stay identifiable; tags nudge apart via enhLabelYs.
    // The last point is the last shipped shown week — the
    // in-progress week's live price is never a close, so the lines
    // never wiggle with the live tick.
    maSeries.forEach(function (ser) {
      var ma = ser.values, maLast = -1;
      for (var mai = viewWeeks.length - 1; mai >= 0; mai--) { if (ma[mai] != null) { maLast = mai; break; } }
      if (maLast < 0) return;
      var col = maColour(ser.period);
      ctx.save();
      ctx.strokeStyle = col; ctx.lineWidth = 1.8;
      ctx.beginPath();
      var maStarted = false;
      viewWeeks.forEach(function (w, i) {
        if (ma[i] == null) return;
        var x = padL + slot * i + slot / 2;
        if (!maStarted) { ctx.moveTo(x, y(ma[i])); maStarted = true; } else ctx.lineTo(x, y(ma[i]));
      });
      ctx.stroke();
      var maLab = (ser.period === 200 ? '200W' : ser.period) + ' ' + fmt(ma[maLast]); // Dwight item 15: the Desk 200 is a 200-WEEK MA — label it 200W like the BTC chart's 200W MA, never a bare 200 that reads as 200-day
      ctx.font = 'bold 11px -apple-system, system-ui, sans-serif';
      var maTw = ctx.measureText(maLab).width;
      var maBx = Math.max(padL + 4, padL + slot * maLast + slot / 2 - maTw - 12), maBy = y(ma[maLast]) - 8; /* item 8: same left clamp for the MA tag */
      if (maBy < 14) maBy = y(ma[maLast]) + 16;
      queueRightTag(ctx, { want: maBy, x: maBx, w: maTw, text: maLab, color: col, bg: psC('#0b1226', '#f1f5f9'), font: 'bold 11px -apple-system, system-ui, sans-serif', boxTop: 11, boxH: 16 });
      ctx.restore();
    });
    // Skunkworks TA 2.0: Python Stage 3a trendlines, drawn on the same
    // patched candle set (dw) the modal uses. Shipped index of dw
    // position i is viewStart + i, so the line maths works at any
    // range and over the appended desk-live week. Support green, resistance
    // red — the same colours as the candles, in both themes.
    // Test hook (PR #63 review): record what was actually drawn, so
    // the headless drawing test can assert each sloped line has points
    // inside the canvas and the end labels land on the right values.
    // state.taDrawn is null when Trendlines is off or there is no TA
    // entry for this symbol.
    state.taDrawn = null;
    var srItems = [];
    var ref = viewWeeks.length ? viewWeeks[viewWeeks.length - 1].close : NaN;
    if (ta) {
      var drawnSloped = [], drawnLevels = [];
      ta.levels.forEach(function (lv) {
        if (typeof lv.price !== 'number' || !isFinite(lv.price)) return;
        var lvType = taClassifySide(lv.price, ref, lv.type);
        drawnLevels.push({ price: lv.price, type: lvType });
        var col = lvType === 'support' ? '#22c55e' : '#ef4444';
        ctx.save(); ctx.strokeStyle = col; ctx.lineWidth = 1.5; ctx.setLineDash([6, 4]);
        ctx.beginPath(); ctx.moveTo(padL, y(lv.price)); ctx.lineTo(cssW - padR, y(lv.price)); ctx.stroke(); ctx.restore();
        var lvExact = (lvType === 'support' ? 'S ' : 'R ') + fmt(lv.price);
        srItems.push({ y: y(lv.price), price: lv.price, kind: lvType, col: col, exact: lvExact, short: (lvType === 'support' ? 'S ' : 'R ') + srShort(lv.price, fmt(lv.price)) });
      });
      ta.sloped.forEach(function (ln) {
        var endV = taSlopedValue(ln, viewStart + n - 1);
        var lnType = taClassifySide(endV, ref, ln.type);
        var col = lnType === 'support' ? '#22c55e' : '#ef4444';
        ctx.save();
        ctx.strokeStyle = col; ctx.lineWidth = 1.5; ctx.setLineDash([6, 4]);
        ctx.beginPath();
        var started = false;
        var pts = [];
        var i0 = 0;
        if (Array.isArray(ln.anchor) && typeof ln.anchor[0] === 'number') i0 = Math.max(0, ln.anchor[0] - viewStart);
        for (var i = i0; i < n; i++) {
          var v = taSlopedValue(ln, viewStart + i);
          if (v == null || !isFinite(v)) continue;
          var xx = padL + slot * i + slot / 2, yy = y(v);
          pts.push([xx, yy]);
          if (!started) { ctx.moveTo(xx, yy); started = true; } else ctx.lineTo(xx, yy);
        }
        ctx.stroke();
        ctx.setLineDash([]);
        if (endV != null && isFinite(endV)) {
          var slExact = (lnType === 'support' ? 'S ' : 'R ') + fmt(endV);
          srItems.push({ y: y(endV), price: endV, kind: lnType, col: col, exact: slExact, short: (lnType === 'support' ? 'S ' : 'R ') + srShort(endV, fmt(endV)) });
        }
        ctx.restore();
        drawnSloped.push({ type: lnType, points: pts, endValue: (endV != null && isFinite(endV)) ? endV : null, anchor: Array.isArray(ln.anchor) ? ln.anchor.slice() : null });
      });
      state.taDrawn = { symbol: state.cfg ? state.cfg.symbol : '', cssW: cssW, cssH: cssH, weeks: state.weeks.length, drawnWeeks: n, sloped: drawnSloped, levels: drawnLevels, labelYs: enhLabelYs.slice() };
    }
    // Mockup 1 volume pane (under the price plot, same x slots).
    if (hasVol) {
      var maxVol = 0, volSum = 0, volCnt = 0;
      viewWeeks.forEach(function (w) { if (typeof w.volume === 'number' && w.volume > 0) { maxVol = Math.max(maxVol, w.volume); volSum += w.volume; volCnt++; } });
      var avgVol = volCnt ? volSum / volCnt : 0;
      viewWeeks.forEach(function (w, i) {
        if (!(typeof w.volume === 'number' && w.volume > 0)) return;
        var cx = padL + slot * i + slot / 2;
        var bh = maxVol > 0 ? w.volume / maxVol * volH : 0;
        ctx.save(); ctx.globalAlpha = 0.55; ctx.fillStyle = w.close >= w.open ? psC('#22c55e','#15803d') : psC('#ef4444','#b91c1c');
        ctx.fillRect(cx - bw / 2, volTop + volH - bh, bw, bh); ctx.restore();
      });
      if (volCnt >= 2 && avgVol > 0 && maxVol > 0) { /* Batch B bug 6: a one-point 'average' is just that point */
        ctx.save(); ctx.strokeStyle = psC('#94a3b8','#475569'); ctx.setLineDash([4, 3]);
        ctx.beginPath(); ctx.moveTo(padL, volTop + volH - avgVol / maxVol * volH); ctx.lineTo(cssW - padR, volTop + volH - avgVol / maxVol * volH); ctx.stroke(); ctx.restore();
      }
      ctx.fillStyle = psC('#94a3b8','#475569'); ctx.font = '10px -apple-system, system-ui, sans-serif';
      ctx.fillText('Vol', 4, volTop + 10);
    }
    // RSI strip (Dec 2026): 0–100 scale, 30/70 bands dashed, a
    // faint 50 line. "Full send" treatment (Sunil, 11 Dec 2026,
    // chosen from mockups): smooth curve stroked with a vertical
    // zone gradient (orange at/above 70, cyan through the middle,
    // green at/below 30), zone-tinted gradient fill under it, a
    // soft glow, faint shaded overbought/oversold zones, white
    // dots where the line crosses a band, and a zone-coloured
    // value chip at the right end. The line breaks at nulls (the
    // first 14 weeks have no RSI yet) instead of joining across
    // them. Labels sit at the strip's right edge so they cannot
    // collide with the 'RSI' label at the left.
    if (ENH.rsi && rsi) {
      var ry = function (v) { return rsiTop + (100 - v) / 100 * rsiH; };
      var rsiDark = psC(true, false);
      var rsiOrange = rsiDark ? '#f97316' : '#ea580c';
      var rsiCyan = rsiDark ? '#22d3ee' : '#0891b2';
      var rsiGreen = rsiDark ? '#34d399' : '#059669';
      var rsiZone = function (v) { return v >= 70 ? rsiOrange : v <= 30 ? rsiGreen : rsiCyan; };
      // Points split into segments at nulls, so the fill and the
      // smooth curve break exactly where the old polyline did.
      var rsiSegs = [], rsiSeg = null, rsiLastPt = null;
      viewWeeks.forEach(function (w, i) {
        var v = rsi[i];
        if (v == null) { rsiSeg = null; return; }
        if (!rsiSeg) { rsiSeg = []; rsiSegs.push(rsiSeg); }
        var pt = { x: padL + slot * i + slot / 2, y: ry(v), v: v };
        rsiSeg.push(pt);
        rsiLastPt = pt;
      });
      var rsiPath = function (seg) {
        ctx.beginPath();
        ctx.moveTo(seg[0].x, seg[0].y);
        for (var i = 1; i < seg.length - 1; i++) {
          ctx.quadraticCurveTo(seg[i].x, seg[i].y,
            (seg[i].x + seg[i + 1].x) / 2, (seg[i].y + seg[i + 1].y) / 2);
        }
        if (seg.length > 1) ctx.lineTo(seg[seg.length - 1].x, seg[seg.length - 1].y);
      };
      ctx.save();
      ctx.font = '10px -apple-system, system-ui, sans-serif';
      // Shaded zones first, under everything else in the strip.
      ctx.fillStyle = rsiDark ? 'rgba(249,115,22,0.08)' : 'rgba(234,88,12,0.10)';
      ctx.fillRect(padL, ry(100), plotW, ry(70) - ry(100));
      ctx.fillStyle = rsiDark ? 'rgba(52,211,153,0.08)' : 'rgba(5,150,105,0.10)';
      ctx.fillRect(padL, ry(30), plotW, ry(0) - ry(30));
      [70, 30].forEach(function (lv) {
        ctx.strokeStyle = psC('rgba(255,255,255,0.18)','rgba(15,23,42,.25)');
        ctx.setLineDash([4, 3]);
        ctx.beginPath(); ctx.moveTo(padL, ry(lv)); ctx.lineTo(cssW - padR, ry(lv)); ctx.stroke();
        ctx.setLineDash([]);
      });
      ctx.strokeStyle = psC('rgba(255,255,255,0.08)','rgba(15,23,42,.10)');
      ctx.beginPath(); ctx.moveTo(padL, ry(50)); ctx.lineTo(cssW - padR, ry(50)); ctx.stroke();
      // Zone-tinted gradient fill under the curve.
      var rsiFill = ctx.createLinearGradient(0, ry(100), 0, ry(0));
      if (rsiDark) {
        rsiFill.addColorStop(0, 'rgba(249,115,22,0.30)');
        rsiFill.addColorStop(0.30, 'rgba(249,115,22,0.10)');
        rsiFill.addColorStop(0.38, 'rgba(34,211,238,0.22)');
        rsiFill.addColorStop(0.62, 'rgba(34,211,238,0.10)');
        rsiFill.addColorStop(0.70, 'rgba(52,211,153,0.12)');
        rsiFill.addColorStop(1, 'rgba(52,211,153,0.26)');
      } else {
        rsiFill.addColorStop(0, 'rgba(234,88,12,0.24)');
        rsiFill.addColorStop(0.30, 'rgba(234,88,12,0.08)');
        rsiFill.addColorStop(0.38, 'rgba(8,145,178,0.18)');
        rsiFill.addColorStop(0.62, 'rgba(8,145,178,0.08)');
        rsiFill.addColorStop(0.70, 'rgba(5,150,105,0.10)');
        rsiFill.addColorStop(1, 'rgba(5,150,105,0.22)');
      }
      rsiSegs.forEach(function (seg) {
        if (seg.length < 2) return;
        rsiPath(seg);
        ctx.lineTo(seg[seg.length - 1].x, ry(0));
        ctx.lineTo(seg[0].x, ry(0));
        ctx.closePath();
        ctx.fillStyle = rsiFill;
        ctx.fill();
      });
      // The line itself: vertical zone gradient + soft glow.
      var rsiStroke = ctx.createLinearGradient(0, ry(100), 0, ry(0));
      rsiStroke.addColorStop(0, rsiOrange);
      rsiStroke.addColorStop(0.30, rsiOrange);
      rsiStroke.addColorStop(0.38, rsiCyan);
      rsiStroke.addColorStop(0.62, rsiCyan);
      rsiStroke.addColorStop(0.70, rsiGreen);
      rsiStroke.addColorStop(1, rsiGreen);
      ctx.strokeStyle = rsiStroke; ctx.lineWidth = 2; ctx.lineJoin = 'round'; ctx.lineCap = 'round';
      ctx.shadowColor = rsiDark ? 'rgba(34,211,238,0.55)' : 'rgba(8,145,178,0.40)';
      ctx.shadowBlur = rsiDark ? 7 : 4;
      rsiSegs.forEach(function (seg) { rsiPath(seg); ctx.stroke(); });
      ctx.shadowBlur = 0;
      // White dots where the line crosses the 30/70 bands.
      rsiSegs.forEach(function (seg) {
        for (var i = 1; i < seg.length; i++) {
          [30, 70].forEach(function (band) {
            var a = seg[i - 1].v - band, b = seg[i].v - band;
            if ((a < 0 && b >= 0) || (a > 0 && b <= 0)) {
              var t = a / (a - b);
              var cxp = seg[i - 1].x + t * (seg[i].x - seg[i - 1].x);
              ctx.beginPath(); ctx.arc(cxp, ry(band), 3, 0, 2 * Math.PI);
              ctx.fillStyle = '#ffffff'; ctx.fill();
              ctx.lineWidth = 1.5; ctx.strokeStyle = psC('#070b18','#0f172a'); ctx.stroke();
            }
          });
        }
      });
      // Selected-week marker: the tap that opens the pill extends a
      // marker down into the strip — a vertical line at the selected
      // slot, with a ring on the RSI line at that week's value.
      if (state.selected >= 0 && state.selected < rsi.length) {
        var sx = padL + slot * state.selected + slot / 2;
        ctx.save();
        ctx.strokeStyle = psC('#ffffff','#0f172a'); ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.moveTo(sx, rsiTop); ctx.lineTo(sx, rsiTop + rsiH); ctx.stroke();
        if (rsi[state.selected] != null) {
          ctx.lineWidth = 2;
          ctx.beginPath(); ctx.arc(sx, ry(rsi[state.selected]), 5, 0, 2 * Math.PI); ctx.stroke();
        }
        ctx.restore();
      }
      // End dot + value chip: the chip sits just left of the dot,
      // clamped clear of the 30/70 band labels at the right edge,
      // so it never covers them (they are drawn after it anyway).
      if (rsiLastPt) {
        ctx.beginPath(); ctx.arc(rsiLastPt.x, rsiLastPt.y, 3.5, 0, 2 * Math.PI);
        ctx.fillStyle = rsiZone(rsiLastPt.v); ctx.fill();
        ctx.lineWidth = 1.5; ctx.strokeStyle = psC('#070b18','#ffffff'); ctx.stroke();
        var chipLab = rsiLastPt.v.toFixed(1);
        ctx.font = '700 10.5px -apple-system, system-ui, sans-serif';
        var chipW = ctx.measureText(chipLab).width + 10;
        var chipRight = Math.min(rsiLastPt.x - 7, cssW - padR - 19);
        var chipX = Math.max(padL + 2, chipRight - chipW);
        var chipY = Math.max(rsiTop + 1, Math.min(rsiLastPt.y - 8, rsiTop + rsiH - 17));
        ctx.beginPath();
        if (ctx.roundRect) ctx.roundRect(chipX, chipY, chipW, 16, 8);
        else ctx.rect(chipX, chipY, chipW, 16);
        ctx.fillStyle = rsiZone(rsiLastPt.v); ctx.fill();
        ctx.fillStyle = rsiDark ? '#070b18' : '#ffffff';
        ctx.textAlign = 'center';
        ctx.fillText(chipLab, chipX + chipW / 2, chipY + 11.5);
        ctx.textAlign = 'left';
        ctx.font = '10px -apple-system, system-ui, sans-serif';
      }
      // Band labels go on LAST, each backed by a chip in the canvas
      // background colour — the RSI line runs at the strip's right
      // edge too, and on IBIT 6M (RSI ~26.5) it struck straight
      // through the "30". The chip puts the line behind the digits.
      [70, 30].forEach(function (lv) {
        var lab = String(lv);
        var lw = ctx.measureText(lab).width;
        var lx = cssW - padR - 12, ly = ry(lv) + 3;
        ctx.fillStyle = psC('#0b1226','#f1f5f9');
        ctx.fillRect(lx - 3, ly - 10, lw + 6, 14);
        ctx.fillStyle = psC('#94a3b8','#475569');
        ctx.fillText(lab, lx, ly);
      });
      ctx.fillStyle = psC('#94a3b8','#475569');
      ctx.fillText('RSI', 4, rsiTop + 10);
      ctx.restore();
    }
    // Generic blue current-price line removed 19 Dec 2026 (Sunil:
    // the daily line makes it redundant on each pill chart). The
    // hover price line below replaces it on mouse-over.
    if (baseInRange()) {
      var by = y(state.base.value);
      ctx.save();
      ctx.strokeStyle = psC('rgba(148,163,184,0.9)','rgba(15,23,42,.35)');
      ctx.lineWidth = 1;
      ctx.setLineDash([2, 3]);
      ctx.beginPath(); ctx.moveTo(padL, by); ctx.lineTo(cssW - padR, by); ctx.stroke();
      ctx.setLineDash([]);
      var blab = state.base.label + ' ' + fmt(state.base.value);
      ctx.font = '10px -apple-system, system-ui, sans-serif';
      var btw = ctx.measureText(blab).width;
      var bx = Math.max(padL + 4, cssW - padR - btw - 6);
      var bly = by - 8;
      if (bly < 14) bly = by + 14;
      queueRightTag(ctx, { want: bly, x: bx + 1, w: btw - 2, text: blab, color: psC('#cbd5e1','#0f172a'), bg: psC('rgba(15,23,42,0.88)','#f1f5f9'), font: '10px -apple-system, system-ui, sans-serif', boxTop: 10, boxH: 14, fitR: cssW - padR });
      ctx.restore();
    }
    // Desk fix A: lay out and paint every queued right-edge tag (MA end
    // tags, level/sloped trendline ends, baseline) in one pass.
    enhLabelYs = flushRightTags(ctx, 14, labelMaxY);
    if (srItems.length && state.taDrawn) {
      var srRes = drawSrLabels(ctx, srItems, cssW - padR, padR, padT, padT + plotH, dw.length ? dw[dw.length - 1].close : NaN);
      state.taDrawn.labels = srRes.labels;
      state.taDrawn.srExpanded = srRes.expanded;
      state.taDrawn.srFar = srRes.far;
      state.taDrawn.gutterX = srRes.gutterX;
      state.taDrawn.gutterW = srRes.gutterW;
      state.taDrawn.srChip = srRes.chip;
    } else srSyncChips([], []);
    // The baseline label is drawn after the TA block, so refresh the
    // hook's label list with it included (the test asserts spacing).
    if (state.taDrawn) state.taDrawn.labelYs = enhLabelYs.slice();
    // Pattern hints (mockup 9): a small white dot on a candle whose
    // shape matches a named pattern. The pill names it and says
    // plainly it is not a prediction. Restored in the Stage 2 review
    // (Site Launch, PR #63).
    var patCount = 0;
    if (ENH.patterns && chartType === 'candles') {
      // The first shown week's previous week lives in the pre-range
      // prefix, so run the shapes over prefix + shown weeks — the
      // first week can hint too, not just from the second week on.
      var patWeeks = (state.maPrefix || []).concat(state.weeks);
      var patOff = state.maPrefix ? state.maPrefix.length : 0;
      viewWeeks.forEach(function (w, i) {
        var pat = enhPattern(patWeeks, patOff + viewStart + i);
        if (!pat) return;
        patCount++;
        var cx = padL + slot * i + slot / 2;
        var bullish = pat === 'Bullish engulfing' || pat === 'Hammer';
        var dy = bullish ? y(w.low) + 9 : y(w.high) - 9;
        ctx.save(); ctx.fillStyle = psC('#ffffff','#0f172a'); ctx.strokeStyle = psC('#0b1226','#f1f5f9'); ctx.lineWidth = 1;
        ctx.beginPath(); ctx.arc(cx, dy, 3.5, 0, 2 * Math.PI); ctx.fill(); ctx.stroke(); ctx.restore();
      });
    }
    var note = el('ind-enh-note');
    if (note) {
      var lines = [];
      if (ENH.boll) {
        var modeLab = bollMode === 'daily' ? 'daily, 20 closes' : 'weekly, 20 weeks';
        var needLab = bollMode === 'daily'
          ? 'Bollinger (daily) needs 20 daily closes before this week.'
          : 'Bollinger needs 20 weeks; this chart has ' + n + '.';
        lines.push(bands && bands.up[viewWeeks.length - 1] != null ? 'Bollinger (' + modeLab + ', 2σ): SMA ' + fmt(bands.sma[viewWeeks.length - 1]) + ' · upper ' + fmt(bands.up[viewWeeks.length - 1]) + ' · lower ' + fmt(bands.lo[viewWeeks.length - 1]) : needLab);
      }
      if (ENH.ma) {
        if (!maSeries.length) {
          lines.push('No moving average selected — tap 20, 50 or 200W to show one.');
        } else {
          maSeries.forEach(function (ser) {
            var maName = (maType === 'ema' ? 'EMA' : 'SMA') + ' ' + (ser.period === 200 ? '200W' : ser.period);
            if (ser.values[viewWeeks.length - 1] != null) lines.push(maName + ' (weekly closes): ' + fmt(ser.values[viewWeeks.length - 1]) + '.');
            else lines.push(maName + ' needs ' + ser.period + ' weeks; this chart has ' + maHave + '.');
          });
        }
        if (maHave < 50) lines.push('50- and 200-week need 50 and 200 weeks — this chart has ' + maHave + '.');
        else if (maHave < 200) lines.push('200-week needs 200 weeks — this chart has ' + maHave + '.');
      }
      if (ENH.rsi) {
        // The legend, like the Spaces app: "RSI (14) · weekly".
        // The last shown week's value is the shipped close's RSI —
        // the in-progress week's live price never feeds it, like
        // the MA. SPCX (27 weeks) has 13 values, so it reads fine.
        // A series with 15+ weeks but a null last value (a bad
        // final close breaks the smoothing chain) does NOT say
        // "needs 15 weeks" — that is only for a genuinely short file.
        if (rsi && rsi[viewWeeks.length - 1] != null) lines.push('RSI (14) · weekly: ' + rsi[viewWeeks.length - 1].toFixed(1) + '.');
        else if (maHave < 15) lines.push('RSI (14) needs 15 weeks; this chart has ' + maHave + '.');
        else lines.push('RSI (14) · weekly: no value for the latest week.');
      }
      if (ENH.boll && state.dailyError) lines.push(state.dailyError);
      if (ta && ta.levels.length) lines.push('Trendlines: ' + ta.levels.map(function (lv) { return fmt(lv.price) + ' ' + lv.type; }).join(', ') + '.');
      if (ENH.ta && state.taUnavail) lines.push('Trendline data unavailable right now.');
      if (ENH.ta && state.taNoEntry) lines.push('No trendlines for ' + (state.cfg ? state.cfg.symbol : 'this symbol') + ' yet — no TA data for this symbol.');
      if (ENH.patterns && chartType === 'candles') lines.push(patCount ? patCount + ' pattern hint' + (patCount === 1 ? '' : 's') + ' marked (white dots). Tap a candle to see its pattern.' : 'No pattern hints on these weeks.');
      if (ENH.volume) {
        if (hasVol) {
          var vs = 0, vc = 0; viewWeeks.forEach(function (w) { if (typeof w.volume === 'number' && w.volume > 0) { vs += w.volume; vc++; } });
          lines.push('Volume: latest week ' + fmtVol(dw[n - 1].volume) + (vc >= 2 ? ' · average ' + fmtVol(vs / vc) + '.' : ' (only week with volume data — no average).')); /* Batch B bug 6 */
        } else lines.push('Volume: no volume data in the shipped file for this symbol.');
      }
      if (ENH.boll && (state.cfg.lastInProgress || state.progressNote)) lines.push(bollMode === 'daily' ? 'Daily Bollinger for the in-progress week uses the latest completed session.' : 'Bollinger includes the in-progress latest week.');
      if (lines.length) { note.textContent = lines.join(' '); note.style.display = 'block'; }
      else { note.style.display = 'none'; note.textContent = ''; }
    }
    // Tap targets are the DISPLAYED weeks (dw), so a tap on the
    // appended desk-live candle maps to that candle, not to last week.
    // Hover price line (19 Dec 2026, Dwight live-review must-fix):
    // drawn LAST, after the y-range is final (baseline, trendlines,
    // Bollinger, MAs and the 5% padding all widen lo/hi above) and
    // after fmt/y exist. The first cut drew it right after the
    // candle lo/hi scan, before `var fmt` was assigned, so mouse
    // hover threw "fmt is not a function" after clearRect and wiped
    // the chart blank until pointerleave; its y also used the
    // pre-widening range while the pointer handler converts with
    // the final canvas._plot range, so line and cursor disagreed.
    // state.hoverDrawn is the headless-test hook.
    state.hoverDrawn = null;
    if (typeof state.hoverPrice === 'number' && isFinite(state.hoverPrice)) {
      var hy = y(state.hoverPrice);
      if (hy >= padT && hy <= padT + plotH) {
        ctx.save();
        ctx.strokeStyle = psC('rgba(232,238,247,0.85)','rgba(15,23,42,.7)'); ctx.lineWidth = 1; ctx.setLineDash([4, 3]);
        ctx.beginPath(); ctx.moveTo(padL, hy); ctx.lineTo(cssW - padR, hy); ctx.stroke();
        ctx.setLineDash([]);
        var hlab = fmt(state.hoverPrice);
        ctx.font = 'bold 11px -apple-system, system-ui, sans-serif';
        var hw = ctx.measureText(hlab).width + 10;
        ctx.fillStyle = psC('#1e293b','#e2e8f0');
        ctx.fillRect(cssW - padR - hw, hy - 9, hw, 18);
        ctx.fillStyle = psC('#e8eef7','#0f172a');
        ctx.fillText(hlab, cssW - padR - hw + 5, hy + 4);
        ctx.restore();
        state.hoverDrawn = { price: state.hoverPrice, label: hlab, y: hy };
      }
    }
    state.viewWeeks = dw; state.viewStart = viewStart;
    canvas._plot = { padL: padL, padR: padR, cssW: cssW, slot: slot, n: n, padT: padT, plotH: plotH, lo: lo, hi: hi };
    if (prog < 1 && !reducedM) requestAnimationFrame(function () { draw(); });
  }

  function onCanvasTap(e, isScrub) {
    var canvas = el('ind-canvas');
    if (!canvas || !canvas._plot) return;
    if (state.infoOpen) { hideInfo(); return; }
    var rect = canvas.getBoundingClientRect();
    var tapX = e.clientX - rect.left;
    if (ENH.ta && canvas._plot.cssW && tapX > canvas._plot.cssW - canvas._plot.padR - 90) {
      if (!isScrub) { if (srExpanded) { srExpanded = false; srHover = false; srHoverSuppress = true; } else srExpanded = true; draw(); }
      return;
    }
    if (!isScrub && srExpanded) srExpanded = false;
    var x = tapX - canvas._plot.padL;
    var idx = Math.floor(x / canvas._plot.slot);
    var vw = state.viewWeeks || state.weeks;
    // Forgiving right edge: the in-progress last candle's live outline
    // extends past its slot, and a finger tap on it (or in the right
    // margin) lands just past the last slot — idx == vw.length, which
    // the old code dropped silently. If the tap is still inside the
    // canvas, it meant the last candle. The left (y-axis) edge is not
    // clamped: tapping the axis labels selects nothing.
    if (idx >= vw.length) {
      if (tapX >= 0 && tapX <= canvas.clientWidth) idx = vw.length - 1;
      else return;
    }
    if (idx < 0 || idx >= vw.length) return;
    // Toggle-off (round 3, 8 Nov 2026): tapping the already-selected
    // candle dismisses the pill. Before this, a re-tap just re-selected
    // the same candle and the pill could never be dismissed that way —
    // the only dismiss was tapping the pill itself. Not during a scrub:
    // pointermove calls this while dragging, and dismissing mid-scrub
    // would fight the drag.
    if (!isScrub && idx === state.selected) {
      var pill = el('ind-pill');
      if (pill) pill.style.display = 'none';
      state.selected = -1;
      draw();
      return;
    }
    state.selected = idx;
    var w = vw[idx];
    // 5-min desk-live overlay: if the tapped candle is the
    // in-progress last candle, show the overlaid desk-live values
    // (display only — the shipped week is never mutated), so the pill
    // matches the drawn chart.
    if (idx === vw.length - 1) w = deskLiveWeekFor(w);
    // Live display: if the tapped candle is the in-progress last
    // candle and the modal is live, show the live-extended values
    // (display only — the shipped week is never mutated).
    if (idx === vw.length - 1 && state.liveOn && isInProgress() && typeof state.livePrice === 'number' && isFinite(state.livePrice)) {
      w = liveWeekFor(w, state.livePrice);
    }
    var chg = (w.close / w.open - 1) * 100;
    var isLast = idx === vw.length - 1;
    var pill = el('ind-pill');
    if (pill) {
      var html = '<b>Week ' + w.label + ' (UTC, ' + w.days + ' trading day' + (w.days === 1 ? ' — partial week' : 's') + ')</b><br>'
        + 'Open ' + state.cfg.format(w.open) + ' · High ' + state.cfg.format(w.high) + ' · Low ' + state.cfg.format(w.low) + ' · Close ' + state.cfg.format(w.close);
      // Yields move in percentage points: for ppChange symbols the pill
      // LEADS with the pp move, then the relative % in parentheses
      // (Sunil decision 30 Oct 2026, Grok Bot recommendation) — so
      // "-0.074 pp" cannot be misread as a 1.48-point fall. Dollar-price
      // symbols (gold, WTI) keep the old "Week change x.xx%" lead.
      if (state.cfg.ppChange) {
        var pp = w.close - w.open;
        html += '<br>Week change ' + (pp >= 0 ? '+' : '') + pp.toFixed(3) + ' pp (' + (chg >= 0 ? '+' : '') + chg.toFixed(2) + '%)';
      } else if (state.cfg.ptsChange) {
        // Points move in points: for ptsChange symbols (VIX only) the
        // pill LEADS with the points move, then the relative % in
        // parentheses — Grok Bot's optional item, applied 30 Oct 2026.
        // Dollar-price symbols (gold, WTI) keep the old lead.
        var pts = w.close - w.open;
        html += '<br>Week change ' + (pts >= 0 ? '+' : '') + pts.toFixed(2) + ' pts (' + (chg >= 0 ? '+' : '') + chg.toFixed(2) + '%)';
      } else {
        html += '<br>Week change ' + (chg >= 0 ? '+' : '') + chg.toFixed(2) + '%';
      }
      if (state.cfg.basis === 'listing' && idx === 0 && state.base) {
        var sameOpen = Math.abs(w.open - state.base.value) <= 0.009;
        html += sameOpen
          ? '<br>This open equals the listing close. The baseline is that first-trading close.'
          : '<br>Open is the first trade, not the ' + state.cfg.format(state.base.value) + ' listing close used as the baseline.';
      }
      if (ENH.patterns && chartType === 'candles') {
        var pw = (state.maPrefix || []).concat(state.weeks);
        var po = state.maPrefix ? state.maPrefix.length : 0;
        var pat = enhPattern(pw, po + (state.viewStart || 0) + idx);
        if (pat) html += '<br>Pattern hint: ' + pat + ' — a shape, not a prediction.';
      }
      if (typeof w.volume === 'number' && w.volume > 0) html += '<br>Volume ' + fmtVol(w.volume) + '.';
      // The tapped week's RSI, when it has one: the pill is the
      // readout for the week under the finger, so it carries the
      // RSI next to the OHLC. No line for the appended in-progress
      // week (idx past the shipped weeks) or a week with no RSI yet
      // — its close is not final, so no RSI exists for it.
      if (ENH.rsi && state.rsiValues && idx < state.rsiValues.length && state.rsiValues[idx] != null) html += '<br>RSI (14) · weekly ' + state.rsiValues[idx].toFixed(1) + '.';
      var lastCur = isLast && weekCoversToday(w);
      if (lastCur && state.liveOn && isInProgress()) html += '<br><i>Latest week is live — its close follows the live price and is not a final close.</i>';
      else if (lastCur && state.cfg.lastInProgress) html += '<br><i>Latest week ' + state.cfg.lastInProgress + ' — close is not a final daily close.</i>';
      else if (lastCur && state.progressNote) html += '<br><i>Latest week is ' + state.progressNote + '.</i>';
      pill.style.display = 'block';
      pill.innerHTML = html;
    }
    draw();
  }

  document.addEventListener('click', function (e) {
    var btn = e.target.closest ? e.target.closest('.note-btn') : null;
    if (btn) return; // "+" note button keeps its own job.
    if (state.infoOpen) {
      var inDialog = e.target.closest ? e.target.closest('.ind-dialog') : null;
      var onInfo = e.target.closest ? (e.target.closest('#ind-info-pill') || e.target.closest('.ind-info-btn')) : null;
      if (inDialog && !onInfo) { hideInfo(); return; }
    }
    var tile = e.target.closest ? e.target.closest('.tile[data-symbol]') : null;
    if (tile && CONFIGS[tile.getAttribute('data-symbol')]) {
      var cfg = CONFIGS[tile.getAttribute('data-symbol')];
      if (state.cfg && state.cfg.symbol === cfg.symbol && state.weeks.length) { state.cfg = cfg; openModal(cfg); }
      else { state.weeks = []; openModal(cfg); }
      return;
    }
    var stockCard = e.target.closest ? e.target.closest('.card[data-symbol]') : null;
    if (stockCard && STOCKS[stockCard.getAttribute('data-symbol')]) {
      var scfg = STOCKS[stockCard.getAttribute('data-symbol')];
      if (state.cfg && state.cfg.symbol === scfg.symbol && state.weeks.length) openModal(scfg);
      else { state.weeks = []; openModal(scfg); }
      return;
    }
    if (e.target.closest && e.target.closest('#ind-close')) { closeModal(); return; }
    if (e.target.closest && e.target.closest('#ind-retry')) {
      var r = el('ind-retry'); if (r) r.style.display = 'none';
      state.weeks = []; loadData(); fetchDeskLive(); fetchTaLines(); return;
    }
    var modal = el('ind-modal');
    if (modal && modal.classList.contains('open') && e.target === modal) closeModal();
    var pill = el('ind-pill');
    if (pill && e.target === pill) pill.style.display = 'none';
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') {
      if (state.infoOpen) { hideInfo(); return; }
      closeModal();
      return;
    }
    if (e.key === 'Tab') {
      var modalEl = el('ind-modal');
      if (modalEl && modalEl.classList.contains('open')) {
        var focusables = Array.prototype.filter.call(
          modalEl.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'),
          function (n) { return !n.disabled && n.offsetParent !== null; });
        if (focusables.length) {
          var first = focusables[0], last = focusables[focusables.length - 1];
          if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
          else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
          else if (!modalEl.contains(document.activeElement)) { e.preventDefault(); first.focus(); }
        }
      }
      return;
    }
    if (e.key !== 'Enter' && e.key !== ' ') return;
    var t = e.target;
    if (!t || !t.getAttribute || t.getAttribute('data-symbol') == null) return;
    if (!t.classList) return;
    var ksym = t.getAttribute('data-symbol');
    // Tiles are tabindex="0" too (screener.js) — Enter/Space opens
    // their modal, mirroring a click. (Cards are handled just below.)
    if (t.classList.contains('tile')) {
      var tcfg = CONFIGS[ksym];
      if (!tcfg) return;
      e.preventDefault();
      if (state.cfg && state.cfg.symbol === tcfg.symbol && state.weeks.length) { state.cfg = tcfg; openModal(tcfg); }
      else { state.weeks = []; openModal(tcfg); }
      return;
    }
    if (!t.classList.contains('card')) return;
    var kcfg = STOCKS[ksym];
    if (!kcfg) return;
    e.preventDefault();
    if (state.cfg && state.cfg.symbol === kcfg.symbol && state.weeks.length) openModal(kcfg);
    else { state.weeks = []; openModal(kcfg); }
  });
  window.addEventListener('resize', function () {
    var modal = el('ind-modal');
    if (modal && modal.classList.contains('open')) draw();
  });
  window.addEventListener('screener-rows', function (e) {
    state.rows = (e && e.detail) || [];
    var modal = el('ind-modal');
    if (modal && modal.classList.contains('open') && state.cfg && state.cfg.stock) renderCardLine();
    refreshLive();
  });
  window.addEventListener('screener-ind-rows', function (e) {
    state.indRows = (e && e.detail) || [];
    refreshLive();
  });
  document.addEventListener('visibilitychange', function () {
    // 5-min desk-live overlay: when the tab comes back, re-fetch the
    // current-week candle (throttled) so the modal shows fresh data
    // without waiting for the next 5-min poll.
    if (document.visibilityState !== 'visible') return;
    var modal = el('ind-modal');
    if (!modal || !modal.classList.contains('open') || !state.weeks.length) return;
    deskLiveMaybeRefresh();
  });
  // Desk lazy-load (19 Dec 2026): this engine may be injected by
  // desk-lazy-loader.js long after DOMContentLoaded, so init runs
  // immediately when the document is already parsed. Guarded so the
  // canvas/modal bindings can never be wired twice.
  var modalInitDone = false;
  function initModalBindings() {
    if (modalInitDone) return;
    modalInitDone = true;
    var canvas = el('ind-canvas');
    if (canvas) {
      // Round 3 press-end dismiss (8 Nov 2026): the tap logic runs on
      // press end (pointerup/pointercancel/touchend/touchcancel) via
      // endPress, using the pointerdown position, so it works even when
      // the browser never dispatches a click for the tap — which is what
      // happens for real finger taps on iOS. Before this, the canvas tap
      // was click-only, and onCanvasTap had no toggle-off at all, so a
      // same-candle re-tap could never dismiss the pill. A press only
      // counts as a drag when the scrub actually moved the selection;
      // how far the finger moved does not matter. The click handler is
      // only a fallback, suppressed via pressDone so a tap is never
      // applied twice. The press is armed on touchstart as well as
      // pointerdown.
      var scrubbing = false, scrubChanged = false, downX = 0, downY = 0, pressDone = false, SCRUB_PX = 24;
      var endPress = function () {
        if (pressDone) return;
        pressDone = true;
        if (scrubChanged) return;
        onCanvasTap({ clientX: downX }, false);
      };
      var armPress = function (x, y) {
        scrubbing = true; scrubChanged = false; pressDone = false;
        downX = x; downY = y;
      };
      canvas.addEventListener('click', function (e) { if (pressDone) { pressDone = false; return; } onCanvasTap(e, false); });
      canvas.addEventListener('pointerdown', function (e) { armPress(e.clientX, e.clientY); });
      canvas.addEventListener('touchstart', function (e) { if (!e.touches || !e.touches.length) return; var t = e.touches[0]; armPress(t.clientX, t.clientY); }, { passive: true });
      canvas.addEventListener('pointerup', function () { scrubbing = false; endPress(); });
      canvas.addEventListener('pointercancel', function () { scrubbing = false; endPress(); });
      canvas.addEventListener('touchend', function () { scrubbing = false; endPress(); }, { passive: true });
      canvas.addEventListener('touchcancel', function () { scrubbing = false; endPress(); }, { passive: true });
      // Mockup 2 scrub: drag across the chart and the pill follows
      // candle by candle. Small movements (<= SCRUB_PX) do not move the
      // selection, so a tap is not mistaken for a scrub.
      canvas.addEventListener('pointerleave', function () {
        var hadSr = srHover; srHover = false; srHoverSuppress = false;
        if (state.hoverPrice != null || hadSr) { state.hoverPrice = null; draw(); }
      });
      canvas.addEventListener('pointermove', function (e) {
        // Hover price line (mouse only; touch keeps tap/scrub).
        if (e.pointerType === 'mouse' && canvas._plot && canvas._plot.plotH) {
          var rectH = canvas.getBoundingClientRect();
          var hyPx = e.clientY - rectH.top;
          var hxPx = e.clientX - rectH.left;
          var pl = canvas._plot;
          var inSrGutter = !!(ENH.ta && pl.cssW && hxPx > pl.cssW - pl.padR - 90 && hyPx >= pl.padT && hyPx <= pl.padT + pl.plotH);
          if (!inSrGutter) srHoverSuppress = false;
          srHover = inSrGutter && !srHoverSuppress;
          if (!srHover && hyPx >= pl.padT && hyPx <= pl.padT + pl.plotH) {
            state.hoverPrice = pl.hi - (hyPx - pl.padT) / pl.plotH * (pl.hi - pl.lo);
          } else state.hoverPrice = null;
          draw();
        }
        if (!scrubbing) return;
        var d = Math.max(Math.abs(e.clientX - downX), Math.abs(e.clientY - downY));
        if (d <= SCRUB_PX) return;
        var before = state.selected;
        onCanvasTap({ clientX: e.clientX }, true);
        if (state.selected !== before) scrubChanged = true;
      });
    }
    var pill = el('ind-pill');
    if (pill) pill.addEventListener('click', function () { pill.style.display = 'none'; });
    var topBtn = el('ind-info-top');
    if (topBtn) topBtn.addEventListener('click', function () {
      var sub = el('ind-sub');
      toggleInfo(sub ? sub.textContent : '');
    });
    var infoPill = el('ind-info-pill');
    if (infoPill) infoPill.addEventListener('click', function () { hideInfo(); });
    document.querySelectorAll('#ind-enh button').forEach(function (b) {
      b.addEventListener('click', function () {
        var k = b.getAttribute('data-enh');
        if (!(k in ENH)) return;
        ENH[k] = !ENH[k];
        b.setAttribute('aria-pressed', ENH[k] ? 'true' : 'false');
        b.classList.toggle('active', ENH[k]);
        if (k === 'boll') {
          syncBollModeUI();
          syncTitle(); // turning Bollinger off must clear the "daily Bollinger" suffix at once
          if (ENH.boll && bollMode === 'daily') loadDailyBoll();
        }
        if (k === 'ma') syncMAUI();
        if (k === 'ta' && ENH.ta) fetchTaLines(); // skipped on open while off; cached per load after first fetch
        if (k === 'ta' && !ENH.ta) { srExpanded = false; srHover = false; }
        draw();
      });
    });
    // Bollinger Weekly/Daily switch: one set at a time. Shown only
    // while Bollinger is on (syncBollModeUI). Daily loads the symbol's
    // daily file on demand; a failed load falls back to weekly.
    document.querySelectorAll('[data-bollmode]').forEach(function (b) {
      b.addEventListener('click', function () {
        var m = b.getAttribute('data-bollmode');
        if (m !== 'weekly' && m !== 'daily') return;
        if (!ENH.boll) return;
        bollMode = m;
        syncBollModeUI();
        syncTitle();
        if (m === 'daily') loadDailyBoll();
        else draw();
      });
    });
    // Chart type switch: Line draws weekly closes, Candles is the
    // original. Pattern-hint dots are candle-only (see draw()).
    document.querySelectorAll('[data-charttype]').forEach(function (b) {
      b.addEventListener('click', function () {
        var t = b.getAttribute('data-charttype');
        if (t !== 'line' && t !== 'candles') return;
        chartType = t;
        syncTypeUI();
        syncTitle();
        syncModalLabels();
        draw();
      });
    });
    // Range switch: YTD / 6M / 1Y / 2Y / All. Re-slices the shipped file
    // (already loaded — no refetch), recomputes weekOffset so the TA
    // anchors stay correct, and clears the candle selection (its
    // index belongs to the old window).
    document.querySelectorAll('[data-range]').forEach(function (b) {
      b.addEventListener('click', function () {
        var raw = b.getAttribute('data-range');
        var n = raw === 'ytd' ? 'ytd' : parseInt(raw, 10);
        if (!(n === 'ytd' || n === 26 || n === 52 || n === 104 || n === 9999)) return;
        if (!state.fullWeeks.length) return; // file not loaded yet
        rangeWeeks = n;
        state.selected = -1;
        // The selection belongs to the old window, so its pill must
        // go with it — clearing the index alone leaves the old
        // week's pill on screen over the new window.
        var pill = el('ind-pill');
        if (pill) pill.style.display = 'none';
        applyRange();
        syncRangeUI();
        syncTitle();
        draw();
      });
    });
    // Moving-average type switch (one type at a time, applies to
    // every selected period) and period toggles (independent —
    // 20 + 50 + 200 can all show at once, and zero is allowed).
    // Shown only while Moving averages is on (syncMAUI). A period
    // longer than the loaded file is disabled (syncMAUI), so it
    // never fires.
    document.querySelectorAll('[data-matype]').forEach(function (b) {
      b.addEventListener('click', function () {
        var m = b.getAttribute('data-matype');
        if (m !== 'sma' && m !== 'ema') return;
        if (!ENH.ma) return;
        maType = m;
        syncMAUI();
        draw();
      });
    });
    document.querySelectorAll('[data-maperiod]').forEach(function (b) {
      b.addEventListener('click', function () {
        if (b.disabled) return;
        var p = parseInt(b.getAttribute('data-maperiod'), 10);
        if (p !== 20 && p !== 50 && p !== 200) return;
        if (!ENH.ma) return;
        var at = maPeriods.indexOf(p);
        if (at === -1) maPeriods.push(p); else maPeriods.splice(at, 1);
        syncMAUI();
        draw();
      });
    });
  }

  var shareInitDone = false;
  function shareParams() {
    var p = { sym: state.cfg ? state.cfg.symbol : '' };
    if (rangeWeeks !== 'ytd') p.r = String(rangeWeeks);
    if (chartType !== 'candles') p.t = chartType;
    var enh = Object.keys(ENH).filter(function (k) { return ENH[k]; });
    if (enh.length) p.enh = enh.join(',');
    if (ENH.boll && bollMode === 'daily') p.boll = 'daily';
    if (ENH.ma) {
      if (maType !== 'sma') p.mat = maType;
      var per = maPeriods.slice().sort(function (a, b) { return a - b; }).join(',');
      if (per !== '20') p.map = per;
    }
    return p;
  }
  function sharePills() {
    var out = [rangeLabel(), chartType === 'line' ? 'Line' : 'Candles'];
    if (ENH.boll) out.push('Bollinger' + (bollMode === 'daily' ? ' daily' : ''));
    if (ENH.ta) out.push('Trendlines');
    if (ENH.patterns) out.push('Pattern hints');
    if (ENH.ma) maPeriods.slice().sort(function (a, b) { return a - b; }).forEach(function (per) {
      out.push(maType.toUpperCase() + ' ' + (per === 200 ? '200W' : per));
    });
    if (ENH.volume) out.push('Volume');
    if (ENH.rsi) out.push('RSI 14');
    return out;
  }
  function shareSub() {
    if (!state.cfg) return 'The Desk';
    var label = rangeWeeks === 'ytd'
      ? (modalYear() ? modalYear() + ' YTD' : 'YTD')
      : rangeLabel();
    var move = '';
    if (rangeWeeks === 'ytd' && state.cfg.stock) {
      var row = null;
      (state.rows || []).forEach(function (r) { if (r.symbol === state.cfg.symbol) row = r; });
      if (row && typeof row.ytdPct === 'number' && isFinite(row.ytdPct)) move = cardPct(row.ytdPct);
    }
    if (!move && state.weeks && state.weeks.length) {
      var lastW = state.weeks[state.weeks.length - 1];
      var end = (state.liveOn && typeof state.livePrice === 'number' && isFinite(state.livePrice))
        ? state.livePrice : lastW.close;
      var start = null;
      if (rangeWeeks === 'ytd' && state.base && typeof state.base.value === 'number') {
        start = state.base.value;
      } else if (state.maPrefix && state.maPrefix.length) {
        start = state.maPrefix[state.maPrefix.length - 1].close;
      } else {
        start = state.weeks[0].open;
      }
      if (typeof end === 'number' && isFinite(end) && typeof start === 'number' && isFinite(start) && start !== 0) {
        if (state.cfg.ppChange) {
          var pp = end - start;
          move = (pp >= 0 ? '+' : '') + pp.toFixed(3) + ' pp';
        } else if (state.cfg.ptsChange) {
          var pts = end - start;
          move = (pts >= 0 ? '+' : '') + pts.toFixed(2) + ' pts';
        } else if (start > 0 && end > 0) {
          move = cardPct((end / start - 1) * 100);
        }
      }
    }
    return state.cfg.symbol + ' \u00b7 The Desk \u00b7 ' + label + (move ? ' ' + move : '');
  }
  function applyShareView(SH, params) {
    var sym = params.sym;
    var cfg = CONFIGS[sym] || STOCKS[sym];
    if (!cfg) return;
    openModal(cfg);
    var r = SH.pick(params, 'r', ['26', '52', '104', '9999'], null);
    rangeWeeks = r ? parseInt(r, 10) : 'ytd';
    chartType = SH.pick(params, 't', ['line', 'candles'], 'candles');
    var enh = SH.pickList(params, 'enh', ['boll', 'volume', 'ta', 'ma', 'patterns', 'rsi'], []);
    Object.keys(ENH).forEach(function (k) { ENH[k] = enh.indexOf(k) >= 0; });
    bollMode = SH.pick(params, 'boll', ['weekly', 'daily'], 'weekly');
    maType = SH.pick(params, 'mat', ['sma', 'ema'], 'sma');
    maPeriods = SH.pickList(params, 'map', ['20', '50', '200'], ['20']).map(function (x) { return parseInt(x, 10); });
    document.querySelectorAll('#ind-enh button[data-enh]').forEach(function (b) {
      var k = b.getAttribute('data-enh');
      b.setAttribute('aria-pressed', ENH[k] ? 'true' : 'false');
      b.classList.toggle('active', !!ENH[k]);
    });
    syncTypeUI(); syncRangeUI(); syncBollModeUI(); syncMAUI(); syncTitle(); syncModalLabels();
    if (ENH.boll && bollMode === 'daily') loadDailyBoll();
    if (ENH.ta) fetchTaLines();
    if (state.fullWeeks && state.fullWeeks.length) { applyRange(); draw(); }
  }
  function initShare() {
    if (shareInitDone || !document.head || !document.querySelector) return;
    shareInitDone = true;
    var start = function (SH) {
      if (!SH) return;
      var head = document.querySelector('.ind-head');
      var host = document.createElement('span');
      host.id = 'ind-share-host';
      if (head) head.insertBefore(host, head.lastElementChild);
      SH.attach({
        chipParent: host,
        sheetAfter: el('ind-canvas'),
        label: 'Share this Desk chart',
        title: function () { return el('ind-title') ? el('ind-title').textContent.trim() : 'The Desk'; },
        price: function () { return el('ind-liveprice') ? el('ind-liveprice').textContent.trim() : ''; },
        sub: shareSub,
        pills: sharePills,
        canvases: function () { return [el('ind-canvas')]; },
        link: function () { return SH.linkFor('desk', shareParams()); }
      });
      var shared = SH.decode(location.hash);
      if (shared && shared.surface === 'desk') applyShareView(SH, shared.params);
      window.addEventListener('hashchange', function () {
        var next = SH.decode(location.hash);
        if (next && next.surface === 'desk') applyShareView(SH, next.params);
      });
    };
    if (window.PSChartShare) { start(window.PSChartShare); return; }
    var sc = document.createElement('script');
    sc.src = 'assets/js/ps-share-chart.js?v=sh10';
    sc.onload = function () { start(window.PSChartShare); };
    sc.onerror = function () { shareInitDone = false; };
    document.head.appendChild(sc);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', function () { initModalBindings(); initShare(); });
  else { initModalBindings(); initShare(); }

  // Exposed for the headless verification harness only.
  window.IndicatorChart = { CONFIGS: CONFIGS, STOCKS: STOCKS, fetchWeekly: fetchWeekly, fetchTaLinesFile: fetchTaLinesFile, applyLiveWeek: applyLiveWeek, weekCoversToday: weekCoversToday, liveWeekFor: liveWeekFor, deskLiveWeekFor: deskLiveWeekFor, deskLiveNewWeek: deskLiveNewWeek, deskLiveFresh: deskLiveFresh, deskLiveEntryFor: deskLiveEntryFor, etTodayISO: etTodayISO, utcTodayISO: utcTodayISO, nextWeekClose: nextWeekClose, countdownText: countdownText, nyOffsetHours: nyOffsetHours, enhBoll: enhBoll, enhBollDaily: enhBollDaily, enhMA: enhMA, enhRSI: enhRSI, enhPattern: enhPattern, fmtVol: fmtVol, weekYear: weekYear, fileSessionISO: fileSessionISO, sliceRange: sliceRange, modalYear: modalYear, setYtdState: function (weeks, through) { state.fullWeeks = weeks || []; state.dataThrough = through || null; applyRange(); return state.weeks; }, _ta: { valueAt: taSlopedValue, classifySide: taClassifySide, drawn: function () { return state.taDrawn || null; } }, _view: { view: function () { return { range: rangeWeeks, type: chartType, weeks: state.weeks.length, fullWeeks: (state.fullWeeks || []).length, weekOffset: state.weekOffset, loadedSymbol: state.loadedSymbol, linePoints: state.lineDrawn ? state.lineDrawn.points : null, bollLen: state.bollDrawn ? state.bollDrawn.len : null, bollFirst: state.bollDrawn ? state.bollDrawn.first : null, rsiLen: state.rsiDrawn ? state.rsiDrawn.len : null, rsiFirst: state.rsiDrawn ? state.rsiDrawn.first : null, rsiLast: state.rsiDrawn ? state.rsiDrawn.last : null, rsiTop: state.rsiDrawn ? state.rsiDrawn.top : null, rsiH: state.rsiDrawn ? state.rsiDrawn.h : null, maLen: state.maDrawn ? state.maDrawn.len : null, maFirst: state.maDrawn ? state.maDrawn.first : null, maLast: state.maDrawn ? state.maDrawn.last : null, maPeriod: state.maDrawn ? state.maDrawn.period : null, maType: state.maDrawn ? state.maDrawn.type : null, maPeriods: maPeriods.slice().sort(function (a, b) { return a - b; }), maLasts: state.maDrawn ? state.maDrawn.lasts : null, selIdx: state.selected, selRsi: (state.selected >= 0 && state.rsiValues && state.selected < state.rsiValues.length) ? state.rsiValues[state.selected] : null, axisLabels: state.axisLabels || null, hover: state.hoverDrawn || null }; } } };
})();
