#!/usr/bin/env python3
"""RP-003 v0.2 measurement reference fixtures, not an evidence classifier or production engine.
Includes exact frozen RP-002 v0.2 checker source for a three-file standalone submission.
"""
from fractions import Fraction as Q
from itertools import product
from pathlib import Path
import types
from hashlib import sha256
import re

ROOT=Path(__file__).resolve().parent
DOC=ROOT/'M-RIA-RP-003_v0.2_M3_review.md'
M2_SOURCE = r'''#!/usr/bin/env python3
"""RP-002 v0.2: structural, raw-unit and four-arm logic checks, not empirical validation."""
from fractions import Fraction as Q
from pathlib import Path
import re
from itertools import product

DOC = Path(__file__).with_name('M-RIA-RP-002_v0.2_M2_review.md')
GROUPS = dict(P=1, S=4, N=2, C=2, R=2, E=4, F=4)
W7 = dict(zip(GROUPS, (25, 15, 20, 10, 10, 15, 5)))
W5 = {k: W7[k] for k in 'PSNCR'}


def number(x):
    # Exact decimals; binary float input is deliberately not accepted in this checker.
    if isinstance(x, (float, bool)):
        raise ValueError('supply exact numeric text, integer or Fraction')
    return Q(x)


def group_interval(scores):
    if not scores:
        raise ValueError('empty group')
    vals = [None if x is None else number(x) for x in scores]
    if any(x is not None and not 0 <= x <= 4 for x in vals):
        raise ValueError('score out of range')
    known = sum((x for x in vals if x is not None), Q(0))
    unknown = vals.count(None)
    scale = Q(100, 4 * len(vals))
    return known * scale, (known + 4 * unknown) * scale


def iri(groups, weights):
    if set(groups) != set(GROUPS) or any(len(groups[k]) != n for k, n in GROUPS.items()):
        raise ValueError('invalid candidate group shape')
    if not weights or not set(weights) <= set(groups):
        raise ValueError('invalid weight keys')
    w = {k: number(v) for k, v in weights.items()}
    if any(v < 0 for v in w.values()) or sum(w.values()) <= 0:
        raise ValueError('invalid weights')
    ranges = {k: group_interval(v) for k, v in groups.items()}
    return tuple(sum(w[k] * ranges[k][j] for k in w) / sum(w.values()) for j in (0, 1))


def decision(bounds, threshold):
    lo, hi = map(number, bounds)
    t = number(threshold)
    if not 0 <= lo <= hi <= 100 or not 0 <= t <= 100:
        raise ValueError('invalid decision input')
    return 1 if lo >= t else 0 if hi < t else -1


def expect_reject(fn):
    try:
        fn()
    except (ValueError, ZeroDivisionError, TypeError):
        return
    raise AssertionError('invalid input accepted')


def main():
    text = DOC.read_text(encoding='utf-8')
    ids = re.findall(r'^\| (M2-[PSNCREF]\d{2}) \|', text, re.M)
    expected = [f'M2-{g}{j:02d}' for g, n in GROUPS.items() for j in range(1, n+1)]
    assert ids == expected and len(set(ids)) == 19
    print('ST01 candidate directory IDs and group sizes: 19/19 PASS')
    legacy = re.findall(r'^\| ([psncref][₁₂₃₄]) \|', text, re.M)
    expected_old = [g + n for g in 'psncref' for n in '₁₂₃₄']
    assert legacy == expected_old and len(set(legacy)) == 28
    print('ST02 legacy crosswalk row coverage: 28/28 PASS (semantic correctness not automated)')
    assert sum(W7.values()) == 100 and sum(W5.values()) == 80
    assert sum(GROUPS[g] for g in W5) == 11
    print('AT01 group counts and candidate weight sums: PASS')

    cases = 0
    for n in set(GROUPS.values()):
        for scores in product((0, 1, 2, 3, 4, None), repeat=n):
            lo, hi = group_interval(scores)
            assert 0 <= lo <= hi <= 100
            # Verify endpoint attainability and width on the unconstrained score box.
            low_scores = [0 if x is None else x for x in scores]
            high_scores = [4 if x is None else x for x in scores]
            assert lo == group_interval(low_scores)[0]
            assert hi == group_interval(high_scores)[1]
            assert hi - lo == Q(100*scores.count(None), n)
            cases += 1
    print(f'AT02 group interval endpoint enumeration: {cases}/{cases} PASS')

    ex = dict(P=[3], S=[3,2,2,3], N=[3,3], C=[3,3], R=[2,2], E=[4,3,3,3], F=[3,4,4,3])
    assert iri(ex, W5) == (Q('69.53125'),)*2
    assert iri(ex, W7) == (Q('72.1875'),)*2
    assert decision(iri(ex, W5),70) == 0 and decision(iri(ex,W7),70) == 1
    print('AT03 document example: IRI5=69.53125; bridge IRI7=72.1875; PASS')
    ex_u = {**ex,'S':[None,None,2,3]}
    assert iri(ex_u,W5) == (Q('63.671875'),Q('73.046875'))
    assert decision(iri(ex_u,W5),70) == -1
    print('AT04 document U example: [63.671875,73.046875]; I=-1; PASS')
    e_f_u = {**ex,'E':[None]*4,'F':[None]*4}
    assert iri(e_f_u,W5) == iri(ex,W5)
    assert group_interval(e_f_u['E']) == (0,100)
    assert group_interval(e_f_u['F']) == (0,100)
    print('AT05 independent E/F unknown states: PASS')
    for g,n in GROUPS.items():
        for j in range(n):
            z = {k:[0]*m for k,m in GROUPS.items()}
            z[g][j] = 1
            expected_delta = Q(25*W5.get(g,0),80*n)
            assert iri(z,W5) == (expected_delta,)*2
    print('AT06 all 19 single-variable unit contributions: PASS')
    for weights in (W5,W7):
        for x,expected_score in ((0,0),(4,100)):
            z = {k:[x]*m for k,m in GROUPS.items()}
            assert iri(z,weights) == (expected_score,)*2
        assert iri({k:[None]*m for k,m in GROUPS.items()},weights) == (0,100)
    print('AT07 range extrema and all-unknown bounds: PASS')
    z = {k:['2.8']*m for k,m in GROUPS.items()}
    assert iri(z,W5) == (70,70) and decision(iri(z,W5),70) == 1
    z['P'] = ['2.7999']
    assert iri(z,W5) == (Q('69.99921875'),)*2
    assert decision(iri(z,W5),70) == 0
    assert decision((70,80),70) == 1 and decision((60,70),70) == -1
    print('AT08 exact decimal threshold and endpoints: PASS')
    z = {k:[0]*m for k,m in GROUPS.items()}
    z['P'] = [None]
    assert iri(z,{**W5,'P':0}) == (0,0)
    print('AT09 zero-weight unknown: PASS')
    for bad in ('NaN','Infinity','-Infinity','4.001','-0.01',2.8,True):
        expect_reject(lambda bad=bad: group_interval([bad]))
    expect_reject(lambda: iri(ex,{k:0 for k in W5}))
    expect_reject(lambda: iri(ex,{**W5,'S':-1}))
    expect_reject(lambda: decision((80,70),70))
    expect_reject(lambda: iri({**ex,'P':[1,2]},W5))
    print('AT10 input validation cases: 11/11 PASS')
    print('BASELINE: all 12 original test groups passed.')





# Verbatim subset of the M1 approved reference checker, not a new G1 rule.
# Source SHA-256: e8f29171d1b17bb2b60042eb370a774ce1eb89291f67dc0870769f087a36b3ad
from decimal import Decimal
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

def eligibility(states):
    if len(states)!=8 or any(x not in STATES for x in states): raise ValueError('invalid eligibility states')
    return int(all(x==1 for x in states))


def severity_raw(events, population, exposure):
    """Constructed records: each event is a dict of unique object IDs -> comparable intensity,
    or None when its coverage is unknown. Event IDs are unique keys of events.
    This fixture assumes the event ledger itself is complete; not an evidence classifier.
    """
    d = number(exposure)
    if not isinstance(population, int) or isinstance(population,bool) or population<=0 or d<=0:
        raise ValueError('invalid population or exposure')
    n = len(events)
    if any(a is not None and len(a)>population for a in events.values()):
        raise ValueError('coverage exceeds population')
    freq = Q(n)/d
    if not n or any(a is None for a in events.values()):
        return None,freq,None,None,None
    a = list(events.values())
    counts = sum(map(len,a))
    mean = Q(counts,n)
    unique = len(set().union(*(set(e) for e in a)))
    if unique > population:
        raise ValueError('cumulative coverage exceeds fixed population')
    raw = [v for e in a for v in e.values()]
    known = [number(v) for v in raw if v is not None]
    if any(v<0 for v in known): raise ValueError('invalid synthetic intensity')
    intensity = sum(known,Q(0))/counts if counts and len(known)==counts else None
    return mean,freq,intensity,Q(unique,population),mean/population


def four_arms(old, new, h_items, k_items, fs, v04_to_07, t_star, order='ABCD'):
    if set(old)!=set(GROUPS) or any(len(g)!=4 for g in old.values()):
        raise ValueError('invalid old directory')
    if sorted(order)!=list('ABCD') or len(v04_to_07)!=4:
        raise ValueError('invalid arm or eligibility shape')
    h,k = aggregate(h_items),aggregate(k_items)
    if len(h_items)!=6 or len(k_items)!=3: raise ValueError('invalid gate shape')
    # V01-V03 derived from shared findings; remaining qualification states are supplied by humans.
    shared = (int(h==1),int(k!=0),int(k_items[0]==-1 or k_items[2]==-1),*v04_to_07)
    old_bounds = tuple(sum(W7[g]*group_interval(old[g])[j] for g in W7)/100 for j in (0,1))
    configs = {'A':(old_bounds,70),'B':(iri(new,W7),70),'C':(iri(new,W5),70),'D':(iri(new,W5),t_star)}
    results={}
    for arm in order:
        bounds,t=configs[arm]
        i=quant(*bounds,t)
        v08=int(i!=0)
        v=eligibility((*shared,v08))
        g=decide(h,k,i,fs,v)
        assert table(h,k,i,fs,v)==[g]
        results[arm]=(bounds,number(t),i,v08,v,g)
    return results


def supplementary():
    # Compare the embedded approved functions to their original source if it is available.
    import inspect, importlib.util, sys
    from hashlib import sha256
    base=Path(__file__).with_name('M-RIA-RP-001_Rev.3_G1_validation.py')
    if base.exists():
        spec=importlib.util.spec_from_file_location('m1_reference',base)
        m1=importlib.util.module_from_spec(spec); sys.modules[spec.name]=m1; spec.loader.exec_module(m1)
        for name in ('aggregate','exact','quant','decide','table','eligibility'):
            assert inspect.getsource(globals()[name]).strip()==inspect.getsource(getattr(m1,name)).strip()
        for state in product(STATES,STATES,STATES,STATES,(0,1)):
            assert decide(*state)==m1.decide(*state) and table(*state)==m1.table(*state)
        print('M1 source equivalence: 6 functions identical; 162/162 abstract states PASS')
    else:
        print('M1 source equivalence: SKIPPED (original source not beside checker; embedded functions used)')
    one={e:{e:2} for e in range(30)}
    repeat={e:{0:2} for e in range(30)}
    two={e:{0:2,1:2} for e in range(30)}
    assert severity_raw(one,100,30)==(1,1,2,Q(3,10),Q(1,100))
    assert severity_raw(repeat,100,30)==(1,1,2,Q(1,100),Q(1,100))
    assert severity_raw(two,100,30)==(2,1,2,Q(2,100),Q(2,100))
    print('SU01-SU03 distinct/repeated/multiple accounts: 3/3 PASS')
    assert severity_raw({0:{0:1},1:{1:3,2:3,3:3}},100,2)==(2,1,Q(5,2),Q(4,100),Q(2,100))
    assert severity_raw({},100,30)==(None,0,None,None,None)
    assert severity_raw({0:{0:None}},100,30)==(1,Q(1,30),None,Q(1,100),Q(1,100))
    assert severity_raw({0:None},100,30)==(None,Q(1,30),None,None,None)
    expect_reject(lambda: severity_raw(one,100,0))
    expect_reject(lambda: severity_raw(two,1,30))
    print('SU04-SU09 mixed weights / zero events / missing values / invalid denominators: 6/6 PASS')
    new=dict(P=[3],S=[3,2,2,3],N=[3,3],C=[3,3],R=[2,2],E=[4,3,3,3],F=[3,4,4,3])
    old={g:[3]*4 for g in GROUPS}
    args=(old,new,[1]*6,[1,1,-1],1,[1]*4,69)
    r=four_arms(*args)
    expected={'A':(75,70,1,1,1,'D'),'B':(Q('72.1875'),70,1,1,1,'D'),'C':(Q('69.53125'),70,0,0,0,'E'),'D':(Q('69.53125'),69,1,1,1,'D')}
    for a,(score,t,i,v08,v,g) in expected.items(): assert r[a]==((score,score),t,i,v08,v,g)
    assert decide(1,-1,r['B'][2],1,r['C'][4])=='C' and r['B'][-1]=='D'
    print('FA01 full G1 A/B/C/D + cross-arm V negative control: PASS')
    # The same synthetic evidence findings populate K03 and both directories.
    for scope_known, freq_known in product((False,True),repeat=2):
        old_u={**old,'S':[3 if scope_known else None,3 if freq_known else None,3,3]}
        new_u={**new,'S':[3 if scope_known else None,2 if freq_known else None,2,3]}
        k3=1 if scope_known and freq_known else -1
        u=four_arms(old_u,new_u,[1]*6,[1,1,k3],1,[1]*4,69)
        if not scope_known and not freq_known:
            assert u['A'][0]==(Q('69.375'),Q('76.875'))
            assert u['B'][0]==(Q('67.5'),75)
            assert u['C'][0]==(Q('63.671875'),Q('73.046875'))
            assert all(x[2:]==(-1,1,1,'D') for x in u.values())
        expected_bounds = {
            (False,False): (('69.375','76.875'),('67.5','75'),('63.671875','73.046875')),
            (False,True): (('72.1875','75.9375'),('69.375','73.125'),('66.015625','70.703125')),
            (True,False): (('72.1875','75.9375'),('70.3125','74.0625'),('67.1875','71.875')),
            (True,True): (('75','75'),('72.1875','72.1875'),('69.53125','69.53125')),
        }[(scope_known,freq_known)]
        for arm, pair in zip('ABC',expected_bounds): assert u[arm][0]==tuple(map(Q,pair))
        assert u['C'][0]==u['D'][0]
        assert [u[a][-1] for a in 'ABCD']==(['A','A','E','A'] if k3==1 else ['D']*4)
    print('FA02 common evidence findings / old and new U propagation: 4/4 PASS')
    no_permit=four_arms(old,new,[1]*6,[1,1,-1],1,[1,1,-1,1],69)
    assert [no_permit[a][-1] for a in 'ABCD']==['C','C','E','C']
    print('FA03 V06 pending: PASS')
    no_start=four_arms(old,new,[1]*6,[1,1,1],0,[1]*4,69)
    assert [no_start[a][-1] for a in 'ABCD']==['B','B','E','B']
    print('FA04 launch conditions unmet: PASS')
    from itertools import permutations
    for order in permutations('ABCD'):
        assert four_arms(*args,order=''.join(order))==r
    print('FA05 arm computation order invariance: 24/24 PASS (not human order effects)')
    assert iri({**new,'P':[4]},W5)==(Q('77.34375'),)*2
    print('P01 sensitivity fixture: 69.53125 -> 77.34375 PASS')
    print('RESULT: baseline and supplemental assertions passed; manual CT01-CT21 and empirical validation remain outside automated scope.')

if __name__ == '__main__':
    main()
    supplementary()
'''
M2_SHA256 = '57d5c87fbd5d356b38b3cb49cdf135a0a6a60335b8e8623bbcf00c1c354df31a'
assert sha256(M2_SOURCE.encode()).hexdigest() == M2_SHA256
m2=types.ModuleType('m2_frozen')
m2.__file__=str(ROOT/'M-RIA-RP-002_v0.2_M2_validation.py')
exec(compile(M2_SOURCE,m2.__file__,'exec'),m2.__dict__)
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

CONFIG_PENDING='CONFIG_PENDING'
VALID='VALID'

def normalize_profile(core,qualifiers):
    """Return normalized findings, trace of entailed entries, and grade or U."""
    if len(qualifiers)!=3: raise ValueError('profile configuration needs three qualifying steps')
    row=tuple(map(state,(core,*qualifiers)))
    legal=[(0,0,0,0),(1,0,0,0),(1,1,0,0),(1,1,1,0),(1,1,1,1)]
    possible=[(g,r) for g,r in enumerate(legal) if all(v is None or v==w for v,w in zip(row,r))]
    if not possible: raise ValueError('inconsistent nested profiles')
    normalized=tuple(next(iter(vs)) if len(vs:={r[i] for g,r in possible})==1 else U for i in range(4))
    names=('B','Q2','Q3','Q4')
    derived={names[i]: {'value':v,'premises':{names[j]:x for j,x in enumerate(row) if x is not None},'rule':'Q4=>Q3=>Q2=>B'} for i,v in enumerate(normalized) if row[i] is U and v is not U}
    return normalized,derived,possible[0][0] if len(possible)==1 else U

def p01(core,qualifiers,*,configuration):
    if configuration==CONFIG_PENDING: return CONFIG_PENDING
    if configuration!=VALID: raise ValueError('invalid configuration status')
    return normalize_profile(core,qualifiers)[2]

def p_valid(core,qualifiers):
    return p01(core,qualifiers,configuration=VALID)

def four_arms_checked(old,new,h_items,k_items,fs,pre,t_star,*,old_config,new_config):
    """Block unavailable configurations before any IRI/I/V08/V/G1 computation.
    Valid arms retain M2's exact results; a blocked arm has no decision fields.
    """
    if any(x not in (VALID,CONFIG_PENDING) for x in (old_config,new_config)):
        raise ValueError('invalid configuration status')
    if old_config==new_config==VALID:
        return m2.four_arms(old,new,h_items,k_items,fs,pre,t_star)
    result={a:{'status':CONFIG_PENDING} for a,c in zip('ABCD',(old_config,new_config,new_config,new_config)) if c==CONFIG_PENDING}
    if old_config==new_config==CONFIG_PENDING: return result
    if len(h_items)!=6 or len(k_items)!=3 or len(pre)!=4: raise ValueError('invalid gate shape')
    h,k=m2.aggregate(h_items),m2.aggregate(k_items)
    shared=(int(h==1),int(k!=0),int(k_items[0]==-1 or k_items[2]==-1),*pre)
    def run(bounds,t):
        i=m2.quant(*bounds,t); v08=int(i!=0); v=m2.eligibility((*shared,v08))
        g=m2.decide(h,k,i,fs,v)
        assert m2.table(h,k,i,fs,v)==[g]
        return bounds,m2.number(t),i,v08,v,g
    if old_config==VALID:
        if set(old)!=set(m2.GROUPS) or any(len(g)!=4 for g in old.values()): raise ValueError('invalid old directory')
        bounds=tuple(sum(m2.W7[g]*m2.group_interval(old[g])[j] for g in m2.W7)/100 for j in (0,1))
        result['A']=run(bounds,70)
    if new_config==VALID:
        result['B']=run(m2.iri(new,m2.W7),70)
        bounds=m2.iri(new,m2.W5)
        result['C']=run(bounds,70); result['D']=run(bounds,t_star)
    return {a:result[a] for a in 'ABCD'}

def category_grade(deprived,restriction,equivalent):
    """Human findings: restriction 0 none, 1 noncore, 2 partial core, 3 full core.
    Grade 4 takes precedence; equivalent route is relevant only for core restrictions.
    Unknown facts resolve only when every consistent completion gives the same grade.
    """
    state(deprived); state(equivalent)
    if restriction is not U and (type(restriction) is not int or restriction not in range(4)):
        raise ValueError('invalid restriction category')
    grades={4 if d else r if r<2 else 2 if e else 3
            for d,r,e in product((0,1),range(4),(0,1))
            if all(x is U or x==y for x,y in zip((deprived,restriction,equivalent),(d,r,e)))}
    return next(iter(grades)) if len(grades)==1 else U

def s03(records,*,mode,k=None,values=(0,1,2,3,4)):
    if mode=='continuous':
        cap(U,k) # validate baseline even if no records
        raw=[q(x) if x is not U else U for x in records]
        if any(x is not U and x<0 for x in raw): raise ValueError('negative raw intensity')
        return cap(mean(raw),k)
    if mode=='category':
        if k is not None: raise ValueError('category must not have a continuous baseline')
        ordinal(U,values)
        return mean([ordinal(x,values) for x in records])
    raise ValueError('invalid intensity mode')

def mean(xs):
    if not xs or any(x is None for x in xs): return U
    return sum(xs,Q(0))/len(xs)

def severity(events, population, exposure, complete, *, mode="category", k=None, values=(0,1,2,3,4)):
    """Fixed-population fixture, event keys -> {object ID: (intensity raw continuous or category grade 0..4, duration)} or U.
    Only complete event ledgers permit event-based statistics. Data gaps propagate by attribute.
    Duration: per-event maximum recovery time, then event-equal mean (all durations required).
    """
    s03([],mode=mode,k=k,values=values)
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
            s03([h],mode=mode,k=k,values=values)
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
    intensity=s03([h for h,t in pairs],mode=mode,k=k,values=values)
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
    check('P01 all five complete profile fixtures',[p_valid(0,[0,0,0])]+[p_valid(1,[int(g>=i) for i in (2,3,4)]) for g in range(1,5)]==list(range(5)))
    check('P02 unknown core and ambiguous upper level',p_valid(U,[U,U,U]) is U and p_valid(1,[1,U,0]) is U)
    check('P03 logical bounds not missing-evidence penalties',p_valid(1,[0,U,U])==1 and p_valid(1,[U,U,1])==4)
    reject(lambda:p_valid(1,[0,1,0])); reject(lambda:p_valid(0,[1,0,0])); check('P04 contradictory profile inputs rejected',True)
    # Exhaustive cross-check against independent truth-table completion of the nested profile.
    legal=[(0,0,0,0,0)]+[(1,int(g>=2),int(g>=3),int(g>=4),g) for g in range(1,5)]
    n=0
    for row in product((0,1,U),repeat=4):
        possible={a[4] for a in legal if all(b is None or b==c for b,c in zip(row,a[:4]))}
        if not possible: reject(lambda row=row:p_valid(row[0],row[1:]))
        else: assert p_valid(row[0],row[1:])==(next(iter(possible)) if len(possible)==1 else U)
        n+=1
    check(f'P05 profile truth-table {n} cases',True)
    norm,trace,grade=normalize_profile(U,[U,U,1])
    check('P06 Q4 entails B/Q2/Q3 with provenance',norm==(1,1,1,1) and grade==4 and set(trace)=={'B','Q2','Q3'} and all(v['premises']=={'Q4':1} for v in trace.values()))
    check('P07 configuration pending distinct from factual U',p01(U,[],configuration=CONFIG_PENDING)==CONFIG_PENDING and p_valid(U,[U,U,U]) is U)
    check('MP01 linear anchors 0..4', [cap(i,4) for i in range(5)]==list(range(5)))
    check('MP02 saturation, fractional, unknown',cap(8,4)==4 and cap('0.3',2)==Q(3,5) and cap(U,4) is U)
    check('MP03 ratio anchors',[unit_ratio(Q(i,4)) for i in range(5)]==list(range(5)))
    check('MP04 weighted checklists',ratio([(1,1),(3,0)])==Q(1,4) and ratio([(1,0),(2,U)]) is U and ratio([]) is U)
    check('MP04b every positive-weight denominator item with U blocks score',ratio([(100,1),(Q(1,1000),U)]) is U)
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
    check('S07 continuous mean then cap; row cap negative control',severity({'a':{'x':(0,1),'y':(200,1)}},100,30,True,mode='continuous',k=100)[2]==4 and mean([cap(0,100),cap(200,100)])==2)
    check('S08 category map then object-event mean',s03([0,4],mode='category')==2 and s03([1,3],mode='category',values=(0,'0.4',1,'2.2',4))==Q('1.3'))
    check('S09 complete category anchors and partial/full alternative cases',[category_grade(0,0,U),category_grade(0,1,U),category_grade(0,2,1),category_grade(0,2,0),category_grade(1,U,U),category_grade(0,3,1),category_grade(0,3,0)]==[0,1,2,3,4,2,3,])
    check('S10 category unknown only when grade ambiguous',category_grade(0,2,U) is U and category_grade(U,2,0) is U and category_grade(0,U,0) is U and category_grade(1,U,U)==4)
    check('S11 S03 missing and zero samples',all(s03(rows,mode=mode,**args) is U for mode,args in [('continuous',{'k':100}),('category',{})] for rows in ([],[0,U])))
    for fn in (lambda:s03([-1],mode='continuous',k=100),lambda:s03([0],mode='continuous',k=0),lambda:s03([5],mode='category'),lambda:category_grade(0,4,0),lambda:s03([1],mode='category',k=100)):
        reject(fn)
    check('S12 invalid intensity config or inputs 5/5',True)
    # Full 19-variable mapping fixture. Ratios correspond to constructed human findings.
    new=dict(P=[ordinal(p_valid(1,[1,1,0]))],S=[cap(3,4),cap(1,2),Q(2),cap(3,4)],N=[unit_ratio(Q(3,4))]*2,C=[unit_ratio(Q(3,4)),ordinal(3)],R=[unit_ratio(Q(1,2))]*2,E=[4,3,3,3],F=[3,4,4,3])
    check('IT01 mapped 19-variable fixture matches M2 B/C scores',m2.iri(new,m2.W5)==(Q('69.53125'),)*2 and m2.iri(new,m2.W7)==(Q('72.1875'),)*2)
    old={g:[3]*4 for g in m2.GROUPS}
    h=[1]*6; k=[1,1,-1]; pre=[1]*4
    arms=m2.four_arms(old,new,h,k,1,pre,69)
    check('IT02 four arms independent I,V08,V,G1', [arms[a][-1] for a in 'ABCD']==['D','D','E','D'])
    # Same two atomic fact findings drive K03, legacy s1/s2 and new S01/S02.
    def from_facts(scope_known,freq_known):
        return ({**old,'S':[3 if scope_known else U,3 if freq_known else U,3,3]},
                {**new,'S':[3 if scope_known else U,2 if freq_known else U,2,3]},
                [1,1,1 if scope_known and freq_known else -1])
    expected={
        (False,False): [('69.375','76.875',-1,1,1,'D'),('67.5','75',-1,1,1,'D'),('63.671875','73.046875',-1,1,1,'D'),('63.671875','73.046875',-1,1,1,'D')],
        (False,True): [('72.1875','75.9375',1,1,1,'D'),('69.375','73.125',-1,1,1,'D'),('66.015625','70.703125',-1,1,1,'D'),('66.015625','70.703125',0,0,0,'E')],
        (True,False): [('72.1875','75.9375',1,1,1,'D'),('70.3125','74.0625',1,1,1,'D'),('67.1875','71.875',-1,1,1,'D'),('67.1875','71.875',0,0,0,'E')],
        (True,True): [('75','75',1,1,0,'A'),('72.1875','72.1875',1,1,0,'A'),('69.53125','69.53125',0,0,0,'E'),('69.53125','69.53125',0,0,0,'E')],
    }
    def full(old_scores,new_scores,k_state,t):
        return four_arms_checked(old_scores,new_scores,h,k_state,1,pre,t,old_config=VALID,new_config=VALID)
    for facts in product((False,True),repeat=2):
        o,n,ks=from_facts(*facts)
        r=full(o,n,ks,'73.046875')
        for a,(lo,hi,i,v08,v,g) in zip('ABCD',expected[facts]):
            assert r[a]==((Q(lo),Q(hi)),Q('73.046875') if a=='D' else 70,i,v08,v,g),(facts,a,r[a])
    check('IT03 shared facts across both directories; 4 cases x 4 arms x full decision tuple',True)
    oldu,newu,ku=from_facts(False,False)
    arms=full(oldu,newu,ku,'73.046875')
    wrong=full(old,newu,ku,'73.046875')
    check('IT03b stale legacy score negative control; same G1 different IRI and I',wrong['A'][0]==(75,75) and wrong['A'][2]==1 and wrong['A'][-1]==arms['A'][-1]=='D' and arms['A'][2]==-1)
    later=full(oldu,newu,ku,'73.046876')
    check('IT04 threshold one micro-point above upper bound',later['D']==((Q('63.671875'),Q('73.046875')),Q('73.046876'),0,0,0,'E') and all(arms[a]==later[a] for a in 'ABC'))
    maxed={g:[4]*n for g,n in m2.GROUPS.items()}; unknown={**maxed,'P':[U]}
    # Lower-bound pass with a valid configuration is legitimate; pending configuration cannot produce it.
    valid=four_arms_checked(old,unknown,h,[1]*3,1,pre,60,old_config=VALID,new_config=VALID)
    blocked=four_arms_checked(old,None,h,[1]*3,1,pre,60,old_config=VALID,new_config=CONFIG_PENDING)
    check('IT08 pending P01 blocks B/C/D before IRI; valid factual U can pass',valid['D']==((Q('68.75'),100),60,1,1,0,'A') and all(blocked[a]=={'status':CONFIG_PENDING} for a in 'BCD') and blocked['A']==valid['A'])
    # The blocked path need not even read an unscorable payload, or a threshold for blocked arms.
    both=four_arms_checked(None,None,h,[1]*3,1,pre,None,old_config=CONFIG_PENDING,new_config=CONFIG_PENDING)
    only_new=four_arms_checked(None,new,h,k,1,pre,69,old_config=CONFIG_PENDING,new_config=VALID)
    check('IT09 independent config eligibility; no decision for blocked arms',all(v=={'status':CONFIG_PENDING} for v in both.values()) and only_new['A']=={'status':CONFIG_PENDING} and all(only_new[a]==full(old,new,k,69)[a] for a in 'BCD'))
    reject(lambda:four_arms_checked(old,{**new,'P':[CONFIG_PENDING]},h,k,1,pre,69,old_config=VALID,new_config=VALID))
    check('IT10 pending sentinel rejected as a score',True)
    low=s03([0,4],mode='category'); high=s03([0,200],mode='continuous',k=100)
    def scored(x): return full(old,{**new,'S':[3,2,x,3]},[1]*3,70)['C']
    check('IT11 S03 ordering threshold reversal',scored(low)==((Q('69.53125'),)*2,70,0,0,0,'E') and scored(high)==((Q('71.875'),)*2,70,1,1,0,'A'))
    check('IT05 P01 sensitivity',m2.iri({**new,'P':[4]},m2.W5)[0]-m2.iri(new,m2.W5)[0]==Q('7.8125'))
    check('IT06 precise boundary',m2.decision((Q('70'),Q('70')),70)==1 and m2.decision((Q('69.99996875'),)*2,70)==0)
    check('IT07 F/E separation',m2.iri({**new,'F':[U]*4,'E':[U]*4},m2.W5)==m2.iri(new,m2.W5))
    print(f'TOTAL: {checks}/{checks} test groups PASS; constructed fixtures only.')

if __name__=='__main__': main()
