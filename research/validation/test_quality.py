import copy, hashlib, json, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from research.validation.quality import matrix_errors, coverage_errors, acceptance_report, changed_markdown, migration_register_errors, parameter_integrity_errors, docs_report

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

class DocumentationOwnershipTests(unittest.TestCase):
    def documentation_report(self, changes, documents, indexes, document_checksums=None):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)/'repository'; index_dir=root/'research/indexes'; index_dir.mkdir(parents=True)
            document_checksums = document_checksums or {}
            for rel,text in documents.items():
                (root/rel).write_bytes(text.encode('utf8'))
            for study,rel,evidence in indexes:
                data={'schema_version':'1.0.0','study_id':study,'stage':'M5-P','status':'active',
                      'sources':[{'id':'s','path':'source.md','kind':'legacy_document'}],
                      'evidence':[{'id':eid,'source_id':'s','state':state,**(
                          {'locator':'p1','sha256':'a'*64} if state=='available' else {})}
                          for eid,state in evidence],
                      'documents':([{'id':'doc','path':rel,'kind':'other','required_sections':['限定范围'],
                                     **({'sha256':document_checksums[rel]} if rel in document_checksums else {})}]
                                   if rel else [])}
                (index_dir/f'{study}.json').write_text(json.dumps(data),encoding='utf8')
            target='source.md'; (root/target).write_text('# 合成来源\n',encoding='utf8')
            with patch('research.validation.quality.ROOT',root),patch(
                'research.validation.quality.changed_markdown',return_value=([root/rel for rel in changes],[])):
                report=docs_report(Path(t)/'output')
            return {row['id']:row for row in report['checks']}

    def test_dci04_validates_each_report_against_its_own_index_only(self):
        findings=self.documentation_report(['a.md','b.md'],{
            'a.md':'# 限定范围\n[@EVIDENCE:shared]\n',
            'b.md':'# 限定范围\n[@EVIDENCE:b-only]\n'},[
                ('study-a','a.md',[('shared','available')]),
                ('study-b','b.md',[('shared','not_obtained'),('b-only','available')])])
        self.assertEqual(findings['DCI-04']['status'],'PASS',findings['DCI-04']['errors'])

    def test_dci04_rejects_evidence_from_another_index(self):
        findings=self.documentation_report(['a.md'],{
            'a.md':'# 限定范围\n[@EVIDENCE:b-only]\n',
            'b.md':'# 限定范围\n'},[
                ('study-a','a.md',[('a-only','available')]),
                ('study-b','b.md',[('b-only','available')])])
        self.assertEqual(findings['DCI-04']['status'],'ERROR')
        self.assertEqual(len(findings['DCI-04']['errors']),1)
        self.assertIn('unknown evidence id b-only',findings['DCI-04']['errors'][0])

    def test_dci04_rejects_unowned_citation_without_an_index(self):
        findings=self.documentation_report(['a.md'],{'a.md':'[@EVIDENCE:unknown]\n'},[])
        self.assertEqual(findings['DCI-04']['status'],'ERROR')
        self.assertIn('no indexed document record',' '.join(findings['DCI-04']['errors']))

    def test_dci04_rejects_ambiguous_document_ownership(self):
        findings=self.documentation_report(['a.md'],{'a.md':'# 限定范围\n[@EVIDENCE:shared]\n'},[
            ('study-a','a.md',[('shared','available')]),
            ('study-b','a.md',[('shared','available')])])
        self.assertEqual(findings['DCI-04']['status'],'ERROR')
        self.assertIn('ambiguous',' '.join(findings['DCI-04']['errors']))

    def test_dci04_ignores_code_examples_not_citations(self):
        findings=self.documentation_report(['a.md'],{'a.md':
            '`[@EVIDENCE:inline]`\n\n```text\n[@EVIDENCE:fenced]\n```\n'},[])
        self.assertEqual(findings['DCI-04']['status'],'NOTICE')

    def test_dci08_accepts_matching_ascii_hex_in_either_case(self):
        document='# 限定范围\n'
        digest=hashlib.sha256(document.encode('utf8')).hexdigest()
        for checksum in (digest,digest.upper(),digest[:32].upper()+digest[32:]):
            with self.subTest(checksum=checksum):
                gate=self.documentation_report(['a.md'],{'a.md':document},[
                    ('study-a','a.md',[])],{'a.md':checksum})['DCI-08']
                self.assertEqual(gate['status'],'PASS',gate['errors'])

    def test_dci08_rejects_mismatched_or_malformed_document_digest(self):
        document='# 限定范围\n'
        digest=hashlib.sha256(document.encode('utf8')).hexdigest()
        wrong=digest[:-1] + ('0' if digest[-1]!='0' else '1')
        for label,checksum,expected in (
            ('mismatch',wrong.upper(),'SHA-256 mismatch'),
            ('non-hex','g'+digest[1:],'expected 64 hexadecimal'),
            ('trailing newline',digest+'\n','expected 64 hexadecimal'),
            ('non-string',123,'expected 64 hexadecimal'),
            ('empty','','expected 64 hexadecimal'),
            ('explicit null',None,'expected 64 hexadecimal'),
        ):
            with self.subTest(label=label):
                gate=self.documentation_report(['a.md'],{'a.md':document},[
                    ('study-a','a.md',[])],{'a.md':checksum})['DCI-08']
                self.assertEqual(gate['status'],'ERROR',gate['errors'])
                self.assertIn(expected,'\n'.join(gate['errors']))

    def test_dci08_explicit_required_section_must_be_a_heading(self):
        findings=self.documentation_report(['a.md'],{'a.md':'# 其他\n文中提及限定范围。\n'},[
            ('study-a','a.md',[])])
        self.assertEqual(findings['DCI-08']['status'],'ERROR')
        self.assertEqual(findings['DCI-08']['errors'],["research/indexes/study-a.json -> a.md: missing required section '限定范围'"])

if __name__=='__main__': unittest.main()
