/* Next-page prefetch (19 Dec 2026): makes nav taps feel instant by
   fetching the likely next page's HTML before the tap, in two ways:
   1. Hover / keyboard-focus / touchstart on a nav link (intent), and
   2. Idle time after load, for the two likeliest next pages per page
      (Desk + Clock are the most-visited after Home).
   Document prefetch only (<link rel="prefetch" as="document">): the
   browser caches the HTML, no JS runs, so no analytics page-open
   events, no live-quote fetches, no side effects of any kind. The
   page's own CSS/JS still load on arrival (mostly cache-warm from
   the current page's shared assets).
   Guard rails:
   - Allowlist only: the five public pages + recap month pages.
     The hidden video page (video.html), /me/, /custom/ and anything
     else can never be prefetched, even if a link to it appears.
   - Respects data-saver: navigator.connection.saveData, and slow
     connections (effectiveType slow-2g / 2g) get no prefetch at all;
     idle prefetch additionally requires 4g (or no Network
     Information API, e.g. Safari) — hover intent still works on 3g.
   - Same-origin only, no hash-only links, no downloads, no
     target=_blank, deduped, capped at 6 prefetches per page load.
   - Idle work waits for window load + requestIdleCallback and is
     skipped while the tab is hidden.
   Loaded with defer on the five public pages, right after ps-ev.js.
   Removing the script tags removes the feature completely. */
(function(){
  try{
    var MAX_PREFETCH=6, HOVER_MS=65;
    // Likeliest next pages per current page (idle prefetch, max 2).
    var NEXT={
      '/':['/screener.html','/clock/'],
      '/index.html':['/screener.html','/clock/'],
      '/screener.html':['/clock/','/'],
      '/clock/':['/screener.html','/'],
      '/clock/index.html':['/screener.html','/'],
      '/compare/':['/screener.html','/clock/'],
      '/compare/index.html':['/screener.html','/clock/'],
      '/recap/':['/','/screener.html'],
      '/recap/index.html':['/','/screener.html']
    };
    var MONTH_RE=/^\/recap\/\d{4}-\d{2}\/(index\.html)?$/;
    function pathAllowed(p){
      return Object.prototype.hasOwnProperty.call(NEXT,p) || MONTH_RE.test(p);
    }
    // Connection gate, re-read at fire time (it can change mid-visit).
    // level: 'none' = no prefetch at all, 'intent' = hover/touch only,
    // 'idle' = idle prefetch allowed too.
    function connLevel(){
      var c=navigator.connection||navigator.mozConnection||navigator.webkitConnection;
      if(!c) return 'idle'; // Safari/Firefox: no API, assume fine
      if(c.saveData) return 'none';
      var t=c.effectiveType||'';
      if(t==='slow-2g'||t==='2g') return 'none';
      if(t==='3g') return 'intent';
      return 'idle';
    }
    var done={}, count=0;
    function prefetch(url){
      if(count>=MAX_PREFETCH) return false;
      var u;
      try{ u=new URL(url,location.href); }catch(e){ return false; }
      if(u.origin!==location.origin) return false;
      if(!pathAllowed(u.pathname)) return false;
      // Never prefetch the page we are already on (hash variants incl.).
      var here=location.pathname;
      var norm=function(p){ return p.replace(/index\.html$/,''); };
      if(norm(u.pathname)===norm(here)) return false;
      var key=u.pathname;
      if(done[key]) return false;
      done[key]=1; count++;
      var l=document.createElement('link');
      l.rel='prefetch'; l.as='document'; l.href=u.pathname;
      document.head.appendChild(l);
      return true;
    }
    function anchorEligible(a){
      if(!a||!a.getAttribute) return false;
      var href=a.getAttribute('href');
      if(!href||href.charAt(0)==='#') return false;
      if(a.hasAttribute('download')) return false;
      var target=a.getAttribute('target');
      if(target&&target!=='_self') return false;
      var rel=(a.getAttribute('rel')||'').toLowerCase();
      if(rel.indexOf('external')!==-1) return false;
      var u;
      try{ u=new URL(href,location.href); }catch(e){ return false; }
      return u.origin===location.origin && pathAllowed(u.pathname);
    }
    // Test hook (pure reads, no behaviour change).
    window.__psPrefetch={pathAllowed:pathAllowed,connLevel:connLevel,
      anchorEligible:anchorEligible,prefetch:prefetch,
      count:function(){ return count; }};
    // Listeners are always installed; the connection gate is re-read
    // at fire time, so toggling data-saver mid-visit is honoured.
    // --- Intent: hover (65ms dwell, so sweeping the nav does not
    // fire), keyboard focus, and touchstart (fires before click).
    var hoverTimer=null, hoverHref=null;
    function intent(a){
      if(connLevel()==='none') return;
      if(anchorEligible(a)) prefetch(a.getAttribute('href'));
    }
    document.addEventListener('pointerover',function(e){
      var a=e.target&&e.target.closest?e.target.closest('a[href]'):null;
      if(!a||a.getAttribute('href')===hoverHref) return;
      hoverHref=a.getAttribute('href');
      if(hoverTimer) clearTimeout(hoverTimer);
      hoverTimer=setTimeout(function(){ intent(a); },HOVER_MS);
    },{passive:true});
    document.addEventListener('pointerout',function(e){
      var a=e.target&&e.target.closest?e.target.closest('a[href]'):null;
      if(a&&a.getAttribute('href')===hoverHref){
        hoverHref=null;
        if(hoverTimer){ clearTimeout(hoverTimer); hoverTimer=null; }
      }
    },{passive:true});
    document.addEventListener('focusin',function(e){
      var a=e.target&&e.target.closest?e.target.closest('a[href]'):null;
      if(a) intent(a);
    });
    document.addEventListener('touchstart',function(e){
      var a=e.target&&e.target.closest?e.target.closest('a[href]'):null;
      if(a) intent(a);
    },{passive:true});
    // --- Idle: likeliest next pages, after load, tab visible, fast
    // connection. Recap index also warms its newest month page (the
    // first month link in the list) instead of the generic pair.
    function idlePrefetch(){
      if(document.hidden) return;
      if(connLevel()!=='idle') return;
      var list=(NEXT[location.pathname]||[]).slice();
      if(location.pathname==='/recap/'||location.pathname==='/recap/index.html'){
        var first=document.querySelector('#list a[href]');
        if(first&&anchorEligible(first)) list=[first.getAttribute('href'),'/'];
      }
      for(var i=0;i<list.length&&i<2;i++) prefetch(list[i]);
    }
    function scheduleIdle(){
      if(window.requestIdleCallback) window.requestIdleCallback(idlePrefetch,{timeout:3000});
      else setTimeout(idlePrefetch,1500);
    }
    if(document.readyState==='complete') scheduleIdle();
    else window.addEventListener('load',scheduleIdle);
  }catch(e){ /* never throw, never block the page */ }
})();
