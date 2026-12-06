"""RP-001 Rev.2: reproducible logic tests; no empirical validation."""
from itertools import product
from fractions import Fraction as Q
from collections import Counter
from math import isfinite

STATES = (-1, 0, 1)

def aggregate(xs):
    if not xs or any(x not in STATES for x in xs): raise ValueError('invalid states')
    return 0 if 0 in xs else -1 if -1 in xs else 1

def quant(l, u, t, delta=0):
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
    if len(groups)!=len(weights) or not groups or any(not isfinite(w) or w<0 for w in weights) or sum(weights)<=0: raise ValueError('invalid weights')
    if any(not g or any(x is not None and not 0<=x<=4 for x in g) for g in groups): raise ValueError('invalid scores')
    return tuple(sum(w*Q(100,4*len(g))*sum((x if x is not None else bound) for x in g) for g,w in zip(groups,weights))/sum(weights) for bound in (0,4))

def normalize(z,a,b):
    if not all(isfinite(x) for x in (z,a,b)) or not a<b or not a<=z<=b: raise ValueError('invalid scale')
    return Q(4)*(z-a)/(b-a)

def joint(intervals):
    if not intervals or any(len(p)!=2 or not all(isfinite(x) for x in p) or not 0<=p[0]<=p[1]<=100 for p in intervals): raise ValueError('invalid reviewer intervals')
    return tuple(sum(Q(p[j]) for p in intervals)/len(intervals) for j in (0,1))

def spread(xs):
    known=[x for x in xs if x is not None]
    return (max(known)-min(known) if len(known)>=2 else None,len(known),len(xs)-len(known))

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
    print('Scope: abstract logic and selected arithmetic only; no automated evidence assessment, real signature/identity verification or empirical validation.')
