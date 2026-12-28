#!/usr/bin/env python3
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
