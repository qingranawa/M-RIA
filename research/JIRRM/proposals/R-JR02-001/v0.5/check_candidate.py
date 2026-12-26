"""JR02 v0.5 scope/receipt shape adapter; never runs science or starts work."""
import hashlib,json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parent
BATCH='JR02-AUTO-20261226-A'
CAPS={'execution':3000,'evidence':900,'mathematics':1200,'adversarial':900,'final':900,'coordination':300}
MANIFEST='9fd09cff4d63f3b6f198930f304bee23ad1796a0201696e6f19032b9c123312f'
PLAN='4df6175562893394674f29acc136d0519eeda23eb9f52f23230ae32ae3a4a58e'
PROPOSAL='2c5fa69332930b659c7c1598247bb5d30bd94687b83cf692fbe5bab4a6d52713'
ENG='47cdc4d014c615d81076b9ac64d6a71caf1470e20b440bf5147e839167204474'
LEDGER='8d3b4b1b63c81c53c61ccfcfc34aabb522ed65bb7c43821969d08dd3c7026a40'
RES='800ce07326e8bf82bb3ef11357e092719ac17147'
RES_NS=1798280090*10**9 # official merge UTC 2026-12-26T10:14:50Z
SCOPES=['jr02_original_theory','historical_recovery','independent_reproduction','construct_boundary_redo']
EXTRA={'historical-disposition','route-protection'}
ID=re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,95}\Z')

def require(ok,reason):
    if not ok:raise ValueError(reason)
def sha(b):return hashlib.sha256(b).hexdigest()
def shape(v,keys,reason):require(type(v) is dict and set(v)==set(keys),reason)
def pos(v):return type(v) is int and v>0
def unique(pairs):
    out={}
    for k,v in pairs: require(k not in out,'DUPLICATE_KEY');out[k]=v
    return out
def bad(x):raise ValueError('NONFINITE')
def read(raw):return json.loads(raw,object_pairs_hook=unique,parse_constant=bad)

def verify_candidate(base,prior):
    """Read exact candidate and fixed inputs only. No old scripts executed."""
    files={'proposal.md':PROPOSAL,'workplan.json':PLAN,'input-manifest.json':MANIFEST}
    for p,h in files.items():require(sha((ROOT/p).read_bytes())==h,'CANDIDATE_FILE_DRIFT')
    plan=read((ROOT/'workplan.json').read_bytes()); m=read((ROOT/'input-manifest.json').read_bytes()); shape(prior,{'v0.3','v0.4'},'PRIOR_BYTES')
    for version,raw in prior.items():require(type(raw) is bytes and sha(raw)==m['prior_candidate_source_digests'][version],'PRIOR_DRIFT')
    root=Path(base)
    require(m['input_count']==65 and len(m['inputs'])==65 and len({x['path'] for x in m['inputs']})==65,'INPUT_DENOMINATOR')
    for x in m['inputs']:
        p=root/x['path'];raw=p.read_bytes();require(p.is_file() and len(raw)==x['size_bytes'] and sha(raw)==x['sha256'],'INPUT_DRIFT:'+x['path'])
    return {'state':plan['state'],'input_count':65,'science_started':False,'dispatch_authorized':False}

def inspect(record,artifacts,eng,ledger,*,now_ns):
    """Only pre-dispatch shape. Actual atomic allocation/receipt validation
    belongs to the shared ledger and independent platform authority. Never
    reuse these as post-execution records or as a permit to execute.
    """
    for name,h in {'proposal.md':PROPOSAL,'workplan.json':PLAN,'input-manifest.json':MANIFEST}.items():require(sha((ROOT/name).read_bytes())==h,'CANDIDATE_FILE_DRIFT')
    require(sha(Path(eng.__file__).read_bytes())==ENG and sha(Path(ledger.__file__).read_bytes())==LEDGER,'SHARED_SOURCE_DRIFT')
    shape(record,('batch','version','scope','governance','proposal_sha256','plan_sha256','manifest_sha256','old_pool_balance','old_pool_actual','closed_transfer','human_cap','external_cap','allow_jr03','allow_real_data','allow_formal_model','effective_ns','adjudication_ns','global_exit_ns','seats','receipts'),'RECORD_SHAPE')
    require(record['batch']==BATCH and record['version']=='v0.5' and record['scope']==SCOPES and record['governance']==RES and record['proposal_sha256']==PROPOSAL and record['plan_sha256']==PLAN and record['manifest_sha256']==MANIFEST,'SCOPE_OR_HASH')
    require(record['old_pool_balance'] is None and record['old_pool_actual'] is None and all(type(record[k]) is int and record[k]==0 for k in ('closed_transfer','human_cap','external_cap')) and all(record[k] is False for k in ('allow_jr03','allow_real_data','allow_formal_model')),'HISTORICAL_OR_SCOPE_ESCAPE')
    g,a,z=(record[k] for k in ('effective_ns','adjudication_ns','global_exit_ns'))
    require(all(pos(x) for x in (g,a,z,now_ns)) and RES_NS<=g<=a<=now_ns<z,'PRE_EFFECTIVE_OR_EXPIRED')
    require(type(record['seats']) is list and len(record['seats'])==6,'SIX_ROLES_REQUIRED')
    for seat in record['seats']:
        require(type(seat) is dict and all(type(seat.get(k)) is str and ID.fullmatch(seat[k]) for k in ('role','session','lane')),'SEAT_IDENTITY')
        require(pos(seat.get('start_ns')) and now_ns<=seat['start_ns']<z and seat.get('global_exit_ns')==z,'SEAT_WINDOW')
    require(type(record['receipts']) is dict and type(artifacts) is dict and set(artifacts)==set(record['receipts']) and set(artifacts)<=eng.PRE_DISPATCH|EXTRA,'PRE_ONLY_RECEIPTS')
    seen=set()
    for k,meta in record['receipts'].items():
        shape(meta,('receipt_id','kind','sha256','batch','effective_ns','adjudication_ns','issued_ns','proposal_sha256','plan_sha256','manifest_sha256'),'RECEIPT_SHAPE')
        rid=meta['receipt_id'];require(type(rid) is str and ID.fullmatch(rid) and rid.casefold() not in seen,'RECEIPT_REPLAY');seen.add(rid.casefold())
        require(meta['kind']==k and meta['batch']==BATCH and meta['effective_ns']==g and meta['adjudication_ns']==a and meta['proposal_sha256']==PROPOSAL and meta['plan_sha256']==PLAN and meta['manifest_sha256']==MANIFEST,'RECEIPT_BINDING')
        require(pos(meta['issued_ns']) and RES_NS<=meta['issued_ns']<=now_ns,'FUTURE_OR_OLD_RECEIPT')
        if k not in {'authority','protocol','historical-disposition','route-protection'}:require(meta['issued_ns']>=g,'PRE_PROTOCOL_RECEIPT')
        raw=artifacts[k];require(type(raw) is bytes and raw and sha(raw)==meta['sha256'],'RECEIPT_HASH')
        shell=read(raw);shape(shell,('binding','original_evidence','original_evidence_sha256'),'RAW_RECEIPT_SHAPE')
        require(shell['binding']=={n:v for n,v in meta.items() if n!='sha256'} and type(shell['original_evidence']) is str and shell['original_evidence'] and sha(shell['original_evidence'].encode())==shell['original_evidence_sha256'],'RAW_RECEIPT_BINDING')
    inv=eng.inventory(role_caps=CAPS,total_cap=7200,seats=record['seats'],evidence={k:v for k,v in artifacts.items() if k in eng.PRE_DISPATCH})
    absent=sorted(EXTRA-set(artifacts));status='BLOCKED_MODULE_EVIDENCE' if absent else inv['status']
    require(inv['dispatch_authorized'] is False,'UNEXPECTED_SHARED_AUTHORIZATION')
    return {'status':status,'missing_module_evidence':absent,'shared_inventory':inv,'actual_approval_verified':False,'actual_resource_lock':False,'dispatch_authorized':False,'actual_usage':None,'science_started':False,'post_execution_evidence_accepted':False}
