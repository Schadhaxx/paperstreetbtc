window.psC=window.psC||function(d,l){return document.documentElement.getAttribute('data-theme')==='light'?l:d;};
/* Live BTC chart panel (lazy). Loaded on first open by btcchart.js
   (loadPanel) or on page load on /clock/ (inline mode). Forked from
   btcchart.js et15, 7 Nov 2026 (rebuilt from current main c9340ef7, pin et17): keeps live-feel, 1W 4H candles, FLIP
   morph, CAD via the __BTCP bridge fmt, and inline mount. Shares the
   pill's live price / fmt / CAD state via window.__BTCP — never its
   own USD-only formatter. */
(function(){
var P=window.__BTCP;if(!P||P.panelReady)return;
var $=P.$,U=P.U,RAW=P.RAW,pill=P.pill,menu=P.menu,live=P.live,fmt=P.fmt,curVal=P.curVal,curSym=P.curSym,cadTag=P.cadTag,CUR=P.CUR,mp=P.mp;
var INLINEHOST=document.getElementById('bcInline');
var INLINE=!!INLINEHOST;
function axisBig(){return INLINE&&window.innerWidth>=900;}
function axisFont(){return axisBig()?'13px Inter, sans-serif':'11px Inter, sans-serif';}
function axisCol(){return axisBig()?psC('#cbd5e1','#334155'):psC('#9aa6bc','#475569');}
function axisDimCol(){return axisBig()?psC('#94a3b8','#475569'):psC('#64748b','#475569');}
/* ===== BTC chart price line (13 Dec 2026) =====
   A horizontal marker at the pointer's exact Y (mouse hover) or at a
   tapped price, with an opaque right-edge chip reading the exact price
   at that Y — never snapped to the nearest close. Shared by the popup
   and the /clock/ inline chart (same panel), in line and candle views.
   Compare mode (% axis, incl. auto-log 10Y/Max) hides it: a % axis has
   no BTC price to read. The tapped value is stored in USD (not as a Y),
   so a live tick / pinch rescale moves the line with the axis and the
   chip still reads through the bridge fmt() (CAD parity on /clock/);
   if the rescaled Y falls outside the plot the line hides (never
   clamps to the edge) until a later rescale brings it back.
   Geometry is the FINAL axis of the last draw — post nice-tick snap and
   headroom — stored on lineGeom (line views) and CAND_AXIS (candles,
   linear only, separate from the per-candle CANDGEOM). */
var PL_HOVER_Y=null; /* mouse pointer Y in canvas CSS px, null = no hover */
var PL_TAP_USD=null; /* tapped price in USD, null = none */
var PL_LAST=null; /* last drawn marker {visible,y,price,labelY,text,source} (test hook) */
var PL_TOL=8; /* second tap within this many px of the tapped line clears it */
var CAND_AXIS=null; /* candle axis geometry {lo,hi,log:false,T,ih,L,iw,sx:false,liveTag} */
function tlRightPad(W){return 12;}
function plGeomOk(g){return !!g&&isFinite(g.lo)&&isFinite(g.hi)&&g.hi>g.lo&&isFinite(g.T)&&g.ih>0;}
function plPriceAtY(g,y){
  if(!plGeomOk(g)||!isFinite(y)||y<g.T||y>g.T+g.ih)return null;
  var f=1-(y-g.T)/g.ih;
  if(g.log){
    if(!(g.lo>0)||!(g.hi>0))return null;
    var llo=Math.log10(g.lo),lhi=Math.log10(g.hi);
    if(!(lhi>llo))return null;
    return Math.pow(10,llo+f*(lhi-llo));
  }
  var v=g.lo+f*(g.hi-g.lo);
  return v<0?0:v; /* linear $0 floor: a price axis never reads below $0 */
}
function plYAtPrice(g,v){
  if(!plGeomOk(g)||!isFinite(v))return null;
  if(g.log){
    if(!(g.lo>0)||!(g.hi>0)||!(v>0))return null;
    var llo=Math.log10(g.lo),lhi=Math.log10(g.hi);
    if(!(lhi>llo))return null;
    return g.T+g.ih*(1-(Math.log10(v)-llo)/(lhi-llo));
  }
  return g.T+g.ih*(1-(v-g.lo)/(g.hi-g.lo));
}
function plClampLabelY(g,y){return Math.max(g.T+9,Math.min(g.T+g.ih-9,y));}
function clearPriceLine(){PL_HOVER_Y=null;PL_TAP_USD=null;PL_LAST=null;}
function plState(){return {hoverY:PL_HOVER_Y,tapUsd:PL_TAP_USD,last:PL_LAST};}
/* Tap placement shared by line + candle press-end handlers. Returns
   'placed' | 'cleared' | 'outside' | 'none'. A second tap within
   PL_TOL px of the existing line clears it; any other in-plot tap
   moves it to the exact down-Y price. */
function plTapAt(g,y){
  if(!plGeomOk(g)||g.sx)return 'none';
  if(!isFinite(y)||y<g.T||y>g.T+g.ih){clearPriceLine();return 'outside';}
  var price=plPriceAtY(g,y);
  if(price==null)return 'none';
  if(PL_TAP_USD!=null){
    var ey=plYAtPrice(g,PL_TAP_USD);
    if(ey!=null&&Math.abs(y-ey)<=PL_TOL){PL_TAP_USD=null;PL_HOVER_Y=null;PL_LAST=null;return 'cleared';}
  }
  PL_TAP_USD=price;PL_HOVER_Y=null;
  return 'placed';
}
/* Draw the marker over the finished chart. Callers draw it AFTER
   taAfterDraw (so it sits over TA overlays and the static right-edge
   tags — overlap is fine, the opaque chip covers them; the static
   tags are spread by ltlSpreadTags WITHOUT the marker, so they never
   jitter as the pointer moves) and BEFORE the tooltip (tooltip on
   top). Hover (exact pointer Y) wins over the tapped price while the
   mouse is in the plot; the tapped line returns on mouse-leave. */
function drawPriceLine(ctx,g){
  PL_LAST=null;
  if(!plGeomOk(g))return null;
  if(g.sx){PL_LAST={visible:false,source:null,price:null,y:null,reason:'compare'};return null;}
  var y=null,price=null,source=null;
  if(PL_HOVER_Y!=null&&PL_HOVER_Y>=g.T&&PL_HOVER_Y<=g.T+g.ih){
    y=PL_HOVER_Y;price=plPriceAtY(g,y);source='hover';
  }else if(PL_TAP_USD!=null){
    var ty=plYAtPrice(g,PL_TAP_USD);
    if(ty==null||ty<g.T||ty>g.T+g.ih){PL_LAST={visible:false,source:'tap',price:PL_TAP_USD,y:ty,reason:'out-of-plot'};return null;}
    y=ty;price=PL_TAP_USD;source='tap';
  }
  if(y==null||price==null||!isFinite(price))return null;
  var L=g.L,iw=g.iw,col=psC('#f97316','#c2410c');
  ctx.save();
  ctx.strokeStyle=col;ctx.lineWidth=1;ctx.setLineDash([6,4]);
  ctx.beginPath();ctx.moveTo(L,y);ctx.lineTo(L+iw,y);ctx.stroke();ctx.setLineDash([]);
  var text=fmt(price);
  ctx.font='bold 11px Inter, sans-serif';
  var tw=ctx.measureText(text).width+14,th=18;
  var tx=L+iw-2-tw,cy=plClampLabelY(g,y);
  /* Candles: keep the chip off the LIVE price tag when it can step
     aside inside the clamped label range; the line itself stays exact. */
  var lt=g.liveTag;
  if(lt&&tx<lt.x+lt.w&&tx+tw>lt.x&&cy-th/2<lt.y+lt.h&&cy+th/2>lt.y){
    var above=lt.y-th/2-2,below=lt.y+lt.h+th/2+2,cands=[];
    if(above>=g.T+9)cands.push(above);
    if(below<=g.T+g.ih-9)cands.push(below);
    if(cands.length)cy=cands.sort(function(a,b){return Math.abs(a-y)-Math.abs(b-y);})[0];
  }
  ctx.fillStyle=psC('#070b18','#f6f8fb'); /* opaque PaperStreet chip */
  ctx.strokeStyle=col;ctx.lineWidth=1;
  ctx.beginPath();ctx.rect(tx,cy-th/2,tw,th);ctx.fill();ctx.stroke();
  ctx.fillStyle=psC('#e8eef7','#0f172a');ctx.textAlign='left';ctx.textBaseline='middle';
  ctx.fillText(text,tx+7,cy+0.5);
  ctx.restore();
  PL_LAST={visible:true,source:source,price:price,y:y,labelY:cy,text:text,chip:{x:tx,y:cy-th/2,w:tw,h:th}};
  return PL_LAST;
}
/* Pure helpers + state for the unit test (tests/test_btc_price_line.js)
   and the browser harness. Not used by live code paths. */
window.__BTC_PRICE_LINE={priceAtY:plPriceAtY,yAtPrice:plYAtPrice,clampLabelY:plClampLabelY,
  format:function(v){return fmt(v);},tapAt:plTapAt,draw:drawPriceLine,clear:clearPriceLine,
  state:plState,tolerance:PL_TOL,
  geom:function(){return candViewActive()?CAND_AXIS:lineGeom;},
  setTapUsd:function(v){PL_TAP_USD=(typeof v==='number'&&isFinite(v))?v:null;},
  setHoverY:function(y){PL_HOVER_Y=(typeof y==='number'&&isFinite(y))?y:null;}};
/* data */
/* Skunkworks 200-week MA prototype (test branch only): the 200-week
   moving average from tools/ta_ma200.py (ta-ma200.json fixture,
   regenerated daily by .github/workflows/ta-lines-refresh.yml).
   Drawn on 5Y/10Y (line and candles since 16 Dec 2026), never with a
   comparison on. Default OFF (live fixes 1, 28 Nov
   2026: the TA plan keeps every overlay off by default); the 200W MA
   toggle shows it. */
var MA200=null,ma200P=null,MA200_ON=false,ma200FailAt=0;
var DATA=null,PROV=false,dataP=null,dataFailed=false,DATA_AT_ISO=null,DATA_END=null, /* DATA_END: the shipped btc-daily.json end — the last SHIPPED close (§15) */SPX=null,SPXK=[],SHOWSPX=false,GOLD=null,GOLDK=[],SHOWGLD=false,MSTR=null,MSTRK=[],SHOWMSTR=false,CBDAILY=null,HIST_CLOSES=null,CMP_P={},CMP_FAIL_AT={};
/* Skunkworks floor prototype (test branch only): long-term price floor
   from tools/ta_floor.py (ta-floor.json, a generated artifact kept current
   by .github/workflows/ta-lines-refresh.yml). Drawn on 5Y/10Y (line and
   candles since 16 Dec 2026), never with a comparison on. Default OFF (live
   fixes 1, 28 Nov 2026); the "Trend support (weekly closes)" toggle
   shows it. Break rule: only a
   COMPLETED weekly close (Monday-Sunday UTC) 2% or more below the floor
   breaks it; the in-progress week is drawn dashed and never breaks it. */
var FLOOR_LABEL='Trend support (weekly closes)';
var FLOOR_BREAK_RULE='Completed weekly close (Monday-Sunday UTC) 2% or more below the floor. An in-progress week does not count.';
var FLOOR_BROKEN_NOTE='Broken: a completed weekly close finished 2% or more below this line.';
var FLOOR=null,floorP=null,FLOOR_ON=false,floorFailAt=0;
/* Test branch 26 Oct 2026: 1D chart type Line | 1H | 4H, default Line. Only shown when 1D is selected. */
var CT='line';
/* Job 5: last 1D candle size picked (1h default), so a trip to a range
   and back to 1D restores the 1D candles instead of dropping to Line. */
var last1DCT='1h';
/* Intraday 1D (deployed 26 Oct 2026, Part 1): Coinbase 15-min candles, last 24h.
   Fallback chain: Coinbase 15-min -> CoinGecko 1-day market chart -> daily closes (in draw1D).
   S&P 500 / Gold toggles are off for 1D only; SHOWSPX/SHOWGLD are preserved for other ranges. */
var INTRA=null,INTRA_AT=0,intraP=null;
function etTime(ms){try{return new Date(ms).toLocaleString('en-US',{timeZone:'America/New_York',hour:'numeric',minute:'2-digit',hour12:true});}catch(e){return new Date(ms).toLocaleTimeString('en-US',{hour:'numeric',minute:'2-digit'});}}
function etDateTime(ms){try{return new Date(ms).toLocaleString('en-US',{timeZone:'America/New_York',month:'short',day:'numeric',hour:'numeric',minute:'2-digit',hour12:true});}catch(e){return new Date(ms).toLocaleString('en-US');}}
/* Screener fix, 2 Nov 2026: drawDaily used to call ET.btcCloseLabel() unguarded, so on any page
   without et.js (screener.html was the only one) a provisional BTC close threw here, after the
   header was set but before the chart was created — labels/header updated, chart never redrew.
   Use ET when present, otherwise compute the same 00:00 UTC close in ET directly. */
function provCloseLabel(){if(window.ET&&ET.btcCloseLabel)return ET.btcCloseLabel();try{return new Date(Date.UTC(new Date().getUTCFullYear(),new Date().getUTCMonth(),new Date().getUTCDate()+1)).toLocaleTimeString('en-US',{timeZone:'America/New_York',hour:'numeric'})+' ET';}catch(e){return '7 PM ET';}}
/* Batch B bug 12: 8s-timeout fetch, same pattern as the price path
   (btcchart.js tf). A stalled external fetch must fail fast so the
   fallbacks run — without a timeout the first paint waits on the network
   stack (~30-60s) and the chart stays blank. */
function tf8(u,o){var c=window.AbortController?new AbortController():null,t=c?setTimeout(function(){c.abort();},8000):0;o=o||{};if(c)o.signal=c.signal;return fetch(u,o).then(function(r){clearTimeout(t);return r;},function(e){clearTimeout(t);throw e;});}
function getIntraday(){
  if(intraP)return intraP;
  var now=Date.now();
  if(INTRA&&now-INTRA_AT<60000)return Promise.resolve(INTRA);
  var end=new Date(now).toISOString(),start=new Date(now-24*3600*1000).toISOString();
  var cb=tf8('https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=900&start='+start+'&end='+end,{cache:'no-store'}) /* Batch B bug 12: 8s abort */.then(function(r){if(!r.ok)throw new Error(r.status);return r.json();}).then(function(j){
    if(!Array.isArray(j))throw new Error('bad candles');
    var pts=j.map(function(c){return {t:c[0]*1000,o:c[3],h:c[2],l:c[1],v:c[4]};}).filter(function(p){return isFinite(p.v)&&p.v>0&&p.t>now-24*3600*1000;}).sort(function(a,b){return a.t-b.t;});
    if(pts.length<2)throw new Error('too few candles');
    return {pts:pts.slice(-96),src:'coinbase'};
  });
  var cg=cb.catch(function(){return tf8('https://api.coingecko.com/api/v3/coins/bitcoin/market_chart?vs_currency=usd&days=1',{cache:'no-store'}) /* Batch B bug 12: 8s abort */.then(function(r){if(!r.ok)throw new Error(r.status);return r.json();}).then(function(j){
    if(!j||!Array.isArray(j.prices))throw new Error('bad market chart');
    var pts=j.prices.map(function(pr){return {t:pr[0],v:pr[1]};}).filter(function(p){return isFinite(p.v)&&p.v>0;}).sort(function(a,b){return a.t-b.t;});
    if(pts.length<2)throw new Error('too few prices');
    return {pts:pts,src:'coingecko'};
  });});
  intraP=cg.then(function(d){INTRA=d;INTRA_AT=Date.now();intraP=null;return d;},function(e){intraP=null;INTRA=null;throw e;});
  return intraP;
}
/* Job 10 (22 Nov 2026): 1D Line comparison — the pure intraday-compare
   maths, kept in a delimited block so tests/test_cmp_intraday.js can
   extract and unit-test it in Node (same pattern as CmpMath in
   screener-chart.js / test_cmp.js). No DOM, no window: every function
   takes plain data plus `nowMs`. The panel calls these from draw1D /
   draw1DNative; the cmp-intraday job (tools/cmp_intraday.py) builds the
   file they consume. */
var CmpIntraMath = (function () {
  var OPEN_MIN = 570, CLOSE_MIN = 960, CLOSE_END_MIN = 975, CLOSE_END_EARLY_MIN = 795; /* 9:30 AM / 4:00 PM / 4:15 PM ET / 1:15 PM ET on an early-close day */
  /* NYSE holidays and early closes (1:00 PM ET) — the SAME lists as
     tools/stock_weekly.py HOLIDAYS and tools/desk_intraday.py
     EARLY_CLOSES (and assets/js/et.js HOL/EARLY), 2026-2028. They
     live here, inside this block, because the node tests extract this
     block standalone — it cannot read window.ET. Keep the four copies
     in sync when the lists are extended (the et.js expiry guard in
     tests/test_et.js is the reminder). */
  var HOLIDAYS = {'2026-01-01':1,'2026-01-19':1,'2026-02-16':1,'2026-04-03':1,'2026-05-25':1,'2026-06-19':1,'2026-07-03':1,'2026-09-07':1,'2026-11-26':1,'2026-12-25':1,
    '2027-01-01':1,'2027-01-18':1,'2027-02-15':1,'2027-03-26':1,'2027-05-31':1,'2027-06-18':1,'2027-07-05':1,'2027-09-06':1,'2027-11-25':1,'2027-12-24':1,
    '2028-01-17':1,'2028-02-21':1,'2028-04-14':1,'2028-05-29':1,'2028-06-19':1,'2028-07-04':1,'2028-09-04':1,'2028-11-23':1,'2028-12-25':1};
  var EARLY_CLOSES = {'2026-11-27':1,'2026-12-24':1,'2027-11-26':1,'2028-07-03':1,'2028-11-24':1};
  function etParts(ms){
    /* (ET date ISO, minutes after midnight ET). Intl is available in
       the browser and in Node; on any failure fall back to UTC (never
       throw — a wrong zone only mis-trims, it never breaks the draw). */
    try{
      var p = new Intl.DateTimeFormat('en-CA',{timeZone:'America/New_York',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false}).formatToParts(new Date(ms));
      var g = {};
      p.forEach(function(x){ g[x.type] = x.value; });
      var hh = +g.hour; if(hh === 24) hh = 0;
      return {date: g.year + '-' + g.month + '-' + g.day, mins: hh*60 + (+g.minute)};
    }catch(e){
      var d = new Date(ms);
      return {date: d.toISOString().slice(0,10), mins: d.getUTCHours()*60 + d.getUTCMinutes()};
    }
  }
  function etOffsetMs(dateISO){
    /* ET offset (ms) on an ET date: format noon UTC on that date in ET
       and compare. Noon UTC is never near the 2 AM DST transition, so
       the offset is unambiguous for the day. */
    try{
      var noon = Date.parse(dateISO + 'T12:00:00Z');
      var p = new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',hour:'numeric',minute:'numeric',hour12:false}).formatToParts(new Date(noon));
      var g = {};
      p.forEach(function(x){ g[x.type] = x.value; });
      var hh = +g.hour; if(hh === 24) hh = 0;
      return (hh*60 + (+g.minute) - 12*60)*60*1000;
    }catch(e){ return -5*3600*1000; }
  }
  function sessionOpenMs(dateISO){ return Date.parse(dateISO + 'T00:00:00Z') - etOffsetMs(dateISO) + OPEN_MIN*60*1000; }
  function sessionCloseEndMs(dateISO){ /* 4:15 PM ET, or 1:15 PM ET on an early-close day (the tick that picks up the 1:00 PM bar) */
    var endMin = EARLY_CLOSES[dateISO] ? CLOSE_END_EARLY_MIN : CLOSE_END_MIN;
    return Date.parse(dateISO + 'T00:00:00Z') - etOffsetMs(dateISO) + endMin*60*1000; }
  function isEarlyClose(dateISO){ return !!EARLY_CLOSES[dateISO]; }
  function sessionDateET(nowMs){ return etParts(nowMs).date; }
  function trimToSession(pts, session){
    /* BTC 15-min points inside the session window (9:30 AM-4 PM ET on
       the session date). Coinbase buckets are UTC-aligned and 9:30 AM
       ET is a 15-min boundary in both EST and EDT, so the window edges
       land on bucket opens. Points are {t, v} (v = bucket close). */
    if(!pts || !session) return [];
    var out = [];
    for(var i = 0; i < pts.length; i++){
      var p = pts[i];
      if(p == null || !isFinite(p.t) || !isFinite(p.v)) continue;
      var e = etParts(p.t);
      if(e.date === session && e.mins >= OPEN_MIN && e.mins <= CLOSE_MIN) out.push(p);
    }
    return out;
  }
  function alignToPts(pts, bars){
    /* Compare bars ([t_ms, o, h, l, c]) aligned to the trimmed BTC
       points: value-or-null per point, by exact bar-open timestamp.
       A missing slot is null (the renderer bridges or gaps it, same
       as the range views); a bar whose close is not finite is null. */
    var out = [];
    if(!pts) return out;
    var byT = {};
    (bars || []).forEach(function(b){
      if(b && isFinite(b[0]) && isFinite(b[4])) byT[b[0]] = b[4];
    });
    for(var i = 0; i < pts.length; i++){
      var v = byT[pts[i].t];
      out.push(v == null ? null : v);
    }
    return out;
  }
  function firstValue(values){
    if(!values) return null;
    for(var i = 0; i < values.length; i++){ if(values[i] != null && isFinite(values[i])) return values[i]; }
    return null;
  }
  function holdFlat(values){
    /* Trailing nulls hold the last finite value flat. A compare series
       ends at the session close, but BTC runs to 4 PM ET — on an
       early-close day the bars end at 1 PM, so without this the line
       stops at ~1 PM instead of running flat to the right edge.
       Interior nulls are untouched (the renderer bridges or gaps them,
       as before). Returns a new array; the input is not mutated. */
    var out = (values || []).slice(), last = null, lastIdx = -1;
    for(var i = 0; i < out.length; i++){ if(out[i] != null && isFinite(out[i])){ last = out[i]; lastIdx = i; } }
    if(last == null || lastIdx === out.length - 1) return out;
    for(var j = lastIdx + 1; j < out.length; j++) out[j] = last;
    return out;
  }
  function rebaseTo100(values, base){
    /* Every value as 100*v/base (the range views' convention: 100 at
       the first close in range). Nulls stay null; a missing base
       returns all nulls, never NaN. */
    var out = [];
    if(!values) return out;
    for(var i = 0; i < values.length; i++){
      var v = values[i];
      out.push(v == null || !isFinite(v) || !base || !isFinite(base) ? null : 100*v/base);
    }
    return out;
  }
  function isFresh(doc, nowMs){
    /* The stale rule (settled in the build; tools/cmp_intraday.py
       documents it too). Returns {ok, reason}. Session == today:
       fresh while the session is open only if asOf is under 30 min
       old; after the close (4:15 PM ET, or 1:15 PM ET on an
       early-close day) the session is complete and the file is final
       for the day. Session < today: the last session, usable before
       today's 9:30 AM open (or all day when today has no session — a
       weekend OR an NYSE holiday) and only while asOf is under 4 days
       old. Anything else (bad shape, future session, old file) is stale. */
    if(!doc || doc.v !== 1 || doc.kind !== 'cmp-intraday') return {ok:false, reason:'bad document'};
    if(typeof doc.session !== 'string' || !/^\d{4}-\d\d-\d\d$/.test(doc.session)) return {ok:false, reason:'bad session'};
    var asOf = Date.parse(doc.asOf);
    if(!isFinite(asOf)) return {ok:false, reason:'bad asOf'};
    if(!doc.symbols || typeof doc.symbols !== 'object') return {ok:false, reason:'no symbols'};
    var today = etParts(nowMs).date;
    if(doc.session === today){
      if(nowMs < sessionCloseEndMs(today)) return (nowMs - asOf < 30*60*1000) ? {ok:true, reason:'live session'} : {ok:false, reason:'stale: live session, asOf over 30 min old'};
      return {ok:true, reason:'completed session'};
    }
    if(doc.session < today){
      var wd = new Date(today + 'T12:00:00Z').getUTCDay();
      /* No session today: a weekend, or an NYSE holiday — the last
         session stays usable all day (before, a holiday after the
         9:30 AM open read as stale and 1D compare stayed off). */
      var noSessionToday = (wd === 0 || wd === 6 || !!HOLIDAYS[today]);
      if((noSessionToday || nowMs < sessionOpenMs(today)) && nowMs - asOf < 4*86400*1000) return {ok:true, reason:'last session'};
      return {ok:false, reason:'stale: not today and past the open'};
    }
    return {ok:false, reason:'stale: future session'};
  }
  return {etParts:etParts, sessionDateET:sessionDateET, sessionOpenMs:sessionOpenMs, sessionCloseEndMs:sessionCloseEndMs, isEarlyClose:isEarlyClose, trimToSession:trimToSession, alignToPts:alignToPts, firstValue:firstValue, holdFlat:holdFlat, rebaseTo100:rebaseTo100, isFresh:isFresh};
})();
/* BTC chart fixes (28 Nov 2026, Grok Bot review SHOULD 2): the live
   price is stamped on arrival (live.at, set in btcchart.js on every
   fresh tick); the header shows its age, and after two missed 60s polls
   (>120s) it reads STALE and dims instead of looking live. A missing
   stamp is never presented as fresh: isStale is true and no age is
   shown. Pure block — tests/test_btc_chart_fixes.js extracts and
   unit-tests it in Node, the same way CmpIntraMath is tested. */
var LiveFresh = (function () {
  var STALE_MS = 120000; /* two missed 60s polls */
  function ageMs(at, nowMs){ if(typeof at!=='number'||!isFinite(at))return null; var a=nowMs-at; return a<0?0:a; }
  function isStale(at, nowMs){ var a=ageMs(at,nowMs); return a==null?true:a>STALE_MS; }
  function ageText(at, nowMs){ var a=ageMs(at,nowMs); if(a==null)return ''; if(a<60000)return Math.max(1,Math.round(a/1000))+'s ago'; var m=Math.floor(a/60000); return m+' min ago'; }
  return {STALE_MS:STALE_MS, ageMs:ageMs, isStale:isStale, ageText:ageText};
})();
/* BTC chart fixes (28 Nov 2026, Grok Bot review SHOULD 5): a chart left
   open past the UTC day close (7 PM ET in winter) must pick up the
   completed day. DATA is refreshed once when the UTC date has rolled
   past the date DATA was loaded AND the last DATA date is still before
   today — the second clause also catches a provisional today close that
   needs its final value. Pure block — tests/test_btc_chart_fixes.js
   extracts and unit-tests it in Node. */
var DataRollover = (function () {
  function utcDateISO(ms){ return new Date(ms).toISOString().slice(0,10); }
  function needsRefresh(loadedDateISO, lastDateISO, nowMs){
    if(typeof loadedDateISO!=='string'||!/^\d{4}-\d\d-\d\d$/.test(loadedDateISO))return false;
    if(typeof lastDateISO!=='string'||!/^\d{4}-\d\d-\d\d$/.test(lastDateISO))return false;
    var today=utcDateISO(nowMs);
    return loadedDateISO<today&&lastDateISO<today;
  }
  return {utcDateISO:utcDateISO, needsRefresh:needsRefresh};
})();
/* Job 10: the cmp-intraday.json fetch. Same data-branch read as
   history.json (RAW base); cached 5 min (the file ticks every 15 min).
   A failed fetch is remembered for 5 min (CMPINTRA_FAIL_AT) so a stale
   or missing file is not re-fetched on every draw — the chart falls
   back to BTC-only until the next retry. */
var CMPINTRA=null,CMPINTRA_AT=0,CMPINTRA_FAIL_AT=0,cmpIntraP=null;
function cmpIntraUrl(){return RAW.replace(/history\.json$/,'cmp-intraday.json');}
function getCmpIntraday(){
  if(cmpIntraP)return cmpIntraP;
  var now=Date.now();
  if(CMPINTRA&&now-CMPINTRA_AT<5*60*1000)return Promise.resolve(CMPINTRA);
  if(CMPINTRA_FAIL_AT&&now-CMPINTRA_FAIL_AT<5*60*1000)return Promise.reject(new Error('cmp-intraday unavailable (recent failure)'));
  cmpIntraP=tf8(cmpIntraUrl()+'?t='+Date.now(),{cache:'no-store'}).then(function(r){if(!r.ok)throw new Error(r.status);return r.json();}).then(function(d){
    var f=CmpIntraMath.isFresh(d,Date.now());
    if(!f.ok)throw new Error('stale cmp-intraday: '+f.reason);
    CMPINTRA=d;CMPINTRA_AT=Date.now();CMPINTRA_FAIL_AT=0;cmpIntraP=null;return d;
  },function(e){cmpIntraP=null;CMPINTRA=null;CMPINTRA_FAIL_AT=Date.now();throw e;});
  return cmpIntraP;
}

/* BTC chart fixes (28 Nov 2026, Grok Bot review SHOULD 1): 1D 1H/4H
   candles are bucketed on real clock hours. Coinbase 15-min buckets are
   UTC-aligned (:00/:15/:30/:45), so a 1H bucket is the UTC hour and a 4H
   bucket is a UTC 00/04/08/12/16/20 block — the same alignment the 1W
   4H view already uses (agg4hFromHourly floors to the UTC 4h boundary).
   The old code grouped sequentially from the first point in the
   trailing-24h window, so a "1H candle" could span e.g. 10:37–11:37.
   A leading partial bucket is dropped (it is not a clock hour); the
   trailing partial bucket is kept as the live in-progress candle. */
function aggCandles(pts,per){
  var dur=per*900000, buckets={}, order=[], i, p, key, b;
  for(i=0;i<pts.length;i++){
    p=pts[i]; if(!p||!isFinite(p.t)||!isFinite(p.v))continue;
    key=Math.floor(p.t/dur)*dur;
    b=buckets[key];
    if(!b){b=buckets[key]={t:key,o:(p.o!=null?p.o:p.v),h:(p.h!=null?p.h:p.v),l:(p.l!=null?p.l:p.v),c:p.v,n:0};order.push(key);}
    if(p.h!=null&&p.h>b.h)b.h=p.h; if(p.l!=null&&p.l<b.l)b.l=p.l;
    if(p.h==null&&p.v>b.h)b.h=p.v; if(p.l==null&&p.v<b.l)b.l=p.v;
    b.c=p.v; b.n++;
  }
  order.sort(function(a,b){return a-b;});
  var out=order.map(function(k){var x=buckets[k];return {t:x.t,o:x.o,h:x.h,l:x.l,c:x.c};});
  if(out.length>1&&buckets[order[0]].n<per)out.shift();
  return out;
}
/* Minimalist interactive candle chart (27 Oct 2026): same dark, clean canvas, plus an interaction layer.
   - Tap / click a candle (or hover on desktop) to select it: it gets a white outline + soft glow, a thin vertical guide, and its O/H/L/C + change are shown in the info line under the chart.
   - Labels cleaned up: 4 price gridlines, times evenly spaced and inset so first/last do not clip, and the date is shown when the day changes overnight.
   - Razzle, kept minimal: a short fade-in when the candle view first draws, no bounce, no new colours. */
var CAND=null,CANDGEOM=[],CANDSEL=-1,CANDHOV=-1,CANDLBL='',CANDPER=4;
/* EXPERIMENTAL LIVE FEEL (branch pepper-live-feel-exp, Nov 2026, NOT live):
   range candle views gain a live last candle (daily/weekly/monthly buckets
   that contain today only: close = live CoinGecko price, high/low extended),
   a dashed live price line + tag, a tick flash on the popover price, a
   countdown to the bucket close, and an EXPERIMENTAL chip in the header.
   1D intraday and range line views already carried the live price; 1D
   candle views (1H/4H complete buckets) and the 1W 4H view are unchanged.
   See proposals/live-feel-experimental/REVIEW.md.
/* Candle ranges, Day 1 (test branch only, NOT live): 1W daily candles + 1M weekly/daily choice.
   RGCT is the chart type for 1W/1M only (default Line, so the existing line view is unchanged
   unless the visitor opts into candles). RGGRAN is the candle size for the range view.
   CANDRANGE marks that the shared candle canvas + pill are currently showing range candles,
   so the shared listeners and pill dismiss redraw the range view, not the 1D view. */
var CANDRANGE=false,CANDGRAN='daily',RGCAND=null,RGLBL='',RGLIVE=false;
/* Per-range default candle size: the EARLIEST (finest) size offered for
   the range — the first size button in the list. Daily beats Weekly,
   Weekly beats Monthly, Monthly beats Yearly (Sunil, 21 Nov 2026). 1M,
   3M/6M/YTD, 5Y and 10Y default to Daily; 1Y defaults to Weekly; 1W
   defaults to 4H (Sunil, 21 Nov 2026 — the intraday size; Daily is the
   fallback if 4H is unavailable). Job 9 (22 Nov 2026): 3M/6M/YTD gained
   Daily, so their default moved from Weekly to Daily (finest-first). */
function defaultGran(r){return (r==='1W')?'4h':(r==='1Y')?'weekly':'daily';}
/* Item 17: the FINEST candle size for a range — the size a range switch
   lands on when the viewer is in candles. This is the opposite of
   defaultGran (the coarsest), which is still the default for an explicit
   Line -> Candles tap. 1D finest is 1H (CT, not RGGRAN). Rebase fix
   (28 Nov 2026): Daily is the finest offered size for 3M/6M/YTD/5Y/10Y/
   Max since Job 9 (finest-first defaults) — the old 'weekly' there
   landed a candle viewer on weekly while the range default is Daily.
   1Y offers no Daily (monthly|weekly), so its finest stays Weekly. */
function finestGran(r){return (r==='1W'||r==='1M')?'4h':(r==='1Y'?'weekly':'daily');}
var RGCT='line',RGGRAN=defaultGran('1M'),RGSEEN={};
/* Candle ranges, Day 2: 3M/6M/YTD/1Y join 1W/1M. Granularity choices:
   1W daily|4h (default 4h); 1M weekly|daily (default daily); 3M/6M/YTD/1Y monthly|weekly
   (default weekly). Job 9 (22 Nov 2026): 3M/6M/YTD gain daily (default
   daily); 5Y joins with daily|weekly|monthly and 10Y with
   daily|monthly|yearly (both default daily). Job 11 (22 Nov 2026): Max
   joins with daily|weekly|monthly|yearly (default daily) — no longer
   Line-only; its candles come from the same batched extended fetch,
   back to the first daily close (2010-08-18). */
var CANDLE_RANGES=['1W','1M','3M','6M','YTD','1Y','5Y','10Y','Max'];
/* Fix 29 Oct 2026 (browser test, Day 1): the pill + canvas listeners are shared
   between the 1D candle view and the 1W/1M range candle view, and the old code
   let them resurrect a stale candle canvas after switching to a line view:
   switching to Line left the pill visible, and dismissing it called
   redrawCandles(), which repainted the old 4H candles over the line chart.
   Rule from now on: switching chart type ALWAYS clears pill + selection +
   guide; dismissing a pill NEVER changes the chart type and NEVER touches
   the canvas unless a candle view is currently active. */
function candViewActive(){return (rng==='1D'&&CT!=='line')||(isCandleRng(rng)&&RGCT==='candles');}
function hideCandPill(){var el=$('bcSel');if(el)el.style.display='none';}
function clearCandState(){CANDSEL=-1;CANDHOV=-1;hideCandPill();}
function dismissCandInfo(){clearCandState();if(candViewActive()&&((rng==='1D'&&CAND&&CAND.length)||(isCandleRng(rng)&&RGCAND&&RGCAND.length)))redrawCandles();}
function redrawCandles(){if(!candViewActive()){hideCandPill();return;}
  /* S2-7: a restored candle view is active before its candles have
     ever drawn (CANDRANGE/CAND still at their initial values), so
     route by the range and fall back to a full draw when the candle
     set for this view does not exist yet — never drawCandles1D(null). */
  if(isCandleRng(rng)){if(RGCAND&&RGCAND.length)drawCandlesRange();else draw();}
  else if(CAND&&CAND.length)drawCandles1D(CAND,CANDLBL,CANDPER);
  else draw();}
/* True pill bubble for a selected candle (v5, user: "more like a pill"):
   fully rounded ends (999px radius), centred text, compact, no arrow — the white outline + dashed guide
   on the selected candle already points at it, so the pill can float cleanly over the chart.
   The pill body does NOT intercept taps (pointer-events:none), so candles beneath it stay tappable —
   tapping a candle under the pill selects that candle instead of dismissing the pill. Dismiss is via
   the ✕ inside the pill (the only tappable part), tapping the same candle again, or tapping empty
   chart space / a non-interactive part of the popover. */
function candInfoEl(){
  var el=$('bcSel');if(el)return el;
  var box=$('bcC')&&$('bcC').parentNode;if(!box)return null;
  el=document.createElement('div');el.id='bcSel';
  el.style.cssText='display:none;position:absolute;z-index:5;width:280px;max-width:calc(100% - 24px);background:'+psC('linear-gradient(180deg,#0e1730,#0a1122)','#ffffff')+';border:1px solid '+psC('rgba(34,211,238,.30)','#e2e8f0')+';border-radius:999px;padding:16px 24px;color:'+psC('#e8eef7','#0f172a')+';font:13px/1.5 Inter, sans-serif;text-align:center;box-shadow:'+psC('0 20px 50px rgba(0,0,0,.6)','0 12px 32px rgba(15,23,42,.12)')+';pointer-events:none;';
  box.style.position='relative';box.appendChild(el);
  return el;
}
function showCandInfo(i,geomX,geomTop){
  var el=candInfoEl();if(!el)return;
  if(!CAND||i<0||i>=CAND.length){el.style.display='none';return;}
  var k=CAND[i],dur=CANDPER===4?3600000:14400000,chg=k.c-k.o,pct=k.o?(chg/k.o*100):0;
  var col=k.c>=k.o?psC('#22c55e','#15803d'):psC('#ef4444','#b91c1c');
  el.innerHTML='';
  /* pill content, centred, four short lines — no table rows, no arrow, no bottom line:
     line 1: when (small grey) · line 2: High / Low · line 3: Open / Close · line 4: Change in green/red.
     A ✕ sits inside the pill at the top-right (44px touch target); it is the pill's
     only tappable part — the pill body lets taps through to the chart beneath, so
     dismiss is via this ✕, tapping the same candle again, or tapping empty space.
     Round 2 (8 Nov 2026): Sunil could not SEE the ✕ — it was a small muted-grey
     glyph with no background, invisible against the pill. It is now a solid
     cyan circle with a bold dark ✕: unmistakable as a close button in both
     themes. The date line gets right padding so its text never runs under it. */
  var cl=document.createElement('button');cl.type='button';cl.textContent='✕';cl.setAttribute('aria-label','Close candle details');
  cl.style.cssText='pointer-events:auto;position:absolute;top:8px;right:8px;width:44px;height:44px;min-width:44px;min-height:44px;padding:0;border:none;border-radius:50%;background:#22d3ee;color:#0a1122;font-size:22px;font-weight:700;line-height:44px;cursor:pointer;text-align:center;box-shadow:0 2px 10px rgba(0,0,0,.4);';
  cl.addEventListener('click',function(ev){ev.stopPropagation();dismissCandInfo();});
  el.appendChild(cl);
  var tm=document.createElement('div');tm.style.cssText='color:'+psC('#9aa6bc','#475569')+';font-size:12px;padding-right:48px;';
  /* Fix 29 Oct 2026 (browser test, Day 2): range candles are UTC days /
     weeks / months, so their labels must be UTC too. ET formatting shifted
     every UTC-midnight timestamp back a day — and a month-boundary candle
     back a whole month — so the October monthly candle (t = Oct 1 00:00
     UTC) read "September 2026" in its pill and "Sep 30" on the axis, and
     looked like no October candle existed. The bucket was never dropped;
     it was mislabelled. 1D intraday pills below keep ET, which is right
     for intraday times. */
  if(CANDRANGE){if(CANDGRAN==='4h'){var d4=new Date(k.t).toLocaleDateString('en-US',{timeZone:'UTC',month:'short',day:'numeric'}),t4s=new Date(k.t).toLocaleTimeString('en-US',{timeZone:'UTC',hour:'numeric',minute:'2-digit'}),t4e=new Date(k.end).toLocaleTimeString('en-US',{timeZone:'UTC',hour:'numeric',minute:'2-digit'});tm.textContent='4-hour candle · '+d4+' '+t4s+' – '+t4e+' UTC';}else if(CANDGRAN==='monthly'){tm.textContent='Monthly candle · '+new Date(k.t).toLocaleDateString('en-US',{timeZone:'UTC',month:'long',year:'numeric'})+' UTC';}else{var sd=new Date(k.t).toLocaleDateString('en-US',{timeZone:'UTC',month:'short',day:'numeric'}),ed=new Date(k.end).toLocaleDateString('en-US',{timeZone:'UTC',month:'short',day:'numeric'});tm.textContent=(CANDGRAN==='weekly'?'Weekly':'Daily')+' candle · '+sd+(ed!==sd?' – '+ed:'')+' UTC';}}
  else tm.textContent=(CANDPER===4?'1-hour':'4-hour')+' · '+etDateTime(k.t)+' – '+etTime(k.t+dur)+' ET';
  el.appendChild(tm);
  var hl=document.createElement('div');hl.style.cssText='font-size:14px;font-weight:600;color:'+psC('#e8eef7','#0f172a')+';font-variant-numeric:tabular-nums;margin:2px 0;';hl.textContent='High '+fmt(k.h)+'  ·  Low '+fmt(k.l);el.appendChild(hl);
  var oc=document.createElement('div');oc.style.cssText='font-size:14px;font-weight:600;color:'+psC('#e8eef7','#0f172a')+';font-variant-numeric:tabular-nums;margin:2px 0;';oc.textContent='Open '+fmt(k.o)+'  ·  Close '+fmt(k.c);el.appendChild(oc);
  var ch=document.createElement('div');ch.style.cssText='font-size:14px;font-weight:600;color:'+col+';font-variant-numeric:tabular-nums;';ch.textContent=(chg>=0?'▲ +':'▼ -')+curSym()+Math.abs(curVal(chg)).toLocaleString('en-US',{maximumFractionDigits:0})+' ('+(pct>=0?'+':'')+pct.toFixed(2)+'%)';el.appendChild(ch);
  /* TA Stage 2: indicator values for this candle, when overlays are on. */
  try{var _ta3=window.__BCTA&&window.__BCTA.taTip;if(_ta3){var _tl3=_ta3(CANDRANGE?'candles-range':'candles-1d',i);if(_tl3&&_tl3.length){var _td=document.createElement('div');_td.style.cssText='font-size:13px;font-weight:600;color:'+psC('#9aa6bc','#475569')+';font-variant-numeric:tabular-nums;margin:2px 0;';_td.textContent=_tl3.map(function(o){return o.t;}).join('  ·  ');el.appendChild(_td);}}}catch(e){}
  /* position: floating pill over the chart, centred horizontally, never at the bottom, never off-screen */
  el.style.display='block';
  var box=$('bcC').parentNode,bw=box.clientWidth||640,bh=box.clientHeight||300;
  var ew=el.offsetWidth||280,eh=el.offsetHeight||110;
  var left=Math.max(12,(bw-ew)/2),top=12;
  if(geomX!=null&&bw>640){left=geomX-ew/2;if(left<8)left=8;if(left+ew>bw-8)left=bw-ew-8;top=geomTop!=null?Math.max(8,geomTop-eh-16):12;}
  el.style.left=left+'px';el.style.top=top+'px';
}
/* ===== Pinch-to-zoom (branch pepper-pinch-to-zoom, Nov 2026) =====
   Bounded zoom only, BOTH views locked (Sunil, Thu 19 Nov ~11:00):
   pinch zooms in place, centred, never crosses the period; no pan;
   drag is scrub only, always; double-tap / double-click resets to the
   full range; tapping a range/type pill resets to full. Desktop: the
   mouse wheel zooms centred on the cursor, click-drag scrubs,
   double-click resets. The zoom window is a fractional slice of the
   current dataset, [f0,f1] of (n-1). It survives redraws of the same
   dataset (live ticks included) and resets when the dataset changes
   (new range, size, or fetch) or on an explicit reset. */
var ZOOM={f0:0,f1:1,key:null};
var ZOOMGEOM=null; /* {x0,x1,z0,z1,n} of the last drawn view (gesture math) */
var ZOOM_MINPTS=5; /* smallest visible point count */
var pinchActive=false,pinchSuppressUntil=0;
function zoomKey(n,firstT,lastT){return n+':'+firstT+':'+lastT;}
function zoomReset(){ZOOM.f0=0;ZOOM.f1=1;ZOOM.key=null;}
function zoomIsFull(){return ZOOM.f0<=0&&ZOOM.f1>=1;}
function zoomWindow(n,key){
  if(n<2)return {a:0,b:0,v0:0,v1:0,vn:1};
  if(ZOOM.key!==key){ZOOM.key=key;ZOOM.f0=0;ZOOM.f1=1;}
  var a=ZOOM.f0*(n-1),b=ZOOM.f1*(n-1);
  var v0=Math.max(0,Math.floor(a)),v1=Math.min(n-1,Math.ceil(b));
  if(v1<v0)v1=v0;
  return {a:a,b:b,v0:v0,v1:v1,vn:v1-v0+1};
}
function zoomSetWindow(a,b,n){
  if(n<2){zoomReset();return;}
  var minSpan=Math.min(n-1,ZOOM_MINPTS-1);
  var span=b-a;
  if(span<minSpan){var c=(a+b)/2;a=c-minSpan/2;b=c+minSpan/2;}
  /* Float snap: zooming back out by the exact inverse factor lands a hair
     short of full (e.g. f0=1.4e-16), which left isFull() false and the zoom
     buttons stuck visible at "1x". A window within epsilon of full IS full. */
  if(b-a>=n-1-1e-9){ZOOM.f0=0;ZOOM.f1=1;return;}
  if(a<0){b-=a;a=0;}
  if(b>n-1){a-=(b-(n-1));b=n-1;}
  if(a<0)a=0;
  if(b-a<minSpan){
    /* BUG (found by the r2 pinch harness, 28 Nov 2026): the old else branch
       pinned a to (n-1)-minSpan without moving b, so a window that landed
       a float hair under the floor (span 4.0 stored as 3.9999999999999996
       after the centre clamp) was "repaired" into a SHORTER window —
       a 7-candle view zoomed to the 5-point floor came out as 4 candles
       ([2.0, 4.4] instead of [0.4, 4.4]). The repair must preserve the
       span: anchor a at the current right edge, b-minSpan. */
    if(a<=0){b=Math.min(n-1,minSpan);}else{a=Math.max(0,b-minSpan);}
  }
  ZOOM.f0=a/(n-1);ZOOM.f1=b/(n-1);
}
function zoomAroundCentre(n,centre,factor){
  if(n<2||!isFinite(factor)||factor<=0)return;
  var w=zoomWindow(n,ZOOM.key); /* current window (key already set by the last draw) */
  var span=(w.b-w.a)/factor;
  zoomSetWindow(centre-span/2,centre+span/2,n);
}
function zoomPinch(n,startWin,startMid,scale){
  if(n<2||!isFinite(scale)||scale<=0)return;
  var span=(startWin.b-startWin.a)/scale;
  zoomSetWindow(startMid-span/2,startMid+span/2,n);
}
function zoomFracIndex(x){
  if(!ZOOMGEOM||ZOOMGEOM.x1<=ZOOMGEOM.x0)return null;
  var t=(x-ZOOMGEOM.x0)/(ZOOMGEOM.x1-ZOOMGEOM.x0);
  var idx=ZOOMGEOM.z0+t*(ZOOMGEOM.z1-ZOOMGEOM.z0);
  return Math.max(0,Math.min(ZOOMGEOM.n-1,idx));
}
function zoomActiveView(){return !!dlg&&!dlg.hidden&&(candViewActive()||lineDrawn);}
function clearZoomSelection(){clearCandState();lineHover=-1;PL_HOVER_Y=null;}
function redrawZoom(){
  syncZoomButtons();
  if(candViewActive()){redrawCandles();return;}
  if(lineDrawn){redrawNativeLine();return;}
  draw();
}
function syncZoomButtons(){
  var zb=$('bcZoom');if(!zb)return;
  zb.style.display=(!zoomIsFull()&&zoomActiveView())?'flex':'none';
  var ro=$('bcZoomRo');
  if(ro&&ZOOMGEOM){
    var w=zoomWindow(ZOOMGEOM.n,ZOOM.key);
    var f=w.b>w.a?(ZOOMGEOM.n-1)/(w.b-w.a):1;
    ro.textContent=(Math.round(f*10)/10)+'× · '+w.vn+'/'+ZOOMGEOM.n;
  }
}
function bindZoomListeners(c){
  if(c._zoomBound)return;
  c._zoomBound=true;
  /* Mouse wheel: zoom centred on the cursor (desktop + trackpad pinch,
     which arrives as a wheel event with ctrlKey). The wheel over the
     chart is a zoom by design, never a page scroll here. */
  c.addEventListener('wheel',function(e){
    if(!zoomActiveView()||!ZOOMGEOM)return;
    e.preventDefault();
    var r=c.getBoundingClientRect();
    var centre=zoomFracIndex(e.clientX-r.left);
    if(centre==null)return;
    zoomAroundCentre(ZOOMGEOM.n,centre,e.deltaY<0?1.25:0.8);
    clearZoomSelection();redrawZoom();
  },{passive:false});
  /* Double-click (desktop) resets to the full range. */
  c.addEventListener('dblclick',function(){
    if(!zoomActiveView())return;
    zoomReset();clearZoomSelection();clearPriceLine();redrawZoom();
  });
  /* Two-finger pinch (touch): Touch Events with a non-passive touchmove
     that only preventDefaults while two fingers are down — one finger
     keeps scrolling the page (F3: never touch-action:none on this
     canvas). While a pinch is active the scrub/tooltip press handlers
     stand down (pinchActive), and the press-end handlers stay
     suppressed briefly after it ends (pinchSuppressUntil) so the
     pinch never selects a candle or shows a tooltip. */
  var touches={},pinchStart=null,lastTap=null;
  function tDist(){var ks=Object.keys(touches);if(ks.length<2)return 0;var a=touches[ks[0]],b=touches[ks[1]];return Math.hypot(a.x-b.x,a.y-b.y);}
  function tMidX(){var ks=Object.keys(touches);if(ks.length<2)return 0;var a=touches[ks[0]],b=touches[ks[1]];return (a.x+b.x)/2;}
  c.addEventListener('touchstart',function(e){
    if(!zoomActiveView()||!ZOOMGEOM)return;
    for(var i=0;i<e.changedTouches.length;i++){var t=e.changedTouches[i];touches[t.identifier]={x:t.clientX,y:t.clientY};}
    if(Object.keys(touches).length===2){
      var r=c.getBoundingClientRect();
      var mid=zoomFracIndex(tMidX()-r.left);
      if(mid==null){pinchStart=null;return;}
      var w=zoomWindow(ZOOMGEOM.n,ZOOM.key);
      pinchStart={d:tDist(),a:w.a,b:w.b,mid:mid,n:ZOOMGEOM.n};
      pinchActive=true;pinchSuppressUntil=Infinity;
    }
  },{passive:true});
  c.addEventListener('touchmove',function(e){
    if(!zoomActiveView())return;
    for(var i=0;i<e.changedTouches.length;i++){var t=e.changedTouches[i];if(touches[t.identifier]){touches[t.identifier].x=t.clientX;touches[t.identifier].y=t.clientY;}}
    if(Object.keys(touches).length===2&&pinchStart){
      e.preventDefault();
      var scale=tDist()/pinchStart.d;
      zoomPinch(pinchStart.n,pinchStart,pinchStart.mid,scale);
      clearZoomSelection();redrawZoom();
    }
  },{passive:false});
  function endTouch(e){
    var now=Date.now();
    /* Double-tap (touch) resets to the full range. Tracked here on the
       tap that ends a single-finger press: a second tap within 350ms
       and 30px of the previous one is a double-tap. This listener runs
       in the capture phase so it fires before the candle/line press-end
       handlers, and the reset suppresses them via pinchSuppressUntil so
       the second tap never selects a candle. */
    if(e.changedTouches&&e.changedTouches.length===1&&Object.keys(touches).length<=1){
      var t=e.changedTouches[0],tap={t:now,x:t.clientX,y:t.clientY};
      if(lastTap&&now-lastTap.t<350&&Math.hypot(tap.x-lastTap.x,tap.y-lastTap.y)<30){
        lastTap=null;
        if(zoomActiveView()&&!zoomIsFull()){
          pinchSuppressUntil=now+300;
          zoomReset();clearZoomSelection();clearPriceLine();redrawZoom();
        }
      }else lastTap=tap;
    }
    for(var i=0;i<e.changedTouches.length;i++){delete touches[e.changedTouches[i].identifier];}
    if(Object.keys(touches).length<2&&pinchActive){pinchActive=false;pinchStart=null;pinchSuppressUntil=now+300;}
  }
  c.addEventListener('touchend',endTouch,{passive:true,capture:true});
  c.addEventListener('touchcancel',endTouch,{passive:true,capture:true});
}
function drawCandles1D(candles,label,per){
  if(!candles.length)return false;
  CANDRANGE=false;
  var prevCAND=CAND; CAND=candles;CANDLBL=label;CANDPER=per||4;
  if(CANDSEL<0){var _b=$('bcSel');if(_b)_b.style.display='none';}
  var c=$('bcC'),ctx=c.getContext('2d'),W=c.parentNode.clientWidth||640,H=c.parentNode.clientHeight||300;
  var dpr=window.devicePixelRatio||1;c.width=W*dpr;c.height=H*dpr;c.style.width=W+'px';c.style.height=H+'px';ctx.setTransform(dpr,0,0,dpr,0,0);
  /* short fade-in for the razzle layer, only when the candle set changes (not on hover redraws, or it would flicker) */
  if(!prevCAND || prevCAND.length!==candles.length || prevCAND[0].t!==candles[0].t || prevCAND!==candles){ /* first draw of a new set fades in; hover redraws reuse the same array object, so they skip the fade */ if(prevCAND!==candles){c.style.transition='opacity .3s ease';c.style.opacity='0';requestAnimationFrame(function(){c.style.opacity='1';});} }
  ctx.clearRect(0,0,W,H);
  lastDrawKind='cand1d'; /* Item 14: record the kind so a switch back to line fades. */
  /* Pinch-to-zoom: only the visible window [v0,v1] is drawn; the y-range
     rescales to it. ZOOM.key is the data identity, so a new dataset
     resets the zoom to full. */
  var zw=zoomWindow(candles.length,zoomKey(candles.length,candles[0].t,candles[candles.length-1].t));
  var v0=zw.v0,v1=zw.v1,vn=zw.vn;
  var vis=candles.slice(v0,v1+1);
  var lo=Math.min.apply(null,vis.map(function(k){return k.l;})), hi=Math.max.apply(null,vis.map(function(k){return k.h;}));
  /* Long-term lines on candles (16 Dec 2026, Sunil 7 Dec): the same
     trend-support + 200W MA overlays as the 5Y/10Y line view, through
     the same hook (syncLtlChips/ltlNoteText). Values are per candle
     bucket: the floor at the bucket's first day, the MA of the
     Monday-start week the bucket starts in — the same weekly values
     the line view plots per day. The visible window's overlay values
     widen the axis like any plotted series (pinch-to-zoom rescales).
     No 52-week projection here: it would need empty candle slots
     past the last candle, so the Support/Trigger tags carry the
     levels instead. Below-MA week shading only on daily/weekly
     buckets, where a bucket is inside one week; a monthly/yearly
     bucket spans weeks the shading rule does not describe. */
  var ltlFl=(ltlShow()&&FLOOR_ON&&FLOOR)?FLOOR:null,ltlMa=(ltlShow()&&MA200_ON&&MA200)?MA200:null;
  var ltlFlEv=null,ltlFlBrk=false,ltlFlVals=null,ltlMaVals=null,ltlMaBelow=null;
  if(ltlFl){try{ltlFlEv=floorEvaluateBreak(ltlFl);}catch(e){ltlFlEv=null;}ltlFlBrk=!!(ltlFlEv&&ltlFlEv.broken);
    ltlFlVals=candles.map(function(k){return floorAt(ltlFl,new Date(k.t).toISOString().slice(0,10));});}
  if(ltlMa){var _ltlMap=maWeekMap(ltlMa);ltlMaBelow=maBelowCompleted(ltlMa);
    ltlMaVals=candles.map(function(k){var v=_ltlMap[maWeekKey(new Date(k.t).toISOString().slice(0,10))];return (typeof v==='number')?v:null;});}
  [ltlFlVals,ltlMaVals].forEach(function(arr){if(!arr)return;for(var _li=v0;_li<=v1;_li++){var _lv=arr[_li];if(_lv!=null&&isFinite(_lv)){if(_lv<lo)lo=_lv;if(_lv>hi)hi=_lv;}}});
  var pad=(hi-lo)*0.08||1;lo-=pad;hi+=pad;
  /* Job 12: widen the axis for an overlay that runs outside the candle
     range (1W daily: the 200s sat below the visible range and drew
     nothing), unbounded — the values come from the data. The 2% margin
     keeps the line off the plot edge — candles have no nice ticks for the
     headroom rule. The overlay extremes are taken over the visible
     window only, so the axis rescales with the zoom. */
  try{if(window.__BTTA&&window.__BTTA.ovExpandRange){var _ovC=window.__BTTA.ovExpandRange(window.__BCTA.state(),'candles-1d',vis.map(function(k){return k.c;}),lo,hi,vis.map(function(k){return k.h;}),vis.map(function(k){return k.l;}));if(_ovC&&isFinite(_ovC.lo)&&isFinite(_ovC.hi)&&_ovC.hi>_ovC.lo){var _spC=_ovC.hi-_ovC.lo;if(_ovC.lo<lo)lo=_ovC.lo-_spC*0.02;if(_ovC.hi>hi)hi=_ovC.hi+_spC*0.02;}}}catch(e){}
  /* Must-fix (27 Nov 2026): a price axis never goes below $0 — the 8%
     pad (and an overlay expansion) could push lo negative on long
     ranges (10Y monthly read $-17,147). */
  if(lo<0)lo=0;
  var R=tlRightPad(W),T=18,B=44,ih=H-T-B;
  /* Follow-ups (28 Nov 2026): nice y-ticks like the line views
     (nativeNiceTicks) instead of the 0/33/66/100% fractions, which
     printed odd steps ($84,033 / $73,469 / $63,216 / $52,963). Same
     headroom rule and no-below-$0 filter as draw1DNative; the axis
     extends to the outer ticks before Y is defined. */
  var ticks=nativeNiceTicks(lo,hi,ih);
  var _hr=nativeHeadroomTicks(ticks,lo,hi);if(_hr)ticks=_hr.ticks;
  ticks=ticks.filter(function(t){return t>=0;});if(!ticks.length)ticks=[0];
  if(ticks.length){lo=Math.min(lo,ticks[0]);hi=Math.max(hi,ticks[ticks.length-1]);}
  /* Item 2: one plot box for candles and line — the left margin is measured
     from the y-axis labels actually drawn (nice ticks), never less than 62px,
     so switching views cannot shift the plot. */
  var L=plotLeftMargin(ctx,ticks.map(function(v){var s=yTickDaily(v,false,false);return s==null?'':s;})),iw=W-L-R;
  /* TA Stage 1, candle inset (item 1): half a slot at each end, so the first
     and last candles sit fully inside the plot instead of on its edges.
     CANDGEOM carries these x positions, so later stages reuse the same inset.
     Pinch-to-zoom: X maps the ABSOLUTE candle index through the visible
     window (v0 at the left plot edge, v1 at the right), so out-of-window
     indices extrapolate off-plot and the overlay clip hides them. */
  var X=function(i){return L+iw*(i-v0+0.5)/vn;};
  var Y=function(v){return T+ih*(1-(v-lo)/(hi-lo));};
  /* Item 10: softer grid — the candle gridlines were darker than the line
     views' (.08/.10); now they match the line views (.05/.08) and read as
     guides, not a border. */
  ctx.strokeStyle=psC('rgba(255,255,255,.05)','rgba(15,23,42,.08)');ctx.fillStyle=axisCol();ctx.font=axisFont();ctx.textAlign='right';
  ticks.forEach(function(v){var y=Y(v);ctx.beginPath();ctx.moveTo(L,y);ctx.lineTo(W-R,y);ctx.stroke();var s=yTickDaily(v,false,false);if(s!=null)ctx.fillText(s,L-6,y+4);});
  /* 200W MA below-week shading (daily/weekly buckets only — see the
     ltl block above), under the candles, over the grid. A run of
     below buckets shades from the first bucket's centre to the next
     bucket's centre, like the line view's day runs. */
  if(ltlMa&&ltlMaBelow&&(CANDGRAN==='daily'||CANDGRAN==='weekly')){
    ctx.fillStyle=psC('rgba(239,68,68,.05)','rgba(185,28,28,.06)');
    var _run=-1;
    for(var _bi=v0;_bi<=v1+1;_bi++){
      var _below=_bi<=v1&&ltlMaBelow[maWeekKey(new Date(candles[_bi].t).toISOString().slice(0,10))];
      if(_below&&_run<0)_run=_bi;
      if(!_below&&_run>=0){var _x0=X(_run),_x1=_bi<=v1?X(_bi):X(v1);ctx.fillRect(_x0,T,Math.max(1,_x1-_x0),ih);_run=-1;}
    }
  }
  ctx.textAlign='center';CANDGEOM=[];
  var labIdx1D=rangeLabelIndices(vn,iw),lastRight1D=-1e9;
  for(var i=v0;i<=v1;i++){var k=candles[i];
    var x=X(i),col=k.c>=k.o?'#22c55e':'#ef4444',bw=Math.max(4,Math.min(22,iw/vn*0.55));
    var top=Y(Math.max(k.o,k.c)),bot=Y(Math.min(k.o,k.c));
    CANDGEOM[i]={x:x,bw:bw,top:top,bot:bot,wickTop:Y(k.h),wickBot:Y(k.l)};
    /* Items 5 + 4 + 12 + 6: 1px soft wick, rounded 1px body corners with a
       faint top-light, and a visible tick when the body is flat (doji). */
    drawCandleWick(ctx,x,Y(k.h),Y(k.l),col);
    fillCandleBody(ctx,x,top,bot,bw,col,k.c>=k.o);
    /* X-axis, iPhone-first, two clean rows so date and time never overlap:
       - bottom row (H-8): time only, evenly spaced via rangeLabelIndices —
         the same rule as the range view (item 3), first and last included,
         with a measured-width guard instead of the old step + 62px rule.
         Labels are still skipped within 32px of the plot corners.
       - upper row (H-24): date only ("Oct 27"), only at the first candle
         and when the day changes, clamped inside the chart. */
    if(labIdx1D.indexOf(i-v0)>=0&&x>L+32&&x<W-R-32){
      var tx=etTime(k.t),nr1D=evenLabelGuard(ctx,lastRight1D,x,tx);
      if(nr1D>=0){ctx.fillText(tx,x,H-8);lastRight1D=nr1D;}
    }
    var prev=candles[i-1],dayChange=!prev||new Date(prev.t).toLocaleDateString('en-US',{timeZone:'America/New_York'})!==new Date(k.t).toLocaleDateString('en-US',{timeZone:'America/New_York'});
    if(dayChange){
      var dx=Math.max(L+30,Math.min(W-R-30,x));
      ctx.fillStyle=axisDimCol();ctx.fillText(new Date(k.t).toLocaleDateString('en-US',{timeZone:'America/New_York',month:'short',day:'numeric'}),dx,H-24);
      ctx.fillStyle=axisCol();
    }
  }
  /* selected / hovered candle: white outline + glow + vertical guide, drawn last so it sits on top */
  [CANDHOV,CANDSEL].forEach(function(idx,layer){
    if(idx<0||idx>=candles.length)return;var g=CANDGEOM[idx];if(!g)return;var k=candles[idx],col=k.c>=k.o?'#22c55e':'#ef4444';
    if(layer===0){ctx.strokeStyle=psC('rgba(255,255,255,.25)','rgba(15,23,42,.35)');ctx.setLineDash([4,4]);ctx.beginPath();ctx.moveTo(g.x,T);ctx.lineTo(g.x,H-B);ctx.stroke();ctx.setLineDash([]);}
    else{ctx.save();ctx.shadowColor=col;ctx.shadowBlur=12;ctx.strokeStyle=psC('#ffffff','#0f172a');ctx.lineWidth=1.5;ctx.strokeRect(g.x-g.bw/2-2,g.top-2,g.bw+4,Math.max(4,g.bot-g.top)+4);ctx.restore();}
  });
  /* Item 11: title more presence — 12px and brighter, so it reads as a
     chart label rather than fading into the axis colour. */
  ctx.font='12px Inter, sans-serif';ctx.fillStyle=psC('#cbd5e1','#334155');ctx.textAlign='left';ctx.fillText(label, L, 12);
  /* TA Stage 2: publish the geometry and draw the overlays — here, not at
     the call site, so hover redraws (redrawCandles) repaint the overlays
     too. Pinch-to-zoom: xs spans the FULL candle list through the zoomed
     X function (off-window indices extrapolate outside the plot; the
     overlay clip hides them), while closes/times stay full so the
     indicators are computed on the whole series. */
  TAGEOM={kind:'candles-1d',xs:candles.map(function(k,i){return X(i);}),yFor:Y,log:false,closes:candles.map(function(k){return k.c;}),highs:candles.map(function(k){return k.h;}),lows:candles.map(function(k){return k.l;}),times:candles.map(function(k){return k.t;}),n:candles.length,W:W,H:H,pad:{l:L,r:R,t:T,b:B},plotW:iw,plotH:ih};
  CAND_AXIS={lo:lo,hi:hi,log:false,T:T,ih:ih,L:L,iw:iw,sx:false,liveTag:null}; /* final post-tick axis for the price line */
  taAfterDraw('candles-1d');
  drawPriceLine(ctx,CAND_AXIS); /* after TA overlays; the OHLC pill (DOM) stays on top */
  ZOOMGEOM={x0:X(v0),x1:X(v1),z0:zw.a,z1:zw.b,n:candles.length};
  /* interaction listeners, attached once (shared with the range candle view) */
  bindCandListeners(c);
  FALLBACK_NOTE='';FALLBACK_RNG='';
  return true;
}
/* Price line: a page scroll (or a touch-drag starting outside the
   canvas) clears the marker, same dismissal family as the sticky
   tooltip. Bound once per canvas from both listener binders. */
function bindPriceLineScrollClear(c){
  if(c._plScrollBound)return;
  c._plScrollBound=true;
  var clear=function(e){
    /* The range-pill row scrolls itself back to the active pill on
       drawDaily (live ticks included) — that is not a page scroll and
       must not clear a tapped line. */
    if(e&&e.target&&e.target.id==='bcRgs')return;
    if(PL_TAP_USD==null&&PL_HOVER_Y==null)return;
    clearPriceLine();
    if(candViewActive())redrawCandles();
    else if(lineDrawn)redrawNativeLine();
  };
  window.addEventListener('scroll',clear,{passive:true,capture:true});
  document.addEventListener('touchmove',function(e){if(!c.contains(e.target))clear();},{passive:true});
}
function bindCandListeners(c){
  if(c._candBound)return;
  c._candBound=true;
  bindPriceLineScrollClear(c);
  nativeThemeWatch();
  var pick=function(evt){var r=c.getBoundingClientRect(),x=(evt.clientX-r.left);var best=-1,bd=1e9;CANDGEOM.forEach(function(g,i){var d=Math.abs(g.x-x);if(d<bd){bd=d;best=i;}});return best;};
  /* Guard: in a line view this canvas holds the native line chart, not candles.
     Without the guard, hover/click here used stale CANDGEOM and repainted
     old candles over the line chart. */
  /* Pointer scrub (mirrors the screener): drag across the chart and the pill follows
     candle by candle. pointerdown only ARMS the scrub — it does not select: a clean tap
     still goes through the press-end handler below, and selecting on pointerdown would make
     that trailing press toggle the just-selected candle straight back off.
     Tap-vs-scrub, round 3 (8 Nov 2026): rounds 1-2 put the dismiss in the
     CLICK handler, but a diagnostic (diag_touch_events.py) proved the click
     often NEVER FIRES for a real finger tap: a diagonal/vertical tap of
     ~12px+ makes the browser take the gesture over as a scroll
     (touch-action: pan-y) and fire pointercancel with no click, and a
     horizontal tap of ~20px+ gets pointerup but no click either. So the pill
     could never dismiss however the thresholds were tuned — the handler
     simply never ran. The tap logic now runs on PRESS END (pointerup AND
     pointercancel), using the pointerdown position (downCandle — where the
     finger LANDED, the best signal of intent) and the max movement during
     the press (maxMove). (Round 2's rule was that a press only counts as
     a drag/scroll when it moved more than SCRUB_PX (24px) or the scrub
     actually moved the selection; anything less is a tap and dismisses
     (same candle) or selects (another candle). Round 3 below changed
     that rule — see below.) The click handler is now only a fallback for clicks with no
     preceding pointer press, suppressed whenever a press-end already handled
     the press (pressDone). A real drag still ends with the pill on the final
     candle instead of dismissing it.
     Round 3 (8 Nov 2026): the press-end fix STILL failed on Sunil's real
     iPhone — re-tapping the selected candle did not dismiss, though the
     pill tap and the X did. A diagnostic (probe_round3_diag.py) proved
     two things on the live code. (1) Re-taps with 25-40px of finger
     movement dismiss only 3/6: endPress classified them as drags because
     maxMove exceeded SCRUB_PX (24px), and no click ever fired to rescue
     them. Real finger taps move that far; the probe had only tested up
     to 20px. (2) The tap logic ran only on pointerup/pointercancel/click,
     all of which iOS Safari can swallow for a real finger tap. So round 3
     changes the dismiss in three ways, none of them a threshold tune:
     (a) a press counts as a drag ONLY when the scrub actually moved the
     selection (scrubChanged) — how far the finger moved no longer
     matters, so a tap that moves 40px but stays on one candle still
     dismisses; (b) the tap logic now also runs on touchend AND
     touchcancel (the Touch Events API, iOS Safari's native one, which
     always fires), plus the pointer events, so at least one press-end
     path runs; (c) endPress is idempotent (pressDone guard at entry) so
     the tap is never applied twice when several press-end events fire
     for one press. The press is also armed on touchstart as well as
     pointerdown, so the down position is recorded even if pointerdown
     is ever dropped. */
  var scrubbing=false,scrubChanged=false,downX=0,downY=0,downCandle=-1,downTouch=false,pressDone=false,SCRUB_PX=24;
  /* Price line tap (13 Dec 2026): inside the plot but outside the
     tapped candle's wick dismisses the OHLC pill and places/moves the
     price line WITHOUT selecting a candle; on the wick it selects as
     before and places the line at the exact tap Y; outside the plot
     vertically (or in the axis margins) clears the line and dismisses.
     A second tap within PL_TOL of the line clears it — on the same
     candle that also dismisses the pill (the old same-candle toggle);
     a far second tap on the same candle moves the line and keeps the
     pill. */
  function candTap(clientX,clientY,idx,touch){
    var r=c.getBoundingClientRect(),x=clientX-r.left,y=clientY-r.top,g=CAND_AXIS;
    if(!g||y<g.T||y>g.T+g.ih||x<g.L-8||x>g.L+g.iw+12){clearPriceLine();dismissCandInfo();return;}
    var res=plTapAt(g,y);
    var geom=idx>=0?CANDGEOM[idx]:null;
    var onWick=!!geom&&y>=geom.wickTop-6&&y<=geom.wickBot+6;
    /* Dwight Desk review item 14 (17 Dec 2026): a mobile (touch) tap
       anywhere in the plot also selects the nearest candle and shows
       its info pill — a finger cannot reliably land on a wick, so the
       old off-wick rule moved the price line with no pill. Mouse
       clicks keep the off-wick dismiss (price-line-only) behaviour. */
    if(!onWick&&!touch){clearCandState();redrawCandles();return;}
    if(idx===CANDSEL&&res==='cleared'){dismissCandInfo();return;}
    CANDSEL=idx;redrawCandles();var gg=CANDGEOM[CANDSEL];showCandInfo(CANDSEL,gg?gg.x:null,gg?gg.top:null);
  }
  function endPress(){
    if(Date.now()<pinchSuppressUntil)return;
    if(pressDone)return;
    if(!candViewActive())return;
    pressDone=true;
    var isDrag=scrubChanged;
    scrubChanged=false;
    if(isDrag)return;
    candTap(downX,downY,downCandle,downTouch);
  }
  function armPress(x,y,touch){if(!candViewActive())return;scrubbing=true;scrubChanged=false;pressDone=false;downX=x;downY=y;downTouch=!!touch;downCandle=pick({clientX:x});}
  c.addEventListener('pointerdown',function(e){armPress(e.clientX,e.clientY,e.pointerType&&e.pointerType!=='mouse');});
  c.addEventListener('touchstart',function(e){if(!e.touches||!e.touches.length)return;var t=e.touches[0];armPress(t.clientX,t.clientY,true);},{passive:true});
  c.addEventListener('pointermove',function(e){if(!scrubbing||!candViewActive()||pinchActive)return;var d=Math.max(Math.abs(e.clientX-downX),Math.abs(e.clientY-downY));if(d<=SCRUB_PX)return;var i=pick(e);if(i<0||i===CANDSEL)return;CANDSEL=i;scrubChanged=true;redrawCandles();var g=CANDSEL>=0?CANDGEOM[CANDSEL]:null;showCandInfo(CANDSEL,g?g.x:null,g?g.top:null);});
  c.addEventListener('pointerup',function(){scrubbing=false;endPress();});
  c.addEventListener('pointercancel',function(){scrubbing=false;endPress();});
  c.addEventListener('touchend',function(){scrubbing=false;endPress();},{passive:true});
  c.addEventListener('touchcancel',function(){scrubbing=false;endPress();},{passive:true});
  /* Hover: the price line follows the exact pointer Y, so a vertical-
     only move (same candle) still redraws — PL_HOVER_Y is tracked
     separately from the candle index. Outside the plot the hover
     marker hides; a tapped line stays. */
  /* pointermove + pointerType mouse only: a synthetic mousemove after a
     touch tap (firesTouchEvents) must not resurrect the hover line and
     break second-tap clear on phones. */
  c.addEventListener('pointermove',function(e){
    if(e.pointerType!=='mouse')return;
    if(!candViewActive())return;
    var r=c.getBoundingClientRect(),x=e.clientX-r.left,y=e.clientY-r.top,g=CAND_AXIS;
    if(!g||x<g.L||x>g.L+g.iw||y<g.T||y>g.T+g.ih){
      if(CANDHOV!==-1||PL_HOVER_Y!=null){CANDHOV=-1;PL_HOVER_Y=null;redrawCandles();}
      return;
    }
    var i=pick(e);
    if(i!==CANDHOV||y!==PL_HOVER_Y){CANDHOV=i;PL_HOVER_Y=y;redrawCandles();}
  });
  c.addEventListener('pointerleave',function(e){if(e.pointerType!=='mouse')return;if(!candViewActive())return;if(CANDHOV===-1&&PL_HOVER_Y==null)return;CANDHOV=-1;PL_HOVER_Y=null;redrawCandles();});
  /* Click fallback only: a click with no preceding pointer press (e.g. a
     keyboard/synthetic click). Normal presses are already handled by the
     press-end handler above, and their click is suppressed via pressDone so
     the tap is never applied twice. Same candTap rules as press-end:
     in-plot outside the wick places the price line and dismisses the
     pill; outside the plot clears both. */
  c.addEventListener('click',function(e){if(!candViewActive())return;if(pressDone){pressDone=false;return;}candTap(e.clientX,e.clientY,pick(e),false);});
  bindZoomListeners(c);
}
/* Candle ranges, Day 1: aggregate Coinbase daily candles into range candles.
   Daily mode is identity (one candle per UTC day). Weekly mode buckets by the
   Monday-start calendar week in UTC — deliberately UTC, not ET: the daily
   candles themselves are UTC days, and bucketing them by ET weekdays would
   split weeks wrongly (a UTC Monday is still Sunday evening in ET, so it
   would land in the previous ET week). ET is display only (popver labels).
   A weekly candle's open is its first day's open, its close is its last
   day's close, its high is the max of its days' highs and its low is the min
   of its days' lows. Partial weeks at the window edges stay partial — they
   are never padded or invented. Monthly aggregation is the same shape with
   calendar-month buckets; yearly (Job 9, 22 Nov 2026) with calendar-year
   buckets. */
function aggDailyCandles(daily,mode){
  if(!Array.isArray(daily)||!daily.length)return [];
  if(mode!=='weekly'&&mode!=='monthly'&&mode!=='yearly')return daily.map(function(p){return {t:p.t,end:p.t,o:p.o,h:p.h,l:p.l,c:p.c};});
  if(mode==='yearly'){
    /* Job 9 (22 Nov 2026): calendar-year buckets (UTC), same shape as
       monthly — a yearly candle's open is its first day's open, its close
       is its last day's close, its high is the max of its days' highs and
       its low is the min of its days' lows. Partial years at the window
       edges stay partial — they are never padded or invented. */
    var outY=[],curY=null,curKeyY=null;
    daily.forEach(function(p){
      var d=new Date(p.t),key=d.getUTCFullYear();
      if(key!==curKeyY){if(curY)outY.push(curY);curKeyY=key;curY={t:p.t,end:p.t,o:p.o,h:p.h,l:p.l,c:p.c};}
      else{curY.h=Math.max(curY.h,p.h);curY.l=Math.min(curY.l,p.l);curY.c=p.c;curY.end=p.t;}
    });
    if(curY)outY.push(curY);
    return outY;
  }
  if(mode==='monthly'){
    var outM=[],curM=null,curKeyM=null;
    daily.forEach(function(p){
      var d=new Date(p.t),key=d.getUTCFullYear()*12+d.getUTCMonth();
      if(key!==curKeyM){if(curM)outM.push(curM);curKeyM=key;curM={t:p.t,end:p.t,o:p.o,h:p.h,l:p.l,c:p.c};}
      else{curM.h=Math.max(curM.h,p.h);curM.l=Math.min(curM.l,p.l);curM.c=p.c;curM.end=p.t;}
    });
    if(curM)outM.push(curM);
    return outM;
  }
  var out=[],cur=null,curKey=null;
  daily.forEach(function(p){
    var d=new Date(p.t),dow=d.getUTCDay();
    var mon=Date.UTC(d.getUTCFullYear(),d.getUTCMonth(),d.getUTCDate()-(dow===0?6:dow-1));
    var key=mon;
    if(key!==curKey){if(cur)out.push(cur);curKey=key;cur={t:p.t,end:p.t,o:p.o,h:p.h,l:p.l,c:p.c};}
    else{cur.h=Math.max(cur.h,p.h);cur.l=Math.min(cur.l,p.l);cur.c=p.c;cur.end=p.t;}
  });
  if(cur)out.push(cur);
  return out;
}
/* Range-candle x-axis label indices: evenly spaced, first and last always
   included, at most one label per ~64px of plot width so labels never
   collide. This replaces the old first-candle-plus-month-change rule, which
   on 1M Daily produced only "Sep 28" (Oct 1 was skipped by the 62px guard,
   and the last candle failed its own x test) — a blank axis. */
function rangeLabelIndices(n,iw){
  if(!n||n<=0)return [];
  var maxLabels=Math.max(2,Math.floor(iw/64));
  var count=Math.min(n,maxLabels);
  if(count<=1)return [0];
  var out=[];
  for(var k=0;k<count;k++){
    var idx=Math.round(k*(n-1)/(count-1));
    if(out.indexOf(idx)<0)out.push(idx);
  }
  return out;
}
/* Cleanup (Nov 2026, items 2–7, 10–12): shared candle-drawing helpers so
   the two candle renderers (1D + range) and the two native line renderers
   all use the same plot box, label rhythm and body style.
   - plotLeftMargin (item 2): one rule for the left margin everywhere — the
     widest y-axis label + 12px, never less than 62px. The daily line view
     used to size this dynamically while the candle views fixed it at 62px,
     so switching Daily Line <-> Daily Candles shifted the plot sideways.
   - evenLabelGuard (item 3): one measured-width rule for x labels — a label
     is drawn only if it clears the previous label's right edge by 8px.
     Returns the new right edge, or -1 when the label must be skipped.
   - fillCandleBody (items 4, 6, 12): rounded 1px corners, a visible
     horizontal tick for flat/doji candles, and a faint top-light gradient.
   - drawCandleWick (item 5): 1px hairline wick at 70% opacity. */
function plotLeftMargin(ctx,labels){
  ctx.font=axisFont();
  var maxLabW=0;
  labels.forEach(function(s){if(s!=null)maxLabW=Math.max(maxLabW,ctx.measureText(s).width);});
  return Math.max(62,Math.ceil(maxLabW)+12);
}
function evenLabelGuard(ctx,prevRight,x,text){
  var w=ctx.measureText(text).width;
  if(x-w/2<prevRight+8)return -1;
  return x+w/2;
}
function fillCandleBody(ctx,x,top,bot,bw,col,up){
  var h=bot-top;
  if(h<=0){
    /* Doji (item 6): open == close draws as a 2px sliver that can vanish
       against the grid — draw a short horizontal tick at the open/close
       price instead, the full body width, so flat candles stay readable. */
    ctx.strokeStyle=col;ctx.lineWidth=2;
    ctx.beginPath();ctx.moveTo(x-bw/2,top);ctx.lineTo(x+bw/2,top);ctx.stroke();
    return;
  }
  var hh=Math.max(2,h),rx=x-bw/2;
  ctx.beginPath();
  if(ctx.roundRect)ctx.roundRect(rx,top,bw,hh,1);else ctx.rect(rx,top,bw,hh);
  ctx.fillStyle=col;ctx.fill();
  /* Top-light (item 12): a faint white gradient, lighter at the top for
     up candles and at the bottom for down candles — depth without
     changing the flat look. Barely-there by design. */
  var g=ctx.createLinearGradient(0,top,0,top+hh);
  if(up){g.addColorStop(0,'rgba(255,255,255,.16)');g.addColorStop(1,'rgba(255,255,255,0)');}
  else{g.addColorStop(0,'rgba(255,255,255,0)');g.addColorStop(1,'rgba(255,255,255,.12)');}
  ctx.fillStyle=g;
  ctx.beginPath();
  if(ctx.roundRect)ctx.roundRect(rx,top,bw,hh,1);else ctx.rect(rx,top,bw,hh);
  ctx.fill();
}
function drawCandleWick(ctx,x,wickTop,wickBot,col){
  ctx.save();
  ctx.globalAlpha=0.7;ctx.strokeStyle=col;ctx.lineWidth=1;
  ctx.beginPath();ctx.moveTo(x,wickTop);ctx.lineTo(x,wickBot);ctx.stroke();
  ctx.restore();
}
/* Experimental live feel: time left until the current bucket closes
   (daily -> midnight UTC, weekly -> Monday 00:00 UTC, monthly -> 1st,
   yearly -> 1 Jan). */
function bucketCloseCountdown(gran){
  var now=new Date(), target;
  if(gran==='4h'){
    target=new Date(Math.floor(Date.now()/14400000)*14400000+14400000);
  }else
  if(gran==='weekly'){
    var d=(8-now.getUTCDay())%7;
    target=new Date(Date.UTC(now.getUTCFullYear(),now.getUTCMonth(),now.getUTCDate()+d,0,0,0));
    if(target<=now)target=new Date(target.getTime()+7*86400000);
  }else if(gran==='monthly'){
    target=new Date(Date.UTC(now.getUTCFullYear(),now.getUTCMonth()+1,1,0,0,0));
  }else if(gran==='yearly'){
    target=new Date(Date.UTC(now.getUTCFullYear()+1,0,1,0,0,0));
  }else{
    target=new Date(Date.UTC(now.getUTCFullYear(),now.getUTCMonth(),now.getUTCDate()+1,0,0,0));
  }
  var ms=Math.max(0,target-Date.now());
  var dd=Math.floor(ms/86400000),hh=Math.floor(ms/3600000)%24,mm=Math.floor(ms/60000)%60;
  return (dd?dd+'d ':'')+hh+'h '+mm+'m';
}
function drawCandlesRange(){
  var candles=RGCAND;if(!candles||!candles.length)return false;
  window.__BTC_FLOOR={shown:false}; /* long-term lines: set below when they draw on candles */
  window.__BTC_MA200={shown:false};
  CANDRANGE=true;CANDGRAN=RGGRAN;CAND=candles;CANDLBL=RGLBL;
  if(CANDSEL<0){var _b=$('bcSel');if(_b)_b.style.display='none';}
  var c=$('bcC'),ctx=c.getContext('2d'),W=c.parentNode.clientWidth||640,H=c.parentNode.clientHeight||300;
  var dpr=window.devicePixelRatio||1;c.width=W*dpr;c.height=H*dpr;c.style.width=W+'px';c.style.height=H+'px';ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.clearRect(0,0,W,H);
  lastDrawKind='range'; /* Item 14: record the kind so a switch back to line fades. */
  /* Pinch-to-zoom: only the visible window [v0,v1] is drawn; the y-range
     rescales to it. */
  var zw=zoomWindow(candles.length,zoomKey(candles.length,candles[0].t,candles[candles.length-1].t));
  var v0=zw.v0,v1=zw.v1,vn=zw.vn;
  var vis=candles.slice(v0,v1+1);
  var lo=Math.min.apply(null,vis.map(function(k){return k.l;})), hi=Math.max.apply(null,vis.map(function(k){return k.h;}));
  /* Long-term lines on candles (16 Dec 2026, Sunil 7 Dec): the same
     trend-support + 200W MA overlays as the 5Y/10Y line view, through
     the same hook (syncLtlChips/ltlNoteText). Values are per candle
     bucket: the floor at the bucket's first day, the MA of the
     Monday-start week the bucket starts in — the same weekly values
     the line view plots per day. The visible window's overlay values
     widen the axis like any plotted series (pinch-to-zoom rescales).
     No 52-week projection here: it would need empty candle slots
     past the last candle, so the Support/Trigger tags carry the
     levels instead. Below-MA week shading only on daily/weekly
     buckets, where a bucket is inside one week; a monthly/yearly
     bucket spans weeks the shading rule does not describe. */
  var ltlFl=(ltlShow()&&FLOOR_ON&&FLOOR)?FLOOR:null,ltlMa=(ltlShow()&&MA200_ON&&MA200)?MA200:null;
  var ltlFlEv=null,ltlFlBrk=false,ltlFlVals=null,ltlMaVals=null,ltlMaBelow=null;
  if(ltlFl){try{ltlFlEv=floorEvaluateBreak(ltlFl);}catch(e){ltlFlEv=null;}ltlFlBrk=!!(ltlFlEv&&ltlFlEv.broken);
    ltlFlVals=candles.map(function(k){return floorAt(ltlFl,new Date(k.t).toISOString().slice(0,10));});}
  if(ltlMa){var _ltlMap=maWeekMap(ltlMa);ltlMaBelow=maBelowCompleted(ltlMa);
    ltlMaVals=candles.map(function(k){var v=_ltlMap[maWeekKey(new Date(k.t).toISOString().slice(0,10))];return (typeof v==='number')?v:null;});}
  [ltlFlVals,ltlMaVals].forEach(function(arr){if(!arr)return;for(var _li=v0;_li<=v1;_li++){var _lv=arr[_li];if(_lv!=null&&isFinite(_lv)){if(_lv<lo)lo=_lv;if(_lv>hi)hi=_lv;}}});
  var pad=(hi-lo)*0.08||1;lo-=pad;hi+=pad;
  /* Job 12: widen the axis for an overlay that runs outside the candle
     range (1W daily: the 200s sat below the visible range and drew
     nothing), unbounded — the values come from the data. The 2% margin
     keeps the line off the plot edge — candles have no nice ticks for the
     headroom rule. The overlay extremes are taken over the visible
     window only, so the axis rescales with the zoom. */
  try{if(window.__BTTA&&window.__BTTA.ovExpandRange){var _ovR=window.__BTTA.ovExpandRange(window.__BCTA.state(),'candles-range',vis.map(function(k){return k.c;}),lo,hi,vis.map(function(k){return k.h;}),vis.map(function(k){return k.l;}));if(_ovR&&isFinite(_ovR.lo)&&isFinite(_ovR.hi)&&_ovR.hi>_ovR.lo){var _spR=_ovR.hi-_ovR.lo;if(_ovR.lo<lo)lo=_ovR.lo-_spR*0.02;if(_ovR.hi>hi)hi=_ovR.hi+_spR*0.02;}}}catch(e){}
  /* Must-fix (27 Nov 2026): a price axis never goes below $0 — the 8%
     pad (and an overlay expansion) could push lo negative on long
     ranges (10Y monthly read $-17,147). */
  if(lo<0)lo=0;
  var L=62,T=18,B=44;
  /* Follow-ups (28 Nov 2026): R is 12 like every other view — the
     LIVE tag no longer lives in the right margin (it was sized to the
     tag, ~84-110px on a phone, so the plot filled only ~2/3 of the
     width). The tag is now a pill inside the plot, right-aligned at
     the plot edge, like the trendline pills. This supersedes the TA
     Stage 1 CAD live-tag fix (item 8), which sized R to the tag. */  try{window.__BTC_CAND_LIVE=RGLIVE;}catch(_){} /* Item 15 test hook: the shortened footnote no longer says whether the last candle is live, so the live-feel tests read this instead of the footnote text. */
  /* Item 2: the left margin is re-measured from the nice-tick labels below
     (same rule as the daily line view), never less than 62px — see the
     re-measure after the ticks block. */
  var R=tlRightPad(W);
  var iw=W-L-R,ih=H-T-B;
  /* Follow-ups (28 Nov 2026): nice y-ticks like the line views — see
     drawCandles1D. */
  var ticks=nativeNiceTicks(lo,hi,ih);
  var _hr=nativeHeadroomTicks(ticks,lo,hi);if(_hr)ticks=_hr.ticks;
  ticks=ticks.filter(function(t){return t>=0;});if(!ticks.length)ticks=[0];
  if(ticks.length){lo=Math.min(lo,ticks[0]);hi=Math.max(hi,ticks[ticks.length-1]);}
  /* Item 2: re-measure the left margin from the tick labels actually drawn
     (same rule as the daily line view), never less than 62px. */
  L=plotLeftMargin(ctx,ticks.map(function(v){var s=yTickDaily(v,false,false);return s==null?'':s;}));iw=W-L-R;
  /* TA Stage 1, candle inset (item 1): half a slot at each end — see drawCandles1D.
     Pinch-to-zoom: X maps the ABSOLUTE candle index through the visible
     window (v0 at the left plot edge, v1 at the right). */
  var X=function(i){return L+iw*(i-v0+0.5)/vn;};
  var Y=function(v){return T+ih*(1-(v-lo)/(hi-lo));};
  /* Item 10: softer grid — the candle gridlines were darker than the line
     views' (.08/.10); now they match the line views (.05/.08) and read as
     guides, not a border. */
  ctx.strokeStyle=psC('rgba(255,255,255,.05)','rgba(15,23,42,.08)');ctx.fillStyle=axisCol();ctx.font=axisFont();ctx.textAlign='right';
  ticks.forEach(function(v){var y=Y(v);ctx.beginPath();ctx.moveTo(L,y);ctx.lineTo(W-R,y);ctx.stroke();var s=yTickDaily(v,false,false);if(s!=null)ctx.fillText(s,L-6,y+4);});
  /* 200W MA below-week shading (daily/weekly buckets only — see the
     ltl block above), under the candles, over the grid. A run of
     below buckets shades from the first bucket's centre to the next
     bucket's centre, like the line view's day runs. */
  if(ltlMa&&ltlMaBelow&&(CANDGRAN==='daily'||CANDGRAN==='weekly')){
    ctx.fillStyle=psC('rgba(239,68,68,.05)','rgba(185,28,28,.06)');
    var _run=-1;
    for(var _bi=v0;_bi<=v1+1;_bi++){
      var _below=_bi<=v1&&ltlMaBelow[maWeekKey(new Date(candles[_bi].t).toISOString().slice(0,10))];
      if(_below&&_run<0)_run=_bi;
      if(!_below&&_run>=0){var _x0=X(_run),_x1=_bi<=v1?X(_bi):X(v1);ctx.fillRect(_x0,T,Math.max(1,_x1-_x0),ih);_run=-1;}
    }
  }
  ctx.textAlign='center';CANDGEOM=[];
  var lastRight=null,lastMd=null,labIdx=rangeLabelIndices(vn,iw);
  for(var i=v0;i<=v1;i++){var k=candles[i];
    var x=X(i),col=k.c>=k.o?'#22c55e':'#ef4444',bw=Math.max(4,Math.min(22,iw/vn*0.55));
    var top=Y(Math.max(k.o,k.c)),bot=Y(Math.min(k.o,k.c));
    CANDGEOM[i]={x:x,bw:bw,top:top,bot:bot,wickTop:Y(k.h),wickBot:Y(k.l)};
    /* Items 5 + 4 + 12 + 6: 1px soft wick, rounded 1px body corners with a
       faint top-light, and a visible tick when the body is flat (doji). */
    drawCandleWick(ctx,x,Y(k.h),Y(k.l),col);
    fillCandleBody(ctx,x,top,bot,bw,col,k.c>=k.o);
    /* X-axis: date only (month + day), evenly spaced via rangeLabelIndices
       (first and last included, ~64px apart). The 62px guard stays as a
       safety net — it now rarely fires, instead of swallowing every label
       after the first, as the old first-plus-month-change rule did. The old
       separate last-candle label on a second row is gone: the last candle
       is in this row, so it is no longer skipped by its own x test.
       Must-fix (27 Nov 2026): multi-year ranges print the year
       ("Nov 20, 21") so labels never repeat, and a date that already
       drew is skipped — 1W 4H printed each date twice (two 4-hour
       buckets land on the same day).  Item 3: the old 56px fixed guard is now the shared measured-width guard, so a wide label can never crowd the previous one. */
    if(labIdx.indexOf(i-v0)>=0){
      var _long=(rng==='5Y'||rng==='10Y'||rng==='Max');
      var md=new Date(k.t).toLocaleDateString('en-US',_long?{timeZone:'UTC',month:'short',day:'numeric',year:'2-digit'}:{timeZone:'UTC',month:'short',day:'numeric'});
      var dx=Math.max(24,Math.min(W-24,x));
      if(md!==lastMd){var nr=evenLabelGuard(ctx,lastRight==null?-1e9:lastRight,dx,md);
      if(nr>=0){ctx.fillStyle=axisDimCol();ctx.fillText(md,dx,H-24);ctx.fillStyle=axisCol();lastRight=nr;lastMd=md;}}
    }
  }
  /* Long-term lines over the candles (under the live tag + price
     line): floor solid over completed weeks, dashed over the
     in-progress week, red when broken; 200W MA orange; right-edge
     tags spread like the line view (Support/Trigger, BTC, MA). */
  var _rtTags=[];
  if(ltlFl&&ltlFlVals){
    var flCol=ltlFlBrk?psC('#ef4444','#b91c1c'):psC('#22c55e','#15803d');
    var _dashFrom=-1;
    if(ltlFlEv&&ltlFlEv.inProgressWeek){for(var _di=v0;_di<=v1;_di++){if(new Date(candles[_di].t).toISOString().slice(0,10)>=ltlFlEv.inProgressWeek){_dashFrom=_di;break;}}}
    var _solidEnd=_dashFrom<0?v1:_dashFrom-1;
    ctx.strokeStyle=flCol;ctx.lineWidth=2;
    var _trace=function(from,to,dashed){ctx.setLineDash(dashed?[5,4]:[]);ctx.beginPath();var _st=false;for(var _i=from;_i<=to;_i++){var _v=ltlFlVals[_i];if(_v==null)continue;var _x=X(_i),_y=Y(_v);if(!_st){ctx.moveTo(_x,_y);_st=true;}else ctx.lineTo(_x,_y);}ctx.stroke();ctx.setLineDash([]);};
    if(_solidEnd>=v0)_trace(v0,_solidEnd,false);
    if(_dashFrom>=0&&_solidEnd<v1)_trace(Math.max(v0,_solidEnd),v1,true);
    var _flTags=[];
    if(!ltlFlBrk){
      var _fNow=(ltlFlEv&&typeof ltlFlEv.floorNow==='number')?ltlFlEv.floorNow:(typeof ltlFl.floorNow==='number'?ltlFl.floorNow:null);
      var _fTrig=(ltlFlEv&&typeof ltlFlEv.breakTrigger==='number')?ltlFlEv.breakTrigger:(typeof ltlFl.breakTrigger==='number'?ltlFl.breakTrigger:null);
      if(_fNow!=null&&isFinite(_fNow))_flTags.push({v:_fNow,col:flCol,pre:'Support ',kind:'support'});
      if(_fTrig!=null&&isFinite(_fTrig))_flTags.push({v:_fTrig,col:flCol,pre:'Trigger ',kind:'trigger',dash:true});
    }
    _flTags.forEach(function(t){_rtTags.push(t);});
    var _flDisp=floorDisplay(ltlFl);
    window.__BTC_FLOOR={shown:true,broken:ltlFlBrk,floorNow:ltlFl.floorNow,trigger:(typeof ltlFl.breakTrigger==='number'?ltlFl.breakTrigger:null),projEnd:null,projTag:false,tags:_flTags.map(function(t){return {kind:t.kind,v:t.v,text:t.pre+fmt(t.v)};}),label:_flDisp.label,asOf:_flDisp.asOf,breakRule:_flDisp.breakRule,brokenNote:_flDisp.brokenNote,inProgressWeek:ltlFlEv?ltlFlEv.inProgressWeek:null,inProgressDashed:_dashFrom>=0};
  }
  if(ltlMa&&ltlMaVals){
    ctx.strokeStyle=psC('#f97316','#c2410c');ctx.lineWidth=2;
    ctx.beginPath();var _mst=false;
    for(var _mi=v0;_mi<=v1;_mi++){var _mv=ltlMaVals[_mi];if(_mv==null){_mst=false;continue;}if(!_mst){ctx.moveTo(X(_mi),Y(_mv));_mst=true;}else ctx.lineTo(X(_mi),Y(_mv));}
    ctx.stroke();
    _rtTags.push({v:candles[v1].c,col:'#22d3ee',pre:'',kind:'btc'});
    if(ltlMaVals[v1]!=null)_rtTags.push({v:ltlMaVals[v1],col:psC('#f97316','#c2410c'),pre:'',kind:'ma'});
    window.__BTC_MA200={shown:true,maNow:ltlMa.maNow,priceVsMa:ltlMa.priceVsMaNowPct};
  }
  if(_rtTags.length){
    var _tys=ltlSpreadTags(_rtTags.map(function(t){return Y(t.v);}),_rtTags.length>2?21:27,T+9,T+ih-9);
    ctx.font='11px Inter, sans-serif';
    _rtTags.forEach(function(t,_qi){
      var _tt=t.pre+fmt(t.v);
      var _tw=ctx.measureText(_tt).width+14,_th=18;
      var _tx=L+iw-2-_tw,_ty=_tys[_qi]-_th/2;
      if(_ty<T)_ty=T;if(_ty+_th>T+ih)_ty=T+ih-_th;
      ctx.fillStyle=psC('rgba(15,23,42,.92)','#ffffff');
      ctx.strokeStyle=t.col;ctx.lineWidth=1;ctx.setLineDash(t.dash?[3,2]:[]);
      ctx.beginPath();ctx.rect(_tx,_ty,_tw,_th);ctx.fill();ctx.stroke();ctx.setLineDash([]);
      ctx.fillStyle=t.col;ctx.textAlign='left';ctx.textBaseline='middle';
      ctx.fillText(_tt,_tx+7,_ty+_th/2+0.5);
      t.y=_ty+_th/2;t.rect={x:_tx,y:_ty,w:_tw,h:_th}; /* item 5: TA pills stack clear of this tag */
    });
    ctx.textBaseline='alphabetic';
    window.__BTC_LTL_TAGS=_rtTags.map(function(t){return {kind:t.kind,text:t.pre+fmt(t.v),y:t.y};});
  }else if(ltlShow())window.__BTC_LTL_TAGS=[];
  var liveTagRect=null,liveWordRect=null;
  if(typeof RGLIVE!=='undefined'&&RGLIVE&&live.usd!=null&&candles.length&&CANDGEOM[candles.length-1]){
    var lg=CANDGEOM[candles.length-1], ly2=Y(live.usd);
    ctx.save();
    // Live-overlay colors are theme-aware via psC (the bright dark-theme
    // cyan/green wash out on a light chart background).
    ctx.strokeStyle=psC('#22d3ee','#0891b2');ctx.lineWidth=1.5;ctx.setLineDash([6,4]);
    ctx.beginPath();ctx.moveTo(L,ly2);ctx.lineTo(W-R,ly2);ctx.stroke();ctx.setLineDash([]);
    /* Item 9: the dashed live outline is clamped inside the plot — its
       right edge stops at W-R instead of running past it with the last
       candle's body (the candle inset itself is item 1, TA's job, and
       stays out of this branch). Item 13: the outline is drawn with a
       soft cyan glow so the "now" candle reads as live. */
    var orx=lg.x-lg.bw/2-4, orw=Math.min(lg.bw+8,(W-R)-orx);
    ctx.save();ctx.shadowColor=psC('#22d3ee','#0891b2');ctx.shadowBlur=14;
    ctx.strokeStyle=psC('#22d3ee','#0891b2');ctx.setLineDash([4,4]);
    ctx.strokeRect(lg.x-lg.bw/2-4,lg.wickTop-8,lg.bw+8,lg.wickBot-lg.wickTop+16);ctx.setLineDash([]);
    ctx.restore(); /* Item 13: balances the shadow save above (soft cyan glow on the outline). */
    /* Follow-ups (28 Nov 2026): the tag is a pill inside the plot, so
       it never overlaps the plot edge and R stays 12. The LIVE text is
       centred on the last candle, clamped inside the plot. The tag sits
       at liveY, so the existing 17px live-price de-collision keeps
       trendline pills clear of it.
       Must-fix (28 Nov 2026): the pill was right-aligned at the plot
       edge and covered the live candle (1M) / the last ~5 weekly candles
       (1Y). It now ends left of the live-candle box (right edge at
       lg.x - lg.bw/2 - 8) and shows just the price — the green LIVE word
       already sits above the candle. Left edge clamped inside the plot. */
    ctx.font='bold 11px Inter, sans-serif';ctx.textAlign='center';
    ctx.fillStyle=psC('#22c55e','#15803d');
    var lx=Math.max(L+16,Math.min(W-R-16,lg.x));
    ctx.fillText('LIVE',lx,lg.wickTop-14);
    liveWordRect={x:lx-16,y:lg.wickTop-25,w:32,h:12}; /* item 5: trendline/MA pills stack clear of the LIVE word too */
    var tag=fmt(live.usd), tw2=ctx.measureText(tag).width;
    ctx.textAlign='left';
    var pr=Math.max(L+tw2+8,lg.x-lg.bw/2-8);
    liveTagRect={x:pr-tw2-8,y:ly2-8,w:tw2+8,h:16,text:tag,bg:psC('#22d3ee','#0891b2'),fg:psC('#0b1226','#ffffff')}; /* price-line chip steps aside from this; text/colours let btcchart-ta.js repaint it over TA lines (Desk fix A, 17 Dec 2026) */
    ctx.fillStyle=psC('#22d3ee','#0891b2');ctx.fillRect(pr-tw2-8,ly2-8,tw2+8,16);
    ctx.fillStyle=psC('#0b1226','#ffffff');ctx.fillText(tag,pr-tw2-4,ly2+4);
    ctx.restore();
  }
  [CANDHOV,CANDSEL].forEach(function(idx,layer){
    if(idx<0||idx>=candles.length)return;var g=CANDGEOM[idx];if(!g)return;var k=candles[idx],col=k.c>=k.o?'#22c55e':'#ef4444';
    if(layer===0){ctx.strokeStyle=psC('rgba(255,255,255,.25)','rgba(15,23,42,.35)');ctx.setLineDash([4,4]);ctx.beginPath();ctx.moveTo(g.x,T);ctx.lineTo(g.x,H-B);ctx.stroke();ctx.setLineDash([]);}
    else{ctx.save();ctx.shadowColor=col;ctx.shadowBlur=12;ctx.strokeStyle=psC('#ffffff','#0f172a');ctx.lineWidth=1.5;ctx.strokeRect(g.x-g.bw/2-2,g.top-2,g.bw+4,Math.max(4,g.bot-g.top)+4);ctx.restore();}
  });
  /* Item 11: title more presence — 12px and brighter, so it reads as a
     chart label rather than fading into the axis colour. */
  ctx.font='12px Inter, sans-serif';ctx.fillStyle=psC('#cbd5e1','#334155');ctx.textAlign='left';ctx.fillText(RGLBL, L, 12);
  /* TA Stage 2: publish the geometry (inset x positions from CANDGEOM) and
     draw the overlays — here, not at the call site, so hover redraws
     (redrawCandles) repaint the overlays too. Pinch-to-zoom: xs spans the
     FULL candle list through the zoomed X function (off-window indices
     extrapolate outside the plot; the overlay clip hides them). */
  TAGEOM={kind:'candles-range',xs:candles.map(function(k,i){return X(i);}),yFor:Y,log:false,closes:candles.map(function(k){return k.c;}),highs:candles.map(function(k){return k.h;}),lows:candles.map(function(k){return k.l;}),times:candles.map(function(k){return k.t;}),n:candles.length,W:W,H:H,pad:{l:L,r:R,t:T,b:B},plotW:iw,plotH:ih,liveTag:liveTagRect,liveWord:liveWordRect,rtTags:_rtTags.map(function(t){return t.rect;}).filter(Boolean)};
  CAND_AXIS={lo:lo,hi:hi,log:false,T:T,ih:ih,L:L,iw:iw,sx:false,liveTag:liveTagRect}; /* final post-tick axis for the price line */
  try{window.__BTC_LIVE_TAG=liveTagRect;window.__BTC_LIVE_WORD=liveWordRect;}catch(_){} /* item 5 overlap-test hooks */
  taAfterDraw('candles-range');
  drawPriceLine(ctx,CAND_AXIS); /* after TA overlays; the OHLC pill (DOM) stays on top */
  ZOOMGEOM={x0:X(v0),x1:X(v1),z0:zw.a,z1:zw.b,n:candles.length};
  bindCandListeners(c);
  FALLBACK_NOTE='';FALLBACK_RNG='';
  return true;
}
/* Candle ranges, Day 2: extended daily candles for YTD and 1Y.
   Coinbase's no-window daily fetch returns only ~300 candles, but YTD late
   in the year needs up to 365 days and 1Y needs 366 — so those two ranges
   fetch in batched windows (<=250 days each, start/end params), deduped by
   timestamp and sorted oldest-first. If ANY window fails, the whole extended
   fetch fails and the view falls back to the line (never a partial window
   silently presented as the full range). A failed fetch is sticky for 5
   minutes (CBEXT_ERR_AT, same window as the cmp-intraday failure cache),
   not the session — a single failure no longer turns candles off for the
   visit, and re-picking Candles retries at once (see the bcCg handler). */
var CBEXT=null,CBEXT_P=null,CBEXT_P_DAYS=0,CBEXT_ERR=false,CBEXT_ERR_AT=0,CBEXT_DAYS=0;
function fetchDailyWindow(startMs,endMs){
  var s=new Date(startMs).toISOString(),e=new Date(endMs).toISOString();
  /* SHOULD 4: tf8 8s abort — a hung window used to hang the whole
     extended fetch with no timeout (raw fetch). */
  return tf8('https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=86400&start='+s+'&end='+e,{cache:'no-store'}).then(function(r){if(!r.ok)throw new Error(r.status);return r.json();}).then(function(j){
    if(!Array.isArray(j))throw new Error('bad candles');
    return j.map(function(c){return {t:c[0]*1000,o:c[3],h:c[2],l:c[1],c:c[4]};}).filter(function(p){return isFinite(p.c)&&p.c>0&&isFinite(p.o)&&isFinite(p.h)&&isFinite(p.l);});
  });
}
/* Pure merge for batched daily windows: dedupe by timestamp (later window
   wins on a shared boundary day), sort oldest-first. Extracted so the
   headless harness can check it without fetching anything. */
function mergeDailyCandles(chunks){
  var m={};chunks.forEach(function(arr){arr.forEach(function(p){m[p.t]=p;});});
  return Object.keys(m).sort(function(a,b){return a-b;}).map(function(k){return m[k];});
}
function loadExtendedDaily(days){
  if(CBEXT&&CBEXT_DAYS>=days)return Promise.resolve(CBEXT);
  /* Fix 29 Oct 2026 (browser test, Day 2): a smaller extended fetch already
     in flight must NOT satisfy a larger request — previously drawRange
     never re-called this once CBEXT existed at all, so a YTD-sized set was
     silently presented as 1Y. If a smaller fetch is pending, chain onto it
     and then fetch the larger window; the chained handler runs after the
     original settle handler has cleared CBEXT_P, so the second call starts
     a real fetch instead of returning the small promise. */
  if(CBEXT_P){
    if(CBEXT_P_DAYS>=days)return CBEXT_P;
    return CBEXT_P.then(function(){return loadExtendedDaily(days);});
  }
  var now=Date.now(),chunk=250*864e5,parts=[],s=now-days*864e5;
  while(s<now){var e=Math.min(now,s+chunk);parts.push(fetchDailyWindow(s,e));s=e;}
  CBEXT_P_DAYS=days;
  CBEXT_P=Promise.all(parts).then(function(chunks){
    CBEXT=mergeDailyCandles(chunks);
    CBEXT_DAYS=days;CBEXT_P=null;CBEXT_P_DAYS=0;return CBEXT;
  },function(e){CBEXT_P=null;CBEXT_P_DAYS=0;CBEXT_ERR=true;CBEXT_ERR_AT=Date.now();throw e;});
  return CBEXT_P;
}
/* Rollover fix (21 Nov 2026): the daily candle sets (CBDAILY, CBEXT) were
   fetched once per page load, so a page left open across the UTC midnight
   (day close, Monday 00:00 UTC week close, 1st-of-month close) kept showing
   the old last bucket: live feel stopped (it only extends the CURRENT
   calendar bucket) and no new bucket ever appeared until a reload. When the
   newest daily candle is older than today (UTC), fetch the days since then
   (one small request) and merge them in; the new bucket then comes from
   Coinbase's own candle and live feel follows it as usual. Nothing is
   invented. If Coinbase has not published today's candle yet, retry at most
   every 2 minutes until it has; once it has, no more requests until the
   next UTC midnight. A failed refetch keeps the current candles. */
var ROLL_AT=0,ROLL_P=false;
function rollStale(a){return !!(a&&a.length)&&Math.floor(a[a.length-1].t/864e5)<Math.floor(Date.now()/864e5);}
function rollRefetch(){
  if(ROLL_P||Date.now()-ROLL_AT<120000)return;
  var lasts=[CBDAILY,CBEXT].filter(function(a){return a&&a.length;}).map(function(a){return a[a.length-1].t;});
  if(!lasts.length)return;
  ROLL_AT=Date.now();ROLL_P=true;
  var e=Date.now(),s=Math.max(e-250*864e5,Math.min.apply(null,lasts));
  tf8('https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=86400&start='+new Date(s).toISOString()+'&end='+new Date(e).toISOString(),{cache:'no-store'}).then(function(r){if(!r.ok)throw new Error(r.status);return r.json();}).then(function(j){
    ROLL_P=false;
    if(!Array.isArray(j))return;
    var fresh=j.map(function(c){return {t:c[0]*1000,o:c[3],h:c[2],l:c[1],c:c[4]};}).filter(function(p){return isFinite(p.c)&&p.c>0&&isFinite(p.o)&&isFinite(p.h)&&isFinite(p.l);});
    if(!fresh.length)return;
    var cur=(isExtRange(rng))?CBEXT:CBDAILY,before=cur&&cur.length?cur[cur.length-1].t:0;
    if(CBDAILY)CBDAILY=mergeDailyCandles([CBDAILY,fresh]);
    if(CBEXT)CBEXT=mergeDailyCandles([CBEXT,fresh]);
    cur=(isExtRange(rng))?CBEXT:CBDAILY;
    if(dlg&&!dlg.hidden&&isCandleRng(rng)&&RGCT==='candles'&&RGGRAN!=='4h'&&cur&&cur.length&&cur[cur.length-1].t>before)draw();
  }).catch(function(){ROLL_P=false;});
}
/* 4-hour candles for 1W (4 Nov 2026): Coinbase does NOT offer a 4h
   granularity (it rejects 14400 as unsupported — verified 4 Nov),
   so this fetches 1h bars (8 days, 192 bars, under the 300-bar
   limit) and aggregates them into UTC-aligned 4h buckets, keeping
   only complete buckets, last 42 (= 7 days). Same candle array
   shape as the daily fetch: [time, low, high, open, close, volume].
   Cache is 5 minutes; a failed fetch is sticky for 5 minutes
   (CB4H_ERR_AT), not the session — a single failure no longer turns
   candles off for the visit, and re-picking Candles retries at once
   (see the bcCg handler). */
var CB4H=null,CB4H_AT=0,CB4H_DAYS=0,CB4H_ERR=false,CB4H_ERR_AT=0,CB4H_P=null,CB4H_P_DAYS=0;
function agg4hFromHourly(hourly,limit,nowMs){
  var buckets={},order=[],now=(typeof nowMs==='number')?nowMs:Date.now();
  hourly.forEach(function(b){
    var key=Math.floor(b.t/14400000)*14400000;
    if(!buckets[key]){buckets[key]=[];order.push(key);}
    buckets[key].push(b);
  });
  order.sort(function(a,b){return a-b;});
  var out=[];
  order.forEach(function(key,i){
    var seg=buckets[key].slice().sort(function(a,b){return a.t-b.t;});
    if(seg.length<4&&!(i===order.length-1&&key+14400000>now))return;
    out.push({t:key,end:key+14400000,o:seg[0].o,h:Math.max.apply(null,seg.map(function(x){return x.h;})),l:Math.min.apply(null,seg.map(function(x){return x.l;})),c:seg[seg.length-1].c});
  });
  return out.slice(-(limit||42));
}
function load4h(days){
  days=days||8;
  if(CB4H_P){
    if(CB4H_P_DAYS>=days)return CB4H_P;
    return CB4H_P.then(function(){return load4h(days);},function(){return load4h(days);});
  }
  var attempt=function(){
    var now=Date.now(),parts=[],s0=now-days*864e5;
    while(s0<now){var e=Math.min(now,s0+10*864e5);parts.push(tf8('https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=3600&start='+new Date(s0).toISOString()+'&end='+new Date(e).toISOString(),{cache:'no-store'}).then(function(r){if(!r.ok)throw new Error(r.status);return r.json();}));s0=e;}
    return Promise.all(parts).then(function(chunks){
      var all=[];
      chunks.forEach(function(j){if(!Array.isArray(j))throw new Error('bad candles');j.forEach(function(c){all.push({t:c[0]*1000,o:c[3],h:c[2],l:c[1],c:c[4]});});});
      var hourly=mergeDailyCandles([all.filter(function(p){return isFinite(p.c)&&p.c>0&&isFinite(p.o)&&isFinite(p.h)&&isFinite(p.l);})]);
      var bars=agg4hFromHourly(hourly,days*6+6);
      if(bars.length<2)throw new Error('too few candles');
      return bars;
    });
  };
  CB4H_P_DAYS=days;
  CB4H_P=attempt().catch(function(){
    return new Promise(function(res){setTimeout(res,1500);}).then(attempt);
  }).then(function(bars){
    CB4H=bars;CB4H_AT=Date.now();CB4H_DAYS=days;CB4H_P=null;CB4H_P_DAYS=0;return bars;
  },function(e){CB4H_P=null;CB4H_P_DAYS=0;CB4H_ERR=true;CB4H_ERR_AT=Date.now();throw e;});
  return CB4H_P;
}
function syncCg(){
  var cg=$('bcCg');if(!cg)return;
  var candlesOn=isCandleRng(rng)&&RGCT==='candles';
  [].forEach.call(cg.querySelectorAll('[data-cg]'),function(b){b.classList.toggle('on',b.dataset.cg===RGCT);b.setAttribute('aria-pressed',b.dataset.cg===RGCT);});
  var granAllowed=rng==='1M'?['weekly','daily','4h']:(rng==='3M'||rng==='6M'||rng==='YTD'||isYearRng(rng))?['monthly','weekly','daily']:(rng==='1Y')?['monthly','weekly']:(rng==='1W'?['daily','4h']:(rng==='5Y'?['yearly','monthly','weekly','daily']:(rng==='10Y'?['yearly','monthly','daily']:(rng==='Max'?['yearly','monthly','weekly','daily']:[]))));
  var gl=$('bcCgGranLab');if(gl)gl.style.display=candlesOn&&granAllowed.length?'':'none';
  [].forEach.call(cg.querySelectorAll('[data-cggran]'),function(b){var show=candlesOn&&granAllowed.indexOf(b.dataset.cggran)>=0;b.style.display=show?'':'none';b.classList.toggle('on',b.dataset.cggran===RGGRAN);b.setAttribute('aria-pressed',b.dataset.cggran===RGGRAN);});
}
/* Must-fix (27 Nov 2026): the reason for a candle→Line fallback, kept
   across redraws — drawDaily rewrites bcRr/bcNt on every draw, so a
   one-off append vanished on the next live tick and the reset looked
   silent. Set by fallback() (and the 1D intraday catch); cleared when
   the range changes or a candle draw succeeds. */
var FALLBACK_NOTE='',FALLBACK_RNG='';
/* Dwight Desk review item 10 (17 Dec 2026): the note is tagged with
   the range it belongs to and drawDaily only re-appends it on that
   range. A Max extended-candle 429 used to leave the note sitting
   in bcNt under the next range (the 1D loading branch never rewrote
   bcNt), and the unguarded async catches below could set/draw a
   fallback for a range the viewer had already left. */
/* Long-term lines (trend support + 200W MA): one shared hook for the
   5Y/10Y line view (drawDaily/drawDailyNative) and, since 16 Dec 2026
   (Sunil, 7 Dec), the 5Y/10Y candle view (drawRange/drawCandlesRange).
   syncLtlChips shows/hides both toggle chips, keeps their pressed
   state, wraps the chip row (bc-row2-ltl) and kicks the lazy fixture
   fetches; ltlNoteText is the note suffix naming the lines, their
   as-of date and the break rule. Candles are BTC-only, so there is no
   comparison case to hide them for on that path; the line path passes
   show=false while a comparison is on. */
function ltlShow(){return /^(5Y|10Y)$/.test(rng);}
function syncLtlChips(show){
  var flBtn=$('bcFloor');
  if(flBtn){
    flBtn.style.display=show?'':'none';
    flBtn.setAttribute('aria-pressed',FLOOR_ON?'true':'false');
    $('bcFloorT').textContent=FLOOR_ON?FLOOR_LABEL+' ✕':'+ '+FLOOR_LABEL;
    /* The toggle carries the label; the as-of date and the break rule
       live in the note under the chart (bcNt) once the fixture loads. */
    var _flDisp=FLOOR?floorDisplay(FLOOR):null;
    flBtn.title=_flDisp?FLOOR_LABEL+' — as of '+_flDisp.asOf+'. '+FLOOR_BREAK_RULE+' Lows are close-based — lowest daily close in the week.':FLOOR_LABEL+'. '+FLOOR_BREAK_RULE+' Lows are close-based — lowest daily close in the week.';
    var _fi=flBtn.querySelector('i');
    if(_fi){_fi.style.background=psC('#22c55e','#15803d');_fi.style.opacity=FLOOR_ON?'':'0.35';}
    flBtn.style.borderStyle=FLOOR_ON?'':'dashed';
  }
  var maBtn=$('bcMA200');
  if(maBtn){
    maBtn.style.display=show?'':'none';
    maBtn.setAttribute('aria-pressed',MA200_ON?'true':'false');
    $('bcMA200T').textContent=MA200_ON?'200W MA ✕':'+ 200W MA';
    var _mi=maBtn.querySelector('i');
    if(_mi){_mi.style.background=psC('#f97316','#c2410c');_mi.style.opacity=MA200_ON?'':'0.35';}
    maBtn.style.borderStyle=MA200_ON?'':'dashed';
  }
  /* Live fixes 1 (28 Nov 2026): on 5Y/10Y the trend-support and 200W MA
     chips sit right after BTC and the chip row wraps instead of
     scrolling (bc-row2-ltl), so on a phone they are in view without a
     swipe and at 1280 the 200W MA chip no longer butts against Line. */
  var _r2=$('bcRow2'),_lg=$('bcLg');
  if(_r2)_r2.classList.toggle('bc-row2-ltl',!!show);
  if(show&&_lg&&flBtn){var _bk=_lg.querySelector('.bc-k-btc'),_mb0=$('bcMA200');if(_bk&&_mb0&&_bk.nextElementSibling!==flBtn){_lg.insertBefore(_mb0,_bk.nextSibling);_lg.insertBefore(flBtn,_bk.nextSibling);}}
  if(show&&FLOOR_ON&&!FLOOR)getFloor().then(function(){if(ltlShow()&&FLOOR_ON&&FLOOR)draw();});
  if(show&&MA200_ON&&!MA200)getMA200().then(function(){if(ltlShow()&&MA200_ON&&MA200)draw();});
}
function ltlNoteText(show,shade,proj){
  /* Skunkworks floor: the note names the line, its as-of date (Sunday
     of the last completed week) and the break rule — never a bare
     "Floor" with no date or rule. Lows are close-based: lowest daily
     close in the week, never intraday. shade=false on monthly/yearly
     candles, where the below-MA week shading is not drawn; proj=false
     on candles, where the 52-week projection is not drawn (it would
     need empty candle slots past the last candle). */
  var s='';
  if(show&&FLOOR_ON&&FLOOR){var _d=floorDisplay(FLOOR);s+=' '+_d.label+', as of '+_d.asOf+'. '+_d.breakRule+' Lows are close-based — lowest daily close in the week.'+(_d.brokenNote?' '+_d.brokenNote:' Tags: Support = this week\'s trend-support level; Trigger = 2% under the last completed week\'s level.'+(proj===false?'':' The dashed green line past today is a projection.'));}
  if(show&&MA200_ON)s+=' In-progress week shown dashed; orange line is the 200-week MA.'+(shade===false?'':' Red shading = completed weeks that closed below the 200-week MA.');
  return s;
}
function syncLtlNoteClass(show){
  /* Live fixes 1 (28 Nov 2026): the note carries the as-of date, break
     rule and legend for the long-term lines, so it must stay visible
     wherever they draw — /clock/ hides .bc-nt otherwise (clock-v4.css
     shows .bc-nt-ltl). */
  var _ntc=$('bcNt');if(_ntc)_ntc.classList.toggle('bc-nt-ltl',!!(show&&((FLOOR_ON&&FLOOR)||(MA200_ON&&MA200))));
}
function drawRange(){
  head();
  syncLtlChips(ltlShow()); /* trend support + 200W MA: 5Y/10Y, line and candles (16 Dec 2026) */
  [].forEach.call($('bcRg').querySelectorAll('[data-r]'),function(b){b.classList.toggle('on',b.dataset.r===rng);b.setAttribute('aria-pressed',b.dataset.r===rng);});
  $('bcSc').style.display='none';
  /* Candles are BTC-only, same rule as the 1D view: the S&P 500 / Gold / MSTR
     buttons are greyed for the candle view and their line behaviour is untouched. */
  var sb=$('bcSpx');if(sb){sb.setAttribute('aria-pressed','false');sb.classList.add('off');$('bcSpxT').textContent='+ S&P 500';sb.setAttribute('aria-label','S&P 500 unavailable for candle view');}
  var gb=$('bcGld');if(gb){gb.setAttribute('aria-pressed','false');gb.classList.add('off');$('bcGldT').textContent='+ Gold';gb.setAttribute('aria-label','Gold unavailable for candle view');}
  var mb=$('bcMstr');if(mb){mb.setAttribute('aria-pressed','false');mb.classList.add('off');$('bcMstrT').textContent='+ MSTR';mb.setAttribute('aria-label','MSTR unavailable for candle view');}
  /* First-time candles for a range must use that range's default, even if
     RGGRAN was left over from another range or from the initial load.
     (History: the 29 Oct 2026 fix added this backstop when 1M's default
     was Weekly — a stale 'daily' initial value survived the Line->Candles
     switch and won. Since 21 Nov 2026 the default IS the finest size,
     so a first-visit Daily on 1M is correct, not stale.)
     This first-visit rule is the backstop: the first candle draw for a range
     in this session always uses that range's default, whatever RGGRAN
     was before. After that first draw RGSEEN[rng] is set, so a
     user-picked valid size is preserved across Line<->Candles switches;
     range-tab clicks reset to the default independently. */
  var allowed=rng==='1M'?['weekly','daily','4h']:(rng==='3M'||rng==='6M'||rng==='YTD'||isYearRng(rng))?['monthly','weekly','daily']:(rng==='1Y')?['monthly','weekly']:(rng==='1W'?['daily','4h']:(rng==='5Y'?['yearly','monthly','weekly','daily']:(rng==='10Y'?['yearly','monthly','daily']:(rng==='Max'?['yearly','monthly','weekly','daily']:[]))));
  if(!RGSEEN[rng]){RGGRAN=defaultGran(rng);RGSEEN[rng]=true;}
  if(allowed.length&&allowed.indexOf(RGGRAN)<0)RGGRAN=defaultGran(rng);
  syncCg();
  var fallback=function(msg){/* Job 5: the chart falls back to Line here,
    so the type state must say Line too — before, RGCT stayed 'candles'
    while the chart showed Line, and the menu/pill ticks lied about the
    current type. The user can re-pick Candles to retry the load.
    Must-fix (27 Nov 2026): the reason is stored (FALLBACK_NOTE) and
    re-appended by drawDaily on every draw, to the note AND to the header
    (bcRr), which is always in view — the old one-off append to bcNt
    vanished on the next live tick, and bcNt sits below the fold in the
    popover, so the reset looked silent. */
    FALLBACK_NOTE=msg;FALLBACK_RNG=rng;RGCT='line';drawDaily();syncCg();};
  if(RGGRAN==='4h'&&(rng==='1W'||rng==='1M')){
    var need4=rng==='1M'?32:8;
    var last4=CB4H&&CB4H.length?CB4H[CB4H.length-1]:null;
    if(!CB4H||CB4H_DAYS<need4||Date.now()-CB4H_AT>5*60*1000||(last4&&last4.end<=Date.now()&&Date.now()-CB4H_AT>90*1000)){
      /* SHOULD 4: the 5-minute failure stickiness has expired (or the
         viewer re-picked Candles, which clears the flags) — retry the
         fetch instead of falling back for the rest of the visit. */
      if(CB4H_ERR&&Date.now()-CB4H_ERR_AT<5*60*1000){RGGRAN='daily';clearCandState();fallback('Coinbase 4-hour candles unavailable — showing daily closes. Re-pick Candles to retry.');return;}
      CB4H_ERR=false;
      $('bcRr').textContent='Loading 4-hour candles…';$('bcNt').textContent='';
      load4h(need4).then(function(){if(dlg&&!dlg.hidden&&(rng==='1W'||rng==='1M')&&RGCT==='candles')draw();}).catch(function(){if(dlg&&!dlg.hidden&&(rng==='1W'||rng==='1M')&&RGCT==='candles'&&RGGRAN==='4h')draw();});
      return;
    }
    var cand4=CB4H.slice();
    if(rng==='1M'){var cut4=Date.now()-31*864e5;cand4=cand4.filter(function(k){return k.t>=cut4;});}
    else cand4=cand4.slice(-42);
    if(cand4.length<2){RGGRAN='daily';clearCandState();fallback('Not enough 4-hour candles — showing daily closes. Re-pick Candles to retry.');return;}
    var disp4=cand4.slice(),live4=false,lb4=disp4[disp4.length-1];
    if(live.usd!=null&&!LiveFresh.isStale(live.at,Date.now())&&lb4.t<=Date.now()&&Date.now()<lb4.end){
      disp4[disp4.length-1]={t:lb4.t,end:lb4.end,o:lb4.o,h:Math.max(lb4.h,live.usd),l:Math.min(lb4.l,live.usd),c:live.usd};
      live4=true;
    }
    RGLIVE=live4;
    RGCAND=disp4;RGLBL=rng+' · 4-hour candles';
    var a04=disp4[0].o,b04=disp4[disp4.length-1].c,pc04=(b04/a04-1)*100;
    $('bcRr').textContent=rng+': BTC '+((pc04>=0?'+':'')+pc04.toFixed(2)+'%')+' · '+disp4.length+' 4-hour candles, from '+new Date(disp4[0].t).toLocaleDateString('en-US',{timeZone:'UTC',month:'short',day:'numeric'})+' (open '+fmt(a04)+')'+cadTag();
    $('bcNt').textContent='Coinbase 4-hour candles (UTC). Green = close above open, Red = below. Tap a candle for its Open, High, Low, Close and Change. '+(live4?'Last candle is live — its close is the live price; this bucket closes in '+bucketCloseCountdown('4h')+'.':'Last candle is the latest complete 4-hour bucket.')+' S&P 500, Gold and MSTR toggles are off for candle view only.';
    clearLineChart();
    CANDSEL=-1;CANDHOV=-1;drawCandlesRange();return;
  }

  var win,cut;
  if(isExtRange(rng)){
    /* Day 2: these ranges need MORE than Coinbase's ~300-candle default
       window (YTD late in the year needs up to 365 days, 1Y needs 366), so
       they use the batched extended fetch, not CBDAILY. Job 9 (22 Nov
       2026): 5Y (1827 days, 8 windows) and 10Y (3653 days, 15 windows)
       join them — same batched pattern, just more windows. Job 11
       (22 Nov 2026): Max joins them too — days back to the first daily
       close (2010-08-18, ~24 windows), the whole history.
       Fix 29 Oct 2026 (browser test): coverage is checked against the
       RANGE, not just "is CBEXT set". Previously, visiting YTD first left
       CBEXT holding only the ~302-day YTD window, and switching to 1Y then
       skipped the load entirely (CBEXT was truthy) and filtered that YTD
       window by the 1Y cut — presenting the YTD set as 1Y, with no loading
       state and no Oct–Dec 2025 candles. A set that is too short for the
       requested range is now treated exactly like no set: it loads the
       larger window (with its own "Loading 1-year candles…" state), and if
       the larger fetch has failed it falls back to the line rather than
       silently presenting the short set as the full range. */
    /* Job 11 (22 Nov 2026): Max needs days back to the first daily
       close in DATA (2010-08-18), not a DAYS entry — and no cut, so
       the window is the whole extended set. */
    /* YTD / year pills are derived from the last SHIPPED close's year,
       not the wall clock and not the Coinbase UTC extension (§3, §15):
       before the first session of a new year lands, the wall-clock year
       is the new year but the data is still the old one. need is days
       from 1 Jan of the last-data year to NOW, so the extended fetch
       reaches Jan 1 even if the last close is a day or two stale; cut
       is 1 Jan of the last-data year. A year pill uses its own year,
       with the window cut off at that year's Dec 31. */
    var lastY=dataYear()?+dataYear():new Date().getUTCFullYear();
    var need,cutEnd=null;
    if(rng==='YTD'){need=Math.ceil((Date.now()-Date.UTC(lastY,0,1))/864e5);cutEnd=Date.UTC(lastY,11,31);} /* review fix (Dec 9): same data-year window as the line view */
    else if(isYearRng(rng)){need=Math.ceil((Date.now()-Date.UTC(+rng,0,1))/864e5);cutEnd=Date.UTC(+rng,11,31);}
    else if(rng==='Max'){var firstDay=(DATA&&DATA.length)?DATA[0][0]:'2010-08-18';need=Math.ceil((Date.now()-Date.parse(firstDay+'T00:00:00Z'))/864e5);}
    else need=DAYS[rng];
    if(!CBEXT||CBEXT_DAYS<need){
      /* SHOULD 4: the 5-minute failure stickiness has expired (or the
         viewer re-picked Candles, which clears the flags) — retry the
         fetch instead of falling back for the rest of the visit. */
      if(CBEXT_ERR&&Date.now()-CBEXT_ERR_AT<5*60*1000){fallback('Extended Coinbase candles unavailable — showing daily closes. Re-pick Candles to retry.');return;}
      CBEXT_ERR=false;
      loadExtendedDaily(need).then(function(){if(dlg&&!dlg.hidden&&(isExtRange(rng))&&RGCT==='candles')draw();}).catch(function(){if(dlg&&!dlg.hidden&&(isExtRange(rng))&&RGCT==='candles')draw();});
      $('bcRr').textContent='Loading '+(rng==='YTD'?'year-to-date':isYearRng(rng)?rng+' year':rng==='1Y'?'1-year':rng==='5Y'?'5-year':rng==='10Y'?'10-year':'all-time')+' candles…';$('bcNt').textContent='';return;
    }
    cut=rng==='YTD'?Date.UTC(lastY,0,1):isYearRng(rng)?Date.UTC(+rng,0,1):rng==='Max'?0:Date.now()-need*864e5;
    win=CBEXT.filter(function(p){return p.t>=cut&&(cutEnd===null||p.t<=cutEnd);});
  }else{
    if(!CBDAILY||CBDAILY.length<2){
      /* S2-7: a restored candle view draws before getData() lands
         (open/mount draw at once, data loads behind). CBDAILY not
         loaded YET is not a failure — wait for it instead of
         flipping RGCT to Line, or the remembered candles would
         fall back on every refresh. Only a settled load with no
         usable daily candles falls back. */
      if(!DATA&&!dataFailed){$('bcRr').textContent='Loading candles…';$('bcNt').textContent='';getData().then(function(){if(dlg&&!dlg.hidden)draw();}).catch(function(){if(dlg&&!dlg.hidden)draw();});return;}
      fallback('Coinbase daily candles unavailable — showing daily closes. Re-pick Candles to retry.');return;}
    var days=rng==='1W'?7:(rng==='1M'?31:(rng==='3M'?92:183));
    cut=Date.now()-days*864e5;
    win=CBDAILY.filter(function(p){return p.t>=cut;});
  }
  /* Rollover fix: page open past UTC midnight -> fetch the new day(s). */
  if(rollStale((isExtRange(rng))?CBEXT:CBDAILY))rollRefetch();
  var cand=aggDailyCandles(win,RGGRAN);
  if(cand.length<2){fallback('Not enough daily candles — showing daily closes. Re-pick Candles to retry.');return;}
  // EXPERIMENTAL LIVE FEEL: when the last bucket IS the current calendar
  // bucket (daily: today's bar; weekly: this calendar week; monthly: this
  // calendar month), its close follows the live CoinGecko price and its
  // high/low extend to it — for display only. The current bucket is
  // detected by CALENDAR boundaries, not by the last constituent bar: a
  // stale feed whose last daily bar is Monday must still extend the
  // current week on Wednesday, and a last bar from last week must never
  // extend into a new week. Buckets that are not the current calendar
  // bucket are never extended and no new candle is invented (no rollover
  // candle). The 1D/4H candle views (complete buckets only) are unchanged.
  var disp=cand.slice(), RGLIVE2=false;
  /* SHOULD 2: the live extension follows a FRESH price only — a stale
     price must not pose as the live close of the current bucket. */
  if(live.usd!=null&&!LiveFresh.isStale(live.at,Date.now())&&disp.length){
    var lb=disp[disp.length-1], nd=new Date();
    var contains=false;
    if(RGGRAN==='daily'){
      var todayUTC=Date.UTC(nd.getUTCFullYear(),nd.getUTCMonth(),nd.getUTCDate());
      contains=(lb.t===todayUTC);
    }else if(RGGRAN==='weekly'){
      // Calendar week (Monday-start, UTC) of today vs of the bucket's
      // first day. The bucket's first day is in the same calendar week
      // as its last day (weekly buckets never span weeks).
      var dow=nd.getUTCDay();
      var todayMon=Date.UTC(nd.getUTCFullYear(),nd.getUTCMonth(),nd.getUTCDate()-(dow===0?6:dow-1));
      var lbD=new Date(lb.t), lbDow=lbD.getUTCDay();
      var lbMon=Date.UTC(lbD.getUTCFullYear(),lbD.getUTCMonth(),lbD.getUTCDate()-(lbDow===0?6:lbDow-1));
      contains=(lbMon===todayMon);
    }else if(RGGRAN==='monthly'){
      // Calendar month of the bucket's first day vs today. Monthly
      // buckets never span months, so the first day's month is the
      // bucket's month.
      var lbM=new Date(lb.t);
      contains=(lbM.getUTCFullYear()===nd.getUTCFullYear()&&lbM.getUTCMonth()===nd.getUTCMonth());
    }else if(RGGRAN==='yearly'){
      // Calendar year of the bucket's first day vs today. Yearly
      // buckets never span years, so the first day's year is the
      // bucket's year. (Job 9, 22 Nov 2026.)
      var lbY=new Date(lb.t);
      contains=(lbY.getUTCFullYear()===nd.getUTCFullYear());
    }
    if(contains){
      disp[disp.length-1]={t:lb.t,end:lb.end,o:lb.o,h:Math.max(lb.h,live.usd),l:Math.min(lb.l,live.usd),c:live.usd};
      RGLIVE2=true;
    }
  }
  RGLIVE=RGLIVE2;
  RGCAND=disp;RGLBL=rng+' · '+RGGRAN+' candles';
  var a0=disp[0].o,b0=disp[disp.length-1].c,pc0=(b0/a0-1)*100;
  $('bcRr').textContent=rng+': BTC '+((pc0>=0?'+':'')+pc0.toFixed(2)+'%')+' · '+disp.length+' '+RGGRAN+' candles, from '+new Date(disp[0].t).toLocaleDateString('en-US',{timeZone:'UTC',month:'short',day:'numeric'})+' (open '+fmt(a0)+')'+cadTag();
  var aggTxt=RGGRAN==='monthly'?'by calendar month (UTC)':(RGGRAN==='weekly'?'by Monday-start UTC week':RGGRAN==='yearly'?'by calendar year (UTC)':'by day');
  $('bcNt').textContent='Coinbase daily candles (UTC days), aggregated '+aggTxt+'. Green = close above open, Red = below. Tap a candle for its Open, High, Low, Close and Change. '+(RGLIVE?'Last candle is live — its close is the live price; this bucket closes in '+bucketCloseCountdown(RGGRAN)+'.':'Last candle is the latest complete UTC day; today\'s live price is not a candle.')+' S&P 500, Gold and MSTR toggles are off for candle view only.'+ltlNoteText(ltlShow(),RGGRAN==='daily'||RGGRAN==='weekly',false);
  syncLtlNoteClass(ltlShow());
  clearLineChart();
  CANDSEL=-1;CANDHOV=-1;
  var cc=$('bcC');if(cc){cc.style.transition='opacity .3s ease';cc.style.opacity='0';requestAnimationFrame(function(){cc.style.opacity='1';});}
  drawCandlesRange();
}
function draw1D(){
  head();
  var _fl1=$('bcFloor');if(_fl1)_fl1.style.display='none'; /* floor: 5Y/10Y only */
  var _ntl1=$('bcNt');if(_ntl1)_ntl1.classList.remove('bc-nt-ltl'); /* live fixes 1: long-term-lines note is 5Y/10Y only */
  var _r2l1=$('bcRow2');if(_r2l1)_r2l1.classList.remove('bc-row2-ltl');
  [].forEach.call($('bcRg').querySelectorAll('[data-r]'),function(b){b.classList.toggle('on',b.dataset.r===rng);b.setAttribute('aria-pressed',b.dataset.r===rng);});
  $('bcSc').style.display='none';
  var _ma1=$('bcMA200');if(_ma1)_ma1.style.display='none'; /* 200W MA: 5Y/10Y only */
  /* Job 10: the compare toggles work on 1D Line (intraday compare);
     they stay off on 1D candles (BTC-only, same as the range candle
     views). The SHOW* state is preserved across ranges, so a toggle
     left on for a range view carries into 1D Line. */
  if(CT==='line'){
    var sb=$('bcSpx');if(sb){sb.setAttribute('aria-pressed',SHOWSPX?'true':'false');sb.classList.toggle('off',!SHOWSPX);$('bcSpxT').textContent=SHOWSPX?'S&P 500 ✕':'+ S&P 500';sb.setAttribute('aria-label',SHOWSPX?'Hide S&P 500':'Show S&P 500');}
    var gb=$('bcGld');if(gb){gb.setAttribute('aria-pressed',SHOWGLD?'true':'false');gb.classList.toggle('off',!SHOWGLD);$('bcGldT').textContent=SHOWGLD?'Gold ✕':'+ Gold';gb.setAttribute('aria-label',SHOWGLD?'Hide Gold':'Show Gold');}
    var mb=$('bcMstr');if(mb){mb.setAttribute('aria-pressed',SHOWMSTR?'true':'false');mb.classList.toggle('off',!SHOWMSTR);$('bcMstrT').textContent=SHOWMSTR?'MSTR ✕':'+ MSTR';mb.setAttribute('aria-label',SHOWMSTR?'Hide MSTR':'Show MSTR');}
  }else{
    var sb=$('bcSpx');if(sb){sb.setAttribute('aria-pressed','false');sb.classList.add('off');$('bcSpxT').textContent='+ S&P 500';sb.setAttribute('aria-label','S&P 500 unavailable for 1D candles');}
    var gb=$('bcGld');if(gb){gb.setAttribute('aria-pressed','false');gb.classList.add('off');$('bcGldT').textContent='+ Gold';gb.setAttribute('aria-label','Gold unavailable for 1D candles');}
    var mb=$('bcMstr');if(mb){mb.setAttribute('aria-pressed','false');mb.classList.add('off');$('bcMstrT').textContent='+ MSTR';mb.setAttribute('aria-label','MSTR unavailable for 1D candles');}
  }
  var ct=$('bcCt');if(ct){[].forEach.call(ct.querySelectorAll('[data-ct]'),function(b){b.classList.toggle('on',b.dataset.ct===CT);b.setAttribute('aria-pressed',b.dataset.ct===CT);});}
  var cg1=$('bcCg');if(cg1)syncCg();
  if(!INTRA){
    $('bcRr').textContent='Loading intraday…';$('bcNt').textContent=''; /* item 10: never leave the previous range's fallback note under 1D */
    getIntraday().then(function(){if(dlg&&!dlg.hidden&&rng==='1D')draw1D();}).catch(function(){if(dlg&&!dlg.hidden&&rng==='1D'){ /* item 10: a late intraday failure must not clobber another range's view/note *//* Job 5: intraday failed, the chart falls back to Line — the type state must say Line too, so the menu/pill ticks match the drawing. Must-fix (27 Nov 2026): the reason is stored (FALLBACK_NOTE) and re-appended by drawDaily, so it survives the next redraw. */CT='line';FALLBACK_NOTE='Intraday unavailable — showing daily closes.';FALLBACK_RNG='1D';drawDaily();}});
    return;
  }
  if(Date.now()-INTRA_AT>5*60*1000&&!intraP){getIntraday().then(function(){if(dlg&&!dlg.hidden&&rng==='1D')draw1D();}).catch(function(){});}
  var pts=INTRA.pts.slice(),hasLive=live.usd!=null;
  if(CT!=='line'){
    var per=CT==='1h'?4:16, cand=aggCandles(pts,per);
    var live1d=false,lb1=cand[cand.length-1];
    if(lb1&&live.usd!=null&&!LiveFresh.isStale(live.at,Date.now())&&lb1.t<=Date.now()&&Date.now()<lb1.t+per*900000){
      cand[cand.length-1]={t:lb1.t,o:lb1.o,h:Math.max(lb1.h,live.usd),l:Math.min(lb1.l,live.usd),c:live.usd};
      live1d=true;
    }
    if(cand.length>=2 && cand[0].o!=null){
      var a0=cand[0].o, b0=cand[cand.length-1].c, pc0=(b0/a0-1)*100;
      $('bcRr').textContent='1D: BTC '+((pc0>=0?'+':'')+pc0.toFixed(2)+'%')+' · last 24 hours, '+CT+' candles, from '+etTime(cand[0].t)+' ET (open '+fmt(a0)+')'+cadTag();
      $('bcNt').textContent='Coinbase '+CT+' candles, last 24 hours (ET). Green = close above open, Red = below. Tap a candle for its Open, High, Low, Close and Change. '+(live1d?'Last candle is live — its close is the live price. ':'')+'S&P 500, Gold and MSTR toggles are off for 1D candles.';
      clearLineChart();
      CANDSEL=-1;CANDHOV=-1;drawCandles1D(cand, CT==='1h'?'1-hour candles':'4-hour candles', per);
      return;
    }
  }
  /* Line view: any open candle pill/selection from the candle view is gone,
     and nothing here repaints candles (see fix note at candViewActive).
     Job 5: if we got here with CT set to candles, too few candles formed
     to draw — the chart is Line, so the type state must say Line too,
     or the menu/pill ticks lie about the current type. */
  if(CT!=='line')CT='line';
  clearCandState();
  /* Job 10: 1D Line compare — a toggle on draws the intraday compare
     when the file is ready; while it loads (or when it is stale) the
     chart is BTC-only this pass and redraws when the file lands. */
  if(SHOWSPX||SHOWGLD||SHOWMSTR){
    if(!CMPINTRA){
      getCmpIntraday().then(function(){if(dlg&&!dlg.hidden&&rng==='1D'&&CT==='line')draw1D();}).catch(function(){});
    }else if(draw1DCmp(pts)){
      return;
    }
  }
  if(hasLive&&pts.length&&Date.now()>pts[pts.length-1].t)pts.push({t:Date.now(),v:live.usd,live:true});
  var n=pts.length,a=pts[0].v,b=pts[n-1].v,pc=(b/a-1)*100;
  var fp=function(x){return (x>=0?'+':'')+(Math.abs(x)>=1e4?Math.round(x).toLocaleString('en-US'):x.toFixed(2))+'%';}; /* item 9: 2 decimals, same as candles */
  $('bcRr').textContent='1D: BTC '+fp(pc)+' · last 24 hours, from '+etTime(pts[0].t)+' ET (first '+fmt(a)+')'+cadTag();
  $('bcNt').textContent='Intraday '+(INTRA.src==='coingecko'?'CoinGecko 1-day chart (Coinbase unavailable)':'Coinbase 15-minute candles')+', last 24 hours (ET); '+(live.usd!=null&&LiveFresh.isStale(live.at,Date.now())?'last point is the last known price (stale, '+LiveFresh.ageText(live.at,Date.now())+').':'last point is the live price.')+((SHOWSPX||SHOWGLD||SHOWMSTR)?' Compare data unavailable — showing BTC only.':'');
  /* Native 1D line (Chart.js removed 20 Nov 2026; no fallback library). */
  var nativeOK=draw1DNative(pts);lineDrawn=nativeOK;
  if(nativeOK)lineRetry=false;else lineFail();
}

/* Job 10: the 1D Line compare draw. Trims BTC to the session window,
   aligns the three series, rebases all to 100 at the window open, and
   draws via draw1DNative. No live point (complete 15-min buckets only,
   for all four series). Returns true when it drew, false when the
   caller should draw BTC-only instead (too few points, or no usable
   compare series). */
function draw1DCmp(pts){
  var doc=CMPINTRA;
  if(!doc)return false;
  var fresh=CmpIntraMath.isFresh(doc,Date.now());
  if(!fresh.ok)return false;
  var session=doc.session;
  var tpts=CmpIntraMath.trimToSession(pts,session);
  if(tpts.length<2)return false;
  var btcV=tpts.map(function(p){return p.v;});
  var b0=CmpIntraMath.firstValue(btcV);
  var S=SHOWSPX?CmpIntraMath.alignToPts(tpts,(doc.symbols.SPX||{}).bars):null;
  var G=SHOWGLD?CmpIntraMath.alignToPts(tpts,(doc.symbols.GOLD||{}).bars):null;
  var M=SHOWMSTR?CmpIntraMath.alignToPts(tpts,(doc.symbols.MSTR||{}).bars):null;
  /* Must-fix (27 Nov 2026): the compare bars end at the session close
     (1 PM on an early-close day) but BTC runs to 4 PM — hold each
     series flat from its last bar to the right edge, so the line does
     not stop at ~1 PM. */
  S=S?CmpIntraMath.holdFlat(S):null;
  G=G?CmpIntraMath.holdFlat(G):null;
  M=M?CmpIntraMath.holdFlat(M):null;
  var s0=CmpIntraMath.firstValue(S),g0=CmpIntraMath.firstValue(G),m0=CmpIntraMath.firstValue(M);
  var sx=(S&&s0)||(G&&g0)||(M&&m0);
  if(!sx||!b0)return false;
  var fp=function(x){return (x>=0?'+':'')+(Math.abs(x)>=1e4?Math.round(x).toLocaleString('en-US'):x.toFixed(1))+'%';};
  /* A series whose last slot is null (a missing bar) reports its last
     available value instead of null. */
  function lastPct(arr,base){if(!arr||!base)return null;for(var i=arr.length-1;i>=0;i--){if(arr[i]!=null)return (arr[i]/base-1)*100;}return null;}
  var n=tpts.length,pc=(btcV[n-1]/b0-1)*100;
  var spc=lastPct(S,s0),gpc=lastPct(G,g0),mpc=lastPct(M,m0);
  var lastSession=fresh.reason==='last session';
  $('bcRr').textContent='1D: BTC '+fp(pc)+(spc!=null?' · S&P 500 '+fp(spc):'')+(gpc!=null?' · Gold '+fp(gpc):'')+(mpc!=null?' · MSTR '+fp(mpc):'')+' · '+(CmpIntraMath.isEarlyClose(session)?'9:30 AM-1 PM ET':'9:30 AM-4 PM ET')+(lastSession?' (last session '+session+')':'')+cadTag();
  $('bcNt').textContent='1D compare: % change from the 9:30 AM ET open (BTC Coinbase 15-minute candles; S&P 500 ^GSPC, Gold GC=F, MSTR — Yahoo 15-minute bars, rebased to 100 at the open). All lines are complete 15-minute closes; the live price is not plotted while comparing.'+(lastSession?' Showing the last session ('+session+').':'');
  var nativeOK=draw1DNative(tpts,{sx:true,S:S,G:G,M:M,s0:s0,g0:g0,m0:m0,hasLive:false});lineDrawn=nativeOK;
  if(nativeOK)lineRetry=false;else lineFail();
  return nativeOK;
}

/* Range-row scroll hint, 29 Oct 2026: tabs run shortest (1D) to longest (Max) left to right, so on a phone the longer ranges sit off-screen to the right and are reached by swiping left. The hint shows only while there is still more to the right. */
function syncRgHint(){var rs=$('bcRgs'),h=$('bcRgHint');if(!rs||!h)return;var moreRight=rs.scrollWidth-rs.clientWidth-rs.scrollLeft>8;h.style.display=moreRight?'':'none';}
function draw(){maybeRefreshData();if(rng==='1D'){draw1D();}else if(isCandleRng(rng)&&RGCT==='candles'){drawRange();}else{drawDaily();}
  /* S2-1: content height changes with the view (RSI strip, 5Y chips
     wrapping, longer note) after open() placed the popover — re-place
     so the clamp above keeps the whole box in the viewport. No-op
     inline (clock) and when the box already fits under the pill. */
  if(!INLINE&&dlg&&!dlg.hidden)place();
  syncTypePill();syncRgHint();syncZoomButtons();}
function onK(K,M,d){var lo=0,hi=K.length-1,a=-1;while(lo<=hi){var mid=(lo+hi)>>1;if(K[mid]<=d){a=mid;lo=mid+1;}else hi=mid-1;}return a<0?null:M[K[a]];}
function spxOn(d){return onK(SPXK,SPX,d);}function gldOn(d){return onK(GOLDK,GOLD,d);}function mstrOn(d){return onK(MSTRK,MSTR,d);}
function getData(){if(dataP)return dataP;
  var st=tf8(U('../data/btc-daily.json')).then(function(r){return r.json();}); /* Batch B bug 12: 8s abort */
  var hj=tf8(RAW+'?t='+Date.now(),{cache:'no-store'}).then(function(r){return r.ok?r.json():null;}).catch(function(){return null;});
  var cb=tf8('https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=86400',{cache:'no-store'}).then(function(r){return r.ok?r.json():null;}).catch(function(){return null;});
  dataP=Promise.all([st,hj,cb]).then(function(r){var m={},s=r[0].d,end=r[0].end;if(end)DATA_END=end;s.forEach(function(p){m[p[0]]=p[1];});
    var today=new Date().toISOString().slice(0,10);
    if(Array.isArray(r[2]))r[2].forEach(function(c){var d=new Date(c[0]*1000).toISOString().slice(0,10);if(d>end&&d<today)m[d]=c[4];});
    if(r[1]&&r[1].closes){for(var d in r[1].closes){var v=r[1].closes[d].BTC;if(d>end&&v!=null)m[d]=v;}PROV=(r[1].btc_provisional||[]).length>0;}
    DATA=Object.keys(m).sort().map(function(d){return [d,m[d]];});
    syncRangePills(); /* year pills appear once the data's years are known */
    /* Candle ranges, Day 1: keep the Coinbase daily OHLC this time, not just the
       close — getData already fetched it, and the range candle view needs it.
       Coinbase returns [time, low, high, open, close, volume]; sorted oldest first. */
    if(Array.isArray(r[2]))CBDAILY=r[2].map(function(c){return {t:c[0]*1000,o:c[3],h:c[2],l:c[1],c:c[4]};}).filter(function(p){return isFinite(p.c)&&p.c>0&&isFinite(p.o)&&isFinite(p.h)&&isFinite(p.l);}).sort(function(a,b){return a.t-b.t;});else CBDAILY=null;
    HIST_CLOSES=(r[1]&&r[1].closes)||null;
    if(SPXK.length||GOLDK.length||MSTRK.length){SPX=null;SPXK=[];GOLD=null;GOLDK=[];MSTR=null;MSTRK=[];CMP_P={};}
    DATA_AT_ISO=DataRollover.utcDateISO(Date.now()); /* SHOULD 5: the UTC date DATA was loaded */
    dataFailed=false;
    return DATA;});
  dataP.catch(function(){dataP=null;if(!DATA)dataFailed=true;});return dataP;}
function loadCompare(key){
  var loaded=key==='spx'?SPXK:key==='gld'?GOLDK:MSTRK;
  if(loaded.length)return Promise.resolve(true);
  if(CMP_P[key])return CMP_P[key];
  if(CMP_FAIL_AT[key]&&Date.now()-CMP_FAIL_AT[key]<60000)return Promise.resolve(false);
  var file=key==='spx'?'spx-daily.json':key==='gld'?'gold-daily.json':'mstr-daily.json';
  CMP_P[key]=getData().then(function(){
    return tf8(U('../data/'+file)).then(function(r){return r.ok?r.json():null;}).catch(function(){return null;});
  }).then(function(j){
    var map={},hc=HIST_CLOSES;
    if(j&&j.d&&j.d.length){
      var end=j.end,lv=j.d[j.d.length-1][1];
      j.d.forEach(function(p){map[p[0]]=p[1];});
      if(key==='mstr'){
        if(hc)Object.keys(hc).sort().forEach(function(d){if(d>end&&hc[d].MSTR!=null)map[d]=hc[d].MSTR;});
      }else{
        var sym=key==='spx'?'SPY':'GLD',base=hc&&hc[end]&&hc[end][sym];
        if(base)Object.keys(hc).sort().forEach(function(d){if(d>end&&hc[d][sym]!=null)map[d]=lv*hc[d][sym]/base;});
      }
    }else if(key==='mstr'&&hc){
      Object.keys(hc).sort().forEach(function(d){if(hc[d].MSTR!=null)map[d]=hc[d].MSTR;});
    }
    var keys=Object.keys(map).sort();
    if(key==='spx'){SPX=map;SPXK=keys;}else if(key==='gld'){GOLD=map;GOLDK=keys;}else{MSTR=map;MSTRK=keys;}
    if(!keys.length){CMP_P[key]=null;CMP_FAIL_AT[key]=Date.now();return false;}
    return true;
  }).catch(function(){CMP_P[key]=null;CMP_FAIL_AT[key]=Date.now();return false;});
  return CMP_P[key];
}
function ensureCompare(){
  var want=[];
  if(SHOWSPX&&!SPXK.length)want.push('spx');
  if(SHOWGLD&&!GOLDK.length)want.push('gld');
  if(SHOWMSTR&&!MSTRK.length)want.push('mstr');
  want.forEach(function(key){
    loadCompare(key).then(function(ok){
      if(ok&&dlg&&!dlg.hidden&&(SHOWSPX||SHOWGLD||SHOWMSTR)&&rng!=='1D')draw();
    });
  });
}
/* Skunkworks floor: lazy fetch of the ta-floor.json generated artifact
   (cached; a failed fetch retries at most once a minute, and a missing or bad
   file means no floor is drawn -- never an error on the page). */
function getFloor(){
  if(floorP)return floorP;
  if(Date.now()-floorFailAt<60000)return Promise.resolve(null);
  floorP=fetch(U('../data/ta-floor.json'),{cache:'no-store'}).then(function(r){if(!r.ok)throw new Error(r.status);return r.json();}).then(function(j){
    if(!j||!j.anchor||typeof j.slopePerWeek!=='number'||!Array.isArray(j.weeks)||!j.weeks.length)throw new Error('bad floor');
    FLOOR=j;return j;
  }).catch(function(){FLOOR=null;floorP=null;floorFailAt=Date.now();return null;});
  return floorP;
}
/* Skunkworks floor, break rule (28 Nov 2026, Grok Bot test pack):
   weeks are Monday-start UTC, closing Sunday UTC. Only a COMPLETED
   weekly close 2% or more below the floor sets broken; the in-progress
   week may be drawn dashed but never sets broken or turns the line red.
   A stale j.broken flag is IGNORED: broken is always recomputed from
   j.weeks. Date-only asOf (a YYYY-MM-DD daily close): the week is
   complete iff asOf is that week's Sunday or later. Datetime asOf: the
   week occupies [Mon 00:00 UTC, next Mon 00:00 UTC); Sunday 23:59 UTC
   is still in-progress, Monday 00:00 UTC completes it. */
function floorParseAsOf(value){
  if(value instanceof Date){
    if(isNaN(value.getTime()))throw new TypeError('bad as_of date');
    return {kind:'datetime',date:floorUtcMidnight(value),instant:value};
  }
  if(typeof value!=='string')throw new TypeError('as_of must be an ISO string or Date');
  var s=value.trim();
  if(s.indexOf('T')!==-1){
    var inst=new Date(s.endsWith('Z')||/[+-]\d\d:?\d\d$/.test(s)?s:s+'Z');
    if(isNaN(inst.getTime()))throw new TypeError('bad as_of datetime');
    return {kind:'datetime',date:floorUtcMidnight(inst),instant:inst};
  }
  var d=new Date(s.slice(0,10)+'T00:00:00Z');
  if(isNaN(d.getTime()))throw new TypeError('bad as_of date');
  return {kind:'date',date:d};
}
function floorUtcMidnight(d){
  return new Date(Date.UTC(d.getUTCFullYear(),d.getUTCMonth(),d.getUTCDate()));
}
function floorIsoDate(d){
  var p=function(n){return n<10?'0'+n:String(n);};
  return d.getUTCFullYear()+'-'+p(d.getUTCMonth()+1)+'-'+p(d.getUTCDate());
}
function floorWeekMonday(ts){
  var p=floorParseAsOf(ts);
  var d=p.kind==='datetime'?p.instant:p.date;
  return new Date(Date.UTC(d.getUTCFullYear(),d.getUTCMonth(),d.getUTCDate()-((d.getUTCDay()+6)%7)));
}
function floorIsWeekComplete(weekStart,asOf){
  var mon=floorWeekMonday(weekStart);
  var sunday=new Date(Date.UTC(mon.getUTCFullYear(),mon.getUTCMonth(),mon.getUTCDate()+6));
  var nextMon=new Date(Date.UTC(mon.getUTCFullYear(),mon.getUTCMonth(),mon.getUTCDate()+7));
  var p=floorParseAsOf(asOf);
  if(p.kind==='date')return p.date.getTime()>=sunday.getTime();
  return p.instant.getTime()>=nextMon.getTime();
}
/* Floor value for a UTC date (YYYY-MM-DD) or Date: whole Mondays since
   the anchor Monday times the slope, on top of the anchor low. Before
   the anchor, null. */
function floorAt(j,ds){
  if(!j||!j.anchor||typeof j.slopePerWeek!=='number')return null;
  try{
    var a=floorWeekMonday(j.anchor.date),mon=floorWeekMonday(ds);
    var w=Math.round((mon-a)/(7*864e5));
    if(w<0)return null;
    return j.anchor.low+j.slopePerWeek*w;
  }catch(e){return null;}
}
function floorRound2(x){return Math.round(x*100)/100;}
function floorRound1(x){return Math.round(x*10)/10;}
/* Classify completed vs in-progress weeks and apply the break rule.
   j must have anchor, slopePerWeek, and weeks: [[monday_iso, close], ...].
   asOf defaults to j.asOf. */
function floorEvaluateBreak(j,asOf){
  var empty={broken:false,lastCompletedWeek:null,lastCompletedSunday:null,
    lastCompletedClose:null,floorAtLastCompleted:null,pctAtLastCompleted:null,
    inProgressWeek:null,inProgressClose:null,inProgressPct:null,
    inProgressTriggersBreak:false,maxUnderPct:0.0,floorNow:null,
    breakTrigger:null,asOfInput:null,dashInProgress:false,lineIsRed:false,
    inProgressWouldBreakIfCompleted:false};
  if(!j)return empty;
  var as_of=asOf!=null?asOf:j.asOf;
  if(as_of==null)throw new Error('as_of or j.asOf is required');
  var weeks=j.weeks||[];
  var completed=[],inProg=null,floorNow=null;
  for(var i=0;i<weeks.length;i++){
    var monS=weeks[i][0],close=Number(weeks[i][1]);
    var mon=floorWeekMonday(monS);
    var fl=floorAt(j,mon);
    if(fl!=null)floorNow=fl;
    var pct=fl?(close/fl-1)*100:null;
    var rec={monday:floorIsoDate(mon),
      sunday:floorIsoDate(new Date(Date.UTC(mon.getUTCFullYear(),mon.getUTCMonth(),mon.getUTCDate()+6))),
      close:close,floor:fl,pct:pct,complete:floorIsWeekComplete(mon,as_of)};
    rec.weekBreaks=!!(rec.complete&&close!=null&&fl!=null&&fl!==0&&close<=fl*0.98);
    if(rec.complete)completed.push(rec);else inProg=rec;
  }
  var last=completed.length?completed[completed.length-1]:null;
  var unders=completed.filter(function(r){return r.pct!=null&&r.pct<0;}).map(function(r){return r.pct;});
  var inWould=!!(inProg&&inProg.close!=null&&inProg.floor!=null&&inProg.floor!==0&&inProg.close<=inProg.floor*0.98);
  var broken=completed.some(function(r){return r.weekBreaks;});
  return {
    broken:broken,
    lastCompletedWeek:last?last.monday:null,
    lastCompletedSunday:last?last.sunday:null,
    lastCompletedClose:last?last.close:null,
    floorAtLastCompleted:last&&last.floor!=null?floorRound2(last.floor):null,
    pctAtLastCompleted:last&&last.pct!=null?floorRound1(last.pct):null,
    inProgressWeek:inProg?inProg.monday:null,
    inProgressClose:inProg?inProg.close:null,
    inProgressPct:inProg&&inProg.pct!=null?floorRound1(inProg.pct):null,
    inProgressTriggersBreak:false,
    inProgressWouldBreakIfCompleted:inWould,
    maxUnderPct:unders.length?floorRound2(Math.min.apply(null,unders)):0.0,
    floorNow:floorNow==null?null:floorRound2(floorNow),
    breakTrigger:last&&last.floor!=null?floorRound2(last.floor*0.98):null,
    asOfInput:typeof as_of==='string'?as_of:(as_of instanceof Date?as_of.toISOString():String(as_of)),
    dashInProgress:!!inProg,
    lineIsRed:broken
  };
}
/* Broken = a COMPLETED weekly close finished 2% or more below the floor.
   Recomputed from j.weeks every time; a stale j.broken flag and the last
   (in-progress) close are ignored. Bad/missing input fails closed. */
function floorBroken(j,asOf){
  if(!j||!j.weeks||!j.anchor)return false;
  try{return floorEvaluateBreak(j,asOf).broken;}
  catch(e){return false;}
}
/* Caption fields the chart must show. brokenNote is null when not broken. */
function floorDisplay(j,asOf){
  var ev=(j&&j.weeks)?floorEvaluateBreak(j,asOf):{broken:false,lastCompletedSunday:null};
  return {
    label:FLOOR_LABEL,
    asOf:ev.lastCompletedSunday||null,
    source:(j&&j.source)!=null?j.source:null,
    breakRule:FLOOR_BREAK_RULE,
    brokenNote:ev.broken?FLOOR_BROKEN_NOTE:null
  };
}
/* Skunkworks 200W MA: lazy fetch of the ta-ma200.json fixture (cached;
   a failed fetch retries at most once a minute, and a missing or bad
   file means no MA is drawn -- never an error on the page). */
function getMA200(){
  if(ma200P)return ma200P;
  if(Date.now()-ma200FailAt<60000)return Promise.resolve(null);
  ma200P=fetch(U('../data/ta-ma200.json'),{cache:'no-store'}).then(function(r){if(!r.ok)throw new Error(r.status);return r.json();}).then(function(j){
    if(!j||!Array.isArray(j.weeks)||!j.weeks.length||typeof j.maNow!=='number')throw new Error('bad ma200');
    MA200=j;return j;
  }).catch(function(){MA200=null;ma200P=null;ma200FailAt=Date.now();return null;});
  return ma200P;
}
/* Monday-start week key (YYYY-MM-DD) for a UTC date string. */
function maWeekKey(ds){
  var d=new Date(ds+'T00:00:00Z');if(isNaN(d.getTime()))return null;
  var mon=new Date(Date.UTC(d.getUTCFullYear(),d.getUTCMonth(),d.getUTCDate()-((d.getUTCDay()+6)%7)));
  return mon.toISOString().slice(0,10);
}
/* MA value map from a ta-ma200.json object: {monday: ma}. */
function maWeekMap(j){
  var m={};
  if(j&&Array.isArray(j.weeks))j.weeks.forEach(function(w){m[w[0]]=w[3];});
  return m;
}
/* MA value for the Monday-start week containing a UTC date (YYYY-MM-DD):
   the fixture's weeks are [monday, close, low, ma]. Null when the week
   is not in the fixture. */
function maAt(j,ds){
  if(!j||!Array.isArray(j.weeks))return null;
  var v=maWeekMap(j)[maWeekKey(ds)];
  return (typeof v==='number')?v:null;
}
/* Live fixes 1 (28 Nov 2026): the below-MA shading covers COMPLETED weeks
   only. A week is complete when its Sunday is on or before the fixture's
   asOf (last daily close in the file); without a usable asOf, every week
   before the last fixture week counts as complete. The in-progress week
   is never shaded, so the wash no longer runs into the live week and the
   projection area past the data. Returns {monday: true}. */
function maBelowCompleted(j){
  var out={};
  if(!j||!Array.isArray(j.weeks)||!j.weeks.length)return out;
  var lastMon=(j.lastWeek&&j.lastWeek.monday)||j.weeks[j.weeks.length-1][0];
  var asOf=(typeof j.asOf==='string'&&/^\d{4}-\d\d-\d\d/.test(j.asOf))?j.asOf.slice(0,10):null;
  j.weeks.forEach(function(w){
    if(!w||typeof w[0]!=='string'||typeof w[1]!=='number'||typeof w[3]!=='number'||!(w[1]<w[3]))return;
    var done;
    if(asOf){var m=new Date(w[0]+'T00:00:00Z');if(isNaN(m.getTime()))return;m.setUTCDate(m.getUTCDate()+6);done=m.toISOString().slice(0,10)<=asOf;}
    else done=w[0]<lastMon;
    if(done)out[w[0]]=true;
  });
  return out;
}
/* Live fixes 1 (28 Nov 2026): right-edge value tags (BTC, 200W MA, trend
   support, trigger). Spreads the tag centres so no two sit closer than
   gap px, keeping their screen order (the tag drawn above is always the
   value that is above): overlapping tags merge into a block centred on
   their mean, then the whole set is shifted inside [top,bottom].
   Two tags 27px apart around their midpoint is the old 2-tag rule. */
function ltlSpreadTags(ys,gap,top,bottom){
  var order=ys.map(function(y,i){return [y,i];}).sort(function(a,b){return a[0]-b[0]||a[1]-b[1];});
  var blocks=[];
  order.forEach(function(o){
    blocks.push({sum:o[0],n:1,start:o[0]});
    while(blocks.length>1){
      var b=blocks[blocks.length-1],a=blocks[blocks.length-2];
      if(a.start+a.n*gap<=b.start)break;
      var m={sum:a.sum+b.sum,n:a.n+b.n};m.start=m.sum/m.n-(m.n-1)*gap/2;
      blocks.splice(blocks.length-2,2,m);
    }
  });
  var pos=[];
  blocks.forEach(function(b){for(var k=0;k<b.n;k++)pos.push(b.start+k*gap);});
  if(pos.length&&typeof top==='number'&&typeof bottom==='number'){
    var sh=0;
    if(pos[0]<top)sh=top-pos[0];
    else if(pos[pos.length-1]>bottom)sh=bottom-pos[pos.length-1];
    if(sh)pos=pos.map(function(v){return v+sh;});
  }
  var out=new Array(ys.length);
  order.forEach(function(o,k){out[o[1]]=pos[k];});
  return out;
}
/* dialog */
var RANGES=['1D','1W','1M','3M','6M','YTD','1Y','5Y','10Y','Max'],DAYS={'1D':1,'1W':7,'1M':31,'3M':92,'6M':183,'1Y':366,'5Y':1827,'10Y':3653};
/* Year pills (future-proofing §3, review item 11): past-year views,
   generated from the data. The current year is the existing YTD pill
   (no separate pill); a past year gets its own pill. No past years
   show as pills (YEAR_PILLS_SHOWN=0, Sunil 13 Dec 2026) — every past
   year lives behind the More menu, so the row is just
   1D 1W 1M 3M 6M <year> YTD 1Y 5Y 10Y Max + More. A year pill is YTD-with-a-year: the
   series starts at (year-1)-12-31 and ends at that year's last
   session. Years come from DATA (btc-daily.json, back to 2010), most
   recent first, right after YTD. The pill row is built once in
   build(); syncRangePills() rebuilds it once DATA lands (build can
   run before the first load). */
var YEAR_PILLS_SHOWN=0;
function isYearRng(r){return /^\d{4}$/.test(r);}
/* §15 one rule: the current year is the year of the last SHIPPED close
   (btc-daily.json end), never the wall clock and never the Coinbase UTC
   extension. On 1-3 Jan the panel can already hold a UTC Jan 1 candle
   while the shipped data still ends 31 Dec; the sleeve side (history
   ET closes) still says the old year, so the panel must too. Falls back
   to the last DATA date when the shipped end is not known yet. */
function dataYear(){if(DATA_END)return DATA_END.slice(0,4);if(DATA&&DATA.length)return DATA[DATA.length-1][0].slice(0,4);return null;}
function yearPills(){if(!DATA||!DATA.length)return [];var ys=[],cur=dataYear()||DATA[DATA.length-1][0].slice(0,4);DATA.forEach(function(p){var y=p[0].slice(0,4);if(y!==cur&&y<cur&&ys.indexOf(y)<0)ys.push(y);});return ys.sort().reverse();} /* y<cur: a UTC extension point in the next year (1-3 Jan) must not
    mint a pill for a year the shipped data has not reached yet. */
function moreYears(){return yearPills().slice(YEAR_PILLS_SHOWN);}
function allRanges(){return RANGES.slice(0,6).concat(yearPills().slice(0,YEAR_PILLS_SHOWN),RANGES.slice(6));}
/* The pill row HTML: the visible ranges plus the More button (when
   older years exist). The More menu itself is #bcMoreMenu in #bcRg,
   populated by syncMoreMenu(). */
/* The YTD pill reads '<year> YTD' (e.g. '2026 YTD'), matching the
   Compare pills and the home hero — a bare 'YTD' looked like a
   different view. The range VALUE stays 'YTD'. */
function rangeLabel(r){return r==='YTD'?(dataYear()?dataYear()+' YTD':'YTD'):r;}
function rangePillsHTML(){var h=allRanges().map(function(r){return '<button type="button" data-r="'+r+'">'+rangeLabel(r)+'</button>';}).join('');if(moreYears().length)h+='<button type="button" data-more="1" aria-haspopup="true" aria-expanded="false">More \u25be</button>';return h;}
function syncMoreMenu(){var m=$('bcMoreMenu');if(!m)return;var b=$('bcRgs')&&$('bcRgs').querySelector('[data-more]');if(!b){m.hidden=true;return;}var my=moreYears();if(m.hidden)m.innerHTML=my.map(function(y){return '<button type="button" data-r="'+y+'">'+y+'</button>';}).join('');var active=my.indexOf(rng)>=0;b.textContent=active?rng+' \u25be':'More \u25be';b.classList.toggle('on',active);b.setAttribute('aria-pressed',active?'true':'false');}
function openMoreMenu(){var m=$('bcMoreMenu'),b=$('bcRgs')&&$('bcRgs').querySelector('[data-more]');if(!m||!b)return;syncMoreMenu();m.hidden=false;var r=b.getBoundingClientRect(),w=m.offsetWidth||110;m.style.left=Math.max(8,Math.min(r.left,window.innerWidth-w-8))+'px';m.style.top=(r.bottom+4)+'px';b.setAttribute('aria-expanded','true');}
function closeMoreMenu(){var m=$('bcMoreMenu'),b=$('bcRgs')&&$('bcRgs').querySelector('[data-more]');if(m)m.hidden=true;if(b)b.setAttribute('aria-expanded','false');}
function toggleMoreMenu(){var m=$('bcMoreMenu');if(m&&!m.hidden)closeMoreMenu();else openMoreMenu();}
function syncRangePills(){var rs=$('bcRgs');if(!rs)return;var want=allRanges(),have=[].map.call(rs.querySelectorAll('[data-r]'),function(b){return b.dataset.r;});var hasMore=!!rs.querySelector('[data-more]'),wantMore=moreYears().length>0;if(want.join('|')!==have.join('|')||hasMore!==wantMore){rs.innerHTML=rangePillsHTML();[].forEach.call(rs.querySelectorAll('[data-r]'),function(b){b.classList.toggle('on',b.dataset.r===rng);b.setAttribute('aria-pressed',b.dataset.r===rng);});}syncMoreMenu();syncRgHint();}
function isCandleRng(r){return CANDLE_RANGES.indexOf(r)>=0||isYearRng(r);}
/* The extended-candle ranges (CBEXT, not the ~300-candle CBDAILY set):
   YTD/1Y/5Y/10Y/Max plus any year pill. */
function isExtRange(r){return r==='YTD'||r==='1Y'||r==='5Y'||r==='10Y'||r==='Max'||isYearRng(r);}
function humanDate(iso){var p=String(iso).split('-'),M=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];return (+p[2])+' '+M[+p[1]-1]+' '+p[0];}
var rng='1D',LOG=false,dlg=null,dim=null,opener=null;
/* S2-7 (16 Dec 2026): remember the range + chart type across refresh,
   the way the TA overlays (BB/RSI, ps-ta-v1 in btcchart-ta.js) already
   are. The panel owns this state, so it owns the key. Saved on every
   user pick (range pill, 1D type, range type, candle size); restored
   on open() (home popover) and mountInline() (/clock), instead of
   always resetting to 1D Line. Values are validated against the known
   sets — a stale/corrupt entry falls back to the 1D Line default.
   Transient data-failure fallbacks to Line do NOT overwrite the saved
   pick: the next refresh retries the view the user actually chose. */
var VIEW_LSKEY='ps-btc-view-v1';
function saveView(){try{window.localStorage.setItem(VIEW_LSKEY,JSON.stringify({rng:rng,CT:CT,RGCT:RGCT,RGGRAN:RGGRAN,last1DCT:last1DCT}));}catch(e){}}
function restoreView(){
  rng='1D';CT='line';RGCT='line';RGGRAN=defaultGran(rng);
  try{
    var o=JSON.parse(window.localStorage.getItem(VIEW_LSKEY)||'null');
    if(!o||typeof o!=='object')return;
    if(RANGES.indexOf(o.rng)>=0||isYearRng(o.rng))rng=o.rng;
    if(o.CT==='line'||o.CT==='1h'||o.CT==='4h')CT=o.CT;
    if(o.RGCT==='line'||o.RGCT==='candles')RGCT=o.RGCT;
    if(['4h','daily','weekly','monthly','yearly'].indexOf(o.RGGRAN)>=0)RGGRAN=o.RGGRAN;
    if(o.last1DCT==='1h'||o.last1DCT==='4h')last1DCT=o.last1DCT;
    /* Mark the restored range seen so drawRange's first-visit rule
       does not clobber the restored candle size with the default. */
    if(isCandleRng(rng))RGSEEN[rng]=true;
  }catch(e){}
}
function isPhone(){return window.innerWidth<=640;}
/* Popover chart is Spot BTC only (owner decision 29 Oct 2026):
   the vehicle toggle was removed from this popover. The tracker
   BITCOIN VEHICLE toggle (vehicle.js, under the BTC live pill) remains
   the sole vehicle control; it is not touched here. */
/* TA Stage 1 (20 Nov 2026): bridge for btcchart-ta.js. The TA module reads
   panel state through window.__BCTA and registers its after-draw hook there;
   the panel calls the hook after each native draw. Stage 1 draws nothing.
   The chart-type pill label is synced here (the panel owns the state), so it
   is right even before the TA script finishes loading. */
/* TA Stage 2 (20 Nov 2026): geometry + warm-up closes for the TA module.
   TAGEOM is set by each native renderer (x positions, y mapping, closes);
   the TA module reads it in afterDraw and draws the overlays on the same
   canvas, with the same mapping — so log scale is respected for free. */
var TAGEOM=null;
window.__BCTA={
  state:function(){return {rng:rng,CT:CT,RGCT:RGCT,RGGRAN:RGGRAN,CANDLE_RANGES:CANDLE_RANGES.slice(),defaultGran:defaultGran,candViewActive:candViewActive()};},
  dlg:function(){return dlg;},
  inline:function(){return INLINE;},
  stage:function(){try{return dlg&&dlg.closest?dlg.closest('.v4-stage'):null;}catch(e){return null;}},
  draw:draw,
  syncTypePill:syncTypePill,
  afterDraw:null,
  taTip:null,
  geom:function(){return TAGEOM;},
  cmp:function(){
    /* Job 10: a comparison is drawn on 1D Line too, when a toggle is on
       and the cmp-intraday file is loaded and fresh — TA hides there,
       as on the ranges. On 1D candles the toggles stay off, so no
       comparison is ever drawn and TA stays available. While the file
       loads the chart is BTC-only this pass, so cmp() is false until
       the compare actually draws (a sub-second loading state). */
    if(rng==='1D')return CT==='line'&&(SHOWSPX||SHOWGLD||SHOWMSTR)&&!!(CMPINTRA&&CmpIntraMath.isFresh(CMPINTRA,Date.now()).ok);
    if(isCandleRng(rng)&&RGCT==='candles')return false;
    return SHOWSPX||SHOWGLD||SHOWMSTR;
  },
  warmSync:taWarmSync,
  warmFetch:taWarmFetch,
  warmSyncHL:taWarmSyncHL,
  warmFetchHL:taWarmFetchHL
};
function taAfterDraw(kind){try{var h=window.__BCTA&&window.__BCTA.afterDraw;if(typeof h==='function')h(kind);}catch(e){}}
/* TA Stage 2 warm-up closes. Rule: draw each indicator only from its first
   valid point — never a wrong value. The warm-up is the closes BEFORE the
   visible window, so the first visible candle already has a valid value.
   - Range views: synchronous, from DATA (daily closes back to 2010, already
     in memory — zero extra fetch, zero first-load impact). Daily is
     identity; weekly/monthly aggregate DATA the same way aggDailyCandles
     does (Monday-start UTC weeks, calendar months), so the buckets line up
     with the visible candles exactly.
   - Intraday views (1D line, 1D 1h/4h candles, 1W 4h): lazy background
     fetch, only when TA is on (never blocks first paint). Until it lands,
     the overlays draw from the valid point inside the visible window; when
     it lands the fetch callback redraws. Cached per kind for the session;
     a failed fetch is sticky (closes=[]) so a dead feed is not hammered. */
function taWarmSync(){
  if(!DATA||!DATA.length)return [];
  if(rng==='1D')return [];
  var cut=null,gran=null;
  if(isCandleRng(rng)&&RGCT==='candles'){
    if(RGGRAN==='4h')return [];
    if(!RGCAND||!RGCAND.length)return [];
    cut=RGCAND[0].t;gran=RGGRAN;
  }else{
    var s=series();if(!s.length)return [];
    cut=Date.parse(s[0][0]+'T00:00:00Z');gran='daily';
  }
  /* Job 12: memoize — the DATA map/filter below re-parses the whole
     daily history (thousands of closes) on every call, and the panel
     now asks for the warm-up twice per draw (once for the axis
     expansion, once for the overlay draw), which pushed the phone
     all-on frame time over the 4 ms budget. The result only changes
     when the window (range/type/gran/cut) or the data moves, so cache
     it on those. Callers only read the array (computeVals concats it),
     so returning the same array is safe. */
  var _key=[rng,RGCT,RGGRAN,cut,DATA.length,DATA[DATA.length-1][1]].join('|');
  if(taWarmSync._k===_key&&taWarmSync._v)return taWarmSync._v;
  var daily=DATA.map(function(p){return {t:Date.parse(p[0]+'T00:00:00Z'),c:p[1]};}).filter(function(p){return p.t<cut;});
  if(!daily.length)return [];
  var out;
  if(gran==='daily')out=daily.slice(-250).map(function(p){return p.c;});
  else{var flat=daily.map(function(p){return {t:p.t,o:p.c,h:p.c,l:p.c,c:p.c};});out=aggDailyCandles(flat,gran).slice(-250).map(function(p){return p.c;});}
  taWarmSync._k=_key;taWarmSync._v=out;
  return out;
}
/* 4h bucketing for warm-up: mirrors agg4hFromHourly exactly (UTC-aligned
   4h buckets, complete buckets only) but returns ALL complete buckets,
   not just the last 42 — the warm-up needs up to 200. agg4hFromHourly
   itself is untouched (test_speed_option2 asserts its slice(-42)). */
function agg4hWarm(hourly){
  var buckets={},order=[];
  hourly.forEach(function(b){
    var key=Math.floor(b.t/14400000)*14400000;
    if(!buckets[key]){buckets[key]=[];order.push(key);}
    buckets[key].push(b);
  });
  var out=[];
  order.sort(function(a,b){return a-b;}).forEach(function(key){
    var seg=buckets[key];
    if(seg.length<4)return;
    out.push({t:key,end:key+14400000,o:seg[0].o,h:Math.max.apply(null,seg.map(function(x){return x.h;})),l:Math.min.apply(null,seg.map(function(x){return x.l;})),c:seg[seg.length-1].c});
  });
  return out;
}
var TAW={},TAW_H1=null,TAW_H1_P=null,TAW_RETRIED={},TAW_FAIL_AT={};
function tawThrottled(k){return !!(TAW_FAIL_AT[k]&&Date.now()-TAW_FAIL_AT[k]<10000);}
function fetchHourlyWarm(){
  if(TAW_H1)return Promise.resolve(TAW_H1);
  if(TAW_H1_P)return TAW_H1_P;
  var now=Date.now(),starts=[],s=now-75*864e5;
  while(s<now){starts.push(s);s+=10*864e5;}
  var chunk=function(st,att){
    var e=Math.min(now,st+10*864e5);
    return tf8('https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=3600&start='+new Date(st).toISOString()+'&end='+new Date(e).toISOString(),{cache:'no-store'}).then(function(r){if(!r.ok)throw new Error(r.status);return r.json();}).catch(function(err){
      if(att>=3)throw err;
      return new Promise(function(res){setTimeout(res,500*att);}).then(function(){return chunk(st,att+1);});
    });
  };
  var seq=Promise.resolve([]);
  starts.forEach(function(st){seq=seq.then(function(acc){return chunk(st,1).then(function(j){acc.push(j);return new Promise(function(res){setTimeout(function(){res(acc);},150);});});});});
  TAW_H1_P=seq.then(function(chunks){
    var all=[];
    chunks.forEach(function(j){if(Array.isArray(j))j.forEach(function(c){all.push({t:c[0]*1000,o:c[3],h:c[2],l:c[1],c:c[4]});});});
    all=all.filter(function(p){return isFinite(p.c)&&p.c>0&&isFinite(p.o)&&isFinite(p.h)&&isFinite(p.l);});
    TAW_H1=mergeDailyCandles([all]);TAW_H1_P=null;return TAW_H1;
  },function(e){TAW_H1_P=null;throw e;});
  return TAW_H1_P;
}
function taWarmFetch(kind,cb){
  if(kind==='candles-range-4h'){
    if(tawThrottled(kind)){cb([]);return;}
    fetchHourlyWarm().then(function(hourly){
      var cut=(RGCAND&&RGCAND.length)?RGCAND[0].t:Date.now()-7*864e5;
      cb(agg4hWarm(hourly).filter(function(b){return b.end<=cut;}).map(function(b){return b.c;}).slice(-250));
    }).catch(function(){TAW_FAIL_AT[kind]=Date.now();cb([]);});
    return;
  }
  var e=TAW[kind];
  if(e&&e.done){cb(e.closes);return;}
  if(e){e.cbs.push(cb);return;}
  e=TAW[kind]={cbs:[cb]};
  var finish=function(closes){
    TAW[kind]={done:true,closes:closes||[]};
    e.cbs.forEach(function(f){try{f(TAW[kind].closes);}catch(_){}});
  };
  var fail=function(){
    /* Job 2 (Indicator windows): a failed warm-up used to be sticky-empty
       for the session, so one transient failure (rate limit, network
       blip) left the indicators computed from the visible window alone
       until reload. Retry once after 10s; if that fails too, leave it
       empty. Bounded: at most two attempts per kind per session. On a
       successful retry, redraw so the corrected lines appear promptly. */
    finish([]);
    if(!TAW_RETRIED[kind]){
      TAW_RETRIED[kind]=true;
      setTimeout(function(){
        var e2=TAW[kind];
        if(e2&&e2.done&&(!e2.closes||!e2.closes.length)){
          delete TAW[kind];
          try{taWarmFetch(kind,function(c){if(c&&c.length){try{if(typeof draw==='function')draw();}catch(_){}}});}catch(_){}
        }
      },10000);
    }
  };
  if(kind==='1d-line'){
    /* 15-min closes for the 3 days before the visible 24h window (one
       request, 288 bars under the 300-bar limit). */
    var now=Date.now(),s=new Date(now-96*3600*1000).toISOString(),en=new Date(now-24*3600*1000).toISOString();
    tf8('https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=900&start='+s+'&end='+en,{cache:'no-store'})
      .then(function(r){if(!r.ok)throw new Error(r.status);return r.json();})
      .then(function(j){
        if(!Array.isArray(j))throw new Error('bad candles');
        var pts=j.map(function(c){return {t:c[0]*1000,c:c[4]};}).filter(function(p){return isFinite(p.c)&&p.c>0;}).sort(function(a,b){return a.t-b.t;});
        finish(pts.map(function(p){return p.c;}));
      }).catch(fail);
  }else{
    /* 1h bars for the last 50 days (paged, shared cache) — the 1h warm-up
       for 1D 1h candles, and the 4h warm-up (aggregated) for 1D 4h and
       1W 4h candles. Warm-up buckets must END before the visible window
       starts, so no hour is counted twice. */
    fetchHourlyWarm().then(function(hourly){
      var cut;
      if(kind==='candles-1d-1h'||kind==='candles-1d-4h')cut=Date.now()-24*3600*1000;
      else cut=(RGCAND&&RGCAND.length)?RGCAND[0].t:Date.now()-7*864e5;
      if(kind==='candles-1d-1h'){
        finish(hourly.filter(function(b){return b.t+3600000<=cut;}).map(function(b){return b.c;}).slice(-250));
      }else{
        var bars=agg4hWarm(hourly);
        finish(bars.filter(function(b){return b.end<=cut;}).map(function(b){return b.c;}).slice(-250));
      }
    }).catch(fail);
  }
}
function taWarmSyncHL(){
  var closes=taWarmSync();
  if(!closes.length||rng==='1D')return {h:[],l:[]};
  var src=(CBEXT&&CBEXT.length)?CBEXT:CBDAILY;
  if(!src||!src.length)return {h:closes.slice(),l:closes.slice()};
  var cut,gran='daily';
  if(isCandleRng(rng)&&RGCT==='candles'){
    if(RGGRAN==='4h'||!RGCAND||!RGCAND.length)return {h:closes.slice(),l:closes.slice()};
    cut=RGCAND[0].t;gran=RGGRAN;
  }else{
    var s=series();if(!s.length)return {h:closes.slice(),l:closes.slice()};
    cut=Date.parse(s[0][0]+'T00:00:00Z');
  }
  var bars=aggDailyCandles(src.filter(function(q){return q.t<cut;}),gran).slice(-250);
  if(bars.length<19)return {h:closes.slice(),l:closes.slice()};
  var h=bars.map(function(q){return q.h;}),l=bars.map(function(q){return q.l;});
  if(h.length>closes.length){h=h.slice(-closes.length);l=l.slice(-closes.length);}
  while(h.length<closes.length){h.unshift(closes[closes.length-h.length-1]);l.unshift(closes[closes.length-l.length-1]);}
  return {h:h,l:l};
}
var TAW_HL={};
function taWarmFetchHL(kind,cb){
  if(kind==='candles-range-4h'){
    if(tawThrottled('hl:'+kind)){cb({h:[],l:[]});return;}
    fetchHourlyWarm().then(function(hourly){
      var cut=(RGCAND&&RGCAND.length)?RGCAND[0].t:Date.now()-7*864e5;
      var bars=agg4hWarm(hourly).filter(function(b){return b.end<=cut;}).slice(-250);
      cb({h:bars.map(function(b){return b.h;}),l:bars.map(function(b){return b.l;})});
    }).catch(function(){TAW_FAIL_AT['hl:'+kind]=Date.now();cb({h:[],l:[]});});
    return;
  }
  if(tawThrottled('hl:'+kind)){cb({h:[],l:[]});return;}
  var e=TAW_HL[kind];
  if(e&&e.done){cb(e.v);return;}
  if(e){e.cbs.push(cb);return;}
  e=TAW_HL[kind]={cbs:[cb]};
  var finish=function(v){
    if(!v||!v.h||!v.h.length){TAW_FAIL_AT['hl:'+kind]=Date.now();delete TAW_HL[kind];e.cbs.forEach(function(f){try{f({h:[],l:[]});}catch(_){}});return;}
    TAW_HL[kind]={done:true,v:v};e.cbs.forEach(function(f){try{f(TAW_HL[kind].v);}catch(_){}});
  };
  if(kind==='1d-line'){
    var now=Date.now(),s=new Date(now-96*3600*1000).toISOString(),en=new Date(now-24*3600*1000).toISOString();
    tf8('https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=900&start='+s+'&end='+en,{cache:'no-store'})
      .then(function(r){if(!r.ok)throw new Error(r.status);return r.json();})
      .then(function(j){
        if(!Array.isArray(j))throw new Error('bad candles');
        var pts=j.map(function(c){return {t:c[0]*1000,h:c[2],l:c[1],c:c[4]};}).filter(function(p){return isFinite(p.c)&&p.c>0&&isFinite(p.h)&&isFinite(p.l);}).sort(function(a,b){return a.t-b.t;});
        finish({h:pts.map(function(p){return p.h;}),l:pts.map(function(p){return p.l;})});
      }).catch(function(){finish({h:[],l:[]});});
    return;
  }
  fetchHourlyWarm().then(function(hourly){
    var cut=Date.now()-24*3600*1000;
    var bars;
    if(kind==='candles-1d-1h')bars=hourly.filter(function(b){return b.t+3600000<=cut;}).slice(-250);
    else bars=agg4hWarm(hourly).filter(function(b){return b.end<=cut;}).slice(-250);
    finish({h:bars.map(function(b){return b.h;}),l:bars.map(function(b){return b.l;})});
  }).catch(function(){finish({h:[],l:[]});});
}
function syncTypePill(){
  var b=$('taTyp');if(!b)return;
  var lab,dis=false;
  /* Job 11 (22 Nov 2026): Max is no longer Line-only — candles
     arrived there, so the pill works like any other range. */
  if(rng==='1D'){lab=CT==='line'?'Line':(CT==='1h'?'1H candles':'4H candles');}
  else if(RGCT!=='candles'){lab='Line';}
  else{lab=RGGRAN==='4h'?'4H candles':(RGGRAN==='daily'?'Candles \u00b7 Daily':RGGRAN==='weekly'?'Candles \u00b7 Weekly':RGGRAN==='yearly'?'Candles \u00b7 Yearly':'Candles \u00b7 Monthly');}
  var s=b.querySelector('span');if(s)s.textContent=lab;
  b.disabled=dis;b.setAttribute('aria-disabled',dis?'true':'false');
  b.setAttribute('aria-label','Chart type: '+lab);
}
var taLoaded=false;
function loadTA(){
  if(taLoaded)return;taLoaded=true;
  try{
    var l=document.createElement('link');l.rel='stylesheet';l.href=U('../css/btcchart-ta.css?v=ta25');document.head.appendChild(l);
    var s=document.createElement('script');s.src=U('btcchart-ta.js?v=ta38');    s.onload=function(){try{if(window.__BTTA&&window.__BTTA.init)window.__BTTA.init(window.__BCTA);}catch(e){}};
    s.onerror=function(){taLoaded=false;};
    document.head.appendChild(s);
  }catch(e){taLoaded=false;}
}

var shareLoaded=false,shareP=null,shareApplied=false;
function loadShare(){
  if(window.PSChartShare)return Promise.resolve(window.PSChartShare);
  if(shareP)return shareP;
  shareP=new Promise(function(ok,no){
    var sc=document.createElement('script');
    sc.src=U('ps-share-chart.js?v=sh7');
    sc.onload=function(){ok(window.PSChartShare);};
    sc.onerror=function(){shareP=null;no(new Error('share'));};
    document.head.appendChild(sc);
  });
  return shareP;
}
function shareTa(){
  try{return (window.__BTTA&&window.__BTTA.shareState)?window.__BTTA.shareState():null;}catch(e){return null;}
}
function shareParams(){
  var p={};
  if(rng!=='1D')p.r=rng;
  if(rng==='1D'){if(CT!=='line')p.t=CT;}
  else if(RGCT==='candles'){p.t='candles';if(RGGRAN!==defaultGran(rng))p.g=RGGRAN;}
  if(LOG)p.log='1';
  var cmp=[];if(SHOWSPX)cmp.push('spx');if(SHOWGLD)cmp.push('gld');if(SHOWMSTR)cmp.push('mstr');
  if(cmp.length)p.cmp=cmp.join(',');
  if(FLOOR_ON)p.floor='1';
  if(MA200_ON)p.ma200='1';
  var ta=shareTa();
  if(ta){
    if(ta.tl)p.tl='1';
    if(ta.bb)p.bb='1';
    if(ta.mab)p.mab='1';
    if(ta.dc)p.dc='1';
    if(ta.rsi)p.rsi='1';
    if(ta.ma&&ta.ma.length)p.ma=ta.ma.join(',');
  }
  return p;
}
function sharePills(){
  var out=[rng];
  if(rng==='1D')out.push(CT==='line'?'Line':CT.toUpperCase()+' candles');
  else out.push(RGCT==='candles'?('Candles · '+RGGRAN):'Line');
  if(LOG)out.push('Log');
  if(SHOWSPX)out.push('S&P 500');
  if(SHOWGLD)out.push('Gold');
  if(SHOWMSTR)out.push('MSTR');
  if(FLOOR_ON)out.push('Trend support');
  if(MA200_ON)out.push('200W MA');
  var ta=shareTa();
  if(ta){
    if(ta.tl)out.push('Trendlines');
    if(ta.bb)out.push('Bollinger');
    if(ta.mab)out.push('MA Bands');
    if(ta.dc)out.push('Donchian');
    (ta.ma||[]).forEach(function(k){out.push(k.replace(/^(sma|ema)/,function(m){return m.toUpperCase()+' ';}));});
    if(ta.rsi)out.push('RSI 14');
  }
  return out;
}
function applyShareView(params){
  var SH=window.PSChartShare;if(!SH||!params)return;
  var r=SH.pick(params,'r',RANGES.concat(['2022','2023','2024','2025','2026']),'1D');
  rng=r;
  var t=SH.pick(params,'t',['line','1h','4h','candles'],'line');
  if(rng==='1D'){CT=(t==='1h'||t==='4h')?t:'line';if(CT!=='line')last1DCT=CT;}
  else{
    RGCT=(t==='candles')?'candles':'line';
    RGGRAN=SH.pick(params,'g',['4h','daily','weekly','monthly','yearly'],defaultGran(rng));
    if(isCandleRng(rng))RGSEEN[rng]=true;
  }
  LOG=SH.flag(params,'log');
  var cmp=SH.pickList(params,'cmp',['spx','gld','mstr'],[]);
  SHOWSPX=cmp.indexOf('spx')>=0;SHOWGLD=cmp.indexOf('gld')>=0;SHOWMSTR=cmp.indexOf('mstr')>=0;
  FLOOR_ON=SH.flag(params,'floor');
  MA200_ON=SH.flag(params,'ma200');
  shareApplied=true;
  saveView();clearCandState();clearPriceLine();zoomReset();
  var taTry=function(n){
    if(window.__BTTA&&window.__BTTA.applyShare){
      window.__BTTA.applyShare({
        tl:SH.flag(params,'tl'),bb:SH.flag(params,'bb'),mab:SH.flag(params,'mab'),dc:SH.flag(params,'dc'),rsi:SH.flag(params,'rsi'),
        ma:SH.pickList(params,'ma',['sma20','sma50','sma200','ema20','ema50','ema200'],[])
      });
      draw();
    }else if(n>0){setTimeout(function(){taTry(n-1);},300);}
  };
  taTry(20);
  draw();
}
function initShare(){
  if(shareLoaded||!document.head)return;shareLoaded=true;
  loadShare().then(function(SH){
    if(!SH)return;
    if(INLINE){var shareHost=$('bcShareHost'),shareRow=$('bcRow2');if(shareHost&&shareRow)shareRow.appendChild(shareHost);}
    SH.attach({
      chipParent:$('bcShareHost'),
      sheetAfter:$('taRsi'),
      label:'Share this BTC chart',
      title:function(){return 'Bitcoin · BTC/'+CUR.code;},
      price:function(){return live.usd!=null?fmt(live.usd):'';},
      sub:function(){var rr=$('bcRr'),m=rr&&rr.textContent.match(/BTC ([+-][\d,.]+%)/);if(m)return rng+' \u00b7 BTC '+m[1];if(rng==='1D'&&typeof live.chg==='number')return '1D \u00b7 BTC '+((live.chg>=0?'+':'')+live.chg.toFixed(1)+'% 24h');try{var d=series();if(d.length>1&&d[0][1]>0){var pc=(d[d.length-1][1]/d[0][1]-1)*100;return rng+' \u00b7 BTC '+((pc>=0?'+':'')+pc.toFixed(2)+'%');}}catch(e){}return rng;},
      pills:sharePills,
      canvases:function(){
        var out=[$('bcC')];
        var rsi=$('taRsi');
        if(rsi&&!rsi.hidden){var rc=rsi.querySelector('canvas');if(rc)out.push(rc);}
        return out;
      },
      link:function(){return SH.linkFor('btc',shareParams());}
    });
    var shared=SH.decode(location.hash);
    if(shared&&shared.surface==='btc')applyShareView(shared.params);
    window.addEventListener('hashchange',function(){
      var next=SH.decode(location.hash);
      if(next&&next.surface==='btc')applyShareView(next.params);
    });
  }).catch(function(){shareLoaded=false;});
}
function build(){dim=document.createElement('div');dim.className='bc-dim';dim.hidden=true;
  dlg=document.createElement('div');dlg.className=INLINE?'bc-w bc-inline':'bc-w';dlg.hidden=true;if(!INLINE){dlg.setAttribute('role','dialog');dlg.setAttribute('aria-modal','true');dlg.setAttribute('aria-labelledby','bcTitle');}
  dlg.innerHTML='<div class="bc-grab" aria-hidden="true"></div><div class="bc-h"><div><span class="lp-lab" id="bcTitle"><span class="lp-dot" aria-hidden="true"></span>Live BTC · BTC/'+CUR.code+'</span><div class="bc-px"><span id="bcPx">—</span><span id="bcChg" class="hdr-chg"></span></div><div class="bc-rr" id="bcRr"></div></div><span style="display:flex;gap:8px;align-items:flex-start"><span id="bcShareHost"></span><button type="button" class="bc-x" id="bcX" aria-label="Close BTC chart">✕</button></span></div>'
   +'<div class="bc-rg" id="bcRg"><div class="bc-rgs" id="bcRgs" role="group" aria-label="Chart range">'+rangePillsHTML()+'</div><div class="bc-more-menu" id="bcMoreMenu" hidden></div><span class="bc-rg-hint" id="bcRgHint" aria-hidden="true">\u2190 Swipe for longer ranges</span><span class="bc-sc" id="bcSc" role="group" aria-label="Scale"><button type="button" data-s="lin">Linear</button><button type="button" data-s="log">Log</button></span></div>'
   +'<div class="bc-row2" id="bcRow2"><div class="bc-lg" id="bcLg"><span class="bc-k bc-k-btc"><i aria-hidden="true"></i>BTC</span><button type="button" class="bc-k bc-k-spx" id="bcSpx" aria-pressed="false"><i aria-hidden="true"></i><span id="bcSpxT">+ S&amp;P 500</span></button><button type="button" class="bc-k bc-k-spx bc-k-gld" id="bcGld" aria-pressed="false"><i aria-hidden="true"></i><span id="bcGldT">+ Gold</span></button><button type="button" class="bc-k bc-k-spx bc-k-mstr" id="bcMstr" aria-pressed="false"><i aria-hidden="true"></i><span id="bcMstrT">+ MSTR</span></button><button type="button" class="bc-k" id="bcFloor" aria-pressed="true" style="display:none"><i aria-hidden="true"></i><span id="bcFloorT">Trend support (weekly closes) ✕</span></button><button type="button" class="bc-k" id="bcMA200" aria-pressed="true" style="display:none"><i aria-hidden="true"></i><span id="bcMA200T">200W MA ✕</span></button></div><button type="button" class="ta-typ" id="taTyp" aria-haspopup="true" aria-expanded="false" aria-label="Chart type: Line"><span>Line</span><svg viewBox="0 0 10 10" aria-hidden="true"><path d="M2 3.5l3 3 3-3" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg></button><button type="button" class="ta-pill" id="taPill" aria-haspopup="dialog" aria-expanded="false" aria-label="Technical analysis"><span>TA</span><svg viewBox="0 0 10 10" aria-hidden="true"><path d="M2 3.5l3 3 3-3" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg></button></div><div class="bc-ct" id="bcCt" role="group" aria-label="1D chart type" style="display:none"><span class="bc-ct-lab">Chart</span><button type="button" data-ct="line">Line</button><button type="button" data-ct="1h">1H</button><button type="button" data-ct="4h">4H</button></div>'   +'<div class="bc-ct" id="bcCg" role="group" aria-label="Range chart type" style="display:none"><span class="bc-ct-lab">Chart</span><button type="button" data-cg="line">Line</button><button type="button" data-cg="candles">Candles</button><span class="bc-ct-lab" id="bcCgGranLab" style="display:none">Size</span><button type="button" data-cggran="4h" style="display:none">4H</button><button type="button" data-cggran="daily" style="display:none">Daily</button><button type="button" data-cggran="weekly" style="display:none">Weekly</button><button type="button" data-cggran="monthly" style="display:none">Monthly</button><button type="button" data-cggran="yearly" style="display:none">Yearly</button></div>'
   +'<div class="bc-box"><canvas id="bcC" aria-label="BTC price chart" role="img"></canvas></div><div class="ta-rsi" id="taRsi" hidden><button type="button" class="ta-rsi-t" aria-expanded="true">RSI 14 <b>—</b><svg viewBox="0 0 10 10" aria-hidden="true"><path d="M2 3.5l3 3 3-3" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg></button><canvas></canvas></div><div class="bc-nt" id="bcNt"></div><a class="bc-cl" href="'+U('../../clock/index.html')+'">Live BTC chart →</a><a class="bc-cl" href="'+U('../../screener.html')+'">The Desk →</a>';
  if(INLINE)INLINEHOST.appendChild(dlg);else{document.body.appendChild(dim);document.body.appendChild(dlg);}
  /* Pinch-to-zoom controls: − / + / Reset + a zoom readout, top-right of
     the chart box, visible only while zoomed (syncZoomButtons). The box
     is made position:relative here (the candle pill already does this
     lazily on first select). Buttons are real buttons, so the popover
     click handler's closest('canvas,button,a') exclusion keeps them
     from dismissing the candle pill. */
  var zbox=dlg.querySelector('.bc-box');
  if(zbox){
    zbox.style.position='relative';
    var zb=document.createElement('div');zb.id='bcZoom';
    zb.style.cssText='display:none;position:absolute;top:8px;right:8px;z-index:6;align-items:center;gap:6px;background:'+psC('rgba(7,11,24,.82)','rgba(255,255,255,.88)')+';border:1px solid '+psC('rgba(148,163,184,.35)','#cbd5e1')+';border-radius:999px;padding:3px 4px;';
    zb.innerHTML='<span id="bcZoomRo" style="font:11px Inter,sans-serif;color:'+psC('#9aa6bc','#475569')+';padding:0 4px;white-space:nowrap;"></span><button type="button" id="bcZoomOut" aria-label="Zoom out" style="width:28px;height:28px;border-radius:50%;border:1px solid '+psC('rgba(148,163,184,.4)','#cbd5e1')+';background:transparent;color:'+psC('#e8eef7','#0f172a')+';font:16px/28px Inter,sans-serif;cursor:pointer;padding:0;">−</button><button type="button" id="bcZoomIn" aria-label="Zoom in" style="width:28px;height:28px;border-radius:50%;border:1px solid '+psC('rgba(148,163,184,.4)','#cbd5e1')+';background:transparent;color:'+psC('#e8eef7','#0f172a')+';font:16px/28px Inter,sans-serif;cursor:pointer;padding:0;">+</button><button type="button" id="bcZoomReset" aria-label="Reset zoom" style="height:28px;border-radius:999px;border:1px solid '+psC('rgba(148,163,184,.4)','#cbd5e1')+';background:transparent;color:'+psC('#e8eef7','#0f172a')+';font:12px Inter,sans-serif;cursor:pointer;padding:0 10px;">Reset</button>';
    zbox.appendChild(zb);
    $('bcZoomIn').addEventListener('click',function(){if(!zoomActiveView()||!ZOOMGEOM)return;zoomAroundCentre(ZOOMGEOM.n,(ZOOMGEOM.z0+ZOOMGEOM.z1)/2,1.5);clearZoomSelection();redrawZoom();});
    $('bcZoomOut').addEventListener('click',function(){if(!zoomActiveView()||!ZOOMGEOM)return;zoomAroundCentre(ZOOMGEOM.n,(ZOOMGEOM.z0+ZOOMGEOM.z1)/2,1/1.5);clearZoomSelection();redrawZoom();});
    $('bcZoomReset').addEventListener('click',function(){if(!zoomActiveView())return;zoomReset();clearZoomSelection();clearPriceLine();redrawZoom();});
  }
  /* Secret link, 4 Nov 2026: double-clicking anywhere on the Bitcoin price
     in this popover opens the block clock page in a new tab. No visible
     link or hint anywhere on the site points to it; the clock page itself
     is not linked from any header, footer, or nav. */
  var pxEl=dlg.querySelector('.bc-px');
  /* V2: on the clock page itself the double-click would open the clock from
     the clock, so it is skipped in inline mode. */
  if(pxEl&&!INLINE)pxEl.addEventListener('dblclick',function(e){e.preventDefault();window.open(U('../../clock/index.html'),'_blank','noopener');});
  dim.addEventListener('click',close);
  /* Price line: compare / chart-type / candle-size changes clear the
     marker (the axis it was read against is going away). Floor/MA
     toggles keep it — the chip overlaps their static tags by design. */
  $('bcSpx').addEventListener('click',function(){SHOWSPX=!SHOWSPX;clearPriceLine();draw();});$('bcGld').addEventListener('click',function(){SHOWGLD=!SHOWGLD;clearPriceLine();draw();});$('bcMstr').addEventListener('click',function(){SHOWMSTR=!SHOWMSTR;clearPriceLine();draw();});$('bcFloor').addEventListener('click',function(){FLOOR_ON=!FLOOR_ON;draw();});$('bcMA200').addEventListener('click',function(){MA200_ON=!MA200_ON;draw();});$('bcCt').addEventListener('click',function(e){var b=e.target.closest('[data-ct]');if(!b)return;CT=b.dataset.ct;if(CT==='1h'||CT==='4h')last1DCT=CT;saveView();clearPriceLine();zoomReset();draw();});  $('bcCg').addEventListener('click',function(e){var b=e.target.closest('[data-cg]');if(b){RGCT=b.dataset.cg;saveView();/* SHOULD 4: re-picking Candles is an explicit retry — clear the 5-minute candle-failure flags so the fetch runs again at once. */if(b.dataset.cg==='candles'){CBEXT_ERR=false;CB4H_ERR=false;}clearPriceLine();zoomReset();draw();return;}var g=e.target.closest('[data-cggran]');if(g){RGGRAN=g.dataset.cggran;saveView();clearPriceLine();zoomReset();draw();}});
  $('bcX').addEventListener('click',close);
  /* Tapping a non-interactive part of the popover (header, note, gaps) dismisses
     the candle pill — a way out of candle-select without closing the graph.
     Canvas taps, buttons and links are excluded: the canvas has its own handler,
     buttons/links do their own thing, and the pill ✕ stops propagation. */
  dlg.addEventListener('click',function(e){
    if(e.target.closest('canvas,button,a'))return;
    clearPriceLine(); /* outside tap clears the marker in either view */
    if(candViewActive())dismissCandInfo();
    else if(lineDrawn){lineHover=-1;redrawNativeLine();}
  });
  $('bcRg').addEventListener('click',function(e){var b=e.target.closest('button');if(!b)return;if(b.dataset.more){toggleMoreMenu();return;}if(b.dataset.r){closeMoreMenu();
    /* Item 17: a range switch keeps the chart type — a candle viewer stays
       in candles, a line viewer stays in line, both ways. Must-fix
       (27 Nov 2026): the carry test is candViewActive(), the actually
       active view — the leftover RGCT/CT memory must NOT carry the type,
       or 1D Line opens the next range in candles. A trip through a
       no-candle range (5Y/10Y/Max) is a line view, so switching back
       does not restore candles. The line branch below also clears RGCT
       on a candle range: without that the leftover RGCT='candles' would
       still route draw() to candles even with the carry test fixed.
       On landing in candles the new range opens on its FINEST candle
       size (1W 4H, 1M/3M/6M/YTD Daily, 1Y Weekly); 1D keeps its own
       size via the wasGran carry below (4H from a 4H range, else the
       last 1D size). RGSEEN is
       marked so drawRange's first-visit rule does not clobber that with
       the coarsest default. The existing data-failure fallback to line
       (fallback() in drawRange) is untouched. */
    var wasCandles=candViewActive(),wasGran=RGGRAN;
    var oldRng=rng;
    clearPriceLine(); /* range change clears the marker */
    rng=b.dataset.r;FALLBACK_NOTE='';FALLBACK_RNG='';if(!/^(5Y|10Y|Max)$/.test(rng))LOG=false;
    syncMoreMenu();
    /* Re-clicking the range already shown changes nothing (a redundant
       1D click must not reset a 4H view to 1H). */
    if(b.dataset.r===oldRng){saveView();zoomReset();draw();return;}
    /* Pinch-to-zoom: a range click resets the zoom — a re-click of the
       range already shown is the "show me this range" gesture, so it
       resets too (the harness checks this). The log/lin toggle below
       keeps the zoom: same data, different axis. */
    zoomReset();
    if(wasCandles){
      /* Must-fix (28 Nov 2026, Grok Bot re-check of the cleanup rebase):
         landing on 1D from candles keeps the 1D size — it is NOT reset to
         1H. When CT is still 'line' (the 1D size was never set, e.g. the
         viewer came from 1D Line), the previous range's size carries over:
         4H when the range was on 4H (wasGran carry), else the last 1D
         size (last1DCT, 1H by default). A kept 1D size ('1h'/'4h') is
         never reset, so 1D Candles -> 1W -> 1D comes back on the original
         1H. The old code forced CT='1h' here, which dropped a 1W 4H view
         to 1H on the way back to 1D. */
      if(rng==='1D'){if(CT==='line')CT=(wasGran==='4h')?'4h':last1DCT;}
      else if(isCandleRng(rng)){RGCT='candles';RGGRAN=finestGran(rng);RGSEEN[rng]=true;}
      /* 5Y/10Y/Max: no candles — draw() routes to line. RGCT/CT are left
         alone here (they belong to the range/1D views), but the next
         switch re-tests candViewActive(), so the 5Y line view itself
         never restores candles (must-fix, 27 Nov 2026). */
    }else{
      /* Line view stays line both ways: landing on 1D from a line view
         resets CT to 'line', so a kept 1D candle size cannot restore
         candles after a trip through a line view (1D Candles -> 1W Line
         -> 1D, or 1D Candles -> 5Y/10Y/Max -> 1D). This is main's rule
         (else if(!wasCandles)CT='line'); without it the Item-17 comment
         above ("a trip through a no-candle range ... does not restore
         candles") would not hold. */
      if(rng==='1D')CT='line';
      if(isCandleRng(rng)){RGCT='line';}
      RGGRAN=defaultGran(rng);
    }
  }else if(b.dataset.s){LOG=b.dataset.s==='log';clearPriceLine();}saveView();draw();});
  document.addEventListener('keydown',function(e){if(INLINE||dlg.hidden)return;if(e.key==='Escape'){var m=$('bcMoreMenu');if(m&&!m.hidden){e.preventDefault();closeMoreMenu();return;}var sh=dlg.querySelector('.ps-share-sheet');if(sh&&!sh.hidden){e.preventDefault();sh.hidden=true;var sc=dlg.querySelector('.ps-share-chip');if(sc)sc.setAttribute('aria-expanded','false');return;}e.preventDefault();close();}
    if(e.key==='Tab'){var f=[].slice.call(dlg.querySelectorAll('button,a[href]'));var a=f[0],z=f[f.length-1];if(e.shiftKey&&document.activeElement===a){e.preventDefault();z.focus();}else if(!e.shiftKey&&document.activeElement===z){e.preventDefault();a.focus();}}});
  var y0=null;dlg.addEventListener('touchstart',function(e){y0=(dlg.classList.contains('sheet')&&dlg.scrollTop<=0&&!e.target.closest('canvas'))?e.touches[0].clientY:null;},{passive:true});
  dlg.addEventListener('touchend',function(e){if(y0!=null&&e.changedTouches[0].clientY-y0>80)close();y0=null;},{passive:true});
  window.addEventListener('resize',function(){closeMoreMenu();if(!dlg.hidden){dlg.classList.remove('bc-morph');dlg.style.transform='';dlg.style.borderRadius='';place();syncRgHint();if(candViewActive())redrawCandles();nativeResize();}});$('bcRgs').addEventListener('scroll',function(){closeMoreMenu();syncRgHint();},{passive:true});
  /* The More menu is position:fixed, so a click anywhere outside the
     range row closes it (a click inside the row is handled by the
     row's own listener). */
  document.addEventListener('click',function(e){var m=$('bcMoreMenu');if(m&&!m.hidden&&!e.target.closest('#bcRg'))closeMoreMenu();});
  loadTA();initShare();}
function place(){if(INLINE)return;var ph=isPhone();dlg.classList.toggle('sheet',ph);dlg.classList.toggle('pop',!ph);dlg.querySelector('.bc-grab').style.display=ph?'':'none';
  if(ph){dlg.style.top=dlg.style.left='';}else{var r=pill.getBoundingClientRect(),isLand=window.innerWidth>window.innerHeight,shortLand=isLand&&window.innerHeight<500,wide=isLand&&(window.innerWidth>=900||window.innerHeight<500),wCap=wide?900:640,w=Math.min(wCap,window.innerWidth-32);
  /* Short landscape (iPhone landscape, viewport <500px tall, 8 Nov 2026,
     round 3): the popover goes full width and docks to the top of the
     viewport (12px) instead of anchoring below the pill, so the wide
     chart fits without scrolling. The width cap (900px) matches the CSS:
     wide when landscape and (width>=900 or height<500). */
  if(shortLand){dlg.style.top='12px';dlg.style.left=Math.max(16,(window.innerWidth-w)/2)+'px';}
  else{/* S2-1 (16 Dec 2026): clamp the top so the popover never runs
     past the viewport bottom — anchored under the pill at an 800px
     viewport it bottomed at 815px (844px on 5Y with RSI on), cutting
     the RSI strip / note off-screen. Content taller than the
     viewport still scrolls inside (max-height + overflow in nav.css);
     the clamp only moves the box up, never below the pill anchor. */
    var _top=r.bottom+10,_maxTop=Math.max(12,window.innerHeight-12-dlg.offsetHeight);
    dlg.style.top=Math.min(_top,_maxTop)+'px';dlg.style.left=Math.max(16,Math.min(r.left-20,window.innerWidth-w-16))+'px';}}}
function head(){$('bcPx').textContent=live.usd!=null?fmt(live.usd):'—';var c=$('bcChg');c.textContent=typeof live.chg==='number'?(live.chg>=0?'+':'')+live.chg.toFixed(1)+'% 24h':'';c.className='hdr-chg '+(live.chg>=0?'up':'down');
  /* SHOULD 2: show the price age; a price older than two missed polls
     reads STALE and dims, and the pill dot goes grey (markStale in the
     loader). No stamp, no age claim — a price with no live.at is never
     presented as fresh. */
  var px=$('bcPx');
  if(live.usd!=null&&live.at!=null){var st=LiveFresh.isStale(live.at,Date.now());c.textContent+=(st?' · STALE · ':' · ')+LiveFresh.ageText(live.at,Date.now());if(px)px.style.opacity=st?'0.55':'';}
  else if(px)px.style.opacity='';}
/* Review fix (Dec 9): the YTD window is the data year's (dataYear(), the
   last SHIPPED close — the same year the pill names), not the year of
   the wall-clock live point. On 1 Jan UTC the live point is already the
   new year while the shipped data and the pill still say the old year;
   the window ends 31 Dec of the data year so the pill and line agree. */
function series(){var d=DATA.slice(),today=new Date().toISOString().slice(0,10);
  if(live.usd!=null){if(d.length&&d[d.length-1][0]>=today)d.pop();d.push([today,live.usd]);}
  var last=new Date(d[d.length-1][0]+'T00:00:00Z'),st,en=null;
  if(rng==='Max')st='0000';else if(rng==='YTD'){var dy=dataYear()?+dataYear():last.getUTCFullYear();st=(dy-1)+'-12-31';en=dy+'-12-31';}else if(isYearRng(rng)){st=(+rng-1)+'-12-31';en=rng+'-12-31';}else st=new Date(last-DAYS[rng]*864e5).toISOString().slice(0,10);
  return d.filter(function(p){return p[0]>=st&&(en===null||p[0]<=en);});}
/* BTC chart fixes (28 Nov 2026, SHOULD 3): a DATA failure is a dead
   end no longer — the range line view shows a retry instead of a blank
   "Loading…" that never resolves. Re-picking retries the load; a later
   draw picks DATA up when it lands. */
function showDataError(){
  var rr=$('bcRr');if(!rr)return;
  rr.innerHTML='Chart data unavailable right now. <button type="button" id="bcRetry" style="margin-left:6px;font:inherit;color:#22d3ee;background:transparent;border:0;text-decoration:underline;cursor:pointer;padding:0">try again</button>';
  var b=$('bcRetry');if(b)b.onclick=function(){dataFailed=false;rr.textContent='Loading chart data…';getData().then(function(){if(dlg&&!dlg.hidden)draw();}).catch(function(){if(dlg&&!dlg.hidden)draw();});};
}
/* BTC chart fixes (28 Nov 2026, SHOULD 5): refresh DATA once after the
   UTC day rolls, so a chart left open past 7 PM ET picks up the
   completed day on line views (the candle sets already had rollRefetch;
   the line series never re-fetched DATA). Throttled to one attempt per
   10 minutes; a failed refresh keeps the old DATA and retries later. */
var DATA_REFRESH_AT=0,dataRefreshP=false;
function maybeRefreshData(){
  if(!DATA||!DATA.length||dataRefreshP)return;
  var now=Date.now();
  if(now-DATA_REFRESH_AT<10*60*1000)return;
  if(!DataRollover.needsRefresh(DATA_AT_ISO,DATA[DATA.length-1][0],now))return;
  DATA_REFRESH_AT=now;dataRefreshP=true;dataP=null;
  getData().then(function(){dataRefreshP=false;if(dlg&&!dlg.hidden)draw();}).catch(function(){dataRefreshP=false;});
}
function drawDaily(){ensureCompare();if(!DATA){if(dataFailed)showDataError();else $('bcRr').textContent='Loading chart data…';return;}clearCandState();lineDrawn=false;lineHover=-1;linePts=null;lineGeom=null;head();var _cg=$('bcCg');if(_cg)syncCg();
var d=series(),big=/^(5Y|10Y|Max)$/.test(rng),hasLive=live.usd!=null,stalePx=live.usd!=null&&LiveFresh.isStale(live.at,Date.now()),sxo=SHOWSPX&&SPXK.length>0,gxo=SHOWGLD&&GOLDK.length>0,mxo=SHOWMSTR&&MSTRK.length>0,sx=sxo||gxo||mxo;
  /* Skunkworks floor + 200W MA: the toggles show on 5Y/10Y (line and
     candles), never with a comparison on (a price floor means nothing
     on an indexed % chart). The lines draw once the fixtures load; a
     later draw picks them up. Shared hook: syncLtlChips. */
  var flShow=ltlShow()&&!sx;
  syncLtlChips(flShow);
  [].forEach.call($('bcRg').querySelectorAll('[data-r]'),function(b){b.classList.toggle('on',b.dataset.r===rng);b.setAttribute('aria-pressed',b.dataset.r===rng);});
  var onb=$('bcRgs').querySelector('.on'),rs=$('bcRgs');if(onb&&rs.scrollWidth>rs.clientWidth){var L=onb.offsetLeft-rs.offsetLeft,R=L+onb.offsetWidth;if(L<rs.scrollLeft+16||R>rs.scrollLeft+rs.clientWidth-16)rs.scrollTo({left:Math.max(0,L-(rs.clientWidth-onb.offsetWidth)/2),behavior:'smooth'});}
  $('bcSc').style.display=big?'':'none';
  var mb=$('bcMstr');if(mb){var mxo2=SHOWMSTR&&MSTRK.length>0;mb.setAttribute('aria-pressed',mxo2?'true':'false');mb.classList.toggle('off',!mxo2);$('bcMstrT').textContent=mxo2?'MSTR ✕':'+ MSTR';mb.setAttribute('aria-label',mxo2?'Hide MSTR':'Show MSTR');}
  var sb=$('bcSpx');sb.setAttribute('aria-pressed',sxo?'true':'false');sb.classList.toggle('off',!sxo);$('bcSpxT').textContent=sxo?'S&P 500 ✕':'+ S&P 500';sb.setAttribute('aria-label',sxo?'Hide S&P 500':'Show S&P 500');
  var gb=$('bcGld');gb.setAttribute('aria-pressed',gxo?'true':'false');gb.classList.toggle('off',!gxo);$('bcGldT').textContent=gxo?'Gold ✕':'+ Gold';gb.setAttribute('aria-label',gxo?'Hide Gold':'Show Gold');
  var n=d.length,a=d[0][1],b=d[n-1][1],pc=(b/a-1)*100,pa=a<1?curSym()+curVal(a).toFixed(2):fmt(a),fp=function(x){return (x>=0?'+':'')+(Math.abs(x)>=1e4?Math.round(x).toLocaleString('en-US'):x.toFixed(2))+'%';}; /* item 9: 2 decimals, same as the candle header */
  var S=sxo?d.map(function(p){return spxOn(p[0]);}):null,s0=S&&S[0];if(S&&!s0){var k0=S.findIndex(function(v){return v!=null;});s0=k0>=0?S[k0]:null;}
  var spc=S&&s0?(S[n-1]/s0-1)*100:null;
  var G=gxo?d.map(function(p){return gldOn(p[0]);}):null,g0=G&&G[0],gk0=0;if(G&&!g0){gk0=G.findIndex(function(v){return v!=null;});g0=gk0>=0?G[gk0]:null;}
  var gpc=G&&g0?(G[n-1]/g0-1)*100:null,gLate=G&&g0&&gk0>0?d[gk0][0]:null;
  var M=mxo?d.map(function(p){return mstrOn(p[0]);}):null,m0=M&&M[0];if(M&&!m0){var mk0=M.findIndex(function(v){return v!=null;});m0=mk0>=0?M[mk0]:null;}
  var mpc=M&&m0?(M[n-1]/m0-1)*100:null;
  /* Job 12: auto-log in compare mode when the rebased span is extreme
     (10Y/Max) — the BTC-only axis flattened the compared lines, so the
     chart switches to log scale and the scale buttons follow. The
     threshold is hi/lo > 50: Max is ~1.8M, 10Y ~180, nothing else
     exceeds it (5Y ~7, YTD ~3, 1Y ~2). LOG itself is untouched — the
     user's toggle is preserved for the BTC-only view and shorter
     ranges. When the data forces log, the Linear button is disabled:
     clicking it would be overridden by the data on the next draw, so
     it must not look clickable. */
  var effLog=LOG,_autoLog=false;
  if(sx){
    var _clo=Infinity,_chi=-Infinity;
    d.forEach(function(p,i){
      var rb=100*p[1]/a;if(rb<_clo)_clo=rb;if(rb>_chi)_chi=rb;
      if(S&&s0&&S[i]!=null){var _rs=100*S[i]/s0;if(_rs<_clo)_clo=_rs;if(_rs>_chi)_chi=_rs;}
      if(G&&g0&&G[i]!=null){var _rg=100*G[i]/g0;if(_rg<_clo)_clo=_rg;if(_rg>_chi)_chi=_rg;}
      if(M&&m0&&M[i]!=null){var _rm=100*M[i]/m0;if(_rm<_clo)_clo=_rm;if(_rm>_chi)_chi=_rm;}
    });
    if(isFinite(_clo)&&_clo>0&&isFinite(_chi)&&_chi/_clo>50){effLog=true;_autoLog=!LOG;}
  }
  [].forEach.call($('bcSc').children,function(b){var on=(b.dataset.s==='log')===effLog;b.classList.toggle('on',on);b.setAttribute('aria-pressed',on);if(b.dataset.s==='lin')b.disabled=_autoLog;});
  var maShow=flShow; /* 200W MA toggle: synced with the floor chip above */
  var _fb=(FALLBACK_NOTE&&FALLBACK_RNG===rng)?FALLBACK_NOTE:''; /* item 10: own-range fallback note only */
  $('bcRr').textContent=rng==='Max'?'Max · from '+humanDate(d[0][0])+' (close '+pa+')'+(_fb?' · '+_fb:''):rng+': BTC '+fp(pc)+(spc!=null?' · S&P 500 '+fp(spc):'')+(gpc!=null?' · Gold '+fp(gpc):'')+(mpc!=null?' · MSTR '+fp(mpc):'')+' · from '+d[0][0]+' (close '+pa+')'+cadTag()+(_fb?' · '+_fb:''); /* item 9: line % from first CLOSE, candle % from first OPEN */
  var _flNote=ltlNoteText(flShow,true,true); /* floor + MA note suffix (shared hook) */
  $('bcNt').textContent=(sx?((((sxo?1:0)+(gxo?1:0)+(mxo?1:0))>1)?'All lines':'Both lines')+': % change from the first close in range (BTC daily UTC closes incl. weekends'+(sxo?'; S&P 500 ^GSPC session closes':'')+(gxo?'; Gold GC=F futures session closes':'')+(mxo?'; MSTR session closes':'')+', carried over weekends/holidays). '+(gLate?'Gold data starts '+gLate+'. ':''):'Daily closes (UTC day, weekends included)'+(hasLive?'; ':'. '))+(hasLive?(stalePx?'last point is the last known price (stale, '+LiveFresh.ageText(live.at,Date.now())+').':(sx?'Last BTC point is the live price.':'last point is the live price.')):'')+(PROV?" Today's close is provisional until "+provCloseLabel()+".":'')+(effLog?' Log scale.':'')+(_fb?' '+_fb:'')+_flNote;
  syncLtlNoteClass(flShow);
  /* Native range line (Chart.js removed 20 Nov 2026; no fallback library). */
  /* Skunkworks floor + 200W MA: drawDailyNative also gets the floor and
     MA objects (or null) on 5Y/10Y with no comparison on. */
  var nativeOK=drawDailyNative(d,{sx:sx,S:S,G:G,M:M,s0:s0,g0:g0,m0:m0,hasLive:hasLive,log:effLog,floor:(FLOOR_ON&&/^(5Y|10Y)$/.test(rng)&&!sx)?FLOOR:null,ma:(MA200_ON&&/^(5Y|10Y)$/.test(rng)&&!sx)?MA200:null});lineDrawn=nativeOK;
  if(nativeOK)lineRetry=false;else lineFail();
  syncTypePill();}
/* ===== Stage 2 native line renderer — Step 2: 1D line (8 Nov 2026) =====
   draw1DNative implements the 1D intraday line natively (smooth curve,
   cyan gradient fill, axes, labels, live "Now" point, tap/hover tooltip).
   drawDailyNative implements the range daily line natively (Step 3).
   The native renderer replaces
   ONLY the two Chart.js line constructions (draw1D, drawDaily); everything
   else in this file stays. Design note (flags F1–F8):
   ~/workspace/ps-stage2-step1/design-note.md
   F5 — DPR: uncapped, matching the candle pattern in this file (the line
   and candle views share this canvas; a cap would make the line view
   blurrier than the candle view on a 3x phone).
   F6 — Colours: the hardcoded dark Chart.js values, not "improved".
   The native line is the only line renderer: Chart.js and its fallback were
   removed on 20 Nov 2026 (draw*Native returns false on any failure; the
   caller then runs lineFail() and a later resize retries the draw). */
var lineDrawn=false; /* F1: true while the native 1D line is on the canvas. */
var lastDrawKind=''; /* Item 14: kind of the last chart drawn ('line1d', 'daily', 'cand1d', 'range') — the view-switch fade fires only when the kind changes, never on hover redraws. */
function fadeCanvasIfKindChanged(c,kind){
  /* Item 14: the same 0.3s canvas fade the candle views already use, now
     applied when switching between line and candles — a quick crossfade
     instead of a hard cut. Guarded by the draw kind: hover redraws call
     the same draw functions with the same kind, and must NOT flicker. */
  if(lastDrawKind&&lastDrawKind!==kind){
    c.style.transition='opacity .3s ease';c.style.opacity='0';
    requestAnimationFrame(function(){c.style.opacity='1';});
  }
  lastDrawKind=kind;
}
var linePts=null; /* pts array last drawn by draw1DNative (tooltip + redraw). */
var lineHover=-1; /* index of the hovered/tapped point, -1 = none. */
var lineGeom=null; /* layout of the last native 1D draw (hit-testing + parity). */
var lineRetry=false; /* true after a failed native line draw: a resize or live tick retries it. */
/* F1: clear the line chart — clears the native line state. Call this
   before drawing candles (the line view is leaving the canvas). */
function clearLineChart(){lineRetry=false;lineDrawn=false;lineHover=-1;linePts=null;lineGeom=null;window.__BTC_LINE_LAYOUT=null;window.__BTC_LINE_HOVER=-1;cancelNativeResize();}
/* Failed native line draw (no fallback library): clear the line state but
   keep a pending retry so the next resize or live tick draws again.
   Stage 2 analytics (27 Nov 2026): report the failure once per lineFail
   call through the ps-err.js hook, guarded so a missing hook can never
   break the draw. The hook's own rate limit (5/load, 10 s apart) stops
   resize retries from flooding the Worker. */
function lineFail(){lineDrawn=false;lineHover=-1;linePts=null;lineGeom=null;window.__BTC_LINE_LAYOUT=null;window.__BTC_LINE_HOVER=-1;lineRetry=true;try{if(typeof window.__psErr==='function'){var d=null;try{d=window.__BTC_DRAWERR;}catch(_){}window.__psErr('lineFail',d&&d.msg?d.msg:'native line draw failed','btcchart-panel.js',0);}}catch(_){}}
/* F1: redraw the native line at the current size (Chart.js responsive:true
   replacement — flag F4). No-op unless the native line is showing or a
   failed line draw is waiting for a retry. */
function redrawLine(){if(lineDrawn||lineRetry)draw();}
/* Resize coalescing: iOS fires many resize events while the toolbar collapses
   during scroll; redraw at most once per animation frame. Teardown
   (clearLineChart) and close() cancel a pending frame. */
var nrRaf=0;
function cancelNativeResize(){if(nrRaf){if(window.cancelAnimationFrame)window.cancelAnimationFrame(nrRaf);else clearTimeout(nrRaf);nrRaf=0;}}
function nativeResize(){if(nrRaf)return;var f=function(){nrRaf=0;redrawLine();};nrRaf=window.requestAnimationFrame?window.requestAnimationFrame(f):setTimeout(f,16);}
/* Redraw the native line with the current hover state (tooltip show/hide).
   Dispatches on the layout kind: the 1D line or the range daily line.
   Guarded on lineDrawn so a scroll after a failed line draw cannot
   repaint a stale native line. */
function redrawNativeLine(){
  if(!lineDrawn||!lineGeom)return;
  if(lineGeom.kind==='daily'&&linePts&&linePts.d)drawDailyNative(linePts.d,linePts.cmp);
  else if(linePts&&linePts.cmp)draw1DNative(linePts.pts,linePts.cmp);
  else if(linePts)draw1DNative(linePts);
}

function chartNiceNum(x){
  /* Chart.js 4 niceNum (from the formerly vendored Chart.js build, function B): round to the
     nearest integer when within x/1000, then a 1/2/5/10 step at the decade
     below x (thresholds <=1 / <=2 / <=5). */
  var r=Math.round(x);
  if(Math.abs(x-r)<x/1e3)x=r;
  var p=Math.pow(10,Math.floor(Math.log10(x)));
  var s=x/p;
  return (s<=1?1:s<=2?2:s<=5?5:10)*p;
}
function nativeNiceTicks(min,max,plotH){
  /* Chart.js linear-scale tick generation, replicated exactly (formerly
     vendored Chart.js 4 build: getTickLimit + the buildTicks tick function).
     maxTicks = min(11, ceil(plotH/14.4)): 11 is Chart.js's default
     maxTicksLimit; computeTickLimit = ceil(plot height / tick-font
     lineHeight), the default 12px tick font at lineHeight 1.2 = 14.4px.
     The step is niceNum(span/(maxTicks-1)); if the tick count then
     exceeds maxTicks-1 intervals the step is recomputed as
     niceNum(count*step/(maxTicks-1)). Ticks run from
     floor(min/step)*step to ceil(max/step)*step, so the top tick covers
     the data max. (The old target-of-4 gave $1,000 steps on 1W and
     $2,000 on 1M where Chart.js uses $500 / $1,000 — Step 4 (a).) */
  if(!(max>min)){max=min+1;}
  var mt=Math.min(11,Math.ceil((plotH||320)/14.4));
  if(mt<2)mt=2;
  var g=mt-1,span=max-min,step=chartNiceNum(span/g);
  var k=Math.ceil(max/step)-Math.floor(min/step);
  if(k>g)step=chartNiceNum(k*step/g);
  var t0=Math.floor(min/step)*step,t1=Math.ceil(max/step)*step,out=[];
  for(var v=t0;v<=t1+step*0.01;v+=step)out.push(Math.round(v*1000)/1000);
  return out;
}
function nativeHeadroomTicks(ticks,loData,hiData){
  /* Job 12: guarantee at least half a tick step of headroom above the
     highest drawn value and below the lowest, so a peak (1D) or a
     comparison low (YTD MSTR) never sits on the plot edge or under the
     top tick label. Extends the axis by one nice tick per side when
     needed; the axis labels stay nice tick values. Returns the
     extended {lo,hi,ticks} or null when the headroom is already
     enough. loData/hiData are the pre-tick extremes (data + overlay
     + trendline expansions), so the guarantee covers everything drawn. */
  if(!ticks||ticks.length<2)return null;
  var step=ticks[1]-ticks[0];
  if(!(step>0))return null;
  var lo=ticks[0],hi=ticks[ticks.length-1],t=ticks.slice(),moved=false;
  if(hi-hiData<step/2){hi+=step;t.push(hi);moved=true;}
  if(loData-lo<step/2){lo-=step;t.unshift(lo);moved=true;}
  if(!moved)return null;
  return {lo:lo,hi:hi,ticks:t};
}
var LOG_SIG=[1,2,3,4,5,6,7,8,9,10,15,20];
function logGridCeil(v){
  /* Smallest Chart.js log-scale tick-grid value >= v (the wo grid:
     significands 1..10, 15, 20 per decade). The 15/20 of one decade spill
     into the next decade's range (15e4 = 150,000), so start a decade low. */
  if(!(v>0))return 1;
  var o=Math.floor(Math.log10(v))-1;
  for(var j=0;j<4;j++){
    var pw=Math.pow(10,o+j);
    for(var i=0;i<LOG_SIG.length;i++){var tv=LOG_SIG[i]*pw;if(tv>=v*(1-1e-9))return tv;}
  }
  return Math.pow(10,Math.floor(Math.log10(v))+1);
}
function logGridFloor(v){
  /* Largest Chart.js log-scale tick-grid value <= v. */
  if(!(v>0))return 1;
  var o=Math.floor(Math.log10(v));
  for(var j=0;j<4;j++){
    var pw=Math.pow(10,o-j);
    for(var i=LOG_SIG.length-1;i>=0;i--){var tv=LOG_SIG[i]*pw;if(tv<=v*(1+1e-9))return tv;}
  }
  return Math.pow(10,Math.floor(Math.log10(v)));
}
function nativeTraceLine(ctx,xs,ys,tension,bounds){
  /* Chart.js splineCurve (Catmull-Rom), matching the vendored Chart.js
     _updateBezierControlPoints exactly: each point's cp1 (before) and cp2
     (after) come from splineCurve(prev, curr, next, tension); the segment
     from point i to i+1 uses i.cp2 -> (i+1).cp1. Control points are clamped
     to the plot bounds (capBezierPoints, on by default). The YTD backup's
     horizontal-handle version is close but visibly different on steep
     sections, so it is NOT reused here. */
  var n=xs.length;
  if(n<1)return;
  ctx.moveTo(xs[0],ys[0]);
  if(n===1)return;
  if(!tension||n===2){for(var i=1;i<n;i++)ctx.lineTo(xs[i],ys[i]);return;}
  function spline(pX,pY,cX,cY,nX,nY,t){
    var d01=Math.sqrt(Math.pow(cX-pX,2)+Math.pow(cY-pY,2));
    var d12=Math.sqrt(Math.pow(nX-cX,2)+Math.pow(nY-cY,2));
    var s01=d01/(d01+d12),s12=d12/(d01+d12);
    if(isNaN(s01))s01=0;
    if(isNaN(s12))s12=0;
    var fa=t*s01,fb=t*s12;
    return{prev:{x:cX-fa*(nX-pX),y:cY-fa*(nY-pY)},
           next:{x:cX+fb*(nX-pX),y:cY+fb*(nY-pY)}};
  }
  function clamp(v,lo,hi){return Math.max(Math.min(v,hi),lo);}
  var cp1x=[],cp1y=[],cp2x=[],cp2y=[],j;
  for(j=0;j<n;j++){
    var p=Math.max(0,j-1),q=Math.min(n-1,j+1);
    var c=spline(xs[p],ys[p],xs[j],ys[j],xs[q],ys[q],tension);
    cp1x[j]=c.prev.x;cp1y[j]=c.prev.y;cp2x[j]=c.next.x;cp2y[j]=c.next.y;
  }
  if(bounds){
    for(j=0;j<n;j++){
      cp1x[j]=clamp(cp1x[j],bounds.l,bounds.r);cp1y[j]=clamp(cp1y[j],bounds.t,bounds.b);
      cp2x[j]=clamp(cp2x[j],bounds.l,bounds.r);cp2y[j]=clamp(cp2y[j],bounds.t,bounds.b);
    }
  }
  for(var i=0;i<n-1;i++){
    ctx.bezierCurveTo(cp2x[i],cp2y[i],cp1x[i+1],cp1y[i+1],xs[i+1],ys[i+1]);
  }
}
function nativeGradientFill(ctx,x,y,w,h){
  /* Cyan gradient, same stops as the Chart.js 1D fill (rgba(34,211,238,.28) -> transparent). */
  var g=ctx.createLinearGradient(x,y,x,y+h);
  g.addColorStop(0,'rgba(34,211,238,.28)');
  g.addColorStop(1,'rgba(34,211,238,0)');
  return g;
}
function drawLineTooltip(ctx,p,px,py,W,padT,plotH,cmpT){
  /* Tooltip content = the Chart.js 1D tooltip (title: 'Now (live)' or ET date;
     label: 'BTC ' + fmt(price)). Positioned above the point, flipping below
     if it would run off the top — Chart.js's default placement.
     Job 10: in compare mode (cmpT) each line is price + % vs the window
     open, same format as drawDailyTooltip, for BTC and every visible
     compare series at the hovered index. */
  var title=p.live?'Now (live)':etDateTime(p.t);
  var lines=[title,'BTC '+fmt(p.v)];
  if(cmpT){
    var fp=function(x){return (x>=0?'+':'')+(Math.abs(x)>=1e4?Math.round(x).toLocaleString('en-US'):x.toFixed(1))+'%';};
    var i=cmpT.i,reb=cmpT.reb;
    lines=[title,'BTC '+fmt(p.v)+' ('+fp(reb.btc[i]-100)+')'];
    if(cmpT.S&&cmpT.S[i]!=null&&cmpT.s0)lines.push('S&P 500 '+cmpT.S[i].toLocaleString('en-US',{maximumFractionDigits:0})+' ('+fp(reb.spx[i]-100)+')');
    if(cmpT.G&&cmpT.G[i]!=null&&cmpT.g0)lines.push('Gold '+curSym()+curVal(cmpT.G[i]).toLocaleString('en-US',{maximumFractionDigits:0})+' ('+fp(reb.gld[i]-100)+')');
    if(cmpT.M&&cmpT.M[i]!=null&&cmpT.m0)lines.push('MSTR '+curSym()+curVal(cmpT.M[i]).toLocaleString('en-US',{maximumFractionDigits:0})+' ('+fp(reb.mstr[i]-100)+')');
  }
  /* TA Stage 2: indicator values for the hovered point, when overlays are on. */
  try{var _ta=window.__BCTA&&window.__BCTA.taTip;if(_ta){var _tl=_ta('1d-line',lineHover);if(_tl)lines=lines.concat(_tl.map(function(o){return o.t;}));}}catch(e){}
  ctx.font='11px Inter, sans-serif';
  var tw=0;lines.forEach(function(t){tw=Math.max(tw,ctx.measureText(t).width);});tw+=16;
  var th=lines.length*14+10;
  var tx=px-tw/2,ty=py-th-10;
  if(ty<padT)ty=py+10;
  if(ty+th>padT+plotH)ty=padT+plotH-th;
  if(tx<4)tx=4;
  if(tx+tw>W-4)tx=W-4-tw;
  ctx.fillStyle=psC('rgba(15,23,42,.92)','#ffffff');
  ctx.strokeStyle=psC('#334155','#e2e8f0');ctx.lineWidth=1;
  ctx.beginPath();ctx.rect(tx,ty,tw,th);ctx.fill();ctx.stroke();
  ctx.textAlign='left';ctx.textBaseline='top';
  /* H1: theme colours as chart-theme.js gives Chart.js (light: title #0f172a, body #334155; dark unchanged). */
  lines.forEach(function(t,i){ctx.fillStyle=i===0?psC('#e2e8f0','#0f172a'):psC('#e2e8f0','#334155');ctx.fillText(t,tx+8,ty+6+i*14);});
}
function nativeXLabels(ctx,texts,xs,L,R,W,y){
  /* X-axis labels. Edge labels keep the usual clamp (L+30 / W-R-30), so
     nothing moves where labels already fit. M1: where the clamped first
     (or last) label would run into its neighbour, it moves back toward its
     tick as Chart.js places it (staying on the canvas); any label that
     still overlaps the previous one is skipped. */
  var m=texts.length,pos=[],w=[],GAP=1,CLEAR=10,k; /* skip only labels that would touch or overlap; the first/last move-back fires when the clamped edge label would come within CLEAR px of its neighbour (it used to fire only on overlap, so a 1M '10-26' sat 1.7px from '11-02') */
  for(k=0;k<m;k++){w[k]=ctx.measureText(texts[k]).width;pos[k]=Math.max(L+30,Math.min(W-R-30,xs[k]));}
  if(m>1&&pos[0]+w[0]/2+CLEAR>pos[1]-w[1]/2)pos[0]=Math.max(w[0]/2+2,Math.min(pos[0],xs[0]));
  if(m>1&&pos[m-1]-w[m-1]/2-CLEAR<pos[m-2]+w[m-2]/2)pos[m-1]=Math.min(W-w[m-1]/2-2,Math.max(pos[m-1],xs[m-1]));
  var lastR=-1e9;
  for(k=0;k<m;k++){
    if(pos[k]-w[k]/2<lastR+GAP)continue;
    ctx.fillText(texts[k],pos[k],y);lastR=pos[k]+w[k]/2;
  }
}
function nativeThemeWatch(){
  /* H1: colours come from psC at draw time; redraw the native line when
     data-theme changes so a theme toggle repaints it. */
  if(nativeThemeWatch._on||!window.MutationObserver)return;
  nativeThemeWatch._on=true;
  try{new MutationObserver(function(){
    clearPriceLine(); /* theme change clears the marker (13 Dec 2026) */
    if(!dlg||dlg.hidden)return;
    if(candViewActive())redrawCandles();
    else if(lineDrawn&&lineGeom){lineHover=-1;redrawNativeLine();}
  }).observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});}catch(e){}
}
function nativeTooltipBind(c){
  nativeThemeWatch();
  bindPriceLineScrollClear(c);
  if(c._lineTipBound)return;
  c._lineTipBound=true;
  /* F3 — SCROLL SAFETY (Speed Option 2 rollback + round-3 pill lesson):
     NEVER set touch-action 'none' and NEVER capture the pointer on this
     canvas (that trapped vertical page scroll on iPhone/iPad). The canvas
     already has touch-action: pan-y in CSS; these listeners never change it.
     The listeners do NOTHING while a candle view is active (candViewActive)
     — the candle pill owns the canvas then. */
  var downX=0,downY=0,downIdx=-1,pressMoved=false,pressDone=false;
  function pick(ev){
    if(!lineGeom||!linePts)return -1;
    var r=c.getBoundingClientRect();
    var cx=(ev.clientX!=null)?ev.clientX:((ev.touches&&ev.touches[0])?ev.touches[0].clientX:((ev.changedTouches&&ev.changedTouches[0])?ev.changedTouches[0].clientX:null));
    if(cx==null)return -1;
    var x=cx-r.left,L=lineGeom.pad.l,iw=lineGeom.plotW,n=lineGeom.n;
    /* M2: the live Now dot sits on the right plot edge; accept taps a little
       outside the plot (8px left, 12px right = the right margin) and clamp. */
    if(x<L-8||x>L+iw+12)return -1;
    x=Math.max(L,Math.min(L+iw,x));
    var t=(x-L)/iw;
    /* Pinch-to-zoom: the visible window is [z0,z1] in full-array indices;
       a tap maps back to the full index. Full view: z0=0, z1=n-1. */
    var z0=lineGeom.z0||0,z1=(lineGeom.z1!=null?lineGeom.z1:(n-1)),fullN=lineGeom.fullN||n;
    return Math.max(0,Math.min(fullN-1,Math.round(z0+t*(z1-z0))));
  }
  /* Price line: PL_HOVER_Y tracks the exact pointer Y separately from
     the point index, so a vertical-only hover move (same index) still
     redraws the marker at the new Y. hide() drops the hover marker and
     tooltip; a tapped line survives it (mouse-leave, scroll-hide). */
  function show(i,y){if(i===lineHover&&(y===undefined||y===PL_HOVER_Y))return;lineHover=i;if(y!==undefined)PL_HOVER_Y=y;redrawNativeLine();}
  function hide(){if(lineHover===-1&&PL_HOVER_Y==null)return;lineHover=-1;PL_HOVER_Y=null;redrawNativeLine();}
  /* Mouse hover follows the pointer (desktop). In compare mode (% axis)
     the tooltip still follows but no price marker is set. Outside the
     plot vertically (or past the plot edges) the hover hides. */
  c.addEventListener('pointermove',function(e){
    if(e.pointerType!=='mouse')return;
    if(candViewActive()||!lineDrawn)return;
    var r=c.getBoundingClientRect(),x=e.clientX-r.left,y=e.clientY-r.top,g=lineGeom;
    var i=pick(e);
    if(i<0||!g||y<g.pad.t||y>g.pad.t+g.plotH||x<g.pad.l||x>g.pad.l+g.plotW){hide();return;}
    show(i,g.sx?null:y);
  });
  c.addEventListener('pointerleave',function(e){
    if(e.pointerType!=='mouse')return;
    hide();
  });
  /* Touch/pen tap: arm on press down, decide on press end (round-3 model).
     A tap shows the tooltip at the down point; tapping the same point again
     dismisses it; tapping empty space dismisses it. A press that moved far
     (a scroll/drag) does not show a tooltip — the scroll dismisses it. */
  c.addEventListener('pointerdown',function(e){
    if(candViewActive()||!lineDrawn)return;
    var r=c.getBoundingClientRect();
    downX=e.clientX-r.left;downY=e.clientY-r.top;downIdx=pick(e);pressMoved=false;pressDone=false;
    window.__BTC_LINE_PRESS={downIdx:downIdx,pressMoved:false,hover:lineHover};
  });
  c.addEventListener('touchstart',function(e){
    if(candViewActive()||!lineDrawn)return;
    if(!e.touches||!e.touches.length)return;
    var r=c.getBoundingClientRect(),t=e.touches[0];
    downX=t.clientX-r.left;downY=t.clientY-r.top;downIdx=pick(e);pressMoved=false;pressDone=false;
  },{passive:true});
  c.addEventListener('pointermove',function(e){
    if(e.pointerType==='mouse')return;
    if(downIdx<0)return;
    var r=c.getBoundingClientRect();
    var dx=Math.abs(e.clientX-r.left-downX),dy=Math.abs(e.clientY-r.top-downY);
    if(Math.max(dx,dy)>40)pressMoved=true;
  });
  function endLinePress(){
    if(pressDone)return;
    if(Date.now()<pinchSuppressUntil)return;
    if(candViewActive()||!lineDrawn)return;
    pressDone=true;
    window.__BTC_LINE_PRESS={downIdx:downIdx,pressMoved:pressMoved,hover:lineHover,ended:true};
    if(pressMoved)return; /* >40px drag / pointercancel scroll takeover: no placement */
    var g=lineGeom;
    /* Outside tap (past the pick tolerance, or above/below the plot):
       clear the marker and the tooltip. */
    if(downIdx<0||!g||downY<g.pad.t||downY>g.pad.t+g.plotH){clearPriceLine();hide();redrawNativeLine();return;}
    if(g.sx){ /* compare (% axis): no price line; tooltip toggle as before */
      clearPriceLine();
      if(downIdx===lineHover){hide();return;}
      show(downIdx);return;
    }
    /* Place at the exact down-Y price (not the snapped close). A second
       tap within PL_TOL of the line clears it (and the tooltip, when it
       is the same point); a far second tap moves it, even on the same
       point index. */
    var res=plTapAt(g,downY);
    if(res==='cleared'&&downIdx===lineHover){hide();return;}
    lineHover=downIdx;redrawNativeLine();
  }
  c.addEventListener('pointerup',function(){endLinePress();});
  c.addEventListener('pointercancel',function(){pressMoved=true;endLinePress();}); /* iOS fires pointercancel when the browser takes over a pan: treat as a move, no tooltip. */
  c.addEventListener('touchend',function(){endLinePress();},{passive:true});
  c.addEventListener('touchcancel',function(){endLinePress();},{passive:true});
  /* Dismiss the sticky tooltip when the page scrolls. */
  window.addEventListener('scroll',function(){hide();},{passive:true,capture:true});
  document.addEventListener('touchmove',function(e){if(!c.contains(e.target))hide();},{passive:true});
  bindZoomListeners(c);
}
function nativeTooltipHide(){
  if(lineHover===-1&&PL_HOVER_Y==null)return;
  lineHover=-1;
  PL_HOVER_Y=null;
  redrawNativeLine();
}
function draw1DNative(pts,cmp){
  /* Stage 2 Step 2 — implemented. The 1D intraday line, drawn natively.
     Same data, same labels, same colours as the old Chart.js draw1D. Returns
     true on success, false on failure (caller runs lineFail()).
     Job 10: cmp {sx, S, G, M, s0, g0, m0, hasLive} (prepared by
     draw1DCmp) — when cmp.sx the BTC line and the compare lines are all
     rebased to 100 at the first close, and the y-axis reads % change,
     exactly like drawDailyNative in compare mode. */
  try{
    if(!pts||pts.length<2)return false;
    var c=$('bcC');if(!c)return false;
    var ctx=c.getContext('2d');
    var W=c.parentNode.clientWidth||640,H=c.parentNode.clientHeight||300;
    var dpr=window.devicePixelRatio||1; /* F5: uncapped, matching the candles on this shared canvas. */
    c.width=Math.round(W*dpr);c.height=Math.round(H*dpr);
    c.style.width=W+'px';c.style.height=H+'px';
    ctx.setTransform(dpr,0,0,dpr,0,0);
    ctx.clearRect(0,0,W,H);
    fadeCanvasIfKindChanged(c,'line1d');
    /* Pinch-to-zoom: only the visible window [v0,v1] is drawn; the y-range
       rescales to it. The compare arrays are aligned to pts (same length,
       nulls for missing slots) — they are sliced to the window like the
       values, so the traces stay aligned while zoomed. The rebase base
       stays the FULL first close (as in the range views), so a zoomed
       compare still reads % vs the range open. */
    var zw=zoomWindow(pts.length,zoomKey(pts.length,pts[0].t,pts[pts.length-1].t));
    var v0=zw.v0,v1=zw.v1,vp=pts.slice(v0,v1+1);
    var hasLive=vp[vp.length-1].live===true;
    var vals=vp.map(function(p){return p.v;});
    /* Job 10: rebase everything to 100 at the first close when
       comparing (the range views' convention). */
    var sx=!!(cmp&&cmp.sx),spxY=null,gldY=null,mstrY=null;
    if(sx){
      var b0=pts[0].v;
      vals=vals.map(function(v){return 100*v/b0;});
      spxY=cmp.S?cmp.S.slice(v0,v1+1).map(function(v){return v!=null&&cmp.s0?100*v/cmp.s0:null;}):null;
      gldY=cmp.G?cmp.G.slice(v0,v1+1).map(function(v){return v!=null&&cmp.g0?100*v/cmp.g0:null;}):null;
      mstrY=cmp.M?cmp.M.slice(v0,v1+1).map(function(v){return v!=null&&cmp.m0?100*v/cmp.m0:null;}):null;
    }
    var lo=Math.min.apply(null,vals),hi=Math.max.apply(null,vals);
    if(sx){[spxY,gldY,mstrY].forEach(function(arr){if(!arr)return;for(var i=0;i<arr.length;i++){var v=arr[i];if(v!=null&&isFinite(v)){if(v<lo)lo=v;if(v>hi)hi=v;}}});}
    if(!(hi>lo)){lo=(lo===Infinity?0:lo);hi=lo+1;}
    /* Job 1 (Line-view trendlines): when trendlines are on and the file
       is cached, extend the y-range to include the drawn lines' prices
       (bounded to one span per side), so they draw instead of being
       clipped outside the plot. Falls back to the tight range when the
       TA module or the file is not ready yet. */
    var _tlR=null;
    try{if(window.__BTTA&&window.__BTTA.tlExpandRange)_tlR=window.__BTTA.tlExpandRange(window.__BCTA.state(),pts[pts.length-1].v,pts[pts.length-1].t,lo,hi,pts.map(function(p){return p.t;}));}catch(e){} /* Pinch-to-zoom: the trendline selection matches the drawer, which uses the FULL last close — not the window's last value. */
    if(_tlR&&isFinite(_tlR.lo)&&isFinite(_tlR.hi)&&_tlR.hi>_tlR.lo){lo=_tlR.lo;hi=_tlR.hi;}
    /* Job 12: same for the overlays — a Bollinger band or MA line that
       runs outside the price range widens the axis instead of being
       clipped off the plot. */
    var _ovR=null;
    try{if(window.__BTTA&&window.__BTTA.ovExpandRange)_ovR=window.__BTTA.ovExpandRange(window.__BCTA.state(),'1d-line',vals,lo,hi);}catch(e){}
    if(_ovR&&isFinite(_ovR.lo)&&isFinite(_ovR.hi)&&_ovR.hi>_ovR.lo){lo=_ovR.lo;hi=_ovR.hi;}
    /* No explicit pad: Chart.js does not pad the data range — its nice
       ticks provide the padding. An 8% pad (the candle pattern) would
       extend the axis below Chart.js (e.g. $74k instead of $75k). The
       Job 12 headroom rule below is narrower: it only steps the axis
       out by one nice tick when a drawn extreme sits within half a
       tick of the edge, so a 1D peak never flattens against the top. */
    var R=tlRightPad(W),T=18,B=44,ih=H-T-B;
    var ticks=nativeNiceTicks(lo,hi,ih);
    var _hr=nativeHeadroomTicks(ticks,lo,hi);if(_hr)ticks=_hr.ticks;
    /* Must-fix (27 Nov 2026): a price axis never goes below $0. A
       comparison % axis may go negative — it is not a price. */
    if(!sx){ticks=ticks.filter(function(t){return t>=0;});if(!ticks.length)ticks=[0];}
    if(ticks.length){lo=Math.min(lo,ticks[0]);hi=Math.max(hi,ticks[ticks.length-1]);}
    /* Item 2: one plot box for candles and line — the left margin is
       measured from the y labels actually drawn (same rule as the candle
       views and the daily line view), never less than 62px. */
    var L=plotLeftMargin(ctx,ticks.map(function(v){var vv=curVal(v);return vv>=1000?curSym()+(vv/1000).toLocaleString('en-US')+'k':curSym()+Math.round(vv);})),iw=W-L-R;
    var n=vp.length;
    var X=function(i){return L+iw*(n===1?0.5:i/(n-1));};
    var Y=function(v){return T+ih*(1-(v-lo)/(hi-lo));};
    var xs=vp.map(function(p,i){return X(i);}),ys=vals.map(function(v){return Y(v);});
    /* TA Stage 2: publish the geometry for the overlay draw.
       Pinch-to-zoom: xs spans the FULL point list through the zoomed
       window (off-window indices extrapolate outside the plot; the
       overlay clip hides them), while the drawn line uses the visible
       slice only. Closes stay full so the indicators are computed on
       the whole series. */
    TAGEOM={kind:'1d-line',xs:pts.map(function(p,i){return X(i-v0);}),yFor:Y,log:false,closes:pts.map(function(p){return p.v;}),highs:pts.map(function(p){return p.v;}),lows:pts.map(function(p){return p.v;}),times:pts.map(function(p){return p.t;}),n:pts.length,W:W,H:H,pad:{l:L,r:R,t:T,b:B},plotW:iw,plotH:ih};
    /* Y gridlines + labels (same format as the Chart.js yTick callback). */
    ctx.strokeStyle=psC('rgba(255,255,255,.05)','rgba(15,23,42,.08)');ctx.fillStyle=axisCol();
    ctx.font=axisFont();ctx.textAlign='right';ctx.textBaseline='middle';ctx.lineWidth=1;
    var prevLab=null; /* Must-fix (27 Nov 2026): never draw the same %-label twice in a row. */
    ticks.forEach(function(v){
      var y=Y(v);
      ctx.beginPath();ctx.moveTo(L,y);ctx.lineTo(L+iw,y);ctx.stroke();
      /* Job 10: % change on the axis in compare mode (yTickDaily with
         sx), dollars otherwise — same as drawDailyNative. */
      if(sx){var s=yTickDaily(v,true,false);if(s!=null&&s!==prevLab){ctx.fillText(s,L-6,y);prevLab=s;}}
      else{var vv=curVal(v);ctx.fillText(Math.abs(vv)>=1000?curSym()+(vv/1000).toLocaleString('en-US')+'k':curSym()+Math.round(vv).toLocaleString('en-US'),L-6,y);}
    });
    /* X labels: Chart.js autoSkip uses a fixed step (ceil(n/maxTicksLimit))
       and does NOT force-include the last label — so 'Now (live)' never
       appears on its x-axis. Same step here, so the labels land on the
       same points Chart.js picks. */
    var maxX=isPhone()?5:7,step=Math.max(1,Math.ceil(n/maxX)),xIdx=[];
    for(var i=0;i<n;i+=step)xIdx.push(i);
    var lab=vp.map(function(p){return p.live?'Now (live)':etTime(p.t);});
    /* Vertical gridlines at each x tick (Chart.js scales.x.grid). */
    xIdx.forEach(function(i){
      var x=X(i);
      ctx.beginPath();ctx.moveTo(x,T);ctx.lineTo(x,T+ih);ctx.stroke();
    });
    ctx.textAlign='center';ctx.textBaseline='top';ctx.fillStyle=axisCol();
    nativeXLabels(ctx,xIdx.map(function(i){return lab[i];}),xIdx.map(function(i){return X(i);}),L,R,W,T+ih+6);
    /* Fill under the line, then the line (tension .15, same as Chart.js).
       Job 10: no fill when comparing (same as drawDailyNative); the
       compare traces draw on top of BTC, in dataset order. */
    var traceDS1D=function(ysArr,bridge){
      /* A compare trace (same shape as traceDS in drawDailyNative):
         null slots are bridged (SPX/MSTR) or gapped (Gold). */
      var started=false;
      ctx.beginPath();
      for(var i=0;i<n;i++){
        var yv=ysArr[i];
        if(yv==null){if(!bridge&&started){ctx.stroke();ctx.beginPath();started=false;}continue;}
        if(!started){ctx.moveTo(xs[i],yv);started=true;}
        else ctx.lineTo(xs[i],yv);
      }
      ctx.stroke();
    };
    if(!sx){
      ctx.beginPath();
      nativeTraceLine(ctx,xs,ys,.15,{l:L,t:T,r:L+iw,b:T+ih});
      ctx.lineTo(xs[n-1],T+ih);ctx.lineTo(xs[0],T+ih);ctx.closePath();
      ctx.fillStyle=nativeGradientFill(ctx,0,0,W,H);
      ctx.fill();
    }
    ctx.beginPath();
    nativeTraceLine(ctx,xs,ys,.15,{l:L,t:T,r:L+iw,b:T+ih});
    ctx.strokeStyle='#22d3ee';ctx.lineWidth=2;ctx.stroke();
    var spxYs=sx&&spxY?spxY.map(function(v){return v==null?null:Y(v);}):null;
    var gldYs=sx&&gldY?gldY.map(function(v){return v==null?null:Y(v);}):null;
    var mstrYs=sx&&mstrY?mstrY.map(function(v){return v==null?null:Y(v);}):null;
    if(sx){
      if(spxYs){ctx.strokeStyle='#c4b5fd';ctx.lineWidth=1.6;traceDS1D(spxYs,true);}
      if(gldYs){ctx.strokeStyle='#facc15';ctx.lineWidth=1.6;traceDS1D(gldYs,false);}
      if(mstrYs){ctx.strokeStyle='#f97316';ctx.lineWidth=1.6;traceDS1D(mstrYs,true);}
    }
    /* Live "Now" dot (4px, same as Chart.js pointRadius) + hovered dot (3px, same as pointHoverRadius).
       Job 10: no live dot in compare mode (complete buckets only); the
       hovered dots draw on every visible dataset.
       Pinch-to-zoom: lineHover is a FULL-array index (pick() maps the tap
       back through the window); hov is the visible index. The tooltip gets
       the window-sliced series with the visible index, so its % reads vs
       the window open. */
    if(hasLive&&!sx){ctx.beginPath();ctx.arc(xs[n-1],ys[n-1],4,0,Math.PI*2);ctx.fillStyle='#22d3ee';ctx.fill();}
    var hov=lineHover-v0;
    if(hov>=0&&hov<n){
      if(sx){
        [['#22d3ee',ys],['#c4b5fd',spxYs],['#facc15',gldYs],['#f97316',mstrYs]].forEach(function(dp){var ys2=dp[1];if(ys2&&ys2[hov]!=null){ctx.beginPath();ctx.arc(xs[hov],ys2[hov],3,0,Math.PI*2);ctx.fillStyle=dp[0];ctx.fill();}});
      }else{
        ctx.beginPath();ctx.arc(xs[hov],ys[hov],3,0,Math.PI*2);ctx.fillStyle='#22d3ee';ctx.fill();
      }
    }
    linePts=sx?{pts:pts,cmp:cmp}:pts;
    /* lo/hi/T/ih/L/iw/sx: the final post-tick/headroom axis for the
       price line (1D is linear only; sx = compare % axis, marker hidden). */
    lineGeom={kind:'1d',pad:{l:L,r:R,t:T,b:B},plotW:iw,plotH:ih,n:n,xs:xs,ys:ys,hasLive:hasLive,z0:zw.a,z1:zw.b,fullN:pts.length,lo:lo,hi:hi,log:false,T:T,ih:ih,L:L,iw:iw,sx:sx};
    ZOOMGEOM={x0:xs[0],x1:xs[n-1],z0:zw.a,z1:zw.b,n:pts.length};
    window.__BTC_LINE_LAYOUT={w:W,h:H,padL:L,padR:R,padT:T,padB:B,plotW:iw,plotH:ih,n:n,yTicks:ticks,xLabels:xIdx.map(function(i){return lab[i];}),hasLive:hasLive,livePrice:hasLive?vp[n-1].v:null};
    window.__BTC_LINE_HOVER=lineHover;
    nativeTooltipBind(c);
    /* Redraw once Inter loads, so canvas text sharpens (YTD backup pattern). */
    if(!draw1DNative._fonts&&document.fonts&&document.fonts.load){
      draw1DNative._fonts=true;
      document.fonts.load('11px Inter').then(function(){if(lineDrawn&&linePts){if(linePts.cmp)draw1DNative(linePts.pts,linePts.cmp);else draw1DNative(linePts);}}).catch(function(){});
    }
    /* TA Stage 2: overlays draw here (not at the call site) so tooltip
       hover redraws (redrawNativeLine) repaint them too. */
    taAfterDraw('1d-line');
    drawPriceLine(ctx,lineGeom); /* over TA overlays, under the tooltip */
    if(hov>=0&&hov<n){
      if(sx)drawLineTooltip(ctx,vp[hov],xs[hov],ys[hov],W,T,ih,{i:hov,S:cmp.S?cmp.S.slice(v0,v1+1):null,G:cmp.G?cmp.G.slice(v0,v1+1):null,M:cmp.M?cmp.M.slice(v0,v1+1):null,s0:cmp.s0,g0:cmp.g0,m0:cmp.m0,reb:{btc:vals,spx:spxY,gld:gldY,mstr:mstrY}});
      else drawLineTooltip(ctx,vp[hov],xs[hov],ys[hov],W,T,ih);
    }
    return true;
  }catch(e){
    try{window.__BTC_DRAWERR={where:'draw1DNative',msg:String(e&&e.message||e)};}catch(_){}
    return false;
  }
}
function yTickDaily(v,sx,log){
  /* The Chart.js drawDaily yTick callback, replicated exactly (label text
     for a y value; null = no label and no gridline — Chart.js autoSkip
     removes such log ticks entirely). */
  if(sx){
    if(log){var m=v/Math.pow(10,Math.floor(Math.log10(v)+1e-9));if([1,2,5].indexOf(Math.round(m*1000)/1000)<0)return null;}
    /* Must-fix (27 Nov 2026): one decimal, so neighbouring nice ticks
       do not round to the same label (+3%, +3%, +1%, +1%, 0%, 0%).
       Nice steps are >= 0.1, so one decimal keeps every label distinct. */
    var q=v-100;return (q>0?'+':'')+(Math.abs(q)>=1000?Math.round(q).toLocaleString('en-US'):q.toFixed(1))+'%';
  }
  if(log){var l=Math.log10(v);if(Math.abs(l-Math.round(l))>1e-6)return null;}
  /* Must-fix (27 Nov 2026): a negative price formats with its sign and
     thousands separator ("$-20k"), not "$-20000" — the old vv>=1000 test
     sent every negative value to the unformatted branch. */
  var vv=curVal(v);return Math.abs(vv)>=1000?curSym()+(vv/1000).toLocaleString('en-US')+'k':curSym()+Math.round(vv).toLocaleString('en-US');
}
function drawDailyTooltip(ctx,i,d,cmp,reb,xs,ysMap,W,padT,plotH,fullI){
  /* Tooltip content = the Chart.js drawDaily tooltip (title: 'Now (live) · date'
     or the date; labels: BTC price (+ % in compare mode), S&P/Gold/MSTR price
     (+ %) when shown and non-null). In compare mode each label line gets the
     dataset's colour chip, as Chart.js does (displayColors). Positioned above
     the hovered index's average point height, flipping below if it would run
     off the top — Chart.js's default placement. */
  var n=d.length,hasLive=!!cmp.hasLive,sx=!!cmp.sx;
  var fp=function(x){return (x>=0?'+':'')+(Math.abs(x)>=1e4?Math.round(x).toLocaleString('en-US'):x.toFixed(1))+'%';};
  var title=(i===n-1&&hasLive)?'Now (live) · '+d[i][0]:d[i][0];
  var lines=[{t:title,c:null}];
  if(!sx){
    lines.push({t:fmt(d[i][1]),c:null}); /* L1: Chart.js drawDaily label is fmt(raw), no 'BTC ' prefix. */
  }else{
    lines.push({t:'BTC '+fmt(d[i][1])+' ('+fp(reb.btc[i]-100)+')',c:'#22d3ee'});
    if(cmp.S&&cmp.S[i]!=null&&cmp.s0)lines.push({t:'S&P 500 '+cmp.S[i].toLocaleString('en-US',{maximumFractionDigits:0})+' ('+fp(reb.spx[i]-100)+')',c:'#c4b5fd'});
    if(cmp.G&&cmp.G[i]!=null&&cmp.g0)lines.push({t:'Gold '+curSym()+curVal(cmp.G[i]).toLocaleString('en-US',{maximumFractionDigits:0})+' ('+fp(reb.gld[i]-100)+')',c:'#facc15'});
    if(cmp.M&&cmp.M[i]!=null&&cmp.m0)lines.push({t:'MSTR '+curSym()+curVal(cmp.M[i]).toLocaleString('en-US',{maximumFractionDigits:0})+' ('+fp(reb.mstr[i]-100)+')',c:'#f97316'});
  }
  /* TA Stage 2: indicator values for the hovered index, when overlays are on. */
  try{var _ta2=window.__BCTA&&window.__BCTA.taTip;if(_ta2){var _tl2=_ta2('daily-line',fullI!=null?fullI:i);if(_tl2)lines=lines.concat(_tl2);}}catch(e){} /* Pinch-to-zoom: the TA geometry is full-series, so the indicator lookup takes the FULL hover index (fullI); the tooltip data itself is window-sliced and indexed by i. */
  ctx.font='11px Inter, sans-serif';
  var tw=0;lines.forEach(function(L){var w=ctx.measureText(L.t).width+(L.c?14:0);if(w>tw)tw=w;});tw+=16;
  var th=lines.length*14+10;
  var ysAt=[];['btc','spx','gld','mstr'].forEach(function(k){var a=ysMap[k];if(a&&a[i]!=null)ysAt.push(a[i]);});
  var ay=ysAt.length?ysAt.reduce(function(s,v){return s+v;},0)/ysAt.length:ysMap.btc[i];
  var tx=xs[i]-tw/2,ty=ay-th-10;
  if(ty<padT)ty=ay+10;
  if(ty+th>padT+plotH)ty=padT+plotH-th;
  if(tx<4)tx=4;
  if(tx+tw>W-4)tx=W-4-tw;
  ctx.fillStyle=psC('rgba(15,23,42,.92)','#ffffff');
  ctx.strokeStyle=psC('#334155','#e2e8f0');ctx.lineWidth=1;
  ctx.beginPath();ctx.rect(tx,ty,tw,th);ctx.fill();ctx.stroke();
  ctx.textAlign='left';ctx.textBaseline='top';
  lines.forEach(function(L,j){
    var lx=tx+8;
    if(L.c){ctx.fillStyle=L.c;ctx.fillRect(lx,ty+6+j*14+2,8,8);lx+=14;}
    ctx.fillStyle=j===0?psC('#e2e8f0','#0f172a'):psC('#e2e8f0','#334155');ctx.fillText(L.t,lx,ty+6+j*14);
  });
}
function drawDailyNative(d,cmp){
  /* Stage 2 Step 3 — implemented. The range daily line, drawn natively.
     Same data, same labels, same colours as the old Chart.js drawDaily.
     cmp: {sx, S, G, M, s0, g0, m0, hasLive, log, floor, ma} (prepared by drawDaily;
     S/G/M are the raw comparison closes, s0/g0/m0 their first non-null
     values; floor is the ta-floor.json object or null, ma is the
     ta-ma200.json object or null). Returns true on
     success, false on failure (caller runs lineFail()). */
  try{
    if(!d||d.length<2||!cmp)return false;
    window.__BTC_FLOOR={shown:false}; /* skunkworks floor: redrawn below when the floor applies */
    window.__BTC_MA200={shown:false}; /* skunkworks 200W MA: set below when the MA applies */
    var c=$('bcC');if(!c)return false;
    var ctx=c.getContext('2d');
    var W=c.parentNode.clientWidth||640,H=c.parentNode.clientHeight||300;
    var dpr=window.devicePixelRatio||1; /* F5: uncapped, matching the candles on this shared canvas. */
    c.width=Math.round(W*dpr);c.height=Math.round(H*dpr);
    c.style.width=W+'px';c.style.height=H+'px';
    ctx.setTransform(dpr,0,0,dpr,0,0);
    ctx.clearRect(0,0,W,H);
    fadeCanvasIfKindChanged(c,'daily');
    var n=d.length,hasLive=!!cmp.hasLive,sx=!!cmp.sx,LOG=!!cmp.log;
    var a=d[0][1];
    var zw=zoomWindow(d.length,zoomKey(d.length,d[0][0],d[d.length-1][0]));
    var v0=zw.v0,v1=zw.v1,vd=d.slice(v0,v1+1);
    var vS=cmp.S?cmp.S.slice(v0,v1+1):null,vG=cmp.G?cmp.G.slice(v0,v1+1):null,vM=cmp.M?cmp.M.slice(v0,v1+1):null;
    var viewLive=hasLive&&v1===d.length-1;
    /* Plotted values: dollars when alone, rebased to 100 at the first close
       when comparing (Chart.js drawDaily datasets). */
    var btcY,spxY,gldY,mstrY;
    if(sx){
      btcY=vd.map(function(p){return 100*p[1]/a;});
      spxY=vS?vS.map(function(v){return v!=null&&cmp.s0?100*v/cmp.s0:null;}):null;
      gldY=vG?vG.map(function(v){return v!=null&&cmp.g0?100*v/cmp.g0:null;}):null;
      mstrY=vM?vM.map(function(v){return v!=null&&cmp.m0?100*v/cmp.m0:null;}):null;
    }else{
      btcY=vd.map(function(p){return p[1];});
      spxY=gldY=mstrY=null;
    }
    /* Y range over all plotted (non-null) values. */
    var lo=Infinity,hi=-Infinity;
    [btcY,spxY,gldY,mstrY].forEach(function(arr){
      if(!arr)return;
      for(var i=0;i<arr.length;i++){var v=arr[i];if(v!=null&&isFinite(v)){if(v<lo)lo=v;if(v>hi)hi=v;}}
    });
    /* Skunkworks floor: values per daily point + the 52-week projection.
       flVals[i] is the floor at daily index i (null before the anchor);
       flProj runs on Mondays past the last floor week, at daily-index
       positions past the last point (the x domain extends to fit it). */
    var fl=cmp.floor||null,flEv=null,flBrk=false,flVals=null,flProj=null,flExt=0;
    if(fl){try{flEv=floorEvaluateBreak(fl);}catch(e){flEv=null;}flBrk=!!(flEv&&flEv.broken);}
    if(fl&&!sx){
      flVals=d.map(function(p){return floorAt(fl,p[0]);});
      flVals.forEach(function(v,i){if(i>=v0&&i<=v1&&v!=null&&isFinite(v)){if(v<lo)lo=v;if(v>hi)hi=v;}}); /* Pinch-to-zoom: only the visible window's floor values widen the axis. */
      if(!flBrk&&fl.weeks&&fl.weeks.length){
        var _lw=new Date(fl.weeks[fl.weeks.length-1][0]+'T00:00:00Z');
        var _ld=new Date(d[n-1][0]+'T00:00:00Z');
        flProj=[];
        for(var _k=1;_k<=52;_k++){
          var _m=new Date(_lw);_m.setUTCDate(_m.getUTCDate()+7*_k);
          var _v=floorAt(fl,_m.toISOString().slice(0,10));
          var _di=(n-1)+Math.round((_m-_ld)/864e5);
          flProj.push({di:_di,v:_v});
          /* Pinch-to-zoom: the projection only draws (and only widens the
             axis / extends the domain) when the last data point is in the
             visible window. */
          if(v1===d.length-1&&_v!=null&&isFinite(_v)){if(_v<lo)lo=_v;if(_v>hi)hi=_v;}
        }
        flExt=(v1===d.length-1)?Math.max(0,flProj[flProj.length-1].di-(n-1)):0;
      }
    }
    /* Skunkworks 200W MA: values per daily point (the MA of the
       Monday-start week the day falls in). Extends the Y range like
       any plotted series; maSplit is the first daily index of the
       in-progress week (dashed from there); maBelow marks the Mondays
       whose weekly close finished below the MA (shaded bands). */
    var ma=cmp.ma||null,maMap=null,maVals=null,maBelow=null,maLastMon=null,maSplit=-1;
    if(ma&&!sx){
      maMap=maWeekMap(ma);
      maBelow=maBelowCompleted(ma); /* live fixes 1: completed weeks only */
      maLastMon=(ma.lastWeek&&ma.lastWeek.monday)||ma.weeks[ma.weeks.length-1][0];
      maVals=d.map(function(p){var v=maMap[maWeekKey(p[0])];return (typeof v==='number')?v:null;});
      maVals.forEach(function(v,i){if(i>=v0&&i<=v1&&v!=null&&isFinite(v)){if(v<lo)lo=v;if(v>hi)hi=v;}}); /* Pinch-to-zoom: only the visible window's MA values widen the axis. */
      for(var _si=0;_si<n;_si++){if(d[_si][0]>=maLastMon){maSplit=_si;break;}}
    }
    if(!(hi>lo)){lo=(lo===Infinity?0:lo);hi=lo+1;}
    var R=tlRightPad(W),T=18,B=44,ih=H-T-B;
    var Y,yTicks=[];
    if(LOG){
      /* Log scale: Chart.js extends the axis to the first/last ticks of
         its tick generation (wo) — the axis min is the largest tick-grid
         value <= the data min, the axis max the smallest tick-grid value
         >= the data max (e.g. data max $124,752 -> axis max $150,000;
         data min $15,787 -> axis min $10,000). Without this the line
         sits ~4px low at the top and the top compare tick ($200M) is
         missing. Ticks at 1/2/5 x 10^k within the extended range; labels
         only where the yTick callback passes. */
      if(!(lo>0))lo=1;
      lo=logGridFloor(lo);hi=logGridCeil(hi);
      var llo=Math.log10(lo),lhi=Math.log10(hi);
      if(!(lhi>llo))lhi=llo+1;
      Y=function(v){return T+ih*(1-(Math.log10(v)-llo)/(lhi-llo));};
      var k0=Math.floor(Math.log10(lo)),k1=Math.ceil(Math.log10(hi));
      for(var k=k0;k<=k1;k++){
        var pw=Math.pow(10,k);
        [1,2,5].forEach(function(m){var tv=m*pw;if(tv>=lo*(1-1e-9)&&tv<=hi*(1+1e-9))yTicks.push(tv);});
      }
    }else{
      /* Job 1: on 1W Line only, extend the y-range for trendlines
         (bounded, same as draw1DNative). Other Line ranges are not
         gated and already show their lines. */
      if(rng==='1W'){
        var _tlR2=null;
        try{if(window.__BTTA&&window.__BTTA.tlExpandRange)_tlR2=window.__BTTA.tlExpandRange(window.__BCTA.state(),d[d.length-1][1],Date.parse(d[d.length-1][0]+'T00:00:00Z'),lo,hi,d.map(function(p){return Date.parse(p[0]+'T00:00:00Z');}));}catch(e){}
        if(_tlR2&&isFinite(_tlR2.lo)&&isFinite(_tlR2.hi)&&_tlR2.hi>_tlR2.lo){lo=_tlR2.lo;hi=_tlR2.hi;}
      }
      /* Job 12: same for the overlays, on every Line range — a Bollinger
         band or MA line that runs outside the price range widens the
         axis instead of being clipped off the plot. No-op on compare
         (TA hides there). */
      var _ovR2=null;
      try{if(window.__BTTA&&window.__BTTA.ovExpandRange)_ovR2=window.__BTTA.ovExpandRange(window.__BCTA.state(),'daily-line',vd.map(function(p){return p[1];}),lo,hi);}catch(e){} /* Pinch-to-zoom: visible closes only, so the axis rescales with the window (the overlay extremes are taken over the visible window, per ovExpandRange). */
      if(_ovR2&&isFinite(_ovR2.lo)&&isFinite(_ovR2.hi)&&_ovR2.hi>_ovR2.lo){lo=_ovR2.lo;hi=_ovR2.hi;}
      var ticks=nativeNiceTicks(lo,hi,ih);
      /* Job 12: half a tick step of headroom above the highest drawn
         value and below the lowest — a comparison low (YTD MSTR) never
         sits on the plot bottom, and the axis steps out by one nice
         tick when an extreme is within half a step of the edge. */
      var _hr2=nativeHeadroomTicks(ticks,lo,hi);if(_hr2)ticks=_hr2.ticks;
      /* Must-fix (27 Nov 2026): a price axis never goes below $0 (the
         10Y Line floor read $-20000, unformatted). A comparison % axis
         may go negative — it is not a price. */
      if(!sx){ticks=ticks.filter(function(t){return t>=0;});if(!ticks.length)ticks=[0];}
      if(ticks.length){lo=Math.min(lo,ticks[0]);hi=Math.max(hi,ticks[ticks.length-1]);}
      yTicks=ticks;
      Y=function(v){return T+ih*(1-(v-lo)/(hi-lo));};
    }
    /* Item 2: one plot box for candles and line — the left margin is
       measured from the y labels actually drawn via the shared
       plotLeftMargin rule (same as the candle views), never less than
       62px. Chart.js sizes the left margin to fit the widest y-axis label;
       a fixed 62px clips long labels (Max + comparisons: '+179,999,900%').
       Short labels keep the usual 62px. */
    var L=plotLeftMargin(ctx,yTicks.map(function(v){return yTickDaily(v,sx,LOG);})),iw=W-L-R;
    /* Pinch-to-zoom: n is the VISIBLE count from here on; X maps the
       ABSOLUTE daily index through the visible window, extended by the
       floor projection (xN) exactly as before. */
    n=vd.length;
    var xN=n+flExt; /* extended domain when the floor projection runs past the data */
    var X=function(i){return L+iw*(xN===1?0.5:(i-v0)/(xN-1));};
    var xs=vd.map(function(p,j){return X(v0+j);});
    var btcYs=btcY.map(function(v){return Y(v);});
    /* TA Stage 2: publish the geometry for the overlay draw. closes are the
       raw BTC closes (not the rebased compare values — TA hides on compare). */
    /* Pinch-to-zoom: xs spans the FULL day list through the zoomed X function (off-window indices extrapolate outside the plot; the overlay clip hides them) and n is the full length, so the overlay indexes line up with closes/times. The drawn line uses the visible xs above. */
    TAGEOM={kind:'daily-line',xs:d.map(function(p,i){return X(i);}),yFor:Y,log:LOG,closes:d.map(function(p){return p[1];}),highs:d.map(function(p){return p[1];}),lows:d.map(function(p){return p[1];}),times:d.map(function(p){return Date.parse(p[0]+'T00:00:00Z');}),n:d.length,W:W,H:H,pad:{l:L,r:R,t:T,b:B},plotW:iw,plotH:ih,sx:sx,rtTags:[]}; /* item 5: filled after the right-edge tags draw, below */
    var spxYs=spxY?spxY.map(function(v){return v==null?null:Y(v);}):null;
    var gldYs=gldY?gldY.map(function(v){return v==null?null:Y(v);}):null;
    var mstrYs=mstrY?mstrY.map(function(v){return v==null?null:Y(v);}):null;
    /* Y gridlines + labels. A tick is drawn (gridline + label) only where
       the yTick callback returns a label: Chart.js's autoSkip removes the
       other log ticks entirely, gridlines included — for a non-compare log
       view that leaves only the powers of 10 (7 gridlines on Max, not the
       19 the 1/2/5 set would draw), and for a compare log view the 1/2/5
       set. (Linear ticks always get a label, so this changes nothing
       there.) The drawn ticks are what the layout hook reports. */
    ctx.strokeStyle=psC('rgba(255,255,255,.05)','rgba(15,23,42,.08)');ctx.fillStyle=axisCol();
    ctx.font=axisFont();ctx.textAlign='right';ctx.textBaseline='middle';ctx.lineWidth=1;
    var drawnY=[];
    var prevLab=null; /* Must-fix (27 Nov 2026): never draw the same label twice in a row. */
    yTicks.forEach(function(v){
      var s=yTickDaily(v,sx,LOG);
      if(s==null)return;
      drawnY.push(v);
      var y=Y(v);
      ctx.beginPath();ctx.moveTo(L,y);ctx.lineTo(L+iw,y);ctx.stroke();
      if(s!==prevLab){ctx.fillText(s,L-6,y);prevLab=s;}
    });
    /* X labels: Chart.js autoSkip step (ceil(n/maxTicksLimit), 7 desktop /
       5 phone); the callback shows the year for n>400, else month-day.
       Must-fix (27 Nov 2026): on multi-year views the step landed twice
       in the same year and skipped others (5Y read 2024 twice with a
       blank gap; 10Y skipped 2017 and 2020) — so xIdx is the first point
       of each year instead: one label per year, evenly spaced in time.
       Pinch-to-zoom: lab/xIdx are VISIBLE-window relative (n is the
       visible count here); the gridline/label draws below map them back
       through X(v0+i). */
    var lab=vd.map(function(p){return p[0];});
    var maxX=isPhone()?5:7,step=Math.max(1,Math.ceil(n/maxX)),xIdx=[];
    if(n>400){
      var _seenY={};
      for(var _yi=0;_yi<n;_yi++){var _y=lab[_yi].slice(0,4);if(!_seenY[_y]){_seenY[_y]=1;xIdx.push(_yi);}}
    }else{
      for(var i=0;i<n;i+=step)xIdx.push(i);
    }
    /* Follow-ups (28 Nov 2026): drop a stub first year — 5Y starts
       25 Nov 2021, 10Y 25 Nov 2016, Max 18 Aug 2010, so the first
       year's label piles onto the second's (5Y '2021' ~4px from
       '2022'; 10Y lost '2018' to the collision guard). A first year
       under 180 days in-window is a stub; the header already states
       the start date, so nothing is lost. The same array feeds the
       gridlines, the labels and the layout hook. */
    if(n>400&&xIdx.length>1){
      var _d0=Date.parse(lab[xIdx[0]]+'T00:00:00Z'),_d1=Date.parse(lab[xIdx[1]]+'T00:00:00Z');
      if(isFinite(_d0)&&isFinite(_d1)&&_d1-_d0<180*86400000)xIdx.shift();
    }
    xIdx.forEach(function(i){
      var x=X(v0+i); /* Pinch-to-zoom: xIdx is visible-window relative. */
      ctx.beginPath();ctx.moveTo(x,T);ctx.lineTo(x,T+ih);ctx.stroke();
    });
    ctx.textAlign='center';ctx.textBaseline='top';ctx.fillStyle=axisCol();
    /* Job 12: dedupe consecutive identical year labels — a safety net
       now that xIdx is the first point of each year (it used to blank
       the duplicate 2024 on 5Y). A duplicate is blanked (its gridline
       stays, only the label goes), so each year appears once. The
       same array feeds the drawn labels and the layout hook. */
    var xLab=xIdx.map(function(i){return n>400?lab[i].slice(0,4):lab[i].slice(5);});
    var _lastLab='';for(var _di=0;_di<xLab.length;_di++){if(xLab[_di]&&xLab[_di]===_lastLab)xLab[_di]='';else if(xLab[_di])_lastLab=xLab[_di];}
    nativeXLabels(ctx,xLab,xIdx.map(function(i){return X(v0+i);}),L,R,W,T+ih+6); /* Pinch-to-zoom: xIdx is visible-window relative. */
    /* Skunkworks 200W MA: shade the weeks whose close finished below
       the MA (subtle red wash, full plot height, under the lines). */
    if(ma&&maVals){
      ctx.fillStyle=psC('rgba(239,68,68,.05)','rgba(185,28,28,.06)');
      var _run=-1;
      /* Pinch-to-zoom: _bi is an ABSOLUTE daily index; only the visible
         window [v0,v1] is shaded, and the run flushes at the window end. */
      for(var _bi=v0;_bi<=v1+1;_bi++){
        var _below=_bi<=v1&&maBelow[maWeekKey(d[_bi][0])];
        if(_below&&_run<0)_run=_bi;
        if(!_below&&_run>=0){
          var _x0=X(_run),_x1=_bi<=v1?X(_bi):X(v1); /* live fixes 1: never past the last data point into the projection area */
          ctx.fillRect(_x0,T,_x1-_x0,ih);
          _run=-1;
        }
      }
    }
    /* Trace a dataset's line. spanGaps bridges nulls into one path
       (S&P, MSTR); without it the line breaks at nulls (Gold). */
    function traceDS(ys,spanGaps){
      if(spanGaps){
        var fx=[],fy=[];
        for(var i=0;i<n;i++){if(ys[i]!=null){fx.push(xs[i]);fy.push(ys[i]);}}
        if(fx.length<2)return;
        ctx.beginPath();nativeTraceLine(ctx,fx,fy,.15,{l:L,t:T,r:L+iw,b:T+ih});ctx.stroke();
      }else{
        var run=[];
        function flush(){
          if(run.length>=2){ctx.beginPath();nativeTraceLine(ctx,run.map(function(p){return p.x;}),run.map(function(p){return p.y;}),.15,{l:L,t:T,r:L+iw,b:T+ih});ctx.stroke();}
          run=[];
        }
        for(var j=0;j<n;j++){
          if(ys[j]!=null)run.push({x:xs[j],y:ys[j]});
          else flush();
        }
        flush();
      }
    }
    /* Fill under the BTC line (non-compare, linear only — Chart.js
       fill:!LOG in the single-dataset case, fill:false when comparing). */
    if(!sx&&!LOG){
      ctx.beginPath();
      nativeTraceLine(ctx,xs,btcYs,.15,{l:L,t:T,r:L+iw,b:T+ih});
      ctx.lineTo(xs[n-1],T+ih);ctx.lineTo(xs[0],T+ih);ctx.closePath();
      ctx.fillStyle=nativeGradientFill(ctx,0,0,W,H);
      ctx.fill();
    }
    /* Lines, in dataset order (BTC first, then comparisons on top). */
    ctx.strokeStyle='#22d3ee';ctx.lineWidth=2;
    if(ma&&maSplit>0){
      /* Skunkworks 200W MA: the in-progress week is dashed. Solid up to
         the week's Monday, dashed from there to the live point.
         Pinch-to-zoom: maSplit is an ABSOLUTE daily index; _ms is the
         split inside the visible window (<=0: the whole window is in
         the in-progress week, so all dashed; >=n: the week starts past
         the window, so all solid). */
      var _ms=maSplit-v0;
      if(_ms<=0){
        ctx.setLineDash([5,4]);
        ctx.beginPath();nativeTraceLine(ctx,xs,btcYs,.15,{l:L,t:T,r:L+iw,b:T+ih});ctx.stroke();
        ctx.setLineDash([]);
      }else if(_ms>=n){
        ctx.beginPath();nativeTraceLine(ctx,xs,btcYs,.15,{l:L,t:T,r:L+iw,b:T+ih});ctx.stroke();
      }else{
        ctx.beginPath();nativeTraceLine(ctx,xs.slice(0,_ms+1),btcYs.slice(0,_ms+1),.15,{l:L,t:T,r:L+iw,b:T+ih});ctx.stroke();
        ctx.setLineDash([5,4]);
        ctx.beginPath();nativeTraceLine(ctx,xs.slice(_ms),btcYs.slice(_ms),.15,{l:L,t:T,r:L+iw,b:T+ih});ctx.stroke();
        ctx.setLineDash([]);
      }
    }else traceDS(btcYs,true);
    if(sx){
      if(spxYs){ctx.strokeStyle='#c4b5fd';ctx.lineWidth=1.6;traceDS(spxYs,true);}
      if(gldYs){ctx.strokeStyle='#facc15';ctx.lineWidth=1.6;traceDS(gldYs,false);}
      if(mstrYs){ctx.strokeStyle='#f97316';ctx.lineWidth=1.6;traceDS(mstrYs,true);}
    }
    /* Skunkworks floor line: solid over completed weeks, dashed over the
       in-progress week (it may sit under the line without breaking it),
       dashed projection past the data, right-edge price tag at the value
       the line ends at. Broken: red, frozen at the last week, no
       projection, no tag. */
    var _rtTags=[]; /* live fixes 1: right-edge tags, drawn together after the floor and MA */
    if(fl&&flVals){
      var flCol=flBrk?psC('#ef4444','#b91c1c'):psC('#22c55e','#15803d');
      /* First daily index in the in-progress week (its Monday); the
         dashed segment starts at the previous point so the step into the
         new week is dashed too. -1 when every week is complete. */
      var _dashFrom=-1;
      /* Pinch-to-zoom: _dashFrom/_solidEnd are ABSOLUTE daily indices,
         found inside the visible window [v0,v1] only. */
      if(flEv&&flEv.inProgressWeek){for(var _di=v0;_di<=v1;_di++){if(d[_di][0]>=flEv.inProgressWeek){_dashFrom=_di;break;}}}
      var _solidEnd=_dashFrom<0?v1:_dashFrom-1; /* last solid index */
      ctx.strokeStyle=flCol;ctx.lineWidth=2;
      var _trace=function(from,to,dashed){ctx.setLineDash(dashed?[5,4]:[]);ctx.beginPath();var _st=false;for(var _i=from;_i<=to;_i++){var _v=flVals[_i];if(_v==null)continue;var _x=X(_i),_y=Y(_v);if(!_st){ctx.moveTo(_x,_y);_st=true;}else ctx.lineTo(_x,_y);}ctx.stroke();ctx.setLineDash([]);};
      if(_solidEnd>=v0)_trace(v0,_solidEnd,false);
      if(_dashFrom>=0&&_solidEnd<v1)_trace(Math.max(v0,_solidEnd),v1,true);
      var _tagV=null;
      /* Pinch-to-zoom: the projection is a forward extension from the last
         data point — it only draws when the last point is in the visible
         window (flExt is zeroed otherwise, so the domain is not extended
         for a projection that is not drawn). */
      if(!flBrk&&flProj&&flProj.length&&v1===d.length-1){
        var _lastV=null;
        for(var _q=v1;_q>=v0;_q--){if(flVals[_q]!=null){_lastV=flVals[_q];break;}}
        if(_lastV!=null){
          ctx.setLineDash([5,4]);
          ctx.beginPath();ctx.moveTo(X(v1),Y(_lastV));
          flProj.forEach(function(pp){ctx.lineTo(X(pp.di),Y(pp.v));});
          ctx.stroke();ctx.setLineDash([]);
          _tagV=flProj[flProj.length-1].v;
        }
      }
      /* Live fixes 1 (28 Nov 2026): no tag on the projection end (it read
         as an unlabelled price a year out). Tag today's support level and
         the break trigger instead, each with its name. Broken: no tags. */
      var _flTags=[];
      if(!flBrk){
        var _fNow=(flEv&&typeof flEv.floorNow==='number')?flEv.floorNow:(typeof fl.floorNow==='number'?fl.floorNow:null);
        var _fTrig=(flEv&&typeof flEv.breakTrigger==='number')?flEv.breakTrigger:(typeof fl.breakTrigger==='number'?fl.breakTrigger:null);
        if(_fNow!=null&&isFinite(_fNow))_flTags.push({v:_fNow,col:flCol,pre:'Support ',kind:'support'});
        if(_fTrig!=null&&isFinite(_fTrig))_flTags.push({v:_fTrig,col:flCol,pre:'Trigger ',kind:'trigger',dash:true});
      }
      _flTags.forEach(function(t){_rtTags.push(t);});
      var _flDisp=floorDisplay(fl);
      window.__BTC_FLOOR={shown:true,broken:flBrk,floorNow:fl.floorNow,trigger:(typeof fl.breakTrigger==='number'?fl.breakTrigger:null),projEnd:_tagV,projTag:false,tags:_flTags.map(function(t){return {kind:t.kind,v:t.v,text:t.pre+fmt(t.v)};}),label:_flDisp.label,asOf:_flDisp.asOf,breakRule:_flDisp.breakRule,brokenNote:_flDisp.brokenNote,inProgressWeek:flEv?flEv.inProgressWeek:null,inProgressDashed:_dashFrom>=0};
    }
    /* Skunkworks 200W MA: orange line (one value per day, the MA of
       that day's week), plus right-edge value tags for the MA and the
       BTC price. The tags are pushed apart when the two values sit
       close together (mockup fix: 27px separation). */
    if(ma&&maVals){
      /* Pinch-to-zoom: the MA line is drawn from the VISIBLE slice only
         (traceDS indexes ys/xs by the visible position), and the tags
         read the last VISIBLE day. */
      var maVis=maVals.slice(v0,v1+1);
      var maYs=maVis.map(function(v){return v==null?null:Y(v);});
      ctx.strokeStyle=psC('#f97316','#c2410c');ctx.lineWidth=2;traceDS(maYs,false);
      _rtTags.push({v:d[v1][1],col:'#22d3ee',pre:'',kind:'btc'});
      if(maVis[maVis.length-1]!=null)_rtTags.push({v:maVis[maVis.length-1],col:psC('#f97316','#c2410c'),pre:'',kind:'ma'});
      window.__BTC_MA200={shown:true,maNow:ma.maNow,priceVsMa:ma.priceVsMaNowPct};
    }
    /* Right-edge tags (floor + MA), spread so none overlap and each sits
       in the same screen order as its value (tag-sort fix, 28 Nov 2026;
       generalised in live fixes 1 for up to four tags). */
    if(_rtTags.length){
      var _tys=ltlSpreadTags(_rtTags.map(function(t){return Y(t.v);}),_rtTags.length>2?21:27,T+9,T+ih-9);
      ctx.font='11px Inter, sans-serif';
      _rtTags.forEach(function(t,_qi){
        var _tt=t.pre+fmt(t.v);
        var _tw=ctx.measureText(_tt).width+14,_th=18;
        var _tx=L+iw-2-_tw,_ty=_tys[_qi]-_th/2;
        if(_ty<T)_ty=T;if(_ty+_th>T+ih)_ty=T+ih-_th;
        ctx.fillStyle=psC('rgba(15,23,42,.92)','#ffffff');
        ctx.strokeStyle=t.col;ctx.lineWidth=1;ctx.setLineDash(t.dash?[3,2]:[]);
        ctx.beginPath();ctx.rect(_tx,_ty,_tw,_th);ctx.fill();ctx.stroke();ctx.setLineDash([]);
        ctx.fillStyle=t.col;ctx.textAlign='left';ctx.textBaseline='middle';
        ctx.fillText(_tt,_tx+7,_ty+_th/2+0.5);
        t.y=_ty+_th/2;t.rect={x:_tx,y:_ty,w:_tw,h:_th}; /* item 5: TA pills stack clear of this tag */
      });
      window.__BTC_LTL_TAGS=_rtTags.map(function(t){return {kind:t.kind,text:t.pre+fmt(t.v),y:t.y};});
    }else window.__BTC_LTL_TAGS=[];
    if(TAGEOM)TAGEOM.rtTags=_rtTags.map(function(t){return t.rect;}).filter(Boolean); /* item 5 */
    /* Live "Now" dot (4px, same as Chart.js pointRadius) on the BTC line. */
    if(viewLive){ctx.beginPath();ctx.arc(xs[n-1],btcYs[n-1],4,0,Math.PI*2);ctx.fillStyle='#22d3ee';ctx.fill();}
    var hov=lineHover-v0;
    if(hov>=0&&hov<n){
      var dots=[['#22d3ee',btcYs],['#c4b5fd',spxYs],['#facc15',gldYs],['#f97316',mstrYs]];
      dots.forEach(function(dp){
        var ys=dp[1];
        if(ys&&ys[hov]!=null){ctx.beginPath();ctx.arc(xs[hov],ys[hov],3,0,Math.PI*2);ctx.fillStyle=dp[0];ctx.fill();}
      });
    }
    linePts={d:d,cmp:cmp};
    /* lo/hi/T/ih/L/iw: the final axis for the price line — post
       nice-tick snap/headroom (linear) or post log-grid snap (log);
       sx = compare % axis (incl. auto-log), marker hidden there. The
       static right-edge tags above were spread without the marker. */
    lineGeom={kind:'daily',pad:{l:L,r:R,t:T,b:B},plotW:iw,plotH:ih,n:n,xs:xs,ys:btcYs,ysSPX:spxYs,ysGLD:gldYs,ysMSTR:mstrYs,hasLive:viewLive,sx:sx,log:LOG,z0:zw.a,z1:zw.b,fullN:d.length,lo:lo,hi:hi,T:T,ih:ih,L:L,iw:iw};
    ZOOMGEOM={x0:xs[0],x1:xs[n-1],z0:zw.a,z1:zw.b,n:d.length};
    window.__BTC_LINE_LAYOUT={kind:'daily',w:W,h:H,padL:L,padR:R,padT:T,padB:B,plotW:iw,plotH:ih,n:n,yTicks:drawnY,xLabels:xIdx.map(function(i){return n>400?lab[i].slice(0,4):lab[i].slice(5);}),hasLive:viewLive,livePrice:viewLive?vd[n-1][1]:null,sx:sx,log:LOG};
    window.__BTC_LINE_HOVER=lineHover;
    nativeTooltipBind(c);
    /* Redraw once Inter loads, so canvas text sharpens (YTD backup pattern). */
    if(!drawDailyNative._fonts&&document.fonts&&document.fonts.load){
      drawDailyNative._fonts=true;
      document.fonts.load('11px Inter').then(function(){if(lineDrawn&&linePts&&linePts.d)drawDailyNative(linePts.d,linePts.cmp);}).catch(function(){});
    }
    /* TA Stage 2: overlays draw here (not at the call site) so tooltip
       hover redraws (redrawNativeLine) repaint them too. */
    taAfterDraw('daily-line');
    drawPriceLine(ctx,lineGeom); /* over TA overlays + static tags, under the tooltip */
    if(hov>=0&&hov<n)drawDailyTooltip(ctx,hov,vd,{sx:sx,S:vS,G:vG,M:vM,s0:cmp.s0,g0:cmp.g0,m0:cmp.m0,hasLive:viewLive},{btc:btcY,spx:spxY,gld:gldY,mstr:mstrY},xs,{btc:btcYs,spx:spxYs,gld:gldYs,mstr:mstrYs},W,T,ih,lineHover);
    return true;
  }catch(e){
    try{window.__BTC_DRAWERR={where:'drawDailyNative',msg:String(e&&e.message||e)};}catch(_){}
    return false;
  }
}

/* Skunkworks 200W MA: test hook for the harness (MA lookup from the
   ta-ma200.json object). Not used by live code. */
P._ma200={at:maAt,key:maWeekKey,map:maWeekMap,belowCompleted:maBelowCompleted,spreadTags:ltlSpreadTags};

/* ===== end Stage 2 Step 2 native 1D line ===== */
/* Skunkworks floor: test hook for the harness (floor value + break rule,
   pure functions of the ta-floor.json object). broken recomputes from
   j.weeks and ignores a stale j.broken flag; display returns the caption
   fields (label, asOf, source, breakRule, brokenNote). Not used by live
   code except through floorDisplay/floorBroken above.
   (The old native-line test hook was dropped in the 21 Nov 2026 rebase:
   the flag it toggled no longer exists after the Chart.js removal.) */
/* NOTE: weekMonday returns the Monday as a 'YYYY-MM-DD' string, not a
   Date: the panel runs inside a vm sandbox in the harness, and a Date
   built there fails `instanceof Date` in the host realm (the pack's
   mondayOf then stringifies it to "Mon Nov 16"). The string form is
   what the pack compares, and no live code needs a Date from this hook
   (floorWeekMonday, the Date form, stays internal). */
function floorWeekMondayISO(ts){return floorIsoDate(floorWeekMonday(ts));}
P._floor={at:floorAt,broken:floorBroken,isWeekComplete:floorIsWeekComplete,weekMonday:floorWeekMondayISO,evaluateBreak:floorEvaluateBreak,display:floorDisplay};

/* Pill-expand morph, 3 Nov 2026: the dialog grows out of the pill that opened it (FLIP:
   measure the pill rect and the dialog's final rect, start the dialog scaled/translated
   to the pill rect, then animate transform + border-radius to the final rect). Reduced
   motion skips the animation entirely and the dialog appears at final size, as before.
   Chart content is drawn at final size throughout; the transform only scales it visually,
   and the chart is resized once the grow finishes. */
function reducedMotion(){try{return window.matchMedia('(prefers-reduced-motion: reduce)').matches;}catch(e){return false;}}
function morphToPill(el){
  var pr=el.getBoundingClientRect(),fr=dlg.getBoundingClientRect();
  if(!pr.width||!pr.height||!fr.width||!fr.height)return null;
  return {dx:pr.left-fr.left,dy:pr.top-fr.top,sx:pr.width/fr.width,sy:pr.height/fr.height};}
function open(from){if(INLINE)return;if(!dlg)build();opener=from||pill;if(menu&&!menu.hidden){var mb=$('mnavBtn');if(mb)mb.click();}
  if(shareApplied){shareApplied=false;}else{restoreView();LOG=false;}clearCandState();clearPriceLine();zoomReset();dim.hidden=false;dlg.hidden=false;
  /* Follow-ups (28 Nov 2026): lock the page behind the open popup
     (html.bc-lock, next to the prd-lock rule in nav.css) so the mouse
     wheel cannot scroll it; the sheet itself still scrolls, and
     overscroll-behavior:contain on .bc-w stops scroll chaining at
     its edges. Removed in close()'s finish(), which runs on every
     close path. Inline mode returns above and never locks.
     Must-fix (28 Nov 2026): the rule locks html ONLY — locking body
     too un-sticks the header, so place() below measured the pill above
     the viewport and the popup opened off-screen on a scrolled page. */
  document.documentElement.classList.add('bc-lock');
  var morph=null;
  if(!reducedMotion()&&opener&&opener.getBoundingClientRect){
    dlg.style.visibility='hidden';place();morph=morphToPill(opener);
    if(morph){dlg.classList.add('bc-morph');dlg.style.transformOrigin='top left';
      dlg.style.transform='translate('+morph.dx+'px,'+morph.dy+'px) scale('+morph.sx+','+morph.sy+')';
      dlg.style.borderRadius='999px';dlg.style.visibility='';
      void dlg.offsetWidth;
      /* Double rAF: the scaled start state must actually paint before the
         transform is cleared, otherwise the browser coalesces the two
         states into one frame and the grow is never seen. */
      requestAnimationFrame(function(){requestAnimationFrame(function(){dlg.style.transform='';dlg.style.borderRadius='';});});
      var done=function(){dlg.removeEventListener('transitionend',done);dlg.classList.remove('bc-morph');nativeResize();};
      dlg.addEventListener('transitionend',done);}
    else{dlg.style.visibility='';place();}
  } else {place();}
  head();[pill,mp,document.getElementById('btcLive')].forEach(function(e){e&&e.setAttribute('aria-expanded','true');});
  $('bcRr').textContent='Loading…';$('bcX').focus();
  /* BTC chart fixes (28 Nov 2026, SHOULD 3): the 1D view needs only the
     intraday feed, not the six daily files getData() waits on — so the
     first draw happens at once and DATA loads in the background for the
     range views. A DATA failure no longer blanks the open: 1D still
     draws, and a range view shows a retry (drawDaily/showDataError). */
  getData().then(function(){if(dlg&&!dlg.hidden)draw();}).catch(function(){if(dlg&&!dlg.hidden)draw();});
  draw();}
function close(){if(INLINE)return;if(!dlg||dlg.hidden)return;
  clearPriceLine(); /* dialog close clears the marker */
  closeMoreMenu();
  var finish=function(){cancelNativeResize();dlg.hidden=true;dim.hidden=true;document.documentElement.classList.remove('bc-lock');dlg.classList.remove('bc-morph');dlg.style.transform='';dlg.style.borderRadius='';
    [pill,mp,document.getElementById('btcLive')].forEach(function(e){e&&e.setAttribute('aria-expanded','false');}); /* Batch B bug 2: open() sets btcLive true; close() must reset it */
    var o=opener&&opener.offsetParent?opener:pill;if(o&&o.offsetParent)o.focus();};
  if(!reducedMotion()&&opener&&opener.getBoundingClientRect){
    var m=morphToPill(opener);
    if(m){dlg.classList.add('bc-morph');dlg.style.transformOrigin='top left';
      dlg.style.transform='translate('+m.dx+'px,'+m.dy+'px) scale('+m.sx+','+m.sy+')';
      dlg.style.borderRadius='999px';
      var done=false,fin=function(){if(done)return;done=true;dlg.removeEventListener('transitionend',fin);finish();};
      dlg.addEventListener('transitionend',fin);setTimeout(fin,550);return;}}
  finish();}
/* SHOULD 2: head-only refresh for the 30s staleness ticker in the loader
   (markStale) — updates the age/STALE text without redrawing the chart,
   so a tooltip the viewer is reading is never reset by the clock. */
P.head=function(){if(dlg&&!dlg.hidden)head();};
/* Wire live-price refresh + open/close into the eager pill bridge.
   onLive mirrors the old paint() tail: head + tick flash on the popover
   price, then redraw when a chart is showing. */
var lastPaintUsdPanel=null;
P.onLive=function(){if(!dlg||dlg.hidden)return;head();
  var px=$('bcPx');
  if(px&&lastPaintUsdPanel!==null&&live.usd!==lastPaintUsdPanel){
    px.style.color=live.usd>=lastPaintUsdPanel?'#22c55e':'#ef4444';
    (function(el){setTimeout(function(){el.style.color='';},700);})(px);
  }
  lastPaintUsdPanel=live.usd;
  if(lineDrawn||lineRetry||candViewActive())draw();};
P.redraw=function(){if(dlg&&!dlg.hidden)draw();};
P.isOpen=function(){return !!dlg&&!dlg.hidden;};
P.remount=mountInline;
P.open=open;P.close=close;
/* Test hook for the pinch-to-zoom harness (headless Node): the pure
   window math + the gesture binders, driven by the harness with a stub
   canvas and a stub DOM. setState puts the panel into a candle or line
   view for the harness (the real code reaches those states through the
   pill handlers). Not used by any live code path. */
window.__BTC_ZOOM={state:function(){return {f0:ZOOM.f0,f1:ZOOM.f1,key:ZOOM.key};},key:zoomKey,reset:zoomReset,view:zoomWindow,set:zoomSetWindow,around:zoomAroundCentre,pinch:zoomPinch,isFull:zoomIsFull,frac:zoomFracIndex,geom:function(){return ZOOMGEOM;},bindZoom:bindZoomListeners,bindCand:bindCandListeners,bindLine:nativeTooltipBind,redraw:redrawZoom,setState:function(s){if(s.rng!=null)rng=s.rng;if(s.ct!=null)CT=s.ct;if(s.rgct!=null)RGCT=s.rgct;if(s.lineDrawn!=null)lineDrawn=s.lineDrawn;if(s.dlg!=null)dlg=s.dlg;if(s.geom!=null)ZOOMGEOM=s.geom;if(s.lineGeom!=null)lineGeom=s.lineGeom;if(s.candGeom!=null)CANDGEOM=s.candGeom;}};
P.panelReady=true;
/* V2 6 Nov 2026: inline mount. On a page with a #bcInline host, build the
   chart once and show it there on page load — no pill, no dialog, no dim.
   Same data, same ranges (1D..Max), same candles, same compare toggles. */
function mountInline(){if(!INLINE)return;if(shareApplied){shareApplied=false;}else restoreView();if(!dlg)build();dlg.hidden=false;
  /* SHOULD 3, as in open(): 1D draws at once; DATA loads in the background. */
  getData().then(function(){if(dlg&&!dlg.hidden)draw();}).catch(function(){if(dlg&&!dlg.hidden)draw();});
  draw();}
if(INLINE)mountInline();
})();
/* re-land on #section after async content shifts layout (e.g. /#benchmarks, /#rules from other pages) */
window.addEventListener('load',function(){var h=location.hash.slice(1);if(!h)return;var el=document.getElementById(h);if(!el)return;
  [400,1500].forEach(function(t){setTimeout(function(){if(location.hash.slice(1)===h&&Math.abs(el.getBoundingClientRect().top)>120)el.scrollIntoView();},t);});});
