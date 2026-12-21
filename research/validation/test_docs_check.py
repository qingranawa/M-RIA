import json, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
import urllib.error
from research.validation.docs_check import links, markdown_lint, terminology, citation_errors, document_completeness, build_bundle, external_link_report, traceability_index, version_consistency, render_statistics, has_stat_placeholders

class DocCheckTests(unittest.TestCase):
    def test_markdown_positive_and_negative(self):
        self.assertEqual(markdown_lint('# 标题\n\n内容\n')[0],[])
        self.assertEqual(markdown_lint('---\nname: issue\n---\n')[0],[])
        errors,_=markdown_lint('# 标题\n### 跳级  \n```python\n')
        self.assertTrue(any('jumps' in x for x in errors)); self.assertTrue(any('trailing whitespace' in x for x in errors)); self.assertTrue(any('unclosed' in x for x in errors))
        self.assertTrue(any('table header/separator' in x for x in markdown_lint('| A | B |\n| --- |\n')[0]))
        self.assertTrue(any('table row has' in x for x in markdown_lint('| A | B |\n| --- | --- |\n| only-one |\n')[0]))
        self.assertTrue(any('unclosed' in x for x in markdown_lint('```text\n~~~\n')[0]))
    def test_link_encoded_unicode_and_anchor_boundary(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); target=root/'中文 文档.md'; target.write_text('# 目标\n')
            src=root/'index.md'; self.assertEqual(links('[文档](%E4%B8%AD%E6%96%87%20%E6%96%87%E6%A1%A3.md)',src,root),[])
            self.assertTrue(links('[坏](missing.md#none)',src,root))
    def test_terminology_warning_and_citation_validation(self):
        self.assertTrue(terminology('M RIA')['warnings'] if isinstance(terminology('M RIA'),dict) else terminology('M RIA'))
        idx={'evidence':[{'id':'e1','state':'not_obtained'}]}
        self.assertTrue(citation_errors('[@EVIDENCE:e1] [@EVIDENCE:missing]',idx))
    def test_document_required_sections(self):
        self.assertEqual(len(document_completeness('research_report','研究问题 方法 结果 局限')),0)
        self.assertEqual(len(document_completeness('protocol','')),4)
    def test_deterministic_build_bundle(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)/'src'; root.mkdir(); (root/'a.md').write_text('# A\n'); generated=root/'research-ci'; generated.mkdir(); (generated/'quality.json').write_text('{}'); out=Path(t)/'out'
            m1,h1=build_bundle(root,out,{'reports/result.md':'# Result 2\n'}); h2=build_bundle(root,out,{'reports/result.md':'# Result 2\n'})[1]
            self.assertEqual(h1,h2); self.assertEqual(m1['count'],2); self.assertEqual(m1['files'][0]['path'],'a.md')
            with zipfile.ZipFile(out/'mria-docs-bundle.zip') as z: self.assertEqual(z.read('_generated/reports/result.md'),b'# Result 2\n')
    def test_traceability_index_emits_machine_graph_and_empty_notice(self):
        idx={'study_id':'s','sources':[{'id':'src','path':'p'}],'evidence':[{'id':'e','source_id':'src'}],'cases':[{'id':'c','evidence_ids':['e']}],'conclusions':[{'id':'claim','text':'x','evidence_ids':['e'],'experiment_case_ids':['c']}] }
        graph=traceability_index([idx]); self.assertTrue(any(x['relation']=='supports_conclusion' for x in graph['edges']))
        self.assertEqual(traceability_index([])['index_count'],0)

    def test_traceability_ids_are_scoped_per_study(self):
        indexes=[{'study_id':sid,'evidence':[{'id':'e1'}]} for sid in ('study-a','study-b')]
        graph=traceability_index(indexes); evidence=[n for n in graph['nodes'] if n['type']=='evidence']
        self.assertEqual({n['id'] for n in evidence},{'study:study-a/evidence:e1','study:study-b/evidence:e1'})
        self.assertEqual({n['study_id'] for n in evidence},{'study-a','study-b'})

    def test_version_consistency_positive_negative_and_legacy_boundary(self):
        root=Path(__file__).resolve().parents[2]
        policy=json.loads((root/'docs/ci/version-policy.json').read_text(encoding='utf8'))
        schema=json.loads((root/'research/schema/v1/research-record.schema.json').read_text(encoding='utf8'))
        self.assertEqual(version_consistency(policy,schema,root,[]),[])
        broken={**policy,'version':'0.9.0'}
        self.assertIn('differs from schema version','\n'.join(version_consistency(broken,schema,root,[])))
        self.assertIn('unsupported version','\n'.join(version_consistency(policy,schema,root,[{'schema_version':'0.9.0'}])))
    def test_report_statistic_render_positive_negative_and_boundary(self):
        idx={'statistics':[{'name':'eligible_n','value':3}]}
        rendered,errors=render_statistics('有效样本 {{stat:eligible_n}}',idx,['eligible_n'])
        self.assertEqual((rendered,errors),('有效样本 3',[]))
        literal='Syntax `{{stat:example}}`\n```text\n{{stat:example}}\n```\nValue {{stat:eligible_n}}\n'
        rendered,errors=render_statistics(literal,idx,['eligible_n'])
        self.assertEqual(rendered,'Syntax `{{stat:example}}`\n```text\n{{stat:example}}\n```\nValue 3\n')
        self.assertTrue(has_stat_placeholders(literal)); self.assertFalse(has_stat_placeholders('`{{stat:literal}}`\n```text\n{{stat:literal}}\n```'))
        _,errors=render_statistics('{{stat:missing}}',idx,['missing'])
        self.assertTrue(any('unknown statistic placeholder' in e for e in errors))
        self.assertEqual(render_statistics('历史文字，无结构化引用',idx),('历史文字，无结构化引用',[]))
        _,errors=render_statistics('{{stat:eligible_n}}',{'statistics':[{'name':'eligible_n','value':2},{'name':'eligible_n','value':3}]},['eligible_n'])
        self.assertTrue(any('ambiguous' in e for e in errors))
    def test_external_link_status_categories_are_advisory(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); (root/'a.md').write_text('[a](https://a.invalid) [b](https://b.invalid) [c](https://c.invalid) [d](https://d.invalid)')
            def response(req,timeout):
                if 'a.invalid' in req.full_url: raise urllib.error.HTTPError(req.full_url,404,'gone',None,None)
                if 'b.invalid' in req.full_url: raise urllib.error.HTTPError(req.full_url,403,'restricted',None,None)
                if 'd.invalid' in req.full_url and req.method=='HEAD': raise urllib.error.HTTPError(req.full_url,405,'head unavailable',None,None)
                if 'd.invalid' in req.full_url:
                    class Reply:
                        status=200
                        def __enter__(self): return self
                        def __exit__(self,*args): return False
                    return Reply()
                raise urllib.error.URLError('temporary outage')
            with patch('research.validation.docs_check.urllib.request.urlopen',side_effect=response): rows=external_link_report(root)
            cats={r['url'].split('//')[1].split('/')[0]:r['category'] for r in rows}
            self.assertEqual(cats,{'a.invalid':'permanent','b.invalid':'access_limited','c.invalid':'temporary','d.invalid':'ok'})

if __name__=='__main__': unittest.main()
