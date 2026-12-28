"""M5 Round 3 synthetic operability experiment; no observed cases or human judgments."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
from fractions import Fraction
import importlib
from itertools import product
import json
from pathlib import Path
import sys
import tempfile
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / 'research/IRRM/proposals/RP-005/v0.4'
MODEL, REFERENCE = ['r1', 'r2', 'r3'], ['synthetic-ref-1', 'synthetic-ref-2', 'synthetic-ref-3']
SEED = 401
EARLY, LATE = '2026-01-01T00:10:00Z', '2026-01-01T00:20:00Z'
P_DEFINITION = {
    'B': '事先已公布的预约规则赋予申请人在原截止前一次补正权',
    'Q2': '满足 B，登记窗口未提供书面补正入口，且缺项明确属于该权利涵盖范围',
    'Q3': '满足 Q2，两个事前规定的渠道均无法完成等效补正',
    'Q4': '满足 Q3，原截止前已提交补正的申请仍因该缺项被最终排除',
}
CHECKS = {
    'N01': ['失去补正机会的机制仍未知','等效通道使用成本仍未知','提醒方式对提交时效的影响仍未知','原提交截止已记录，无待答缺口'],
    'N02': ['若入口失效则更换表单渠道','若提醒漏达则改为双通道','若延迟造成补正失败则调整时窗','既定保留期限不会因候选结果改变'],
    'C01': ['机构可改自己的入口','可监督其内部收件','可修改本机构说明模板','核实不能修改邻接机构工作流'],
    'R01': ['登记覆盖三个自有渠道','窗口覆盖拟决事项','已核实排入未受此规则影响的群体','已核实遗漏一个有需要的自有流程'],
    'R02': ['初筛明确登记隐私风险及后续核查','初筛明确登记通知资源成本及核查','明确遗漏服务切换时机风险','明确遗漏备份回退风险'],
    'E01': ['政策原件和版本可追溯','台账由两位虚拟角色留痕','规则改稿有完整文档链','暴露期表有可复算签入记录'],
    'E02': ['取得所需的渠道版本','取得事件原表','取得试验范围表','核实一个非核心附件未入归档'],
    'E03': ['目标流程与样本口径相符','观测时期相符','渠道及条件已列','核实一个单独外部渠道的样本不足'],
    'E04': ['有权复核者可核规则版本','可依流程复算一次操作','可复算分母表','核实旧版通知页没有复核路径'],
    'F01': ['有虚拟表单任务负责人','有虚拟内部合规复核角色','有虚拟数据整理负责人','核实尚未安排替补'],
    'F02': ['具备拟议匿名表单权限','具备拟议模拟日志权限','有授权内复算途径','可在已知窗口取得模拟测试表'],
    'F03': ['区分三种频道数据','用固定比较和停止规则','受控复制异常','按清单进行缺失归因'],
    'F04': ['工期已安排','测试设施已安排','非人员测试成本有模拟预算','核实没有加班测试的预留'],
}
TARGETS = {'N01':3,'N02':3,'C01':3,'R01':2,'R02':2,'E01':4,'E02':3,'E03':3,
           'E04':3,'F01':3,'F02':4,'F03':4,'F04':3}
FACT_TEXT = {
    'population': '合成时段内受规则约束的同一组织账户总量为 100，按账户去重',
    'exposure': '从观察开始到结束的完整有效暴露为 1 日',
    'complete': '固定观察日内已核销完整合成日志，不把空白当零事件',
    'ledger': '一条去重登记中的补正入口失效，涉及下表三个合成对象',
    'coverage': '事件所影响的三个独立账户对象，均在同一总体',
    'C02': '事前拟定同一入口的纸面和备用方式试验，对比原通道；若权限不清、分流过载或消息延迟则会失效，均可列比较结果与停止条件',
    'p-B': P_DEFINITION['B'],
    'p-Q2': P_DEFINITION['Q2'],
    'p-Q3': P_DEFINITION['Q3'],
    'p-Q4': '核实合成申请之后获复核，没有最终排除；所以 Q4 确认不成立而非未知',
}


def need(ok, message):
    if not ok:
        raise ValueError(message)


@contextmanager
def frozen_suite():
    need(sys.flags.optimize == 0, 'frozen engine tests require assertions')
    names = ('pilot','validate','portable_regression','irrm_engine','validate_m5','frozen_m1','frozen_m3')
    old = {n: sys.modules.pop(n) for n in names if n in sys.modules}
    before = sys.path[:]
    try:
        sys.path[:0] = [str(FROZEN), str(FROZEN / 'baseline')]
        m5 = importlib.import_module('validate_m5')
        m4 = importlib.import_module('validate')
        need(Path(m5.__file__).resolve() == FROZEN / 'validate_m5.py', 'wrong M5 fixture')
        need(Path(m4.__file__).resolve() == FROZEN / 'baseline' / 'validate.py', 'wrong M4 fixture')
        yield m5, m4
    finally:
        sys.path[:] = before
        for n in names:
            sys.modules.pop(n, None)
        sys.modules.update(old)


def write_json(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2) + '\n').encode()


def test_case(m5, m4, ident, pending):
    e = m5.E.Engine({**m4.ROLES, 'r3':['reviewer']},m4.AUTH)
    new = m4.config('new',pending=pending,threshold_star='70',
                    problem='synthetic: prospectively evaluate the complete amendment path',
                    p_conditions=P_DEFINITION,
                    checklist_definitions={k:{str(i):x for i,x in enumerate(v)} for k,v in CHECKS.items()})
    c = m4.case_for(e,new=new,profile=3,k_unknown=False)
    c['id']=ident
    c['research_scope']='SYNTHETIC ONLY: compare supplementary submission routing across an invented day'
    c['facts']['C02']['value']=4
    # Frozen template structures; replace opaque fact labels with a documented fictional dossier.
    for fid,f in c['facts'].items():
        label=FACT_TEXT.get(fid)
        for group, rows in CHECKS.items():
            if fid.startswith(group+'-'):
                label=rows[int(fid.rsplit('-',1)[1])]
                expected=int(int(fid.rsplit('-',1)[1])<TARGETS[group])
                need(f['value']==expected,'locked synthetic checklist mismatch')
        f['statement']=label or '构造记录 '+fid+'；本条件值只用于格式及计算验证'
    first=c['reviewers'][0]
    c['reviewers']=[deepcopy(first) for _ in MODEL]
    schedule=m5.assignments([ident],MODEL,SEED)[ident]
    for rr,p in zip(c['reviewers'],MODEL):
        rr['id'],rr['order'],rr['times']=p,schedule[p],[EARLY,LATE]
        if pending:
            rr['new']=None
    return e,c


def sealed_dossier(e,c,m5,m4):
    m5.E.Facts(c["facts"], c["cutoff"])  # Frozen schema rejects missing primary evidence before indexing.
    docs={}
    for fid,row in c['facts'].items():
        if row['status']=='KNOWN':
            eid=row['evidence'][0]
            need(eid not in docs,'duplicate synthetic evidence')
            docs[eid]={'mode':'人工构造原件，不是组织事实','fact_id':fid,'abstract':row['statement'],
                       'fixed_at':row['at'],'value':row['value']}
        else:
            need(not row['evidence'],'withdrawn evidence must not stay in dossier')
    manifest={i:m5.E.digest(v) for i,v in docs.items()}
    plan={k:deepcopy(c[k]) for k in ('id','organization_id','cutoff','old_config','new_config','proposer',
                  'authority','start','end','requirements','mode','operational_arm','research_scope')}
    plan.update(assignments={r['id']:r['order'] for r in c['reviewers']},evidence_manifest=manifest)
    c['plan_hash']=e.freeze_plan(plan,'locker',m4.T0)
    e.lock(c,'locker',m4.T1)
    rid,out=e.evaluate(c['id'],'r1',m4.T1)
    archive,pin=m5.E.export_archive(e)
    restored=m5.E.restore_archive(archive,pin,{**m4.ROLES,'r3':['reviewer']},m4.AUTH)
    need(restored.replay(rid)==out==e.replay(rid),'case or archive replay differs')
    return docs,manifest,rid,out,archive,pin


def mask(c, keys):
    for k in keys:
        c['facts'][k].update(status='U',value=None,evidence=[],
                             reason='构造干预：事前从本版本移除该原件',
                             supplement='未来仅在取得该事实对应记录时重新建版')


def compact(out,m5):
    arms={}
    for a,v in out['results'].items():
        if v['status']!='VALID':
            need(not (set(v)&{'bounds','I','T','V08','V','G1'}),'blocked arm has estimate')
            arms[a]={'status':v['status']}
        else:
            lo,hi=v['bounds']
            arms[a]={'status':v['status'],'lo':lo,'hi':hi,
                    **{k:v[k] for k in ('T','I','V08','V','G1','proposed_only','rule')}}
            need(v['T']=='70' and v['proposed_only'] and out['operational_arm'] is None,
                 'unauthorized threshold or operational arm')
    return arms


def negative(fn, exact):
    try:
        fn()
    except (ValueError, KeyError) as exc:
        need(exact in str(exc), 'unexpected rejection: '+str(exc))
        return True
    return False


def m5_process(m5,m4,c,run,out,archive,pin,manifest,folder,reverse=False):
    ident=c['id']; ev=sorted(manifest)[0]
    m5.write(folder/'archive.json',archive)
    order={r['id']:r['order'] for r in c['reviewers']}
    cases=[{'case_id':ident,'kind':'CONSTRUCTED','stratum':'fully-observed-constructed',
            'cluster_id':'synthetic-amendment'}]
    entry={**cases[0],'source_basis':'synthetic, not human or observed',
           'archive':'archive.json','archive_sha256':pin,'run_hash':run,
           'threshold_star_status':'UNCALIBRATED',
           'minutes_shared':{'collect':12,'form':3,'verify':5,'reconcile':3,'approval':None},
           'sessions':{}, 'reference':[], 'p01_content':[]}
    for reviewer in c['reviewers']:
        rid=reviewer['id']; assigned=order[rid]; actual=assigned[::-1] if reverse and rid==MODEL[0] else assigned
        entry['sessions'][rid]={'archive_order':assigned,'archive_times':[EARLY,LATE],
                 'submissions':{d:{'at':[EARLY,LATE][actual.index(a)],'seq':actual.index(a)+1}
                                for d,a in [('old','A'),('new','B')]},
                 'independent':True,'prior_hidden':True,'iri_hidden':True,
                 'minutes':{'config_screen':2,'old_score':6,'new_score':8},
                 'gate_pre':out['gates'], 'gate_reason':'软件合成夹具记录，非人类票'}
    for role in REFERENCE:
        entry['reference'].append({'id':role,'G1':'A','reason':'软件合成的流程拨测值，不是独立人类参照',
                                   'blind':True,'cutoff':m4.T0,'no_later_outcomes':True,
                                   'evidence_ids':[ev],'signed_at':m4.T1})
        entry['p01_content'].append({'id':role,'verdict':'DISTINGUISHABLE','reason':'合成条件标签',
                                     'blind':True,'signed_at':m4.T1})
    flow={ident:{'status':'COMPLIANT','reason':'构造流程状态', 'at':m5.UNBLIND,'missing_reviewers':[]}}
    m={'schema':'RP005-pilot-3','mode':'SYNTHETIC_TOOL_TEST','model_reviewers':MODEL,
       'reference_reviewers':REFERENCE,'seed':SEED,'enrolled':cases,'assignments':{ident:order},
       'flow':flow,'cases':[entry]}
    p={'archive_sha256':pin,'run_hash':run,'plan_hash':c['plan_hash'],
       'evidence_manifest_hash':m5.E.digest(manifest),'trust':{'roles':{**m4.ROLES,'r3':['reviewer']},'authorities':m4.AUTH},
       'seals':m5.seal(entry),'individual_seals':m5.individual_seal(entry),
       'reconcile_started_at':m5.RECONCILE,'unblind_at':m5.UNBLIND,
       'submission_log':m5.submission_seal(entry)}
    m5.pin_cost(entry,p)
    index={'allocation_hash':m5.E.digest(m5.allocation_payload(m)),'allocation_frozen_at':m4.T0,
            'flow_hash':m5.E.digest(flow),'cases':{ident:p}}
    m5.write(folder/'pilot_manifest.json',m)
    m5.write(folder/'pilot_registry.json',index)
    result=m5.analyze(m,index,folder)
    need(result==m5.analyze(m,index,folder),'M5 replay mismatch')
    failed=deepcopy(m)
    failed['cases'][0]['reference'][0]['evidence_ids']=['outside-entire-plan']
    return result,negative(lambda:m5.analyze(failed,index,folder),'reference evidence out of frozen pack')


def study(directory=None):
    variants=[]
    with frozen_suite() as (m5,m4), tempfile.TemporaryDirectory() as temp:
        root=Path(temp) if directory is None else Path(directory)
        if directory is not None:
            root.mkdir()
        positive=None
        for pop,expo,pending in product((0,1),repeat=3):
            ident=f'p{pop}-x{expo}-c{pending}'
            removed=tuple(k for k,v in [('population',pop),('exposure',expo)] if v)
            variants.append((ident,removed,bool(pending),'factorial'))
        variants += [('withheld-p01-fact',('p-Q3',),False,'specific evidence'),
                     ('withheld-e01-fact',('E01-0',),False,'specific evidence')]
        outputs=[]
        for ident,removed,pending,special in variants:
            e,c=test_case(m5,m4,'syn-round3-'+ident,pending)
            mask(c,removed)
            docs,manifest,rid,out,archive,pin=sealed_dossier(e,c,m5,m4)
            if ident=='p0-x0-c0':
                positive=e,c,docs,manifest,rid,out,archive,pin
            if directory is not None:
                p=root/ident
                p.mkdir()
                m5.write(p/'archive.json',archive)
                m5.write(p/'evidence.json',docs)
                m5.write(p/'outcome.json',out)
            scores={k:v['score'] for k,v in sorted(out['measurements'].get('new',{}).get('r1',{}).items())}
            outputs.append({'id':ident,'kind':special,'missing_source_ids':sorted('EV-'+k for k in removed),
                     'pending_configuration':pending,'new_scores':scores or None,
                     'new_missing':sorted(k for k,v in scores.items() if v is None) if scores else None,
                     'H':out['H'],'K':out['K'],'FS':out['FS'],'arms':compact(out,m5),
                     'evidence_document_count':len(docs),
                     'evidence_manifest_sha256':m5.E.digest(manifest),
                     'archive_sha256':pin,'run_sha256':rid,'archive_replay':True})
        need(positive is not None,'missing positive case')
        e,c,docs,manifest,rid,out,archive,pin=positive
        for name in ('m5_complete','m5_recorded_reversal'):
            (root/name).mkdir()
        bundle,missing_reference=m5_process(m5,m4,c,rid,out,archive,pin,manifest,root/'m5_complete')
        reversed_,_=m5_process(m5,m4,c,rid,out,archive,pin,manifest,root/'m5_recorded_reversal',reverse=True)
        altered=deepcopy(archive)
        altered['audit'][-1]['body']['H']=-1
        incomplete,ic=test_case(m5,m4,'syn-round3-improper',False)
        ic['facts']['population']['evidence']=[]
        controls={'tampered_archive_rejected':negative(lambda:m5.E.restore_archive(altered,pin,
                       {**m4.ROLES,'r3':['reviewer']},m4.AUTH),'archive digest mismatch'),
                  'out_of_pack_reference_rejected':missing_reference,
                  'known_fact_without_evidence_rejected':negative(lambda:sealed_dossier(incomplete,ic,m5,m4),
                       'known fact needs evidence/value'),
                  'trial_issuance_rejected':negative(lambda:e.issue_other(rid,'A','issuer',m4.T1),
                       'not an authorized simulation arm')}
        need(all(controls.values()),'negative control unexpectedly accepted')
        interaction=[]
        by_id={v['id']:v for v in outputs}
        for p in (0,1):
            for arm in 'ABCD':
                widths={}
                for pop,ex in product((0,1),repeat=2):
                    value=by_id[f'p{pop}-x{ex}-c{p}']['arms'][arm]
                    widths[(pop,ex)]=(Fraction(value['hi'])-Fraction(value['lo'])) if value['status']=='VALID' else None
                w0,wp,wx,wpx=(widths[k] for k in ((0,0),(1,0),(0,1),(1,1)))
                ds=lambda x: str(x) if x is not None else None
                interaction.append({'pending_configuration':bool(p),'arm':arm,
                    'widths_complete_population_exposure_both':[ds(w) for w in (w0,wp,wx,wpx)],
                    'population_delta':ds(wp-w0) if w0 is not None else None,
                    'exposure_delta':ds(wx-w0) if w0 is not None else None,
                    'joint_interaction':ds(wpx-wp-wx+w0) if w0 is not None else None})
        return {'mode':'SYNTHETIC_R3_NOT_EMPIRICAL','human_reviews':0,'formal_decisions':0,
                'real_enrollments':0,'variants':outputs,'interval_width_factorial':interaction,
                'negative_controls':controls,'synthetic_m5':{'complete_case_count':bundle['case_count'],
                    'eligibility':bundle['case_details'][0]['main_eligible'],'D_status':bundle['D_status'],
                    'normal_order_status':bundle['case_details'][0]['order_status'],
                    'recorded_reversal_count':sum(v=='ORDER_DEVIATION' for v in reversed_['case_details'][0]['order_status'].values()),
                    'manifest_sha256':bundle['manifest_sha256'],'registry_sha256':bundle['registry_sha256']},
                'positive_evidence_manifest_sha256':m5.E.digest(manifest),
                'positive_original_count':len(docs)}


def inspect_public_matrix(indicators, candidate_set):
    """Score-free structural reconciliation of the fixed public convenience sample."""
    with frozen_suite() as (m5, _):
        frozen_ids = set(m5.E.NEW_IDS)
    need(indicators['mode']=='REVIEW_NO_SCORE' and indicators['version']=='RP003 v0.2',
         'public matrix cannot inject measures or a different scope')
    fields={'id','name','definition','operation','public','restricted','minimum_fields','prevalence_evidence',
            'cost_repeatability','suitability','unknown_and_effect','frozen_locator'}
    rows=indicators['rows']
    need(len(rows)==len(frozen_ids) and {r['id'] for r in rows}==frozen_ids
            and all(set(r)==fields and all(isinstance(v,str) and v.strip() for v in r.values()) for r in rows),
            '19 frozen indicators and complete measurement descriptions are required')
    need(candidate_set['mode']=='PUBLIC_EXISTING_CANDIDATE_MATRIX_NO_SCORES','public screening only')
    need(set(candidate_set['code_legend'])==set('PAIN'),'evidence role vocabulary changed')
    cases=candidate_set['rows']
    fixed={'L01','L02','L03','L04','L05','N01','N02','N03','N04'}
    need(len(cases)==len(fixed) and {r['id'] for r in cases}==fixed,'fixed candidate denominator changed')
    all_codes=Counter()
    by_scope=Counter()
    by_indicator={k:Counter() for k in sorted(frozen_ids)}
    out_case={}
    case_fields={'id','title','scope_class','decision_unit','evidence_anchor','interpretive_notes',
                 'source_urls','indicator_availability','gates'}
    expected_gate={'theory_fit':'UNKNOWN_TARGET_PERMISSION_AND_SCOPE',
                   'quantification_inputs':'NOT_SUFFICIENT_FOR_COMPLETE_COMPARISON',
                   'configuration':'NO_APPROVED_INDEPENDENT_TEST_CONFIGURATION',
                   'subject_permission':'NO_REGISTERED_PERMISSION',
                   'experiment':'NO_REAL_BLIND_PANEL_OR_INDEPENDENT_SEAL','four_arm_admitted':False}
    checked_gates=Counter()
    for c in cases:
        need(set(c)==case_fields,'public case cannot include real scores or assessor records')
        need(c['scope_class'] in {'SYSTEM_STRESS_ONLY','LOCAL_CASE_WITHIN_LARGER_NETWORK'},'scope class')
        by_scope[c['scope_class']]+=1
        need(all(isinstance(c[k],str) and c[k].strip() for k in ('title','decision_unit','evidence_anchor','interpretive_notes')),
             'case unit, evidence limitations and scope needed')
        need(isinstance(c['source_urls'],list) and c['source_urls'],'need public primary source')
        for u in c['source_urls']:
            v=urlsplit(u)
            need(v.scheme=='https' and v.hostname and not v.username and not v.password,
                 'public links may not contain credentials')
        need(c['gates']==expected_gate and c['gates']['four_arm_admitted'] is False,
             'no organizational permission, reviewer or calculated admission in public matrix')
        checked_gates.update(f'{k}={v}' for k,v in c['gates'].items())
        m=c['indicator_availability']
        need(set(m)==frozen_ids and all(isinstance(v,str) and len(v)==1 and v in 'PAIN' for v in m.values()),
             'exact 19 public evidence classifications per fixed case')
        all_codes.update(m.values())
        for k,v in m.items():
            by_indicator[k][v]+=1
        out_case[c['id']]=dict(Counter(m.values()))
    return {'mode':'PUBLIC_LOCATABILITY_ONLY_NO_REAL_SCORES',
            'candidate_n':len(cases),'indicator_n':len(frozen_ids),'screened_cells':sum(all_codes.values()),
            'availability_counts':{k:all_codes[k] for k in 'PAIN'},
            'by_observed_scope':dict(by_scope),'by_case':out_case,
            'by_indicator':{k:{v:g[v] for v in 'PAIN'} for k,g in by_indicator.items()},
            'gate_counts':dict(checked_gates),'real_four_arm_eligible':0,
            'independent_factor_effect_estimates':None,'public_score':None}


def read_json(p):
    def strict(pairs):
        result={}
        for k,v in pairs:
            need(k not in result,'duplicate JSON key')
            result[k]=v
        return result
    need(p.stat().st_size<=1000000,'public input too large')
    return json.loads(p.read_text(encoding='utf-8'),object_pairs_hook=strict)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    modes=p.add_mutually_exclusive_group()
    modes.add_argument('--artifacts',type=Path,help='optional new directory, generated synthetic raw evidence')
    modes.add_argument('--matrix',nargs=2,type=Path,metavar=('INDICATORS','CANDIDATES'),help='exact 19×9 public evidence reconciliation')
    a=p.parse_args()
    result=inspect_public_matrix(*(read_json(x) for x in a.matrix)) if a.matrix else study(a.artifacts)
    sys.stdout.buffer.write(write_json(result))


if __name__=='__main__':
    main()
