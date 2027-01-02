"""Read-only adapters for legacy M5 screening CSVs; never infer eligibility."""
import csv, hashlib
from pathlib import Path

PREP_FIELDS={'case_id','organization_id','cluster_id','kind','stratum','original_cutoff','proposal_version','source_basis','scope','evidence_availability','permission_status','permission_reference','blindability','config_screen_status','screen_status','screen_reason','coordinator','registered_at'}


def _cell(value):
    if isinstance(value, list):
        return ''
    return (value or '').strip()


def adapt_prep_csv(path):
    path=Path(path)
    errors=[]
    rows=[]; seen=set()
    with path.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        fieldnames=list(reader.fieldnames or [])
        if not fieldnames:
            errors.append(f'{path}: missing header')
        duplicates=sorted({name for name in fieldnames if fieldnames.count(name)>1})
        if duplicates:
            errors.append(f'{path}: duplicate columns {duplicates}')
        unknown=sorted(set(fieldnames)-PREP_FIELDS-{''})
        if unknown:
            errors.append(f'{path}: unknown columns {unknown}')
        fields=set(fieldnames)
        missing=PREP_FIELDS-fields
        if missing: errors.append(f'{path}: missing columns {sorted(missing)}')
        header_ok=bool(fieldnames) and not duplicates
        if header_ok:
            for row in reader:
                line=reader.line_num
                extra=row.get(None)
                if extra:
                    errors.append(f'{path}:{line}: extra columns')
                    continue
                if any(row.get(name) is None for name in fieldnames):
                    errors.append(f'{path}:{line}: missing trailing fields')
                preserved={name:('' if row.get(name) is None else row.get(name)) for name in fieldnames}
                cid=_cell(preserved.get('case_id'))
                if not cid: errors.append(f'{path}:{line}: case_id is empty'); continue
                if cid in seen: errors.append(f'{path}:{line}: duplicate case_id {cid}')
                seen.add(cid)
                rows.append({'id':cid,'legacy_source':str(path),'source_row':line,'admission':'unknown','calculation_eligible':False,'population':'candidate','missing_fields':[k for k,v in preserved.items() if k!='case_id' and not _cell(v)], 'legacy_values':preserved})
    rel=path.as_posix(); digest=hashlib.sha256(path.read_bytes()).hexdigest(); study=path.parent.name
    cases=[{'id':r['id'],'admission':'unknown','calculation_eligible':False,'configuration_status':'unknown','evidence_ids':[],'population':'candidate','reason':'legacy screening data requires explicit protocol review; adapter does not infer eligibility','legacy_fields':r['legacy_values']} for r in rows]
    index={'schema_version':'1.0.0','study_id':study,'stage':study,'status':'active','sources':[{'id':'legacy-screening-csv','path':rel,'kind':'csv','version':'legacy','sha256':digest}], 'cases':cases, 'missing_fields':[{'field':'evidence references / permission decision / case admission','state':'unknown','note':'legacy screening CSV is not a completed eligibility or evidence record'}]}
    return {'adapter':'mria-prep-csv/1.0.0','source':rel,'rows':rows,'index':index,'errors':errors,'eligibility_inferred':False}
