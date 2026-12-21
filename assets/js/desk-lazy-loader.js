/* Desk lazy-load (19 Dec 2026): the indicator/stock pill-chart engine
   (screener-indicator-chart.js, ~148 KB / ~44 KB gz) used to load and
   parse on every Desk visit, even when no pill was ever tapped. This
   tiny stub replaces it in screener.html:
   - caches the latest screener-rows / screener-ind-rows payloads and
     replays them into the engine the moment it loads, so a chart
     opened after idle-prefetch never paints from stale/absent rows;
   - loads the engine on first pill tap/click/Enter/Space (shared
     promise: concurrent taps share one script), on hover/focus/touch
     intent, or at idle (skipped on Save-Data / 2G);
   - shows the modal immediately with reserved canvas height and a
     plain loading status; a failed load keeps the modal up with a
     Retry button instead of a dead tap;
   - latest-symbol-wins: closing the placeholder, or tapping another
     pill while loading, invalidates the earlier request.
   Once the engine is in, this stub steps aside completely — every
   later tap goes straight to the engine's own handlers. */
(function () {
  'use strict';
  var ENGINE_SRC = 'assets/js/screener-indicator-chart.js?v=deskta16';
  var INDICATORS = { GOLD: 1, WTI: 1, US10Y: 1, VIX: 1, DIA: 1, QQQ: 1, USDCAD: 1, DXY: 1 };
  var STOCKS = { TSLA: 1, PLTR: 1, MSTR: 1, IBIT: 1, MU: 1, META: 1, SPCX: 1, 'BRK.B': 1, AAPL: 1, AMZN: 1, MSFT: 1, NFLX: 1, SPOT: 1, XYZ: 1, GOOGL: 1, NVDA: 1 };

  var loaded = false;
  var loadPromise = null;
  var requestToken = 0;
  var pending = null; // {symbol, kind:'tile'|'card'} awaiting the engine
  var latestRows = null;
  var latestIndRows = null;

  function el(id) { return document.getElementById(id); }

  // --- latest live rows cache (replayed into the engine on load) ---
  window.addEventListener('screener-rows', function (e) { latestRows = (e && e.detail) || []; });
  window.addEventListener('screener-ind-rows', function (e) { latestIndRows = (e && e.detail) || []; });
  function replayRows() {
    if (latestRows) window.dispatchEvent(new CustomEvent('screener-rows', { detail: latestRows }));
    if (latestIndRows) window.dispatchEvent(new CustomEvent('screener-ind-rows', { detail: latestIndRows }));
  }

  function loadEngine() {
    if (loaded) return Promise.resolve();
    if (loadPromise) return loadPromise;
    loadPromise = new Promise(function (resolve, reject) {
      var s = document.createElement('script');
      s.src = ENGINE_SRC;
      s.async = true;
      s.setAttribute('data-desk-lazy-engine', '1');
      s.onload = function () {
        if (!window.IndicatorChart) {
          loadPromise = null;
          if (s.parentNode) s.parentNode.removeChild(s);
          reject(new Error('chart engine did not initialise'));
          return;
        }
        loaded = true;
        replayRows();
        resolve();
      };
      s.onerror = function () {
        loadPromise = null; // a retry must really retry
        if (s.parentNode) s.parentNode.removeChild(s);
        reject(new Error('chart engine failed to load'));
      };
      (document.body || document.documentElement).appendChild(s);
    });
    return loadPromise;
  }

  // --- placeholder modal (same shell the engine opens into) ---
  function showPlaceholder(symbol) {
    var m = el('ind-modal');
    if (!m) return;
    var t = el('ind-title');
    if (t) t.textContent = symbol + ' — loading chart…';
    var st = el('ind-status');
    if (st) st.textContent = 'Loading chart…';
    var r = el('ind-retry');
    if (r) r.style.display = 'none';
    m.classList.add('open');
    m.classList.add('lazy-loading');
    m.setAttribute('aria-hidden', 'false');
    m.setAttribute('aria-busy', 'true');
  }
  function showFailure() {
    var m = el('ind-modal');
    if (m) { m.classList.remove('lazy-loading'); m.setAttribute('aria-busy', 'false'); }
    var st = el('ind-status');
    if (st) st.textContent = 'The chart could not load. Check your connection and tap Retry.';
    var r = el('ind-retry');
    if (r) r.style.display = 'inline-block';
  }
  function closePlaceholder() {
    requestToken++;
    pending = null;
    var m = el('ind-modal');
    if (!m) return;
    m.classList.remove('open');
    m.classList.remove('lazy-loading');
    m.setAttribute('aria-hidden', 'true');
    m.setAttribute('aria-busy', 'false');
  }

  function openPending(token) {
    if (token !== requestToken || !pending) return; // superseded / closed
    var want = pending;
    pending = null;
    var m = el('ind-modal');
    if (m) { m.classList.remove('lazy-loading'); m.setAttribute('aria-busy', 'false'); }
    // Re-find the pill: patch-render may have replaced the node the
    // user tapped while the engine was loading.
    var sel = (want.kind === 'tile' ? '.tile' : '.card') + '[data-symbol="' + want.symbol + '"]';
    var target = document.querySelector(sel);
    if (target) target.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
  }

  function requestOpen(symbol, kind) {
    var token = ++requestToken;
    pending = { symbol: symbol, kind: kind };
    showPlaceholder(symbol);
    loadEngine().then(function () { openPending(token); }, function () {
      if (token === requestToken) showFailure();
    });
  }

  function pillFor(target) {
    if (!target || !target.closest) return null;
    if (target.closest('.note-btn')) return null; // "+" note keeps its own job
    var tile = target.closest('.tile[data-symbol]');
    if (tile && INDICATORS[tile.getAttribute('data-symbol')]) {
      return { symbol: tile.getAttribute('data-symbol'), kind: 'tile' };
    }
    var card = target.closest('.card[data-symbol]');
    if (card && STOCKS[card.getAttribute('data-symbol')]) {
      return { symbol: card.getAttribute('data-symbol'), kind: 'card' };
    }
    return null;
  }

  document.addEventListener('click', function (e) {
    if (loaded) return; // engine owns clicks now (incl. our synthetic one)
    if (e.target.closest && e.target.closest('#ind-close')) { closePlaceholder(); return; }
    if (e.target.closest && e.target.closest('#ind-retry')) {
      if (pending) requestOpen(pending.symbol, pending.kind);
      return;
    }
    var m = el('ind-modal');
    if (m && m.classList.contains('open') && e.target === m) { closePlaceholder(); return; }
    var pill = pillFor(e.target);
    if (!pill) return;
    e.preventDefault();
    requestOpen(pill.symbol, pill.kind);
  }, true);

  document.addEventListener('keydown', function (e) {
    if (loaded) return;
    if (e.key === 'Escape') {
      var m = el('ind-modal');
      if (m && m.classList.contains('open')) closePlaceholder();
      return;
    }
    if (e.key !== 'Enter' && e.key !== ' ') return;
    var t = e.target;
    if (!t || !t.getAttribute || t.getAttribute('data-symbol') == null || !t.classList) return;
    var sym = t.getAttribute('data-symbol');
    if (t.classList.contains('tile') && INDICATORS[sym]) {
      e.preventDefault();
      requestOpen(sym, 'tile');
    } else if (t.classList.contains('card') && STOCKS[sym]) {
      e.preventDefault();
      requestOpen(sym, 'card');
    }
  }, true);

  // Intent prefetch: hover / focus / first touch on a pill starts the
  // engine load so the tap that follows is usually instant. Load only,
  // never opens anything; failures are silent here (the tap retries).
  function intent(e) {
    if (loaded || loadPromise) return;
    if (pillFor(e.target)) loadEngine().catch(function () {});
  }
  document.addEventListener('pointerover', intent, { passive: true });
  document.addEventListener('focusin', intent);
  document.addEventListener('touchstart', intent, { passive: true });

  // Idle prefetch after first paint settles. Skipped when the user has
  // asked to save data or is on a 2G-class link — a tap still loads.
  function idlePrefetch() {
    var c = navigator.connection;
    if (c && (c.saveData || /(^|-)2g$/.test(c.effectiveType || ''))) return;
    loadEngine().catch(function () {});
  }
  function scheduleIdle() {
    if (window.requestIdleCallback) window.requestIdleCallback(idlePrefetch, { timeout: 3000 });
    else setTimeout(idlePrefetch, 1500);
  }
  if (/^#share=desk(&|$)/.test(location.hash)) {
    loadEngine().then(replayRows, function () {});
  }
  if (document.readyState === 'complete') scheduleIdle();
  else window.addEventListener('load', scheduleIdle);

  // Test hook (same pattern as the other Desk hooks).
  window.__psDeskLazy = {
    state: function () {
      return { loaded: loaded, loading: !!loadPromise, pending: pending ? pending.symbol : null,
        hasRows: !!latestRows, hasIndRows: !!latestIndRows, engineSrc: ENGINE_SRC };
    },
    load: loadEngine
  };
})();
