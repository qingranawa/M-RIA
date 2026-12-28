"""第二轮补证登记、材料筛查和准入隔离的回归。"""
from copy import deepcopy
from pathlib import Path
import unittest

from engineering.m5_round2 import read_json
from engineering.m5_round21 import audit, prepare_handoff

BASE = Path(__file__).resolve().parents[1] / 'research/IRRM/stages/M5/M5-Round2'
HERE = BASE / 'Round2.1'


class Round21Test(unittest.TestCase):
    def setUp(self):
        self.base = read_json(BASE / '公开线索登记.json')
        self.old = read_json(HERE / '逐项补证登记.json')
        self.new = read_json(HERE / '增强案例登记.json')

    def run_audit(self):
        return audit(self.base, self.old, self.new)

    def test_reconciles_all_baseline_gap_cells(self):
        out = self.run_audit()
        self.assertEqual(out['retrospective']['denominator'], 29)
        self.assertEqual(out['retrospective']['formed_cells_after'], 12)
        self.assertEqual(out['retrospective']['evidence_resolved'],
                         [{'case': 'L02', 'dimension': 'predecision_version'}])
        self.assertEqual(out['retrospective']['confirmed_cause_counts']['E6'], 0)
        self.assertEqual(out['retrospective']['confirmed_cause_counts']['E5'], 0)
        self.assertEqual(out['retrospective']['unverified_cause_counts']['E5'], 5)
        self.assertEqual(out['retrospective']['by_barrier']['EXTERNAL_PERMISSION_NOT_AVAILABLE'], 5)
        self.assertEqual(out['new_material']['lead_count'], 6)
        self.assertEqual(out['new_material']['diagnostic_leads'], 4)
        for k in ('formal_decisions', 'human_reviews', 'formal_enrollments', 'eligible_four_arm_cases'):
            self.assertEqual(out[k], 0)
        self.assertIsNone(out['research_computation'])

    def test_no_omission_and_no_double_count(self):
        self.old['review'].pop()
        with self.assertRaisesRegex(ValueError, '覆盖'):
            self.run_audit()
        self.old['review'].append(deepcopy(self.old['review'][0]))
        with self.assertRaisesRegex(ValueError, '重复'):
            self.run_audit()

    def test_public_assertion_cannot_grant_permission_or_p01(self):
        for dimension in ('organization_permission', 'p01_content_review'):
            row = next(i for i in self.old['review'] if i['dimension'] == dimension)
            row['status'] = 'RESOLVED'
            with self.assertRaisesRegex(ValueError, '授权或 P01'):
                self.run_audit()
            row['status'] = 'OPEN'

    def test_no_after_only_substitution(self):
        self.new['rows'][0]['sources'][0]['role'] = 'PROVENANCE_ONLY'
        with self.assertRaisesRegex(ValueError, '事后'):
            self.run_audit()

    def test_irrecoverability_requires_independent_basis(self):
        item = next(row for row in self.old['review'] if row['status'] == 'OPEN')
        item['causes'] = ['E6']
        with self.assertRaisesRegex(ValueError, '不可'):
            self.run_audit()

    def test_pending_configuration_is_not_proven_incompatible(self):
        row = next(i for i in self.old['review'] if i['dimension'] == 'p01_content_review')
        row['causes'], row['unverified_causes'] = ['E5'], []
        with self.assertRaisesRegex(ValueError, '配置尚未审议'):
            self.run_audit()

    def test_threshold_and_cluster_uniqueness(self):
        self.new['rows'][0]['docs']['budget'].update(state='UNKNOWN', source=None)
        with self.assertRaisesRegex(ValueError, '阈值'):
            self.run_audit()
        self.new = read_json(HERE / '增强案例登记.json')
        self.new['rows'][1]['cluster'] = self.new['rows'][0]['cluster']
        with self.assertRaisesRegex(ValueError, '重复'):
            self.run_audit()

    def test_handoff_never_issues_or_receives_approvals(self):
        packet = read_json(HERE / '内部准入准备.json')
        result = prepare_handoff(packet)
        self.assertFalse(result['release_for_human_trial'])
        self.assertGreater(len(result['external_unresolved']), 0)
        packet['gates'][0]['status'] = 'APPROVED'
        with self.assertRaisesRegex(ValueError, '授权'):
            prepare_handoff(packet)
