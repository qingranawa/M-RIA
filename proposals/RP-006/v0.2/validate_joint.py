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
    p={'schema':'JOINT-M5-M6-2','mode':'SYNTHETIC_TOOL_TEST','study_id':'TEST','approval_id':'constructed','custodian':'independent-synthetic','scope_reason':'constructed comparability only','frozen_at':'2025-12-31T00:00:00Z','organization_id':'org-A','cohorts':{'calibration':a['enrolled'],'validation':b['enrolled']},'minimum':{k:{'resolved':3,'clusters':3,'approve_reference':1,'reject_reference':1} for k in ('calibration','validation')},'validation_criteria':{'max_mean_loss':4,'max_relative_approval_rate':1,'max_relative_rejection_rate':1,'min_resolved_coverage':'0.5','max_pending_on_approve_rate':'0.9','max_pending_on_reject_rate':'0.9'},'allowed_new_config_hashes':[c['config_hashes']['new']],'loss':{'exact':0,'discordant_approval':4,'discordant_rejection':4,'uncertainty_or_investigation_difference':1,'startup_authorization_difference':1},'candidates':[{'id':'default-five','formula':'IRI5','weights':{'P':25,'S':15,'N':20,'C':10,'R':10},'threshold':70},{'id':'test-five','formula':'IRI5','weights':{'P':20,'S':20,'N':20,'C':10,'R':10},'threshold':65},{'id':'default-seven','formula':'IRI7','weights':{'P':25,'S':15,'N':20,'C':10,'R':10,'E':15,'F':5},'threshold':70}]}
    def calibrate(P,p,h,m,r,root,version=1,completed='2026-01-03T01:00:00Z'):
        return run_calibration(P,p,h,m,r,root,version,completed)
    ph=canonical_hash(p); cal=calibrate(P,p,ph,a,ar,root/'cal'); ch=canonical_hash(cal); lock={'plan_sha256':ph,'calibration_sha256':ch,'selected':cal['selected'],'custodian':p['custodian'],'approval_id':'constructed-lock','m5_review_id':'constructed-review-only','m5_review':{'id':'constructed-review-only','report_version':1,'calibration_sha256':ch,'reviewed_at':'2026-01-03T02:00:00Z','reviewer':'synthetic-approver'},'validation_access_confirmed':True,'locked_at':'2026-01-04T00:00:00Z'}; lh=canonical_hash(lock)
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
    check('J01 calibration actual frozen archives, baseline equality',lambda:(eq(cal['coverage']['resolved'],8),eq(cal['excluded']['config_blocked'],1),eq(cal['excluded']['return_M2_excluded'],0),eq(cal['excluded']['reference_unresolved'],1),eq(cal['candidate_results'][0]['metrics'],cal['baseline_C'])))
    check('J02 complete independent validation with locked candidate',lambda:(eq(run_validation(P,p,ph,cal,ch,lock,lh,b,br,root/'val')['coverage']['resolved'],8),eq(run_validation(P,p,ph,cal,ch,lock,lh,b,br,root/'val')['release_status'],'NOT_AUTHORIZED')))
    check('J03 cluster overlap rejected',lambda:bad(lambda:valid_plan(mutated(p,lambda x:x['cohorts']['validation'][0].update(cluster_id=a['enrolled'][0]['cluster_id'])),P)))
    check('J04 case ID overlap rejected',lambda:bad(lambda:valid_plan(mutated(p,lambda x:x['cohorts']['validation'][0].update(case_id=a['enrolled'][0]['case_id'])),P)))
    check('J05 wrong cohort rejected',lambda:bad(lambda:run_validation(P,p,ph,cal,ch,lock,lh,a,ar,root/'cal')))
    check('J06 early unblind rejected',lambda:bad(lambda:run_validation(P,p,ph,cal,ch,lock,lh,b,mutated(br,lambda x:next(iter(x['cases'].values())).update(unblind_at='2026-01-03T00:00:00Z')),root/'val')))
    check('J07 plan, selection and calibration tampering rejected',lambda:(bad(lambda:calibrate(P,p,'0'*64,a,ar,root/'cal')),bad(lambda:run_validation(P,p,ph,cal,'0'*64,lock,lh,b,br,root/'val')),bad(lambda:run_validation(P,p,ph,cal,ch,mutated(lock,lambda x:x.update(approval_id='changed')),lh,b,br,root/'val'))))
    def insuff():
        q=mutated(p,lambda x:x['minimum']['calibration'].update(resolved=10)); z=calibrate(P,q,canonical_hash(q),a,ar,root/'cal'); eq(z['selected'],None);eq(z['minimum_met'],False)
    check('J08 insufficient evidence blocks selection',insuff)
    check('J09 unauthorized measurement scope rejected',lambda:bad(lambda:calibrate(P,(q:=mutated(p,lambda x:x.update(allowed_new_config_hashes=['0'*64]))),canonical_hash(q),a,ar,root/'cal')))
    check('J10 invalid loss and weights rejected',lambda:(bad(lambda:valid_plan(mutated(p,lambda x:x['loss'].update(discordant_approval=0)),P)),bad(lambda:valid_plan(mutated(p,lambda x:x['candidates'][0]['weights'].update(P=-1)),P))))
    check('J11 mode separation',lambda:bad(lambda:valid_plan(mutated(p,lambda x:x.update(mode='REAL_PILOT')),P)))
    def exact():
        _,rows,_=collect(P,p,'calibration',a,ar,root/'cal'); _,o=rows[0]; c=copy.deepcopy(p['candidates'][0]); v=predict(P,o,c); c['threshold']=v['bounds'][1]; t=predict(P,o,c); eq(t['I']!=0,True); c['threshold']=str(Q(v['bounds'][1])+Q(1,1000000));
        if Q(c['threshold'])<=100: eq(predict(P,o,c)['I'],0)
    check('J12 exact threshold and U upper bound',exact)
    def gates():
        q=mutated(p,lambda x:x['validation_criteria'].update(min_resolved_coverage='1')); h=canonical_hash(q); y=calibrate(P,q,h,a,ar,root/'cal'); yh=canonical_hash(y); lk={**lock,'plan_sha256':h,'calibration_sha256':yh,'selected':y['selected'],'m5_review':{**lock['m5_review'],'calibration_sha256':yh}}; v=run_validation(P,q,h,y,yh,lk,canonical_hash(lk),b,br,root/'val'); eq(v['numeric_criteria_met'],False);eq(v['preregistered_checks']['resolved_coverage'],False);eq(v['release_status'],'NOT_AUTHORIZED')
    check('J13 failed preregistered coverage cannot authorize release',gates)
    def pending_gates():
        # Exact review counterexample: 5 A and 5 E references, all C or all D predictions.
        c={**p['validation_criteria'],'max_mean_loss':1,'min_resolved_coverage':1,'max_pending_on_approve_rate':'0.4','max_pending_on_reject_rate':'0.4'}
        cov={'resolved':10,'clusters':10,'approve_reference':5,'reject_reference':5}
        for pred in ('C','D'):
            cases=[{'reference':ref,'prediction':{'G1':pred}} for ref in ['A']*5+['E']*5]
            r,checks=validation_checks(P,{'counts':{'uncertainty_or_investigation_difference':10},'mean_loss':'1','cases':cases},cov,10,c,True)
            eq(r['relative_approval_rate'],0);eq(r['relative_rejection_rate'],0);eq(r['resolved_coverage'],1);eq(checks['mean_loss'],True)
            eq(r['pending_on_approve_rate'],1);eq(r['pending_on_reject_rate'],1);eq(checks['pending_on_approve_rate'],False);eq(checks['pending_on_reject_rate'],False);eq(all(checks.values()),False)
        cases=[{'reference':ref,'prediction':{'G1':pred}} for ref,pred in [('A','C'),('A','D'),('A','A'),('B','B'),('B','B'),('E','D'),('E','C'),('E','E'),('E','E'),('E','E')]]
        r,checks=validation_checks(P,{'counts':{'uncertainty_or_investigation_difference':4,'exact':6},'mean_loss':'2/5','cases':cases},cov,10,c,True)
        eq(r['pending_on_approve_rate'],Q(2,5));eq(r['pending_on_reject_rate'],Q(2,5));eq(all(checks.values()),True)
        r,checks=validation_checks(P,{'counts':{},'mean_loss':'0','cases':[]},{'resolved':0,'approve_reference':0,'reject_reference':0},10,c,False);eq(r['pending_on_approve_rate'],None);eq(checks['pending_on_approve_rate'],False)
        bad(lambda:valid_plan(mutated(p,lambda x:x['validation_criteria'].update(max_pending_on_approve_rate=1)),P))
        bad(lambda:valid_plan(mutated(p,lambda x:x['validation_criteria'].pop('max_pending_on_reject_rate')),P))
        # Real run_validation output must contain exactly the helper's computed checks.
        v=run_validation(P,p,ph,cal,ch,lock,lh,b,br,root/'val'); rr,cc=validation_checks(P,v['selected_metrics'],v['coverage'],v['M5_report']['enrolled_count'],p['validation_criteria'],v['minimum_met']);eq(v['validation_rates'],P.out(rr));eq(v['preregistered_checks'],cc)
    check('J14 all-pending loophole, separate class ceilings, equality and null denominator',pending_gates)
    def chronology():
        # Late correction is valid M5 input but cannot form the report before Jan 6.
        mm=copy.deepcopy(a); rr=copy.deepcopy(ar); ent=mm['cases'][0]; cid=ent['case_id']; ent['sessions']['r1']['minutes']['new_score']+=100
        pinr=rr['cases'][cid]; rev=cost_revision(ent,2,pinr['cost_head'],at='2026-01-06T00:00:00Z',reason='late constructed correction');pinr['cost_history'].append(rev);pinr['cost_head']=rev['sha256']
        bad(lambda:calibrate(P,p,ph,mm,rr,root/'cal'))
        late=calibrate(P,p,ph,mm,rr,root/'cal',2,'2026-01-06T01:00:00Z'); h=canonical_hash(late);eq(late['latest_calibration_cost_registration'],'2026-01-06T00:00:00Z');eq(late['cost_heads'][cid]['version'],2)
        lk={**lock,'calibration_sha256':h,'selected':late['selected'],'m5_review':{**lock['m5_review'],'report_version':2,'calibration_sha256':h}}
        bad(lambda:run_validation(P,p,ph,late,h,lk,canonical_hash(lk),b,br,root/'val'))
        # Exact version and digest must be referenced, review cannot precede report or lock.
        for change in ({'report_version':2},{'calibration_sha256':'0'*64},{'reviewed_at':'2026-01-02T00:00:00Z'},{'reviewed_at':lock['locked_at']}):
            wrong=copy.deepcopy(lock);wrong['m5_review'].update(change);bad(lambda:run_validation(P,p,ph,cal,ch,wrong,canonical_hash(wrong),b,br,root/'val'))
        # Original immutable report remains valid; later report is separately archived, never substitutes.
        eq(run_validation(P,p,ph,cal,ch,lock,lh,b,br,root/'val')['release_status'],'NOT_AUTHORIZED')
    check('J15 late cost correction, exact report version and review-before-lock',chronology)
    def split():
        mm=copy.deepcopy(a);rr=copy.deepcopy(ar);ent=mm['cases'][4]
        for v in ent['p01_content']:v['verdict']='BINARY_ONLY'
        pr=rr['cases'][ent['case_id']];pr.update(seals=seal(ent),individual_seals=individual_seal(ent))
        z=calibrate(P,p,ph,mm,rr,root/'cal');eq(z['excluded']['config_blocked'],1);eq(z['excluded']['return_M2_excluded'],1);eq(z['excluded']['reference_unresolved'],1);eq(z['coverage']['resolved'],7)
        eq(sum(z['excluded'].values())+z['coverage']['resolved'],10)
        arms=z['M5_report']['strata']['CONSTRUCTED']['arms']['C'];eq(z['excluded']['config_blocked'],arms['blocked_cases']);eq(z['excluded']['return_M2_excluded'],arms['return_M2_excluded_cases'])
    check('J16 separate config block and post-score return M2, enrollment partition',split)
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
