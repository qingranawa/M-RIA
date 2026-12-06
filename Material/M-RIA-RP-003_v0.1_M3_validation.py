#!/usr/bin/env python3
"""RP-003 v0.1 measurement reference fixtures, not an evidence classifier or production engine.
Requires the approved RP-002 v0.2 checker next to this file for integration tests.
"""
from fractions import Fraction as Q
from itertools import product
from pathlib import Path
import importlib.util
import re

ROOT=Path(__file__).resolve().parent
DOC=ROOT/'M-RIA-RP-003_v0.1_M3_review.md'
BASE=ROOT/'M-RIA-RP-002_v0.2_M2_validation.py'
spec=importlib.util.spec_from_file_location('m2',BASE)
m2=importlib.util.module_from_spec(spec); spec.loader.exec_module(m2)
IDS=[f'M2-{g}{i:02}' for g,n in m2.GROUPS.items() for i in range(1,n+1)]
U=None

def q(x):
    if isinstance(x,(float,bool)) or not isinstance(x,(int,str,Q)):
        raise ValueError('use integer, exact decimal string or Fraction')
    return Q(x)

def state(x):
    if x is not None and (type(x) is not int or x not in (0,1)):
        raise ValueError('finding must be 0, 1 or U')
    return x

def ratio(rows):
    """Locked positive weights, independently adjudicated fulfilment in {0,1,U}."""
    if not rows: return U
    vals=[(q(w),state(s)) for w,s in rows]
    if any(w<=0 for w,s in vals): raise ValueError('nonpositive item weight')
    if any(s is None for w,s in vals): return U
    return sum(w*s for w,s in vals)/sum(w for w,s in vals)

def cap(z,k):
    k=q(k)
    if k<=0: raise ValueError('invalid full-score baseline')
    if z is None: return U
    z=q(z)
    if z<0: raise ValueError('negative measure')
    return 4*min(Q(1),z/k)

def unit_ratio(z):
    if z is None: return U
    z=q(z)
    if not 0<=z<=1: raise ValueError('ratio outside [0,1]')
    return 4*z

def ordinal(z,values=(0,1,2,3,4)):
    vs=tuple(map(q,values))
    if len(vs)!=5 or vs[0]!=0 or vs[-1]!=4 or any(a>=b for a,b in zip(vs,vs[1:])):
        raise ValueError('invalid candidate value map')
    if z is None: return U
    if type(z) is not int or not 0<=z<=4: raise ValueError('invalid ordinal grade')
    return vs[z]

def p01(core,qualifiers):
    """Candidate nested substantive profiles: core plus exactly three validated qualifiers.
    These are findings, not evidence counts. A contradicted core scores zero.
    Known lower profile is not inferred merely because a higher profile is unknown.
    """
    core=state(core)
    if len(qualifiers)!=3: raise ValueError('profile configuration needs three qualifying steps')
    quals=tuple(map(state,qualifiers))
    # A later true entails earlier true; inconsistent input must be resolved, not scored.
    if any(a==0 and b==1 for i,a in enumerate(quals) for b in quals[i+1:]):
        raise ValueError('inconsistent nested profiles')
    if core==0:
        if 1 in quals: raise ValueError('qualifier cannot hold without core')
        return 0
    if core is None:
        if 1 in quals: raise ValueError('entailed core finding missing')
        return U
    # Normalize logical implications of nested findings (not statistical imputation).
    possible=[g for g in range(1,5) if all(s is None or s==int(g>=j+2) for j,s in enumerate(quals))]
    if not possible: raise ValueError('inconsistent profiles')
    return possible[0] if len(possible)==1 else U

def mean(xs):
    if not xs or any(x is None for x in xs): return U
    return sum(xs,Q(0))/len(xs)

def severity(events, population, exposure, complete):
    """Fixed-population fixture, event keys -> {object ID: (intensity raw 0..4, duration)} or U.
    Only complete event ledgers permit event-based statistics. Data gaps propagate by attribute.
    Duration: per-event maximum recovery time, then event-equal mean (all durations required).
    """
    if type(complete) is not bool: raise ValueError('invalid completeness state')
    if type(population) is not int or population<=0: raise ValueError('invalid population')
    d=q(exposure)
    if d<=0: raise ValueError('invalid exposure')
    if not isinstance(events,dict): raise ValueError('event ledger must be dictionary')
    for event in events.values():
        if event is None: continue
        if not isinstance(event,dict) or len(event)>population: raise ValueError('invalid event coverage')
        for pair in event.values():
            if not isinstance(pair,(tuple,list)) or len(pair)!=2: raise ValueError('invalid object record')
            h,t=pair
            if h is not None and not 0<=q(h)<=4: raise ValueError('invalid intensity')
            if t is not None and q(t)<0: raise ValueError('invalid duration')
    known=[e for e in events.values() if e is not None]
    unique=len(set().union(*(set(e) for e in known)))
    if unique>population: raise ValueError('cumulative coverage exceeds population')
    if not complete: return (U,)*6
    n=len(events); freq=Q(n)/d
    if not n: return U,freq,U,U,Q(0),U
    if len(known)!=n: return U,freq,U,U,U,U
    cover=Q(sum(map(len,known)),n)
    pairs=[pair for e in known for pair in e.values()]
    intensity=mean([q(h) if h is not None else U for h,t in pairs])
    durations=[max(q(t) for h,t in e.values()) if e and all(t is not None for h,t in e.values()) else U for e in known]
    duration=mean(durations)
    return cover,freq,intensity,duration,Q(unique,population),cover/population

def reject(fn):
    try: fn()
    except (ValueError,TypeError,ZeroDivisionError): return
    raise AssertionError('accepted invalid input')

def main():
    checks=0
    def check(name,condition):
        nonlocal checks
        assert condition,name
        checks+=1; print(name+': PASS')
    ids=re.findall(r'^### (M2-[PSNCREF]\d{2})\b',DOC.read_text(encoding='utf-8'),re.M)
    check('ST01 manual directory 19/19',ids==IDS)
    # P01 constructed profiles; does not prove real substantive levels exist.
    check('P01 all five complete profile fixtures',[p01(0,[0,0,0])]+[p01(1,[int(g>=i) for i in (2,3,4)]) for g in range(1,5)]==list(range(5)))
    check('P02 unknown core and ambiguous upper level',p01(U,[U,U,U]) is U and p01(1,[1,U,0]) is U)
    check('P03 logical bounds not missing-evidence penalties',p01(1,[0,U,U])==1 and p01(1,[U,U,1])==4)
    reject(lambda:p01(1,[0,1,0])); reject(lambda:p01(0,[1,0,0])); reject(lambda:p01(U,[1,0,0])); check('P04 contradictory profile inputs rejected',True)
    # Exhaustive cross-check against independent truth-table completion of the nested profile.
    legal=[(0,0,0,0,0)]+[(1,int(g>=2),int(g>=3),int(g>=4),g) for g in range(1,5)]
    n=0
    for row in product((0,1,U),repeat=4):
        if row[0] is U and 1 in row[1:]: continue # explicitly disallowed incomplete entailed core record
        possible={a[4] for a in legal if all(b is None or b==c for b,c in zip(row,a[:4]))}
        if not possible: reject(lambda row=row:p01(row[0],row[1:]))
        else: assert p01(row[0],row[1:])==(next(iter(possible)) if len(possible)==1 else U)
        n+=1
    check(f'P05 profile truth-table {n} cases',True)
    check('MP01 linear anchors 0..4', [cap(i,4) for i in range(5)]==list(range(5)))
    check('MP02 saturation, fractional, unknown',cap(8,4)==4 and cap('0.3',2)==Q(3,5) and cap(U,4) is U)
    check('MP03 ratio anchors',[unit_ratio(Q(i,4)) for i in range(5)]==list(range(5)))
    check('MP04 weighted checklists',ratio([(1,1),(3,0)])==Q(1,4) and ratio([(1,0),(2,U)]) is U and ratio([]) is U)
    check('MP05 ordinal non-equidistant configuration',ordinal(2,('0','0.4','1','2.2','4'))==1)
    for fn in (lambda:cap(-1,1),lambda:cap(U,0),lambda:cap('NaN',1),lambda:cap('Infinity',1),lambda:cap(0.2,1),lambda:unit_ratio('1.01'),lambda:ratio([(0,1)]),lambda:ratio([(1,True)]),lambda:ordinal(2,(0,1,1,3,4)),lambda:ordinal(1.0)):
        reject(fn)
    check('MP06 invalid mapping input 10/10',True)
    one={str(i):{str(i):(2,4)} for i in range(30)}
    repeat={str(i):{'a':(2,4)} for i in range(30)}
    assert severity(one,100,30,True)==(1,1,2,4,Q(3,10),Q(1,100))
    assert severity(repeat,100,30,True)==(1,1,2,4,Q(1,100),Q(1,100))
    check('S01 different/repeated object default and alternative coverage',True)
    mix={'a':{'x':(1,2)},'b':{'x':(3,1),'y':(3,3),'z':(3,5)}}
    check('S02 event-equal coverage, object-event intensity, event-equal duration',severity(mix,100,30,True)==(2,Q(1,15),Q(5,2),Q(7,2),Q(3,100),Q(1,50)))
    check('ISS-002a complete zero event default U and frequency 0',severity({},100,30,True)[:4]==(U,0,U,U))
    check('ISS-002b complete zero event alternative coverage 0',severity({},100,30,True)[4]==0)
    check('ISS-002c incomplete window both U',severity({},100,30,False)==(U,)*6)
    check('S03 unknown event coverage does not erase known frequency',severity({'e':U},100,30,True)==(U,Q(1,30),U,U,U,U))
    check('S04 missing intensity does not erase coverage or duration',severity({'e':{'a':(U,3)}},100,30,True)==(1,Q(1,30),U,3,Q(1,100),Q(1,100)))
    check('S05 missing duration does not erase intensity',severity({'e':{'a':(2,U)}},100,30,True)[2:4]==(2,U))
    reject(lambda:severity({'e':{'a':(5,0)}},100,30,True)); reject(lambda:severity({},100,0,True)); reject(lambda:severity({'a':{'x':(1,1)},'b':{'y':(1,1)}},1,30,True)); check('S06 invalid ledger inputs 3/3',True)
    # Full 19-variable mapping fixture. Ratios correspond to constructed human findings.
    new=dict(P=[ordinal(p01(1,[1,1,0]))],S=[cap(3,4),cap(1,2),Q(2),cap(3,4)],N=[unit_ratio(Q(3,4))]*2,C=[unit_ratio(Q(3,4)),ordinal(3)],R=[unit_ratio(Q(1,2))]*2,E=[4,3,3,3],F=[3,4,4,3])
    check('IT01 mapped 19-variable fixture matches M2 B/C scores',m2.iri(new,m2.W5)==(Q('69.53125'),)*2 and m2.iri(new,m2.W7)==(Q('72.1875'),)*2)
    old={g:[3]*4 for g in m2.GROUPS}
    h=[1]*6; k=[1,1,-1]; pre=[1]*4
    arms=m2.four_arms(old,new,h,k,1,pre,69)
    check('IT02 four arms independent I,V08,V,G1', [arms[a][-1] for a in 'ABCD']==['D','D','E','D'])
    newu={**new,'S':[U,U,2,3]}
    arms=m2.four_arms(old,newu,h,k,1,pre,'73.046875')
    check('IT03 shared unknown facts and upper-bound equality',arms['C'][0]==(Q('63.671875'),Q('73.046875')) and arms['D'][-1]=='D')
    later=m2.four_arms(old,newu,h,k,1,pre,'73.046876')
    check('IT04 threshold one micro-point above upper bound',later['D'][-1]=='E' and all(arms[a]==later[a] for a in 'ABC'))
    check('IT05 P01 sensitivity',m2.iri({**new,'P':[4]},m2.W5)[0]-m2.iri(new,m2.W5)[0]==Q('7.8125'))
    check('IT06 precise boundary',m2.decision((Q('70'),Q('70')),70)==1 and m2.decision((Q('69.99996875'),)*2,70)==0)
    check('IT07 F/E separation',m2.iri({**new,'F':[U]*4,'E':[U]*4},m2.W5)==m2.iri(new,m2.W5))
    print(f'TOTAL: {checks}/{checks} test groups PASS; constructed fixtures only.')

if __name__=='__main__': main()
