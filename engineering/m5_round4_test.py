"""Registered-source and result-contract checks for the Round 4 constructed study."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from fractions import Fraction
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import tempfile
import unittest

from engineering import m5_round4_entry

study = m5_round4_entry.configure()


ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / 'research/IRRM/stages/M5/M5-Round4'
ARCHIVE = PACK / '实验归档'
JOINT_BASELINES = ('uniform-2', 'thr-CD-center')
JOINT_SCENARIOS = (
    'same-direction',
    'opposite-offset',
    'IRI7 partial offset versus IRI5',
    'shared coverage × S04 maximum interaction',
    'measurement error plus Unknown',
    'independent error order',
)


class Round4ContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.protocol = json.loads((PACK / 'protocol.lock.json').read_text(encoding='utf-8'))
        cls.results = json.loads((ARCHIVE / 'results.json').read_text(encoding='utf-8'))
        cls.analysis = json.loads((ARCHIVE / 'analysis.json').read_text(encoding='utf-8'))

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

    def test_reported_measurements_are_bound_to_replayed_engine_outcomes(self):
        row = self.results['single_factor_trials'][0]
        self.assertEqual(row['trial_id'], 'T0001-directional-E03-down')
        base = self.results['baseline_runs'][row['baseline_key']]
        report = {'baseline_runs': {row['baseline_key']: base},
                  'single_factor_trials': [row], 'evidence_link_trials': [],
                  'G1_controls': [], 'joint_experiments': []}
        # Read two unchanged, synthetic reference packs; link summaries to the actual
        # engine outcomes, not to the corresponding values in results.json.
        replayed = {}
        with study.r3.frozen_suite() as (m5, m4):
            for source in (base, row):
                pack = study.read_pack(ARCHIVE, source)
                restored = m5.E.restore_archive(pack['archive'], pack['archive_sha256'],
                                                {**m4.ROLES, 'r3': ['reviewer']}, m4.AUTH)
                outcome = restored.replay(pack['run_sha256'])
                replayed[source['pack']['file']] = study.replay_measurements(pack, outcome, m5)
        study.verify_replayed_measurements(report, replayed)

        def replace_case(report, path, value):
            leaf = report
            for key in path[:-1]:
                leaf = leaf[key]
            leaf[path[-1]] = value

        trial = ('single_factor_trials', 0)
        for path, value in (
            (trial + ('arm_delta', 'B', 'lower'), '999'),
            (trial + ('arm_delta', 'B', 'upper'), '999'),
            (trial + ('arm_delta', 'B', 'relative_upper'), '999'),
            (trial + ('arm_delta', 'B', 'base_distance'), '999'),
            (trial + ('indicator_delta',), '999'),
            (trial + ('unknown_width', 'B'), '999'),
            (trial + ('after_arms', 'B', 'hi'), '999'),
            (('baseline_runs', row['baseline_key'], 'sqs', row['indicator']), '999'),
        ):
            with self.subTest(path=path):
                damaged = deepcopy(report)
                replace_case(damaged, path, value)
                with self.assertRaisesRegex(AssertionError, 'replay'):
                    study.verify_replayed_measurements(damaged, replayed)

        # Even a mutually consistent change to the reported after-value and its
        # recomputed delta must not pass if they no longer match the engine.
        damaged = deepcopy(report)
        variant = damaged['single_factor_trials'][0]
        variant['after_arms']['B']['lo'] = variant['after_arms']['B']['hi'] = '999'
        variant['arm_delta'] = study.arm_delta(base, {'arms': variant['after_arms']})
        with self.assertRaisesRegex(AssertionError, 'replay'):
            study.verify_replayed_measurements(damaged, replayed)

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


    def test_directional_denominators_count_trials_once_and_pair_by_arm(self):
        trials = [row for row in self.results['single_factor_trials']
                  if row['kind'] == 'directional' and row['status'] == 'VALID']
        self.assertEqual(len({row['trial_id'] for row in trials}), len(trials))
        by_indicator = Counter(row['indicator'] for row in trials)
        by_pair = Counter((row['indicator'], arm) for row in trials for arm in 'ABCD'
                          if row['arm_delta'][arm]['status'] == 'VALID')
        summary = self.analysis['indicator_sensitivity']
        recorded = {ident: entry['valid_directional_n'] for ident, entry in summary.items()}
        self.assertEqual(recorded, dict(by_indicator))
        self.assertEqual(sum(recorded.values()), self.results['counts']['directional_valid'])
        for ident, entry in summary.items():
            with self.subTest(indicator=ident):
                self.assertEqual({arm: entry['by_arm'][arm]['valid_pairs'] for arm in 'ABCD'},
                                 {arm: by_pair[ident, arm] for arm in 'ABCD'})
        for arm in 'ABCD':
            self.assertEqual(self.analysis['arm_metrics'][arm]['n_valid_pairs'],
                             sum(by_pair[ident, arm] for ident in summary))

    def test_evidence_misassociation_reuses_another_fact_in_same_archive(self):
        for row in self.results['evidence_link_trials']:
            with self.subTest(indicator=row['indicator']):
                self.assertEqual(row['status'], 'VALID')
                injection = row['injection']
                field = injection['field']
                source, target = injection['from_evidence'], injection['to_evidence']
                base = study.read_pack(ARCHIVE, self.results['baseline_runs'][row['baseline_key']])
                variant = study.read_pack(ARCHIVE, row)
                self.assertNotEqual(source, target)
                self.assertTrue(target in base['evidence'], f'{target} was not in the original evidence pack')
                self.assertEqual(variant['evidence'], base['evidence'])
                self.assertEqual(variant['evidence_manifest'], base['evidence_manifest'])
                original = base['case_input']['facts']
                other = base['evidence'][target]['fact_id']
                self.assertNotEqual(other, field)
                self.assertEqual(original[other]['status'], 'KNOWN')
                self.assertIn(target, original[other]['evidence'])
                self.assertIn(source, original[field]['evidence'])
                self.assertEqual(variant['case_input']['facts'],
                                 {**original, field: {**original[field], 'evidence': [target]}})

    def test_registered_joint_scenarios_cover_both_grid_and_threshold(self):
        runs = self.results['joint_experiments']
        wanted = {(baseline, scenario) for baseline in JOINT_BASELINES
                  for scenario in JOINT_SCENARIOS}
        actual = {(row.get('baseline_key'), row['experiment']) for row in runs}
        self.assertEqual(actual, wanted)
        self.assertEqual(len(runs), len(wanted))
        for row in runs:
            with self.subTest(baseline=row['baseline_key'], scenario=row['experiment']):
                if row['experiment'] == 'independent error order':
                    self.assertEqual(len(row['runs']), 2)
                    self.assertTrue(row['same_normalized_final_input_and_results'])
                else:
                    self.assertTrue({'baseline', 'A', 'B', 'AB'} <= row.keys())
                    packs = [row[key]['pack']['file'] for key in ('baseline', 'A', 'B', 'AB')]
                    self.assertEqual(len(set(packs)), 4)
                    reference = self.results['baseline_runs'][row['baseline_key']]
                    self.assertEqual(row['baseline']['sqs'], reference['sqs'])
                    self.assertEqual(row['baseline']['arms'], reference['arms'])
                    if row['baseline_key'] == 'thr-CD-center':
                        for arm in 'CD':
                            score = row['baseline']['arms'][arm]
                            self.assertEqual(
                                [Fraction(score[k]) for k in ('lo', 'hi', 'T')], [70, 70, 70])

    def test_same_and_opposite_direction_controls_match_the_combined_mutations(self):
        runs = {(row.get('baseline_key'), row['experiment']): row
                for row in self.results['joint_experiments']}
        for baseline in JOINT_BASELINES:
            for scenario in JOINT_SCENARIOS[:2]:
                with self.subTest(baseline=baseline, scenario=scenario):
                    self.assertIn((baseline, scenario), runs)
                    row = runs[baseline, scenario]
                    self.assertTrue({'baseline', 'A', 'B', 'AB'} <= row.keys())
                    facts = {key: study.read_pack(ARCHIVE, row[key])['case_input']['facts']
                             for key in ('baseline', 'A', 'B', 'AB')}

                    def changed_values(variant):
                        original = facts['baseline']
                        self.assertEqual(set(variant), set(original))
                        return {name: (fact['status'], fact['value']) for name, fact in variant.items()
                                if (fact['status'], fact['value']) !=
                                (original[name]['status'], original[name]['value'])}

                    a = changed_values(facts['A'])
                    b = changed_values(facts['B'])
                    self.assertEqual(set(a), {'population'})
                    self.assertEqual(set(b), {'exposure'})
                    self.assertEqual(changed_values(facts['AB']), a | b)
                    self.assertLess(Fraction(row['A']['sqs']['S01']), Fraction(row['baseline']['sqs']['S01']))
                    op = self.assertLess if scenario == 'same-direction' else self.assertGreater
                    op(Fraction(row['B']['sqs']['S02']), Fraction(row['baseline']['sqs']['S02']))

    def test_joint_effects_are_recomputed_from_all_four_registered_cases(self):
        runs = {(row.get('baseline_key'), row['experiment']): row
                for row in self.results['joint_experiments']}
        contrasts = self.analysis.get('joint_contrasts')
        self.assertIsInstance(contrasts, list)
        computed = {(row['baseline_key'], row['experiment']): row for row in contrasts}

        def effect(values, *, interaction):
            if interaction:
                if any(v is None for v in values):
                    return None
                base, a, b, combined = map(Fraction, values)
                return combined - a - b + base
            base, _, _, combined = values
            return None if base is None or combined is None else Fraction(combined) - Fraction(base)

        for baseline in JOINT_BASELINES:
            for scenario in JOINT_SCENARIOS[:-1]:
                with self.subTest(baseline=baseline, scenario=scenario):
                    key = baseline, scenario
                    observed = computed[key]
                    if scenario in JOINT_SCENARIOS[:2]:
                        self.assertEqual(observed['status'], 'MATCHED')
                    cases = [runs[key][kind] for kind in ('baseline', 'A', 'B', 'AB')]
                    for section in ('net_delta', 'interaction'):
                        target = observed[section]
                        is_interaction = section == 'interaction'
                        self.assertEqual(set(target['indicator_sqs']), set(study.INDICATORS))
                        for ident in study.INDICATORS:
                            actual = target['indicator_sqs'][ident]
                            expected = effect([case['sqs'][ident] for case in cases],
                                              interaction=is_interaction)
                            self.assertEqual(None if actual is None else Fraction(actual), expected)
                        for arm in 'ABCD':
                            for end in ('lo', 'hi'):
                                actual = target['iri_endpoints'][arm][end]
                                expected = effect([case['arms'][arm].get(end) for case in cases],
                                                  interaction=is_interaction)
                                self.assertEqual(None if actual is None else Fraction(actual), expected)

    def test_generator_emits_portable_archive_reference_for_windows_paths(self):
        class WindowsTextPath:
            def __init__(self, native):
                self.native = native

            def __truediv__(self, name):
                return WindowsTextPath(self.native / name)

            def mkdir(self, **kwargs):
                self.native.mkdir(**kwargs)

            def write_bytes(self, data):
                self.native.write_bytes(data)

            def relative_to(self, root):
                return PureWindowsPath(*self.native.relative_to(root).parts)

        with tempfile.TemporaryDirectory(prefix='mria-r4-path-test-') as path:
            root = Path(path)
            target = PurePosixPath('packs', 'scenario', 'case.json.gz')
            pack = study.record_run(root, WindowsTextPath(root / 'packs' / 'scenario'), 'case',
                                    {}, {}, {}, 'constructed-case', {}, 'test-digest', {})
            self.assertEqual(pack['file'], target.as_posix())
            self.assertTrue((root / target).is_file())


    def test_joint_g1_denominators_and_transitions_use_only_comparable_pairs(self):
        pairs={(row['baseline_key'], row['experiment']):row
               for row in self.analysis['joint_contrasts']}
        totals={arm:Counter() for arm in 'ABCD'}
        for source in self.results['joint_experiments']:
            baseline, name=source['baseline_key'], source['experiment']
            row=pairs[baseline,name]
            for arm in 'ABCD':
                with self.subTest(baseline=baseline, scenario=name, arm=arm):
                    actual=row['g1_pairing'][arm]
                    order=name=='independent error order'
                    unknown=name=='measurement error plus Unknown'
                    got=None if order else (source['baseline']['arms'][arm]['G1'],
                                             source['AB']['arms'][arm]['G1'])
                    total=totals[arm]
                    total['slots']+=1
                    self.assertEqual(actual['slot_n'],1)
                    self.assertEqual(actual['observed_transition'],
                                     None if got is None else {'from':got[0],'to':got[1]})
                    if order or unknown:
                        self.assertEqual(actual['comparable_n'],0)
                        self.assertEqual(actual['noncomparable_n'],1)
                        self.assertEqual(actual['reason'],
                                         'ORDER_CONTROL_ONLY' if order else 'UNKNOWN_INPUT')
                        self.assertEqual(actual['transition_counts'],{})
                        self.assertEqual(actual['flip_n'],0)
                        self.assertIsNone(actual['flip_rate'])
                        total['noncomparable']+=1
                        continue
                    self.assertEqual(actual['comparable_n'],1)
                    self.assertEqual(actual['noncomparable_n'],0)
                    self.assertIsNone(actual['reason'])
                    self.assertEqual(actual['transition_counts'],{f'{got[0]}→{got[1]}':1})
                    self.assertEqual(actual['flip_n'],int(got[0]!=got[1]))
                    self.assertEqual(actual['flip_rate'],'1' if got[0]!=got[1] else '0')
                    total['comparable']+=1
                    total['flips']+=actual['flip_n']
        for arm,wanted in zip('ABCD',(0,1,2,2),strict=True):
            self.assertEqual(totals[arm],Counter(slots=12,comparable=8,noncomparable=4,flips=wanted))
        summaries=self.analysis['joint_g1_summary']
        self.assertEqual(summaries['same-direction']['C']['transition_counts'],{'A→E':1,'E→E':1})
        self.assertEqual(summaries['same-direction']['C']['flip_rate'],'1/2')
        self.assertEqual(summaries['measurement error plus Unknown']['A']['exclusion_counts'],{'UNKNOWN_INPUT':2})
        self.assertEqual(summaries['independent error order']['A']['exclusion_counts'],{'ORDER_CONTROL_ONLY':2})
        self.assertIsNone(summaries['measurement error plus Unknown']['A']['flip_rate'])


if __name__ == '__main__':
    unittest.main()
