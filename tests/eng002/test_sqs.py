"""Independent M3 examples and contradictory input regression; synthetic data only."""
import copy
import sys
import unittest
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'proposals/RP-004/v0.3'))
import validate as fixture
from irrm_engine import M3


class SQSConformance(unittest.TestCase):
    def test_mapping_and_bounds(self):
        # M3 section 2 mapping A/B/C/D; expected arithmetic derived independently.
        self.assertEqual(M3.cap(1, 2), 2)
        self.assertEqual(M3.cap(5, 2), 4)
        self.assertEqual(M3.unit_ratio(F(3, 4)), 3)
        self.assertEqual(4 * M3.ratio([(1, 1), (1, 1), (1, 1), (1, 0)]), 3)
        self.assertEqual(M3.ordinal(2, [0, F(1, 2), 1, 2, 4]), 1)
        for fn in (lambda: M3.cap(-1, 2), lambda: M3.cap(1, 0),
                   lambda: M3.unit_ratio(F(101, 100)),
                   lambda: M3.ratio([(0, 1), (1, None)]),
                   lambda: M3.ordinal(5)):
            with self.assertRaises(ValueError): fn()

    def test_p01_closure_and_conflict(self):
        normalized, trace, grade = M3.normalize_profile(None, [None, None, 1])
        self.assertEqual((normalized, grade), ((1, 1, 1, 1), 4))
        self.assertEqual(set(trace), {'B', 'Q2', 'Q3'})
        self.assertIsNone(M3.p_valid(1, [None, None, None]))
        with self.assertRaises(ValueError): M3.p_valid(0, [None, None, 1])
        self.assertEqual(M3.p01(None, [None]*3, configuration=M3.CONFIG_PENDING), M3.CONFIG_PENDING)

    def test_s03_aggregate_before_cap(self):
        # M3 section 3 S03: (0+200)/2=100; 4*min(1,100/100)=4.
        self.assertEqual(M3.s03([0, 200], mode='continuous', k=100), 4)
        with self.assertRaises(ValueError): M3.s03([None, -1], mode='continuous', k=100)
        self.assertIsNone(M3.s03([None, 1], mode='continuous', k=100))

    def test_complete_zero_events(self):
        # M3 section 4: default S01 U, S02 0, S03 U, S04 U, cumulative ratio 0.
        self.assertEqual(M3.severity({}, 100, 30, True), (None, 0, None, None, 0, None))
        self.assertEqual(M3.severity({}, 100, 30, False), (None,)*6)
        with self.assertRaises(ValueError): M3.severity({}, 100, 0, True)

    def test_s01_s02_s03_s04_units(self):
        # Two events, one object then three; event maxima 2 and 5.
        events = {'a': {'a': (1, 2)}, 'b': {'b': (3, 5), 'c': (3, 1), 'd': (3, 2)}}
        self.assertEqual(M3.severity(events, 100, 10, True),
                         (2, F(1, 5), F(5, 2), F(7, 2), F(1, 25), F(1, 50)))

    def test_engine_s_window_unknown_and_zero_cases(self):
        # M3 §3-4: attribute-specific unknown; unknown ledger is not empty ledger.
        cases = (
            ("normal", ("3", "2", "2", "3")),
            ("population", (None, "2", "2", "3")),
            ("exposure", ("3", None, "2", "3")),
            ("coverage", (None, "2", None, None)),
            ("ledger", (None, None, None, None)),
            ("incomplete", (None, None, None, None)),
            ("zero", (None, "0", None, None)),
            ("repeated_objects", ("3", "4", "2", "3")),
        )
        for name, expected in cases:
            with self.subTest(name=name):
                e, c = fixture.make(zero=name == 'zero')
                if name in ('population', 'exposure', 'coverage', 'ledger'):
                    c['facts'][name].update(status='U', value=None, evidence=[],
                                            reason='unknown', supplement='verify')
                if name == 'incomplete': c['facts']['complete']['value'] = 0
                if name == 'repeated_objects':
                    c['facts']['ledger']['value']['event2'] = {'fact': 'coverage'}
                _, output = fixture.run(e, c)
                measures = output['measurements']['new']['r1']
                self.assertEqual(tuple(measures[x]['score'] for x in ('S01','S02','S03','S04')), expected)

    def test_engine_zero_events_cumulative_ratio(self):
        e, c = fixture.make(zero=True, new=fixture.config('new', coverage_mode='cumulative_ratio'))
        _, output = fixture.run(e, c)
        measures = output['measurements']['new']['r1']
        self.assertEqual(tuple(measures[x]['score'] for x in ('S01','S02','S03','S04')), ('0','0',None,None))

    def test_invalid_s_values_are_rejected_even_when_masked(self):
        # A known illegal scalar is invalid irrespective of a separate U dependency.
        for name, bad, target in (
            ('exposure', 0, 'exposure'), ('population', 0, 'population'),
            ('t0', -1, 'duration'), ('r0', 4, 'restriction'),
            ('coverage', [], 'coverage'), ('ledger', [], 'ledger')):
            for masked in (False, True):
                with self.subTest(name=name, masked=masked):
                    e, c = fixture.make()
                    c['facts'][name]['value'] = bad
                    sev = c['reviewers'][0]['new']['severity']
                    if target in ('exposure', 'population', 'ledger'): ref = sev[target]
                    elif target == 'coverage': ref = c['facts']['ledger']['value']['event1']
                    else: ref = c['facts']['coverage']['value']['0'][target]
                    if masked: ref['requires'] = [fixture.unknown_dependency(c)]
                    fixture.freeze(e, c); e.lock(c, 'locker', fixture.T0)
                    before = e.audit.export()
                    with self.assertRaises(ValueError): e.evaluate(c['id'], 'r1', fixture.T1)
                    self.assertEqual(e.audit.export(), before)
                    self.assertEqual(e._runs, {})

    def test_fact_after_cutoff_is_rejected(self):
        # M4 facts bind to pre-registered evidence cutoff.
        e, c = fixture.make()
        c['facts']['t0']['at'] = fixture.T1
        with self.assertRaises(ValueError): fixture.run(e, c)

    @unittest.expectedFailure
    def test_invalid_known_coverage_masked_at_ledger(self):
        e, c = fixture.make()
        objects = c['facts']['coverage']['value']
        objects.update({f'extra-{i}': copy.deepcopy(objects['0']) for i in range(98)})
        c['reviewers'][0]['new']['severity']['ledger']['requires'] = [fixture.unknown_dependency(c)]
        with self.assertRaises(ValueError): fixture.run(e, c)

    @unittest.expectedFailure
    def test_invalid_known_coverage_masked_at_population(self):
        e, c = fixture.make()
        objects = c['facts']['coverage']['value']
        objects.update({f'extra-{i}': copy.deepcopy(objects['0']) for i in range(98)})
        c['reviewers'][0]['new']['severity']['population']['requires'] = [fixture.unknown_dependency(c)]
        with self.assertRaises(ValueError): fixture.run(e, c)

    @unittest.expectedFailure
    def test_known_coverage_over_population_with_unknown_dependency_rejected(self):
        # M3 S01: invalid denominator/coverage is not U. Population=100; 101 objects.
        engine, case = fixture.make()
        objects = case['facts']['coverage']['value']
        record = copy.deepcopy(objects['0'])
        objects.update({f'extra-{i}': copy.deepcopy(record) for i in range(98)})
        case['facts']['ledger']['value']['event1']['requires'] = [fixture.unknown_dependency(case)]
        with self.assertRaises(ValueError): fixture.run(engine, case)

    def test_same_impossible_coverage_without_unknown_is_rejected(self):
        engine, case = fixture.make()
        objects = case['facts']['coverage']['value']
        record = copy.deepcopy(objects['0'])
        objects.update({f'extra-{i}': copy.deepcopy(record) for i in range(98)})
        with self.assertRaises(ValueError): fixture.run(engine, case)

if __name__ == '__main__': unittest.main(verbosity=2)
