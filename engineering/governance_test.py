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
        self.assertTrue(g.valid_branch_path(
            'ci/governance-documentation', 'main', pr=27, state='open', same_repository=True,
            changed=['.github/workflows/governance-documentation.yml', '.github/workflows/acceptance.yml']))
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
                      ['.github/workflows/governance-documentation.yaml'],
                      ['.github/workflows/acceptance.yml', '.github/workflows/other.yml'],
                      ['.github/workflows/governance-documentation.yml', 'engineering/governance_check.py'],
                      ['.github/workflows/governance-documentation.yml', 'docs/governance/branch-management.md'],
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



class GovernanceDocumentationGateTest(unittest.TestCase):
    DOC = 'docs/governance.md'
    OTHER = 'docs/governance/development.md'
    FROZEN = 'standards/example.md'

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.name', 'Fixture')
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.git('config', 'commit.gpgsign', 'false')
        self.write(self.DOC, '# 治理\n\n## 1. 通则\n')
        self.write(self.OTHER, '# 研发\n\n[正文](../governance.md#1-通则)\n')
        self.write(self.FROZEN, '# Frozen\n')
        for workflow in ('acceptance.yml', 'docs.yml', 'research.yml', 'governance-documentation.yml'):
            self.write('.github/workflows/' + workflow, '# trusted workflow fixture\n')
        self.base = self.commit()
        self.git('switch', '-qc', 'governance/integration')
        self.repo = {'id': 7, 'full_name': 'fixture/project'}

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.root, encoding='utf-8').strip()

    def write(self, path, text):
        target = self.root / path
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_text(text, encoding='utf-8')

    def commit(self):
        self.git('add', '.')
        self.git('commit', '-qm', 'fixture update')
        return self.git('rev-parse', 'HEAD')

    def bind(self):
        self.head = self.git('rev-parse', 'HEAD')
        self.git('switch', '-q', 'main')
        self.git('merge', '--no-ff', '-m', 'fixture test merge', self.head)
        self.merge = self.git('rev-parse', 'HEAD')
        self.git('switch', '-q', 'governance/integration')
        self.event = {
            'number': 83,
            'repository': self.repo.copy(),
            'pull_request': {
                'number': 83, 'state': 'open', 'draft': False,
                'head': {'ref': 'governance/integration', 'sha': self.head, 'repo': self.repo.copy()},
                'base': {'ref': 'main', 'sha': self.base, 'repo': self.repo.copy()},
            },
        }
        self.live = self.event['pull_request'].copy() | {'merge_commit_sha': self.merge, 'mergeable': True}
        self.confirmed = self.git('rev-list', f'{self.base}..{self.head}').splitlines()

    def read_pr(self, number):
        self.assertEqual(number, 83)
        return self.live

    def read_commit(self, sha):
        self.assertIn(sha, self.confirmed)
        return {'sha': sha, 'commit': {'verification': {'verified': True, 'reason': 'valid'}}}

    def evaluate(self, **overrides):
        inputs = dict(root=self.root, event=self.event, repository=self.repo['full_name'],
                      event_name='pull_request_target', trusted_base=self.base, merge=self.merge,
                      original=self.base, frozen_count=1, read_pr=self.read_pr, read_commit=self.read_commit)
        return g.evaluate_governance_documentation(**(inputs | overrides))

    def make_document_update(self, text=None):
        self.write(self.DOC, text or '# 治理\n\n## 1. 通则\n\n[研发](governance/development.md)\n')
        self.commit()
        self.bind()

    def test_trusted_exact_pure_documentation(self):
        self.make_document_update()
        result = self.evaluate()
        self.assertEqual(result['lane'], 'documentation', result)
        self.assertEqual(result['verified_commits'], 1)
        self.assertEqual(result['frozen_paths'], 1)
        self.assertEqual(result['files'], [self.DOC])

    def test_governance_source_does_not_authorize_new_merge_path(self):
        self.make_document_update()
        self.event['pull_request']['head']['ref'] = 'governance/alternate'
        self.assertEqual(self.evaluate()['lane'], 'full')

    def test_code_mixed_with_documentation_keeps_full_checks(self):
        self.write(self.DOC, '# 新治理\n')
        self.write('.github/workflows/docs.yml', 'name: unrelated workflow change\n')
        self.commit()
        self.bind()
        self.assertEqual(self.evaluate()['lane'], 'full')

    def test_frozen_file_change_never_qualifies(self):
        self.write(self.DOC, '# 新治理\n')
        self.write(self.FROZEN, '# Changed frozen material\n')
        self.commit()
        self.bind()
        self.assertNotEqual(self.evaluate()['lane'], 'documentation')

    def test_rename_observes_unapproved_old_path(self):
        self.git('mv', self.FROZEN, 'docs/governance/branch-inventory.md')
        self.commit()
        self.bind()
        self.assertEqual(self.evaluate()['lane'], 'full')

    def test_deletion_with_incoming_link_keeps_full_controls(self):
        self.git('rm', self.DOC)
        self.commit()
        self.bind()
        self.assertEqual(self.evaluate()['lane'], 'full')

    def test_unreferenced_document_removal_keeps_full_controls(self):
        self.git('rm', self.OTHER)
        self.commit()
        self.bind()
        self.assertEqual(self.evaluate()['lane'], 'full')

    def test_allowed_to_allowed_rename_keeps_full_controls(self):
        self.git('mv', self.OTHER, 'docs/governance/branch-inventory.md')
        self.commit()
        self.bind()
        self.assertEqual(self.evaluate()['lane'], 'full')

    def test_fork_does_not_qualify(self):
        self.make_document_update()
        self.event['pull_request']['head']['repo'] = {'id': 8, 'full_name': 'other/project'}
        self.assertEqual(self.evaluate()['lane'], 'full')

    def test_missing_live_pr_snapshot_blocks(self):
        self.make_document_update()
        self.assertEqual(self.evaluate(read_pr=lambda _: {})['lane'], 'blocked')

    def test_stale_base_blocks(self):
        self.make_document_update()
        self.assertEqual(self.evaluate(trusted_base=self.head)['lane'], 'blocked')

    def test_stale_head_blocks(self):
        self.make_document_update()
        self.live = self.live | {'head': self.live['head'] | {'sha': self.base}}
        self.assertEqual(self.evaluate()['lane'], 'blocked')

    def test_non_merge_or_wrong_parent_blocks(self):
        self.make_document_update()
        self.assertEqual(self.evaluate(merge=self.head)['lane'], 'blocked')

    def test_unsigned_commit_blocks(self):
        self.make_document_update()
        def unsigned(sha):
            return {'sha': sha, 'commit': {'verification': {'verified': False, 'reason': 'unsigned'}}}
        self.assertEqual(self.evaluate(read_commit=unsigned)['lane'], 'blocked')

    def test_missing_signature_on_earlier_commit_blocks(self):
        self.write(self.DOC, '# 治理\n\n## 1. 通则\n\n第一项\n')
        bad = self.commit()
        self.make_document_update()
        def one_unsigned(sha):
            if sha == bad:
                return {'sha': sha}
            return self.read_commit(sha)
        self.assertEqual(self.evaluate(read_commit=one_unsigned)['lane'], 'blocked')

    def test_frozen_original_count_mismatch_blocks_pure_path(self):
        self.make_document_update()
        self.assertEqual(self.evaluate(frozen_count=2)['lane'], 'blocked')

    def test_bad_numbering_blocks_pure_path(self):
        self.make_document_update('# 治理\n\n## 1. 通则\n\n## 3. 协作\n')
        self.assertEqual(self.evaluate()['lane'], 'blocked')

    def test_bad_markdown_blocks_pure_path(self):
        self.make_document_update('# 治理\n\n### 1. 通则\n')
        self.assertEqual(self.evaluate()['lane'], 'blocked')

    def test_missing_internal_anchor_blocks_pure_path(self):
        self.make_document_update('# 治理\n\n## 1. 通则\n\n[研发](governance/development.md#缺失)\n')
        self.assertEqual(self.evaluate()['lane'], 'blocked')


    def test_preserves_existing_legacy_numbering_in_trusted_base(self):
        self.write(self.DOC, '# 治理\n\n## 1. 通则\n\n### 3.1 旧规划\n')
        self.base = self.commit()
        self.git('branch', '-f', 'main', self.base)
        self.make_document_update('# 治理\n\n## 1. 通则\n\n### 3.1 旧规划\n\n补充说明。\n')
        self.assertEqual(self.evaluate()['lane'], 'documentation', self.evaluate())

    def test_folded_missing_internal_link_blocks(self):
        self.make_document_update('# 治理\n\n## 1. 通则\n\n[资源](\n    governance/missing.md\n)\n')
        self.assertEqual(self.evaluate()['lane'], 'blocked')

    def test_raw_html_internal_link_is_checked(self):
        self.make_document_update('# 治理\n\n## 1. 通则\n\n<a href="governance/missing.md">缺失</a>\n')
        self.assertEqual(self.evaluate()['lane'], 'blocked')

    def test_parenthesized_and_angle_space_links_are_checked(self):
        self.write('docs/governance/example (copy).txt', 'fixture\n')
        self.base = self.commit()
        self.git('branch', '-f', 'main', self.base)
        self.make_document_update('# 治理\n\n## 1. 通则\n\n[甲](governance/example%20(copy).txt)\n[乙](<governance/example (copy).txt>)\n')
        self.assertEqual(self.evaluate()['lane'], 'documentation', self.evaluate())


    def test_missing_link_with_balanced_parentheses_blocks(self):
        self.make_document_update('# 治理\n\n## 1. 通则\n\n[资源](governance/(missing).md)\n')
        self.assertEqual(self.evaluate()['lane'], 'blocked')

    def test_intermediate_frozen_move_and_restore_are_not_pure(self):
        self.git('mv', self.FROZEN, 'docs/governance/branch-inventory.md')
        self.commit()
        self.git('mv', 'docs/governance/branch-inventory.md', self.FROZEN)
        self.commit()
        self.make_document_update()
        self.assertEqual(self.evaluate()['lane'], 'full')

    def test_intermediate_non_regular_document_mode_is_not_pure(self):
        self.write('docs/governance/branch-inventory.md', '# 基线\n')
        self.git('add', 'docs/governance/branch-inventory.md')
        self.git('update-index', '--chmod=+x', 'docs/governance/branch-inventory.md')
        self.git('commit', '-qm', 'fixture mode change')
        self.git('rm', '--cached', 'docs/governance/branch-inventory.md')
        (self.root / 'docs/governance/branch-inventory.md').unlink()
        self.commit()
        self.make_document_update()
        self.assertEqual(self.evaluate()['lane'], 'full')


    def test_missing_container_reference_cannot_qualify(self):
        for prefix in ('> ', '> - ', '1. ', '    > '):
            with self.subTest(prefix=prefix):
                self.assertNotIn('documentation', self.reference_result(prefix))

    def reference_result(self, prefix):
        # Each case must use its own Git graph.
        fixture = GovernanceDocumentationGateTest()
        fixture.setUp()
        try:
            fixture.make_document_update('# 治理\n\n## 1. 通则\n\n[名字][x]\n\n'+prefix+'[x]: missing.md\n')
            return fixture.evaluate()['lane']
        finally:
            fixture.doCleanups()


    def test_actual_governance_cli_without_pythonpath(self):
        import os
        env = dict(os.environ)
        env.pop('PYTHONPATH', None)
        sha = subprocess.check_output(['git','rev-parse','HEAD'], cwd=g.ROOT, text=True).strip()
        with tempfile.TemporaryDirectory() as temp:
            event_path = Path(temp) / 'event.json'
            event_path.write_text(json.dumps({'repository':{'id':7,'full_name':'fixture/repo'},
                'pull_request':{'head':{'ref':'ci/fixture'},'base':{'ref':'main','sha':sha}}}), encoding='utf-8')
            env.update(GITHUB_REPOSITORY='fixture/repo',GITHUB_EVENT_PATH=str(event_path),
                       GITHUB_EVENT_NAME='pull_request_target',GITHUB_SHA=sha,
                       GITHUB_WORKFLOW_SHA=sha,MRIA_MERGE_SHA=sha,PYTHONDONTWRITEBYTECODE='1')
            for args in (['-m','engineering','governance'],['engineering/governance_check.py'],
                         ['-m','engineering.governance_check']):
                with self.subTest(entry=args):
                    proc=subprocess.run([sys.executable,*args,'--documentation-shadow'],cwd=g.ROOT,
                                        env=env,text=True,capture_output=True)
                    self.assertEqual(proc.returncode,0,proc.stderr)
                    self.assertEqual(json.loads(proc.stdout)['lane'],'full')

    def test_nested_list_links_images_and_html_do_not_bypass_missing_targets(self):
        for nested in ('    - [资源](missing.md)', '    1. [资源](missing.md)',
                       '    - ![图](missing.png)', '    - <a href="missing.md">资源</a>',
                       '    [资源](missing.md)',
                       '    - [资源](\n        missing.md\n      )',
                       '    - <a\n      href="missing.md">资源</a>'):
            with self.subTest(nested=nested):
                fixture=GovernanceDocumentationGateTest()
                fixture.setUp()
                try:
                    fixture.make_document_update('# 治理\n\n## 1. 通则\n\n- 项目\n'+nested+'\n')
                    self.assertNotEqual(fixture.evaluate()['lane'],'documentation')
                finally:
                    fixture.doCleanups()

    def test_rendered_nested_links_to_real_targets_are_accepted(self):
        self.make_document_update('# 治理\n\n## 1. 通则\n\n- 项目\n    - [资源](governance/development.md)\n')
        self.assertEqual(self.evaluate()['lane'],'documentation',self.evaluate())

    def test_nested_incoming_links_are_revalidated_from_unchanged_files(self):
        for nested in ('- 项目\n    - [治理](../governance.md#1-通则)',
                       '- 项目\n    - <a href="../governance.md#1-通则">治理</a>',
                       '- [治理][go]\n\n    [go]: ../governance.md#1-通则',
                       '- 项目\n    - [治理](\n        ../governance.md#1-通则\n      )',
                       '- 项目\n    - <a\n      href="../governance.md#1-通则">治理</a>'):
            with self.subTest(nested=nested):
                fixture=GovernanceDocumentationGateTest()
                fixture.setUp()
                try:
                    fixture.write(fixture.OTHER,'# 研发\n\n'+nested+'\n')
                    fixture.base=fixture.commit()
                    fixture.git('branch','-f','main',fixture.base)
                    fixture.make_document_update('# 治理\n\n## 1. 新章\n')
                    self.assertNotEqual(fixture.evaluate()['lane'],'documentation')
                finally:
                    fixture.doCleanups()

    def test_links_in_explicit_fenced_literal_code_remain_ignored(self):
        self.make_document_update('# 治理\n\n## 1. 通则\n\n```md\n    - [资源](missing.md)\n```\n')
        self.assertEqual(self.evaluate()['lane'],'documentation',self.evaluate())


    def test_invalid_backtick_fence_info_does_not_hide_live_links(self):
        fence=chr(96)*3
        self.make_document_update('# 治理\n\n## 1. 通则\n\n'+fence+'bad'+chr(96)+'info\n[资源](missing.md)\n'+fence+'\n')
        result=self.evaluate()
        self.assertEqual(result['lane'],'blocked',result)
        self.assertTrue(any('missing.md' in issue for issue in result['issues']),result)

    def test_valid_tilde_fence_can_contain_backticks_in_info(self):
        self.make_document_update('# 治理\n\n## 1. 通则\n\n~~~bad'+chr(96)+'info\n[资源](missing.md)\n~~~\n')
        self.assertEqual(self.evaluate()['lane'],'documentation',self.evaluate())


    def test_unmatched_backtick_runs_do_not_hide_live_links(self):
        for left,right in ((1,2),(2,3)):
            with self.subTest(left=left,right=right):
                fixture=GovernanceDocumentationGateTest()
                fixture.setUp()
                try:
                    fixture.make_document_update('# 治理\n\n## 1. 通则\n\n'+chr(96)*left+' [资源](missing.md) '+chr(96)*right+'\n')
                    result=fixture.evaluate()
                    self.assertEqual(result['lane'],'blocked',result)
                    self.assertTrue(any('missing.md' in x for x in result['issues']))
                finally:
                    fixture.doCleanups()

    def test_valid_inline_literal_links_and_html_remain_ignored(self):
        tick=chr(96)
        self.make_document_update('# 治理\n\n## 1. 通则\n\n'+tick+'[资源](missing.md)'+tick+' '+tick+'<a href="missing.html">样本</a>'+tick+'\n')
        self.assertEqual(self.evaluate()['lane'],'documentation',self.evaluate())

    def test_uncertain_indented_code_link_defers_to_full_checks(self):
        self.make_document_update('# 治理\n\n## 1. 通则\n\n    [代码样本](missing.md)\n')
        self.assertEqual(self.evaluate()['lane'],'full',self.evaluate())


    def test_raw_html_and_other_complex_code_masking_cannot_hide_targets(self):
        tick=chr(96)
        samples=(
            '<a title="'+tick+'" href="missing.md">资源</a> '+tick,
            '<img alt="'+tick+'" src="missing.png"> '+tick,
            '<span title="'+tick+'">正文</span> [资源](missing.md) '+tick,
            chr(92)+tick+' [资源](missing.md) '+tick,
            '[资源][x'+chr(92)+']]\n\n[x'+chr(92)+']]: missing.md',
            '[资源](missing&#46;md)',
            '[资源][多\n行]\n\n[多\n行]: missing.md',
        )
        for sample in samples:
            with self.subTest(sample=sample):
                fixture=GovernanceDocumentationGateTest()
                fixture.setUp()
                try:
                    fixture.make_document_update('# 治理\n\n## 1. 通则\n\n'+sample+'\n')
                    self.assertNotEqual(fixture.evaluate()['lane'],'documentation')
                finally:
                    fixture.doCleanups()

    def test_complex_unmodified_sources_cannot_hide_incoming_anchor_changes(self):
        tick=chr(96)
        samples=(
            '<a title="'+tick+'" href="../governance.md#1-通则">治理</a> '+tick,
            '<span title="'+tick+'">正文</span> [治理](../governance.md#1-通则) '+tick,
            chr(92)+tick+' [治理](../governance.md#1-通则) '+tick,
            '[治理][x'+chr(92)+']]\n\n[x'+chr(92)+']]: ../governance.md#1-通则',
        )
        for sample in samples:
            with self.subTest(sample=sample):
                fixture=GovernanceDocumentationGateTest()
                fixture.setUp()
                try:
                    fixture.write(fixture.OTHER,'# 研发\n\n'+sample+'\n')
                    fixture.base=fixture.commit()
                    fixture.git('branch','-f','main',fixture.base)
                    fixture.make_document_update('# 治理\n\n## 1. 新章\n')
                    self.assertNotEqual(fixture.evaluate()['lane'],'documentation')
                finally:
                    fixture.doCleanups()


    def test_valid_complex_entity_link_uses_full_not_false_block(self):
        # GFM resolves this entity to a slash; the target really exists.
        self.make_document_update('# 治理\n\n## 1. 通则\n\n[资源](governance&#47;development.md)\n')
        result=self.evaluate()
        self.assertEqual(result['lane'],'full',result)
        self.assertTrue(result['issues'],result)


class OwnedDocumentationAcceptanceTest(unittest.TestCase):
    def setUp(self):
        self.checks = [
            {'context': name, 'integration_id': 15368}
            for name in ('M-RIA Documentation Gate', 'regression (ubuntu-latest)',
                         'regression (windows-latest)')]
        self.rule = {'type':'required_status_checks',
                     'parameters':{'required_status_checks':self.checks,
                                   'strict_required_status_checks_policy':True}}

    def test_new_gate_and_both_original_checks_from_gitHub_actions_are_required(self):
        self.assertTrue(g.owned_documentation_checks_required([self.rule]))

    def test_missing_gate_or_either_regression_does_not_authorize(self):
        for omitted in range(3):
            with self.subTest(omitted=omitted):
                checks = [c for i,c in enumerate(self.checks) if i != omitted]
                self.assertFalse(g.owned_documentation_checks_required([
                    self.rule | {'parameters': self.rule['parameters'] | {'required_status_checks':checks}}]))

    def test_loose_missing_or_non_boolean_strict_policy_cannot_authorize(self):
        for strict in (False, None, 0, 1, 'true'):
            with self.subTest(strict=strict):
                params = self.rule['parameters'] | {'strict_required_status_checks_policy':strict}
                if strict is None:
                    del params['strict_required_status_checks_policy']
                self.assertFalse(g.owned_documentation_checks_required([self.rule | {'parameters':params}]))

    def test_unrelated_strict_rule_does_not_authorize_loose_required_gate(self):
        loose = self.rule | {'parameters':self.rule['parameters'] | {'strict_required_status_checks_policy':False}}
        strict = self.rule | {'parameters':self.rule['parameters'] | {'required_status_checks':self.checks[1:]}}
        self.assertFalse(g.owned_documentation_checks_required([loose, strict]))

    def _ordinary_pr_run(self, *, rule=None, changed_after_rules=None, acceptance=True,
                         change_workflow=False, stale_workflow=False, mismatched_merge=False):
        # Real local commit/merge graph; only server metadata is simulated.
        import contextlib
        import io
        import os
        from types import SimpleNamespace
        from unittest.mock import patch
        fixture = GovernanceDocumentationGateTest()
        fixture.setUp()
        try:
            if change_workflow:
                fixture.write('.github/workflows/governance-documentation.yml', '# changed workflow\n')
                fixture.commit()
            fixture.make_document_update()
            workflow_sha = fixture.merge
            fixture.git('checkout', '-q', '--detach', fixture.base)
            if stale_workflow:
                fixture.write('.github/workflows/governance-documentation.yml', '# different workflow\n')
                workflow_sha = fixture.commit()
                fixture.git('checkout', '-q', '--detach', fixture.base)
            event_path = fixture.root / 'fixture-event.json'
            event_path.write_text(json.dumps(fixture.event), encoding='utf-8')
            output = fixture.root / 'fixture-output'
            rule_seen = False
            def open_api(request, timeout):
                nonlocal rule_seen
                url = request.full_url
                if url.endswith('/rules/branches/main'):
                    self.assertTrue(acceptance, 'shadow must not read activation rules')
                    rule_seen = True
                    value = [rule if rule is not None else self.rule]
                elif '/pulls/' in url:
                    value = copy.deepcopy(fixture.live)
                    if rule_seen and changed_after_rules:
                        if changed_after_rules in ('head','base'):
                            value[changed_after_rules]['sha'] = 'f'*40
                        else:
                            value['merge_commit_sha'] = 'f'*40
                elif '/commits/' in url:
                    value = fixture.read_commit(url.rsplit('/',1)[-1])
                else:
                    self.fail('unexpected API request in fixture')
                return io.BytesIO(json.dumps(value).encode('utf-8'))

            evaluate = g.evaluate_governance_documentation
            env = {'GITHUB_REPOSITORY':fixture.repo['full_name'],
                   'GITHUB_EVENT_PATH':str(event_path), 'GITHUB_EVENT_NAME':'pull_request',
                   'GITHUB_SHA':fixture.merge, 'MRIA_MERGE_SHA':'f'*40 if mismatched_merge else fixture.merge,
                   'GITHUB_WORKFLOW_SHA':workflow_sha,
                   'GITHUB_TOKEN':'fixture-only', 'GITHUB_OUTPUT':str(output)}
            out = io.StringIO()
            with patch.object(g, 'ROOT', fixture.root), patch.dict(os.environ, env), \
                 patch('urllib.request.build_opener', return_value=SimpleNamespace(open=open_api)), \
                 patch.object(g, 'evaluate_governance_documentation',
                              side_effect=lambda **kw: evaluate(**kw, original=fixture.base,frozen_count=1)), \
                 contextlib.redirect_stdout(out):
                rc = g._run_documentation_shadow(acceptance=acceptance)
            return rc, json.loads(out.getvalue()), output.read_text() if output.exists() else ''
        finally:
            fixture.doCleanups()

    def test_regular_pr_entrypoint_emits_lane_only_after_strict_rules(self):
        rc, outcome, output = self._ordinary_pr_run()
        self.assertEqual((rc, outcome['lane'], output), (0, 'documentation', 'lane=documentation\n'))
        params = self.rule['parameters'] | {'strict_required_status_checks_policy':False}
        rc, outcome, output = self._ordinary_pr_run(rule=self.rule | {'parameters':params})
        self.assertEqual((rc, outcome['lane'], output), (0, 'full', ''))

    def test_regular_pr_base_head_or_merge_advance_after_rules_read_blocks(self):
        for changed in ('head','base','merge'):
            with self.subTest(changed=changed):
                rc, outcome, output = self._ordinary_pr_run(changed_after_rules=changed)
                self.assertEqual((rc, outcome['lane'], output), (1, 'blocked', ''))

    def test_regular_pr_shadow_is_read_only_and_never_authorizes_skips(self):
        rc, outcome, output = self._ordinary_pr_run(acceptance=False)
        self.assertEqual((rc, outcome['lane'], output), (0, 'documentation', ''))

    def test_regular_pr_shadow_with_workflow_change_defaults_to_full(self):
        rc, outcome, output = self._ordinary_pr_run(acceptance=False, change_workflow=True)
        self.assertEqual((rc, outcome['lane'], output), (0, 'full', ''))

    def test_actual_workflow_file_must_match_trusted_base_in_both_modes(self):
        for acceptance in (False, True):
            with self.subTest(acceptance=acceptance):
                rc, outcome, output = self._ordinary_pr_run(acceptance=acceptance, stale_workflow=True)
                self.assertEqual((rc, outcome['lane'], output), (1, 'blocked', ''))

    def test_regular_pr_shadow_rejects_mismatched_github_sha(self):
        rc, outcome, output = self._ordinary_pr_run(acceptance=False, mismatched_merge=True)
        self.assertEqual((rc, outcome['lane'], output), (1, 'blocked', ''))

    def test_unpinned_or_other_app_source_does_not_authorize(self):
        self.checks[0]['integration_id'] = 9876
        self.assertFalse(g.owned_documentation_checks_required([self.rule]))


class MQGNamingProfileTest(unittest.TestCase):
    def setUp(self):
        import engineering.governance_check as gate
        self.gate = gate
        self.entry = ('100644', 'blob', 'a' * 40)
        self.legacy = dict.fromkeys(gate.MQG_LEGACY_WORKFLOWS, self.entry)
        self.canonical = dict.fromkeys(gate.MQG_CANONICAL_WORKFLOWS, self.entry)

    def test_accepts_only_one_complete_identical_workflow_family(self):
        matches = self.gate._trusted_mqg_workflows_match
        for tree in (self.legacy, self.canonical):
            self.assertTrue(matches(tree, tree.copy(), tree.copy()))
        self.assertFalse(matches(self.legacy, self.canonical, self.canonical))
        both = self.legacy | self.canonical
        self.assertFalse(matches(both, both, both))
        for path in self.canonical:
            with self.subTest(path=path):
                altered = self.canonical.copy()
                altered[path] = ('100755', 'blob', 'a' * 40)
                self.assertFalse(matches(self.canonical, altered, self.canonical))
                altered[path] = ('100644', 'blob', 'b' * 40)
                self.assertFalse(matches(self.canonical, self.canonical, altered))

    def test_accepts_same_owned_strict_generation_without_mixing(self):
        owned = self.gate.owned_documentation_checks_required
        legacy = ('M-RIA Documentation Gate', 'regression (ubuntu-latest)', 'regression (windows-latest)')
        canonical = ('MQG / EQC / Trusted Documentation Gate', 'MQG / EQC / Regression (ubuntu-latest)',
                     'MQG / EQC / Regression (windows-latest)')

        def rule(names, app=15368, strict=True):
            return {'type': 'required_status_checks', 'parameters': {
                'strict_required_status_checks_policy': strict,
                'required_status_checks': [{'context': name, 'integration_id': app} for name in names],
            }}
        self.assertTrue(owned([rule(legacy)]))
        self.assertTrue(owned([rule(canonical)]))
        self.assertFalse(owned([rule(legacy[:1] + canonical[1:])]))
        self.assertFalse(owned([rule(canonical[:1]), rule(canonical[1:])]))
        self.assertFalse(owned([rule(canonical, app=0)]))
        self.assertFalse(owned([rule(canonical, strict=False)]))


if __name__ == '__main__':
    unittest.main()
