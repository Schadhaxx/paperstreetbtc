#!/usr/bin/env node
/* Safe optimization quick bundle (19 Dec 2026, branch pepper-optimization-dec19):
   #5 owl PNG->WebP on remaining bare refs, #9 preconnect/font-preload parity,
   #10 passive/cached scroll handlers, #11 clock visibility pause + hashrate
   60s->10min, rAF-coalesced non-indicator hover (s2/compare). Static audits. */
const fs = require('fs'), path = require('path');
const R = path.join(__dirname, '..');
let n = 0, f = 0;
const chk = (name, ok) => { n++; if (!ok) { f++; console.log('FAIL', name); } else console.log('PASS', name); };
const src = (p) => fs.readFileSync(path.join(R, p), 'utf8');
const idx = src('index.html'), cmp = src('compare/index.html'), clk = src('clock/index.html'), vid = src('video.html');
chk('#5 no bare owl PNG in index (all picture/webp)', !/<img src="assets\/img\/owl-220\.png" alt="" width="30"/.test(idx.replace(/<picture>.*?<\/picture>/g, '')) && (idx.match(/owl-220\.webp/g) || []).length >= 3 && src('assets/articles.json').includes('owl-220.webp'));
chk('#5 s1 modal owl webp', src('assets/js/s1.js').includes('owl-220.webp'));
chk('#5 xfollow picture sizing + consistent pin', src('assets/css/xfollow.css').includes('.xf-owl picture') && new Set([...(idx + cmp).matchAll(/xfollow\.css\?v=([A-Za-z0-9_-]+)/g)].map(m => m[1])).size === 1);
chk('#9 index preconnects raw+worker', idx.includes('preconnect" href="https://raw.githubusercontent.com"') && idx.includes('preconnect" href="https://paperstreet-quotes.schadha08.workers.dev"'));
chk('#9 compare preconnects + font preloads', cmp.includes('preconnect" href="https://raw.githubusercontent.com"') && cmp.includes('preload" href="../assets/fonts/inter-normal-latin.woff2"') && cmp.includes('preload" href="../assets/fonts/outfit-normal-latin.woff2"'));
chk('#9 clock preconnects + outfit preload', clk.includes('preconnect" href="https://mempool.space"') && clk.includes('preload" href="../assets/fonts/outfit-normal-latin.woff2"'));
chk('#9 video preconnect', vid.includes('preconnect" href="https://paperstreet-video.pages.dev"'));
const s3 = src('assets/js/s3.js');
chk('#10 s3 passive+rAF+cached state', s3.includes("{ passive: true }") && s3.includes('requestAnimationFrame(syncTopBtn)') && s3.includes('on === topShown'));
const scr = src('assets/js/screener.js');
chk('#10 screener scrolls passive+capture, tile cache invalidated', (scr.match(/passive: true, capture: true/g) || []).length === 3 && scr.includes('pillTilesCache = null; refreshPill()'));
chk('#11 clock tick/update/rotate hidden-paused + refresh on return', clk.includes('if(!document.hidden)tick()') && clk.includes("if(!document.hidden)update('interval')") && clk.includes('!paused&&!document.hidden'));
chk('#11 hashrate 10min + hidden pause + copy', clk.includes('},600000)') && clk.includes('refreshes every 10 min') && !clk.includes('setInterval(fetchHash,60000)'));
chk('hover rAF coalesce s2+compare', src('assets/js/s2.js').includes('queueHover') && src('assets/js/compare.js').includes('queueHover'));
chk('page scripts each pinned once', [['s1.js', idx], ['s2.js', idx], ['s3.js', idx], ['screener.js', src('screener.html')], ['compare.js', cmp]].every(([name, text]) => new Set([...text.matchAll(new RegExp(name.replace('.', '\\.') + '\\?v=([A-Za-z0-9_-]+)', 'g'))].map(m => m[1])).size === 1));
chk('indicator chart lazy via pinned loader, engine pinned in loader', /desk-lazy-loader\.js\?v=[A-Za-z0-9_-]+/.test(src('screener.html')) && !src('screener.html').includes('<script src="assets/js/screener-indicator-chart.js') && /screener-indicator-chart\.js\?v=[A-Za-z0-9_-]+/.test(src('assets/js/desk-lazy-loader.js')));console.log(f ? `${f}/${n} FAILED` : `ALL ${n} PASS`);
process.exit(f ? 1 : 0);
