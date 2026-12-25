"""Independent finite probability certificate: no real-model execution or actual rating."""
from fractions import Fraction as Q
from pathlib import Path
import hashlib, importlib.util, itertools, json, math, subprocess, sys, tempfile, shutil
from decimal import Decimal
root=Path(__file__).resolve().parent
key=(Path(__file__).resolve().parent / 'heldout-key.json')
hashes={
'plan.json':'16ca7ddb3afeb8dd3a75a12e4adcb2da65e8fbdcf0299b9d265eabf25dc59975',
'a1-proof.md':'63d8462fa39d5378ac1ffd0af186f61245a3a3e14bb7e06881b02f885cdc6b6f',
'a1_bounds.py':'17e2c37379eaef5417def177952725983caa750ea1f2405bb2b083c3da70ca31',
'a1-development.log':'1fa52e52a5fd87afdb26b8940a3940c2e8cfd5401dd2a331b05156e078447815',
'a0-control-report.md':'c68f792ab59f2a4dd07e6ca43fa7e89764cd2510756c6bc937f710ba1d02421e',
'a0-control-receipt.json':'3792f6b67da9108a4f050edcaf57cf269eea7472deaf40882ef1c6837058b824',
'a1-receipt.json':'5dfa0c8fd7023b10d23754258dd7ca1195a5c8f43c5e0d69d55fb97f8a588484',
'seal-receipt.json':'127b74ddafa8c5711c674c61a6acdc872bbcf51f4c6a063ee35a3e41cb51794a'
}
def sha(f): return hashlib.sha256(f.read_bytes()).hexdigest()
def require(c,msg):
    if not c: raise RuntimeError(msg)
def emit(d): print(json.dumps(d,sort_keys=True,separators=(',',':')))
for f,h in hashes.items(): require(sha(root/f)==h,'input digest mismatch: '+f)
plan=json.loads((root/'plan.json').read_bytes())
for f,meta in plan['source_hashes'].items(): require(sha(root/f)==meta['sha256'],'source digest mismatch: '+f)
require(plan['approved_merge']=='e0ea7e883e46f65bd678512ea98c0088f8dfbba4','approved merge drift')
require(plan['tree']=='a94ea9459b0683360c35a87aa8b6dd88efbe2c47','approved tree drift')
require(len(json.loads((root/'freeze-registry.json').read_bytes())['entries'])==331,'registry count drift')
require(sha(key)==plan['heldout_sha256']=='5df79ddcf362864bf755b03007c9eaa083c62da8dbf25dd162555552e096ab7b','keeper key mismatch')
held=json.loads(key.read_bytes())
case=lambda r:(r['n'],r['k'],Q(r['p']))
require(len(held)==12==plan['heldout_count'] and len({case(r) for r in held})==12,'denominator drift')
require({case(r) for r in held}.isdisjoint(case(r) for r in plan['development']),'partition parameter overlap')
spec=importlib.util.spec_from_file_location('locked_a1',root/'a1_bounds.py')
mod=importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
def enum_reference(n,k,p):
    """Feasible two-point probability vectors, not direct closed formula."""
    mean=n*p
    tails=[]
    for a in range(n+1):
        if mean==a: tails.append(Q(a>=k))
        for b in range(a+1,n+1):
            if not a<=mean<=b: continue
            w_a=(b-mean)/Q(b-a)
            w_b=1-w_a
            tails.append(w_a*int(a>=k)+w_b*int(b>=k))
    require(bool(tails),'independent reference empty')
    return min(tails),max(tails)
def law_check(law,n,k,p,q):
    return (type(law) is dict and bool(law)
            and all(type(x) is int and 0<=x<=n and type(v) is Q and 0<v<=1 for x,v in law.items())
            and sum(law.values(),Q(0))==1
            and sum((x*v for x,v in law.items()),Q(0))==n*p
            and sum((v for x,v in law.items() if x>=k),Q(0))==q)
def compare(label,group,n,k,p,pinned=None):
    expected=enum_reference(n,k,p)
    ready=tuple(Q(x) for x in pinned) if pinned else expected
    actual=None;laws=None;error=None;ok=False
    try:
        actual=mod.bounds(n,k,p)
        laws=mod.witnesses(n,k,p)
        ok=(type(actual) is tuple and len(actual)==2 and all(type(v) is Q for v in actual)
            and actual==expected==ready and 0<=actual[0]<=actual[1]<=1
            and len(laws)==2 and all(law_check(law,n,k,p,q) for law,q in zip(laws,expected)))
    except Exception as e: error=type(e).__name__+': '+str(e)
    def pair_text(x): return None if x is None else [str(q) for q in x]
    def law_text(l): return None if l is None else [{str(j):str(m) for j,m in sorted(law.items())} for law in l]
    emit({'group':group,'case':label,'n':n,'k':k,'p':str(p),'pinned_reference':pair_text(ready) if pinned else None,'independent_enum':pair_text(expected),'actual':pair_text(actual),'laws':law_text(laws),'pass':ok,'error':error})
    return ok
def tally(group,rows):
    failures=[]
    for j,r in enumerate(rows,1):
        if not compare(j,group,*case(r),r.get('reference')):
            failures.append(j)
    emit({'group':group,'count':len(rows),'passed':len(rows)-len(failures),'failures':failures})
    return failures
heldfails=tally('prespecified_heldout',held)
devfails=tally('development_replay',plan['development'])
# Independently chosen exact grid includes all thresholds and adjacent half-steps.
grid=[{'n':n,'k':k,'p':str(Q(j,2*n))} for n in range(1,13) for k in range(1,n+1) for j in range(2*n+1)]
gridfails=tally('exploration_exact_grid',grid)
# Explicit joint exchangeable construction for n<=5 at endpoint laws and midpoint.
def joint(law,n):
    result={}
    for j,mass in law.items():
        for subset in itertools.combinations(range(n),j):
            record=tuple(int(i in subset) for i in range(n))
            result[record]=mass/Q(math.comb(n,j))
    return result
def joint_ok(dist,n,k,p,wanted):
    return (sum(dist.values(),Q(0))==1 and all(v>=0 for v in dist.values())
            and all(sum((v for s,v in dist.items() if s[i]),Q(0))==p for i in range(n))
            and sum((v for s,v in dist.items() if sum(s)>=k),Q(0))==wanted
            and all(dist.get(s,Q(0))==dist.get(tuple(reversed(s)),Q(0)) for s in itertools.product((0,1),repeat=n)))
jfail=[];jcount=0
for n in range(1,6):
    for k in range(1,n+1):
        for p in (Q(0),Q(1,3),Q(2,3),Q(1)):
            low,high=mod.witnesses(n,k,p)
            L,U=enum_reference(n,k,p)
            dl,du=joint(low,n),joint(high,n)
            dm={s:(dl.get(s,Q(0))+du.get(s,Q(0)))/2 for s in set(dl)|set(du)}
            ok=all(joint_ok(d,n,k,p,q) for d,q in [(dl,L),(du,U),(dm,(L+U)/2)])
            ident=f'{n}/{k}/{p}'
            jcount+=1
            if not ok: jfail.append(ident)
            emit({'group':'exploration_joint_construction','case':ident,'lower':str(L),'upper':str(U),'midpoint':str((L+U)/2),'pass':ok})
emit({'group':'exploration_joint_construction','count':jcount,'passed':jcount-len(jfail),'failures':jfail})
bad=[
('n_zero',(0,1,Q(1,2)),ValueError),('n_negative',(-2,1,Q(1,2)),ValueError),
('n_bool',(True,1,Q(1,2)),TypeError),('n_fraction',(Q(3),2,Q(1,2)),TypeError),
('n_float',(3.0,2,Q(1,2)),TypeError),('n_string',('3',2,Q(1,2)),TypeError),
('k_zero',(3,0,Q(1,2)),ValueError),('k_negative',(3,-1,Q(1,2)),ValueError),
('k_over',(3,4,Q(1,2)),ValueError),('k_bool',(3,True,Q(1,2)),TypeError),
('k_float',(3,2.0,Q(1,2)),TypeError),('k_string',(3,'2',Q(1,2)),TypeError),
('p_negative',(3,2,Q(-1,2)),ValueError),('p_over',(3,2,Q(3,2)),ValueError),
('p_bool',(3,2,True),TypeError),('p_float',(3,2,.5),TypeError),
('p_decimal',(3,2,Decimal('0.5')),TypeError),('p_none',(3,2,None),TypeError),
('p_nan',(3,2,'nan'),ValueError),('p_inf',(3,2,'inf'),ValueError),
('p_div0',(3,2,'1/0'),ValueError),('p_malformed',(3,2,'1//2'),ValueError),
('p_blank',(3,2,''),ValueError),('p_object',(3,2,{}),TypeError),
('p_tuple',(3,2,(1,2)),TypeError)]
badfail=[]
for label,args,exc in bad:
    for fn in (mod.bounds,mod.witnesses):
        got='accepted'
        try: fn(*args)
        except Exception as e: got=type(e).__name__
        ok=got==exc.__name__
        if not ok: badfail.append(label+':'+fn.__name__)
        emit({'group':'exploration_invalid_api','case':label,'function':fn.__name__,'expect':exc.__name__,'observed':got,'pass':ok})
emit({'group':'exploration_invalid_api','count':2*len(bad),'passed':2*len(bad)-len(badfail),'failures':badfail})
# Exact strings and integer input acceptance independently, no binary-float coercion.
accepted=[('integer_zero',0),('integer_one',1),('decimal_string','0.125'),('scientific_string','5e-1'),('fraction_string','3/4'),('fraction_object',Q(2,3))]
afail=[]
for label,arg in accepted:
    try: ok=mod.bounds(3,2,arg)==enum_reference(3,2,Q(arg))
    except Exception: ok=False
    if not ok: afail.append(label)
    emit({'group':'exploration_exact_input','case':label,'pass':ok})
emit({'group':'exploration_exact_input','count':len(accepted),'passed':len(accepted)-len(afail),'failures':afail})
# Locked entrypoint behavior in independent copies.
efail=[]
with tempfile.TemporaryDirectory(prefix='irrm-input-lock-audit-') as tmp:
    work=Path(tmp)
    for name in [*plan['source_hashes'],'plan.json']:
        shutil.copyfile(root/name,work/name)
    def invoke(label,want):
        argv=[sys.executable,'-E','-B',*(['-OO'] if sys.flags.optimize==2 else []),str(root/'a1_bounds.py'),str(work/'plan.json')]
        r=subprocess.run(argv,cwd=work,capture_output=True,check=False,timeout=20)
        ok=(r.returncode==0 and b'development_result=5/5; witnesses=10/10; invalid_api_rejected=16/16' in r.stdout and not r.stderr) if want is None else (r.returncode!=0 and want.encode() in r.stderr and not r.stdout)
        if not ok: efail.append(label)
        # retain exact raw diagnostic bytes separately inside each mode log as escaped text
        emit({'group':'exploration_bound_entrypoint','case':label,'exit':r.returncode,'stdout':r.stdout.decode(),'stderr':r.stderr.decode(),'pass':ok})
    invoke('clean',None)
    (work/'plan.json').write_bytes((root/'plan.json').read_bytes()+b'\n')
    invoke('wrong_plan','plan hash mismatch')
    shutil.copyfile(root/'plan.json',work/'plan.json')
    (work/'canonical.md').write_bytes((root/'canonical.md').read_bytes()+b'\n')
    invoke('wrong_source','source drift: canonical.md')
emit({'group':'exploration_bound_entrypoint','count':3,'passed':3-len(efail),'failures':efail})
for name,h in hashes.items(): require(sha(root/name)==h,'post-run hash mismatch: '+name)
for name,meta in plan['source_hashes'].items(): require(sha(root/name)==meta['sha256'],'post-run source mismatch: '+name)
require(sha(key)==plan['heldout_sha256'],'post-run key drift')
fail=heldfails+devfails+gridfails+jfail+badfail+afail+efail
emit({'result':'PASS' if not fail else 'FAIL_RETAIN','heldout_count':12,'heldout_failed':heldfails,'development_failed':devfails,'grid_failed':gridfails,'joint_failed':jfail,'invalid_failed':badfail,'exact_input_failed':afail,'entrypoint_failed':efail})
sys.exit(0 if not fail else 1)
