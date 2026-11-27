"""Constructed tests only. fixture_batch adapted from frozen validate_m5.fixture; separate case IDs by cohort."""
from joint import *
import copy

def run():
 with tempfile.TemporaryDirectory() as d:
    root=Path(d); P=boot(root/'frozen'); E=P.E
    # Load frozen construction helper names; never change the frozen source.
    import validate_m5 as fx
    globals().update({k:v for k,v in vars(fx).items() if not k.startswith('_') and k not in {'ROOT','main','require','Q','Path','sys','tempfile'}})
    a,ar=fixture_batch(root/'cal','cal'); b,br=fixture_batch(root/'val','val')
    for item in br['cases'].values(): item['unblind_at']='2026-01-05T00:00:00Z'
    for f in b['flow'].values():f['at']='2026-01-05T00:00:00Z'
    br['flow_hash']=E.digest(b['flow'])
    r=P.analyze(a,ar,root/'cal'); c=r['case_details'][0]
    p={'schema':'JOINT-M5-M6-1','mode':'SYNTHETIC_TOOL_TEST','study_id':'TEST','approval_id':'constructed','custodian':'independent-synthetic','scope_reason':'constructed comparability only','frozen_at':'2025-12-31T00:00:00Z','organization_id':'org-A','cohorts':{'calibration':a['enrolled'],'validation':b['enrolled']},'minimum':{k:{'resolved':3,'clusters':3,'approve_reference':1,'reject_reference':1} for k in ('calibration','validation')},'validation_criteria':{'max_mean_loss':4,'max_relative_approval_rate':1,'max_relative_rejection_rate':1,'min_resolved_coverage':'0.5'},'allowed_new_config_hashes':[c['config_hashes']['new']],'loss':{'exact':0,'discordant_approval':4,'discordant_rejection':4,'uncertainty_or_investigation_difference':1,'startup_authorization_difference':1},'candidates':[{'id':'default-five','formula':'IRI5','weights':{'P':25,'S':15,'N':20,'C':10,'R':10},'threshold':70},{'id':'test-five','formula':'IRI5','weights':{'P':20,'S':20,'N':20,'C':10,'R':10},'threshold':65},{'id':'default-seven','formula':'IRI7','weights':{'P':25,'S':15,'N':20,'C':10,'R':10,'E':15,'F':5},'threshold':70}]}
    ph=canonical_hash(p); cal=run_calibration(P,p,ph,a,ar,root/'cal'); ch=canonical_hash(cal); lock={'plan_sha256':ph,'calibration_sha256':ch,'selected':cal['selected'],'custodian':p['custodian'],'approval_id':'constructed-lock','m5_review_id':'constructed-review-only','validation_access_confirmed':True,'locked_at':'2026-01-04T00:00:00Z'}; lh=canonical_hash(lock)
    n=0
    def check(label,fn):
        nonlocal n
        fn(); n+=1; print(label+': PASS')
    def eq(x,y):
        if x!=y: raise AssertionError((x,y))
    def bad(fn):
        try:fn()
        except (ValueError,KeyError,TypeError):return
        raise AssertionError('invalid input accepted')
    def mutated(obj,fn):
        x=copy.deepcopy(obj); fn(x);return x
    check('J01 calibration actual frozen archives, baseline equality',lambda:(eq(cal['coverage']['resolved'],8),eq(cal['excluded']['blocked_or_return_M2'],1),eq(cal['excluded']['reference_unresolved'],1),eq(cal['candidate_results'][0]['metrics'],cal['baseline_C'])))
    check('J02 complete independent validation with locked candidate',lambda:(eq(run_validation(P,p,ph,cal,ch,lock,lh,b,br,root/'val')['coverage']['resolved'],8),eq(run_validation(P,p,ph,cal,ch,lock,lh,b,br,root/'val')['release_status'],'NOT_AUTHORIZED')))
    check('J03 cluster overlap rejected',lambda:bad(lambda:valid_plan(mutated(p,lambda x:x['cohorts']['validation'][0].update(cluster_id=a['enrolled'][0]['cluster_id'])),P)))
    check('J04 case ID overlap rejected',lambda:bad(lambda:valid_plan(mutated(p,lambda x:x['cohorts']['validation'][0].update(case_id=a['enrolled'][0]['case_id'])),P)))
    check('J05 wrong cohort rejected',lambda:bad(lambda:run_validation(P,p,ph,cal,ch,lock,lh,a,ar,root/'cal')))
    check('J06 early unblind rejected',lambda:bad(lambda:run_validation(P,p,ph,cal,ch,lock,lh,b,mutated(br,lambda x:next(iter(x['cases'].values())).update(unblind_at='2026-01-03T00:00:00Z')),root/'val')))
    check('J07 plan, selection and calibration tampering rejected',lambda:(bad(lambda:run_calibration(P,p,'0'*64,a,ar,root/'cal')),bad(lambda:run_validation(P,p,ph,cal,'0'*64,lock,lh,b,br,root/'val')),bad(lambda:run_validation(P,p,ph,cal,ch,mutated(lock,lambda x:x.update(approval_id='changed')),lh,b,br,root/'val'))))
    def insuff():
        q=mutated(p,lambda x:x['minimum']['calibration'].update(resolved=10)); z=run_calibration(P,q,canonical_hash(q),a,ar,root/'cal'); eq(z['selected'],None);eq(z['minimum_met'],False)
    check('J08 insufficient evidence blocks selection',insuff)
    check('J09 unauthorized measurement scope rejected',lambda:bad(lambda:run_calibration(P,(q:=mutated(p,lambda x:x.update(allowed_new_config_hashes=['0'*64]))),canonical_hash(q),a,ar,root/'cal')))
    check('J10 invalid loss and weights rejected',lambda:(bad(lambda:valid_plan(mutated(p,lambda x:x['loss'].update(discordant_approval=0)),P)),bad(lambda:valid_plan(mutated(p,lambda x:x['candidates'][0]['weights'].update(P=-1)),P))))
    check('J11 mode separation',lambda:bad(lambda:valid_plan(mutated(p,lambda x:x.update(mode='REAL_PILOT')),P)))
    def exact():
        _,rows,_=collect(P,p,'calibration',a,ar,root/'cal'); _,o=rows[0]; c=copy.deepcopy(p['candidates'][0]); v=predict(P,o,c); c['threshold']=v['bounds'][1]; t=predict(P,o,c); eq(t['I']!=0,True); c['threshold']=str(Q(v['bounds'][1])+Q(1,1000000));
        if Q(c['threshold'])<=100: eq(predict(P,o,c)['I'],0)
    check('J12 exact threshold and U upper bound',exact)
    def gates():
        q=mutated(p,lambda x:x['validation_criteria'].update(min_resolved_coverage='1')); h=canonical_hash(q); y=run_calibration(P,q,h,a,ar,root/'cal'); yh=canonical_hash(y); lk={**lock,'plan_sha256':h,'calibration_sha256':yh,'selected':y['selected']}; v=run_validation(P,q,h,y,yh,lk,canonical_hash(lk),b,br,root/'val'); eq(v['numeric_criteria_met'],False);eq(v['preregistered_checks']['resolved_coverage'],False);eq(v['release_status'],'NOT_AUTHORIZED')
    check('J13 failed preregistered coverage cannot authorize release',gates)
    print(f'{n}/{n} constructed groups PASS; real cases 0; human reviewers 0')

def fixture_batch(root, prefix, *, actual_orders=None):
    # Optional constructed dual-submission chronology independent of assignment.
    actual_orders=actual_orders or {}
    early="2026-01-01T00:10:00Z"; late="2026-01-01T00:20:00Z"
    root.mkdir(parents=True,exist_ok=True); cs=[f'{prefix}-{i:02}' for i in range(10)]; plan=assignments(cs,MODEL,731); registry={}; entries=[]
    for j,cid in enumerate(cs):
        e,c=make(profile=j%5 if j!=5 else None,new=config('new',pending=j==6,threshold_star='70'),k_unknown=j%2==0,scope=j!=7,freq=j!=8); e.registry._roles['r3']=['reviewer']; c['id']=cid
        # Model reviewer records may differ. Synthetic fact rows share a frozen evidence universe.
        if j==0:
            c['facts']['p-B']['value']=0
        first=c['reviewers'][0]; c['reviewers']=[copy.deepcopy(first) for _ in MODEL]
        for i,(rid,r) in enumerate(zip(MODEL,c['reviewers'])):
            r['id']=rid; r['order']=plan[cid][rid]; r['times']=[early,late] if (cid,rid) in actual_orders else [T0,T0]
            if j==6:r['new']=None
            if i==2 and j==4:
                c['facts']['r3-grade']=dict(status='KNOWN',value=2,reviewer='r3',statement='synthetic alternate C02 grade',at=T0,evidence=['EV-r3'],reason=None,supplement=None); r['new']['C02']={'fact':'r3-grade'}
        freeze(e,c); e.lock(c,'locker',T1); rid,o=e.evaluate(cid,'r1',T1); arc,pin=export_archive(e); fn=cid+'.json'; write(root/fn,arc)
        roles={**ROLES,'r3':['reviewer']}; manifest=e._plans[cid]['plan']['evidence_manifest']; evid=sorted(manifest)[0]; registry[cid]={'archive_sha256':pin,'run_hash':rid,'plan_hash':c['plan_hash'],'evidence_manifest_hash':digest(manifest),'trust':{'roles':roles,'authorities':AUTH}}
        ref=[{'id':r,'G1':('A','C','E')[i] if j==0 else 'E' if j%2 else 'A','reason':'constructed reference only','blind':True,'cutoff':T0,'evidence_ids':[evid],'signed_at':T1,'no_later_outcomes':True} for i,r in enumerate(REF)]
        pc=[{'id':r,'verdict':'BINARY_ONLY' if j==6 else 'DISTINGUISHABLE','reason':'constructed content opinion only','blind':True,'signed_at':T1} for r in REF]
        entries.append(dict(case_id=cid,kind='CONSTRUCTED',stratum='binary' if j==6 else 'nested',cluster_id='cluster-'+cid,source_basis='synthetic, not an observed case',archive=fn,archive_sha256=pin,run_hash=rid,threshold_star_status='UNCALIBRATED',minutes_shared={'collect':10,'form':3,'verify':5,'reconcile':2,'approval':None},sessions={r['id']:{'archive_order':r['order'],'archive_times':r['times'],'submissions':{d:None if d=='new' and j==6 else {'at':T0,'seq':1 if j==6 else r['order'].index(letter)+1} for d,letter in [('old','A'),('new','B')]},'independent':True,'prior_hidden':True,'iri_hidden':True,'minutes':{'config_screen':1,'old_score':4+i,'new_score':None if j==6 else 6+i},'gate_pre':o['gates'],'gate_reason':'synthetic opinion'} for i,r in enumerate(c['reviewers'])},reference=ref,p01_content=pc))
        for rid,session in entries[-1]['sessions'].items():
            actual=actual_orders.get((cid,rid))
            if actual is not None:
                assert j!=6 and actual in ('AB','BA')
                session['submissions']={d:{'at':[early,late][actual.index(letter)],'seq':actual.index(letter)+1} for d,letter in [('old','A'),('new','B')]}
        registry[cid].update(seals=seal(entries[-1]),individual_seals=individual_seal(entries[-1]),reconcile_started_at=RECONCILE,unblind_at=UNBLIND,submission_log=submission_seal(entries[-1])); pin_cost(entries[-1],registry[cid])
    flow={cid:{'status':'COMPLIANT','reason':'constructed complete record','at':UNBLIND,'missing_reviewers':[]} for cid in cs}
    m={'schema':'RP005-pilot-3','mode':'SYNTHETIC_TOOL_TEST','model_reviewers':MODEL,'reference_reviewers':REF,'seed':731,'enrolled':[{k:e[k] for k in ('case_id','kind','stratum','cluster_id')} for e in entries],'assignments':plan,'flow':flow,'cases':entries}
    registry={'allocation_hash':E.digest(allocation_payload(m)),'allocation_frozen_at':T0,'flow_hash':E.digest(flow),'cases':registry}; write(root/'manifest.json',m); write(root/'registry.json',registry); return m,registry

if __name__=="__main__": run()
