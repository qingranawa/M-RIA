"""IRRM prospective candidate scope adapter. Nothing here grants dispatch.
Shared ENG is injected for local engineering verification or imported from the
future effective installation. No ledger writes, model or scientific execution.
"""
import hashlib
import json
import re
from pathlib import Path

CAPS = {'execution': 2400, 'evidence': 600, 'mathematics': 900,
        'adversarial': 600, 'final': 600, 'coordination': 300}
BATCH = 'IRRM-AUTO-20261226-A'
VERSION = 'v0.4'
GOV = '411be602ec58efd9256e0ad2036973b6c9250a599530ae279be19741fd20bfec'
# v0.3 source objects are permanent predecessor evidence; only the migration
# anchor, version, and exact predecessor bindings are new.
PRIOR = {'proposal.md': '711cd6d8421a8655491c62824135332bc6969a32e5b9ad3e6837165e9f9a4f44', 'workplan.json': '9c9ac7568bdf503ae7b94b912da04ef3cf7c0872dc528428dc95db09eb312ba7', 'admission.py': '98b6cca9781e580ffd692181d5465d2f6a351fb666480edef154f392ca972e01', 'replay_matrix.py': '477793845916af90cd4da0a73bbea5eed5c8d8a5d25afaf4a14da482bd4b4d46', 'test_admission.py': 'e8a7a87a95662f4ae4293dfe16895c799455727df8a266b5d2b0e3806551a35f'}
ENG_SHA = '47cdc4d014c615d81076b9ac64d6a71caf1470e20b440bf5147e839167204474'
SCOPE = ['theory_mathematics', 'validation_design', 'construct_tool_independent_replay', 'public_sampling_design']
PRE = {'authority','protocol','factor','actual-session','atomic-reservation','clock-origin','termination-guarantee','isolation','input-lock'}
POST_ORDER = ('start','activity','termination','output','sealed-drafts','independent-reproduction','review-disagreement')
POST = set(POST_ORDER)
HEX = re.compile(r'[0-9a-f]{64}\Z')
ID = re.compile(r'[a-z0-9][a-z0-9._-]{0,95}\Z')

class Invalid(ValueError): pass

def demand(ok, reason):
    if not ok: raise Invalid(reason)

def shape(row, fields, reason):
    demand(type(row) is dict and set(row)==set(fields), reason)

def unique(pairs):
    result={}
    for key,value in pairs:
        demand(key not in result,'DUPLICATE_JSON_KEY'); result[key]=value
    return result

def bad_constant(value): raise Invalid('NONFINITE_JSON')

def read(raw):
    return json.loads(raw,object_pairs_hook=unique,parse_constant=bad_constant)

def sha(raw): return hashlib.sha256(raw).hexdigest()

def integer(x): return type(x) is int and x>0

def fingerprint(row): return sha(json.dumps(row,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii'))

def receipt_bytes(raw,item):
    """Binding must reside in the raw envelope as well as the index.
    The original evidence string is opaque; this never validates its signature.
    """
    envelope=read(raw)
    shape(envelope,('binding','original_evidence','original_evidence_sha256'),'RECEIPT_ENVELOPE_FIELDS')
    demand(envelope['binding']=={k:v for k,v in item.items() if k!='sha256'},'RAW_RECEIPT_BINDING')
    demand(type(envelope['original_evidence']) is str and envelope['original_evidence'] and envelope['original_evidence_sha256']==sha(envelope['original_evidence'].encode('utf8')),'ORIGINAL_EVIDENCE_DIGEST')

def unique_id(item,seen):
    value=item['receipt_id']; demand(type(value) is str and ID.fullmatch(value) and value not in seen,'RECEIPT_ID_REPLAY'); seen.add(value)


def validate(record, artifacts, eng, *, now_ns, protocol_bytes, workplan_bytes):
    """Check candidate record against actual bytes, not authenticity/signatures.
    now_ns must be independently sourced in any real integration. All outputs
    are pending independent external verification; caller cannot turn it into an approval.
    """
    shape(record,('batch','version','scope','a2','old_balance_transfer','human_cap','external_cap','permission_items','governance_sha256','proposal_sha256','plan_sha256','governance_effective_ns','protocol_effective_ns','global_exit_ns','seats','receipts'), 'RECORD_FIELDS')
    demand(record['batch']==BATCH and record['version']==VERSION and record['scope']==SCOPE and record['a2'] is False and record['old_balance_transfer'] is False,'SCOPE_OR_OLD_BATCH')
    demand(type(record['human_cap']) is int and record['human_cap']==0 and type(record['external_cap']) is int and record['external_cap']==0,'EXTERNAL_OR_HUMAN_BUDGET')
    demand(type(protocol_bytes) is bytes and protocol_bytes and type(workplan_bytes) is bytes and workplan_bytes,'MISSING_CANDIDATE_BYTES')
    # Bind to the module's exact on-disk candidate, not caller-selected proposal.
    root=Path(__file__).resolve().parent
    demand(protocol_bytes==(root/'proposal.md').read_bytes() and workplan_bytes==(root/'workplan.json').read_bytes(),'CANDIDATE_BYTES_CHANGED')
    demand(sha((root.parents[4]/'governance/research-validation.md').read_bytes())==GOV,'GOVERNANCE_FILE_DRIFT')
    prior=root.parent/'v0.3'
    demand(all((prior/name).is_file() and not (prior/name).is_symlink()
               and sha((prior/name).read_bytes())==digest for name,digest in PRIOR.items()),'PREDECESSOR_OBJECT_DRIFT')
    plan=read(workplan_bytes)
    expected=read((prior/'workplan.json').read_bytes())
    expected.update(version=VERSION, previous_proposal_sha256=PRIOR['proposal.md'],
                    previous_plan_sha256=PRIOR['workplan.json'])
    demand(plan==expected,'PREDECESSOR_PLAN_BINDING')
    demand(record['permission_items']==['candidate_math','candidate_constructed_inputs','candidate_sampling_design'],'PERMISSION_ITEMS_OUTSIDE_SCOPE')
    demand(record['governance_sha256']==GOV and record['proposal_sha256']==sha(protocol_bytes) and record['plan_sha256']==sha(workplan_bytes),'DOCUMENT_HASH_MISMATCH')
    demand(sha(Path(eng.__file__).read_bytes())==ENG_SHA,'UNREVIEWED_ENG_INTERFACE')
    g,p,z=(record[k] for k in ('governance_effective_ns','protocol_effective_ns','global_exit_ns'))
    demand(all(integer(x) for x in (g,p,z,now_ns)) and g<=p<=now_ns<z,'NOT_EFFECTIVE_OR_POOL_EXPIRED')
    demand(type(record['seats']) is list and len(record['seats'])==6,'SIX_ASSIGNED_SEATS')
    roles=[]
    for seat in record['seats']:
        shape(seat,('role','session','lane','reserve','factor_numerator','factor_denominator','start_ns','global_exit_ns'),'SEAT_SHAPE')
        demand(type(seat['role']) is str and seat['role'] in CAPS,'UNKNOWN_ROLE'); roles.append(seat['role'])
        demand(all(type(seat[k]) is str and ID.fullmatch(seat[k]) for k in ('session','lane')),'NONCANONICAL_IDENTITY')
        demand(integer(seat['start_ns']) and max(p,now_ns)<=seat['start_ns']<z and seat['global_exit_ns']==z,'EARLY_OR_EXPIRED_DISPATCH')
    demand(set(roles)==set(CAPS) and len(set(roles))==6,'ROLE_COVERAGE')
    demand(type(artifacts) is dict and type(record['receipts']) is dict and set(artifacts)==set(record['receipts']) and set(artifacts)<=PRE,'PRE_ONLY_RECEIPTS')
    ids=set()
    for kind,item in record['receipts'].items():
        shape(item,('sha256','issued_ns','batch','kind','proposal_sha256','plan_sha256','receipt_id','governance_effective_ns','protocol_effective_ns'),'RECEIPT_SHAPE')
        unique_id(item,ids)
        demand(item['governance_effective_ns']==g and item['protocol_effective_ns']==p,'EFFECTIVE_TIME_BINDING')
        demand(item['batch']==BATCH and item['kind']==kind and item['proposal_sha256']==record['proposal_sha256'] and item['plan_sha256']==record['plan_sha256'],'RECEIPT_BINDING')
        demand(type(item['sha256']) is str and HEX.fullmatch(item['sha256']) and type(artifacts[kind]) is bytes and artifacts[kind] and sha(artifacts[kind])==item['sha256'],'RECEIPT_HASH_MISMATCH')
        demand(integer(item['issued_ns']) and g<=item['issued_ns']<=now_ns,'FUTURE_OR_PRE_GOVERNANCE_RECEIPT')
        if kind!='authority': demand(item['issued_ns']>=p,'PRE_PROTOCOL_RECEIPT')
        receipt_bytes(artifacts[kind],item)
    # The protocol and authority raw receipt may contain signed envelope(s),
    # not merely the text or a claimed hash. Authenticity must be independently established.
    result=eng.inventory(role_caps=CAPS,total_cap=5400,seats=record['seats'],evidence=artifacts)
    demand(result.get('dispatch_authorized') is False,'UNEXPECTED_ENG_AUTHORIZATION')
    return {'batch': BATCH,'module_status': result['status'],'shared_inventory': result,
            'authority_signature_verified':False,'protocol_signature_verified':False,
            'per_item_permission_verified':False,'model_snapshot_verified':False,
            'pre_record_sha256':fingerprint(record), 'external_effective_time_verified':False,
            'dispatch_authorized':False,'actual_batch_started':False}

def load_actual_eng():
    # Candidate fails closed if not yet installed or changed; no fallback.
    from engineering import autonomous_admission
    return autonomous_admission

def inspect_seal(record, artifacts, pre_record, pre_artifacts, eng, *, now_ns,
                 pre_now_ns, protocol_bytes, workplan_bytes, result_bytes, dispatch_bytes):
    """Recompute pre-inventory from raw records/evidence, not caller result.
    Completeness is shape only. Stable receipt IDs must also be checked against
    the actual shared ledger across calls before any real admission/settlement.
    """
    demand(integer(pre_now_ns) and integer(now_ns) and pre_now_ns<=now_ns,'PRE_CLOCK_ORDER')
    pre=validate(pre_record,pre_artifacts,eng,now_ns=pre_now_ns,
                 protocol_bytes=protocol_bytes,workplan_bytes=workplan_bytes)
    demand(pre['module_status']=='AWAIT_EXTERNAL_VERIFICATION','PRE_MISSING_EVIDENCE')
    shared=pre['shared_inventory']
    shape(record,('batch','allocation_shape_sha256','pre_record_sha256','role','session','lane','actual_start_ns','actual_end_ns','input_lock_sha256','authority_sha256','protocol_receipt_sha256','clock_origin_sha256','atomic_reservation_sha256','dispatch_receipt','output_sha256','receipts'),'SEAL_FIELDS')
    demand(record['batch']==BATCH and record['allocation_shape_sha256']==shared['allocation_shape_sha256'] and record['pre_record_sha256']==pre['pre_record_sha256'],'SEAL_BATCH_BINDING')
    roles={s['role']:s for s in shared['seat_deadlines_shape']}
    seat=roles.get(record['role'])
    demand(seat is not None and seat['session']==record['session'] and seat['lane']==record['lane'],'UNKNOWN_SESSION')
    for key,kind in [('input_lock_sha256','input-lock'),('authority_sha256','authority'),('protocol_receipt_sha256','protocol'),('clock_origin_sha256','clock-origin'),('atomic_reservation_sha256','atomic-reservation')]:
        demand(record[key]==pre_record['receipts'][kind]['sha256'],'INDEPENDENT_PRE_ANCHOR_CHANGED')
    demand(type(result_bytes) is bytes and result_bytes and sha(result_bytes)==record['output_sha256'],'SEALED_OUTPUT_HASH')
    start,end=record['actual_start_ns'],record['actual_end_ns']
    demand(all(integer(x) for x in (start,end,now_ns)) and seat['start_ns']<=start<end<=min(seat['latest_exit_ns'],now_ns),'SEAL_WINDOW')
    demand(type(record['receipts']) is dict and type(artifacts) is dict and set(record['receipts'])==set(artifacts)==POST,'POST_ONLY_COMPLETE')
    ids={i['receipt_id'] for i in pre_record['receipts'].values()}; previous=start; previous_sealed=end
    common=('batch','allocation_shape_sha256','pre_record_sha256','role','session','lane','input_lock_sha256','authority_sha256','protocol_receipt_sha256','clock_origin_sha256','atomic_reservation_sha256','actual_start_ns')
    dispatch=record['dispatch_receipt']
    shape(dispatch,('sha256','receipt_id','kind','issued_ns','latest_exit_ns',*common),'DISPATCH_RECEIPT_FIELDS')
    unique_id(dispatch,ids)
    demand(dispatch['kind']=='actual-dispatch' and all(dispatch[x]==record[x] for x in common) and dispatch['latest_exit_ns']==seat['latest_exit_ns'],'DISPATCH_BINDING')
    demand(integer(dispatch['issued_ns']) and dispatch['issued_ns']==start and pre_now_ns<=start<seat['latest_exit_ns'],'DISPATCH_TIME')
    demand(type(dispatch_bytes) is bytes and dispatch_bytes and dispatch['sha256']==sha(dispatch_bytes),'DISPATCH_HASH')
    receipt_bytes(dispatch_bytes,dispatch)
    bound=(*common,'actual_end_ns')
    independent_issuers=set()
    for k in POST_ORDER:
        item=record['receipts'][k]
        shape(item,('sha256','issued_ns','sealed_ns','receipt_id','kind','issuer_role','issuer_session','output_sha256','dispatch_sha256',*bound),'SEAL_RECEIPT_FIELDS')
        unique_id(item,ids)
        demand(item['kind']==k and all(item[x]==record[x] for x in bound) and item['dispatch_sha256']==dispatch['sha256'],'POST_RECEIPT_BINDING')
        issuer=roles.get(item['issuer_role'])
        demand(issuer is not None and issuer['session']==item['issuer_session'],'POST_ISSUER_IDENTITY')
        if k in POST_ORDER[:4]: demand(issuer['role']==seat['role'],'POST_SUBJECT_ISSUER')
        else:
            demand(issuer['role']!=seat['role'] and issuer['role'] not in independent_issuers,'POST_INDEPENDENCE_REPLAY')
            independent_issuers.add(issuer['role'])
        demand(item['output_sha256']==(None if k in POST_ORDER[:3] else record['output_sha256']),'POST_OUTPUT_BINDING')
        demand(type(artifacts[k]) is bytes and artifacts[k] and item['sha256']==sha(artifacts[k]),'SEAL_HASH')
        receipt_bytes(artifacts[k],item)
        lower=start if k in {'start','activity'} else end
        demand(integer(item['issued_ns']) and max(lower,previous)<=item['issued_ns']<=now_ns and (k=='start' or item['issued_ns']>previous),'SEAL_RECEIPT_TIME_ORDER')
        if k in {'start','activity'}: demand(item['issued_ns']<=end,'POST_START_ACTIVITY_AFTER_EXIT')
        if k=='start': demand(item['issued_ns']==start,'START_EVENT_TIME_MISMATCH')
        if k=='termination': demand(item['issued_ns']==end,'TERMINATION_EVENT_TIME_MISMATCH')
        demand(integer(item['sealed_ns']) and max(end,item['issued_ns'],previous_sealed)<=item['sealed_ns']<=now_ns and (k=='start' or item['sealed_ns']>previous_sealed),'SEAL_ENVELOPE_TIME_ORDER')
        previous=item['issued_ns']; previous_sealed=item['sealed_ns']
    charge=eng.ceiling_charge_seconds(end-start,seat['factor_numerator'],seat['factor_denominator'])
    demand(charge<=seat['reserve'],'SEAL_OVER_RESERVE')
    return {'status':'AWAIT_EXTERNAL_VERIFICATION','charge_shape_conservative_seconds':charge,'actual_usage_verified':False,'science_accepted':False,'dispatch_authorized':False,'cross_record_replay_verified':False,'external_effective_time_verified':False,'clock_source_verified':False,'actual_dispatch_verified':False}
