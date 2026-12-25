"""Independent r2 fixture-only audit of preregistered and historical regression rows."""
from pathlib import Path
import hashlib,importlib.util,itertools,json,sys
root=Path(__file__).resolve().parent
key2=(Path(__file__).resolve().parent / 'heldout-r2.json')
key1=(Path(__file__).resolve().parent / 'heldout-key.json')
hashes={
 'plan.json':'b8e76d55e3ae2f5463163f7ad246cb09f332e5f0fbd9d3ca63cac0062c1d1177',
 'jr02_flags.py':'eb34231eb8915518ca16c383c4018bcea0c37655541917cfed41e4b85cd0c51c',
 'plan-r2.json':'35ea528d7f285a03fa83939d736a6a656674cf91adceefbf9a54f171fa0cb7e9',
 'jr02_flags_r2.py':'2538d29a1e4783c5270078877e8c38b3ee06f549e05fe0317be87fcee22f8b59',
 'r2-notes.md':'07643eb6090477841433ae62b02268fc93bd103c2169ffb30f1c5c76c53a4248',
 'r2-receipt.json':'51b325872d12ac6bcf5acec763548d4be2f14b928df60170b7bdcc4eff770a0c',
 'r2-development-ordinary.log':'35fbf7091f2c29d3fd5d12972bb5c4ea0597346ac69bda86fda6cc71fa0aa2e4',
 'r2-development-OO.log':'35fbf7091f2c29d3fd5d12972bb5c4ea0597346ac69bda86fda6cc71fa0aa2e4',
 'independent-ordinary.log':'97ac3e827fd8385266fe68d945064eae8b2d2078beb93c4a5f924114008b9905',
 'independent-OO.log':'97ac3e827fd8385266fe68d945064eae8b2d2078beb93c4a5f924114008b9905',
 'independent-review.md':'8e503f0dfc9312cf6718e401379c1e41d55e2df81e4e5e847fcb877d2ea76966',
 'independent-review-receipt.json':'667c4258534744b9d5a7a1fa75b174a689ceb3c2d01c9279bc88e8c96e78e895',
 'independent-run-record.json':'44bcb9fdc4d89082e4833df8ad5e84ccdf8c3b9be61c7a30ec8d0676168d34c3'
}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def need(c,m):
    if not c: raise RuntimeError(m)
def emit(rec): print(json.dumps(rec,ensure_ascii=True,sort_keys=True,separators=(',',':')))
plan1=json.loads((root/'plan.json').read_bytes())
plan2=json.loads((root/'plan-r2.json').read_bytes())
def pincheck():
    for f,h in hashes.items():need(sha(root/f)==h,'drift: '+f)
    for f,meta in plan1['source_hashes'].items():need(sha(root/f)==meta['sha256'],'source drift: '+f)
    need(plan2['original_plan_sha256']==hashes['plan.json'] and plan2['original_code_sha256']==hashes['jr02_flags.py'],'r1 anchor mismatch')
    need(sha(key2)==plan2['heldout_sha256']=='becc50f4a7fdc326909292fa83538d890471867f82d5ba60c818174a8d5bb055','r2 keeper hash mismatch')
    need(sha(key1)==plan1['heldout_sha256']=='80d52161e0d32c996e3966d8358058b3147e01ee8df645f51f67e0f63c3f6d63','r1 keeper hash mismatch')
pincheck()
# Preserve the exact independent r1 adverse evidence, not replace its outcome.
old_rows=[json.loads(line) for line in (root/'independent-ordinary.log').read_bytes().splitlines()]
old_e16=[r for r in old_rows if r.get('case')=='E16']
need(len(old_e16)==1 and old_e16[0]['pass'] is False and old_e16[0]['actual']==[] and old_e16[0]['oracle']==['DUPLICATE_EVENT'],'old failure missing/altered')
need(all(r['exit']==1 for r in json.loads((root/'independent-run-record.json').read_bytes())['runs']),'old r1 failed exit altered')
held2=json.loads(key2.read_bytes());held1=json.loads(key1.read_bytes())
need(len(held2)==plan2['heldout_count']==8 and len({r['case']['id'] for r in held2})==8,'r2 denominator drift')
need(len(held1)==plan1['heldout_count']==12 and len({r['case']['id'] for r in held1})==12,'r1 denominator drift')
need(len(plan1['development'])==6 and len(plan2['development'])==4,'development denominator drift')
need({r['case']['id'] for r in held2}.isdisjoint(r['case']['id'] for r in plan2['development']),'r2 partition ID overlap')
def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m
r2=load(root/'jr02_flags_r2.py','r2')
r1=load(root/'jr02_flags.py','r1')
def oracle(record):
    result=[]
    for key,value,flag in [('observed','observed','MISSING_EVENT_NOT_ZERO'),('authorization','valid','AUTHORIZATION_NOT_COMPARABLE'),('identity','resolved','UNDECIDED_EVIDENCE_IDENTITY')]:
        if record.get(key)!=value: result.append(flag)
    b=record.get('interval')
    endpoint=False
    if isinstance(b,list) and len(b)==2:
        lo,hi=b
        endpoint=(all(isinstance(x,int) and not isinstance(x,bool) for x in b) and hi-lo>=0)
    if not endpoint:result.append('INVALID_OR_UNKNOWN_ENDPOINT')
    ids=record.get('event_ids')
    valid=isinstance(ids,list) and all(isinstance(x,str) and x!='' for x in ids)
    if valid:
        if any(ids[i]==ids[j] for i,j in itertools.combinations(range(len(ids)),2)):
            result.append('DUPLICATE_EVENT')
        return {'status':'FIXTURE_CHECK','flags':sorted(result),'structurally_eligible':not result}
    return {'status':'REJECT_INVALID_EVENT_ID_INPUT','flags':sorted(result),'structurally_eligible':False}
def run(group,items,new):
    failures=[]
    for item in items:
        record=item['case']
        expected=item['expected'] if new else {'status':'FIXTURE_CHECK','flags':item['reference'],'structurally_eligible':not item['reference']}
        ref=oracle(record)
        actual=None;legacy=None;error=None;old_actual=None
        try:
            actual=r2.assess(record)
            try: legacy={'returned':r2.flags(record)}
            except ValueError as exc: legacy={'rejected':str(exc)}
            want_legacy={'returned':ref['flags']} if ref['status']=='FIXTURE_CHECK' else {'rejected':'REJECT_INVALID_EVENT_ID_INPUT'}
            if not new:old_actual=r1.flags(record)
            ok=actual==expected==ref and legacy==want_legacy and (new or old_actual==item['reference'])
        except Exception as exc:
            error=type(exc).__name__+': '+str(exc);ok=False
        if not ok:failures.append(record['id'])
        emit({'group':group,'case':record['id'],'pinned_expected':expected,'independent_oracle':ref,'actual':actual,'r2_flags_only':legacy,'r1_regression_actual':old_actual,'pass':ok,'error':error})
    emit({'group':group,'count':len(items),'passed':len(items)-len(failures),'failures':failures})
    return failures
failure=run('r2_prespecified_heldout',held2,True)+run('r2_development_replay',plan2['development'],True)+run('r1_development_regression_only',plan1['development'],False)+run('r1_heldout_regression_only',held1,False)
e16={'id':'E16','observed':'observed','authorization':'valid','identity':'resolved','interval':[0,0],'event_ids':[0.0,-0.0]}
old_actual=r1.flags(e16)
actual=r2.assess(e16)
try:legacy={'returned':r2.flags(e16)}
except ValueError as exc:legacy={'rejected':str(exc)}
passed=(old_actual==[] and actual==oracle(e16)=={'status':'REJECT_INVALID_EVENT_ID_INPUT','flags':[],'structurally_eligible':False} and legacy=={'rejected':'REJECT_INVALID_EVENT_ID_INPUT'})
emit({'group':'historical_exploration_E16_closure_check','case':'E16','r1_failure_retained':old_e16[0],'r1_repeat_actual':old_actual,'r2_actual':actual,'r2_legacy':legacy,'pass':passed})
if not passed:failure.append('E16')
pincheck()
emit({'result':'PASS' if not failure else 'FAIL_RETAIN','r2_new_heldout_count':8,'failures':failure})
sys.exit(0 if not failure else 1)
