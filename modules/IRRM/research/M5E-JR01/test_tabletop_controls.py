"""Negative checks for the synthetic tabletop; not real access controls."""
import unittest

from tabletop_controls import inspect


class TabletopTests(unittest.TestCase):
    def test_incomplete_cohort_cannot_pass(self):
        valid = [{'id': 'C', 'cluster': 'C1'}]
        for other in ([], [{'id': '', 'cluster': 'V1'}], [{'id': 'V'}]):
            with self.subTest(other=other):
                self.assertEqual(inspect(valid, other, '2026-01-01T00:00:00+00:00',
                                         '2026-01-02T00:00:00+00:00'), 'STOP_INCOMPLETE_COHORT')

    def test_malformed_cohort_is_reported_incomplete(self):
        valid = [{'id': 'C', 'cluster': 'C1'}]
        for other in (123, {'id': 'V', 'cluster': 'V1'}, 'not a roster'):
            with self.subTest(other=other):
                self.assertEqual(inspect(valid, other, '2026-01-01T00:00:00+00:00',
                                         '2026-01-02T00:00:00+00:00'), 'STOP_INCOMPLETE_COHORT')

    def test_repeated_case_cannot_pass_in_either_cohort(self):
        cal = {'id': 'C', 'cluster': 'C1'}
        val = {'id': 'V', 'cluster': 'V1'}
        for left, right in (([cal, cal.copy()], [val]),
                            ([cal, dict(cal, cluster='C2')], [val]),
                            ([cal], [val, val.copy()]),
                            ([cal], [val, dict(val, cluster='V2')])):
            with self.subTest(calibration=left, validation=right):
                self.assertEqual(inspect(left, right, '2026-01-01T00:00:00+00:00',
                                         '2026-01-02T00:00:00+00:00'), 'STOP_DUPLICATE_CASE')

    def test_same_cluster_in_one_cohort_is_allowed_but_not_across_cohorts(self):
        cal = ({'id': 'C', 'cluster': 'C1'}, {'id': 'C2', 'cluster': 'C1'})
        val = [{'id': 'V', 'cluster': 'V1'}]
        lock, unblind = '2026-01-01T00:00:00+00:00', '2026-01-02T00:00:00+00:00'
        self.assertEqual(inspect(cal, val, lock, unblind), 'TABLETOP_OK')
        self.assertEqual(inspect(cal, [{'id': 'V', 'cluster': 'C1'}], lock, unblind), 'STOP_OVERLAP')
        self.assertEqual(inspect(cal, [{'id': 'C2', 'cluster': 'V1'}], lock, unblind), 'STOP_OVERLAP')

    def test_unverifiable_time_cannot_pass(self):
        cal = [{'id': 'C', 'cluster': 'C1'}]
        val = [{'id': 'V', 'cluster': 'V1'}]
        for lock, unblind in ((None, '2026-01-02T00:00:00+00:00'),
                              ('bad', '2026-01-02T00:00:00+00:00'),
                              ('2026-01-01T00:00:00', '2026-01-02T00:00:00'),
                              ('2026-01-01T00:00:00+00:00', '2026-01-01T01:00:00+01:00')):
            with self.subTest(lock=lock, unblind=unblind):
                self.assertEqual(inspect(cal, val, lock, unblind), 'STOP_LOCK_ORDER')
        self.assertEqual(inspect(cal, val, '2026-01-01T00:00:00+00:00',
                                 '2026-01-01T02:00:00+01:00'), 'TABLETOP_OK')


if __name__ == '__main__':
    unittest.main()
