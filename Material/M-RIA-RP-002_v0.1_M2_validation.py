#!/usr/bin/env python3
"""RP-002 v0.1: structural and exact-arithmetic checks, not empirical validation."""
from fractions import Fraction as Q
from pathlib import Path
import re
from itertools import product

DOC = Path(__file__).with_name('M-RIA-RP-002_v0.1_M2_review.md')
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
    print('RESULT: all 12 test groups passed. CT01-CT18 are manual normative cases, not automated or empirical results.')


if __name__ == '__main__':
    main()
