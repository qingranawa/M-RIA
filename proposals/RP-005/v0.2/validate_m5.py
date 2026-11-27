"""Constructed fixtures and deterministic verification; no independent human data."""
from pilot import *
import tempfile, copy, subprocess
from validate import make, config, freeze, ROLES, AUTH, T0, T1
from irrm_engine import Engine, export_archive, digest
ROOT=Path(__file__).resolve().parent
MODEL=['r1','r2','r3']; REF=['b1','b2','b3']
GATE_SEAL='2026-01-01T01:00:00Z'; RECONCILE='2026-01-01T02:00:00Z'; REF_SEAL='2026-01-02T01:00:00Z'; UNBLIND='2026-01-03T00:00:00Z'

def seal(entry):
    return {k:{'sha256':E.digest(v),'at':GATE_SEAL if k=='gate_pre' else REF_SEAL,'custodian':'synthetic-custodian'} for k,v in sealed_parts(entry).items()}


def individual_seal(entry):
    return {k:{i:{'sha256':E.digest(v),'at':GATE_SEAL if k=='gate_pre' else REF_SEAL,'custodian':'synthetic-custodian'} for i,v in people.items()} for k,people in individual_parts(entry).items()}

def fixture(root):
    root.mkdir(parents=True,exist_ok=True); cs=[f'syn-{i:02}' for i in range(10)]; plan=assignments(cs,MODEL,731); registry={}; entries=[]
    for j,cid in enumerate(cs):
        e,c=make(profile=j%5 if j!=5 else None,new=config('new',pending=j==6,threshold_star='70'),k_unknown=j%2==0,scope=j!=7,freq=j!=8); e.registry._roles['r3']=['reviewer']; c['id']=cid
        # Model reviewer records may differ. Synthetic fact rows share a frozen evidence universe.
        if j==0:
            c['facts']['p-B']['value']=0
        first=c['reviewers'][0]; c['reviewers']=[copy.deepcopy(first) for _ in MODEL]
        for i,(rid,r) in enumerate(zip(MODEL,c['reviewers'])):
            r['id']=rid; r['order']=plan[cid][rid]; r['times']=[T0,T0]
            if j==6:r['new']=None
            if i==2 and j==4:
                c['facts']['r3-grade']=dict(status='KNOWN',value=2,reviewer='r3',statement='synthetic alternate C02 grade',at=T0,evidence=['EV-r3'],reason=None,supplement=None); r['new']['C02']={'fact':'r3-grade'}
        freeze(e,c); e.lock(c,'locker',T1); rid,o=e.evaluate(cid,'r1',T1); arc,pin=export_archive(e); fn=cid+'.json'; write(root/fn,arc)
        roles={**ROLES,'r3':['reviewer']}; manifest=e._plans[cid]['plan']['evidence_manifest']; evid=sorted(manifest)[0]; registry[cid]={'archive_sha256':pin,'run_hash':rid,'plan_hash':c['plan_hash'],'evidence_manifest_hash':digest(manifest),'trust':{'roles':roles,'authorities':AUTH}}
        ref=[{'id':r,'G1':('A','C','E')[i] if j==0 else 'E' if j%2 else 'A','reason':'constructed reference only','blind':True,'cutoff':T0,'evidence_ids':[evid],'signed_at':T1,'no_later_outcomes':True} for i,r in enumerate(REF)]
        pc=[{'id':r,'verdict':'BINARY_ONLY' if j==6 else 'DISTINGUISHABLE','reason':'constructed content opinion only','blind':True,'signed_at':T1} for r in REF]
        entries.append(dict(case_id=cid,kind='CONSTRUCTED',stratum='binary' if j==6 else 'nested',source_basis='synthetic, not an observed case',archive=fn,archive_sha256=pin,run_hash=rid,threshold_star_status='UNCALIBRATED',minutes_shared={'collect':10,'form':3,'verify':5,'reconcile':2,'approval':None},sessions={r['id']:{'actual_order':r['order'],'times':r['times'],'independent':True,'prior_hidden':True,'iri_hidden':True,'minutes':{'old_score':4+i,'new_score':6+i},'gate_pre':o['gates'],'gate_reason':'synthetic opinion'} for i,r in enumerate(c['reviewers'])},reference=ref,p01_content=pc))
        registry[cid].update(seals=seal(entries[-1]),individual_seals=individual_seal(entries[-1]),reconcile_started_at=RECONCILE,unblind_at=UNBLIND)
    flow={cid:{'status':'COMPLIANT','reason':'constructed complete record','at':UNBLIND,'missing_reviewers':[]} for cid in cs}
    m={'schema':'RP005-pilot-2','mode':'SYNTHETIC_TOOL_TEST','model_reviewers':MODEL,'reference_reviewers':REF,'seed':731,'enrolled':[{'case_id':cid,'kind':'CONSTRUCTED'} for cid in cs],'assignments':plan,'flow':flow,'cases':entries}
    registry={'allocation_hash':E.digest(allocation_payload(m)),'allocation_frozen_at':T0,'flow_hash':E.digest(flow),'cases':registry}; write(root/'manifest.json',m); write(root/'registry.json',registry); return m,registry

def reject(f):
    try:f()
    except (ValueError,KeyError,TypeError):return
    raise AssertionError('invalid input accepted')
def eq(a,b):assert a==b,(a,b)

def main():
    count=0
    def check(name,f):
        nonlocal count
        f(); count+=1; print(name+': PASS')
    def baseline():
        p=ROOT/'baseline'; eq(subprocess.check_output([sys.executable,'validate.py'],cwd=p),(p/'M-RIA-RP-004_v0.3_M4_test_results.txt').read_bytes())
    check('PIL01 frozen M4 regression including M1-M3',baseline)
    with tempfile.TemporaryDirectory() as d:
        root=Path(d); m,r=fixture(root); result=analyze(m,r,root); s=result['strata']['CONSTRUCTED']
        check('PIL02 ten synthetic archives replay, four-arm coverage and blocked denominator',lambda:(eq(result['case_count'],10),eq(s['arms']['A']['eligible_cases'],10),eq(s['arms']['B']['eligible_cases'],9),eq(s['paired_transitions']['AB']['paired_n'],9)))
        check('PIL03 counterbalanced assignment',lambda: (eq(Counter(x for row in m['assignments'].values() for x in row.values()),{'AB':15,'BA':15}),eq(assignments(list(reversed(list(m['assignments']))),list(reversed(MODEL)),731),m['assignments'])))
        check('PIL04 missing grade separate from zero',lambda:(eq(pair_stats([[0,None,0]],ordinal=True)['known_pairs'],1),eq(pair_stats([[0,None,0]],ordinal=True)['one_U'],2),eq(numeric_stats([[0,None,4]])['U_rate'],Q(1,3))))
        check('PIL05 exact and degenerate kappa',lambda:(eq(pair_stats([[0,0],[4,4]],ordinal=True)['quadratic_weighted_pair_kappa'],1),eq(pair_stats([[2,2]],ordinal=True)['quadratic_weighted_pair_kappa'],None),eq(pair_stats([[0,4]],ordinal=True)['quadratic_weighted_pair_kappa'],-1)))
        check('PIL06 nonconsensus reference not forced',lambda:(eq(result['case_details'][0]['reference_consensus'],None),eq(ref_consensus([{'G1':'A'},{'G1':'A'},{'G1':'B'}]),'A')))
        check('PIL07 pending distinct from rejection and authorization difference',lambda:(eq(compare('D','E'),'uncertainty_or_investigation_difference'),eq(compare('B','A'),'startup_authorization_difference'),eq(compare('A','E'),'discordant_approval')))
        check('PIL08 P01 content return and ordinal raw-grade distribution',lambda:(eq(s['P01']['return_M2_flags'][0]['case'],'syn-06'),eq(sum(s['P01']['grade_distribution'].values()),27),eq(s['P01']['grade_distribution']['U'],3),eq(s['P01']['grade_distribution']['0'],3)))
        check('PIL09 individual arm results use frozen M1',lambda: [eq(v['G1'],M1.decide(o['H'],o['K'],v['I'],o['FS'],v['V'])) for ent in m['cases'] for o in [E.restore_archive(read(root/ent['archive']),ent['archive_sha256'],r['cases'][ent['case_id']]['trust']['roles'],AUTH).replay(ent['run_hash'])] for a,people in next(x for x in result['case_details'] if x['case_id']==ent['case_id'])['individual'].items() for v in people.values() if v is not None])
        def altered(change):
            mm=copy.deepcopy(m); change(mm); reject(lambda:analyze(mm,r,root))
        check('PIL10 overlapping panels rejected',lambda:altered(lambda x:x.update(reference_reviewers=MODEL)))
        check('PIL11 real/synthetic mixing rejected',lambda:altered(lambda x:x.update(mode='REAL_PILOT')))
        check('PIL12 archive pin substitution rejected',lambda:altered(lambda x:x['cases'][0].update(archive_sha256='0'*64)))
        check('PIL13 unblinded and order mismatch rejected',lambda:(altered(lambda x:x['cases'][0]['sessions']['r1'].update(prior_hidden=False)),altered(lambda x:x['cases'][0]['sessions']['r1'].update(actual_order='BA' if x['cases'][0]['sessions']['r1']['actual_order']=='AB' else 'AB'))))
        check('PIL14 reference hindsight and out-of-pack evidence rejected',lambda:(altered(lambda x:x['cases'][0]['reference'][0].update(no_later_outcomes=False)),altered(lambda x:x['cases'][0]['reference'][0].update(evidence_ids=['outside']))))
        check('PIL15 time missing stays missing, D not calibrated',lambda:(eq(s['cost']['approval']['missing'],10),eq(s['cost']['approval']['median_minutes'],None),eq(result['D_status'],'UNCALIBRATED_SENSITIVITY_ONLY')))
        check('PIL16 report determinism',lambda:eq(result,analyze(m,r,root)))
        def withdrawal():
            mm=copy.deepcopy(m); rr=copy.deepcopy(r); cid='syn-02'; mm['cases']=[x for x in mm['cases'] if x['case_id']!=cid]; del rr['cases'][cid]
            mm['flow'][cid]={'status':'WITHDRAWN','reason':'constructed withdrawal','at':UNBLIND,'missing_reviewers':['r2']}; rr['flow_hash']=E.digest(mm['flow'])
            got=analyze(mm,rr,root); st=got['strata']['CONSTRUCTED']; eq(got['enrolled_count'],10); eq(got['case_count'],9); eq(got['original_assignments'],m['assignments']); eq(got['enrollment_flow'][cid]['missing_reviewers'],['r2']); eq(st['arms']['A']['eligible_cases'],9); eq(st['arms']['A']['enrolled_denominator'],10); eq(st['paired_transitions']['AB']['paired_n'],8); eq(st['paired_transitions']['AB']['unavailable'],2)
            bad=copy.deepcopy(mm); del bad['flow'][cid]; reject(lambda:analyze(bad,rr,root))
            bad=copy.deepcopy(mm); bad['enrolled']=[x for x in bad['enrolled'] if x['case_id']!=cid]; bad['assignments']=assignments([x['case_id'] for x in bad['enrolled']],MODEL,731); reject(lambda:analyze(bad,rr,root))
            # Entire cohort may be withdrawn without inventing data or shrinking enrollment denominator.
            empty=copy.deepcopy(mm); er=copy.deepcopy(rr); empty['cases']=[]; er['cases']={}; empty['flow']={c:{'status':'INCOMPLETE','reason':'constructed reviewer dropout','at':UNBLIND,'missing_reviewers':['r2']} for c in m['assignments']}; er['flow_hash']=E.digest(empty['flow']); got=analyze(empty,er,root); eq(got['case_count'],0); eq(got['strata']['CONSTRUCTED']['arms']['A']['enrolled_denominator'],10); eq(got['strata']['CONSTRUCTED']['paired_transitions']['AB']['unavailable'],10)
        check('PIL17 original allocation retained, withdrawals and missing reviewers accounted',withdrawal)
        def seal_checks():
            for k,change in [('reference',lambda x:x['reference'][0].update(reason='altered')),('p01_content',lambda x:x['p01_content'][0].update(verdict='BINARY_ONLY')),('gate_pre',lambda x:x['sessions']['r1']['gate_pre']['H'].__setitem__(0,0))]:
                mm=copy.deepcopy(m); change(mm['cases'][0]); reject(lambda:analyze(mm,r,root))
                rr=copy.deepcopy(r); rr['cases']['syn-00']['seals'][k]['at']=UNBLIND; reject(lambda:analyze(m,rr,root))
                rr=copy.deepcopy(r); del rr['cases']['syn-00']['seals'][k]; reject(lambda:analyze(m,rr,root))
            rr=copy.deepcopy(r); rr['cases']['syn-00']['seals']['gate_pre']['at']=RECONCILE; reject(lambda:analyze(m,rr,root))
            rr=copy.deepcopy(r); del rr['cases']['syn-00']['individual_seals']['reference']['b1']; reject(lambda:analyze(m,rr,root))
            mm=copy.deepcopy(m); rr=copy.deepcopy(r); mm['cases'][0]['reference'][0]['reason']='altered'; rr['cases']['syn-00']['seals']=seal(mm['cases'][0]); reject(lambda:analyze(mm,rr,root))
            rr=copy.deepcopy(r); rr['cases']['syn-00']['unblind_at']=T1; reject(lambda:analyze(m,rr,root))
        check('PIL18 independent seals, late seals and altered records rejected',seal_checks)
        def returned():
            mm=copy.deepcopy(m); rr=copy.deepcopy(r); ent=mm['cases'][4]; cid=ent['case_id'];
            for v in ent['p01_content'][:2]:v['verdict']='BINARY_ONLY'
            rr['cases'][cid]['seals']=seal(ent); rr['cases'][cid]['individual_seals']=individual_seal(ent); got=analyze(mm,rr,root); st=got['strata']['CONSTRUCTED']; detail=next(x for x in got['case_details'] if x['case_id']==cid)
            eq(detail['main_eligible'],{'A':True,'B':False,'C':False,'D':False}); eq(detail['joint']['B']['status'],'VALID'); eq(detail['new_directory_disposition'],'DIAGNOSTIC_ONLY_RETURN_M2'); eq(st['arms']['A']['eligible_cases'],10)
            for a in 'BCD':eq(st['arms'][a]['eligible_cases'],8); eq(st['arms'][a]['return_M2_excluded_cases'],1); eq(st['arms'][a]['blocked_cases'],1)
            for a in ('AB','BC','CD'):eq(st['paired_transitions'][a]['paired_n'],8)
            eq(st['measurements']['new']['P01']['observations'],24); eq(sum(st['P01']['grade_distribution'].values()),24); eq(sum(v['paired_n'] for v in st['order_descriptive'].values()),24)
        check('PIL19 late P01 return excludes BCD from primary analysis but preserves diagnostic records',returned)
    print(f'TOTAL {count}/{count} groups PASS; constructed verification only; real cases=0, human reviewers=0.')
if __name__=='__main__':main()
