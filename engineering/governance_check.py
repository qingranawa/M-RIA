"""核验可计算的治理登记和路径；不替代独立审议。"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
SERIES = {'CORE','IRRM','JR','RICM','G2','G3','POST','EVD','PART','CFG','SEC','AI','ENG','DEV'}
MODULES = SERIES - {'JR'}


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
        if p.get('status') not in {'pending_archive','candidate','accepted_research','formal'}: errors.append('提案状态无效: ' + ident)
        if p.get('status') == 'accepted_research' and (not p.get('review_record') or not (root / p['review_record']).is_file()): errors.append('研究验收缺少审议依据: ' + ident)
        if p.get('status') == 'formal':
            decision = p.get('release_decision')
            if not decision or not (root / decision).is_file(): errors.append('正式成果缺少发布裁定: ' + ident)
    proposal_text = (root / 'docs/governance/proposals.md').read_text(encoding='utf-8')
    table_ids = re.findall(r'^\| (RP-00[1-7])(?: [^|]*)? \|', proposal_text, re.M)
    if len(table_ids) != len(set(table_ids)) or set(table_ids) != {p for p in ids if p.startswith('RP-')}: errors.append('提案文档与机器登记不一致')
    if ids & mappings: errors.append('映射与提案编号重复')
    historical = {p.get('id'): p for p in data.get('proposals', [])}
    if not all(historical.get('RP-%03d' % i, {}).get('series') == 'IRRM' for i in range(1,7)): errors.append('RP-001 至 RP-006 历史系列不一致')
    if historical.get('RP-007', {}).get('mapping') != 'R-JR01-001' or historical.get('RP-007', {}).get('series') != 'JR': errors.append('RP-007 历史映射不一致')
    for module in data.get('modules', []):
        if module.get('series') not in SERIES or not (root / module.get('index','')).is_file(): errors.append('模块索引无效: ' + str(module))
    if {m.get('series') for m in data.get('modules', [])} != {'IRRM','JR','RICM','ENG'}: errors.append('维护模块登记不完整或重复')
    if len(data.get('modules', [])) != len({m.get('series') for m in data.get('modules', [])}): errors.append('模块登记重复')
    for d in data.get('dependencies', []):
        if d.get('module') not in SERIES or d.get('series') not in SERIES or not all(d.get(k) for k in ('version','proposal','scope')): errors.append('依赖登记不完整')
        if not (root / d.get('path','')).is_file(): errors.append('依赖路径不存在')
        sha = d.get('commit','')
        if not re.fullmatch(r'[0-9a-f]{40}', sha) or subprocess.run(['git','cat-file','-e',sha+'^{commit}'],cwd=root,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode: errors.append('依赖提交无效: ' + sha)
        elif subprocess.run(['git','cat-file','-e',sha+':'+d.get('path','')],cwd=root,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode: errors.append('依赖提交不包含登记路径: ' + d.get('path',''))
    for path in (root / 'modules').glob('**/formal/**/*'):
        if path.is_file() and not any(p.get('status') == 'formal' and p.get('path') and path.is_relative_to(root / p['path']) for p in data['proposals']): errors.append('formal 文件未关联发布裁定: ' + str(path.relative_to(root)))
    return errors


def valid_branch_path(head, base):
    if not head or not base or head.endswith('/') or base.endswith('/'): return False
    if head == 'CORE/001-governance-and-layout' and base == 'main': return True
    if re.fullmatch(r'release/v\d+\.\d+\.\d+', head) and base == 'main': return True
    if head == 'main' and base in {s+'/dev' for s in MODULES}: return True
    if re.fullmatch(r'release/v\d+\.\d+\.\d+',base) and head in {s+'/dev' for s in MODULES}: return True
    prefix = head.split('/')[0]
    owner = 'IRRM' if re.fullmatch(r'JR0[1-6]',prefix) else prefix
    return '/' in head and head != owner+'/dev' and owner in MODULES and base == owner+'/dev'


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
    args = parser.parse_args()
    # CI 显式传入 PR 头和目标；本机可省略。
    if not args.head and not args.base:
        import os
        args.head, args.base = os.environ.get('GITHUB_HEAD_REF'), os.environ.get('GITHUB_BASE_REF')
    errors = check_registry(load_registry(), ROOT)
    for path in ROOT.rglob('*.md'):
        if '.git' not in path.parts:
            errors.extend(check_markdown_text(path.read_text(encoding='utf-8',errors='replace'), path, ROOT))
    if bool(args.head) != bool(args.base): errors.append('必须同时指定 head 和 base')
    elif args.head and not valid_branch_path(args.head,args.base): errors.append('PR 目标与分支归属不匹配，例外须经书面审议')
    print('\n'.join(errors) if errors else '治理结构检查通过；科学性、裁定真实性和授权须独立核验。')
    return bool(errors)


if __name__ == '__main__':
    sys.exit(main())
