#!/usr/bin/env python3
"""20 Dec live-scan fixes: no masked fixed overlays (Clock black screen /
chart black bars in device browser), stale cached BTC never paints live,
stock times don't label BTC tick, -0.00% normalised, pill title follows
actual source. Static checks."""
import os
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def rd(p): return open(os.path.join(R,p)).read()
fails=[]
def ok(n,c):
 print(('ok ' if c else 'FAIL ')+n)
 if not c: fails.append(n)
clock=rd('clock/index.html'); nav=rd('assets/css/nav.css'); s5=rd('assets/js/s5.js'); s6=rd('assets/js/s6.js')
ok('clock overlay unmasked + z-order', 'mask-image:radial-gradient(ellipse' not in clock and '.wrap{z-index:1;' in clock)
ok('chart range scroller unmasked', 'mask-image:linear-gradient(90deg,#000' not in nav)
ok('chart controls explicit colours', 'background:rgba(15,23,42,.85);cursor:pointer' in nav)
ok('sheet chart fits default view', '.bc-w.sheet .bc-box{height:min(380px,42vh)}' in nav)
ok('sheet keeps scroll safety valve', 'max-height:88vh;overflow:auto' in nav and '#bcC{touch-action:pan-y}' in nav)
ok('stale cached BTC gated 15min', 'Date.now()-bt<15*60*1000' in s6)
ok('stock times do not set lastTs', 'qt>lastTs' not in s6)
ok('no -0.00%', 'Math.abs(x*100)<0.005' in s6)
ok('pill title follows source', "ht.title='Live BTC/USD ('+(b.src||'CoinGecko')" in s5)
ok('static pill title generic', 'Live BTC/USD (CoinGecko)' not in rd('index.html'))
light=rd('light.css')
ok('light bc-k chip readable bg', 'html[data-theme="light"] .bc-k {\n  border-color: #e2e8f0;\n  background: #ffffff;' in light)
print('FAILURES',fails)
raise SystemExit(1 if fails else 0)
