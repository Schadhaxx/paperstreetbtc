#!/usr/bin/env python3
"""Article auto-index (19 Dec 2026): home cards generated from
assets/articles.json (manifest order = page order), embedded fallback
renders the same four cards if the manifest fetch fails / is invalid.
Static checks + Playwright headless (success, HTTP 500, invalid JSON,
modal open from a generated card)."""
import http.server, json, os, re, socketserver, threading
from playwright.sync_api import sync_playwright

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
n = f = 0
def chk(name, ok, extra=''):
    global n, f; n += 1
    if not ok: f += 1; print('FAIL', name, extra)
    else: print('PASS', name)
def src(p): return open(os.path.join(R, p), encoding='utf-8').read()
def pin(text, name): return re.findall(re.escape(name) + r'\?v=([A-Za-z0-9_-]+)', text)

EXPECTED = [
    ('canada-monetary-policy', '9 Oct 2026', 'An alternative vision for Canadian monetary policy',
     'https://x.com/i/article/2108571645866606592'),
    ('volatility-dollar', '30 Sep 2026', 'Bitcoin isn’t too volatile. You’re using the wrong yardstick.',
     'https://x.com/i/article/2105418734164725760'),
    ('rules-based-sleeves', '15 Sep 2026', 'Rules-based sleeves a pleb can run',
     'https://x.com/i/article/2099928332255006720'),
    ('apocalypse-insurance', '13 Jul 2026', 'Bitcoin’s true value isn’t apocalypse insurance',
     'https://x.com/i/article/2076674744280072192'),
]
man = json.load(open(os.path.join(R, 'assets/articles.json'), encoding='utf-8'))
arts = man['articles']
chk('manifest: 4 articles, preserved order/date/title/X link',
    [(a['slug'], a['date'], a['title'], a['xUrl']) for a in arts] == EXPECTED,
    [(a.get('slug'), a.get('date')) for a in arts])
chk('manifest: every entry complete (excerpt/body/cover)',
    all(a['excerpt'] and len(a['bodyHtml']) > 1000 and 'xnote' in a['bodyHtml']
        and 'xpill-wrap' in a['bodyHtml'] and a['cover']['alt'] for a in arts))
chk('manifest: cover + webp files exist',
    all(os.path.exists(os.path.join(R, a['cover']['src'])) and
        all(os.path.exists(os.path.join(R, part.strip().split(' ')[0]))
            for part in a['cover']['webpSrcset'].split(','))
        for a in arts))
idx = src('index.html')
chk('index: no hand-written article cards', '<article class="article">' not in idx)
chk('index: generated container + noscript fallback + lead preserved',
    'id="articlesList"' in idx and '<noscript>' in idx
    and 'Long-form notes from @PaperstreetBTC' in idx)
chk('index: one s1 pin', len(set(pin(idx, 'assets/js/s1.js'))) == 1, pin(idx, 'assets/js/s1.js'))
s1 = src('assets/js/s1.js')
chk('s1: fetches manifest no-cache, fallback + validation + delegation',
    "fetch('assets/articles.json', { cache: 'no-cache'" in s1
    and 'var FALLBACK' in s1 and 'validManifest' in s1
    and "list.addEventListener('click'" in s1 and 'owl-220.webp' in s1)
chk('s1: fallback snapshot carries the same 4 slugs (safety net)',
    all(slug in s1 for slug, *_ in EXPECTED))

# ---- headless ----
class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw): super().__init__(*a, directory=R, **kw)
    def log_message(self, *a): pass
httpd = socketserver.TCPServer(('127.0.0.1', 0), H)
port = httpd.server_address[1]
threading.Thread(target=httpd.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}'

def load(pw, mode):
    """mode: manifest | http500 | invalid | abort"""
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={'width': 1280, 'height': 900})
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    def handler(rt):
        u = rt.request.url
        if 'assets/articles.json' in u:
            if mode == 'http500':
                return rt.fulfill(status=500, content_type='application/json', body='{}')
            if mode == 'invalid':
                return rt.fulfill(content_type='application/json',
                                   body=json.dumps({'articles': [{'slug': 'x'}]}))
            if mode == 'abort':
                return rt.abort()
            return rt.continue_()
        if u.startswith(BASE):
            return rt.continue_()
        return rt.abort()  # external feeds/analytics: not under test
    page.route('**/*', handler)
    page.goto(BASE + '/index.html#articles')
    page.wait_for_selector('#articlesList .article', timeout=15000)
    page.wait_for_timeout(300)
    data = page.evaluate("""() => ({
      source: document.getElementById('articlesList').getAttribute('data-articles-source'),
      cards: [...document.querySelectorAll('#articlesList .article')].map(c => ({
        slug: c.getAttribute('data-slug'),
        date: c.querySelector('.article-date').textContent,
        title: c.querySelector('h3').textContent,
        excerpt: c.querySelector('.article-excerpt p').textContent,
        cover: c.querySelector('.article-cover').getAttribute('src'),
        webp: c.querySelector('source').getAttribute('srcset'),
        x: c.querySelector('.article-link').href,
        toggle: c.querySelector('.read-toggle').textContent,
        fullHidden: c.querySelector('.article-full').hidden,
        fullLen: c.querySelector('.article-full').innerHTML.length,
      })),
    })""")
    return browser, page, data, errors

with sync_playwright() as pw:
    browser, page, data, errors = load(pw, 'manifest')
    chk('headless manifest: source=manifest, 4 cards in order',
        data['source'] == 'manifest'
        and [(c['slug'], c['date'], c['title'], c['x']) for c in data['cards']] == EXPECTED,
        data)
    chk('headless manifest: look/content hooks (cover webp, excerpt, actions, hidden full)',
        all(c['cover'].startswith('assets/articles/') and '600w' in c['webp']
            and len(c['excerpt']) > 50 and c['toggle'] == 'Read on website'
            and c['fullHidden'] and c['fullLen'] > 1000 for c in data['cards']))
    page.click('#articlesList .article:first-child .read-toggle')
    page.wait_for_selector('.article-modal--x .modal-body', timeout=5000)
    modal = page.evaluate("""() => ({
      title: document.querySelector('.article-modal--x .modal-hero h2').textContent,
      date: document.querySelector('.article-modal--x .modal-date').textContent,
      cover: !!document.querySelector('.article-modal--x .modal-cover img'),
      bodyLen: document.querySelector('.article-modal--x .modal-body').innerHTML.length,
      pdf: document.querySelector('.article-modal--x .download-pdf').getAttribute('href'),
    })""")
    chk('headless manifest: modal opens from generated card (title/date/cover/body/pdf)',
        modal['title'] == EXPECTED[0][2] and modal['date'] == EXPECTED[0][1]
        and modal['cover'] and modal['bodyLen'] > 1000
        and modal['pdf'].startswith('assets/pdf/') and modal['pdf'].endswith('.pdf'), modal)
    page.click('.article-modal--x .close-modal')
    chk('headless manifest: modal closes, no s1 pageerrors',
        page.evaluate("() => !document.querySelector('.article-modal--x')")
        and not [e for e in errors if 'article' in e.lower()], errors)
    browser.close()

    for mode in ('http500', 'invalid', 'abort'):
        browser, page, data, errors = load(pw, mode)
        chk(f'headless fallback ({mode}): same 4 cards, source=fallback',
            data['source'] == 'fallback'
            and [(c['slug'], c['date'], c['title'], c['x']) for c in data['cards']] == EXPECTED,
            data.get('source'))
        page.click('#articlesList .article:last-child .read-toggle')
        page.wait_for_selector('.article-modal--x .modal-body', timeout=5000)
        chk(f'headless fallback ({mode}): modal still opens with body',
            page.evaluate("() => document.querySelector('.article-modal--x .modal-body').innerHTML.length") > 1000)
        browser.close()

print(f'{f}/{n} FAILED' if f else f'ALL {n} PASS')
raise SystemExit(1 if f else 0)
