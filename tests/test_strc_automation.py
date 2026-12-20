#!/usr/bin/env python3
import datetime as dt, json, os, shutil, sys, tempfile
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..','tools'))
import strc_automation as sa
from strc_autoadd import load_holidays
ROOT=os.path.join(os.path.dirname(__file__),'..')
fails=[]
def check(name,cond,detail=''):
    print(('PASS' if cond else 'FAIL'),name,detail)
    if not cond: fails.append(name)
def temp_repo(schedule_text=None):
    d=tempfile.mkdtemp(); os.makedirs(os.path.join(d,'assets/data'))
    src=schedule_text or open(os.path.join(ROOT,'assets/data/strc_declared_schedule.csv')).read()
    open(os.path.join(d,'assets/data/strc_declared_schedule.csv'),'w').write(src)
    return d
# real Jan fixture vs schedule containing Jan = no_change green
d=temp_repo(); e=sa.run(d,2027,1,'shadow',os.path.join(ROOT,'tests/fixtures/strc-jan-8k-2026-12-15-real.htm'),accession='test-jan',today=dt.date(2026,12,19),alert=False)
check('jan no_change',e['classification']=='no_change' and e['gate']=='green',str(e))
check('audit written',os.path.exists(os.path.join(d,sa.AUDIT)))
check('state written',json.load(open(os.path.join(d,sa.STATE)))['processed']['test-jan']['gate']=='green')
# routine new month: schedule only Dec, Jan filing, rate known in state
dec='\n'.join(l for l in open(os.path.join(ROOT,'assets/data/strc_declared_schedule.csv')).read().splitlines() if l.startswith('record') or l.startswith('2026-12'))+'\n'
d=temp_repo(dec); json.dump({'processed':{},'last_rate_percent':12.0},open(os.path.join(d,sa.STATE),'w'))
e=sa.run(d,2027,1,'assisted',os.path.join(ROOT,'tests/fixtures/strc-jan-8k-2026-12-15-real.htm'),accession='test-routine',today=dt.date(2026,12,19),alert=False)
check('routine assisted proposed',e['classification']=='routine_new_month' and e['gate']=='green' and os.path.exists(os.path.join(d,sa.PROPOSED)),str(e))
check('assisted canonical unchanged',open(os.path.join(d,sa.SCHED)).read()==dec)
# auto green applies + rollback
e=sa.run(d,2027,1,'auto',os.path.join(ROOT,'tests/fixtures/strc-jan-8k-2026-12-15-real.htm'),accession='test-routine',today=dt.date(2026,12,19),alert=False)
check('auto green applied',e['applied'] and '2027-01-31' in open(os.path.join(d,sa.SCHED)).read())
sa.rollback(d,'test-routine'); check('rollback restores',open(os.path.join(d,sa.SCHED)).read()==dec)
# validated rate change: green, auto-applies with no approval, alerts after
d=temp_repo(dec); json.dump({'processed':{},'last_rate_percent':10.0},open(os.path.join(d,sa.STATE),'w'))
alerts=[]; orig_issue=sa.open_github_issue; sa.open_github_issue=lambda *a,**k: alerts.append((a,k))
try:
    e=sa.run(d,2027,1,'auto',os.path.join(ROOT,'tests/fixtures/strc-jan-8k-2026-12-15-real.htm'),accession='test-rate',today=dt.date(2026,12,19),alert=True)
finally:
    sa.open_github_issue=orig_issue
check('rate change green auto-applies no approval',e['classification']=='rate_change' and e['gate']=='green' and e['applied'] and e['approver'] is None,str(e))
check('rate change alert after apply',e['alert_after_apply'] and len(alerts)==1 and 'auto-applied' in alerts[0][0][0],str(alerts))
check('rate change schedule written','2027-01-31' in open(os.path.join(d,sa.SCHED)).read())
# ambiguous/conflicting rate change still needs approval; red still held
g,r=sa.gate('rate_change',[],['filing states no monthly total'],2027,1,dt.date(2026,12,19)); check('rate change ambiguous amber',g=='amber')
g,r=sa.gate('rate_change',['rows sum mismatch'],[],2027,1,dt.date(2026,12,19)); check('rate change conflict red',g=='red')
# kill switch
d=temp_repo(dec); json.dump({'processed':{},'last_rate_percent':12.0,'kill_switch':True},open(os.path.join(d,sa.STATE),'w'))
e=sa.run(d,2027,1,'auto',os.path.join(ROOT,'tests/fixtures/strc-jan-8k-2026-12-15-real.htm'),accession='test-kill',today=dt.date(2026,12,19),alert=False)
check('kill switch holds green',not e['applied'] and 'kill' in e['decision'])
# validation reds: arithmetic, missing rows, conditional
rows=[(dt.date(2027,2,d),dt.date(2027,2,d)+dt.timedelta(days=1),3) for d in range(1,29)]
red,amber=sa.validate(rows,999,12.0,2027,2,load_holidays(),'')
check('arithmetic red',bool(red))
red,amber=sa.validate(rows[:-1],81,None,2027,2,load_holidays(),'')
check('missing row red',bool(red))
red,amber=sa.validate(rows,84,12.0,2027,2,load_holidays(),'<p>STRC dividends are conditional</p>')
check('conditional red',any('conditional' in r for r in red))
# amendment current period red gate
g,r=sa.gate('amendment',[],[],2026,12,dt.date(2026,12,19)); check('amendment current red',g=='red')
g,r=sa.gate('schedule_correction',[],[],2027,2,dt.date(2026,12,19)); check('future correction amber',g=='amber')
# Dec legacy fixture parses via run shadow
d=temp_repo(); e=sa.run(d,2026,12,'shadow',os.path.join(ROOT,'tests/fixtures/strc-dec-8k-2026-11-16-real.htm'),accession='test-dec',today=dt.date(2026,12,19),alert=False)
check('dec legacy no_change',e['classification']=='no_change',str(e))
# audit dedupe
d=temp_repo(); sa.run(d,2027,1,'shadow',os.path.join(ROOT,'tests/fixtures/strc-jan-8k-2026-12-15-real.htm'),accession='dup',today=dt.date(2026,12,19),alert=False)
sa.run(d,2027,1,'shadow',os.path.join(ROOT,'tests/fixtures/strc-jan-8k-2026-12-15-real.htm'),accession='dup',today=dt.date(2026,12,19),alert=False)
check('audit dedupe',len(open(os.path.join(d,sa.AUDIT)).readlines())==1)
print(f"{'FAILURES '+str(fails) if fails else 'ALL PASS'}")
sys.exit(1 if fails else 0)
