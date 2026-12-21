from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from engineering import m5_round3_supplement as supplement
from engineering.m5_round3_measurement_error import run as run_measurement_error

class SupplementTest(unittest.TestCase):
    def test_all_frozen_rows_are_copied_exactly(self):
        matrix=supplement.build()
        self.assertTrue(supplement.validate(matrix))
        original=json.loads(supplement.SOURCE.read_text(encoding='utf-8'))
        self.assertEqual([r['frozen'] for r in matrix['rows']],original['rows'])

    def test_classification_is_locatability_not_score(self):
        matrix=supplement.build()
        self.assertEqual(sum(r['availability_counts']['P'] for r in matrix['rows']),80)
        self.assertEqual(sum(r['availability_counts']['A'] for r in matrix['rows']),56)
        self.assertEqual(sum(r['availability_counts']['I'] for r in matrix['rows']),16)
        self.assertEqual(sum(r['availability_counts']['N'] for r in matrix['rows']),19)
        self.assertEqual(sum(sum(r['availability_counts'].values()) for r in matrix['rows']),171)
        self.assertTrue(all(sum(r['availability_counts'].values())==9 for r in matrix['rows']))

    def test_generated_artifacts_match_source(self):
        matrix=supplement.build()
        self.assertEqual(supplement.markdown(matrix),supplement.OUT_MD.read_text(encoding='utf-8'))
        self.assertEqual(matrix,json.loads(supplement.OUT_JSON.read_text(encoding='utf-8')))

    def test_single_annotation_error_is_reproducible_and_crosses_fixed_threshold(self):
        with tempfile.TemporaryDirectory() as temp:
            result=run_measurement_error(Path(temp)/'error-study')
        self.assertEqual(result['changed_input']['source_value'],1)
        self.assertEqual(result['changed_input']['engine_annotation_value'],0)
        self.assertEqual(result['p01_score_delta'],-1)
        self.assertEqual(result['baseline']['arms']['A']['lo'],'75')
        self.assertEqual(result['misclassified']['arms']['A']['lo'],'75')
        self.assertEqual(result['baseline']['arms']['B']['lo'],'1175/16')
        self.assertEqual(result['misclassified']['arms']['B']['lo'],'1075/16')
        self.assertEqual(result['baseline']['arms']['C']['lo'],'2275/32')
        self.assertEqual(result['misclassified']['arms']['C']['lo'],'2025/32')
        self.assertEqual(result['arm_transitions']['B']['before'],'A')
        self.assertEqual(result['arm_transitions']['B']['after'],'E')
        self.assertEqual(result['arm_transitions']['C']['after'],'E')
        self.assertEqual(result['formal_decisions'],0)
        self.assertEqual(result['human_reviews'],0)

if __name__=='__main__': unittest.main()
