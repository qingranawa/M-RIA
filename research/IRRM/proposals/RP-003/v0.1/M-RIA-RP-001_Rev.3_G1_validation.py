"""RP-001 Rev.3: reproducible logic tests; no empirical validation."""
from itertools import product
from fractions import Fraction as Q
from collections import Counter
from decimal import Decimal
from dataclasses import dataclass

STATES = (-1, 0, 1)

def aggregate(xs):
    if not xs or any(x not in STATES for x in xs): raise ValueError('invalid states')
    return 0 if 0 in xs else -1 if -1 in xs else 1

def exact(x):
    # Decimal input is preserved as a rational; floats use their shortest decimal spelling.
    # At an external ingestion boundary prefer original strings; prior rounding is unrecoverable.
    if isinstance(x, bool) or not isinstance(x, (int, float, str, Decimal, Q)):
        raise ValueError('invalid numeric type')
    try:
        return Q(str(x)) if isinstance(x, (float, str, Decimal)) else Q(x)
    except (ValueError, TypeError, ZeroDivisionError, OverflowError) as e:
        raise ValueError('invalid or nonfinite number') from e

def quant(l, u, t, delta=0):
    l,u,t,delta=map(exact,(l,u,t,delta))
    if not (0 <= l <= u <= 100 and 0 <= t <= 100 and delta == 0):
        raise ValueError('invalid interval, threshold or delta')
    return 1 if l >= t else 0 if u < t else -1

def decide(h, k, i, fs, v):
    if any(x not in STATES for x in (h,k,i,fs)) or v not in (0,1): raise ValueError('invalid state')
    if h == 0 or k == 0: return 'E'
    if h == -1: return 'C'
    if i == 0: return 'E'
    if k == -1 and v == 1: return 'D'
    if k == -1: return 'C'
    if i == -1: return 'C'
    if fs != 1: return 'B'
    return 'A'

def table(h,k,i,fs,v):
    return [code for cond,code in [
        (h==0 or k==0,'E'),(h==-1 and k!=0,'C'),
        (h==1 and k==-1 and i!=0 and v==1,'D'),
        (h==1 and k==-1 and i!=0 and v==0,'C'),
        (h==1 and k!=0 and i==0,'E'),
        (h==1 and k==1 and i==-1,'C'),
        (h==1 and k==1 and i==1 and fs!=1,'B'),
        (h==1 and k==1 and i==1 and fs==1,'A')
    ] if cond]

def check(h,k,i,fs,v):
    r=decide(h,k,i,fs,v)
    assert table(h,k,i,fs,v)==[r]
    assert (r=='A') == (h==k==i==fs==1)
    assert (r=='B') == (h==k==i==1 and fs!=1)
    assert (r=='D') == (h==1 and k==-1 and i!=0 and v==1)
    if h==0 or k==0 or (h==1 and i==0): assert r=='E'
    return r

def interval(groups,weights):
    if len(groups)!=len(weights) or not groups or any(not g for g in groups): raise ValueError('invalid dimensions')
    weights=[exact(w) for w in weights]
    groups=[[None if x is None else exact(x) for x in g] for g in groups]
    if any(w<0 for w in weights) or sum(weights)<=0: raise ValueError('invalid weights')
    if any(any(x is not None and not 0<=x<=4 for x in g) for g in groups): raise ValueError('invalid scores')
    return tuple(sum(w*Q(100,4*len(g))*sum((x if x is not None else bound) for x in g) for g,w in zip(groups,weights))/sum(weights) for bound in (0,4))

def normalize(z,a,b):
    z,a,b=map(exact,(z,a,b))
    if not a<b or not a<=z<=b: raise ValueError('invalid scale')
    return Q(4)*(z-a)/(b-a)

def joint(intervals):
    if not intervals or any(len(p)!=2 for p in intervals): raise ValueError('invalid reviewer intervals')
    intervals=[tuple(map(exact,p)) for p in intervals]
    if any(not 0<=l<=u<=100 for l,u in intervals): raise ValueError('invalid reviewer intervals')
    return tuple(sum(p[j] for p in intervals)/len(intervals) for j in (0,1))

def spread(xs):
    known=[exact(x) for x in xs if x is not None]
    if any(not 0<=x<=4 for x in known): raise ValueError('invalid normalized score')
    return (max(known)-min(known) if len(known)>=2 else None,len(known),len(xs)-len(known))

def k01(finding):
    # Human findings: absence of evidence is not refutation.
    mapping={'credible_basis':1,'refuted_no_alternative':0,'insufficient_with_lead':-1,'insufficient_no_lead':-1}
    if finding not in mapping: raise ValueError('invalid finding')
    return mapping[finding]

def k02(value_finding):
    # Finding supplied by an authorized human, not inferred by the script.
    mapping = {'no_incremental_value':0,'incremental_value':1,'unknown':-1}
    if value_finding not in mapping: raise ValueError('invalid finding')
    return mapping[value_finding]

def eligibility(states):
    if len(states)!=8 or any(x not in STATES for x in states): raise ValueError('invalid eligibility states')
    return int(all(x==1 for x in states))

def may_start_preliminary(code, signed, competent, active, in_scope):
    # Abstract assertions only, not an implementation of signature verification.
    return code=='D' and signed and competent and active and in_scope

@dataclass(frozen=True)
class DataGrant:
    # Abstract records supplied by a competent human. Time is a synthetic integer timeline.
    dataset: str
    people: frozenset
    start: int
    end: int
    status: str  # existing, concurrent, pending
    competent: bool

def covers(g,dataset,person,start,end):
    return (g.competent and g.dataset==dataset and person in g.people
            and g.start<=start<end<=g.end)

def data_ready(required,grants):
    # A concurrent grant may be counted only if its competent issuer and scope are confirmed.
    # No signature or access is implied by this qualification.
    return all(any(g.status in ('existing','concurrent') and covers(g,*r)
                   for g in grants) for r in required)

def may_read(code,signed,competent,active,in_scope,request,required,grants,concurrent_signed):
    dataset,person,start,end=request
    return (may_start_preliminary(code,signed,competent,active,in_scope)
            and any(d==dataset and p==person and a<=start<end<=b for d,p,a,b in required)
            and any(covers(g,*request) and (g.status=='existing' or
                    (g.status=='concurrent' and concurrent_signed)) for g in grants))

def evidence_case(scope_known,frequency_known):
    # Constructed fixture, not automatic evidence interpretation. One event is verified;
    # scope/frequency are the same human evidence findings used for K03 and SQS.
    k3=1 if scope_known and frequency_known else -1
    groups=[['2.4']*4,[4 if scope_known else None,4 if frequency_known else None,4,4]]+[[3]*4 for _ in range(5)]
    return k3,groups

def rejects(fn,*args):
    try: fn(*args)
    except ValueError: return True
    return False

if __name__=='__main__':
    counts=Counter(check(*s) for s in product(STATES,STATES,STATES,STATES,(0,1)))
    assert sum(counts.values())==162
    print('Aggregate state combinations:',sum(counts.values()),dict(sorted(counts.items())))
    n=0
    for s in product(STATES,repeat=11):
        h,k=aggregate(s[:6]),aggregate(s[6:9]); i,fs=s[9:]
        # V here is an abstract eligibility input; not all combinations are operationally reachable.
        for v in (0,1): check(h,k,i,fs,v); n+=1
    assert n==354294
    print('Subitem state combinations:',n)
    # Each row: identifier, H, K, lower, upper, T, Fs, V, expected.
    cases=[
        ('TC01',1,0,75,75,70,1,0,'E'),('TC02',1,0,80,80,70,1,0,'E'),
        ('TC03',0,1,100,100,70,1,0,'E'),('TC04',-1,1,85,85,70,1,0,'C'),
        ('TC05',1,-1,85,85,70,1,1,'D'),('TC06',1,-1,85,85,70,1,0,'C'),
        ('TC07',1,-1,40,60,70,1,0,'E'),('TC08',1,1,90,100,70,1,0,'A'),
        ('TC09',1,1,65,85,70,1,0,'C'),('TC10',1,1,60,70,70,1,0,'C'),
        ('TC11',1,1,70,85,70,1,0,'A'),('TC12',1,1,40,60,70,1,0,'E'),
        ('TC13',1,1,71,71,70,1,0,'A'),('TC14',1,1,85,85,70,0,0,'B'),
        ('TC15',1,1,85,85,70,-1,0,'B'),('TC16',1,1,85,85,70,1,0,'A'),
        ('TC17',-1,0,85,85,70,1,0,'E'),('TC18',-1,-1,85,85,70,1,0,'C'),
        ('TC19',1,1,0,0,0,1,0,'A'),('TC20',1,1,100,100,100,1,0,'A'),
        ('TC21',1,1,90,100,100,1,0,'C'),('TC22',1,-1,80,80,70,1,0,'C'),
        ('TC23',1,aggregate([1,k02('no_incremental_value'),1]),85,85,70,1,0,'E'),
        ('TC24',1,-1,85,85,70,1,eligibility([1]*8),'D'),
        ('TC25',1,-1,85,85,70,1,eligibility([1]*8),'D'),
        ('TC26',1,-1,40,60,70,1,1,'E')]
    for name,h,k,l,u,t,fs,v,expected in cases:
        result=check(h,k,quant(l,u,t),fs,v)
        assert result==expected,(name,result,expected)
        if name=='TC24': assert not may_start_preliminary(result,False,True,True,True)
        if name=='TC25': assert may_start_preliminary(result,True,True,True,True)
        print(name,'G1-'+result,'PASS')
    tests=[
        interval([[4,3,None,2]],[1])==(Q(225,4),Q(325,4)),
        interval([[4],[None]],[1,0])==(100,100),
        rejects(interval,[[4],[None]],[0,0]),
        normalize(75,0,100)==3,
        rejects(normalize,5,4,4),
        rejects(quant,90,80,70),
        joint([(90,90),(0,100)])==(45,95),
        spread([4,None])==(None,1,1),
        rejects(interval,[[4],[4]],[float('inf'),1]),
        rejects(normalize,75,0,float('inf')),
        rejects(joint,[(90,80),(0,100)]),
        interval([[4],[4]],[1e308,1e308])==(100,100),
        normalize('1e308','-1e308','1e308')==4,
        rejects(interval,[[4],[4]],['NaN',1]),
        rejects(interval,[[float('inf')]],[1]),
        rejects(quant,'NaN',100,70),
        joint([('69.99','70.01'),('70.01','70.03')])==(Q(70),Q('70.02')),
        rejects(normalize,0,'-Infinity',1),
        interval([['2.8']*4],[1])==(70,70),
    ]
    assert all(tests)
    print('Decision cases:',len(cases),'/',len(cases),'PASS')
    print('Calculation/input cases:',sum(tests),'/',len(tests),'PASS')
    kt=[k02('no_incremental_value')==0,k02('incremental_value')==1,k02('unknown')==-1]
    vt=[eligibility([1]*8)==1,all(eligibility([bad if j==i else 1 for j in range(8)])==0 for i in range(8) for bad in (-1,0)),rejects(eligibility,[1]*7) and rejects(eligibility,[1]*7+[2])]
    st=[not may_start_preliminary('D',False,True,True,True),may_start_preliminary('D',True,True,True,True),not may_start_preliminary('D',True,False,True,True),not may_start_preliminary('D',True,True,False,True),not may_start_preliminary('D',True,True,True,False) and not may_start_preliminary('A',True,True,True,True)]
    for name, group in [('K02 mapping',kt),('Eligibility',vt),('Issuance abstraction',st)]:
        assert all(group)
        print(name+':',sum(group),'/',len(group),'PASS')
    weights=[25,15,20,10,10,15,5]
    # New evidence-linked cases. Conditions are independently supplied human findings.
    k3,groups=evidence_case(False,False)
    bounds=interval(groups,weights)
    assert k3==-1 and groups[1][:2]==[None,None] and bounds==(Q('67.5'),Q(75))
    assert check(1,aggregate([1,1,k3]),quant(*bounds,70),1,eligibility([1]*8))=='D'
    wrong=[r[:] for r in groups]; wrong[1][:2]=[0,0]
    assert interval(wrong,weights)==(Q('67.5'),Q('67.5'))
    assert check(1,-1,quant(*interval(wrong,weights),70),1,0)=='E'
    # No traceable lead: K01 unknown, V04 fails, non-decisive score bounds.
    assert k01('insufficient_no_lead')==-1
    assert check(1,aggregate([k01('insufficient_no_lead'),1,-1]),quant(0,100,70),1,eligibility([1,1,1,0,1,1,1,1]))=='C'
    assert all(k01(s)==v for s,v in [('credible_basis',1),('refuted_no_alternative',0),('insufficient_with_lead',-1),('insufficient_no_lead',-1)])
    print('EV01 evidence-linked U [67.5,75] -> G1-D draft; zero substitution negative control -> G1-E PASS')
    print('KT04 no traceable lead -> K01=-1, V=0, G1-C (I=-1) PASS')
    print('K01 mapping: 4 / 4 PASS')
    # Two-decimal regression fixture independently generated; exact 70, Rev.2 returns 69.99999999999999.
    decimal_groups=[['2.15','2.4','2.24','2.59'],['2.56','2.14','2.28','3.8'],['3.38','2.54','3.34','2.87'],['3.71','3.71','3.45','2.74'],['3.54','3.38','2.2','3.54'],['2.33','3.58','3.3','2.03'],['3.21','2.43','3.36','0.98']]
    assert interval(decimal_groups,weights)==(70,70)
    assert interval([[float(x) for x in g] for g in decimal_groups],weights)==(70,70)
    assert check(1,1,quant(*interval(decimal_groups,weights),'70'),1,0)=='A'
    low=[g[:] for g in decimal_groups]; low[-1][-1]='0.97'
    assert interval(low,weights)==(Q('69.996875'),Q('69.996875'))
    assert check(1,1,quant(*interval(low,weights),'70'),1,0)=='E'
    print('AT20 exact decimal 70 -> G1-A PASS')
    print('AT21 exact decimal 69.996875 -> G1-E PASS')
    request=('appeal_log','reviewer-a',10,20); required=[request]
    pending=DataGrant('appeal_log',frozenset({'reviewer-a'}),10,20,'pending',True)
    concurrent=DataGrant('appeal_log',frozenset({'reviewer-a'}),10,20,'concurrent',True)
    existing=DataGrant('appeal_log',frozenset({'reviewer-a'}),10,20,'existing',True)
    incompetent=DataGrant('appeal_log',frozenset({'reviewer-a'}),10,20,'concurrent',False)
    def read(grants,req=request,co=False,signed=True):
        return may_read('D',signed,True,True,True,req,required,grants,co)
    dt=[not data_ready(required,[pending]) and not read([pending],co=True),
        data_ready(required,[concurrent]) and not read([concurrent],co=False) and not read([concurrent],co=True,signed=False),
        read([concurrent],co=True),
        not read([concurrent],('other_log','reviewer-a',10,20),True),
        not read([concurrent],('appeal_log','reviewer-b',10,20),True),
        not read([concurrent],('appeal_log','reviewer-a',19,21),True),
        not data_ready(required,[incompetent]) and not read([incompetent],co=True),
        data_ready(required,[existing]) and read([existing]) and not read([existing],signed=False),
        check(1,-1,-1,1,eligibility([1,1,1,1,1,int(data_ready(required,[pending])),1,1]))=='C']
    assert all(dt)
    print('Data permission cases:',sum(dt),'/',len(dt),'PASS')
    print('Scope: abstract logic and selected arithmetic only; no automated evidence assessment, real signature/identity verification or empirical validation.')
