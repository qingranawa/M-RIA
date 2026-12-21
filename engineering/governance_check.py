"""核验可计算的治理登记和路径；不替代科学审议。"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import os
import fnmatch
import hashlib
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
SERIES = {'CORE','IRRM','JR','RICM','G2','G3','POST','EVD','PART','CFG','SEC','AI','ENG','DEV'}
MODULES = SERIES - {'JR'}
CI_MAIN_WORKFLOWS = frozenset({
    '.github/workflows/docs.yml', '.github/workflows/docs.yaml',
    '.github/workflows/research.yml', '.github/workflows/research.yaml',
})


def load_registry():
    return json.loads((ROOT / 'engineering/governance_registry.json').read_text(encoding='utf-8'))


def check_registry(data, root):
    errors = []
    series = data.get('series', [])
    if len(series) != len(set(series)) or set(series) != SERIES:
        errors.append('系列登记不完整或重复')
    table = (root / 'docs/governance/series.md').read_text(encoding='utf-8')
    table_series = re.findall(r'^\| ([A-Z0-9]+) \|', table, re.M)
    if len(table_series) != len(set(table_series)) or set(table_series) != set(series): errors.append('系列文档与机器登记不一致')
    ids, mappings = set(), set()
    for p in data.get('proposals', []):
        ident, series = p.get('id', ''), p.get('series', '')
        if ident in ids: errors.append('提案编号重复: ' + ident)
        ids.add(ident)
        if not re.fullmatch(r'RP-00[1-7]|R-(?:[A-Z]+|G[23]|JR0[1-6])-\d{3}', ident): errors.append('提案编号无效: ' + ident)
        mapping = p.get('mapping')
        if mapping:
            if mapping in mappings or mapping in ids: errors.append('映射编号重复: ' + mapping)
            mappings.add(mapping)
        if series not in SERIES: errors.append('提案系列无效: ' + ident)
        if ident.startswith('R-'):
            part = ident.split('-')[1]
            expected = 'JR' if re.fullmatch(r'JR0[1-6]', part) else part
            if expected != series or series in {'ENG', 'DEV'}: errors.append('提案编号与系列不一致: ' + ident)
        if ident.startswith('RP-'):
            directory = root / 'proposals' / ident
            versions = sorted(x.name for x in directory.iterdir() if x.is_dir()) if directory.is_dir() else []
            if sorted(p.get('versions', [])) != versions or len(p.get('versions', [])) != len(set(p.get('versions', []))): errors.append('提案版本登记不一致: ' + ident)
            if any(not re.fullmatch(r'v\d+\.\d+|Rev\.\d+', v) for v in versions): errors.append('提案版本格式无效: ' + ident)
        path, version = p.get('path'), p.get('version')
        if path:
            if not (root / path).is_dir(): errors.append('提案路径不存在: ' + path)
            if not version or Path(path).name != version: errors.append('提案版本与目录不一致: ' + ident)
            if ident.startswith('RP-') and Path(path).parent.name != ident: errors.append('提案目录归属不一致: ' + ident)
        elif p.get('status') != 'pending_archive': errors.append('提案路径缺失: ' + ident)
        if p.get('status') not in {'pending_archive','candidate','in_research','accepted_research','formal'}: errors.append('提案状态无效: ' + ident)
        if p.get('status') in {'accepted_research', 'formal'} and (not p.get('review_record') or not (root / p['review_record']).is_file()): errors.append('研究验收缺少审议依据: ' + ident)
        if p.get('status') == 'formal':
            if not version or not any((f.get('proposal'), f.get('proposal_version')) == (ident, version) for f in data.get('formal_results', [])): errors.append('正式成果缺少发布裁定: ' + ident)
    proposal_text = (root / 'docs/governance/proposals.md').read_text(encoding='utf-8')
    table_ids = re.findall(r'^\| (RP-00[1-7])(?: [^|]*)? \|', proposal_text, re.M)
    if len(table_ids) != len(set(table_ids)) or set(table_ids) != {p for p in ids if p.startswith('RP-')}: errors.append('提案文档与机器登记不一致')
    for proposal in data.get('proposals', []):
        ident = proposal.get('id', '')
        if not ident.startswith('RP-'): continue
        rows = re.findall(r'^\|\s*'+re.escape(ident)+r'(?:\s+([^|]*?))?\s*\|([^\n]*)$', proposal_text, re.M)
        if len(rows) != 1: continue
        version, remainder = rows[0]
        if ident != 'RP-007':
            if version.strip() != proposal.get('version') or remainder.split('|')[0].strip() != proposal.get('series') or proposal.get('path','') not in remainder:
                errors.append('历史提案版本或系列文档与登记不一致: '+ident)
        elif proposal.get('mapping','') not in remainder:
            errors.append('历史提案映射文档与登记不一致: '+ident)
    if ids & mappings: errors.append('映射与提案编号重复')
    historical = {p.get('id'): p for p in data.get('proposals', [])}
    if not all(historical.get('RP-%03d' % i, {}).get('series') == 'IRRM' for i in range(1,7)): errors.append('RP-001 至 RP-006 历史系列不一致')
    if historical.get('RP-007', {}).get('mapping') != 'R-JR01-001' or historical.get('RP-007', {}).get('series') != 'JR': errors.append('RP-007 历史映射不一致')
    errors.extend(check_modules(data, root))
    errors.extend(check_new_proposals(data, root))
    errors.extend(check_formal(data, root))
    for d in data.get('dependencies', []):
        if d.get('module') not in SERIES or d.get('series') not in SERIES or not all(d.get(k) for k in ('version','proposal','scope')): errors.append('依赖登记不完整')
        if not (root / d.get('path','')).is_file(): errors.append('依赖路径不存在')
        sha = d.get('commit','')
        if not re.fullmatch(r'[0-9a-f]{40}', sha) or subprocess.run(['git','cat-file','-e',sha+'^{commit}'],cwd=root,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode: errors.append('依赖提交无效: ' + sha)
        elif subprocess.run(['git','cat-file','-e',sha+':'+d.get('path','')],cwd=root,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode: errors.append('依赖提交不包含登记路径: ' + d.get('path',''))
    return errors


def _file(root, path):
    if not isinstance(path, str) or not path or Path(path).is_absolute(): return False
    try:
        resolved = (root / path).resolve()
        return resolved.is_relative_to(root.resolve()) and resolved.is_file()
    except (OSError, ValueError):
        return False


def _module_review_file(root, path, directory):
    """只接受所属模块 reviews 目录内的真实文件。"""
    if not isinstance(path, str) or not path or Path(path).is_absolute():
        return False
    if '\\' in path or '..' in Path(path).parts or not path.startswith(directory + '/'):
        return False
    try:
        # 使用仓库真实根目录下的规范目录，避免符号链接将模块边界移出。
        expected = root.resolve() / directory
        resolved = (root / path).resolve()
        return resolved.is_relative_to(expected) and resolved.is_file()
    except (OSError, ValueError, RuntimeError):
        return False


def check_modules(data, root):
    errors = []
    controls = data.get('series_controls', {})
    if set(controls) != set(data.get('series', [])): errors.append('系列状态登记不完整')
    modules = data.get('modules', [])
    owners = [m.get('series') for m in modules]
    if len(owners) != len(set(owners)): errors.append('模块登记重复')
    required = set()
    for series, control in controls.items():
        state = control.get('state')
        if state not in {'reserve', 'existing', 'approved', 'governance'}: errors.append('系列状态无效: ' + series)
        if state in {'existing', 'approved'}: required.add(series)
        if state == 'existing' and not _file(root, control.get('evidence')): errors.append('模块历史依据缺失: ' + series)
        if state in {'existing', 'approved'}:
            table = (root/'docs/governance/series.md').read_text(encoding='utf-8')
            row = re.search(r'^\| '+re.escape(series)+r' \|[^|]*\|([^|]*)\|', table, re.M)
            terms = ('研发中','已启动','维护中') if state == 'approved' else ('研发中','已启动','维护中','专项研究','初步设计')
            if not row or not any(term in row.group(1) for term in terms): errors.append('系列状态文档与启动裁定不一致: ' + series)
        if state == 'approved':
            decision = control.get('decision') or {}
            directory = 'modules/IRRM/extensions/JIRRM/reviews' if series == 'JR' else f'modules/{series}/reviews'
            if not isinstance(decision, dict) or decision.get('status') != 'approved' or not all(decision.get(k) for k in ('id', 'actor', 'date', 'scope', 'path')) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', decision.get('date','')) or not _module_review_file(root, decision.get('path'), directory):
                errors.append('模块启动裁定不完整: ' + series)
    if set(owners) != required: errors.append('维护模块登记不完整或包含未批准模块')
    for m in modules:
        owner = m.get('series','')
        canonical = 'modules/IRRM/extensions/JIRRM/README.md' if owner == 'JR' else f'modules/{owner}/README.md'
        if owner not in data.get('series', []) or m.get('index') != canonical or not _file(root, canonical): errors.append('模块索引或目录归属无效: ' + owner)
    return errors


def proposal_root(ident, series):
    if series == 'JR':
        stage = ident.split('-')[1]
        return Path('modules/IRRM/extensions/JIRRM/research/proposals') / stage / ident
    return Path('modules') / series / 'research/proposals' / ident


def check_new_proposals(data, root):
    errors = []
    rows = re.findall(r'^\| (R-[A-Z0-9]+-\d{3})(?: [^|]*)? \|', (root/'docs/governance/proposals.md').read_text(encoding='utf-8'), re.M)
    entries = [p for p in data.get('proposals', []) if p.get('id','').startswith('R-')]
    if len(rows) != len(set(rows)) or set(rows) != {p['id'] for p in entries}: errors.append('新增提案文档与机器登记不一致')
    text = (root/'docs/governance/proposals.md').read_text(encoding='utf-8')
    for proposal in entries:
        matches = re.findall(r'^\|\s*'+re.escape(proposal['id'])+r'\s*\|([^\n]*)$', text, re.M)
        if len(matches) != 1:
            errors.append('新增提案文档与机器登记不一致')
            continue
        fields = matches[0].split('|')
        versions = re.findall(r'(?<![A-Za-z0-9])v\d+\.\d+(?![A-Za-z0-9])', fields[1]) if len(fields) >= 3 else []
        if len(fields) < 3 or fields[0].strip() != proposal.get('series') or sorted(versions) != sorted(proposal.get('versions', [])): errors.append('提案版本或系列文档与登记不一致: '+proposal['id'])
        labels = {'pending_archive':'待归档','candidate':'候选','in_research':'研究中','accepted_research':'研究验收通过','formal':'正式发布'}
        if len(fields) < 3 or fields[2].strip() != labels.get(proposal.get('status')): errors.append('提案状态文档与登记不一致: '+proposal['id'])
    expected = set()
    for p in entries:
        ident, series = p['id'], p.get('series','')
        if series == 'JR' and not re.fullmatch(r'R-JR0[1-6]-\d{3}', ident):
            errors.append('JR 提案阶段无效: ' + ident); continue
        base = proposal_root(ident, series)
        expected.add(base.as_posix())
        status = p.get('status')
        directory = root / base
        actual = sorted(q.name for q in directory.iterdir() if q.is_dir()) if directory.is_dir() else []
        declared = p.get('versions', [])
        if len(declared) != len(set(declared)) or sorted(declared) != actual: errors.append('提案版本登记不一致: ' + ident)
        if any(not re.fullmatch(r'v\d+\.\d+', v) for v in declared): errors.append('提案版本格式无效: ' + ident)
        if status == 'pending_archive':
            if declared or p.get('path') or p.get('version'): errors.append('待归档提案不得登记未取得的版本: ' + ident)
        else:
            if not declared or p.get('version') not in declared or p.get('path') != (base / str(p.get('version'))).as_posix(): errors.append('提案路径或版本归属无效: ' + ident)
            for version in declared:
                folder = directory / version
                if not folder.is_dir() or not any(q.is_file() for q in folder.rglob('*')): errors.append('提案版本无实际文件: ' + ident)
        if status not in {'pending_archive','candidate','in_research','accepted_research','formal'}: errors.append('提案状态无效: ' + ident)
    roots = [root/'modules/IRRM/extensions/JIRRM/research/proposals'] + [root/'modules'/s/'research/proposals' for s in MODULES]
    for base in roots:
        if base.exists():
            for folder in base.rglob('R-*'):
                if folder.is_dir() and re.fullmatch(r'R-[A-Z0-9]+-\d{3}', folder.name) and folder.relative_to(root).as_posix() not in expected:
                    errors.append('提案未登记或目录归属错误: ' + str(folder.relative_to(root)))
    return errors


def _formal_path(root, path, directory):
    if not isinstance(path, str) or not path.startswith(directory + '/'):
        return None
    if '\\' in path or '..' in Path(path).parts:
        return None
    try:
        resolved = (root / path).resolve(strict=True)
    except (OSError, ValueError, RuntimeError):
        return None
    return resolved if resolved.is_relative_to(root.resolve() / directory) else None


def check_formal(data, root):
    errors = []
    records = data.get('formal_results', [])
    proposal_map = {p.get('id'):p for p in data.get('proposals', [])}
    module_map = {m.get('series'):m for m in data.get('modules', [])}
    ids, registered = set(), set()
    for result in records:
        ident, owner = result.get('id',''), result.get('module','')
        if not re.fullmatch(r'F-'+re.escape(owner)+r'-\d{3}', ident) or ident in ids: errors.append('正式成果编号无效或重复: ' + ident)
        ids.add(ident)
        folder = 'modules/IRRM/extensions/JIRRM' if owner == 'JR' else f'modules/{owner}'
        directory = folder + '/formal'
        result_path = result.get('path','')
        resolved_result = _formal_path(root, result_path, directory)
        if owner not in module_map or resolved_result is None: errors.append('正式成果路径或模块无效: ' + ident)
        if not re.fullmatch(r'v\d+\.\d+(?:\.\d+)?', result.get('module_version','')): errors.append('模块版本无效: ' + ident)
        proposal = proposal_map.get(result.get('proposal'), {})
        source_version = result.get('proposal_version')
        if (proposal.get('series') != owner or proposal.get('status') == 'pending_archive'
            or source_version not in proposal.get('versions', [])
            or (source_version == proposal.get('version') and proposal.get('status') not in {'accepted_research','formal'})):
            errors.append('正式成果来源研究无效或未验收: ' + ident)
        source_review = result.get('source_review') or {}
        if (not isinstance(source_review, dict) or source_review.get('status') != 'accepted'
            or source_review.get('proposal') != result.get('proposal') or source_review.get('version') != source_version
            or not all(source_review.get(k) for k in ('path','actor','date','scope'))
            or not _file(root, source_review.get('path')) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', source_review.get('date',''))):
            errors.append('正式成果来源审议依据不完整或版本不符: ' + ident)
        decision = result.get('decision') or {}
        if not isinstance(decision, dict) or decision.get('status') != 'approved' or not all(decision.get(k) for k in ('id','actor','date','scope','path')) or not _module_review_file(root, decision.get('path'), folder+'/reviews') or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', decision.get('date','')): errors.append('正式成果发布裁定不完整: ' + ident)
        baseline = result.get('baseline') or {}
        deps = result.get('dependencies')
        if not result.get('scope') or not isinstance(deps, list) or not deps or not isinstance(baseline, dict) or not all(baseline.get(k) for k in ('commit','path','version','proposal','scope')): errors.append('正式成果基线、依赖或范围不完整: ' + ident)
        else:
            for dep in [baseline, *deps]:
                if not isinstance(dep, dict) or not all(dep.get(k) for k in ('commit','path','version','proposal','scope')) or not re.fullmatch(r'[0-9a-f]{40}', dep.get('commit','')) or dep.get('proposal') not in proposal_map and dep.get('proposal') != 'historical-framework' or subprocess.run(['git','cat-file','-e',dep.get('commit','')+':'+dep.get('path','')],cwd=root,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode: errors.append('正式成果依赖无效: ' + ident)
        files = result.get('files', [])
        if not isinstance(files, list) or not files: errors.append('正式成果文件清单缺失: ' + ident); continue
        for entry in files:
            path = entry.get('path','')
            if path in registered: errors.append('正式成果文件重复登记: ' + path)
            registered.add(path)
            resolved_file = _formal_path(root, path, directory)
            if (resolved_result is None or resolved_file is None or not resolved_file.is_file()
                or not (path == result_path or path.startswith(result_path.rstrip('/')+'/'))
                or not resolved_file.is_relative_to(resolved_result)):
                errors.append('正式成果文件路径无效: ' + path)
                continue
            if hashlib.sha256(resolved_file.read_bytes()).hexdigest() != entry.get('sha256'): errors.append('正式成果摘要不匹配: ' + path)
    for path in (root/'modules').glob('**/formal/**/*'):
        if path.is_file() and path.relative_to(root).as_posix() not in registered: errors.append('formal 文件未登记: ' + str(path.relative_to(root)))
    return errors


def same_repository_pr(payload, head, base, repository):
    """核对 CI 环境标识和事件中的源、目标仓库与引用。"""
    repo = payload.get('repository') or {}
    pr_data = payload.get('pull_request') or {}
    if not repository or repo.get('full_name') != repository:
        return False
    repo_id = repo.get('id')
    if type(repo_id) is not int or repo_id <= 0:
        return False
    for side, ref in (('head', head), ('base', base)):
        info = pr_data.get(side) or {}
        member = info.get('repo') or {}
        member_id = member.get('id')
        if (info.get('ref') != ref or type(member_id) is not int or member_id != repo_id
                or member.get('full_name') != repository):
            return False
    return True


def valid_branch_path(head, base, *, pr=None, state=None, changed=None,
                      exceptions=None, root=ROOT, same_repository=False):
    if not head or not base or head.endswith('/') or base.endswith('/'): return False
    if (head, base) in {('CORE/dev', 'governance/integration'), ('governance/integration', 'main')}:
        allowed = {'CONTRIBUTING.md', 'docs/governance.md', 'docs/governance/branch-inventory.md',
                   'docs/governance/branch-management.md', 'docs/governance/development.md',
                   'docs/governance/review-management.md', 'docs/governance/proposal-management.md',
                   'engineering/GOVERNANCE.md', 'engineering/governance_check.py',
                   'engineering/governance_test.py', 'engineering/governance_registry.json'}
        return changed is None or bool(changed) and all(p in allowed for p in changed)
    if (base == 'main' and re.fullmatch(r'ci/[^/\s]+', head)
            and same_repository is True and type(pr) is int and pr > 0 and state == 'open'
            and changed and all(p in CI_MAIN_WORKFLOWS for p in changed)):
        return True
    if (head, base) == ('main', 'release/v0.0.1'):
        return same_repository is True and type(pr) is int and pr > 0 and state == 'open' and bool(changed)
    if re.fullmatch(r'release/v\d+\.\d+\.\d+', head) and base == 'main': return True
    if head == 'main' and base in {s+'/dev' for s in MODULES}: return True
    if re.fullmatch(r'release/v\d+\.\d+\.\d+',base) and head in {s+'/dev' for s in MODULES}: return True
    prefix = head.split('/')[0]
    owner = 'IRRM' if re.fullmatch(r'JR0[1-6]',prefix) else prefix
    if '/' in head and head != owner+'/dev' and owner in MODULES and base == owner+'/dev': return True
    for ex in exceptions or []:
        approval = ex.get('approval') or {}
        authorized = (ex.get('status') == 'pending_review' or (ex.get('status') == 'authorized' and isinstance(approval, dict) and approval.get('status') == 'approved' and all(approval.get(k) for k in ('id','actor','date','scope','path')) and bool(re.fullmatch(r'\d{4}-\d{2}-\d{2}', approval.get('date',''))) and _file(root, approval.get('path'))))
        if (ex.get('pr') == pr and ex.get('head') == head and ex.get('base') == base
            and state == 'open' and ex.get('expires') == 'pr_closed'
            and authorized and ex.get('evidence')
            and (root / ex['evidence']).is_file() and changed
            and all(not Path(p).is_absolute() and '..' not in Path(p).parts and '\\' not in p and any(fnmatch.fnmatchcase(p, pattern) for pattern in ex.get('paths', [])) for p in changed)):
            return True
    return False


def check_markdown_text(text, source, root):
    errors = []
    text = re.sub(r'```.*?```', '', text, flags=re.S)
    for target in re.findall(r'(?<!!)\]\(([^)]+)\)', text):
        target = target.strip().split()[0].strip('<>')
        parsed = urlsplit(target)
        if parsed.scheme or parsed.netloc: continue
        path = unquote(parsed.path)
        destination = source.parent / path if path else source
        if not destination.exists():
            errors.append(f'{source.relative_to(root)}: 目标不存在: {target}')
        elif parsed.fragment and destination.is_file() and destination.suffix.lower() == '.md':
            content = destination.read_text(encoding='utf-8', errors='replace')
            content = re.sub(r'```.*?```', '', content, flags=re.S)
            anchors = set(re.findall(r'(?:id|name)=[\"\']([^\"\']+)', content))
            counts = {}
            for heading in re.findall(r'^#{1,6}\s+(.+?)\s*#*$', content, re.M):
                heading = re.sub(r'<[^>]*>', '', heading).lower().replace('\u3000', '')
                slug = re.sub(r'[^\w\- ]', '', heading).replace(' ', '-')
                count = counts.get(slug, 0)
                counts[slug] = count + 1
                anchors.add(slug if count == 0 else f'{slug}-{count}')
            if unquote(parsed.fragment) not in anchors:
                errors.append(f'{source.relative_to(root)}: 锚点不存在: {target}')
    return errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--head')
    parser.add_argument('--base')
    parser.add_argument('--pr', type=int)
    parser.add_argument('--state')
    parser.add_argument('--changed', action='append')
    args = parser.parse_args()
    same_repository = False
    # CI 显式传入 PR 头和目标；本机可省略。
    if not args.head and not args.base:
        args.head, args.base = os.environ.get('GITHUB_HEAD_REF'), os.environ.get('GITHUB_BASE_REF')
        event = os.environ.get('GITHUB_EVENT_PATH')
        if event and args.head and args.base:
            payload = json.loads(Path(event).read_text(encoding='utf-8'))
            args.pr = payload.get('number')
            args.state = payload.get('pull_request', {}).get('state')
            same_repository = os.environ.get('GITHUB_EVENT_NAME') == 'pull_request' and same_repository_pr(
                payload, args.head, args.base, os.environ.get('GITHUB_REPOSITORY'))
            # 重命名按删除和新增处理，核验原路径和目标路径。
            proc = subprocess.run(['git','diff','--no-renames','--name-only','-z', 'origin/'+args.base+'...HEAD'], cwd=ROOT, capture_output=True)
            if proc.returncode: print('无法核对 PR 变更范围', file=sys.stderr); return 1
            args.changed = [x.decode('utf-8') for x in proc.stdout.split(b'\0') if x]
    errors = check_registry(load_registry(), ROOT)
    for path in ROOT.rglob('*.md'):
        if '.git' not in path.parts:
            errors.extend(check_markdown_text(path.read_text(encoding='utf-8',errors='replace'), path, ROOT))
    if bool(args.head) != bool(args.base): errors.append('必须同时指定 head 和 base')
    elif args.head and not valid_branch_path(args.head,args.base,pr=args.pr,state=args.state,changed=args.changed,exceptions=load_registry().get('branch_exceptions', []), same_repository=same_repository): errors.append('PR 目标与分支归属不匹配，请使用正常集成路径或核对既有异常登记')
    print('\n'.join(errors) if errors else '治理结构检查通过；工程合并由项目负责人决定，科学验收及正式发布仍须满足适用条件。')
    return bool(errors)


if __name__ == '__main__':
    sys.exit(main())
