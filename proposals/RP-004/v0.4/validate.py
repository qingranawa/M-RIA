"""RP-004 runnable constructed cases. No empirical or production-security claim."""
from irrm_engine import *
import subprocess, tempfile
from pathlib import Path
from copy import deepcopy
from itertools import product
from fractions import Fraction as Q
T0='2026-01-01T00:00:00Z'; T1='2026-01-02T00:00:00Z'; T2='2026-01-03T00:00:00Z'; T3='2026-01-04T00:00:00Z'; T4='2026-01-05T00:00:00Z'; T5='2026-01-06T00:00:00Z'
ROLES={'approver':['config_approver'],'locker':['case_locker'],'issuer':['g1_issuer'],'r1':['reviewer'],'r2':['reviewer']}
AUTH={'logs':['dataA'],'appeals':['dataB']}

def config(directory, pending=False, **changes):
    c=dict(id=directory,version='1',owner='owner',reason='constructed research configuration',scope='fixture',organization_ids=['org-A'],directory=directory,status='CONFIG_PENDING' if pending else 'VALID',weights=M2.W7,threshold='70',problem='constructed nested problem',window='fixed one-day exposure',population_definition='fixed account set',event_definition='one deduplicated operation',exposure_unit='day',evidence_policy='human-adjudicated fixture',scenario='actual',measurement_rationale='M3 candidate anchors')
    if pending: c.update(block_reason='no substantive intermediate levels',review_path='return M2')
    if directory=='new': c.update(threshold_star='69',p_conditions={'B':'core','Q2':'qualifier 2','Q3':'qualifier 3','Q4':'full target'},p_intermediate_justification='synthetic nested conditions only',maps={g:[0,1,2,3,4] for g in ('P01','S03','C02')},coverage_mode='event_ratio',population_mode='fixed',units={'S01':'ratio','S02':'event/day','S03':'category','S04':'hour'},intensity_mode='category',caps={'S01':'0.04','S02':2,'S04':4,'S03':100},frequency_multiplier=1,checklists={g:{str(i):1 for i in range(4)} for g in CHECKLISTS},checklist_definitions={g:{str(i):'fixture criterion '+str(i) for i in range(4)} for g in CHECKLISTS},e02_mode='checklist',category_definition='core, noncore, deprivation and equivalent route defined for fixture')
    c.update(changes); return deepcopy(c)

def case_for(e,*,old=None,new=None,scope=True,freq=True,profile=3,k_unknown=True,permissions=False,mode='TRIAL',fs=1,zero=False,organization_id='org-A'):
    old=old or config('old'); new=new or config('new'); refs={}
    for c in (old,new): refs[c['directory']]={k:c[k] for k in ('id','version')}; refs[c['directory']]['hash']=e.registry.register(c,'approver',T0)
    facts={}
    def f(id,v,requires=()):
        facts[id]={'status':'U' if v is None else 'KNOWN','value':v,'reviewer':'r1','statement':id,'at':T0,'evidence':[] if v is None else ['EV-'+id],'reason':'unverified' if v is None else None,'supplement':'obtain missing record' if v is None else None}
        return {'fact':id,'requires':list(requires)}
    p={k:f('p-'+k,1 if k=='B' or profile>=int(k[-1]) else 0) for k in ('B','Q2','Q3','Q4')} if profile is not None else {k:f('p-'+k,None) for k in ('B','Q2','Q3','Q4')}
    if profile==4: p={k:f('p-'+k,1 if k=='Q4' else None) for k in p}
    pop=f('population',100 if scope else None); exp=f('exposure',1 if freq else None)
    objects={str(i):{'deprived':f('d'+str(i),0),'restriction':f('r'+str(i),2),'equivalent':f('e'+str(i),1),'intensity':f('h'+str(i),0 if i<2 else 300),'duration':f('t'+str(i),3)} for i in range(3)}
    ledger=f('ledger',{} if zero else {'event1':f('coverage',objects)})
    inp={'P01':p,'severity':{'complete':f('complete',1),'ledger':ledger,'population':pop,'exposure':exp},'C02':f('C02',3)}
    targets={'N01':3,'N02':3,'C01':3,'R01':2,'R02':2,'E01':4,'E02':3,'E03':3,'E04':3,'F01':3,'F02':4,'F03':4,'F04':3}
    for code,val in targets.items(): inp[code]={str(i):f(code+'-'+str(i),int(i<val)) for i in range(4)}
    legacy={code:f('old-'+code,3,('population',) if code=='S01' else ('exposure',) if code=='S02' else ()) for code in OLD_IDS}
    gates={g:[f(g+str(i),1) for i in range(n)] for g,n in [('H',6),('K',3),('FS',4),('V',4)]}
    gates['K'][2]=f('K2',-1 if k_unknown else 1,('population','exposure')); gates['FS'][1]=f('FS1',fs)
    requirements=[]
    if permissions:
        for i,ds in enumerate(AUTH): requirements.append(dict(id='req'+str(i),grant_id='grant'+str(i),dataset=ds,person='investigator',purpose='preliminary',fields=['case_id','status'],start=T1,end=T5))
    case=dict(id='case',organization_id=organization_id,proposer='proposer',authority='issuer',cutoff=T0,start=T1,end=T5,operational_arm='B' if mode=='SIMULATED_ISSUANCE' else None,mode=mode,old_config=refs['old'],new_config=refs['new'],facts=facts,gates=gates,gate_resolution={'actor':'issuer','reason':'synthetic common adjudication'},reviewers=[{'id':'r1','order':'AB','times':[T0,T0],'old':legacy,'new':inp}],requirements=requirements,dissent=[],research_scope='synthetic limited scope, investigator, one resource unit')
    return case

def make(**kwargs):
    e=Engine(ROLES,AUTH); c=case_for(e,**kwargs); return e,c

def freeze(e,c):
    plan={k:deepcopy(c[k]) for k in ('id','organization_id','cutoff','old_config','new_config','proposer','authority','start','end','requirements','mode','operational_arm','research_scope')}
    plan['assignments']={r['id']:r['order'] for r in c['reviewers']}; plan['evidence_manifest']={id:hashlib.sha256(id.encode()).hexdigest() for r in c['facts'].values() for id in r['evidence']} # synthetic evidence digest, not actual evidence
    c['plan_hash']=e.freeze_plan(plan,'locker',T0)

def run(e,c,at=T1):
    freeze(e,c); e.lock(c,'locker',at); return e.evaluate(c['id'],'r1',at)

def check(name,test):
    global count
    test(); count+=1; print(name+': PASS')
def eq(a,b): assert a==b,(a,b)
def reject(fn):
    try: fn()
    except (ValueError,KeyError,TypeError,ZeroDivisionError): return
    raise AssertionError('invalid operation accepted')

def baseline():
    for p in sorted((ROOT/'baseline').glob('*validation.py')):
        out=subprocess.check_output([sys.executable,str(p)],cwd=p.parent); eq(out.replace(b'\r\n',b'\n'),p.with_name(p.name.replace('validation.py','test_results.txt')).read_bytes().replace(b'\r\n',b'\n'))

def full():
    e,c=make(); rid,o=run(e,c); eq([o['results'][a]['G1'] for a in 'ABCD'],['D','D','E','D']); eq([o['results'][a]['bounds'] for a in 'ABCD'],[['75','75'],['1155/16','1155/16'],['2225/32','2225/32'],['2225/32','2225/32']]); eq(len(o['measurements']['new']['r1']),19); eq(e.replay(rid),o)

def unknowns():
    expected={(False,False): [('69.375','76.875',-1,1,1,'D'),('67.5','75',-1,1,1,'D'),('63.671875','73.046875',-1,1,1,'D'),('63.671875','73.046875',-1,1,1,'D')],(False,True): [('72.1875','75.9375',1,1,1,'D'),('69.375','73.125',-1,1,1,'D'),('66.015625','70.703125',-1,1,1,'D'),('66.015625','70.703125',0,0,0,'E')],(True,False): [('72.1875','75.9375',1,1,1,'D'),('70.3125','74.0625',1,1,1,'D'),('67.1875','71.875',-1,1,1,'D'),('67.1875','71.875',0,0,0,'E')],(True,True): [('75','75',1,1,0,'A'),('72.1875','72.1875',1,1,0,'A'),('69.53125','69.53125',0,0,0,'E'),('69.53125','69.53125',0,0,0,'E')]}
    for a,b in product((False,True),repeat=2):
        e,c=make(scope=a,freq=b,new=config('new',threshold_star='73.046875'),k_unknown=False); _,o=run(e,c)
        for arm,ex in zip('ABCD',expected[a,b]):
            r=o['results'][arm]; eq((*map(Q,r['bounds']),r['I'],r['V08'],r['V'],r['G1']),(*map(Q,ex[:2]),*ex[2:])); eq(Q(r['T']),Q('73.046875' if arm=='D' else 70))

def pending():
    e,c=make(new=config('new',True)); c['reviewers'][0]['new']=None; _,o=run(e,c); eq(o['results']['A']['G1'],'D')
    for a in 'BCD':
        r=o['results'][a]; eq(r['status'],'CONFIG_PENDING'); assert not set(r)&{'bounds','T','I','V08','V','G1'}; eq(r['owner'],'owner'); assert r['config']['hash'] and r['reason'] and r['review_path']
    e,c=make(profile=None); _,o=run(e,c); assert o['results']['C']['status']=='VALID' and o['measurements']['new']['r1']['P01']['score'] is None
    e,c=make(old=config('old',True)); c['reviewers'][0]['old']=None; _,o=run(e,c); eq(o['results']['A']['status'],'CONFIG_PENDING'); eq(o['results']['B']['G1'],'D')

def p_trace():
    e,c=make(profile=4); _,o=run(e,c); p=o['measurements']['new']['r1']['P01']; eq(p['score'],'4'); eq(set(p['extra']['derived']),{'B','Q2','Q3'}); assert all(x['premise_fact_ids']==['p-Q4'] for x in p['extra']['derived'].values())
    e,c=make(profile=4); c['facts']['p-B'].update(status='KNOWN',value=0,evidence=['counter']); reject(lambda:run(e,c))

def severity_cases():
    e,c=make(new=config('new',intensity_mode='continuous')); _,o=run(e,c); eq(o['measurements']['new']['r1']['S03']['score'],'4')
    for mode,expected in [('event_ratio',None),('cumulative_ratio','0')]:
        e,c=make(new=config('new',coverage_mode=mode),zero=True); _,o=run(e,c); m=o['measurements']['new']['r1']; eq(m['S01']['score'],expected); eq(m['S02']['score'],'0'); eq(m['S03']['score'],None); eq(m['S04']['score'],None)
    e,c=make(); c['facts']['e0'].update(value=0); _,o=run(e,c); eq(o['measurements']['new']['r1']['S03']['score'],'7/3')

def permissions():
    e,c=make(permissions=True,mode='SIMULATED_ISSUANCE'); freeze(e,c); e.lock(c,'locker',T0); _,o=e.evaluate('case','r1',T0); eq(o['results']['B']['G1'],'C')
    for i,r in enumerate(c['requirements']): e.permissions.plan({**r,'id':r['grant_id'],'basis':'authorized fixture','commitment':'WILL_GRANT_AT_OR_BEFORE_ISSUANCE'},list(AUTH.values())[i][0],T0)
    rid,o=e.evaluate('case','r1',T0); eq(o['results']['B']['G1'],'D'); e.permissions.sign('grant0','dataA',T1); reject(lambda:e.issue_d(rid,'B','issuer',T1)); reject(lambda:e.permissions.sign('grant1','dataA',T1)); e.permissions.sign('grant1','dataB',T1); did=e.issue_d(rid,'B','issuer',T1)
    req=c['requirements'][0]; eq(e.permissions.may_read(did,{**req,'fields':['case_id']},'investigator',T1),True); eq(e.permissions.may_read(did,{**req,'fields':['private']},'investigator',T1),False); eq(e.permissions.may_read(did,req,'someone_else',T1),False); eq(e.permissions.may_read(did,{**req,'purpose':'other'},'investigator',T1),False)
    e.permissions.revoke('grant1','dataB',T2); eq(e.permissions.may_read(did,req,'investigator',T2),False); eq(e.replay(rid),o)
    archive,pin=export_archive(e); restored=restore_archive(archive,pin,ROLES,AUTH); eq(restored.replay(rid),o); eq(restored.permissions.may_read(did,req,'investigator',T3),False); reject(lambda:restore_archive(archive,'wrong',ROLES,AUTH)); eq(Audit.verify(e.audit.export()),True); bad=e.audit.export(); bad[-1]['body']['allowed']=True; eq(Audit.verify(bad),False)

def config_lock():
    e,c=make(); freeze(e,c); saved=deepcopy(c); reject(lambda:e.registry.register(config('new'),'approver',T0)); c['new_config']['hash']='forged'; reject(lambda:e.lock(c,'locker',T0)); e.lock(saved,'locker',T0); saved['facts']['p-Q4']['value']=1; saved['id']='changed'; _,o=e.evaluate('case','r1',T1); eq(o['measurements']['new']['r1']['P01']['score'],'3'); c2=config('new',version='2',threshold='60'); e.registry.register(c2,'approver',T1); _,o2=e.evaluate('case','r1',T1); eq(o,o2); reject(lambda:e.registry.register(config('old',version='2'),'owner',T1))

def multi():
    e,c=make(); r2=deepcopy(c['reviewers'][0]); r2['id']='r2'; r2['order']='BA'; c['facts']['unknown-review']=dict(status='U',value=None,reviewer='r2',statement='unresolved reviewer judgement',at=T0,evidence=[],reason='not confirmed',supplement='review'); r2['old']['P01']={'fact':'unknown-review'}; c['reviewers'].append(r2); _,o=run(e,c); r=o['results']['A']; eq(r['spread']['P01'],{'delta':None,'known':1,'unknown':1,'unknown_ratio':'1/2'}); eq(r['bounds'],['2325/32','2425/32'])

def precision():
    eq(M1.quant(Q('70'),Q('70'),70),1); eq(M1.quant(Q('69.99996875'),Q('69.99996875'),70),0)
    for v in ['NaN','Infinity','1e999999','1/0',True,0.1]: reject(lambda v=v:number(v))
    for s in ['{"x":1,"x":2}','{"x":0.1}','{"x":NaN}']: reject(lambda s=s:parse(s))
    for h,k,i,fs,v in product((-1,0,1),(-1,0,1),(-1,0,1),(-1,0,1),(0,1)): eq(M1.table(h,k,i,fs,v),[M1.decide(h,k,i,fs,v)])

def trial():
    e,c=make(); rid,_=run(e,c); reject(lambda:e.issue_d(rid,'B','issuer',T1)); e,c=make(k_unknown=False,fs=0); _,o=run(e,c); eq(o['results']['B']['G1'],'B')

def extended():
    e,c=make(new=config('new',scenario='prospective_single')); c['facts']['forecast']={'status':'KNOWN','value':'0.5','reviewer':'r1','statement':'forecast count','at':T0,'evidence':['forecast-evidence'],'reason':None,'supplement':None}; c['reviewers'][0]['new']['severity']['forecast_count']={'fact':'forecast'}; _,o=run(e,c); m=o['measurements']['new']['r1']; eq(m['S02']['score'],'1'); eq(m['S01']['score'],'3'); eq(m['S03']['score'],'2')
    e,c=make(); c['facts']['N01-0'].update(status='U',value=None,evidence=[],reason='unknown item',supplement='verify'); _,o=run(e,c); eq(o['measurements']['new']['r1']['N01']['score'],None)
    e,c=make(); c['facts']['FS1']['value']='NA'; c['gates']['FS'][1]['na_reason']='no external data needed'; _,o=run(e,c); eq(o['FS'],1)
    e,c=make(new=config('new',threshold_star='73.046876'),scope=False,freq=False); _,o=run(e,c); eq(o['results']['D']['G1'],'E'); eq(o['results']['C']['G1'],'D')
    e,c=make(); c['reviewers'][0]['new']['N01'].pop('0'); reject(lambda:run(e,c))
    e,c=make(new=config('new',threshold='60')); reject(lambda:run(e,c))

def plan_and_ricm():
    e,c=make(); freeze(e,c); c['research_scope']='changed scope'; reject(lambda:e.lock(c,'locker',T1))
    e,c=make(); freeze(e,c); c['facts']['p-Q4']['evidence']=['unfrozen']; reject(lambda:e.lock(c,'locker',T1))
    e,c=make(); freeze(e,c); c['reviewers'][0]['order']='BA'; reject(lambda:e.lock(c,'locker',T1))
    eq(ricm_interval([(1,1),(0,3)]),{'bounds':[1,3],'provisional':True,'procedure_level':3})
    reject(lambda:ricm_interval([(2,1)]))

def signing_other():
    e,c=make(k_unknown=False,fs=0,mode='SIMULATED_ISSUANCE'); rid,o=run(e,c); eq(o['results']['B']['G1'],'B'); reject(lambda:e.issue_other(rid,'B','issuer',T1)); cond=[{'id':'FS02','owner':'data manager','verification':'permission record','deadline':T4}]; d=e.issue_other(rid,'B','issuer',T1,conditions=cond); reject(lambda:e.confirm_b(d['id'],'issuer',T2,{},'unchanged')); conf={'FS02':{'satisfied':True,'evidence_ref':'permission-verified'}}; eq(e.confirm_b(d['id'],'issuer',T2,conf,'no material change independently attested')['G1'],'A'); reject(lambda:e.confirm_b(d['id'],'issuer',T2,conf,'unchanged')); a,pin=export_archive(e); restore_archive(a,pin,ROLES,AUTH)

def variable_population():
    e,c=make(new=config('new',population_mode='per_event')); c['facts']['ledger']['value']={'event1':{'population':{'fact':'population'},'coverage':{'fact':'coverage'}}}; _,o=run(e,c); eq(o['measurements']['new']['r1']['S01']['score'],'3')

def valid_u_full():
    e,c=make(profile=None,k_unknown=False,new=config('new',threshold_star=60,caps={'S01':'0.03','S02':1,'S04':3,'S03':100}));
    for id,r in c['facts'].items():
        if any(id.startswith(code+'-') for code in CHECKLISTS): r['value']=1
        if id.startswith('d') and id[1:].isdigit(): r['value']=1
    c['facts']['C02']['value']=4; _,o=run(e,c); r=o['results']['D']; eq(r['bounds'],['275/4','100']); eq(r['G1'],'A'); eq(r['I'],1)

def archive_process():
    e,c=make(); rid,out=run(e,c); archive,pin=export_archive(e)
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/'archive.json'; p.write_text(canonical(archive),encoding='utf-8')
        code="from irrm_engine import *; from validate import ROLES,AUTH; import sys; e=restore_archive(parse(Path(sys.argv[1]).read_text()),sys.argv[2],ROLES,AUTH); print(digest(e.replay(sys.argv[3])))"
        got=subprocess.check_output([sys.executable,'-c',code,str(p),pin,rid],cwd=ROOT,text=True).strip(); eq(got,rid)

def unknown_dependency(c):
    c['facts']['unknown-dep']={'status':'U','value':None,'reviewer':'r1','statement':'independent missing fact','at':T0,'evidence':[],'reason':'not verified','supplement':'obtain evidence'}
    return 'unknown-dep'

def reject_evaluation(e,c):
    freeze(e,c); e.lock(c,'locker',T0)
    before=e.audit.export(); reject(lambda:e.evaluate(c['id'],'r1',T1))
    eq(e.audit.export(),before); eq(e._runs,{}); eq(e._last_run,{})

def raw_grade_regression():
    # Original review counterexample with same fixture and exact fractions.
    for grade,masked in [(3,False),(5,False),(5,True),(3,True)]:
        e,c=make(); c['facts']['C02']['value']=grade
        if masked: c['reviewers'][0]['new']['C02']['requires']=[unknown_dependency(c)]
        if grade==5: reject_evaluation(e,c); continue
        _,out=run(e,c); r=out['results']['C']
        if masked:
            eq((r['bounds'],r['I'],r['V08'],r['V'],r['G1']),(['2075/32','2275/32'],-1,1,1,'D'))
            eq(out['measurements']['new']['r1']['C02']['score'],None)
            assert 'unknown-dep' in out['measurements']['new']['r1']['C02']['unknown_reason']['unresolved']
        else: eq((r['bounds'],r['I'],r['V08'],r['V'],r['G1']),(['2225/32','2225/32'],0,0,0,'E'))
    e,c=make(); c['facts']['C02'].update(status='U',value=None,evidence=[],reason='unknown grade',supplement='verify'); _,out=run(e,c); eq(out['measurements']['new']['r1']['C02']['score'],None)

def raw_validation_matrix():
    # Field-specific raw validation on every actively used scalar input path.
    cases=[('C02',True,{},lambda c:c['reviewers'][0]['new']['C02']),
           ('old-P01','4.01',{},lambda c:c['reviewers'][0]['old']['P01']),
           ('p-B',2,{},lambda c:c['reviewers'][0]['new']['P01']['B']),
           ('N01-0',2,{},lambda c:c['reviewers'][0]['new']['N01']['0']),
           ('H0',2,{},lambda c:c['gates']['H'][0]),
           ('FS1','NA',{},lambda c:c['gates']['FS'][1]),
           ('complete',2,{},lambda c:c['reviewers'][0]['new']['severity']['complete']),
           ('population',0,{},lambda c:c['reviewers'][0]['new']['severity']['population']),
           ('exposure',0,{},lambda c:c['reviewers'][0]['new']['severity']['exposure']),
           ('ledger',[],{},lambda c:c['reviewers'][0]['new']['severity']['ledger']),
           ('coverage',[],{},lambda c:c['facts']['ledger']['value']['event1']),
           ('d0',2,{},lambda c:c['facts']['coverage']['value']['0']['deprived']),
           ('r0',4,{},lambda c:c['facts']['coverage']['value']['0']['restriction']),
           ('e0',2,{},lambda c:c['facts']['coverage']['value']['0']['equivalent']),
           ('t0','-1',{},lambda c:c['facts']['coverage']['value']['0']['duration']),
           ('h0','-1',{'new':config('new',intensity_mode='continuous')},lambda c:c['facts']['coverage']['value']['0']['intensity'])]
    for fact,bad,opts,ref in cases:
        e,c=make(**opts); c['facts'][fact]['value']=bad; ref(c)['requires']=[unknown_dependency(c)]; reject_evaluation(e,c)
    e,c=make(new=config('new',e02_mode='ratio')); c['facts']['E02-0']['value']='1.01'; c['reviewers'][0]['new']['E02']={'fact':'E02-0','requires':[unknown_dependency(c)]}; reject_evaluation(e,c)
    e,c=make(new=config('new',scenario='prospective_single')); c['facts']['forecast']=deepcopy(c['facts']['exposure']); c['facts']['forecast']['value']='-1'; c['reviewers'][0]['new']['severity']['forecast_count']={'fact':'forecast','requires':[unknown_dependency(c)]}; reject_evaluation(e,c)
    e,c=make(new=config('new',population_mode='per_event')); c['facts']['population']['value']=0; c['facts']['ledger']['value']={'event1':{'population':{'fact':'population','requires':[unknown_dependency(c)]},'coverage':{'fact':'coverage'}}}; reject_evaluation(e,c)
    # A masked ancestor cannot hide an invalid known active child.
    for ancestor in ('ledger','coverage'):
        e,c=make(); c['facts']['r0']['value']=5; dep=unknown_dependency(c)
        ref=c['reviewers'][0]['new']['severity']['ledger'] if ancestor=='ledger' else c['facts']['ledger']['value']['event1']; ref['requires']=[dep]; reject_evaluation(e,c)
    # Valid nested input with masked ancestor still yields U, not an error.
    e,c=make(); c['reviewers'][0]['new']['severity']['ledger']['requires']=[unknown_dependency(c)]; _,out=run(e,c); eq(out['measurements']['new']['r1']['S03']['score'],None)

def rechain(archive):
    prev='GENESIS'
    for row in archive['audit']:
        row['prev']=prev; row['hash']=digest({k:v for k,v in row.items() if k!='hash'}); prev=row['hash']
    return digest(archive)

def organization_scope():
    e,c=make(); rid,out=run(e,c); eq(out['organization_id'],'org-A'); archive,pin=export_archive(e); eq(restore_archive(archive,pin,ROLES,AUTH).replay(rid),out)
    # Cross-organization old or new config, including a pending config.
    for kind,pending in [('old',False),('new',False),('new',True)]:
        e,c=make(**{kind:config(kind,pending,organization_ids=['org-B'])}); reject(lambda:freeze(e,c)); eq(e._plans,{})
    # Change after freeze, even if both configurations cover the replacement organization.
    e,c=make(old=config('old',organization_ids=['org-A','org-C']),new=config('new',organization_ids=['org-A','org-C'])); freeze(e,c); c['organization_id']='org-C'; reject(lambda:e.lock(c,'locker',T0)); eq(e._cases,{})
    for ids in ([],['org-A','org-A'],['*'],'org-A',[None],[' org-A']):
        e=Engine(ROLES,AUTH); reject(lambda:e.registry.register(config('new',organization_ids=ids),'approver',T0))
    e=Engine(ROLES,AUTH); conf=config('new'); del conf['organization_ids']; reject(lambda:e.registry.register(conf,'approver',T0))
    e,c=make(); del c['organization_id']; reject(lambda:freeze(e,c))
    # Semantic replay must reject wrong scope even with a recomputed hash chain and digest.
    for event in ('PLAN_FREEZE','CASE_LOCK'):
        bad=deepcopy(archive); row=next(r for r in bad['audit'] if r['kind']==event); field='plan' if event=='PLAN_FREEZE' else 'case'; row['body'][field]['organization_id']='org-C'; row['body']['hash']=digest(row['body'][field]); pin2=rechain(bad); assert Audit.verify(bad['audit']); reject(lambda:restore_archive(bad,pin2,ROLES,AUTH))
    # Explicit shared scope is valid but still binds one organization in the case.
    e,c=make(old=config('old',organization_ids=['org-A','org-B']),new=config('new',organization_ids=['org-B']),organization_id='org-B'); _,out=run(e,c); eq(out['organization_id'],'org-B')
    # A direct replay of an internally corrupted locked snapshot also fails.
    e,c=make(); rid,_=run(e,c); e._cases['case']['case']['organization_id']='org-C'; reject(lambda:e.replay(rid))

def prospective_ledger_cardinality():
    # Review counterexample: validate known ledger cardinality before dependency U.
    for count_rows,masked in product((0,1,2),(False,True)):
        e,c=make(new=config('new',scenario='prospective_single'))
        c['facts']['forecast']=deepcopy(c['facts']['exposure']); c['facts']['forecast']['value']='0.5'
        sev=c['reviewers'][0]['new']['severity']; sev['forecast_count']={'fact':'forecast'}
        c['facts']['ledger']['value']={f'event{i}':{'fact':'coverage'} for i in range(count_rows)}
        if masked: sev['ledger']['requires']=[unknown_dependency(c)]
        if count_rows!=1:
            freeze(e,c); e.lock(c,'locker',T0); before=e.audit.export()
            for engine in (e,restore_archive(*export_archive(e),ROLES,AUTH)):
                try: engine.evaluate(c['id'],'r1',T1)
                except ValueError as exc: eq(str(exc),'single prospective scenario required')
                else: raise AssertionError('invalid prospective ledger accepted')
                eq(engine.audit.export(),before); eq(engine._runs,{}); eq(engine._last_run,{})
            continue
        rid,out=run(e,c); r=out['results']['C']; m=out['measurements']['new']['r1']
        if masked:
            eq((r['bounds'],r['I'],r['V08'],r['V'],r['G1']),(['3775/64','4675/64'],-1,1,1,'D'))
            for code in ('S01','S03','S04'):
                eq(m[code]['score'],None); assert 'unknown-dep' in m[code]['unknown_reason']['unresolved']
        else:
            eq((r['bounds'],r['I'],r['V08'],r['V'],r['G1']),(['4375/64','4375/64'],0,0,0,'E'))
            eq([m[code]['score'] for code in ('S01','S03','S04')],['3','2','3'])
        eq(m['S02']['score'],'1')
        eq(restore_archive(*export_archive(e),ROLES,AUTH).replay(rid),out)
    # An actually unknown ledger is not a known empty ledger.
    e,c=make(new=config('new',scenario='prospective_single'))
    c['facts']['forecast']=deepcopy(c['facts']['exposure']); c['facts']['forecast']['value']='0.5'
    c['reviewers'][0]['new']['severity']['forecast_count']={'fact':'forecast'}
    c['facts']['ledger'].update(status='U',value=None,evidence=[],reason='scenario record unavailable',supplement='obtain scenario record')
    _,out=run(e,c); eq(out['results']['C']['bounds'],['3775/64','4675/64']); eq(out['measurements']['new']['r1']['S01']['score'],None)

if __name__=='__main__':
    count=0
    for name,fn in [('BL01 frozen baseline stdout byte match (3)',baseline),('EN01 all 19 measures and four-arm results',full),('EN02 dual-directory facts 4x4 complete tuples',unknowns),('EN03 pending and factual U separation',pending),('EN04 P01 actual fact ID closure and conflict',p_trace),('EN05 severity aggregation and zero events',severity_cases),('EN06 multiple grants signing and revocation, audit integrity',permissions),('EN07 immutable config and case locks',config_lock),('EN08 joint reviewer interval and unknown proportion',multi),('EN09 exact thresholds, resource input, 162 decision states',precision),('EN10 trial isolation and G1-B',trial),('EN11 prospective, U checklist, NA, threshold boundary, config shape',extended),('EN12 cross-process archive reconstruction',archive_process),('EN13 plan freeze and separate RICM interval',plan_and_ricm),('EN14 simulated B signing and condition confirmation',signing_other),('EN15 per-event population denominator',variable_population),('EN16 valid factual U with passing lower bound',valid_u_full),('EN17 raw ordinal before U (review counterexample)',raw_grade_regression),('EN18 raw validation across active inputs and masked ancestors',raw_validation_matrix),('EN19 organization scope freeze, lock, evaluation and replay',organization_scope),('EN20 prospective known ledger cardinality before U and archive replay',prospective_ledger_cardinality)]: check(name,fn)
    print(f'TOTAL {count}/{count} groups PASS; synthetic reference-engine checks only.')
