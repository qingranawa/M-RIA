"""M5 第二轮公开线索诊断及构造操练；不生成真实试评记录或裁定。"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
from datetime import date
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
PILOT_ROOT = ROOT / 'research/IRRM/proposals/RP-005/v0.4'
EVIDENCE_FIELDS = (
    'decision_action', 'predecision_version', 'population_frame', 'event_ledger',
    'exposure_window', 'p01_content_review', 'resource_budget', 'organization_permission',
)
STATES = {'PRESENT', 'UNKNOWN'}
DIRECTORIES = ('old', 'new')
ARMS = 'ABCD'
PUBLIC_FIELDS = {
    'id', 'organization', 'standing', 'kind', 'stratum', 'cluster', 'reason',
    'search_date', 'document_date', 'sources', 'dimensions',
}


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def json_bytes(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode()


@contextmanager
def frozen_pilot():
    require(not sys.flags.optimize, '冻结试评必须禁用 Python 优化')
    original = dict(sys.modules)
    original_path = sys.path[:]
    try:
        # pilot 的依赖与同目录冻结包成套使用，避免进程中已有 M4 版本串入。
        for name in ('irrm_engine', 'portable_regression', 'frozen_m1', 'frozen_m3'):
            sys.modules.pop(name, None)
        sys.path.insert(0, str(PILOT_ROOT))
        spec = importlib.util.spec_from_file_location('_m5_round2_frozen_pilot', PILOT_ROOT / 'pilot.py')
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        yield module
    finally:
        sys.path[:] = original_path
        for name in set(sys.modules) - set(original):
            loaded = sys.modules[name]
            file = getattr(loaded, '__file__', None)
            if file and Path(file).resolve().is_relative_to(PILOT_ROOT):
                sys.modules.pop(name, None)
        for name in ('irrm_engine', 'portable_regression', 'frozen_m1', 'frozen_m3'):
            if name in original:
                sys.modules[name] = original[name]


def evidence_profile(rows):
    """只评价公开来源的材料可得性，绝不生成入组、评分、授权或历史标签。"""
    require(isinstance(rows, list) and len(rows) <= 250, '线索登记应为不超过 250 项的列表')
    ids, clusters, groups, kinds = set(), set(), Counter(), Counter()
    counts = {k: dict(PRESENT=0, UNKNOWN=0) for k in EVIDENCE_FIELDS}
    details = []
    excluded = 0
    for row in rows:
        require(isinstance(row, dict) and set(row) == PUBLIC_FIELDS, '公共线索字段不符，不接收评分或身份')
        ident = row['id']
        require(isinstance(ident, str) and re.fullmatch(r'L[0-9]{2,3}', ident) and ident not in ids,
                '线索 ID 无效或重复')
        ids.add(ident)
        require(all(nonblank(row[k]) for k in ('organization', 'stratum', 'cluster', 'reason')),
                '缺组织、分层、簇或纳排理由')
        require(row['standing'] in ('CANDIDATE', 'EXCLUDED')
                and row['kind'] in ('HISTORICAL', 'PROSPECTIVE'), '纳排或案件类型无效')
        checked = date.fromisoformat(row['search_date'])
        if row['document_date'] is not None:
            require(date.fromisoformat(row['document_date']) <= checked, '资料日期晚于核查日期')
        sources, seen = row['sources'], set()
        require(isinstance(sources, list) and bool(sources), '至少一个原始来源定位')
        for source in sources:
            require(isinstance(source, dict) and set(source) == {'id', 'url', 'locator'}
                    and all(nonblank(v) for v in source.values()), '来源登记不完整')
            parts = urlsplit(source['url'])
            require(parts.scheme == 'https' and bool(parts.hostname) and not parts.username
                    and not parts.password and source['id'] not in seen, '来源 URL 或标识无效')
            seen.add(source['id'])
        require(isinstance(row['dimensions'], dict) and set(row['dimensions']) == set(EVIDENCE_FIELDS),
                '材料维度缺失或增项')
        for k, dim in row['dimensions'].items():
            require(isinstance(dim, dict) and dim.get('status') in STATES and nonblank(dim.get('reason')),
                    '证据状态或理由不合法')
            require(set(dim) == ({'status', 'reason', 'source'} if dim['status'] == 'PRESENT'
                    else {'status', 'reason'}), '已获材料和未知材料字段混用')
            if dim['status'] == 'PRESENT':
                require(dim['source'] in seen, '已获材料缺该案来源')
        if row['standing'] == 'EXCLUDED':
            excluded += 1
            continue
        require(row['cluster'] not in clusters, '同一来源簇不能重复计入公开诊断')
        require(row['document_date'] is not None
                and row['dimensions']['decision_action']['status'] == 'PRESENT',
                '候选须有日期及可定位待决事项')
        require(row['dimensions']['organization_permission']['status'] == 'UNKNOWN'
                and row['dimensions']['p01_content_review']['status'] == 'UNKNOWN',
                '公开诊断不接收研究许可或独立内容审议证明')
        clusters.add(row['cluster'])
        groups[row['stratum']] += 1
        kinds[row['kind']] += 1
        for k, dim in row['dimensions'].items():
            counts[k][dim['status']] += 1
        details.append({'id': ident, 'cluster': row['cluster'],
                        'unknown_dimensions': sorted(k for k, v in row['dimensions'].items()
                                                     if v['status'] == 'UNKNOWN')})
    n = len(details)
    return {'mode': 'PUBLIC_SOURCE_DIAGNOSTIC_ONLY', 'lead_count': len(rows),
            'candidates': n, 'excluded': excluded, 'source_clusters': len(clusters),
            'by_stratum': dict(groups), 'by_kind': dict(kinds), 'by_dimension': counts,
            'human_reviews': 0, 'formally_enrolled': 0, 'formal_decisions': 0,
            'arms': {arm: {'valid': 0, 'config_pending': n} for arm in ARMS},
            'arm_pairs': {pair: {'paired': 0, 'ratio': None} for pair in ('AB', 'BC', 'CD')},
            'cases': sorted(details, key=lambda x: x['id'])}


def submission_preflight(assigned, configs, events, minutes):
    """逐目录校验执行资格和收件声明，然后调用冻结顺序分类。"""
    require(assigned in ('AB', 'BA'), '原分配不合法')
    require(all(isinstance(x, dict) and set(x) == set(DIRECTORIES)
                for x in (configs, events, minutes)), '两目录均须显式登记')
    not_executed, missing = [], []
    with frozen_pilot() as pilot:
        for d in DIRECTORIES:
            status, event, duration = configs[d], events[d], minutes[d]
            require(status in ('VALID', 'CONFIG_PENDING'), '配置状态非法')
            if status == 'CONFIG_PENDING':
                require(event is None and duration is None, '配置阻断不可伪造一次评分或耗时')
                not_executed.append(d)
            else:
                require(isinstance(event, dict) and set(event) == {'at', 'seq'}, '有资格的评分缺收件声明')
                pilot.E.utc(event['at'])
                require(event['seq'] is None or type(event['seq']) is int and event['seq'] > 0,
                        '顺序号必须为正整数或 null')
                require(duration is None or type(duration) is int and duration >= 0,
                        '耗时为非负整数人分钟或 null')
                if duration is None:
                    missing.append(d)
        return {'order': pilot.order_evidence(events, assigned),
                'missing_minutes': missing, 'not_executed': not_executed}


def prepare_training(roster):
    """为构造演练输出最小权限分发结构；不为真实试评生成登记。"""
    require(isinstance(roster, dict) and set(roster) ==
            {'mode', 'seed', 'cases', 'model_reviewers', 'reference_reviewers'}, '培训登记字段不符')
    require(roster['mode'] == 'SYNTHETIC_TRAINING_ONLY' and type(roster['seed']) is int,
            '仅允许构造培训及整数种子')
    cases = roster['cases']
    require(isinstance(cases, list) and 1 <= len(cases) <= 20, '培训案件数非法')
    require(all(isinstance(c, dict) and set(c) == {'case_id', 'kind', 'stratum', 'cluster_id'}
                and c['kind'] == 'CONSTRUCTED' for c in cases), '培训案件必须构造且无答案')
    is_syn = lambda x: isinstance(x, str) and re.fullmatch(r'SYN-[A-Za-z0-9-]{1,45}', x)
    ids = [c['case_id'] for c in cases]
    reviewers, refs = roster['model_reviewers'], roster['reference_reviewers']
    require(all(isinstance(g, list) and 3 <= len(g) <= 12 for g in (reviewers, refs)), '两组各至少三人')
    require(all(is_syn(i) for i in (ids + reviewers + refs)) and
            len(set(ids + reviewers + refs)) == len(ids + reviewers + refs), '标识重复、角色重叠或非构造')
    require(all(is_syn(c['cluster_id']) and nonblank(c['stratum']) for c in cases), '分层或簇无效')
    with frozen_pilot() as pilot:
        assignments = pilot.assignments(sorted(ids), sorted(reviewers), roster['seed'])
    coordinator = {'mode': roster['mode'], 'assignments': assignments, 'seed': roster['seed'],
                   'cases': sorted(cases, key=lambda x: x['case_id']),
                   'warning': '构造训练，不是外部登记、实际赋权或人员身份核验'}
    coordinator['digest'] = hashlib.sha256(json_bytes(coordinator)).hexdigest()

    def material(case_id):
        return {'case_id': case_id, 'evidence': '由协调者从已审查的独立构造培训材料包分发；不含结局'}
    return {'coordinator': coordinator,
            'model': {r: {'cases': [{**material(c), 'planned_order': assignments[c][r]}
                                   for c in sorted(ids)]} for r in sorted(reviewers)},
            'reference': {r: {'cases': [material(c) for c in sorted(ids)]}
                          for r in sorted(refs)}}


def write_private_training(dest, packets):
    dest = Path(dest).resolve()
    require(not dest.is_relative_to(ROOT.resolve()), '分发演练须写至仓库外新目录')
    dest.mkdir(mode=0o700)
    def write_rel(path, obj):
        with open(path, 'xb', opener=private_opener) as f:
            f.write(json_bytes(obj))
    write_rel(dest / 'coordinator.json', packets['coordinator'])
    for role in ('model', 'reference'):
        subdir = dest / role
        subdir.mkdir(mode=0o700)
        for reviewer, material in packets[role].items():
            write_rel(subdir / (reviewer + '.json'), material)


def private_opener(path, flags):
    import os
    return os.open(path, flags, 0o600)


def replay_constructed():
    """仅重放冻结 RP-005 包附录中的构造记录。"""
    with frozen_pilot() as pilot:
        d = PILOT_ROOT / 'synthetic'
        archived = pilot.read(d / 'report.json')
        now = pilot.analyze(pilot.read(d / 'manifest.json'), pilot.read(d / 'registry.json'), d)
        require(now['mode'] == 'SYNTHETIC_TOOL_TEST', '只允许冻结构造归档')
        require(now == archived, '冻结构造报告重放差异')
        details = now['case_details']
        return {'mode': now['mode'], 'human_reviews': 0, 'formal_decisions': 0,
                'enrolled': now['enrolled_count'], 'processed': now['case_count'],
                'valid_arms': {a: sum(d['main_eligible'][a] for d in details) for a in ARMS},
                'new_directory_blocked_cases': sum(d['joint']['B']['status'] == 'CONFIG_PENDING'
                                                   for d in details),
                'matches_frozen_report': True,
                'manifest_sha256': now['manifest_sha256'], 'registry_sha256': now['registry_sha256']}


def read_json(path):
    def strict_object(pairs):
        obj = {}
        for k, v in pairs:
            require(k not in obj, '不接受重复 JSON 字段')
            obj[k] = v
        return obj
    p = Path(path)
    require(p.stat().st_size <= 1_000_000, '输入文件超过限制')
    return json.loads(p.read_text(encoding='utf-8'), object_pairs_hook=strict_object)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('screen', help='公开来源材料可得性，不进行裁定')
    s.add_argument('file', type=Path)
    sub.add_parser('replay', help='重放冻结构造档案')
    t = sub.add_parser('training', help='仅将构造角色材料写入新私有目录')
    t.add_argument('file', type=Path)
    t.add_argument('out', type=Path)
    args = parser.parse_args()
    if args.cmd == 'training':
        write_private_training(args.out, prepare_training(read_json(args.file)))
        return
    data = evidence_profile(read_json(args.file)) if args.cmd == 'screen' else replay_constructed()
    sys.stdout.buffer.write(json_bytes(data))


if __name__ == '__main__':
    main()
