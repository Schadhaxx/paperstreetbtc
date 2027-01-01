/* Pre-computed stats display (Python supercharge, slice 3 — proposal).
   The numbers come from stats.json on the data branch, pre-computed by
   tools/stats.py. This file only DISPLAYS them; it never re-derives a
   stat in JS. If the fetch fails (stats.json is not published yet) the
   section stays hidden. PSStats.render(S) is pure — it takes the stats
   object and returns the HTML string — so it can be tested without a
   browser. */
window.PSStats = (function () {
  var ORDER = ['berkshire', 'hodlr', 'hf', 'saylor',
               'btc', 'spy', 'qqq', 'brk', 'mstr', 'gold'];
  var NAMES = {berkshire: 'Berkshire Killer', hodlr: 'Hodler Jam Sandwich',
    hf: 'Hedge Fund Killer', saylor: 'Saylor Moon', btc: 'Spot BTC',
    spy: 'S&P 500', qqq: 'QQQ', brk: 'Berkshire', mstr: 'MSTR', gold: 'Gold'};
  function monthInProgress(asOf) {
    if (!/^\d{4}-\d\d-\d\d$/.test(asOf || '')) return false;
    var d = new Date(asOf + 'T12:00:00Z');
    do {
      d.setUTCDate(d.getUTCDate() + 1);
      var iso = d.toISOString().slice(0, 10);
      var wd = d.getUTCDay();
      var hol = (window.ET && ET.holiday) ? ET.holiday(iso) : false;
    } while (wd === 0 || wd === 6 || hol);
    return d.toISOString().slice(0, 7) === asOf.slice(0, 7);
  }
  function esc(s) {
    return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function pc(x) {
    if (x == null || !isFinite(x)) return '—';
    return (x >= 0 ? '+' : '') + x.toFixed(2) + '%';
  }
  function usd(x) {
    if (x == null || !isFinite(x)) return '—';
    return (x < 0 ? '-$' : '$') + Math.abs(x).toLocaleString('en-US',
      {maximumFractionDigits: 0});
  }
  function usd2(x) {
    if (x == null || !isFinite(x)) return '—';
    return '$' + x.toFixed(2);
  }
  function cls(x) { return x == null ? '' : (x >= 0 ? 'pos' : 'neg'); }
  function mon(d) { // '2026-11-05' -> 'Nov 5'
    var M = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep',
      'Oct', 'Nov', 'Dec'];
    var p = d.split('-');
    return M[+p[1] - 1] + ' ' + (+p[2]);
  }
  function monShort(mo) { // '2026-11' -> 'Nov'
    var M = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep',
      'Oct', 'Nov', 'Dec'];
    return M[+mo.slice(5, 7) - 1];
  }
  function render(S) {
    if (!S || !S.series) return '';
    var h = '';
    // Spot labelling (Grok Bot review #2): state visibly that these
    // figures use the Spot BTC book, not the selected ETF vehicle.
    // Rendered from stats.json (S.spot_note), with the same wording as
    // a fallback so older stats files still label correctly.
    h += '<p class="pv-spot-note">' + esc(S.spot_note ||
      'Spot BTC book — these figures use the Spot BTC book, not the ' +
      'selected ETF vehicle (IBIT/FBTC).') + '</p>';
    // The explanatory note from stats.json (pre-computed, Spot mode
    // only) — rendered in-page, not just carried in the file.
    if (S.note) h += '<p class="note">' + esc(S.note) + '</p>';
    // badges, only when one is active
    if (S.badges && S.badges.length) {
      h += '<p class="pv-stats-badges">' + S.badges.map(function (b) {
        return '<span class="pv-badge">' + esc(b.text) + ' · ' +
          esc(mon(b.date)) + '</span>';
      }).join(' ') + '</p>';
    }
    // summary table: sleeves, then benchmarks. The year column is the
    // current year's return (derived from stats.json's as_of); Since
    // launch is the return vs the 31 Dec 2025 launch base.
    var yr = S.as_of ? S.as_of.slice(0, 4) : '';
    var ytdHead = yr ? yr + ' YTD' : 'YTD';
    h += '<div class="pv-stats-scroll"><table class="pv-stats"><thead><tr>' +
      '<th>Series</th><th>' + esc(ytdHead) + '</th><th>Since launch</th><th>' + esc(monShort(S.series.berkshire.mtd_month)) +
      '</th><th>Best day\u2020</th><th>Worst day\u2020</th><th>Drawdown\u2020</th><th>Vol\u2020</th>' +
      '</tr></thead><tbody>';
    ORDER.forEach(function (k) {
      var s = S.series[k];
      if (!s) return;
      /* year_pct is the year's return; since_launch_pct is vs the launch
         base. Old stats.json files carry ytd_pct (the since-launch
         return under the old name) — use it as the fallback until the
         next recap run regenerates stats.json. */
      var ytd = (s.year_pct != null) ? s.year_pct : s.ytd_pct;
      var sl = (s.since_launch_pct != null) ? s.since_launch_pct : s.ytd_pct;
      h += '<tr><td class="pv-sname">' + esc(s.name || NAMES[k] || k) + '</td>' +
        '<td class="' + cls(ytd) + '">' + pc(ytd) + '</td>' +
        '<td class="' + cls(sl) + '">' + pc(sl) + '</td>' +
        '<td class="' + cls(s.mtd_pct) + '">' + pc(s.mtd_pct) + '</td>' +
        '<td>' + (s.best_day ? '<span class="pos">' + pc(s.best_day.pct) +
          '</span> <span class="note">' + esc(mon(s.best_day.date)) + '</span>' : '—') + '</td>' +
        '<td>' + (s.worst_day ? '<span class="neg">' + pc(s.worst_day.pct) +
          '</span> <span class="note">' + esc(mon(s.worst_day.date)) + '</span>' : '—') + '</td>' +
        '<td class="' + cls(s.drawdown_pct) + '">' + pc(s.drawdown_pct) + '</td>' +
        '<td>' + pc(s.vol_ann_pct) + '</td></tr>';
    });
    h += '</tbody></table></div>';
    var py = yr ? String(+yr - 1) : '';
    h += '<p class="note">Pre-computed from the daily closes — ' + esc(ytdHead) +
      ' is % change from the 31 Dec ' + esc(py) + ' close; Since launch is % change ' +
      'from the 31 Dec 2025 close; ' + esc(monShort(S.series.berkshire.mtd_month)) +
      ' is the month\u2019s return vs the prior month-end. \u2020 Since launch (31 Dec 2025): best/worst day, ' +
      'drawdown (vs the peak) and vol (annualised daily volatility) cover every close since launch, not just ' + esc(yr || 'this year') + '. Benchmarks are indexed to 100.</p>';
    // monthly returns, sleeves only
    var months = Object.keys(S.series.berkshire.monthly || {}).sort();
    var mtdOpen = monthInProgress(S.as_of);
    if (months.length) {
      h += '<div class="pv-stats-scroll"><table class="pv-stats"><thead><tr>' +
        '<th>Month</th><th>Berkshire</th><th>Hodler</th><th>HF</th>' +
        '<th>Saylor</th></tr></thead><tbody>';
      months.forEach(function (mo) {
        var isMtd = mtdOpen && mo === S.as_of.slice(0, 7);
        h += '<tr><td>' + esc(monShort(mo)) + (isMtd ? ' *' : '') + '</td>';
        ['berkshire', 'hodlr', 'hf', 'saylor'].forEach(function (k) {
          var v = S.series[k] && S.series[k].monthly[mo];
          h += '<td class="' + cls(v) + '">' + pc(v) + '</td>';
        });
        h += '</tr>';
      });
      h += '</tbody></table></div>';
      if (mtdOpen) h += '<p class="note">* ' + esc(monShort(S.as_of.slice(0, 7))) +
        ' is month-to-date through ' + esc(mon(S.as_of)) + '.</p>';
    }
    // Pulse context, per sleeve
    if (S.pulse) {
      h += '<p class="pv-pulse-ctx">';
      h += ['berkshire', 'hodlr', 'hf', 'saylor'].map(function (k) {
        var p = S.pulse[k];
        if (!p) return '';
        var start = p.above_start >= 0
          ? usd(p.above_start) + ' above the $100,000 launch (31 Dec 2025)'
          : usd(-p.above_start) + ' below the $100,000 launch (31 Dec 2025)';
        var peak = p.below_peak <= 0.005
          ? 'at its peak'
          : usd(p.below_peak) + ' below its peak (' + usd(p.peak_value) +
            ' on ' + esc(mon(p.peak_date)) + ')';
        return '<strong>' + esc(NAMES[k]) + ':</strong> ' + usd(p.value) +
          ' today, ' + start + ', ' + peak + '.';
      }).filter(Boolean).join('<br>');
      h += '</p>';
    }
    // dividend calendar: next payment + the month total.
    // Modelled label (confirmed by Sunil): the per-day $/share is
    // MODELLED / APPROXIMATE, pending source-confirmed payable
    // precision — never a guaranteed daily payment. The declared
    // monthly total is retained as declared.
    if (S.dividends && S.dividends.upcoming && S.dividends.upcoming.length) {
      var nx = S.dividends.upcoming[0];
      var mo = nx.record.slice(0, 7);
      var mt = S.dividends.month_totals && S.dividends.month_totals[mo];
      var modelled = nx.per_share_modelled !== false;
      var modelledNote = S.dividends.per_share_note ||
        'Modelled — the per-day $/share is approximate, pending ' +
        'source-confirmed payable precision; the declared monthly ' +
        'total stands.';
      h += '<p class="pv-div-cal"><strong>Next STRC payment:</strong> ' +
        esc(mon(nx.pay)) + ' — ' +
        (modelled ? 'modelled ~$' + (+nx.per_share).toFixed(4) + '/share'
          : '$' + (+nx.per_share).toFixed(4) + '/share') +
        ' (Berkshire ' + usd2(nx.cash.berkshire) + ' · Hodler ' +
        usd2(nx.cash.hodlr) + ' · HF ' + usd2(nx.cash.hf) + ' · Saylor ' +
        usd2(nx.cash.saylor) + '). ' +
        S.dividends.upcoming.length + ' daily payments left in ' +
        esc(monShort(mo)) +
        (mt ? ' — ' + esc(monShort(mo)) + ' total $' +
          mt.per_share.toFixed(2) + '/share declared.' : '') +
        (modelled ? ' <span class="note">' + esc(modelledNote) + '</span>' : '') + '</p>';
    }
    // CSV export
    h += '<p class="note"><a href="https://raw.githubusercontent.com/' +
      'Schadhaxx/paperstreetbtc/data/history.csv">Download the full ' +
      'history as CSV</a> (daily closes, 31 Dec 2025 to ' +
      esc(mon(S.as_of)) + ').</p>';
    return h;
  }
  // loader: fetch stats.json from the data branch; stay hidden on failure.
  function load() {
    var el = document.getElementById('pvStats');
    if (!el) return;
    fetch('https://raw.githubusercontent.com/Schadhaxx/paperstreetbtc/data/' +
      'stats.json?t=' + Date.now(), {cache: 'no-store'})
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (S) {
        var html = render(S);
        if (html) el.innerHTML = html;
        el.classList.remove('is-waiting'); /* CLS fix: stats rendered (or empty), reserved height no longer needed */
      })
      .catch(function () { /* stats not published yet: leave hidden, but release the reserved height so the page does not keep a tall blank hole */ el.classList.remove('is-waiting'); });
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', load);
  } else { load(); }
  return {render: render, load: load};
})();
