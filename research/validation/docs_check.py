"""Documentation checks; deterministic local checks are blocking, web probes are advisory."""
from __future__ import annotations
import hashlib, json, re, urllib.error, urllib.request, zipfile
from pathlib import Path
from urllib.parse import unquote, urlsplit

TERM_FILE=Path(__file__).resolve().parents[2]/'docs/ci/terms-v1.json'


def links(markdown: str, source: Path, root: Path):
    # Reuse the repository's established percent-decoding/anchor checker.
    from engineering.governance_check import check_markdown_text
    return check_markdown_text(markdown,source,root)


def markdown_lint(text: str, source='document.md'):
    errors=[]; warnings=[]
    fence=None; previous=0; lines=text.splitlines(); code_lines=set()
    for n,line in enumerate(lines,1):
        if line.rstrip()!=line: errors.append(f'{source}:{n}: trailing whitespace')
        marker=re.match(r'^\s*(`{3,}|~{3,})',line)
        if marker:
            code_lines.add(n-1)
            token=marker.group(1)
            if fence is None: fence=(token[0],len(token))
            elif token[0]==fence[0] and len(token)>=fence[1]: fence=None
            continue
        if fence is not None: code_lines.add(n-1); continue
        m=re.match(r'^(#{1,6})\s+',line)
        if m:
            level=len(m.group(1))
            if previous and level>previous+1: errors.append(f'{source}:{n}: heading level jumps from {previous} to {level}')
            previous=level
    if fence is not None: errors.append(f'{source}: unclosed fenced code block')
    for i,line in enumerate(lines):
        if i in code_lines: continue
        if i==0 or '|' not in line or not re.match(r'^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)*\|?\s*$',line): continue
        header=lines[i-1]
        if '|' not in header: errors.append(f'{source}:{i+1}: table separator has no preceding header'); continue
        expected=len([x for x in header.strip().strip('|').split('|')])
        separator=len([x for x in line.strip().strip('|').split('|')])
        if expected!=separator: errors.append(f'{source}:{i}: Markdown table header/separator column count differs')
        row=i+1
        while row<len(lines) and lines[row].strip() and '|' in lines[row]:
            actual=len(lines[row].strip().strip('|').split('|'))
            if actual!=expected: errors.append(f'{source}:{row+1}: Markdown table row has {actual} columns; expected {expected}')
            row+=1
    if text and not text.endswith('\n'): warnings.append(f'{source}: missing final newline')
    return errors,warnings


def terminology(markdown: str, source='document.md'):
    data=json.loads(TERM_FILE.read_text(encoding='utf8')); warnings=[]
    for term,replacement in data['deprecated'].items():
        if term in markdown: warnings.append(f'{source}: terminology {term!r}; prefer {replacement}')
    return warnings


def citation_errors(markdown: str, index: dict, source='document.md'):
    errors=[]; evidence={x['id']:x for x in index.get('evidence',[]) if isinstance(x,dict) and x.get('id')}
    cited=re.findall(r'\[@EVIDENCE:([A-Za-z0-9_.:-]+)\]',markdown)
    for eid in cited:
        if eid not in evidence: errors.append(f'{source}: citation references unknown evidence id {eid}')
    for eid in set(cited):
        if eid in evidence and evidence[eid].get('state')!='available': errors.append(f'{source}: citation {eid} state is {evidence[eid].get("state")}, not available')
    return errors


def document_completeness(kind, markdown):
    required={'research_report':['研究问题','方法','结果','局限'],'protocol':['研究问题','纳入','排除','统计'],'acceptance':['验收条件','证据','授权']}.get(kind,[])
    missing=[x for x in required if x not in markdown]
    return [f'{kind}: missing required section marker {x}' for x in missing]


def version_consistency(policy: dict, schema: dict, root: Path, indexes=()):
    errors=[]; schema_rel=policy.get('schema'); schema_version=schema.get('properties',{}).get('schema_version',{}).get('const')
    if not schema_rel or not (root/schema_rel).is_file(): errors.append(f'version policy schema target is missing: {schema_rel!r}')
    if not schema_version or policy.get('version')!=schema_version: errors.append(f'policy version {policy.get("version")!r} differs from schema version {schema_version!r}')
    source=policy.get('source','')
    source_path,_,symbol=source.partition(':')
    if not source_path or not (root/source_path).is_file(): errors.append(f'version policy source is missing: {source!r}')
    elif symbol and symbol not in (root/source_path).read_text(encoding='utf8',errors='replace'): errors.append(f'version policy source symbol is missing: {source!r}')
    supported=policy.get('supported_schema_versions',[policy.get('version')])
    if not isinstance(supported,list) or schema_version not in supported: errors.append(f'current schema version {schema_version!r} is not listed as supported')
    for i,index in enumerate(indexes):
        version=index.get('schema_version')
        if version not in supported: errors.append(f'indexes[{i}].schema_version: unsupported version {version!r}')
    return errors


def has_stat_placeholders(markdown: str):
    found=False; fence=None
    for line in markdown.splitlines():
        marker=re.match(r'^\s*(`{3,}|~{3,})',line)
        if marker:
            token=marker.group(1)
            if fence is None: fence=(token[0],len(token))
            elif token[0]==fence[0] and len(token)>=fence[1]: fence=None
            continue
        if fence is not None: continue
        if '{{stat:' in re.sub(r'(`+).*?\1','',line): found=True
    return found


def render_statistics(markdown: str, index: dict, required_names=()):
    """Render `{{stat:name}}` from one index and fail on missing/ambiguous names."""
    rows=index.get('statistics',[]); values={}; errors=[]
    if not isinstance(rows,list): return markdown,['statistics must be an array']
    for row in rows:
        if not isinstance(row,dict): errors.append('statistics row must be an object'); continue
        name=row.get('name')
        if not name: continue
        if name in values: errors.append(f'duplicate statistic name {name!r} is ambiguous')
        values[name]=row.get('value')
    used=set()
    def replace(match):
        name=match.group(1); used.add(name)
        if name not in values:
            errors.append(f'unknown statistic placeholder {name!r}'); return match.group(0)
        return str(values[name])
    rendered_lines=[]; fence=None
    for line in markdown.splitlines(keepends=True):
        marker=re.match(r'^\s*(`{3,}|~{3,})',line)
        if marker:
            token=marker.group(1)
            if fence is None: fence=(token[0],len(token))
            elif token[0]==fence[0] and len(token)>=fence[1]: fence=None
            rendered_lines.append(line); continue
        if fence is not None:
            rendered_lines.append(line); continue
        parts=re.split(r'(`+.*?`+)',line)
        for i,part in enumerate(parts):
            if i%2==0: part=re.sub(r'\{\{stat:([A-Za-z0-9_.:-]+)\}\}',replace,part)
            rendered_lines.append(part)
    rendered=''.join(rendered_lines)
    if not isinstance(required_names,(list,tuple,set)): errors.append('required statistic names must be an array'); required_names=[]
    for name in required_names:
        if name not in used: errors.append(f'report must use {{stat:{name}}} for its structured value')
    return rendered,errors


def build_bundle(root: Path, out: Path, generated_files=None):
    root=root.resolve(); out=out.resolve(); generated={'research-ci','docs-ci','research-ci-local','docs-ci-local','ci-report'}
    files=sorted(p for p in root.rglob('*') if p.is_file() and p.suffix.lower() in {'.md','.json'} and '.git' not in p.parts and not generated.intersection(p.relative_to(root).parts) and out not in p.parents)
    entries=[]; built=[]
    for p in files: entries.append({'path':p.relative_to(root).as_posix(),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'bytes':p.stat().st_size})
    for rel,content in sorted((generated_files or {}).items()):
        data=content.encode('utf8'); built.append({'path':f'_generated/{rel}','sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)})
    out.mkdir(parents=True,exist_ok=True); manifest={'format':'mria-docs-bundle/1','files':entries,'generated_files':built,'count':len(entries)+len(built)}
    (out/'document-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    archive=out/'mria-docs-bundle.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        z.writestr('document-manifest.json',(out/'document-manifest.json').read_bytes())
        for p in files:
            info=zipfile.ZipInfo(p.relative_to(root).as_posix(),(1980,1,1,0,0,0)); info.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(info,p.read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
        for rel,content in sorted((generated_files or {}).items()):
            info=zipfile.ZipInfo(f'_generated/{rel}',(1980,1,1,0,0,0)); info.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(info,content.encode('utf8'),compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    return manifest, hashlib.sha256(archive.read_bytes()).hexdigest()


def external_link_report(root: Path, timeout=5):
    urls=set()
    for p in root.rglob('*.md'):
        if '.git' in p.parts: continue
        urls.update(x for x in re.findall(r'(?<!!)\[[^\]]*\]\(([^)]+)\)',p.read_text(encoding='utf8',errors='replace')) if x.startswith(('http://','https://')))
    rows=[]
    for url in sorted(urls):
        category='ok'; detail=''
        try:
            req=urllib.request.Request(url,method='HEAD',headers={'User-Agent':'M-RIA-doc-check/1'})
            with urllib.request.urlopen(req,timeout=timeout) as response:
                status=response.status
                if status>=400: category='temporary' if status>=500 or status==429 else 'permanent'
                detail=f'HTTP {status}'
        except urllib.error.HTTPError as ex:
            if ex.code in (405,501):
                try:
                    req=urllib.request.Request(url,method='GET',headers={'User-Agent':'M-RIA-doc-check/1','Range':'bytes=0-0'})
                    with urllib.request.urlopen(req,timeout=timeout) as response:
                        category='ok' if response.status<400 else ('temporary' if response.status>=500 or response.status==429 else 'permanent')
                        detail=f'GET HTTP {response.status} after HEAD HTTP {ex.code}'
                except urllib.error.HTTPError as fallback:
                    category='temporary' if fallback.code>=500 or fallback.code==429 else ('access_limited' if fallback.code in (401,403) else 'permanent'); detail=f'GET HTTP {fallback.code} after HEAD HTTP {ex.code}'
                except Exception as fallback:
                    category='temporary'; detail=f'GET {type(fallback).__name__} after HEAD HTTP {ex.code}'
            else:
                category='temporary' if ex.code>=500 or ex.code==429 else ('access_limited' if ex.code in (401,403) else 'permanent'); detail=f'HTTP {ex.code}'
        except Exception as ex: category='temporary'; detail=type(ex).__name__
        rows.append({'url':url,'category':category,'detail':detail})
    return rows


def traceability_index(indexes):
    """Generate a stable graph using only IDs supplied by migrated indexes."""
    nodes={}; edges=set()
    def ref(study,kind,ident):
        return f'study:{study}/{kind}:{ident}' if study and ident else None
    def node(study,kind,ident,label=None):
        ident_ref=ref(study,kind,ident)
        if ident_ref: nodes[ident_ref]={'id':ident_ref,'type':kind,'study_id':study,'label':label or ident}
        return ident_ref
    def edge(a,b,relation):
        if a and b: edges.add((a,b,relation))
    for ix in indexes:
        sid=ix.get('study_id'); study=node(sid,'study',sid,sid)
        for s in ix.get('sources',[]): source=node(sid,'source',s.get('id'),s.get('path')); edge(study,source,'has_source')
        for e in ix.get('evidence',[]):
            evidence=node(sid,'evidence',e.get('id')); edge(ref(sid,'source',e.get('source_id')),evidence,'documents')
        for c in ix.get('cases',[]):
            case=node(sid,'case',c.get('id'))
            for eid in c.get('evidence_ids',[]): edge(ref(sid,'evidence',eid),case,'supports_case')
        for m in ix.get('metrics',[]):
            metric=node(sid,'metric',f'{m.get("case_id")}:{m.get("metric")}'); edge(ref(sid,'case',m.get('case_id')),metric,'measured_as')
            for eid in m.get('evidence_ids',[]): edge(ref(sid,'evidence',eid),metric,'supports_measurement')
        for r in (ix.get('experiment') or {}).get('records',[]):
            experiment=node(sid,'experiment',f'{r.get("case_id")}:{r.get("arm")}:{r.get("reviewer_id","")}'); edge(ref(sid,'case',r.get('case_id')),experiment,'scored_in')
        for s in ix.get('statistics',[]):
            statistic=node(sid,'statistic',s.get('name'))
            for cid in s.get('case_ids',[]): edge(ref(sid,'case',cid),statistic,'input_to')
        for r in ix.get('results',[]):
            result=node(sid,'result',r.get('id'))
            for sn in r.get('statistic_names',[]): edge(ref(sid,'statistic',sn),result,'computed_into')
            for cid in r.get('case_ids',[]): edge(ref(sid,'case',cid),result,'input_to')
        for c in ix.get('conclusions',[]):
            conclusion=node(sid,'conclusion',c.get('id'),c.get('text'))
            for eid in c.get('evidence_ids',[]): edge(ref(sid,'evidence',eid),conclusion,'supports_conclusion')
            for cid in c.get('experiment_case_ids',[]): edge(ref(sid,'case',cid),conclusion,'interprets_case')
            for rid in c.get('result_ids',[]): edge(ref(sid,'result',rid),conclusion,'based_on')
            for sn in c.get('statistic_names',[]): edge(ref(sid,'statistic',sn),conclusion,'based_on')
        for d in ix.get('documents',[]):
            document=node(sid,'document',d.get('id'),d.get('path'))
            for cid in d.get('claim_ids',[]): edge(ref(sid,'conclusion',cid),document,'reported_in')
    return {'format':'mria-research-traceability/1.0.0','index_count':len(indexes),'nodes':sorted(nodes.values(),key=lambda x:x['id']),'edges':[{'from':a,'to':b,'relation':r} for a,b,r in sorted(edges)],'academic_validity_assessed':False}
