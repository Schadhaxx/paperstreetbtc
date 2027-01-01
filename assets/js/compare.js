/* Compare (compare/) + Custom calculator (custom/): daily closes loaded live from the data branch history.json (same source as the homepage); embedded closes are a fallback only.
   Compare refresh (test branch, Nov 2026): tap-to-refresh + as-of note, no polling. See compare-refresh-build-package-2026-11-02.md.
   pvChart ranges (future-proofing, Rev 6 report §1): ['1W','1M','3M','6M',<year pills>,'1Y','Max'], default the current year. 1D removed (was last two closes, misleading across BTC/stock calendars). 1Y = 12 months back (trailing, not a calendar year). Year pills are generated from the data (the years present in history.json): the current-year pill reads e.g. '2027 YTD', a completed year reads bare e.g. '2026'; 'Max' is the whole series from the 31 Dec 2025 launch base; the pill reads 'Max (since launch)'. A year pill is a window onto the continuous series — the return is vs that year's base (the last session on or before 31 Dec of the prior year), the dollars stay continuous from launch. ?range=<year|Max|…> deep-links a view. */
window.psC=window.psC||function(d,l){return document.documentElement.getAttribute('data-theme')==='light'?l:d;};
(function(){
/* ---- Compare chart, native canvas (Nov 2026, after Stage 4) ----
   Rebuild of the Portfolio Lab Compare chart as native canvas, reusing
   the Stage 2/Stage 4 approach (cmpNiceTicks = Chart.js nice ticks,
   cmpTraceLine = Chart.js Catmull-Rom spline, copied from s2.js with a
   cmp- prefix so they cannot collide with btcchart-panel.js or s2.js,
   which share global scope on some pages). The native chart is the only
   renderer: Chart.js and its fallback were removed on 20 Nov 2026
   (drawNativeCmp returns false on any failure, e.g. a canvas under 40px;
   the resize / visibility redraw below then retries it). */
let cmpNativeDrawn = false; /* true while the native Compare chart is on the canvas */
let cmpHover = -1; /* hovered date index, -1 = none */
let cmpNativeGeom = null;
let cmpMarker = null; /* {lbls, datasets, xs, plot} of the last native draw */

/* Shareable calculator links (enhancements 4, 21 Nov 2026): pure
   encode/decode for the setup hash. No DOM access here, so the node
   test (tests/test_cmp_share.js) can eval this block directly — the
   same pattern as CmpMath in screener-chart.js.
   Hash form: #s=<sleeve>&d=<YYYY-MM-DD>&a=<amount>&v=<SPOT|IBIT|FBTC>[&x=<amt>@<date>,...]
   A setup equal to the defaults encodes to '' (no hash), so a plain
   /compare/ link still opens the default setup. Dates are validated
   exactly like calc() does (ISO, on/after 2026-01-01); anything
   invalid falls back to its default instead of breaking the link. */
var PsShare = (function () {
  function validDate(d){ return typeof d === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(d) && !isNaN(Date.parse(d + 'T00:00:00Z')) && d >= '2026-01-01'; }
  function validAmount(a){ return typeof a === 'number' && isFinite(a) && a > 0; }
  function decodeHash(hash, sleeves){
    if (typeof hash !== 'string' || !hash) return null;
    var p, out = { s: null, d: null, a: null, v: null, x: [] };
    try { p = new URLSearchParams(hash); } catch (e) { return null; }
    var s = p.get('s');
    if (s && sleeves.indexOf(s) !== -1) out.s = s;
    var d = p.get('d');
    if (validDate(d)) out.d = d;
    var a = p.get('a');
    if (a !== null && a !== '') { var n = +a; if (validAmount(n)) out.a = n; }
    var v = p.get('v');
    if (v === 'SPOT' || v === 'IBIT' || v === 'FBTC') out.v = v;
    var x = p.get('x');
    if (x) x.split(',').forEach(function (part) {
      var m = part.split('@');
      if (m.length !== 2) return;
      var amt = +m[0];
      if (validAmount(amt) && validDate(m[1])) out.x.push({ amt: amt, dt: m[1] });
    });
    if (!out.s && !out.d && !out.a && !out.v && !out.x.length) return null;
    return out;
  }
  function encodeSetup(setup, sleeves, defaults){
    var s = (setup.s && sleeves.indexOf(setup.s) !== -1) ? setup.s : defaults.s;
    var d = validDate(setup.d) ? setup.d : defaults.d;
    var a = validAmount(setup.a) ? setup.a : defaults.a;
    var v = (setup.v === 'IBIT' || setup.v === 'FBTC') ? setup.v : 'SPOT';
    var xs = (setup.x || []).filter(function (e) { return validAmount(e.amt) && validDate(e.dt); });
    if (s === defaults.s && d === defaults.d && a === defaults.a && v === defaults.v && !xs.length) return '';
    var parts = ['s=' + encodeURIComponent(s), 'd=' + d, 'a=' + String(a), 'v=' + v];
    if (xs.length) parts.push('x=' + xs.map(function (e) { return String(e.amt) + '@' + e.dt; }).join(','));
    return parts.join('&');
  }
  return { validDate: validDate, validAmount: validAmount, decodeHash: decodeHash, encodeSetup: encodeSetup };
})();
window.__psShare = PsShare;

var cmpNiceNum = window.PSChartMath.niceNum;
var cmpNiceTicks = window.PSChartMath.niceTicks;
var cmpTraceLine = window.PSChartMath.traceLine;
var cmpRoundRect = window.PSChartMath.roundRect;
/* y tick label: the Chart.js callback is v=>'%'; trim trailing zeros. */
function cmpFmtPct(v){
  if (v == null || isNaN(v)) return '—';
  return (+v).toFixed(2).replace(/\.?0+$/, '') + '%';
}
/* Local copies of run()'s fp/usd (those are scoped inside run(); the
   native tooltip needs them here). Keep in sync if they change. */
function cmpFp(x){ return (x >= 0 ? '+' : '') + x.toFixed(2) + '%'; }
function cmpUsd(x, m){ m = m || 0; return (typeof x !== 'number' || !isFinite(x)) ? '—' : (x < 0 ? '-$' : '$') + Math.abs(x).toLocaleString('en-US', { minimumFractionDigits: m, maximumFractionDigits: m }); }
/* Tooltip row, replicating the Chart.js label callback in compare.js:
   phone (<520px): "Label: +x.xx%"; desktop: "Label: $raw (+x.xx% vs range
   start)". The phone form strips the BTC provisional/backup parenthetical. */
function cmpTipRow(ds, i){
  var y = ds.data[i];
  var lbl = ds.label;
  if (window.innerWidth < 520){
    lbl = lbl.replace(/ \((?:close (?:provisional until [^)]*|from backup source until Yahoo's final bar)|backup close)\)/, '');
    return { c: ds.borderColor, n: lbl, v: cmpFp(y) };
  }
  return { c: ds.borderColor, n: lbl, v: cmpUsd(ds.raw[i], 2) + ' (' + cmpFp(y) + ' vs range start)' };
}
function drawNativeCmp(lbls, datasets){
  /* Draws the Compare chart natively on #pvChart, reading the same dataset
     objects draw() builds (label, raw, data, borderColor,
     backgroundColor, borderWidth, pointRadius, tension). Returns true on
     success, false on any failure (a later resize retries it).
     Colours match the old Chart.js config exactly (tick #9aa6bc/#475569,
     x grid rgba(255,255,255,.05)/rgba(15,23,42,.08), y grid
     rgba(255,255,255,.05)). Y axis is % change from the first close in
     range; the tooltip replicates the Chart.js label callback. */
  try{
    var cv = document.getElementById('pvChart');
    if (!cv || !cv.getContext) return false;
    var ctx = cv.getContext('2d');
    cv.style.display = 'block'; cv.style.width = '100%'; cv.style.height = '100%';
    var dpr = window.devicePixelRatio || 1;
    var W = cv.clientWidth, H = cv.clientHeight;
    if (!(W > 40) || !(H > 40)) return false;
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    var FONT = '12px Inter, system-ui, -apple-system, "Segoe UI", sans-serif';
    var TFONT = '11px Inter, system-ui, -apple-system, "Segoe UI", sans-serif';
    var BFONT = '700 12px Inter, system-ui, -apple-system, "Segoe UI", sans-serif';
    var TICK = psC('#9aa6bc', '#475569');
    var XGRID = psC('rgba(255,255,255,.05)', 'rgba(15,23,42,.08)');
    var YGRID = psC('rgba(255,255,255,.05)', 'rgba(15,23,42,.08)');
    /* data range over all visible series */
    var lo = Infinity, hi = -Infinity;
    datasets.forEach(function(ds){
      ds.data.forEach(function(v){ if (v != null && !isNaN(v)){ if (v < lo) lo = v; if (v > hi) hi = v; } });
    });
    if (!isFinite(lo)) return false;
    /* legend layout (top, the Chart.js default position), wrapping rows */
    ctx.font = FONT;
    var items = datasets.map(function(ds){
      return { ds: ds, w: 12 + 4 + ctx.measureText(ds.label).width };
    });
    var gap = 16, rowH = 20, rows = [], row = [], rowW = 0;
    items.forEach(function(it){
      var w = it.w + (row.length ? gap : 0);
      if (row.length && rowW + w > W){ rows.push(row); row = []; rowW = 0; }
      row.push(it); rowW += (row.length === 1 ? it.w : w);
    });
    if (row.length) rows.push(row);
    var legendH = 4 + rows.length * rowH + 6;
    /* y ticks (Chart.js nice ticks) */
    var ticks = cmpNiceTicks(lo, hi, H - legendH - 18);
    var yTop = ticks[ticks.length - 1], yBot = ticks[0];
    ctx.font = TFONT;
    var yLabW = 0;
    ticks.forEach(function(t){ var w = ctx.measureText(cmpFmtPct(t)).width; if (w > yLabW) yLabW = w; });
    var padL = yLabW + 8, padR = 8, padT = legendH, padB = H - 18;
    var plot = { l: padL, r: W - padR, t: padT, b: padB };
    var toY = function(v){ return padT + (1 - (v - yBot) / (yTop - yBot)) * (padB - padT); };
    var n = lbls.length;
    var xs = [];
    for (var i = 0; i < n; i++) xs.push(padL + (n === 1 ? 0.5 : i / (n - 1)) * (W - padL - padR));
    /* legend */
    ctx.font = FONT; ctx.textBaseline = 'middle'; ctx.textAlign = 'left';
    rows.forEach(function(rw, ri){
      var y = 4 + ri * rowH + rowH / 2, x = 0;
      rw.forEach(function(it){
        var ds = it.ds;
        ctx.strokeStyle = ds.borderColor; ctx.lineWidth = ds.borderWidth || 2;
        ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + 12, y); ctx.stroke();
        if (ds.pointRadius){
          ctx.beginPath(); ctx.arc(x + 6, y, 3, 0, Math.PI * 2);
          ctx.fillStyle = ds.borderColor; ctx.fill();
        }
        ctx.fillStyle = TICK;
        ctx.fillText(ds.label, x + 16, y);
        x += it.w + gap;
      });
    });
    /* y gridlines + labels */
    ctx.font = TFONT;
    ticks.forEach(function(t){
      var y = toY(t);
      ctx.strokeStyle = YGRID; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(W - padR, y); ctx.stroke();
      ctx.fillStyle = TICK; ctx.textAlign = 'right';
      ctx.fillText(cmpFmtPct(t), padL - 6, y);
    });
    ctx.textAlign = 'left';
    /* x gridlines + labels (maxTicksLimit 8, auto-skip so labels never overlap) */
    var maxLW = 0;
    lbls.forEach(function(l){ var w = ctx.measureText(l).width; if (w > maxLW) maxLW = w; });
    var maxShown = Math.min(8, Math.max(1, Math.floor((W - padL - padR) / (maxLW + 10))));
    var step = Math.max(1, Math.ceil(n / maxShown));
    ctx.textAlign = 'center'; ctx.textBaseline = 'alphabetic';
    for (var xi = 0; xi < n; xi++){
      if (xi % step !== 0) continue;
      ctx.strokeStyle = XGRID; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(xs[xi], padT); ctx.lineTo(xs[xi], padB); ctx.stroke();
      ctx.fillStyle = TICK;
      /* Batch B bug 9: keep every x label fully inside the plot — the first
         label is centred on the left edge (it overlapped the y-axis ticks)
         and the last is centred on the right edge (it clipped, '2026-1'). */
      var lw = ctx.measureText(lbls[xi]).width;
      var cx = Math.max(padL + lw / 2, Math.min(W - padR - lw / 2, xs[xi]));
      ctx.fillText(lbls[xi], cx, H - 5);
    }
    ctx.textAlign = 'left';
    /* series (split into segments at nulls, like Chart.js spanGaps:false) */
    var ysByDs = datasets.map(function(ds){
      return ds.data.map(function(v){ return (v == null || isNaN(v)) ? null : toY(v); });
    });
    datasets.forEach(function(ds, di){
      var ys = ysByDs[di];
      var segX = [], segY = [];
      var flush = function(){
        if (segX.length > 1){
          ctx.beginPath();
          cmpTraceLine(ctx, segX, segY, ds.tension || 0, plot);
          ctx.strokeStyle = ds.borderColor; ctx.lineWidth = ds.borderWidth || 2;
          ctx.lineJoin = 'round'; ctx.lineCap = 'round';
          ctx.stroke();
        }
        segX = []; segY = [];
      };
      for (var j = 0; j < n; j++){
        if (ys[j] == null){ flush(); continue; }
        segX.push(xs[j]); segY.push(ys[j]);
      }
      flush();
      if (ds.pointRadius){
        for (var k = 0; k < n; k++){
          if (ys[k] == null) continue;
          ctx.beginPath(); ctx.arc(xs[k], ys[k], ds.pointRadius, 0, Math.PI * 2);
          ctx.fillStyle = ds.borderColor; ctx.fill();
        }
      }
    });
    var mk = cmpMarker ? lbls.indexOf(cmpMarker.d) : -1;
    if (mk >= 0){
      var mx = xs[mk], mc = psC('#22d3ee', '#0e7490');
      ctx.save();
      ctx.strokeStyle = mc; ctx.lineWidth = 1.5;
      if (ctx.setLineDash) ctx.setLineDash([4, 4]);
      ctx.beginPath(); ctx.moveTo(mx, padT); ctx.lineTo(mx, padB); ctx.stroke();
      if (ctx.setLineDash) ctx.setLineDash([]);
      ctx.font = TFONT; ctx.textBaseline = 'top'; ctx.textAlign = 'left';
      var ml = [], cur = '';
      (W - padL - padR < 500 ? '2027 allocation' : cmpMarker.text).split(' ').forEach(function(wd){
        var nx = cur ? cur + ' ' + wd : wd;
        if (cur && ctx.measureText(nx).width > Math.min(260, W - padL - padR - 8)){ ml.push(cur); cur = wd; } else cur = nx;
      });
      if (cur) ml.push(cur);
      var mw = Math.max.apply(null, ml.map(function(l){ return ctx.measureText(l).width; })) + 10;
      var mh = ml.length * 14 + 6;
      var mp = window.PSChartMath.markerLabelPos(datasets, xs, ysByDs, n, plot, mx, mw, mh, true);
      var bx = mp.x, by = mp.y;
      ctx.fillStyle = psC('rgba(7,11,24,.2)', 'rgba(255,255,255,.2)');
      ctx.fillRect(bx, by, mw, mh);
      ctx.fillStyle = mc;
      ml.forEach(function(l, i){ ctx.fillText(l, bx + 5, by + 4 + i * 14); });
      ctx.restore();
    }
    /* hover (index mode): guide line + enlarged points + one tooltip with
       every visible line at that date, like Chart.js interaction
       mode 'index', intersect false. */
    if (cmpHover >= 0 && cmpHover < n){
      var hx = xs[cmpHover];
      ctx.strokeStyle = 'rgba(148,163,184,.35)'; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(hx, padT); ctx.lineTo(hx, padB); ctx.stroke();
      var topY = Infinity, botY = -Infinity;
      datasets.forEach(function(ds, di){
        var y = ysByDs[di][cmpHover];
        if (y == null) return;
        if (y < topY) topY = y; if (y > botY) botY = y;
        ctx.beginPath(); ctx.arc(hx, y, 5, 0, Math.PI * 2);
        ctx.fillStyle = ds.borderColor; ctx.fill();
        ctx.beginPath(); ctx.arc(hx, y, 6.5, 0, Math.PI * 2);
        ctx.strokeStyle = 'rgba(7,11,24,.9)'; ctx.lineWidth = 1.5; ctx.stroke();
      });
      var title = lbls[cmpHover];
      var trows = [];
      datasets.forEach(function(ds){
        if (ds.data[cmpHover] == null || isNaN(ds.data[cmpHover])) return;
        trows.push(cmpTipRow(ds, cmpHover));
      });
      ctx.font = BFONT;
      var tw = ctx.measureText(title).width;
      ctx.font = FONT;
      trows.forEach(function(r){
        var w = 10 + 4 + ctx.measureText(r.n).width + 8 + ctx.measureText(r.v).width;
        if (w > tw) tw = w;
      });
      tw += 20;
      var th = 8 + 15 + 4 + trows.length * 17 + 8;
      var tx = hx + 12;
      if (hx > padL + (W - padL - padR) * 0.6) tx = hx - 12 - tw;
      tx = Math.max(4, Math.min(tx, W - tw - 4));
      var ty = topY - th - 10;
      if (ty < padT) ty = Math.min(botY + 12, H - th - 4);
      ty = Math.max(4, ty);
      cmpRoundRect(ctx, tx, ty, tw, th, 8);
      ctx.fillStyle = 'rgba(7,11,24,.94)'; ctx.fill();
      ctx.strokeStyle = 'rgba(148,163,184,.35)'; ctx.lineWidth = 1; ctx.stroke();
      ctx.font = BFONT; ctx.fillStyle = '#e8eef7'; ctx.textBaseline = 'middle';
      ctx.fillText(title, tx + 10, ty + 8 + 7);
      ctx.font = FONT;
      trows.forEach(function(r, ri){
        var ry = ty + 8 + 15 + 4 + ri * 17 + 8;
        ctx.fillStyle = r.c;
        ctx.fillRect(tx + 10, ry - 4, 10, 8);
        ctx.fillStyle = '#9aa6bc';
        ctx.fillText(r.n, tx + 24, ry);
        ctx.fillStyle = '#e8eef7'; ctx.textAlign = 'right';
        ctx.fillText(r.v, tx + tw - 10, ry);
        ctx.textAlign = 'left';
      });
      ctx.textBaseline = 'alphabetic';
    }
    cmpNativeGeom = { lbls: lbls, datasets: datasets, xs: xs, plot: plot };
    window.__CMP_NATIVE_LAYOUT = { labels: lbls.slice(), series: datasets.map(function(ds){ return ds.label; }), points: n, hover: cmpHover, marker: mk >= 0 ? cmpMarker : null };
    window.__CMP_NATIVE_HOVER = cmpHover;
    return true;
  }catch (e){ return false; }
}

function cmpNearestIndex(e){
  if (!cmpNativeGeom) return -1;
  var cv = document.getElementById('pvChart');
  var r = cv.getBoundingClientRect();
  var x = ((e.touches && e.touches[0] ? e.touches[0].clientX : e.clientX) - r.left);
  var xs = cmpNativeGeom.xs, best = 0, bd = Infinity;
  for (var i = 0; i < xs.length; i++){
    var d = Math.abs(xs[i] - x);
    if (d < bd){ bd = d; best = i; }
  }
  return best;
}
function cmpSetHover(idx){
  if (!cmpNativeDrawn || !cmpNativeGeom) return;
  if (idx !== cmpHover){
    cmpHover = idx;
    drawNativeCmp(cmpNativeGeom.lbls, cmpNativeGeom.datasets);
    window.__CMP_NATIVE_HOVER = cmpHover;
  }
}
(function cmpWireHover(){
  var cv = document.getElementById('pvChart');
  if (!cv) return;
  var hoverRaf=0,hoverEv=null;function queueHover(e){hoverEv={clientX:(e.touches&&e.touches[0]?e.touches[0].clientX:e.clientX)};if(hoverRaf)return;hoverRaf=requestAnimationFrame(function(){hoverRaf=0;cmpSetHover(cmpNearestIndex(hoverEv));});}
  cv.addEventListener('mousemove', queueHover);
  cv.addEventListener('mouseleave', function(){ cmpSetHover(-1); });
  cv.addEventListener('touchstart', function(e){ cmpSetHover(cmpNearestIndex(e)); }, { passive: true });
  cv.addEventListener('touchmove', queueHover, { passive: true });
  cv.addEventListener('touchend', function(){
    setTimeout(function(){ cmpSetHover(-1); }, 1000);
  }, { passive: true });
})();

/* Resize: coalesced via requestAnimationFrame (the Stage 2 nativeResize
   pattern — iOS fires many resize events while the toolbar collapses).
   Redraws through window.__psRedraw (draw()), set once the chart block runs.
   NOT gated on a previous successful draw: if the first draw failed
   because the canvas was under 40px (hidden/collapsed layout), a later
   resize or the tab becoming visible retries it instead of staying blank. */
var cmpRaf = 0;
function cmpResize(){
  if (cmpRaf) return;
  var f = function(){ cmpRaf = 0; if (window.__psRedraw) window.__psRedraw(); };
  cmpRaf = window.requestAnimationFrame ? window.requestAnimationFrame(f) : setTimeout(f, 16);
}
(function cmpWireResize(){
  window.addEventListener('resize', cmpResize);
  document.addEventListener('visibilitychange', function(){ if (!document.hidden) cmpResize(); });
  var cv = document.getElementById('pvChart');
  if (cv && cv.parentElement && window.ResizeObserver){
    new ResizeObserver(cmpResize).observe(cv.parentElement);
  }
})();

/* Item 14: ledger.js is the single source for sleeves and dividends;
   if it fails to load, compare.js must fail visibly on the page, not
   render an empty ledger. Assigned here (module level) so init() sees
   it; init() checks it first and stops. */
var LEDGER_MISSING=!window.PSLEDGER;
function init(){
if(LEDGER_MISSING){var e=document.getElementById('pvLedgerErr');if(e)e.textContent='Sleeve data failed to load (ledger.js did not load), so this comparison cannot run. Refresh the page; if it still shows, the site data is stale.';return;}
let CL={"2025-12-31":{"BTC":87508.828125,"MSTR":151.949997,"STRC":98.794998,"TSLA":449.720001,"PLTR":177.75,"GLD":396.309998},"2026-01-02":{"BTC":89944.695312,"MSTR":157.160004,"STRC":99.669998,"TSLA":438.070007,"PLTR":167.860001,"GLD":398.279999},"2026-01-05":{"BTC":93882.554688,"MSTR":164.720001,"STRC":99.93,"TSLA":451.670013,"PLTR":174.039993,"GLD":408.76001},"2026-01-06":{"BTC":93729.03125,"MSTR":157.970001,"STRC":99.970001,"TSLA":432.959991,"PLTR":179.710007,"GLD":413.179993},"2026-01-07":{"BTC":91308.054688,"MSTR":161.830002,"STRC":99.989998,"TSLA":431.410004,"PLTR":181.679993,"GLD":409.230011},"2026-01-08":{"BTC":91027.125,"MSTR":166.970001,"STRC":100.029999,"TSLA":435.799988,"PLTR":176.860001,"GLD":411.48999},"2026-01-09":{"BTC":90513.101562,"MSTR":157.330002,"STRC":100.029999,"TSLA":445.01001,"PLTR":177.490005,"GLD":414.470001},"2026-01-12":{"BTC":91192.992188,"MSTR":162.229996,"STRC":100.07,"TSLA":448.959991,"PLTR":179.410004,"GLD":422.230011},"2026-01-13":{"BTC":95321.78125,"MSTR":172.990005,"STRC":100.019997,"TSLA":447.200012,"PLTR":178.960007,"GLD":421.630005},"2026-01-14":{"BTC":96929.328125,"MSTR":179.330002,"STRC":100.050003,"TSLA":439.200012,"PLTR":178.399994,"GLD":425.940002},"2026-01-15":{"BTC":95551.1875,"MSTR":170.910004,"STRC":99.989998,"TSLA":438.570007,"PLTR":177.070007,"GLD":423.329987},"2026-01-16":{"BTC":95525.117188,"MSTR":173.710007,"STRC":100.010002,"TSLA":437.5,"PLTR":170.960007,"GLD":421.290009},"2026-01-20":{"BTC":88310.90625,"MSTR":160.229996,"STRC":99.120003,"TSLA":419.25,"PLTR":168.529999,"GLD":437.230011},"2026-01-21":{"BTC":89376.960938,"MSTR":163.809998,"STRC":99.550003,"TSLA":431.440002,"PLTR":165.330002,"GLD":443.600006},"2026-01-22":{"BTC":89462.453125,"MSTR":160.979996,"STRC":99.709999,"TSLA":449.359985,"PLTR":165.899994,"GLD":451.790009},"2026-01-23":{"BTC":89503.875,"MSTR":163.110001,"STRC":99.5,"TSLA":449.059998,"PLTR":169.600006,"GLD":458.0},"2026-01-26":{"BTC":88267.140625,"MSTR":160.580002,"STRC":99.050003,"TSLA":435.200012,"PLTR":167.470001,"GLD":464.700012},"2026-01-27":{"BTC":89102.570312,"MSTR":161.580002,"STRC":99.160004,"TSLA":430.899994,"PLTR":165.699997,"GLD":476.100006},"2026-01-28":{"BTC":89184.570312,"MSTR":158.449997,"STRC":98.989998,"TSLA":431.459991,"PLTR":157.350006,"GLD":494.559998},"2026-01-29":{"BTC":84561.585938,"MSTR":143.190002,"STRC":98.190002,"TSLA":416.559998,"PLTR":151.860001,"GLD":495.899994},"2026-01-30":{"BTC":84128.65625,"MSTR":149.710007,"STRC":98.989998,"TSLA":430.410004,"PLTR":146.589996,"GLD":444.950012},"2026-02-02":{"BTC":78688.765625,"MSTR":139.630005,"STRC":99.050003,"TSLA":421.809998,"PLTR":147.759995,"GLD":427.130005},"2026-02-03":{"BTC":75633.546875,"MSTR":133.259995,"STRC":98.455002,"TSLA":421.959991,"PLTR":157.880005,"GLD":454.290009},"2026-02-04":{"BTC":73019.703125,"MSTR":129.089996,"STRC":97.989998,"TSLA":406.01001,"PLTR":139.539993,"GLD":453.970001},"2026-02-05":{"BTC":62702.097656,"MSTR":106.989998,"STRC":93.669998,"TSLA":397.209991,"PLTR":130.009995,"GLD":441.880005},"2026-02-06":{"BTC":70555.390625,"MSTR":134.929993,"STRC":98.760002,"TSLA":411.109985,"PLTR":135.899994,"GLD":455.459991},"2026-02-09":{"BTC":70120.78125,"MSTR":138.440002,"STRC":99.720001,"TSLA":417.320007,"PLTR":142.910004,"GLD":467.029999},"2026-02-10":{"BTC":68793.960938,"MSTR":133.0,"STRC":99.669998,"TSLA":425.209991,"PLTR":139.509995,"GLD":462.399994},"2026-02-11":{"BTC":66991.96875,"MSTR":126.07,"STRC":100.0,"TSLA":428.269989,"PLTR":135.679993,"GLD":467.630005},"2026-02-12":{"BTC":66221.84375,"MSTR":123.0,"STRC":100.029999,"TSLA":417.070007,"PLTR":129.130005,"GLD":451.390015},"2026-02-13":{"BTC":68857.84375,"MSTR":133.880005,"STRC":99.800003,"TSLA":417.440002,"PLTR":131.410004,"GLD":462.619995},"2026-02-17":{"BTC":67494.21875,"MSTR":128.669998,"STRC":99.330002,"TSLA":410.630005,"PLTR":133.020004,"GLD":448.200012},"2026-02-18":{"BTC":66425.320312,"MSTR":125.199997,"STRC":99.5,"TSLA":411.320007,"PLTR":135.380005,"GLD":458.279999},"2026-02-19":{"BTC":66957.523438,"MSTR":129.449997,"STRC":99.660004,"TSLA":411.709991,"PLTR":134.889999,"GLD":459.559998},"2026-02-20":{"BTC":68005.421875,"MSTR":131.050003,"STRC":99.82,"TSLA":411.820007,"PLTR":135.240005,"GLD":468.619995},"2026-02-23":{"BTC":64616.738281,"MSTR":123.709999,"STRC":99.839996,"TSLA":399.829987,"PLTR":130.600006,"GLD":481.279999},"2026-02-24":{"BTC":64080.042969,"MSTR":124.610001,"STRC":99.910004,"TSLA":409.380005,"PLTR":128.839996,"GLD":474.609985},"2026-02-25":{"BTC":67960.125,"MSTR":135.649994,"STRC":99.959999,"TSLA":417.399994,"PLTR":134.190002,"GLD":473.420013},"2026-02-26":{"BTC":67453.773438,"MSTR":133.399994,"STRC":100.0,"TSLA":408.579987,"PLTR":135.940002,"GLD":477.480011},"2026-02-27":{"BTC":65881.796875,"MSTR":129.5,"STRC":100.0,"TSLA":402.51001,"PLTR":137.190002,"GLD":483.75},"2026-03-02":{"BTC":68775.851562,"MSTR":137.649994,"STRC":100.0,"TSLA":403.320007,"PLTR":145.169998,"GLD":490.0},"2026-03-03":{"BTC":68293.648438,"MSTR":132.679993,"STRC":100.010002,"TSLA":392.429993,"PLTR":147.220001,"GLD":468.140015},"2026-03-04":{"BTC":72710.578125,"MSTR":146.440002,"STRC":100.050003,"TSLA":405.940002,"PLTR":153.190002,"GLD":471.799988},"2026-03-05":{"BTC":70841.125,"MSTR":139.809998,"STRC":100.010002,"TSLA":405.549988,"PLTR":152.669998,"GLD":466.130005},"2026-03-06":{"BTC":68136.492188,"MSTR":133.529999,"STRC":100.019997,"TSLA":396.730011,"PLTR":157.160004,"GLD":473.51001},"2026-03-09":{"BTC":68402.382812,"MSTR":138.949997,"STRC":100.059998,"TSLA":398.679993,"PLTR":156.429993,"GLD":472.529999},"2026-03-10":{"BTC":69926.921875,"MSTR":138.460007,"STRC":100.019997,"TSLA":399.23999,"PLTR":151.139999,"GLD":477.859985},"2026-03-11":{"BTC":70204.882812,"MSTR":138.330002,"STRC":100.029999,"TSLA":407.820007,"PLTR":151.600006,"GLD":476.23999},"2026-03-12":{"BTC":70493.460938,"MSTR":137.339996,"STRC":100.010002,"TSLA":395.01001,"PLTR":153.5,"GLD":466.880005},"2026-03-13":{"BTC":70968.265625,"MSTR":139.669998,"STRC":99.75,"TSLA":391.200012,"PLTR":150.949997,"GLD":460.839996},"2026-03-16":{"BTC":74861.085938,"MSTR":147.520004,"STRC":99.830002,"TSLA":395.559998,"PLTR":152.720001,"GLD":460.429993},"2026-03-17":{"BTC":73922.476562,"MSTR":150.279999,"STRC":99.875,"TSLA":399.269989,"PLTR":155.080002,"GLD":459.269989},"2026-03-18":{"BTC":71245.578125,"MSTR":140.559998,"STRC":99.57,"TSLA":392.779999,"PLTR":152.770004,"GLD":444.73999},"2026-03-19":{"BTC":69912.789062,"MSTR":138.240005,"STRC":99.480003,"TSLA":380.299988,"PLTR":155.679993,"GLD":426.410004},"2026-03-20":{"BTC":70522.585938,"MSTR":135.660004,"STRC":99.550003,"TSLA":367.959991,"PLTR":150.679993,"GLD":413.380005},"2026-03-23":{"BTC":70914.859375,"MSTR":138.199997,"STRC":99.860001,"TSLA":380.850006,"PLTR":160.839996,"GLD":404.040009},"2026-03-24":{"BTC":70517.859375,"MSTR":136.25,"STRC":99.949997,"TSLA":383.029999,"PLTR":154.779999,"GLD":404.130005},"2026-03-25":{"BTC":71309.882812,"MSTR":139.130005,"STRC":99.940002,"TSLA":385.950012,"PLTR":154.960007,"GLD":416.290009},"2026-03-26":{"BTC":68791.625,"MSTR":132.929993,"STRC":99.970001,"TSLA":372.109985,"PLTR":147.559998,"GLD":400.640015},"2026-03-27":{"BTC":66338.375,"MSTR":126.029999,"STRC":99.910004,"TSLA":361.829987,"PLTR":143.059998,"GLD":414.700012},"2026-03-30":{"BTC":66691.445312,"MSTR":121.440002,"STRC":99.964996,"TSLA":355.279999,"PLTR":137.550003,"GLD":414.579987},"2026-03-31":{"BTC":68233.3125,"MSTR":124.800003,"STRC":100.019997,"TSLA":371.75,"PLTR":146.279999,"GLD":430.290009},"2026-04-01":{"BTC":68078.554688,"MSTR":122.779999,"STRC":100.0,"TSLA":381.26001,"PLTR":146.490005,"GLD":437.820007},"2026-04-02":{"BTC":66888.570312,"MSTR":119.830002,"STRC":100.0,"TSLA":360.589996,"PLTR":148.460007,"GLD":429.410004},"2026-04-06":{"BTC":68859.828125,"MSTR":127.690002,"STRC":100.0,"TSLA":352.820007,"PLTR":147.929993,"GLD":427.649994},"2026-04-07":{"BTC":71940.703125,"MSTR":123.720001,"STRC":100.0,"TSLA":346.649994,"PLTR":150.070007,"GLD":431.809998},"2026-04-08":{"BTC":71123.359375,"MSTR":128.300003,"STRC":100.0,"TSLA":343.25,"PLTR":140.759995,"GLD":434.529999},"2026-04-09":{"BTC":71767.828125,"MSTR":128.860001,"STRC":100.0,"TSLA":345.619995,"PLTR":130.490005,"GLD":437.910004},"2026-04-10":{"BTC":72979.046875,"MSTR":128.639999,"STRC":100.0,"TSLA":348.950012,"PLTR":128.059998,"GLD":437.130005},"2026-04-13":{"BTC":74484.640625,"MSTR":132.360001,"STRC":100.0,"TSLA":352.420013,"PLTR":132.369995,"GLD":435.359985},"2026-04-14":{"BTC":74181.609375,"MSTR":137.410004,"STRC":100.0,"TSLA":364.200012,"PLTR":135.699997,"GLD":445.089996},"2026-04-15":{"BTC":74805.078125,"MSTR":143.539993,"STRC":99.32,"TSLA":391.950012,"PLTR":142.149994,"GLD":440.459991},"2026-04-16":{"BTC":75152.132812,"MSTR":148.940002,"STRC":99.059998,"TSLA":388.899994,"PLTR":142.759995,"GLD":440.079987},"2026-04-17":{"BTC":77126.875,"MSTR":166.520004,"STRC":99.209999,"TSLA":400.619995,"PLTR":146.389999,"GLD":445.929993},"2026-04-20":{"BTC":75872.523438,"MSTR":170.809998,"STRC":99.32,"TSLA":392.5,"PLTR":145.889999,"GLD":442.089996},"2026-04-21":{"BTC":76352.773438,"MSTR":163.970001,"STRC":99.290001,"TSLA":386.420013,"PLTR":145.970001,"GLD":429.570007},"2026-04-22":{"BTC":78203.101562,"MSTR":179.360001,"STRC":99.440002,"TSLA":387.51001,"PLTR":152.619995,"GLD":435.26001},"2026-04-23":{"BTC":78268.953125,"MSTR":172.470001,"STRC":99.599998,"TSLA":373.720001,"PLTR":141.570007,"GLD":431.040009},"2026-04-24":{"BTC":77455.3125,"MSTR":171.020004,"STRC":99.529999,"TSLA":376.299988,"PLTR":143.089996,"GLD":433.25},"2026-04-27":{"BTC":77366.625,"MSTR":169.199997,"STRC":99.449997,"TSLA":378.670013,"PLTR":143.100006,"GLD":429.890015},"2026-04-28":{"BTC":76350.671875,"MSTR":165.710007,"STRC":99.449997,"TSLA":376.019989,"PLTR":141.179993,"GLD":421.910004},"2026-04-29":{"BTC":75776.132812,"MSTR":158.190002,"STRC":99.470001,"TSLA":372.799988,"PLTR":137.970001,"GLD":417.410004},"2026-04-30":{"BTC":76304.320312,"MSTR":165.449997,"STRC":99.75,"TSLA":381.630005,"PLTR":139.110001,"GLD":423.660004},"2026-05-01":{"BTC":78179.0,"MSTR":177.169998,"STRC":99.860001,"TSLA":390.820007,"PLTR":144.070007,"GLD":423.179993},"2026-05-04":{"BTC":79827.90625,"MSTR":183.800003,"STRC":99.949997,"TSLA":392.51001,"PLTR":146.029999,"GLD":414.709991},"2026-05-05":{"BTC":80927.054688,"MSTR":186.899994,"STRC":99.959999,"TSLA":389.369995,"PLTR":135.910004,"GLD":418.269989},"2026-05-06":{"BTC":81427.53125,"MSTR":186.820007,"STRC":99.970001,"TSLA":398.730011,"PLTR":133.789993,"GLD":430.959991},"2026-05-07":{"BTC":80009.992188,"MSTR":179.839996,"STRC":99.959999,"TSLA":411.790009,"PLTR":137.050003,"GLD":431.679993},"2026-05-08":{"BTC":80186.765625,"MSTR":187.589996,"STRC":99.989998,"TSLA":428.350006,"PLTR":137.800003,"GLD":433.769989},"2026-05-11":{"BTC":81728.296875,"MSTR":195.940002,"STRC":100.0,"TSLA":445.0,"PLTR":136.889999,"GLD":434.649994},"2026-05-12":{"BTC":80477.492188,"MSTR":184.419998,"STRC":99.989998,"TSLA":433.450012,"PLTR":136.0,"GLD":432.929993},"2026-05-13":{"BTC":79277.117188,"MSTR":178.029999,"STRC":100.0,"TSLA":445.269989,"PLTR":130.050003,"GLD":430.5},"2026-05-14":{"BTC":81051.25,"MSTR":186.970001,"STRC":100.0,"TSLA":443.299988,"PLTR":133.729996,"GLD":427.209991},"2026-05-15":{"BTC":79065.679688,"MSTR":177.419998,"STRC":99.190002,"TSLA":422.23999,"PLTR":133.990005,"GLD":417.290009},"2026-05-18":{"BTC":76954.171875,"MSTR":166.630005,"STRC":98.610001,"TSLA":409.98999,"PLTR":135.139999,"GLD":418.429993},"2026-05-19":{"BTC":76750.90625,"MSTR":164.630005,"STRC":98.989998,"TSLA":404.109985,"PLTR":135.259995,"GLD":411.5},"2026-05-20":{"BTC":77457.773438,"MSTR":165.809998,"STRC":99.160004,"TSLA":417.26001,"PLTR":137.149994,"GLD":417.399994},"2026-05-21":{"BTC":77539.171875,"MSTR":164.850006,"STRC":99.32,"TSLA":417.850006,"PLTR":137.414993,"GLD":416.98999},"2026-05-22":{"BTC":75488.242188,"MSTR":159.889999,"STRC":99.300003,"TSLA":426.01001,"PLTR":136.880005,"GLD":413.820007},"2026-05-26":{"BTC":75825.734375,"MSTR":159.929993,"STRC":99.470001,"TSLA":433.589996,"PLTR":136.600006,"GLD":414.0},"2026-05-27":{"BTC":74344.703125,"MSTR":154.199997,"STRC":99.169998,"TSLA":440.359985,"PLTR":132.509995,"GLD":408.48999},"2026-05-28":{"BTC":73536.554688,"MSTR":151.639999,"STRC":98.57,"TSLA":442.100006,"PLTR":143.339996,"GLD":412.769989},"2026-05-29":{"BTC":73372.523438,"MSTR":159.089996,"STRC":98.989998,"TSLA":435.790009,"PLTR":156.539993,"GLD":417.119995},"2026-06-01":{"BTC":71319.773438,"MSTR":149.779999,"STRC":98.07,"TSLA":415.880005,"PLTR":160.649994,"GLD":411.26001},"2026-06-02":{"BTC":66703.65625,"MSTR":136.080002,"STRC":96.709999,"TSLA":423.73999,"PLTR":152.169998,"GLD":411.950012},"2026-06-03":{"BTC":64014.367188,"MSTR":126.550003,"STRC":94.650002,"TSLA":423.700012,"PLTR":142.199997,"GLD":407.869995},"2026-06-04":{"BTC":63801.574219,"MSTR":129.369995,"STRC":95.419998,"TSLA":418.450012,"PLTR":141.699997,"GLD":411.269989},"2026-06-05":{"BTC":60922.667969,"MSTR":120.440002,"STRC":93.400002,"TSLA":391.0,"PLTR":135.529999,"GLD":396.23999},"2026-06-08":{"BTC":63090.589844,"MSTR":127.199997,"STRC":96.849998,"TSLA":408.950012,"PLTR":136.470001,"GLD":397.269989},"2026-06-09":{"BTC":61643.78125,"MSTR":117.019997,"STRC":96.18,"TSLA":396.679993,"PLTR":132.070007,"GLD":390.779999},"2026-06-10":{"BTC":61449.289062,"MSTR":115.349998,"STRC":95.809998,"TSLA":381.589996,"PLTR":130.210007,"GLD":374.579987},"2026-06-11":{"BTC":63561.054688,"MSTR":120.150002,"STRC":96.489998,"TSLA":399.149994,"PLTR":131.080002,"GLD":386.320007},"2026-06-12":{"BTC":63543.199219,"MSTR":123.970001,"STRC":94.800003,"TSLA":406.429993,"PLTR":127.989998,"GLD":386.540009},"2026-06-15":{"BTC":66289.5,"MSTR":131.139999,"STRC":95.199997,"TSLA":411.149994,"PLTR":134.710007,"GLD":396.549988},"2026-06-16":{"BTC":65600.640625,"MSTR":122.809998,"STRC":91.790001,"TSLA":404.660004,"PLTR":133.25,"GLD":397.630005},"2026-06-17":{"BTC":64418.445312,"MSTR":116.559998,"STRC":89.0,"TSLA":396.380005,"PLTR":130.630005,"GLD":388.600006},"2026-06-18":{"BTC":62896.472656,"MSTR":112.529999,"STRC":88.589996,"TSLA":400.48999,"PLTR":128.470001,"GLD":387.119995},"2026-06-22":{"BTC":63952.105469,"MSTR":109.459999,"STRC":88.790001,"TSLA":405.049988,"PLTR":119.5,"GLD":384.589996},"2026-06-23":{"BTC":62668.019531,"MSTR":103.839996,"STRC":87.309998,"TSLA":381.609985,"PLTR":116.699997,"GLD":377.320007},"2026-06-24":{"BTC":60995.132812,"MSTR":94.129997,"STRC":80.839996,"TSLA":375.529999,"PLTR":113.5,"GLD":365.920013},"2026-06-25":{"BTC":59721.675781,"MSTR":85.330002,"STRC":75.690002,"TSLA":375.119995,"PLTR":107.269997,"GLD":369.459991},"2026-06-26":{"BTC":60016.429688,"MSTR":82.309998,"STRC":74.57,"TSLA":379.709991,"PLTR":112.93,"GLD":373.630005},"2026-06-29":{"BTC":60138.378906,"MSTR":92.68,"STRC":83.669998,"TSLA":411.839996,"PLTR":115.699997,"GLD":368.579987},"2026-06-30":{"BTC":58558.859375,"MSTR":86.93,"STRC":84.860001,"TSLA":420.600006,"PLTR":116.669998,"GLD":368.380005},"2026-07-01":{"BTC":60003.757812,"MSTR":93.389999,"STRC":87.459999,"TSLA":425.299988,"PLTR":125.730003,"GLD":370.600006},"2026-07-02":{"BTC":61485.300781,"MSTR":100.769997,"STRC":87.870003,"TSLA":393.450012,"PLTR":129.300003,"GLD":378.130005},"2026-07-06":{"BTC":63995.015625,"MSTR":100.769997,"STRC":88.580002,"TSLA":419.769989,"PLTR":132.539993,"GLD":382.130005},"2026-07-07":{"BTC":63297.394531,"MSTR":97.360001,"STRC":86.559998,"TSLA":402.899994,"PLTR":134.369995,"GLD":377.48999},"2026-07-08":{"BTC":62257.574219,"MSTR":93.870003,"STRC":86.169998,"TSLA":394.059998,"PLTR":132.220001,"GLD":374.450012},"2026-07-09":{"BTC":63193.148438,"MSTR":93.889999,"STRC":85.709999,"TSLA":406.549988,"PLTR":129.039993,"GLD":378.179993},"2026-07-10":{"BTC":64127.140625,"MSTR":94.639999,"STRC":87.480003,"TSLA":407.76001,"PLTR":126.790001,"GLD":377.01001},"2026-07-13":{"BTC":62239.121094,"MSTR":92.099998,"STRC":87.019997,"TSLA":394.76001,"PLTR":130.039993,"GLD":367.130005},"2026-07-14":{"BTC":64956.113281,"MSTR":97.580002,"STRC":88.209999,"TSLA":396.179993,"PLTR":133.720001,"GLD":372.149994},"2026-07-15":{"BTC":64712.375,"MSTR":97.470001,"STRC":87.779999,"TSLA":394.459991,"PLTR":133.759995,"GLD":372.350006},"2026-07-16":{"BTC":63789.28125,"MSTR":94.029999,"STRC":85.419998,"TSLA":391.059998,"PLTR":134.440002,"GLD":364.959991},"2026-07-17":{"BTC":63899.460938,"MSTR":94.849998,"STRC":85.290001,"TSLA":380.839996,"PLTR":132.380005,"GLD":368.410004},"2026-07-20":{"BTC":65230.027344,"MSTR":97.82,"STRC":87.099998,"TSLA":369.570007,"PLTR":134.850006,"GLD":367.600006},"2026-07-21":{"BTC":66505.125,"MSTR":101.949997,"STRC":88.160004,"TSLA":378.929993,"PLTR":132.660004,"GLD":374.809998},"2026-07-22":{"BTC":66100.796875,"MSTR":100.010002,"STRC":87.449997,"TSLA":374.01001,"PLTR":124.57,"GLD":379.119995},"2026-07-23":{"BTC":65044.8125,"MSTR":93.629997,"STRC":84.940002,"TSLA":319.690002,"PLTR":123.370003,"GLD":371.519989},"2026-07-24":{"BTC":64098.496094,"MSTR":91.669998,"STRC":86.885002,"TSLA":313.029999,"PLTR":122.919998,"GLD":371.899994},"2026-07-27":{"BTC":63724.898438,"MSTR":98.650002,"STRC":88.32,"TSLA":309.220001,"PLTR":131.529999,"GLD":374.630005},"2026-07-28":{"BTC":63871.363281,"MSTR":96.160004,"STRC":88.220001,"TSLA":307.440002,"PLTR":123.529999,"GLD":369.369995},"2026-07-29":{"BTC":63908.167969,"MSTR":93.330002,"STRC":87.510002,"TSLA":298.320007,"PLTR":123.0,"GLD":371.079987},"2026-07-30":{"BTC":64725.308594,"MSTR":97.739998,"STRC":89.5,"TSLA":308.850006,"PLTR":122.260002,"GLD":377.160004},"2026-07-31":{"BTC":62813.746094,"MSTR":93.279999,"STRC":89.459999,"TSLA":311.209991,"PLTR":123.059998,"GLD":371.540009},"2026-08-03":{"BTC":63460.898438,"MSTR":94.860001,"STRC":92.32,"TSLA":322.079987,"PLTR":125.650002,"GLD":371.709991},"2026-08-04":{"BTC":64055.953125,"MSTR":97.650002,"STRC":92.529999,"TSLA":327.350006,"PLTR":162.660004,"GLD":374.160004},"2026-08-05":{"BTC":64597.5,"MSTR":98.370003,"STRC":94.099998,"TSLA":321.549988,"PLTR":158.429993,"GLD":389.640015},"2026-08-06":{"BTC":64262.113281,"MSTR":96.849998,"STRC":94.059998,"TSLA":319.529999,"PLTR":155.919998,"GLD":389.670013},"2026-08-07":{"BTC":64880.191406,"MSTR":100.010002,"STRC":95.010002,"TSLA":328.579987,"PLTR":172.009995,"GLD":398.470001},"2026-08-10":{"BTC":63910.585938,"MSTR":97.330002,"STRC":94.349998,"TSLA":330.880005,"PLTR":175.229996,"GLD":402.540009},"2026-08-11":{"BTC":63551.875,"MSTR":96.089996,"STRC":95.32,"TSLA":332.809998,"PLTR":174.940002,"GLD":400.959991},"2026-08-12":{"BTC":63402.433594,"MSTR":94.830002,"STRC":95.315002,"TSLA":327.51001,"PLTR":171.039993,"GLD":404.920013},"2026-08-13":{"BTC":63402.171875,"MSTR":97.099998,"STRC":95.769997,"TSLA":339.959991,"PLTR":179.009995,"GLD":398.959991},"2026-08-14":{"BTC":62975.59375,"MSTR":93.040001,"STRC":94.779999,"TSLA":342.269989,"PLTR":174.039993,"GLD":401.480011},"2026-08-17":{"BTC":64506.253906,"MSTR":97.68,"STRC":94.360001,"TSLA":339.299988,"PLTR":172.550003,"GLD":405.48999},"2026-08-18":{"BTC":64680.710938,"MSTR":92.519997,"STRC":94.010002,"TSLA":336.869995,"PLTR":171.539993,"GLD":398.549988},"2026-08-19":{"BTC":69266.1875,"MSTR":104.25,"STRC":95.309998,"TSLA":351.119995,"PLTR":175.190002,"GLD":413.839996},"2026-08-20":{"BTC":73032.757812,"MSTR":112.389999,"STRC":95.25,"TSLA":345.130005,"PLTR":173.960007,"GLD":415.26001},"2026-08-21":{"BTC":78335.1875,"MSTR":119.25,"STRC":96.18,"TSLA":362.859985,"PLTR":179.940002,"GLD":423.359985},"2026-08-24":{"BTC":78964.484375,"MSTR":122.629997,"STRC":97.209999,"TSLA":348.950012,"PLTR":175.889999,"GLD":426.690002},"2026-08-25":{"BTC":78564.976562,"MSTR":126.830002,"STRC":97.150002,"TSLA":350.25,"PLTR":172.729996,"GLD":428.070007},"2026-08-26":{"BTC":79027.421875,"MSTR":123.190002,"STRC":97.160004,"TSLA":345.820007,"PLTR":177.5,"GLD":421.320007},"2026-08-27":{"BTC":80257.539062,"MSTR":137.399994,"STRC":98.0,"TSLA":354.809998,"PLTR":185.929993,"GLD":422.600006},"2026-08-28":{"BTC":77830.289062,"MSTR":127.309998,"STRC":97.330002,"TSLA":348.75,"PLTR":186.289993,"GLD":408.890015},"2026-08-31":{"BTC":78548.632812,"MSTR":132.940002,"STRC":97.099998,"TSLA":367.950012,"PLTR":186.380005,"GLD":408.420013},"2026-09-01":{"BTC":77403.625,"MSTR":124.879997,"STRC":96.800003,"TSLA":356.089996,"PLTR":179.919998,"GLD":396.75},"2026-09-02":{"BTC":77300.476562,"MSTR":123.190002,"STRC":97.07,"TSLA":357.01001,"PLTR":169.460007,"GLD":402.779999},"2026-09-03":{"BTC":81271.742188,"MSTR":144.820007,"STRC":97.82,"TSLA":376.369995,"PLTR":182.529999,"GLD":410.220001},"2026-09-04":{"BTC":79671.96875,"MSTR":142.800003,"STRC":97.75,"TSLA":354.079987,"PLTR":174.330002,"GLD":406.769989},"2026-09-08":{"BTC":78438.578125,"MSTR":136.520004,"STRC":98.040001,"TSLA":368.160004,"PLTR":170.300003,"GLD":399.720001},"2026-09-09":{"BTC":78259.523438,"MSTR":132.699997,"STRC":97.849998,"TSLA":367.809998,"PLTR":169.529999,"GLD":403.350006},"2026-09-10":{"BTC":76568.125,"MSTR":128.559998,"STRC":97.970001,"TSLA":363.559998,"PLTR":165.860001,"GLD":396.359985},"2026-09-11":{"BTC":77173.796875,"MSTR":130.970001,"STRC":98.639999,"TSLA":365.440002,"PLTR":167.229996,"GLD":398.769989},"2026-09-14":{"BTC":78163.382812,"MSTR":136.940002,"STRC":98.910004,"TSLA":358.970001,"PLTR":173.309998,"GLD":392.839996},"2026-09-15":{"BTC":75612.507812,"MSTR":129.600006,"STRC":97.139999,"TSLA":356.579987,"PLTR":172.559998,"GLD":394.149994},"2026-09-16":{"BTC":76150.320312,"MSTR":126.18,"STRC":97.07,"TSLA":358.079987,"PLTR":174.339996,"GLD":391.73999},"2026-09-17":{"BTC":76403.773438,"MSTR":132.25,"STRC":98.129997,"TSLA":366.200012,"PLTR":176.240005,"GLD":398.359985},"2026-09-18":{"BTC":80901.460938,"MSTR":153.919998,"STRC":98.510002,"TSLA":364.269989,"PLTR":177.639999,"GLD":401.170013},"2026-09-21":{"BTC":86602.914062,"MSTR":168.5,"STRC":98.779999,"TSLA":375.299988,"PLTR":183.089996,"GLD":398.380005},"2026-09-22":{"BTC":86172.28125,"MSTR":167.330002,"STRC":99.059998,"TSLA":378.899994,"PLTR":184.990005,"GLD":400.070007},"2026-09-23":{"BTC":84383.007812,"MSTR":162.199997,"STRC":98.910004,"TSLA":380.119995,"PLTR":191.789993,"GLD":392.880005},"2026-09-24":{"BTC":84379.0625,"MSTR":161.610001,"STRC":98.309998,"TSLA":377.940002,"PLTR":192.589996,"GLD":391.690002},"2026-09-25":{"BTC":84034.921875,"MSTR":158.610001,"STRC":98.540001,"TSLA":372.109985,"PLTR":189.669998,"GLD":393.410004},"2026-09-28":{"BTC":83502.609375,"MSTR":157.139999,"STRC":99.099998,"TSLA":357.450012,"PLTR":187.479996,"GLD":377.910004},"2026-09-29":{"BTC":83622.429688,"MSTR":154.669998,"STRC":99.559998,"TSLA":352.839996,"PLTR":186.970001,"GLD":382.890015},"2026-09-30":{"BTC":83553.851562,"MSTR":153.089996,"STRC":99.349998,"TSLA":354.809998,"PLTR":187.050003,"GLD":380.839996},"2026-10-01":{"BTC":84853.101562,"MSTR":160.5,"STRC":99.5,"TSLA":354.109985,"PLTR":190.039993,"GLD":382.76001},"2026-10-02":{"BTC":84497.210938,"MSTR":160.009995,"STRC":99.410004,"TSLA":370.589996,"PLTR":188.75,"GLD":380.140015},"2026-10-05":{"BTC":85786.59375,"MSTR":164.429993,"STRC":99.480003,"TSLA":378.730011,"PLTR":189.399994,"GLD":379.549988},"2026-10-06":{"BTC":85557.5625,"MSTR":164.550003,"STRC":99.470001,"TSLA":380.679993,"PLTR":192.070007,"GLD":382.269989},"2026-10-07":{"BTC":83275.929688,"MSTR":153.369995,"STRC":99.43,"TSLA":377.809998,"PLTR":194.119995,"GLD":375.880005},"2026-10-08":{"BTC":81676.335938,"MSTR":151.470001,"STRC":99.449997,"TSLA":375.0,"PLTR":198.779999,"GLD":378.619995},"2026-10-09":{"BTC":82546.320312,"MSTR":154.339996,"STRC":99.654999,"TSLA":382.700012,"PLTR":209.050003,"GLD":384.579987},"2026-10-12":{"BTC":81762.5625,"MSTR":152.679993,"STRC":99.879997,"TSLA":378.029999,"PLTR":209.0,"GLD":382.149994},"2026-10-13":{"BTC":83095.125,"MSTR":152.179993,"STRC":99.900002,"TSLA":375.230011,"PLTR":208.669998,"GLD":381.670013},"2026-10-14":{"BTC":81562.492188,"MSTR":143.240005,"STRC":99.739998,"TSLA":367.160004,"PLTR":200.970001,"GLD":375.98999},"2026-10-15":{"BTC":82141.460938,"MSTR":151.289993,"STRC":99.529999,"TSLA":362.440002,"PLTR":200.5,"GLD":382.709991},"2026-10-16":{"BTC":81500.804688,"MSTR":136.830002,"STRC":97.720001,"TSLA":354.720001,"PLTR":186.029999,"GLD":382.01001},"2026-10-19":{"BTC":81853.539062,"MSTR":136.020004,"STRC":98.620003,"TSLA":368.059998,"PLTR":194.149994,"GLD":379.690002},"2026-10-20":{"BTC":82941.0,"MSTR":142.720001,"STRC":98.709999,"TSLA":373.709991,"PLTR":192.600006,"GLD":377.649994},"2026-10-21":{"BTC":84011.96875,"MSTR":153.479996,"STRC":99.199997,"TSLA":386.470001,"PLTR":201.720001,"GLD":378.950012}}, PX={"stocks": {"MSTR": {"c": 148.6, "pc": 153.48, "t": 1792679990}, "STRC": {"c": 98.87, "pc": 99.2, "t": 1792679942}}, "t": "Oct 22 10:40 AM ET"};
/* Single source (future-proofing §8): the sleeve definitions and the STRC
   dividend list live in ledger.js (window.PSLEDGER, loaded by
   compare/index.html before this file). compare.js derives its working
   copy here instead of carrying a duplicate that drifts. ledger.js uses
   4-element [record, ex, pay, dps] STRC tuples; compare.js works in
   3-element [ex, pay, amt] form. Sleeve display names live only here. */
const NAMES={berkshire:'Berkshire Killer',hodlr:'Hodler Jam Sandwich',hf:'Hedge Fund Killer',saylor:'Saylor Moon'};
const L=(function(){if(!window.PSLEDGER)console.error('ledger.js did not load — compare.js needs window.PSLEDGER');const P=window.PSLEDGER||{};const sleeves={};Object.keys(P.sleeves||{}).forEach(function(k){sleeves[k]={n:NAMES[k]||k,w:P.sleeves[k].w,div:P.sleeves[k].div};});return {base:P.base,start:P.start,sleeves:sleeves,strc:(P.strc||[]).map(function(e){return [e[1],e[2],e[3]];})};})();
const RG={};((window.PSLEDGER||{}).regimes||[]).forEach(g=>{RG[g.sleeve]=g;});
const MD=(window.PSLEDGER||{}).metaDivs||[];
const MFROM=Object.values(RG).filter(g=>g.target.META).map(g=>g.effective).sort()[0]||null;
function withMeta(c){const need=MFROM?Object.keys(c).filter(d=>d>=MFROM):[];if(!need.length)return c;
 const get=u=>fetch(u,{cache:'no-store'}).then(r=>{if(!r.ok)throw new Error('meta-closes '+r.status);return r.json()}).then(j=>{const m=j&&j.closes;if(!m||need.some(d=>!(m[d]>0)))throw new Error('meta-closes incomplete');return m});
 return get('https://raw.githubusercontent.com/Schadhaxx/paperstreetbtc/data/meta-closes.json?t='+Date.now()).catch(()=>get('../assets/data/meta-closes.json')).then(m=>{for(const d of need)c[d].META=m[d];return c});}
let BPROV=[],BFB={}; /* OI-001: BFB=fallback_sources; hoist so fetch+draw share one binding */
const isBtcFb=d=>{const base=String((BFB[d]&&BFB[d].BTC)||'yahoo').split('-')[0];return base!=='yahoo'&&base!=='ffill';};
const fbDate=()=>{const ds=Object.keys(BFB).filter(isBtcFb).sort();return ds.length?ds[ds.length-1]:null;};
const BACKUP_LBL='Spot BTC (backup close)';
const prov=()=>{const LAST=Object.keys(CL).sort().pop();if(fbDate())return true;return !!CL[LAST]&&BPROV.indexOf(LAST)>=0&&Date.now()<Date.parse(LAST+'T00:00:00Z')+864e5&&!isBtcFb(LAST);};
let pvOn=null,pvRng='YTD',refreshMsg='',refreshWired=false;
function fmtDate(iso){const M=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];const q=iso.split('-');return (+q[2])+' '+M[+q[1]-1]+' '+q[0];}
function etTime(){try{return new Date().toLocaleTimeString('en-US',{timeZone:'America/New_York',hour:'numeric',minute:'2-digit'})+' ET'}catch(e){return ''}}
/* Reusable history load: success replaces CL/BPROV/BFB/window.BX/window.BXD and returns true; failure leaves the previous closes and labels untouched and returns false. No timer calls this — only page load and the Refresh tap. HISTFB tracks the fallback: when history.json cannot be fetched, the page runs on the embedded snapshot (last close 21 Oct 2026) and the chart note says so on the page, not just in the console — a stale snapshot must never look live. */
let HISTFB=false;
function loadHistory(){return fetch('https://raw.githubusercontent.com/Schadhaxx/paperstreetbtc/data/history.json?t='+Date.now(),{cache:'no-store'}).then(r=>{if(!r.ok)throw new Error(r.status);return r.json()}).then(h=>{const c=h&&h.closes;if(!c||!c[L.base])throw new Error('bad history');return Promise.resolve(withMeta(c)).then(()=>h)}).then(h=>{const c=h.closes;CL=c;BPROV=h.btc_provisional||[];BFB=h.fallback_sources||{};BX={};for(const d in c)if(c[d].SPY!=null&&c[d].QQQ!=null)BX[d]={SPY:c[d].SPY,QQQ:c[d].QQQ,'BRK.B':c[d]['BRK.B']};if(h.divs&&h.divs.SPY&&h.divs.QQQ)BXD=h.divs;HISTFB=false;return true}).catch(e=>{console.warn('history.json unavailable, using previous closes',e);HISTFB=true;return false})}
function run(){
const D=Object.keys(CL).sort(), LAST=D[D.length-1], firstOn=d=>D.find(x=>x>=d), lastOn=d=>[...D].reverse().find(x=>x<=d);
/* Year views (future-proofing §1): the current year is the year of the
   latest session in the data, never the wall clock. yearBase(y) = the
   last session on or before 31 Dec of (y-1). ?range= deep-links a view
   (§12 Q3); the legacy 'YTD' value maps to the current year. */
const CURY=LAST.slice(0,4);
function yearBase(y){return lastOn((+y-1)+'-12-31');}
function yearList(){const ys=[];D.forEach(function(d){const y=d.slice(0,4);if(y>L.base.slice(0,4)&&ys.indexOf(y)<0)ys.push(y);});return ys;}
function isYearRng(r){return /^\d{4}$/.test(r)&&yearList().indexOf(r)>=0;}
function isValidRng(r){return r==='Max'||r==='1W'||r==='1M'||r==='3M'||r==='6M'||r==='1Y'||isYearRng(r);}
function rngLabel(r){if(isYearRng(r))return r===CURY?r+' YTD':r;if(r==='Max')return 'Max (since launch)';return r;} /* '2026 YTD', '1Y' and 'Max' are the same window until 2027 (all
    since launch), so the Max pill says so on its face — a tooltip
    would not show on a phone. The range VALUE stays 'Max'. */
let qR=null;try{qR=new URLSearchParams(location.search).get('range');}catch(e){}
if(qR&&isValidRng(qR))pvRng=qR;else if(!isValidRng(pvRng))pvRng=CURY;
function syncRangeUrl(){try{const u=new URLSearchParams(location.search);u.set('range',rng);history.replaceState(null,'',location.pathname+'?'+u.toString()+location.hash);}catch(e){}}
function metaEvs(k,after){const g=RG[k];if(!g)return [];return MD.filter(m=>m.ex>g.effective).map(m=>({ex:firstOn(m.ex),pay:firstOn(m.pay),payS:m.pay,amt:m.amt,src:'META'})).filter(e=>e.ex&&e.ex<=LAST&&(!after||e.ex>after));}
function rebalance(k,h,d,px){const g=RG[k];if(!g||d!==g.effective)return false;let st=0;for(const a in h)st+=h[a]*px(a);for(const a in h)delete h[a];for(const a in g.target)h[a]=st*g.target[a]/px(a);return true;}
function startW(k,d){const g=RG[k];return g&&d>g.effective?g.target:L.sleeves[k].w;}
function routeOn(k,d){const g=RG[k];return g&&d>g.effective?g.div:L.sleeves[k].div;}
// ledger: daily value per sleeve, plus dividend events
const VAL={},EV=[];
for(const k in L.sleeves){const s=L.sleeves[k],h={},b=CL[L.base];for(const a in s.w)h[a]=L.start*s.w[a]/b[a];let rec=[];const v={};
 const evs=L.strc.map(([ex,pay,amt])=>({ex:firstOn(ex),pay:firstOn(pay),payS:pay,amt})).filter(e=>e.ex&&e.ex<=LAST).concat(metaEvs(k));
 for(const d of D){for(const e of evs){if(e.ex===d){e.sh=h[e.src||'STRC'];e.cash=e.sh*e.amt;rec.push(e)}}
  const dv=routeOn(k,d);
  rec=rec.filter(e=>{if(e.pay&&e.pay===d){e.buys={};for(const a in dv){const q=e.cash*dv[a]/CL[d][a];h[a]=(h[a]||0)+q;e.buys[a]=q}EV.push({k,...e,payD:d});return false}return true});
  let t=rec.reduce((x,e)=>x+e.cash,0);for(const a in h)t+=h[a]*CL[d][a];v[d]=t;rebalance(k,h,d,a=>CL[d][a])}VAL[k]=v}
const SER={...Object.fromEntries(Object.keys(L.sleeves).map(k=>[k,{n:L.sleeves[k].n,v:VAL[k]}])),BTC:{n:'Spot BTC',v:Object.fromEntries(D.map(d=>[d,CL[d].BTC]))},GLD:{n:'Gold (GLD)',v:Object.fromEntries(D.map(d=>[d,CL[d].GLD]))},MSTR:{n:'MSTR',v:Object.fromEntries(D.map(d=>[d,CL[d].MSTR]))}};
let BX=window.BX||{"2025-12-31":{"SPY":681.919983,"QQQ":614.309998,"BRK.B":502.649994},"2026-01-02":{"SPY":683.169983,"QQQ":613.119995,"BRK.B":496.850006},"2026-01-05":{"SPY":687.719971,"QQQ":617.98999,"BRK.B":498.519989},"2026-01-06":{"SPY":691.809998,"QQQ":623.419983,"BRK.B":499.049988},"2026-01-07":{"SPY":689.580017,"QQQ":624.02002,"BRK.B":496.119995},"2026-01-08":{"SPY":689.51001,"QQQ":620.469971,"BRK.B":499.769989},"2026-01-09":{"SPY":694.070007,"QQQ":626.650024,"BRK.B":499.100006},"2026-01-12":{"SPY":695.159973,"QQQ":627.169983,"BRK.B":498.670013},"2026-01-13":{"SPY":693.77002,"QQQ":626.23999,"BRK.B":495.23999},"2026-01-14":{"SPY":690.359985,"QQQ":619.549988,"BRK.B":493.149994},"2026-01-15":{"SPY":692.23999,"QQQ":621.780029,"BRK.B":492.619995},"2026-01-16":{"SPY":691.659973,"QQQ":621.26001,"BRK.B":493.290009},"2026-01-20":{"SPY":677.580017,"QQQ":608.059998,"BRK.B":485.390015},"2026-01-21":{"SPY":685.400024,"QQQ":616.280029,"BRK.B":483.829987},"2026-01-22":{"SPY":688.97998,"QQQ":620.76001,"BRK.B":484.48999},"2026-01-23":{"SPY":689.22998,"QQQ":622.719971,"BRK.B":478.970001},"2026-01-26":{"SPY":692.72998,"QQQ":625.460022,"BRK.B":483.470001},"2026-01-27":{"SPY":695.48999,"QQQ":631.130005,"BRK.B":474.670013},"2026-01-28":{"SPY":695.419983,"QQQ":633.219971,"BRK.B":473.48999},"2026-01-29":{"SPY":694.039978,"QQQ":629.429993,"BRK.B":476.790009},"2026-01-30":{"SPY":691.969971,"QQQ":621.869995,"BRK.B":480.529999},"2026-02-02":{"SPY":695.409973,"QQQ":626.140015,"BRK.B":487.290009},"2026-02-03":{"SPY":689.530029,"QQQ":616.52002,"BRK.B":493.73999},"2026-02-04":{"SPY":686.190002,"QQQ":605.75,"BRK.B":503.829987},"2026-02-05":{"SPY":677.619995,"QQQ":597.030029,"BRK.B":503.890015},"2026-02-06":{"SPY":690.619995,"QQQ":609.650024,"BRK.B":508.089996},"2026-02-09":{"SPY":693.950012,"QQQ":614.320007,"BRK.B":498.079987},"2026-02-10":{"SPY":692.119995,"QQQ":611.469971,"BRK.B":500.299988},"2026-02-11":{"SPY":691.960022,"QQQ":613.109985,"BRK.B":500.019989},"2026-02-12":{"SPY":681.27002,"QQQ":600.640015,"BRK.B":500.01001},"2026-02-13":{"SPY":681.75,"QQQ":601.919983,"BRK.B":497.549988},"2026-02-17":{"SPY":682.849976,"QQQ":601.299988,"BRK.B":503.410004},"2026-02-18":{"SPY":686.289978,"QQQ":605.789978,"BRK.B":499.070007},"2026-02-19":{"SPY":684.47998,"QQQ":603.469971,"BRK.B":496.940002},"2026-02-20":{"SPY":689.429993,"QQQ":608.809998,"BRK.B":498.200012},"2026-02-23":{"SPY":682.390015,"QQQ":601.409973,"BRK.B":494.089996},"2026-02-24":{"SPY":687.349976,"QQQ":607.869995,"BRK.B":494.51001},"2026-02-25":{"SPY":693.150024,"QQQ":616.679993,"BRK.B":493.98999},"2026-02-26":{"SPY":689.299988,"QQQ":609.23999,"BRK.B":502.670013},"2026-02-27":{"SPY":685.98999,"QQQ":607.289978,"BRK.B":504.950012},"2026-03-02":{"SPY":686.380005,"QQQ":608.090027,"BRK.B":480.170013},"2026-03-03":{"SPY":680.330017,"QQQ":601.580017,"BRK.B":481.359985},"2026-03-04":{"SPY":685.130005,"QQQ":610.75,"BRK.B":487.480011},"2026-03-05":{"SPY":681.309998,"QQQ":608.909973,"BRK.B":500.399994},"2026-03-06":{"SPY":672.380005,"QQQ":599.75,"BRK.B":498.980011},"2026-03-09":{"SPY":678.27002,"QQQ":607.76001,"BRK.B":497.200012},"2026-03-10":{"SPY":677.179993,"QQQ":607.77002,"BRK.B":494.140015},"2026-03-11":{"SPY":676.330017,"QQQ":607.690002,"BRK.B":493.570007},"2026-03-12":{"SPY":666.059998,"QQQ":597.26001,"BRK.B":491.890015},"2026-03-13":{"SPY":662.289978,"QQQ":593.719971,"BRK.B":490.029999},"2026-03-16":{"SPY":669.030029,"QQQ":600.380005,"BRK.B":492.209991},"2026-03-17":{"SPY":670.789978,"QQQ":603.309998,"BRK.B":492.579987},"2026-03-18":{"SPY":661.429993,"QQQ":594.900024,"BRK.B":484.470001},"2026-03-19":{"SPY":659.799988,"QQQ":593.02002,"BRK.B":481.480011},"2026-03-20":{"SPY":648.570007,"QQQ":582.059998,"BRK.B":480.940002},"2026-03-23":{"SPY":655.380005,"QQQ":588.0,"BRK.B":479.980011},"2026-03-24":{"SPY":653.179993,"QQQ":583.97998,"BRK.B":479.329987},"2026-03-25":{"SPY":656.820007,"QQQ":587.820007,"BRK.B":476.190002},"2026-03-26":{"SPY":645.090027,"QQQ":573.789978,"BRK.B":475.269989},"2026-03-27":{"SPY":634.090027,"QQQ":562.580017,"BRK.B":468.48999},"2026-03-30":{"SPY":631.969971,"QQQ":558.280029,"BRK.B":474.660004},"2026-03-31":{"SPY":650.340027,"QQQ":577.179993,"BRK.B":479.200012},"2026-04-01":{"SPY":655.23999,"QQQ":584.309998,"BRK.B":478.5},"2026-04-02":{"SPY":655.830017,"QQQ":584.97998,"BRK.B":477.350006},"2026-04-06":{"SPY":658.929993,"QQQ":588.5,"BRK.B":476.380005},"2026-04-07":{"SPY":659.219971,"QQQ":588.590027,"BRK.B":478.079987},"2026-04-08":{"SPY":676.01001,"QQQ":606.090027,"BRK.B":479.75},"2026-04-09":{"SPY":679.909973,"QQQ":610.190002,"BRK.B":485.200012},"2026-04-10":{"SPY":679.460022,"QQQ":611.070007,"BRK.B":479.899994},"2026-04-13":{"SPY":686.099976,"QQQ":617.390015,"BRK.B":480.190002},"2026-04-14":{"SPY":694.460022,"QQQ":628.599976,"BRK.B":477.540009},"2026-04-15":{"SPY":699.940002,"QQQ":637.400024,"BRK.B":474.089996},"2026-04-16":{"SPY":701.659973,"QQQ":640.469971,"BRK.B":475.119995},"2026-04-17":{"SPY":710.140015,"QQQ":648.849976,"BRK.B":474.579987},"2026-04-20":{"SPY":708.719971,"QQQ":646.789978,"BRK.B":472.079987},"2026-04-21":{"SPY":704.080017,"QQQ":644.330017,"BRK.B":468.5},"2026-04-22":{"SPY":711.210022,"QQQ":655.109985,"BRK.B":465.399994},"2026-04-23":{"SPY":708.450012,"QQQ":651.419983,"BRK.B":470.549988},"2026-04-24":{"SPY":713.940002,"QQQ":663.880005,"BRK.B":469.320007},"2026-04-27":{"SPY":715.169983,"QQQ":664.22998,"BRK.B":472.809998},"2026-04-28":{"SPY":711.690002,"QQQ":657.549988,"BRK.B":478.160004},"2026-04-29":{"SPY":711.580017,"QQQ":661.570007,"BRK.B":475.380005},"2026-04-30":{"SPY":718.659973,"QQQ":667.73999,"BRK.B":473.600006},"2026-05-01":{"SPY":720.650024,"QQQ":674.150024,"BRK.B":473.01001},"2026-05-04":{"SPY":718.01001,"QQQ":672.880005,"BRK.B":468.519989},"2026-05-05":{"SPY":723.77002,"QQQ":681.609985,"BRK.B":465.519989},"2026-05-06":{"SPY":733.830017,"QQQ":695.77002,"BRK.B":469.829987},"2026-05-07":{"SPY":731.580017,"QQQ":694.940002,"BRK.B":475.079987},"2026-05-08":{"SPY":737.619995,"QQQ":711.22998,"BRK.B":475.940002},"2026-05-11":{"SPY":739.299988,"QQQ":713.289978,"BRK.B":479.549988},"2026-05-12":{"SPY":738.179993,"QQQ":707.23999,"BRK.B":484.959991},"2026-05-13":{"SPY":742.309998,"QQQ":714.710022,"BRK.B":485.519989},"2026-05-14":{"SPY":748.169983,"QQQ":719.789978,"BRK.B":484.059998},"2026-05-15":{"SPY":739.169983,"QQQ":708.929993,"BRK.B":482.700012},"2026-05-18":{"SPY":738.650024,"QQQ":705.880005,"BRK.B":488.380005},"2026-05-19":{"SPY":733.72998,"QQQ":701.530029,"BRK.B":480.459991},"2026-05-20":{"SPY":741.25,"QQQ":713.150024,"BRK.B":480.899994},"2026-05-21":{"SPY":742.719971,"QQQ":714.51001,"BRK.B":479.980011},"2026-05-22":{"SPY":745.640015,"QQQ":717.539978,"BRK.B":486.380005},"2026-05-26":{"SPY":750.590027,"QQQ":730.280029,"BRK.B":483.619995},"2026-05-27":{"SPY":750.460022,"QQQ":729.450012,"BRK.B":479.920013},"2026-05-28":{"SPY":754.599976,"QQQ":735.599976,"BRK.B":477.420013},"2026-05-29":{"SPY":756.47998,"QQQ":738.309998,"BRK.B":474.480011},"2026-06-01":{"SPY":758.539978,"QQQ":742.73999,"BRK.B":470.290009},"2026-06-02":{"SPY":759.570007,"QQQ":746.159973,"BRK.B":471.51001},"2026-06-03":{"SPY":754.23999,"QQQ":744.210022,"BRK.B":475.369995},"2026-06-04":{"SPY":757.090027,"QQQ":740.609985,"BRK.B":478.630005},"2026-06-05":{"SPY":737.549988,"QQQ":705.059998,"BRK.B":488.130005},"2026-06-08":{"SPY":739.219971,"QQQ":716.070007,"BRK.B":487.0},"2026-06-09":{"SPY":737.049988,"QQQ":707.830017,"BRK.B":487.769989},"2026-06-10":{"SPY":725.429993,"QQQ":693.690002,"BRK.B":483.679993},"2026-06-11":{"SPY":737.76001,"QQQ":717.119995,"BRK.B":485.790009},"2026-06-12":{"SPY":741.75,"QQQ":721.340027,"BRK.B":489.25},"2026-06-15":{"SPY":754.830017,"QQQ":744.0,"BRK.B":495.519989},"2026-06-16":{"SPY":750.330017,"QQQ":729.859985,"BRK.B":494.950012},"2026-06-17":{"SPY":740.960022,"QQQ":722.51001,"BRK.B":491.279999},"2026-06-18":{"SPY":746.73999,"QQQ":740.619995,"BRK.B":489.459991},"2026-06-22":{"SPY":744.390015,"QQQ":737.950012,"BRK.B":488.690002},"2026-06-23":{"SPY":733.580017,"QQQ":713.650024,"BRK.B":492.809998},"2026-06-24":{"SPY":733.23999,"QQQ":710.619995,"BRK.B":494.809998},"2026-06-25":{"SPY":734.299988,"QQQ":716.380005,"BRK.B":487.809998},"2026-06-26":{"SPY":728.98999,"QQQ":706.52002,"BRK.B":498.660004},"2026-06-29":{"SPY":741.0,"QQQ":724.080017,"BRK.B":496.0},"2026-06-30":{"SPY":746.77002,"QQQ":736.400024,"BRK.B":500.390015},"2026-07-01":{"SPY":745.76001,"QQQ":725.169983,"BRK.B":499.73999},"2026-07-02":{"SPY":744.780029,"QQQ":712.599976,"BRK.B":507.779999},"2026-07-06":{"SPY":751.280029,"QQQ":722.820007,"BRK.B":506.579987},"2026-07-07":{"SPY":747.710022,"QQQ":709.429993,"BRK.B":504.0},"2026-07-08":{"SPY":745.400024,"QQQ":711.440002,"BRK.B":494.790009},"2026-07-09":{"SPY":751.710022,"QQQ":723.280029,"BRK.B":495.450012},"2026-07-10":{"SPY":754.950012,"QQQ":725.51001,"BRK.B":493.709991},"2026-07-13":{"SPY":749.169983,"QQQ":711.73999,"BRK.B":496.850006},"2026-07-14":{"SPY":751.830017,"QQQ":719.690002,"BRK.B":491.089996},"2026-07-15":{"SPY":754.809998,"QQQ":717.73999,"BRK.B":488.350006},"2026-07-16":{"SPY":750.719971,"QQQ":705.940002,"BRK.B":493.119995},"2026-07-17":{"SPY":743.289978,"QQQ":695.330017,"BRK.B":490.910004},"2026-07-20":{"SPY":742.090027,"QQQ":696.059998,"BRK.B":491.25},"2026-07-21":{"SPY":748.280029,"QQQ":708.969971,"BRK.B":489.649994},"2026-07-22":{"SPY":747.409973,"QQQ":705.349976,"BRK.B":489.390015},"2026-07-23":{"SPY":738.179993,"QQQ":691.960022,"BRK.B":490.850006},"2026-07-24":{"SPY":738.929993,"QQQ":684.22998,"BRK.B":494.929993},"2026-07-27":{"SPY":739.090027,"QQQ":682.119995,"BRK.B":497.179993},"2026-07-28":{"SPY":740.859985,"QQQ":675.48999,"BRK.B":512.369995},"2026-07-29":{"SPY":729.460022,"QQQ":661.72998,"BRK.B":509.160004},"2026-07-30":{"SPY":741.690002,"QQQ":683.549988,"BRK.B":509.679993},"2026-07-31":{"SPY":747.030029,"QQQ":687.98999,"BRK.B":511.540009},"2026-08-03":{"SPY":757.669983,"QQQ":700.070007,"BRK.B":513.140015},"2026-08-04":{"SPY":771.330017,"QQQ":723.849976,"BRK.B":517.219971},"2026-08-05":{"SPY":769.789978,"QQQ":717.299988,"BRK.B":518.849976},"2026-08-06":{"SPY":768.559998,"QQQ":714.650024,"BRK.B":524.609985},"2026-08-07":{"SPY":773.26001,"QQQ":723.030029,"BRK.B":521.799988},"2026-08-10":{"SPY":773.030029,"QQQ":720.869995,"BRK.B":529.419983},"2026-08-11":{"SPY":770.559998,"QQQ":718.450012,"BRK.B":516.380005},"2026-08-12":{"SPY":772.48999,"QQQ":723.700012,"BRK.B":510.0},"2026-08-13":{"SPY":777.880005,"QQQ":732.070007,"BRK.B":506.929993},"2026-08-14":{"SPY":776.340027,"QQQ":731.070007,"BRK.B":504.029999},"2026-08-17":{"SPY":772.669983,"QQQ":729.869995,"BRK.B":498.230011},"2026-08-18":{"SPY":767.450012,"QQQ":717.51001,"BRK.B":502.959991},"2026-08-19":{"SPY":769.059998,"QQQ":716.080017,"BRK.B":499.619995},"2026-08-20":{"SPY":762.599976,"QQQ":710.929993,"BRK.B":496.859985},"2026-08-21":{"SPY":765.719971,"QQQ":713.440002,"BRK.B":495.820007},"2026-08-24":{"SPY":763.469971,"QQQ":706.320007,"BRK.B":504.320007},"2026-08-25":{"SPY":765.909973,"QQQ":710.719971,"BRK.B":504.320007},"2026-08-26":{"SPY":766.080017,"QQQ":711.369995,"BRK.B":504.910004},"2026-08-27":{"SPY":771.099976,"QQQ":721.109985,"BRK.B":503.700012},"2026-08-28":{"SPY":769.349976,"QQQ":716.429993,"BRK.B":505.0},"2026-08-31":{"SPY":767.049988,"QQQ":716.76001,"BRK.B":504.029999},"2026-09-01":{"SPY":761.780029,"QQQ":707.640015,"BRK.B":502.329987},"2026-09-02":{"SPY":765.159973,"QQQ":709.23999,"BRK.B":505.23999},"2026-09-03":{"SPY":773.169983,"QQQ":717.669983,"BRK.B":508.130005},"2026-09-04":{"SPY":770.190002,"QQQ":718.960022,"BRK.B":506.029999},"2026-09-08":{"SPY":765.960022,"QQQ":718.359985,"BRK.B":505.829987},"2026-09-09":{"SPY":762.400024,"QQQ":716.309998,"BRK.B":506.720001},"2026-09-10":{"SPY":757.830017,"QQQ":708.690002,"BRK.B":507.0},"2026-09-11":{"SPY":764.289978,"QQQ":714.880005,"BRK.B":510.369995},"2026-09-14":{"SPY":760.880005,"QQQ":709.179993,"BRK.B":514.950012},"2026-09-15":{"SPY":757.390015,"QQQ":704.539978,"BRK.B":516.76001},"2026-09-16":{"SPY":754.049988,"QQQ":704.719971,"BRK.B":519.799988},"2026-09-17":{"SPY":762.599976,"QQQ":716.919983,"BRK.B":509.200012},"2026-09-18":{"SPY":761.690002,"QQQ":721.450012,"BRK.B":509.769989},"2026-09-21":{"SPY":773.5,"QQQ":741.469971,"BRK.B":502.01001},"2026-09-22":{"SPY":773.380005,"QQQ":747.460022,"BRK.B":503.48999},"2026-09-23":{"SPY":767.809998,"QQQ":741.210022,"BRK.B":507.170013},"2026-09-24":{"SPY":767.179993,"QQQ":741.099976,"BRK.B":505.179993},"2026-09-25":{"SPY":771.349976,"QQQ":744.5,"BRK.B":505.480011},"2026-09-28":{"SPY":765.609985,"QQQ":736.530029,"BRK.B":503.089996},"2026-09-29":{"SPY":764.200012,"QQQ":737.929993,"BRK.B":502.350006},"2026-09-30":{"SPY":762.630005,"QQQ":739.77002,"BRK.B":497.950012},"2026-10-01":{"SPY":763.98999,"QQQ":742.030029,"BRK.B":500.5},"2026-10-02":{"SPY":769.640015,"QQQ":749.580017,"BRK.B":502.649994},"2026-10-05":{"SPY":774.830017,"QQQ":756.200012,"BRK.B":504.26001},"2026-10-06":{"SPY":779.090027,"QQQ":759.659973,"BRK.B":505.540009},"2026-10-07":{"SPY":777.219971,"QQQ":757.72998,"BRK.B":506.25},"2026-10-08":{"SPY":773.929993,"QQQ":747.580017,"BRK.B":511.049988},"2026-10-09":{"SPY":778.570007,"QQQ":751.27002,"BRK.B":515.619995},"2026-10-12":{"SPY":778.099976,"QQQ":746.039978,"BRK.B":517.599976},"2026-10-13":{"SPY":778.01001,"QQQ":743.570007,"BRK.B":520.590027},"2026-10-14":{"SPY":769.599976,"QQQ":728.950012,"BRK.B":526.349976},"2026-10-15":{"SPY":771.789978,"QQQ":728.0,"BRK.B":525.679993},"2026-10-16":{"SPY":763.25,"QQQ":709.799988,"BRK.B":532.02002},"2026-10-19":{"SPY":766.47998,"QQQ":718.359985,"BRK.B":532.22998},"2026-10-20":{"SPY":769.049988,"QQQ":717.630005,"BRK.B":539.820007},"2026-10-21":{"SPY":773.090027,"QQQ":725.200012,"BRK.B":538.98999}},BXD=window.BXD||{"SPY":{"2026-03-20":1.797,"2026-06-18":1.904,"2026-09-18":1.889},"QQQ":{"2026-03-23":0.733,"2026-06-22":0.813,"2026-09-21":0.751}};
/* SPY/QQQ total return, same as homepage book.js: distributions reinvested at the ex-date close */
function tr(t){let sh=1;const o={};for(const d of D){if(!BX[d])continue;const dv=BXD[t][d];if(d>L.base&&dv)sh+=sh*dv/BX[d][t];o[d]=sh*BX[d][t]}return o}
SER.SPY={n:'S&P 500 (SPY, total return)',v:tr('SPY')};SER.QQQ={n:'QQQ (total return)',v:tr('QQQ')};
/* BRK-B pays no dividend, so its price is its total return */
SER['BRK-B']={n:'Berkshire (BRK-B)',v:Object.fromEntries(D.filter(d=>BX[d]&&BX[d]['BRK.B']!=null).map(d=>[d,BX[d]['BRK.B']]))};
const pct=(a,b)=>a?(b/a-1)*100:0,fp=x=>isFinite(x)?(x>=0?'+':'')+x.toFixed(2)+'%':'—',cls=x=>x>=0?'pos':'neg',usd=(x,m=0)=>(typeof x!=='number'||!isFinite(x))?'—':(x<0?'-$':'$')+Math.abs(x).toLocaleString('en-US',{minimumFractionDigits:m,maximumFractionDigits:m});
/* Vehicle mode, shared by the chart and the calculator (Day 3):
   VEH is the session mode (SPOT/IBIT/FBTC); VEHD is
   vehicle-daily.json once loaded and validated; VEHMAP is the current
   vehicle's date→close map (null in Spot mode). The custom line and the
   calculator read these so they follow the vehicle exactly like
   the sleeve lines do. vehicle-daily carries closes only, no
   vehicle opens — so in ETF mode the BTC leg of any open-priced
   buy is priced at the vehicle close, the same close-based
   treatment vehicleVals already uses for the sleeve lines. No
   vehicle price is ever synthesised from spot opens.
   Missing prices, book rule (book.js loadVehicleData, VEHICLE_MAX_LAG=1):
   a session missing from a vehicle series is filled with that vehicle's
   prior close ONLY if the prior close is at most 1 session older.
   A non-positive/non-finite value, a vehicle starting after the base
   session, an interior gap of 2+ sessions, or a tail lag of 2+ sessions
   rejects the whole file — Compare stays Spot and says why, exactly as
   vehicle.js does on the homepage. The validated map below covers every
   session in D, so vehPx is a plain lookup: it never carries a stale
   close forward unboundedly, and it never falls back to a spot price
   while in ETF mode. */
let VEH='SPOT', VEHD=null, VEHFAIL=false, VEHMAP=null, VEHMAPS=null, VEHSTAT=null, VEHERR=null, VEHLOAD=false, VEHPEND=null, VEHGAP=null;
const VEHICLE_MAX_LAG=1;
function validateVehData(VD){ if(!VD||!VD.vehicles) throw new Error('vehicle data missing');
 const status={end:null,lag:0,filled:{},ends:{}},maps={};
 for(const veh of ['IBIT','FBTC']){ const raw={};(VD.vehicles[veh]||[]).forEach(p=>{const x=p[1];if(typeof x!=='number'||!isFinite(x)||!(x>0))throw new Error('vehicle '+veh+' bad value on '+p[0]);raw[p[0]]=x;});
  const rawDates=Object.keys(raw).sort(); if(!rawDates.length) throw new Error('vehicle '+veh+' empty');
  const vEnd=rawDates[rawDates.length-1]; status.ends[veh]=vEnd;
  const tailLag=D.filter(d=>d>vEnd).length;
  if(tailLag>VEHICLE_MAX_LAG){const e=new Error('vehicle '+veh+' stale: last close '+vEnd+', '+tailLag+' sessions behind Spot');e.stale=true;e.end=vEnd;e.lag=tailLag;throw e;}
  if(!status.end||vEnd<status.end)status.end=vEnd; if(tailLag>status.lag)status.lag=tailLag;
  let j=-1,gap=0;const m={},filled=[];
  D.forEach(d=>{ while(j+1<rawDates.length&&rawDates[j+1]<=d)j++;
   if(j<0) throw new Error('vehicle '+veh+' missing session '+d+' (no prior close)');
   gap=(rawDates[j]===d)?0:gap+1;
   if(gap>VEHICLE_MAX_LAG) throw new Error('vehicle '+veh+' missing '+gap+' sessions up to '+d);
   if(rawDates[j]!==d)filled.push(d); m[d]=raw[rawDates[j]]; });
  status.filled[veh]=filled; maps[veh]=m; }
 return {status,maps}; }
function buildVehMap(VD,veh){ if(VEHMAPS&&VEHMAPS[veh]) return VEHMAPS[veh]; if(!VD||!VD.vehicles||!VD.vehicles[veh]) return null; const VM={}; VD.vehicles[veh].forEach(p=>{VM[p[0]]=p[1];}); return VM; }
function vehPx(d){ if(!VEHMAP) return null; return VEHMAP[d]!=null?VEHMAP[d]:null; }
function vehAsOf(){ if(!VEHSTAT||!VEHSTAT.end) return LAST; return VEHSTAT.end<=LAST?VEHSTAT.end:LAST; }
function vehFillText(veh){ const f=VEHSTAT&&VEHSTAT.filled&&VEHSTAT.filled[veh]; if(!f||!f.length) return '';
 if(f.length===1) return fmtDate(f[0])+' uses the prior close (one session carried forward)';
 return f.length+' sessions use the prior close (one session carried forward each)'; }
function vehModeText(){ if(VEHLOAD) return 'Loading vehicle data…';
 if(VEHFAIL) return VEHERR&&VEHERR.stale?('Vehicle data is out of date (last close '+fmtDate(VEHERR.end)+') — showing Spot BTC'):VEHERR?('Vehicle data unavailable — '+VEHERR.message+' — showing Spot BTC'):'Vehicle data unavailable — showing Spot BTC';
 if(VEH==='SPOT') return 'Spot BTC — the hurdle';
 let t='You are in '+VEH+' mode · ETF prices as of the '+fmtDate(vehAsOf())+' close';
 if(VEHSTAT&&VEHSTAT.lag) t+=' (latest session uses that close until tonight\u2019s update)';
 const fl=vehFillText(VEH); if(fl) t+=' · '+fl; return t; }
function syncVehSel(){ const w=document.getElementById('pvVeh'); if(!w) return;
 w.querySelectorAll('[data-pvveh]').forEach(b=>{const on=b.dataset.pvveh===VEH;b.classList.toggle('on',on);b.classList.toggle('active',on);b.setAttribute('aria-pressed',on?'true':'false');
  if(b.dataset.pvveh!=='SPOT'){const dis=VEHLOAD||VEHFAIL||!VEHD;b.disabled=dis;b.title=dis?(VEHFAIL?'Vehicle data unavailable':'Loading vehicle data…'):'';}});
 const n=document.getElementById('pvVehNote'); if(n) n.textContent=vehModeText(); }


/* Deep combined page (test branch, Nov 2026): the calculator's sleeve
   drawn on the Compare chart. lumpSeries mirrors lumpVal exactly
   (same open-priced buys, same dividend reinvestment at pay-day
   opens, same per-sleeve routes) but snapshots the value at every
   session close instead of returning only today's value, so the
   line's final point equals the calculator's sleeve-today number.
   Vehicle: the custom line follows the vehicle toggle like the
   sleeve lines do (SER values, re-based to $100,000 at 31 Dec
   2025). vehicle-daily carries closes only, no vehicle opens, so
   in ETF mode the BTC leg of extra contributions and dividend
   buys is priced at the vehicle close — the same close-based
   treatment vehicleVals uses for the sleeve lines. No vehicle
   price is ever synthesised from spot opens. Missing vehicle
   prices follow the book's one-session carry-forward
   (validateVehData); a longer gap rejects the vehicle file, and a
   price still missing in ETF mode throws here instead of falling
   back to spot — the caller skips that contribution in both the
   line and the calculator, so the two stay in agreement. */
function lumpSeries(k,d,c){const s=L.sleeves[k],h={};const op=(dd,a)=>{const o=OP&&OP[dd]&&OP[dd][a],cl=CL[dd]&&CL[dd][a];return (typeof o==='number'&&isFinite(o)&&o>0&&!(cl>0&&Math.abs(o/cl-1)>.25))?o:cl};
 const bpx=(dd,a)=>{if(a==='BTC'&&VEHMAP){const vp=vehPx(dd);if(vp==null){VEHGAP=dd;throw new Error('vehicle '+VEH+' price missing for '+dd);}return vp;}return op(dd,a)};
 const vpx=(x,a)=>{if(a==='BTC'&&VEHMAP){const vp=vehPx(x);if(vp==null){VEHGAP=x;throw new Error('vehicle '+VEH+' price missing for '+x);}return vp;}return CL[x][a];};
 const w0=startW(k,d);for(const a in w0)h[a]=c*w0[a]/bpx(d,a);let rec=[];const out={};
 const evs=L.strc.map(([ex,pay,amt])=>({ex:firstOn(ex),pay:firstOn(pay),amt})).filter(e=>e.ex&&e.ex>d&&e.ex<=LAST).concat(metaEvs(k,d));
 for(const x of D){if(x<d)continue;for(const e of evs)if(e.ex===x){e.cash=h[e.src||'STRC']*e.amt;rec.push(e)}
  const dv=routeOn(k,x);
  rec=rec.filter(e=>{if(e.pay&&e.pay===x){for(const a in dv)h[a]=(h[a]||0)+e.cash*dv[a]/bpx(x,a);return false}return true});
  let t=rec.reduce((y,e)=>y+e.cash,0);for(const a in h)t+=h[a]*vpx(x,a);out[x]=t;rebalance(k,h,x,a=>vpx(x,a))}
 return out}
/* Movable launch date (§2 item 9): the start date is validated once,
   here, and every consumer (calculator, custom overlay, share link)
   uses the same result. parseStartDate is pure — it returns
   {ok, s0, msg, snap}:
   - ok: the date is usable (a real calendar date on/after launch and
     on/before the latest close).
   - s0: the session actually used (lastOn(raw), or the launch base).
   - msg: the inline message to show ('' when the input was exact).
   - snap: the date to write back into the input ('' when no snap).
   A weekend or holiday start buys at Friday's close (the last session
   on or before the date) — the opposite of extra contributions, which
   buy at the NEXT trading day's open. A date before launch snaps to
   the launch; a garbage or future date blanks the result instead of
   silently becoming the launch close. startDate() applies the snap
   and the message to the form and returns the same result. */
function parseStartDate(raw){
  const bad=function(m){return {ok:false,s0:null,msg:m,snap:''};};
  if(!/^\d{4}-\d{2}-\d{2}$/.test(raw))return bad('Start date is not a valid date (use YYYY-MM-DD). The result is blank until you pick one.');
  const y=+raw.slice(0,4),mo=+raw.slice(5,7),dd=+raw.slice(8,10);
  const t=new Date(Date.UTC(y,mo-1,dd));
  if(t.getUTCFullYear()!==y||t.getUTCMonth()!==mo-1||t.getUTCDate()!==dd)return bad(raw+' is not a real calendar date. The result is blank until you pick one.');
  if(raw<'2026-01-01')return {ok:true,s0:L.base,msg:'The sleeves launched 31 Dec 2025 — the start moved to the launch date.',snap:'2026-01-01'};
  /* Review fix (Dec 9): 1 Jan of the year after the latest close (e.g.
     1 Jan 2027 before the first 2027 close) is that year's base — the
     31 Dec close — so it is a valid start with nothing to show yet,
     not an error. */
  if(raw>LAST&&raw.slice(5)==='01-01'&&+raw.slice(0,4)===+LAST.slice(0,4)+1){const yb=lastOn(raw)||LAST;return {ok:true,s0:yb,msg:'No '+raw.slice(0,4)+' close yet — the start is the '+fmtDate(yb)+' close (the '+raw.slice(0,4)+' year base); the result moves once the first '+raw.slice(0,4)+' close is in.',snap:''};}
  if(raw>LAST)return bad('Start date '+fmtDate(raw)+' is after the latest close ('+fmtDate(LAST)+'). The result is blank until you pick a date on or before it.');
  const s0=lastOn(raw)||L.base;
  /* 1 Jan of any year is the year-base convention (lastOn('2026-01-01')
     is the launch base) — it maps silently, with no message or snap. */
  if(raw.slice(5)==='01-01')return {ok:true,s0:s0,msg:'',snap:''};
  if(s0!==raw)return {ok:true,s0:s0,msg:fmtDate(raw)+' is not a trading day (market closed) — the start moved to the last session on or before it, '+fmtDate(s0)+'.',snap:s0};
  return {ok:true,s0:s0,msg:'',snap:''};
}
function startDate(){
  const inp=document.getElementById('pvD');
  const raw=inp?inp.value||'2026-01-01':'2026-01-01';
  const res=parseStartDate(raw);
  if(inp&&res.snap)inp.value=res.snap;
  const msg=document.getElementById('pvDMsg');
  if(msg)msg.textContent=res.msg;
  return res;
}
function customVals(){const cS=document.getElementById('pvS');if(!cS||!document.getElementById('pvCalc'))return null;
 const k=cS.value;if(!L.sleeves[k])return null;let a=+document.getElementById('pvA').value||0;if(!(a>0))return null;
 const sd=startDate();if(!sd.ok)return null;
 const s0=sd.s0;const v=SER[k].v;const out={};
 for(const t of D){if(t<s0)continue;out[t]=a*v[t]/v[s0]}
 document.querySelectorAll('#pvX .pvx-row').forEach(r=>{const c=+r.querySelector('.pvx-a').value||0,dd=r.querySelector('.pvx-d').value;
  if(!(c>0)||!dd||dd<'2026-01-01')return;const bd=firstOn(dd);if(!bd)return;let ls;try{ls=lumpSeries(k,bd,c)}catch(e){return;}
  for(const t in ls){if(t<s0)continue;out[t]=(out[t]||0)+ls[t]}});
 return {vals:out,s0:s0}}

if(document.getElementById('pvChart')){
// chart
const COL={berkshire:'#22d3ee',hodlr:'#3b82f6',hf:'#a78bfa',saylor:'#f472b6',BTC:'#f97316',GLD:'#facc15',MSTR:'#94a3b8',SPY:'#e2e8f0',QQQ:'#86efac','BRK-B':'#fb7185'};
if(!pvOn)pvOn=new Set(['hodlr','BTC','GLD','MSTR']);let on=pvOn,rng=pvRng;
/* Vehicle toggle, Day 3: the Compare sleeve lines follow the shared
   session mode (set on the homepage or in the BTC chart popover).
   Sleeve values are recomputed with the same re-basing as book.js:
   BTC units = $weight / vehicle base close, other assets unchanged,
   STRC cash buys the vehicle at the pay session's vehicle close in
   ETF mode. Benchmarks (incl. Spot BTC) are untouched. Until the
   prices.yml live-quote change lands, vehicle prices are latest
   closes from vehicle-daily.json. */
function vehicleVals(VD,veh){const VM=buildVehMap(VD,veh);if(!VM)throw new Error('vehicle '+veh+' not loaded');if(VM[L.base]==null)throw new Error('vehicle '+veh+' missing base session '+L.base);const out={};
 for(const k in L.sleeves){const sl=L.sleeves[k],h={},b=CL[L.base];for(const a in sl.w)h[a]=a==='BTC'?L.start*sl.w[a]/VM[L.base]:L.start*sl.w[a]/b[a];let rec=[];const v={};
  const evs=L.strc.map(([ex,pay,amt])=>({ex:firstOn(ex),pay:firstOn(pay),payS:pay,amt})).filter(e=>e.ex&&e.ex<=LAST).concat(metaEvs(k));
  for(const d of D){for(const e of evs){if(e.ex===d){e.sh=h[e.src||'STRC'];e.cash=e.sh*e.amt;rec.push(e)}}
   const dv=routeOn(k,d);
   rec=rec.filter(e=>{if(e.pay&&e.pay===d){e.buys={};for(const a in dv){const px=a==='BTC'?VM[d]:CL[d][a];if(px==null)throw new Error('vehicle '+veh+' price missing for '+d);const q=e.cash*dv[a]/px;h[a]=(h[a]||0)+q;e.buys[a]=q}return false}return true});
   let t=rec.reduce((x,e)=>x+e.cash,0);for(const a in h){const px=a==='BTC'?VM[d]:CL[d][a];if(px==null)throw new Error('vehicle '+veh+' price missing for '+d);t+=h[a]*px}v[d]=t;rebalance(k,h,d,a=>a==='BTC'?VM[d]:CL[d][a])}out[k]=v}return out;}
function dates(){const n=D.length;if(rng==='1W')return D.slice(n-6);if(rng==='1M')return D.slice(n-22);if(rng==='3M'||rng==='6M'||rng==='1Y'){const mo=rng==='3M'?3:(rng==='6M'?6:12);const t=new Date(D[n-1]+'T00:00:00Z');t.setUTCMonth(t.getUTCMonth()-mo);const st=t.toISOString().slice(0,10);let i=0;while(i<n-1&&D[i+1]<=st)i++;return D.slice(i)}if(rng==='Max')return D;if(isYearRng(rng)){const yb=yearBase(rng),ye=lastOn(rng+'-12-31');return D.filter(function(d){return d>=yb&&d<=ye;});}return D}
const sp=document.getElementById('pvSeries');sp.innerHTML=Object.keys(SER).map(k=>`<button class="bench-btn" data-k="${k}">${SER[k].n}</button>`).join('')+`<button class="bench-btn" data-k="CUSTOM">Your sleeve</button>`;
const rp=document.getElementById('pvRange');rp.innerHTML=['1W','1M','3M','6M'].concat(yearList(),['1Y','Max']).map(r=>`<button class="bench-btn" data-r="${r}">${rngLabel(r)}</button>`).join('');
/* CLS fix: pills are in, the top .controls no longer needs its reserved height. */
if(sp.parentElement)sp.parentElement.classList.remove('is-loading');
function draw(){VEHGAP=null;syncVehSel();const ds=dates(),fd=fbDate();const datasets=[...on].filter(k=>k!=='CUSTOM').map(k=>{const v=ds.map(d=>SER[k].v[d]);const isB=k==='BTC';
 return{label:isB&&fd?BACKUP_LBL:(isB&&prov()?'Spot BTC (close provisional until '+ET.btcCloseLabel(LAST)+')':SER[k].n),raw:v,data:v.map(x=>pct(v[0],x)),borderColor:COL[k],backgroundColor:COL[k],borderWidth:isB?2.5:2,pointRadius:ds.length<10?3:0,tension:.2}});
const cv=on.has('CUSTOM')?customVals():null;
if(cv){const f=ds.findIndex(d=>cv.vals[d]!=null);if(f>=0){const vals=ds.map(d=>cv.vals[d]==null?null:cv.vals[d]);datasets.push({label:'Your sleeve (from '+fmtDate(cv.s0)+', custom)',raw:vals,data:vals.map(x=>x==null?null:pct(vals[f],x)),borderColor:psC('#ffffff','#0f172a'),backgroundColor:psC('#ffffff','#0f172a'),borderWidth:2.5,pointRadius:ds.length<10?3:0,tension:.2});}}
/* Native only (Chart.js removed 20 Nov 2026). A failed draw leaves
   cmpNativeDrawn false; cmpResize retries it. */
cmpHover=-1;
const rgm=RG.berkshire;cmpMarker=rgm&&ds[0]===L.base&&ds.includes(rgm.effective)?{d:rgm.effective,text:'2027 allocation: 40% BTC / 20% TSLA / 20% STRC / 10% META / 10% PLTR'}:null;
cmpNativeDrawn=!!drawNativeCmp(ds,datasets);window.__CMP_NATIVE_DRAWN=cmpNativeDrawn;
 sp.querySelectorAll('button').forEach(b=>b.classList.toggle('on',on.has(b.dataset.k)));rp.querySelectorAll('button').forEach(b=>b.classList.toggle('on',b.dataset.r===rng));
 const customNote=!on.has('CUSTOM')||!document.getElementById('pvCalc')?'':(cv?' Your sleeve line (from '+fmtDate(cv.s0)+', custom): the starting amount follows the sleeve daily closes from the start date, rebased to 100 at the first close in range like every line; extra contributions buy at opens, as in the calculator.'+(VEH!=='SPOT'?` In ${VEH} mode the line follows the ${VEH} vehicle — the BTC leg is priced at vehicle closes, since no vehicle opens exist.`:''):' Your sleeve line needs an amount above $0 and a valid start date.');
 document.getElementById('pvChartNote').innerHTML=`Data as of ${fmtDate(LAST)} close. % change from the first close in range. Daily closes; ${rngLabel(rng)} = ${ds[0]} → ${ds[ds.length-1]}. `+(rng==='Max'?'Sleeves Max starts 31 Dec 2025; the Bitcoin chart\'s Max starts 18 Aug 2010. ':'')+(fd?'<span class="prov">BTC close '+fd+' from backup source until Yahoo\'s final bar.</span>':(prov()?'<span class="prov">BTC close provisional until '+ET.btcCloseLabel(LAST)+'.</span>':`Latest BTC close ${LAST} is final.`))+(VEHFAIL?(VEHERR&&VEHERR.stale?` Vehicle data is out of date (last close ${fmtDate(VEHERR.end)}) — showing Spot BTC.`:(VEHERR?` Vehicle data unavailable — ${VEHERR.message} — showing Spot BTC.`:` Vehicle data unavailable — showing Spot BTC.`)):'')+(VEH!=='SPOT'?` You are in ${VEH} mode — BTC sleeve priced in ${VEH} at its latest close${VEHSTAT&&VEHSTAT.end?` (as of the ${fmtDate(vehAsOf())} close)`:''}${VEHSTAT&&VEHSTAT.lag?` — the latest session uses that close until tonight's update`:''}${vehFillText(VEH)?` · ${vehFillText(VEH)}`:''}. Spot BTC remains the hurdle.`:'')+(cmpMarker?' Berkshire Killer, '+fmtDate(cmpMarker.d)+' close — '+cmpMarker.text+'.':'')+customNote+(VEHGAP?` A contribution could not be priced in ${VEH} mode (vehicle price missing for ${VEHGAP}) and was left out of the line.`:'')+(HISTFB?` Live history unavailable — showing the embedded snapshot as of ${fmtDate(LAST)} close, not live data.`:'')+(refreshMsg?` ${refreshMsg}`:'');var _cn=document.getElementById('pvChartNote');if(_cn)_cn.classList.remove('is-loading'); /* CLS fix: note is in, reserved height no longer needed */if(document.getElementById('pvCandles'))drawCandles();}
function calcUntouched(){const cS=document.getElementById('pvS');if(!cS||!document.getElementById('pvCalc'))return false;
 return cS.value===Object.keys(L.sleeves)[0]&&document.getElementById('pvD').value==='2026-01-01'&&+document.getElementById('pvA').value===10000&&!document.querySelector('#pvX .pvx-row');}
sp.onclick=e=>{const k=e.target.dataset.k;if(!k)return;
 if(k==='CUSTOM'&&!on.has('CUSTOM')&&calcUntouched()){const c=document.getElementById('calculator');if(c)c.scrollIntoView({behavior:(window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches)?'auto':'smooth'});return;}
 on.has(k)?(on.size>1&&on.delete(k)):on.add(k);draw()};rp.onclick=e=>{if(e.target.dataset.r){rng=pvRng=e.target.dataset.r;syncRangeUrl();draw()}};
if(document.getElementById('pvRefresh')&&!refreshWired){refreshWired=true;document.getElementById('pvRefresh').onclick=()=>{const btn=document.getElementById('pvRefresh');if(!btn||btn.disabled)return;const oldLast=LAST;btn.disabled=true;refreshMsg='Refreshing…';draw();loadHistory().then(ok=>{if(ok){const nl=Object.keys(CL).sort().pop();if(nl&&nl!==oldLast){refreshMsg='Updated '+etTime()+' · Data as of '+fmtDate(nl)+' close.';run();}else{refreshMsg='Already up to date · Data as of '+fmtDate(oldLast)+' close.';draw();}}else{refreshMsg='Couldn\'t refresh — showing '+fmtDate(oldLast)+' close.';draw();}btn.disabled=false;});};}
// Sleeve candles (mockup 11, test branch 4 Nov 2026): weekly candles of
// ONE sleeve's value, built from the same daily SER values as the line
// chart above (Spot or vehicle mode, whichever draw() used). Weeks are
// Monday-Sunday on session dates; a one-session week is partial. Tap a
// candle for its week O/H/L/C. Nothing new is computed here beyond
// aggregating the daily sleeve values the line chart already shows.
let candKey='hodlr',candSel=-1,candWeeks=[];
const cs=document.getElementById('pvCandS');
if(cs){cs.innerHTML=Object.keys(L.sleeves).map(k=>`<button class="bench-btn" data-k="${k}">${L.sleeves[k].n}</button>`).join('');
cs.onclick=e=>{const k=e.target.dataset.k;if(!k||!L.sleeves[k])return;candKey=k;candSel=-1;drawCandles();};}
function weekKey(d){const t=new Date(d+'T00:00:00Z');const day=(t.getUTCDay()+6)%7;t.setUTCDate(t.getUTCDate()-day);return t.toISOString().slice(0,10);}
function drawCandles(){
 const cv=document.getElementById('pvCandles'),note=document.getElementById('pvCandNote');
 if(!cv)return;
 const ds=dates(),v=SER[candKey].v,map={};
 ds.forEach(d=>{if(typeof v[d]!=='number'||!isFinite(v[d]))return;const wk=weekKey(d);if(!map[wk])map[wk]={first:d,last:d,days:0,open:v[d],high:v[d],low:v[d],close:v[d]};const w=map[wk];w.last=d;w.days++;w.high=Math.max(w.high,v[d]);w.low=Math.min(w.low,v[d]);w.close=v[d];});
 candWeeks=Object.keys(map).sort().map(k=>Object.assign({week:k},map[k]));
 cv.style.width='100%';
 const dpr=window.devicePixelRatio||1,cssW=cv.clientWidth||560,cssH=280;
 cv.width=Math.round(cssW*dpr);cv.height=Math.round(cssH*dpr);cv.style.height=cssH+'px';
 const ctx=cv.getContext('2d');ctx.scale(dpr,dpr);ctx.clearRect(0,0,cssW,cssH);
 if(!candWeeks.length){if(note)note.textContent='No sleeve values in this range.';var _cw0=document.getElementById('pvCandWrap');if(_cw0)_cw0.classList.remove('is-loading'); /* CLS fix: no candles, but the wrap is rendered — release the reserved height */return;}
 let lo=Infinity,hi=-Infinity;candWeeks.forEach(w=>{lo=Math.min(lo,w.low);hi=Math.max(hi,w.high);});
 const span=hi-lo||1;lo-=span*0.05;hi+=span*0.05;
 const padL=70,padR=8,padT=10,padB=30,plotW=cssW-padL-padR,plotH=cssH-padT-padB;
 const Y=x=>padT+(hi-x)/(hi-lo)*plotH;
 ctx.font='11px -apple-system, system-ui, sans-serif';ctx.fillStyle=psC('#9aa6bc','#475569');ctx.strokeStyle=psC('rgba(255,255,255,.08)','rgba(15,23,42,.10)');
 for(let g=0;g<=4;g++){const val=lo+(hi-lo)*g/4,yy=Y(val);ctx.beginPath();ctx.moveTo(padL,yy);ctx.lineTo(cssW-padR,yy);ctx.stroke();ctx.fillText('$'+Math.round(val).toLocaleString('en-US'),4,yy+4);}
 const slot=plotW/candWeeks.length,bw=Math.max(2,Math.min(14,slot*0.6));
 candWeeks.forEach((w,i)=>{const cx=padL+slot*i+slot/2,up=w.close>=w.open,col=up?psC('#22c55e','#15803d'):psC('#ef4444','#b91c1c');
  ctx.strokeStyle=col;ctx.fillStyle=col;ctx.lineWidth=1.5;ctx.beginPath();ctx.moveTo(cx,Y(w.high));ctx.lineTo(cx,Y(w.low));ctx.stroke();
  const top=Y(Math.max(w.open,w.close)),bot=Y(Math.min(w.open,w.close));ctx.fillRect(cx-bw/2,top,bw,Math.max(1,bot-top));
  if(i===candSel){ctx.strokeStyle=psC('#ffffff','#0f172a');ctx.strokeRect(cx-bw/2-3,Y(w.high)-3,bw+6,Y(w.low)-Y(w.high)+6);}});
 cv._plot={padL:padL,slot:slot,n:candWeeks.length};
 if(cs)cs.querySelectorAll('button').forEach(b=>b.classList.toggle('on',b.dataset.k===candKey));
 if(note)note.textContent='Weekly candles · '+L.sleeves[candKey].n+' · '+rngLabel(rng)+' · '+candWeeks[0].first+' → '+candWeeks[candWeeks.length-1].last+' · '+candWeeks.length+' weeks. Sleeve value in USD, continuous from $100,000 at 31 Dec 2025. Tap a candle for its week.';
 // X-axis: first and last week, so the bars are never an undated strip.
 ctx.fillStyle=psC('#9aa6bc','#475569');ctx.font='11px -apple-system, system-ui, sans-serif';
 ctx.fillText(candWeeks[0].week,padL,cssH-8);
 var lastLbl=candWeeks[candWeeks.length-1].week;ctx.fillText(lastLbl,cssW-padR-ctx.measureText(lastLbl).width,cssH-8);
 // A selected candle keeps its week detail even though drawCandles
 // redraws the whole chart (this was the tap bug: the old click
 // handler set the note, then redrew and wiped it back to summary).
 if(candSel>=0&&candWeeks[candSel]&&note){var sw=candWeeks[candSel],schg=(sw.close/sw.open-1)*100;note.textContent='Week '+sw.week+' ('+sw.first+(sw.last!==sw.first?' → '+sw.last:'')+', '+sw.days+' session'+(sw.days===1?'':'s')+') · Open $'+sw.open.toLocaleString('en-US',{maximumFractionDigits:0})+' · High $'+sw.high.toLocaleString('en-US',{maximumFractionDigits:0})+' · Low $'+sw.low.toLocaleString('en-US',{maximumFractionDigits:0})+' · Close $'+sw.close.toLocaleString('en-US',{maximumFractionDigits:0})+' · Week change '+(schg>=0?'+':'')+schg.toFixed(2)+'%';}
 var _cw=document.getElementById('pvCandWrap');if(_cw)_cw.classList.remove('is-loading'); /* CLS fix: candles drawn, reserved height no longer needed */
}
const cvEl=document.getElementById('pvCandles');
if(cvEl)cvEl.addEventListener('click',e=>{
 const cv=cvEl;if(!cv._plot)return;const rect=cv.getBoundingClientRect(),x=(e.clientX-rect.left)-cv._plot.padL,idx=Math.floor(x/cv._plot.slot);
 if(idx<0||idx>=candWeeks.length)return;candSel=idx;
 drawCandles();});
draw();window.__psRedraw=draw;
function vehFail(e){console.warn('vehicle data unavailable, Compare stays Spot',e);VEH='SPOT';VEHFAIL=true;VEHERR=e;VEHMAP=null;try{sessionStorage.setItem('psVehicle','SPOT');}catch(_){}for(const k in L.sleeves)SER[k].v=VAL[k];syncVehSel();draw();if(window.__psCalc)window.__psCalc();}
function vehApply(m){if(m!=='SPOT'&&m!=='IBIT'&&m!=='FBTC')m='SPOT';try{sessionStorage.setItem('psVehicle',m);}catch(_){}
 if(m==='SPOT'){VEH='SPOT';VEHMAP=null;VEHFAIL=false;VEHERR=null;for(const k in L.sleeves)SER[k].v=VAL[k];syncVehSel();draw();if(window.__psCalc)window.__psCalc();return;}
 if(VEHD){try{VEH=m;VEHMAP=buildVehMap(VEHD,m);const VV=vehicleVals(VEHD,m);for(const k in L.sleeves)SER[k].v=VV[k];VEHFAIL=false;VEHERR=null;}catch(e){vehFail(e);return;}syncVehSel();draw();if(window.__psCalc)window.__psCalc();return;}
 if(VEHLOAD){VEHPEND=m;syncVehSel();return;}
 VEHLOAD=true;syncVehSel();
 fetch('../assets/data/vehicle-daily.json',{cache:'no-store'}).then(r=>{if(!r.ok)throw new Error(r.status);return r.json();}).then(j=>{const chk=validateVehData(j);VEHD=j;VEHSTAT=chk.status;VEHMAPS=chk.maps;VEHFAIL=false;VEHERR=null;VEHLOAD=false;VEH=m;VEHMAP=buildVehMap(j,m);const VV=vehicleVals(j,m);for(const k in L.sleeves)SER[k].v=VV[k];syncVehSel();draw();if(window.__psCalc)window.__psCalc();}).catch(e=>{VEHLOAD=false;VEHD=null;vehFail(e);});}
function vehInit(){if(VEHD||VEHLOAD)return;VEHLOAD=true;syncVehSel();
 fetch('../assets/data/vehicle-daily.json',{cache:'no-store'}).then(r=>{if(!r.ok)throw new Error(r.status);return r.json();}).then(j=>{const chk=validateVehData(j);VEHD=j;VEHSTAT=chk.status;VEHMAPS=chk.maps;VEHFAIL=false;VEHERR=null;VEHLOAD=false;const pend=VEHPEND;VEHPEND=null;syncVehSel();try{const m=pend||sessionStorage.getItem('psVehicle');if(m==='IBIT'||m==='FBTC')vehApply(m);}catch(e){}}).catch(e=>{VEHLOAD=false;VEHD=null;VEHPEND=null;VEHFAIL=true;VEHERR=e;syncVehSel();});}
/* Scoped vehicle selector (calculator/custom-line area only): three buttons
   that drive the same session mode (sessionStorage 'psVehicle') as the
   homepage toggle, without touching it — the homepage toggle (vehicle.js)
   is not loaded on this page and this selector never dispatches
   'psvehicle' itself, so the two controls cannot fight. ETF buttons stay
   disabled until the vehicle file has loaded and passed validation, so a
   vehicle can never be selected with no data behind it. */
const pvVeh=document.getElementById('pvVeh');
if(pvVeh)pvVeh.addEventListener('click',e=>{const b=e.target.closest&&e.target.closest('[data-pvveh]');if(!b||b.disabled)return;vehApply(b.dataset.pvveh);});
window.addEventListener('psvehicle',e=>vehApply(e.detail.vehicle||'SPOT'));
vehInit();
}
if(document.getElementById('pvCalc')){
// calculator
const cS=document.getElementById('pvS');cS.innerHTML=Object.keys(L.sleeves).map(k=>`<option value="${k}">${L.sleeves[k].n}</option>`).join('');document.getElementById('pvD').max=LAST;
/* Shareable calculator links (enhancements 4): the setup lives in the
   URL hash (PsShare above). Applied on load before the first calc();
   re-written on every calc() via replaceState, so no history spam and
   the address bar always carries the setup on screen. */
const SHARE_DEFS={s:Object.keys(L.sleeves)[0],d:'2026-01-01',a:10000,v:'SPOT'};
function shareRead(){const setup={s:cS.value,d:document.getElementById('pvD').value,a:+document.getElementById('pvA').value||0,v:VEH,x:[]};
 /* The hash carries the snapped input date; a broken date falls back
    to the launch so a shared link never carries one. */
 const sd=parseStartDate(setup.d);setup.d=sd.ok?(sd.snap||setup.d):'2026-01-01';
 document.querySelectorAll('#pvX .pvx-row').forEach(r=>{const c=+r.querySelector('.pvx-a').value||0,dd=r.querySelector('.pvx-d').value;if(c>0&&dd)setup.x.push({amt:c,dt:dd})});
 return setup}
function shareSync(){const h=PsShare.encodeSetup(shareRead(),Object.keys(L.sleeves),SHARE_DEFS);
 if(location.hash.slice(1)===h)return;
 try{history.replaceState(null,'',location.pathname+location.search+(h?'#'+h:''))}catch(e){}}
function shareApply(){const setup=PsShare.decodeHash(location.hash.slice(1),Object.keys(L.sleeves));
 if(!setup)return false;
 if(setup.s)cS.value=setup.s;
 if(setup.d)document.getElementById('pvD').value=setup.d;
 if(setup.a)document.getElementById('pvA').value=setup.a;
 /* vehApply lives in the chart block above (runs first on this page);
    guarded so a calculator without a chart never throws. */
 if(setup.v&&setup.v!=='SPOT'&&typeof vehApply==='function')vehApply(setup.v);
 setup.x.forEach(e=>addRow(e.amt,e.dt));
 return true}
/* CR-005: extra lump-sum contributions, each bought at its trading day's 9:30 AM ET OPEN (assets/data/opens.json; BTC = Coinbase 9:30 AM ET price) at the sleeve's target weights; weekend/holiday dates are held to the next trading day's open; STRC dividends on those shares are reinvested at the pay day's open. A missing/bad open falls back to that day's close and the row says so. In ETF mode the BTC leg buys at the vehicle close (no vehicle opens exist) — disclosed in the fieldset note, the row note and the summary line. A vehicle price still missing in ETF mode throws instead of falling back to spot; the row is then excluded here and from the line, so the two stay in agreement. */
const cW=document.getElementById('pvX'),cAdd=document.getElementById('pvXAdd');
let LFB=0;const opx=(d,a)=>{const o=OP&&OP[d]&&OP[d][a],c=CL[d]&&CL[d][a];if(typeof o==='number'&&isFinite(o)&&o>0&&!(c>0&&Math.abs(o/c-1)>.25))return o;LFB++;return c};
function lumpVal(k,d,c){const s=L.sleeves[k],h={};const bpx=(dd,a)=>{if(a==='BTC'&&VEHMAP){const vp=vehPx(dd);if(vp==null){VEHGAP=dd;throw new Error('vehicle '+VEH+' price missing for '+dd);}return vp;}return opx(dd,a)};const vpx=(a)=>{if(a==='BTC'&&VEHMAP){const vp=vehPx(LAST);if(vp==null){VEHGAP=LAST;throw new Error('vehicle '+VEH+' price missing for '+LAST);}return vp;}return CL[LAST][a];};const w0=startW(k,d);for(const a in w0)h[a]=c*w0[a]/bpx(d,a);let rec=[];
 const evs=L.strc.map(([ex,pay,amt])=>({ex:firstOn(ex),pay:firstOn(pay),amt})).filter(e=>e.ex&&e.ex>d&&e.ex<=LAST).concat(metaEvs(k,d));
 const cpx=x=>a=>{if(a==='BTC'&&VEHMAP){const vp=vehPx(x);if(vp==null){VEHGAP=x;throw new Error('vehicle '+VEH+' price missing for '+x);}return vp;}return CL[x][a];};
 rebalance(k,h,d,cpx(d));
 for(const x of D){if(x<=d)continue;for(const e of evs)if(e.ex===x){e.cash=h[e.src||'STRC']*e.amt;rec.push(e)}
  const dv=routeOn(k,x);
  rec=rec.filter(e=>{if(e.pay&&e.pay===x){for(const a in dv)h[a]=(h[a]||0)+e.cash*dv[a]/bpx(x,a);return false}return true});rebalance(k,h,x,cpx(x))}
 let t=rec.reduce((y,e)=>y+e.cash,0);for(const a in h)t+=h[a]*vpx(a);return t}
function addRow(amt,dt){const r=document.createElement('div');r.className='pvx-row';
 r.innerHTML='<label>Amount (USD)<input type="number" class="pvx-a" min="1" step="1" inputmode="numeric" value="'+(amt||1000)+'"></label><label>Date<input type="date" class="pvx-d" min="2026-01-01" max="'+LAST+'" value="'+(dt||LAST)+'"></label><button type="button" class="pvx-rm" aria-label="Remove contribution">✕</button><p class="note pvx-n"></p>';
 r.querySelector('.pvx-rm').onclick=()=>{r.remove();calc()};r.querySelectorAll('input').forEach(i=>i.oninput=calc);cW.appendChild(r);calc()}
cAdd.onclick=()=>addRow();
function calc(e){e&&e.preventDefault();VEHGAP=null;const k=cS.value;let a=+document.getElementById('pvA').value||0;
 const sd=startDate();
 if(!sd.ok){document.getElementById('pvRS').textContent='–';document.getElementById('pvRSp').innerHTML='';document.getElementById('pvRB').textContent='–';document.getElementById('pvRBp').innerHTML='';document.getElementById('pvRN').textContent=sd.msg;if(document.getElementById('pvChart')&&window.__psRedraw)window.__psRedraw();shareSync();return;}
 const s0=sd.s0; /* 1 Jan of any year -> that year's base (lastOn('2026-01-01') is the launch base) */const v=SER[k].v;let sv=a*v[LAST]/v[s0],bv=a*CL[LAST].BTC/CL[s0].BTC,inv=a,nx=0;
 cW.querySelectorAll('.pvx-row').forEach(r=>{const c=+r.querySelector('.pvx-a').value||0,dd=r.querySelector('.pvx-d').value,n=r.querySelector('.pvx-n');
  if(!(c>0)){n.textContent='Enter an amount above $0 to include this contribution.';return}
  if(!dd){n.textContent='Pick a date to include this contribution.';return}
  if(dd<'2026-01-01'){n.textContent='Data starts Jan 1, 2026; pick a later date. Not included.';return}
  const bd=firstOn(dd);if(!bd){n.textContent='No trading day in the data yet for '+dd+' (latest is '+LAST+'). Not included.';return}
  LFB=0;let lv;try{lv=lumpVal(k,bd,c)}catch(e){n.textContent='Cannot price this contribution in '+VEH+' mode — vehicle price missing for '+(VEHGAP||bd)+'. Not included.';return}
  const bo=opx(bd,'BTC');sv+=lv;bv+=c*CL[LAST].BTC/bo;inv+=c;nx++;
  n.textContent=(bd!==dd?dd+' is not a trading day (market closed); bought at the next trading day\'s open, '+bd+'. ':'Bought at the '+bd+' open. ')+(VEH!=='SPOT'?'BTC leg at the '+VEH+' close (no vehicle opens exist). ':'')+(LFB?'Open price missing for part of this buy, so that part uses the close. ':'')+'Worth '+usd(lv)+' today.'});
 a=inv;
 document.getElementById('pvRS').textContent=usd(sv);document.getElementById('pvRSp').innerHTML=`<span class="${cls(sv-a)}">${fp(pct(a,sv))}</span>`;
 document.getElementById('pvRB').textContent=usd(bv);document.getElementById('pvRBp').innerHTML=`<span class="${cls(bv-a)}">${fp(pct(a,bv))}</span>`;
 const openTxt=VEH!=='SPOT'?` (each at its trading day's open, target weights; in ${VEH} mode the BTC leg is priced at the vehicle close, since no vehicle opens exist)`:` (each at its trading day's open, target weights)`;
 document.getElementById('pvRN').textContent=`Bought at the ${s0} close${nx?` plus ${nx} extra contribution${nx>1?'s':''}${openTxt}, total invested ${usd(inv)}`:''}, valued at the ${LAST} close. ${sv>=bv?'Beat':'Trailed'} spot BTC by ${usd(Math.abs(sv-bv))}.`
 if(document.getElementById('pvChart')&&window.__psRedraw)window.__psRedraw();shareSync();}
window.__psCalc=calc;document.getElementById('pvCalc').onsubmit=calc;['pvS','pvD','pvA'].forEach(i=>document.getElementById(i).oninput=calc);
const sharedSetup=shareApply();calc();
if(sharedSetup){const c=document.getElementById('calculator');if(c)c.scrollIntoView({behavior:(window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches)?'auto':'smooth'});}
/* Copy link to this setup (enhancements 4): copies the current URL,
   hash synced first so the link carries the setup on screen. */
const pvCopy=document.getElementById('pvCopyLink');
if(pvCopy){const copyLabel=pvCopy.textContent;
 pvCopy.addEventListener('click',()=>{
  shareSync();
  const url=location.href;
  const done=()=>{pvCopy.textContent='Copied ✓';setTimeout(()=>{pvCopy.textContent=copyLabel;},2000);};
  const fail=()=>{pvCopy.textContent='Copy the link from the address bar';setTimeout(()=>{pvCopy.textContent=copyLabel;},3000);};
  if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(url).then(done,fail);}
  else{try{const t=document.createElement('textarea');t.value=url;document.body.appendChild(t);t.select();const ok=document.execCommand('copy');t.remove();if(ok)done();else fail();}catch(e){fail();}}
 });}

}
}
let OP=null; /* CR-005 opens: {date:{asset:open}}, read by opx() in run() */
const opP=!document.getElementById('pvCalc')?Promise.resolve():fetch('../assets/data/opens.json',{cache:'no-store'}).then(r=>{if(!r.ok)throw new Error(r.status);return r.json()}).then(j=>{if(!j||typeof j.o!=='object'||Array.isArray(j.o))throw new Error('bad opens');OP=j.o}).catch(e=>{OP=null;console.warn('opens.json unavailable, lump sums priced at the close',e)});
loadHistory().finally(()=>opP.finally(run));
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();})();
