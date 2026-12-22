#!/usr/bin/env python3
import pathlib
R=pathlib.Path(__file__).resolve().parent.parent
def s(p):return (R/p).read_text()
checks=[
 ("xfollow viewport rect","getBoundingClientRect" in s("assets/js/xfollow.js") and "offsetTop+ty" not in s("assets/js/xfollow.js")),
 ("theme overlap hide","ps-pill-hide" in s("assets/js/theme-pill.js") and "ps-pill-hide" in s("light.css")),
 ("desk landscape dock","orientation:landscape) and (max-height:500px){\n    .ps-theme-pill" in s("screener.html")),
 ("dialog scroll top","dlg.scrollTop=0" in s("assets/js/screener-indicator-chart.js")),
 ("sticky controls","#ind-enh{position:sticky" in s("screener.html")),
 ("LIVE obstacle","liveObstacle" in s("assets/js/screener-indicator-chart.js")),
 ("CLS reserves",".cmp-stats{min-height" in s("screener.html") and ".price{min-height:1em" in s("clock/index.html")),
 ("heat hidden",".cmp-heat[hidden]" in s("screener.html")),
 ("sunday labels","Up last session" in s("assets/js/screener-chart.js")),
 ("sheet fit 42vh pan-y kept",".bc-w.sheet .bc-box{height:min(380px,42vh)}" in s("assets/css/nav.css") and "#bcC{touch-action:pan-y}" in s("assets/css/nav.css")),
 ("caption in run_all","test_desk_caption_intraday.js" in s("tests/run_all.sh")),
]
f=0
for n,ok in checks:
 print(("PASS " if ok else "FAIL ")+n);f+=not ok
print(f"{len(checks)-f}/{len(checks)} passed");raise SystemExit(1 if f else 0)
