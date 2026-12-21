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
