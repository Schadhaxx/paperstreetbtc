(function(){ if(!window.PSBook) return; PSBook.ready.then(function(BK){
  /* Stock quotes come from a cached prices.json written every 5 min by a GitHub Action; visitors never call the quote API. */
  /* No stored values: holdings + receivable cash come from the ledger (ledger.js) via PSBook; ASOF = latest close in the site's own history.json */
  var ASOF=BK.last;
  var CLOSE=BK.close(ASOF);
  var PRIOR=(ASOF===todayET()&&BK.dates.length>1)?BK.dates[BK.dates.length-2]:ASOF; /* yesterday's close once today's row exists */
  function todayET(){return ET.today();}
  var PF=[
    {name:'Berkshire Killer',start:'$40k BTC / $20k STRC / $30k TSLA / $10k PLTR',key:'berkshire'},
    {name:'Hodler Jam Sandwich',start:'$70k BTC / $10k STRC / $20k MSTR',key:'hodlr'},
    {name:'Hedge Fund Killer',start:'$55k BTC / $35k MSTR / $10k STRC',key:'hf'},
    {name:'Saylor Moon',start:'$50k MSTR / $50k STRC',key:'saylor'}
  ];
  var root=document.getElementById('pfLive'); if(!root) return;
  /* Vehicle toggle, Day 3: one shared mode, driven by the 'psvehicle'
     event from vehicle.js (tracker toggle) or the chart popover.
     vehicle!=='SPOT' implies vehLoaded: vehicle.js keeps ETF buttons
     disabled until vehicle-daily.json has loaded, and forces Spot if
     the file fails, so this code never shows spot values in ETF mode. */
  var vehicle='SPOT', vehLoaded=false;
  window.addEventListener('psvehicle',function(e){vehicle=e.detail.vehicle||'SPOT';vehLoaded=!!e.detail.loaded;render();});
  window.addEventListener('psdatayear',function(){render();}); /* btc-daily.json end known: the live year label may move (BK.dataYear) */
  function vehPriceDate(d){if(!vehLoaded||vehicle==='SPOT')return null;var ds=BK.vehicleDates[vehicle];if(!ds||!ds.length)return null;var out=null;for(var i=0;i<ds.length;i++){if(ds[i]<=d)out=ds[i];else break;}return out||ds[0];}
  function vehPx(d){var pd=vehPriceDate(d);if(pd==null)return null;return BK.vehicleMaps[vehicle][pd];}
  function vehPrevPx(d){var pd=vehPriceDate(d);if(pd==null)return null;var ds=BK.vehicleDates[vehicle],i=ds.indexOf(pd);if(i>0)return BK.vehicleMaps[vehicle][ds[i-1]];return BK.vehicleMaps[vehicle][pd];}
  function navPrior(p){var d=mode==='me'?mePrior():PRIOR;return (vehicle!=='SPOT'&&vehLoaded)?BK.navV(p.key,d,vehicle):BK.nav(p.key,d);}
  /* Year view (§2): the displayed year is the latest session's year in
     live mode, the month-end's year in month-end mode. The card's YTD is
     the value vs the NAV at that year's base (not vs the $100k start). */
  function dispYear(){return mode==='me'?+ME_D.slice(0,4):(BK.dataYear?BK.dataYear():+ASOF.slice(0,4));} /* live: the BTC panel's dataYear rule (last shipped close, book.js dataYear) */
  function navYearBase(p){var yb=BK.yearBase(dispYear());return (vehicle!=='SPOT'&&vehLoaded)?BK.navV(p.key,yb,vehicle):BK.nav(p.key,yb);}
  /* Since launch (§2 item 10): the NAV at the launch base (31 Dec
     2025, $100,000). The pf-sub keeps the full story once the year
     view rolls. */
  function navLaunch(p){var lb=window.PSLEDGER&&PSLEDGER.base;return (vehicle!=='SPOT'&&vehLoaded)?BK.navV(p.key,lb,vehicle):BK.nav(p.key,lb);}

  var btcSrc='CoinGecko',live={BTC:null}, src={}, prev={}, open={}, btcTime=null, btcChg=null, stkTime=null, lastTs=0;
  function anyLive(){return !!live.BTC||['MSTR','STRC','TSLA','PLTR'].some(function(k){return !!live[k];});}
  /* Month-end mode: date from prices.json monthEnd (workflow: last actual trading session <= prior ET month's last calendar day); prices = that session's close in history.json
     (prices.json monthEnd closes only if the session is not in history yet). Until prices.json loads: the latest completed month-end in history. */
  var MONTHEND={}, PTS=BK.points(); (function(){var d=PTS.filter(function(x){return x!==PSLEDGER.base&&x!==BK.last;}).pop()||BK.last;MONTHEND[d]=BK.close(d);})();
  var MN=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  /* until prices.json loads, fall back to the latest static month-end */
  var mode='live', ks=Object.keys(MONTHEND).sort(), ME_D=ks[ks.length-1], ME=MONTHEND[ME_D];
  function fmtD(iso){var p=iso.split('-');return MN[+p[1]-1]+' '+(+p[2])+', '+p[0];}
  function meLabel(){return fmtD(ME_D);}
  /* Session before the month-end date: the delta in month-end mode is the
     month-end day's move, so it is measured vs the prior session, not vs
     PRIOR (the session before the live ASOF). ME_D may come from
     prices.json monthEnd and not yet be in BK.dates. */
  function mePrior(){var i=BK.dates.indexOf(ME_D);if(i>0)return BK.dates[i-1];var out=null;for(var j=0;j<BK.dates.length;j++){if(BK.dates[j]<ME_D)out=BK.dates[j];else break;}return out||ME_D;}
  /* 'today' only while today's NYSE session is open (pre-market through after-hours end, 5 PM on early-close days); once the session has ended, the honest 'since <prior close>' */
  /* Pepper (Dec 9): 'since Dec 8, 2026' joined with &nbsp; so it never splits at 390px (no extra spans — datatest reads the first .pf-sub span). */
  function chgLabel(){if(mode==='me')return 'since&nbsp;'+fmtD(mePrior()).replace(/ /g,'&nbsp;');return (ASOF===todayET()&&ET.session(ASOF)&&mktOpen())?'today':'since&nbsp;'+fmtD(PRIOR).replace(/ /g,'&nbsp;');}
  /* '(live)' only while stocks are trading or the BTC price is fresh (< 3 min) */
  /* one rule for every label: stock quotes count as live only while the market is open AND prices.json is < 30 min old */
  function stocksFresh(){return mktOpen()&&cacheUpd>0&&Date.now()-cacheUpd<30*60*1000&&Object.keys(src).some(function(k){return src[k];});}
  function isLive(){return mode!=='me'&&(stocksFresh()||(live.BTC&&lastTs&&Date.now()-lastTs<180000));}
  function ytdLabel(){return dispYear()+' YTD'+(!isLive()?'':stocksFresh()?' (live)':' (BTC live)');} /* the year prefix is §2; the "(live)" suffix is the original liveness signal, restored — it only shows while the data is actually live */
  window.PSLiveLabel=function(){return isLive();};window.PSMktOpen=function(){return stocksFresh();};
  function asOfLabelOrig(){if(mode==='me')return 'Month-end close · '+meLabel();
    if(!anyLive()||!(cacheUpd||lastTs))return 'Last close · '+fmtD(ASOF);
    if(!stocksFresh())return 'BTC live · stocks at '+fmtD(ASOF)+' close · '+(live.BTC?'BTC updated ':'updated ')+ET.time(new Date(lastTs||cacheUpd)); /* Dwight item 11 (17 Dec 2026): name whose clock each 'updated' is — this one is the BTC tick, cacheLabel's is the stock cache */
    return 'Live market value · stocks updated '+ET.time(new Date(cacheUpd||lastTs));}
  /* Last-good history fallback (book.js bk5): cached closes must never
     read as live, so the stale as-of leads every label built from
     asOfLabel() (pulse note, pf-note, and the YTD chart via PSLive). */
  function staleNote(){return BK.stale?('Live history unavailable — last saved closes as of '+fmtD(BK.asOf||ASOF)+' · '):'';}
  function asOfLabel(){var s=staleNote()+asOfLabelOrig();return (vehicle!=='SPOT'&&vehLoaded)?s+' · You are in '+vehicle+' mode':s;}
  function px(a){if(a==='BTC'&&vehicle!=='SPOT'&&vehLoaded){var vp=vehPx(mode==='me'?ME_D:todayET());if(vp!=null)return vp;}
    if(mode==='me'){var hc=BK.close(ME_D);if(hc&&hc[a])return hc[a];if(ME&&ME[a])return ME[a];}return live[a]||CLOSE[a];}
  function lbl(a){if(a==='BTC'&&vehicle!=='SPOT'&&vehLoaded){var pd=vehPriceDate(mode==='me'?ME_D:todayET());return vehicle+' · '+(mode==='me'?'close '+meLabel().replace(/, \d+$/,''):'latest close '+(pd?fmtD(pd).replace(/, \d+$/,''):''))+(pd&&pd<BK.last?' (latest available)':'');}
    if(mode==='me')return 'close '+meLabel().replace(/, \d+$/,'');if(a==='BTC')return live.BTC?'live '+btcSrc:'last close '+fmtD(ASOF).replace(/, \d+$/,'');return src[a]||'last close '+fmtD(ASOF).replace(/, \d+$/,'');}
  function hhmm(t){return ET.time(new Date(t*1000));}
  function mktOpen(){var p=new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',weekday:'short',hour:'numeric',minute:'numeric',hour12:false}).formatToParts(new Date()),o={};p.forEach(function(x){o[x.type]=x.value;});
    var mins=(+o.hour%24)*60+(+o.minute);var cm=ET.closeMin(ET.today());return cm>0&&mins>=235&&mins<=(cm<960?1020:1215);}   /* pre-market 3:55 AM to after-hours end (8:15 PM; 5:00 PM on early-close days) */
  var stkLoaded=false, cacheUpd=0, JSONURL=BK.DATA+'prices.json';
  function cacheLabel(){if(!cacheUpd)return '';var st=mktOpen()&&(Date.now()-cacheUpd>30*60*1000);
    var age=st?Math.round((Date.now()-cacheUpd)/60000):0;
    return 'Stocks: cached · stock cache updated '+ET.time(new Date(cacheUpd))+(st?' (stale — cache is '+age+' min old)':'');}
  function tick(){if(document.hidden)return;if(!stkLoaded||mktOpen())loadStocks();}
  function loadStocks(){
    stkLoaded=true;
    var c=window.AbortController?new AbortController():null,t=c?setTimeout(function(){c.abort();},8000):0;
    fetch(JSONURL+'?t='+Date.now(),{cache:'no-store',signal:c?c.signal:undefined})
    .then(function(r){clearTimeout(t);if(!r.ok)throw new Error(r.status);return r.json();})
    .then(function(d){var u=Date.parse(d&&d.updated);if(u>0)cacheUpd=u;var S=(d&&d.stocks)||{};
      ['MSTR','STRC','TSLA','PLTR','SPY','QQQ','BRK.B','GLD'].concat(CLOSE.META?['META']:[]).forEach(function(T){var q=S[T];if(!q||typeof q.c!=='number'||!(q.c>0))return;
        var qt=q.t?q.t*1000:Date.now();if(qt>Date.now())qt=Date.now();/* stock quote times must not set lastTs: it labels the BTC tick */
        live[T]=q.c;prev[T]=(typeof q.pc==='number'&&q.pc>0)?q.pc:null;
        /* Slice 5: a quote is stale when its own timestamp is >30 min old
           during market hours (same 30-min rule as stocksFresh, but per
           symbol — a single frozen quote must not read as live just
           because prices.json itself is fresh). The age comes from the
           quote's own timestamp, never guessed. q.src names a fallback
           source (Yahoo) so a fallback price is visibly not the primary. */
        var sqStale=mktOpen()&&qt>0&&(Date.now()-qt>30*60*1000), sqAge=sqStale?Math.round((Date.now()-qt)/60000):0;
        src[T]='cached '+(q.t?hhmm(q.t):'')+(q.src?' · '+q.src:'')+(sqStale?' (stale, '+sqAge+' min ago)':'');});
      stkTime=cacheUpd?ET.time(new Date(cacheUpd)):null;
      var b=d&&d.btc,bt=b&&b.time?Date.parse(b.time):0;if(!live.BTC&&b&&b.usd>0&&bt>0&&Date.now()-bt<15*60*1000){live.BTC=b.usd;btcChg=(typeof b.chg24h==='number')?b.chg24h:null;btcSrc='cached '+(b.src||'');btcTime=ET.time(new Date(bt));lastTs=bt;} /* stale cached BTC (>15 min, covers raw CDN max-age=300) never paints as live */
      else if(b&&btcChg===null&&typeof b.chg24h==='number')btcChg=b.chg24h; /* fallback (e.g. Coinbase) price arrived first: use the saved 24h move for % today */
      var me=d&&d.monthEnd;if(me&&me.date&&me.px&&me.px.BTC&&me.v>=3){MONTHEND[me.date]=me.px;ME_D=me.date;ME=me.px;} /* use the saved month-end session date, not a client-computed weekday */
      render();})
    .catch(function(){clearTimeout(t);/* keep last good prices; ASOF close if never loaded */render();});
  }
  function mp(v){return v.toLocaleString('en-US',{style:'currency',currency:'USD',minimumFractionDigits:2,maximumFractionDigits:2});}
  function m(v){return v.toLocaleString('en-US',{style:'currency',currency:'USD',maximumFractionDigits:0});}
  /* Review fix (Dec 9, Site Launch b): the card meta line is three
     no-wrap segments (<i>, so .pf-sub span still finds the first pct);
     the ' · ' separator is each segment's ::before, and the segment that
     starts a line has its dot clipped (styles.css .pf-segs), so a
     wrapped line never ends — or starts — with a dangling '·'. */
  function pct(x){if(Math.abs(x*100)<0.005)x=0;return '<span class="'+(x>=0?'up':'down')+'">'+(x>=0?'+':'')+(x*100).toFixed(2)+'%</span>';}
  /* Shared valuation: used by tracker cards AND the pulse strip */
  /* holdings + receivable actually held: at the month-end session in month-end mode, as of today (ET) in live mode */
  function held(p){var d=mode==='me'?ME_D:todayET();return (vehicle!=='SPOT'&&vehLoaded)?BK.atV(p.key,d,vehicle):BK.at(p.key,d);}
  function compute(p){
    var q=held(p), v=q.cash, y=q.cash;
    Object.keys(q.h).forEach(function(a){var u=q.h[a],c=px(a);v+=u*c;
      /* yesterday: BTC from CoinGecko 24h change; stocks from Finnhub prior close (pc); fallback -> move 0 */
      var yc=c;
      if(mode==='me'){y+=u*c;return;}
      if(a==='BTC'){if(vehicle!=='SPOT'&&vehLoaded){var pp=vehPrevPx(mode==='me'?ME_D:todayET());if(pp!=null)yc=pp;}
        else if(live.BTC&&btcChg!==null)yc=c/(1+btcChg/100);}
      else if(live[a]&&prev[a])yc=prev[a];
      y+=u*yc;});
    return {v:v,y:y,move:v/y-1};
  }
  var ORDER=['Hedge Fund Killer','Berkshire Killer','Hodler Jam Sandwich','Saylor Moon'];
  /* Part 3, deployed 26 Oct 2026: weekend Pulse label, once, not repeated.
     Weekend mode = today (ET) is Sat/Sun, base close is the preceding Friday, live mode.
     In weekend mode each Pulse bubble shows value + % only, and the explanation lives
     once in the Pulse note below the grid. Weekdays, month-end mode, calculations,
     base dates, and tracker cards are unchanged. */
  function weekendPulse(){
    if(mode==='me')return false;
    var wd=new Date(todayET()+'T12:00:00Z').getUTCDay();
    var awd=new Date(ASOF+'T12:00:00Z').getUTCDay();
    return (wd===0||wd===6)&&awd===5&&PRIOR===ASOF;
  }
  function renderPulse(){
    var g=document.getElementById('pulseGrid'); if(!g) return;
    var wk=weekendPulse(),h='';
    ORDER.forEach(function(n){var p=PF.filter(function(x){return x.name===n;})[0],r=compute(p),ok=mode!=='me'&&navPrior(p)>0;
      h+='<a class="pulse-card" href="#tracker" data-k="'+p.key+'"><span class="pulse-name">'+n+'</span><span class="pulse-val">'+m(r.v)+'</span><span class="pulse-chg">'+(ok?pct(r.v/navPrior(p)-1)+(wk?'':' '+chgLabel()):'—')+'</span></a>';});
    patch(g,h,'.pulse-card','k',['.pulse-val','.pulse-chg']);
    var stk=Object.keys(src).some(function(k){return src[k];});
    if(mode==='me'){document.getElementById('pulseNote').textContent=asOfLabel()+' · all prices at month-end close';return;}
    if(wk){document.getElementById('pulseNote').textContent=staleNote()+'Weekend move · BTC only · Stocks closed at Friday, '+fmtD(ASOF)+' close · BTC live'+(cacheLabel()?' · '+cacheLabel():'');return;}
    document.getElementById('pulseNote').textContent=asOfLabel()+' · BTC: '+(live.BTC?btcSrc+' (every 60s)'+(btcChg!==null?', move = since daily close':', move since daily close n/a'):'last close')+' · stocks: '+(stk?'cached (every 5 min), move vs prior close':'last close, move 0')+(cacheLabel()?' · '+cacheLabel():'');
  }
  /* Shared live state for the YTD chart: same compute() as tracker + pulse */
  var KEYS=['berkshire','hodlr','hf','saylor'];
  function liveState(){var o={vehicle:vehicle,vehicleLoaded:vehLoaded,sleeves:{},btc:live.BTC||null,spy:live.SPY||null,qqq:live.QQQ||null,brk:live['BRK.B']||null,mstr:live.MSTR||null,gold:live.GLD||null,btcTime:live.BTC?btcTime:null,
      stocksLive:['MSTR','STRC','TSLA','PLTR'].some(function(k){return !!src[k];}),stkTime:stkTime,label:asOfLabel(),meLabel:meLabel(),ts:lastTs,mode:mode,meDate:ME_D,me:ME};
    PF.forEach(function(p,i){o.sleeves[KEYS[i]]=compute(p).v;});return o;}
  window.PSLive={state:liveState};
  /* Update text/numbers in place, matching cards by their data key (not position). Rebuild only if the set of keys changes.
     Existing nodes keep focus, hover, open state and in-flight taps. */
  function patch(host,html,sel,key,parts){var t=document.createElement('div');t.innerHTML=html;var nw=t.querySelectorAll(sel),cur={},ks=[],nk=[];
    [].forEach.call(host.querySelectorAll(sel),function(c){cur[c.dataset[key]]=c;ks.push(c.dataset[key]);});
    [].forEach.call(nw,function(c){nk.push(c.dataset[key]);});
    if(ks.join('|')!==nk.join('|')){host.innerHTML=html;return;}
    [].forEach.call(nw,function(b){var a=cur[b.dataset[key]];parts.forEach(function(q){var x=a.querySelector(q),y=b.querySelector(q);if(x&&y&&x.innerHTML!==y.innerHTML)x.innerHTML=y.innerHTML;});});}
  var RM=window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches;
  function toggle(c){var i=c.dataset.i;open[i]=!open[i];c.classList.toggle('open',!!open[i]);c.setAttribute('aria-expanded',open[i]?'true':'false');
    if(open[i])setTimeout(function(){var r=c.getBoundingClientRect();if(r.bottom>window.innerHeight||r.top<0)c.scrollIntoView({behavior:RM?'auto':'smooth',block:'nearest'});},RM?0:180);}
  function render(){
    renderPulse();
    try{window.dispatchEvent(new CustomEvent('pslive',{detail:liveState()}));}catch(e){}
    var html='';
    PF.forEach(function(p,i){
      var v=compute(p).v, q=held(p), rows='';
      var ow={};p.start.split(' / ').forEach(function(x){var q=x.match(/\$(\d+)k (\w+)/);if(q)ow[q[2]]=+q[1];});
      var hd=mode==='me'?ME_D:todayET(),rg=BK.regimeOn&&BK.regimeOn(p.key,hd);
      if(rg){ow={};Object.keys(rg.target).forEach(function(a){ow[a]=Math.round(rg.target[a]*100);});}
      Object.keys(q.h).forEach(function(a){var u=q.h[a],val=u*px(a),an=(a==='BTC'&&vehicle!=='SPOT'&&vehLoaded)?'BTC ('+vehicle+')':a;
        rows+='<tr><td>'+an+'</td><td>'+mp(px(a))+' <em>'+lbl(a)+'</em>'+'</td><td>'+m(val)+'</td><td>'+(ow[a]!=null?ow[a]+'%':'')+'</td><td>'+(val/v*100).toFixed(1)+'%</td></tr>';});
      rows+='<tr><td>'+(rg?'Dividend receivable (cash)':'STRC div receivable (cash)')+'</td><td></td><td>'+m(q.cash)+'</td><td></td><td>'+(q.cash/v*100).toFixed(1)+'%</td></tr>';
      html+='<div class="pf-card'+(open[i]?' open':'')+'" data-i="'+i+'" role="button" tabindex="0" aria-expanded="'+(open[i]?'true':'false')+'"><div class="pf-head"><span class="pf-name">'+p.name+'</span><span class="pf-val">'+m(v)+'</span>'+
        '<span class="pf-sub"><i class="pf-segs"><i class="pf-seg">'+chgLabel()+'&nbsp;'+pct(v/navPrior(p)-1)+'</i> <i class="pf-seg">'+ytdLabel().replace(/ /g,'&nbsp;')+'&nbsp;'+pct(v/navYearBase(p)-1)+'</i> <i class="pf-seg">Since&nbsp;launch&nbsp;'+pct(v/navLaunch(p)-1)+'</i></i></span></div>'+
        '<div class="pf-tbl-wrap"><table class="pf-tbl"><tr><th>Asset</th><th>Price</th><th>Value</th><th>'+(rg?'2027 target':'Original')+'</th><th>Live</th></tr>'+rows+'</table></div><p class="pf-start">Launched January 2026 with $100,000 (priced at the 31 Dec 2025 close): '+p.start+'.</p><span class="pf-toggle" aria-hidden="true"><svg class="pf-chev" viewBox="0 0 16 16" width="16" height="16"><path d="M8 3v10M3 8h10" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></span></div>';
    });
    patch(root.querySelector('.pf-grid'),html,'.pf-card','i',['.pf-val','.pf-sub','.pf-tbl-wrap','.pf-start']);
    var ytdNote=dispYear()+' YTD vs the 31 Dec '+(dispYear()-1)+' close.';
    /* Early January (§2 item 4, nit): the hero's year-start note also
       belongs on the portfolio cards — before the first month-end the
       current-year figures rest on two points (year base + latest
       close). Live mode only; a month-end view into a past year has
       a full year behind it. */
    var ejNote='';if(mode!=='me'){var _n=0;BK.dates.forEach(function(d){if(+d.slice(0,4)===dispYear())_n++;});if(_n<=2)ejNote=' '+dispYear()+' has just started — the figures fill in as the year goes on.';}
    root.querySelector('.pf-note').textContent=mode==='me'?asOfLabel()+'. All prices at the month-end close; switch to Live for current prices. Holdings computed from the ledger as of the date shown. '+ytdNote+' Tap a portfolio for holdings.':asOfLabel()+'. BTC: '+(live.BTC?btcSrc+', refreshed every 60s':'last close '+fmtD(ASOF))+'. '+(Object.keys(src).some(function(k){return src[k];})?(cacheLabel()||'Stocks: cached'):'Stocks: last close '+fmtD(ASOF))+'. Holdings computed from the ledger as of the date shown. '+ytdNote+ejNote+' Tap a portfolio for holdings.';
  }
  root.addEventListener('click',function(e){
    var c=e.target.closest('.pf-card'); if(c)toggle(c);
  });
  root.addEventListener('keydown',function(e){
    var c=e.target.closest&&e.target.closest('.pf-card'); if(!c||(e.key!=='Enter'&&e.key!==' '))return;
    e.preventDefault(); toggle(c);
  });
  window.addEventListener('btcprice',function(e){live.BTC=e.detail.usd;btcChg=(typeof e.detail.chg==='number')?e.detail.chg:btcChg;btcTime=e.detail.time;btcSrc=e.detail.src||'CoinGecko';lastTs=Date.now();render();});
  document.querySelectorAll('#modeToggle .bench-btn').forEach(function(b){b.addEventListener('click',function(){mode=b.dataset.mode;
    document.querySelectorAll('#modeToggle .bench-btn').forEach(function(x){x.classList.toggle('active',x.dataset.mode===mode);});
    if(mode==='live')loadStocks();render();});});
  render(); tick(); setInterval(tick,5*60*1000);
  document.addEventListener('visibilitychange',function(){if(!document.hidden&&mktOpen())loadStocks();});
}).catch(function(e){var n=document.getElementById('pulseNote');if(n)n.textContent='Price history unavailable';}); })();
