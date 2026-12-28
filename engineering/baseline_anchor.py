"""独立于登记摘要，按固定迁移提交核验历史 Git 对象及登记覆盖。"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
SOURCE = 'b0a6226df168b782d35c174708a57e9255de2c92'
PREFIXES = ('archives/', 'proposals/', 'research/', 'standards/')


def git(*args, data=None):
    return subprocess.run(['git', *args], cwd=ROOT, input=data,
                          capture_output=True, check=True).stdout


def tree(ref):
    result = {}
    for item in git('ls-tree', '-r', '-z', '--full-tree', ref).split(b'\0'):
        if not item:
            continue
        header, path = item.split(b'\t', 1)
        mode, kind, sha = header.decode('ascii').split()
        result[path.decode('utf-8')] = (mode, kind, sha)
    return result


def object_digests(shas):
    # 按 Git cat-file 协议读取原始 blob，保留 CRLF 和二进制字节。
    shas = list(dict.fromkeys(shas))
    raw = git('cat-file', '--batch', data=('\n'.join(shas) + '\n').encode('ascii'))
    result = {}
    offset = 0
    for sha in shas:
        end = raw.index(b'\n', offset)
        oid, kind, size = raw[offset:end].decode('ascii').split()
        start = end + 1
        stop = start + int(size)
        if oid != sha or kind != 'blob' or raw[stop:stop+1] != b'\n':
            raise ValueError('Git blob 协议不匹配: ' + sha)
        result[sha] = hashlib.sha256(raw[start:stop]).hexdigest()
        offset = stop + 1
    if offset != len(raw):
        raise ValueError('Git blob 响应存在多余数据')
    return result


def check():
    original = {p: v for p, v in tree(SOURCE).items() if p.startswith(PREFIXES)}
    current = tree('HEAD')
    registry = json.loads((ROOT / 'engineering/baseline_registry.json').read_text(encoding='utf-8'))
    entries = registry['entries']
    registered = {e['path']: e['sha256'] for e in entries}
    failures = []
    if __package__:
        from .baseline_check import migration_paths
    else:
        from baseline_check import migration_paths
    mapping = migration_paths(ROOT, entries)
    if registry['source_commit'] != SOURCE:
        failures.append('迁移提交不符')
    if len(registered) != len(entries):
        failures.append('登记路径重复')
    for path in sorted(original.keys() - registered.keys()):
        failures.append('未登记原始路径: ' + path)
    # 登记册未来可新增项目，但旧项目不得移除或更改。
    hashes = object_digests(v[2] for v in original.values())
    for path, value in original.items():
        if current.get(mapping.get(path, path)) != value:
            failures.append('历史 Git 对象或文件模式变化: ' + path)
        if registered.get(path) != hashes[value[2]]:
            failures.append('登记摘要不匹配迁移对象: ' + path)
    return {'source_commit': SOURCE, 'original_paths': len(original),
            'registered_paths': len(registered), 'failures': failures, 'passed': not failures}


if __name__ == '__main__':
    try:
        result = check()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        sys.exit(0 if result['passed'] else 1)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(2)
