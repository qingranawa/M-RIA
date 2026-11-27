"""按显式提供的角色、配置、计划和案件调用冻结参考引擎。"""
import argparse
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
ENGINE = ROOT / 'proposals/RP-004/v0.3/irrm_engine.py'


def load_engine():
    if sys.flags.optimize:
        raise RuntimeError('参考引擎必须在禁用优化的 Python 中运行')
    spec = importlib.util.spec_from_file_location('irrm_engine', ENGINE)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def evaluate(data, *, module=None):
    if sys.flags.optimize:
        raise RuntimeError('参考引擎必须在禁用优化的 Python 中运行')
    module = load_engine() if module is None else module
    module.shape(data)
    engine = module.Engine(data['roles'], data['authorities'])
    for registration in data['configurations']:
        engine.registry.register(registration['content'], registration['actor'], registration['at'])
    plan = data['plan']
    engine.freeze_plan(plan['content'], plan['actor'], plan['at'])
    case = data['case']
    engine.lock(case['content'], case['actor'], case['at'])
    request = data['evaluation']
    run_id, result = engine.evaluate(case['content']['id'], request['actor'], request['at'])
    archive, archive_hash = module.export_archive(engine)
    return {'run_hash': run_id, 'result': result, 'archive': archive, 'archive_sha256': archive_hash}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    module = load_engine()
    # 外部 JSON 必须在任何字段取值和求值之前通过冻结解析器。
    # Bound the read itself as well as the parser.  Reading an arbitrary file
    # completely before parse() checks its size defeats the input resource cap.
    with args.input.open('rb') as stream:
        raw = stream.read(4_000_001)
    if len(raw) > 4_000_000:
        raise ValueError('JSON too large')
    data = module.parse(raw.decode('utf-8'))
    result = evaluate(data, module=module)
    with args.out.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(result, stream, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        stream.write('\n')
    print(args.out)


if __name__ == '__main__':
    main()
