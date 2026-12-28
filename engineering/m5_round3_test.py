"""第三轮的保真、归档、缺失与准入边界回归。"""
from functools import lru_cache
from pathlib import Path
import unittest

from engineering.m5_round3 import study, inspect_public_matrix, read_json


@lru_cache
def result():
    return study()


class Round3Test(unittest.TestCase):
    def by_id(self, case):
        return next(row for row in result()['variants'] if row['id'] == case)

    def test_complete_four_arm_example(self):
        full = self.by_id('p0-x0-c0')
        self.assertEqual(list(full['new_scores']), sorted(full['new_scores']))
        self.assertEqual(len(full['new_scores']), 19)
        self.assertTrue(all(v is not None for v in full['new_scores'].values()))
        self.assertTrue(all(v['status'] == 'VALID' and v['T'] == '70'
                            and v['lo'] == v['hi'] and v['proposed_only']
                            for v in full['arms'].values()))
        self.assertTrue(full['archive_replay'])
        self.assertEqual(result()['human_reviews'], 0)
        self.assertEqual(result()['formal_decisions'], 0)

    def test_removed_scope_and_exposure_are_not_known_zero(self):
        scope, exposure, mixed = (self.by_id(x) for x in ('p1-x0-c0','p0-x1-c0','p1-x1-c0'))
        self.assertEqual(scope['new_missing'], ['S01'])
        self.assertEqual(exposure['new_missing'], ['S02'])
        self.assertEqual(mixed['new_missing'], ['S01','S02'])
        self.assertEqual(mixed['H'], 1)
        self.assertEqual(mixed['K'], -1)
        self.assertEqual(mixed['missing_source_ids'], ['EV-exposure','EV-population'])

    def test_configuration_is_not_factual_unknown(self):
        for row in [v for v in result()['variants'] if v['pending_configuration']]:
            self.assertEqual(row['arms']['A']['status'], 'VALID')
            self.assertEqual({'status'}, set(row['arms']['B']))
            self.assertTrue(all(row['arms'][a]['status'] == 'CONFIG_PENDING' for a in 'BCD'))
            self.assertIsNone(row['new_missing'])
        p = self.by_id('withheld-p01-fact')
        self.assertEqual(p['new_missing'], ['P01'])
        self.assertEqual(p['arms']['B']['status'], 'VALID')

    def test_ef_separation_and_interaction_are_reproducible(self):
        full=self.by_id('p0-x0-c0')
        e=self.by_id('withheld-e01-fact')
        self.assertEqual(e['new_missing'], ['E01'])
        for a in 'ACD':
            self.assertEqual(e['arms'][a],full['arms'][a])
        self.assertNotEqual(e['arms']['B'],full['arms']['B'])
        self.assertEqual(len(result()['interval_width_factorial']), 8)

    def test_m5_firebreaks(self):
        m5=result()['synthetic_m5']
        self.assertEqual(m5['complete_case_count'],1)
        self.assertEqual(m5['eligibility'], dict.fromkeys('ABCD',True))
        self.assertEqual(m5['recorded_reversal_count'],1)
        self.assertEqual(m5['D_status'],'UNCALIBRATED_SENSITIVITY_ONLY')
        self.assertEqual(result()['negative_controls'],
                         dict.fromkeys(['tampered_archive_rejected','out_of_pack_reference_rejected',
                                        'known_fact_without_evidence_rejected',
                                        'trial_issuance_rejected'],True))


class PublicStudyTest(unittest.TestCase):
    def setUp(self):
        d=Path(__file__).resolve().parents[1]/'research/IRRM/stages/M5/M5-Round3'
        self.indicators=read_json(d/'19项可测量性与证据矩阵.json')
        self.candidates=read_json(d/'九案逐指标登记.json')

    def test_fixed_scope_conserves_all_171_cells(self):
        b=inspect_public_matrix(self.indicators,self.candidates)
        self.assertEqual(b['screened_cells'],171)
        self.assertEqual(b['candidate_n'],9)
        self.assertEqual(b['real_four_arm_eligible'],0)
        self.assertIsNone(b['independent_factor_effect_estimates'])
        self.assertIsNone(b['public_score'])

    def test_omission_and_fake_permission_rejected(self):
        self.candidates['rows'][-1]['gates']['four_arm_admitted']=True
        with self.assertRaisesRegex(ValueError,'no organizational permission'):
            inspect_public_matrix(self.indicators,self.candidates)
        self.candidates['rows'].pop()
        with self.assertRaisesRegex(ValueError,'denominator changed'):
            inspect_public_matrix(self.indicators,self.candidates)

    def test_bad_indicator_key_rejected(self):
        self.candidates['rows'][0]['indicator_availability']['P01']=0
        with self.assertRaisesRegex(ValueError,'classifications'):
            inspect_public_matrix(self.indicators,self.candidates)


if __name__=='__main__':
    unittest.main()
