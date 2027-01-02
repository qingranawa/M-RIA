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
    def test_markdown_table_counts_only_unescaped_pipes(self):
        valid='| A \\| B | Value |\n| --- | --- |\n| x \\| y | z |\n'
        self.assertEqual(markdown_lint(valid)[0],[])
        genuine_three_columns='| A | B |\n| --- | --- |\n| x \\\\| y | z |\n'
        self.assertTrue(any('3 columns; expected 2' in err
                            for err in markdown_lint(genuine_three_columns)[0]))
        self.assertEqual(markdown_lint('A | B\n--- | ---\nx | z \\|\n')[0],[])

    def test_unicode_statistic_names_match_and_preserve_code_examples(self):
        name='平均 得分'
        idx={'statistics':[{'name':name,'value':2.5}]}
        text='结果 {{stat:平均 得分}}；代码 `{{stat:平均 得分}}`'
        self.assertTrue(has_stat_placeholders(text))
        self.assertEqual(render_statistics(text,idx,[name]),('结果 2.5；代码 `{{stat:平均 得分}}`',[]))
        self.assertIn('unknown statistic placeholder',
                      ' '.join(render_statistics('结果 {{stat:缺失}}',idx)[1]))

    def test_malformed_statistic_placeholders_fail_outside_only(self):
        idx={'statistics':[{'name':'有效分数','value':0}]}
        for token in ('{{stat:missing','{{stat:}}','{{stat:   }}','{{stat:有效分数}'):
            with self.subTest(token=token):
                self.assertTrue(has_stat_placeholders(token))
                text=f'原样示例 `{token}`；报告 {token}；已知 {{{{stat:有效分数}}}}'
                rendered,errors=render_statistics(text,idx)
                self.assertEqual(rendered,f'原样示例 `{token}`；报告 {token}；已知 0')
                self.assertEqual(len(errors),1,errors)
                self.assertIn('malformed statistic placeholder',errors[0])
        code='示例：`{{stat:missing`\n\n```text\n{{stat:}}\n```\n\n    {{stat:indented\n'
        self.assertFalse(has_stat_placeholders(code))
        self.assertEqual(render_statistics(code,idx),(code,[]))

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
        self.assertEqual(document_completeness('research_report',
            '## 研究问题\n\n## 研究方法 ###\n\n实验结果\n--------\n\n## 局限\n'),[])
        prose='研究问题 方法 结果 局限'
        self.assertEqual(len(document_completeness('research_report',prose)),4)
        self.assertEqual(len(document_completeness('report',prose)),4)
        self.assertEqual(len(document_completeness('report',
            '```markdown\n## 研究问题\n## 方法\n## 结果\n## 局限\n```\n')),4)
        self.assertEqual(len(document_completeness('protocol','')),4)
    def test_document_sections_cannot_all_be_satisfied_by_one_heading(self):
        self.assertEqual(len(document_completeness('report','## 研究问题 方法 结果 局限\n')),3)

    def test_deterministic_build_bundle(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)/'src'; root.mkdir(); (root/'a.md').write_text('# A\n'); generated=root/'research-ci'; generated.mkdir(); (generated/'quality.json').write_text('{}'); out=Path(t)/'out'
            with patch('zipfile.time.localtime',return_value=(2020,1,2,3,4,6,0,0,0)):
                m1,h1=build_bundle(root,out,{'reports/result.md':'# Result 2\n'})
            with patch('zipfile.time.localtime',return_value=(2025,7,8,9,10,12,0,0,0)):
                h2=build_bundle(root,out,{'reports/result.md':'# Result 2\n'})[1]
            self.assertEqual(h1,h2); self.assertEqual(m1['count'],2); self.assertEqual(m1['files'][0]['path'],'a.md')
            with zipfile.ZipFile(out/'mria-docs-bundle.zip') as z: self.assertEqual(z.read('_generated/reports/result.md'),b'# Result 2\n')
    def test_bundle_uses_only_its_generated_manifest(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)/'src'; root.mkdir(); out=Path(t)/'out'
            (root/'document-manifest.json').write_text('{"local":"separate source"}')
            (root/'a.md').write_text('# A\n')
            manifest,_=build_bundle(root,out)
            with zipfile.ZipFile(out/'mria-docs-bundle.zip') as z:
                self.assertEqual(z.namelist().count('document-manifest.json'),1)
                self.assertEqual(z.read('document-manifest.json'),
                                 (out/'document-manifest.json').read_bytes())
            self.assertEqual([x['path'] for x in manifest['files']],['a.md'])

    def test_bundle_rejects_conflicting_or_noncanonical_generated_name(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)/'src'; root.mkdir(); out=Path(t)/'out'
            generated=root/'_generated'; generated.mkdir()
            (generated/'view.md').write_text('# Source\n')
            with self.assertRaisesRegex(ValueError,'duplicate bundle member'):
                build_bundle(root,out,{'view.md':'# Rendered\n'})
            with self.assertRaisesRegex(ValueError,'invalid generated document path'):
                build_bundle(root,out,{'reports//view.md':'# Rendered\n'})

    def test_bundle_excludes_gitignore_sensitive_research_directories(self):
        sensitive = ('private-data', 'real-cases', 'reviewer-identities', 'unblinded-data')
        with tempfile.TemporaryDirectory() as t:
            root = Path(t) / 'src'; root.mkdir(); out = Path(t) / 'out'
            (root / 'README.md').write_text('# Public\n')
            (root / '.gitignore').write_text(
                '/private-data/\n/real-cases/\n/reviewer-identities/\n/unblinded-data/\n'
                '/test-evidence-*/\n/acceptance-evidence/\n', encoding='utf-8')
            for name in sensitive:
                folder = root / name
                folder.mkdir()
                (folder / 'secret.md').write_text('# synthetic secret fixture\n')
                (folder / 'secret.json').write_text('{"fixture":true}\n')
            evidence = root / 'test-evidence-local'
            evidence.mkdir()
            (evidence / 'note.md').write_text('# ignored evidence\n')
            (root / 'acceptance-evidence').mkdir()
            (root / 'acceptance-evidence' / 'summary.json').write_text('{}\n')
            manifest, _ = build_bundle(root, out)
            paths = [item['path'] for item in manifest['files']]
            self.assertEqual(paths, ['README.md'])
            with zipfile.ZipFile(out / 'mria-docs-bundle.zip') as archive:
                names = archive.namelist()
            for name in sensitive:
                self.assertNotIn(f'{name}/secret.md', names)
                self.assertNotIn(f'{name}/secret.json', names)
            self.assertNotIn('test-evidence-local/note.md', names)
            self.assertNotIn('acceptance-evidence/summary.json', names)

    def test_bundle_skips_symbolic_links_to_regular_sources(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)/'src'; root.mkdir(); out=Path(t)/'out'
            nested=root/'ordinary'; nested.mkdir()
            target=nested/'source.md'; target.write_text('# A\n')
            try:
                (root/'linked.md').symlink_to(target)
                (root/'linked-dir').symlink_to(nested,target_is_directory=True)
            except (NotImplementedError,OSError) as ex:
                self.skipTest(f'symlinks unavailable: {ex}')
            manifest,_=build_bundle(root,out)
            self.assertEqual([x['path'] for x in manifest['files']],['ordinary/source.md'])
            with zipfile.ZipFile(out/'mria-docs-bundle.zip') as z:
                self.assertEqual(z.namelist(),['document-manifest.json','ordinary/source.md'])

    def test_statistics_ignores_indented_examples_in_detection_and_rendering(self):
        text='    {{stat:known}}\r\n\n \t{{stat:unknown}}\n\t{{stat:known}}\n'
        idx={'statistics':[{'name':'known','value':3}]}
        self.assertFalse(has_stat_placeholders(text))
        self.assertEqual(render_statistics(text,idx),(text,[]))
        self.assertIn('must use',' '.join(render_statistics(text,idx,['known'])[1]))
        self.assertEqual(render_statistics(text+'\nValue {{stat:known}}\n',idx,['known']),
                         (text+'\nValue 3\n',[]))

    def test_traceability_index_emits_machine_graph_and_empty_notice(self):
        idx={'study_id':'s','sources':[{'id':'src','path':'p'}],'evidence':[{'id':'e','source_id':'src'}],'cases':[{'id':'c','evidence_ids':['e']}],'conclusions':[{'id':'claim','text':'x','evidence_ids':['e'],'experiment_case_ids':['c']}] }
        graph=traceability_index([idx]); self.assertTrue(any(x['relation']=='supports_conclusion' for x in graph['edges']))
        self.assertEqual(traceability_index([])['index_count'],0)

    def test_traceability_ids_are_scoped_per_study(self):
        indexes=[{'study_id':sid,'evidence':[{'id':'e1'}]} for sid in ('study-a','study-b')]
        graph=traceability_index(indexes); evidence=[n for n in graph['nodes'] if n['type']=='evidence']
        self.assertEqual({n['id'] for n in evidence},{'study:study-a/evidence:e1','study:study-b/evidence:e1'})
        self.assertEqual({n['study_id'] for n in evidence},{'study-a','study-b'})

    def test_traceability_preserves_local_ids_and_links_across_stages(self):
        stages = [
            {'study_id': 'same-study', 'stage': stage,
             'sources': [{'id': 'source', 'path': path}],
             'evidence': [{'id': 'evidence', 'source_id': 'source'}],
             'cases': [{'id': 'case', 'evidence_ids': ['evidence']}]}
            for stage, path in [('M4', 'm4-source.md'), ('M5-P', 'm5-source.md')]
        ]
        graph = traceability_index(stages)
        sources = {row['id']: row['label'] for row in graph['nodes']
                   if row['type'] == 'source'}
        self.assertEqual(sources, {
            'stage:M4/study:same-study/source:source': 'm4-source.md',
            'stage:M5-P/study:same-study/source:source': 'm5-source.md',
        })
        documents = {(row['from'], row['to']) for row in graph['edges']
                     if row['relation'] == 'documents'}
        self.assertEqual(documents, {
            (f'stage:{stage}/study:same-study/source:source',
             f'stage:{stage}/study:same-study/evidence:evidence')
            for stage in ('M4', 'M5-P')
        })
        self.assertEqual(graph, traceability_index(list(reversed(stages))))

    def test_traceability_preserves_legacy_graph_ids_verbatim(self):
        study = '中文研究/阶段?'
        source = '来源%1'
        evidence = '条目#2'
        graph = traceability_index([{
            'study_id': study,
            'sources': [{'id': source, 'path': '旧记录.md'}],
            'evidence': [{'id': evidence, 'source_id': source}],
        }])
        root = f'study:{study}/study:{study}'
        source_id = f'study:{study}/source:{source}'
        evidence_id = f'study:{study}/evidence:{evidence}'
        self.assertEqual(graph['nodes'], [
            {'id': evidence_id, 'type': 'evidence', 'study_id': study, 'label': evidence},
            {'id': source_id, 'type': 'source', 'study_id': study, 'label': '旧记录.md'},
            {'id': root, 'type': 'study', 'study_id': study, 'label': study},
        ])
        self.assertEqual(graph['edges'], [
            {'from': source_id, 'to': evidence_id, 'relation': 'documents'},
            {'from': root, 'to': source_id, 'relation': 'has_source'},
        ])

    def test_traceability_legacy_id_cannot_alias_staged_node(self):
        indexes = [
            {'study_id': 's/stage:M4', 'sources': [{'id': 'src', 'path': 'legacy.md'}],
             'evidence': [{'id': 'missing', 'source_id': 'not-a-node'}]},
            {'study_id': 's', 'stage': 'M4', 'sources': [{'id': 'src', 'path': 'staged.md'}]},
            {'study_id': '中文研究', 'stage': 'M5-P', 'sources': [{'id': 'src', 'path': 'same-root.md'}]},
            {'study_id': '中文研究'},
        ]
        graph = traceability_index(indexes)
        source_nodes = {row['id']: row['label'] for row in graph['nodes']
                        if row['type'] == 'source'}
        self.assertEqual(source_nodes, {
            'study:s/stage:M4/source:src': 'legacy.md',
            'stage:M4/study:s/source:src': 'staged.md',
            'stage:M5-P/study:%E4%B8%AD%E6%96%87%E7%A0%94%E7%A9%B6/source:src': 'same-root.md',
        })
        roots = [row['id'] for row in graph['nodes']
                 if row['type'] == 'study' and row['study_id'] == '中文研究']
        self.assertEqual(roots, ['study:中文研究/study:中文研究'])
        ids = {row['id'] for row in graph['nodes']}
        self.assertTrue(all(row['from'] in ids and row['to'] in ids for row in graph['edges']))
        self.assertEqual(graph, traceability_index(list(reversed(indexes))))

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
