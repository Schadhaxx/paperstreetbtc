#!/usr/bin/env python3
"""STRC schedule automation (stage 2, shadow/assisted first).

SEC EDGAR is source of truth. Parses ONLY STRC column via
strc_filing_check.parse_declaration_table. Validates, diffs vs
assets/data/strc_declared_schedule.csv, classifies revision, gates:
 green routine future month OR rate change, all SEC invariants pass ->
       auto-apply only in --mode auto and kill switch off; a validated
       rate change alerts after applying (SEC filing is source of truth,
       no human approval needed)
 amber ambiguous/conflicting: layout-pay pattern / missing rate/total /
       future correction -> prepare proposed schedule, require
       --approve NAME to apply
 red   amendment to declared/past period, conditional language,
       arithmetic/date/duplicate/conflict -> stop, alert, no write to
       canonical schedule
Modes: shadow (audit+state only), assisted (proposed file), auto.
Audit: assets/data/strc_audit_log.jsonl append-only, deduped by
accession+hash+classification. Prior canonical copies in
assets/data/strc_versions/ enable --rollback.
Kill switch: env STRC_AUTO_APPLY=0 or state kill_switch true.
No other preferred series is read, stored, or reported.
"""
import argparse, calendar, csv, datetime as dt, hashlib, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import strc_filing_check as fc
from strc_autoadd import load_holidays, next_session, open_github_issue, read_schedule, _cents

SCHED='assets/data/strc_declared_schedule.csv'
STATE='assets/data/strc_automation_state.json'
AUDIT='assets/data/strc_audit_log.jsonl'
PROPOSED='assets/data/strc_proposed_schedule.csv'
VERSIONS='assets/data/strc_versions'
COND=re.compile(r'\b(conditional|contingent|subject to (?:board|approval|availability)|if declared|may be (?:reduced|suspended|omitted))\b',re.I)

def sha(b): return hashlib.sha256(b if isinstance(b,bytes) else b.encode()).hexdigest()
def rows_to_sched(rows): return {r:(f"{a/100:.2f}",p.isoformat()) for r,p,a in rows}
def sched_text(sched):
    out=['record,rate,pay']
    for d in sorted(sched): out.append(f"{d.isoformat()},{sched[d][0]},{sched[d][1]}")
    return '\n'.join(out)+'\n'
def load_state(repo):
    p=os.path.join(repo,STATE)
    if os.path.exists(p):
        try: return json.load(open(p))
        except Exception: return {'processed':{},'kill_switch':False}
    return {'processed':{},'kill_switch':False}
def save_json(repo,rel,obj):
    p=os.path.join(repo,rel); os.makedirs(os.path.dirname(p),exist_ok=True)
    tmp=p+'.tmp'; open(tmp,'w').write(json.dumps(obj,indent=2,sort_keys=True)+'\n'); os.replace(tmp,p)
def append_audit(repo,entry):
    p=os.path.join(repo,AUDIT); os.makedirs(os.path.dirname(p),exist_ok=True)
    key=(entry.get('accession'),entry.get('source_hash'),entry.get('classification'),entry.get('decision'))
    if os.path.exists(p):
        for line in open(p):
            try:
                e=json.loads(line)
                if (e.get('accession'),e.get('source_hash'),e.get('classification'),e.get('decision'))==key: return False
            except Exception: pass
    with open(p,'a') as f: f.write(json.dumps(entry,sort_keys=True)+'\n')
    return True

def validate(rows,total,rate,year,month,holidays,html=''):
    """Return (errors_red, warnings_amber)."""
    red=[]; amber=[]
    ndays=calendar.monthrange(year,month)[1]
    dates=[r for r,_,_ in rows]
    if len(rows)!=ndays: red.append(f'row count {len(rows)} != days in month {ndays}')
    if dates!=[dt.date(year,month,d) for d in range(1,ndays+1)]: red.append('record dates not consecutive full month / duplicates')
    s=sum(a for _,_,a in rows)
    if total is None: amber.append('filing states no monthly total')
    elif s!=total: red.append(f'rows sum {s}c != stated total {total}c')
    if rate is None: amber.append('annual rate not parsed')
    elif total is not None and abs(round(rate*100/12)-total)>1: red.append(f'total {total}c does not reconcile rate {rate}% x $100/12')
    for rec,pay,amt in rows:
        if pay<=rec: red.append(f'pay {pay} not after record {rec}')
        if amt<=0 or amt>100: red.append(f'amount {amt}c out of range {rec}')
        elif pay!=next_session(rec,holidays): amber.append(f'pay pattern differs next-session {rec}->{pay}')
    # conditional language near STRC declaration
    text=' '.join(re.sub(r'<[^>]+>',' ',html).split())
    for m in COND.finditer(text):
        if 'STRC' in text[max(0,m.start()-500):m.end()+500]: red.append(f'conditional language: {m.group(0)}'); break
    return red,sorted(set(amber))

def classify(rows,total,rate,year,month,schedule,state,form='8-K',today=None):
    today=today or dt.date.today()
    existing={d:v for d,v in schedule.items() if d.year==year and d.month==month}
    new=rows_to_sched(rows)
    if existing and existing==new: return 'no_change'
    if form.endswith('/A'): return 'amendment'
    if existing: return 'schedule_correction'
    last_rate=state.get('last_rate_percent')
    if rate is not None and last_rate is not None and abs(rate-last_rate)>1e-9: return 'rate_change'
    return 'routine_new_month'

def gate(classification,red,amber,year,month,today=None):
    today=today or dt.date.today()
    reasons=list(red)+list(amber)
    if red: return 'red',reasons
    if classification in ('amendment','schedule_correction'):
        # correction to current/past period is red; future correction amber
        if dt.date(year,month,1)<=today: return 'red',reasons+[f'{classification} affects current/past period']
        return 'amber',reasons+[classification]
    if amber: return 'amber',reasons
    if classification=='rate_change':
        # Validated SEC rate change: auto-apply (mode auto), alert after.
        # Approval is only for ambiguous/conflicting (amber) or red filings.
        return 'green',reasons+['rate change validated against SEC filing; auto-apply, alert after']
    return 'green',reasons

def discover(year,month,lookback=75,opener=None,today=None):
    """Newest 8-K/8-K/A containing target month table; returns dict."""
    today=today or dt.date.today()
    subs=json.loads(fc._fetch(fc.SUBMISSIONS_URL,opener=opener))
    r=subs.get('filings',{}).get('recent',{})
    cutoff=today-dt.timedelta(days=lookback)
    for form,acc,fdate,doc in zip(r.get('form',[]),r.get('accessionNumber',[]),r.get('filingDate',[]),r.get('primaryDocument',[])):
        if form not in ('8-K','8-K/A'): continue
        try: filed=dt.date.fromisoformat(fdate)
        except ValueError: continue
        if filed<cutoff: continue
        url=f"https://www.sec.gov/Archives/edgar/data/{fc.CIK}/{acc.replace('-','')}/{doc}"
        html=fc._fetch(url,opener=opener).decode('utf-8','replace')
        try: rows,total=fc.parse_declaration_table(html,year,month)
        except fc.TableNotFound: continue
        return {'accession':acc,'form':form,'filed':fdate,'url':url,'html':html,'rows':rows,'total':total}
    raise fc.TableNotFound(f'no 8-K/8-K/A in {lookback}d with STRC table {year}-{month:02d}')

def apply_schedule(repo,schedule,rows,accession):
    merged=dict(schedule); merged.update(rows_to_sched(rows))
    # validate merged via temp read_schedule semantics: pay next-session enforced there;
    # amber pay-pattern filings must not silently break loader, so caller gates that.
    p=os.path.join(repo,SCHED)
    if os.path.exists(p):
        vdir=os.path.join(repo,VERSIONS); os.makedirs(vdir,exist_ok=True)
        prior=os.path.join(vdir,f"prior-{accession or 'manual'}.csv")
        if not os.path.exists(prior): open(prior+'.tmp','w').write(open(p).read()); os.replace(prior+'.tmp',prior)
    tmp=p+'.tmp'; open(tmp,'w').write(sched_text(merged)); os.replace(tmp,p)
    return merged

def rollback(repo,accession):
    prior=os.path.join(repo,VERSIONS,f"prior-{accession}.csv")
    if not os.path.exists(prior): raise FileNotFoundError(prior)
    p=os.path.join(repo,SCHED); tmp=p+'.tmp'; open(tmp,'w').write(open(prior).read()); os.replace(tmp,p)
    append_audit(repo,{'ts':dt.datetime.now(dt.timezone.utc).isoformat(),'accession':accession,'classification':'rollback','decision':'rolled_back','source_hash':sha(open(prior,'rb').read())})
    return prior

def run(repo,year,month,mode='shadow',filing_file=None,accession=None,form='8-K',approve=None,today=None,alert=True):
    holidays=load_holidays(); state=load_state(repo)
    if filing_file:
        html=open(filing_file,encoding='utf-8',errors='replace').read()
        rows,total=fc.parse_declaration_table(html,year,month)
        filing={'accession':accession or os.path.basename(filing_file),'form':form,'filed':'fixture','url':filing_file,'html':html,'rows':rows,'total':total}
    else:
        filing=discover(year,month,today=today)
    html,rows,total=filing['html'],filing['rows'],filing['total']
    rate=fc.parse_dividend_rate(html,year,month)
    sched_path=os.path.join(repo,SCHED)
    schedule=read_schedule(sched_path,holidays,{f'{year}-{month:02d}':total} if total else {}) if os.path.exists(sched_path) else {}
    red,amber=validate(rows,total,rate,year,month,holidays,html)
    cls=classify(rows,total,rate,year,month,schedule,state,filing['form'],today)
    g,reasons=gate(cls,red,amber,year,month,today)
    kill=state.get('kill_switch') or os.environ.get('STRC_AUTO_APPLY')=='0'
    decision='shadow_only' if mode=='shadow' else 'proposed'
    applied=False
    if cls=='no_change': decision='no_change'
    elif g=='red': decision='held_red'
    elif mode=='assisted':
        merged=dict(schedule); merged.update(rows_to_sched(rows))
        p=os.path.join(repo,PROPOSED); os.makedirs(os.path.dirname(p),exist_ok=True); open(p+'.tmp','w').write(sched_text(merged)); os.replace(p+'.tmp',p)
        if approve and g=='amber':
            apply_schedule(repo,schedule,rows,filing['accession']); applied=True; decision=f'approved_by:{approve}'
    elif mode=='auto':
        if g=='green' and not kill:
            apply_schedule(repo,schedule,rows,filing['accession']); applied=True; decision='auto_applied'
        elif g=='amber' and approve:
            apply_schedule(repo,schedule,rows,filing['accession']); applied=True; decision=f'approved_by:{approve}'
        else: decision='held_'+g+('_kill_switch' if kill and g=='green' else '')
    entry={'ts':dt.datetime.now(dt.timezone.utc).isoformat(),'accession':filing['accession'],'form':filing['form'],'filed':filing['filed'],'source_url':filing['url'],'source_hash':sha(html),'period':f'{year}-{month:02d}','rate_percent':rate,'rows':len(rows),'total_cents':total,'classification':cls,'gate':g,'reasons':reasons,'mode':mode,'decision':decision,'applied':applied,'approver':approve,'alert_after_apply':bool(applied and cls=='rate_change')}
    append_audit(repo,entry)
    state.setdefault('processed',{})[filing['accession']]={'hash':entry['source_hash'],'period':entry['period'],'classification':cls,'gate':g,'decision':decision}
    if (applied or cls=='no_change') and rate is not None: state['last_rate_percent']=rate
    save_json(repo,STATE,state)
    if alert and entry['alert_after_apply']:
        open_github_issue(f"STRC automation rate change auto-applied {year}-{month:02d} {filing['accession']}",
            'Validated SEC rate change applied without approval; alerting after.\n'+json.dumps(entry,indent=2),
            labels=['strc-verifier'],assignees=['Schadhaxx'])
    elif alert and g in ('amber','red') and cls!='no_change':
        open_github_issue(f"STRC automation {g}: {cls} {year}-{month:02d} {filing['accession']}",
            json.dumps(entry,indent=2),labels=['strc-verifier'],assignees=['Schadhaxx'])
    return entry

def main(argv=None):
    ap=argparse.ArgumentParser(description='STRC EDGAR automation shadow/assisted/auto')
    ap.add_argument('--repo',default='.'); ap.add_argument('--year',type=int); ap.add_argument('--month',type=int)
    ap.add_argument('--mode',choices=['shadow','assisted','auto'],default='shadow')
    ap.add_argument('--filing-file'); ap.add_argument('--accession'); ap.add_argument('--form',default='8-K')
    ap.add_argument('--approve',help='approver name for amber apply in assisted/auto')
    ap.add_argument('--rollback',metavar='ACCESSION')
    a=ap.parse_args(argv)
    if a.rollback:
        print('rolled back from',rollback(a.repo,a.rollback)); return 0
    now=dt.datetime.now(dt.timezone.utc)
    # default target: next month (declaration lands mid-month prior)
    y,m=(a.year,a.month) if a.year and a.month else ((now.year+ (now.month==12)), now.month%12+1)
    try: e=run(a.repo,y,m,a.mode,a.filing_file,a.accession,a.form,a.approve)
    except fc.EdgarUnreachable as ex: print('STRC automation: EDGAR unreachable',ex,file=sys.stderr); return 2
    except fc.TableNotFound as ex:
        if not a.filing_file and now.day<20:
            print('STRC automation: next declaration not filed yet (waiting):',ex); return 0
        print('STRC automation: table not found',ex,file=sys.stderr)
        open_github_issue(f'STRC automation: declaration missing {y}-{m:02d}',str(ex),labels=['strc-verifier'],assignees=['Schadhaxx'])
        return 3
    print(json.dumps(e,indent=2))
    return 1 if e['gate']=='red' else 0
if __name__=='__main__': sys.exit(main())
