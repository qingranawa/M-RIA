"""公开补证、测量与实验门槛诊断，不处理授权、真实试评或裁定。"""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from engineering.m5_round2 import evidence_profile, json_bytes, nonblank, read_json, require

CAUSES = {f'E{i}' for i in range(1, 7)}
FORMAL_ONLY = {'organization_permission': 'EXTERNAL_PERMISSION_NOT_AVAILABLE',
               'p01_content_review': 'CONFIG_REVIEW_NOT_AVAILABLE'}
TRIAL_CHANNELS = {'LOCAL_SERVICE', 'INDEPENDENT_OR_SECTOR_GOV'}
SLOTS = ('decision_action', 'predecision_version', 'impact', 'consultation', 'budget', 'proposed_text')
GOOD_SOURCE = {'PREDECISION', 'SEPARABLE_PREDECISION'}
SOURCE_ROLES = GOOD_SOURCE | {'PROVENANCE_ONLY', 'IRRECOVERABILITY_PROOF', 'CONFIG_INAPPLICABILITY_PROOF'}
HANDOFF_GATE_KINDS = {
    'scope_sheet': 'INTERNAL',
    'anonymous_packet_and_qc': 'INTERNAL',
    'synthetic_order_and_ingest': 'INTERNAL',
    'windows_constructed_evidence': 'INTERNAL',
    'windows_native_and_independent_record': 'EXTERNAL',
    'site_and_object_permission': 'EXTERNAL',
    'case_lock_and_p01_configuration': 'EXTERNAL',
    'independent_custody_and_actual_access': 'EXTERNAL',
    'two_independent_reviewer_panels': 'EXTERNAL',
    'gj1_launch': 'EXTERNAL',
}


def keys(value, required, message):
    require(isinstance(value, dict) and set(value) == set(required), message)


def source_index(data):
    require(isinstance(data, list) and 1 <= len(data) <= 200, '来源为空或超额')
    by_id = {}
    for item in data:
        keys(item, ('id', 'url', 'locator', 'role'), '来源字段不符')
        ident = item['id']
        require(isinstance(ident, str) and re.fullmatch(r'[A-Z][0-9]{1,3}', ident)
                and ident not in by_id, '来源 ID 重复或无效')
        require(nonblank(item['url']) and nonblank(item['locator']) and item['role'] in SOURCE_ROLES,
                '来源定位、网址或用途不符')
        parts = urlsplit(item['url'])
        require(parts.scheme == 'https' and parts.hostname and not parts.username and not parts.password,
                '公开来源必须为无凭据的 HTTPS')
        by_id[ident] = item
    return by_id


def gap_report(base, ledger):
    before = evidence_profile(base)
    expected = {(c['id'], k) for c in before['cases'] for k in c['unknown_dimensions']}
    keys(ledger, ('mode', 'sources', 'review'), '补证记录必须是公开补证格式')
    require(ledger['mode'] == 'PUBLIC_GAP_RECHECK_ONLY', '禁止输入人类试评或行政审批记录')
    sources = source_index(ledger['sources'])
    seen, fixed = set(), []
    counts, possibilities = Counter(), Counter()
    states, barriers = Counter(), Counter()
    require(isinstance(ledger['review'], list) and len(ledger['review']) <= 2000, '补证行数无效')
    for row in ledger['review']:
        keys(row, ('case', 'dimension', 'status', 'causes', 'unverified_causes', 'sources',
                   'observation', 'missing', 'next', 'barrier'), '补证字段不符')
        key = row['case'], row['dimension']
        require(all(nonblank(x) for x in key) and key not in seen, '重复的案别或证据单元')
        require(key in expected, '发现不属于原 Unknown 清单的项')
        seen.add(key)
        require(all(nonblank(row[k]) for k in ('observation', 'missing', 'next')), '缺事实或补救路线')
        require(row['status'] in ('RESOLVED', 'PARTIAL', 'OPEN'), '证据状态不合法')
        require(row['dimension'] not in FORMAL_ONLY or row['status'] == 'OPEN',
                '公开文档不能代替授权或 P01 审议')
        require(row['barrier'] == FORMAL_ONLY.get(row['dimension'], 'SOURCE_OR_MEASUREMENT'),
                '不得把材料、配置候选和外部授权混入同一门槛')
        barriers.update([row['barrier']])
        causes, tentative = row['causes'], row['unverified_causes']
        require(all(isinstance(t, list) and all(isinstance(c, str) and c in CAUSES for c in t)
                    and len(t) == len(set(t)) for t in (causes, tentative))
                and (causes or row['dimension'] in FORMAL_ONLY)
                and not (set(causes) & set(tentative)), '原因数、类型或证据状态冲突')
        refs = row['sources']
        require(isinstance(refs, list) and refs and all(isinstance(r, str) and r in sources for r in refs)
                and len(refs) == len(set(refs)), '存在未定位或重复的来源')
        if 'E5' in causes:
            require(row['dimension'] != 'organization_permission' and
                    any(sources[r]['role'] == 'CONFIG_INAPPLICABILITY_PROOF' for r in refs),
                    '配置尚未审议并非已经证实配置不覆盖')
        if 'E6' in causes:
            require(row['status'] == 'OPEN' and
                    any(sources[r]['role'] == 'IRRECOVERABILITY_PROOF' for r in refs),
                    '客观不可重建必须有专门证据，不是检索未见')
        if row['status'] == 'RESOLVED':
            require(any(sources[r]['role'] in GOOD_SOURCE for r in refs), '事后导航不能修复事前证据')
            fixed.append({'case': key[0], 'dimension': key[1]})
        counts.update(causes)
        possibilities.update(tentative)
        states.update([row['status']])
    require(seen == expected, '核验未完整覆盖原未知证据单元')
    present = sum(v['PRESENT'] for v in before['by_dimension'].values())
    return {'original_case_count': before['candidates'], 'denominator': len(expected),
            'formed_cells_before': present, 'formed_cells_after': present + len(fixed),
            'unknown_after': len(expected) - len(fixed),
            'source_count': len(sources), 'by_barrier': dict(barriers),
            'by_recheck_status': {s: states[s] for s in ('RESOLVED', 'PARTIAL', 'OPEN')},
            'evidence_resolved': sorted(fixed, key=lambda r: (r['case'], r['dimension'])),
            'confirmed_cause_counts': {k: counts[k] for k in sorted(CAUSES)},
            'unverified_cause_counts': {k: possibilities[k] for k in sorted(CAUSES)}}


def enriched_report(dossier):
    keys(dossier, ('mode', 'rows'), '增强案卷字段不符')
    require(dossier['mode'] == 'PUBLIC_ENRICHED_DOSSIER_ONLY', '只接受公开案卷诊断')
    rows = dossier['rows']
    require(isinstance(rows, list) and 1 <= len(rows) <= 250, '线索条数无效')
    used_ids, distinct_clusters, channels = set(), set(), Counter()
    results = []
    for row in rows:
        keys(row, ('id', 'organization', 'cluster', 'channel', 'anchor', 'disposition',
                   'reason', 'sources', 'docs'), '候选字段不符')
        ident = row['id']
        require(isinstance(ident, str) and re.fullmatch(r'N[0-9]{2,3}', ident) and ident not in used_ids,
                '候选 ID 无效或重复')
        used_ids.add(ident)
        require(all(nonblank(row[k]) for k in ('organization', 'cluster', 'anchor', 'reason'))
                and row['channel'] in TRIAL_CHANNELS, '机构、类型与纳排理由缺失或无效')
        indexed = source_index(row['sources'])
        keys(row['docs'], SLOTS, '提案档案槽不完整')
        located = []
        for slot, cell in row['docs'].items():
            keys(cell, ('state', 'source', 'note'), '证据槽只接受状态、来源与限定说明')
            require(nonblank(cell['note']), '要说明发现内容与局限')
            if cell['state'] == 'UNKNOWN':
                require(cell['source'] is None, '未知与具名主证混用')
                continue
            require(cell['state'] in ('LOCATED', 'PARTIAL')
                    and isinstance(cell['source'], str) and cell['source'] in indexed,
                    '被定位的材料必须有对应原来源')
            require(indexed[cell['source']]['role'] in GOOD_SOURCE,
                    '禁止用事后决定或导航资料填事前材料槽')
            if cell['state'] == 'LOCATED':
                located.append(slot)
        material_pass = {'decision_action', 'predecision_version'}.issubset(located) and (
            sum(s in located for s in ('impact', 'consultation', 'budget')) >= 2)
        require(row['disposition'] in ('DIAGNOSTIC_LEAD', 'NOT_ENOUGH', 'NOT_DECISION')
                and (row['disposition'] == 'DIAGNOSTIC_LEAD') == material_pass,
                '纳入和预设材料阈值不一致')
        if material_pass:
            require(row['cluster'] not in distinct_clusters, '重复计入决策簇')
            distinct_clusters.add(row['cluster'])
            channels.update([row['channel']])
        results.append({'id': ident, 'material_diagnosis': row['disposition'], 'located': sorted(located)})
    return {'lead_count': len(rows), 'diagnostic_leads': len(distinct_clusters),
            'channels': dict(channels), 'cases': sorted(results, key=lambda r: r['id'])}


def prepare_handoff(packet):
    keys(packet, ('mode', 'gates'), '仅接收未获授权的交接准备表')
    require(packet['mode'] == 'UNAUTHORIZED_HANDOFF_READINESS_ONLY',
            '本程序无权处理真实批准及正式状态')
    rows = packet['gates']
    require(isinstance(rows, list) and len(rows) == len(HANDOFF_GATE_KINDS), '准入门禁不完整')
    by_id = {}
    for row in rows:
        keys(row, ('id', 'kind', 'status', 'deliverable', 'owner_role', 'check'), '门禁字段错误或含身份')
        ident = row['id']
        require(ident in HANDOFF_GATE_KINDS and ident not in by_id and row['kind'] == HANDOFF_GATE_KINDS[ident],
                '门禁缺失、重复或内外性质改变')
        require(all(nonblank(row[k]) for k in ('deliverable', 'owner_role', 'check')), '缺交付或核验人角色')
        require(row['status'] in ({'PREPARED', 'PENDING'} if row['kind'] == 'INTERNAL' else {'WAIT_EXTERNAL'}),
                '只记录准备/待定状态，不代替授权')
        by_id[ident] = row
    return {'mode': packet['mode'], 'release_for_human_trial': False,
            'internal_prepared': sorted(k for k, v in by_id.items() if v['status'] == 'PREPARED'),
            'internal_pending': sorted(k for k, v in by_id.items() if v['status'] == 'PENDING'),
            'external_unresolved': sorted(k for k, v in by_id.items() if v['status'] == 'WAIT_EXTERNAL')}


def audit(base, ledger, dossier):
    return {'mode': 'PUBLIC_EVIDENCE_AND_ADMISSION_DIAGNOSTIC_ONLY',
            'retrospective': gap_report(base, ledger), 'new_material': enriched_report(dossier),
            'eligible_four_arm_cases': 0, 'formal_enrollments': 0, 'formal_decisions': 0, 'human_reviews': 0,
            'research_computation': None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    run = sub.add_parser('audit')
    for name in ('original', 'ledger', 'new'):
        run.add_argument(name, type=Path)
    prep = sub.add_parser('handoff')
    prep.add_argument('table', type=Path)
    args = parser.parse_args()
    profile = (audit(read_json(args.original), read_json(args.ledger), read_json(args.new))
               if args.command == 'audit' else prepare_handoff(read_json(args.table)))
    sys.stdout.buffer.write(json_bytes(profile))


if __name__ == '__main__':
    main()
