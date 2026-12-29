#!/usr/bin/env python3
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = []
n = 0


def read(path):
    with open(os.path.join(ROOT, path), encoding='utf-8') as f:
        return f.read()


def chk(name, ok):
    global n
    n += 1
    print(('PASS ' if ok else 'FAIL ') + name)
    if not ok:
        fails.append(name)


desk = read('screener.html')
clock = read('clock/index.html')
home = read('index.html')
screener_js = read('assets/js/screener.js')
panel = read('assets/js/btcchart-panel.js')
ta_js = read('assets/js/btcchart-ta.js')
ta_css = read('assets/css/btcchart-ta.css')
clock_css = read('clock/clock-v4.css')
light = read('light.css')
indicator = read('assets/js/screener-indicator-chart.js')
share = read('assets/js/ps-share-chart.js')
pins = read('tests/test_pins.py')

chk('desk favicons', 'href="favicon.ico"' in desk and 'href="favicon-32.png"' in desk
    and 'href="apple-touch-icon.png"' in desk)
chk('clock favicons', 'href="../favicon.ico"' in clock and 'href="../favicon-32.png"' in clock
    and 'href="../apple-touch-icon.png"' in clock)
chk('desk main+h1', '<main class="wrap">' in desk and desk.count('<h1') == 1)
chk('clock main+h1', '<main class="wrap">' in clock
    and '<h1 class="sr-only">Live BTC Chart</h1>' in clock)
chk('home main+h1', '<main>' in home and home.count('<h1') == 1)
chk('desk dialog aria', 'role="dialog" aria-modal="true" aria-labelledby="ind-title"' in desk)
chk('desk dialog focus', 'state.lastFocus' in indicator and "e.key === 'Tab'" in indicator)
chk('inline chart not dialog', "if(!INLINE){dlg.setAttribute('role','dialog')" in panel)

chk('desk skeleton tiles', desk.count('class="tile skel"') == 8)
chk('desk skeleton cards', desk.count('class="card skel"') == 16)
chk('desk aria-busy', desk.count('aria-busy="true"') == 2
    and screener_js.count("removeAttribute('aria-busy')") == 4)
chk('desk empty render guard', 'if (!rows.length && !indRows.length) return;' in screener_js)
for reserve in ('#indicators-body.is-loading { min-height:719px; }',
                '#screener-body.is-loading { min-height:2740px; }',
                '#indicators-body.is-loading { min-height:360px; }',
                '#screener-body.is-loading { min-height:1388px; }',
                '#indicators-body.is-loading { min-height:346px; }',
                '#screener-body.is-loading { min-height:1050px; }',
                'min-height:150px', 'min-height:157px',
                '.pills{min-height:82px}', '.cmp-board{min-height:94px}'):
    chk('desk reserve ' + reserve, reserve in desk)
chk('tablet pill dock', '@media (max-width:900px)' in desk)

chk('clock bc reserve stacked', 'min-height:304px' in clock_css)
chk('clock bc reserve tablet', 'clamp(360px,100dvh - 420px,560px) + 84px' in clock_css)
chk('clock focus reserve', '.focus{min-height:512px' in clock
    and '.focus{min-height:479px}' in clock)
# Phone focus reserve must not be overridden by a later duplicate
# min-height in the same rule (230px won, pane rotation shrank the card).
focus_rule = clock[clock.index('.focus{min-height:'):clock.index('}', clock.index('.focus{min-height:'))]
chk('clock focus no duplicate min-height', focus_rule.count('min-height:') == 1)
chk('clock focus phone reserves',
    '@media (max-width:374px){.focus{min-height:530px}}' in clock
    and '@media (max-width:349px){.focus{min-height:555px}}' in clock)
chk('clock tile reserve', '.tile{min-height:117px' in clock)
chk('clock ticker reserve', '.ticker{min-height:25px' in clock)

chk('ta resize replace', 'function placePanel()' in ta_js
    and 'if(panelOpen&&panelEl&&taBtn){placePanel();' in ta_js
    and 'if(menuOpen&&menuEl&&typBtn)placeFloat(typBtn,menuEl);' in ta_js)
chk('ta panel containment', 'max-width:calc(100% - 16px);max-height:calc(100dvh - 16px)' in ta_css)

get_data = panel[panel.index('function getData()'):panel.index('function loadCompare')]
chk('compare not eager', 'spx-daily.json' not in get_data
    and 'gold-daily.json' not in get_data and 'mstr-daily.json' not in get_data)
chk('compare lazy loader', 'function loadCompare(key)' in panel
    and 'function ensureCompare()' in panel
    and 'function drawDaily(){ensureCompare();' in panel)
chk('compare history extension', 'HIST_CLOSES=(r[1]&&r[1].closes)||null;' in panel)

chk('desk dark red contrast', '--red:#f87171' in desk)
chk('clock muted contrast', '.mut2{color:#94a3b8}' in clock
    and 'color:#94a3b8;\n  flex:0 0 auto;' in clock_css)
chk('light brand contrast', 'html[data-theme="light"] .brand-btc' in light)
chk('light hero contrast', 'html[data-theme="light"] .hero-sub' in light)
chk('ta small contrast', 'nm small{font-size:10.5px;color:#94a3b8}' in ta_css)

chk('share dialog aria', "sheet.setAttribute('role', 'dialog')" in share
    and "sheet.setAttribute('aria-modal', 'false')" in share
    and "sheet.setAttribute('aria-labelledby', sheet.id + '-title')" in share
    and "chip.setAttribute('aria-controls', sheet.id)" in share
    and "chip.setAttribute('aria-haspopup', 'dialog')" in share)
chk('share dialog escape+focus', "e.key !== 'Escape'" in share
    and 'chip.focus()' in share and 'preventScroll: true' in share)
chk('share pin sh5', 'ps-share-chart.js?v=sh5' in desk and 'ps-share-chart.js?v=sh5' in home
    and 'ps-share-chart.js?v=sh4' not in desk + home + panel + indicator)
chk('desk empty search state',
    '<p class="empty-state" id="screener-empty" role="status" hidden></p>' in desk
    and "getElementById('screener-empty')" in screener_js
    and 'No matches for' in screener_js
    and 'No stocks match the current filter.' in screener_js)
chk('css pin-bump enforced', "'*.js', '*.css'" in pins)

for pin in ('screener.js?v=scr25', 'desk-lazy-loader.js?v=dl14',
            'light.css?v=lm13'):
    chk('desk pin ' + pin, pin in desk)
chk('clock pins', 'clock-v4.css?v=v4lf4' in clock and 'light.css?v=lm13' in clock
    and 'btcchart.js?v=wr54' in clock)
chk('panel ta pins', 'btcchart-ta.js?v=ta38' in panel and 'btcchart-ta.css?v=ta25' in panel)
chk('loader pin', 'btcchart-panel.js?v=wr54' in read('assets/js/btcchart.js'))
chk('engine pin', 'screener-indicator-chart.js?v=deskta28'
    in read('assets/js/desk-lazy-loader.js'))

print('UX PERF %d checks, %d FAIL' % (n, len(fails)))
sys.exit(1 if fails else 0)
