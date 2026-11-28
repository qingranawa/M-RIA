"""Independent M3 examples and contradictory input regression; synthetic data only."""
import copy
import json
import subprocess
import tempfile
import sys
import unittest
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'proposals/RP-004/v0.4'))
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

    def test_all_mapping_anchor_values_and_fractional_values(self):
        # M3 §2.3 anchors; exact expected values, no calls to the subject to derive them.
        for z, expected in [(0,0), (1,1), (2,2), (3,3), (4,4), (5,4), (F(1,2),F(1,2))]:
            with self.subTest(mapping='A', raw=z): self.assertEqual(M3.cap(z,4), expected)
        for z, expected in [(0,0), (F(1,4),1), (F(1,2),2), (F(3,4),3), (1,4), (F(1,8),F(1,2))]:
            with self.subTest(mapping='B', raw=z): self.assertEqual(M3.unit_ratio(z), expected)
        for yes in range(5):
            self.assertEqual(4*M3.ratio([(1,int(i < yes)) for i in range(4)]), yes)
        self.assertEqual(4*M3.ratio([(1,1),(3,0)]), 1)
        self.assertIsNone(M3.ratio([]))
        self.assertIsNone(M3.ratio([(1,1),(3,None)]))
        for grade, expected in enumerate((0,F(1,4),1,3,4)):
            self.assertEqual(M3.ordinal(grade, [0,F(1,4),1,3,4]), expected)
        self.assertIsNone(M3.ordinal(None))
        for invalid in ([-1,1,2,3,4], [0,1,1,3,4], [0,1,2,3,5]):
            with self.assertRaises(ValueError): M3.ordinal(2, invalid)

    def test_each_checklist_construct_range_unknown_and_empty(self):
        # N01/N02/C01/R01/R02/E01-E04/F01-F04: M3 §3 locked checklist.
        # Each item is independently adjudicated; arithmetic is four equal items.
        codes = ('N01','N02','C01','R01','R02','E01','E02','E03','E04','F01','F02','F03','F04')
        for code in codes:
            for yes in range(5):
                with self.subTest(code=code, yes=yes):
                    e,c=fixture.make()
                    for i in range(4): c['facts'][f'{code}-{i}']['value'] = int(i < yes)
                    _,o=fixture.run(e,c)
                    self.assertEqual(o['measurements']['new']['r1'][code]['score'], str(yes))
            with self.subTest(code=code, value='unknown'):
                e,c=fixture.make()
                c['facts'][f'{code}-0'].update(status='U',value=None,evidence=[],reason='unknown',supplement='verify')
                _,o=fixture.run(e,c)
                self.assertIsNone(o['measurements']['new']['r1'][code]['score'])
            with self.subTest(code=code, value='invalid'):
                e,c=fixture.make(); c['facts'][f'{code}-0']['value']=2
                with self.assertRaises(ValueError): fixture.run(e,c)
            with self.subTest(code=code, value='empty'):
                cfg=fixture.config('new'); cfg['checklists'][code]={}; cfg['checklist_definitions'][code]={}
                e,c=fixture.make(new=cfg); c['reviewers'][0]['new'][code]={}
                _,o=fixture.run(e,c)
                self.assertIsNone(o['measurements']['new']['r1'][code]['score'])

    def test_checklist_constructs_are_not_implicitly_reused(self):
        # M3 §3 explicitly distinguishes constructs; toggling one fact must not alter others.
        codes=('N01','N02','C01','C02','R01','R02','E01','E02','E03','E04','F01','F02','F03','F04')
        e,c=fixture.make(); _,baseline=fixture.run(e,c)
        expected={k:baseline['measurements']['new']['r1'][k]['score'] for k in codes}
        for changed in codes:
            with self.subTest(changed=changed):
                e,c=fixture.make()
                key='C02' if changed=='C02' else f'{changed}-0'
                c['facts'][key]['value']=0 if c['facts'][key]['value'] else 1
                _,o=fixture.run(e,c); actual=o['measurements']['new']['r1']
                self.assertNotEqual(actual[changed]['score'],expected[changed])
                for other in codes:
                    if other != changed: self.assertEqual(actual[other]['score'],expected[other])

    def test_e02_bounded_ratio_and_c02_ordinal(self):
        for value, expected in [('0','0'), ('0.25','1'), ('0.5','2'), ('0.75','3'), ('1','4')]:
            with self.subTest(code='E02', value=value):
                e,c=fixture.make(new=fixture.config('new',e02_mode='ratio'))
                c['facts']['E02-0']['value']=value
                c['reviewers'][0]['new']['E02']={'fact':'E02-0'}
                _,o=fixture.run(e,c)
                self.assertEqual(o['measurements']['new']['r1']['E02']['score'],expected)
        for value in ('-0.01','1.01'):
            e,c=fixture.make(new=fixture.config('new',e02_mode='ratio'))
            c['facts']['E02-0']['value']=value; c['reviewers'][0]['new']['E02']={'fact':'E02-0'}
            with self.assertRaises(ValueError): fixture.run(e,c)
        for grade in range(5):
            e,c=fixture.make(); c['facts']['C02']['value']=grade
            _,o=fixture.run(e,c)
            self.assertEqual(o['measurements']['new']['r1']['C02']['score'],str(grade))
        e,c=fixture.make(); c['facts']['C02']['value']=5
        with self.assertRaises(ValueError): fixture.run(e,c)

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

    def test_invalid_known_coverage_masked_at_ledger(self):
        e, c = fixture.make()
        objects = c['facts']['coverage']['value']
        objects.update({f'extra-{i}': copy.deepcopy(objects['0']) for i in range(98)})
        c['reviewers'][0]['new']['severity']['ledger']['requires'] = [fixture.unknown_dependency(c)]
        with self.assertRaises(ValueError): fixture.run(e, c)

    def test_invalid_known_coverage_masked_at_population(self):
        e, c = fixture.make()
        objects = c['facts']['coverage']['value']
        objects.update({f'extra-{i}': copy.deepcopy(objects['0']) for i in range(98)})
        c['reviewers'][0]['new']['severity']['population']['requires'] = [fixture.unknown_dependency(c)]
        with self.assertRaises(ValueError): fixture.run(e, c)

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

class PopulationConsistency(unittest.TestCase):
    def prepare(self, mode='fixed'):
        e,c=fixture.make(new=fixture.config('new',population_mode=mode))
        if mode=='per_event':
            c['facts']['ledger']['value']['event1']={'population':{'fact':'population'},'coverage':{'fact':'coverage'}}
        return e,c

    def reject_unchanged(self,e,c):
        fixture.freeze(e,c); e.lock(c,'locker',fixture.T0)
        before=e.audit.export()
        with self.assertRaises(ValueError): e.evaluate(c['id'],'r1',fixture.T1)
        self.assertEqual(e.audit.export(),before)
        self.assertEqual(e._runs,{})

    def test_known_p01_contradiction_cannot_be_masked(self):
        e,c=self.prepare(); c['facts']['p-B']['value']=0; c['facts']['p-Q2']['value']=0; c['facts']['p-Q3']['value']=0; c['facts']['p-Q4']['value']=1
        c['reviewers'][0]['new']['P01']['Q4']['requires']=[fixture.unknown_dependency(c)]
        self.reject_unchanged(e,c)

    def test_all_nested_p01_pairs_and_true_unknown(self):
        labels=('B','Q2','Q3','Q4')
        for first in range(3):
            for later in range(first+1,4):
                with self.subTest(first=first,later=later):
                    e,c=self.prepare()
                    for label in labels: c['facts']['p-'+label]['value']=0
                    c['facts']['p-'+labels[later]]['value']=1
                    c['reviewers'][0]['new']['P01'][labels[later]]['requires']=[fixture.unknown_dependency(c)]
                    self.reject_unchanged(e,c)
        e,c=fixture.make(profile=None)
        _,out=fixture.run(e,c)
        self.assertIsNone(out['measurements']['new']['r1']['P01']['score'])

    def test_per_event_with_all_dependencies_unknown(self):
        e,c=self.prepare('per_event'); c['facts']['population']['value']=2
        dep=fixture.unknown_dependency(c); sev=c['reviewers'][0]['new']['severity']
        sev['ledger']['requires']=[dep]
        ref=c['facts']['ledger']['value']['event1']
        ref['population']['requires']=[dep]; ref['coverage']['requires']=[dep]
        self.reject_unchanged(e,c)

    def test_known_subset_union_rejected_even_with_unknown_event(self):
        e,c=self.prepare(); c['facts']['population']['value']=4
        obj=c['facts']['coverage']['value']
        c['facts']['coverage2']=copy.deepcopy(c['facts']['coverage'])
        c['facts']['coverage2']['value']={'2':obj['2'],'3':obj['0'],'4':obj['1']}
        c['facts']['unknown-cover']=copy.deepcopy(c['facts'][fixture.unknown_dependency(c)])
        c['facts']['ledger']['value'].update(event2={'fact':'coverage2'},event3={'fact':'unknown-cover'})
        c['facts']['complete']['value']=0
        self.reject_unchanged(e,c)

    def test_duplicate_objects_and_exact_population_are_legal(self):
        e,c=self.prepare(); c['facts']['population']['value']=3
        c['facts']['ledger']['value']['event2']={'fact':'coverage'}
        _,out=fixture.run(e,c)
        self.assertEqual(out['measurements']['new']['r1']['S01']['score'],'4')

    def test_primary_unknown_does_not_invent_contradiction(self):
        for name in ('population','coverage','ledger'):
            with self.subTest(name=name):
                e,c=self.prepare(); c['facts'][name].update(status='U',value=None,evidence=[],reason='unknown',supplement='verify')
                _,out=fixture.run(e,c)
                self.assertIsNone(out['measurements']['new']['r1']['S01']['score'])

class ArchiveVersionIsolation(unittest.TestCase):
    def test_candidate_archive_rejected_by_v03_in_new_process(self):
        import irrm_engine as engine
        e,c=fixture.make(); fixture.run(e,c); archive,pin=engine.export_archive(e)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'candidate.json'; p.write_text(engine.canonical(archive),encoding='utf-8')
            code="from irrm_engine import *; from validate import ROLES,AUTH; import sys; restore_archive(parse(Path(sys.argv[1]).read_text(encoding='utf-8')),sys.argv[2],ROLES,AUTH)"
            cp=subprocess.run([sys.executable,'-c',code,str(p),pin],cwd=ROOT/'proposals/RP-004/v0.3',capture_output=True,text=True)
            self.assertNotEqual(cp.returncode,0)
            self.assertIn('engine or baseline version mismatch',cp.stderr)

    def test_frozen_v03_archive_rejected_by_candidate(self):
        import irrm_engine as engine
        ex=ROOT/'proposals/RP-004/v0.3/example'
        archive=json.loads((ex/'archive.json').read_text(encoding='utf-8'))
        pin=(ex/'archive.sha256').read_text().strip()
        trust=json.loads((ex/'trust_fixture.json').read_text(encoding='utf-8'))
        with self.assertRaisesRegex(ValueError,'engine or baseline version mismatch'):
            engine.restore_archive(archive,pin,**trust)

if __name__ == '__main__': unittest.main(verbosity=2)
