// Stock Screener — Maple Leaf Pack
// Two boxes, one page: Stocks (16 rows) and Market Indicators (WTI, Gold,
// 10-Year, VIX, DIA, QQQ, USDCAD, DXY). Each box has its own table and ONE status
// line below that table — there is no per-row Status column, and no
// per-row status is rendered anywhere. The table status line is computed
// from the per-row feed flags (_src / _closeDate), which are internal only
// and are never displayed; they exist solely so a mixed table can say so
// plainly instead of claiming Live for all rows.
// Live source = the same data-branch prices.json the main site reads
// (GitHub Actions writes it every ~5 min on weekdays; visitors never call
// a quote API and no key is in here). Stocks: Finnhub quotes via the
// pipeline. Indicators: Yahoo chart quotes via the pipeline (WTI <- CL=F,
// 10Y <- ^TNX, VIX <- ^VIX, GOLD <- GC=F (COMEX futures)).
// CLOCK SPLIT (30 Oct 2026, Sunil): the two boxes no longer share one
// clock. Stocks are Live only in US stock hours (Mon-Fri 9:30 a.m.-
// 4:00 p.m. ET). Indicators split by instrument: WTI and GOLD (COMEX
// futures) are Live in CME Globex futures hours (Sun 6:00 p.m. ET
// through Fri 5:00 p.m. ET, excluding the daily 5:00-6:00 p.m. ET
// maintenance break); US10Y and VIX stay on stock hours. A row is Live
// only when its own pipeline quote is fresh (<30 min, by that symbol's
// own pipeline timestamp where present, else the file stamp); otherwise
// it shows the latest pipeline value with a dated close label, never
// labelled Live. Each table still has ONE status line below it, and the
// indicators line names which rows are Live and which are dated, so it
// never claims the whole indicators table is Live when it is not.
// HOLIDAY / EARLY-CLOSE (23 Nov 2026): marketOpenNow() is holiday- and
// early-close-aware via et.js (ET.session / ET.closeMin) — on a NYSE
// holiday there is no session, and on an early-close day the session
// ends at 1:00 PM ET, so a stale holiday quote stamped fresh by the
// pipeline cannot read Live. futuresOpenNow() likewise closes on the
// CME Globex full closures (New Year's Day, Good Friday, Thanksgiving,
// Christmas) — on other NYSE holidays Globex energy/metals still trade.
// A quote with a missing, zero, or implausible timestamp can never
// read Live (see mergeList).
// Signed-number colours (Sunil's rule): positive green #22c55e,
// negative red #ef4444, signed zero the muted text colour (.flat) —
// pure black was the original rule, but it is invisible on this page's
// dark background (#070b18 / #121a2e), so dark mode uses the visible
// muted grey; light mode uses near-black #0f172a (light.css). 'n/a' is
// not a signed number, so it keeps the default light text, not black.
// No buy/sell action.
(function () {
  // Scroll restoration (25 Nov 2026, Sunil): own the scroll position
  // across tab eviction instead of relying on the browser's default
  // restore, which saved whatever drifted spot the page had reached
  // (chart / heat map) and put Sunil there on return. 'manual' so the
  // browser does not fight the restore below; if nothing is saved the
  // page simply stays at the top — never the bottom.
  if ('scrollRestoration' in history) { try { history.scrollRestoration = 'manual'; } catch (e) {} }
  var SCROLL_KEY = 'ps-desk-scroll-y';
  var userMoved = false, restoreAt = 0;
  // Read the saved offset ONCE at load. Every restore in this page
  // uses this value: re-reading sessionStorage would pick up a clamped
  // restore position the saver wrote in the meantime. (First version
  // re-read on every restore and the load-time restore clobbered the
  // good value with its own clamped one — see the load listener note
  // below, removed for the same reason.)
  var savedScrollY = null;
  try {
    var _raw = sessionStorage.getItem(SCROLL_KEY);
    var _y = (_raw === null || _raw === '') ? NaN : parseInt(_raw, 10);
    if (!isNaN(_y) && _y > 0) savedScrollY = _y;
  } catch (e) {}
  function modalOpen() {
    var m = document.getElementById('ind-modal');
    return !!(m && m.classList.contains('open'));
  }
  function saveScrollY() {
    // Never save while the chart modal is open: the body is locked
    // then, so scrollY reads 0 and would clobber the real position
    // (the modal saves the pre-modal position itself on open).
    // Also never save within 500ms of a restore: the restore's own
    // scroll event would otherwise write the restored (possibly
    // clamped) position over the user's real one.
    if (modalOpen() || (restoreAt && Date.now() - restoreAt < 500)) return;
    try { sessionStorage.setItem(SCROLL_KEY, String(window.scrollY || window.pageYOffset || 0)); } catch (e) {}
  }
  function restoreScrollY() {
    if (savedScrollY === null) return false;
    var max = Math.max(0, document.documentElement.scrollHeight - window.innerHeight);
    if (max <= 0) return false;
    restoreAt = Date.now();
    window.scrollTo(0, Math.min(savedScrollY, max));
    return true;
  }
  var PRICES_URL = 'https://raw.githubusercontent.com/Schadhaxx/paperstreetbtc/data/prices.json';
  // Second origin (20 Dec 2026): if the raw.githubusercontent data
  // branch fails, prices.json is fetched from the GitHub API contents
  // endpoint (api.github.com, raw media type) — same data branch, a
  // different origin, so a raw-host outage/block no longer leaves the
  // Desk on Worker-only quotes (5 symbols have no Worker quote at
  // all). Only on primary failure, so the API's unauthenticated rate
  // limit is never spent in normal operation. The shipped pack files
  // (same origin) likewise fall back to their raw main-branch copies.
  var PRICES_MIRROR_URL = 'https://api.github.com/repos/Schadhaxx/paperstreetbtc/contents/prices.json?ref=data';
  var PACK_MIRROR_BASE = 'https://raw.githubusercontent.com/Schadhaxx/paperstreetbtc/main/';
  // CF-3 (Cloudflare Worker, Nov 2026): the Desk pills/tiles take
  // their live quotes from the Cloudflare live-quote Worker first
  // (near-1-min Finnhub quotes, cached ~55s server-side), falling
  // back silently to prices.json per symbol. The Worker covers 18 of
  // the 24 Desk symbols; WTI, GOLD, US10Y, VIX, DXY, USDCAD are not
  // on Finnhub's free /quote endpoint and always come from prices.json.
  // The Worker URL is a single configurable constant.
  var WORKER_URL = 'https://paperstreet-quotes.schadha08.workers.dev/';
  var PACK_ASOF = '2026-11-23';
  var state = { q: '', filter: 'all', sortKey: 'symbol', sortDir: 1 };
  var packRows = [];
  var packIndicators = [];
  var packAsOf = PACK_ASOF;
  var rows = [];
  // Icon-only chart cue (same ↗ SVG as the BTC pill's lp-cv chip in
  // btcchart.js, sized 16px via CSS, cyan). No "Chart" text. Used on the
  // indicator tiles (bottom-right corner) and the stock cards (in place
  // of the removed "Day move only" bar).
  var CHART_ICON = '<svg viewBox="0 0 14 14" fill="none" aria-hidden="true"><path d="M2 10.5L5 7L8 8.5L12 3.5" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/><circle cx="12" cy="3.5" r="1.4" fill="currentColor"/></svg>';
  var indRows = [];
  var pricesFailed = false;
  var sparkBySymbol = {};

  /* Desk sparklines (enhancements 6, 21 Nov 2026): 72x28 SVG polyline
     from weekly closes, same geometry as the compare board spark() in
     screener-chart.js (72 wide, 28 tall, 2px vertical padding).
     Green when the closes end higher, red when lower, grey when flat —
     the page's signed-number colours. isFresh caps how old a pack may
     be: asOf is the week-ending Sunday (up to 2 days ahead on a
     Friday), and 14 days covers one missed weekly refresh. No DOM
     access here, so the node test can eval this block directly. */
  var DeskSpark = (function () {
    function sparkSvg(closes) {
      if (!closes || closes.length < 2) return '';
      var pts = closes.slice();
      var first = pts[0], last = pts[pts.length - 1];
      var min = Math.min.apply(null, pts), max = Math.max.apply(null, pts);
      var span = (max - min) || 1, w = 72, h = 28;
      var d = pts.map(function (p, i) {
        var x = (i / (pts.length - 1)) * w;
        var y = h - ((p - min) / span) * (h - 4) - 2;
        return x.toFixed(1) + ',' + y.toFixed(1);
      }).join(' ');
      var color = last > first ? '#22c55e' : (last < first ? '#ef4444' : '#94a3b8');
      var chg = (last / first - 1) * 100;
      return '<svg class="cmp-spark" viewBox="0 0 72 28" aria-hidden="true"><polyline points="' + d + '" fill="none" stroke="' + color + '" stroke-width="1.6" /></svg>'
        + '<span class="cmp-sr">12 weekly closes ' + (chg >= 0 ? '+' : '') + chg.toFixed(1) + '%</span>';
    }
    function isFresh(asOf, nowMs) {
      if (typeof asOf !== 'string' || !asOf) return false;
      var t = Date.parse(asOf + 'T12:00:00Z');
      if (isNaN(t)) return false;
      var age = (nowMs - t) / 86400000;
      return age >= -7 && age <= 14;
    }
    return { sparkSvg: sparkSvg, isFresh: isFresh };
  })();
  window.__psDeskSpark = DeskSpark;
  function sparkFor(sym) {
    var closes = sparkBySymbol[sym];
    if (!closes) return '';
    return DeskSpark.sparkSvg(closes);
  }
  var noteBySymbol = {};
  var openNotePill = null;
  var openNoteBtn = null;

  function escapeHtml(v) {
    return String(v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function closeNotePill() {
    if (openNotePill && openNotePill.parentNode) openNotePill.parentNode.removeChild(openNotePill);
    openNotePill = null; openNoteBtn = null;
  }
  function toggleNotePill(btn) {
    var symbol = btn.getAttribute('data-symbol');
    var text = noteBySymbol[symbol];
    if (!text) return;
    if (openNoteBtn === btn) { closeNotePill(); return; }
    closeNotePill();
    var pill = document.createElement('div');
    pill.className = 'note-pill';
    pill.setAttribute('role', 'button');
    pill.setAttribute('tabindex', '0');
    pill.setAttribute('aria-label', 'Dismiss note about ' + symbol);
    pill.textContent = text;
    pill.addEventListener('click', function () { closeNotePill(); });
    pill.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); closeNotePill(); } });
    document.body.appendChild(pill);
    var rect = btn.getBoundingClientRect();
    var w = Math.min(320, window.innerWidth - 32);
    var left = Math.max(16, Math.min(rect.left, window.innerWidth - w - 16));
    pill.style.width = w + 'px';
    pill.style.left = left + 'px';
    pill.style.top = (rect.bottom + 6) + 'px';
    openNotePill = pill; openNoteBtn = btn;
  }

  function money(v) {
    if (v === null || v === undefined || typeof v !== 'number' || !isFinite(v)) return '—';
    return (v < 0 ? '-$' : '$') + Math.abs(v).toFixed(2);
  }
  function formatValue(r) {
    var v = r.price;
    if (v === null || v === undefined) return '—';
    if (r.unit === 'pct') return v.toFixed(2) + '%';
    if (r.unit === 'points') return v.toFixed(2);
    if (r.unit === 'fx') return v.toFixed(4);
    return money(v);
  }
  function pct(v) {
    if (v === null || v === undefined) return 'n/a';
    return (v > 0 ? '+' : '') + v.toFixed(2) + '%';
  }
  function signCls(v) {
    if (v === null || v === undefined) return '';
    if (v > 0) return 'up';
    if (v < 0) return 'down';
    return 'flat';
  }
  function dayText(r) {
    if (r.dayChange === null || r.dayChange === undefined) return '—';
    var sign = r.dayChange > 0 ? '+' : '';
    if (r.unit === 'pct') return sign + r.dayChange.toFixed(2) + ' pp (' + pct(r.dayChangePct) + ')';
    if (r.unit === 'points') return sign + r.dayChange.toFixed(2) + ' pts (' + pct(r.dayChangePct) + ')';
    if (r.unit === 'fx') return sign + r.dayChange.toFixed(4) + ' (' + pct(r.dayChangePct) + ')';
    return (r.dayChange < 0 ? '-$' : sign + '$') + Math.abs(r.dayChange).toFixed(2) + ' (' + pct(r.dayChangePct) + ')';
  }
  function fmtIso(iso) {
    var p = (iso || '').split('-');
    var MN = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    if (p.length !== 3) return iso;
    return (+p[2]) + ' ' + MN[+p[1] - 1] + ' ' + p[0];
  }
  function etParts(d) {
    var parts = new Intl.DateTimeFormat('en-US', {
      timeZone: 'America/New_York', weekday: 'short', month: 'short',
      day: 'numeric', year: 'numeric', hour: 'numeric', minute: 'numeric', hour12: false
    }).formatToParts(d);
    var o = {};
    parts.forEach(function (x) { o[x.type] = x.value; });
    return o;
  }
  // Desk fix 1: session close (ET minutes) for the quote's own date —
  // 5:00 PM for futures/FX (WTI, GOLD, USDCAD, DXY), 3:00 PM for US10Y, else the NYSE
  // close from et.js (early-close aware), 4:00 PM when et.js is
  // missing or the date has no session. A quote stamped before that on
  // a weekday is intraday; weekend stamps are the Friday close.
  function quoteIsIntraday(r, qt) {
    var d = new Date(qt * 1000);
    var p = etParts(d);
    if (p.weekday === 'Sat' || p.weekday === 'Sun') return false;
    var mins = (+p.hour % 24) * 60 + (+p.minute);
    var closeAt = 960;
    if (r.symbol === 'WTI' || r.symbol === 'GOLD' || r.symbol === 'USDCAD' || r.symbol === 'DXY') closeAt = 1020;
    else if (r.symbol === 'US10Y') {
      // Dwight PR #85 review (17 Dec 2026): the 10-year yield's last
      // stamp of a trading day is 2:59 PM ET and holds overnight, so its
      // own session close is 3:00 PM ET (a 2:59 PM stamp is the close).
      // On an NYSE early-close day the earlier NYSE close is used.
      closeAt = 900;
      if (window.ET && window.ET.closeMin) {
        try {
          var isoT = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit' }).format(d);
          var nyClose = window.ET.closeMin(isoT);
          if (nyClose && nyClose < closeAt) closeAt = nyClose;
        } catch (e) { closeAt = 900; }
      }
    }
    else if (window.ET && window.ET.closeMin) {
      try {
        var iso = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit' }).format(d);
        closeAt = window.ET.closeMin(iso) || 960;
      } catch (e) { closeAt = 960; }
    }
    // One-minute grace: a close print stamped 3:59:59 PM is the close.
    return mins < closeAt - 1;
  }
  function etTimeLabel(d) {
    try {
      return new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', hour: 'numeric', minute: '2-digit', hour12: true }).format(d) + ' ET';
    } catch (e) { return ''; }
  }
  // Caption key for a dated row: "16 Dec 2026 close" for a real close,
  // "intraday as of 8:40 AM ET 17 Dec 2026" for an intraday quote.
  function datedLabel(r) {
    var d = r._closeDate || fmtIso(packAsOf);
    if (r._intraday && r._asOfTime) return 'intraday as of ' + r._asOfTime + ' ' + d;
    return d + ' close';
  }
  function etDateLabel(d) {
    var p = etParts(d);
    return p.day + ' ' + p.month + ' ' + p.year;
  }
  function marketOpenNow(now) {
    var p = etParts(now ? new Date(now) : new Date());
    var weekday = p.weekday;
    if (weekday === 'Sat' || weekday === 'Sun') return false;
    var mins = (+p.hour % 24) * 60 + (+p.minute);
    // Holiday / early-close aware (et.js, loaded on this page): on a
    // NYSE holiday there is no session at all, and on an early-close day
    // (e.g. Fri 27 Nov 2026, 1:00 PM ET) the session ends at 780 min.
    // Without this, a stale holiday quote stamped fresh by the pipeline
    // reads Live. FAILS CLOSED when et.js did not load: without the
    // holiday calendar a weekday holiday could read Live, so no ET
    // means not Live (the page still renders the dated close).
    if (!window.ET || !window.ET.today || !window.ET.closeMin) return false;
    var close = window.ET.closeMin(window.ET.today(now ? new Date(now) : new Date()));
    if (!close) return false;
    return mins >= 570 && mins < close;
  }
  // CME Globex full closures for energy/metals (WTI/GOLD): the Globex
  // session is closed all day on New Year's Day, Good Friday and
  // Christmas Day. On other NYSE holidays (e.g. MLK Day, Presidents
  // Day) Globex energy/metals DO trade, so only these three dates per
  // year close the futures window. Same dates as the NYSE list in
  // et.js (HOL); keep in sync when that list extends.
  // Thanksgiving is NOT a full closure: energy/metals halt at 2:30 PM
  // ET Thursday, reopen 6:00 PM ET for the Friday session, and close
  // early at 2:45 PM ET Friday (CME holiday schedule, verified Nov
  // 2026) — see CME_HALT / CME_EARLY below. Treating Thanksgiving as
  // closed all day hid the Thursday morning session and the Friday
  // early close.
  // (2027-12-25 and 2028-01-01 are Saturdays, covered by the weekend
  // check; 2027-12-24 is a CME early close, not a full closure — the
  // 30-min freshness gate marks it dated after the last quote ages.)
  var CME_CLOSED = {
    '2026-01-01': 1, '2026-04-03': 1, '2026-12-25': 1,
    '2027-01-01': 1, '2027-03-26': 1, '2027-12-25': 1,
    '2028-04-14': 1, '2028-12-25': 1
  };
  // Thanksgiving Thursday (energy/metals): halt 2:30 PM ET (870 min),
  // reopen 6:00 PM ET (1080 min) for the Friday session.
  var CME_HALT = { '2026-11-26': 1, '2027-11-25': 1, '2028-11-23': 1 };
  var CME_HALT_MIN = 870, CME_REOPEN_MIN = 1080;
  // Friday after Thanksgiving (energy/metals): early close 2:45 PM ET.
  var CME_EARLY = { '2026-11-27': 885, '2027-11-26': 885, '2028-11-24': 885 };
  // CME Globex futures hours (ET): Sun 6:00 p.m. through Fri 5:00 p.m.,
  // excluding the daily 5:00-6:00 p.m. maintenance break. Saturday is
  // fully closed; Sunday daytime (before 6:00 p.m.) is closed.
  function futuresOpenNow(now) {
    var p = etParts(now ? new Date(now) : new Date());
    var weekday = p.weekday;
    var mins = (+p.hour % 24) * 60 + (+p.minute);
    if (weekday === 'Sat') return false;
    // FAILS CLOSED when et.js did not load: the closure/halt/early
    // dates below are keyed by the ET calendar date, so without ET a
    // holiday quote could read Live. No ET means not Live.
    if (!window.ET || !window.ET.today) return false;
    var today = window.ET.today(now ? new Date(now) : new Date());
    // Globex is closed all day on the CME full closures (above) — a
    // holiday quote stamped fresh by the pipeline must not read Live.
    if (CME_CLOSED[today]) return false;
    // Thanksgiving Thursday: open until the 2:30 PM halt, closed
    // 2:30-6:00 PM, open again from the 6:00 PM reopen.
    if (CME_HALT[today]) return mins < CME_HALT_MIN || mins >= CME_REOPEN_MIN;
    // Friday after Thanksgiving: the session that reopened Thursday
    // evening closes early at 2:45 PM ET.
    if (CME_EARLY[today]) return mins < CME_EARLY[today];
    if (weekday === 'Sun') return mins >= 1080;
    if (weekday === 'Fri') return mins < 1020;
    return !(mins >= 1020 && mins < 1080);
  }

  // FX / overnight rule (USDCAD, DXY): spot FX trades almost around
  // the clock, and prices.json keeps updating these quotes overnight —
  // NYSE stock hours (9:30-4:00) would label a live 2 AM quote dated.
  // The FX week runs Sunday 5:00 PM ET through Friday 5:00 PM ET
  // (no daily break in spot FX; Saturday is closed). No holiday
  // calendar here — FX trades through US holidays — so the 30-min
  // freshness gate in mergeList is what keeps a stale quote dated.
  // DXY is an index of FX rates, so it shares the rule.
  function fxOpenNow(now) {
    var p = etParts(now ? new Date(now) : new Date());
    var weekday = p.weekday;
    var mins = (+p.hour % 24) * 60 + (+p.minute);
    if (weekday === 'Sat') return false;
    if (weekday === 'Sun') return mins >= 1020;
    if (weekday === 'Fri') return mins < 1020;
    return true;
  }

  // isLiveFn(r): clock rule for this list's rows. Stocks pass nothing
  // (stock hours for every row); indicators pass a per-symbol split
  // (futures hours for WTI/GOLD, stock hours for US10Y/VIX).
  function mergeList(srcRows, prices, isLiveFn) {
    var out = srcRows.map(function (r) {
      var copy = {};
      Object.keys(r).forEach(function (k) { copy[k] = r[k]; });
      copy._src = 'snapshot';
      copy._closeDate = null;
      return copy;
    });
    if (!prices || !prices.stocks) return out;
    var updated = Date.parse(prices.updated);
    // (No fileFresh fallback for Live: a fresh file stamp says nothing
    // about this symbol's quote — see the qtValid note below.)
    out.forEach(function (r) {
      var q = prices.stocks[r.symbol];
      if (!q || typeof q.c !== 'number' || !(q.c > 0) ||
          typeof q.pc !== 'number' || !(q.pc > 0)) return;
      r.price = q.c;
      r.prevClose = q.pc;
      r.dayChange = q.c - q.pc;
      r.dayChangePct = (q.c / q.pc - 1) * 100;
      if (r.baseClose !== null && r.baseClose !== undefined) {
        r.ytdPct = (q.c / r.baseClose - 1) * 100;
      }
      // Freshness by the symbol's own pipeline timestamp where present
      // (Finnhub quote time / Yahoo regularMarketTime); otherwise the
      // file stamp. A stale quote never reads Live, even in hours.
      // A quote with a missing, zero, or implausible timestamp can
      // never read Live: the file stamp is NOT a fallback for Live
      // (prices.yml refreshes `updated` on every run, even one where
      // every fetch failed, so a fresh file says nothing about this
      // symbol's quote). A millisecond timestamp is rejected too — a
      // seconds value times 1000 would land far in the future and read
      // Live forever. An invalid timestamp falls through to 'close'
      // with the file's date, never to Live.
      var qt = Number(q.t);
      var qtValid = (qt > 0 && qt < 1e11);
      var fresh = qtValid ? (Date.now() - qt * 1000) < 30 * 60 * 1000 : false;
      var inHours = isLiveFn ? isLiveFn(r) : marketOpenNow();
      r._intraday = false;
      r._asOfTime = null;
      if (fresh && inHours) {
        r._src = 'live';
      } else {
        r._src = 'close';
        // Desk fix 1 (17 Dec 2026, Portfolio review): a dated quote is a
        // CLOSE only when its own timestamp is at/after that session's
        // close. A pre-market or in-session quote (US10Y/VIX stamped
        // 8:40 AM ET) is an intraday quote and the caption says so,
        // with its time — it never reads "close".
        if (qtValid && quoteIsIntraday(r, qt)) {
          r._intraday = true;
          r._asOfTime = etTimeLabel(new Date(qt * 1000));
        }
        // Date the quote itself belongs to, not the file-write date:
        // a morning file carrying yesterday's closes must say yesterday.
        r._closeDate = qtValid ? etDateLabel(new Date(qt * 1000))
          : (!isNaN(updated) ? etDateLabel(new Date(updated)) : fmtIso(packAsOf));
      }
    });
    return out;
  }
  function indicatorLiveFn(r, now) {
    if (r.symbol === 'WTI' || r.symbol === 'GOLD') return futuresOpenNow(now);
    if (r.symbol === 'USDCAD' || r.symbol === 'DXY') return fxOpenNow(now);
    return marketOpenNow(now);
  }

  // Test hook (same pattern as window.__psDeskSpark above): the clock
  // rules are pure except for window.ET, so the node harness can drive
  // them with explicit timestamps instead of the live clock.
  window.__psDeskClock = { marketOpenNow: marketOpenNow, futuresOpenNow: futuresOpenNow, fxOpenNow: fxOpenNow, indicatorLiveFn: indicatorLiveFn, etParts: etParts, quoteIsIntraday: quoteIsIntraday };

  // Phase 3 speed (1): one delivery path only. The direct
  // ScreenerChartUpdate call and the 'screener-rows' event below
  // reached the same comparison-chart render, so every tick rendered
  // the chart twice with the same rows. The event stays: it also feeds
  // the indicator chart's state.rows (and the modal's live refresh),
  // which the direct call never did. window.ScreenerChartUpdate is
  // left defined in screener-chart.js as a legacy hook; nothing calls
  // it now.
  function notifyChart() {
    if (typeof CustomEvent !== 'undefined') {
      window.dispatchEvent(new CustomEvent('screener-rows', { detail: rows }));
      // Live-feel (experimental): the candle modal also needs the
      // indicator rows (their _src live/close verdicts), which the stock
      // event above does not carry. indRows is built by mergeList with
      // the same freshness/market-hours gate (indicatorLiveFn), so this
      // dispatch carries the gated rows, not raw quotes.
      window.dispatchEvent(new CustomEvent('screener-ind-rows', { detail: indRows }));
    }
  }

  function statusLine(list) {
    if (pricesFailed) return 'Pipeline quotes unavailable on this load — rows show their ' + fmtIso(packAsOf) + ' closes, not live quotes.';
    var live = list.filter(function (r) { return r._src === 'live'; }).map(function (r) { return r.symbol; });
    var close = list.filter(function (r) { return r._src === 'close'; });
    var snap = list.filter(function (r) { return r._src === 'snapshot'; }).map(function (r) { return r.symbol; });
    if (list.length && live.length === list.length) return 'Live — site pipeline, market hours.';
    if (close.length === list.length) {
      // Dated rows may belong to different dates now (e.g. futures break
      // today vs stock close yesterday): group by close date instead of
      // lumping every dated row under the first row's date.
      var groups = {};
      close.forEach(function (r) { var d = datedLabel(r); (groups[d] = groups[d] || []).push(r.symbol); });
      var gs = Object.keys(groups).map(function (d) { return d + ' for ' + groups[d].join(', '); });
      var gsTxt = gs.join(' · ');
      return gsTxt.charAt(0).toUpperCase() + gsTxt.slice(1) + ' — site pipeline, not a live quote.';
    }
    if (snap.length === list.length) return fmtIso(packAsOf) + ' closes from the data pack — not live quotes.';
    var parts = [];
    if (live.length) parts.push('Live for ' + live.join(', '));
    if (close.length) {
      var groups2 = {};
      close.forEach(function (r) { var d = datedLabel(r); (groups2[d] = groups2[d] || []).push(r.symbol); });
      Object.keys(groups2).forEach(function (d) { parts.push(d + ' for ' + groups2[d].join(', ')); });
    }
    if (snap.length) parts.push(fmtIso(packAsOf) + ' closes for ' + snap.join(', ') + ' (no pipeline quote)');
    var pTxt = parts.join(' · ');
    return pTxt.charAt(0).toUpperCase() + pTxt.slice(1) + '.';
  }

  function renderStatus() {
    var s = document.getElementById('stocks-status');
    if (s) s.textContent = statusLine(rows);
    var i = document.getElementById('indicators-status');
    if (i) i.textContent = statusLine(indRows);
  }

  function updatePills() {
    var gainer = null, loser = null;
    rows.forEach(function (r) {
      if (r.dayChangePct === null || r.dayChangePct === undefined) return;
      if (!gainer || r.dayChangePct > gainer.dayChangePct) gainer = r;
      if (!loser || r.dayChangePct < loser.dayChangePct) loser = r;
    });
    var gv = document.getElementById('pill-gainer-val');
    var lv = document.getElementById('pill-loser-val');
    if (gv && gainer) { gv.textContent = gainer.symbol + ' ' + pct(gainer.dayChangePct); gv.className = signCls(gainer.dayChangePct); }
    if (lv && loser) { lv.textContent = loser.symbol + ' ' + pct(loser.dayChangePct); lv.className = signCls(loser.dayChangePct); }
  }

  function visible() {
    var q = state.q.trim().toLowerCase();
    var out = rows.filter(function (r) {
      if (state.filter === 'gainers' && !(r.dayChangePct > 0)) return false;
      if (state.filter === 'losers' && !(r.dayChangePct < 0)) return false;
      if (q && (r.symbol + ' ' + r.name).toLowerCase().indexOf(q) === -1) return false;
      return true;
    });
    var key = state.sortKey, dir = state.sortDir;
    out.sort(function (a, b) {
      if (key === 'price') {
        if (a.price === null) return 1;
        if (b.price === null) return -1;
      }
      var av = a[key], bv = b[key];
      if (av === null || av === undefined) return 1;
      if (bv === null || bv === undefined) return -1;
      if (typeof av === 'string') return av.localeCompare(bv) * dir;
      return (av - bv) * dir;
    });
    return out;
  }

  // JAZZED REDESIGN (30 Oct 2026, from the mockup Sunil approved): the
  // live data, merge, clock split, status lines, pills, search/filter/
  // sort and chart feed are all unchanged — only the presentation
  // changed, from tables to cards (stocks) and KPI tiles (indicators).
  // Cards are iPhone-first (one column at 390px, no horizontal scroll);
  // the move bar shows only the size of today's move, never history.
  // A card gets the 'loser' highlight when its day change is -5% or
  // worse (the mockup's biggest-faller rule, applied to live values).
  function unitLabel(r) {
    if (r.symbol === 'WTI') return '$/barrel';
    if (r.symbol === 'GOLD') return '$/troy oz';
    if (r.symbol === 'US10Y') return '%';
    if (r.symbol === 'VIX') return 'points';
    if (r.symbol === 'DIA') return 'USD';
    if (r.symbol === 'QQQ') return 'USD';
    if (r.symbol === 'USDCAD') return 'USD per CAD';
    if (r.symbol === 'DXY') return 'points';
    return '';
  }
  // Desk speed (candidate 8, 16 Dec 2026): patch-render the cards.
  // render() used to rebuild both grids with one innerHTML per tick,
  // so every 5-min refresh destroyed and recreated all 24 card/tile
  // nodes (sparklines included) even when one price moved — and a
  // focused card lost focus on every tick. patchCards reconciles by
  // data-symbol instead: a card whose HTML string is unchanged keeps
  // its exact DOM node untouched; a changed card keeps its node too
  // (attributes + innerHTML synced in place, so focus survives);
  // sort/filter/search reorders move the existing nodes; only a
  // symbol with no node yet is parsed fresh, and symbols no longer
  // shown are removed. The HTML strings are built exactly as before,
  // so the painted output (notes, sparklines, loser highlight) is
  // identical — only the DOM churn is gone. The per-container cache
  // holds the last HTML string per symbol; a symbol filtered out is
  // pruned, so its return always parses fresh.
  var cardHtmlCache = {};
  function patchCards(container, items) {
    if (!container) return;
    var key = container.id || 'cards';
    var cache = cardHtmlCache[key] || (cardHtmlCache[key] = {});
    var existing = {};
    Array.prototype.forEach.call(container.children || [], function (ch) {
      var sym = ch.getAttribute && ch.getAttribute('data-symbol');
      if (sym && !existing[sym]) existing[sym] = ch;
    });
    var keep = {};
    items.forEach(function (it, i) {
      keep[it.symbol] = 1;
      var node = existing[it.symbol];
      if (!node || cache[it.symbol] !== it.html) {
        var tmp = document.createElement('div');
        tmp.innerHTML = it.html;
        var fresh = tmp.firstElementChild || tmp.firstChild;
        if (node && fresh && node.tagName === fresh.tagName) {
          Array.prototype.slice.call(node.attributes || []).forEach(function (a) {
            if (!fresh.hasAttribute(a.name)) node.removeAttribute(a.name);
          });
          Array.prototype.forEach.call(fresh.attributes || [], function (a) {
            if (node.getAttribute(a.name) !== a.value) node.setAttribute(a.name, a.value);
          });
          if (node.innerHTML !== fresh.innerHTML) node.innerHTML = fresh.innerHTML;
        } else if (node && fresh) {
          container.replaceChild(fresh, node);
          node = fresh;
        } else if (fresh) {
          node = fresh;
        }
        cache[it.symbol] = it.html;
      }
      var cur = container.children[i];
      if (node && cur !== node) container.insertBefore(node, cur || null);
    });
    for (var j = container.children.length - 1; j >= 0; j--) {
      var ch = container.children[j];
      var sym2 = ch.getAttribute && ch.getAttribute('data-symbol');
      if (!sym2 || !keep[sym2]) container.removeChild(ch);
    }
    Object.keys(cache).forEach(function (k) { if (!keep[k]) delete cache[k]; });
  }
  // Test hook (same pattern as window.__psDeskTick below).
  window.__psDeskPatch = { patchCards: patchCards };

  function render() {
    if (!rows.length && !indRows.length) return;
    var body = document.getElementById('screener-body');
    if (body) {
      var list = visible();
      /* Year in the YTD label (§4): derived from the pack's asOf (the
         latest session), so the tiles read "2027 YTD" once 2027 data
         lands — the pack-writing step keeps baseClose at the prior
         year-end, so the % beside the label is already that year's. */
      var ytdYear = String(packAsOf || '').slice(0, 4);
      var ytdLbl = ytdYear ? ytdYear + ' YTD' : 'YTD';
      /* "About YTD" note (§4): the SPCX exception is 2026-only — from
         the first 2027 session SPCX uses the 31 Dec 2026 base, so the
         clause drops out. */
      var ytdNote = document.getElementById('ytd-about-note');
      if (ytdNote) {
        ytdNote.textContent = ytdYear
          ? ytdLbl + ' is vs the 31 Dec ' + (+ytdYear - 1) + ' close' + (ytdYear <= '2026' ? ', except SPCX (since listing 12 Jun 2026)' : '') + '. Tap a card for weekly candles.'
          : 'YTD is vs the 31 Dec 2025 close, except SPCX (since listing 12 Jun 2026). Tap a card for weekly candles.';
      }
      noteBySymbol = {};
      patchCards(body, list.map(function (r) {
        if (r.note) noteBySymbol[r.symbol] = r.note;
        var noteBtn = r.note ? ' <button type="button" class="note-btn" data-symbol="' + escapeHtml(r.symbol) + '" aria-label="More about ' + escapeHtml(r.symbol) + '">+</button>' : '';
        var cls = signCls(r.dayChangePct);
        var sp = sparkFor(r.symbol);
        var chartLabel = (r.ytdBasis === 'listing')
          ? ('Open ' + r.symbol + ' chart since listing')
          : ('Open ' + r.symbol + ' ' + ytdLbl + ' chart');
        var html = '<article class="card' + ((r.dayChangePct !== null && r.dayChangePct !== undefined && r.dayChangePct <= -5) ? ' loser' : '') + '" data-symbol="' + escapeHtml(r.symbol) + '" tabindex="0" aria-label="' + escapeHtml(chartLabel) + '">'
          + '<div class="top"><div><div class="sym">' + escapeHtml(r.symbol) + '</div><div class="nm">' + escapeHtml(r.name) + noteBtn + '</div></div>'
          + '<div><div class="price">' + money(r.price) + '</div><span class="day-pill ' + cls + '">' + dayText(r) + '</span></div></div>'
          + '<div class="meta"><span class="ytd">' + (r.ytdBasis === 'listing' ? 'Since listing' : ytdLbl) + ' <b class="' + signCls(r.ytdPct) + '">' + pct(r.ytdPct) + '</b>'
          + (r.ytdBasis === 'listing' ? '<div class="row-note">Since listing 12 Jun 2026</div>' : '') + '</span>'
          + sp
          + '<span class="card-chart" aria-hidden="true">' + CHART_ICON + '</span></div></article>';
        return { symbol: r.symbol, html: html };
      }));
      var count = document.getElementById('screener-count');
      if (count) count.textContent = list.length + ' of ' + rows.length + ' shown';
      var empty = document.getElementById('screener-empty');
      if (empty) {
        var q = state.q.trim();
        empty.hidden = list.length > 0 || !rows.length;
        empty.textContent = empty.hidden ? ''
          : (q ? 'No matches for \u201c' + q + '\u201d. Try another symbol or name.'
               : 'No stocks match the current filter.');
      }
      body.classList.remove('is-loading'); body.removeAttribute('aria-busy');
    }
    var itbody = document.getElementById('indicators-body');
    if (itbody) {
      patchCards(itbody, indRows.map(function (r) {
        if (r.note) noteBySymbol[r.symbol] = r.note;
        var noteBtn = r.note ? ' <button type="button" class="note-btn" data-symbol="' + escapeHtml(r.symbol) + '" aria-label="More about ' + escapeHtml(r.symbol) + '">+</button>' : '';
        var cls = signCls(r.dayChangePct);
        var sp = sparkFor(r.symbol);
        var html = '<div class="tile" data-symbol="' + escapeHtml(r.symbol) + '" tabindex="0" role="button" aria-label="Open ' + escapeHtml(r.name) + ' chart"><div class="k">' + escapeHtml(r.name) + ' · ' + unitLabel(r) + '</div>'
          + '<div class="v">' + formatValue(r) + '</div><div class="d ' + cls + '">' + dayText(r) + '</div>'
          + (sp ? '<div class="spark-row">' + sp + '</div>' : '')
          + '<div class="u">' + noteBtn + '</div>'
          + '<span class="tile-chart" aria-hidden="true">' + CHART_ICON + '</span></div>';
        return { symbol: r.symbol, html: html };
      }));
      itbody.classList.remove('is-loading'); itbody.removeAttribute('aria-busy');
    }
    updatePills();
    renderStatus();
  }

  function sortBy(key) {
    if (state.sortKey === key) state.sortDir = -state.sortDir;
    else { state.sortKey = key; state.sortDir = key === 'symbol' ? 1 : -1; }
    render();
  }

  function fetchPricesOnce(url, headers) {
    var c = window.AbortController ? new AbortController() : null;
    var t = c ? setTimeout(function () { c.abort(); }, 8000) : 0;
    var opts = { cache: 'no-store', signal: c ? c.signal : undefined };
    if (headers) opts.headers = headers;
    return fetch(url, opts)
      .then(function (res) { if (t) clearTimeout(t); if (!res.ok) throw new Error(res.status); return res.json(); })
      .then(function (j) {
        if (!j || !j.stocks || typeof j.stocks !== 'object' || Array.isArray(j.stocks)) throw new Error('bad prices');
        return j;
      })
      .catch(function (e) { if (t) clearTimeout(t); throw e; });
  }
  function fetchPrices() {
    return fetchPricesOnce(PRICES_URL + '?t=' + Date.now())
      .catch(function () {
        return fetchPricesOnce(PRICES_MIRROR_URL, { 'Accept': 'application/vnd.github.raw+json' });
      })
      .catch(function () { return null; });
  }

  // CF-3: Worker fetch (same 8s abort as fetchPrices). Any failure —
  // network, HTTP error, bad JSON — is null; the caller falls back
  // to prices.json for every symbol.
  function fetchWorkerDirect() {
    var c = window.AbortController ? new AbortController() : null;
    var t = c ? setTimeout(function () { c.abort(); }, 8000) : 0;
    return fetch(WORKER_URL, { cache: 'no-store', signal: c ? c.signal : undefined })
      .then(function (res) { if (t) clearTimeout(t); if (!res.ok) throw new Error(res.status); return res.json(); })
      .catch(function () { if (t) clearTimeout(t); return null; });
  }
  // One shared Worker fetch (SHOULD #7): screener.js, screener-chart.js
  // and btcchart.js all read the same live-quote Worker. The first
  // caller fetches; concurrent callers share the in-flight promise,
  // and a settled answer is reused for 55s (the Worker's own
  // server-side cache), so the three scripts' load-time calls collapse
  // to one network fetch while the 5-min refresh still fetches fresh.
  // A failed fetch is cached the same way — every caller falls back
  // on null, and the next fetch is at most 55s away, so a down Worker
  // is not hammered once per caller. Exposed as window.__psWorkerFetch
  // so the other two scripts can use it without a new script tag; each
  // falls back to its own direct fetch when the helper is absent (e.g.
  // btcchart.js on a page without screener.js).
  var WORKER_TTL_MS = 55 * 1000;
  var workerSharedAt = 0, workerSharedPromise = null;
  function fetchWorkerShared() {
    var now = Date.now();
    if (workerSharedPromise && (now - workerSharedAt) < WORKER_TTL_MS) return workerSharedPromise;
    workerSharedAt = now;
    workerSharedPromise = fetchWorkerDirect();
    return workerSharedPromise;
  }
  if (!window.__psWorkerFetch) window.__psWorkerFetch = fetchWorkerShared;
  function fetchWorker() { return fetchWorkerShared(); }

  // Pack fetch (SHOULD #8): the screener-pack / spark-pack fetches had
  // no timeout — a hung fetch left the page on its loading skeleton.
  // Same 8s abort as the quote fetches, plus cache:'no-store' so a
  // stale ?v= pin can never serve a stale pack (the pin stays in the
  // URL; no-store makes freshness not depend on it).
  function fetchPackOnce(url) {
    var c = window.AbortController ? new AbortController() : null;
    var t = c ? setTimeout(function () { c.abort(); }, 8000) : 0;
    return fetch(url, { cache: 'no-store', signal: c ? c.signal : undefined })
      .then(function (res) { if (t) clearTimeout(t); if (!res.ok) throw new Error(res.status); return res.json(); })
      .catch(function (e) { if (t) clearTimeout(t); throw e; });
  }
  function fetchPack(url) {
    return fetchPackOnce(url).catch(function (e) {
      // Second origin: the same shipped file from the raw main branch
      // (strip the ?v= pin — the branch copy is the file itself).
      if (url.indexOf('assets/data/') !== 0) throw e;
      return fetchPackOnce(PACK_MIRROR_BASE + url.split('?')[0]);
    });
  }
  // Build the effective prices-shaped object the merge below reads:
  // Worker entries win per symbol, but only when they carry a usable
  // c + pc; prices.json fills every gap, including the 5 symbols the
  // Worker never serves (WTI, GOLD, US10Y, VIX, DXY) and any symbol
  // the Worker omits (e.g. USDCAD if OANDA:USD_CAD returns nothing
  // live). `updated` is the newer of the two sources, for the
  // file-freshness fallback in mergeList when a quote has no t.
  function mergeQuotes(worker, prices) {
    var stocks = {};
    if (prices && prices.stocks && typeof prices.stocks === 'object') {
      Object.keys(prices.stocks).forEach(function (k) { stocks[k] = prices.stocks[k]; });
    }
    var wAsOf = NaN;
    if (worker && worker.stocks && typeof worker.stocks === 'object') {
      Object.keys(worker.stocks).forEach(function (k) {
        var q = worker.stocks[k];
        if (q && typeof q.c === 'number' && q.c > 0 && typeof q.pc === 'number' && q.pc > 0) stocks[k] = q;
      });
      if (typeof worker.asOf === 'string') wAsOf = Date.parse(worker.asOf);
    }
    var updated = (prices && typeof prices.updated === 'string') ? prices.updated : null;
    if (!isNaN(wAsOf) && (!updated || Date.parse(updated) < wAsOf)) updated = new Date(wAsOf).toISOString();
    return { updated: updated, stocks: stocks };
  }
  function hasQuotes(eff) {
    return !!(eff && eff.stocks && typeof eff.stocks === 'object' && Object.keys(eff.stocks).length > 0);
  }

  // Phase 3 speed (4): skip the re-render when a tick changes
  // nothing. The signature is the full JSON of both row lists plus
  // pricesFailed, so it covers every field render() / statusLine() /
  // notifyChart() and the chart's live-feel read can see: price,
  // prevClose, dayChange, dayChangePct, ytdPct, _src, _closeDate — and
  // the live-feel inputs (row._src + row.price drive state.liveOn in
  // the indicator chart). A whole-row compare is deliberate: a future
  // row field cannot silently escape a hand-listed subset. mergeList
  // rebuilds rows in a fixed key order, so the JSON is deterministic
  // across ticks. The desk-live today-point refresh in refreshLive is
  // NOT skipped: it fetches its own file on its own cadence, so
  // unchanged tick quotes do not imply an unchanged point.
  var lastTickSig = null;
  // Optional args are the test seam: with none it signs the live rows.
  function tickSignature(r, ir, pf) {
    return JSON.stringify([
      r === undefined ? rows : r,
      ir === undefined ? indRows : ir,
      pf === undefined ? pricesFailed : pf
    ]);
  }
  // Merge one fetched quote set into the rows and paint only if the
  // painted state actually changed. Returns true when it rendered.
  function applyTick(eff) {
    pricesFailed = !hasQuotes(eff);
    rows = mergeList(packRows, eff);
    indRows = mergeList(packIndicators, eff, indicatorLiveFn);
    setSpyBridge(eff);
    var sig = tickSignature();
    if (sig === lastTickSig) return false;
    lastTickSig = sig;
    render();
    notifyChart();
    return true;
  }
  // Test hook (same pattern as window.__psDeskSpark above): the
  // tick-skip decision is pure given rows / indRows / pricesFailed.
  window.__psDeskTick = { signature: tickSignature, applyTick: applyTick };

  function refreshLive() {
    if (!packRows.length) return;
    Promise.all([fetchWorker(), fetchPrices()]).then(function (pair) {
      var eff = mergeQuotes(pair[0], pair[1]);
      applyTick(eff);
      // The comparison chart's desk-live/Worker today-point is fetched
      // once at load; re-fetch it on the same 5-min tick so the point
      // does not go stale ~20 min after load while the cards keep
      // refreshing. No-op if the chart script is not on the page.
      if (typeof window.ScreenerChartRefreshDeskLive === 'function') window.ScreenerChartRefreshDeskLive();
    });
  }

  // SPY bridge for the comparison chart: SPY is a benchmark, not a
  // Desk card row, so the chart cannot read it from `rows`. Stash the
  // merged Finnhub quote here (refreshed every 5 min) for the chart's
  // today-point. The chart checks the quote's own freshness before
  // using it, so a stale bridge never becomes a point.
  function setSpyBridge(eff) {
    var spyQ = eff && eff.stocks && eff.stocks['SPY'];
    window.__psSpy = (spyQ && typeof spyQ.c === 'number' && spyQ.c > 0) ? { c: spyQ.c, t: spyQ.t } : null;
  }

  // Phase 3 speed (6): the 5-min refresh timer runs only while the tab
  // is visible. A hidden tab kept polling every 5 min (the old
  // visibilitychange handler only refreshed on return — it never
  // stopped the timer). Hide clears the timer; show refreshes at once
  // and restarts it. The timer starts only after the first successful
  // load (startRefreshTimer no-ops until packRows exists), so a failed
  // load never leaves a polling timer behind.
  var refreshTimer = null;
  function startRefreshTimer() {
    if (refreshTimer !== null || !packRows.length) return;
    refreshTimer = setInterval(refreshLive, 5 * 60 * 1000);
  }
  function stopRefreshTimer() {
    if (refreshTimer !== null) { clearInterval(refreshTimer); refreshTimer = null; }
  }
  document.addEventListener('visibilitychange', function () {
    if (document.hidden) { stopRefreshTimer(); return; }
    // Tab return (SHOULD #4): refresh the tiles too, not just the
    // comparison chart — refreshLive() re-fetches the Worker +
    // prices.json for the cards/tiles AND re-fetches the chart's
    // today-point (the desk-live refresh inside refreshLive),
    // so a tab left open overnight is current on return instead of
    // waiting for the next 5-min tick. The shared Worker promise
    // dedupes this with any in-flight fetch.
    if (packRows.length) { refreshLive(); startRefreshTimer(); }
  });

  // Phase 3 speed (5): start the data fetches at script-eval time (the
  // script tag sits at the end of <body>, so the tile containers already
  // exist), not after DOMContentLoaded — the pack + quote fetches overlap
  // the rest of the page parse instead of queueing behind it. Every DOM
  // touch in the chain is guarded (render() / renderStatus() no-op when
  // their elements are absent; restoreScrollY() no-ops with nothing
  // saved; the error path checks its elements), so an early resolve is
  // safe even if the script tag ever moves above the containers.
  // DOMContentLoaded below now only wires event bindings.
  function startDataLoad() {
    /* Sparklines (enhancements 6): one slim combined file, fetched in
       parallel with the pack; a missing or stale pack just means no
       sparklines — tiles render as before. */
    fetchPack('assets/data/spark-pack.json?v=spk1')
      .then(function (data) {
        if (data && data.symbols && typeof data.symbols === 'object' && DeskSpark.isFresh(data.asOf, Date.now())) {
          sparkBySymbol = data.symbols;
          render();
        }
      })
      .catch(function () { /* no sparklines */ });
    return fetchPack('assets/data/screener-pack.json?v=dia3')
      .then(function (data) {
        packRows = data.rows || [];
        packIndicators = data.indicators || [];
        packAsOf = data.asOf || PACK_ASOF;
        return Promise.all([fetchWorker(), fetchPrices()]);
      })
      .then(function (pair) {
        var eff = mergeQuotes(pair[0], pair[1]);
        applyTick(eff);
        // First render populated the tile grids, so the document is
        // near full height: restore the saved scroll position now.
        // This runs once — a later render() (e.g. the 5-min refresh)
        // must never yank the page.
        restoreScrollY();
        // Second attempt: the comparison-chart section populates after
        // this render (cmp-daily fetch), so the document can still grow
        // after the first restore clamped to the then-max. Re-apply the
        // saved offset once the page is full height — but only if the
        // user has not moved it themselves. Deliberately a timer after
        // the first render, NOT a load listener: load fires before the
        // first render (subresources finish before the data fetches do),
        // so a load-time restore clamped to the short document and the
        // saver then clobbered the good value with it. Once Friday's
        // CLS fix reserves the grid heights, the first restore is
        // already against the full height and this is a no-op.
        setTimeout(function () { if (!userMoved) restoreScrollY(); }, 2000);
        startRefreshTimer();
      })
      .catch(function () {
        var b = document.getElementById('screener-body');
        if (b) { b.innerHTML = '<p>Screener data could not be loaded.</p>'; b.classList.remove('is-loading'); b.removeAttribute('aria-busy'); } /* Batch B finding 7: <tr> in a <div> is dropped by the browser */
        var ib = document.getElementById('indicators-body');
        if (ib) { ib.innerHTML = '<p>Screener data could not be loaded.</p>'; ib.classList.remove('is-loading'); ib.removeAttribute('aria-busy'); }
      });
  }
  startDataLoad();

  document.addEventListener('DOMContentLoaded', function () {
    document.addEventListener('click', function (e) {
      var btn = e.target.closest ? e.target.closest('.note-btn') : null;
      if (btn) { toggleNotePill(btn); return; }
      if (openNotePill && !(e.target.closest && e.target.closest('.note-pill'))) closeNotePill();
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') closeNotePill();
    });
    window.addEventListener('scroll', closeNotePill, { passive: true, capture: true });
    /* Batch B bug 5 (revised 24 Nov 2026): the floating 'Live BTC Chart'
       pill overlaps stock tile prices. The old version hid it on any
       scroll and showed it 200ms after scrolling stopped, so it sat on
       the bottom-center tile whenever the user paused. Direction-based:
       it is out of the way while scrolling down and back when the user
       scrolls up (or is at the top). Strengthened 24 Nov 2026 (Sunil:
       FIXED, not half fixed — the pill must NEVER cover a tile): a
       timer alone still leaves it on a tile for the delay after the
       user pauses, and moving it bottom-right cannot guarantee it
       either (at 390px the tile grid is single-column full-width, so
       every bottom position is over a tile). So the guarantee is a
       live overlap check: the pill is only ever visible while its rect
       intersects NO tile rect, in any scroll state. "Tile" means both
       tile kinds — the 16 stock cards (#screener-body .card) and the
       8 indicator tiles (#indicators-body .tile). The direction logic
       decides the intent to show; the overlap check vetoes showing
       whenever a tile is underneath. A 1s timer re-checks after
       scrolling stops, and a resize re-checks too. Tiles render
       asynchronously after the data loads, so the pill state is also
       re-checked whenever either tile container changes (a
       MutationObserver — this covers the initial render and every
       5-minute refresh, filter, sort and search re-render), once
       subresources have loaded, and once webfonts settle — otherwise
       the pill could sit visible over tiles that did not exist when
       the page first evaluated it. 1s, not 2.5s, because the overlap
       check, not the timer, is now the guarantee, so the timer only
       needs to catch layout changes promptly and never hides a pill
       that is safely placed. */
    var clockFloat = document.querySelector('.clock-float'), lastScrollY = window.scrollY || window.pageYOffset || 0, pillHideTimer = null, pillScrollingDown = false;
    var pillTilesCache = null; // tile list cached; MutationObserver below invalidates on re-render
    function pillOverlapsTile() {
      if (!clockFloat) return false;
      var pr = clockFloat.getBoundingClientRect();
      if (!pillTilesCache) pillTilesCache = document.querySelectorAll('#screener-body .card[data-symbol], #indicators-body .tile[data-symbol]');
      var tiles = pillTilesCache;
      for (var i = 0; i < tiles.length; i++) {
        var tr = tiles[i].getBoundingClientRect();
        if (tr.bottom <= 0 || tr.top >= window.innerHeight) continue;
        if (pr.left < tr.right && pr.right > tr.left && pr.top < tr.bottom && pr.bottom > tr.top) return true;
      }
      return false;
    }
    function refreshPill() {
      if (!clockFloat) return;
      var show = !pillScrollingDown && !pillOverlapsTile();
      clockFloat.classList.toggle('scroll-hide', !show);
    }
    // Pill throttle (optional #2): the overlap check reads tile rects,
    // so it runs at most once per frame — never on every scroll event.
    // In-page scrolls (the modal's scrollable content, horizontal
    // scrollers) are ignored: they arrive here via capture but move no
    // tile in the viewport, so they must not re-run the check.
    var pillRafQueued = false;
    function queuePillRefresh() {
      if (pillRafQueued) return;
      pillRafQueued = true;
      (window.requestAnimationFrame || function (f) { setTimeout(f, 16); })(function () {
        pillRafQueued = false;
        refreshPill();
      });
    }
    if (clockFloat) {
      window.addEventListener('scroll', function (e) {
        if (e.target !== document) return;
        var y = window.scrollY || window.pageYOffset || 0;
        if (pillHideTimer) { clearTimeout(pillHideTimer); pillHideTimer = null; }
        pillScrollingDown = (y > lastScrollY && y > 0);
        lastScrollY = y;
        queuePillRefresh();
        pillHideTimer = setTimeout(queuePillRefresh, 1000);
      }, { passive: true, capture: true });
      window.addEventListener('resize', refreshPill);
      window.addEventListener('load', refreshPill);
      if (document.fonts && document.fonts.ready) document.fonts.ready.then(refreshPill);
      if (typeof MutationObserver !== 'undefined') {
        var pillObs = new MutationObserver(function () { pillTilesCache = null; refreshPill(); });
        ['screener-body', 'indicators-body'].forEach(function (id) {
          var el = document.getElementById(id);
          if (el) pillObs.observe(el, { childList: true, subtree: true });
        });
      }
      refreshPill();
    }
    // Scroll-position saving (25 Nov 2026): throttled to once per
    // frame, same pattern as Friday's pill throttle — never on every
    // scroll event. Also saved on pagehide and when the tab hides,
    // which is the 30-min return path (iOS evicts the background tab;
    // the saved offset is what the next load restores). userMoved
    // tracks real user gestures (wheel/touch), not the programmatic
    // restore scrolls, so the delayed second attempt above only runs
    // before the user has moved the page themselves.
    var scrollSaveQueued = false;
    window.addEventListener('scroll', function () {
      if (scrollSaveQueued) return;
      scrollSaveQueued = true;
      (window.requestAnimationFrame || function (f) { setTimeout(f, 16); })(function () {
        scrollSaveQueued = false;
        saveScrollY();
      });
    }, { passive: true, capture: true });
    window.addEventListener('pagehide', saveScrollY);
    document.addEventListener('visibilitychange', function () { if (document.hidden) saveScrollY(); });
    ['wheel', 'touchmove'].forEach(function (ev) {
      window.addEventListener(ev, function () { userMoved = true; }, { passive: true });
    });
    window.addEventListener('resize', closeNotePill);
    var search = document.getElementById('screener-search');
    // Phase 3 speed (2): debounce the search render ~150 ms — every
    // keystroke re-rendered both tile grids, so fast typing queued a
    // render per key. state.q updates at once (a later render always
    // reads the latest query); only the render waits for the pause.
    var searchTimer = null;
    if (search) search.addEventListener('input', function (e) {
      state.q = e.target.value;
      if (searchTimer) clearTimeout(searchTimer);
      searchTimer = setTimeout(render, 150);
    });
    document.querySelectorAll('[data-filter]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        state.filter = btn.getAttribute('data-filter');
        document.querySelectorAll('[data-filter]').forEach(function (b) { b.classList.toggle('active', b === btn); });
        render();
      });
    });
    document.querySelectorAll('[data-sort]').forEach(function (th) {
      th.addEventListener('click', function () {
        document.querySelectorAll('[data-sort]').forEach(function (b) { b.classList.toggle('active', b === th); });
        sortBy(th.getAttribute('data-sort'));
      });
    });
  });
})();
