"""Prospective A0/A1 work functions, not invoked during candidate preparation.
A future effective runner must invoke only after independently authenticated
admission, immutable input lock, resource reservation and containment.
No CLI or self-issued permission. No real data or network.
"""
from fractions import Fraction
from itertools import combinations
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

TARGET_SHA='fda08abf48b0e1cf6649c656d365da42ee6b98f480081c557070889f51a95017'

def target():
    p=Path(__file__).resolve().parent.parent/'v0.2'/'protocol_check.py'
    if sha256(p.read_bytes()).hexdigest()!=TARGET_SHA: raise ValueError('target drift')
    spec=spec_from_file_location('irrm_v02_numeric',p); mod=module_from_spec(spec); spec.loader.exec_module(mod)
    return mod

def row_result(row, fn, *, expected_invalid=False, encode=lambda x:x):
    """One scheduled row is retained even if its implementation raises.
    Process termination/BaseException remains a batch-level incomplete run.
    """
    try:
        actual=encode(fn())
        if expected_invalid: actual='UNEXPECTED_ACCEPT'
        return {**row,'actual':actual,'exception_type':None,'passed':actual==row['expected']}
    except Exception as exc:
        rejected=expected_invalid and isinstance(exc,ValueError)
        return {**row,'actual':'REJECT' if rejected else 'ERROR',
                'exception_type':type(exc).__name__,'passed':rejected}


def matrix_summary(rows, denominator):
    return {'denominator':denominator,'rows':rows,
            'complete':len(rows)==denominator,
            'mismatches':sum(not r['passed'] for r in rows)+abs(denominator-len(rows))}


def a0_matrix():
    m=target(); correct=['CORRECT']*20; unresolved=['REFERENCE_UNRESOLVED']*20
    bad=[('missing',20,correct[:-1],19),('extra',20,correct+['WRONG'],20),('unknown',20,['GUESSED']+correct[1:],20),('N_below',19,correct[:19],19),('negative_reference',20,correct,-1),('reference_below_correct',20,correct,19),('reference_above_resolvable',20,unresolved,1),('boolean_N',True,correct,20),('boolean_reference',20,unresolved,False)]
    rows=[]
    for label,N,o,r in bad:
        rows.append(row_result({'id':'A0-'+label,'expected':'REJECT'},lambda:m.finite_frame_numeric(N,o,r),expected_invalid=True))
    good=[('all_unresolved',unresolved,0,20),('mixed',['CORRECT']*17+['WRONG','ABSTAIN','REFERENCE_UNRESOLVED'],19,3),('complete_correct',correct,20,0)]
    for label,o,r,k in good:
        def encode(result):
            ok=(result['n']==20 and result['failures']==k and result['randomization_verified'] is False and result['fixed_potential_outcomes_verified'] is False and result['row_reference_binding_verified'] is False and result['scientific_admission']=='NOT_ASSESSED' and result['science_gate']=='NOT_ASSESSED')
            return 'MATCH' if ok else 'MISMATCH'
        rows.append(row_result({'id':'A0-'+label,'expected':'MATCH'},lambda:m.finite_frame_numeric(20,o,r),encode=encode))
    return {'kind':'A0_CONSTRUCTED_ONLY',**matrix_summary(rows,12),'science_admission':'NOT_ASSESSED'}

def a1_matrix():
    m=target(); tails=[]; inversions=[]
    for N in range(1,10):
        for n in range(1,N+1):
            draws=list(combinations(range(N),n))
            for k in range(n+1):
                eligible=[]
                for K in range(N+1):
                    expected=Fraction(sum(sum(i<K for i in draw)<=k for draw in draws),len(draws))
                    if expected>=Fraction(1,20): eligible.append(K)
                    tails.append(row_result({'id':f'A1-tail-{N}-{n}-{K}-{k}','N':N,'K':K,'n':n,'k':k,'expected':str(expected)},lambda:m.lower_tail(N,K,n,k),encode=lambda x:str(x) if isinstance(x,Fraction) else 'INVALID_TYPE'))
                expected=max(eligible)
                inversions.append(row_result({'id':f'A1-inversion-{N}-{n}-{k}','N':N,'n':n,'k':k,'expected':expected},lambda:m.upper_failure_count(N,n,k),encode=lambda x:x if type(x) is int else 'INVALID_TYPE'))
    tail=matrix_summary(tails,1650); inv=matrix_summary(inversions,210)
    return {'kind':'A1_FINITE_ENUMERATION_ONLY','tail_denominator':1650,'inversion_denominator':210,'tail_rows':tails,'inversion_rows':inversions,'complete':tail['complete'] and inv['complete'],'mismatches':tail['mismatches']+inv['mismatches'],'science_admission':'NOT_ASSESSED'}
