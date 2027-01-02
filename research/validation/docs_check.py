"""Documentation checks; deterministic local checks are blocking, web probes are advisory."""
from __future__ import annotations
import fnmatch, hashlib, json, os, re, stat, subprocess, urllib.error, urllib.request, zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote, urlsplit

TERM_FILE=Path(__file__).resolve().parents[2]/'docs/ci/terms-v1.json'


def links(markdown: str, source: Path, root: Path, history=None):
    # Reuse the repository's established percent-decoding/anchor checker.
    from engineering.governance_check import check_markdown_text
    if history is None and (root / 'governance/frozen-assets-stage3.json').is_file():
        from engineering.governance_check import _gate_tree, _historical_markdown_context
        history = _historical_markdown_context(root, _gate_tree(root, 'HEAD'))
    return check_markdown_text(markdown,source,root,history)


def _markdown_table_columns(line):
    """Count cells separated by unescaped pipes, ignoring optional edge pipes."""
    text=line.strip()
    separators=[]
    backslashes=0
    for index,char in enumerate(text):
        if char=='\\':
            backslashes+=1
            continue
        if char=='|' and backslashes%2==0:
            separators.append(index)
        backslashes=0
    if not separators: return None
    return len(separators)+1-(separators[0]==0)-(separators[-1]==len(text)-1)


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
        expected=_markdown_table_columns(lines[i-1]) if i-1 not in code_lines else None
        if expected is None: errors.append(f'{source}:{i+1}: table separator has no preceding header'); continue
        separator=_markdown_table_columns(line)
        if expected!=separator: errors.append(f'{source}:{i}: Markdown table header/separator column count differs')
        row=i+1
        while row<len(lines) and row not in code_lines:
            actual=_markdown_table_columns(lines[row])
            if actual is None: break
            if actual!=expected: errors.append(f'{source}:{row+1}: Markdown table row has {actual} columns; expected {expected}')
            row+=1
    if text and not text.endswith('\n'): warnings.append(f'{source}: missing final newline')
    return errors,warnings


def terminology(markdown: str, source='document.md'):
    data=json.loads(TERM_FILE.read_text(encoding='utf8')); warnings=[]
    for term,replacement in data['deprecated'].items():
        if term in markdown: warnings.append(f'{source}: terminology {term!r}; prefer {replacement}')
    return warnings


def _markdown_lines(markdown):
    """Yield original lines and whether their contents are outside block code."""
    fence=None
    for line in markdown.splitlines(keepends=True):
        text=line.rstrip('\r\n')
        marker=re.match(r'^ {0,3}(\x60{3,}|~{3,})(.*)$',text)
        if marker:
            token,tail=marker.groups()
            if fence is None:
                fence=token
                yield line,False
                continue
            if token[0]==fence[0] and len(token)>=len(fence) and not tail.strip():
                fence=None
                yield line,False
                continue
        yield line,fence is None and not re.match(r'^(?: {4}| {0,3}\t)',text)


def _markdown_body_lines(markdown):
    for line,is_body in _markdown_lines(markdown):
        yield line.rstrip('\r\n') if is_body else ''


_INLINE_CODE=re.compile(r'(?<!\x60)(\x60+)(?!\x60).*?(?<!\x60)\1(?!\x60)')


def _markdown_parts(markdown):
    """Give all consumers the same code mask without changing literal text."""
    for line,is_body in _markdown_lines(markdown):
        if not is_body:
            yield line,False
            continue
        cursor=0
        for span in _INLINE_CODE.finditer(line):
            yield line[cursor:span.start()],True
            yield span[0],False
            cursor=span.end()
        yield line[cursor:],True


def cited_evidence_ids(markdown):
    return list(dict.fromkeys(
        eid for part,editable in _markdown_parts(markdown) if editable
        for eid in re.findall(r'\[@EVIDENCE:([A-Za-z0-9_.:-]+)\]',part)))


def citation_errors(markdown: str, index: dict, source='document.md'):
    errors=[]; evidence={x['id']:x for x in index.get('evidence',[]) if isinstance(x,dict) and x.get('id')}
    for eid in cited_evidence_ids(markdown):
        if eid not in evidence: errors.append(f'{source}: citation references unknown evidence id {eid}')
        elif evidence[eid].get('state')!='available': errors.append(f'{source}: citation {eid} state is {evidence[eid].get("state")}, not available')
    return errors


def missing_sections(markdown, required):
    headings=[]; previous=''
    for line in _markdown_body_lines(markdown):
        heading=re.fullmatch(r' {0,3}#{1,6}[ \t]+(.+?)\s*',line)
        if heading:
            headings.append(re.sub(r'[ \t]+#+$','',heading[1]))
            previous=''
        elif re.fullmatch(r' {0,3}(?:=+|-+)[ \t]*',line):
            if previous: headings.append(previous)
            previous=''
        else:
            previous=line.strip()
    # Count different sections against different headings. Reassign an earlier
    # match when a later section has fewer possible headings.
    assigned={}
    def assign(section,seen):
        for pos,title in enumerate(headings):
            if pos in seen or not section.strip() or section not in title: continue
            seen.add(pos)
            if pos not in assigned or assign(assigned[pos],seen):
                assigned[pos]=section
                return True
        return False
    return [section for section in required if not assign(section,set())]


def document_completeness(kind, markdown):
    if kind=='report': kind='research_report'  # kind used by the research index Schema
    required={'research_report':['研究问题','方法','结果','局限'],'protocol':['研究问题','纳入','排除','统计'],'acceptance':['验收条件','证据','授权']}.get(kind,[])
    return [f'{kind}: missing required section marker {x}' for x in missing_sections(markdown,required)]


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
    return any('{{stat:' in part for part,editable in _markdown_parts(markdown) if editable)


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
        name=match.group(1)
        if name is None or not name.strip():
            errors.append('malformed statistic placeholder: expected {{stat:name}} with a non-empty name')
            return match.group(0)
        used.add(name)
        if name not in values:
            errors.append(f'unknown statistic placeholder {name!r}'); return match.group(0)
        return str(values[name])
    rendered=''.join(re.sub(r'\{\{stat:([^{}\r\n]*)\}\}|\{\{stat:',replace,part) if editable else part
                     for part,editable in _markdown_parts(markdown))
    if not isinstance(required_names,(list,tuple,set)): errors.append('required statistic names must be an array'); required_names=[]
    for name in required_names:
        if name not in used: errors.append(f'report must use {{stat:{name}}} for its structured value')
    return rendered,errors


_BUNDLE_EXCLUDED_DIRS={'.git','research-ci','docs-ci','research-ci-local','docs-ci-local','ci-report',
                       'private-data','real-cases','reviewer-identities','unblinded-data','acceptance-evidence'}
_BUNDLE_EXCLUDED_DIR_GLOBS=('test-evidence-*',)


def _gitignore_patterns(root):
    path=root/'.gitignore'
    if not path.is_file():
        return []
    patterns=[]
    for raw in path.read_text(encoding='utf-8',errors='replace').splitlines():
        line=raw.strip()
        if not line or line.startswith('#'):
            continue
        patterns.append(line)
    return patterns


def _gitignore_excludes(rel, patterns):
    parts=rel.split('/')
    candidates=[rel, parts[0], parts[0]+'/']
    if len(parts)>1:
        candidates.append('/'.join(parts[:-1])+'/')
    for pattern in patterns:
        anchored=pattern.startswith('/')
        directory=pattern.endswith('/')
        token=pattern[1:] if anchored else pattern
        token=token[:-1] if directory else token
        if not token:
            continue
        targets=parts[:1] if anchored else parts
        if any(fnmatch.fnmatch(part, token) for part in targets):
            return True
        if fnmatch.fnmatch(rel, token) or fnmatch.fnmatch(rel, token+'/*'):
            return True
        if any(fnmatch.fnmatch(candidate, pattern.lstrip('/')) for candidate in candidates):
            return True
    return False


def _excluded_bundle_dir(name):
    return name in _BUNDLE_EXCLUDED_DIRS or any(fnmatch.fnmatch(name, glob) for glob in _BUNDLE_EXCLUDED_DIR_GLOBS)


def _sensitive_bundle_path(rel, patterns):
    parts=rel.split('/')
    if any(_excluded_bundle_dir(part) for part in parts[:-1]):
        return True
    return _gitignore_excludes(rel, patterns)


def _tracked_bundle_paths(root):
    try:
        probe=subprocess.run(['git','-C',str(root),'rev-parse','--is-inside-work-tree'],
                             capture_output=True,text=True,timeout=15)
        if probe.returncode or probe.stdout.strip()!='true':
            return None
        raw=subprocess.check_output(['git','-C',str(root),'ls-files','-z'],
                                    stderr=subprocess.DEVNULL,timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    names=[]
    for item in raw.split(b'\0'):
        if not item:
            continue
        names.append(item.decode('utf-8'))
    return names


def _bundle_source_paths(root,out):
    patterns=_gitignore_patterns(root)
    tracked=_tracked_bundle_paths(root)
    if tracked is not None:
        for rel in tracked:
            path=root/rel
            if (rel=='document-manifest.json' or path.suffix.lower() not in {'.md','.json'}
                    or _sensitive_bundle_path(rel, patterns) or not path.is_file() or path.is_symlink()):
                continue
            resolved=path.resolve()
            if resolved==out or out in resolved.parents:
                continue
            yield rel, path
        return
    excluded={'.git','research-ci','docs-ci','research-ci-local','docs-ci-local','ci-report'}
    def walk_error(error):
        raise error
    for directory,folders,names in os.walk(root,followlinks=False,onerror=walk_error):
        directory=Path(directory)
        if directory==out:
            folders.clear()
            continue
        folders[:]=[name for name in folders if name not in excluded and not _excluded_bundle_dir(name) and
                    directory/name!=out and not (directory/name).is_symlink()]
        for name in names:
            path=directory/name
            rel=path.relative_to(root).as_posix()
            # The root manifest is reserved for the freshly generated inventory.
            if (rel!='document-manifest.json' and path.suffix.lower() in {'.md','.json'}
                    and not _sensitive_bundle_path(rel, patterns)):
                yield rel,path



def _read_bundle_source(path,root):
    original=path.lstat()
    if not stat.S_ISREG(original.st_mode) or not path.resolve().is_relative_to(root):
        return None
    flags=os.O_RDONLY | getattr(os,'O_NOFOLLOW',0) | getattr(os,'O_BINARY',0) | getattr(os,'O_NONBLOCK',0)
    with os.fdopen(os.open(path,flags),'rb') as handle:
        opened=os.fstat(handle.fileno())
        if not stat.S_ISREG(opened.st_mode) or not os.path.samestat(original,opened):
            raise ValueError(f'bundle source changed during collection: {path.relative_to(root)}')
        return handle.read()


def build_bundle(root: Path, out: Path, generated_files=None):
    root=root.resolve(); out=out.resolve()
    entries=[]; built=[]; source_data=[]; generated_data=[]
    used={'document-manifest.json'}
    def claim(name):
        if name in used:
            raise ValueError(f'duplicate bundle member: {name}')
        used.add(name)
    for name,path in sorted(_bundle_source_paths(root,out)):
        data=_read_bundle_source(path,root)
        if data is None: continue
        claim(name); source_data.append((name,data))
        entries.append({'path':name,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)})
    for rel,content in sorted((generated_files or {}).items()):
        path=PurePosixPath(rel)
        if (not path.parts or path.is_absolute() or '..' in path.parts or '\\' in rel or '\x00' in rel
                or path.as_posix()!=rel):
            raise ValueError(f'invalid generated document path: {rel!r}')
        name=f'_generated/{rel}'; claim(name)
        data=content.encode('utf8'); generated_data.append((name,data))
        built.append({'path':name,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)})
    out.mkdir(parents=True,exist_ok=True); manifest={'format':'mria-docs-bundle/1','files':entries,'generated_files':built,'count':len(entries)+len(built)}
    manifest_bytes=(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n').encode('utf8')
    (out/'document-manifest.json').write_bytes(manifest_bytes)
    archive=out/'mria-docs-bundle.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        def write_entry(name,data):
            info=zipfile.ZipInfo(name,(1980,1,1,0,0,0))
            info.create_system=3
            z.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
        write_entry('document-manifest.json',manifest_bytes)
        for name,data in source_data+generated_data:
            write_entry(name,data)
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
    """Generate a stable graph scoped to the study and index stage."""
    nodes={}; edges=set()
    def ref(study,stage,kind,ident):
        if not study or not ident: return None
        if kind=='study' or not isinstance(stage,str) or not stage:
            return f'study:{study}/{kind}:{ident}'
        # A disjoint prefix prevents raw legacy study IDs from mimicking stage scopes.
        scope=f'stage:{quote(stage,safe="")}/study:{quote(str(study),safe="")}'
        return f'{scope}/{kind}:{quote(str(ident),safe=":")}'
    def node(study,stage,kind,ident,label=None):
        ident_ref=ref(study,stage,kind,ident)
        if ident_ref: nodes[ident_ref]={'id':ident_ref,'type':kind,'study_id':study,'label':label or ident}
        return ident_ref
    def edge(a,b,relation):
        if a and b: edges.add((a,b,relation))
    for ix in indexes:
        sid=ix.get('study_id'); stage=ix.get('stage'); study=node(sid,None,'study',sid,sid)
        for s in ix.get('sources',[]): source=node(sid,stage,'source',s.get('id'),s.get('path')); edge(study,source,'has_source')
        for e in ix.get('evidence',[]):
            evidence=node(sid,stage,'evidence',e.get('id')); edge(ref(sid,stage,'source',e.get('source_id')),evidence,'documents')
        for c in ix.get('cases',[]):
            case=node(sid,stage,'case',c.get('id'))
            for eid in c.get('evidence_ids',[]): edge(ref(sid,stage,'evidence',eid),case,'supports_case')
        for m in ix.get('metrics',[]):
            metric=node(sid,stage,'metric',f'{m.get("case_id")}:{m.get("metric")}'); edge(ref(sid,stage,'case',m.get('case_id')),metric,'measured_as')
            for eid in m.get('evidence_ids',[]): edge(ref(sid,stage,'evidence',eid),metric,'supports_measurement')
        for r in (ix.get('experiment') or {}).get('records',[]):
            experiment=node(sid,stage,'experiment',f'{r.get("case_id")}:{r.get("arm")}:{r.get("reviewer_id","")}'); edge(ref(sid,stage,'case',r.get('case_id')),experiment,'scored_in')
        for s in ix.get('statistics',[]):
            statistic=node(sid,stage,'statistic',s.get('name'))
            for cid in s.get('case_ids',[]): edge(ref(sid,stage,'case',cid),statistic,'input_to')
        for r in ix.get('results',[]):
            result=node(sid,stage,'result',r.get('id'))
            for sn in r.get('statistic_names',[]): edge(ref(sid,stage,'statistic',sn),result,'computed_into')
            for cid in r.get('case_ids',[]): edge(ref(sid,stage,'case',cid),result,'input_to')
        for c in ix.get('conclusions',[]):
            conclusion=node(sid,stage,'conclusion',c.get('id'),c.get('text'))
            for eid in c.get('evidence_ids',[]): edge(ref(sid,stage,'evidence',eid),conclusion,'supports_conclusion')
            for cid in c.get('experiment_case_ids',[]): edge(ref(sid,stage,'case',cid),conclusion,'interprets_case')
            for rid in c.get('result_ids',[]): edge(ref(sid,stage,'result',rid),conclusion,'based_on')
            for sn in c.get('statistic_names',[]): edge(ref(sid,stage,'statistic',sn),conclusion,'based_on')
        for d in ix.get('documents',[]):
            document=node(sid,stage,'document',d.get('id'),d.get('path'))
            for cid in d.get('claim_ids',[]): edge(ref(sid,stage,'conclusion',cid),document,'reported_in')
    return {'format':'mria-research-traceability/1.0.0','index_count':len(indexes),'nodes':sorted(nodes.values(),key=lambda x:x['id']),'edges':[{'from':a,'to':b,'relation':r} for a,b,r in sorted(edges) if a in nodes and b in nodes],'academic_validity_assessed':False}
