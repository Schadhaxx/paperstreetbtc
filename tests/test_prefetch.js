#!/usr/bin/env node
/* Prefetch + asset-budget tests (19 Dec 2026).
   Run: node tests/test_prefetch.js
   Loads assets/js/ps-prefetch.js in a stubbed browser (node vm) and
   pins the guard rails: allowlist only (hidden video page can never
   be prefetched), data-saver / slow-connection gates, same-origin,
   dedupe + cap, no self-prefetch. Also checks the script tag is on
   exactly the five public pages (not video/me/custom/recap months)
   and that tools/asset_budget.py passes on this tree and fails on a
   deliberately breached budget. */
const fs=require('fs'),path=require('path'),vm=require('vm'),cp=require('child_process');
const R=path.join(__dirname,'..');
let n=0,f=0;const chk=(name,ok,info)=>{n++;if(!ok){f++;console.log('FAIL',name,info===undefined?'':JSON.stringify(info));}else console.log('PASS',name);};
const src=fs.readFileSync(path.join(R,'assets/js/ps-prefetch.js'),'utf8');

function load(opts){
  opts=opts||{};
  const links=[],listeners={};
  const loc=new URL(opts.url||'https://paperstreetbtc.com/');
  const document={
    hidden:!!opts.hidden, readyState:'complete',
    head:{appendChild:l=>links.push(l)},
    createElement:()=>({}),
    addEventListener:(t,fn)=>{listeners[t]=fn;},
    querySelector:()=>opts.firstMonth||null
  };
  const window={addEventListener:()=>{},
    requestIdleCallback:opts.idle===false?undefined:(fn)=>{window.__idle=fn;}};
  const navigator={};
  if(opts.conn!==undefined) navigator.connection=opts.conn;
  const sandbox={window,document,navigator,location:loc,URL,console,
    setTimeout,clearTimeout};
  window.window=window;
  vm.createContext(sandbox);
  vm.runInContext(src,sandbox);
  return {api:window.__psPrefetch,links,listeners,window,navigator};
}
const anchor=(href,attrs)=>({getAttribute:k=>k==='href'?href:(attrs&&attrs[k])||null,
  hasAttribute:k=>!!(attrs&&attrs[k]!==undefined)});

// Allowlist: five public pages + recap months, nothing else.
{
  const {api}=load();
  ['/','/index.html','/screener.html','/clock/','/clock/index.html',
   '/compare/','/recap/','/recap/2026-12/','/recap/2026-12/index.html']
    .forEach(p=>chk('allowed '+p,api.pathAllowed(p)===true));
  ['/video.html','/me/','/me/index.html','/custom/','/custom/index.html',
   '/recap/2026-13x/','/assets/data/prices.json','/sitemap.xml','/proposals/']
    .forEach(p=>chk('denied '+p,api.pathAllowed(p)===false));
}
// Connection gates.
chk('no Network API (Safari) -> idle allowed',load().api.connLevel()==='idle');
chk('saveData -> none',load({conn:{saveData:true,effectiveType:'4g'}}).api.connLevel()==='none');
chk('slow-2g -> none',load({conn:{effectiveType:'slow-2g'}}).api.connLevel()==='none');
chk('2g -> none',load({conn:{effectiveType:'2g'}}).api.connLevel()==='none');
chk('3g -> intent only',load({conn:{effectiveType:'3g'}}).api.connLevel()==='intent');
chk('4g -> idle',load({conn:{effectiveType:'4g'}}).api.connLevel()==='idle');
// Anchor eligibility.
{
  const {api}=load();
  chk('nav link eligible',api.anchorEligible(anchor('screener.html')));
  chk('hidden video link NOT eligible',!api.anchorEligible(anchor('video.html')));
  chk('hash-only not eligible',!api.anchorEligible(anchor('#sleeves')));
  chk('external not eligible',!api.anchorEligible(anchor('https://x.com/PaperstreetBTC')));
  chk('target=_blank not eligible',!api.anchorEligible(anchor('clock/index.html',{target:'_blank'})));
  chk('download not eligible',!api.anchorEligible(anchor('clock/index.html',{download:''})));
  chk('rel=external not eligible',!api.anchorEligible(anchor('clock/index.html',{rel:'external'})));
  chk('recap month eligible from home',api.anchorEligible(anchor('recap/2026-12/index.html')));
}
// Prefetch mechanics: dedupe, self-skip, cap, link shape.
{
  const {api,links}=load(); // on home
  chk('prefetch desk',api.prefetch('/screener.html')===true);
  chk('dedupe desk',api.prefetch('/screener.html')===false);
  chk('no self-prefetch /',api.prefetch('/')===false);
  chk('no self-prefetch /index.html',api.prefetch('/index.html')===false);
  chk('video never prefetched',api.prefetch('/video.html')===false);
  chk('cross-origin never',api.prefetch('https://example.com/screener.html')===false);
  chk('one link added',links.length===1,links.length);
  chk('link is document prefetch',links[0].rel==='prefetch'&&links[0].as==='document'&&links[0].href==='/screener.html',links[0]);
  ['/clock/','/compare/','/recap/','/recap/2026-12/','/recap/2026-11/'].forEach(p=>api.prefetch(p));
  chk('cap at 6',api.count()===6&&api.prefetch('/recap/2026-10/')===false,api.count());
}
// Idle: home warms Desk+Clock on 4g; nothing on saveData/3g/hidden.
{
  const a=load({conn:{effectiveType:'4g'}}); a.window.__idle();
  chk('idle home -> desk+clock',a.links.map(l=>l.href).join()==='/screener.html,/clock/',a.links.map(l=>l.href));
  const b=load({conn:{saveData:true,effectiveType:'4g'}}); b.window.__idle();
  chk('idle saveData -> nothing',b.links.length===0);
  const c=load({conn:{effectiveType:'3g'}}); c.window.__idle();
  chk('idle 3g -> nothing',c.links.length===0);
  const d=load({conn:{effectiveType:'4g'},hidden:true}); d.window.__idle();
  chk('idle hidden tab -> nothing',d.links.length===0);
  const e=load({url:'https://paperstreetbtc.com/recap/',conn:{effectiveType:'4g'},
    firstMonth:anchor('2026-12/index.html')}); e.window.__idle();
  chk('idle recap -> newest month + home',e.links.map(l=>l.href).join()==='/recap/2026-12/index.html,/',e.links.map(l=>l.href));
}
// Intent listeners installed; touchstart prefetches, saveData blocks.
{
  const a=load({conn:{effectiveType:'4g'}});
  chk('listeners installed',['pointerover','pointerout','focusin','touchstart']
    .every(t=>typeof a.listeners[t]==='function'));
  const ev={target:{closest:()=>anchor('clock/index.html')}};
  a.listeners.touchstart(ev);
  chk('touchstart prefetches clock',a.links.length===1&&a.links[0].href==='/clock/index.html',a.links);
  const b=load({conn:{saveData:true,effectiveType:'4g'}});
  b.listeners.touchstart(ev);
  chk('touchstart saveData -> nothing',b.links.length===0);
  const c=load({conn:{effectiveType:'3g'}});
  c.listeners.touchstart(ev);
  chk('touchstart 3g -> intent allowed',c.links.length===1);
}
// Script tag on exactly the five public pages, pin pf1, defer.
{
  const pages=['index.html','screener.html','clock/index.html','compare/index.html','recap/index.html'];
  pages.forEach(p=>{
    const html=fs.readFileSync(path.join(R,p),'utf8');
    const m=html.match(/ps-prefetch\.js\?v=([a-z0-9]+)" defer/g)||[];
    chk(p+' loads ps-prefetch pf1 defer once',m.length===1&&m[0].includes('pf1'),m);
  });
  ['video.html','me/index.html','custom/index.html','recap/2026-12/index.html'].forEach(p=>{
    const html=fs.readFileSync(path.join(R,p),'utf8');
    chk(p+' does NOT load ps-prefetch',!html.includes('ps-prefetch'));
  });
}
// Asset budget: passes here, fails on a breached budget.
{
  const ok=cp.spawnSync('python3',['tools/asset_budget.py'],{cwd:R,encoding:'utf8'});
  chk('asset_budget passes on this tree',ok.status===0,(ok.stdout||'').slice(-300));
  const breached=fs.readFileSync(path.join(R,'tools/asset_budget.py'),'utf8')
    .replace('FONT_FILE_MAX = 130 * KB','FONT_FILE_MAX = 10 * KB');
  // ROOT is derived from the script location, so run a copy under tools/.
  const tmp2=path.join(R,'tools','.asset_budget_breach_tmp.py');
  fs.writeFileSync(tmp2,breached);
  try{
    const bad=cp.spawnSync('python3',['tools/.asset_budget_breach_tmp.py'],{cwd:R,encoding:'utf8'});
    chk('asset_budget fails on breached budget',bad.status===1,bad.status);
  }finally{ fs.unlinkSync(tmp2); }
}
console.log(`\n${n-f}/${n} passed`);
process.exit(f?1:0);
