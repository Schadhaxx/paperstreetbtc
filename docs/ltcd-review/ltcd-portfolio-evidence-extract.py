#!/usr/bin/env python3
"""Extract Portfolio evidence additions from existing LTCD backtest data/code.
Reuses indicator build + zone logic exactly as backtest_full_board.py /
backtest_bottom_quality.py. Validates against stored results JSONs.
No model changes."""
import json, math, statistics as st, csv, os
from collections import defaultdict, Counter
from datetime import date

BASE='/home/hatch/workspace/research_notes/ltcd-stocks-study'
GAUGES={'DXY','VIX','US10Y','USDCAD','WTI'}
ORIG=['META','PLTR','TSLA','MSTR','NFLX','SPOT','BTC','GOLD','VIX','DXY']
ADDS=['AAPL','AMZN','BRK.B','DIA','GOOGL','IBIT','MSFT','MU','NVDA','QQQ','US10Y','USDCAD','WTI','XYZ']
ASSETS=ORIG+ADDS
BQ18=['META','PLTR','TSLA','MSTR','NFLX','SPOT','BTC','GOLD','AAPL','AMZN','BRK.B','DIA','GOOGL','MSFT','MU','NVDA','QQQ','XYZ']
START={'MSTR':'2020-08-10','PLTR':'2020-09-28','SPOT':'2018-04-02','BTC':'2014-09-15'}
ERAS=[('2015-2019','2015-01-01','2019-12-31'),('2020-2021','2020-01-01','2021-12-31'),
      ('2022-2023','2022-01-01','2023-12-31'),('2024-2026','2024-01-01','2026-12-31')]
def era_of(d):
    for n,a,b in ERAS:
        if a<=d<=b: return n
    return 'outside'

src=open(f'{BASE}/backtest_extended_variants.py').read()
exec(src[src.index('def rsi_series'):src.index('BASE =')])
ext=json.load(open(f'{BASE}/extended_weekly.json')); board=json.load(open(f'{BASE}/board_weekly.json'))
ALL={**ext,**board}

def zone_info(r):
    closes=r['closes_ref']; i=r['i']; win=closes[max(0,i-12):i+1]
    sup,res=min(win),max(win); ds=(r['close']-sup)/sup*100; dr=(res-r['close'])/res*100
    band=min(max(0.5*r['vol13'],0.5),15.0)
    trend = r['sym'] not in GAUGES and r['adx'] is not None and r['adx']>=20
    dip = ds<=band or (r['rsi'] is not None and r['rsi']<30)
    ext_ctx=False
    if not trend:
        raw='BUY' if (ds<=band or (r['rsi'] is not None and r['rsi']<25)) else ('SELL' if (dr<=band or (r['rsi'] is not None and r['rsi']>75)) else 'DN')
    else:
        up=r['ma50'] is not None and r['close']>r['ma50'] and r['ma50_rising']
        ext_ctx=(r['ma200'] is not None and r['close']>r['ma200']*1.30) or (r['rsi'] is not None and r['rsi']>75)
        raw='BUY' if (up and dip) else 'DN'
    return dict(raw=raw,trend=trend,dip=dip,ext_ctx=ext_ctx,sup=sup,res=res,ds=ds,dr=dr,band=band)

def headline_asym(raw,confirm=2):
    out,state,pending,count=[],'DN',None,0
    for z in raw:
        if z==state: pending,count=None,0
        else:
            if state!='DN': state='DN'
            if z=='DN': pending,count=None,0
            else:
                if z==pending: count+=1
                else: pending,count=z,1
                if count>=confirm: state,pending,count=z,None,0
        out.append(state)
    return out

DATA={}
for sym in ASSETS:
    weeks=[w for w in ALL[sym] if w['close'] and w['monday']<='2026-11-30']
    ohlc=[(w['monday'],w['open'],w['high'],w['low'],w['close']) for w in weeks]
    rows=build(sym,ohlc)
    infos=[zone_info(r) for r in rows]; head=headline_asym([x['raw'] for x in infos])
    lows=[w['low'] for w in weeks]; highs=[w['high'] for w in weeks]; closes=[w['close'] for w in weeks]
    dates=[w['monday'] for w in weeks]
    for j,r in enumerate(rows):
        r.update(infos[j]); r['headline']=head[j]
        h=head[j]
        if h!='DN': lab=h
        elif infos[j]['raw']=='BUY' or (infos[j]['trend'] and infos[j]['dip']): lab='LEAN_BUY'
        elif infos[j]['ext_ctx'] or infos[j]['raw']=='SELL' or (j>0 and head[j-1]=='BUY'): lab='LEAN_SELL'
        else: lab='NEUTRAL'
        r['label']=lab
        mini=60 if sym=='IBIT' else 200
        r['scored']= (r['i']>=mini and r['date']>=START.get(sym,'0000') and r['date']>='2015-01-01')
    DATA[sym]=dict(weeks=weeks,rows=rows,closes=closes,lows=lows,highs=highs,dates=dates)

def summ(vals):
    v=[x for x in vals if x is not None]
    if not v: return dict(n=0,mean=None,med=None,hit_up=None,fall=None)
    return dict(n=len(v),mean=round(st.mean(v),2),med=round(st.median(v),2),
        hit_up=round(100*sum(1 for x in v if x>0)/len(v),1),
        fall=round(100*sum(1 for x in v if x<0)/len(v),1))

# --- validation vs stored full board ---
stored=json.load(open(f'{BASE}/results_full_board_validation.json'))
print("VALIDATION full-board pooled:")
for lab in ['BUY','LEAN_BUY','NEUTRAL','LEAN_SELL','SELL']:
    vals=[r['fwd13'] for s in ASSETS for r in DATA[s]['rows'] if r['scored'] and r['label']==lab]
    print(lab, summ(vals), 'stored', stored['pooled_full'][lab])
print("eras stored vs computed BUY/SELL:")
for n,a,b in ERAS:
    for lab in ['BUY','SELL']:
        vals=[r['fwd13'] for s in ASSETS for r in DATA[s]['rows'] if r['scored'] and r['label']==lab and a<=r['date']<=b]
        print(n,lab,summ(vals),'stored',stored['eras'][n][lab])
print("per-symbol gauges stored vs computed SELL/BUY:")
for s in sorted(GAUGES):
    for lab in ['BUY','SELL']:
        vals=[r['fwd13'] for r in DATA[s]['rows'] if r['scored'] and r['label']==lab]
        print(s,lab,summ(vals),'stored',stored['per_symbol'][s][lab],'scored_weeks',sum(1 for r in DATA[s]['rows'] if r['scored']),'stored',stored['per_symbol'][s]['scored_weeks'])

# --- episodes ---
def trigger(r):
    if r['headline']=='BUY':
        floor=r['ds']<=r['band']; rsi_thr=30 if r['trend'] else 25
        rsi=r['rsi'] is not None and r['rsi']<rsi_thr
        return 'floor+rsi' if floor and rsi else 'floor' if floor else 'rsi' if rsi else 'none_at_entry_week'
    if r['headline']=='SELL':
        ceil=r['dr']<=r['band']; rsi=r['rsi'] is not None and r['rsi']>75
        return 'ceiling+rsi' if ceil and rsi else 'ceiling' if ceil else 'rsi' if rsi else 'none_at_entry_week'
    return ''

episodes=[]
recon={}
for sym in ASSETS:
    rows=DATA[sym]['rows']; closes=DATA[sym]['closes']; lows=DATA[sym]['lows']; highs=DATA[sym]['highs']
    j=0
    while j<len(rows):
        h=rows[j]['headline']
        if h not in ('BUY','SELL'): j+=1; continue
        k=j
        while k+1<len(rows) and rows[k+1]['headline']==h: k+=1
        r=rows[j]; i=r['i']
        scored_fwd_weeks=sum(1 for x in rows[j:k+1] if x['scored'] and x['fwd13'] is not None)
        primary = r['scored'] and r['fwd13'] is not None
        fut_c=closes[i+1:i+14]; fut_l=[x for x in lows[i+1:i+14] if x]; fut_h=[x for x in highs[i+1:i+14] if x]
        fut26_c=closes[i:i+27]; fut26_l=[x for x in lows[i:i+27] if x]
        ep=dict(symbol=sym,is_gauge=sym in GAUGES,label=h,
            episode_start_monday=r['date'],episode_end_monday=rows[k]['date'],
            duration_weeks=k-j+1,scored_weeks_with_fwd13=scored_fwd_weeks,
            primary_episode=primary, entry_close=round(r['close'],6),
            regime='trending' if r['trend'] else 'ranging',
            adx=round(r['adx'],2) if r['adx'] is not None else '',
            rsi=round(r['rsi'],2) if r['rsi'] is not None else '',
            band_pct=round(r['band'],3),dist_floor_pct=round(r['ds'],3),dist_ceiling_pct=round(r['dr'],3),
            trigger_at_entry=trigger(r), era=era_of(r['date']),
            fwd13_pct=round(r['fwd13'],4) if r['fwd13'] is not None else '',
            maxdd_close_13w_pct=round((min(fut_c)/r['close']-1)*100,4) if len(fut_c)==13 else '',
            maxdd_low_13w_pct=round((min(fut_l)/r['close']-1)*100,4) if len(fut_l)==13 else '',
            maxgain_close_13w_pct=round((max(fut_c)/r['close']-1)*100,4) if len(fut_c)==13 else '',
            maxgain_high_13w_pct=round((max(fut_h)/r['close']-1)*100,4) if len(fut_h)==13 else '',
            dist_above_26w_low_close_pct=round((r['close']/min(fut26_c)-1)*100,4) if fut26_c else '',
            dist_above_26w_low_low_pct=round((r['close']/min(fut26_l)-1)*100,4) if fut26_l else '',
            weeks_to_26w_low_close=fut26_c.index(min(fut26_c)) if fut26_c else '',
            in_bottom_quality_208=(sym in BQ18 and h=='BUY' and primary))
        episodes.append(ep); j=k+1

prim=[e for e in episodes if e['primary_episode']]
print("\nEPISODES primary (start scored + fwd13):",Counter(e['label'] for e in prim),
      "gauges",Counter(e['label'] for e in prim if e['is_gauge']),
      "non-gauge",Counter(e['label'] for e in prim if not e['is_gauge']),
      "BQ208 flag",sum(e['in_bottom_quality_208'] for e in prim))
print("all episodes overlapping scored weeks:",Counter(e['label'] for e in episodes if e['scored_weeks_with_fwd13']>0))
for lab in ['BUY','SELL']:
    weeks_stored=stored['pooled_full'][lab]['n']
    prim_weeks=sum(e['scored_weeks_with_fwd13'] for e in prim if e['label']==lab)
    overlap_weeks=sum(e['scored_weeks_with_fwd13'] for e in episodes if e['label']==lab)
    print(lab,'stored weeks',weeks_stored,'primary-episode scored weeks',prim_weeks,'all-overlap weeks',overlap_weeks,
          'non-primary overlap eps',sum(1 for e in episodes if e['label']==lab and not e['primary_episode'] and e['scored_weeks_with_fwd13']>0))
    durs=[e['duration_weeks'] for e in prim if e['label']==lab]
    print(lab,'duration mean/med/max',round(st.mean(durs),2),st.median(durs),max(durs),
          'fwd13 ep-level',summ([e['fwd13_pct'] for e in prim if e['label']==lab]))

# bottom quality validation
bq=[e for e in prim if e['in_bottom_quality_208']]
bq_stored=json.load(open(f'{BASE}/results_bottom_quality.json'))['V0_base']['pooled']
print("\nBQ208 computed n",len(bq),"mean",round(st.mean(e['fwd13_pct'] for e in bq),2),
      "fall10close",round(100*sum(e['maxdd_close_13w_pct']<-10 for e in bq)/len(bq),1),
      "fall20close",round(100*sum(e['maxdd_close_13w_pct']<-20 for e in bq)/len(bq),1),
      "med_dist26close",round(st.median(e['dist_above_26w_low_close_pct'] for e in bq),1))
print("BQ stored",bq_stored)

def fallstats(eps,label):
    if not eps: print(label,'n=0'); return
    def pct(key,thr): return round(100*sum(1 for e in eps if e[key]!='' and e[key]<thr)/len(eps),1)
    print(label,'n',len(eps),
      'fall10 close/low',pct('maxdd_close_13w_pct',-10),pct('maxdd_low_13w_pct',-10),
      'fall20 close/low',pct('maxdd_close_13w_pct',-20),pct('maxdd_low_13w_pct',-20),
      'mean_maxdd close/low',round(st.mean(e['maxdd_close_13w_pct'] for e in eps),2),round(st.mean(e['maxdd_low_13w_pct'] for e in eps),2),
      'med_dist26 close/low',round(st.median(e['dist_above_26w_low_close_pct'] for e in eps),1),round(st.median(e['dist_above_26w_low_low_pct'] for e in eps),1),
      'mean_fwd13',round(st.mean(e['fwd13_pct'] for e in eps),2),'hit',round(100*sum(e['fwd13_pct']>0 for e in eps)/len(eps),1))
print("\nFALL closes vs lows (episodes, wks1-13):")
fallstats(bq,'BQ18 BUY eps')
fallstats([e for e in prim if e['label']=='BUY'],'Full24 BUY eps')
fallstats([e for e in prim if e['label']=='BUY' and e['is_gauge']],'Gauge BUY eps')
fallstats([e for e in prim if e['label']=='BUY' and not e['is_gauge']],'Non-gauge19 BUY eps (incl IBIT)')
for n,a,b in ERAS:
    fallstats([e for e in bq if e['era']==n],f'BQ18 BUY {n}')
    fallstats([e for e in prim if e['label']=='BUY' and e['era']==n],f'Full24 BUY {n}')
# BUY weeks fall (overlapping)
for scope,syms in [('full24',ASSETS),('bq18',BQ18)]:
    rows=[r for s in syms for r in DATA[s]['rows'] if r['scored'] and r['headline']=='BUY' and r['fwd13'] is not None]
    c=l=c20=l20=0
    for r in rows:
        i=r['i']; closes=DATA[r['sym']]['closes']; lows=DATA[r['sym']]['lows']
        mc=(min(closes[i+1:i+14])/r['close']-1)*100; ml=(min(lows[i+1:i+14])/r['close']-1)*100
        c+=mc<-10; l+=ml<-10; c20+=mc<-20; l20+=ml<-20
    print(f'BUY weeks {scope} n={len(rows)} fall10 close {100*c/len(rows):.1f} low {100*l/len(rows):.1f} fall20 close {100*c20/len(rows):.1f} low {100*l20/len(rows):.1f}')

print("\nUNCONDITIONAL + subsets (scored weeks, fwd13):")
for scope,syms in [('full24',ASSETS),('gauges5',sorted(GAUGES)),('nongauge19',[s for s in ASSETS if s not in GAUGES]),('bq18',BQ18),('orig10',ORIG),('adds14',ADDS)]:
    allv=[r['fwd13'] for s in syms for r in DATA[s]['rows'] if r['scored']]
    buy=[r['fwd13'] for s in syms for r in DATA[s]['rows'] if r['scored'] and r['label']=='BUY']
    sell=[r['fwd13'] for s in syms for r in DATA[s]['rows'] if r['scored'] and r['label']=='SELL']
    print(scope,'uncond',summ(allv),'BUY',summ(buy),'SELL',summ(sell),
          'BUY-uncond',round(summ(buy)['mean']-summ(allv)['mean'],2) if buy else None,
          'SELL-uncond',round(summ(sell)['mean']-summ(allv)['mean'],2) if sell else None)
print("\nPER-ERA unconditional vs BUY/SELL (full24):")
for n,a,b in ERAS:
    allv=[r['fwd13'] for s in ASSETS for r in DATA[s]['rows'] if r['scored'] and a<=r['date']<=b]
    buy=[r['fwd13'] for s in ASSETS for r in DATA[s]['rows'] if r['scored'] and r['label']=='BUY' and a<=r['date']<=b]
    sell=[r['fwd13'] for s in ASSETS for r in DATA[s]['rows'] if r['scored'] and r['label']=='SELL' and a<=r['date']<=b]
    print(n,'uncond',summ(allv),'BUY',summ(buy),'SELL',summ(sell),
          'BUY-uncond',round(summ(buy)['mean']-summ(allv)['mean'],2),'SELL-uncond',round(summ(sell)['mean']-summ(allv)['mean'],2),
          'eps BUY/SELL',sum(1 for e in prim if e['era']==n and e['label']=='BUY'),sum(1 for e in prim if e['era']==n and e['label']=='SELL'),
          'BQ eps',sum(1 for e in bq if e['era']==n))

print("\nGAUGE detail:")
for s in ['VIX','WTI','USDCAD','DXY','US10Y']:
    allv=[r['fwd13'] for r in DATA[s]['rows'] if r['scored']]
    buy=[r['fwd13'] for r in DATA[s]['rows'] if r['scored'] and r['label']=='BUY']
    sell=[r['fwd13'] for r in DATA[s]['rows'] if r['scored'] and r['label']=='SELL']
    be=[e for e in prim if e['symbol']==s and e['label']=='BUY']; se=[e for e in prim if e['symbol']==s and e['label']=='SELL']
    print(s,'uncond',summ(allv),'BUYw',summ(buy),'BUYeps',len(be),summ([e['fwd13_pct'] for e in be]),
          'SELLw',summ(sell),'SELLeps',len(se),summ([e['fwd13_pct'] for e in se]),
          'SELL-uncond',round(summ(sell)['mean']-summ(allv)['mean'],2),
          'spread_w',round(summ(buy)['mean']-summ(sell)['mean'],2) if buy and sell else None,
          'sell_dur_mean',round(st.mean(e['duration_weeks'] for e in se),2) if se else None)
    for n,a,b in ERAS:
        sv=[r['fwd13'] for r in DATA[s]['rows'] if r['scored'] and r['label']=='SELL' and a<=r['date']<=b]
        uv=[r['fwd13'] for r in DATA[s]['rows'] if r['scored'] and a<=r['date']<=b]
        print('  ',n,'SELL',summ(sv),'uncond_mean',summ(uv)['mean'],'eps',sum(1 for e in se if e['era']==n))

print("\nBUY-AND-HOLD per symbol (first scored close -> last close <=2026-11-30 monday; price only):")
bh=[]
for s in ASSETS:
    scored=[r for r in DATA[s]['rows'] if r['scored']]
    first=scored[0]; last_date=DATA[s]['dates'][-1]; last_close=DATA[s]['closes'][-1]
    yrs=(date.fromisoformat(last_date)-date.fromisoformat(first['date'])).days/365.25
    tot=(last_close/first['close']-1)*100; cagr=((last_close/first['close'])**(1/yrs)-1)*100 if yrs>0 else None
    uncond=summ([r['fwd13'] for r in scored])
    bh.append(dict(symbol=s,is_gauge=s in GAUGES,first_scored_monday=first['date'],first_close=round(first['close'],6),
        last_monday=last_date,last_close=round(last_close,6),years=round(yrs,2),total_price_return_pct=round(tot,2),
        cagr_pct=round(cagr,2),scored_weeks=len(scored),uncond_fwd13_n=uncond['n'],uncond_fwd13_mean_pct=uncond['mean'],
        uncond_fwd13_med_pct=uncond['med'],uncond_hit_up_pct=uncond['hit_up']))
    print(bh[-1])
for scope,rows_ in [('all24',bh),('nongauge19',[x for x in bh if not x['is_gauge']]),('bq18',[x for x in bh if x['symbol'] in BQ18])]:
    print(scope,'median CAGR',round(st.median(x['cagr_pct'] for x in rows_),2),'median total',round(st.median(x['total_price_return_pct'] for x in rows_),2),
          'CAGR range',min(x['cagr_pct'] for x in rows_),max(x['cagr_pct'] for x in rows_))

print("\nEPISODE counts per symbol:")
for s in ASSETS:
    print(s, Counter(e['label'] for e in prim if e['symbol']==s),
          'weeks BUY/SELL',sum(1 for r in DATA[s]['rows'] if r['scored'] and r['label']=='BUY' and r['fwd13'] is not None),
          sum(1 for r in DATA[s]['rows'] if r['scored'] and r['label']=='SELL' and r['fwd13'] is not None),
          'triggers BUY',Counter(e['trigger_at_entry'] for e in prim if e['symbol']==s and e['label']=='BUY'))
print("\nTrigger totals BUY eps",Counter(e['trigger_at_entry'] for e in prim if e['label']=='BUY'),
      "ex-gauge",Counter(e['trigger_at_entry'] for e in prim if e['label']=='BUY' and not e['is_gauge']),
      "gauge",Counter(e['trigger_at_entry'] for e in prim if e['label']=='BUY' and e['is_gauge']))
print("Trigger totals SELL eps",Counter(e['trigger_at_entry'] for e in prim if e['label']=='SELL'))
print("Regime BUY eps",Counter(e['regime'] for e in prim if e['label']=='BUY'),
      "ex-gauge",Counter(e['regime'] for e in prim if e['label']=='BUY' and not e['is_gauge']))
print("Date ranges prim eps",min(e['episode_start_monday'] for e in prim),max(e['episode_start_monday'] for e in prim))
print("Scored date range",min(r['date'] for s in ASSETS for r in DATA[s]['rows'] if r['scored']),
      max(r['date'] for s in ASSETS for r in DATA[s]['rows'] if r['scored']))

json.dump(dict(episodes=prim,all_episodes=episodes,buyhold=bh),open('/tmp/ltcd_extract.json','w'),indent=1)
print("\nwrote /tmp/ltcd_extract.json")

# --- write CSVs to both packet locations ---
OUTDIRS=['/home/hatch/workspace/goals/let-the-chart-decide-live-tools/files',
         '/home/hatch/workspace/ltcd-portfolio-packet']
def write_csv(name, rows, fields):
    for d in OUTDIRS:
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d,name),'w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=fields); w.writeheader()
            for r in rows: w.writerow({k:r.get(k,'') for k in fields})
    print('wrote',name,len(rows),'rows to both dirs')

ep_fields=['symbol','is_gauge','label','episode_start_monday','episode_end_monday','duration_weeks',
 'scored_weeks_with_fwd13','entry_close','regime','adx','rsi','band_pct','dist_floor_pct','dist_ceiling_pct',
 'trigger_at_entry','era','fwd13_pct','maxdd_close_13w_pct','maxdd_low_13w_pct','maxgain_close_13w_pct',
 'maxgain_high_13w_pct','dist_above_26w_low_close_pct','dist_above_26w_low_low_pct','weeks_to_26w_low_close',
 'in_bottom_quality_208']
prim_sorted=sorted(prim,key=lambda e:(e['episode_start_monday'],e['symbol'],e['label']))
write_csv('ltcd-portfolio-episodes-2026-12-14.csv',prim_sorted,ep_fields)

def scoped_rows(syms,a='2015-01-01',b='2026-12-31'):
    return [r for s in syms for r in DATA[s]['rows'] if r['scored'] and a<=r['date']<=b]
def ep_subset(syms,lab,era=None):
    return [e for e in prim if e['symbol'] in syms and e['label']==lab and (era is None or e['era']==era)]

era_rows=[]
SCOPES=[('full_board_24',ASSETS),('non_gauge_19_incl_IBIT',[s for s in ASSETS if s not in GAUGES]),
        ('bottom_quality_18_ex_gauges_ex_IBIT',BQ18),('gauges_5',sorted(GAUGES))]
for scope,syms in SCOPES:
    for era,a,b in [('pooled_2015_2026','2015-01-01','2026-12-31')]+ERAS:
        rows=scoped_rows(syms,a,b)
        un=summ([r['fwd13'] for r in rows])
        bw=summ([r['fwd13'] for r in rows if r['label']=='BUY'])
        sw=summ([r['fwd13'] for r in rows if r['label']=='SELL'])
        be=ep_subset(syms,'BUY',None if era.startswith('pooled') else era)
        se=ep_subset(syms,'SELL',None if era.startswith('pooled') else era)
        bes=summ([e['fwd13_pct'] for e in be]); ses=summ([e['fwd13_pct'] for e in se])
        era_rows.append(dict(scope=scope,era=era,
            uncond_n=un['n'],uncond_mean_fwd13_pct=un['mean'],uncond_med_fwd13_pct=un['med'],uncond_hit_up_pct=un['hit_up'],
            buy_weeks_n=bw['n'],buy_weeks_mean_pct=bw['mean'],buy_weeks_med_pct=bw['med'],buy_weeks_hit_up_pct=bw['hit_up'],
            buy_weeks_minus_uncond_pp=round(bw['mean']-un['mean'],2) if bw['mean'] is not None else '',
            sell_weeks_n=sw['n'],sell_weeks_mean_pct=sw['mean'],sell_weeks_med_pct=sw['med'],sell_weeks_fall_pct=sw['fall'],
            sell_weeks_minus_uncond_pp=round(sw['mean']-un['mean'],2) if sw['mean'] is not None else '',
            buy_minus_sell_weeks_pp=round(bw['mean']-sw['mean'],2) if bw['mean'] is not None and sw['mean'] is not None else '',
            buy_episodes_n=len(be),buy_episodes_mean_fwd13_pct=bes['mean'],buy_episodes_med_fwd13_pct=bes['med'],buy_episodes_hit_up_pct=bes['hit_up'],
            sell_episodes_n=len(se),sell_episodes_mean_fwd13_pct=ses['mean'],sell_episodes_med_fwd13_pct=ses['med'],sell_episodes_fall_pct=ses['fall']))
write_csv('ltcd-portfolio-era-unconditional-2026-12-14.csv',era_rows,list(era_rows[0].keys()))

gauge_rows=[]
for s in ['VIX','WTI','USDCAD','DXY','US10Y']:
    for era,a,b in [('pooled_2015_2026','2015-01-01','2026-12-31')]+ERAS:
        rows=scoped_rows([s],a,b); un=summ([r['fwd13'] for r in rows])
        bw=summ([r['fwd13'] for r in rows if r['label']=='BUY']); sw=summ([r['fwd13'] for r in rows if r['label']=='SELL'])
        be=ep_subset([s],'BUY',None if era.startswith('pooled') else era)
        se=ep_subset([s],'SELL',None if era.startswith('pooled') else era)
        bes=summ([e['fwd13_pct'] for e in be]); ses=summ([e['fwd13_pct'] for e in se])
        gauge_rows.append(dict(symbol=s,era=era,uncond_n=un['n'],uncond_mean_fwd13_pct=un['mean'],
            uncond_med_fwd13_pct=un['med'],uncond_fall_pct=un['fall'],
            buy_weeks_n=bw['n'],buy_weeks_mean_pct=bw['mean'],buy_weeks_med_pct=bw['med'],buy_weeks_hit_up_pct=bw['hit_up'],
            buy_episodes_n=len(be),buy_episodes_mean_fwd13_pct=bes['mean'],buy_episodes_med_fwd13_pct=bes['med'],buy_episodes_hit_up_pct=bes['hit_up'],
            sell_weeks_n=sw['n'],sell_weeks_mean_pct=sw['mean'],sell_weeks_med_pct=sw['med'],sell_weeks_fall_pct=sw['fall'],
            sell_weeks_minus_uncond_pp=round(sw['mean']-un['mean'],2) if sw['mean'] is not None else '',
            buy_minus_sell_weeks_pp=round(bw['mean']-sw['mean'],2) if bw['mean'] is not None and sw['mean'] is not None else '',
            sell_episodes_n=len(se),sell_episodes_mean_fwd13_pct=ses['mean'],sell_episodes_med_fwd13_pct=ses['med'],
            sell_episodes_fall_pct=ses['fall'],
            sell_episode_mean_duration_weeks=round(st.mean(e['duration_weeks'] for e in se),2) if se else ''))
write_csv('ltcd-portfolio-gauge-sell-2026-12-14.csv',gauge_rows,list(gauge_rows[0].keys()))

def fall_row(scope,basis,eps):
    def pct(key,thr): return round(100*sum(1 for e in eps if e[key]!='' and e[key]<thr)/len(eps),1) if eps else ''
    return dict(scope=scope,basis=basis,n=len(eps),
        fall10_close_pct=pct('maxdd_close_13w_pct',-10),fall10_low_pct=pct('maxdd_low_13w_pct',-10),
        fall20_close_pct=pct('maxdd_close_13w_pct',-20),fall20_low_pct=pct('maxdd_low_13w_pct',-20),
        mean_maxdd_close_pct=round(st.mean(e['maxdd_close_13w_pct'] for e in eps),2) if eps else '',
        mean_maxdd_low_pct=round(st.mean(e['maxdd_low_13w_pct'] for e in eps),2) if eps else '',
        med_dist_above_26w_low_close_pct=round(st.median(e['dist_above_26w_low_close_pct'] for e in eps),1) if eps else '',
        med_dist_above_26w_low_low_pct=round(st.median(e['dist_above_26w_low_low_pct'] for e in eps),1) if eps else '',
        mean_fwd13_pct=round(st.mean(e['fwd13_pct'] for e in eps),2) if eps else '',
        hit_up_pct=round(100*sum(e['fwd13_pct']>0 for e in eps)/len(eps),1) if eps else '')
fall_rows=[
 fall_row('bottom_quality_18','BUY episodes (first confirmed week)',bq),
 fall_row('full_board_24','BUY episodes (first confirmed week)',[e for e in prim if e['label']=='BUY']),
 fall_row('gauges_5','BUY episodes (first confirmed week)',[e for e in prim if e['label']=='BUY' and e['is_gauge']]),
 fall_row('non_gauge_19_incl_IBIT','BUY episodes (first confirmed week)',[e for e in prim if e['label']=='BUY' and not e['is_gauge']])]
for n,a,b in ERAS:
    fall_rows.append(fall_row(f'bottom_quality_18 {n}','BUY episodes (first confirmed week)',[e for e in bq if e['era']==n]))
    fall_rows.append(fall_row(f'full_board_24 {n}','BUY episodes (first confirmed week)',[e for e in prim if e['label']=='BUY' and e['era']==n]))
# overlapping BUY-week basis, same excursion definitions
for scope,syms in [('full_board_24',ASSETS),('bottom_quality_18',BQ18)]:
    pseudo=[]
    for r in scoped_rows(syms):
        if r['headline']!='BUY' or r['fwd13'] is None: continue
        i=r['i']; closes=DATA[r['sym']]['closes']; lows=DATA[r['sym']]['lows']
        pseudo.append(dict(maxdd_close_13w_pct=(min(closes[i+1:i+14])/r['close']-1)*100,
            maxdd_low_13w_pct=(min(lows[i+1:i+14])/r['close']-1)*100,
            dist_above_26w_low_close_pct=(r['close']/min(closes[i:i+27])-1)*100,
            dist_above_26w_low_low_pct=(r['close']/min(lows[i:i+27])-1)*100,
            fwd13_pct=r['fwd13']))
    fall_rows.append(fall_row(scope,'BUY weeks (overlapping, stored headline basis)',pseudo))
write_csv('ltcd-portfolio-fall-closes-vs-lows-2026-12-14.csv',fall_rows,list(fall_rows[0].keys()))
write_csv('ltcd-portfolio-buy-and-hold-2026-12-14.csv',bh,list(bh[0].keys()))
