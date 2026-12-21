"""M5 Round 4 deterministic measurement-error experiment; constructed only."""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import random
import re
import sys
import tempfile
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

try:
    from . import m5_round3 as r3
except ImportError:
    import m5_round3 as r3

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / 'modules/IRRM/research/M5-Round4'
PROTOCOL = PACK / 'protocol.lock.json'
INDICATORS = ('P01','S01','S02','S03','S04','N01','N02','C01','C02','R01','R02',
              'E01','E02','E03','E04','F01','F02','F03','F04')
CHECKLIST = ('N01','N02','C01','R01','R02','E01','E02','E03','E04','F01','F02','F03','F04')
GROUPS = {'P':('P01',),'S':('S01','S02','S03','S04'),'N':('N01','N02'),
          'C':('C01','C02'),'R':('R01','R02'),'E':('E01','E02','E03','E04'),
          'F':('F01','F02','F03','F04')}
LEGACY = tuple(f'{g}{i:02}' for g in 'PSNCREF' for i in range(1,5))
CAT = {0:(0,0,0),1:(0,1,1),2:(0,2,1),3:(0,2,0),4:(1,2,0)}
PROFILES = {0:(0,0,0,0),1:(1,0,0,0),2:(1,1,0,0),3:(1,1,1,0),4:(1,1,1,1)}
PROFILE_FACT = {1:'p-B',2:'p-Q2',3:'p-Q3',4:'p-Q4'}
SEED = 40404
MODE = 'SYNTHETIC_M5_R4_NO_EMPIRICAL_CASES'
FREEZE_PATHS = {
    'M1_RP001_Rev3':'proposals/RP-005/v0.4/baseline/baseline/M-RIA-RP-001_Rev.3_G1_review.md',
    'M2_RP002_v0.2':'proposals/RP-005/v0.4/baseline/baseline/M-RIA-RP-002_v0.2_M2_review.md',
    'M3_RP003_v0.2':'proposals/RP-005/v0.4/baseline/baseline/M-RIA-RP-003_v0.2_M3_review.md',
    'M4_RP004_v0.3':'proposals/RP-005/v0.4/baseline/M-RIA-RP-004_v0.3_M4_review.md',
    'M5_RP005_v0.4':'proposals/RP-005/v0.4/M-RIA-RP-005_v0.4_M5_review.md',
    'M4_engine':'proposals/RP-005/v0.4/baseline/irrm_engine.py',
    'M4_constructed_fixture':'proposals/RP-005/v0.4/baseline/validate.py',
    'M2_frozen_reference':'proposals/RP-005/v0.4/baseline/baseline/M-RIA-RP-002_v0.2_M2_validation.py',
    'M5_validator':'proposals/RP-005/v0.4/validate_m5.py',
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify_freeze_refs(protocol):
    expected=protocol.get('freeze_refs_sha256',{})
    if set(expected) != set(FREEZE_PATHS):
        raise AssertionError('pre-registration frozen reference key set mismatch')
    observed={key:sha((ROOT/path).read_bytes()) for key,path in FREEZE_PATHS.items()}
    if observed != expected:
        mismatches={key:{'expected':expected[key],'observed':observed[key]}
                    for key in expected if expected[key] != observed.get(key)}
        raise AssertionError('frozen references changed: '+json.dumps(mismatches,sort_keys=True))
    return observed


def json_bytes(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2,
                       separators=(',', ': '), default=_json_default) + '\n').encode('utf-8')


def _json_default(value):
    if isinstance(value, Fraction):
        return fraction_text(value)
    raise TypeError(type(value).__name__)


def fraction(value) -> Fraction:
    if value is None:
        raise ValueError('cannot parse Unknown as a rational')
    if isinstance(value, Fraction):
        return value
    if isinstance(value, bool):
        raise ValueError('boolean is not numeric')
    return Fraction(str(value))


def fraction_text(value) -> str:
    value = fraction(value)
    return str(value.numerator) if value.denominator == 1 else f'{value.numerator}/{value.denominator}'


def fact(c, ident, value, statement=None):
    row = c['facts'].get(ident)
    if row is None:
        row = {'status':'KNOWN','value':value,'reviewer':'r1','statement':statement or f'Round 4 虚构事实 {ident}',
               'at':'2026-01-01T00:00:00Z','evidence':['EV-'+ident],'reason':None,'supplement':None}
        c['facts'][ident] = row
    else:
        row.update(status='KNOWN',value=value,reason=None,supplement=None)
        if not row.get('evidence'):
            row['evidence'] = ['EV-'+ident]
        if statement:
            row['statement'] = statement
    return row


def unknown(c, ident, why='预登记的构造缺失处理'):
    c['facts'][ident].update(status='U',value=None,evidence=[],reason=why,
                             supplement='取得该 fact 对应记录后重新建版')


def evidence_docs(c):
    docs = {}
    for fid, row in c['facts'].items():
        if row['status'] != 'KNOWN':
            continue
        if len(row['evidence']) != 1:
            raise ValueError(f'constructed fact does not have one evidence ID: {fid}')
        eid = row['evidence'][0]
        if eid in docs:
            raise ValueError(f'duplicate constructed evidence ID: {eid}')
        docs[eid] = {'mode':'人工构造原件；不是现实组织记录','fact_id':fid,
                     'abstract':row['statement'],'fixed_at':row['at'],'value':row['value']}
    return docs


def set_category_level(c, obj: str, level: int):
    d, r, e = CAT[level]
    for name, value in ((f'd{obj}',d),(f'r{obj}',r),(f'e{obj}',e)):
        fact(c,name,value,statement=f'虚构对象 {obj} 的类别事实；构造等级 {level}')


def set_coverage_objects(c, count: int, level: int, *, duration_lead=True):
    objects = {}
    for i in range(count):
        s = str(i)
        set_category_level(c,s,level)
        duration = fraction(level)
        if duration_lead and i > 0:
            duration = max(Fraction(0), duration - Fraction(1,2))
        fact(c,'t'+s,fraction_text(duration),statement=f'虚构对象 {s} 的记录恢复时长（小时）')
        # Category-mode configuration ignores h*, but the source record remains preserved.
        fact(c,'h'+s,0,statement=f'虚构对象 {s} 的备用连续强度记录；当前类别配置不使用')
        objects[s] = {'deprived':{'fact':'d'+s,'requires':[]},
                      'restriction':{'fact':'r'+s,'requires':[]},
                      'equivalent':{'fact':'e'+s,'requires':[]},
                      'intensity':{'fact':'h'+s,'requires':[]},
                      'duration':{'fact':'t'+s,'requires':[]}}
    c['facts']['coverage']['value'] = objects


def build_uniform(m5, m4, ident: str, level: int):
    if level not in (1,2,3,4):
        raise ValueError('uniform profile level must be 1..4')
    e, c = r3.test_case(m5,m4,ident,False)
    profile = PROFILES[level]
    for label, value in zip(('B','Q2','Q3','Q4'),profile):
        fact(c,'p-'+label,value,statement=f'虚构 P01 嵌套条件 {label}={value}')
    fact(c,'C02',level,statement=f'虚构 C02 直接等级 {level}')
    for ident2 in CHECKLIST:
        for i in range(4):
            fact(c,f'{ident2}-{i}',int(i<level),
                 statement=f'虚构 {ident2} 清单条件 {i}={int(i<level)}')
    for old in LEGACY:
        fact(c,'old-'+old,level,statement=f'虚构旧目录原始子项 {old}={level}')
    fact(c,'population',100,statement='虚构固定总体为100个对象')
    fact(c,'exposure',fraction_text(Fraction(2,level)),statement='虚构完整观察期；单位日')
    set_coverage_objects(c,level,level)
    c['facts']['ledger']['value'] = {'event1':{'fact':'coverage','requires':[]}}
    return e,c


def build_threshold(m5, m4, key: str):
    e,c = r3.test_case(m5,m4,'m5r4-'+key,False)
    target, side = key.split('-')[1], key.split('-')[2]
    if target == 'A':
        delta = {'below':Fraction(-1,800),'center':Fraction(0),'above':Fraction(1,800)}[side]
        value = Fraction(14,5) + delta
        for old in LEGACY:
            fact(c,'old-'+old,fraction_text(value),statement=f'虚构旧目录原始输入 {old}={fraction_text(value)}')
    elif target == 'B':
        fact(c,'population',300,statement='虚构固定总体记录为300个对象')
        exposure = {'below':Fraction(20,3),'center':Fraction(6),'above':Fraction(60,11)}[side]
        fact(c,'exposure',fraction_text(exposure),statement=f'虚构暴露窗口为 {fraction_text(exposure)} 日')
    elif target == 'CD':
        fact(c,'population',100,statement='虚构固定总体记录为100个对象')
        exposure = {'below':Fraction(25,13),'center':Fraction(15,8),'above':Fraction(75,41)}[side]
        fact(c,'exposure',fraction_text(exposure),statement=f'虚构暴露窗口为 {fraction_text(exposure)} 日')
    else:
        raise ValueError('unknown threshold target')
    # Make the event maximum duration unique so the preregistered S04 error is observable.
    fact(c,'t0','3',statement='虚构对象0恢复时长3小时（唯一最大值）')
    fact(c,'t1','5/2',statement='虚构对象1恢复时长2.5小时')
    fact(c,'t2','2',statement='虚构对象2恢复时长2小时')
    return e,c


def baseline_keys():
    return [('uniform-1',1),('uniform-2',2),('uniform-3',3),('uniform-4',4)] + [
        (f'thr-{target}-{side}',None)
        for target in ('A','B','CD') for side in ('below','center','above')]


def set_id(c, ident):
    c['id'] = ident
    return c


def seal_and_evaluate(e,c,m5,m4,docs):
    m5.E.Facts(c['facts'],c['cutoff'])
    manifest = {eid:m5.E.digest(doc) for eid,doc in docs.items()}
    plan = {k:deepcopy(c[k]) for k in ('id','organization_id','cutoff','old_config','new_config','proposer',
        'authority','start','end','requirements','mode','operational_arm','research_scope')}
    plan.update(assignments={rr['id']:rr['order'] for rr in c['reviewers']},evidence_manifest=manifest)
    c['plan_hash'] = e.freeze_plan(plan,'locker',m4.T0)
    e.lock(c,'locker',m4.T1)
    rid,out = e.evaluate(c['id'],'r1',m4.T1)
    archive,pin = m5.E.export_archive(e)
    restored = m5.E.restore_archive(archive,pin,{**m4.ROLES,'r3':['reviewer']},m4.AUTH)
    if restored.replay(rid) != out or e.replay(rid) != out:
        raise AssertionError(f'archive replay mismatch for {c["id"]}')
    return rid,out,archive,pin,manifest


def score_map(out):
    new=out.get('measurements',{}).get('new',{}).get('r1')
    if new is None:
        return {ident:None for ident in INDICATORS}
    return {ident:new[ident]['score'] for ident in INDICATORS}


def group_sqs(scores):
    result = {}
    for group, ids in GROUPS.items():
        vals = [scores[i] for i in ids]
        if any(v is None for v in vals):
            result[group] = None
        else:
            result[group] = fraction_text(sum((fraction(v) for v in vals),Fraction(0))*25/len(vals))
    return result


def compact_arms(out,m5):
    return r3.compact(out,m5)


def record_run(archive_root, folder, ident, c, docs, out, rid, archive, pin, manifest):
    folder.mkdir(parents=True,exist_ok=False)
    pack = {'schema':'mria-m5-r4-raw-case-pack-v1','case_input':c,'evidence':docs,
            'evidence_manifest':manifest,'archive':archive,'archive_sha256':pin,'outcome':out,
            'run_sha256':rid,'mode':MODE}
    raw = json_bytes(pack)
    zipped = gzip.compress(raw,compresslevel=9,mtime=0)
    (folder/(ident+'.json.gz')).write_bytes(zipped)
    return {'file':str((folder/(ident+'.json.gz')).relative_to(archive_root)),
            'sha256':sha(zipped),'uncompressed_sha256':sha(raw),'bytes':len(zipped)}


def create_case_run(root, relpath, e,c,m5,m4,docs):
    rid,out,archive,pin,manifest = seal_and_evaluate(e,c,m5,m4,docs)
    file = record_run(root,root/relpath/c['id'],c['id'],c,docs,out,rid,archive,pin,manifest)
    return {'case_id':c['id'],'run_sha256':rid,'archive_sha256':pin,
            'outcome_sha256':sha(json_bytes(out)),'input_sha256':sha(json_bytes(c)),
            'evidence_sha256':sha(json_bytes(docs)),'pack':file,
            'sqs':{k:fraction_text(v) if v is not None else None for k,v in score_map(out).items()},
            'group_sqs':group_sqs(score_map(out)),'arms':compact_arms(out,m5),
            'gates':{'H':out['gates']['H'],'K':out['gates']['K'],'FS':out['gates']['FS']},
            'raw_case':c,'evidence':docs,'outcome':out,'archive':archive}


def fact_id_for(c, indicator):
    new = c['reviewers'][0]['new']
    if indicator == 'P01': return new['P01']['Q3' if c['facts']['p-Q4']['value'] != 1 else 'Q4']['fact']
    if indicator == 'S01': return new['severity']['population']['fact']
    if indicator == 'S02': return new['severity']['exposure']['fact']
    if indicator == 'S03':
        ref = next(iter(c['facts']['coverage']['value'].values()))
        return ref['restriction']['fact']
    if indicator == 'S04':
        ref = next(iter(c['facts']['coverage']['value'].values()))
        return ref['duration']['fact']
    if indicator == 'C02': return new['C02']['fact']
    if indicator in CHECKLIST: return new[indicator]['0']['fact']
    raise ValueError(indicator)


def nested_grade(c):
    vals = tuple(c['facts']['p-'+x]['value'] for x in ('B','Q2','Q3','Q4'))
    try:
        return next(g for g,p in PROFILES.items() if p == vals)
    except StopIteration as exc:
        raise ValueError('pre-registration attempted an inconsistent P01 profile') from exc


def category_grade_from_fact(c, rec):
    vals = [c['facts'][rec[k]['fact']]['value'] for k in ('deprived','restriction','equivalent')]
    d,r,e = vals
    return 4 if d else r if r < 2 else 2 if e else 3


def mutate_directional(c, indicator, direction):
    changed=[]
    if indicator == 'P01':
        level=nested_grade(c)
        goal=level+1 if direction=='up' else level-1
        if goal not in PROFILES:
            return {'status':'NOT_APPLICABLE','reason':'P01 nested boundary has no legal adjacent level'}
        field=PROFILE_FACT[goal if direction=='up' else level]
        c['facts'][field]['value']=1 if direction=='up' else 0
        changed=[field]
        detail={'field':field,'from':0 if direction=='up' else 1,'to':1 if direction=='up' else 0,
                'legal_profile_from':level,'legal_profile_to':goal}
    elif indicator in CHECKLIST:
        vals=c['reviewers'][0]['new'][indicator]
        candidates=[]
        for key,ref in vals.items():
            fid=ref['fact']; value=c['facts'][fid]['value']
            if value == (0 if direction=='up' else 1): candidates.append((key,fid,value))
        if not candidates:
            return {'status':'NOT_APPLICABLE','reason':'all four binary conditions at the requested boundary'}
        key,fid,before=candidates[0]
        c['facts'][fid]['value']=1-before; changed=[fid]
        detail={'field':fid,'checklist_key':key,'from':before,'to':1-before}
    elif indicator == 'C02':
        fid=c['reviewers'][0]['new']['C02']['fact']; before=c['facts'][fid]['value']
        after=before+1 if direction=='up' else before-1
        if after not in range(5):
            return {'status':'NOT_APPLICABLE','reason':'C02 is at a legal 0–4 boundary'}
        c['facts'][fid]['value']=after; changed=[fid]; detail={'field':fid,'from':before,'to':after}
    elif indicator == 'S01':
        fid=c['reviewers'][0]['new']['severity']['population']['fact']; before=c['facts'][fid]['value']
        after=before-1 if direction=='up' else before+1
        objects=len(c['facts']['coverage']['value'])
        if after <= objects:
            return {'status':'NOT_APPLICABLE','reason':'population denominator cannot remain positive and contain all objects'}
        c['facts'][fid]['value']=after; changed=[fid]; detail={'field':fid,'from':before,'to':after,'unit':'account'}
    elif indicator == 'S02':
        fid=c['reviewers'][0]['new']['severity']['exposure']['fact']; before=fraction(c['facts'][fid]['value'])
        after=before*Fraction(9,10) if direction=='up' else before*Fraction(11,10)
        c['facts'][fid]['value']=fraction_text(after); changed=[fid]
        detail={'field':fid,'from':fraction_text(before),'to':fraction_text(after),'unit':'exposure window'}
    elif indicator == 'S03':
        objects=c['facts']['coverage']['value']; obj=next(iter(objects)); rec=objects[obj]
        level=category_grade_from_fact(c,rec)
        if direction=='down':
            if level==0: return {'status':'NOT_APPLICABLE','reason':'S03 category at lower boundary'}
            if level==1: name,target='restriction',0
            elif level==2: name,target='restriction',1
            elif level==3: name,target='equivalent',1
            else: name,target='deprived',0
        else:
            if level==4: return {'status':'NOT_APPLICABLE','reason':'S03 category at upper boundary'}
            if level==0: name,target='restriction',1
            elif level==1: name,target='restriction',2
            elif level==2: name,target='equivalent',0
            else: name,target='deprived',1
        fid=rec[name]['fact']; before=c['facts'][fid]['value']; c['facts'][fid]['value']=target
        changed=[fid]; detail={'field':fid,'object':obj,'category_from':level,'source_field':name,
                               'from':before,'to':target,'direction':direction}
    elif indicator == 'S04':
        rec=next(iter(c['facts']['coverage']['value'].values()))
        fid=rec['duration']['fact']; before=fraction(c['facts'][fid]['value'])
        after=before+Fraction(1,4) if direction=='up' else before-Fraction(1,4)
        if after < 0:
            return {'status':'NOT_APPLICABLE','reason':'duration cannot be negative'}
        c['facts'][fid]['value']=fraction_text(after); changed=[fid]
        detail={'field':fid,'from':fraction_text(before),'to':fraction_text(after),'unit':'hour'}
    else:
        raise ValueError('unhandled candidate indicator '+indicator)
    return {'status':'READY','changed_facts':changed,'detail':detail}


def mutate_unknown(c, indicator):
    if indicator == 'P01':
        level=nested_grade(c)
        if level==4:
            return {'status':'NOT_APPLICABLE','reason':'Q4 entails the complete nested profile; one unknown field is resolved by frozen logic'}
        fid=PROFILE_FACT[level+1]
    else:
        fid=fact_id_for(c,indicator)
    if indicator == 'S03':
        rec=next(iter(c['facts']['coverage']['value'].values()))
        level=category_grade_from_fact(c,rec)
        if level==4:
            fid=rec['deprived']['fact']
    unknown(c,fid,'Round 4 预登记的证据缺失/Unknown 处理；不是零分或测量误差')
    return {'status':'READY','changed_facts':[fid],'detail':{'field':fid,'to':'U'}}


def mutate_link(c, indicator, docs):
    fid=fact_id_for(c,indicator)
    source='EV-'+fid
    if source not in docs:
        raise ValueError('source evidence absent for link test')
    wrong='EV-R4-MISLINK-'+indicator
    docs[wrong]={'mode':'人工构造錯关联证据；不是现实记录','fact_id':'different-fact',
                 'abstract':f'为 {indicator} 构造的异项原件，预登记的错关联负控',
                 'fixed_at':'2026-01-01T00:00:00Z','value':'unrelated'}
    c['facts'][fid]['evidence']=[wrong]
    return {'status':'READY','changed_facts':[fid],
            'detail':{'field':fid,'from_evidence':source,'to_evidence':wrong,'value_unchanged':True}}


def measurements(out):
    raw=score_map(out)
    return {k:fraction_text(v) if v is not None else None for k,v in raw.items()}


def delta(before, after):
    if before is None or after is None:
        return None
    return fraction_text(fraction(after)-fraction(before))


def arm_delta(base, after):
    rows={}
    for arm in 'ABCD':
        b,a=base['arms'][arm],after['arms'][arm]
        if b['status']!='VALID' or a['status']!='VALID':
            rows[arm]={'status':'NOT_PAIRED_VALID'}; continue
        rows[arm]={'status':'VALID','lower':delta(b['lo'],a['lo']),'upper':delta(b['hi'],a['hi']),
                   'relative_lower':None if fraction(b['lo'])==0 else
                       fraction_text((fraction(a['lo'])-fraction(b['lo']))/fraction(b['lo'])),
                   'relative_upper':None if fraction(b['hi'])==0 else
                       fraction_text((fraction(a['hi'])-fraction(b['hi']))/fraction(b['hi'])),
                   'threshold':b['T'],'base_distance':fraction_text(abs(fraction(b['lo'])-fraction(b['T'])))
                       if b['lo']==b['hi'] else None,
                   'threshold_crossed':(fraction(b['lo'])<fraction(b['T'])<=fraction(a['lo']) or
                                        fraction(a['lo'])<fraction(b['T'])<=fraction(b['lo']))
                       if a['lo']==a['hi'] and b['lo']==b['hi'] else False,
                   'I_changed':b['I']!=a['I'],'V08_changed':b['V08']!=a['V08'],
                   'V_changed':b['V']!=a['V'],'G1_changed':b['G1']!=a['G1'],
                   'G1_from':b['G1'],'G1_to':a['G1'],'rule_from':b['rule'],'rule_to':a['rule']}
    return rows


def _safe_case(c):
    return deepcopy(c)


def base_spec(m5,m4,key):
    if key.startswith('uniform-'):
        return build_uniform(m5,m4,'m5r4-'+key,int(key.split('-')[1]))
    return build_threshold(m5,m4,key)


def run_one_trial(outroot,m5,m4,base_key,base_run,kind,indicator,mutation,case_id):
    if mutation['status'] != 'READY':
        return {'trial_id':case_id,'baseline_key':base_key,'kind':kind,'indicator':indicator,
                'status':mutation['status'],'reason':mutation.get('reason')}
    e,c=base_spec(m5,m4,base_key); set_id(c,case_id)
    docs=evidence_docs(c)
    c0=deepcopy(c)
    # Reapply the declared operation to the retained source evidence case.
    if kind=='directional': injection=mutate_directional(c,indicator,mutation['direction'])
    elif kind=='unknown': injection=mutate_unknown(c,indicator)
    elif kind=='evidence_link': injection=mutate_link(c,indicator,docs)
    else: raise ValueError(kind)
    if injection['status'] != 'READY':
        return {'trial_id':case_id,'baseline_key':base_key,'kind':kind,'indicator':indicator,
                'status':injection['status'],'reason':injection.get('reason')}
    # U records cannot keep source evidence in the available manifest; mislabels and
    # mislinks retain the original source item so the annotation can be audited.
    if kind=='unknown':
        used={eid for row in c['facts'].values() if row['status']=='KNOWN' for eid in row['evidence']}
        docs={eid:doc for eid,doc in docs.items() if eid in used}
    try:
        rid,out,archive,pin,manifest=seal_and_evaluate(e,c,m5,m4,docs)
    except (ValueError,KeyError,TypeError) as exc:
        if kind!='evidence_link':
            raise
        packfolder=outroot/'controls'/'link-rejected'
        packfolder.mkdir(parents=True,exist_ok=True)
        rejection={'case_id':case_id,'kind':kind,'indicator':indicator,
                   'error_type':type(exc).__name__,'message':str(exc)}
        payload={'schema':'mria-m5-r4-rejected-link-pack-v1','case_input':c,
                 'evidence':docs,'output':None,'archive':None,'rejection':rejection}
        raw=json_bytes(payload); zipped=gzip.compress(raw,compresslevel=9,mtime=0)
        rel=Path('controls/link-rejected')/(case_id+'.json.gz')
        (outroot/rel).write_bytes(zipped)
        return {'trial_id':case_id,'baseline_key':base_key,'kind':kind,'indicator':indicator,
                'status':'REJECTED','error_type':type(exc).__name__,'reason':str(exc),
                'pack':{'file':rel.as_posix(),'sha256':sha(zipped),'bytes':len(zipped)}}
    after={'case_id':c['id'],'arms':compact_arms(out,m5),'sqs':measurements(out),
           'group_sqs':group_sqs(score_map(out))}
    base={'case_id':base_run['case_id'],'arms':base_run['arms'],'sqs':base_run['sqs'],
          'group_sqs':base_run['group_sqs']}
    all_changed=[]
    for fid in sorted(set(c0['facts'])|set(c['facts'])):
        l,r=c0['facts'].get(fid),c['facts'].get(fid)
        if l!=r: all_changed.append(fid)
    expected=injection.get('changed_facts',[])
    if kind=='evidence_link':
        changed_values=[f for f in all_changed if c0['facts'][f]['value']!=c['facts'][f]['value'] or
                        c0['facts'][f]['status']!=c['facts'][f]['status']]
        if changed_values:
            raise AssertionError('link-only intervention changed a measured value')
    elif set(all_changed)!=set(expected):
        raise AssertionError(f'{case_id} changed fields {all_changed}; expected {expected}')
    pack=record_run(outroot,outroot/'packs'/case_id,case_id,c,docs,out,rid,archive,pin,manifest)
    row={'trial_id':case_id,'baseline_key':base_key,'kind':kind,'indicator':indicator,
         'direction':mutation.get('direction'),'status':'VALID','injection':injection['detail'],
         'changed_facts':all_changed,'only_authorized_fields_changed':True,
         'source_evidence_preserved':True,'run_sha256':rid,
         'archive_sha256':pin,'outcome_sha256':sha(json_bytes(out)),'pack':pack,
         'before_sqs':base_run['sqs'].get(indicator),'after_sqs':after['sqs'].get(indicator),
         'indicator_delta':delta(base_run['sqs'].get(indicator),after['sqs'].get(indicator)),
         'arm_delta':arm_delta(base,after),'after_arms':after['arms'],
         'unknown_width':{a:fraction_text(fraction(x['hi'])-fraction(x['lo']))
                          for a,x in after['arms'].items() if x.get('status')=='VALID'}}
    return row


def write_json_file(path,value):
    Path(path).write_bytes(json_bytes(value))


def write_utf8_file(path,text):
    Path(path).write_bytes(text.encode('utf-8'))


def _arm_score(out,arm):
    v=out['results'][arm]
    if v['status']!='VALID': return None
    if v['bounds'][0] != v['bounds'][1]: return None
    return fraction(v['bounds'][0])


def make_base_case_runs(root,m5,m4):
    rows={}
    for key,level in baseline_keys():
        e,c=base_spec(m5,m4,key)
        c['id']='base-'+key
        docs=evidence_docs(c)
        run=create_case_run(root,'packs',e,c,m5,m4,docs)
        run.pop('raw_case');run.pop('evidence');run.pop('outcome');run.pop('archive')
        rows[key]=run
    # Precision preconditions are fail-closed: keep any mismatch as a study failure.
    expected={'thr-A-below':('A',Fraction(70)-Fraction(1,32)),
              'thr-A-center':('A',Fraction(70)),
              'thr-A-above':('A',Fraction(70)+Fraction(1,32)),
              'thr-B-below':('B',Fraction(70)-Fraction(1,32)),
              'thr-B-center':('B',Fraction(70)),
              'thr-B-above':('B',Fraction(70)+Fraction(1,32)),
              'thr-CD-below':('C',Fraction(70)-Fraction(1,32)),
              'thr-CD-center':('C',Fraction(70)),
              'thr-CD-above':('C',Fraction(70)+Fraction(1,32))}
    for key,(arm,want) in expected.items():
        packpath=root/rows[key]['pack']['file']
        pack=json.loads(gzip.decompress(packpath.read_bytes()))
        got=_arm_score(pack['outcome'],arm)
        if got != want:
            raise AssertionError(f'preregistered threshold target failed: {key} {arm}: {got} != {want}')
    return rows


def run_gate_controls(root,m5,m4):
    rows=[]
    variants=('H-negative','H-unknown','K-negative','K-unknown','FS-negative')
    for label in variants:
        e,c=r3.test_case(m5,m4,'m5r4-gate-'+label,False)
        c['id']='gate-'+label
        if label=='H-negative': c['facts']['H0']['value']=0
        elif label=='H-unknown': unknown(c,'H0','独立 G1 控制的构造未知')
        elif label=='K-negative': c['facts']['K0']['value']=0
        elif label=='K-unknown': unknown(c,'K2','独立 G1 控制的构造未知')
        else: c['facts']['FS1']['value']=0
        docs=evidence_docs(c)
        run=create_case_run(root,'controls/gates',e,c,m5,m4,docs)
        rows.append({'control':label,'case_id':run['case_id'],'arms':run['arms'],
                     'gates':run['gates'],'archive_sha256':run['archive_sha256'],
                     'pack':run['pack']})
    return rows


def run_pending_control(root,m5,m4):
    e=m5.E.Engine({**m4.ROLES,'r3':['reviewer']},m4.AUTH)
    new=m4.config('new',pending=True,threshold_star='70',
                  problem='synthetic configuration-pending control',
                  p_conditions=r3.P_DEFINITION,
                  checklist_definitions={k:{str(i):v for i,v in enumerate(r3.CHECKS[k])} for k in r3.CHECKS})
    c=m4.case_for(e,new=new,profile=3,k_unknown=False)
    c['id']='control-config-pending'
    docs=evidence_docs(c)
    run=create_case_run(root,'controls/config',e,c,m5,m4,docs)
    return {'case_id':run['case_id'],'new_config_status':new['status'],
            'arms':run['arms'],'archive_sha256':run['archive_sha256'],'pack':run['pack']}


def run_invalid_control(root,m5,m4):
    e,c=build_uniform(m5,m4,'invalid-grade',2)
    c['id']='control-invalid-grade'
    c['facts']['C02']['value']=5
    docs=evidence_docs(c)
    result={'case_id':c['id'],'status':'REJECTED','error_type':None,'message':None,
            'raw_input_sha256':sha(json_bytes(c)),'evidence_sha256':sha(json_bytes(docs)),
            'reason':'C02 越过冻结的 0–4 原始等级范围；不是误差运行'}
    try:
        seal_and_evaluate(e,c,m5,m4,docs)
    except (ValueError,KeyError,TypeError) as exc:
        result['error_type']=type(exc).__name__; result['message']=str(exc)
        (root/'controls').mkdir(parents=True,exist_ok=True)
        (root/'controls'/'invalid-input.json.gz').write_bytes(gzip.compress(json_bytes({'case_input':c,'evidence':docs,'output':None,'rejection':result}),mtime=0))
        result['pack']={'file':'controls/invalid-input.json.gz',
                        'sha256':sha((root/'controls'/'invalid-input.json.gz').read_bytes())}
        return result
    raise AssertionError('illegal C02 input unexpectedly accepted')


def run_joint(root,m5,m4,base_runs):
    rows=[]
    # Same-direction and exact offset of equally weighted S01/S02 contributions.
    for kind,exposure in (('same-direction','2'),('opposite-offset','2/3')):
        e,c=build_uniform(m5,m4,'m5r4-joint-s-'+kind,2); c['id']='joint-'+kind
        c['facts']['population']['value']=200
        c['facts']['exposure']['value']=exposure
        docs=evidence_docs(c)
        r=create_case_run(root,'packs',e,c,m5,m4,docs)
        rows.append({'experiment':kind,'components':{'S01':'down one score point',
                     'S02':'down one point' if kind=='same-direction' else 'up one point'},
                     'baseline_key':'uniform-2','arms':r['arms'],'sqs':r['sqs'],
                     'archive_sha256':r['archive_sha256'],'pack':r['pack']})
    # E/F increments partly offset P/N decreases in IRI7; IRI5 excludes E/F.
    e,c=build_uniform(m5,m4,'m5r4-joint-cross-directory',2);c['id']='joint-cross-directory'
    c['facts']['p-Q2']['value']=0
    c['facts']['N01-0']['value']=0
    for metric in ('E01','E02','E03','F01','F02','F03'):
        c['facts'][metric+'-2']['value']=1
    docs=evidence_docs(c);r=create_case_run(root,'packs',e,c,m5,m4,docs)
    rows.append({'experiment':'IRI7 partial offset versus IRI5','components':
                 {'decreases':['P01','N01'],'increases':['E01','E02','E03','F01','F02','F03']},
                 'baseline_key':'uniform-2','arms':r['arms'],'sqs':r['sqs'],
                 'archive_sha256':r['archive_sha256'],'pack':r['pack']})
    # Shared source-link error: an excluded duplicate row becomes a distinct event object.
    e,c=build_uniform(m5,m4,'m5r4-joint-shared-base',2);c['id']='joint-shared-coverage-base'
    fact(c,'t2','3',statement='虚构重复账行记录3小时；基线去重后不属于唯一对象')
    docs=evidence_docs(c);base=create_case_run(root,'packs',e,c,m5,m4,docs)
    # First factor: incorrect object ID association in coverage. Second: independent +1/4-hour S04 error.
    e1,c1=build_uniform(m5,m4,'m5r4-joint-shared-a',2);c1['id']='joint-shared-A'
    fact(c1,'t2','3',statement='虚构重复账行记录3小时；误当作独立对象')
    c1['facts']['coverage']['value']['2']=deepcopy(c1['facts']['coverage']['value']['0'])
    c1['facts']['coverage']['value']['2']['duration']={'fact':'t2','requires':[]}
    docs1=evidence_docs(c1);ra=create_case_run(root,'packs',e1,c1,m5,m4,docs1)
    e2,c2=build_uniform(m5,m4,'m5r4-joint-shared-b',2);c2['id']='joint-shared-B'
    c2['facts']['t0']['value']='9/4'
    docs2=evidence_docs(c2);rb=create_case_run(root,'packs',e2,c2,m5,m4,docs2)
    e3,c3=build_uniform(m5,m4,'m5r4-joint-shared-ab',2);c3['id']='joint-shared-AB'
    fact(c3,'t2','3',statement='虚构重复账行记录3小时；误当作独立对象')
    c3['facts']['coverage']['value']['2']=deepcopy(c3['facts']['coverage']['value']['0'])
    c3['facts']['coverage']['value']['2']['duration']={'fact':'t2','requires':[]}
    c3['facts']['t0']['value']='9/4'
    docs3=evidence_docs(c3);rab=create_case_run(root,'packs',e3,c3,m5,m4,docs3)
    shared={'experiment':'shared coverage × S04 maximum interaction','baseline':base,'A':ra,'B':rb,'AB':rab,
            'interaction':{},'common_source_error':'coverage 误把重复对象账行关联为独立对象，影响对象数与 event maximum 时长'}
    for arm in 'ABCD':
        if all(x['arms'][arm]['status']=='VALID' for x in (base,ra,rb,rab)):
            b,a,bv,ab=[fraction(x['arms'][arm]['lo']) for x in (base,ra,rb,rab)]
            shared['interaction'][arm]=fraction_text(ab-a-bv+b)
    rows.append(shared)
    # One measurement error plus one Unknown, kept outside complete-case flip denominators.
    e,c=build_threshold(m5,m4,'thr-CD-center');c['id']='joint-error-plus-unknown'
    c['facts']['N01-0']['value']=0
    unknown(c,'exposure','联合构造试验：测量误差与证据缺失同时出现')
    docs=evidence_docs(c);r=create_case_run(root,'packs',e,c,m5,m4,docs)
    rows.append({'experiment':'measurement error plus Unknown','baseline_key':'thr-CD-center',
                 'components':['N01 one binary condition misclassified','S02 exposure Unknown'],
                 'arms':r['arms'],'sqs':r['sqs'],'archive_sha256':r['archive_sha256'],'pack':r['pack']})
    # Two independent errors in both mutation orders must yield identical complete input and replay.
    finals=[]; order_reviewers=None
    for order in (('N01','F01'),('F01','N01')):
        e,c=build_uniform(m5,m4,'m5r4-order-same',2);c['id']='joint-order-'+''.join(order)
        if order_reviewers is None:
            order_reviewers=deepcopy(c['reviewers'])
        else:
            c['reviewers']=deepcopy(order_reviewers)
        for metric in order:
            ref=c['reviewers'][0]['new'][metric]
            fid=next(v['fact'] for v in ref.values() if c['facts'][v['fact']]['value']==1)
            c['facts'][fid]['value']=0
        docs=evidence_docs(c);r=create_case_run(root,'packs',e,c,m5,m4,docs)
        finals.append(r)
    if finals[0]['input_sha256'] != finals[1]['input_sha256'] or finals[0]['outcome_sha256'] != finals[1]['outcome_sha256']:
        # IDs are order-labeled, so compare case data with only IDs normalized.
        def norm(packref):
            pack=json.loads(gzip.decompress((root/packref['pack']['file']).read_bytes()))
            pack['case_input']['id']='normalized'; pack['case_input'].pop('plan_hash',None)
            return json_bytes({'facts':pack['case_input']['facts'],'reviewers':pack['case_input']['reviewers'],
                               'outcome':pack['outcome']['measurements'],'arms':pack['outcome']['results']})
        if norm(finals[0]) != norm(finals[1]): raise AssertionError('error order changed final result')
    rows.append({'experiment':'independent error order','orders':['N01→F01','F01→N01'],
                 'same_normalized_final_input_and_results':True,'runs':finals})
    return rows


def full_study(out: Path):
    out=Path(out)
    if out.exists(): raise FileExistsError(out)
    out.mkdir(parents=True)
    (out/'packs').mkdir()
    (out/'controls').mkdir()
    with r3.frozen_suite() as (m5,m4):
        protocol=json.loads(PROTOCOL.read_text(encoding='utf-8'))
        if sha((PACK/'预登记方案.md').read_bytes()) != protocol['document_sha256']:
            raise ValueError('pre-registration bytes changed after lock')
        verify_freeze_refs(protocol)
        base=make_base_case_runs(out,m5,m4)
        trials=[]; seq=0
        order=[(key,kind,indicator,direction)
               for key,_ in baseline_keys()
               for indicator in INDICATORS
               for kind,direction in [('directional','down'),('directional','up'),('unknown',None)]]
        # The seed controls execution order only; all slots and their definitions are fixed above.
        random.Random(SEED).shuffle(order)
        for key,kind,indicator,direction in order:
            seq+=1; trialid=f'T{seq:04d}'
            e0,c0=base_spec(m5,m4,key)
            c0['id']='probe-'+key
            mutation=(mutate_directional(c0,indicator,direction) if kind=='directional'
                      else mutate_unknown(c0,indicator))
            if mutation['status'] != 'READY':
                trials.append({'trial_id':trialid,'baseline_key':key,'kind':kind,'indicator':indicator,
                               'direction':direction,'status':'NOT_APPLICABLE','reason':mutation.get('reason')})
                continue
            # The probe is discarded. A fresh registered case is used by the actual runner below.
            mutation['direction']=direction
            trials.append(run_one_trial(out,m5,m4,key,base[key],kind,indicator,mutation,
                                        trialid+'-'+kind+'-'+indicator+'-'+str(direction or 'U')))
        link_trials=[]
        for indicator in INDICATORS:
            seq+=1; key='thr-CD-center'; trialid=f'T{seq:04d}'
            e,c=base_spec(m5,m4,key);c['id']='probe-link-'+indicator
            docs=evidence_docs(c);mutation=mutate_link(c,indicator,docs)
            mutation['direction']=None
            row=run_one_trial(out,m5,m4,key,base[key],'evidence_link',indicator,mutation,
                              trialid+'-link-'+indicator)
            link_trials.append(row)
        gates=run_gate_controls(out,m5,m4)
        pending=run_pending_control(out,m5,m4)
        invalid=run_invalid_control(out,m5,m4)
        joint=run_joint(out,m5,m4,base)
    result={'schema':'mria-m5-r4-results-v1','mode':MODE,'preregistration':protocol,
            'base_commit':'0af40aaee0331eae11a476d436b50812f5a8a9cf','protocol_commit':'d149aa36f5272b7695009152acb2cba616ad33a5',
            'generator_sha256':sha(Path(__file__).read_bytes()),
            'seed':SEED,'random_sampling':False,'candidate_weights_and_thresholds_changed':False,
            'real_cases':0,'human_reviews':0,'formal_decisions':0,'M5E_started':False,
            'D_status':'UNCALIBRATED_DIAGNOSTIC_ONLY','baseline_runs':base,'single_factor_trials':trials,
            'evidence_link_trials':link_trials,'G1_controls':gates,'CONFIG_PENDING_control':pending,
            'illegal_input_control':invalid,'joint_experiments':joint}
    result['counts']={'baseline':len(base),'directional_slots':sum(x['kind']=='directional' for x in trials),
        'directional_valid':sum(x['kind']=='directional' and x['status']=='VALID' for x in trials),
        'directional_not_applicable':sum(x['kind']=='directional' and x['status']=='NOT_APPLICABLE' for x in trials),
        'unknown_slots':sum(x['kind']=='unknown' for x in trials),
        'unknown_valid':sum(x['kind']=='unknown' and x['status']=='VALID' for x in trials),
        'unknown_not_applicable':sum(x['kind']=='unknown' and x['status']=='NOT_APPLICABLE' for x in trials),
        'evidence_link_attempts':len(link_trials),
        'evidence_link_accepted':sum(x['status']=='VALID' for x in link_trials),
        'evidence_link_rejected':sum(x['status'] not in ('VALID','NOT_APPLICABLE') for x in link_trials),
        'G1_controls':len(gates),'joint_experiments':len(joint)}
    result['run_digest']=sha(json_bytes({'baselines':base,'single_factor_trials':trials,
                                         'evidence_link_trials':link_trials,'G1_controls':gates,
                                         'pending':pending,'invalid':invalid,'joint':joint}))
    write_json_file(out/'results.json',result)
    make_deliverables(out,result)
    return result


def read_pack(root,row):
    return json.loads(gzip.decompress((root/row['pack']['file']).read_bytes()))


def verify_result_contract(result):
    for key,base in result['baseline_runs'].items():
        if base['arms']['C'] != base['arms']['D']:
            raise AssertionError('C/D diagnostic equality changed at '+key)
    for row in result['single_factor_trials']:
        if row.get('status')!='VALID' or row.get('kind')!='directional':
            continue
        base=result['baseline_runs'][row['baseline_key']]
        for arm,change in row['arm_delta'].items():
            b,a=base['arms'][arm],row['after_arms'][arm]
            if b.get('status')!='VALID' or a.get('status')!='VALID':
                if change.get('threshold_crossed'):
                    raise AssertionError('non-valid pair marked as numeric threshold crossing '+row['trial_id'])
                continue
            point=b['lo']==b['hi'] and a['lo']==a['hi']
            expected=(fraction(b['lo'])<fraction(b['T'])<=fraction(a['lo']) or
                      fraction(a['lo'])<fraction(a['T'])<=fraction(b['lo'])) if point else False
            if change['threshold_crossed'] != expected:
                raise AssertionError('threshold flag disagrees with point-value crossing '+row['trial_id'])
            if change['I_changed'] != expected:
                raise AssertionError('I state disagrees with point-value threshold crossing '+row['trial_id'])
        if row['after_arms']['C'] != row['after_arms']['D']:
            raise AssertionError('C/D diagnostic equality changed after '+row['trial_id'])
        if row['arm_delta']['A'].get('status')=='VALID' and (
                fraction(row['arm_delta']['A']['lower'])!=0 or fraction(row['arm_delta']['A']['upper'])!=0):
            raise AssertionError('new-directory mutation altered A old-directory score '+row['trial_id'])
        if not row.get('only_authorized_fields_changed') or len(row.get('changed_facts',[])) != 1:
            raise AssertionError('single-factor trial changed more than its registered fact '+row['trial_id'])
    for row in result['evidence_link_trials']:
        base=result['baseline_runs'][row['baseline_key']]
        if row.get('status')=='VALID' and row['after_arms'] != base['arms']:
            raise AssertionError('evidence-only intervention changed a score '+row['trial_id'])


def check_run(root: Path):
    root=Path(root); result=json.loads((root/'results.json').read_text(encoding='utf-8'))
    protocol=json.loads(PROTOCOL.read_text(encoding='utf-8'))
    verify_freeze_refs(protocol)
    if result['preregistration']['document_sha256'] != protocol['document_sha256']:
        raise AssertionError('result protocol lock mismatch')
    if result['preregistration'].get('freeze_refs_sha256') != protocol['freeze_refs_sha256']:
        raise AssertionError('result frozen reference lock mismatch')
    if result['seed'] != protocol['rng_seed'] or result['candidate_weights_and_thresholds_changed']:
        raise AssertionError('result changed registered seed or frozen scoring configuration')
    if result.get('generator_sha256') != sha(Path(__file__).read_bytes()):
        raise AssertionError('result generator source digest mismatch')
    counts=result['counts']
    if counts['baseline'] != 13 or counts['directional_slots'] != 13*19*2 or counts['unknown_slots'] != 13*19:
        raise AssertionError('registered trial denominator mismatch')
    verify_result_contract(result)
    refs={}
    def collect(value):
        if isinstance(value,dict):
            item=value.get('pack')
            if isinstance(item,dict) and item.get('file') and item.get('sha256'):
                refs[item['file']]=item['sha256']
            for child in value.values(): collect(child)
        elif isinstance(value,list):
            for child in value: collect(child)
    collect(result)
    files=[]
    with r3.frozen_suite() as (m5,m4):
        for relpath,expected_pack_sha in sorted(refs.items()):
            path=root/relpath
            raw=path.read_bytes()
            if sha(raw) != expected_pack_sha:
                raise AssertionError('case pack digest mismatch '+relpath)
            pack=json.loads(gzip.decompress(raw))
            if pack.get('mode') not in (None,MODE):
                raise AssertionError('archive not marked synthetic '+relpath)
            if not pack.get('archive') or not pack.get('archive_sha256') or not pack.get('run_sha256'):
                continue
            if m5.E.digest(pack['archive']) != pack['archive_sha256']:
                raise AssertionError('case archive digest mismatch '+relpath)
            restored=m5.E.restore_archive(pack['archive'],pack['archive_sha256'],
                {**m4.ROLES,'r3':['reviewer']},m4.AUTH)
            if restored.replay(pack['run_sha256']) != pack['outcome']:
                raise AssertionError('replay mismatch '+relpath)
            files.append((relpath,expected_pack_sha))
    if result['D_status'] != 'UNCALIBRATED_DIAGNOSTIC_ONLY' or result['M5E_started']:
        raise AssertionError('research boundary violation')
    derived=['analysis.json','指标单因素矩阵.csv','Round4主报告与限制.md',
        '19项指标单因素敏感性矩阵.md','测量风险与控制建议.md','四臂稳健性比较.md',
        '阈值附近裁定稳定性.md','联合误差实验报告.md','M5-E测量质量控制补充建议.md','限制与后续路线.md',
        '图表/四臂指标敏感性热图.svg','图表/阈值距离与翻转.svg','图表/G1转移矩阵.svg',
        '图表/四臂IRI变化分布.svg','图表/联合误差交互.svg']
    with tempfile.TemporaryDirectory(prefix='mria-r4-render-check-') as temp:
        make_deliverables(Path(temp),result)
        for relpath in derived:
            if (Path(temp)/relpath).read_bytes() != (root/relpath).read_bytes():
                raise AssertionError('derived report/chart mismatch: '+relpath)
    return {'pass':True,'verified_packs':len(files),'referenced_packs':len(refs),'registered_counts':counts,
            'derived_files_verified':len(derived),'result_sha256':sha((root/'results.json').read_bytes()),'mode':MODE}


def _fmt(v):
    return 'NA' if v is None else str(v)


def make_sensitivity_rows(result):
    rows=[]
    for r in result['single_factor_trials']:
        if r.get('kind')!='directional' or r.get('status')!='VALID': continue
        for arm,change in r['arm_delta'].items():
            if change.get('status')!='VALID': continue
            rows.append({'trial_id':r['trial_id'],'baseline_key':r['baseline_key'],'indicator':r['indicator'],
                'direction':r['direction'],'arm':arm,'SQS_before':r['before_sqs'],'SQS_after':r['after_sqs'],
                'SQS_delta':r['indicator_delta'],'IRI_lower_delta':change['lower'],'IRI_upper_delta':change['upper'],
                'IRI_lower_relative_delta':change['relative_lower'],'IRI_upper_relative_delta':change['relative_upper'],
                'threshold_distance':change['base_distance'],'threshold_crossed':change['threshold_crossed'],
                'I_changed':change['I_changed'],'V08_changed':change['V08_changed'],'V_changed':change['V_changed'],
                'G1_before':change['G1_from'],'G1_after':change['G1_to'],'rule_before':change['rule_from'],
                'rule_after':change['rule_to']})
    return rows


def _svg_text(x,y,txt,size=12,fill='#202124',anchor='middle'):
    txt=str(txt).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-family="Arial, sans-serif">{txt}</text>'


def chart_heatmap(outroot,result):
    rows=make_sensitivity_rows(result)
    vals={(i,a):[] for i in INDICATORS for a in 'ABCD'}
    for r in rows:
        d=max(abs(fraction(r['IRI_lower_delta'])),abs(fraction(r['IRI_upper_delta'])))
        vals[(r['indicator'],r['arm'])].append(d)
    maxima={(i,a):max(v,default=Fraction(0)) for (i,a),v in vals.items()}
    mx=max(maxima.values(),default=Fraction(1)) or Fraction(1)
    w,h=970,590;left,top=116,70;cw,ch=155,24
    s=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
       '<rect width="100%" height="100%" fill="white"/>',_svg_text(w/2,28,'19项候选指标：构造有效单因素误差下四臂最大 |ΔIRI|',16),
       _svg_text(w/2,50,'按预登记误差幅度与13个基线；不是现实风险概率',11,'#5f6368')]
    for j,a in enumerate('ABCD'): s.append(_svg_text(left+j*cw+cw/2,top-12,a,13))
    for i,ident in enumerate(INDICATORS):
        y=top+i*ch; s.append(_svg_text(left-12,y+16,ident,11,'#202124','end'))
        for j,a in enumerate('ABCD'):
            v=maxima[(ident,a)]; rate=float(v/mx); red=int(245-85*rate); green=int(249-155*rate); blue=int(255-205*rate)
            x=left+j*cw; s.append(f'<rect x="{x}" y="{y}" width="{cw-4}" height="{ch-2}" fill="rgb({red},{green},{blue})" stroke="#fff"/>')
            s.append(_svg_text(x+(cw-4)/2,y+15,fraction_text(v),10,'#111'))
    s.append(_svg_text(w/2,h-12,'颜色/格内为该构造网格的最大绝对下界或上界变化；A对新目录变体预计为0',10,'#5f6368'))
    s.append('</svg>')
    (outroot/'图表').mkdir(exist_ok=True)
    write_utf8_file(outroot/'图表'/'四臂指标敏感性热图.svg','\n'.join(s))


def chart_threshold(outroot,result):
    rows=make_sensitivity_rows(result)
    w,h=960,540; left,top=80,80; pw,ph=820,350
    s=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
       '<rect width="100%" height="100%" fill="white"/>',
       _svg_text(w/2,28,'基线距70分阈值的距离与构造裁定翻转',16),
       _svg_text(w/2,50,'每点为一次有效成对单因素试验；y=1表示I翻转，不含Unknown/pending/拒绝',11,'#5f6368')]
    for yval,label in ((0,'未翻转'),(1,'翻转')):
        y=top+ph-yval*ph;s.append(f'<line x1="{left}" y1="{y}" x2="{left+pw}" y2="{y}" stroke="#d9dde3"/>');s.append(_svg_text(left-10,y+4,label,10,'#555','end'))
    # Exact distances are shown on a linear scale from 0 to 30 points; no fitted probability curve.
    for d in (0,1,5,10,20,30):
        x=left+pw*d/30;s.append(f'<line x1="{x}" y1="{top}" x2="{x}" y2="{top+ph}" stroke="#eef0f2"/>');s.append(_svg_text(x,top+ph+20,str(d),10))
    colors={'A':'#777777','B':'#1967d2','C':'#188038','D':'#c5221f'}
    for r in rows:
        try: d=float(fraction(r['threshold_distance']))
        except Exception: continue
        flip=1 if r['I_changed'] else 0
        x=left+pw*min(30,d)/30;y=top+ph-flip*ph
        # Small deterministic jitter separates coincident constructed observations.
        jitter=(int(hashlib.sha256(r['trial_id'].encode()).hexdigest()[:4],16)%31)-15
        y=max(top,min(top+ph,y+jitter))
        s.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="2.6" fill="{colors[r["arm"]]}" opacity="0.58"/>')
    for j,a in enumerate('ABCD'):
        x=left+80+j*80;s.append(f'<circle cx="{x}" cy="{h-35}" r="5" fill="{colors[a]}"/>');s.append(_svg_text(x+12,h-31,a,11,'#202124','start'))
    s.append(_svg_text(w/2,h-8,'基线 |IRI−70|（分；截于30）',11,'#202124'))
    s.append('</svg>')
    write_utf8_file(outroot/'图表'/'阈值距离与翻转.svg','\n'.join(s))


def chart_transitions(outroot,result):
    rows=make_sensitivity_rows(result); decisions='ABCDE';w,h=960,500
    s=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
       '<rect width="100%" height="100%" fill="white"/>',_svg_text(w/2,28,'单因素误差后的 G1 拟建议转移矩阵',16),
       _svg_text(w/2,49,'分母为每臂有效完整数值误差配对；构造样本描述',11,'#5f6368')]
    x0,y0=45,86; cell=35
    for ai,arm in enumerate('ABCD'):
        tx=x0+ai*225
        s.append(_svg_text(tx+80,y0-12,'臂 '+arm,13))
        counts={a:{b:0 for b in decisions} for a in decisions}
        for r in rows:
            if r['arm']!=arm:continue
            counts[r['G1_before']][r['G1_after']]+=1
        for i,a in enumerate(decisions):
            for j,b in enumerate(decisions):
                x=tx+j*cell;y=y0+i*cell;v=counts[a][b]
                fill='#d8e8ff' if a==b else '#fce8e6' if v else '#fafafa'
                s.append(f'<rect x="{x}" y="{y}" width="{cell-1}" height="{cell-1}" fill="{fill}" stroke="#fff"/>')
                if v:s.append(_svg_text(x+cell/2,y+22,v,10,'#202124'))
            s.append(_svg_text(tx-4,y0+i*cell+21,a,10,'#202124','end'))
        for j,b in enumerate(decisions):s.append(_svg_text(tx+j*cell+cell/2,y0-2,b,10))
    s.append(_svg_text(500,464,'行：基线 G1；列：受控误差后的 G1。A 对新目录误差的独立输入不变。',11,'#5f6368'))
    s.append('</svg>')
    write_utf8_file(outroot/'图表'/'G1转移矩阵.svg','\n'.join(s))


def chart_delta_distribution(outroot,result):
    rows=make_sensitivity_rows(result)
    bins=[('-∞,-5',lambda x:x < -5),('[-5,-1)',lambda x:-5 <= x < -1),
          ('[-1,-0.1)',lambda x:-1 <= x < Fraction(-1,10)),
          ('[-0.1,0)',lambda x:Fraction(-1,10) <= x < 0),('0',lambda x:x==0),
          ('(0,0.1]',lambda x:0 < x <= Fraction(1,10)),
          ('(0.1,1]',lambda x:Fraction(1,10) < x <= 1),
          ('(1,5]',lambda x:1 < x <= 5),('(5,∞)',lambda x:x>5)]
    counts={arm:[0]*len(bins) for arm in 'ABCD'}
    for row in rows:
        value=fraction(row['IRI_lower_delta'])
        for i,(_,pred) in enumerate(bins):
            if pred(value):counts[row['arm']][i]+=1;break
    w,h=990,390; left,top=115,78; rowh=54; barw=680
    s=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
       '<rect width="100%" height="100%" fill="white"/>',
       _svg_text(w/2,28,'四臂下界 ΔIRI 的构造误差分布',16),
       _svg_text(w/2,50,'精确分箱计数；每臂分母见 analysis.json，不是现实误差分布',11,'#5f6368')]
    colors={'A':'#777777','B':'#1967d2','C':'#188038','D':'#c5221f'}
    for ai,arm in enumerate('ABCD'):
        y=top+ai*rowh
        s.append(_svg_text(left-14,y+22,arm,12,'#202124','end'))
        total=sum(counts[arm]) or 1; x=left
        for i,(label,_) in enumerate(bins):
            width=barw*counts[arm][i]/total
            if width:
                s.append(f'<rect x="{x:.2f}" y="{y}" width="{width:.2f}" height="25" fill="{colors[arm]}" opacity="{0.35+0.6*i/(len(bins)-1):.2f}"/>')
                if width>24:s.append(_svg_text(x+width/2,y+17,counts[arm][i],10,'white'))
            x+=width
    for i,(label,_) in enumerate(bins):
        x=left+i*barw/len(bins);s.append(_svg_text(x,top+4*rowh+3,label,9,'#333','start'))
    s.append(_svg_text(w/2,h-14,'ΔIRI下界（分；正负方向分箱）',11))
    s.append('</svg>')
    write_utf8_file(outroot/'图表'/'四臂IRI变化分布.svg','\n'.join(s))


def chart_joint_interaction(outroot,result):
    shared=next((x for x in result['joint_experiments'] if 'interaction' in x),None)
    scenarios=[x for x in result['joint_experiments']
               if x.get('experiment') in ('same-direction','opposite-offset','IRI7 partial offset versus IRI5')]
    if not shared:return
    colors={'A':'#777777','B':'#1967d2','C':'#188038','D':'#c5221f'}
    w,h=900,390;left,top=70,80;pw=750;rowh=44
    s=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
       '<rect width="100%" height="100%" fill="white"/>',
       _svg_text(w/2,28,'联合误差净变化与共享来源交互',16),
       _svg_text(w/2,49,'IRI7/IRI5的精确二阶差分；各分量按预登记构造注入',11,'#5f6368')]
    vals=[];labels=['S01/S02 同向合计','S01/S02 反向抵消','P/N下降 + E/F上升']
    for row in scenarios:
        vals.append({arm:fraction(row['arms'][arm]['lo'])-50 for arm in 'ABCD'})
    vals.append({arm:fraction(shared['interaction'][arm]) for arm in 'ABCD'});labels.append('coverage × S04交互')
    scale=pw/24;zero=left+pw/2
    s.append(f'<line x1="{zero}" y1="{top-10}" x2="{zero}" y2="{top+rowh*4}" stroke="#444"/>')
    for ri,label in enumerate(labels):
        y=top+ri*rowh;s.append(_svg_text(left-10,y+16,label,10,'#202124','end'))
        for ai,arm in enumerate('ABCD'):
            value=vals[ri][arm];clipped=max(Fraction(-12),min(Fraction(12),value));length=float(abs(clipped))*scale
            x=zero if clipped>=0 else zero-length
            s.append(f'<rect x="{x:.2f}" y="{y+ai*7}" width="{length:.2f}" height="6" fill="{colors[arm]}"/>')
            s.append(_svg_text(zero+float(clipped)*scale+(5 if clipped>=0 else -5),y+ai*7+6,
                               fraction_text(value),8,colors[arm],'start' if clipped>=0 else 'end'))
    for j,tick in enumerate((-12,-6,0,6,12)):
        x=left+pw*j/4;s.append(_svg_text(x,top+rowh*4+18,tick,9))
    for i,arm in enumerate('ABCD'):
        x=180+i*100;s.append(f'<rect x="{x}" y="{h-25}" width="9" height="9" fill="{colors[arm]}"/>')
        s.append(_svg_text(x+13,h-17,arm,10,'#222','start'))
    s.append('</svg>')
    write_utf8_file(outroot/'图表'/'联合误差交互.svg','\n'.join(s))


def make_deliverables(outroot,result):
    outroot=Path(outroot)
    rows=make_sensitivity_rows(result)
    with (outroot/'指标单因素矩阵.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]) if rows else ['trial_id'],extrasaction='ignore',lineterminator='\n')
        writer.writeheader();writer.writerows(rows)
    summary={'schema':'mria-m5-r4-analysis-v1','mode':MODE,'denominator_definition':
       'one valid paired complete-score baseline/variant per arm; Unknown, pending, invalid and N/A are excluded and separately counted',
       'counts':result['counts'],'indicator_sensitivity':{},'arm_metrics':{},'transition_matrix':{},
       'threshold_stability':{},
       'unknown':{'valid':result['counts']['unknown_valid'],'not_applicable':result['counts']['unknown_not_applicable']},
       'g1_controls':result['G1_controls'],
       'config_pending':result['CONFIG_PENDING_control'],'invalid_input':result['illegal_input_control'],
       'joint':result['joint_experiments']}
    for ident in INDICATORS:
        these=[r for r in rows if r['indicator']==ident]
        summary['indicator_sensitivity'][ident]={'valid_directional_n':sum(r['indicator']==ident for r in rows),
            'delta_sqs_min':None if not these else min((fraction(r['SQS_delta']) for r in these if r['SQS_delta'] is not None),default=None),
            'delta_sqs_max':None if not these else max((fraction(r['SQS_delta']) for r in these if r['SQS_delta'] is not None),default=None),
            'by_arm':{a:{'valid_pairs':sum(1 for r in these if r['arm']==a),
                'max_abs_delta':max((max(abs(fraction(r['IRI_lower_delta'])),abs(fraction(r['IRI_upper_delta'])))
                                     for r in these if r['arm']==a),default=Fraction(0)),
                'I_flips':sum(1 for r in these if r['arm']==a and r['I_changed']),
                'I_flip_rate':Fraction(sum(1 for r in these if r['arm']==a and r['I_changed']),
                                       max(1,sum(1 for r in these if r['arm']==a))),
                'G1_flips':sum(1 for r in these if r['arm']==a and r['G1_before']!=r['G1_after']),
                'G1_flip_rate':Fraction(sum(1 for r in these if r['arm']==a and r['G1_before']!=r['G1_after']),
                                        max(1,sum(1 for r in these if r['arm']==a)))}
                for a in 'ABCD'}}
    def med(vals):
        vals=sorted(vals)
        if not vals:return None
        j=len(vals)//2
        return vals[j] if len(vals)%2 else (vals[j-1]+vals[j])/2
    for arm in 'ABCD':
        these=[r for r in rows if r['arm']==arm]
        lows=[fraction(r['IRI_lower_delta']) for r in these]
        highs=[fraction(r['IRI_upper_delta']) for r in these]
        absvals=[max(abs(fraction(r['IRI_lower_delta'])),abs(fraction(r['IRI_upper_delta']))) for r in these]
        summary['arm_metrics'][arm]={'n_valid_pairs':len(these),
            'lower_delta_min':None if not lows else fraction_text(min(lows)),
            'lower_delta_median':None if not lows else fraction_text(med(lows)),
            'lower_delta_mean':None if not lows else fraction_text(sum(lows,Fraction(0))/len(lows)),
            'lower_delta_max':None if not lows else fraction_text(max(lows)),
            'upper_delta_min':None if not highs else fraction_text(min(highs)),
            'upper_delta_median':None if not highs else fraction_text(med(highs)),
            'upper_delta_mean':None if not highs else fraction_text(sum(highs,Fraction(0))/len(highs)),
            'upper_delta_max':None if not highs else fraction_text(max(highs)),
            'max_absolute_endpoint_delta':None if not absvals else fraction_text(max(absvals)),
            'zero_delta_n':sum(1 for r in these if fraction(r['IRI_lower_delta'])==0 and fraction(r['IRI_upper_delta'])==0),
            'threshold_crossed_n':sum(1 for r in these if r['threshold_crossed']),
            'threshold_crossed_rate':Fraction(sum(1 for r in these if r['threshold_crossed']),max(1,len(these))),
            'I_flip_n':sum(1 for r in these if r['I_changed']),
            'I_flip_rate':Fraction(sum(1 for r in these if r['I_changed']),max(1,len(these))),
            'G1_flip_n':sum(1 for r in these if r['G1_before']!=r['G1_after']),
            'G1_flip_rate':Fraction(sum(1 for r in these if r['G1_before']!=r['G1_after']),max(1,len(these)))}
        summary['transition_matrix'][arm]={a:{b:sum(1 for r in these if r['G1_before']==a and r['G1_after']==b)
                                                  for b in 'ABCDE'} for a in 'ABCDE'}
    unknown_rows=[r for r in result['single_factor_trials']
                  if r.get('kind')=='unknown' and r.get('status')=='VALID']
    summary['unknown']['by_arm']={arm:{
        'valid_n':sum(1 for r in unknown_rows if r['after_arms'][arm]['status']=='VALID'),
        'interval_widened_n':sum(1 for r in unknown_rows if r['unknown_width'].get(arm) not in (None,'0')),
        'width_min':min((fraction(r['unknown_width'][arm]) for r in unknown_rows if arm in r['unknown_width']),default=None),
        'width_max':max((fraction(r['unknown_width'][arm]) for r in unknown_rows if arm in r['unknown_width']),default=None)}
        for arm in 'ABCD'}
    focus={'A':'thr-A-','B':'thr-B-','C':'thr-CD-','D':'thr-CD-'}
    for arm,prefix in focus.items():
        target=[r for r in rows if r['arm']==arm and r['baseline_key'].startswith(prefix)]
        distances={}
        for r in target:
            key=r['threshold_distance']
            slot=distances.setdefault(key,{'n':0,'I_flips':0,'threshold_crossed':0,'G1_flips':0})
            slot['n']+=1
            slot['I_flips']+=int(r['I_changed'])
            slot['threshold_crossed']+=int(r['threshold_crossed'])
            slot['G1_flips']+=int(r['G1_before']!=r['G1_after'])
        nonzero=[min(abs(fraction(r['IRI_lower_delta'])),abs(fraction(r['IRI_upper_delta'])))
                 for r in target if fraction(r['IRI_lower_delta'])!=0 or fraction(r['IRI_upper_delta'])!=0]
        summary['threshold_stability'][arm]={'target_baselines':[k for k,_ in baseline_keys() if k.startswith(prefix)],
            'complete_numeric_pairs':len(target),'I_flips':sum(int(r['I_changed']) for r in target),
            'threshold_crossed':sum(int(r['threshold_crossed']) for r in target),
            'G1_flips':sum(int(r['G1_before']!=r['G1_after']) for r in target),
            'minimum_observed_legal_abs_endpoint_delta':min(nonzero,default=None),
            'by_threshold_distance':distances,
            'interpretation':'minimum among preregistered legal perturbations tested; not a global continuous infimum'}
    # JSON serialization receives rational summaries as exact numerator/denominator strings.
    def clean(v):
        if isinstance(v,Fraction):return fraction_text(v)
        if isinstance(v,dict):return {k:clean(x) for k,x in v.items()}
        if isinstance(v,list):return [clean(x) for x in v]
        return v
    write_json_file(outroot/'analysis.json',clean(summary))
    chart_heatmap(outroot,result);chart_threshold(outroot,result);chart_transitions(outroot,result)
    chart_delta_distribution(outroot,result);chart_joint_interaction(outroot,result)
    create_reports(outroot,result,clean(summary))


def create_reports(outroot,result,summary):
    counts=result['counts']; rows=make_sensitivity_rows(result)
    flip_by={a:{'n':sum(1 for r in rows if r['arm']==a),'I':sum(1 for r in rows if r['arm']==a and r['I_changed']),
                'G1':sum(1 for r in rows if r['arm']==a and r['G1_before']!=r['G1_after'])} for a in 'ABCD'}
    for a in 'ABCD':
        flip_by[a]['I_rate']=fraction_text(Fraction(flip_by[a]['I'],max(1,flip_by[a]['n'])))
        flip_by[a]['G1_rate']=fraction_text(Fraction(flip_by[a]['G1'],max(1,flip_by[a]['n'])))
    baseline_lines=['| 基线 | A | B | C | D |','|---|---:|---:|---:|---:|']
    for key,_ in baseline_keys():
        b=result['baseline_runs'][key]
        baseline_lines.append('| '+key+' | '+' | '.join(b['arms'][a].get('lo','CONFIG_PENDING') for a in 'ABCD')+' |')
    gate_lines=['| 控制 | A | B | C | D |','|---|---|---|---|---|']
    for control in result['G1_controls']:
        gate_lines.append('| '+control['control']+' | '+' | '.join(
            control['arms'][a]['G1']+' / '+control['arms'][a]['rule'] for a in 'ABCD')+' |')
    report=f'''# M5 Round 4 主报告：测量误差、模型敏感性与裁定稳健性

**状态：** 完成的构造引擎敏感性研究；不是真实组织实证。
**方案：** M5-R4-PR-1.0，锁定提交 `d149aa36f5272b7695009152acb2cba616ad33a5`，预登记原文 hash `{result['preregistration']['document_sha256']}`。
**依赖：** PR #22 head `0af40aaee0331eae11a476d436b50812f5a8a9cf`，PR #22 仍 Open、未合并。
**隔离：** 实验生成 {counts['baseline']} 个预登记基线；真实案例 0、真人评审 0、正式决定 0。D 臂未校准。

## 摘要

实验使用冻结 M1 Rev.3、M2 v0.2、M3 v0.2、M4 v0.3 和 M5 v0.4，保留候选权重与 70 分线。预登记最大 773 个单因素主设计槽位：{counts['directional_slots']} 个方向误差槽位中 {counts['directional_valid']} 个合法运行、{counts['directional_not_applicable']} 个边界不可行；{counts['unknown_slots']} 个 Unknown 槽位中 {counts['unknown_valid']} 个合法运行、{counts['unknown_not_applicable']} 个由冻结嵌套逻辑判不可区分。另有 {counts['evidence_link_attempts']} 个错关联压力试验、{counts['G1_controls']} 个 G1 控制及联合误差组。所有有效归档在生成期间均重放复核。

已知构造数值误差配对的 I 与 G1 变化计数和精确比率如下。分母为该臂所有有效成对完整数值单因素运行（不包括 Unknown、配置阻断、非法输入和 N/A）；这是实验设计下的描述性比率，不能解释为现实错误率。

| 臂 | 有效成对运行 n | I 翻转 n / 比率 | G1 变化 n / 比率 | 解释边界 |
|---|---:|---:|---:|---|
| A | {flip_by['A']['n']} | {flip_by['A']['I']} / {flip_by['A']['I_rate']} | {flip_by['A']['G1']} / {flip_by['A']['G1_rate']} | A 使用旧目录；新目录事实扰动不改变其旧目录测量输入 |
| B | {flip_by['B']['n']} | {flip_by['B']['I']} / {flip_by['B']['I_rate']} | {flip_by['B']['G1']} / {flip_by['B']['G1_rate']} | 新目录 IRI7 |
| C | {flip_by['C']['n']} | {flip_by['C']['I']} / {flip_by['C']['I_rate']} | {flip_by['C']['G1']} / {flip_by['C']['G1_rate']} | 新目录 IRI5 |
| D | {flip_by['D']['n']} | {flip_by['D']['I']} / {flip_by['D']['I_rate']} | {flip_by['D']['G1']} / {flip_by['D']['G1_rate']} | C 同分数，T*=70 仅作诊断，未校准 |

## 预定基线与阈值窗口

全量程一致等级案卷通过合法原始事实计算，而非写入最终指数。阈值案卷按预登记公式命中目标距离；表中值由冻结引擎输出。

{chr(10).join(baseline_lines)}

9 个阈值目标案卷分别以 A、B、C/D 为焦点，在 70−1/32、70、70+1/32 处验证。小于 70 是 I=0，大于等于 70 是 I=1，裁定同时受冻结 G1/H/K/FS/V 规则控制。正式阈值仍是70；D不代表校准。

## 单因素结果

完整指标×基线×方向 CSV 为 [指标单因素矩阵](指标单因素矩阵.csv)，逐运行原始机器结果见 [results.json](results.json)，每个有效案卷的输入、证据、归档、输出在 `packs/<case-id>/<case-id>.json.gz`。绝对变化矩阵、G1 转移、四臂IRI变化分布和联合交互分别见 [敏感性热图](图表/四臂指标敏感性热图.svg)、[转移矩阵](图表/G1转移矩阵.svg)、[IRI变化分布](图表/四臂IRI变化分布.svg) 和 [联合误差交互](图表/联合误差交互.svg)。阈值图及其分母见 [阈值附近裁定稳定性](阈值附近裁定稳定性.md)。

在完整可评分情形，SQS 单项误差按组内等权变为组分分数。P01 单级变化在 IRI5 中影响较大；E/F 变化影响 B 的 IRI7，但不进入 C/D 的 IRI5。C/D 对每个有效输入保持相同数值。A 对这些新目录输入不变，是数据通路隔离，不能当成 A 的真实测量质量较高。

阈值距离图仅显示预定构造运行中的 I 翻转点，不拟合概率曲线，也不将所有 G1 变化归因于70分阈值。S01/S02 共用事实还可能影响 K02/K03 所需的核验状态；H/K 变化导致的裁定按规则编号单独记录。

## Unknown、配置阻断与非法输入

{counts['unknown_valid']} 个合法 Unknown 变体按事实依赖产生 IRI 区间；未被嵌套 P01 推理蕴含的单字段未知按预登记处理。某些 Unknown 同时作用于 K 的依赖事实，因此 G1 可能变化，即使该臂 SQS/IRI 变化不足以单独解释建议。Unknown 不计为已知方向误差，不以0替代。

合法 `CONFIG_PENDING` 控制只阻断新目录相关 B/C/D，A 使用独立旧配置。C02 越界到5的非法输入被冻结原始等级校验拒绝，不纳入任何数值分母。证据错关联压力结果单独列入结果；它不是分数误差，且 Schema 接受与否不代表证据语义已经被核实。

19/19 个错关联构造输入均被当前流程接受，且对应数值输出未变化。该结果只表示本研究生成的跨 fact 引用未被当前结构校验拒绝；归档完整性不能验证原件语义是否支持该事实，故应由独立事实—证据复核捕获。

## 冻结 H/K/FS 裁定控制

以下五项隔离控制不在测量误差翻转分母中。每个单元为 G1 拟建议 / 命中冻结规则；结果按四臂分别保存。

{chr(10).join(gate_lines)}

CONFIG_PENDING 控制输出 A=有效、B/C/D=CONFIG_PENDING；非法 C02=5 单独由冻结校验拒绝。这些结果说明配置、事实未知和输入拒绝走不同流程。

## 联合误差

- S01 与 S02 同方向一分误差在 S 组累积；反方向等幅误差使 S 组和完整 IRI 抵消，但两个 SQS 仍改变。
- P01/N01 下降与 E/F 上升在本组构造中只部分抵消 IRI7 变化（B 从50变为45）；在 IRI5 中 E/F 不进入指数，因此该部分抵消不发生（C/D为625/16）。
- coverage 对象误关联同时改变对象覆盖及 S04 event maximum；与独立持续时间小偏差的二阶差分展示最大值聚合的非线性。共享来源错误与独立字段误差分开。
- 单测量错误 + S02 Unknown 形成区间及门槛依赖的混合状态；不计完整数值翻转比例。
- 两个独立字段以相反注入顺序得到同一规范化最终事实和输出。

逐组精确二阶差分与案卷引用见 `joint_experiments`。不穷举全部多因素排列；本组不是统计抽样。

## 测量风险与候选控制

| 风险 | 本实验触发及影响 | 识别/复核建议（仅研究建议） | M5-E 后续要求 |
|---|---|---|---|
| P01 嵌套条件误标 | 一层事实可改变P01及权重较高的IRI；Unknown可能被后续条件蕴含 | 保存逐条件原证据与蕴含来源；阈值附近由第二位独立复核 | 用真人盲评测嵌套等级分歧，预先登记分母 |
| S01 分母或总体错配 | 小型整数分母扰动可改变归一化严重度并可能关联K事实 | 独立复核总体定义、窗口、去重分母和K引用 | 以获准记录重建固定总体及共同依赖 |
| S02 窗口口径误差 | 暴露期偏差改变频率并可能关联K事实 | 核对起止时间、观察期完整性和事件去重 | 由双评审员核实时间窗并保留分歧 |
| S03 类别误标 | 单对象一类可改变事件均值；等级边界和Unknown规则重要 | 逐字段引用类别锚点，复核限制/等效路径 | 真实材料盲评并检查配置适用性 |
| S04 时长偏差 | 连续误差受最大值与封顶影响，非最大对象可无变化 | 记录每事件最大值来源和原始单位 | 独立复算事件最大值与单位换算 |
| 清单指标单条件误标 | 一项二元条件变化影响对应SQS；误差影响在组内平均 | 清单每项引用原件；高敏感字段二次核验 | 评审员培训后比较逐项一致性和分歧原因 |
| C02 等级误标 | 相邻等级变化按冻结归一化权重进入IRI | 记录评分理由、锚点和边界案例 | 由有资格真人作理由化盲评 |
| E/F 对不同指数臂影响不同 | E/F进入B、不进入C/D IRI5；SQS仍应报告 | 并列显示SQS、IRI7与IRI5，披露目录依赖 | 不以模拟抵消结果代替校准/审议 |
| 证据错关联 | Schema是否接受不能证明事实语义匹配 | fact→证据ID→原文三方交叉复核 | 独立保管人执行引用一致性抽查 |
| 多字段共同来源错误 | 对象映射可同时影响覆盖、严重度和持续时间 | 先核共享源表的实体去重键与关联规则 | 预登记关联性与联合偏差分析 |

所有措施是候选操作，不改变冻结规范或裁定规则。

## 研究限制、未验证与路线

这是一个冻结引擎的可重复构造实验；它验证代码对结构化事实的传播，不验证证据真实性、真人判断稳定性、现实误差大小/分布、组织间可迁移性或 G1 现实准确性。误差幅度均为构造假设，无总体概率、置信区间或模型准确率。旧目录没有与19项新目录一一对应的冻结字段 crosswalk，A 的敏感性无法由本设计推定。C/D复用同一目录记录。Round 3/4仅作M5-E训练和质量控制方案补充，不代表启动授权。

后续应先评审本 PR 与预登记偏离清单，再在有组织许可及隔离保管后预登记真人试评；任何冻结规范改变须另行走审议。未完成前不得启动 M5-E、GJ-2 或 M6。
'''
    write_utf8_file(outroot/'Round4主报告与限制.md',report)
    threshold=['# 阈值附近裁定稳定性','',
       '![阈值距离与 I 翻转](图表/阈值距离与翻转.svg)','',
       '固定阈值为70。每臂只汇总其预登记目标基线（A 对 thr-A；B 对 thr-B；C/D 对 thr-CD）下合法、完整、数值单因素配对。分母不含 Unknown、pending、非法输入及 N/A。D 的 70 只作未校准诊断。', '',
       '| 臂 | 目标基线 | 完整配对 n | I 翻转 n/比率 | 数值跨70 n/比率 | G1变化 n/比率 | 最小已测试非零绝对端点变化 |',
       '|---|---|---:|---:|---:|---:|---:|']
    for arm in 'ABCD':
        t=summary['threshold_stability'][arm]; n=t['complete_numeric_pairs']
        i=t['I_flips'];cross=t['threshold_crossed'];g=t['G1_flips']
        target=', '.join(t['target_baselines'])
        min_delta=t['minimum_observed_legal_abs_endpoint_delta']
        threshold.append(f"| {arm} | {target} | {n} | {i}/{n} ({fraction_text(Fraction(i,max(1,n)))}) | {cross}/{n} ({fraction_text(Fraction(cross,max(1,n)))}) | {g}/{n} ({fraction_text(Fraction(g,max(1,n)))}) | {_fmt(min_delta)} |")
    threshold += ['', '## 按基线阈值距离分层','',
       '以下计数保留距离0与1/32两个预登记距离层。I翻转与“数值跨70”分别列出；只有基线和变体都为完整点值时才判定数值跨越。']
    for arm in 'ABCD':
        threshold.append(f"### 臂 {arm}")
        threshold.append('')
        threshold.append('| 基线距70 | 配对 n | I翻转 | 数值跨70 | G1变化 |')
        threshold.append('|---:|---:|---:|---:|---:|')
        for distance,values in sorted(summary['threshold_stability'][arm]['by_threshold_distance'].items(),
                                      key=lambda x:fraction(x[0])):
            threshold.append(f"| {distance} | {values['n']} | {values['I_flips']} | {values['threshold_crossed']} | {values['G1_flips']} |")
        threshold.append('')
    threshold += ['## 最小扰动解释','',
       '“最小已测试变化”指本预登记误差幅度集合中观察到的最小非零IRI端点绝对变化。离散字段使用相邻等级或单条件变化；S02按预登记的±10%暴露期扰动，S04按±1/4小时。该值不是连续量全域的数学最小值，也不是现实测量误差下界。门槛处 I/G1 变化须结合各行 H/K/FS/V 及规则编号读取；不能把所有 G1 变化归因于70分。']
    write_utf8_file(outroot/'阈值附近裁定稳定性.md','\n'.join(threshold)+'\n')
    matrix=['# M5 Round 4 指标敏感性矩阵','',
            '| 指标 | 方向试验有效 n | SQS Δ 最小/最大 | A 最大 | B 最大 | C 最大 | D 最大 | 备注 |',
            '|---|---:|---:|---:|---:|---:|---:|---|']
    for ident in INDICATORS:
        q=summary['indicator_sensitivity'][ident]
        vals=[]
        for arm in 'ABCD': vals.append(q['by_arm'][arm]['max_abs_delta'])
        mn=q['delta_sqs_min'];mx=q['delta_sqs_max']
        n=sum(1 for x in rows if x['indicator']==ident and x['arm']=='A')
        note='E/F不进入IRI5' if ident.startswith(('E','F')) else ('旧目录独立输入' if ident=='P01' else '')
        matrix.append(f"| {ident} | {n} | {_fmt(mn)} / {_fmt(mx)} | "+' | '.join(_fmt(v) for v in vals)+f' | {note} |')
    matrix += ['', 'n 是有效单因素配对的每臂分母；N/A、Unknown、配置阻断及非法输入另计。最大变化仅覆盖预登记的构造幅度。']
    write_utf8_file(outroot/'19项指标单因素敏感性矩阵.md','\n'.join(matrix)+'\n')
    risk=['# 测量风险及控制建议','',
          '风险触发条件来自构造试验，不是现实发生概率。建议为非规范候选措施。','',
          '| 风险来源 | 指标 | 触发条件 | 可能影响 | 识别方法 | 证据复核建议 | 人工审定建议 | 实验支持范围 | 真人验证要求 |',
          '|---|---|---|---|---|---|---|---|---|']
    sources={'P01':'嵌套事实误标/逻辑蕴含','S01':'总体或分母记录','S02':'观察窗口/事件率','S03':'对象类别字段','S04':'事件最大持续时间',
             'C02':'候选路径等级','N01':'决策知识缺口条件','N02':'决策价值条件','C01':'权限/覆盖条件',
             'R01':'范围匹配条件','R02':'风险识别条件','E01':'来源/版本条件','E02':'证据覆盖条件','E03':'样本适用性条件',
             'E04':'独立追溯条件','F01':'人员条件','F02':'数据权限条件','F03':'方法条件','F04':'资源条件'}
    for ident in INDICATORS:
        q=summary['indicator_sensitivity'][ident]
        maxd=max((fraction(v['max_abs_delta']) for v in q['by_arm'].values()),default=Fraction(0))
        risk.append(f"| {sources[ident]} | {ident} | 对应原始字段发生预登记的上/下误标或关联/记录偏差 | SQS、IRI及阈值附近I/G1可能变化；E/F对C/D的IRI5贡献为零 | 原始事实—证据ID—冻结测量输入逐项比对；检查结果表最大构造偏差{fraction_text(maxd)} | 对关键原件、分母、窗口、单位与实体去重交叉复核 | 由有资格独立真人按冻结手册给理由化评分，保留分歧，不用AI冒充评审 | 仅测试本方案的构造输入与误差幅度 | 在获准的M5-E真人盲评中检验复核成本、分歧及可行性 |")
    write_utf8_file(outroot/'测量风险与控制建议.md','\n'.join(risk)+'\n')
    write_utf8_file(outroot/'四臂稳健性比较.md','''# 四臂稳健性比较

所有数值比较均在同一构造案卷的基线与变体之间配对。单因素完整数值运行的分母见 `analysis.json` 与 `results.json`。下界和上界分别保留；完整已知输入上下界相同。相对变化仅在基线分值非零时计算；Unknown 区间、CONFIG_PENDING 和非法输入不参加点值比率。

| 臂 | 目录/公式 | 阈值 | 数值解释 | 独立性/限制 |
|---|---|---|---|---|
| A | 旧目录 / IRI7 | 70 | 新目录单字段注入不连入 A 的旧目录原始评分 | 不推断旧目录自身同一错误的稳健性 |
| B | 新目录 / IRI7 | 70 | E/F参与IRI，SQS与指数变化按冻结权重计算 | 对照目录桥接 |
| C | 新目录 / IRI5 | 70 | E/F的SQS变化保留，但不进入IRI5 | 与D同用新目录数据 |
| D | 新目录 / IRI5 | 70（诊断） | 在本研究设定下与C数值相同 | T*仍未校准；不作独立观测 |

逐案输出含绝对分值变化、Unknown区间宽度、配置状态、I/V08/V/G1及命中规则。C/D相同不是两次独立复现。
''')
    write_utf8_file(outroot/'联合误差实验报告.md','''# 多因素联合误差实验

实验单元和原始归档见 `results.json` 的 `joint_experiments`。各组合按预登记的对照、单误差、联合误差结构存储；没有全因素穷举。

同方向S01/S02变化在同一S组加总；反方向等幅变化使指数的线性贡献抵消，但两个SQS并未恢复。profile 2上的P01、N01下降由E01/E02/E03及F01/F02/F03上调构造补偿：本组误差只部分抵消IRI7变化（B为45），IRI5因不纳入E/F而未获得该部分抵消（C/D为625/16）。该结果反映公式结构，不能证明误差会按该组合出现。

共享coverage对象误关联同时进入对象数和S04每事件最大时长；对独立S04微小扰动计算二阶差分，反映 `max` 聚合非线性。错误来源相关，不按两项独立错误解释。另保存错误+Unknown和AB/BA字段注入顺序对照。精确组合值与分母在机器结果中逐项可查。
''')
    write_utf8_file(outroot/'M5-E测量质量控制补充建议.md','''# M5-E 测量质量控制补充建议

以下为后续审议候选，不构成M5-E启动授权或冻结规范修改。

1. 培训练习按P01嵌套条件、S01人口/分母、S02事件与时间窗、S03类别、S04事件最大时长、13项清单和C02等级逐类教学。每道练习提供原件片段、fact ID、锚点、一个反例及Unknown处理；禁止只背预计分数。
2. 评审员先独立盲评并填写原子事实、证据引用、锚点理由、单位/窗口和未知原因，再登记AB/BA顺序。培训不得展示合成实验中预期的G1答案作为评分提示。
3. 数据管理员在评分前核对证据ID、记录对象/事件去重键、总体分母、窗口完整性、持续时间单位、文件版本和权限范围；不确定时记录Unknown，不将缺证改成零。
4. 对阈值附近案卷和预登记高敏感字段安排独立证据复核；触发条件在真实预登记中事先设定。记录复核人、差异、理由、解决过程和额外成本。
5. 评审分歧按冻结手册独立留痕；不得由AI代评或以自动聚合替代真人语义判断。独立裁定人应具备范围适配能力、利益冲突披露、时间承诺和访问许可。
6. 预登记要定义真实案例分母、退出/缺证、联合字段依赖、错误类型、分层、统计和盲态解封前停止规则。校准与验证队列继续隔离，D参数在解盲前按有权程序锁定。

真实组织授权、数据许可、评审员招募、培训记录、独立证据保管和GJ-1审议均未在Round 4完成。
''')
    limit='''# 限制、未验证事项与后续路线

## 限制

- 本轮只有构造案卷，没有真实组织、实际制度事实、真人评审或正式G1决定。
- 误差方向、幅度、共享来源关系和基线评分均是预登记构造假设；不能估计现实误差率、准确率、置信区间或总体风险概率。
- A的旧目录输入与新19项候选没有冻结的一一映射；本轮只改变新目录原始字段，A稳定是输入隔离结果。
- C/D对新目录SQS和IRI5使用同一记录；D的T*未校准，二者不是独立样本。
- 证据错关联压力测试只说明当前引用/归档Schema是否拒绝该合成形式，不证明证据内容真实或语义对应正确。
- 通过程序和归档验证不等于测量理论现实效度，不能把AI生成的构造材料当作真人判断。

## 未验证

- 真实测量误差方向/幅度及其相关结构；真人评审员之间/同一评审员的重测稳定性；现实组织数据许可和保管系统；可达总体及样本偏差；真实G1裁定正确性；D阈值校准；Windows本地开发机（远端CI另行验证）。

## 路线

1. 独立审阅PR #22及其冻结研究材料，之后按治理确定合并顺序；Round 4分支显式依赖PR #22 head。
2. 审阅本预登记、偏离清单、原始压缩案卷和CI结果；不修改本轮研究锁定版。
3. 由授权组织落实来源、合法数据访问、独立保管人、真人评审员、训练和隔离；未授权前不联系、不取数。
4. 在真正M5-E开始前，按GJ-1独立审议要求另行预登记和启动决策。Round 4不启动M5-E、GJ-2或M6。
'''
    write_utf8_file(outroot/'限制与后续路线.md',limit)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--out',type=Path,help='new output directory; refuses overwrite')
    group.add_argument('--check',type=Path,help='verify archived Round 4 results and replay all saved runs')
    args=parser.parse_args()
    if args.out:
        result=full_study(args.out)
        print(json.dumps({'mode':MODE,'counts':result['counts'],'run_digest':result['run_digest'],
                          'results_sha256':sha((args.out/'results.json').read_bytes())},ensure_ascii=False,indent=2))
    else:
        print(json.dumps(check_run(args.check),ensure_ascii=False,indent=2))


if __name__=='__main__': main()
