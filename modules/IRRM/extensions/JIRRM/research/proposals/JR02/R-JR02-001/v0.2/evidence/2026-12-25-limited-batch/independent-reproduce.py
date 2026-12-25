"""Independent construction-only audit; original implementation remains unmodified."""
import hashlib
import importlib.util
import itertools
import json
import pathlib
import sys
import subprocess
import shutil
import tempfile

root = pathlib.Path(__file__).resolve().parent
held_path = root / 'heldout-key.json'
expected_hashes = {
    'plan.json':'b8e76d55e3ae2f5463163f7ad246cb09f332e5f0fbd9d3ca63cac0062c1d1177',
    'jr02-new-notes.md':'730225c53148d5133b53f8141a53cb9313523f6cbae4c355dfea76c85831dacf',
    'jr02_flags.py':'eb34231eb8915518ca16c383c4018bcea0c37655541917cfed41e4b85cd0c51c',
    'development-ordinary.log':'4d2c100c6a5d7d1cef0f19ee96dafb553b51bcd29748aa57886e062379624347',
    'development-OO.log':'4d2c100c6a5d7d1cef0f19ee96dafb553b51bcd29748aa57886e062379624347',
}
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def emit(x):
    print(json.dumps(x, sort_keys=True, ensure_ascii=True, separators=(',',':')))
def require(condition, msg):
    if not condition:
        raise RuntimeError(msg)
for name,h in expected_hashes.items():
    require(sha(root/name)==h,'hash mismatch: '+name)
plan=json.loads((root/'plan.json').read_bytes())
for name,source in plan['source_hashes'].items():
    require(sha(root/name)==source['sha256'],'source mismatch: '+name)
require(plan['approved_merge']=='e0ea7e883e46f65bd678512ea98c0088f8dfbba4','approval commit mismatch')
require(plan['tree']=='a94ea9459b0683360c35a87aa8b6dd88efbe2c47','approval tree mismatch')
require(len(json.loads((root/'frozen-registry.json').read_bytes())['entries'])==331,'registry count mismatch')
require(sha(held_path)==plan['heldout_sha256']=='80d52161e0d32c996e3966d8358058b3147e01ee8df645f51f67e0f63c3f6d63','heldout digest mismatch')
held=json.loads(held_path.read_bytes())
require(len(held)==plan['heldout_count']==12,'heldout denominator mismatch')
require(len({item['case']['id'] for item in held})==12,'heldout duplicate id')
require(set(item['case']['id'] for item in held).isdisjoint(item['case']['id'] for item in plan['development']),'partition id overlap')
# Do not infer source-family independence: IDs differ, specimen-level family isolation not proven.
spec=importlib.util.spec_from_file_location('locked_candidate',root/'jr02_flags.py')
candidate=importlib.util.module_from_spec(spec)
spec.loader.exec_module(candidate)
def eq(a,b):
    # Independent exact typed JSON semantics, not serialization.
    if type(a) is not type(b):
        return False
    if isinstance(a,list):
        return len(a)==len(b) and all(eq(x,y) for x,y in zip(a,b))
    if isinstance(a,dict):
        return set(a)==set(b) and all(eq(a[k],b[k]) for k in a)
    return a==b
def oracle(r):
    outcomes=[]
    for field,good,flag in [
        ('observed','observed','MISSING_EVENT_NOT_ZERO'),
        ('authorization','valid','AUTHORIZATION_NOT_COMPARABLE'),
        ('identity','resolved','UNDECIDED_EVIDENCE_IDENTITY')
    ]:
        if not eq(r.get(field),good):
            outcomes.append(flag)
    bounds=r.get('interval')
    endpoint_valid=False
    if isinstance(bounds,list) and len(bounds)==2:
        lo,hi=bounds
        if all(isinstance(x,int) and not isinstance(x,bool) for x in (lo,hi)):
            endpoint_valid=hi-lo>=0
    if not endpoint_valid:
        outcomes.append('INVALID_OR_UNKNOWN_ENDPOINT')
    ids=r.get('event_ids')
    if isinstance(ids,list):
        for i,j in itertools.combinations(range(len(ids)),2):
            if eq(ids[i],ids[j]):
                outcomes.append('DUPLICATE_EVENT')
                break
    return sorted(outcomes)
def run_cases(group,items,use_key):
    failures=[]
    for record,item in [(v['case'],v) if use_key else (v, {}) for v in items]:
        expected=oracle(record)
        locked=item.get('reference') if use_key else expected
        actual=None
        err=None
        try:
            actual=candidate.flags(record)
        except Exception as e:
            err=type(e).__name__+': '+str(e)
        passed=expected==locked==actual and err is None
        if not passed:
            failures.append(record['id'])
        emit({'group':group,'case':record['id'],'locked_expected':locked,'oracle':expected,'actual':actual,'error':err,'pass':passed})
    emit({'group':group,'count':len(items),'passed':len(items)-len(failures),'failures':failures})
    return failures
prescribed=run_cases('prespecified_heldout',held,True)
development=run_cases('independent_development_replay',plan['development'],True)
base={'observed':'observed','authorization':'valid','identity':'resolved','interval':[0,0],'event_ids':['m']}
comb=[]
for mask in itertools.product((False,True),repeat=5):
    r=dict(base,id='C'+''.join('1' if b else '0' for b in mask))
    for bit,field,value in zip(mask,('observed','authorization','identity','interval','event_ids'),('missing','invalid','undecided',[1,0],['m','m'])):
        if bit:
            r[field]=value
    comb.append(r)
comb_fail=run_cases('exploration_truth_table',comb,False)
edge=[
    ('E01',{'interval':[-2,-2]}),
    ('E02',{'interval':[-5,3]}),
    ('E03',{'interval':[0,False]}),
    ('E04',{'interval':[0,0,0]}),
    ('E05',{'interval':[]}),
    ('E06',{'interval':'[0,0]'}),
    ('E07',{'interval':[0,0.0]}),
    ('E08',{'event_ids':['same','same','distinct']}),
    ('E09',{'event_ids':[True,1,'1']}),
    ('E10',{'event_ids':[]}),
    ('E11',{'event_ids':None}),
    ('E12',{'event_ids':{'not':'a list'}}),
    ('E13',{'event_ids':[{'a':1,'b':2},{'b':2,'a':1}]}),
    ('E14',{'event_ids':[[1,2],[2,1]]}),
    ('E15',{'event_ids':[None,None]}),
    # Unspecified policy for typed numeric IDs: signed-zero exposes a distinction
    # between strict value equality and serialization identity. Isolated exploration.
    ('E16',{'event_ids':[0.0,-0.0]}),
    ('E17',{'event_ids':[1,1.0]}),
    ('E18',{'observed':None,'authorization':False,'identity':{'id':'x'}}),
]
edges=[dict(base,id=label,**overrides) for label,overrides in edge]
edges.extend([
    {'id':'E19'},
    {'id':'E20','event_ids':['a','a']},
])
edge_fail=run_cases('exploration_json_boundaries',edges,False)
# Locked development entrypoint: clean exact replay, negative tampered plan and source.
# Each run in an isolated subprocess/cwd; preserve raw outputs in run logs.
checks=[]
interpreter=sys.executable
mode=['-OO'] if sys.flags.optimize==2 else []
with tempfile.TemporaryDirectory(prefix='jr02-entrypoint-audit-') as tmp:
    work=pathlib.Path(tmp)
    for fn in [*plan['source_hashes'],'plan.json']:
        shutil.copyfile(root/fn,work/fn)
    def invoke(label,expect):
        outcome=subprocess.run([interpreter,'-E','-B',*mode,str(root/'jr02_flags.py'),str(work/'plan.json')],cwd=work,capture_output=True,check=False,timeout=20)
        valid=outcome.returncode==expect
        if label=='clean':
            valid=valid and outcome.stdout==(root/'development-ordinary.log').read_bytes() and not outcome.stderr
        elif label=='wrong_plan':
            valid=valid and b'locked input plan digest mismatch' in outcome.stderr and not outcome.stdout
        elif label=='wrong_source':
            valid=valid and b'locked source digest mismatch:' in outcome.stderr and not outcome.stdout
        emit({'group':'exploration_bound_entrypoint','case':label,'pass':valid,'exit':outcome.returncode,'stdout':outcome.stdout.decode('utf-8'),'stderr':outcome.stderr.decode('utf-8')})
        checks.append((label,valid))
    invoke('clean',0)
    (work/'plan.json').write_bytes((root/'plan.json').read_bytes()+b'\n')
    invoke('wrong_plan',2)
    shutil.copyfile(root/'plan.json',work/'plan.json')
    (work/'canonical.md').write_bytes((root/'canonical.md').read_bytes()+b'\n')
    invoke('wrong_source',2)
# Check exact sealed inputs again. All observations retained; exploration never changes prespecified denominator.
for name,h in expected_hashes.items():
    require(sha(root/name)==h,'post-run hash mismatch: '+name)
for name,source in plan['source_hashes'].items():
    require(sha(root/name)==source['sha256'],'post-run source mismatch: '+name)
require(sha(held_path)==plan['heldout_sha256'],'post-run heldout mismatch')
required_failed=(prescribed+development+comb_fail+edge_fail+[k for k,v in checks if not v])
emit({'conclusion':'all_selected_checks_pass' if not required_failed else 'retain_exploratory_or_required_failure','prespecified_heldout_n':12,'prespecified_heldout_failed':prescribed,'development_failed':development,'exploration_truth_table_failed':comb_fail,'exploration_json_boundaries_failed':edge_fail,'entrypoint_failures':[k for k,v in checks if not v]})
sys.exit(0 if not required_failed else 1)
