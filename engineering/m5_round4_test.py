"""Registered-source and result-contract checks for the Round 4 constructed study."""
from __future__ import annotations

import json
from pathlib import Path
import unittest

from engineering import m5_round4 as study


ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / 'modules/IRRM/research/M5-Round4'
ARCHIVE = PACK / '实验归档'


class Round4ContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.protocol = json.loads((PACK / 'protocol.lock.json').read_text(encoding='utf-8'))
        cls.results = json.loads((ARCHIVE / 'results.json').read_text(encoding='utf-8'))

    def test_preregistration_and_all_frozen_sources_match_lock(self):
        self.assertEqual(study.sha((PACK / '预登记方案.md').read_bytes()),
                         self.protocol['document_sha256'])
        self.assertEqual(study.verify_freeze_refs(self.protocol),
                         self.protocol['freeze_refs_sha256'])
        self.assertEqual(self.results['generator_sha256'],
                         study.sha((ROOT / 'engineering/m5_round4.py').read_bytes()))

    def test_registered_scope_and_slot_denominators_are_conserved(self):
        r = self.results
        self.assertEqual(r['mode'], study.MODE)
        self.assertEqual(len(r['baseline_runs']), 13)
        self.assertEqual(len(r['single_factor_trials']), 13 * 19 * 3)
        self.assertEqual(len(r['evidence_link_trials']), 19)
        self.assertEqual(r['counts']['directional_valid'] + r['counts']['directional_not_applicable'], 494)
        self.assertEqual(r['counts']['unknown_valid'] + r['counts']['unknown_not_applicable'], 247)
        self.assertEqual(r['real_cases'], 0)
        self.assertEqual(r['human_reviews'], 0)
        self.assertEqual(r['formal_decisions'], 0)
        self.assertFalse(r['M5E_started'])
        self.assertEqual(r['D_status'], 'UNCALIBRATED_DIAGNOSTIC_ONLY')
        self.assertEqual(r['run_digest'], study.sha(study.json_bytes({
            'baselines':r['baseline_runs'],'single_factor_trials':r['single_factor_trials'],
            'evidence_link_trials':r['evidence_link_trials'],'G1_controls':r['G1_controls'],
            'pending':r['CONFIG_PENDING_control'],'invalid':r['illegal_input_control'],
            'joint':r['joint_experiments']})))

    def test_exact_threshold_controls_and_illegal_input_boundary(self):
        expected = {
            'thr-A-below': ('A', '2239/32'), 'thr-A-center': ('A', '70'),
            'thr-A-above': ('A', '2241/32'), 'thr-B-below': ('B', '2239/32'),
            'thr-B-center': ('B', '70'), 'thr-B-above': ('B', '2241/32'),
            'thr-CD-below': ('C', '2239/32'), 'thr-CD-center': ('C', '70'),
            'thr-CD-above': ('C', '2241/32'),
        }
        for case, (arm, score) in expected.items():
            self.assertEqual(self.results['baseline_runs'][case]['arms'][arm]['lo'], score)
        reject = self.results['illegal_input_control']
        self.assertEqual(reject['status'], 'REJECTED')
        self.assertEqual(reject['message'], 'invalid ordinal grade')

    def test_numeric_threshold_crossing_is_distinctly_counted(self):
        before = {'status':'VALID','lo':'70','hi':'70','T':'70','I':1,
                  'V08':1,'V':0,'G1':'A','rule':'DR09'}
        changed = {'status':'VALID','lo':'69','hi':'69','T':'70','I':0,
                   'V08':0,'V':0,'G1':'E','rule':'DR06'}
        base = {'arms':{a:before for a in 'ABCD'}}
        after = {'arms':{a:changed for a in 'ABCD'}}
        row = study.arm_delta(base,after)['A']
        self.assertTrue(row['threshold_crossed'])
        self.assertTrue(row['I_changed'])
        self.assertTrue(row['G1_changed'])

    def test_only_one_registered_fact_is_changed_per_valid_single_factor_trial(self):
        rows = [r for r in self.results['single_factor_trials'] if r['status'] == 'VALID']
        self.assertTrue(rows)
        self.assertTrue(all(r['only_authorized_fields_changed'] for r in rows))
        self.assertTrue(all(len(r['changed_facts']) == 1 for r in rows))
        self.assertEqual({r['indicator'] for r in rows}, set(study.INDICATORS))

    def test_evidence_misassociation_is_not_numeric_error(self):
        trials = self.results['evidence_link_trials']
        self.assertEqual(len(trials), 19)
        self.assertTrue(all(r['status'] == 'VALID' for r in trials))
        for row in trials:
            base = self.results['baseline_runs'][row['baseline_key']]
            self.assertEqual(row['before_sqs'], row['after_sqs'])
            self.assertEqual(row['after_arms'], base['arms'])


if __name__ == '__main__':
    unittest.main()
