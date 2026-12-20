/* Shared chart math (dedupe slice 1, Dec 2026): the Catmull-Rom trace,
   rounded-rect path and nice-number step that compare.js, s2.js and
   screener-chart.js each carried a verbatim copy of. One definition now;
   consumers alias the names they already call. Behaviour is unchanged:
   traceLine is the Chart.js splineCurve port all three copies matched,
   and niceNum keeps the screener copy's non-positive guard (the compare
   copy returned NaN there; its only callers pass span/(ticks-1) with
   span > 0, so the guard is unreachable on that path).
   niceTicks here is the plot-height form compare.js and s2.js shared
   verbatim; screener-chart.js keeps its own cmpNiceTicks, which takes
   maxTicks directly — different semantics, kept local on purpose. btcchart-panel.js keeps its own
   minified copy for now: it is lazy-loaded by btcchart.js, so sharing
   this file there needs loader sequencing (follow-up slice). */
(function () {
  function clamp(v, lo, hi) { return Math.max(Math.min(v, hi), lo); }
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
  /* Trace a (possibly smoothed) line through xs/ys. The caller must have
     begun the path; control points are clamped to bounds when given. */
  function traceLine(ctx, xs, ys, tension, bounds) {
    var n = xs.length;
    if (n < 1) return;
    ctx.moveTo(xs[0], ys[0]);
    if (n === 1) return;
    if (!tension || n === 2) { for (var i = 1; i < n; i++) ctx.lineTo(xs[i], ys[i]); return; }
    var cp1x = [], cp1y = [], cp2x = [], cp2y = [], j;
    for (j = 0; j < n; j++) {
      var p = Math.max(0, j - 1), q = Math.min(n - 1, j + 1);
      var c = spline(xs[p], ys[p], xs[j], ys[j], xs[q], ys[q], tension);
      cp1x[j] = c.prev.x; cp1y[j] = c.prev.y; cp2x[j] = c.next.x; cp2y[j] = c.next.y;
    }
    if (bounds) {
      for (j = 0; j < n; j++) {
        cp1x[j] = clamp(cp1x[j], bounds.l, bounds.r); cp1y[j] = clamp(cp1y[j], bounds.t, bounds.b);
        cp2x[j] = clamp(cp2x[j], bounds.l, bounds.r); cp2y[j] = clamp(cp2y[j], bounds.t, bounds.b);
      }
    }
    for (var i = 0; i < n - 1; i++) {
      ctx.bezierCurveTo(cp2x[i], cp2y[i], cp1x[i + 1], cp1y[i + 1], xs[i + 1], ys[i + 1]);
    }
  }
  function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.lineTo(x + w - r, y); ctx.arcTo(x + w, y, x + w, y + r, r);
    ctx.lineTo(x + w, y + h - r); ctx.arcTo(x + w, y + h, x + w - r, y + h, r);
    ctx.lineTo(x + r, y + h); ctx.arcTo(x, y + h, x, y + h - r, r);
    ctx.lineTo(x, y + r); ctx.arcTo(x, y, x + r, y, r);
    ctx.closePath();
  }
  function niceNum(x) {
    if (!(x > 0)) return 1;
    var r = Math.round(x);
    if (Math.abs(x - r) < x / 1e3) x = r;
    var p = Math.pow(10, Math.floor(Math.log10(x)));
    var s = x / p;
    return (s <= 1 ? 1 : s <= 2 ? 2 : s <= 5 ? 5 : 10) * p;
  }
  function niceTicks(min, max, plotH) {
    if (!(max > min)) { max = min + 1; }
    var mt = Math.min(11, Math.ceil((plotH || 320) / 14.4));
    if (mt < 2) mt = 2;
    var g = mt - 1, span = max - min, step = niceNum(span / g);
    var k = Math.ceil(max / step) - Math.floor(min / step);
    if (k > g) step = niceNum(k * step / g);
    var t0 = Math.floor(min / step) * step, t1 = Math.ceil(max / step) * step, out = [];
    for (var v = t0; v <= t1 + step * 0.01; v += step) out.push(Math.round(v * 1000) / 1000);
    return out;
  }
  window.PSChartMath = { clamp: clamp, spline: spline, traceLine: traceLine, roundRect: roundRect, niceNum: niceNum, niceTicks: niceTicks };
})();
