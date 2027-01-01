#!/usr/bin/env python3
"""Image/font/page-weight budget check (19 Dec 2026).

Stdlib only, read-only. Run from anywhere:
    python3 tools/asset_budget.py [--json]
Exit 0 = within budget, 1 = a budget was breached (details printed).

Why: the Dec 19 optimisation round (owl PNG->WebP, font preload
parity) only stays won if new images/fonts cannot quietly bloat the
pages again. Budgets are set ~10-15% above the measured 19 Dec 2026
state, so normal edits pass and a step-change fails loudly. When a
breach is intentional, raise the budget here in the same PR and say
why in the commit message.

Page weight = HTML + every local CSS/JS/font file the page
references directly (deduped, pins stripped). It is a static proxy,
not a network measurement: no gzip, no data JSON, no images.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KB = 1024

# --- Budgets (bytes) -------------------------------------------------
FONT_FILE_MAX = 130 * KB        # largest now: source-serif latin 122,360
FONTS_TOTAL_MAX = 650 * KB      # now: 587,376
FONT_PRELOAD_MAX_EACH = 60 * KB  # latin subsets only: inter 48,256 / outfit 32,292
FONT_PRELOADS_PER_PAGE_MAX = 2
IMG_FILE_MAX = 90 * KB          # assets/img largest now: 79,646 (webp)
IMG_TOTAL_MAX = 450 * KB        # assets/img now: 351,405
ARTICLE_IMG_MAX = 200 * KB      # assets/articles largest now: 180,437
ARTICLE_TOTAL_MAX = 650 * KB    # assets/articles now: 557,697
OG_CARD_MAX = 200 * KB          # assets/og-card.png now: 160,589
# Any PNG/JPG in assets/img over this must ship a smaller WebP sibling
# (the owl rule: 58,972 PNG -> 7,886 WebP).
WEBP_SIBLING_OVER = 20 * KB
PAGES = {
    # page: budget bytes (measured 19 Dec 2026 in the comment)
    "index.html": 450 * KB,        # 454,667 incl. Share fixes + 2027 regime
    "screener.html": 450 * KB,     # 403,605 (Desk lazy-load, 23 Dec, should cut ~148KB chart JS; tighten then)
    "clock/index.html": 260 * KB,  # 231,581
    "compare/index.html": 415 * KB,  # 373,322
    "recap/index.html": 230 * KB,  # 209,417
}

fails = []
report = {}


def check(name, actual, budget, unit="B"):
    ok = actual <= budget
    report[name] = {"actual": actual, "budget": budget, "ok": ok}
    print("%s %-42s %10s / %10s %s" % ("PASS" if ok else "FAIL", name,
                                        format(actual, ","), format(budget, ","), unit))
    if not ok:
        fails.append("%s: %s > budget %s" % (name, actual, budget))
    return ok


def dir_files(rel):
    d = os.path.join(ROOT, rel)
    return [os.path.join(rel, f) for f in sorted(os.listdir(d))
            if os.path.isfile(os.path.join(d, f))]


def size(rel):
    return os.path.getsize(os.path.join(ROOT, rel))


def main():
    # Fonts
    fonts = dir_files("assets/fonts")
    for f in fonts:
        check("font file " + f, size(f), FONT_FILE_MAX)
    check("fonts total", sum(size(f) for f in fonts), FONTS_TOTAL_MAX)

    # Images
    imgs = dir_files("assets/img")
    for f in imgs:
        check("img file " + f, size(f), IMG_FILE_MAX)
    check("assets/img total", sum(size(f) for f in imgs), IMG_TOTAL_MAX)
    for f in imgs:
        if f.lower().endswith((".png", ".jpg", ".jpeg")) and size(f) > WEBP_SIBLING_OVER:
            webp = os.path.splitext(f)[0] + ".webp"
            ok = os.path.isfile(os.path.join(ROOT, webp)) and size(webp) < size(f)
            report["webp sibling " + f] = {"actual": size(webp) if ok else -1,
                                           "budget": size(f), "ok": ok}
            print("%s %-42s %s" % ("PASS" if ok else "FAIL",
                                   "webp sibling for " + f,
                                   webp if ok else "MISSING or not smaller"))
            if not ok:
                fails.append("%s over %sB needs a smaller .webp sibling" % (f, WEBP_SIBLING_OVER))

    arts = dir_files("assets/articles")
    for f in arts:
        check("article img " + f, size(f), ARTICLE_IMG_MAX)
    check("assets/articles total", sum(size(f) for f in arts), ARTICLE_TOTAL_MAX)
    if os.path.isfile(os.path.join(ROOT, "assets/og-card.png")):
        check("og-card.png", size("assets/og-card.png"), OG_CARD_MAX)

    # Pages: static weight, font preloads, lazy article covers, alt text
    for page, budget in PAGES.items():
        html = open(os.path.join(ROOT, page), encoding="utf-8").read()
        base = os.path.dirname(page)
        total = size(page)
        seen = set()
        for m in re.finditer(r'(?:src|href)="([^"#]+?)(?:\?v=[^"]*)?"', html):
            u = m.group(1)
            if u.startswith(("http://", "https://", "//", "mailto:", "data:")):
                continue
            path = os.path.normpath(os.path.join(base, u))
            if path in seen or not os.path.isfile(os.path.join(ROOT, path)):
                continue
            seen.add(path)
            if path.endswith((".css", ".js", ".woff2")):
                total += size(path)
        check("page weight " + page, total, budget)

        preloads = re.findall(r'<link rel="preload" href="([^"]+)" as="font"', html)
        check("font preloads " + page, len(preloads), FONT_PRELOADS_PER_PAGE_MAX, "files")
        for u in preloads:
            path = os.path.normpath(os.path.join(base, u))
            check("  preload " + path, size(path), FONT_PRELOAD_MAX_EACH)
            if "-latin." not in u:
                fails.append("%s preloads non-latin subset %s (preload latin only)" % (page, u))
                print("FAIL preload subset %s in %s (latin only)" % (u, page))

        for tag in re.findall(r"<img[^>]*>", html):
            if "alt=" not in tag:
                fails.append("%s: <img> without alt: %s" % (page, tag[:80]))
                print("FAIL img alt %s: %s" % (page, tag[:80]))
            if "article-cover" in tag and 'loading="lazy"' not in tag:
                fails.append("%s: article-cover img without loading=lazy" % page)
                print("FAIL article-cover lazy %s: %s" % (page, tag[:80]))

    print()
    if "--json" in sys.argv:
        print(json.dumps({"ok": not fails, "fails": fails, "report": report}, indent=1))
    if fails:
        print("ASSET BUDGET: %d breach(es)" % len(fails))
        for f in fails:
            print("  - " + f)
        return 1
    print("ASSET BUDGET: all within budget")
    return 0


if __name__ == "__main__":
    sys.exit(main())
