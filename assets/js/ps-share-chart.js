(function () {
  'use strict';
  var SURFACES = { btc: 1, desk: 1, cmp: 1, lab: 1, labcand: 1, ytd: 1, hash: 1, recap: 1 };
  function cleanVal(v) {
    v = String(v == null ? '' : v);
    return /^[A-Za-z0-9._~+,-]{1,120}$/.test(v) ? v : null;
  }
  function encode(surface, params) {
    if (!SURFACES[surface]) return '';
    var parts = ['share=' + surface];
    Object.keys(params || {}).sort().forEach(function (k) {
      if (!/^[a-z][a-z0-9]{0,15}$/.test(k)) return;
      var v = params[k];
      if (v == null || v === '' || v === false) return;
      if (v === true) v = '1';
      v = cleanVal(v);
      if (v != null) parts.push(k + '=' + v);
    });
    return '#' + parts.join('&');
  }
  function decode(hash) {
    var h = String(hash || '').replace(/^#/, '');
    if (h.length > 600) return null;
    var out = { surface: null, params: {} };
    var seen = {};
    h.split('&').forEach(function (pair) {
      var i = pair.indexOf('=');
      if (i < 1) return;
      var k = pair.slice(0, i), v = pair.slice(i + 1);
      if (seen[k]) return;
      seen[k] = 1;
      if (k === 'share') { if (SURFACES[v]) out.surface = v; return; }
      if (!/^[a-z][a-z0-9]{0,15}$/.test(k)) return;
      v = cleanVal(v);
      if (v != null) out.params[k] = v;
    });
    return out.surface ? out : null;
  }
  function pick(params, key, allowed, fallback) {
    var v = params && params[key];
    return allowed.indexOf(v) >= 0 ? v : fallback;
  }
  function pickList(params, key, allowed, fallback) {
    var v = params && params[key];
    if (typeof v !== 'string' || !v) return fallback;
    var list = v.split(',').filter(function (x, i, a) {
      return allowed.indexOf(x) >= 0 && a.indexOf(x) === i;
    });
    return list.length ? list : fallback;
  }
  function flag(params, key) { return !!(params && params[key] === '1'); }
  function linkFor(surface, params) {
    return location.origin + location.pathname + encode(surface, params);
  }
  function xText(spec, link) {
    spec = spec || {};
    var title = String(spec.title || 'PaperStreet chart').trim().slice(0, 80);
    var head = title + (spec.price ? ' \u2014 ' + String(spec.price).trim() : '');
    var detail = String(spec.sub || '').trim() ||
      (spec.pills || []).filter(Boolean).join(' \u00b7 ');
    var tail = '\n\nMake your own chart: ' + String(link || '');
    var text = head + (detail ? '\n' + detail : '') + tail;
    if (text.length > 260 && detail) {
      var room = 260 - head.length - tail.length - 2;
      detail = room > 0 ? detail.slice(0, room).trim() + '\u2026' : '';
      text = head + (detail ? '\n' + detail : '') + tail;
    }
    return text.slice(0, 280);
  }
  function xIntentUrl(text) {
    return 'https://x.com/intent/post?text=' + encodeURIComponent(String(text || ''));
  }
  function etNow() {
    try {
      return new Intl.DateTimeFormat('en-US', {
        timeZone: 'America/New_York', month: 'short', day: 'numeric', year: 'numeric',
        hour: 'numeric', minute: '2-digit', timeZoneName: 'short'
      }).format(new Date());
    } catch (e) { return new Date().toISOString(); }
  }
  function light() {
    return typeof document !== 'undefined' &&
      document.documentElement.getAttribute('data-theme') === 'light';
  }
  function pal() {
    return light()
      ? { bg: '#f6f8fb', card: '#ffffff', ink: '#0f172a', mut: '#475569', line: '#cbd5e1', cyan: '#0891b2', orange: '#ea580c' }
      : { bg: '#070b18', card: '#0b1224', ink: '#e8eef7', mut: '#94a3b8', line: '#263449', cyan: '#22d3ee', orange: '#f97316' };
  }
  var cssDone = false;
  function injectCss() {
    if (cssDone || typeof document === 'undefined') return;
    cssDone = true;
    var s = document.createElement('style');
    s.textContent =
      '.ps-share-chip{display:inline-flex;align-items:center;gap:5px;height:28px;padding:0 10px;border-radius:999px;border:1px solid var(--ps-share-line,#334155);background:transparent;color:inherit;font:600 12px Inter,system-ui,sans-serif;cursor:pointer;flex:none;white-space:nowrap}' +
      '.ps-share-chip:hover,.ps-share-chip[aria-expanded="true"]{border-color:#f97316;color:#f97316}' +
      '.ps-share-chip:focus-visible,.ps-share-btn:focus-visible{outline:2px solid #22d3ee;outline-offset:2px}' +
      '.ps-share-row{display:flex;justify-content:flex-end;margin:0 0 6px}' +
      '#ind-share-host{margin-left:auto}' +
      '.ps-share-title{font:700 13px Inter,system-ui,sans-serif;margin:0 0 8px}' +
      '.ps-share-sheet{margin-top:10px;border:1px dashed #22d3ee;border-radius:12px;padding:11px;text-align:left}' +
      '.ps-share-sheet img{width:auto;max-width:100%;height:auto;max-height:min(34vh,300px);display:block;margin:0 auto;border-radius:8px}' +
      '.ps-share-btns{display:flex;flex-wrap:wrap;gap:8px;margin-top:9px}' +
      '.ps-share-btn{border-radius:9px;padding:9px 12px;font:700 13px Inter,system-ui,sans-serif;cursor:pointer;border:1px solid #334155;background:transparent;color:inherit}' +
      '.ps-share-btn.primary{background:#22d3ee;border-color:#22d3ee;color:#06202b}' +
      '.ps-share-status{font-size:12.5px;margin-top:8px;min-height:1em;opacity:.85}' +
      '.ps-share-link{font-family:ui-monospace,monospace;font-size:11px;word-break:break-all;margin-top:8px;opacity:.75}';
    document.head.appendChild(s);
  }
  function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }
  function composite(spec) {
    var W = 1200, H = 675, p = pal();
    var cv = document.createElement('canvas');
    cv.width = W; cv.height = H;
    var ctx = cv.getContext('2d');
    ctx.fillStyle = p.bg; ctx.fillRect(0, 0, W, H);
    ctx.fillStyle = p.card; roundRect(ctx, 28, 28, W - 56, H - 56, 20); ctx.fill();
    ctx.strokeStyle = p.line; ctx.lineWidth = 1.5; roundRect(ctx, 28, 28, W - 56, H - 56, 20); ctx.stroke();
    ctx.fillStyle = p.ink; ctx.textBaseline = 'alphabetic';
    ctx.font = '800 40px Outfit, Inter, system-ui, sans-serif';
    ctx.fillText(String(spec.title || 'PaperStreet chart'), 64, 96, 760);
    if (spec.price) {
      ctx.font = '800 34px Inter, system-ui, sans-serif';
      ctx.fillStyle = p.cyan; ctx.textAlign = 'right';
      ctx.fillText(String(spec.price), W - 64, 96, 340);
      ctx.textAlign = 'left';
    }
    if (spec.sub) {
      ctx.font = '500 22px Inter, system-ui, sans-serif';
      ctx.fillStyle = p.mut;
      ctx.fillText(String(spec.sub), 64, 130, W - 128);
    }
    var top = spec.sub ? 148 : 118, bottom = H - 185;
    var canvases = (spec.canvases || []).filter(function (c) { return c && c.width > 0 && c.height > 0; });
    if (canvases.length) {
      var main = canvases[0], extra = canvases[1];
      var mainH = extra ? (bottom - top) * 0.8 : bottom - top;
      var drawInto = function (src, y, h) {
        var scale = Math.min((W - 128) / src.width, h / src.height);
        var w = src.width * scale, hh = src.height * scale;
        ctx.drawImage(src, 64 + (W - 128 - w) / 2, y + (h - hh) / 2, w, hh);
      };
      drawInto(main, top, mainH);
      if (extra) drawInto(extra, top + mainH + 6, bottom - top - mainH - 6);
    } else {
      ctx.font = '600 24px Inter, system-ui, sans-serif';
      ctx.fillStyle = p.mut;
      ctx.fillText('Chart image unavailable', 64, top + 60);
    }
    var pills = (spec.pills || []).filter(Boolean).slice(0, 10);
    var x = 64, y = H - 140;
    ctx.font = '700 19px Inter, system-ui, sans-serif';
    pills.forEach(function (label) {
      var w = ctx.measureText(label).width + 30;
      if (x + w > W - 64) return;
      ctx.fillStyle = light() ? '#e2e8f0' : '#1e293b';
      roundRect(ctx, x, y - 24, w, 34, 17); ctx.fill();
      ctx.fillStyle = p.ink;
      ctx.fillText(label, x + 15, y);
      x += w + 10;
    });
    ctx.strokeStyle = p.line;
    ctx.beginPath(); ctx.moveTo(64, H - 76); ctx.lineTo(W - 64, H - 76); ctx.stroke();
    ctx.font = '900 26px Outfit, Inter, system-ui, sans-serif';
    ctx.fillStyle = p.ink;
    ctx.fillText('Paper', 64, H - 40);
    var pw = ctx.measureText('Paper').width;
    ctx.fillStyle = p.orange;
    ctx.fillText('Street', 64 + pw, H - 40);
    ctx.font = '600 21px Inter, system-ui, sans-serif';
    ctx.fillStyle = p.mut;
    ctx.fillText('paperstreetbtc.com', 64 + pw + ctx.measureText('Street').width + 16, H - 40);
    ctx.font = '700 21px Inter, system-ui, sans-serif';
    ctx.fillStyle = p.cyan; ctx.textAlign = 'right';
    ctx.fillText('Make your own chart \u2192', W - 64, H - 40);
    ctx.textAlign = 'left';
    ctx.font = '500 17px Inter, system-ui, sans-serif';
    ctx.fillStyle = p.mut;
    ctx.fillText('As of ' + (spec.asOf || etNow()), 64, H - 96, 700);
    return cv;
  }
  function toBlob(cv, type, quality) {
    return new Promise(function (resolve, reject) {
      if (!cv.toBlob) { reject(new Error('no toBlob')); return; }
      cv.toBlob(function (b) { b ? resolve(b) : reject(new Error('empty image')); }, type, quality);
    });
  }
  function val(v) { return typeof v === 'function' ? v() : v; }
  var sheetSeq = 0;
  function attach(opts) {
    injectCss();
    var chip = document.createElement('button');
    chip.type = 'button';
    chip.className = 'ps-share-chip';
    chip.textContent = '\u2197 Share';
    chip.setAttribute('aria-label', opts.label || 'Share this chart');
    chip.setAttribute('aria-haspopup', 'dialog');
    chip.setAttribute('aria-expanded', 'false');
    if (opts.chipParent) opts.chipParent.appendChild(chip);
    var sheet = document.createElement('div');
    sheet.className = 'ps-share-sheet';
    sheet.hidden = true;
    sheetSeq += 1;
    sheet.id = 'ps-share-sheet-' + sheetSeq;
    sheet.setAttribute('role', 'dialog');
    sheet.setAttribute('aria-modal', 'false');
    sheet.setAttribute('aria-labelledby', sheet.id + '-title');
    chip.setAttribute('aria-controls', sheet.id);
    sheet.innerHTML =
      '<div class="ps-share-title" id="' + sheet.id + '-title"></div>' +
      '<img alt="Preview of the chart image to share">' +
      '<div class="ps-share-btns">' +
      '<button type="button" class="ps-share-btn primary" data-act="x">Share for X</button>' +
      '<button type="button" class="ps-share-btn" data-act="copy">Copy image (PNG)</button>' +
      '<button type="button" class="ps-share-btn" data-act="jpeg">Download JPEG</button>' +
      '<button type="button" class="ps-share-btn" data-act="share" hidden>Share\u2026</button>' +
      '<button type="button" class="ps-share-btn" data-act="link">Copy link</button>' +
      '</div><div class="ps-share-link"></div>' +
      '<div class="ps-share-status" role="status" aria-live="polite"></div>';
    if (opts.sheetAfter && opts.sheetAfter.parentNode) {
      opts.sheetAfter.parentNode.insertBefore(sheet, opts.sheetAfter.nextSibling);
    } else if (opts.chipParent) {
      opts.chipParent.parentNode.insertBefore(sheet, opts.chipParent.nextSibling);
    }
    sheet.querySelector('.ps-share-title').textContent = opts.label || 'Share this chart';
    var img = sheet.querySelector('img');
    var status = sheet.querySelector('.ps-share-status');
    var linkEl = sheet.querySelector('.ps-share-link');
    var shareBtn = sheet.querySelector('[data-act="share"]');
    var current = null;
    function spec() {
      return {
        title: val(opts.title), price: val(opts.price), sub: val(opts.sub),
        pills: val(opts.pills) || [], canvases: val(opts.canvases) || [],
        asOf: etNow()
      };
    }
    function refresh() {
      current = composite(spec());
      img.src = current.toDataURL('image/jpeg', 0.9);
      linkEl.textContent = val(opts.link) || '';
      try {
        var probe = new File(['x'], 'paperstreet-chart.jpg', { type: 'image/jpeg' });
        shareBtn.hidden = !(navigator.share && navigator.canShare && navigator.canShare({ files: [probe] }));
      } catch (e) { shareBtn.hidden = true; }
    }
    function say(msg) { status.textContent = msg; }
    chip.addEventListener('click', function () {
      var open = sheet.hidden;
      sheet.hidden = !open;
      chip.setAttribute('aria-expanded', open ? 'true' : 'false');
      if (open) {
        say('');
        try { refresh(); } catch (e) { say('Could not build the image.'); }
        var first = sheet.querySelector('[data-act="x"]');
        if (first) { try { first.focus({ preventScroll: true }); } catch (e) { first.focus(); } }
        var reveal = function () { if (!sheet.hidden) sheet.scrollIntoView({ block: 'end', inline: 'nearest' }); };
        if (img.complete) reveal();
        else img.addEventListener('load', reveal, { once: true });
      }
    });
    sheet.addEventListener('keydown', function (e) {
      if (e.key !== 'Escape' || sheet.hidden) return;
      e.preventDefault(); e.stopPropagation();
      sheet.hidden = true;
      chip.setAttribute('aria-expanded', 'false');
      chip.focus();
    });
    sheet.addEventListener('click', function (e) {
      var btn = e.target.closest && e.target.closest('[data-act]');
      if (!btn) return;
      var act = btn.getAttribute('data-act');
      try { refresh(); } catch (err) { say('Could not build the image.'); return; }
      if (act === 'x') {
        var xLink = val(opts.link) || location.href;
        var xBody = xText(spec(), xLink);
        var coarse = window.matchMedia && window.matchMedia('(pointer: coarse)').matches;
        var canFileShare = false;
        try {
          var probeFile = new File(['x'], 'paperstreet-chart.jpg', { type: 'image/jpeg' });
          canFileShare = !!(navigator.share && navigator.canShare && navigator.canShare({ files: [probeFile] }));
        } catch (e) { canFileShare = false; }
        if (coarse && canFileShare) {
          toBlob(current, 'image/jpeg', 0.92).then(function (blob) {
            var file = new File([blob], 'paperstreet-chart.jpg', { type: 'image/jpeg' });
            return navigator.share({ files: [file], text: xBody, title: val(opts.title) || 'PaperStreet chart' });
          }).then(function () { say('Shared.'); }, function (err) {
            if (err && err.name === 'AbortError') say('');
            else say('Share failed \u2014 use Copy image, then paste into X.');
          });
          return;
        }
        var copied = null;
        if (navigator.clipboard && window.ClipboardItem) {
          try {
            copied = navigator.clipboard.write([new ClipboardItem({ 'image/png': toBlob(current, 'image/png') })]);
          } catch (e) {
            copied = toBlob(current, 'image/png').then(function (blob) {
              return navigator.clipboard.write([new ClipboardItem({ 'image/png': blob })]);
            });
          }
        }
        var win = window.open(xIntentUrl(xBody), '_blank');
        if (win) { try { win.opener = null; } catch (e) {} }
        var report = function (ok) {
          if (win) {
            say(ok
              ? 'X compose opened with the text filled in \u2014 paste (Ctrl/Cmd+V) to attach the chart image, then hit Post.'
              : 'X compose opened with the text filled in \u2014 attach the chart with Download JPEG, then hit Post.');
          } else {
            say(ok
              ? 'Popup blocked \u2014 image copied. Open X, start a post, paste the image, and add: ' + xLink
              : 'Popup blocked \u2014 use Download JPEG, then attach it to a new X post with: ' + xLink);
          }
        };
        if (copied) copied.then(function () { report(true); }, function () { report(false); });
        else report(false);
      } else if (act === 'copy') {
        if (!navigator.clipboard || !window.ClipboardItem) {
          say('Copying an image is not supported in this browser \u2014 use Download JPEG.');
          return;
        }
        toBlob(current, 'image/png').then(function (blob) {
          return navigator.clipboard.write([new ClipboardItem({ 'image/png': blob })]);
        }).then(function () {
          say('Image copied (PNG) \u2014 paste it into any chat.');
        }, function () {
          say('Copy failed in this browser \u2014 use Download JPEG.');
        });
      } else if (act === 'jpeg') {
        toBlob(current, 'image/jpeg', 0.92).then(function (blob) {
          var a = document.createElement('a');
          a.href = URL.createObjectURL(blob);
          a.download = 'paperstreet-chart.jpg';
          document.body.appendChild(a); a.click(); a.remove();
          setTimeout(function () { URL.revokeObjectURL(a.href); }, 4000);
          say('JPEG downloaded (1200\u00d7675).');
        }, function () { say('Download failed in this browser.'); });
      } else if (act === 'share') {
        toBlob(current, 'image/jpeg', 0.92).then(function (blob) {
          var file = new File([blob], 'paperstreet-chart.jpg', { type: 'image/jpeg' });
          return navigator.share({ files: [file], title: val(opts.title) || 'PaperStreet chart', url: val(opts.link) || location.href });
        }).then(function () { say('Shared.'); }, function (err) {
          if (err && err.name === 'AbortError') say('');
          else say('Share failed \u2014 use Copy image or Download JPEG.');
        });
      } else if (act === 'link') {
        var url = val(opts.link) || location.href;
        var done = function () { say('Link copied \u2014 it opens this exact chart view.'); };
        var fail = function () { say('Copy failed \u2014 the link is shown above.'); };
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(url).then(done, fail);
        } else {
          var ta = document.createElement('textarea');
          ta.value = url; document.body.appendChild(ta); ta.select();
          try { document.execCommand('copy') ? done() : fail(); } catch (err) { fail(); }
          ta.remove();
        }
      }
    });
    return { chip: chip, sheet: sheet, refresh: refresh };
  }
  function chipRowBefore(el) {
    var row = document.createElement('div');
    row.className = 'ps-share-row';
    el.parentNode.insertBefore(row, el);
    return row;
  }
  function pressed(sel, attr) {
    return Array.prototype.slice.call(document.querySelectorAll(sel))
      .filter(function (b) { return b.getAttribute('aria-pressed') === 'true' || b.classList.contains('is-on') || b.classList.contains('on') || b.classList.contains('active'); })
      .map(function (b) { return b.getAttribute(attr); })
      .filter(Boolean);
  }
  function clickToMatch(sel, attr, wanted) {
    Array.prototype.slice.call(document.querySelectorAll(sel)).forEach(function (b) {
      var on = b.getAttribute('aria-pressed') === 'true' || b.classList.contains('is-on') || b.classList.contains('on') || b.classList.contains('active');
      var want = wanted.indexOf(b.getAttribute(attr)) >= 0;
      if (on !== want) b.click();
    });
  }

  function restoreGroups(groups, done, stale) {
    var tries = 0;
    var attempt = function () {
      if (stale && stale()) return;
      tries++;
      var allMatch = true;
      groups.forEach(function (g) {
        var btns = Array.prototype.slice.call(document.querySelectorAll(g.sel));
        if (!btns.length) { allMatch = false; return; }
        var synced = btns.some(function (b) {
          return b.hasAttribute('aria-pressed') || b.classList.contains('is-on') ||
            b.classList.contains('on') || b.classList.contains('active');
        });
        if (!synced) { allMatch = false; return; }
        var cur = pressed(g.sel, g.attr).slice().sort().join(',');
        var want = g.wanted.slice().sort().join(',');
        if (cur !== want) { allMatch = false; g.clicks = (g.clicks || 0) + 1; if (g.clicks <= 3) clickToMatch(g.sel, g.attr, g.wanted); }
      });
      if (allMatch) { if (done) done(); return; }
      if (tries < 25) setTimeout(attempt, 400);
      else if (done) done();
    };
    attempt();
  }
  function text(id) {
    var el = document.getElementById(id);
    return el ? el.textContent.trim() : '';
  }
  var autoDone = false;
  var shared = null;
  var cmpGen = 0;
  function restoreCmp(cmp) {
    var gen = ++cmpGen;
    var stale = function () { return gen !== cmpGen; };
    var started = false;
    var run = function () {
      if (started || stale() || !shared || shared.surface !== 'cmp') return;
      started = true;
      var p = shared.params;
      var groups = [
        { sel: '#cmp-ranges button', attr: 'data-cmp-range', wanted: [pick(p, 'r', ['1M', '3M', '6M', 'ytd'], 'ytd')] },
        { sel: '#cmp-bench button', attr: 'data-cmp-bench', wanted: pickList(p, 'bench', ['BTC', 'SPY', 'QQQ'], []) }
      ];
      if (p.sym) groups.push({ sel: '#cmp-symbols button', attr: 'data-cmp-symbol',
        wanted: pickList(p, 'sym', Array.prototype.map.call(document.querySelectorAll('#cmp-symbols button'), function (b) { return b.getAttribute('data-cmp-symbol'); }), ['IBIT', 'MSTR']) });
      restoreGroups(groups, function () {
        var view = pick(p, 'view', ['lines', 'bars', 'heat'], 'lines');
        var tab = document.querySelector('[data-cmp-view="' + view + '"]');
        if (tab && tab.getAttribute('aria-selected') !== 'true') tab.click();
        cmp.scrollIntoView({ block: 'center' });
      }, stale);
    };
    if (window.__psCmpReady) { run(); return; }
    document.addEventListener('ps-cmp-ready', run, { once: true });
    setTimeout(run, 400);
  }
  function auto() {
    if (autoDone) return;
    autoDone = true;
    shared = decode(location.hash);
    var jobs = [];
    var restores = [];
    var cmp = document.getElementById('screener-chart');
    if (cmp) {
      var cmpView = function () {
        return {
          r: pick({ r: (pressed('#cmp-ranges button', 'data-cmp-range')[0] || 'ytd') }, 'r', ['1M', '3M', '6M', 'ytd'], 'ytd'),
          sym: pressed('#cmp-symbols button', 'data-cmp-symbol').join(','),
          bench: pressed('#cmp-bench button', 'data-cmp-bench').join(','),
          view: (document.querySelector('[data-cmp-view][aria-selected="true"]') || {}).getAttribute
            ? document.querySelector('[data-cmp-view][aria-selected="true"]').getAttribute('data-cmp-view') : 'lines'
        };
      };
      jobs.push(function () {
        attach({
          canvas: cmp,
          chipParent: chipRowBefore(document.getElementById('cmp-stage') || cmp.closest('.cmp-stage') || cmp),
          sheetAfter: cmp.closest('.cmp-stage') || cmp,
          label: 'Share the Desk comparison chart',
          title: 'The Desk \u2014 comparison',
          sub: function () { return text('cmp-note'); },
          pills: function () {
            var v = cmpView();
            return [v.r === 'ytd' ? 'YTD' : v.r].concat(v.sym ? v.sym.split(',') : [])
              .concat(v.bench ? v.bench.split(',') : []);
          },
          canvases: function () { return [cmp]; },
          link: function () {
            var v = cmpView(), p = {};
            if (v.r !== 'ytd') p.r = v.r;
            if (v.sym !== 'IBIT,MSTR' && v.sym !== 'MSTR,IBIT') p.sym = v.sym;
            if (v.bench) p.bench = v.bench;
            if (v.view && v.view !== 'lines') p.view = v.view;
            return linkFor('cmp', p);
          }
        });
      });
      restores.push(function () {
        if (shared && shared.surface === 'cmp') restoreCmp(cmp);
      });
    }
    var lab = document.getElementById('pvChart');
    if (lab) {
      var labView = function () {
        return {
          ser: pressed('#pvSeries button', 'data-k').join(','),
          r: pressed('#pvRange button', 'data-r')[0] || ''
        };
      };
      jobs.push(function () {
        attach({
          chipParent: chipRowBefore(lab.closest('.chartbox') || lab),
          sheetAfter: lab.closest('.chartbox') || lab,
          label: 'Share the Portfolio Lab chart',
          title: 'Portfolio Lab',
          sub: function () { return text('pvChartNote'); },
          pills: function () {
            var v = labView();
            return (v.r ? [v.r] : []).concat(v.ser ? v.ser.split(',') : []);
          },
          canvases: function () { return [lab]; },
          link: function () {
            var v = labView(), p = {};
            if (v.ser) p.ser = v.ser;
            if (v.r) p.r = v.r;
            return linkFor('lab', p);
          }
        });
      });
      restores.push(function () {
        if (shared && shared.surface === 'lab') {
          var p = shared.params, groups = [];
          if (p.ser) groups.push({ sel: '#pvSeries button', attr: 'data-k',
            wanted: pickList(p, 'ser', Array.prototype.map.call(document.querySelectorAll('#pvSeries button'), function (b) { return b.getAttribute('data-k'); }), ['hodlr', 'BTC', 'GLD', 'MSTR']) });
          if (p.r) groups.push({ sel: '#pvRange button', attr: 'data-r', wanted: [p.r] });
          restoreGroups(groups, function () { lab.scrollIntoView({ block: 'center' }); });
        }
      });
    }
    var labCand = document.getElementById('pvCandles');
    if (labCand) {
      jobs.push(function () {
        attach({
          chipParent: chipRowBefore(labCand.closest('.chartbox') || labCand),
          sheetAfter: labCand.closest('.chartbox') || labCand,
          label: 'Share the sleeve candles chart',
          title: 'Sleeve candles',
          sub: function () { return text('pvCandNote'); },
          pills: function () { return pressed('#pvCandS button', 'data-k'); },
          canvases: function () { return [labCand]; },
          link: function () {
            var k = pressed('#pvCandS button', 'data-k')[0];
            return linkFor('labcand', k ? { k: k } : {});
          }
        });
      });
      restores.push(function () {
        if (shared && shared.surface === 'labcand' && shared.params.k) {
          restoreGroups([{ sel: '#pvCandS button', attr: 'data-k', wanted: [shared.params.k] }],
            function () { labCand.scrollIntoView({ block: 'center' }); });
        }
      });
    }
    var ytd = document.getElementById('ytdChart');
    if (ytd) {
      var ytdView = function () {
        return {
          sleeve: pressed('.sleeve-btn', 'data-sleeve').join(',') || 'berkshire',
          bench: pressed('.bench-selector .bench-btn', 'data-bench')[0] || 'btc',
          mode: pressed('#modeToggle .bench-btn', 'data-mode')[0] || 'live'
        };
      };
      jobs.push(function () {
        var wrap = ytd.closest('.chart-wrap') || ytd;
        attach({
          chipParent: chipRowBefore(wrap),
          sheetAfter: wrap,
          label: 'Share the sleeve tracker chart',
          title: 'Sleeve tracker',
          price: function () { return text('stat-now'); },
          sub: function () {
            return [text('ytdLbl'), text('stat-ytd')].filter(Boolean).join(' ');
          },
          pills: function () {
            var v = ytdView();
            return v.sleeve.split(',').concat(['vs ' + v.bench, v.mode]);
          },
          canvases: function () { return [ytd]; },
          link: function () {
            var v = ytdView(), p = {};
            if (v.sleeve !== 'berkshire') p.sleeve = v.sleeve;
            if (v.bench !== 'btc') p.bench = v.bench;
            if (v.mode !== 'live') p.mode = v.mode;
            return linkFor('ytd', p);
          }
        });
      });
      restores.push(function () {
        if (shared && shared.surface === 'ytd') {
          var p = shared.params;
          restoreGroups([
            { sel: '.sleeve-btn', attr: 'data-sleeve',
              wanted: pickList(p, 'sleeve', ['berkshire', 'hodlr', 'hf', 'saylor'], ['berkshire']) },
            { sel: '.bench-selector .bench-btn', attr: 'data-bench',
              wanted: [pick(p, 'bench', ['btc', 'spy', 'qqq', 'brk', 'gold', 'mstr'], 'btc')] },
            { sel: '#modeToggle .bench-btn', attr: 'data-mode',
              wanted: [pick(p, 'mode', ['live', 'me'], 'live')] }
          ], function () { ytd.scrollIntoView({ block: 'center' }); });
        }
      });
    }
    var hash = document.getElementById('hashC');
    if (hash) {
      jobs.push(function () {
        attach({
          chipParent: chipRowBefore(hash),
          sheetAfter: hash,
          label: 'Share the hash rate chart',
          title: 'Network hash rate',
          price: function () { return text('hashNow'); },
          pills: function () {
            var on = document.querySelector('#hashRg button.on, #hashRg button.active, #hashRg button[aria-pressed="true"]');
            return on ? [on.textContent.trim()] : [];
          },
          canvases: function () { return [hash]; },
          link: function () { return linkFor('hash', {}); }
        });
      });
      restores.push(function () {
        if (shared && shared.surface === 'hash') hash.scrollIntoView({ block: 'center' });
      });
    }
    var recap = document.getElementById('recapChart');
    if (recap) {
      jobs.push(function () {
        var box = recap.closest('.chartbox') || recap;
        attach({
          chipParent: chipRowBefore(box),
          sheetAfter: box,
          label: 'Share this recap chart',
          title: function () {
            var h = document.querySelector('h1');
            return h ? h.textContent.trim() : 'Monthly recap';
          },
          sub: 'Bitcoin daily closes',
          canvases: function () { return [recap]; },
          link: function () { return linkFor('recap', {}); }
        });
      });
      restores.push(function () {
        if (shared && shared.surface === 'recap') recap.scrollIntoView({ block: 'center' });
      });
    }
    jobs.forEach(function (job) { try { job(); } catch (e) {} });
    restores.forEach(function (restore) { try { restore(); } catch (e) {} });
    window.addEventListener('hashchange', function () {
      var next = decode(location.hash);
      if (!next) return;
      shared = next;
      restores.forEach(function (restore) { try { restore(); } catch (e) {} });
    });
  }
  var api = {
    encode: encode, decode: decode, pick: pick, pickList: pickList, flag: flag,
    linkFor: linkFor, xText: xText, xIntentUrl: xIntentUrl,
    attach: attach, composite: composite, auto: auto, etNow: etNow
  };
  if (typeof window !== 'undefined') {
    window.PSChartShare = api;
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', auto);
    } else {
      auto();
    }
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
