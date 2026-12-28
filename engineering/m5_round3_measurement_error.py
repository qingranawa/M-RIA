"""Deterministic constructed measurement-error sensitivity on frozen M4/M5; no real ratings."""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

try:
    from . import m5_round3 as r3
except ImportError:
    import m5_round3 as r3

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / 'research/IRRM/stages/M5/M5-Round3'
DEFAULT_OUT = PACK / '测量误差实验'

def _source_docs(case):
    docs={}
    for fid,row in case['facts'].items():
        if row['status']=='KNOWN':
            eid=row['evidence'][0]
            docs[eid]={'mode':'虚构原始证据；不是现实组织记录','fact_id':fid,
                       'source_statement':row['statement'],'source_value':row['value'],
                       'fixed_at':row['at']}
    return docs

def _evaluate(e,m5,m4,c,docs,folder):
    m5.E.Facts(c['facts'],c['cutoff'])
    manifest={i:m5.E.digest(v) for i,v in docs.items()}
    plan={k:deepcopy(c[k]) for k in ('id','organization_id','cutoff','old_config','new_config','proposer',
         'authority','start','end','requirements','mode','operational_arm','research_scope')}
    plan.update(assignments={rr['id']:rr['order'] for rr in c['reviewers']},evidence_manifest=manifest)
    # Use the unchanged frozen archive/lock/evaluate path.
    c['plan_hash']=e.freeze_plan(plan,'locker',m4.T0)
    e.lock(c,'locker',m4.T1)
    rid,out=e.evaluate(c['id'],'r1',m4.T1)
    archive,pin=m5.E.export_archive(e)
    restored=m5.E.restore_archive(archive,pin,{**m4.ROLES,'r3':['reviewer']},m4.AUTH)
    if restored.replay(rid)!=out or e.replay(rid)!=out:
        raise AssertionError('frozen archive replay mismatch')
    folder.mkdir(parents=True,exist_ok=False)
    m5.write(folder/'case_input.json',c)
    m5.write(folder/'evidence.json',docs)
    m5.write(folder/'archive.json',archive)
    m5.write(folder/'outcome.json',out)
    return out, {'case_id':c['id'],'run_sha256':rid,'archive_sha256':pin,
                 'evidence_manifest_sha256':m5.E.digest(manifest),
                 'p01_score':out['measurements']['new']['r1']['P01']['score'],
                 'arms':r3.compact(out,m5)}

def run(out=DEFAULT_OUT):
    out=Path(out)
    if out.exists(): raise FileExistsError(out)
    with r3.frozen_suite() as (m5,m4):
        out.mkdir(parents=True)
        normal_engine,normal_case=r3.test_case(m5,m4,'synthetic-m5r3-measurement-baseline',False)
        normal_docs=_source_docs(normal_case)
        base_out,base=_evaluate(normal_engine,m5,m4,normal_case,normal_docs,out/'baseline')
        # Preserve the accurate source evidence (Q3=1) while passing one erroneous annotation (Q3=0).
        error_engine,source_case=r3.test_case(m5,m4,'synthetic-m5r3-measurement-error',False)
        docs=_source_docs(source_case)
        error_case=deepcopy(source_case)
        before=error_case['facts']['p-Q3']['value']
        if before!=1:
            raise AssertionError('constructed source precondition changed')
        error_case['facts']['p-Q3']['value']=0
        error_case['facts']['p-Q3']['reason']='受控构造：把原件支持的成立事实误标为不成立；原件未改'
        changed=[]
        for fid in source_case['facts']:
            left=source_case['facts'][fid]; right=error_case['facts'][fid]
            if (left['status'],left['value'],left['evidence']) != (right['status'],right['value'],right['evidence']):
                changed.append(fid)
        if changed!=['p-Q3']:
            raise AssertionError(f'unplanned fact edits: {changed!r}')
        error_out,err=_evaluate(error_engine,m5,m4,error_case,docs,out/'misclassified-p-q3')
        result={'mode':'SYNTHETIC_SINGLE_MEASUREMENT_ERROR_NO_REAL_CASES',
          'frozen_engine':'RP-004 v0.3 / RP-005 v0.4 local frozen source',
          'candidate_weights_and_threshold_changed':False,'threshold':'70','D_status':'UNCALIBRATED_SENSITIVITY_ONLY',
          'changed_input':{'fact_id':'p-Q3','source_value':before,'engine_annotation_value':0,
            'source_statement':docs['EV-p-Q3']['source_statement'],
            'injection':'单字段错误标注；保留虚构原件文字和值，未改配置/权重/阈值。'},
          'baseline':base,'misclassified':err,
          'p01_score_delta':int(err['p01_score'])-int(base['p01_score']),
          'arm_transitions':{a:{'before':base['arms'][a]['G1'],'after':err['arms'][a]['G1'],
              'before_value':base['arms'][a]['lo'],'after_value':err['arms'][a]['lo'],
              'before_status':base['arms'][a]['status'],'after_status':err['arms'][a]['status']} for a in 'ABCD'},
          'interpretation':'构造单次误标使 P01 从 3 降到 2。固定 70 下，A 不变；B/C/D 从构造 A 变构造 E。D 未校准。该结果只证明此合成输入对该误差敏感，不估计真实误差频率/方向，也不证明真人会犯同类错误。',
          'formal_decisions':0,'human_reviews':0,'real_enrollments':0}
        m5.write(out/'运行结果.json',result)
        return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=DEFAULT_OUT)
    args=parser.parse_args()
    print(json.dumps(run(args.out),ensure_ascii=False,indent=2))

if __name__=='__main__': main()
