"""Read-only adapters for legacy M5 screening CSVs; never infer eligibility."""
import csv, hashlib
from pathlib import Path

PREP_FIELDS={'case_id','organization_id','cluster_id','kind','stratum','original_cutoff','proposal_version','source_basis','scope','evidence_availability','permission_status','permission_reference','blindability','config_screen_status','screen_status','screen_reason','coordinator','registered_at'}


def adapt_prep_csv(path):
    path=Path(path)
    with path.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        fields=set(reader.fieldnames or [])
        errors=[]
        missing=PREP_FIELDS-fields
        if missing: errors.append(f'{path}: missing columns {sorted(missing)}')
        rows=[]; seen=set()
        for line,row in enumerate(reader,2):
            cid=(row.get('case_id') or '').strip()
            if not cid: errors.append(f'{path}:{line}: case_id is empty'); continue
            if cid in seen: errors.append(f'{path}:{line}: duplicate case_id {cid}')
            seen.add(cid)
            rows.append({'id':cid,'legacy_source':str(path),'source_row':line,'admission':'unknown','calculation_eligible':False,'population':'candidate','missing_fields':[k for k,v in row.items() if k!='case_id' and not (v or '').strip()], 'legacy_values':row})
    rel=path.as_posix(); digest=hashlib.sha256(path.read_bytes()).hexdigest(); study=path.parent.name
    cases=[{'id':r['id'],'admission':'unknown','calculation_eligible':False,'configuration_status':'unknown','evidence_ids':[],'population':'candidate','reason':'legacy screening data requires explicit protocol review; adapter does not infer eligibility','legacy_fields':r['legacy_values']} for r in rows]
    index={'schema_version':'1.0.0','study_id':study,'stage':study,'status':'active','sources':[{'id':'legacy-screening-csv','path':rel,'kind':'csv','version':'legacy','sha256':digest}], 'cases':cases, 'missing_fields':[{'field':'evidence references / permission decision / case admission','state':'unknown','note':'legacy screening CSV is not a completed eligibility or evidence record'}]}
    return {'adapter':'mria-prep-csv/1.0.0','source':rel,'rows':rows,'index':index,'errors':errors,'eligibility_inferred':False}
