"""第二轮准备工具的合成负向与重放测试。"""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from engineering.m5_round2 import (
    EVIDENCE_FIELDS, evidence_profile, prepare_training, replay_constructed,
    submission_preflight, write_private_training,
)


def lead(ident='L01'):
    dim = {k: {'status': 'UNKNOWN', 'reason': '未见可核验材料'} for k in EVIDENCE_FIELDS}
    dim['decision_action'] = {'status': 'PRESENT', 'reason': '提案正文', 'source': 'S1'}
    return {'id': ident, 'organization': 'TEST-ORG', 'standing': 'CANDIDATE',
            'kind': 'HISTORICAL', 'stratum': 'governance', 'cluster': 'TEST-CLUSTER',
            'reason': '有原始提案', 'search_date': '2026-12-21',
            'document_date': '2025-06-24',
            'sources': [{'id': 'S1', 'url': 'https://example.org/official-draft',
                         'locator': '正文第1节'}], 'dimensions': dim}


def roster():
    return {'mode': 'SYNTHETIC_TRAINING_ONLY', 'seed': 42, 'cases': [
        {'case_id': 'SYN-01', 'kind': 'CONSTRUCTED', 'stratum': 'binary', 'cluster_id': 'SYN-c1'},
        {'case_id': 'SYN-02', 'kind': 'CONSTRUCTED', 'stratum': 'nested', 'cluster_id': 'SYN-c2'}],
        'model_reviewers': ['SYN-m1', 'SYN-m2', 'SYN-m3'],
        'reference_reviewers': ['SYN-r1', 'SYN-r2', 'SYN-r3']}


class Round2Tests(unittest.TestCase):
    def test_public_sources_do_not_become_scores_or_reviews(self):
        row = lead()
        report = evidence_profile([row])
        self.assertEqual(report['lead_count'], 1)
        self.assertEqual(report['human_reviews'], 0)
        self.assertEqual(report['formally_enrolled'], 0)
        self.assertIsNone(report['arm_pairs']['AB']['ratio'])
        self.assertTrue(all(v['valid'] == 0 and v['config_pending'] == 1
                            for v in report['arms'].values()))
        row['score'] = 70
        with self.assertRaises(ValueError):
            evidence_profile([row])

    def test_reject_missing_source_unsupported_known_and_duplicate_candidate_cluster(self):
        row = lead()
        row['dimensions']['decision_action']['source'] = 'ABSENT'
        with self.assertRaises(ValueError):
            evidence_profile([row])
        row = lead('L02')
        with self.assertRaises(ValueError):
            evidence_profile([lead(), row])
        row['standing'] = 'EXCLUDED'
        self.assertEqual(evidence_profile([lead(), row])['excluded'], 1)

    def test_blocked_directory_separate_from_unknown_and_zero(self):
        t = {'at': '2026-01-01T00:00:00+00:00', 'seq': 1}
        payload = {'old': t, 'new': None}
        self.assertEqual(submission_preflight('AB', {'old': 'VALID', 'new': 'CONFIG_PENDING'},
                                              payload, {'old': None, 'new': None}),
                         {'order': 'NOT_APPLICABLE', 'missing_minutes': ['old'],
                          'not_executed': ['new']})
        for event, minutes in [(t, None), (None, 0)]:
            with self.assertRaises(ValueError):
                submission_preflight('AB', {'old': 'VALID', 'new': 'CONFIG_PENDING'},
                                     {'old': t, 'new': event}, {'old': 0, 'new': minutes})

    def test_actual_order_does_not_inherit_assignment(self):
        early = {'at': '2026-01-01T00:00:00Z', 'seq': 1}
        late = {'at': '2026-01-01T00:01:00Z', 'seq': 2}
        state = dict(old='VALID', new='VALID')
        m = dict(old=0, new=None)
        self.assertEqual(submission_preflight('AB', state, dict(old=late, new=early), m)['order'],
                         'ORDER_DEVIATION')
        self.assertEqual(submission_preflight('AB', state, dict(old=early, new=early), m)['order'],
                         'UNCONFIRMED_ORDER')
        self.assertEqual(submission_preflight('AB', state,
            dict(old=dict(early, seq=2), new=dict(late, seq=1)), m)['order'],
                         'CONFLICTING_ORDER_EVIDENCE')
        self.assertEqual(submission_preflight('AB', state, dict(old=early, new=late), m)['order'],
                         'CONFIRMED')
        with self.assertRaises(ValueError):
            submission_preflight('AB', state, dict(old=early, new=None), m)

    def test_training_role_packages_have_minimal_fields_and_reproduce(self):
        a = prepare_training(roster())
        shuffled = copy.deepcopy(roster())
        for key in ('cases', 'model_reviewers', 'reference_reviewers'):
            shuffled[key].reverse()
        self.assertEqual(a, prepare_training(shuffled))
        self.assertEqual(set(a['reference']['SYN-r1']['cases'][0]), {'case_id', 'evidence'})
        self.assertEqual(len(a['model']['SYN-m1']['cases']), 2)
        self.assertNotEqual(a['model']['SYN-m1']['cases'][0]['planned_order'],
                            a['model']['SYN-m1']['cases'][1]['planned_order'])
        bad = roster()
        bad['mode'] = 'REAL_PILOT'
        with self.assertRaises(ValueError):
            prepare_training(bad)
        bad = roster()
        bad['reference_reviewers'][0] = 'SYN-m1'
        with self.assertRaises(ValueError):
            prepare_training(bad)
        with tempfile.TemporaryDirectory() as base:
            dest = Path(base) / 'new'
            write_private_training(dest, a)
            prompt = json.loads((dest / 'reference' / 'SYN-r1.json').read_text())
            self.assertNotIn('assignments', prompt)
            self.assertNotIn('scores', prompt)
            with self.assertRaises(FileExistsError):
                write_private_training(dest, a)

    def test_frozen_replay_uses_real_blocked_fixture_and_retains_original_N(self):
        r = replay_constructed()
        self.assertEqual(r['mode'], 'SYNTHETIC_TOOL_TEST')
        self.assertEqual(r['human_reviews'], 0)
        self.assertTrue(r['matches_frozen_report'])
        self.assertEqual(r['enrolled'], 10)
        self.assertEqual(r['valid_arms'], {'A': 10, 'B': 9, 'C': 9, 'D': 9})
        self.assertEqual(r['new_directory_blocked_cases'], 1)


if __name__ == '__main__':
    unittest.main()
