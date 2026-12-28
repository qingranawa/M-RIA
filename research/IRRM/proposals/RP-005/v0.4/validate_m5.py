"""Constructed fixtures and deterministic verification; no independent human data."""
from pilot import *
import tempfile, copy, subprocess
from portable_regression import run_frozen, lf
from validate import make, config, freeze, ROLES, AUTH, T0, T1
from irrm_engine import Engine, export_archive, digest
ROOT=Path(__file__).resolve().parent
MODEL=['r1','r2','r3']; REF=['b1','b2','b3']
GATE_SEAL='2026-01-01T01:00:00Z'; RECONCILE='2026-01-01T02:00:00Z'; REF_SEAL='2026-01-02T01:00:00Z'; UNBLIND='2026-01-03T00:00:00Z'

def seal(entry):
    return {k:{'sha256':E.digest(v),'at':GATE_SEAL if k=='gate_pre' else REF_SEAL,'custodian':'synthetic-custodian'} for k,v in sealed_parts(entry).items()}


def individual_seal(entry):
    return {k:{i:{'sha256':E.digest(v),'at':GATE_SEAL if k=='gate_pre' else REF_SEAL,'custodian':'synthetic-custodian'} for i,v in people.items()} for k,people in individual_parts(entry).items()}

def submission_seal(entry):
    return {'sha256':E.digest(submission_payload(entry)),'at':GATE_SEAL,'custodian':'synthetic-custodian'}

def cost_revision(entry,version=1,previous=None,at=REF_SEAL,reason='constructed initial cost capture'):
    body={'version':version,'previous':previous,'at':at,'custodian':'synthetic-custodian','reason':reason,'payload':copy.deepcopy(cost_payload(entry))}; return {**body,'sha256':E.digest(body)}

def pin_cost(entry,pin):
    rev=cost_revision(entry); pin.update(cost_history=[rev],cost_head=rev['sha256'])

def fixture(root, *, actual_orders=None):
    # Optional constructed dual-submission chronology independent of assignment.
    actual_orders=actual_orders or {}
    early="2026-01-01T00:10:00Z"; late="2026-01-01T00:20:00Z"
    root.mkdir(parents=True,exist_ok=True); cs=[f'syn-{i:02}' for i in range(10)]; plan=assignments(cs,MODEL,731); registry={}; entries=[]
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
        p=ROOT/'baseline'; eq(run_frozen(p/'validate.py'),(p/'M-RIA-RP-004_v0.3_M4_test_results.txt').read_bytes())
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
        check('PIL13 unblinded and order mismatch rejected',lambda:(altered(lambda x:x['cases'][0]['sessions']['r1'].update(prior_hidden=False)),altered(lambda x:x['cases'][0]['sessions']['r1'].update(archive_order='BA' if x['cases'][0]['sessions']['r1']['archive_order']=='AB' else 'AB'))))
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
        def blocked_cost():
            detail=next(x for x in result['case_details'] if x['case_id']=='syn-06'); eq(detail['main_eligible'],{'A':True,'B':False,'C':False,'D':False}); eq(set(detail['order_status'].values()),{'NOT_APPLICABLE'}); eq(s['cost']['new_score']['n'],27); eq(s['cost']['new_score']['not_executed'],3); eq(s['cost']['new_score']['missing'],0); eq(s['cost']['new_score']['sum_known_minutes'],189); eq(s['cost']['config_screen']['sum_known_minutes'],30)
            mm=copy.deepcopy(m); rr=copy.deepcopy(r); ent=mm['cases'][6]; ent['sessions']['r1']['minutes']['new_score']=0; pin_cost(ent,rr['cases']['syn-06']); reject(lambda:analyze(mm,rr,root))
            mm=copy.deepcopy(m); rr=copy.deepcopy(r); ent=mm['cases'][0]; ent['sessions']['r1']['minutes']['new_score']=None; pin_cost(ent,rr['cases']['syn-00']); got=analyze(mm,rr,root)['strata']['CONSTRUCTED']['cost']['new_score']; eq(got['missing'],1); eq(got['not_executed'],3)
            mm=copy.deepcopy(m); rr=copy.deepcopy(r); ent=mm['cases'][6]; ent['sessions']['r1']['submissions']['new']={'at':T0,'seq':2}; rr['cases']['syn-06']['submission_log']=submission_seal(ent); reject(lambda:analyze(mm,rr,root))
            # A-only complete case counts actual work only; nonexistent score is not missing.
            mm=copy.deepcopy(m); rr=copy.deepcopy(r); ent=mm['cases'][6]; ent['minutes_shared']['approval']=0; pin_cost(ent,rr['cases']['syn-06']); got=analyze(mm,rr,root)['strata']['CONSTRUCTED']['cost']['total_person_minutes_complete_cases']; eq(got['complete_n'],1); eq(got['median'],'38')
        check('PIL20 A-only execution, screen time, missing vs not executed',blocked_cost)
        def orders():
            eq(sum(v['paired_n'] for v in s['order_descriptive'].values()),27); eq(s['order_status_counts'],{'CONFIRMED':27,'NOT_APPLICABLE':3})
            mm=copy.deepcopy(m); rr=copy.deepcopy(r); ent=mm['cases'][0]
            for event in ent['sessions']['r1']['submissions'].values():event['seq']=None
            rr['cases']['syn-00']['submission_log']=submission_seal(ent); st=analyze(mm,rr,root)['strata']['CONSTRUCTED']; eq(st['order_status_counts']['UNCONFIRMED_ORDER'],1); eq(sum(v['paired_n'] for v in st['order_descriptive'].values()),26); eq(st['arms']['A']['eligible_cases'],10); eq(st['paired_transitions']['AB']['paired_n'],9)
            reject(lambda:analyze(mm,r,root)) # external pin not changed
            ent['sessions']['r1']['submissions']['old']['seq']=2 if ent['sessions']['r1']['archive_order']=='AB' else 1; ent['sessions']['r1']['submissions']['new']['seq']=3-ent['sessions']['r1']['submissions']['old']['seq']; rr['cases']['syn-00']['submission_log']=submission_seal(ent); st=analyze(mm,rr,root)['strata']['CONSTRUCTED']; eq(st['order_status_counts']['ORDER_DEVIATION'],1)
            eq(order_evidence({'old':{'at':T0,'seq':2},'new':{'at':T1,'seq':1}},'AB'),'CONFLICTING_ORDER_EVIDENCE'); eq(order_evidence({'old':{'at':T0,'seq':None},'new':{'at':T1,'seq':None}},'AB'),'CONFIRMED')
            mm=copy.deepcopy(m); rr=copy.deepcopy(r); ent=mm['cases'][0]; ent['sessions']['r1']['submissions']['old']['at']=T1; rr['cases']['syn-00']['submission_log']=submission_seal(ent); reject(lambda:analyze(mm,rr,root))
        check('PIL21 independently pinned actual submission order; ties and deviation excluded',orders)
        def registration():
            for key in ('stratum','cluster_id'):
                mm=copy.deepcopy(m); mm['cases'][0][key]='changed'; reject(lambda:analyze(mm,r,root)); mm['enrolled'][0][key]='changed'; reject(lambda:analyze(mm,r,root))
            mm=copy.deepcopy(m); mm['cases'][0]['minutes_shared']['collect']+=100; reject(lambda:analyze(mm,r,root))
            mm=copy.deepcopy(m); rr=copy.deepcopy(r); ent=mm['cases'][0]; pin=rr['cases']['syn-00']; ent['sessions']['r1']['minutes']['new_score']+=100; reject(lambda:analyze(mm,rr,root)); rev=cost_revision(ent,2,pin['cost_head'],UNBLIND,'constructed documented correction'); pin['cost_history'].append(rev); pin['cost_head']=rev['sha256']; got=analyze(mm,rr,root); eq(got['strata']['CONSTRUCTED']['cost']['new_score']['sum_known_minutes'],289); eq(got['case_details'][0]['cost_head']['version'],2); assert got['registry_sha256']!=result['registry_sha256']; assert got['manifest_sha256']!=result['manifest_sha256']
            bad=copy.deepcopy(rr); bad['cases']['syn-00']['cost_history'][0]['payload']['shared']['collect']+=1; reject(lambda:analyze(mm,bad,root))
            bad=copy.deepcopy(rr); bad['cases']['syn-00']['cost_history'].pop(0); reject(lambda:analyze(mm,bad,root))
            bad=copy.deepcopy(rr); bad['cases']['syn-00']['cost_head']='0'*64; reject(lambda:analyze(mm,bad,root))
        check('PIL22 frozen strata and clusters; registered cost versions and tamper rejection',registration)
        def portable():
            eq(lf(b'a\r\nb\r\n'),b'a\nb\n'); eq(lf(b'a\rb'),b'a\rb'); eq(lf(b'a\n'),b'a\n'); eq(lf('text'),'text')
            # CRLF simulation at the exact byte boundary used by nested frozen validators.
            for p in (ROOT/'baseline').rglob('*test_results.txt'):
                raw=p.read_bytes(); eq(lf(raw.replace(b'\n',b'\r\n')),raw); assert b'\r' not in raw
            eq(run_frozen(ROOT/'baseline'/'validate.py',simulate_crlf=True),(ROOT/'baseline'/'M-RIA-RP-004_v0.3_M4_test_results.txt').read_bytes())
        check('PIL23 platform newline adapter and complete frozen regression',portable)
        def distinct_timestamp_deviation():
            # Generate through the frozen M4 engine, not by editing an evaluation.
            # AB allocated / BA executed and the symmetric BA allocated / AB executed.
            for rid,assigned,actual in [('r1','AB','BA'),('r2','BA','AB')]:
                with tempfile.TemporaryDirectory() as dd:
                    rrroot=Path(dd); mm,rr=fixture(rrroot,actual_orders={('syn-00',rid):actual})
                    ent=mm['cases'][0]; session=ent['sessions'][rid]; pin=rr['cases']['syn-00']; ev=session['submissions']
                    eq(mm['assignments']['syn-00'][rid],assigned); eq(session['archive_order'],assigned)
                    eq(sorted(v['at'] for v in ev.values()),session['archive_times']); assert ev['old']['at']!=ev['new']['at']
                    eq('AB' if E.utc(ev['old']['at'])<E.utc(ev['new']['at']) else 'BA',actual)
                    got=analyze(mm,rr,rrroot); st=got['strata']['CONSTRUCTED']; detail=got['case_details'][0]
                    eq(detail['order_status'][rid],'ORDER_DEVIATION'); eq(st['order_status_counts'],{'CONFIRMED':26,'ORDER_DEVIATION':1,'NOT_APPLICABLE':3}); eq(st['order_exclusion_counts']['ORDER_DEVIATION'],1)
                    eq(st['order_descriptive'][assigned]['paired_n'],s['order_descriptive'][assigned]['paired_n']-1)
                    other='BA' if assigned=='AB' else 'AB'; eq(st['order_descriptive'][other],s['order_descriptive'][other])
                    eq(got['original_assignments'],m['assignments']); eq(got['enrolled_count'],10); eq(got['case_count'],10)
                    eq(st['arms'],s['arms']); eq(st['paired_transitions'],s['paired_transitions']); eq(detail['main_eligible'],dict.fromkeys('ABCD',True)); eq(st['cost'],s['cost'])
                    eq(detail['joint'],result['case_details'][0]['joint']); eq(detail['individual'],result['case_details'][0]['individual'])
                    # Times alone suffice when sequence evidence is absent.
                    for v in ev.values(): v['seq']=None
                    pin['submission_log']=submission_seal(ent); eq(analyze(mm,rr,rrroot)['case_details'][0]['order_status'][rid],'ORDER_DEVIATION')
                    # A contradictory sequence is a deviation from evidence, not a reason to drop the case.
                    ev['old']['seq']=1 if actual=='BA' else 2; ev['new']['seq']=3-ev['old']['seq']
                    pin['submission_log']=submission_seal(ent); conflict=analyze(mm,rr,rrroot); eq(conflict['case_details'][0]['order_status'][rid],'CONFLICTING_ORDER_EVIDENCE'); eq(conflict['strata']['CONSTRUCTED']['paired_transitions'],s['paired_transitions'])
                    # Reject independently re-pinned but mismatching in-window timestamps,
                    # including repeated timestamps that would pass a mere membership check.
                    for wrong in ['2026-01-01T00:15:00Z',ev['new']['at']]:
                        bad=copy.deepcopy(mm); br=copy.deepcopy(rr); be=bad['cases'][0]; be['sessions'][rid]['submissions']['old']['at']=wrong; br['cases']['syn-00']['submission_log']=submission_seal(be); reject(lambda:analyze(bad,br,rrroot))
                    # A changed log without a new external pin is rejected.
                    bad=copy.deepcopy(mm); bad['cases'][0]['sessions'][rid]['submissions']['old']['seq']=None; reject(lambda:analyze(bad,rr,rrroot))
            # Distinct timestamp compliant sequence remains eligible.
            with tempfile.TemporaryDirectory() as dd:
                rrroot=Path(dd); mm,rr=fixture(rrroot,actual_orders={('syn-00','r1'):'AB'}); got=analyze(mm,rr,rrroot); eq(got['case_details'][0]['order_status']['r1'],'CONFIRMED'); eq(got['strata']['CONSTRUCTED']['order_descriptive'],s['order_descriptive'])
        check('PIL24 distinct timestamps: honest AB/BA reversal, stable primary pairs, mismatch rejection',distinct_timestamp_deviation)
    print(f'TOTAL {count}/{count} groups PASS; constructed verification only; real cases=0, human reviewers=0.')
if __name__=='__main__':main()
