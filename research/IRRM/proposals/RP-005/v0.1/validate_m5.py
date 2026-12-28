"""Constructed fixtures and deterministic verification; no independent human data."""
from pilot import *
import tempfile, copy, subprocess
from validate import make, config, freeze, ROLES, AUTH, T0, T1
from irrm_engine import Engine, export_archive, digest
ROOT=Path(__file__).resolve().parent
MODEL=['r1','r2','r3']; REF=['b1','b2','b3']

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
        pc=[{'id':r,'verdict':'BINARY_ONLY' if j==6 else 'DISTINGUISHABLE','reason':'constructed content opinion only','blind':True} for r in REF]
        entries.append(dict(case_id=cid,kind='CONSTRUCTED',stratum='binary' if j==6 else 'nested',source_basis='synthetic, not an observed case',archive=fn,archive_sha256=pin,run_hash=rid,threshold_star_status='UNCALIBRATED',minutes_shared={'collect':10,'form':3,'verify':5,'reconcile':2,'approval':None},sessions={r['id']:{'actual_order':r['order'],'times':r['times'],'independent':True,'prior_hidden':True,'iri_hidden':True,'minutes':{'old_score':4+i,'new_score':6+i},'gate_pre':o['gates'],'gate_reason':'synthetic opinion'} for i,r in enumerate(c['reviewers'])},reference=ref,p01_content=pc))
    m={'schema':'RP005-pilot-1','mode':'SYNTHETIC_TOOL_TEST','model_reviewers':MODEL,'reference_reviewers':REF,'seed':731,'assignments':plan,'cases':entries}; write(root/'manifest.json',m); write(root/'registry.json',registry); return m,registry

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
        check('PIL09 individual arm results use frozen M1',lambda: [eq(v['G1'],M1.decide(o['H'],o['K'],v['I'],o['FS'],v['V'])) for ent in m['cases'] for o in [E.restore_archive(read(root/ent['archive']),ent['archive_sha256'],r[ent['case_id']]['trust']['roles'],AUTH).replay(ent['run_hash'])] for a,people in next(x for x in result['case_details'] if x['case_id']==ent['case_id'])['individual'].items() for v in people.values() if v is not None])
        def altered(change):
            mm=copy.deepcopy(m); change(mm); reject(lambda:analyze(mm,r,root))
        check('PIL10 overlapping panels rejected',lambda:altered(lambda x:x.update(reference_reviewers=MODEL)))
        check('PIL11 real/synthetic mixing rejected',lambda:altered(lambda x:x.update(mode='REAL_PILOT')))
        check('PIL12 archive pin substitution rejected',lambda:altered(lambda x:x['cases'][0].update(archive_sha256='0'*64)))
        check('PIL13 unblinded and order mismatch rejected',lambda:(altered(lambda x:x['cases'][0]['sessions']['r1'].update(prior_hidden=False)),altered(lambda x:x['cases'][0]['sessions']['r1'].update(actual_order='BA' if x['cases'][0]['sessions']['r1']['actual_order']=='AB' else 'AB'))))
        check('PIL14 reference hindsight and out-of-pack evidence rejected',lambda:(altered(lambda x:x['cases'][0]['reference'][0].update(no_later_outcomes=False)),altered(lambda x:x['cases'][0]['reference'][0].update(evidence_ids=['outside']))))
        check('PIL15 time missing stays missing, D not calibrated',lambda:(eq(s['cost']['approval']['missing'],10),eq(s['cost']['approval']['median_minutes'],None),eq(result['D_status'],'UNCALIBRATED_SENSITIVITY_ONLY')))
        check('PIL16 report determinism',lambda:eq(result,analyze(m,r,root)))
    print(f'TOTAL {count}/{count} groups PASS; constructed verification only; real cases=0, human reviewers=0.')
if __name__=='__main__':main()
