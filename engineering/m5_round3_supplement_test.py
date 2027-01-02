from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engineering import m5_round3_supplement as supplement
from engineering.m5_round3_measurement_error import run as run_measurement_error

class SupplementTest(unittest.TestCase):
    def test_research_summaries_are_copied_with_normative_references(self):
        matrix=supplement.build()
        self.assertTrue(supplement.validate(matrix))
        original=json.loads(supplement.SOURCE.read_text(encoding='utf-8'))
        rows = matrix['rows']
        self.assertEqual([r['research_summary'] for r in rows], original['rows'])
        self.assertTrue(all('frozen' not in row for row in rows))
        document = (supplement.ROOT / supplement.NORMATIVE_DOC).read_text(encoding='utf-8')
        markdown = supplement.markdown(matrix)
        self.assertIn('并非冻结规范原文', markdown)
        self.assertNotIn('冻结定义（原文）', markdown)
        self.assertNotIn('冻结操作（原文）', markdown)
        self.assertEqual(markdown.count('定义与测量判断（研究摘要）'), 19)
        self.assertEqual(markdown.count('操作要点（研究摘要）'), 19)
        self.assertEqual(markdown.count('**冻结规范原文**'), 19)
        self.assertEqual(len({row['normative_reference'] for row in rows}), 19)
        for row in rows:
            ident = row['id']
            heading, = (line[4:] for line in document.splitlines() if line.startswith(f'### M2-{ident} '))
            ref = f"{supplement.NORMATIVE_DOC.as_posix()}#{heading.lower().replace(' ', '-')}"
            self.assertEqual(row['normative_reference'], ref)
            self.assertIn(f'../../../../{ref}', markdown)
        p01 = next(row for row in rows if row['id'] == 'P01')
        self.assertIn('至少三名独立评审员', p01['minimum_evidence'])
        self.assertIn('不知道 IRI 和其他评分', p01['improvement'])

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

    def _run_check(self, json_path, md_path, *optimize):
        env = os.environ.copy()
        env['PYTHONOPTIMIZE'] = '0'
        command = [sys.executable, '-B', *optimize, '-c',
                   'from engineering import m5_round3_supplement as s; '
                   'from pathlib import Path; import sys; '
                   's.OUT_JSON=Path(sys.argv[1]); s.OUT_MD=Path(sys.argv[2]); '
                   'sys.argv=["m5_round3_supplement","--check"]; s.main()',
                   str(json_path), str(md_path)]
        return subprocess.run(command, cwd=supplement.ROOT, env=env, capture_output=True, text=True)

    def test_check_accepts_matching_artifacts_in_normal_and_optimized_modes(self):
        matrix = supplement.build()
        with tempfile.TemporaryDirectory() as temp:
            json_path = Path(temp) / 'matrix.json'
            md_path = Path(temp) / 'matrix.md'
            json_path.write_text(json.dumps(matrix, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            md_path.write_text(supplement.markdown(matrix), encoding='utf-8')
            for flags in ((), ('-O',), ('-OO',)):
                with self.subTest(flags=flags):
                    result = self._run_check(json_path, md_path, *flags)
                    self.assertEqual(result.returncode, 0, result.stderr)

    def test_check_rejects_mismatched_artifacts_under_optimize(self):
        matrix = supplement.build()
        with tempfile.TemporaryDirectory() as temp:
            json_path = Path(temp) / 'matrix.json'
            md_path = Path(temp) / 'matrix.md'
            json_path.write_text(json.dumps({'rows': []}, ensure_ascii=False) + '\n', encoding='utf-8')
            md_path.write_text('# mismatch\n', encoding='utf-8')
            for flags in ((), ('-O',), ('-OO',)):
                with self.subTest(flags=flags):
                    result = self._run_check(json_path, md_path, *flags)
                    self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_invalid_matrix_is_rejected_before_write(self):
        matrix = supplement.build()
        matrix['rows'][0]['classification'] = ['not-a-real-class']
        with tempfile.TemporaryDirectory() as temp:
            json_path = Path(temp) / 'out.json'
            md_path = Path(temp) / 'out.md'
            with patch.object(supplement, 'build', return_value=matrix), \
                    patch.object(supplement, 'OUT_JSON', json_path), \
                    patch.object(supplement, 'OUT_MD', md_path), \
                    patch.object(sys, 'argv', ['m5_round3_supplement']):
                with self.assertRaises(ValueError):
                    supplement.main()
            self.assertFalse(json_path.exists())
            self.assertFalse(md_path.exists())

if __name__=='__main__': unittest.main()
