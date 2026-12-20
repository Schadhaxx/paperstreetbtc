#!/usr/bin/env python3
"""Instinct first-visitor wording fixes (19 Dec 2026)."""
import pathlib, sys
R = pathlib.Path(__file__).resolve().parent.parent
fails = []
def chk(name, cond):
    print(('PASS ' if cond else 'FAIL ') + name)
    if not cond: fails.append(name)
idx = (R/'index.html').read_text(); cmp_ = (R/'compare/index.html').read_text()
chk('hero three-stack/Saylor MSTR', 'Three sleeves stack BTC; Saylor Moon stacks MSTR' in idx)
chk('model money hero', 'Model portfolios — not real money' in idx)
chk('model money tracker', 'Model money — not assets under management' in idx)
chk('model money compare', 'Model money — not assets under management' in cmp_)
chk('no rebalance monthly', 'rebalance monthly' not in idx.lower() and 'rebalance monthly' not in cmp_.lower())
chk('no issue day', 'issue day' not in idx.lower() and 'issue day' not in cmp_.lower())
chk('HFK float only trade', 'dividend split is the only trade' in idx)
for p in sorted((R/'recap').glob('2026-*/index.html')):
    t = p.read_text()
    chk(p.parent.name+' banner', 'Three sleeves stack BTC; Saylor Moon stacks MSTR' in t)
    chk(p.parent.name+' model label', '$100,000 model per sleeve (not real money)' in t)
dec = (R/'recap/2026-12/index.html').read_text()
chk('on-ramp', 'New here? Start here' in idx and 'Sleeve:</strong>' in idx)
chk('recap nav', idx.count('recap/index.html')>=3)
chk('24h vs 1D', '24h vs 1D' in idx)
chk('dec weekend note', 'weekends are skipped' in dec and 'BTC itself trades all weekend' in dec)
print(f"{'FAIL' if fails else 'PASS'} instinct_wording {len(fails)} failures")
sys.exit(1 if fails else 0)
