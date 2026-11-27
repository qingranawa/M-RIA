"""核验迁移快照、历史摘要清单与原始 ZIP；不修改被保护文件。"""
import hashlib
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / 'engineering' / 'baseline_registry.json'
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


def check():
    failures = []
    if digest(REGISTRY) != EXPECTED_REGISTRY_SHA256:
        failures.append('注册表摘要与已登记快照不一致')
    registry = json.loads(REGISTRY.read_text(encoding='utf-8'))
    seen = set()
    manifest_count = manifest_entries = zip_count = 0
    for entry in registry['entries']:
        name = entry['path']
        if name in seen:
            failures.append(f'注册表重复路径: {name}')
            continue
        seen.add(name)
        try:
            path = safe_path(ROOT, name)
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
