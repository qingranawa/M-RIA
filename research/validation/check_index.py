"""Versioned, stdlib-only M-RIA research index schema and semantic validator."""
from __future__ import annotations
import argparse, json, re, sys
from fractions import Fraction
from pathlib import Path
from typing import Any

SCHEMA_PATH = Path(__file__).resolve().parents[1] / 'schema/v1/research-record.schema.json'
SCHEMA_VERSION = '1.0.0'
ARMS = {'A', 'B', 'C', 'D'}
POPS = {'constructed', 'ai_trial', 'candidate', 'human_review'}
SCHEMA_KEYS = {'$schema','$id','title','description','type','required','properties','items','additionalProperties','enum','const','pattern','minimum','maximum','minLength','maxLength','minItems','maxItems','uniqueItems','anyOf'}


def _matches_type(value: Any, name: str) -> bool:
    return {
        'object': lambda: isinstance(value, dict),
        'array': lambda: isinstance(value, list),
        'string': lambda: isinstance(value, str),
        'boolean': lambda: isinstance(value, bool),
        'integer': lambda: isinstance(value, int) and not isinstance(value, bool),
        'number': lambda: isinstance(value, (int, float)) and not isinstance(value, bool),
        'null': lambda: value is None,
    }.get(name, lambda: False)()


def schema_errors(value: Any, schema: dict, where='$') -> list[str]:
    """Validate the JSON Schema subset used in our checked-in v1 schema."""
    out=[]
    unknown=set(schema)-SCHEMA_KEYS
    if unknown: return [f'{where}: unsupported schema keywords {sorted(unknown)}']
    typ=schema.get('type')
    if isinstance(typ, list):
        if not any(_matches_type(value, t) for t in typ):
            return [f'{where}: expected one of {typ}, got {type(value).__name__}']
    elif typ and not _matches_type(value, typ):
        return [f'{where}: expected {typ}, got {type(value).__name__}']
    if 'const' in schema and value != schema['const']: out.append(f'{where}: expected constant {schema["const"]!r}')
    if 'enum' in schema and value not in schema['enum']: out.append(f'{where}: value {value!r} is outside enum {schema["enum"]!r}')
    if isinstance(value, str):
        if len(value)<schema.get('minLength',0): out.append(f'{where}: shorter than minLength {schema["minLength"]}')
        if len(value)>schema.get('maxLength',10**9): out.append(f'{where}: longer than maxLength {schema["maxLength"]}')
        if schema.get('pattern') and not re.search(schema['pattern'],value): out.append(f'{where}: does not match pattern {schema["pattern"]!r}')
    if isinstance(value,(int,float)) and not isinstance(value,bool):
        if 'minimum' in schema and value<schema['minimum']: out.append(f'{where}: below minimum {schema["minimum"]}')
        if 'maximum' in schema and value>schema['maximum']: out.append(f'{where}: above maximum {schema["maximum"]}')
    if isinstance(value,list):
        if len(value)<schema.get('minItems',0): out.append(f'{where}: fewer than minItems {schema["minItems"]}')
        if len(value)>schema.get('maxItems',10**9): out.append(f'{where}: more than maxItems {schema["maxItems"]}')
        if schema.get('uniqueItems'):
            keys=[json.dumps(x,sort_keys=True,ensure_ascii=False) for x in value]
            if len(keys)!=len(set(keys)): out.append(f'{where}: duplicate array item')
        item_schema=schema.get('items')
        if isinstance(item_schema,dict):
            for i,x in enumerate(value): out.extend(schema_errors(x,item_schema,f'{where}[{i}]'))
    if isinstance(value,dict):
        for name in schema.get('required',[]):
            if name not in value: out.append(f'{where}: missing required field {name}')
        props=schema.get('properties',{})
        additional=schema.get('additionalProperties',True)
        for name,x in value.items():
            loc=f'{where}.{name}'
            if name in props: out.extend(schema_errors(x,props[name],loc))
            elif additional is False: out.append(f'{loc}: additional property is not allowed')
            elif isinstance(additional,dict): out.extend(schema_errors(x,additional,loc))
    branches=schema.get('anyOf',[])
    if branches and not any(not schema_errors(value,branch,where) for branch in branches):
        out.append(f'{where}: does not match anyOf branches')
    return out


def schema_definition_errors(schema: Any, where='$schema') -> list[str]:
    """Fail closed if the declared schema uses keywords the runtime cannot enforce."""
    if not isinstance(schema,dict): return [f'{where}: schema node must be an object']
    out=[]; unsupported=set(schema)-SCHEMA_KEYS
    if unsupported: out.append(f'{where}: unsupported schema keywords {sorted(unsupported)}')
    typ=schema.get('type')
    types=typ if isinstance(typ,list) else [typ] if typ is not None else []
    allowed={'object','array','string','boolean','integer','number','null'}
    if any(t not in allowed for t in types): out.append(f'{where}.type: unsupported type declaration {typ!r}')
    for key in ('pattern',):
        if key in schema:
            try: re.compile(schema[key])
            except (TypeError,re.error) as ex: out.append(f'{where}.{key}: invalid regular expression: {ex}')
    for key in ('required',):
        if key in schema and (not isinstance(schema[key],list) or any(not isinstance(x,str) for x in schema[key])):
            out.append(f'{where}.{key}: expected an array of property names')
    if 'enum' in schema and not isinstance(schema['enum'],list): out.append(f'{where}.enum: expected array')
    for key in ('minimum','maximum'):
        if key in schema and (isinstance(schema[key],bool) or not isinstance(schema[key],(int,float))): out.append(f'{where}.{key}: expected number')
    for key in ('minLength','maxLength','minItems','maxItems'):
        if key in schema and (isinstance(schema[key],bool) or not isinstance(schema[key],int) or schema[key]<0): out.append(f'{where}.{key}: expected non-negative integer')
    if 'additionalProperties' in schema and not isinstance(schema['additionalProperties'],(bool,dict)):
        out.append(f'{where}.additionalProperties: expected boolean or schema object')
    if 'properties' in schema:
        if not isinstance(schema['properties'],dict): out.append(f'{where}.properties: expected object')
        else:
            for name,child in schema['properties'].items(): out.extend(schema_definition_errors(child,f'{where}.properties.{name}'))
    if isinstance(schema.get('items'),dict): out.extend(schema_definition_errors(schema['items'],f'{where}.items'))
    if isinstance(schema.get('additionalProperties'),dict): out.extend(schema_definition_errors(schema['additionalProperties'],f'{where}.additionalProperties'))
    if 'anyOf' in schema:
        if not isinstance(schema['anyOf'],list) or any(not isinstance(x,dict) for x in schema['anyOf']): out.append(f'{where}.anyOf: expected array of schema objects')
        else:
            for i,child in enumerate(schema['anyOf']): out.extend(schema_definition_errors(child,f'{where}.anyOf[{i}]'))
    if isinstance(schema.get('required'),list) and isinstance(schema.get('properties'),dict):
        for name in schema['required']:
            if name not in schema['properties']: out.append(f'{where}.required: {name!r} is not declared in properties')
    return out


def _unique(rows, key, where, errors):
    seen=set()
    for i,row in enumerate(rows):
        val=row.get(key) if isinstance(row,dict) else None
        if val in seen: errors.append(f'{where}[{i}].{key}: duplicate identifier/value {val!r}')
        seen.add(val)


def semantic_errors(data: dict, root: Path) -> list[str]:
    e=[]
    def err(loc,msg): e.append(f'{loc}: {msg}')
    sources=data.get('sources',[]); evidence=data.get('evidence',[]); cases=data.get('cases',[]); metrics=data.get('metrics',[])
    _unique(sources,'id','sources',e); _unique(evidence,'id','evidence',e); _unique(cases,'id','cases',e)
    src={x.get('id'):x for x in sources if isinstance(x,dict)}
    ev={x.get('id'):x for x in evidence if isinstance(x,dict)}
    case_by={x.get('id'):x for x in cases if isinstance(x,dict)}
    for i,s in enumerate(sources):
        if s.get('path'):
            p=(root/s['path']).resolve()
            if not p.is_relative_to(root.resolve()) or not p.exists(): err(f'sources[{i}].path',f'not a repository-local file: {s["path"]}')
        if s.get('sha256') and s.get('path') and (root/s['path']).is_file():
            import hashlib
            safe=(root/s['path']).resolve()
            if safe.is_relative_to(root.resolve()) and hashlib.sha256(safe.read_bytes()).hexdigest().lower()!=s['sha256'].lower(): err(f'sources[{i}].sha256','does not match source file')
    evidence_locations={}
    for i,x in enumerate(evidence):
        if x.get('source_id') not in src: err(f'evidence[{i}].source_id',f'unknown source {x.get("source_id")!r}')
        if x.get('state')=='available' and not x.get('locator'): err(f'evidence[{i}].locator','available evidence needs a locator')
        if x.get('state')=='available' and not x.get('sha256'): err(f'evidence[{i}].sha256','available evidence needs SHA-256')
        if x.get('state')!='available' and x.get('sha256'): err(f'evidence[{i}].sha256','hash is only allowed for available evidence')
        if x.get('duplicate_of') and x.get('duplicate_of') not in ev: err(f'evidence[{i}].duplicate_of',f'unknown duplicate target {x.get("duplicate_of")!r}')
        if x.get('duplicate_of')==x.get('id'): err(f'evidence[{i}].duplicate_of','evidence cannot duplicate itself')
        if x.get('state')=='available' and x.get('sha256') and x.get('locator'):
            key=(x['sha256'].lower(),x['locator'])
            if key in evidence_locations:
                previous=evidence_locations[key]
                if x.get('duplicate_of')!=previous and ev.get(previous,{}).get('duplicate_of')!=x.get('id'):
                    err(f'evidence[{i}]',f'duplicate content/location also recorded as {previous!r}; declare duplicate_of explicitly')
            evidence_locations.setdefault(key,x.get('id'))
    for i,c in enumerate(cases):
        if c.get('calculation_eligible') and c.get('admission')!='included': err(f'cases[{i}].calculation_eligible','eligible case must be included')
        if c.get('calculation_eligible') and c.get('configuration_status')!='ready': err(f'cases[{i}].configuration_status','eligible case requires ready configuration')
        if c.get('admission') in {'excluded','pending','unknown'} and c.get('calculation_eligible'): err(f'cases[{i}]','non-included case cannot enter calculation')
        for eid in c.get('evidence_ids',[]):
            if eid not in ev: err(f'cases[{i}].evidence_ids',f'unknown evidence {eid!r}')
    exp=data.get('experiment')
    if exp:
        arms=exp.get('arms',[])
        if len(arms)!=4 or set(arms)!=ARMS: err('experiment.arms','must contain A, B, C, D exactly once')
        records=exp.get('records',[]); keys=set(); orders=[]
        for i,r in enumerate(records):
            loc=f'experiment.records[{i}]'; cid=r.get('case_id'); arm=r.get('arm'); reviewer=r.get('reviewer_id'); key=(cid,arm,reviewer)
            if key in keys: err(loc,'duplicate case/arm/reviewer scoring record')
            keys.add(key)
            c=case_by.get(cid)
            if c is None: err(f'{loc}.case_id',f'unknown case {cid!r}')
            elif not c.get('calculation_eligible') and r.get('included_in_statistics'): err(loc,'ineligible case cannot be counted')
            elif c.get('configuration_status')=='blocked' and (r.get('calculation_state')=='computed' or r.get('included_in_statistics')): err(loc,'configuration-blocked case cannot compute or enter statistics')
            if arm not in ARMS: err(f'{loc}.arm',f'invalid arm {arm!r}')
            blocked=exp.get('configuration_blocked') is True or r.get('configuration_blocked') is True or (c and c.get('configuration_status')=='blocked')
            if blocked and r.get('calculation_state')=='computed': err(loc,'configuration-blocked experiment/case cannot compute results')
            if blocked and r.get('included_in_statistics'): err(loc,'configuration-blocked experiment/case cannot enter statistics')
            if r.get('population') not in POPS: err(f'{loc}.population','invalid population classification')
            if r.get('population') in {'constructed','ai_trial'} and r.get('included_in_statistics'): err(loc,'constructed/AI trial cannot count as human validation')
            if r.get('population')=='human_review' and not reviewer: err(loc+'.reviewer_id','human review record needs reviewer identity')
            if r.get('population')=='human_review' and r.get('blind') is not True: err(loc+'.blind','human review must be recorded blind before unblinding')
            if r.get('assignment_order') is not None: orders.append(r['assignment_order'])
            for score in r.get('scores',{}).values():
                if isinstance(score,(int,float)) and (isinstance(score,bool) or score<0 or score>4): err(loc+'.scores','score must be within frozen 0..4 scale')
        if orders and (len(orders)!=len(set(orders)) or sorted(orders)!=list(range(1,len(orders)+1))): err('experiment.records.assignment_order','assignment sequence must be unique and contiguous from 1')
        included_by_arm={}
        for arm in ARMS:
            arm_cases={r.get('case_id') for r in records if r.get('arm')==arm and r.get('included_in_statistics')}
            included_by_arm[arm]=arm_cases
            for cid in arm_cases:
                if cid not in case_by or not case_by[cid].get('calculation_eligible'): err('experiment.records',f'ineligible/missing case {cid!r} counted in arm {arm}')
        all_sets=list(included_by_arm.values())
        if any(all_sets) and any(s!=all_sets[0] for s in all_sets[1:]): err('experiment.records','included case denominators differ across arms')
    plan=data.get('analysis_plan')
    if plan:
        if plan.get('source_id') and plan.get('source_id') not in src: err('analysis_plan.source_id',f'unknown preregistration source {plan.get("source_id")!r}')
        if plan.get('status')=='preregistered' and not all(plan.get(k) for k in ('version','locked_at','source_id')): err('analysis_plan','preregistered plan requires version, locked_at and source_id')
        if plan.get('status')=='preregistered' and not plan.get('methods'): err('analysis_plan.methods','preregistered plan requires a declared method set')
        if plan.get('locked_at') and not plan.get('lock_sha256'): err('analysis_plan.lock_sha256','locked plan requires immutable SHA-256')
        if plan.get('locked_at') and plan.get('source_id') in src:
            pinned=src[plan['source_id']].get('sha256')
            if pinned and pinned!=plan.get('lock_sha256'): err('analysis_plan.lock_sha256','lock hash differs from preregistration source hash')
    stats=data.get('statistics',[]); names=[s.get('name') for s in stats]
    if len(names)!=len(set(names)): err('statistics','duplicate statistic names make report mapping ambiguous')
    for i,s in enumerate(stats):
        if plan:
            if s.get('analysis_type')=='confirmatory' and plan.get('status')!='preregistered': err(f'statistics[{i}]','confirmatory analysis requires preregistered plan')
            if s.get('analysis_type')=='confirmatory' and not s.get('method'): err(f'statistics[{i}].method','confirmatory statistic requires a method')
            if s.get('analysis_type')=='confirmatory' and plan.get('methods') and s.get('method') not in plan['methods']: err(f'statistics[{i}].method','method was not preregistered')
            if s.get('analysis_type')=='confirmatory' and plan.get('missing_data_rule') and s.get('missing_data_rule')!=plan['missing_data_rule']: err(f'statistics[{i}].missing_data_rule','differs from preregistered missing-data rule')
            if s.get('stratum') and s.get('stratum') not in plan.get('strata',[]): err(f'statistics[{i}].stratum','stratum was not preregistered')
            if s.get('arm') and plan.get('allowed_arms') and s['arm'] not in plan['allowed_arms']: err(f'statistics[{i}].arm','arm not allowed by plan')
            if s.get('n') is not None and s['n']<plan.get('minimum_n',0): err(f'statistics[{i}].n','below preregistered minimum_n')
        case_ids=s.get('case_ids',[])
        if case_ids:
            unknown=set(case_ids)-set(case_by)
            if unknown: err(f'statistics[{i}].case_ids',f'unknown cases {sorted(unknown)}')
            if s.get('n')!=len(case_ids): err(f'statistics[{i}].n','denominator differs from case_ids count')
            for cid in case_ids:
                if cid in case_by and not case_by[cid].get('calculation_eligible'): err(f'statistics[{i}].case_ids',f'ineligible case {cid!r} is included')
                if s.get('arm') and not any(r.get('case_id')==cid and r.get('arm')==s['arm'] and r.get('included_in_statistics') for r in (exp or {}).get('records',[])): err(f'statistics[{i}].case_ids',f'no included experiment record for {cid!r}/{s["arm"]}')
        if s.get('method') in {'count','sum','mean'}:
            if not s.get('metric'): err(f'statistics[{i}].metric','recomputed statistic requires a metric identifier')
            else:
                selected=set(case_ids) if case_ids else {cid for cid,c in case_by.items() if c.get('calculation_eligible')}
                values=[m.get('value') for m in metrics if m.get('case_id') in selected and m.get('metric')==s['metric'] and m.get('state')=='known' and 'value' in m]
                try:
                    nums=[Fraction(str(v)) for v in values]
                    expected={'count':lambda:Fraction(len(nums)),'sum':lambda:sum(nums,Fraction(0)),'mean':lambda:sum(nums,Fraction(0))/len(nums)}[s['method']]()
                    actual=Fraction(str(s.get('value')))
                    if actual!=expected: err(f'statistics[{i}].value',f'recomputed {s["method"]} is {expected}, supplied value is {actual}')
                    if s.get('n') is not None and s['n']!=len(nums): err(f'statistics[{i}].n',f'known metric denominator is {len(nums)}, supplied n is {s["n"]}')
                except (ValueError,ZeroDivisionError): err(f'statistics[{i}]','metric values are not exact numeric values or there are no known observations')
    conclusions=data.get('conclusions',[]); _unique(conclusions,'id','conclusions',e)
    exp_case_ids={r.get('case_id') for r in (exp or {}).get('records',[])}
    result_rows=data.get('results',[]); _unique(result_rows,'id','results',e)
    result_ids={r.get('id') for r in result_rows}; stat_names=set(names)
    for i,r in enumerate(result_rows):
        if r.get('type')=='formal_ruling' and r.get('state')=='approved' and not r.get('authorization_source_id'):
            err(f'results[{i}].authorization_source_id','approved formal ruling needs an authorization record')
        for name in r.get('statistic_names',[]):
            if name not in stat_names: err(f'results[{i}].statistic_names',f'unknown statistic {name!r}')
    for i,c in enumerate(conclusions):
        for eid in c.get('evidence_ids',[]):
            if eid not in ev: err(f'conclusions[{i}].evidence_ids',f'unknown evidence {eid!r}')
        for cid in c.get('experiment_case_ids',[]):
            if cid not in exp_case_ids: err(f'conclusions[{i}].experiment_case_ids',f'no corresponding experimental record for {cid!r}')
        for rid in c.get('result_ids',[]):
            if rid not in result_ids: err(f'conclusions[{i}].result_ids',f'unknown result {rid!r}')
        for name in c.get('statistic_names',[]):
            if name not in stat_names: err(f'conclusions[{i}].statistic_names',f'unknown statistic {name!r}')
    conclusion_ids={c.get('id') for c in conclusions}
    for i,x in enumerate(evidence):
        for claim in x.get('claim_ids',[]):
            if claim not in conclusion_ids: err(f'evidence[{i}].claim_ids',f'unknown conclusion {claim!r}')
    metric_keys=set()
    for i,m in enumerate(metrics):
        key=(m.get('case_id'),m.get('metric'))
        if key in metric_keys: err(f'metrics[{i}]','duplicate case/metric measurement')
        metric_keys.add(key)
        if m.get('case_id') not in case_by: err(f'metrics[{i}].case_id',f'unknown case {m.get("case_id")!r}')
        if m.get('state')=='known' and 'value' not in m: err(f'metrics[{i}].value','known metric requires a value')
        if m.get('state')!='known' and 'value' in m: err(f'metrics[{i}].value','unknown/not-obtained/not-applicable metric must not carry a value')
        for eid in m.get('evidence_ids',[]):
            if eid not in ev: err(f'metrics[{i}].evidence_ids',f'unknown evidence {eid!r}')
    for i,claim in enumerate(data.get('acceptance',[])):
        if claim.get('state')=='met' and not claim.get('condition_ids'): err(f'acceptance[{i}].condition_ids','met claim must enumerate conditions')
        if claim.get('authorization_source_id') and claim['authorization_source_id'] not in src: err(f'acceptance[{i}].authorization_source_id','unknown authorization source')
    docs=data.get('documents',[]); _unique(docs,'id','documents',e)
    for i,d in enumerate(docs):
        p=(root/d['path']).resolve()
        if not p.is_relative_to(root.resolve()) or not p.is_file(): err(f'documents[{i}].path',f'missing/escaping document {d["path"]!r}')
        elif d.get('sha256'):
            import hashlib
            if hashlib.sha256(p.read_bytes()).hexdigest().lower()!=d['sha256'].lower(): err(f'documents[{i}].sha256','does not match document')
        for cid in d.get('claim_ids',[]):
            if cid not in conclusion_ids: err(f'documents[{i}].claim_ids',f'unknown conclusion {cid!r}')
        for name in d.get('statistic_names',[]):
            if name not in stat_names: err(f'documents[{i}].statistic_names',f'unknown statistic {name!r}')
    gate=data.get('stage_gate',{})
    if gate.get('claimed_state')=='accepted' and gate.get('claimed_stage')=='M5-E':
        actual_cases={c.get('id') for c in cases if c.get('population')=='candidate' and c.get('admission')=='included'}
        actual_reviewers={r.get('reviewer_id') for r in (exp or {}).get('records',[]) if r.get('population')=='human_review' and r.get('reviewer_id')}
        if gate.get('real_case_count',0)<=0 or len(actual_cases)<gate.get('real_case_count',0): err('stage_gate.real_case_count','M5-E accepted claim requires corresponding included real candidate cases')
        if gate.get('independent_reviewer_count',0)<2 or len(actual_reviewers)<gate.get('independent_reviewer_count',0): err('stage_gate.independent_reviewer_count','M5-E accepted claim requires distinct human reviewer records')
        if not gate.get('authorization_source_ids'): err('stage_gate.authorization_source_ids','M5-E accepted claim requires recorded authorization')
        for sid in gate.get('authorization_source_ids',[]):
            if sid not in src: err('stage_gate.authorization_source_ids',f'unknown authorization source {sid!r}')
        if not any(r.get('type')=='formal_ruling' and r.get('state')=='approved' for r in result_rows): err('stage_gate','research result cannot substitute for approved formal stage ruling')
    computed={s['name']:s.get('value') for s in stats if s.get('name')}
    for name,value in data.get('report_numbers',{}).items():
        if names.count(name)>1: err(f'report_numbers.{name}','ambiguous: statistic name is duplicated')
        elif name not in computed: err(f'report_numbers.{name}','no matching structured statistic')
        elif computed[name]!=value: err(f'report_numbers.{name}',f'{value!r} differs from computed statistic {computed[name]!r}')
    return e


def check(data: Any, root: Path|str=Path.cwd()) -> list[str]:
    root=Path(root)
    if not isinstance(data,dict): return ['$: expected object']
    try: schema=json.loads(SCHEMA_PATH.read_text(encoding='utf8'))
    except (OSError,json.JSONDecodeError) as ex: return [f'{SCHEMA_PATH}: schema cannot load: {ex}']
    definition_errors=schema_definition_errors(schema)
    if definition_errors: return [f'{SCHEMA_PATH}: {x}' for x in definition_errors]
    errors=schema_errors(data,schema)
    if errors: return errors
    return semantic_errors(data,root)


def _unique_json_pairs(pairs):
    obj={}
    for k,v in pairs:
        if k in obj: raise ValueError(f'duplicate JSON property {k!r}')
        obj[k]=v
    return obj


def main():
    p=argparse.ArgumentParser(); p.add_argument('index',type=Path); a=p.parse_args()
    try: d=json.loads(a.index.read_text(encoding='utf-8'),object_pairs_hook=_unique_json_pairs)
    except Exception as ex: print(f'{a.index}: invalid JSON: {ex}',file=sys.stderr); return 2
    errors=check(d,a.index.resolve().parent)
    report={'validator':'mria-research-index/'+SCHEMA_VERSION,'file':str(a.index),'errors':errors,'error_count':len(errors),'academic_validity_assessed':False,'evidence_truth_assessed':False}
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return bool(errors)
if __name__=='__main__': sys.exit(main())
