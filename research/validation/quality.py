"""One deterministic, machine-readable Research/Documentation quality report."""
from __future__ import annotations
import argparse, hashlib, json, os, re, signal, subprocess, sys
from pathlib import Path
import ast
from research.validation.check_index import check, _unique_json_pairs
from research.validation.adapters import adapt_prep_csv
from research.validation.historical_docs import historical_reading_editions
from research.validation.docs_check import links, markdown_lint, terminology, cited_evidence_ids, citation_errors, document_completeness, missing_sections, build_bundle, external_link_report, traceability_index, version_consistency, render_statistics, has_stat_placeholders

ROOT=Path(__file__).resolve().parents[2]
IDS_R=['RCI-01','RCI-02','RCI-03','RCI-04','RCI-05','RCI-06','RCI-07','RCI-08','RCI-09','RCI-10']
IDS_D=['DCI-01','DCI-02','DCI-03','DCI-04','DCI-05','DCI-06','DCI-07','DCI-08','DCI-09','DCI-10']

def matrix_errors(matrix=None,root=ROOT):
    path=root/'engineering/ci/acceptance-matrix.json'
    if matrix is None:
        try: matrix=json.loads(path.read_text(encoding='utf8'))
        except Exception as ex: return [f'{path}: cannot read acceptance matrix: {ex}']
    if not isinstance(matrix,dict): return ['acceptance matrix must be an object']
    rows=matrix.get('checks',[])
    if not isinstance(rows,list): return ['acceptance matrix checks must be an array']
    ids=[r.get('id') for r in rows if isinstance(r,dict)]; errors=[]; valid_ids=[x for x in ids if isinstance(x,str)]
    if len(valid_ids)!=len(ids): errors.append('acceptance matrix identifiers must be strings')
    if len(valid_ids)!=20 or len(set(valid_ids))!=20 or set(valid_ids)!=set(IDS_R+IDS_D): errors.append('acceptance matrix must contain each RCI/DCI identifier exactly once')
    for number,row in enumerate(rows):
        if not isinstance(row,dict): errors.append(f'acceptance matrix checks[{number}] must be an object'); continue
        for field in ('implementation','tests'):
            for rel in row.get(field,[]):
                if not (root/rel).is_file(): errors.append(f'{row.get("id")}: missing {field} file {rel}')
        if not row.get('automated') or not row.get('manual') or not row.get('ci'): errors.append(f'{row.get("id")}: matrix must state CI, automatic and manual scope')
    return errors


def coverage_errors(coverage,root=ROOT):
    if not isinstance(coverage,dict): return ['specification coverage must be an object']
    rows=coverage.get('rules',[]); errors=[]
    if not isinstance(rows,list): return ['specification coverage rules must be an array']
    ids=[r.get('id') for r in rows if isinstance(r,dict)]; valid_ids=[x for x in ids if isinstance(x,str)]
    if not rows: errors.append('specification coverage must contain at least one explicit rule mapping')
    if len(valid_ids)!=len(ids): errors.append('specification coverage rule identifiers must be strings')
    if len(valid_ids)!=len(set(valid_ids)): errors.append('specification coverage rule identifiers must be unique')
    for number,row in enumerate(rows):
        if not isinstance(row,dict): errors.append(f'specification coverage rules[{number}] must be an object'); continue
        rid=row.get('id','<missing id>')
        for field in ('clauses','specification','implementation','tests'):
            vals=row.get(field,[])
            if not isinstance(vals,list) or not vals: errors.append(f'{rid}: missing non-empty {field} mapping'); continue
            for val in vals:
                rel,separator,clause=val.partition('::')
                target=root/rel
                if not target.is_file(): errors.append(f'{rid}: {field} target missing: {rel}')
                elif separator and clause not in target.read_text(encoding='utf8',errors='replace'):
                    errors.append(f'{rid}: clause not found in {rel}: {clause}')
        if not row.get('automated') or not row.get('human'): errors.append(f'{rid}: automated and human review boundaries are required')
    return errors


def migration_register_errors(root=ROOT):
    path=root/'research/indexes/migration-register.json'
    try: data=json.loads(path.read_text(encoding='utf8'))
    except Exception as ex: return [f'{path}: cannot read migration register: {ex}']
    if not isinstance(data,dict): return [f'{path}: migration register must be an object']
    errors=[]; rows=data.get('entries',[])
    if not isinstance(rows,list): return [f'{path}: entries must be an array']
    ids=[r.get('id') for r in rows if isinstance(r,dict)]; valid_ids=[x for x in ids if isinstance(x,str)]
    if data.get('format')!='mria-research-migration-register/1.0.0': errors.append('migration register format version is unsupported')
    if not rows or len(valid_ids)!=len(ids) or len(valid_ids)!=len(set(valid_ids)): errors.append('migration register needs entries with unique IDs')
    for number,row in enumerate(rows):
        if not isinstance(row,dict): errors.append(f'{path}: entries[{number}] must be an object'); continue
        rid=row.get('id','<missing id>')
        if row.get('status') not in {'frozen_source','adapter_only','not_supplied','structured'}: errors.append(f'{rid}: invalid migration status {row.get("status")!r}')
        paths=row.get('source_paths',[])
        if not isinstance(paths,list): errors.append(f'{rid}: source_paths must be an array'); paths=[]
        if row.get('status') in {'frozen_source','adapter_only'} and not paths: errors.append(f'{rid}: compatible source entry needs source_paths')
        for rel in paths:
            if not (root/rel).exists(): errors.append(f'{rid}: source path does not exist: {rel}')
        if not row.get('compatibility') or not row.get('next_action'): errors.append(f'{rid}: compatibility range and next action are required')
        if row.get('status')=='adapter_only' and not (root/'research/validation/adapters.py').is_file(): errors.append(f'{rid}: adapter implementation is missing')
        if row.get('status')=='structured' and not row.get('index_path'): errors.append(f'{rid}: structured entry must name its index_path')
    return errors


def parameter_integrity_errors(m2_text,m5_text,baseline_valid=True):
    errors=[]; weights=None
    try:
        tree=ast.parse(m2_text)
        for node in tree.body:
            if isinstance(node,ast.Assign) and any(isinstance(target,ast.Name) and target.id=='W7' for target in node.targets) and isinstance(node.value,ast.Call):
                weights=ast.literal_eval(node.value.args[0].args[1])
                break
    except (SyntaxError,ValueError,IndexError,TypeError) as ex: errors.append(f'cannot read candidate W7 definition: {ex}')
    if weights is None: errors.append('candidate W7 definition is missing')
    elif tuple(weights)!=(25,15,20,10,10,15,5): errors.append(f'candidate W7 changed: {weights!r}')
    if '70 分线' not in m5_text: errors.append('frozen candidate 70-point threshold marker is missing')
    if not baseline_valid: errors.append('frozen baseline integrity check failed')
    return errors


def acceptance_report(matrix,checks,mode,context=None):
    by_id={c['id']:c for c in checks}; context=context or {}; rows=[]
    for source in matrix.get('checks',[]):
        row=dict(source); result=by_id.get(row['id'])
        row['latest_verification']=({'status':result['status'],'detail':result.get('detail',''),'errors':result.get('errors',[])} if result else {'status':'NOT_RUN_IN_THIS_WORKFLOW','detail':f'Run the {"Documentation" if row["id"].startswith("DCI") else "Research"} CI workflow for this check.'})
        rows.append(row)
    return {'version':matrix.get('version'),'mode':mode,'run_context':context,'checks':rows,'counts':{s:sum(1 for r in rows if r['latest_verification']['status']==s) for s in ('PASS','WARNING','NOTICE','ERROR','NOT_RUN_IN_THIS_WORKFLOW')}}


def _quality_timeout(timeout=None):
    if timeout is not None:
        return timeout
    raw=os.environ.get('MRIA_QUALITY_TIMEOUT','180')
    try:
        value=float(raw)
    except ValueError:
        value=180
    return value if value>0 else 180


def _windows_job_handle(proc):
    if os.name != 'nt':
        return None
    try:
        import ctypes
        from ctypes import wintypes
        kernel32=ctypes.WinDLL('kernel32', use_last_error=True)
        handle=kernel32.CreateJobObjectW(None, None)
        if not handle:
            return None
        class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
            _fields_=[('PerProcessUserTimeLimit', wintypes.LARGE_INTEGER),('PerJobUserTimeLimit', wintypes.LARGE_INTEGER),('LimitFlags', wintypes.DWORD),('MinimumWorkingSetSize', ctypes.c_size_t),('MaximumWorkingSetSize', ctypes.c_size_t),('ActiveProcessLimit', wintypes.DWORD),('Affinity', ctypes.c_size_t),('PriorityClass', wintypes.DWORD),('SchedulingClass', wintypes.DWORD)]
        class IO_COUNTERS(ctypes.Structure):
            _fields_=[('ReadOperationCount', ctypes.c_ulonglong),('WriteOperationCount', ctypes.c_ulonglong),('OtherOperationCount', ctypes.c_ulonglong),('ReadTransferCount', ctypes.c_ulonglong),('WriteTransferCount', ctypes.c_ulonglong),('OtherTransferCount', ctypes.c_ulonglong)]
        class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
            _fields_=[('BasicLimitInformation', JOBOBJECT_BASIC_LIMIT_INFORMATION),('IoInfo', IO_COUNTERS),('ProcessMemoryLimit', ctypes.c_size_t),('JobMemoryLimit', ctypes.c_size_t),('PeakProcessMemoryUsed', ctypes.c_size_t),('PeakJobMemoryUsed', ctypes.c_size_t)]
        info=JOBOBJECT_EXTENDED_LIMIT_INFORMATION(); info.BasicLimitInformation.LimitFlags=0x2000
        kernel32.SetInformationJobObject(handle, 9, ctypes.byref(info), ctypes.sizeof(info))
        if not kernel32.AssignProcessToJobObject(handle, int(proc._handle)):
            kernel32.CloseHandle(handle)
            return None
        return handle
    except (AttributeError, OSError, ValueError):
        return None


def _close_windows_job(handle):
    if not handle:
        return
    try:
        import ctypes
        ctypes.WinDLL('kernel32', use_last_error=True).CloseHandle(handle)
    except (AttributeError, OSError, ValueError):
        pass


def _windows_child_pids(parent_pid):
    # Enumerate direct children without starting PowerShell, which is slow on
    # Windows runners. Orphaned children keep the exited parent's PID.
    try:
        import ctypes
        from ctypes import wintypes

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ('dwSize', wintypes.DWORD),
                ('cntUsage', wintypes.DWORD),
                ('th32ProcessID', wintypes.DWORD),
                ('th32DefaultHeapID', ctypes.c_size_t),
                ('th32ModuleID', wintypes.DWORD),
                ('cntThreads', wintypes.DWORD),
                ('th32ParentProcessID', wintypes.DWORD),
                ('pcPriClassBase', ctypes.c_long),
                ('dwFlags', wintypes.DWORD),
                ('szExeFile', wintypes.WCHAR * 260),
            ]

        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        snapshot = kernel32.CreateToolhelp32Snapshot(0x00000002, 0)  # TH32CS_SNAPPROCESS
        if not snapshot or snapshot == wintypes.HANDLE(-1).value:
            return []
        children = []
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            ok = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
            while ok:
                if entry.th32ParentProcessID == parent_pid and entry.th32ProcessID != parent_pid:
                    children.append(int(entry.th32ProcessID))
                ok = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
        finally:
            kernel32.CloseHandle(snapshot)
        return children
    except (AttributeError, OSError, ValueError):
        return []

def _terminate_process_tree(proc, job=None):
    if os.name == 'nt':
        if job:
            try:
                import ctypes
                ctypes.WinDLL('kernel32', use_last_error=True).TerminateJobObject(job, 1)
            except (AttributeError, OSError, ValueError):
                pass
        try:
            killed=subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'], capture_output=True, timeout=15)
        except (OSError, subprocess.SubprocessError):
            killed=None
        if killed is None or killed.returncode:
            try:
                for child in _windows_child_pids(proc.pid):
                    subprocess.run(['taskkill','/PID',str(child),'/T','/F'], capture_output=True, timeout=15)
            except (OSError, subprocess.SubprocessError, ValueError):
                pass
        if proc.poll() is None:
            try: proc.kill()
            except OSError: pass
    else:
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(proc.pid, sig)
            except OSError:
                if proc.poll() is None:
                    try: proc.send_signal(sig)
                    except OSError: pass
            if sig == signal.SIGTERM:
                try: proc.wait(timeout=0.5)
                except subprocess.TimeoutExpired: pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try: proc.kill()
        except OSError: pass
        try: proc.wait(timeout=5)
        except subprocess.TimeoutExpired: pass


def _decode_output(value):
    if value is None:
        return ''
    if isinstance(value, bytes):
        return value.decode('utf8', 'replace')
    return value


def _drain_output(proc, timeout=5):
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
        return _decode_output(stdout), _decode_output(stderr)
    except subprocess.TimeoutExpired as exc:
        stdout, stderr = _decode_output(exc.stdout), _decode_output(exc.stderr)
        for pipe in (proc.stdin, proc.stdout, proc.stderr):
            if pipe:
                try: pipe.close()
                except OSError: pass
        try: proc.wait(timeout=1)
        except subprocess.TimeoutExpired: pass
        return stdout, stderr


def run(cmd, timeout=None):
    timeout=_quality_timeout(timeout)
    popen_kw={'cwd':ROOT,'stdout':subprocess.PIPE,'stderr':subprocess.PIPE,'text':True,'encoding':'utf8','errors':'replace'}
    if os.name == 'nt':
        popen_kw['creationflags']=getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
    else:
        popen_kw['start_new_session']=True
    proc=subprocess.Popen(cmd, **popen_kw)
    job=_windows_job_handle(proc)
    try:
        try:
            stdout, stderr = proc.communicate(timeout=timeout)
            return subprocess.CompletedProcess(cmd, proc.returncode, stdout, stderr)
        except subprocess.TimeoutExpired:
            _terminate_process_tree(proc, job)
            stdout, stderr = _drain_output(proc)
            detail=f'TIMEOUT after {timeout}s while running {cmd!r}'
            return subprocess.CompletedProcess(cmd, 124, stdout, (stderr+'\n'+detail).strip())
    finally:
        _close_windows_job(job)

def changed_markdown(base=None):
    names=set()
    if base:
        ref=base if base.startswith('origin/') or base.endswith('^') or len(base)==40 else f'origin/{base}'
        p=run(['git','diff','--name-only','-z',f'{ref}...HEAD'])
        if p.returncode: return [],[f'Cannot determine changed files against {ref}: {p.stderr.strip()}']
        names.update(x for x in p.stdout.split('\0') if x)
    for args in (['git','diff','--name-only','-z'],['git','diff','--cached','--name-only','-z'],['git','ls-files','--others','--exclude-standard','-z']):
        p=run(args)
        if p.returncode: return [],[f'Cannot inspect working tree files: {p.stderr.strip()}']
        names.update(x for x in p.stdout.split('\0') if x)
    if not base:
        return sorted(p for p in ROOT.rglob('*.md') if '.git' not in p.parts),[]
    return [ROOT/x for x in sorted(names) if x.endswith('.md') and (ROOT/x).is_file()],[]


def research_report(out:Path):
    checks=[]
    def add(i,name,status,detail='',errors=None,scope=''):
        checks.append({'id':i,'name':name,'status':status,'detail':detail,'errors':errors or [],'automatic_scope':scope})
    anchor=run([sys.executable,'engineering/baseline_anchor.py']); integ=run([sys.executable,'-m','engineering','integrity'])
    add('RCI-01','Frozen baseline integrity and authorization','PASS' if anchor.returncode==0 and integ.returncode==0 else 'ERROR','Existing immutable anchor and registry integrity check; same-PR rebaselining is prevented by the anchor commit.',[] if anchor.returncode==integ.returncode==0 else [anchor.stderr,integ.stderr], 'Frozen object hashes, registry lock and explicit governance branch records')
    coverage_path=ROOT/'research/validation/spec-coverage-v1.json'
    try:
        coverage=json.loads(coverage_path.read_text(encoding='utf8')); missing=coverage_errors(coverage)
        status='PASS' if not missing else 'ERROR'
    except Exception as ex: coverage={}; missing=[str(ex)]; status='ERROR'
    missing += matrix_errors()
    add('RCI-02','Specification and reference-engine coverage',status if not missing else 'ERROR',f'{len(coverage.get("rules",[]))} explicit rule mappings; 20-item acceptance matrix and empirical-review boundary are checked.',missing,'Frozen regression replays and mapped unit/conformance tests')
    m2=ROOT/'research/IRRM/proposals/RP-002/v0.2/M-RIA-RP-002_v0.2_M2_validation.py'; m5=ROOT/'research/IRRM/proposals/RP-005/v0.4/M-RIA-RP-005_v0.4_M5_review.md'
    locked=run([sys.executable,'-m','engineering','integrity'])
    error=parameter_integrity_errors(m2.read_text(encoding='utf8'),m5.read_text(encoding='utf8'),locked.returncode==0)
    add('RCI-03','Metric, weight, threshold and parameter integrity','PASS' if not error else 'ERROR','W7 is checked against the frozen candidate definition; 70-point threshold is protected by frozen baseline hash.',error,'Types/ranges are schema-checked; candidate theory/calibration remains human review')
    index_paths=sorted(p for p in (ROOT/'research/indexes').rglob('*.json') if p.name!='migration-register.json') if (ROOT/'research/indexes').exists() else []
    migration_errors=migration_register_errors(); index_errors=[]; index_objects=[]
    for p in index_paths:
        try: d=json.loads(p.read_text(encoding='utf8'),object_pairs_hook=_unique_json_pairs); index_objects.append(d); index_errors.extend(f'{p.relative_to(ROOT)}: {x}' for x in check(d,ROOT))
        except Exception as ex: index_errors.append(f'{p.relative_to(ROOT)}: invalid JSON: {ex}')
    legacy=[]
    for prep in sorted((ROOT/'research').glob('PREP-*/01_案例初筛.csv')):
        rel=prep.relative_to(ROOT)
        try:
            adapted=adapt_prep_csv(rel)
        except Exception as ex:
            message=f'{rel}: adapter failed: {type(ex).__name__}: {ex}'
            legacy.append({'path':str(rel),'rows':0,'errors':[message],'eligibility_inferred':False})
            index_errors.append(message)
            continue
        legacy.append({'path':str(rel),'rows':len(adapted['rows']),'errors':adapted['errors'],'eligibility_inferred':adapted['eligibility_inferred']}); index_errors.extend(adapted['errors']); index_objects.append(adapted['index']); index_errors.extend(f'{rel}: {x}' for x in check(adapted['index'],ROOT))
    evidence_errors=index_errors+migration_errors
    add('RCI-04','Evidence schema, IDs, source/hash and citation integrity','ERROR' if evidence_errors else 'PASS',f'{len(index_paths)} migrated structured indexes; {len(legacy)} legacy CSV adapters validated without inferring missing data.',evidence_errors,'Schema/reference/hash checks on structured indexes; evidence authenticity remains manual')
    cases_present=bool(index_paths)
    add('RCI-05','Case admission and calculation eligibility','ERROR' if index_errors else 'PASS','Schema semantic tests and frozen M5 checks validate eligibility; unmigrated PREP rows remain non-eligible.',index_errors,'Admission/configuration consistency, denominators and exclusion reasons')
    add('RCI-06','Four-arm experiment rules and configuration blocks','ERROR' if index_errors else 'PASS','A/B/C/D, duplicate scoring, blocking and score range rules are tested; legacy engine replay runs separately.',index_errors,'Arm labels, record links, blocked calculations, counts and score range')
    add('RCI-07','Constructed, AI and human-review data isolation','ERROR' if index_errors else 'PASS','Isolation checks are tested on fixtures; historical records are not relabeled or counted.',index_errors,'Population labels, blind flags, reviewer assignment and exclusion from formal statistics')
    add('RCI-08','Preregistered statistical constraints','ERROR' if index_errors else 'PASS','Plan/source/version/lock, duplicate names, arm and n constraints have boundary tests; no statistical data is synthesized.',index_errors,'Plan/source refs, allowed arms, n, case denominator and report-name uniqueness')
    status=run([sys.executable,'-m','engineering','status']); errors=[]; stage_errors=[]
    state={}
    if status.returncode: errors.append(status.stderr)
    else:
        try:
            state=json.loads(status.stdout)
            if state.get('empirical_validation')=='NOT_COMPLETED' and state.get('independent_human_reviewers',0)>0: stage_errors.append('engineering status conflicts with NOT_COMPLETED empirical validation')
            for p in index_paths:
                idx=json.loads(p.read_text(encoding='utf8'),object_pairs_hook=_unique_json_pairs)
                gate=idx.get('stage_gate',{})
                if gate.get('claimed_stage')=='M5-E' and gate.get('claimed_state')=='accepted' and state.get('empirical_validation')!='COMPLETED': stage_errors.append(f'{p.relative_to(ROOT)}: M5-E accepted claim conflicts with engineering status {state.get("empirical_validation")}')
                if gate.get('claimed_stage')=='M5-E' and gate.get('claimed_state')=='accepted' and state.get('release')=='NOT_AUTHORIZED': stage_errors.append(f'{p.relative_to(ROOT)}: M5-E accepted claim conflicts with release authorization state')
        except Exception as ex: stage_errors.append(str(ex))
    add('RCI-09','Deterministic replay and reproducibility','PASS' if not errors else 'ERROR','CI separately executes the seven frozen replays and preserves output hashes.',errors,'Frozen inputs, engine/archive hash and deterministic outputs; rerun evidence is retained')
    add('RCI-10','Stage gate and formal authorization claims','ERROR' if index_errors or stage_errors else 'PASS','M5-E claims are cross-checked against actual indexed cases/reviewers/authority and official engineering status.',index_errors+stage_errors,'State/condition structure only; sufficiency of authorization is independent human review')
    out.mkdir(parents=True,exist_ok=True); trace=traceability_index(index_objects); (out/'research-traceability-index.json').write_text(json.dumps(trace,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    return {'checks':checks,'legacy_adapters':legacy,'migration_register':'research/indexes/migration-register.json','traceability_index':'research-traceability-index.json','counts':{s:sum(1 for c in checks if c['status']==s) for s in ('PASS','WARNING','NOTICE','ERROR')},'scope_note':'Schema-validity, replay and reference integrity do not establish theory, evidence authenticity, human validation or authorization.'}


def frozen_migration_lint_diagnostics(root, source, text):
    """For byte-identical moved originals, retain previous diagnostic identity.
    New content and any altered byte remain subject to the normal lint gate.
    """
    from engineering.baseline_check import migration_paths, digest
    registry = root / 'engineering/baseline_registry.json'
    if not (root / 'governance/frozen-assets-stage3.json').is_file():
        return []
    data = json.loads(registry.read_text(encoding='utf8'))
    mapped = migration_paths(root, data['entries'])
    rel = source.relative_to(root).as_posix()
    for entry in data['entries']:
        old = entry['path']
        if mapped.get(old) != rel or old == rel:
            continue
        if source.is_symlink() or digest(source) != entry['sha256']:
            return []
        historical = subprocess.run(['git', '--no-replace-objects', 'show',
                                     data['source_commit'] + ':' + old],
                                    cwd=root,capture_output=True,check=True).stdout
        if historical != source.read_bytes():
            return []
        # The findings are demonstrated against the historical bytes, and
        # rebased only for the current diagnostic location.
        old_diagnostics, _ = markdown_lint(historical.decode('utf8'), old)
        return [message.replace(old + ':', rel + ':', 1)
                for message in old_diagnostics]
    return []


def docs_report(out:Path,base=None):
    files,changed_errors=changed_markdown(base); term_w=[]; lint_w=[]; link_err=[]; lint_err=[]
    paired_files, historical, document_errors = historical_reading_editions(ROOT)
    files=sorted(set(files) | paired_files)
    citations=[]; index_errors=[]; completeness=[]; report_errors=[]; index_objects=[]; rendered_documents={}
    history = None
    if (ROOT/'governance/frozen-assets-stage3.json').is_file():
        from engineering.governance_check import _gate_tree, _historical_markdown_context
        history = _historical_markdown_context(ROOT, _gate_tree(ROOT, 'HEAD'))
    for p in files:
        text=p.read_text(encoding='utf8',errors='replace')
        rel=p.relative_to(ROOT).as_posix(); pair=historical.get(rel,{})
        lint,warn=markdown_lint(text,rel); lint_w+=warn
        if pair.get('gate')!='DCI-01' or lint!=pair.get('verified_legacy_diagnostics'):
            historical_lint = frozen_migration_lint_diagnostics(ROOT, p, text) if lint else []
            if lint and lint == historical_lint:
                lint_w += ['冻结原件既有格式信息（字节未变）: ' + issue for issue in lint]
            else:
                lint_err += lint
        term_w+=terminology(text,rel); link_err+=links(text,p,ROOT,history=history)
        if (('/research/' in rel or re.match(r'research/(IRRM|JIRRM|RICM)/stages/', rel)
                 or rel.startswith('research/IRRM/validation/robustness/M5E-统计测量复核/'))
                and p.name.lower().startswith(('readme','report'))):
            sections=document_completeness('research_report',text)
            if pair.get('gate')!='DCI-08' or sections!=pair.get('verified_legacy_diagnostics'):
                completeness+=sections
    indices=sorted(p for p in (ROOT/'research/indexes').rglob('*.json') if p.name!='migration-register.json') if (ROOT/'research/indexes').exists() else []
    index_docs={}
    for ip in indices:
        try:
            idx=json.loads(ip.read_text(encoding='utf8'),object_pairs_hook=_unique_json_pairs); index_objects.append(idx)
            index_errors+=check(idx,ROOT)
            docs=idx.get('documents',[])
            if not isinstance(docs,list):
                document_errors.append(f'{ip.relative_to(ROOT)}.documents: expected array'); continue
            for number,doc in enumerate(docs):
                if not isinstance(doc,dict): document_errors.append(f'{ip.relative_to(ROOT)}.documents[{number}]: expected object'); continue
                path=(ROOT/doc['path']).resolve(); label=f'{ip.relative_to(ROOT)} -> {doc["path"]}'
                if not path.is_relative_to(ROOT.resolve()) or not path.is_file(): document_errors.append(f'{label}: missing/escaping document path'); continue
                rel=path.relative_to(ROOT.resolve()).as_posix()
                if path in index_docs:
                    citations.append(f'{rel}: ambiguous indexed document ownership ({index_docs[path]} and {ip.relative_to(ROOT)})')
                    rendered_documents.pop(rel,None)
                    continue
                index_docs[path]=ip.relative_to(ROOT)
                text=path.read_text(encoding='utf8',errors='replace')
                completeness+=document_completeness(doc['kind'],text)
                if 'sha256' in doc:
                    declared=doc['sha256']
                    if not isinstance(declared,str) or re.fullmatch(r'[0-9a-fA-F]{64}',declared) is None:
                        document_errors.append(f'{label}: expected 64 hexadecimal characters for SHA-256')
                    elif hashlib.sha256(path.read_bytes()).hexdigest()!=declared.lower():
                        document_errors.append(f'{label}: SHA-256 mismatch')
                for section in missing_sections(text,doc.get('required_sections',[])):
                    completeness.append(f'{label}: missing required section {section!r}')
                citations+=citation_errors(text,idx,rel)
                rendered,errors=render_statistics(text,idx,doc.get('statistic_names',[]))
                report_errors += [f'{label}: {error}' for error in errors]
                if not errors and (has_stat_placeholders(text) or doc.get('statistic_names')):
                    rendered_documents[rel]=rendered
        except Exception as ex: index_errors.append(f'{ip.relative_to(ROOT)}: invalid structured index: {ex}')
    for p in files:
        text=p.read_text(encoding='utf8',errors='replace')
        if p.resolve() in index_docs: continue
        rel=p.relative_to(ROOT).as_posix()
        if has_stat_placeholders(text): report_errors.append(f'{rel}: statistic placeholder has no indexed document record')
        if cited_evidence_ids(text): citations.append(f'{rel}: evidence citation has no indexed document record')
    vpolicy=ROOT/'docs/ci/version-policy.json'; schema=ROOT/'research/schema/v1/research-record.schema.json'
    version_errors=[]
    try:
        policy=json.loads(vpolicy.read_text(encoding='utf8')); current=json.loads(schema.read_text(encoding='utf8'))
        version_errors=version_consistency(policy,current,ROOT,index_objects)
    except Exception as ex: version_errors.append(str(ex))
    matrix=matrix_errors(); migration_errors=migration_register_errors(); build_errors=[]; governance=run([sys.executable,'-m','engineering','governance'])
    governance_errors=[] if governance.returncode==0 else [governance.stderr.strip() or governance.stdout.strip() or 'governance check failed without output']
    trace=traceability_index(index_objects); out.mkdir(parents=True,exist_ok=True); (out/'research-traceability-index.json').write_text(json.dumps(trace,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    try: manifest,digest=build_bundle(ROOT,out,rendered_documents)
    except Exception as ex: manifest,digest={'count':0},''; build_errors.append(str(ex))
    local_errors=changed_errors+matrix+governance_errors
    checks=[
      {'id':'DCI-01','name':'Markdown lint','status':'ERROR' if lint_err else 'PASS','errors':lint_err,'warnings':lint_w,'files':len(files)},
      {'id':'DCI-02','name':'Terminology and naming','status':'WARNING' if term_w else 'PASS','warnings':term_w,'dictionary':'docs/ci/terms-v1.json'},
      {'id':'DCI-03','name':'Numbering, anchors and cross references','status':'ERROR' if link_err or local_errors else 'PASS','errors':link_err+local_errors,'detail':'Repository governance numbering, changed-file references and local anchors are checked.'},
      {'id':'DCI-04','name':'Citation and evidence correspondence','status':'ERROR' if citations else ('PASS' if indices else 'NOTICE'),'errors':citations,'detail':f'{len(indices)} structured indexes available; legacy citations are not retrospectively inferred.'},
      {'id':'DCI-05','name':'Local and external links','status':'ERROR' if link_err else 'PASS','errors':link_err,'external':'Scheduled advisory-only probe; temporary network failure does not block PR.'},
      {'id':'DCI-06','name':'Version and freeze consistency','status':'ERROR' if version_errors else 'PASS','errors':version_errors,'detail':'Baseline hashes protect frozen M1-M5 source; metadata versions are checked when indexed.'},
      {'id':'DCI-07','name':'Report number consistency','status':'ERROR' if index_errors or report_errors else ('PASS' if indices else 'NOTICE'),'errors':index_errors+report_errors,'detail':'Unique report_numbers and {{stat:name}} references compare to structured values when migrated indexes exist.'},
      {'id':'DCI-08','name':'Document completeness and deliverables','status':'ERROR' if completeness or document_errors or migration_errors else ('PASS' if indices or historical else 'NOTICE'),'errors':completeness+document_errors+migration_errors,'detail':'Typed section rules and a checked legacy migration register apply; unstructured history is explicitly listed.'},
      {'id':'DCI-09','name':'Research traceability','status':'ERROR' if index_errors else ('PASS' if indices else 'NOTICE'),'errors':index_errors,'detail':'Conclusion-to-evidence/case/result/statistic references are semantically checked.'},
      {'id':'DCI-10','name':'Deterministic Markdown bundle build','status':'ERROR' if build_errors else 'PASS','errors':build_errors}
    ]
    return {'checks':checks,'files_checked':[p.relative_to(ROOT).as_posix() for p in files],'terms_warnings':term_w,'historical_reading_editions':list(historical.values()),'legacy_scope':'M1-M5 source documents stay unchanged; no retrospective data is invented.','traceability_index':'research-traceability-index.json','build':{'count':manifest['count'],'sha256':digest,'manifest':str(out/'document-manifest.json')}}


def main():
    p=argparse.ArgumentParser(); p.add_argument('mode',choices=['research','docs','external-links']); p.add_argument('--out',type=Path,default=Path('ci-report')); p.add_argument('--base',default=os.environ.get('GITHUB_BASE_REF')); a=p.parse_args()
    out=(ROOT/a.out).resolve() if not a.out.is_absolute() else a.out.resolve()
    if a.mode=='research': report=research_report(out)
    elif a.mode=='docs': report=docs_report(out,a.base)
    else:
        results=external_link_report(ROOT)
        report={'checks':[{'id':'DCI-05','name':'External URL availability (advisory)','status':'WARNING' if any(x['category']!='ok' for x in results) else 'PASS','results':results,'blocking':False}]}
    out.mkdir(parents=True,exist_ok=True); target=out/f'{a.mode}-quality-report.json'; target.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    try:
        matrix=json.loads((ROOT/'engineering/ci/acceptance-matrix.json').read_text(encoding='utf8'))
        context={'sha':os.environ.get('GITHUB_SHA'),'run_id':os.environ.get('GITHUB_RUN_ID'),'event':os.environ.get('GITHUB_EVENT_NAME','local')}
        (out/'acceptance-matrix-report.json').write_text(json.dumps(acceptance_report(matrix,report['checks'],a.mode,context),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    except (OSError,json.JSONDecodeError) as ex:
        print(f'Cannot produce acceptance matrix result: {ex}',file=sys.stderr); return 1
    report['acceptance_matrix_report']='acceptance-matrix-report.json'
    print(json.dumps(report,ensure_ascii=False,indent=2)); return any(c.get('status')=='ERROR' for c in report.get('checks',[]))
if __name__=='__main__': sys.exit(main())
