"""Versioned, stdlib-only M-RIA research index schema and semantic validator."""
from __future__ import annotations
import argparse, json, math, re, sys
from fractions import Fraction
from pathlib import Path
from typing import Any

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = REPOSITORY_ROOT / 'research/schema/v1/research-record.schema.json'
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
    if isinstance(value, float) and not math.isfinite(value):
        return [f'{where}: non-finite JSON number']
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
    if 'type' in schema:
        typ=schema['type']
        types=typ if isinstance(typ,list) else [typ]
        allowed={'object','array','string','boolean','integer','number','null'}
        if (not types or any(not isinstance(t,str) or t not in allowed for t in types)
                or len(types)!=len(set(types))):
            out.append(f'{where}.type: unsupported type declaration {typ!r}')
    if 'pattern' in schema:
        try: re.compile(schema['pattern'])
        except (TypeError,re.error,OverflowError,RecursionError) as ex:
            out.append(f'{where}.pattern: invalid regular expression: {ex}')
    required=schema.get('required',[])
    required_valid=(isinstance(required,list) and all(isinstance(x,str) for x in required)
                    and len(required)==len(set(required)))
    if not required_valid:
        out.append(f'{where}.required: expected an array of unique property names')
    if 'enum' in schema and (not isinstance(schema['enum'],list) or not schema['enum']):
        out.append(f'{where}.enum: expected non-empty array')
    if 'uniqueItems' in schema and not isinstance(schema['uniqueItems'],bool):
        out.append(f'{where}.uniqueItems: expected boolean')
    for key in ('minimum','maximum'):
        if key in schema:
            limit=schema[key]
            if (isinstance(limit,bool) or not isinstance(limit,(int,float))
                    or (isinstance(limit,float) and not math.isfinite(limit))):
                out.append(f'{where}.{key}: expected finite number')
    for key in ('minLength','maxLength','minItems','maxItems'):
        if key in schema and (isinstance(schema[key],bool) or not isinstance(schema[key],int) or schema[key]<0): out.append(f'{where}.{key}: expected non-negative integer')
    if 'additionalProperties' in schema and not isinstance(schema['additionalProperties'],(bool,dict)):
        out.append(f'{where}.additionalProperties: expected boolean or schema object')
    if 'properties' in schema:
        if not isinstance(schema['properties'],dict): out.append(f'{where}.properties: expected object')
        else:
            for name,child in schema['properties'].items(): out.extend(schema_definition_errors(child,f'{where}.properties.{name}'))
    if 'items' in schema:
        out.extend(schema_definition_errors(schema['items'],f'{where}.items'))
    if isinstance(schema.get('additionalProperties'),dict): out.extend(schema_definition_errors(schema['additionalProperties'],f'{where}.additionalProperties'))
    if 'anyOf' in schema:
        branches=schema['anyOf']
        if not isinstance(branches,list) or not branches:
            out.append(f'{where}.anyOf: expected non-empty array of schema objects')
        else:
            for i,child in enumerate(branches): out.extend(schema_definition_errors(child,f'{where}.anyOf[{i}]'))
    if required_valid and isinstance(schema.get('properties'),dict):
        for name in required:
            if name not in schema['properties']: out.append(f'{where}.required: {name!r} is not declared in properties')
    return out


def _unique(rows, key, where, errors):
    seen=set()
    for i,row in enumerate(rows):
        val=row.get(key) if isinstance(row,dict) else None
        if val in seen: errors.append(f'{where}[{i}].{key}: duplicate identifier/value {val!r}')
        seen.add(val)


def _eligible_case(case):
    return (
        case is not None
        and case.get('admission') == 'included'
        and case.get('calculation_eligible') is True
        and case.get('configuration_status') == 'ready'
    )


def _is_blocked(exp, record, case):
    return (
        exp.get('configuration_blocked') is True
        or record.get('configuration_blocked') is True
        or (case is not None and case.get('configuration_status') == 'blocked')
    )


def _validate_m5e(gate, case_by, exp, results, sources, root, err):
    # RP-005/RP-006 require two independent panels of at least three people.
    # These checks only establish recorded links; independent review must verify
    # actual identity, panel independence, and whether the authorization applies.
    candidates = {
        cid for cid, case in case_by.items()
        if _eligible_case(case) and case.get('population') == 'candidate'
    }
    case_count = gate.get('real_case_count', 0)
    if case_count <= 0 or len(candidates) < case_count:
        err('stage_gate.real_case_count', 'M5-E accepted claim requires corresponding included real candidate cases eligible for calculation')

    panels_by_case = {}
    scored_model_arms = {}
    reviewers_by_role = {'model': set(), 'reference': set()}
    for record in exp.get('records', []):
        cid = record['case_id']
        reviewer = record.get('reviewer_id', '').strip()
        group = record.get('independence_group', '').strip()
        role = record.get('assigned_role')
        if (
            cid not in candidates or record['population'] != 'human_review'
            or record.get('blind') is not True or not reviewer or not group
            or role not in reviewers_by_role or _is_blocked(exp, record, case_by[cid])
        ):
            continue
        if role == 'model' and (record.get('calculation_state') != 'computed' or record.get('included_in_statistics') is not True):
            continue
        if role == 'reference' and (record.get('calculation_state') in {'computed', 'blocked', 'unknown'} or record.get('included_in_statistics')):
            continue
        reviewers_by_role[role].add(reviewer)
        panels_by_case.setdefault(cid, {'model': {}, 'reference': {}})[role].setdefault(group, set()).add(reviewer)
        if (role == 'model' and record['arm'] in {'A', 'B'}
                and any(score is not None for score in record.get('scores', {}).values())):
            # RP-005 assigns A (old) and B (new) to the same reviewer; C/D reuse B.
            # Recorded scores are not proof of actual submissions or independent seals.
            scored_model_arms.setdefault((cid, reviewer), set()).add(record['arm'])

    overlap = reviewers_by_role['model'] & reviewers_by_role['reference']
    if overlap:
        err('stage_gate.independent_reviewer_count', 'model and reference panels have overlapping reviewer IDs')
    qualified_cases = {}
    for cid, panels in panels_by_case.items():
        model, reference = panels['model'], panels['reference']
        if len(model) != 1 or len(reference) != 1 or model.keys() & reference.keys():
            continue
        model_members, reference_members = next(iter(model.values())), next(iter(reference.values()))
        if any(scored_model_arms.get((cid, reviewer), set()) != {'A', 'B'} for reviewer in model_members):
            err('stage_gate.independent_reviewer_count', f'{cid!r}: each model reviewer needs completed A and B scores')
            continue
        if not overlap and len(model_members) >= 3 and len(reference_members) >= 3:
            qualified_cases[cid] = model_members | reference_members
    if not qualified_cases or len(qualified_cases) < case_count:
        err('stage_gate.independent_reviewer_count', 'M5-E requires two disjoint panels of at least three on the same eligible case')
    gate_sources = gate.get('authorization_source_ids', [])
    if not gate_sources:
        err('stage_gate.authorization_source_ids', 'M5-E accepted claim requires recorded authorization')
    documented = set()
    for sid in gate_sources:
        source = sources.get(sid)
        if source is None:
            err('stage_gate.authorization_source_ids', f'unknown authorization source {sid!r}')
            continue
        path = (root / source['path']).resolve()
        if not source.get('sha256') or not path.is_relative_to(root.resolve()) or not path.is_file():
            err('stage_gate.authorization_source_ids', 'authorization record needs a local file and SHA-256')
            continue
        documented.add(sid)
    approved_cases = {
        cid for result in results
        if result['type'] == 'formal_ruling' and result['state'] == 'approved'
        and result.get('authorization_source_id') in documented
        for cid in result.get('case_ids', [])
        if cid in qualified_cases
    }
    if not approved_cases or len(approved_cases) < case_count:
        err('stage_gate', 'formal stage ruling must be an approved ruling covering the same eligible case with a registered gate authorization')
    reviewers = set().union(*(qualified_cases[cid] for cid in approved_cases))
    declared_reviewers = gate.get('independent_reviewer_count', 0)
    if declared_reviewers < 6 or len(reviewers) < declared_reviewers:
        err('stage_gate.independent_reviewer_count', 'M5-E accepted claim requires distinct human reviewer records on approved cases')


def semantic_errors(data: dict, root: Path) -> list[str]:
    e=[]
    def err(loc,msg): e.append(f'{loc}: {msg}')
    sources=data.get('sources',[]); evidence=data.get('evidence',[]); cases=data.get('cases',[]); metrics=data.get('metrics',[])
    _unique(sources,'id','sources',e); _unique(evidence,'id','evidence',e); _unique(cases,'id','cases',e)
    src={x.get('id'):x for x in sources if isinstance(x,dict)}
    ev={x.get('id'):x for x in evidence if isinstance(x,dict)}
    case_by={x.get('id'):x for x in cases if isinstance(x,dict)}
    for i,s in enumerate(sources):
        p=(root/s['path']).resolve()
        if not p.is_relative_to(root.resolve()) or not p.is_file():
            err(f'sources[{i}].path',f'not a repository-local file: {s["path"]}')
        elif s.get('sha256'):
            import hashlib
            if hashlib.sha256(p.read_bytes()).hexdigest().lower()!=s['sha256'].lower():
                err(f'sources[{i}].sha256','does not match source file')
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
    usable_experiment_cases=set()
    usable_cases_by_result={}
    # RP-005 §§4–5 allow independent validity per arm (including A without B/C/D).
    # v1 can declare a single arm per statistic; don't infer paired cohorts.
    included_by_arm={arm:set() for arm in ARMS}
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
            computed=r.get('calculation_state')=='computed'
            counted=r.get('included_in_statistics') is True
            if c and not _eligible_case(c):
                if computed: err(loc,'ineligible case cannot compute')
                if counted: err(loc,'ineligible case cannot be counted')
            if arm not in ARMS: err(f'{loc}.arm',f'invalid arm {arm!r}')
            blocked=_is_blocked(exp,r,c)
            if blocked and computed:
                err(loc,'configuration-blocked case cannot compute results' if c and c.get('configuration_status')=='blocked' else 'configuration-blocked experiment/case cannot compute results')
            if blocked and counted: err(loc,'configuration-blocked experiment/case cannot enter statistics')
            if counted and not computed: err(loc,'only computed records can enter statistics')
            if computed and not blocked and _eligible_case(c):
                usable_experiment_cases.add(cid)
                if r.get('result_id'): usable_cases_by_result.setdefault(r['result_id'],set()).add(cid)
                if counted and arm in included_by_arm: included_by_arm[arm].add(cid)
            if r.get('population') not in POPS: err(f'{loc}.population','invalid population classification')
            if r.get('population') in {'constructed','ai_trial'} and counted: err(loc,'constructed/AI trial cannot count as human validation')
            if r.get('population')=='human_review' and counted and (not _eligible_case(c) or c.get('population')!='candidate'):
                err(loc,'human statistics require an eligible candidate case')
            if r.get('population')=='human_review' and not (reviewer or '').strip(): err(loc+'.reviewer_id','human review record needs reviewer identity')
            if r.get('population')=='human_review' and r.get('blind') is not True: err(loc+'.blind','human review must be recorded blind before unblinding')
            if r.get('assignment_order') is not None: orders.append(r['assignment_order'])
            for score in r.get('scores',{}).values():
                if isinstance(score,(int,float)) and (isinstance(score,bool) or score<0 or score>4): err(loc+'.scores','score must be within frozen 0..4 scale')
        if orders and (len(orders)!=len(set(orders)) or sorted(orders)!=list(range(1,len(orders)+1))): err('experiment.records.assignment_order','assignment sequence must be unique and contiguous from 1')
    plan=data.get('analysis_plan')
    if plan:
        if plan.get('source_id') and plan.get('source_id') not in src: err('analysis_plan.source_id',f'unknown preregistration source {plan.get("source_id")!r}')
        if plan.get('status')=='preregistered' and not all(plan.get(k) for k in ('version','locked_at','source_id')): err('analysis_plan','preregistered plan requires version, locked_at and source_id')
        if plan.get('status')=='preregistered' and not plan.get('methods'): err('analysis_plan.methods','preregistered plan requires a declared method set')
        if plan.get('locked_at') and not plan.get('lock_sha256'): err('analysis_plan.lock_sha256','locked plan requires immutable SHA-256')
        if plan.get('locked_at') and plan.get('source_id') in src:
            pinned=src[plan['source_id']].get('sha256')
            if plan.get('status')=='preregistered' and not pinned:
                err('analysis_plan.lock_sha256','preregistration source needs a SHA-256')
            elif pinned and pinned.lower()!=(plan.get('lock_sha256') or '').lower():
                err('analysis_plan.lock_sha256','lock hash differs from preregistration source hash')
    stats=data.get('statistics',[]); names=[s.get('name') for s in stats]
    if len(names)!=len(set(names)): err('statistics','duplicate statistic names make report mapping ambiguous')
    for i,s in enumerate(stats):
        if s.get('analysis_type')=='confirmatory':
            if not plan or plan.get('status')!='preregistered':
                err(f'statistics[{i}]','confirmatory analysis requires preregistered plan')
            if not s.get('method'):
                err(f'statistics[{i}].method','confirmatory statistic requires a method')
        if plan:
            if s.get('analysis_type')=='confirmatory' and plan.get('methods') and s.get('method') not in plan['methods']: err(f'statistics[{i}].method','method was not preregistered')
            if s.get('analysis_type')=='confirmatory' and plan.get('missing_data_rule') and s.get('missing_data_rule')!=plan['missing_data_rule']: err(f'statistics[{i}].missing_data_rule','differs from preregistered missing-data rule')
            if s.get('stratum') and s.get('stratum') not in plan.get('strata',[]): err(f'statistics[{i}].stratum','stratum was not preregistered')
            if s.get('arm') and plan.get('allowed_arms') and s['arm'] not in plan['allowed_arms']: err(f'statistics[{i}].arm','arm not allowed by plan')
            if s.get('n') is not None and s['n']<plan.get('minimum_n',0): err(f'statistics[{i}].n','below preregistered minimum_n')
        arm=s.get('arm')
        case_ids=s.get('case_ids')
        selected=set(case_ids) if case_ids is not None else None
        if arm is not None and selected is None:
            err(f'statistics[{i}].case_ids','arm-scoped statistics require explicit case_ids')
        if selected is not None:
            unknown=selected-set(case_by)
            if unknown: err(f'statistics[{i}].case_ids',f'unknown cases {sorted(unknown)}')
            if (arm is not None or case_ids or 'n' in s) and s.get('n')!=len(case_ids):
                err(f'statistics[{i}].n','denominator differs from case_ids count')
            for cid in case_ids:
                if cid in case_by and not case_by[cid].get('calculation_eligible'): err(f'statistics[{i}].case_ids',f'ineligible case {cid!r} is included')
                if arm is not None and cid not in included_by_arm[arm]: err(f'statistics[{i}].case_ids',f'no included experiment record for {cid!r}/{arm}')
            if arm is not None:
                selected &= included_by_arm[arm]
        if s.get('method') in {'count','sum','mean'}:
            if not s.get('metric'): err(f'statistics[{i}].metric','recomputed statistic requires a metric identifier')
            elif selected is not None or arm is None:
                # Omitted population retains legacy unscoped replay; [] is explicitly empty.
                if selected is None:
                    selected={cid for cid,c in case_by.items() if c.get('calculation_eligible')}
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
    result_by={r.get('id'):r for r in result_rows}; stat_names=set(names)
    stat_cases={s['name']:set(s.get('case_ids',[])) for s in stats}
    for i,r in enumerate(result_rows):
        sid=r.get('authorization_source_id')
        if r.get('type')=='formal_ruling' and r.get('state')=='approved' and not sid:
            err(f'results[{i}].authorization_source_id','approved formal ruling needs an authorization record')
        if sid is not None and sid not in src:
            err(f'results[{i}].authorization_source_id',f'unknown authorization source {sid!r}')
        for cid in r.get('case_ids',[]):
            if cid not in case_by: err(f'results[{i}].case_ids',f'unknown case {cid!r}')
        for name in r.get('statistic_names',[]):
            if name not in stat_names: err(f'results[{i}].statistic_names',f'unknown statistic {name!r}')
    for i,r in enumerate((exp or {}).get('records',[])):
        rid=r.get('result_id')
        if rid is None: continue
        if rid not in result_by:
            err(f'experiment.records[{i}].result_id',f'unknown result {rid!r}')
        elif result_by[rid].get('case_ids') and r.get('case_id') not in result_by[rid]['case_ids']:
            err(f'experiment.records[{i}].result_id',f'result {rid!r} does not reference this case')
    for i,c in enumerate(conclusions):
        for eid in c.get('evidence_ids',[]):
            if eid not in ev: err(f'conclusions[{i}].evidence_ids',f'unknown evidence {eid!r}')
        for cid in c.get('experiment_case_ids',[]):
            if cid not in exp_case_ids:
                err(f'conclusions[{i}].experiment_case_ids',f'no corresponding experimental record for {cid!r}')
            elif cid not in usable_experiment_cases:
                err(f'conclusions[{i}].experiment_case_ids',f'no usable computed experiment record for {cid!r}')
        case_scope=set(c.get('experiment_case_ids',[]))
        for rid in c.get('result_ids',[]):
            loc=f'conclusions[{i}].result_ids'
            result=result_by.get(rid)
            if result is None:
                err(loc,f'unknown result {rid!r}')
                continue
            result_cases=set(result.get('case_ids',[])) | usable_cases_by_result.get(rid,set())
            if result['type']=='formal_ruling':
                if result['state']!='approved':
                    err(loc,f'formal ruling must be approved to support a conclusion: {rid!r}')
                    continue
                if not result_cases: err(loc,f'approved formal ruling needs case support: {rid!r}')
            else:
                if result['state']!='computed':
                    err(loc,f'uncomputed research result cannot support a conclusion: {rid!r}')
                    continue
                statistic_cases=set().union(*(stat_cases.get(name,set()) for name in result.get('statistic_names',[])))
                result_cases |= statistic_cases
                if not result_cases or not result_cases <= usable_experiment_cases:
                    err(loc,f'computed research result needs traceable usable case support: {rid!r}')
            if case_scope and not result_cases <= case_scope:
                err(loc,f'result cases lie outside the conclusion case scope: {rid!r}')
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
        _validate_m5e(gate,case_by,exp or {},result_rows,src,root,err)
    computed={s['name']:s.get('value') for s in stats if s.get('name')}
    for name,value in data.get('report_numbers',{}).items():
        if names.count(name)>1: err(f'report_numbers.{name}','ambiguous: statistic name is duplicated')
        elif name not in computed: err(f'report_numbers.{name}','no matching structured statistic')
        elif computed[name]!=value: err(f'report_numbers.{name}',f'{value!r} differs from computed statistic {computed[name]!r}')
    return e


def _nonfinite_errors(value, where='$'):
    # This also covers arbitrary JSON values in unconstrained extension fields.
    if isinstance(value,float) and not math.isfinite(value):
        yield f'{where}: non-finite JSON number'
    elif isinstance(value,dict):
        for key,item in value.items():
            yield from _nonfinite_errors(item,f'{where}.{key}')
    elif isinstance(value,list):
        for i,item in enumerate(value):
            yield from _nonfinite_errors(item,f'{where}[{i}]')


def check(data: Any, root: Path|str=Path.cwd()) -> list[str]:
    root=Path(root)
    if not isinstance(data,dict): return ['$: expected object']
    number_errors=list(_nonfinite_errors(data))
    if number_errors: return number_errors
    try:
        schema=json.loads(SCHEMA_PATH.read_text(encoding='utf8'),
                          object_pairs_hook=_unique_json_pairs,parse_constant=_reject_nonfinite_literal)
    except (OSError,ValueError) as ex: return [f'{SCHEMA_PATH}: schema cannot load: {ex}']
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


def _reject_nonfinite_literal(value):
    raise ValueError(f'non-finite JSON number {value}')


def main():
    p=argparse.ArgumentParser(); p.add_argument('index',type=Path); a=p.parse_args()
    try: d=json.loads(a.index.read_text(encoding='utf-8'),object_pairs_hook=_unique_json_pairs,parse_constant=_reject_nonfinite_literal)
    except Exception as ex: print(f'{a.index}: invalid JSON: {ex}',file=sys.stderr); return 2
    errors=check(d,REPOSITORY_ROOT)
    report={'validator':'mria-research-index/'+SCHEMA_VERSION,'file':str(a.index),'errors':errors,'error_count':len(errors),'academic_validity_assessed':False,'evidence_truth_assessed':False}
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return bool(errors)
if __name__=='__main__': sys.exit(main())
