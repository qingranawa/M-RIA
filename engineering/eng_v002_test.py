"""ENG v0.0.2 构造工程设施的入口及负向回归测试。"""
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

from engineering import eng_v002 as eng
# Include the portable contract tests in the existing ENG regression;
# the native Mac fixture is invoked separately and never required on CI.
from engineering.autonomous_isolation_probe_test import IsolationProbeTests


ROOT = Path(__file__).resolve().parent.parent


class ReplayTests(unittest.TestCase):
    def test_frozen_replay_receipt_preserves_exact_candidate_results(self):
        receipt = eng.replay_receipt()
        fixture = ROOT / 'research/IRRM/proposals/RP-004/v0.3/example'
        expected = json.loads((fixture / 'result.json').read_text(encoding='utf-8'))
        self.assertEqual(receipt['status'], 'SYNTHETIC_CANDIDATE_ONLY')
        self.assertIs(receipt['authorized_for_real_use'], False)
        self.assertEqual(receipt['archive_sha256'], (fixture / 'archive.sha256').read_text().strip())
        self.assertEqual(receipt['results'], {
            arm: {key: value for key, value in result.items()
                  if key in {'status', 'bounds', 'I', 'G1', 'rule'}}
            for arm, result in expected['results'].items()
        })
        self.assertEqual(receipt, eng.replay_receipt())

    def test_pin_run_and_trust_fail_closed(self):
        with self.assertRaisesRegex(ValueError, 'archive digest mismatch'):
            eng.replay_receipt(archive_pin='0' * 64)
        with self.assertRaisesRegex(ValueError, 'run digest mismatch'):
            eng.replay_receipt(run_pin='0' * 64)
        with self.assertRaisesRegex(ValueError, 'invalid digest'):
            eng.replay_receipt(archive_pin='not-a-digest')

    def test_cli_matches_library_and_optimization_fails(self):
        command = [sys.executable, '-B', '-m', 'engineering.eng_v002', 'replay']
        env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONOPTIMIZE='0')
        cli = subprocess.run(command, text=True, encoding='utf-8', capture_output=True,
                             cwd=ROOT, env=env, check=True)
        self.assertEqual(json.loads(cli.stdout), eng.replay_receipt())
        optimized = subprocess.run([sys.executable, '-OO', *command[1:]],
                                   capture_output=True, cwd=ROOT, env=env)
        self.assertNotEqual(optimized.returncode, 0)
        self.assertEqual(optimized.stdout, b'')


class LocalGatewayTests(unittest.TestCase):
    def test_allowed_operations_are_equivalent_and_unexpected_fields_rejected(self):
        self.assertEqual(eng.dispatch('replay', {}), eng.replay_receipt())
        payload = {'seed': 31, 'cases_per_queue': 1}
        self.assertEqual(eng.dispatch('review', payload), eng.review_demo(**payload))
        for operation, params in (('replay', {'path': 'private.json'}),
                                  ('review', {'seed': 31, 'cases': ['x']}),
                                  ('review', None), ('review', {}),
                                  ('other', {})):
            with self.subTest(operation=operation, params=params), self.assertRaises(ValueError):
                eng.dispatch(operation, params)


class ReviewExerciseTests(unittest.TestCase):
    def setUp(self):
        self.exercise = eng.ReviewExercise(seed=31, cases_per_queue=4)
        self.report = self.exercise.custody_report(eng.CUSTODIAN)
        self.assignments = self.report['assignments']

    def pair(self, *, queue='calibration', role='model'):
        return next(row for row in self.assignments
                    if row['queue'] == queue and row['role'] == role)

    def test_fixed_allocation_balanced_and_disjoint(self):
        other = eng.ReviewExercise(seed=31, cases_per_queue=4)
        self.assertEqual(self.report, other.custody_report(eng.CUSTODIAN))
        for lane in ('calibration', 'validation'):
            rows = [r for r in self.assignments if r['role'] == 'model' and r['queue'] == lane]
            reviewers = {r['principal'] for r in rows}
            self.assertEqual(len(reviewers), 3)
            for reviewer in reviewers:
                self.assertEqual(Counter(r['order'] for r in rows if r['principal'] == reviewer),
                                 {'AB': 2, 'BA': 2})
            for case in {r['case'] for r in rows}:
                seqs = Counter(r['order'] for r in rows if r['case'] == case)
                self.assertLessEqual(abs(seqs['AB'] - seqs['BA']), 1)
        ids = [{r['principal'] for r in self.assignments if r['role'] == lane}
               for lane in ('model', 'reference')]
        self.assertFalse(ids[0] & ids[1])
        self.assertNotIn(eng.CUSTODIAN, ids[0] | ids[1])
        for lane in ('calibration', 'validation'):
            for role in ('model', 'reference'):
                self.assertEqual(len({r['principal'] for r in self.assignments
                                      if r['queue'] == lane and r['role'] == role}), 3)

    def test_reference_and_second_pass_cannot_see_model_observations(self):
        model = self.pair()
        ref = next(r for r in self.assignments if r['case'] == model['case'] and
                   r['role'] == 'reference')
        before = self.exercise.view(ref['principal'], ref['case'])
        first = self.exercise.view(model['principal'], model['case'])
        self.assertEqual(first['phase'], model['order'][0])
        self.exercise.submit(model['principal'], model['case'], first['phase'], 'SUPPORT')
        self.assertEqual(self.exercise.view(ref['principal'], ref['case']), before)
        self.assertEqual(set(before), {'case', 'evidence', 'phase'})
        second = self.exercise.view(model['principal'], model['case'])
        self.assertEqual(second['phase'], model['order'][1])
        self.assertEqual(set(second), {'case', 'evidence', 'phase'})
        self.assertNotIn('SUPPORT', json.dumps(second))
        self.exercise.submit(model['principal'], model['case'], second['phase'], 'INSUFFICIENT')
        self.assertIsNone(self.exercise.view(model['principal'], model['case']))
        self.assertEqual(self.exercise.view(ref['principal'], ref['case']), before)

    def test_invalid_access_order_and_payload_do_not_modify_submissions(self):
        model = self.pair()
        foreign = self.pair(queue='validation')
        with self.assertRaises(PermissionError):
            self.exercise.view(model['principal'], foreign['case'])
        with self.assertRaises(PermissionError):
            self.exercise.custody_report(model['principal'])
        with self.assertRaises(PermissionError):
            self.exercise.submit('unknown', model['case'], model['order'][0], 'SUPPORT')
        with self.assertRaises(ValueError):
            self.exercise.submit(model['principal'], model['case'], model['order'][1], 'SUPPORT')
        with self.assertRaises(ValueError):
            self.exercise.submit(model['principal'], model['case'], model['order'][0], '[PII blocked]')
        after = self.exercise.custody_report(eng.CUSTODIAN)
        self.assertEqual(after['accepted_events'], 0)
        self.assertEqual(after['rejected_events'], 5)
        self.assertNotIn('[PII blocked]', json.dumps(after))
        self.assertNotIn('unknown', json.dumps(after))
        self.assertEqual(after['assignments'], self.assignments)

    def test_rejected_duplicate_and_custody_summary_does_not_expose_raw_values(self):
        record = self.pair(role='reference')
        args = (record['principal'], record['case'], 'REFERENCE', 'OPPOSE')
        self.exercise.submit(*args)
        with self.assertRaises(ValueError):
            self.exercise.submit(*args)
        receipt = self.exercise.custody_report(eng.CUSTODIAN)
        self.assertEqual(receipt['accepted_events'], 1)
        self.assertEqual(receipt['rejected_events'], 1)
        self.assertNotIn('OPPOSE', json.dumps(receipt))
        self.assertEqual(receipt['audit_events'][0]['sequence'], 1)

    def test_snapshot_is_detached_and_invalid_seed_is_rejected(self):
        self.report['assignments'].clear()
        self.assertEqual(len(self.exercise.custody_report(eng.CUSTODIAN)['assignments']), 48)
        for invalid in (True, -1, 2**32, '4'):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                eng.ReviewExercise(seed=invalid)
        for invalid in (True, 0, 25):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                eng.ReviewExercise(seed=7, cases_per_queue=invalid)

    def test_demo_replays_all_internal_events_without_claiming_real_evidence(self):
        report = eng.review_demo(seed=31, cases_per_queue=4)
        self.assertEqual(report['accepted_events'], 72)
        self.assertEqual(report['rejected_events'], 0)
        self.assertEqual(report['expected_submissions'], 72)
        self.assertIs(report['authorized_for_real_use'], False)
        self.assertIn('SYNTHETIC_CANDIDATE_ONLY', report['status'])
        self.assertEqual(len(report['audit_events']), 72)


if __name__ == '__main__':
    unittest.main()
