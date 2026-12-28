"""核验迁移快照、历史摘要清单与原始 ZIP；不修改被保护文件。"""
import hashlib
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / 'engineering' / 'baseline_registry.json'
MAP_SHA256 = 'de6bc121defe6d08c7b3311f4a1f2a54b6129137fa334ea54a5edfc0b4a20c89'
EXPECTED_REGISTRY_SHA256 = '660aa3ec0d5369187a657cfaa1ea8d95a966ab3c22e9b5c317a4c68c921d9e50'


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def safe_path(base, name):
    path = (base / name).resolve()
    if not path.is_relative_to(base.resolve()):
        raise ValueError('路径超出允许范围: ' + name)
    return path


def migration_paths(root, entries):
    """Resolve immutable original identities through the one approved migration map."""
    migration = root / 'governance/frozen-assets-stage3.json'
    if not migration.exists():
        return {}
    if migration.is_symlink() or digest(migration) != MAP_SHA256:
        raise ValueError('冻结迁移映射摘要不一致')
    data = json.loads(migration.read_text(encoding='utf8'))
    if data.get('schema') != 'm-ria-frozen-path-migration-1':
        raise ValueError('冻结迁移映射 schema 不一致')
    original = {e['path']: e['sha256'] for e in entries}
    rows = data['entries']
    if len(rows) != len(original) or len({row['old_path'] for row in rows}) != len(original):
        raise ValueError('冻结迁移映射未一一覆盖登记册')
    if {row['old_path']: row['sha256'] for row in rows} != original:
        raise ValueError('冻结迁移映射登记摘要不一致')
    if len({row['new_path'] for row in rows}) != len(rows):
        raise ValueError('冻结迁移目标重复')
    for row in rows:
        target = safe_path(root, row['new_path'])
        if target != root.resolve() / row['new_path'] or target.is_symlink():
            raise ValueError('冻结迁移目标不是普通路径')
        if (row['new_path'] != row['old_path'] and
                (root / row['old_path']).exists()):
            raise ValueError('冻结迁移后仍存在旧路径')
    return {row['old_path']: row['new_path'] for row in rows}


def check():
    failures = []
    if digest(REGISTRY) != EXPECTED_REGISTRY_SHA256:
        failures.append('注册表摘要与已登记快照不一致')
    registry = json.loads(REGISTRY.read_text(encoding='utf-8'))
    seen = set()
    mapping = migration_paths(ROOT, registry['entries'])
    manifest_count = manifest_entries = zip_count = 0
    for entry in registry['entries']:
        name = entry['path']
        if name in seen:
            failures.append(f'注册表重复路径: {name}')
            continue
        seen.add(name)
        try:
            path = safe_path(ROOT, mapping.get(name, name))
            if not path.is_file():
                failures.append(f'文件缺失: {name}')
                continue
            if digest(path) != entry['sha256']:
                failures.append(f'文件摘要不一致: {name}')
            if path.name == 'SHA256SUMS.txt':
                manifest_count += 1
                for line in path.read_text(encoding='utf-8').splitlines():
                    if not line.strip():
                        continue
                    expected, filename = line.split(maxsplit=1)
                    filename = filename.lstrip('*')
                    target = safe_path(path.parent, filename)
                    manifest_entries += 1
                    if len(expected) != 64 or not target.is_file() or digest(target) != expected.lower():
                        failures.append(f'清单不匹配: {name}: {filename}')
            if path.suffix.lower() == '.zip':
                zip_count += 1
                with zipfile.ZipFile(path) as archive:
                    corrupt = archive.testzip()
                    if corrupt:
                        failures.append(f'ZIP CRC 错误: {name}: {corrupt}')
        except (OSError, ValueError, zipfile.BadZipFile) as exc:
            failures.append(f'检查异常: {name}: {exc}')
    return {'registry_sha256':digest(REGISTRY),'registered_files':len(seen),
            'sha256_manifests':manifest_count,'manifest_entries':manifest_entries,
            'zip_files':zip_count,'failures':failures,'passed':not failures}


if __name__ == '__main__':
    try:
        result = check()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        sys.exit(0 if result['passed'] else 1)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f'完整性检查无法完成: {exc}', file=sys.stderr)
        sys.exit(2)
