"""RP-001 Rev.1: reproducible logic tests; no empirical validation."""
from itertools import product
from fractions import Fraction as Q
from collections import Counter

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
    if k == -1 and i != 0 and v == 1: return 'D'
    if k == -1: return 'C'
    if i == 0: return 'E'
    if i == -1: return 'C'
    if fs != 1: return 'B'
    return 'A'

def table(h,k,i,fs,v):
    return [code for cond,code in [
        (h==0 or k==0,'E'),(h==-1 and k!=0,'C'),
        (h==1 and k==-1 and i!=0 and v==1,'D'),
        (h==1 and k==-1 and v==0,'C'),
        (h==1 and k==-1 and i==0 and v==1,'C'),
        (h==1 and k==1 and i==0,'E'),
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
    if h==0 or k==0: assert r=='E'
    return r

def interval(groups,weights):
    if len(groups)!=len(weights) or not groups or any(w<0 for w in weights) or sum(weights)<=0: raise ValueError('invalid weights')
    if any(not g or any(x is not None and not 0<=x<=4 for x in g) for g in groups): raise ValueError('invalid scores')
    return tuple(sum(w*Q(100,4*len(g))*sum((x if x is not None else bound) for x in g) for g,w in zip(groups,weights))/sum(weights) for bound in (0,4))

def normalize(z,a,b):
    if not a<b or not a<=z<=b: raise ValueError('invalid scale')
    return Q(4)*(z-a)/(b-a)

def joint(intervals):
    return tuple(sum(Q(p[j]) for p in intervals)/len(intervals) for j in (0,1))

def spread(xs):
    known=[x for x in xs if x is not None]
    return (max(known)-min(known) if len(known)>=2 else None,len(known),len(xs)-len(known))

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
        # V here is an abstract authorization input; not all combinations are operationally reachable.
        for v in (0,1): check(h,k,i,fs,v); n+=1
    assert n==354294
    print('Subitem state combinations:',n)
    # Each row: identifier, H, K, lower, upper, T, Fs, V, expected.
    cases=[
        ('TC01',1,0,75,75,70,1,0,'E'),('TC02',1,0,80,80,70,1,0,'E'),
        ('TC03',0,1,100,100,70,1,0,'E'),('TC04',-1,1,85,85,70,1,0,'C'),
        ('TC05',1,-1,85,85,70,1,1,'D'),('TC06',1,-1,85,85,70,1,0,'C'),
        ('TC07',1,-1,40,60,70,1,0,'C'),('TC08',1,1,90,100,70,1,0,'A'),
        ('TC09',1,1,65,85,70,1,0,'C'),('TC10',1,1,60,70,70,1,0,'C'),
        ('TC11',1,1,70,85,70,1,0,'A'),('TC12',1,1,40,60,70,1,0,'E'),
        ('TC13',1,1,71,71,70,1,0,'A'),('TC14',1,1,85,85,70,0,0,'B'),
        ('TC15',1,1,85,85,70,-1,0,'B'),('TC16',1,1,85,85,70,1,0,'A'),
        ('TC17',-1,0,85,85,70,1,0,'E'),('TC18',-1,-1,85,85,70,1,0,'C'),
        ('TC19',1,1,0,0,0,1,0,'A'),('TC20',1,1,100,100,100,1,0,'A'),
        ('TC21',1,1,90,100,100,1,0,'C'),('TC22',1,-1,80,80,70,1,0,'C')]
    for name,h,k,l,u,t,fs,v,expected in cases:
        result=check(h,k,quant(l,u,t),fs,v)
        assert result==expected,(name,result,expected)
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
    ]
    assert all(tests)
    print('Decision cases:',len(cases),'/',len(cases),'PASS')
    print('Calculation/input cases:',sum(tests),'/',len(tests),'PASS')
    print('Scope: abstract logic and selected arithmetic only; no evidence assessment, authorization workflow or empirical validation.')
