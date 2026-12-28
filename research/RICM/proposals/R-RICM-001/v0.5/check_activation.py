"""Candidate structural verifier; no scientific authorization or execution."""
import copy, hashlib, json, re, sys, math
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
import subprocess
import verify_dual_objects as dual
CAPS={'research':1200,'evidence':450,'mathematics':600,'adversarial':450,'final':600,'coordination':300}
FILES=dict(zip('ABCDEF',('constructs.md','recovery-endpoints.md','comparison-keys.md','common-domain.md','mathematics.md','validation-design.md')))
LOCKS=('effective_protocol_commit','historical_disposition_digest','scope_lock_digest','review_qualification_digest','scheduler_stop_proof_digest','factor_proof_digest','input_lock_digest','atomic_ledger_proof_digest','prelaunch_adjudication_digest')
ROOT=Path(__file__).resolve().parent
RES='800ce07326e8bf82bb3ef11357e092719ac17147'
RES_EFFECTIVE_UTC='2026-12-26T10:14:50Z'
PROTOCOL_SHA='311c2d4e5fd9c703a463e84607a1da70498e633bdf4be03e30484ce66f8128ac'
HISTORICAL_MANIFEST_SHA='c0af680565ffbdba06e0ba900d1802ccae0a1f069c0080ed0ac87e152c98a2bd'
MANIFEST_SHA='951a21af31c36f05de9b5f974a97e85aa2b6a001b5b80f49ce2ad5f77f199fa3'
def read_json(raw):
    def unique(pairs):
        out={}
        for k,v in pairs:
            if k in out: raise ValueError('duplicate JSON key:'+k)
            out[k]=v
        return out
    return json.loads(raw,object_pairs_hook=unique,parse_constant=lambda x: (_ for _ in ()).throw(ValueError('nonfinite JSON')))
def sha(raw):return hashlib.sha256(raw).hexdigest()
def manifest():
    raw=(ROOT.parent/'v0.4'/'verified-input-manifest.json').read_bytes()
    if sha(raw)!=HISTORICAL_MANIFEST_SHA:raise ValueError('pinned input manifest changed')
    m=read_json(raw)
    if m['input_count']!=25 or len(m['inputs'])!=25 or len({x['path'] for x in m['inputs']})!=25:raise ValueError('manifest count')
    return m
TOP=set(('batch_id budget_s allow_real_data allow_model_execution allow_ricm2 allow_aggregation_or_thresholds old_pool_balance_s old_human_balance_s prior_closed_batch_transfer_s human_budget_s external_procurement_fen resolution_commit version protocol_sha256 verified_inputs prelaunch roles criteria stage_path unblind final_review').split())
def shape(obj,keys):return type(obj) is dict and set(obj)==set(keys)
def stage_path(x):
    return isinstance(x,str) and re.fullmatch(r'research/RICM/stages/[A-Za-z0-9][A-Za-z0-9._-]*/R-[0-9]{3}\.[0-9]{3}',x) is not None
def digest(x,n=64):return isinstance(x,str) and re.fullmatch('[0-9a-f]{%d}'%n,x) is not None
def utc(x):
    if not isinstance(x,str) or not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ',x):raise ValueError('UTC seconds required')
    return datetime.fromisoformat(x.replace('Z','+00:00'))
def assert_true(ok,msg):
    if not ok:raise ValueError(msg)
def _check_shape(r, observed_utc=None, protocol_effective_receipt=None):
    def req(condition,msg):assert_true(condition,msg)
    try:
        req(shape(r,TOP),'top-level shape')
        req(type(r['verified_inputs']) is list and r['verified_inputs']==manifest()['inputs'],'pinned manifest objects')
        now=datetime.now(timezone.utc) if observed_utc is None else utc(observed_utc)
        req(r['version']=='v0.5' and r['batch_id']=='RICM1-AUTO-20261226-A' and r['budget_s']==3600 and type(r['budget_s']) is int,'scope/budget')
        req(all(r[k] is False for k in ('allow_real_data','allow_model_execution','allow_ricm2','allow_aggregation_or_thresholds')),'scope prohibition')
        req(r['old_pool_balance_s'] is None and r['old_human_balance_s'] is None and type(r['prior_closed_batch_transfer_s']) is int and r['prior_closed_batch_transfer_s']==0,'historical funds')
        req(type(r['human_budget_s']) is int and r['human_budget_s']==0 and type(r['external_procurement_fen']) is int and r['external_procurement_fen']==0,'external budget')
        req(r['resolution_commit']==RES and r['protocol_sha256']==PROTOCOL_SHA and sha((ROOT/'proposal.md').read_bytes())==PROTOCOL_SHA,'source')
        req(shape(r['roles'],CAPS) and shape(r['criteria'],FILES),'roles/criteria')
        req(shape(r['prelaunch'],set(LOCKS)|{'adjudication_utc','effective_protocol_utc','effective_protocol_source_digest'}),'prelaunch shape')
        for k in LOCKS:
            v=r['prelaunch'][k]
            req(v is None or digest(v,40 if k=='effective_protocol_commit' else 64),'prelaunch lock:'+k)
        adjud=r['prelaunch']['adjudication_utc']
        effective=r['prelaunch']['effective_protocol_utc']
        source_digest=r['prelaunch']['effective_protocol_source_digest']
        req(adjud is None or utc(RES_EFFECTIVE_UTC)<=utc(adjud)<=now,'adjudication before governance or in future')
        req(effective is None or utc(RES_EFFECTIVE_UTC)<=utc(effective)<=now,'protocol effective time outside governance')
        req(source_digest is None or digest(source_digest),'protocol effective source digest')
        # A separate actual merge receipt is required. It is supplied from independent
        # governance verification; its contents are structurally checked, not believed as approval.
        source_ready=False
        if protocol_effective_receipt is not None:
            req(type(protocol_effective_receipt) is bytes and source_digest==sha(protocol_effective_receipt),'external protocol receipt mismatch')
            source=read_json(protocol_effective_receipt)
            req(shape(source,{'merge_commit','merged_at','pr_number','source_url','base_ref','protocol_sha256','signature_verified'}),'protocol receipt shape')
            req(type(source['pr_number']) is int and source['pr_number']>0 and source['source_url']=='https://api.github.com/repos/qingranawa/M-RIA/pulls/'+str(source['pr_number']) and source['base_ref']=='main','protocol receipt origin')
            req(source['merge_commit']==r['prelaunch']['effective_protocol_commit'] and digest(source['merge_commit'],40) and source['merged_at']==effective and source['protocol_sha256']==PROTOCOL_SHA and source['signature_verified'] is True,'protocol receipt linkage')
            req(effective is not None and utc(RES_EFFECTIVE_UTC)<=utc(effective)<=now,'protocol merge timing')
            source_ready=True
        if adjud is not None:
            req(effective is not None and source_ready and utc(adjud)>=utc(effective),'adjudication before effective protocol or missing external receipt')
        req(r['prelaunch']['input_lock_digest'] in (None,MANIFEST_SHA),'input lock')
        req(r['stage_path'] is None or stage_path(r['stage_path']),'stage path')
        req(r['prelaunch']['effective_protocol_commit']!=r['resolution_commit'],'self authorization')
        ready=source_ready and all(v is not None for v in r['prelaunch'].values()) and r['stage_path'] is not None
        for k,v in r['criteria'].items():
            req(v is None or (shape(v,{'path','sha256','status'}) and r['stage_path'] is not None and v['path']==r['stage_path']+'/deliverables/'+FILES[k] and digest(v['sha256']) and v['status']=='pre_registered_not_evaluated'),'criterion')
        ready=ready and all(v is not None for v in r['criteria'].values())
        qids=[]
        for k,v in r['roles'].items():
            req(shape(v,{'cap_s','qualification','dispatches'}) and type(v['dispatches']) is list and type(v['cap_s']) is int and v['cap_s']==CAPS[k],'cap')
            q=v['qualification']
            if q is None:ready=False
            else:
                req(shape(q,{'session_id','qualification_digest','access_plan_digest','factor','factor_digest'}) and isinstance(q['session_id'],str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,127}',q['session_id']) and all(digest(q[x]) for x in ('qualification_digest','access_plan_digest','factor_digest')),'qualification')
                req(isinstance(q['factor'],str) and re.fullmatch(r'[1-9]\d*(/[1-9]\d*)?',q['factor']) and Fraction(q['factor'])>0,'factor')
                qids.append(q['session_id'].casefold())
        req(len(qids)==len(set(qids)),'role overlap')
        count=0; seals={}; outstanding=0; latest={}; used=set(); held=0; overdue=[]; committed=0; stop_points=[]; dispatch_records=[]
        for k,v in r['roles'].items():
            charged=0
            for i,d in enumerate(v['dispatches']):
                req(ready,'dispatch before prelaunch')
                req(shape(d,{'start_utc','deadline_utc','reserved_s','dispatch_digest','close','kind'}) and type(d['reserved_s']) is int and d['reserved_s']>0 and digest(d['dispatch_digest']),'dispatch shape')
                req(d['dispatch_digest'] not in used,'receipt replay');used.add(d['dispatch_digest'])
                start,end=utc(d['start_utc']),utc(d['deadline_utc'])
                req(utc(adjud)<=start<=now,'dispatch before adjudication or in future')
                req(0<(end-start).total_seconds()<=d['reserved_s']/Fraction(v['qualification']['factor']),'unsafe deadline')
                req(k not in latest or start>=latest[k],'overlapping role windows')
                req(d['kind']=='initial' if i==0 else d['kind']=='continuation','phase order')
                c=d['close'];count+=1
                dispatch_records.append((k,i,start,end,d['reserved_s'],d['dispatch_digest']))
                req(charged+d['reserved_s']<=CAPS[k],'reservation exceeds cap')
                if c is None:
                    req(i==len(v['dispatches'])-1,'open predecessor');charged+=d['reserved_s'];held+=d['reserved_s'];outstanding+=1;latest[k]=end
                    if now>=end:overdue.append(k);stop_points.append(end)
                else:
                    req(shape(c,{'finish_utc','actual_charge_s','receipt_digest','sealed_output_digest'}) and type(c['actual_charge_s']) is int and 0<=c['actual_charge_s']<=d['reserved_s'] and all(digest(c[x]) for x in ('receipt_digest','sealed_output_digest')),'close shape')
                    req(c['receipt_digest'] not in used,'receipt replay');used.add(c['receipt_digest'])
                    finish=utc(c['finish_utc']);req(start<=finish<=now,'invalid finish UTC')
                    if finish>end:
                        req(i==len(v['dispatches'])-1,'late close cannot release or continue')
                        overdue.append(k);stop_points.append(end);held+=d['reserved_s'];outstanding+=1;charged+=d['reserved_s'];latest[k]=finish;continue
                    req(c['actual_charge_s']==math.ceil(Fraction(int((finish-start).total_seconds()))*Fraction(v['qualification']['factor'])),'unverified charge deduction')
                    charged+=c['actual_charge_s'];committed+=c['actual_charge_s'];latest[k]=finish
                    if i==0:seals[k]=finish
        # Review event time across all lanes rather than iteration order by role.
        # Earlier parallel tasks remain evidence. Any later allocation is rejected,
        # with all original reservations retained pending independent adjudication.
        cutoff=min(stop_points) if stop_points else None
        def fmt(x):return x.isoformat().replace('+00:00','Z')
        blocked=[dict(role=k,index=i,start_utc=fmt(start),reserved_s=e,dispatch_digest=dg)
                 for k,i,start,end,e,dg in dispatch_records if cutoff is not None and start>=cutoff]
        if blocked:
            return dict(status='INVALID',error='dispatch at or after pool stop boundary',
                        pool_stop_utc=fmt(cutoff),blocked_dispatches=blocked,
                        dispatch_count=count,retained_reservation_total_s=sum(x[4] for x in dispatch_records),
                        release_authorized=False,actual_consumption_confirmed_s=None,
                        overdue_roles=overdue,actual_approval_verified=False,started=False,formal_stage_exit=False)
        blind=('research','evidence','mathematics','adversarial','final')
        u=r['unblind']
        if u is not None:
            req(shape(u,{'utc','digest'}) and utc(u['utc'])<=now and digest(u['digest']) and all(k in seals for k in blind) and utc(u['utc'])>=max(seals[k] for k in blind),'premature unblind')
            for k in blind:
                for d in r['roles'][k]['dispatches'][1:]:req(utc(d['start_utc'])>=utc(u['utc']),'continuation before unblind')
        else:req(all(len(r['roles'][k]['dispatches'])<=1 for k in blind),'continuation before unblind')
        final=r['final_review']
        if final is not None:
            req(u is not None and outstanding==0 and set(latest)==set(CAPS) and len(r['roles']['final']['dispatches'])>=2,'review before completion')
            req(shape(final,{'utc','review_digest','dissent_digest','ledger_digest','criteria'}) and utc(final['utc'])<=now and all(digest(final[x]) for x in ('review_digest','dissent_digest','ledger_digest')) and utc(final['utc'])>=max(latest.values()) and shape(final['criteria'],FILES),'review shape')
            req(all(x in ('PASS','FAIL','PENDING_EVIDENCE','NOT_APPLICABLE') for x in final['criteria'].values()),'criterion result')
        return dict(status='PENDING_STOP_EVIDENCE' if overdue else 'STRUCTURE_REVIEW_REQUIRED' if ready else 'PENDING_PRELAUNCH',held_reservation_s=held,structural_charge_s=committed,actual_consumption_confirmed_s=None,release_authorized=False,overdue_roles=overdue,pool_stop_utc=fmt(cutoff) if cutoff is not None else None,dispatch_count=count,unblinded_record_present=u is not None,final_record_present=final is not None,actual_approval_verified=False,started=False,formal_stage_exit=False)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,OSError) as e:return dict(status='INVALID',error=str(e),reservation_release_authorized=False,actual_consumption_confirmed_s=None,actual_approval_verified=False,started=False,formal_stage_exit=False)
def check(r, observed_utc=None, protocol_effective_receipt=None, base=None):
    # New-version entry: actual Git dual-object replay plus unchanged shape rules.
    try:
        assert_true(sha((ROOT/'dual-object-lock.json').read_bytes())==MANIFEST_SHA,'dual lock')
        fixed=dual.verify(ROOT.parents[4] if base is None else base)
        assert_true(fixed['fixed_originals_verified']==25 and not fixed['dispatch_authorized'],'input equivalence')
    except (ValueError,OSError,subprocess.CalledProcessError) as exc:
        return dict(status='INVALID',error=str(exc),dispatch_authorized=False,
                    actual_approval_verified=False,started=False,formal_stage_exit=False)
    result=_check_shape(r,observed_utc,protocol_effective_receipt)
    result['dispatch_authorized']=False
    result['dual_objects']=fixed
    return result

def synthetic_test(r):
    observed='2026-12-31T00:02:30Z'
    receipt=json.dumps(dict(merge_commit='b'*40,merged_at='2026-12-30T23:59:00Z',pr_number=999999,source_url='https://api.github.com/repos/qingranawa/M-RIA/pulls/999999',base_ref='main',protocol_sha256=PROTOCOL_SHA,signature_verified=True),sort_keys=True).encode()
    def test(x):return _check_shape(x,observed,receipt if x['prelaunch']['effective_protocol_source_digest'] is not None else None)
    # Artificial timestamps, receipts and identities only; never persisted to actual records.
    assert_true(test(r)['status']=='PENDING_PRELAUNCH','blank candidate')
    s=copy.deepcopy(r)
    s['prelaunch']={k:'b'*(40 if k=='effective_protocol_commit' else 64) for k in LOCKS}
    s['prelaunch'].update(adjudication_utc='2026-12-30T23:59:59Z',effective_protocol_utc='2026-12-30T23:59:00Z',effective_protocol_source_digest=sha(receipt),input_lock_digest=MANIFEST_SHA)
    s['stage_path']='research/RICM/stages/FIXTURE/R-001.001'
    s['criteria']={k:dict(path=s['stage_path']+'/deliverables/'+v,sha256='c'*64,status='pre_registered_not_evaluated') for k,v in FILES.items()}
    for k,v in s['roles'].items():v['qualification']=dict(session_id='FIXTURE-'+k,qualification_digest='d'*64,access_plan_digest='e'*64,factor='1',factor_digest='f'*64)
    assert_true(test(s)['status']=='STRUCTURE_REVIEW_REQUIRED','prelaunch fixture')
    def d(i,start='2026-12-31T00:00:00Z',end='2026-12-31T00:01:00Z',finish='2026-12-31T00:00:20Z',kind='initial'):
        return dict(start_utc=start,deadline_utc=end,reserved_s=60,dispatch_digest=hashlib.sha256(f'd{i}'.encode()).hexdigest(),kind=kind,close=dict(finish_utc=finish,actual_charge_s=int((utc(finish)-utc(start)).total_seconds()),receipt_digest=hashlib.sha256(f'r{i}'.encode()).hexdigest(),sealed_output_digest='e'*64))
    t=copy.deepcopy(s)
    for i,v in enumerate(t['roles'].values()):v['dispatches']=[d(i)]
    assert_true(test(t)['status']=='STRUCTURE_REVIEW_REQUIRED','dispatch fixture')
    t['unblind']=dict(utc='2026-12-31T00:00:22Z',digest='a'*64)
    t['roles']['final']['dispatches'].append(d(7,'2026-12-31T00:00:23Z','2026-12-31T00:01:23Z','2026-12-31T00:00:40Z','continuation'))
    t['final_review']=dict(utc='2026-12-31T00:00:41Z',review_digest='a'*64,dissent_digest='b'*64,ledger_digest='c'*64,criteria={k:'PASS' for k in FILES})
    assert_true(test(t)['status']=='STRUCTURE_REVIEW_REQUIRED' and not test(t)['formal_stage_exit'],'complete synthetic fixture')
    muts=[lambda x:x['prelaunch'].update(prelaunch_adjudication_digest=None),lambda x:x['roles']['evidence']['qualification'].update(session_id='FIXTURE-research'),lambda x:x['unblind'].update(utc='2026-12-31T00:00:10Z'),lambda x:x['roles']['final']['dispatches'][1].update(start_utc='2026-12-31T00:00:21Z'),lambda x:x['roles']['research']['dispatches'][0]['close'].update(finish_utc='2026-12-31T00:02:00Z'),lambda x:x['roles']['research']['dispatches'][0].update(reserved_s=1201),lambda x:x.update(old_pool_balance_s=0),lambda x:x.update(allow_model_execution=True),lambda x:x['roles']['research']['dispatches'][0]['close'].update(actual_charge_s=61),lambda x:x['roles']['research']['dispatches'][0].update(close=None),lambda x:x['final_review'].update(utc='2026-12-31T00:00:30Z'),lambda x:x['roles']['evidence']['dispatches'][0].update(dispatch_digest=x['roles']['research']['dispatches'][0]['dispatch_digest']),lambda x:x['roles']['research']['qualification'].update(factor='2'),lambda x:x['criteria']['A'].update(status='PASS'),
        lambda x:x['roles']['evidence']['qualification'].update(session_id=' FIXTURE-research '),
        lambda x:x['roles']['evidence']['qualification'].update(session_id='fixture-RESEARCH'),
        lambda x:x.update(resolution_commit='a'*40),lambda x:x.update(protocol_sha256='a'*64),
        lambda x:x['verified_inputs'][0].update(sha256='a'*64),lambda x:x['verified_inputs'].pop(),
        lambda x:x.update(started=True),lambda x:x['criteria']['B'].update(path='research/RICM/stages/OTHER/R-001.001/deliverables/recovery-endpoints.md'),
        lambda x:x['roles']['research']['dispatches'][0]['close'].update(actual_charge_s=0),
        lambda x:x['prelaunch'].update(adjudication_utc='2026-12-31T00:00:01Z'),
        lambda x:x['prelaunch'].update(adjudication_utc='2026-02-29T00:00:01Z'),
        lambda x:x['prelaunch'].update(input_lock_digest='a'*64),lambda x:x['roles']['research'].update(started=True),lambda x:x['prelaunch'].update(adjudication_utc='2026-12-26T10:14:49Z'),lambda x:x['prelaunch'].update(adjudication_utc='2026-12-30T23:58:59Z'),lambda x:x['prelaunch'].update(effective_protocol_utc='2026-12-25T23:58:59Z'),lambda x:x['prelaunch'].update(effective_protocol_source_digest='a'*64)]
    for i,f in enumerate(muts):
        x=copy.deepcopy(t);f(x)
        if test(x)['status']!='INVALID':raise RuntimeError('negative accepted '+str(i))
    for raw in ('{"version":"v0.4","version":"v0.5"}','{"x":{"a":1,"a":2}}'):
        try:read_json(raw)
        except ValueError:pass
        else:raise RuntimeError('duplicate key accepted')
    x=copy.deepcopy(s);x['roles']['research']['dispatches']=[d(9)];x['roles']['research']['dispatches'][0]['close']=None
    z=test(x);assert_true(z['status']=='PENDING_STOP_EVIDENCE' and z['held_reservation_s']==60,'overdue hold')
    x['roles']['research']['dispatches'][0]['close']=d(9)['close'];x['roles']['research']['dispatches'][0]['close']['finish_utc']='2026-12-31T00:01:01Z'
    z=test(x);assert_true(z['status']=='PENDING_STOP_EVIDENCE' and z['held_reservation_s']==60,'late stop hold')
    clean=copy.deepcopy(s)
    clean['roles']['research']['dispatches']=[d(9)];clean['roles']['research']['dispatches'][0]['close']=None
    clean['roles']['evidence']['dispatches']=[d(10,'2026-12-31T00:00:30Z','2026-12-31T00:01:30Z','2026-12-31T00:00:50Z')]
    z=test(clean);assert_true(z['status']=='PENDING_STOP_EVIDENCE' and z['dispatch_count']==2 and z['held_reservation_s']==60 and z['pool_stop_utc']=='2026-12-31T00:01:00Z','lawful earlier parallel dispatch')
    late=copy.deepcopy(clean)
    late['roles']['evidence']['dispatches']=[d(10,'2026-12-31T00:02:00Z','2026-12-31T00:03:00Z','2026-12-31T00:02:20Z')]
    z=test(late);assert_true(z['status']=='INVALID' and z['dispatch_count']==2 and z['retained_reservation_total_s']==120 and not z['release_authorized'] and z['blocked_dispatches'][0]['role']=='evidence','post-stop cross-role dispatch')
    print(json.dumps({'independent_case':'post-cutoff cross-role dispatch','result':z},ensure_ascii=False))
    late['roles']['research']['dispatches'][0]['close']=d(9)['close'];late['roles']['research']['dispatches'][0]['close']['finish_utc']='2026-12-31T00:01:01Z'
    z=test(late);assert_true(z['status']=='INVALID' and z['retained_reservation_total_s']==120 and z['pool_stop_utc']=='2026-12-31T00:01:00Z','post-late-stop cross-role dispatch')
    old=copy.deepcopy(s);old['prelaunch']['adjudication_utc']='2026-12-26T10:14:49Z'
    z=test(old);assert_true(z['status']=='INVALID','predates actual governance')
    print(json.dumps({'independent_case':'adjudication before governance','result':z},ensure_ascii=False))
    old['prelaunch']['adjudication_utc']='2026-12-30T23:58:59Z'
    z=test(old);assert_true(z['status']=='INVALID','predates actual protocol fixture')
    print(json.dumps({'independent_case':'adjudication before protocol','result':z},ensure_ascii=False))
    assert_true(_check_shape(s,observed)['status']=='INVALID','missing external effective receipt')
    print(json.dumps(dict(positive=7,negative=len(muts)+5,scope='synthetic engineering fixtures only',actual_approval_verified=False,started=False,formal_stage_exit=False)))
if __name__=='__main__':
    r=read_json(Path(__file__).with_name('prelaunch-candidate.json').read_text())
    receipt_arg=Path(sys.argv[sys.argv.index('--authority-receipt')+1]).read_bytes() if '--authority-receipt' in sys.argv else None
    print(json.dumps(check(r,protocol_effective_receipt=receipt_arg),ensure_ascii=False))
    if '--self-test' in sys.argv:
        synthetic_test(r)
        old=copy.deepcopy(r);old['version']='v0.4'
        assert_true(_check_shape(old)['status']=='INVALID','old version rejected')
        old=copy.deepcopy(r);old['prelaunch']['input_lock_digest']=HISTORICAL_MANIFEST_SHA
        assert_true(_check_shape(old)['status']=='INVALID','old input lock rejected')
        print(json.dumps({'new_version_binding_negatives':2,'dispatch_authorized':False}))
