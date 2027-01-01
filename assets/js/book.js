/* Ledger engine: holdings/cash as of any date from PSLEDGER + the site's own daily closes (history.json). No stored NAVs or snapshots.
   History load hardening (19 Dec 2026): 8s AbortController timeout per
   attempt, up to 3 attempts with backoff on network/timeout/5xx only,
   closes validated before use, and the last validated history kept in
   localStorage (ps-history-last-good-v1) as a fallback. A cached
   fallback is never presented as live: B.stale/B.asOf/B.asOfLabel say
   so, s6 labels it on the page, and a 'pshistorystale' event fires.
   With no usable cache, B.ready rejects exactly as before.
   Second origin (20 Dec 2026): if the raw.githubusercontent data-branch
   load fails outright, the same history.json is fetched from the
   GitHub API contents endpoint (api.github.com, raw media type) — a
   different origin serving the same data branch, so a raw-host outage
   or block no longer drops Home to the stale cache. The mirror copy
   is validated exactly like the primary and adopted as
   historySource='mirror' (fresh, not stale-labelled: it is the live
   data branch, just another door). Only when both origins fail does
   the last-good cache serve. A ?psdata= local override never touches
   the mirror. vehicle-daily.json (same-origin shipped asset) likewise
   falls back to the raw main-branch copy if the shipped file fails. */
(function(){
  var L=window.PSLEDGER, RAW='https://raw.githubusercontent.com/Schadhaxx/paperstreetbtc/data/',
      MIRROR='https://api.github.com/repos/Schadhaxx/paperstreetbtc/contents/history.json?ref=data',
      VEHICLE_MIRROR='https://raw.githubusercontent.com/Schadhaxx/paperstreetbtc/main/assets/data/vehicle-daily.json';
  /* Local testing override: ?psdata=/some/local/dir/ (same-origin relative path only) */
  var q=(location.search.match(/[?&]psdata=([^&]+)/)||[])[1], DATA=RAW;
  if(q){try{q=decodeURIComponent(q);}catch(e){q='';}if(/^\/(?!\/)[\w\/.-]*\/$/.test(q)&&q.indexOf('..')<0)DATA=q;}
  var B={DATA:DATA,KEYS:['berkshire','hodlr','hf','saylor'],H:null,dates:[],last:null,ev:[],
    stale:false,asOf:null,asOfLabel:null,historySource:null,cachedAt:null,
    HISTORY_CACHE_KEY:'ps-history-last-good-v1',HISTORY_TIMEOUT_MS:8000,HISTORY_ATTEMPTS:3};
  function sessOnOrAfter(d){for(var i=0;i<B.dates.length;i++)if(B.dates[i]>=d)return B.dates[i];return null;}
  /* Vehicle toggle, Day 2: one engine, parameterised by price series.
     priceAt(asset, isoDate) returns the price of that asset on that session.
     Spot: history.json closes for every asset (unchanged behaviour).
     ETF (IBIT/FBTC): BTC is priced from vehicle-daily.json, every other asset
     from history.json. Crucially the BTC slice is RE-BASED in vehicle units:
     init BTC units = $weight / vehicle base close, NOT spot units x vehicle
     price. Keeping spot units and swapping the price would collapse the
     $100,000 start (e.g. Berkshire's BTC slice would read ~$24k at base
     instead of $40k), breaking the weights/start rule. Re-basing preserves
     weights and the $100k start exactly, and the sleeve then tracks the
     vehicle return. Dividend buys follow the same rule: STRC cash buys the
     selected vehicle at the pay session's vehicle close in ETF mode
     (locked 29 Oct 2026), spot at the spot close in spot mode. */
  var RG={};(L.regimes||[]).forEach(function(g){RG[g.sleeve]=g;});
  function nextDay(d){return new Date(Date.parse(d+'T00:00:00Z')+864e5).toISOString().slice(0,10);}
  function buildTimeline(priceAt){
    var tl={};
    B.KEYS.forEach(function(k){var s=L.sleeves[k],init={},hist=[],evs=[];
      Object.keys(s.w).forEach(function(a){init[a]=L.start*s.w[a]/priceAt(a,L.base);});
      var cur=JSON.parse(JSON.stringify(init)),g=RG[k],rs=null;
      function heldOn(d){var x=init;hist.forEach(function(st){if(st.d<=d)x=st.h;});return x;}
      function reset(){if(rs||!g||B.last<g.effective)return;var d=g.effective,t=0,nx={};
        Object.keys(cur).forEach(function(a){t+=cur[a]*priceAt(a,d);});
        Object.keys(g.target).forEach(function(a){nx[a]=t*g.target[a]/priceAt(a,d);});
        rs={d:d,settled:t,before:cur,after:nx,btcDelta:(nx.BTC||0)-(cur.BTC||0)};
        cur=JSON.parse(JSON.stringify(nx));hist.push({d:nextDay(d),h:JSON.parse(JSON.stringify(cur))});}
      var list=B.ev.slice();
      if(g)(B.mev||[]).forEach(function(e){if(e.ex>g.effective)list.push(e);});
      /* events in pay order; STRC shares counted at the ex-date (STRC is never traded, computed generally anyway) */
      list.sort(function(x,y){return (x.payTd||'9')<(y.payTd||'9')?-1:1;}).forEach(function(e){
        if(g&&(!e.payTd||e.payTd>g.effective))reset();
        var on=g&&e.record<=g.effective&&e.ex>g.effective?g.effective:(g&&e.record>g.effective&&e.ex<=g.effective?nextDay(g.effective):e.ex),r;
        if(e.src){r={record:e.record,ex:e.ex,pay:e.pay,payTd:e.payTd,dps:e.dps,src:'META',meta:heldOn(e.ex).META||0};r.cash=r.meta*e.dps;}
        else{r={record:e.record,ex:e.ex,pay:e.pay,payTd:e.payTd,dps:e.dps,strc:heldOn(on).STRC||0};r.cash=r.strc*e.dps;}
        var dv=rs?g.div:s.div;
        if(e.payTd){r.buy={};Object.keys(dv).forEach(function(a){var px=priceAt(a,e.payTd),n=r.cash*dv[a]/px;cur[a]=(cur[a]||0)+n;r.buy[a]={units:n,px:px};});
          hist.push({d:e.payTd,h:JSON.parse(JSON.stringify(cur))});}
        evs.push(r);});
      reset();
      tl[k]={init:init,hist:hist,evs:evs};if(rs)tl[k].reset=rs;});
    return tl;
  }
  function build(){
    var C=B.H.closes; B.dates=Object.keys(C).sort(); B.last=B.dates[B.dates.length-1];
    B.ev=L.strc.filter(function(e){return e[1]>L.base;}).map(function(e){return {record:e[0],ex:e[1],pay:e[2],dps:e[3],payTd:sessOnOrAfter(e[2])};});
    B.mev=(L.metaDivs||[]).map(function(e){return {record:e.record||e.ex,ex:e.ex,pay:e.pay,dps:e.amt,payTd:sessOnOrAfter(e.pay),src:'META'};});
    B.tl=buildTimeline(function(a,d){return C[d][a];});
    B.tlV={SPOT:B.tl}; B.vehicleMaps={}; B.vehicleDates={};
  }
  /* Load vehicle-daily.json (parsed object) and build one timeline per vehicle.
     Staleness rule (documented limit = 1 session): a session missing from a
     vehicle series may be filled with that vehicle's prior close ONLY if the
     prior close is at most 1 session older (e.g. today's session before the
     nightly ETF close is appended). The fill is reported in B.vehicleStatus
     so the page labels it ("as of <date>"). If any vehicle is 2+ sessions
     behind the latest Spot session, or a non-positive/non-finite value or an
     interior gap of 2+ sessions exists, this throws (err.stale=true for the
     tail case) and vehicle.js falls back to Spot and says why. */
  B.VEHICLE_MAX_LAG=1;
  B.loadVehicleData=function(vd){
    if(!B.H)throw new Error('history not loaded');
    var status={end:null,lag:0,ends:{}};
    ['IBIT','FBTC'].forEach(function(v){
      var raw={};(vd.vehicles[v]||[]).forEach(function(p){
        var x=p[1];if(typeof x!=='number'||!isFinite(x)||!(x>0))throw new Error('vehicle '+v+' bad value on '+p[0]);
        raw[p[0]]=x;});
      var rawDates=Object.keys(raw).sort(), m={};
      if(!rawDates.length)throw new Error('vehicle '+v+' empty');
      var vEnd=rawDates[rawDates.length-1]; status.ends[v]=vEnd;
      var tailLag=B.dates.filter(function(d){return d>vEnd;}).length;
      if(tailLag>B.VEHICLE_MAX_LAG){var e=new Error('vehicle '+v+' stale: last close '+vEnd+', '+tailLag+' sessions behind Spot');e.stale=true;e.end=vEnd;e.lag=tailLag;throw e;}
      if(!status.end||vEnd<status.end)status.end=vEnd;
      if(tailLag>status.lag)status.lag=tailLag;
      var j=-1, gap=0;
      B.dates.forEach(function(d){
        while(j+1<rawDates.length&&rawDates[j+1]<=d)j++;
        if(j<0)throw new Error('vehicle '+v+' missing session '+d+' (no prior close)');
        gap=(rawDates[j]===d)?0:gap+1;
        if(gap>B.VEHICLE_MAX_LAG)throw new Error('vehicle '+v+' missing '+gap+' sessions up to '+d);
        m[d]=raw[rawDates[j]];
      });
      B.vehicleMaps[v]=m; B.vehicleDates[v]=Object.keys(m).sort();
      B.tlV[v]=buildTimeline(function(a,d){return a==='BTC'?m[d]:B.H.closes[d][a];});
    });
    B.vehicleStatus=status;
    B.vehicleData=vd; return B.tlV;
  };
  /* Browser load of the static vehicle file (main-branch asset, same origin).
     Day 3 wires this in; Day 2 tests call loadVehicleData directly. */
  B.loadVehicle=function(){
    function once(url){return fetch(url,{cache:'no-store'}).then(function(r){if(!r.ok)throw new Error(r.status);return r.json();});}
    return once('assets/data/vehicle-daily.json')
      .catch(function(){return once(VEHICLE_MIRROR);})
      .then(function(j){return B.loadVehicleData(j);});};
  /* Last vehicle close on or before d: the weekend/holiday flat rule — an ETF
     part is flat at the Friday close through the weekend, spot keeps moving. */
  B.vehiclePriceOnOrBefore=function(v,d){var ds=B.vehicleDates[v],out=null;if(!ds)throw new Error('vehicle not loaded: '+v);
    for(var i=0;i<ds.length;i++){if(ds[i]<=d)out=B.vehicleMaps[v][ds[i]];else break;}return out;};
  function atFrom(t,k,d){var x=t[k],h=x.init;x.hist.forEach(function(st){if(st.d<=d)h=st.h;});var cash=0;
    x.evs.forEach(function(e){if(e.ex<=d&&(!e.payTd||d<e.payTd))cash+=e.cash;});return {h:h,cash:cash};}
  B.btcStack=function(k,d,vehicle){vehicle=vehicle||'SPOT';var t=vehicle==='SPOT'?B.tl:B.tlV[vehicle];if(!t)throw new Error('vehicle not loaded: '+vehicle);
    var x=t[k],sb=0,mb=0;d=d||B.last;
    x.evs.forEach(function(e){if(e.payTd&&e.payTd<=d&&e.buy&&e.buy.BTC){if(e.src)mb+=e.buy.BTC.units;else sb+=e.buy.BTC.units;}});
    return {initial_btc:x.init.BTC||0,strc_div_btc:sb,meta_div_btc:mb,dividend_stacked_btc:sb+mb,
      rebalance_btc_delta:x.reset&&d>x.reset.d?x.reset.btcDelta:0,total_btc_held:atFrom(t,k,d).h.BTC||0};};
  B.regimeOn=function(k,d){var g=RG[k];return g&&d>g.effective&&B.last>=g.effective?g:null;};
  B.targetOn=function(k,d){var g=B.regimeOn(k,d);return g?g.target:L.sleeves[k].w;};
  function valueFrom(t,k,d,px){var s=atFrom(t,k,d),v=s.cash;Object.keys(s.h).forEach(function(a){v+=s.h[a]*px(a);});return v;}
  /* holdings + receivable cash as of date d (ISO). Events whose pay session is not in history yet stay receivable. */
  B.at=function(k,d){return atFrom(B.tl,k,d);};
  /* Vehicle-aware holdings: vehicle 'SPOT' (default) is the unchanged book.
     IBIT/FBTC require loadVehicleData first; Saylor Moon has no BTC slice,
     so its vehicle timeline is identical to spot by construction. */
  B.atV=function(k,d,vehicle){vehicle=vehicle||'SPOT';var t=vehicle==='SPOT'?B.tl:B.tlV[vehicle];if(!t)throw new Error('vehicle not loaded: '+vehicle);return atFrom(t,k,d);};
  B.events=function(k){return B.tl[k].evs;};
  B.eventsV=function(k,vehicle){vehicle=vehicle||'SPOT';var t=vehicle==='SPOT'?B.tl:B.tlV[vehicle];if(!t)throw new Error('vehicle not loaded: '+vehicle);return t[k].evs;};
  B.close=function(d){return B.H.closes[d];};
  B.value=function(k,d,px){return valueFrom(B.tl,k,d,px);};
  B.nav=function(k,d){var c=B.H.closes[d];return B.value(k,d,function(a){return c[a];});};
  /* Vehicle NAV at a session close. pxFn, if given, supplies live prices
     (for BTC: the live vehicle quote in ETF mode, the live spot price in
     spot mode); without it, the session close is used for every asset. */
  B.navV=function(k,d,vehicle,pxFn){vehicle=vehicle||'SPOT';
    if(vehicle==='SPOT')return pxFn?B.value(k,d,pxFn):B.nav(k,d);
    var t=B.tlV[vehicle];if(!t)throw new Error('vehicle not loaded: '+vehicle);
    if(pxFn)return valueFrom(t,k,d,pxFn);
    var c=B.H.closes[d],m=B.vehicleMaps[vehicle];
    return valueFrom(t,k,d,function(a){return a==='BTC'?m[d]:c[a];});};
  /* Year helpers (future-proofing, Rev 6 report §2/§4): the current year is
     the year of the latest session in the data, never the wall clock.
     yearBase(year) = the last session on or before 31 Dec of (year-1) —
     the base a year view's return is measured against. For 2026 that is
     the launch base 2025-12-31; for 2027 it is the last 2026 session. */
  B.yearBase=function(year){var cut=(+year-1)+'-12-31',out=L.base;
    for(var i=0;i<B.dates.length;i++){if(B.dates[i]<=cut)out=B.dates[i];else break;}
    return out;};
  B.curYear=function(){return +B.last.slice(0,4);};
  /* Live display year (r3, Chief's note): the same rule as the BTC
     panel's dataYear() — the year of the last SHIPPED close. The sleeve
     history is NYSE sessions only, so on the first 2027 session (Jan 4)
     B.last is still 31 Dec 2026 while btc-daily.json already ends in
     2027 (BTC trades Jan 1-3). The live labels follow the later of the
     two; month-end views keep their own year. Home only needs that
     one end date, so it reads the tiny btc-meta.json summary the
     btc_daily pipeline writes in the same run as btc-daily.json
     (mitigation: a missing/invalid meta falls back to the full
     btc-daily.json exactly as before; until either loads, or if both
     fail, this falls back to curYear()). Fires 'psdatayear' once known. */
  B.btcEnd=null; B.btcEndSource=null;
  B.dataYear=function(){var y=B.last?+B.last.slice(0,4):null;if(B.btcEnd){var by=+String(B.btcEnd).slice(0,4);if(!y||by>y)y=by;}return y;};
  function btcEndFrom(url,source){return fetch(url,{cache:'no-store'}).then(function(r){if(!r.ok)throw new Error(r.status);return r.json();}).then(function(j){
    var end=j&&j.end;
    if(!/^\d{4}-\d{2}-\d{2}$/.test(end||''))throw new Error('bad end');
    var p=end.split('-'),d=new Date(Date.UTC(+p[0],+p[1]-1,+p[2]));
    if(d.getUTCFullYear()!==+p[0]||d.getUTCMonth()!==+p[1]-1||d.getUTCDate()!==+p[2])throw new Error('bad end');
    return {end:end,source:source};});}
  try{btcEndFrom('assets/data/btc-meta.json','meta').catch(function(){return btcEndFrom('assets/data/btc-daily.json','daily');})
    .then(function(x){B.btcEnd=x.end;B.btcEndSource=x.source;try{window.dispatchEvent(new Event('psdatayear'));}catch(e){}}).catch(function(){});}catch(e){}
  /* benchmarks: index (100 = base close). SPY/QQQ total return (distributions reinvested at the ex-date close). Gold = GLD ETF close (price return).
     baseDate (optional) re-indexes to 100 at that session's close instead
     of the launch base — the year view passes yearBase(year). */
  var BM={btc:'BTC',spy:'SPY',qqq:'QQQ',brk:'BRK.B',mstr:'MSTR',gold:'GLD'};
  B.BM=BM;
  B.bench=function(k,d,baseDate){var bd=baseDate||L.base;var C=B.H.closes,b=C[bd][BM[k]];
    if(k==='spy'||k==='qqq'){var sh=1/b,dv=(B.H.divs||{})[BM[k]]||{};B.dates.forEach(function(x){if(x>bd&&x<=d&&dv[x])sh+=sh*dv[x]/C[x][BM[k]];});return 100*sh*C[d][BM[k]];}
    return 100*C[d][BM[k]]/b;};
  /* chart points: base, last session of each completed month, latest close.
     With a year: year-base + that year's month-end sessions + the year's
     latest session (the current year's latest close, or the year's last
     session for a past year). No year = the original since-launch set. */
  B.points=function(year){
    if(year==null){var out=[L.base],lm=B.last.slice(0,7);
      for(var i=1;i<B.dates.length;i++){var d=B.dates[i],nx=B.dates[i+1];if(d.slice(0,7)<lm&&(!nx||nx.slice(0,7)!==d.slice(0,7)))out.push(d);}
      if(out[out.length-1]!==B.last)out.push(B.last);return out;}
    var yb=B.yearBase(year),ystr=String(year);
    var inYear=B.dates.filter(function(d){return d.slice(0,4)===ystr;});
    if(!inYear.length)return [yb];
    var lmY=inYear[inYear.length-1].slice(0,7),outY=[yb];
    for(var i=0;i<B.dates.length;i++){var d=B.dates[i],nx=B.dates[i+1];
      if(d>yb&&d.slice(0,4)===ystr&&d.slice(0,7)<lmY&&(!nx||nx.slice(0,7)!==d.slice(0,7)))outY.push(d);}
    var lastInYear=inYear[inYear.length-1];
    if(outY[outY.length-1]!==lastInYear)outY.push(lastInYear);
    return outY;};
  /* ---- history.json load: timeout + retry + validate + last-good cache ---- */
  var META_FROM=(L.regimes||[]).filter(function(g){return g.target.META;}).map(function(g){return g.effective;}).sort()[0]||null;
  function requiredAssets(d){var seen={},out=[];
    B.KEYS.forEach(function(k){var s=L.sleeves[k]||{};
      [s.w||{},s.div||{}].forEach(function(m){Object.keys(m).forEach(function(a){if(!seen[a]){seen[a]=1;out.push(a);}});});});
    Object.keys(BM).forEach(function(k){var a=BM[k];if(!seen[a]){seen[a]=1;out.push(a);}});
    if(d&&META_FROM&&d>=META_FROM&&!seen.META)out.push('META');
    return out;}
  B.requiredAssets=requiredAssets;
  function validISODate(d){if(!/^\d{4}-\d{2}-\d{2}$/.test(d||''))return false;
    var p=d.split('-'),x=new Date(Date.UTC(+p[0],+p[1]-1,+p[2]));
    return x.getUTCFullYear()===+p[0]&&x.getUTCMonth()===+p[1]-1&&x.getUTCDate()===+p[2];}
  /* A history is usable only if every session row carries a finite,
     positive close for every asset the book prices (sleeve weights,
     dividend buys, benchmarks) and the launch base session exists.
     Anything else would surface as NaN NAVs, so it is rejected whole
     rather than partially trusted. Returns the sorted session dates. */
  function validateHistory(h){
    function bad(why){var e=new Error('bad history: '+why);e.badHistory=true;throw e;}
    if(!h||typeof h!=='object'||Array.isArray(h))bad('not an object');
    var C=h.closes;
    if(!C||typeof C!=='object'||Array.isArray(C))bad('closes missing');
    var dates=Object.keys(C).sort();
    if(!dates.length)bad('closes empty');
    if(!C[L.base])bad('base session '+L.base+' missing');
    var req0=requiredAssets(),req1=META_FROM?requiredAssets(META_FROM):req0;
    for(var i=0;i<dates.length;i++){var d=dates[i],row=C[d],req=META_FROM&&d>=META_FROM?req1:req0;
      if(!validISODate(d))bad('bad session date '+d);
      if(!row||typeof row!=='object'||Array.isArray(row))bad('bad row '+d);
      for(var j=0;j<req.length;j++){var v=row[req[j]];
        if(typeof v!=='number'||!isFinite(v)||!(v>0))bad(req[j]+' close on '+d+' is not a positive number');}}
    if(h.divs!=null){if(typeof h.divs!=='object'||Array.isArray(h.divs))bad('divs not an object');
      Object.keys(h.divs).forEach(function(sym){var m=h.divs[sym];
        if(!m||typeof m!=='object'||Array.isArray(m))bad('divs.'+sym+' not an object');
        Object.keys(m).forEach(function(d){var v=m[d];
          if(!validISODate(d)||typeof v!=='number'||!isFinite(v)||v<0)bad('divs.'+sym+' on '+d);});});}
    return dates;}
  /* Last-good cache: live source only (a ?psdata= local override must
     neither seed nor read the live fallback). Every access is guarded:
     private-mode/quota failures are silent and never break the load. */
  function cacheStore(){try{return (DATA===RAW&&window.localStorage)?window.localStorage:null;}catch(e){return null;}}
  function saveLastGood(h){var s=cacheStore();if(!s)return;
    try{s.setItem(B.HISTORY_CACHE_KEY,JSON.stringify({savedAt:new Date().toISOString(),history:h}));}catch(e){/* quota/private mode: silent */}}
  function loadLastGood(){var s=cacheStore();if(!s)return null;
    try{var raw=s.getItem(B.HISTORY_CACHE_KEY);if(!raw)return null;
      var rec=JSON.parse(raw);
      if(!rec||typeof rec!=='object'||!rec.history)return null;
      validateHistory(rec.history);
      return {history:rec.history,savedAt:(typeof rec.savedAt==='string'&&!isNaN(Date.parse(rec.savedAt)))?rec.savedAt:null};
    }catch(e){return null;}}
  function withMeta(h){
    var C=h&&h.closes,need=META_FROM&&C&&typeof C==='object'?Object.keys(C).filter(function(d){return d>=META_FROM;}):[];
    if(!need.length){validateHistory(h);return h;}
    function get(u,hd){return fetch(u,{cache:'no-store',headers:hd}).then(function(r){if(!r.ok)throw new Error('meta-closes '+r.status);return r.json();})
      .then(function(j){var m=j&&j.closes;if(!m||need.some(function(d){return !(m[d]>0);}))throw new Error('meta-closes incomplete');return j;});}
    var urls=[[DATA+'meta-closes.json?t='+Date.now()]];
    if(DATA===RAW)urls.push([MIRROR.replace('history.json','meta-closes.json'),{'Accept':'application/vnd.github.raw+json'}]);
    urls.push(['assets/data/meta-closes.json']);
    var p=Promise.reject();urls.forEach(function(u){p=p.catch(function(){return get(u[0],u[1]);});});
    return p.catch(function(){return {closes:{}};}).then(function(j){var m=j.closes||{};
      need.forEach(function(d){if(C[d]&&typeof C[d]==='object'&&m[d]!=null)C[d].META=m[d];});
      B.metaWarnings=Object.keys(j.vendorDivs||{}).filter(function(x){return x>META_FROM&&!(L.metaDivs||[]).some(function(e){return Math.abs(Date.parse(e.ex)-Date.parse(x))<=3*864e5;});});
      if(B.metaWarnings.length&&window.console)console.warn('Unscheduled META ex-date',B.metaWarnings);
      validateHistory(h);return h;});}
  function adopt(h,source,cachedAt){B.H=h;build();
    B.stale=(source==='cache');B.historySource=source;B.cachedAt=cachedAt||null;B.asOf=B.last;
    B.asOfLabel=B.stale?('Live history unavailable — showing last saved closes as of '+B.last)
                       :('Closes as of '+B.last);
    if(B.stale){try{window.dispatchEvent(typeof CustomEvent!=='undefined'
      ?new CustomEvent('pshistorystale',{detail:{asOf:B.asOf,cachedAt:B.cachedAt,label:B.asOfLabel}})
      :new Event('pshistorystale'));}catch(e){}}
    return B;}
  function fetchHistoryOnce(){
    var c=(typeof AbortController!=='undefined')?new AbortController():null,timedOut=false;
    var t=c?setTimeout(function(){timedOut=true;c.abort();},B.HISTORY_TIMEOUT_MS):0;
    function done(){if(t)clearTimeout(t);}
    return fetch(DATA+'history.json?t='+Date.now(),{cache:'no-store',signal:c?c.signal:undefined})
      .then(function(r){if(!r.ok){var e=new Error('history '+r.status);e.status=r.status;e.retryable=(r.status>=500);throw e;}
        return r.json();})
      .then(function(h){done();return withMeta(h);})
      .catch(function(e){done();
        if(timedOut){var te=new Error('history timeout after '+B.HISTORY_TIMEOUT_MS+'ms');te.timeout=true;te.retryable=true;throw te;}
        /* Network failures reject as TypeError (and aborts as
           AbortError): retryable. HTTP 4xx, JSON parse errors and
           validation failures are not retried — the cache fallback
           (or rejection, as before) follows immediately. */
        if(e&&!e.status&&!e.badHistory&&(e.name==='TypeError'||e.name==='AbortError'))e.retryable=true;
        throw e;});}
  function fetchHistory(attempt){
    return fetchHistoryOnce().catch(function(e){
      if(e&&e.retryable&&attempt<B.HISTORY_ATTEMPTS){
        var delay=(attempt===1)?500:1500;
        return new Promise(function(res){setTimeout(res,delay);})
          .then(function(){return fetchHistory(attempt+1);});}
      throw e;});}
  function fetchHistoryMirror(){
    var c=(typeof AbortController!=='undefined')?new AbortController():null,timedOut=false;
    var t=c?setTimeout(function(){timedOut=true;c.abort();},B.HISTORY_TIMEOUT_MS):0;
    function done(){if(t)clearTimeout(t);}
    return fetch(MIRROR,{cache:'no-store',signal:c?c.signal:undefined,
        headers:{'Accept':'application/vnd.github.raw+json'}})
      .then(function(r){if(!r.ok){var e=new Error('history mirror '+r.status);e.status=r.status;throw e;}
        return r.json();})
      .then(function(h){done();return withMeta(h);})
      .catch(function(e){done();
        if(timedOut){var te=new Error('history mirror timeout after '+B.HISTORY_TIMEOUT_MS+'ms');te.timeout=true;throw te;}
        throw e;});}
  B.ready=fetchHistory(1)
    .then(function(h){var out=adopt(h,'live',null);saveLastGood(h);return out;})
    .catch(function(e){
      if(DATA!==RAW)throw e;
      return fetchHistoryMirror()
        .then(function(h){var out=adopt(h,'mirror',null);saveLastGood(h);return out;})
        .catch(function(){throw e;});})
    .catch(function(e){var rec=loadLastGood();
      if(rec){try{return adopt(rec.history,'cache',rec.savedAt);}catch(e2){throw e;}}
      throw e;});
  window.PSBook=B;
})();
