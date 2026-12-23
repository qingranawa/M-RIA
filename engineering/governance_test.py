"""治理检查的可执行正常及负向用例。"""
import copy
import tempfile
import hashlib
import json
import subprocess
import sys
import shutil
from pathlib import Path
import unittest
from engineering import governance_check as g


class GovernanceTest(unittest.TestCase):
    def setUp(self):
        self.data = g.load_registry()

    def errors(self, data=None):
        return g.check_registry(data or self.data, g.ROOT)

    def test_current_registry(self):
        self.assertEqual(self.errors(), [])

    def test_new_g2_proposal_number_is_valid(self):
        data = copy.deepcopy(self.data)
        data['proposals'].append({'id': 'R-G2-001', 'series': 'G2', 'status': 'pending_archive'})
        with tempfile.TemporaryDirectory(dir=g.ROOT) as tmp:
            root = Path(tmp)
            for folder in ('docs','modules','proposals','reviews','standards'):
                shutil.copytree(g.ROOT / folder, root / folder)
            with (root/'docs/governance/proposals.md').open('a', encoding='utf-8') as f: f.write('\n| R-G2-001 | G2 | 待归档 | 待归档 |\n')
            self.assertEqual(g.check_registry(data, root), [])

    def test_number_series_must_match(self):
        data = copy.deepcopy(self.data)
        data['proposals'].append({'id': 'R-G2-001', 'series': 'G3', 'status': 'pending_archive'})
        self.assertTrue(any('系列' in e for e in self.errors(data)))

    def test_duplicate_mapping_is_rejected(self):
        data = copy.deepcopy(self.data)
        data['proposals'].append(copy.deepcopy(data['proposals'][0]))
        self.assertTrue(any('重复' in e for e in self.errors(data)))

    def test_missing_series_is_rejected(self):
        data = copy.deepcopy(self.data)
        data['series'].pop()
        self.assertTrue(any('系列' in e for e in self.errors(data)))

    def test_missing_version_and_dependency_are_rejected(self):
        data = copy.deepcopy(self.data)
        data['proposals'][0]['path'] = 'proposals/RP-001/nonexistent'
        data['dependencies'][0]['commit'] = 'bad'
        errors = self.errors(data)
        self.assertTrue(any('路径' in e for e in errors))
        self.assertTrue(any('提交' in e for e in errors))

    def test_candidate_cannot_be_formal(self):
        data = copy.deepcopy(self.data)
        data['proposals'][0]['status'] = 'formal'
        self.assertTrue(any('发布裁定' in e for e in self.errors(data)))

    def test_branch_paths(self):
        good = [('JR01/001-test','IRRM/dev'),
                ('IRRM/M6','IRRM/dev'), ('IRRM/dev','release/v1.2.3'),
                ('release/v1.2.3','main'), ('main','IRRM/dev')]
        good += [('CORE/dev','governance/integration'), ('governance/integration','main')]
        for head, base in good:
            self.assertTrue(g.valid_branch_path(head, base), (head, base))
        self.assertTrue(g.valid_branch_path('CORE/001-governance-and-layout','main', pr=6, state='open', changed=['README.md'], exceptions=self.data['branch_exceptions']))
        for head, base in [('JR01/001-test','main'), ('IRRM/M6','G2/dev'),
                           ('IRRM/dev','main'), ('foo/','IRRM/dev')]:
            self.assertFalse(g.valid_branch_path(head, base), (head, base))

    def test_governance_integration_scope(self):
        self.assertTrue(g.valid_branch_path('governance/integration','main',changed=['docs/governance.md']))
        self.assertFalse(g.valid_branch_path('governance/integration','main',changed=['standards/model.md']))
        self.assertFalse(g.valid_branch_path('CORE/dev','main',changed=['docs/governance.md']))
        self.assertFalse(g.valid_branch_path('IRRM/dev','governance/integration'))

    def test_ci_main_direct_workflow_pr(self):
        for head in ('ci/research-documentation', 'ci/更新文档检查'):
            with self.subTest(head=head):
                self.assertTrue(g.valid_branch_path(
                    head, 'main', pr=27, state='open', same_repository=True,
                    changed=['.github/workflows/docs.yml', '.github/workflows/research.yaml']))

    def test_ci_main_direct_requires_verified_same_repository(self):
        inputs = dict(pr=901, state='open', changed=['.github/workflows/docs.yml'])
        self.assertFalse(g.valid_branch_path('ci/文档检查', 'main', **inputs))
        for provenance in (False, None, 0, 1, 'true'):
            with self.subTest(provenance=provenance):
                self.assertFalse(g.valid_branch_path(
                    'ci/文档检查', 'main', same_repository=provenance, **inputs))

    def test_ci_main_direct_checks_both_repository_identities(self):
        branch, target = 'ci/文档检查', 'main'
        repo = {'id': 913, 'full_name': 'fixture/project'}
        event = {
            'repository': repo.copy(),
            'pull_request': {
                'head': {'ref': branch, 'repo': repo.copy()},
                'base': {'ref': target, 'repo': repo.copy()},
            },
        }

        def allowed(payload, environment_repo=repo['full_name']):
            return g.valid_branch_path(
                branch, target, pr=902, state='open',
                changed=['.github/workflows/research.yaml'],
                same_repository=g.same_repository_pr(
                    payload, branch, target, environment_repo))

        self.assertTrue(allowed(event))
        self.assertFalse(allowed(event, None))
        self.assertFalse(allowed(event, 'other/project'))
        for side in ('head', 'base'):
            for mismatch in (
                {'id': 914, 'full_name': repo['full_name']},
                {'id': repo['id'], 'full_name': 'other/project'},
                {'id': float(repo['id']), 'full_name': repo['full_name']},
                {'full_name': repo['full_name']}, {'id': repo['id']}, None,
            ):
                with self.subTest(side=side, repo=mismatch):
                    altered = copy.deepcopy(event)
                    altered['pull_request'][side]['repo'] = mismatch
                    self.assertFalse(allowed(altered))

    def test_ci_main_direct_does_not_accept_other_branches_or_pr_states(self):
        for head, base, pr, state in (
            ('CI/research', 'main', 27, 'open'), ('ci/research/extra', 'main', 27, 'open'),
            ('ci/', 'main', 27, 'open'), ('ci/research', 'ENG/dev', 27, 'open'),
            ('ci/research', 'main', None, 'open'), ('ci/research', 'main', 0, 'open'),
            ('ci/research', 'main', 27, None), ('ci/research', 'main', 27, 'closed'),
        ):
            with self.subTest(head=head, base=base, pr=pr, state=state):
                self.assertFalse(g.valid_branch_path(
                    head, base, pr=pr, state=state, changed=['.github/workflows/docs.yml'],
                    same_repository=True))

    def test_ci_main_direct_fails_without_complete_allowed_paths(self):
        for paths in (None, [], ['.github/workflows/other.yml'],
                      ['.github/workflows/acceptance.yml', '.github/workflows/docs.yml'],
                      ['.github/workflows/sub/docs.yml'], ['.github/workflows/docs.yaml.disabled'],
                      ['./.github/workflows/docs.yml'], ['/.github/workflows/docs.yml'],
                      ['.github/workflows/../workflows/docs.yml'], ['.github\\workflows\\docs.yml'],
                      ['.github/workflows/docs.yml', 'research/schema/study.schema.json'],
                      ['.github/workflows/docs.yml', 'standards/model.md'],
                      ['.github/workflows/docs.yml', 'engineering/engine_input.py'],
                      ['.github/workflows/docs.yml', 'engineering/governance_check.py'],
                      ['.github/workflows/docs.yml', 'engineering/governance_registry.json'],
                      ['.github/workflows/docs.yml', '.github/CODEOWNERS']):
            with self.subTest(paths=paths):
                self.assertFalse(g.valid_branch_path(
                    'ci/research', 'main', pr=27, state='open', changed=paths, same_repository=True))

    def test_release_baseline_sync_requires_same_repository_open_pr(self):
        state = {'pr': 28, 'state': 'open', 'changed': ['docs/ci/checks.md'], 'same_repository': True}
        self.assertTrue(g.valid_branch_path('main', 'release/v0.0.1', **state))
        for head, base in [('ci/test', 'release/v0.0.1'), ('main', 'release/v0.0.2'),
                           ('main', 'release/v1.2.3')]:
            with self.subTest(head=head, base=base):
                self.assertFalse(g.valid_branch_path(head, base, **state))
        for override in ({'same_repository': False}, {'state': 'closed'}, {'pr': None},
                         {'pr': True}, {'pr': 0}, {'changed': []}, {'changed': None}):
            with self.subTest(override=override):
                self.assertFalse(g.valid_branch_path('main', 'release/v0.0.1', **(state | override)))
        self.assertFalse(g.valid_branch_path('main', 'release/v0.0.1'))

    def test_release_sync_event_matches_repository_and_refs(self):
        repo = {'id': 1474344477, 'full_name': 'qingranawa/M-RIA'}
        event = {
            'repository': repo.copy(),
            'pull_request': {
                'head': {'ref': 'main', 'repo': repo.copy()},
                'base': {'ref': 'release/v0.0.1', 'repo': repo.copy()},
            },
        }
        def is_same(payload, repository=repo['full_name']):
            return g.same_repository_pr(payload, 'main', 'release/v0.0.1', repository)
        self.assertTrue(is_same(event))
        self.assertFalse(is_same(event, repository='someone/M-RIA'))
        self.assertFalse(is_same(event, repository=None))
        for side, key, value in [('head', 'repo', {'id': 14, 'full_name': 'someone/M-RIA'}),
                                 ('base', 'repo', None), ('head', 'ref', 'not-main'),
                                 ('base', 'ref', 'release/v0.0.2')]:
            altered = copy.deepcopy(event)
            altered['pull_request'][side][key] = value
            with self.subTest(side=side, key=key, value=value):
                self.assertFalse(is_same(altered))

    def test_historical_mapping_must_match(self):
        data = copy.deepcopy(self.data)
        next(p for p in data['proposals'] if p['id'] == 'RP-007')['mapping'] = 'R-JR02-001'
        self.assertTrue(any('RP-007' in e for e in self.errors(data)))

    def test_version_wrong_directory(self):
        data = copy.deepcopy(self.data)
        data['proposals'][0]['version'] = 'Rev.2'
        self.assertTrue(any('版本' in e for e in self.errors(data)))

    def test_unregistered_version_is_rejected(self):
        data = copy.deepcopy(self.data)
        data['proposals'][0]['versions'].pop()
        self.assertTrue(any('版本登记' in e for e in self.errors(data)))

    def test_missing_research_review(self):
        data = copy.deepcopy(self.data)
        data['proposals'][0]['review_record'] = 'reviews/missing.md'
        self.assertTrue(any('审议依据' in e for e in self.errors(data)))

    def test_missing_release_record(self):
        data = copy.deepcopy(self.data)
        data['proposals'][0]['status'] = 'formal'
        data['proposals'][0]['release_decision'] = 'reviews/missing.md'
        self.assertTrue(any('发布裁定' in e for e in self.errors(data)))

    def test_broken_anchor_detected(self):
        self.assertTrue(g.check_markdown_text('[missing](README.md#definitely-missing-anchor)', g.ROOT / 'README.md', g.ROOT))

    def test_broken_link_detected(self):
        self.assertTrue(g.check_markdown_text('[missing](missing-file.md)', g.ROOT / 'README.md', g.ROOT))


class DefectReproduction(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=g.ROOT)
        self.root = Path(self.tmp.name)
        for folder in ('docs','modules','proposals','reviews','standards'):
            shutil.copytree(g.ROOT / folder, self.root / folder)
        self.data = copy.deepcopy(g.load_registry())

    def tearDown(self):
        self.tmp.cleanup()

    def approved_module_fixture(self):
        p = self.root / 'modules/G2/README.md'; p.parent.mkdir(parents=True); p.write_text('G2')
        self.data['modules'].append({'series':'G2','index':'modules/G2/README.md'})
        decision = self.root/'modules/G2/reviews/activation.md'; decision.parent.mkdir(parents=True); decision.write_text('test')
        self.data['series_controls']['G2'] = {'state':'approved','decision':{'id':'TEST-G2','status':'approved','path':'modules/G2/reviews/activation.md','actor':'测试主体','date':'2026-01-01','scope':'测试范围'}}
        series = self.root/'docs/governance/series.md'
        series.write_text(series.read_text(encoding='utf-8').replace('| G2 | 规制方案评价及审查 | 储备 |', '| G2 | 规制方案评价及审查 | 研发中 |'),encoding='utf-8')
        return self.data['series_controls']['G2']['decision']

    def test_r01_legitimate_module_can_be_added(self):
        self.approved_module_fixture()
        self.assertEqual(g.check_registry(self.data, self.root), [])

    def test_approved_module_decision_must_stay_in_reviews(self):
        decision = self.approved_module_fixture()
        self.assertEqual(g.check_registry(self.data, self.root), [])
        decision['path'] = 'modules/G2/reviews/../../../reviews/STATUS.md'
        self.assertTrue(any('模块启动裁定不完整: G2' in e for e in g.check_registry(self.data, self.root)))

    def test_r02_unregistered_jr_proposal_is_detected(self):
        p = self.root / 'modules/IRRM/extensions/JIRRM/research/proposals/R-JR02-001/v0.1'
        p.mkdir(parents=True); (p/'proposal.md').write_text('test')
        self.assertTrue(any('提案' in e for e in g.check_registry(self.data, self.root)))

    def formal_fixture(self):
        p = self.root / 'modules/IRRM/formal/specifications/a.md'; p.parent.mkdir(parents=True); p.write_text('test')
        dep = {'commit':'b0a6226df168b782d35c174708a57e9255de2c92', 'path':'standards/M-RIA_Framework_v0.1_IRRM_v0.3.md', 'version':'v0.3', 'proposal':'RP-001', 'scope':'测试范围'}
        decision_file = self.root/'modules/IRRM/reviews/test-release.md'; decision_file.write_text('isolated test')
        record = {'id':'F-IRRM-001','module':'IRRM','module_version':'v1.0.0','path':'modules/IRRM/formal/specifications/a.md', 'proposal':'RP-001','proposal_version':'Rev.3', 'source_review':{'status':'accepted','proposal':'RP-001','version':'Rev.3','path':'reviews/STATUS.md','actor':'测试主体','date':'2026-01-01','scope':'测试范围'}, 'baseline':dep, 'dependencies':[dep], 'decision':{'id':'测试裁定','status':'approved','path':'modules/IRRM/reviews/test-release.md','actor':'测试主体','date':'2026-01-01','scope':'测试范围'}, 'scope':'测试范围','files':[{'path':'modules/IRRM/formal/specifications/a.md','sha256':hashlib.sha256(p.read_bytes()).hexdigest()}]}
        self.data['formal_results'] = [record]
        return record

    def test_r03_formal_outside_research_directory_can_be_registered(self):
        self.formal_fixture()
        self.assertEqual(g.check_registry(self.data, self.root), [])

    def test_formal_decision_must_stay_in_reviews(self):
        result = self.formal_fixture()
        self.assertEqual(g.check_registry(self.data, self.root), [])
        result['decision']['path'] = 'modules/IRRM/reviews/../../../reviews/STATUS.md'
        self.assertTrue(any('正式成果发布裁定不完整: F-IRRM-001' in e for e in g.check_registry(self.data, self.root)))

    def test_review_symlink_cannot_escape_module(self):
        result = self.formal_fixture()
        alias = self.root / 'modules/IRRM/reviews/alias.md'
        try:
            alias.symlink_to(self.root / 'reviews/STATUS.md')
        except (OSError, NotImplementedError):
            self.skipTest('当前环境不支持创建符号链接')
        result['decision']['path'] = 'modules/IRRM/reviews/alias.md'
        self.assertTrue(any('正式成果发布裁定不完整: F-IRRM-001' in e for e in g.check_registry(self.data, self.root)))

    def test_r04_same_named_branch_is_not_a_permanent_exception(self):
        self.assertFalse(g.valid_branch_path('CORE/001-governance-and-layout','main'))

    def test_module_without_approval_is_rejected(self):
        p = self.root/'modules/G2/README.md'; p.parent.mkdir(parents=True); p.write_text('x')
        self.data['modules'].append({'series':'G2','index':'modules/G2/README.md'})
        self.assertTrue(g.check_registry(self.data,self.root))
        self.data['series_controls']['G2'] = {'state':'existing','evidence':'docs/strategy.md'}
        self.assertTrue(any('系列状态' in e for e in g.check_registry(self.data,self.root)))

    def test_approved_module_missing_and_duplicate_rejected(self):
        self.data['series_controls']['G2'] = {'state':'approved','decision':{'id':'TEST-G2','status':'approved','path':'modules/G2/reviews/activation.md','actor':'测试','date':'2026-01-01','scope':'测试'}}
        self.assertTrue(g.check_registry(self.data,self.root))
        self.data['modules'].append(copy.deepcopy(self.data['modules'][0]))
        self.assertTrue(any('重复' in e for e in g.check_registry(self.data,self.root)))

    def jr_fixture(self):
        # R-JR02-001 v0.1 is the live proposal; use a fresh fixture ID.
        base = 'modules/IRRM/extensions/JIRRM/research/proposals/JR02/R-JR02-002'
        for v in ('v0.1','v0.2'):
            p = self.root/base/v/'proposal.md'; p.parent.mkdir(parents=True); p.write_text('test')
        row = {'id':'R-JR02-002','series':'JR','path':base+'/v0.2','version':'v0.2','versions':['v0.1','v0.2'],'status':'in_research'}
        self.data['proposals'].append(row)
        with (self.root/'docs/governance/proposals.md').open('a',encoding='utf-8') as f: f.write('\n| R-JR02-002 | JR | v0.1, v0.2 | 研究中 |\n')
        return row

    def test_jr_valid_and_wrong_phase_and_missing_version(self):
        p = self.jr_fixture()
        self.assertEqual(g.check_registry(self.data,self.root), [])
        p['path'] = p['path'].replace('JR02/R-JR02','JR01/R-JR02')
        self.assertTrue(g.check_registry(self.data,self.root))
        p['path'] = p['path'].replace('JR01/R-JR02','JR02/R-JR02')
        p['versions'].pop()
        self.assertTrue(any('版本' in e for e in g.check_registry(self.data,self.root)))
        p['versions'].append('v0.2')
        table = self.root/'docs/governance/proposals.md'
        table.write_text(table.read_text(encoding='utf-8').replace('v0.1, v0.2 | 研究中','v0.2 | 研究中'), encoding='utf-8')
        self.assertTrue(any('文档' in e for e in g.check_registry(self.data,self.root)))
        table.write_text(table.read_text(encoding='utf-8').replace('v0.2 | 研究中','v0.1, v0.2 | 已发布'), encoding='utf-8')
        self.assertTrue(any('状态' in e for e in g.check_registry(self.data,self.root)))

    def test_historical_markdown_version_must_match_registry(self):
        table = self.root/'docs/governance/proposals.md'
        table.write_text(table.read_text(encoding='utf-8').replace('| RP-001 Rev.3 |', '| RP-001 Rev.2 |'), encoding='utf-8')
        self.assertTrue(any('文档' in e for e in g.check_registry(self.data,self.root)))

    def test_historical_mapping_after_new_proposal(self):
        new_proposal = self.jr_fixture()
        self.assertEqual(g.check_registry(self.data, self.root), [])
        historical = next(p for p in self.data['proposals'] if p['id'] == 'RP-007')
        historical['mapping'] = 'R-JR03-001'
        self.assertTrue(any('RP-007 历史映射不一致' in e for e in g.check_registry(self.data, self.root)))
        self.assertEqual(new_proposal['id'], 'R-JR02-002')
        self.assertNotIn('mapping', new_proposal)

    def test_historical_mapping_conflict(self):
        self.data['proposals'].append({'id':'R-JR01-001','series':'JR','status':'pending_archive'})
        self.assertTrue(any('重复' in e for e in g.check_registry(self.data,self.root)))

    def test_formal_negative_cases(self):
        p = self.formal_fixture()
        p['decision'] = {'path':'reviews/STATUS.md'}
        self.assertTrue(any('裁定' in e for e in g.check_registry(self.data,self.root)))
        p['module'] = 'RICM'
        self.assertTrue(any('模块' in e for e in g.check_registry(self.data,self.root)))
        p['module'] = 'IRRM'; self.data['proposals'][0]['status'] = 'formal'; self.data['proposals'][0].pop('review_record')
        self.assertTrue(any('审议依据' in e for e in g.check_registry(self.data,self.root)))
        self.data['proposals'][0]['status'] = 'accepted_research'; self.data['proposals'][0]['review_record'] = 'reviews/STATUS.md'
        p['proposal_version'] = 'Rev.1'
        self.assertTrue(any('来源审议' in e for e in g.check_registry(self.data,self.root)))
        p['proposal_version'] = 'Rev.3'; self.data['proposals'][0]['status'] = 'candidate'
        self.assertTrue(any('来源研究' in e for e in g.check_registry(self.data,self.root)))
        p['files'][0]['sha256'] = '0'*64
        self.assertTrue(any('摘要' in e for e in g.check_registry(self.data,self.root)))
        self.data['formal_results'] = []
        self.assertTrue(any('未登记' in e for e in g.check_registry(self.data,self.root)))

    def test_formal_research_source_version_survives_research_progress(self):
        result = self.formal_fixture()
        result['proposal_version'] = 'Rev.2'
        result['source_review']['version'] = 'Rev.2'
        self.assertEqual(g.check_registry(self.data,self.root), [])
        result['source_review']['version'] = 'Rev.1'
        self.assertTrue(any('来源审议' in e for e in g.check_registry(self.data,self.root)))

    def test_formal_proposal_requires_release_for_current_version(self):
        result = self.formal_fixture()
        proposal = next(p for p in self.data['proposals'] if p['id'] == 'RP-001')
        proposal['status'] = 'formal'
        self.assertEqual(g.check_registry(self.data, self.root), [])
        result['proposal_version'] = 'Rev.2'
        result['source_review']['version'] = 'Rev.2'
        self.assertIn('正式成果缺少发布裁定: RP-001', g.check_registry(self.data, self.root))

    def test_formal_directory_can_register_nested_deliverable(self):
        result = self.formal_fixture()
        result['path'] = 'modules/IRRM/formal/specifications'
        self.assertEqual(g.check_registry(self.data, self.root), [])

    def test_new_proposal_requires_parseable_table_row(self):
        self.jr_fixture()
        table = self.root / 'docs/governance/proposals.md'
        rows = table.read_text(encoding='utf-8')
        table.write_text(rows.replace('| R-JR02-002 | JR', '| R-JR02-002 v0.2 | JR'), encoding='utf-8')
        self.assertIn('新增提案文档与机器登记不一致', g.check_new_proposals(self.data, self.root))

    def test_scoped_exception(self):
        ex = self.data['branch_exceptions']
        def run(**kw): return g.valid_branch_path('CORE/001-governance-and-layout','main',exceptions=ex,root=self.root,**kw)
        self.assertTrue(run(pr=6,state='open',changed=['README.md']))
        self.assertFalse(run(pr=6,state='closed',changed=['README.md']))
        self.assertFalse(run(pr=7,state='open',changed=['README.md']))
        self.assertFalse(run(pr=6,state='open',changed=['standards/frozen.md']))
        self.assertFalse(run(pr=6,state='open',changed=['docs/../standards/frozen.md']))
        self.assertFalse(g.valid_branch_path('engineering/eng-002-final-conformance-audit','main',pr=3,state='open',changed=['README.md'],exceptions=ex))
        ex[0]['status'] = 'authorized'
        self.assertFalse(run(pr=6,state='open',changed=['README.md']))


class EngineeringStatusTest(unittest.TestCase):
    def run_status(self, command, proposals):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            engineering = root / 'engineering'
            engineering.mkdir()
            shutil.copyfile(g.ROOT / 'engineering/__main__.py', engineering / '__main__.py')
            (engineering / 'governance_registry.json').write_text(
                json.dumps({'proposals': proposals}), encoding='utf-8')
            result = subprocess.run([sys.executable, '-X', 'utf8', '-m', 'engineering', command],
                                    cwd=root, capture_output=True, check=True)
        return json.loads(result.stdout.decode('utf-8'))

    def test_status_projects_jr02_start_and_preserves_scientific_boundaries(self):
        entry = {'id': 'R-JR02-001', 'version': 'v0.1', 'status': 'in_research',
                 'conditional_approval': {'status': 'started_2026-12-06',
                                          'started_at_utc': '2026-12-06T07:17:33Z',
                                          'continuation_status': 'pending_resource_reconciliation; not accepted'}}
        for command in ('status', 'baseline'):
            with self.subTest(command=command):
                result = self.run_status(command, [entry])
                self.assertIs(result['JR02_started'], True)
                self.assertEqual(result['JR02_approval'], 'STARTED_2026-12-06')
                self.assertEqual(result['JR02_started_at_utc'], '2026-12-06T07:17:33Z')
                self.assertEqual(result['JR02_continuation_status'],
                                 'pending_resource_reconciliation; not accepted')
                self.assertEqual((result['GJ-1'], result['M5-E'], result['release']),
                                 ('NOT_STARTED', 'DEFERRED', 'NOT_AUTHORIZED'))

    def test_status_distinguishes_missing_evidence_from_explicit_pending(self):
        for proposals, expected in (([], None), ([
                {'id': 'R-JR02-001', 'version': 'v0.1', 'status': 'candidate',
                 'conditional_approval': {'status': 'amendment_approved_pending_pr_merge'}}
                ], False), ([
                {'id': 'R-JR02-001', 'version': 'v0.1', 'status': 'in_research',
                 'conditional_approval': {'status': 'amendment_approved_pending_pr_merge'}}
                ], None)):
            with self.subTest(expected=expected):
                result = self.run_status('status', proposals)
                self.assertIs(result['JR02_started'], expected)
                self.assertIn('JR02_started_at_utc', result)
                self.assertIsNone(result['JR02_started_at_utc'])

    def test_status_does_not_infer_start_from_missing_or_conflicting_time(self):
        for when in (None, '2026-12-07T07:17:33Z'):
            with self.subTest(when=when):
                result = self.run_status('status', [
                    {'id': 'R-JR02-001', 'version': 'v0.1', 'status': 'in_research',
                     'conditional_approval': {'status': 'started_2026-12-06',
                                              'started_at_utc': when}}])
                self.assertIsNone(result['JR02_started'])
                self.assertIsNone(result['JR02_started_at_utc'])

if __name__ == '__main__':
    unittest.main()
