import copy, json, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from research.validation.quality import matrix_errors, coverage_errors, acceptance_report, changed_markdown, migration_register_errors, parameter_integrity_errors

ROOT=Path(__file__).resolve().parents[2]
class QualityMatrixTests(unittest.TestCase):
    def test_positive_all_20_check_rows_have_real_files_and_scope(self): self.assertEqual(matrix_errors(root=ROOT),[])
    def test_negative_missing_check_and_file_are_rejected(self):
        data=json.loads((ROOT/'ci/acceptance-matrix.json').read_text(encoding='utf8'))
        data['checks'].pop(); self.assertIn('each RCI/DCI identifier', '\n'.join(matrix_errors(data,ROOT)))
        data=json.loads((ROOT/'ci/acceptance-matrix.json').read_text(encoding='utf8')); data['checks'][0]['tests']=['missing-test.py']
        self.assertIn('missing tests file', '\n'.join(matrix_errors(data,ROOT)))
        data=json.loads((ROOT/'ci/acceptance-matrix.json').read_text(encoding='utf8')); data['checks'][0]['id']=['RCI-01']
        self.assertIn('identifiers must be strings','\n'.join(matrix_errors(data,ROOT)))
    def test_boundary_matrix_empty_is_not_reported_as_complete(self):
        self.assertTrue(matrix_errors({'version':'1','checks':[]},ROOT))
        self.assertIn('must be an object',matrix_errors([] ,ROOT)[0])
        self.assertIn('must be an object','\n'.join(matrix_errors({'version':'1','checks':[None]},ROOT)))
    def test_positive_specification_clauses_map_to_real_code_and_tests(self):
        data=json.loads((ROOT/'research/validation/spec-coverage-v1.json').read_text(encoding='utf8'))
        self.assertEqual(coverage_errors(data,ROOT),[])
    def test_negative_missing_specification_clause_is_reported(self):
        data=json.loads((ROOT/'research/validation/spec-coverage-v1.json').read_text(encoding='utf8'))
        data['rules'][0]['clauses']=['proposals/RP-001/Rev.3/M-RIA-RP-001_Rev.3_G1_review.md::### Missing clause']
        self.assertIn('clause not found','\n'.join(coverage_errors(data,ROOT)))
    def test_boundary_empty_specification_map_is_not_complete(self):
        self.assertTrue(coverage_errors({'rules':[]},ROOT))
        self.assertIn('must be an object',coverage_errors(None,ROOT)[0])
        self.assertIn('must be an object','\n'.join(coverage_errors({'rules':[None]},ROOT)))
    def test_positive_acceptance_report_keeps_all_20_and_marks_other_gate_unrun(self):
        matrix=json.loads((ROOT/'ci/acceptance-matrix.json').read_text(encoding='utf8'))
        report=acceptance_report(matrix,[{'id':'RCI-01','status':'PASS','detail':'anchor ok'}],'research')
        self.assertEqual(len(report['checks']),20)
        self.assertEqual(report['checks'][0]['latest_verification']['status'],'PASS')
        self.assertEqual(report['checks'][10]['latest_verification']['status'],'NOT_RUN_IN_THIS_WORKFLOW')
    def test_negative_acceptance_report_preserves_error_detail(self):
        matrix=json.loads((ROOT/'ci/acceptance-matrix.json').read_text(encoding='utf8'))
        report=acceptance_report(matrix,[{'id':'DCI-03','status':'ERROR','errors':['missing section anchor']}],'docs')
        row=next(x for x in report['checks'] if x['id']=='DCI-03')
        self.assertEqual(row['latest_verification']['errors'],['missing section anchor'])
    def test_boundary_acceptance_report_with_no_checks_is_explicitly_unrun(self):
        report=acceptance_report({'version':'1','checks':[]},[],'research')
        self.assertEqual(report['checks'],[])
    def test_positive_changed_markdown_includes_base_worktree_and_untracked_files(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            for name in ('base.md','unstaged.md','staged.md','new.md','ignore.txt'): (root/name).write_text('# x\n')
            runs=[SimpleNamespace(returncode=0,stdout='base.md\0',stderr=''),SimpleNamespace(returncode=0,stdout='unstaged.md\0',stderr=''),SimpleNamespace(returncode=0,stdout='staged.md\0',stderr=''),SimpleNamespace(returncode=0,stdout='new.md\0ignore.txt\0',stderr='')]
            with patch('research.validation.quality.ROOT',root),patch('research.validation.quality.run',side_effect=runs): files,errors=changed_markdown('base')
            self.assertEqual(errors,[]); self.assertEqual({p.name for p in files},{'base.md','unstaged.md','staged.md','new.md'})
    def test_negative_changed_markdown_reports_base_ref_failure(self):
        with patch('research.validation.quality.run',return_value=SimpleNamespace(returncode=1,stdout='',stderr='missing ref')):
            files,errors=changed_markdown('base')
        self.assertEqual(files,[]); self.assertIn('missing ref',errors[0])
    def test_positive_migration_register_declares_compatible_scope_and_actions(self):
        self.assertEqual(migration_register_errors(ROOT),[])
    def test_negative_migration_register_missing_source_is_reported(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); folder=root/'research/indexes'; folder.mkdir(parents=True); (root/'research/validation').mkdir(parents=True); (root/'research/validation/adapters.py').write_text('# adapter')
            data={'format':'mria-research-migration-register/1.0.0','entries':[{'id':'legacy','status':'adapter_only','source_paths':['missing.csv'],'compatibility':'source kept','next_action':'review later'}]}
            (folder/'migration-register.json').write_text(json.dumps(data))
            self.assertIn('source path does not exist','\n'.join(migration_register_errors(root)))
    def test_boundary_empty_migration_register_is_not_accepted(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); folder=root/'research/indexes'; folder.mkdir(parents=True)
            (folder/'migration-register.json').write_text(json.dumps({'format':'mria-research-migration-register/1.0.0','entries':[]}))
            self.assertIn('unique IDs','\n'.join(migration_register_errors(root)))
            (folder/'migration-register.json').write_text(json.dumps({'format':'mria-research-migration-register/1.0.0','entries':[None]}))
            self.assertIn('must be an object','\n'.join(migration_register_errors(root)))
    def test_parameter_integrity_positive_negative_and_boundary(self):
        good='W7 = dict(zip(GROUPS, (25, 15, 20, 10, 10, 15, 5)))'
        self.assertEqual(parameter_integrity_errors(good,'70 分线',True),[])
        self.assertIn('changed','\n'.join(parameter_integrity_errors('W7 = dict(zip(GROUPS, (25, 15, 20, 10, 10, 15, 6)))','70 分线',True)))
        errors='\n'.join(parameter_integrity_errors('', '', False))
        self.assertIn('missing',errors); self.assertIn('threshold marker',errors); self.assertIn('baseline integrity',errors)

if __name__=='__main__': unittest.main()
