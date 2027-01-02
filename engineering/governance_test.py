"""治理检查的可执行正常及负向用例。"""
import copy
import tempfile
import hashlib
import json
import os
import subprocess
import sys
import shutil
from pathlib import Path
import unittest
from unittest.mock import patch
from engineering import governance_check as g


# The legacy fixtures test historical semantics even after governance/integration
# moves their live authority. Pin the independently verified pre-migration tree,
# rather than quietly replacing old-path cases with new-path cases.
_LEGACY_FIXTURE_SOURCE = '7ea838df9e59918dd9223bcfff769af8d5b1cf28'
_LEGACY_FIXTURE_CACHE = None
_LEGACY_REGISTRY_CACHE = None
_GIT_FIXTURE_TEMPLATES = {}


def _clone_fixture_tree(source, dest):
    shutil.copytree(source, dest, dirs_exist_ok=True, symlinks=True)


def _cached_git_fixture(key, builder):
    cached = _GIT_FIXTURE_TEMPLATES.get(key)
    if cached is None:
        holder = tempfile.TemporaryDirectory()
        builder(Path(holder.name))
        cached = holder
        _GIT_FIXTURE_TEMPLATES[key] = holder
    return Path(cached.name)


def _copy_legacy_fixture(root):
    global _LEGACY_FIXTURE_CACHE
    import io
    import tarfile
    if _LEGACY_FIXTURE_CACHE is None:
        holder = tempfile.TemporaryDirectory()
        payload = g._gate_git(g.ROOT, 'archive', '--format=tar', _LEGACY_FIXTURE_SOURCE,
                              'docs', 'modules', 'proposals', 'reviews', 'standards')
        with tarfile.open(fileobj=io.BytesIO(payload)) as archive:
            archive.extractall(holder.name, filter='data')
        for name in ('series.md', 'proposals.md'):
            (Path(holder.name) / 'docs/governance' / name).write_bytes(
                g._gate_git(g.ROOT, 'show', f'{_LEGACY_FIXTURE_SOURCE}:governance/{name}'))
        _LEGACY_FIXTURE_CACHE = holder
    _clone_fixture_tree(_LEGACY_FIXTURE_CACHE.name, root)


def _legacy_module_indexes(data):
    selected = copy.deepcopy(data)
    for module in selected['modules']:
        owner = module['series']
        module['index'] = ('modules/IRRM/extensions/JIRRM/README.md' if owner == 'JR'
                           else f'modules/{owner}/README.md')
    return selected


def _legacy_fixture_registry():
    global _LEGACY_REGISTRY_CACHE
    if _LEGACY_REGISTRY_CACHE is None:
        _LEGACY_REGISTRY_CACHE = _legacy_module_indexes(json.loads(g._gate_git(
            g.ROOT, 'show', f'{_LEGACY_FIXTURE_SOURCE}:governance/governance_registry.json')))
    return copy.deepcopy(_LEGACY_REGISTRY_CACHE)


class GovernanceTest(unittest.TestCase):
    def setUp(self):
        self.data = g.load_registry()

    def errors(self, data=None):
        return g.check_registry(data or self.data, g.ROOT)

    def test_current_registry(self):
        self.assertEqual(self.errors(), [])

    def test_new_g2_proposal_number_is_valid(self):
        data = _legacy_fixture_registry()
        data['proposals'].append({'id': 'R-G2-001', 'series': 'G2', 'status': 'pending_archive'})
        with tempfile.TemporaryDirectory(dir=g.ROOT) as tmp:
            root = Path(tmp)
            _copy_legacy_fixture(root)
            data = _legacy_module_indexes(data)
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
        good = [('IRRM/M6','IRRM/dev'), ('IRRM/dev','release/v1.2.3'),
                ('release/v1.2.3','main'), ('main','IRRM/dev')]
        good += [('CORE/dev','governance/integration'), ('governance/integration','main')]
        for head, base in good:
            self.assertTrue(g.valid_branch_path(head, base), (head, base))
        self.assertTrue(g.valid_branch_path('CORE/001-governance-and-layout','main', pr=6, state='open', changed=['README.md'], exceptions=self.data['branch_exceptions']))
        self.assertFalse(g.valid_branch_path('JR01/001-test','IRRM/dev'))
        legacy = dict(pr=901, state='open',
                      changed=['modules/IRRM/extensions/JIRRM/docs/legacy.md'],
                      same_repository=True, jirrm_route_verified=True)
        # Both sides of the governance transition remain regression-tested:
        # the exact historic route is valid before, and denied after cutover.
        with patch.object(g, 'JIRRM_CUTOVER_ANCHOR', None):
            self.assertTrue(g.valid_branch_path('JR01/001-test','IRRM/dev', **legacy))
        with patch.object(g, 'JIRRM_CUTOVER_ANCHOR', 'a' * 40):
            self.assertFalse(g.valid_branch_path('JR01/001-test','IRRM/dev', **legacy))
        self.assertEqual(g.valid_branch_path('JR01/001-test','IRRM/dev', **legacy),
                         g.JIRRM_CUTOVER_ANCHOR is None)
        for head, base in [('JR01/001-test','main'), ('IRRM/M6','G2/dev'),
                           ('IRRM/dev','main'), ('foo/','IRRM/dev')]:
            self.assertFalse(g.valid_branch_path(head, base), (head, base))

    def test_governance_integration_scope(self):
        self.assertTrue(g.valid_branch_path('governance/integration','main',changed=['docs/governance.md']))
        self.assertFalse(g.valid_branch_path('governance/integration','main',changed=['standards/model.md']))
        self.assertFalse(g.valid_branch_path('CORE/dev','main',changed=['docs/governance.md']))
        self.assertFalse(g.valid_branch_path('IRRM/dev','governance/integration'))

    def test_reviewed_governance_admission_separates_exact_group_and_documents(self):
        doc = 'docs/governance/mae.md'
        entries = sorted(g.REVIEWED_GOVERNANCE_CONTENT_BLOBS)
        for head, base in (('CORE/dev', 'governance/integration'), ('governance/integration', 'main')):
            with self.subTest(head=head, base=base):
                document_proof = dict(pr=201, state='open', same_repository=True,
                                      new_governance_documents_verified=True)
                for name in (doc, 'docs/governance/research-validation.md'):
                    self.assertTrue(g.valid_branch_path(head, base, changed=[name], **document_proof))
                    self.assertFalse(g.valid_branch_path(head, base, changed=[name]))
                    self.assertFalse(g.valid_branch_path(head, base, changed=[name],
                                                       **(document_proof | {'same_repository': False})))
                    self.assertFalse(g.valid_branch_path(head, base, changed=[name],
                                                       **(document_proof | {'new_governance_documents_verified': False})))
                self.assertTrue(g.valid_branch_path(head, base, changed=['CONTRIBUTING.md']))
                self.assertFalse(g.valid_branch_path(head, base, changed=[doc + '.bak']))
                self.assertFalse(g.valid_branch_path(head, base, changed=['docs/.mailmap']))
                self.assertFalse(g.valid_branch_path(head, base, changed=['.mailmap']))
                self.assertFalse(g.valid_branch_path(head, base, changed=entries))
                proof = dict(pr=201, state='open', same_repository=True, reviewed_entries_verified=True)
                self.assertTrue(g.valid_branch_path(head, base, changed=entries, **proof))
                for bad in ([x for x in entries if x != '.mailmap'],
                            [x for x in entries if x != 'docs/governance/series.md'],
                            ['docs/strategy.md'], ['docs/architecture.md'],
                            ['.mailmap', 'CONTRIBUTING.md'], ['docs/governance/series.md'],
                            entries + [doc], [doc, entries[0]],
                            [entries[0], 'docs/strategy-copy.md'], entries + ['standards/model.md']):
                    self.assertFalse(g.valid_branch_path(head, base, changed=bad, **proof))
                for wrong in (dict(pr=0), dict(state='closed'), dict(same_repository=False),
                              dict(reviewed_entries_verified=False)):
                    self.assertFalse(g.valid_branch_path(head, base, changed=entries, **(proof | wrong)))
        self.assertFalse(g.valid_branch_path('governance/mae', 'main', changed=[doc]))
        self.assertFalse(g.valid_branch_path('CORE/dev', 'main', changed=entries))
        self.assertFalse(g.valid_branch_path('ci/identity', 'main', pr=901, state='open',
                                             same_repository=True, changed=['.mailmap']))

    def test_agents_identity_is_one_exact_signed_full_route(self):
        path = 'AGENTS.md'
        self.assertEqual(g.REVIEWED_AGENTS_IDENTITY_BLOBS,
                         {path: (None, 'd712420e42f5b04ae0e6d89c99f16ab162cebfdb')})
        self.assertNotIn(path, g.GOVERNANCE_INTEGRATION_FILES)
        self.assertNotIn(path, g.GOVERNANCE_DOCUMENTATION_FILES)
        proof = dict(pr=300, state='open', same_repository=True, reviewed_entries_verified=True)
        self.assertTrue(g.valid_branch_path('governance/integration', 'main', changed=[path], **proof))
        for head, base in (('CORE/dev', 'governance/integration'),
                           ('CORE/identity', 'main'), ('ci/identity', 'main'),
                           ('release/v9.9.9', 'main')):
            self.assertFalse(g.valid_branch_path(head, base, changed=[path], **proof))
        self.assertTrue(g.valid_branch_path('main', 'CORE/dev', changed=[path], **proof))
        for variant in ([path, 'engineering/governance_check.py'], [path, 'CONTRIBUTING.md'],
                        [path + '.bak'], ['docs/' + path]):
            self.assertFalse(g.valid_branch_path('governance/integration', 'main', changed=variant, **proof))
        for wrong in ({'same_repository': False}, {'state': 'closed'}, {'pr': 0},
                      {'reviewed_entries_verified': False}):
            self.assertFalse(g.valid_branch_path('governance/integration', 'main', changed=[path],
                                                 **(proof | wrong)))

    def test_documentation_index_is_exact_governance_path(self):
        doc = 'docs/README.md'
        proof = dict(pr=201, state='open', same_repository=True,
                     new_governance_documents_verified=True)
        self.assertIn(doc, g.GOVERNANCE_DOCUMENTATION_FILES)
        for head, base in (('CORE/dev', 'governance/integration'),
                           ('governance/integration', 'main')):
            self.assertTrue(g.valid_branch_path(head, base, changed=[doc], **proof))
            self.assertFalse(g.valid_branch_path(head, base, changed=[doc]))
            self.assertFalse(g.valid_branch_path(head, base, changed=[doc + '.bak'], **proof))
            self.assertFalse(g.valid_branch_path(head, base, changed=[doc, 'standards/model.md'], **proof))
        self.assertFalse(g.valid_branch_path('ci/docs-index', 'main', changed=[doc], **proof))
        self.assertFalse(g.valid_branch_path('CORE/docs-index', 'main', changed=[doc], **proof))

    def test_ricm_conditional_record_is_one_exact_group_not_general_admission(self):
        paths = {
            'docs/governance/proposals.md', 'engineering/governance_registry.json',
            'modules/RICM/README.md', 'modules/RICM/reviews/README.md',
            'modules/RICM/reviews/ricm-1-conditional-approval-2026-12-24.md',
            *('modules/RICM/research/proposals/R-RICM-001/v0.1/' + name
              for name in ('baseline-audit.md', 'proposal.md', 'review-brief.md')),
        }
        proof = dict(pr=97, state='open', same_repository=True, reviewed_entries_verified=True)
        for pair in (('CORE/dev', 'governance/integration'), ('governance/integration', 'main')):
            self.assertEqual(g.valid_branch_path(*pair, changed=paths, **proof),
                             pair == ('governance/integration', 'main'))
            for bad in (paths - {'engineering/governance_registry.json'},
                        paths | {'engineering/governance_check.py'},
                        paths | {'standards/model.md'},
                        paths | set(g.REVIEWED_GOVERNANCE_CONTENT_BLOBS),
                        {'modules/RICM/README.md'}, {'docs/governance/proposals.md'}):
                self.assertFalse(g.valid_branch_path(*pair, changed=bad, **proof))
            for wrong in (dict(same_repository=False), dict(state='closed'), dict(pr=True),
                          dict(reviewed_entries_verified=False)):
                self.assertFalse(g.valid_branch_path(*pair, changed=paths, **(proof | wrong)))
            self.assertTrue(g.valid_branch_path(*pair, changed=['engineering/governance_registry.json']))
        self.assertFalse(g.valid_branch_path('governance/ricm-1-conditional-approval', 'main',
                                             changed=paths, **proof))

    def test_research_validation_branch_admission_requires_exact_routes_and_scope(self):
        dev, head, release = 'research-validation/dev', 'research-validation/验证框架', 'release/v0.0.4'
        files = ['engineering/research_validation/__main__.py',
                 'engineering/research_validation/tests/test_runner.py',
                 'docs/research-validation-infrastructure.md', '.github/workflows/research-validation.yml']
        proof = dict(pr=221, state='open', same_repository=True)
        for source, target in ((head, dev), (dev, release)):
            self.assertTrue(g.valid_branch_path(source, target, changed=files, **proof))
            for extra in ('engineering/governance_check.py', 'engineering/research_validation_fake/a.py',
                          'engineering/research_validation/../governance_check.py',
                          'engineering/research_validation//a.py', 'proposals/RP-006/v0.2/README.md',
                          'docs/strategy.md', '.github/workflows/acceptance.yml', 'README.md'):
                with self.subTest(source=source, extra=extra):
                    self.assertFalse(g.valid_branch_path(source, target, changed=files + [extra], **proof))
            for rejected in (dict(pr=True), dict(pr=0), dict(state='closed'), dict(same_repository=False)):
                self.assertFalse(g.valid_branch_path(source, target, changed=files, **(proof | rejected)))
            self.assertFalse(g.valid_branch_path(source, target, changed=[], **proof))
        for source, target in ((dev, 'main'), (head, 'main'), (head, release), ('IRRM/other', dev),
                               (dev, dev), ('research-validation/extra/path', dev), (dev, 'release/latest')):
            self.assertFalse(g.valid_branch_path(source, target, changed=files, **proof))

    def test_research_validation_baseline_sync_requires_actual_main_and_same_repo(self):
        dev = 'research-validation/dev'
        proof = dict(pr=222, state='open', same_repository=True)
        files = ['README.md', 'docs/governance.md']
        self.assertTrue(g.valid_branch_path('main', dev, changed=files, **proof))
        self.assertFalse(g.valid_branch_path('main', dev, changed=files, **(proof | {'same_repository': False})))
        self.assertFalse(g.valid_branch_path('main', dev, changed=[], **proof))
        self.assertFalse(g.valid_branch_path('main-draft', dev, changed=files, **proof))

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
        _copy_legacy_fixture(self.root)
        self.data = _legacy_fixture_registry()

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
            # The migrated CLI delegates registry resolution to this module.
            # The fixture must include the real dependency, not mock away behavior.
            shutil.copyfile(g.ROOT / 'engineering/v003_ricm_readiness.py', engineering / 'v003_ricm_readiness.py')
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



class MQGNamingMigrationTest(unittest.TestCase):
    def _tree(self, names):
        return {'.github/workflows/' + name: ('100644', 'blob', str(i+1).zfill(40))
                for i, name in enumerate(names)}

    def _rule(self, names, *, integration=15368, strict=True):
        return {'type': 'required_status_checks', 'parameters': {
            'strict_required_status_checks_policy': strict,
            'required_status_checks': [{'context': name, 'integration_id': integration}
                                       for name in names]}}

    def test_strict_main_controls_accept_a_whole_generation_only(self):
        legacy = ('regression (ubuntu-latest)', 'regression (windows-latest)',
                  'M-RIA Documentation Gate')
        current = ('MQG / EQC / Regression (ubuntu-latest)',
                   'MQG / EQC / Regression (windows-latest)',
                   'MQG / EQC / Trusted Documentation Gate')
        for names in (legacy, current, legacy + current):
            self.assertTrue(g.owned_documentation_checks_required([self._rule(names)]))
        self.assertFalse(g.owned_documentation_checks_required([self._rule(legacy[:2] + current[2:])]))
        self.assertFalse(g.owned_documentation_checks_required([self._rule(current, integration=99)]))
        self.assertFalse(g.owned_documentation_checks_required([self._rule(current, strict=False)]))
        self.assertFalse(g.owned_documentation_checks_required(
            [self._rule(current[:2]), self._rule(current[2:])]))

    def test_trusted_workflow_objects_reject_mixed_missing_or_ambiguous_generations(self):
        legacy = self._tree(('acceptance.yml', 'docs.yml', 'research.yml', 'governance-documentation.yml'))
        current = self._tree(('mqg-eqc.yml', 'mqg-dqc.yml', 'mqg-sqc.yml', 'mqg-gdc.yml'))
        self.assertTrue(g._trusted_mqg_workflows_match(legacy, legacy.copy(), legacy.copy()))
        self.assertTrue(g._trusted_mqg_workflows_match(current, current.copy(), current.copy()))
        self.assertFalse(g._trusted_mqg_workflows_match(current, current | legacy, current))
        self.assertFalse(g._trusted_mqg_workflows_match(current, current | {
            '.github/workflows/docs.yaml': ('100644', 'blob', 'a' * 40)}, current))
        self.assertFalse(g._trusted_mqg_workflows_match(legacy, current, legacy))
        for path in current:
            for entry in (('100755', 'blob', 'a' * 40), ('100644', 'blob', 'b' * 40)):
                self.assertFalse(g._trusted_mqg_workflows_match(
                    current, current | {path: entry}, current))

    def test_mqg_paths_require_identity_proof_not_a_wildcard(self):
        path = '.github/workflows/mqg-eqc.yml'
        proof = dict(pr=934, state='open', same_repository=True)
        self.assertFalse(g.valid_branch_path('ci/mqg', 'main', changed=[path], **proof))
        self.assertTrue(g.valid_branch_path('ci/mqg', 'main', changed=[path],
                                            mqg_ci_verified=True, **proof))
        self.assertFalse(g.valid_branch_path('ci/mqg', 'main',
            changed=['.github/workflows/mqg-lqc.yml'], mqg_ci_verified=True, **proof))
        self.assertFalse(g.valid_branch_path('ci/mqg', 'main',
            changed=[g.MQG_ENG_ENTRY], mqg_ci_verified=True, **proof))
        self.assertTrue(g.valid_branch_path('research-validation/mqg-rvc', 'research-validation/dev',
            changed=['.github/workflows/research-validation.yml', '.github/workflows/mqg-rvc.yml'], **proof))
        self.assertFalse(g.valid_branch_path('ci/mqg', 'main',
            changed=['.github/workflows/mqg-rvc.yml'], mqg_ci_verified=True, **proof))

    def test_exact_active_link_admission_only_during_complete_rename_and_rollback(self):
        old = self._tree(('acceptance.yml', 'docs.yml', 'research.yml', 'governance-documentation.yml'))
        new = self._tree(('mqg-eqc.yml', 'mqg-dqc.yml', 'mqg-sqc.yml', 'mqg-gdc.yml'))
        doc = 'modules/ENG/docs/technical/README.md'
        paths = set(old) | set(new) | {doc}
        old[doc] = ('100644', 'blob', '78d82084cde62e4fd369c091d0c17a4c1253cc91')
        new[doc] = ('100644', 'blob', 'e104feca9fda4951d97d575a8e8c4f4af9342a7f')
        self.assertTrue(g._mqg_ci_tree_pair_matches(old, new, paths))
        self.assertTrue(g._mqg_ci_tree_pair_matches(new, old, paths))
        self.assertFalse(g._mqg_ci_tree_pair_matches(old, new, paths - {'.github/workflows/docs.yml'}))
        self.assertFalse(g._mqg_ci_tree_pair_matches(old, new | {doc: ('100644', 'blob', 'a' * 40)}, paths))
        self.assertFalse(g._mqg_ci_tree_pair_matches(old, new | {
            '.github/workflows/acceptance.yml': old['.github/workflows/acceptance.yml']}, paths))
        self.assertFalse(g._mqg_ci_tree_pair_matches(old, new, paths | {'README.md'}))


class MQGNamingMigrationGitTest(unittest.TestCase):
    OLD = '.github/workflows/acceptance.yml'
    NEW = '.github/workflows/mqg-eqc.yml'
    FROZEN = 'standards/example.md'

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.name', 'Fixture')
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.git('config', 'commit.gpgsign', 'false')
        for path in g.MQG_LEGACY_WORKFLOWS:
            self.write(path, '# original configuration\n')
        self.write(self.FROZEN, '# Frozen\n')
        self.write(g.MQG_ENG_ENTRY, '# Old link\n')
        self.base = self.commit()
        self.git('switch', '-qc', 'ci/mqg-fixture')

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.root,
                                       encoding='utf-8').strip()

    def write(self, path, text):
        p = self.root / path
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_text(text, encoding='utf-8')

    def commit(self):
        self.git('add', '-A')
        self.git('commit', '-qm', 'fixture change')
        return self.git('rev-parse', 'HEAD')

    def rename(self, *, link=False):
        for path in g.MQG_LEGACY_WORKFLOWS:
            (self.root / path).unlink()
        for path in g.MQG_CANONICAL_WORKFLOWS:
            self.write(path, '# renamed configuration\n')
        if link:
            self.write(g.MQG_ENG_ENTRY, '# New link\n')
        return self.commit()

    def verify(self, head, trial_tree=None):
        if trial_tree is None:
            trial_tree = self.git('rev-parse', head + '^{tree}')
        # Fix both true parent IDs. A different trial tree may have the same
        # net changed paths but must not qualify as the declared workflow.
        merge = self.git('commit-tree', trial_tree, '-p', self.base, '-p', head,
                         '-m', 'fixture test merge')
        self.git('switch', '-q', '--detach', merge)
        event = {'pull_request': {'base': {'sha': self.base}, 'head': {'sha': head}}}
        paths = g.MQG_LEGACY_WORKFLOWS | g.MQG_CANONICAL_WORKFLOWS
        if self.git('rev-parse', self.base + ':' + g.MQG_ENG_ENTRY) != self.git(
                'rev-parse', head + ':' + g.MQG_ENG_ENTRY):
            paths = paths | {g.MQG_ENG_ENTRY}
        with patch.dict(os.environ, {'GITHUB_SHA': merge}):
            return g._mqg_ci_pr_matches(self.root, event, paths)

    def test_complete_exact_source_and_trial_workflow_rename(self):
        self.assertTrue(self.verify(self.rename()))

    def test_final_trial_objects_cannot_substitute_changed_workflow_blob(self):
        head = self.rename()
        self.write(self.NEW, '# alternate trial content\n')
        self.git('add', self.NEW)
        trial_tree = self.git('write-tree')
        self.git('reset', '-q', 'HEAD', '--', self.NEW)
        self.git('restore', '--worktree', self.NEW)
        self.assertFalse(self.verify(head, trial_tree))

    def test_hidden_frozen_and_governance_edits_reverted_before_rename(self):
        self.write(self.FROZEN, '# Unapproved temporary edit\n')
        self.write('docs/governance.md', '# Unapproved temporary document\n')
        self.commit()
        self.write(self.FROZEN, '# Frozen\n')
        (self.root / 'docs/governance.md').unlink()
        self.commit()
        self.assertFalse(self.verify(self.rename()))

    def test_every_parent_edge_of_source_merge_is_scoped(self):
        fixture_tree = self.git('rev-parse', self.base + '^{tree}')
        self.write(self.FROZEN, '# Hidden second-parent edit\n')
        disallowed_parent = self.commit()
        self.git('switch', '-q', '--detach', self.base)
        source_merge = self.git('commit-tree', fixture_tree, '-p', self.base, '-p',
                                disallowed_parent, '-m', 'fixture source merge')
        self.git('switch', '-q', '--detach', source_merge)
        self.assertFalse(self.verify(self.rename()))

    def test_hidden_nonordinary_intermediate_workflow_is_rejected(self):
        old_obj = self.git('rev-parse', 'HEAD:' + self.OLD)
        self.git('update-index', '--cacheinfo', '120000,' + old_obj + ',' + self.OLD)
        self.git('commit', '-qm', 'fixture nonordinary workflow')
        # Restore as a regular file before the final family rename.
        self.git('update-index', '--cacheinfo', '100644,' + old_obj + ',' + self.OLD)
        self.git('commit', '-qm', 'fixture restored regular workflow')
        self.assertFalse(self.verify(self.rename()))

    def test_admitted_link_must_be_the_exact_transition_on_each_edge(self):
        old = self.git('rev-parse', 'HEAD:' + g.MQG_ENG_ENTRY)
        self.write(g.MQG_ENG_ENTRY, '# Unapproved link text\n')
        self.commit()
        head = self.rename(link=True)
        new = self.git('rev-parse', 'HEAD:' + g.MQG_ENG_ENTRY)
        with patch.object(g, 'MQG_ENG_ENTRY_BLOBS', (old, new)):
            self.assertFalse(self.verify(head))

    def test_exact_reviewed_link_with_complete_rename_is_admitted(self):
        old = self.git('rev-parse', 'HEAD:' + g.MQG_ENG_ENTRY)
        head = self.rename(link=True)
        new = self.git('rev-parse', 'HEAD:' + g.MQG_ENG_ENTRY)
        with patch.object(g, 'MQG_ENG_ENTRY_BLOBS', (old, new)):
            self.assertTrue(self.verify(head))


class EngAdmissionShareExactTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git('init', '-q')
        self.git('config', 'user.name', 'Synthetic fixture')
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.git('config', 'commit.gpgsign', 'false')
        self.git('config', 'core.autocrlf', 'false')
        self.git('commit', '--allow-empty', '-qm', 'main')
        self.base = self.git('rev-parse', 'HEAD')
        self.git('update-ref', 'refs/remotes/origin/main', self.base)
        self.paths = sorted(g.ENG_ADMISSION_SHARE_BLOBS)
        for path in self.paths:
            self.write(path, ('ENG original '+path+'\n'))
        self.git('commit', '-qm', 'ENG originals')
        self.eng = self.git('rev-parse', 'HEAD')
        self.git('update-ref', 'refs/remotes/origin/ENG/dev', self.eng)
        self.original_doc = self.git('rev-parse', self.eng+':'+g.ENG_ADMISSION_DOC)
        self.git('checkout', '--detach', '-f', '-q', self.base)
        for path in self.paths:
            content = ('Public adapted doc\n' if path == g.ENG_ADMISSION_DOC else 'ENG original '+path+'\n')
            self.write(path, content)
        self.git('commit', '-qm', 'exact share')
        self.head = self.git('rev-parse', 'HEAD')
        self.tree = self.git('rev-parse', self.head+'^{tree}')
        self.blobs = {p: self.git('rev-parse', self.head+':'+p) for p in self.paths}
        self.repo = {'id': 123, 'full_name': 'fixture/test'}

    def git(self, *args):
        return subprocess.run(['git', *args], cwd=self.root, check=True, capture_output=True,
                              text=True, timeout=20).stdout.strip()

    def write(self, path, content):
        target = self.root/path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content.encode('utf-8'))
        self.git('add', '--', path)

    def commit(self, tree, *parents):
        return self.git('commit-tree', tree, *[a for p in parents for a in ('-p', p)], '-m', 'local fixture')

    def evaluate(self, base=None, head=None, trial=None, *, draft=False, fork=False,
                 event_name='pull_request', source=None, target=None):
        base, head = base or self.base, head or self.head
        source, target = source or g.ENG_ADMISSION_SHARE_ROUTE[0], target or g.ENG_ADMISSION_SHARE_ROUTE[1]
        trial = trial or self.commit(self.git('rev-parse', head+'^{tree}'), base, head)
        self.git('checkout', '--detach', '-f', '-q', trial)
        event = {'number': 800, 'repository': self.repo, 'pull_request': {'state': 'open', 'draft': draft,
            'base': {'sha': base, 'ref': target, 'repo': dict(self.repo)},
            'head': {'sha': head, 'ref': source, 'repo': dict(self.repo, id=124 if fork else 123)}}}
        env = {'GITHUB_SHA': trial, 'GITHUB_REPOSITORY': self.repo['full_name'], 'GITHUB_EVENT_NAME': event_name}
        with patch.dict(os.environ, env), patch.object(g, 'ENG_ADMISSION_SOURCE', self.eng), \
             patch.object(g, 'ENG_ADMISSION_SOURCE_DOC', self.original_doc), \
             patch.object(g, 'ENG_ADMISSION_SHARE_BLOBS', self.blobs):
            return g._eng_admission_share_paths(self.root, event)

    def variant(self, path, value=None, mode=None):
        self.git('checkout', '--detach', '-f', '-q', self.head)
        if value is not None:
            self.write(path, value)
        if mode is not None:
            oid = self.git('rev-parse', self.head+':'+path)
            self.git('update-index', '--cacheinfo', mode+','+oid+','+path)
        return self.commit(self.git('write-tree'), self.base)

    def test_exact_route_and_single_commit(self):
        self.assertEqual(self.evaluate(), self.paths)
        args = {'pr': 800, 'state': 'open', 'same_repository': True, 'changed': self.paths}
        self.assertFalse(g.valid_branch_path(*g.ENG_ADMISSION_SHARE_ROUTE, **args))
        self.assertTrue(g.valid_branch_path(*g.ENG_ADMISSION_SHARE_ROUTE, **args, eng_admission_share_verified=True))
        self.assertFalse(g.valid_branch_path(*g.ENG_ADMISSION_SHARE_ROUTE, **(args | {'changed': self.paths+["other"]}),eng_admission_share_verified=True))
        self.assertEqual(self.evaluate(head=self.commit(self.tree,self.head)), [])
        self.assertEqual(self.evaluate(head=self.commit(self.tree,self.eng,self.base)), [])

    def test_wrong_scope_and_blobs_or_modes(self):
        for extra in ('engineering/autonomous_research.py', 'engineering/lqc/lqc.py', '.github/workflows/mqg-lqc.yml', 'research/JIRRM/forbidden.md'):
            self.assertEqual(self.evaluate(head=self.variant(extra,'forbidden\n')), [])
        self.assertEqual(self.evaluate(head=self.variant(self.paths[0], 'tampered\n')), [])
        self.assertEqual(self.evaluate(head=self.variant(self.paths[0], mode='100755')), [])
        self.assertEqual(self.evaluate(head=self.variant(g.ENG_ADMISSION_DOC, 'wrong doc\n')), [])
        self.git('checkout', '--detach', '-f', '-q', self.head)
        self.write('outside.txt', 'trial only\n')
        altered = self.commit(self.git('write-tree'), self.base, self.head)
        self.assertEqual(self.evaluate(trial=altered), [])

    def test_authenticated_and_latest_actual_refs(self):
        for kw in ({'draft':True},{'fork':True},{'event_name':'push'},{'source':'ENG/other'},{'target':'ENG/dev'}):
            self.assertEqual(self.evaluate(**kw), [])
        self.git('update-ref','refs/remotes/origin/main',self.eng)
        self.assertEqual(self.evaluate(), [])
        self.git('update-ref','refs/remotes/origin/main',self.base)
        self.git('update-ref','refs/remotes/origin/ENG/dev',self.base)
        self.assertEqual(self.evaluate(), [])

    def test_historical_add_delete_does_not_reopen_one_use(self):
        self.git('checkout', '--detach', '-f', '-q', self.head)
        self.git('rm', '--', *self.paths)
        self.git('commit', '-qm', 'deleted previously shared paths')
        retired = self.git('rev-parse','HEAD')
        self.git('update-ref','refs/remotes/origin/main',retired)
        reopened = self.commit(self.tree, retired)
        self.assertEqual(self.evaluate(base=retired, head=reopened), [])


class V004ExactReleaseSyncTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.name', 'Synthetic fixture')
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.git('config', 'commit.gpgsign', 'false')
        self.eqc = '\n'.join('portable stable action fixture line %03d' % i for i in range(24)) + '\n'
        self.public_eqc = self.eqc.replace('line 005', 'canonical 005')
        self.release_eqc = self.eqc.replace('line 019', 'strict release 019')
        self.both_eqc = self.public_eqc.replace('line 019', 'strict release 019')
        names = {'acceptance': 'eqc', 'research': 'sqc', 'docs': 'dqc', 'governance-documentation': 'gdc'}
        for name, code in names.items():
            self.write(f'.github/workflows/{name}.yml', self.eqc if code == 'eqc' else code+'\n')
        self.original = self.commit()
        self.git('switch', '-qc', 'fixture-release')
        self.write(g.V004_OLD_EQC, self.release_eqc)
        prep = ('CHANGELOG.md', 'docs/releases/v0.0.4-engineering.md')
        for path in (*prep, *(f'engineering/approved-{i}.py' for i in range(12))):
            self.write(path, '# immutable candidate '+path+'\n')
        self.base = self.commit()

        self.git('switch', '-q', 'main')
        for name, code in names.items():
            self.git('mv', f'.github/workflows/{name}.yml', f'.github/workflows/mqg-{code}.yml')
        self.write(g.V004_NEW_EQC, self.public_eqc)
        self.approved_public = self.commit()
        for path in g.V004_SYNC_GOVERNANCE:
            self.write(path, '# independently reviewed exact governance '+path+'\n')
        self.main_review = self.commit()
        self.main = self.object(self.git('rev-parse', self.main_review+'^{tree}'),
                                self.approved_public, self.main_review)
        self.git('update-ref', 'refs/remotes/origin/main', self.main)
        self.git('switch', '-qc', 'fixture-core', self.approved_public)
        for path in prep:
            self.write(path, '# immutable candidate '+path+'\n')
        self.write(g.V004_NEW_EQC, self.both_eqc)
        self.approved_core = self.commit()
        for path in g.V004_SYNC_GOVERNANCE:
            self.write(path, '# independently reviewed exact governance '+path+'\n')
        review = self.commit()
        review_tree = self.git('rev-parse', review+'^{tree}')
        reviewed = self.object(review_tree, self.approved_core, review)
        self.core = self.object(review_tree, reviewed, self.main)
        self.git('update-ref', 'refs/remotes/origin/CORE/dev', self.core)

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.root, text=True).strip()

    def write(self, name, data):
        p = self.root/name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(data, encoding='utf-8')

    def commit(self):
        self.git('add', '-A')
        self.git('commit', '-qm', 'synthetic fixture')
        return self.git('rev-parse', 'HEAD')

    def object(self, tree, *parents):
        return self.git('commit-tree', tree, *[x for p in parents for x in ('-p', p)], '-m', 'fixture only')

    def candidate(self, *, core=None):
        core = core or self.core
        tree = self.git('merge-tree', '--write-tree', self.base, core)
        return self.object(tree, self.base, core)

    def verify(self, head, *, base=None, trial=None):
        base = base or self.base
        parents = (base, head)
        tree = self.git('rev-parse', head+'^{tree}')
        merge = self.object(trial or tree, *parents)
        declared = set(self.git('diff', '--no-renames', '--name-only', base, head).splitlines())
        applied = set(self.git('diff', '--no-renames', '--name-only', base, merge).splitlines())
        return g._v004_exact_staged_core_sync(self.root, base, head, merge, base, declared, applied,
            approved_base=self.base, original_public=self.original,
            approved_main=self.approved_public, approved_core=self.approved_core)

    def test_exact_candidate_preserves_full_original_release_and_live_governance(self):
        head = self.candidate()
        self.assertTrue(self.verify(head))
        a, b = g.V004_SYNC_ROUTE
        assert_values = dict(pr=136, state='open', changed=['docs/entry.md'], same_repository=True)
        self.assertFalse(g.valid_branch_path(a, b, **assert_values))
        self.assertTrue(g.valid_branch_path(a, b, **assert_values, v004_sync_verified=True))
        self.assertFalse(g.valid_branch_path(a, b, **(assert_values | {'same_repository': False}),
                                            v004_sync_verified=True))
        self.assertFalse(g.valid_branch_path(a, 'main', **assert_values, v004_sync_verified=True))
        self.assertFalse(g.valid_branch_path(a, 'release/v0.0.5', **assert_values, v004_sync_verified=True))

    def test_rejects_wrong_source_swapped_parents_extra_head_and_advanced_target(self):
        head = self.candidate()
        tree = self.git('rev-parse', head+'^{tree}')
        self.assertFalse(self.verify(self.object(tree, self.base, self.approved_core)))
        self.assertFalse(self.verify(self.object(tree, self.core, self.base)))
        self.assertFalse(self.verify(self.object(tree, self.base, self.core, self.approved_core)))
        self.assertFalse(self.verify(self.object(tree, head)))
        advanced = self.object(self.git('rev-parse', self.base+'^{tree}'), self.base)
        self.assertFalse(self.verify(head, base=advanced))

    def test_rejects_modified_release_governance_or_trial_objects(self):
        head = self.candidate()
        for path in ('engineering/approved-7.py', 'engineering/governance_check.py', g.V004_NEW_EQC):
            with self.subTest(path=path):
                self.git('switch', '-q', '--detach', head)
                self.write(path, '# unauthorized change\n')
                altered = self.commit()
                tree = self.git('rev-parse', altered+'^{tree}')
                self.assertFalse(self.verify(self.object(tree, self.base, self.core)))
                self.assertFalse(self.verify(head, trial=tree))

    def test_rejects_hidden_research_change_reverted_in_core_history(self):
        self.git('switch', '-q', '--detach', self.core)
        self.write('modules/RICM/new-research.py', '# not admitted to release\n')
        unnoticed = self.commit()
        corrected = self.object(self.git('rev-parse', self.core+'^{tree}'), unnoticed)
        self.git('update-ref', 'refs/remotes/origin/CORE/dev', corrected)
        self.assertFalse(self.verify(self.candidate(core=corrected)))

    def test_rejects_hidden_main_research_change_then_reverted(self):
        self.git('switch', '-q', '--detach', self.approved_public)
        self.write('modules/RICM/new-research.py', '# not admitted to release\n')
        extra = self.commit()
        main_tree = self.git('rev-parse', self.main+'^{tree}')
        concealed_review = self.object(main_tree, extra)
        concealed_main = self.object(main_tree, self.approved_public, concealed_review)
        core_tree = self.git('rev-parse', self.core+'^{tree}')
        prior_core = self.git('rev-parse', self.core+'^1')
        altered_core = self.object(core_tree, prior_core, concealed_main)
        self.git('update-ref', 'refs/remotes/origin/main', concealed_main)
        self.git('update-ref', 'refs/remotes/origin/CORE/dev', altered_core)
        self.assertFalse(self.verify(self.candidate(core=altered_core)))

    def test_rejects_additional_main_parent_even_with_reviewed_tree(self):
        main_tree = self.git('rev-parse', self.main+'^{tree}')
        extra = self.object(self.git('rev-parse', self.approved_public+'^{tree}'), self.approved_public)
        altered_main = self.object(main_tree, self.approved_public, self.main_review, extra)
        core_tree = self.git('rev-parse', self.core+'^{tree}')
        prior_core = self.git('rev-parse', self.core+'^1')
        altered_core = self.object(core_tree, prior_core, altered_main)
        self.git('update-ref', 'refs/remotes/origin/main', altered_main)
        self.git('update-ref', 'refs/remotes/origin/CORE/dev', altered_core)
        self.assertFalse(self.verify(self.candidate(core=altered_core)))

    def test_rejects_unrelated_main_change_even_if_it_could_auto_merge(self):
        self.git('switch', '-q', '--detach', self.main)
        self.write('modules/ENG/features-not-in-candidate.md', '# Later feature\n')
        newer_main = self.commit()
        self.git('update-ref', 'refs/remotes/origin/main', newer_main)
        tree = self.git('merge-tree', '--write-tree', self.core, newer_main)
        newer_core = self.object(tree, self.core, newer_main)
        self.git('update-ref', 'refs/remotes/origin/CORE/dev', newer_core)
        self.assertFalse(self.verify(self.candidate(core=newer_core)))


class MQGLQCShadowRouteTest(unittest.TestCase):
    OLD = MQGNamingMigrationGitTest.OLD
    FROZEN = MQGNamingMigrationGitTest.FROZEN

    def setUp(self):
        MQGNamingMigrationGitTest.setUp(self)
        for path in g.MQG_LEGACY_WORKFLOWS:
            (self.root / path).unlink()
        for path in g.MQG_CANONICAL_WORKFLOWS:
            self.write(path, "# unchanged public workflow\n")
        self.base = self.commit()

    git = MQGNamingMigrationGitTest.git
    write = MQGNamingMigrationGitTest.write
    commit = MQGNamingMigrationGitTest.commit
    WORKFLOW = ".github/workflows/mqg-lqc.yml"
    SOURCE = "ci/mqg-lqc-shadow"

    def verify_lqc(self, head, trial_tree=None, *, draft=False):
        if trial_tree is None:
            trial_tree = self.git('rev-parse', head + '^{tree}')
        merge = self.git('commit-tree', trial_tree, '-p', self.base, '-p', head,
                         '-m', 'fixture shadow merge')
        self.git('switch', '-q', '--detach', merge)
        event = {'pull_request': {'base': {'sha': self.base}, 'head': {'sha': head}, 'draft': draft}}
        with patch.dict(os.environ, {'GITHUB_SHA': merge}):
            return g._mqg_ci_pr_matches(self.root, event, {self.WORKFLOW})

    def test_explicit_shadow_name_does_not_grant_any_wider_path(self):
        requirements = dict(pr=42, state="open", same_repository=True, mqg_ci_verified=True)
        self.assertTrue(g.valid_branch_path(self.SOURCE, "main", changed=[self.WORKFLOW], **requirements))
        for head, base, changed in [
            ("ci/mqg-other", "main", [self.WORKFLOW]),
            (self.SOURCE, "main", [self.WORKFLOW, self.OLD]),
            (self.SOURCE, "main", [self.OLD]),
            (self.SOURCE, "research-validation/dev", [self.WORKFLOW]),
        ]:
            self.assertFalse(g.valid_branch_path(head, base, changed=changed, **requirements))
        for wrong in ({"same_repository": False}, {"state": "closed"}, {"mqg_ci_verified": False}):
            self.assertFalse(g.valid_branch_path(
                self.SOURCE, "main", changed=[self.WORKFLOW], **(requirements | wrong)))

    def test_exact_shadow_addition_and_deletion_both_verify(self):
        self.write(self.WORKFLOW, "name: reviewed shadow\n")
        source = self.commit()
        blob = self.git("rev-parse", source + ":" + self.WORKFLOW)
        with patch.object(g, "MQG_LQC_SHADOW_BLOB", blob):
            self.assertTrue(self.verify_lqc(source))
            self.assertFalse(self.verify_lqc(source, draft=True))
            self.git("switch", "-q", "--detach", source)
            self.base = source
            self.git("rm", self.WORKFLOW)
            self.assertTrue(self.verify_lqc(self.commit()))

    def test_exact_scope_revision_only_on_reviewed_blob(self):
        self.write(self.WORKFLOW, "name: original reviewed shadow\n")
        old = self.commit()
        self.base = old
        old_blob = self.git("rev-parse", old + ":" + self.WORKFLOW)
        self.write(self.WORKFLOW, "name: reviewed scope revision\n")
        new = self.commit()
        new_blob = self.git("rev-parse", new + ":" + self.WORKFLOW)
        with patch.object(g, "MQG_LQC_SHADOW_BLOB", old_blob), \
             patch.object(g, "MQG_LQC_SCOPE_BLOB", new_blob):
            self.assertTrue(self.verify_lqc(new))
            self.assertFalse(self.verify_lqc(new, draft=True))
            self.git("switch", "-q", "--detach", new)
            self.write(self.WORKFLOW, "name: unreviewed scope revision\n")
            other = self.commit()
            self.assertFalse(self.verify_lqc(other))
            self.assertFalse(self.verify_lqc(new, self.git("rev-parse", other + "^{tree}")))

    def test_exact_account_rename_only_on_reviewed_lqc_scope_blob(self):
        plain = ('100644', 'blob')
        canonical = {path: (*plain, '0' * 40) for path in g.MQG_CANONICAL_WORKFLOWS}
        initial = (*plain, '13b217c4a512b6587dd78c5d92cbde2a9335de73')
        scoped = (*plain, '270815f9288f8b5b8aca50a79af412c9ef4f9857')
        renamed = (*plain, 'df10f50f5bb820ed0c6ee4027d17a1c836f157fe')
        paths = {self.WORKFLOW}
        def tree(blob):
            return canonical if blob is None else {**canonical, self.WORKFLOW: blob}

        for before, after in ((None, initial), (initial, None),
                              (initial, scoped), (scoped, renamed)):
            with self.subTest(before=before, after=after):
                self.assertTrue(g._mqg_ci_tree_pair_matches(tree(before), tree(after), paths))
        for before, after in ((renamed, scoped), (initial, renamed),
                              (None, renamed), (scoped, (*plain, '1' * 40)),
                              (scoped, ('100755', 'blob', renamed[2]))):
            with self.subTest(before=before, after=after):
                self.assertFalse(g._mqg_ci_tree_pair_matches(tree(before), tree(after), paths))
        self.assertFalse(g._mqg_ci_tree_pair_matches(tree(scoped), tree(renamed),
                         paths | {self.FROZEN}))
        tampered = dict(tree(renamed))
        tampered[next(iter(canonical))] = (*plain, '2' * 40)
        self.assertFalse(g._mqg_ci_tree_pair_matches(tree(scoped), tampered, paths))

    def test_shadow_rejects_unreviewed_or_substituted_workflow(self):
        self.write(self.WORKFLOW, "name: reviewed shadow\n")
        head = self.commit()
        blob = self.git("rev-parse", head + ":" + self.WORKFLOW)
        self.write(self.WORKFLOW, "name: another workflow\n")
        different = self.commit()
        with patch.object(g, "MQG_LQC_SHADOW_BLOB", blob):
            self.assertFalse(self.verify_lqc(head, self.git("rev-parse", different + "^{tree}")))
            self.assertFalse(self.verify_lqc(different))

    def test_shadow_rejects_executable_mode_and_temporary_out_of_scope_history(self):
        self.write(self.WORKFLOW, "name: reviewed shadow\n")
        self.git("add", self.WORKFLOW)
        self.git("config", "core.filemode", "false")
        self.git("update-index", "--chmod=+x", self.WORKFLOW)
        self.git("commit", "-qm", "fixture executable")
        head = self.git("rev-parse", "HEAD")
        blob = self.git("rev-parse", head + ":" + self.WORKFLOW)
        with patch.object(g, "MQG_LQC_SHADOW_BLOB", blob):
            self.assertFalse(self.verify_lqc(head))
            self.git("switch", "-q", "--detach", self.base)
            self.write(self.FROZEN, "# Unapproved temporary file\n")
            self.commit()
            self.write(self.FROZEN, "# Frozen\n")
            self.write(self.WORKFLOW, "name: reviewed shadow\n")
            self.assertFalse(self.verify_lqc(self.commit()))


class ResearchValidationProtectedMainSyncTest(unittest.TestCase):
    BRANCH = 'research-validation/sync-main'
    TARGET = 'research-validation/dev'
    PUBLIC = 'docs/governance/example.md'
    PRIVATE_TO_TARGET = 'engineering/research_validation/local-fixture.py'
    NON_SOURCE = 'standards/not-in-approved-source.md'

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.name', 'Fixture')
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.git('config', 'commit.gpgsign', 'false')
        self.write(self.PUBLIC, '# Public baseline\n')
        self.write('docs/retired.md', '# Retired public document\n')
        self.common = self.commit()
        self.git('switch', '-qc', self.TARGET)
        self.write(self.PRIVATE_TO_TARGET, '# Keep the facility fixture\n')
        self.base = self.commit()
        self.git('switch', '-q', 'main')
        self.write(self.PUBLIC, '# Reviewed public baseline\n')
        self.write('docs/new.md', '# New public document\n')
        self.git('rm', 'docs/retired.md')
        self.approved = self.commit()
        self.git('update-ref', 'refs/remotes/origin/main', self.approved)
        self.tree = self.git('merge-tree', '--write-tree', self.base, self.approved)

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.root, text=True).strip()

    def write(self, path, data):
        p = self.root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(data, encoding='utf-8')

    def commit(self):
        self.git('add', '-A')
        self.git('commit', '-qm', 'fixture')
        return self.git('rev-parse', 'HEAD')

    def make_commit(self, tree, *parents, label='fixture merge'):
        args = [arg for p in parents for arg in ('-p', p)]
        return self.git('commit-tree', tree, *args, '-m', label)

    def set_trial(self, head, *, trial_tree=None, base=None, source_ref=None):
        base = base or self.base
        trial = self.make_commit(trial_tree or self.git('rev-parse', head + '^{tree}'), base, head)
        self.git('switch', '-q', '--detach', trial)
        self.event = {
            'number': 13, 'repository': {'id': 7, 'full_name': 'fixture/repo'},
            'pull_request': {'state': 'open', 'draft': False,
                'head': {'ref': source_ref or self.BRANCH, 'sha': head,
                         'repo': {'id': 7, 'full_name': 'fixture/repo'}},
                'base': {'ref': self.TARGET, 'sha': base,
                         'repo': {'id': 7, 'full_name': 'fixture/repo'}}},
        }
        with patch.dict(os.environ, {'GITHUB_SHA': trial}):
            return g._research_validation_pr_paths(self.root, self.event)

    def test_latest_exact_main_premerge_is_admitted_with_narrow_authentication(self):
        head = self.make_commit(self.tree, self.base, self.approved)
        observed = self.set_trial(head)
        self.assertEqual(observed, ['docs/governance/example.md', 'docs/new.md', 'docs/retired.md'])
        self.assertTrue((self.root / self.PRIVATE_TO_TARGET).is_file())
        self.assertFalse((self.root / 'docs/retired.md').exists())
        args = dict(pr=13, state='open', changed=observed, same_repository=True)
        self.assertFalse(g.valid_branch_path(self.BRANCH, self.TARGET, **args))
        self.assertTrue(g.valid_branch_path(self.BRANCH, self.TARGET,
                                            validation_main_sync_verified=True, **args))
        self.assertFalse(g.valid_branch_path(self.BRANCH, self.TARGET, **(args | {
            'same_repository': False, 'validation_main_sync_verified': True})))
        self.assertFalse(g.valid_branch_path(self.BRANCH, 'main',
                                             validation_main_sync_verified=True, **args))
        self.assertFalse(g.valid_branch_path(self.BRANCH, self.TARGET, **(args | {
            'state': 'closed', 'validation_main_sync_verified': True})))
        self.event['pull_request']['head']['repo'] = {'id': 8, 'full_name': 'fixture/fork'}
        self.assertFalse(g.same_repository_pr(self.event, self.BRANCH, self.TARGET, 'fixture/repo'))

    def test_cannot_use_wrong_or_stale_main_parent_or_extra_source_history(self):
        fake = self.make_commit(self.git('rev-parse', self.approved + '^{tree}'),
                                self.common, label='different commit, same tree')
        wrong = self.make_commit(self.tree, self.base, fake)
        self.assertEqual(self.set_trial(wrong), [])
        head = self.make_commit(self.tree, self.base, self.approved)
        extra = self.make_commit(self.tree, head, label='unapproved source history')
        self.assertEqual(self.set_trial(extra), [])
        self.assertEqual(self.set_trial(self.make_commit(self.tree, self.base, self.approved, fake)), [])
        reversed_parents = self.make_commit(self.tree, self.approved, self.base)
        self.assertEqual(self.set_trial(reversed_parents), [])
        self.assertEqual(self.set_trial(head, source_ref='research-validation/sync-main-copy'), [])
        future = self.make_commit(self.git('rev-parse', self.approved + '^{tree}'),
                                  self.approved, label='newer official main')
        self.git('update-ref', 'refs/remotes/origin/main', future)
        self.assertEqual(self.set_trial(head), [])

    def test_cannot_start_before_the_current_facility_tip(self):
        head = self.make_commit(self.tree, self.base, self.approved)
        moved = self.make_commit(self.git('rev-parse', self.base + '^{tree}'),
                                 self.base, label='new facility head')
        self.assertEqual(self.set_trial(head, base=moved), [])

    def test_cannot_replace_object_or_introduce_a_nonsource_path_at_either_tree(self):
        authentic = self.make_commit(self.tree, self.base, self.approved)
        for variant in ('replacement', 'unauthorized-path', 'facility-deletion', 'mode'):
            with self.subTest(variant=variant):
                self.git('switch', '-q', '--detach', authentic)
                if variant == 'replacement':
                    self.write(self.PUBLIC, '# Changed outside main\n')
                elif variant == 'unauthorized-path':
                    self.write(self.NON_SOURCE, '# Absent from reviewed main\n')
                elif variant == 'facility-deletion':
                    self.git('rm', self.PRIVATE_TO_TARGET)
                else:
                    self.git('config', 'core.filemode', 'false')
                    self.git('update-index', '--chmod=+x', self.PUBLIC)
                self.git('add', '-A')
                altered = self.git('write-tree')
                self.assertNotEqual(altered, self.tree)
                self.git('reset', '--hard', authentic)
                counterfeit = self.make_commit(altered, self.base, self.approved)
                self.assertEqual(self.set_trial(counterfeit), [])
                self.assertEqual(self.set_trial(authentic, trial_tree=altered), [])

    def test_clean_auto_merge_may_not_invent_a_different_public_blob(self):
        self.git('switch', '-q', '--detach', self.common)
        self.write(self.PUBLIC, 'top\n\nkeep a\n\nkeep b\n\nkeep c\n\nbottom\n')
        common = self.commit()
        self.write(self.PUBLIC, 'target\n\nkeep a\n\nkeep b\n\nkeep c\n\nbottom\n')
        target = self.commit()
        self.git('switch', '-q', '--detach', common)
        self.write(self.PUBLIC, 'top\n\nkeep a\n\nkeep b\n\nkeep c\n\nmain\n')
        public = self.commit()
        self.git('update-ref', 'refs/remotes/origin/main', public)
        automatically_merged = self.git('merge-tree', '--write-tree', target, public)
        authentic = self.make_commit(automatically_merged, target, public)
        self.assertNotEqual(self.git('rev-parse', authentic + ':' + self.PUBLIC),
                            self.git('rev-parse', public + ':' + self.PUBLIC))
        self.assertEqual(self.set_trial(authentic, base=target), [])


class GovernanceDocumentationGateTest(unittest.TestCase):
    DOC = 'docs/governance.md'
    OTHER = 'docs/governance/development.md'
    FROZEN = 'standards/example.md'

    @classmethod
    def setUpClass(cls):
        def build(root):
            def git(*args):
                return subprocess.check_output(['git', *args], cwd=root, encoding='utf-8').strip()
            def write(path, text):
                target = root / path
                target.parent.mkdir(exist_ok=True, parents=True)
                target.write_text(text, encoding='utf-8')
            git('init', '-q', '-b', 'main')
            git('config', 'user.name', 'Fixture')
            git('config', 'user.email', 'fixture@example.invalid')
            git('config', 'commit.gpgsign', 'false')
            git('config', 'core.autocrlf', 'false')
            git('config', 'gc.auto', '0')
            write(cls.DOC, '# 治理\n\n## 1. 通则\n')
            write(cls.OTHER, '# 研发\n\n[正文](../governance.md#1-通则)\n')
            write(cls.FROZEN, '# Frozen\n')
            for workflow in ('acceptance.yml', 'docs.yml', 'research.yml', 'governance-documentation.yml'):
                write('.github/workflows/' + workflow, '# trusted workflow fixture\n')
            git('add', '.')
            git('commit', '-qm', 'fixture update')
            cls._template_base = git('rev-parse', 'HEAD')
            git('switch', '-qc', 'governance/integration')
        cls._template_root = _cached_git_fixture('documentation-gate', build)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        _clone_fixture_tree(self._template_root, self.temp.name)
        self.root = Path(self.temp.name)
        self.base = self._template_base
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

    def test_mae_document_exact_filename_uses_existing_gate(self):
        doc = 'docs/governance/mae.md'
        self.write(doc, '# 应用生态\n\n## 1. 定位\n\n[研发治理](development.md)\n')
        self.commit()
        self.bind()
        result = self.evaluate()
        self.assertEqual((result['lane'], result['files']), ('documentation', [doc]), result)
        self.event['pull_request']['head']['ref'] = 'governance/mae'
        self.assertEqual(self.evaluate()['lane'], 'full')

    def test_mae_lookalike_document_does_not_enter_lighter_gate(self):
        self.write('docs/governance/mae-draft.md', '# 未登记的应用生态草案\n')
        self.commit()
        self.bind()
        self.assertEqual(self.evaluate()['lane'], 'full')

    def _reviewed_content_fixture(self, variant):
        old = {
            'docs/strategy.md': '# 长期战略\n\n## 2. 科学定义\n\n规则原文。\n',
            'docs/architecture.md': '# 架构\n\n引擎说明。\n',
            'CONTRIBUTING.md': '# 贡献指南\n',
            'docs/governance/series.md': '# 研发系列\n\n历史状态。\n',
        }
        for path, value in old.items():
            self.write(path, value)
        self.base = self.commit()
        self.git('branch', '-f', 'main', self.base)
        edited = {path: value + '\n## 治理入口\n\n规划引用。\n' for path, value in old.items()}
        edited['.mailmap'] = 'Fixture <fixture@example.invalid> Legacy <legacy@example.invalid>\n'
        scope = {}
        for path, value in edited.items():
            self.write(path, value)
            scope[path] = (self.git('rev-parse', self.base + ':' + path) if path in old else None,
                           self.git('hash-object', path))
        if variant == 'only-strategy' or variant == 'only-architecture':
            selected = 'docs/strategy.md' if variant == 'only-strategy' else 'docs/architecture.md'
            for path, value in old.items():
                if path != selected:
                    self.write(path, value)
            (self.root / '.mailmap').unlink()
        elif variant == 'mixed':
            self.write(self.DOC, '# 混合内容\n')
        elif variant == 'altered-science':
            path = 'docs/strategy.md'
            self.write(path, edited[path].replace('规则原文', '未经登记的规则'))
        elif variant == 'altered-mailmap':
            self.write('.mailmap', edited['.mailmap'].replace('Legacy', 'Unreviewed'))
        elif variant == 'reverted-history':
            self.write(self.FROZEN, '# 曾被修改的冻结原件\n')
            self.commit()
            self.write(self.FROZEN, '# Frozen\n')
        elif variant == 'already-used':
            self.base = self.commit()
            self.git('branch', '-f', 'main', self.base)
            self.write('docs/strategy.md', edited['docs/strategy.md'] + '再修改。\n')
        if variant == 'changed-mode':
            self.git('config', 'core.filemode', 'false')
            self.git('add', '.')
            self.git('update-index', '--chmod=+x', 'docs/strategy.md')
            self.git('commit', '-qm', 'fixture entry mode change')
        else:
            self.commit()
        self.bind()
        return scope

    def test_exact_reviewed_content_still_runs_full_checks(self):
        from unittest.mock import patch
        scope = self._reviewed_content_fixture('exact')
        with patch.object(g, 'REVIEWED_GOVERNANCE_CONTENT_BLOBS', scope):
            result = self.evaluate()
            self.assertEqual(result['lane'], 'full', result)
            self.assertIn('执行完整验收', result['reason'])
            self.git('switch', '-q', 'main')
            with patch.dict('os.environ', {'GITHUB_SHA': self.merge}):
                self.assertTrue(g._verified_full_only_entry_merge(self.root, self.event, scope))
            with patch.dict('os.environ', {'GITHUB_SHA': self.head}):
                self.assertFalse(g._verified_full_only_entry_merge(self.root, self.event, scope))

    def test_reviewed_content_with_deviation_or_reuse_does_not_admit(self):
        from unittest.mock import patch
        for variant in ('only-strategy', 'only-architecture', 'mixed', 'altered-science',
                        'altered-mailmap', 'reverted-history', 'already-used', 'changed-mode'):
            with self.subTest(variant=variant):
                fixture = GovernanceDocumentationGateTest()
                fixture.setUp()
                self.addCleanup(fixture.doCleanups)
                scope = fixture._reviewed_content_fixture(variant)
                with patch.object(g, 'REVIEWED_GOVERNANCE_CONTENT_BLOBS', scope):
                    self.assertEqual(fixture.evaluate()['lane'], 'blocked')
                    fixture.git('switch', '-q', 'main')
                    with patch.dict('os.environ', {'GITHUB_SHA': fixture.merge}):
                        self.assertFalse(g._verified_full_only_entry_merge(fixture.root, fixture.event, scope))

    def _ricm_record_fixture(self, variant):
        old = {
            'docs/governance/proposals.md': '# 提案\n',
            'engineering/governance_registry.json': '{"proposals": []}\n',
            'modules/RICM/README.md': '# RICM\n',
            'modules/RICM/reviews/README.md': '# 审议\n',
        }
        for path, value in old.items():
            self.write(path, value)
        self.base = self.commit()
        self.git('branch', '-f', 'main', self.base)
        revised = {**{path: value + '\n待启动\n' for path, value in old.items()},
                   'modules/RICM/reviews/ricm-1-conditional-approval-2026-12-24.md': '# 有条件批准\n'}
        for filename in ('baseline-audit.md', 'proposal.md', 'review-brief.md'):
            revised['modules/RICM/research/proposals/R-RICM-001/v0.1/' + filename] = '# 原件\n'
        scope = {}
        for path, value in revised.items():
            self.write(path, value)
            scope[path] = (self.git('rev-parse', self.base + ':' + path) if path in old else None,
                           self.git('hash-object', path))
        if variant == 'missing':
            (self.root / 'modules/RICM/research/proposals/R-RICM-001/v0.1/proposal.md').unlink()
        elif variant == 'mixed':
            self.write('engineering/governance_check.py', '# own rule\n')
        elif variant == 'wrong-blob':
            self.write('engineering/governance_registry.json', '{"status": "approved"}\n')
        elif variant == 'reverted-frozen':
            self.write(self.FROZEN, '# changed then restored\n')
            self.commit()
            self.write(self.FROZEN, '# Frozen\n')
        elif variant == 'reverted-record':
            self.commit()
            path = 'modules/RICM/README.md'
            self.write(path, old[path])
            self.commit()
            self.write(path, revised[path])
        elif variant == 'already-used':
            self.base = self.commit()
            self.git('branch', '-f', 'main', self.base)
            path = 'modules/RICM/README.md'
            self.write(path, revised[path] + 'second use\n')
        if variant == 'changed-mode':
            self.git('config', 'core.filemode', 'false')
            self.git('add', '.')
            self.git('update-index', '--chmod=+x', 'modules/RICM/README.md')
            self.git('commit', '-qm', 'fixture changed mode')
        else:
            self.commit()
        self.bind()
        return scope

    def test_ricm_record_exact_tree_runs_full_gate_only(self):
        from unittest.mock import patch
        scope = self._ricm_record_fixture('exact')
        with patch.object(g, 'REVIEWED_RICM_CONDITIONAL_RECORD_BLOBS', scope, create=True):
            result = self.evaluate()
            self.assertEqual(result.get('reason'), '已登记治理内容执行完整验收', result)
            self.assertEqual(result['lane'], 'full')
            self.git('switch', '-q', 'main')
            with patch.dict('os.environ', {'GITHUB_SHA': self.merge}):
                self.assertTrue(g._verified_full_only_entry_merge(self.root, self.event, scope))
            with patch.dict('os.environ', {'GITHUB_SHA': self.head}):
                self.assertFalse(g._verified_full_only_entry_merge(self.root, self.event, scope))

    def test_ricm_record_full_history_refuses_direct_route_and_drafts(self):
        from unittest.mock import patch
        scope = self._ricm_record_fixture('exact')
        self.git('switch', '-q', 'main')
        with patch.object(g, 'REVIEWED_RICM_CONDITIONAL_RECORD_BLOBS', scope), \
                patch.dict('os.environ', {'GITHUB_SHA': self.merge}):
            for head, base in (('CORE/dev', 'governance/integration'),
                               ('governance/integration', 'main')):
                self.event['pull_request']['head']['ref'] = head
                self.event['pull_request']['base']['ref'] = base
                self.assertEqual(g._verified_full_only_entry_merge(self.root, self.event, scope),
                                 (head, base) == ('governance/integration', 'main'))
            self.event['pull_request']['draft'] = True
            self.assertFalse(g._verified_full_only_entry_merge(self.root, self.event, scope))

    def _run_ricm_full_cli(self, route):
        import contextlib
        import io
        import os
        from unittest.mock import patch
        head, base = route
        self.event['pull_request']['head']['ref'] = head
        self.event['pull_request']['base']['ref'] = base
        self.git('switch', '-q', 'main')
        self.git('update-ref', 'refs/remotes/origin/' + base, self.base)
        event_path = Path(self.temp.name) / 'event.json'
        event_path.write_text(json.dumps(self.event), encoding='utf-8')
        env = dict(GITHUB_EVENT_NAME='pull_request', GITHUB_REPOSITORY=self.repo['full_name'],
                   GITHUB_HEAD_REF=head, GITHUB_BASE_REF=base, GITHUB_EVENT_PATH=str(event_path),
                   GITHUB_SHA=self.merge)
        def unexpected(*args, **kwargs):
            self.fail('candidate full checker must not receive signature API token')
        with patch.object(sys, 'argv', ['governance_check']), patch.dict(os.environ, env), \
                patch.object(g, 'ROOT', self.root), patch.object(g, 'load_registry', return_value={}), \
                patch.object(g, 'check_registry', return_value=[]), \
                patch.object(g, 'check_markdown_text', return_value=[]), \
                patch.object(g, '_github_get', side_effect=unexpected), contextlib.redirect_stdout(io.StringIO()):
            return g.main()

    def test_ricm_full_cli_object_proof_only_uses_final_governance_replay(self):
        from unittest.mock import patch
        scope = self._ricm_record_fixture('exact')
        with patch.object(g, 'REVIEWED_RICM_CONDITIONAL_RECORD_BLOBS', scope):
            self.assertEqual(self._run_ricm_full_cli(('CORE/dev', 'governance/integration')), 1)
            self.assertEqual(self._run_ricm_full_cli(('governance/integration', 'main')), 0)
            self.event['pull_request']['draft'] = True
            self.assertEqual(self._run_ricm_full_cli(('governance/integration', 'main')), 1)

    def test_ricm_trusted_gate_both_modes_verify_signatures_without_light_lane(self):
        import contextlib
        import io
        import os
        from unittest.mock import patch
        scope = self._ricm_record_fixture('exact')
        self.git('checkout', '-q', '--detach', self.base)
        event_path = Path(self.temp.name) / 'trusted-event.json'
        event_path.write_text(json.dumps(self.event), encoding='utf-8')
        lane_path = Path(self.temp.name) / 'lane-output'
        env = dict(GITHUB_EVENT_NAME='pull_request', GITHUB_REPOSITORY=self.repo['full_name'],
                   GITHUB_EVENT_PATH=str(event_path), GITHUB_SHA=self.merge,
                   MRIA_MERGE_SHA=self.merge, GITHUB_WORKFLOW_SHA=self.base,
                   GITHUB_OUTPUT=str(lane_path), GITHUB_TOKEN='fixture-only')
        def run(acceptance, status):
            def api(repository, path, **kw):
                self.assertEqual(repository, self.repo['full_name'])
                if path == 'pulls/83':
                    return self.live
                self.assertEqual(path, 'commits/' + self.head)
                if status == 'unavailable':
                    raise OSError('fixture 403')
                if status == 'unsigned':
                    return {'sha': self.head, 'commit': {'verification': {'verified': False, 'reason': 'unsigned'}}}
                return self.read_commit(self.head)
            out = io.StringIO()
            with patch.dict(os.environ, env), patch.object(g, 'ROOT', self.root), \
                    patch.object(g, 'REVIEWED_RICM_CONDITIONAL_RECORD_BLOBS', scope), \
                    patch.object(g, '_github_get', side_effect=api), contextlib.redirect_stdout(out):
                rc = g._run_documentation_shadow(acceptance=acceptance)
            return rc, json.loads(out.getvalue())
        for acceptance in (False, True):
            rc, result = run(acceptance, 'valid')
            self.assertEqual((rc, result['lane'], result['verified_commits']), (0, 'full', 1))
            for status in ('unsigned', 'unavailable'):
                rc, result = run(acceptance, status)
                self.assertEqual((rc, result['lane']), (1, 'blocked'))
            self.assertFalse(lane_path.exists())
        with patch.dict(os.environ, {'GITHUB_TOKEN': ''}):
            with self.assertRaises(ValueError):
                g._github_get(self.repo['full_name'], 'commits/' + self.head)

    def test_ricm_record_consumption_on_all_reachable_trusted_target_history(self):
        from unittest.mock import patch
        scope = self._ricm_record_fixture('exact')
        old_tree = self.git('rev-parse', self.base + '^{tree}')
        new_tree = self.git('rev-parse', self.head + '^{tree}')
        def local_commit(tree, *parents):
            parent_args = [word for parent in parents for word in ('-p', parent)]
            return self.git('commit-tree', tree, *parent_args, '-m', 'fixture history')
        def verify(target):
            fresh_head = local_commit(new_tree, target)
            trial = local_commit(new_tree, target, fresh_head)
            common, declared, applied = g._trial_merge_changes(self.root, target, fresh_head, trial)
            return g._matches_full_only_governance_entries(
                self.root, target, fresh_head, trial, common, declared, applied)
        with patch.object(g, 'REVIEWED_RICM_CONDITIONAL_RECORD_BLOBS', scope):
            # Previous admission is on target's first-parent chain and was
            # reverted; equal current old objects cannot make it reusable.
            reverted = local_commit(old_tree, self.merge)
            self.assertFalse(verify(reverted))
            # A non-destructive fast-forward with the consumed history
            # behind its second parent cannot undo the one-use protection.
            rewired = local_commit(old_tree, self.base, reverted)
            self.assertFalse(verify(rewired))
            # A complete exact group already reachable through a side
            # parent is conservatively non-reusable, even if omitted in
            # the resulting target tree. Source-only candidate is fine.
            unadopted = local_commit(old_tree, self.base, self.head)
            self.assertFalse(verify(unadopted))
            self.assertTrue(verify(self.base))

    def test_ricm_hidden_record_history_cannot_fall_back_to_ordinary_governance(self):
        from unittest.mock import patch
        scope = self._ricm_record_fixture('exact')
        # HEAD retains the complete source record; clear its worktree/index
        # back to the original bytes, then keep only an ordinary doc edit.
        self.git('read-tree', '--reset', '-u', self.base)
        self.write(self.DOC, '# 普通治理修订\n')
        self.commit()
        self.git('branch', '-f', 'main', self.base)
        self.bind()
        with patch.object(g, 'REVIEWED_RICM_CONDITIONAL_RECORD_BLOBS', scope):
            common, declared, applied = g._trial_merge_changes(
                self.root, self.base, self.head, self.merge)
            self.assertEqual(declared, {self.DOC})
            self.assertEqual(applied, {self.DOC})
            self.assertEqual(self.evaluate()['lane'], 'blocked')
            self.assertTrue(g._source_history_touches_ricm(self.root, common, self.head))
            for route in (('CORE/dev', 'governance/integration'), ('governance/integration', 'main')):
                self.assertEqual(self._run_ricm_full_cli(route), 1)

    def test_ricm_record_requires_actual_source_and_applied_paths_and_valid_signatures(self):
        from unittest.mock import patch
        scope = self._ricm_record_fixture('exact')
        with patch.object(g, 'REVIEWED_RICM_CONDITIONAL_RECORD_BLOBS', scope):
            self.assertEqual(self.evaluate(read_commit=lambda sha: {
                'sha': sha, 'commit': {'verification': {'verified': False, 'reason': 'unsigned'}}
            })['lane'], 'blocked')
            self.merge = self.git('commit-tree', self.base + '^{tree}', '-p', self.base,
                                  '-p', self.head, '-m', 'fixture omitted source changes')
            self.live['merge_commit_sha'] = self.merge
            self.assertEqual(self.evaluate()['lane'], 'blocked')

    def test_ricm_record_deviation_history_and_second_use_rejected(self):
        from unittest.mock import patch
        for variant in ('missing', 'mixed', 'wrong-blob', 'reverted-frozen', 'reverted-record',
                        'changed-mode', 'already-used'):
            with self.subTest(variant=variant):
                fixture = GovernanceDocumentationGateTest()
                fixture.setUp()
                self.addCleanup(fixture.doCleanups)
                scope = fixture._ricm_record_fixture(variant)
                with patch.object(g, 'REVIEWED_RICM_CONDITIONAL_RECORD_BLOBS', scope, create=True):
                    self.assertEqual(fixture.evaluate()['lane'], 'blocked')
                    fixture.git('switch', '-q', 'main')
                    with patch.dict('os.environ', {'GITHUB_SHA': fixture.merge}):
                        self.assertFalse(g._verified_full_only_entry_merge(fixture.root, fixture.event, scope))

    def _prospective_record_fixture(self, variant):
        paths = ('governance/proposals.md', 'governance/governance_registry.json')
        initial = {paths[0]: '# Historical\n', paths[1]: '{"proposals": []}\n'}
        revised = {paths[0]: '# Historical\n\nCandidate, not started\n',
                   paths[1]: '{"proposals": [], "prospective_proposals": []}\n'}
        for path, value in initial.items():
            self.write(path, value)
        self.base = self.commit()
        self.git('branch', '-f', 'main', self.base)
        for path, value in revised.items():
            self.write(path, value)
        scope = {path: (self.git('rev-parse', self.base + ':' + path),
                        self.git('hash-object', path)) for path in paths}
        if variant == 'extra':
            self.write(self.DOC, '# unrelated\n')
        elif variant == 'missing':
            self.write(paths[1], initial[paths[1]])
        elif variant == 'wrong-blob':
            self.write(paths[1], '{"status": "approved"}\n')
        elif variant == 'replay':
            self.commit()
            for path, value in initial.items():
                self.write(path, value)
            self.base = self.commit()
            self.git('branch', '-f', 'main', self.base)
            for path, value in revised.items():
                self.write(path, value)
        elif variant == 'hidden':
            self.commit()
            for path, value in initial.items():
                self.write(path, value)
            self.write(self.DOC, '# ordinary\n')
        elif variant == 'reverted':
            self.commit()
            self.write(paths[0], initial[paths[0]])
            self.commit()
            self.write(paths[0], revised[paths[0]])
        self.commit()
        self.bind()
        return scope

    def test_prospective_record_exact_signed_full_only(self):
        from unittest.mock import patch
        scope = self._prospective_record_fixture('exact')
        with patch.object(g, 'REVIEWED_PROSPECTIVE_RECORD_BLOBS', scope):
            ok = self.evaluate()
            self.assertEqual((ok['lane'], ok['verified_commits']), ('full', 1), ok)
            self.assertEqual(self.evaluate(read_commit=lambda sha: {
                'sha': sha, 'commit': {'verification': {'verified': False, 'reason': 'unsigned'}}
            })['lane'], 'blocked')
            self.assertEqual(self._run_ricm_full_cli(('CORE/dev', 'governance/integration')), 1)
            self.assertEqual(self._run_ricm_full_cli(('governance/integration', 'main')), 0)
            self.event['pull_request']['draft'] = True
            self.assertEqual(self._run_ricm_full_cli(('governance/integration', 'main')), 1)

    def test_prospective_revision_requires_trusted_signed_full_gate(self):
        paths = ('governance/proposals.md','governance/governance_registry.json')
        first = {'id':'R-JR02-001','version':'v0.3','status':'candidate'}
        revision = {'id':'R-JR02-001','version':'v0.4','status':'candidate',
                    'activation_status':'not_started','candidate_commit':None}
        initial = {paths[0]:'# Historical\n',paths[1]:'{"proposals":[]}'}
        registered = {paths[0]:'# Historical\nOld candidate\n',
                      paths[1]:json.dumps({'proposals':[],'prospective_proposals':[first]})}
        revised = {paths[0]:'# Historical\nOld and new candidates\n',
                   paths[1]:json.dumps({'proposals':[],'prospective_proposals':[first,revision]})}
        for path,value in initial.items():
            self.write(path,value)
        first_base = self.commit()
        for path,value in registered.items():
            self.write(path,value)
        self.base = self.commit()
        self.git('branch','-f','main',self.base)
        original_scope = {path:(self.git('rev-parse',first_base+':'+path),
                               self.git('rev-parse',self.base+':'+path)) for path in paths}
        for path,value in revised.items():
            self.write(path,value)
        revision_scope = {path:(self.git('rev-parse',self.base+':'+path),
                               self.git('hash-object',path)) for path in paths}
        self.commit()
        self.bind()
        with patch.object(g,'REVIEWED_PROSPECTIVE_RECORD_BLOBS',original_scope), patch.object(
                g,'REVIEWED_PROSPECTIVE_REVISION_BLOBS',revision_scope), patch.object(
                g,'REVIEWED_PROSPECTIVE_REVISION_VERSIONS',(('R-JR02-001','v0.4'),)), patch.object(g,'JIRRM_CUTOVER_ANCHOR',self.base):
            accepted = self.evaluate()
            self.assertEqual((accepted['lane'],accepted['verified_commits']),('full',1),accepted)
            self.assertEqual(self.evaluate(read_commit=lambda sha:{
                'sha':sha,'commit':{'verification':{'verified':False,'reason':'unsigned'}}
            })['lane'],'blocked')
            self.assertEqual(self._run_ricm_full_cli(('CORE/dev','governance/integration')),1)
            self.assertEqual(self._run_ricm_full_cli(('governance/integration','main')),0)
            with patch.object(g,'JIRRM_CUTOVER_ANCHOR',None):
                self.assertEqual(self._run_ricm_full_cli(('governance/integration','main')),1)
            self.event['pull_request']['draft']=True
            self.assertEqual(self._run_ricm_full_cli(('governance/integration','main')),1)

    def test_prospective_record_bad_tree_history_refused(self):
        from unittest.mock import patch
        for variant in ('extra', 'missing', 'wrong-blob', 'replay', 'hidden', 'reverted'):
            with self.subTest(variant=variant):
                fixture = GovernanceDocumentationGateTest()
                fixture.setUp()
                self.addCleanup(fixture.doCleanups)
                scope = fixture._prospective_record_fixture(variant)
                with patch.object(g, 'REVIEWED_PROSPECTIVE_RECORD_BLOBS', scope):
                    self.assertEqual(fixture.evaluate()['lane'], 'blocked')
                    self.assertEqual(fixture._run_ricm_full_cli(('governance/integration', 'main')), 1)

    def test_prospective_registry_field_source_history_and_applied_merge(self):
        from unittest.mock import patch
        path = 'governance/governance_registry.json'
        for variant in ('add', 'modify', 'delete', 'hidden', 'ordinary', 'duplicate-key'):
            with self.subTest(variant=variant):
                fixture = GovernanceDocumentationGateTest()
                fixture.setUp()
                self.addCleanup(fixture.doCleanups)
                original = {'proposals': []}
                if variant in ('modify', 'delete', 'ordinary'):
                    original['prospective_proposals'] = [{'id': 'candidate'}]
                fixture.write(path, json.dumps(original))
                fixture.base = fixture.commit()
                fixture.git('branch', '-f', 'main', fixture.base)
                changed = dict(original)
                if variant == 'ordinary':
                    changed['proposals'] = [{'id': 'historical'}]
                elif variant == 'delete':
                    changed.pop('prospective_proposals')
                else:
                    changed['prospective_proposals'] = [{'id': 'new'}]
                fixture.write(path, json.dumps(changed) if variant != 'duplicate-key'
                              else '{"proposals": [], "prospective_proposals": [], "prospective_proposals": []}')
                if variant == 'hidden':
                    fixture.commit()
                    fixture.write(path, json.dumps(original))
                    fixture.write(fixture.DOC, '# ordinary\n')
                fixture.commit()
                fixture.bind()
                self.assertEqual(fixture.evaluate()['lane'], 'full' if variant == 'ordinary' else 'blocked')
                self.assertEqual(fixture._run_ricm_full_cli(('governance/integration', 'main')),
                                 0 if variant == 'ordinary' else 1)

    def test_prospective_record_is_not_a_generic_governance_path(self):
        paths = set(g.REVIEWED_PROSPECTIVE_RECORD_BLOBS)
        route = dict(pr=999, state='open', same_repository=True)
        self.assertFalse(g.valid_branch_path('governance/integration', 'main', changed=paths, **route))
        self.assertFalse(g.valid_branch_path('governance/integration', 'main',
                                            changed=paths | {self.DOC}, reviewed_entries_verified=True, **route))
        self.assertFalse(g.valid_branch_path('ci/prospective', 'main',
                                            changed=paths, reviewed_entries_verified=True, **route))
        self.assertTrue(g.valid_branch_path('governance/integration', 'main',
                                           changed=paths, reviewed_entries_verified=True, **route))

    def test_contributing_alone_keeps_already_admitted_documentation_path(self):
        self.write('CONTRIBUTING.md', '# 贡献指南\n\n公开文档。\n')
        self.commit()
        self.bind()
        self.assertEqual(self.evaluate()['lane'], 'documentation')

    def test_unregistered_mailmap_mixed_with_documentation_blocks(self):
        self.write(self.DOC, '# 不相关治理\n')
        self.write('.mailmap', 'Fixture <fixture@example.invalid> Legacy <legacy@example.invalid>\n')
        self.commit()
        self.bind()
        self.assertEqual(self.evaluate()['lane'], 'blocked')

    def test_research_validation_strategy_document_is_exact_and_gate_eligible(self):
        doc = 'docs/governance/research-validation.md'
        self.write(doc, '# 科学验证战略\n\n## 1. 职责\n\n[研发治理](development.md)\n')
        self.commit()
        self.bind()
        actual = self.evaluate()
        self.assertEqual((actual['lane'], actual['files']), ('documentation', [doc]))

    def test_documentation_index_exact_pure_change_uses_documentation_lane(self):
        doc = g.DOCUMENTATION_INDEX
        self.write(doc, '# M-RIA 文档总索引\n\n## 1. 治理\n\n[研发治理](governance.md#1-通则)\n')
        self.commit()
        self.bind()
        result = self.evaluate()
        self.assertEqual((result['lane'], result['files']), ('documentation', [doc]), result)
        self.assertEqual(result['frozen_paths'], 1)
        self.assertEqual(result['verified_commits'], 1)
        self.event['pull_request']['head']['ref'] = 'governance/other'
        self.assertEqual(self.evaluate()['lane'], 'full')

    def test_documentation_index_lookalike_does_not_enter_documentation_lane(self):
        self.write('docs/README-draft.md', '# 未登记索引\n')
        self.commit()
        self.bind()
        self.assertEqual(self.evaluate()['lane'], 'full')

    def test_documentation_index_mixed_with_governance_code_keeps_full_gate(self):
        self.write(g.DOCUMENTATION_INDEX, '# 文档总索引\n')
        self.write('engineering/governance_check.py', '# fixture rule change\n')
        self.commit()
        self.bind()
        self.assertEqual(self.evaluate()['lane'], 'full')

    def test_documentation_index_missing_link_blocks(self):
        self.write(g.DOCUMENTATION_INDEX, '# 文档总索引\n\n[缺失文件](missing.md)\n')
        self.commit()
        self.bind()
        self.assertEqual(self.evaluate()['lane'], 'blocked')

    def test_documentation_index_with_frozen_change_cannot_use_documentation_lane(self):
        self.write(g.DOCUMENTATION_INDEX, '# 文档总索引\n')
        self.write(self.FROZEN, '# altered frozen material\n')
        self.commit()
        self.bind()
        self.assertNotEqual(self.evaluate()['lane'], 'documentation')

    def test_research_validation_lookalike_is_not_gate_eligible(self):
        self.write('docs/governance/research-validation-draft.md', '# 草稿\n')
        self.commit()
        self.bind()
        self.assertEqual(self.evaluate()['lane'], 'full')

    def test_new_governance_documents_must_be_same_plain_source_and_merge_objects(self):
        from unittest.mock import patch
        path = 'docs/governance/mae.md'
        plain = ('100644', 'blob', 'a' * 40)
        trees = {'common': {}, 'base': {}, 'head': {path: plain}, 'merge': {path: plain}}
        def result():
            with patch.object(g, '_gate_tree', side_effect=lambda root, sha: trees[sha]):
                return g._new_governance_documents_match(
                    self.root, 'base', 'head', 'merge', 'common', {path}, {path})
        self.assertTrue(result())
        trees['base'][path] = plain
        with patch.object(g, '_gate_tree', side_effect=lambda root, sha: trees[sha]):
            self.assertTrue(g._new_governance_documents_match(
                self.root, 'base', 'head', 'merge', 'common', {path}, set()))
            self.assertFalse(g._new_governance_documents_match(
                self.root, 'base', 'head', 'merge', 'common', set(), {path}))
        trees['base'].pop(path)
        for item in (('120000', 'blob', 'a' * 40), ('160000', 'commit', 'a' * 40),
                     ('100755', 'blob', 'a' * 40), ('100644', 'blob', 'b' * 40)):
            with self.subTest(item=item):
                trees['merge'][path] = item
                self.assertFalse(result())
        trees['merge'][path] = plain
        for path_tree in ('common', 'base'):
            trees[path_tree][path] = ('120000', 'blob', 'a' * 40)
            self.assertFalse(result())
            trees[path_tree].pop(path)
        trees['head'].pop(path)
        self.assertFalse(result())

    def test_agents_identity_trusted_gate_requires_exact_blob_and_verified_signature(self):
        from unittest.mock import patch
        doc = 'AGENTS.md'
        self.write(doc, '# Synthetic agent identity instructions\n')
        self.commit()
        scope = {doc: (None, self.git('rev-parse', 'HEAD:' + doc))}
        self.bind()
        with patch.object(g, 'REVIEWED_AGENTS_IDENTITY_BLOBS', scope):
            result = self.evaluate()
            self.assertEqual((result['lane'], result['verified_commits']), ('full', 1), result)
            self.assertEqual(self.evaluate(read_commit=lambda sha: {
                'sha': sha, 'commit': {'verification': {'verified': False, 'reason': 'unsigned'}}
            })['lane'], 'blocked')
            self.assertEqual(self.evaluate(read_commit=None)['lane'], 'blocked')
            self.git('checkout', '-q', '--detach', self.merge)
            with patch.dict('os.environ', {'GITHUB_SHA': self.merge}):
                self.assertTrue(g._verified_full_only_entry_merge(self.root, self.event, [doc]))
                self.event['pull_request']['draft'] = True
                self.assertFalse(g._verified_full_only_entry_merge(self.root, self.event, [doc]))
                self.event['pull_request']['draft'] = False
        with patch.object(g, 'REVIEWED_AGENTS_IDENTITY_BLOBS', {doc: (None, 'a' * 40)}):
            self.assertEqual(self.evaluate()['lane'], 'blocked')

    def test_agents_identity_rejects_nonplain_extra_parent_and_withdrawn_history(self):
        from unittest.mock import patch
        doc = 'AGENTS.md'
        for variant in ('mode', 'extra', 'multi', 'withdrawn'):
            with self.subTest(variant=variant):
                fixture = GovernanceDocumentationGateTest()
                fixture.setUp()
                self.addCleanup(fixture.doCleanups)
                fixture.write(doc, '# Synthetic agent instructions\n')
                fixture.commit()
                scope = {doc: (None, fixture.git('rev-parse', 'HEAD:' + doc))}
                if variant == 'mode':
                    fixture.git('config', 'core.filemode', 'false')
                    fixture.git('update-index', '--chmod=+x', doc)
                    fixture.git('commit', '-qm', 'fixture mode')
                elif variant == 'extra':
                    fixture.write(fixture.FROZEN, '# Unapproved frozen change\n')
                    fixture.commit()
                elif variant == 'multi':
                    fixture.git('commit', '--allow-empty', '-qm', 'fixture extra commit')
                else:
                    fixture.git('rm', doc)
                    fixture.write(fixture.DOC, '# Ordinary doc change after withdrawal\n')
                    fixture.commit()
                fixture.bind()
                with patch.object(g, 'REVIEWED_AGENTS_IDENTITY_BLOBS', scope):
                    self.assertEqual(fixture.evaluate()['lane'], 'blocked')
                    if variant == 'withdrawn':
                        common, _, _ = g._trial_merge_changes(fixture.root, fixture.base, fixture.head, fixture.merge)
                        self.assertTrue(g._source_history_touches_paths(
                            fixture.root, common, fixture.head, scope))

    def test_agents_identity_consumed_history_cannot_reopen_after_removal(self):
        from unittest.mock import patch
        doc = 'AGENTS.md'
        self.write(doc, '# Synthetic agent identity instructions\n')
        self.commit()
        scope = {doc: (None, self.git('rev-parse', 'HEAD:' + doc))}
        self.bind()
        old_tree = self.git('rev-parse', self.base + '^{tree}')
        new_tree = self.git('rev-parse', self.head + '^{tree}')
        def commit(tree, *parents):
            return self.git('commit-tree', tree, *[word for parent in parents for word in ('-p', parent)],
                            '-m', 'fixture history')
        def verify(target):
            head = commit(new_tree, target)
            trial = commit(new_tree, target, head)
            common, declared, applied = g._trial_merge_changes(self.root, target, head, trial)
            return g._matches_full_only_governance_entries(
                self.root, target, head, trial, common, declared, applied)
        with patch.object(g, 'REVIEWED_AGENTS_IDENTITY_BLOBS', scope):
            self.assertTrue(verify(self.base))
            removed = commit(old_tree, self.merge)
            self.assertFalse(verify(removed))
            self.assertFalse(verify(commit(old_tree, self.base, self.merge)))

    def test_new_governance_actual_nonplain_document_blocks_instead_of_falling_back(self):
        doc = 'docs/governance/research-validation.md'
        self.write(doc, '# 新规划\n')
        self.git('config', 'core.filemode', 'false')
        self.git('add', doc)
        self.git('update-index', '--chmod=+x', doc)
        self.git('commit', '-qm', 'fixture nonplain document')
        self.bind()
        self.assertEqual(self.evaluate()['lane'], 'blocked')

    def test_new_governance_documents_reject_reverted_frozen_or_nonplain_history(self):
        for bad in ('frozen', 'mode'):
            with self.subTest(bad=bad):
                fixture = GovernanceDocumentationGateTest()
                fixture.setUp()
                self.addCleanup(fixture.doCleanups)
                doc = 'docs/governance/mae.md'
                if bad == 'frozen':
                    fixture.write(fixture.FROZEN, '# 暂改冻结\n')
                    fixture.commit()
                    fixture.write(fixture.FROZEN, '# Frozen\n')
                    fixture.write(doc, '# 新规划\n')
                else:
                    fixture.write(doc, '# 新规划\n')
                    fixture.git('config', 'core.filemode', 'false')
                    fixture.git('add', doc)
                    fixture.git('update-index', '--chmod=+x', doc)
                    fixture.git('commit', '-qm', 'historical nonplain fixture')
                    fixture.git('update-index', '--chmod=-x', doc)
                fixture.commit()
                fixture.bind()
                self.assertEqual(fixture.evaluate()['lane'], 'blocked')

    def test_research_validation_real_trial_merge_scope_and_modes(self):
        from unittest.mock import patch
        path = 'engineering/research_validation/fixture.py'
        self.write(path, '# local synthetic fixture\n')
        self.commit()
        self.bind()
        self.event['pull_request']['head']['ref'] = 'research-validation/task'
        self.event['pull_request']['base']['ref'] = 'research-validation/dev'
        self.git('switch', '-q', 'main')
        with patch.dict('os.environ', {'GITHUB_SHA': self.merge}):
            self.assertEqual(g._research_validation_pr_paths(self.root, self.event), [path])
        with patch.dict('os.environ', {'GITHUB_SHA': self.head}):
            with self.assertRaises(ValueError):
                g._research_validation_pr_paths(self.root, self.event)
        self.event['pull_request']['head']['ref'] = 'research-validation/dev'
        self.event['pull_request']['base']['ref'] = 'release/v0.0.4'
        with patch.dict('os.environ', {'GITHUB_SHA': self.merge}):
            self.assertEqual(g._research_validation_pr_paths(self.root, self.event), [path])

    def test_research_validation_actual_rename_from_unapproved_path_is_rejected(self):
        from unittest.mock import patch
        self.write('engineering/unrelated.py', '# unrelated\n')
        self.base = self.commit()
        self.git('branch', '-f', 'main', self.base)
        target = 'engineering/research_validation'
        (self.root / target).mkdir(parents=True)
        self.git('mv', 'engineering/unrelated.py', target + '/fixture.py')
        self.commit()
        self.bind()
        self.event['pull_request']['head']['ref'] = 'research-validation/task'
        self.event['pull_request']['base']['ref'] = 'research-validation/dev'
        self.git('switch', '-q', 'main')
        with patch.dict('os.environ', {'GITHUB_SHA': self.merge}):
            self.assertEqual(g._research_validation_pr_paths(self.root, self.event), [])
        self.event['pull_request']['head']['ref'] = 'main'
        with patch.dict('os.environ', {'GITHUB_SHA': self.merge}):
            self.assertEqual(g._research_validation_pr_paths(self.root, self.event),
                             [target + '/fixture.py', 'engineering/unrelated.py'])

    def test_research_validation_shared_baseline_and_reverted_forbidden_history(self):
        from unittest.mock import patch
        for forbidden_history in (False, True):
            with self.subTest(forbidden_history=forbidden_history):
                fixture = GovernanceDocumentationGateTest()
                fixture.setUp()
                self.addCleanup(fixture.doCleanups)
                # Both sides already share this approved public baseline.
                fixture.write('docs/already-approved.md', '# 已有公共基线\n')
                fixture.base = fixture.commit()
                fixture.git('branch', '-f', 'main', fixture.base)
                if forbidden_history:
                    fixture.write(fixture.FROZEN, '# 暂改冻结\n')
                    fixture.commit()
                    fixture.write(fixture.FROZEN, '# Frozen\n')
                path = 'engineering/research_validation/runner.py'
                fixture.write(path, '# synthetic runner\n')
                fixture.commit()
                fixture.bind()
                fixture.event['pull_request']['head']['ref'] = 'research-validation/task'
                fixture.event['pull_request']['base']['ref'] = 'research-validation/dev'
                fixture.git('switch', '-q', 'main')
                with patch.dict('os.environ', {'GITHUB_SHA': fixture.merge}):
                    self.assertEqual(g._research_validation_pr_paths(fixture.root, fixture.event),
                                     [] if forbidden_history else [path])
                fixture.event['pull_request']['head']['ref'] = 'research-validation/dev'
                fixture.event['pull_request']['base']['ref'] = 'release/v0.0.4'
                with patch.dict('os.environ', {'GITHUB_SHA': fixture.merge}):
                    self.assertEqual(g._research_validation_pr_paths(fixture.root, fixture.event),
                                     [] if forbidden_history else [path])

    def _main_validation_sync_fixture(self):
        self.write('docs/approved.md', '# 原始批准资料\n')
        self.write('docs/retired.md', '# 可删除资料\n')
        self.write('docs/unchanged.md', '# 不相关资料\n')
        self.base = self.commit()
        self.git('branch', '-f', 'main', self.base)
        self.write('docs/approved.md', '# 已批准源修订\n')
        self.write('docs/added.md', '# 已批准新增资料\n')
        self.git('rm', 'docs/retired.md')
        self.commit()
        self.bind()
        self.event['pull_request']['head']['ref'] = 'main'
        self.event['pull_request']['base']['ref'] = 'research-validation/dev'
        self.git('switch', '-q', 'main')

    def test_research_validation_main_sync_uses_exact_source_objects_and_deletions(self):
        from unittest.mock import patch
        self._main_validation_sync_fixture()
        with patch.dict('os.environ', {'GITHUB_SHA': self.merge}):
            self.assertEqual(g._research_validation_pr_paths(self.root, self.event),
                             ['docs/added.md', 'docs/approved.md', 'docs/retired.md'])

    def test_research_validation_main_sync_rejects_fabricated_trial_merge_tree(self):
        from unittest.mock import patch
        for variant in ('undeclared-science', 'changed-blob', 'changed-mode', 'fabricated-deletion',
                        'undeclared-deletion', 'ignore-approved-deletion'):
            with self.subTest(variant=variant):
                fixture = GovernanceDocumentationGateTest()
                fixture.setUp()
                self.addCleanup(fixture.doCleanups)
                fixture._main_validation_sync_fixture()
                if variant == 'undeclared-science':
                    fixture.write('standards/unapproved.md', '# 非源端科学规范\n')
                elif variant == 'changed-blob':
                    fixture.write('docs/approved.md', '# 未经源端批准的内容\n')
                elif variant == 'changed-mode':
                    fixture.git('config', 'core.filemode', 'false')
                    fixture.git('update-index', '--chmod=+x', 'docs/approved.md')
                elif variant == 'fabricated-deletion':
                    fixture.git('rm', 'docs/approved.md')
                elif variant == 'undeclared-deletion':
                    fixture.git('rm', 'docs/unchanged.md')
                elif variant == 'ignore-approved-deletion':
                    # Bringing back the exact old file is a legitimate omission
                    # of one source change (not an applied new object).
                    fixture.write('docs/retired.md', '# 可删除资料\n')
                # Commit the intermediate tree inside the fixture, then attach
                # the authentic PR parents to a deliberately altered tree, so
                # tests exercise the graph/object boundary rather than only paths.
                fixture.commit()
                tree = fixture.git('rev-parse', 'HEAD^{tree}')
                forged = fixture.git('commit-tree', tree, '-p', fixture.base, '-p', fixture.head,
                                     '-m', 'fabricated trial metadata fixture')
                fixture.git('switch', '-q', '--detach', forged)
                with patch.dict('os.environ', {'GITHUB_SHA': forged}):
                    got = g._research_validation_pr_paths(fixture.root, fixture.event)
                    if variant == 'ignore-approved-deletion':
                        self.assertEqual(got, ['docs/added.md', 'docs/approved.md', 'docs/retired.md'])
                    else:
                        self.assertEqual(got, [])

    def test_research_validation_refuses_symlink_or_gitlink_scope_even_inside_directory(self):
        from unittest.mock import patch
        path = 'engineering/research_validation/fixture'
        self.event = {'pull_request': {'head': {'ref': 'research-validation/task'},
                                       'base': {'ref': 'research-validation/dev'}}}
        proof = ('base', 'head', 'merge', 'common', {path}, {path})
        for mode, kind in (('120000', 'blob'), ('160000', 'commit')):
            with self.subTest(mode=mode), patch.object(g, '_checked_out_pr_changes', return_value=proof), \
                    patch.object(g, '_gate_tree', return_value={path: (mode, kind, 'a' * 40)}):
                self.assertEqual(g._research_validation_pr_paths(self.root, self.event), [])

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


class ProspectiveProposalVersionMappingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.ident = 'R-JR02-001'
        self.legacy, self.canonical = g._proposal_roots(self.ident, 'JR')
        self.body = b'# Prospective proposal only\n'
        self.old = {'id': self.ident, 'series': 'JR', 'status': 'in_research',
                    'versions': ['v0.1', 'v0.2'], 'version': 'v0.2',
                    'path': (self.legacy/'v0.2').as_posix()}
        for v in self.old['versions']:
            self.write(self.legacy/v/'proposal.md', b'# Historical document')
        self.candidate = {'id': self.ident, 'series': 'JR', 'version': 'v0.3',
                          'path': (self.canonical/'v0.3').as_posix(),
                          'status': 'candidate', 'activation_status': 'not_started',
                          'previous_versions': [{'version': v, 'path': (self.legacy/v).as_posix()}
                                                for v in self.old['versions']],
                          'governance_decision': 'RES-001.01', 'target_branch': 'JIRRM/dev',
                          'candidate_commit': None, 'proposal_sha256': hashlib.sha256(self.body).hexdigest()}
        self.data = {'proposals': [self.old], 'prospective_proposals': [self.candidate]}
        self.write_table('| R-JR02-001 | JR | v0.1、v0.2 | 研究中 |\n')
        self.write(self.canonical/'v0.3/proposal.md', self.body)

    def write(self, path, content):
        f = self.root/path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(content)

    def write_table(self, history):
        rows = [f"| `{r['id']} {r['version']}` | {r['target_branch']} | `{r['path']}/` | 候选，未启动 |"
                for r in self.data['prospective_proposals']]
        self.write(Path('governance/proposals.md'), (history + '\n## 前瞻候选版本登记\n'
                   + '\n'.join(rows) + '\n').encode())

    def errors(self):
        return g.check_new_proposals(self.data, self.root)

    def test_both_roots_preserve_distinct_versions(self):
        self.assertEqual(self.errors(), [])
        self.assertEqual(self.old['version'], 'v0.2')

    def test_main_preregistration_allows_unarchived_new_and_old_branch_only_versions(self):
        shutil.rmtree(self.root/self.canonical)
        shutil.rmtree(self.root/self.legacy/'v0.2')
        self.old.update(versions=['v0.1'], version='v0.1', path=(self.legacy/'v0.1').as_posix())
        self.write_table('| R-JR02-001 | JR | v0.1 | 研究中 |\n')
        self.assertEqual(self.errors(), [])

    def test_irrm_can_preregister_without_historical_main_row(self):
        self.data['proposals'] = []
        self.data['prospective_proposals'] = []
        shutil.rmtree(self.root/self.legacy)
        shutil.rmtree(self.root/self.canonical)
        self.write(Path('governance/proposals.md'), b'# No archived IRRM entry')
        old, new = g._proposal_roots('R-IRRM-001', 'IRRM')
        self.data['prospective_proposals'] = [dict(self.candidate, id='R-IRRM-001', series='IRRM',
            version='v0.2', path=(new/'v0.2').as_posix(), target_branch='IRRM/dev',
            previous_versions=[{'version':'v0.1','path':(old/'v0.1').as_posix()}])]
        self.write_table('# No archived IRRM entry\n')
        self.assertEqual(self.errors(), [])
        self.write(new/'v0.2/proposal.md', self.body)
        self.assertEqual(self.errors(), [])
        self.write(old/'v0.1/proposal.md', b'# This is not registered as archived')
        self.assertTrue(self.errors())

    def test_explicit_revision_preserves_predecessor_row_and_canonical_path(self):
        prior = copy.deepcopy(self.candidate)
        revised = copy.deepcopy(prior)
        revised.update(version='v0.4', path=(self.canonical/'v0.4').as_posix())
        revised['previous_versions'].append({'version':'v0.3','path':(self.canonical/'v0.3').as_posix()})
        new_body = b'# Review-only revision\n'
        revised['proposal_sha256'] = hashlib.sha256(new_body).hexdigest()
        self.data['prospective_proposals'].append(revised)
        self.write(self.canonical/'v0.4/proposal.md',new_body)
        history = '| R-JR02-001 | JR | v0.1、v0.2 | 研究中 |\n'
        self.write_table(history)
        self.assertEqual(self.errors(), [])
        self.assertEqual(self.data['prospective_proposals'][0], prior)
        self.data['prospective_proposals'].pop(0)
        self.write_table(history)
        self.assertTrue(self.errors())
        self.data['prospective_proposals'].insert(0,prior)
        self.write_table(history)
        revised['previous_versions'][-1]['path'] = (self.legacy/'v0.3').as_posix()
        self.assertTrue(self.errors())
        revised['previous_versions'][-1]['path'] = (self.canonical/'v0.3').as_posix()
        self.write(self.canonical/'v0.4/proposal.md',new_body+b'tamper')
        self.assertTrue(self.errors())

    def test_jr02_comprehensive_revision_retains_both_prior_candidates(self):
        v03 = copy.deepcopy(self.candidate)
        v04 = copy.deepcopy(v03)
        v04.update(version='v0.4',path=(self.canonical/'v0.4').as_posix())
        v04['previous_versions'].append({'version':'v0.3','path':(self.canonical/'v0.3').as_posix()})
        v05 = copy.deepcopy(v04)
        v05.update(version='v0.5',path=(self.canonical/'v0.5').as_posix())
        v05['previous_versions'].append({'version':'v0.4','path':(self.canonical/'v0.4').as_posix()})
        self.data['prospective_proposals']=[v03,v04,v05]
        for version in ('v0.4','v0.5'):
            self.write(self.canonical/version/'proposal.md',self.body)
        history='| R-JR02-001 | JR | v0.1、v0.2 | 研究中 |\n'
        self.write_table(history)
        self.assertEqual(self.errors(),[])
        self.data['prospective_proposals'].remove(v04)
        self.write_table(history)
        self.assertTrue(self.errors())
        self.data['prospective_proposals'].insert(1,v04)
        self.write_table(history)
        v05['previous_versions'].pop()
        self.assertTrue(self.errors())

    def test_explicit_ricm_revision_retains_canonical_prior(self):
        self.data['proposals'] = []
        self.data['prospective_proposals'] = []
        shutil.rmtree(self.root/self.legacy)
        shutil.rmtree(self.root/self.canonical)
        ident = 'R-RICM-001'
        legacy,canonical = g._proposal_roots(ident,'RICM')
        old = {'id':ident,'series':'RICM','status':'in_research',
               'versions':['v0.1','v0.2'],'version':'v0.2','path':(legacy/'v0.2').as_posix()}
        self.data['proposals'] = [old]
        for version in old['versions']:
            self.write(legacy/version/'proposal.md',b'# Historical')
        prior = dict(self.candidate,id=ident,series='RICM',target_branch='RICM/dev',
                     path=(canonical/'v0.3').as_posix(),
                     previous_versions=[{'version':v,'path':(legacy/v).as_posix()} for v in old['versions']])
        revised = copy.deepcopy(prior)
        revised.update(version='v0.4',path=(canonical/'v0.4').as_posix())
        revised['previous_versions'].append({'version':'v0.3','path':(canonical/'v0.3').as_posix()})
        self.data['prospective_proposals']=[prior,revised]
        self.write(canonical/'v0.3/proposal.md',self.body)
        self.write(canonical/'v0.4/proposal.md',self.body)
        history='| R-RICM-001 | RICM | v0.1、v0.2 | 研究中 |\n'
        self.write_table(history)
        self.assertEqual(self.errors(),[])
        self.data['prospective_proposals'].remove(prior)
        self.write_table(history)
        self.assertTrue(self.errors())

    def test_explicit_irrm_revision_retains_canonical_prior(self):
        self.data['proposals'] = []
        self.data['prospective_proposals'] = []
        shutil.rmtree(self.root/self.legacy)
        shutil.rmtree(self.root/self.canonical)
        ident = 'R-IRRM-001'
        legacy,canonical = g._proposal_roots(ident,'IRRM')
        old = {'id':ident,'series':'IRRM','status':'in_research',
               'versions':['v0.1'],'version':'v0.1','path':(legacy/'v0.1').as_posix()}
        self.data['proposals'] = [old]
        self.write(legacy/'v0.1/proposal.md',b'# Historical')
        prior = dict(self.candidate,id=ident,series='IRRM',target_branch='IRRM/dev',version='v0.2',
                     path=(canonical/'v0.2').as_posix(),
                     previous_versions=[{'version':'v0.1','path':(legacy/'v0.1').as_posix()}])
        revised = copy.deepcopy(prior)
        revised.update(version='v0.3',path=(canonical/'v0.3').as_posix())
        revised['previous_versions'].append({'version':'v0.2','path':(canonical/'v0.2').as_posix()})
        self.data['prospective_proposals']=[prior,revised]
        self.write(canonical/'v0.2/proposal.md',self.body)
        self.write(canonical/'v0.3/proposal.md',self.body)
        history='| R-IRRM-001 | IRRM | v0.1 | 研究中 |\n'
        self.write_table(history)
        self.assertEqual(self.errors(),[])
        self.data['prospective_proposals'].remove(prior)
        self.write_table(history)
        self.assertTrue(self.errors())

    def test_duplicate_same_version_across_both_roots(self):
        self.write(self.legacy/'v0.3/proposal.md', self.body)
        self.assertTrue(self.errors())

    def test_unregistered_version_and_modified_candidate(self):
        self.write(self.canonical/'v0.4/proposal.md', self.body)
        self.assertTrue(self.errors())
        shutil.rmtree(self.root/self.canonical/'v0.4')
        self.write(self.canonical/'v0.3/proposal.md', self.body+b'changed')
        self.assertTrue(self.errors())

    def test_invalid_status_path_commit_target_and_duplicate_row(self):
        for field, value in [('activation_status','approved'), ('status','in_research'),
                             ('candidate_commit','1'*40), ('target_branch','IRRM/dev'),
                             ('path',(self.legacy/'v0.3').as_posix()), ('series','IRRM'),
                             ('version','v0.2'), ('governance_decision','RES-unverified'),
                             ('proposal_sha256','not-a-hash')]:
            with self.subTest(field=field):
                before = self.candidate[field]
                self.candidate[field] = value
                self.assertTrue(self.errors())
                self.candidate[field] = before
        self.data['prospective_proposals'].append(copy.deepcopy(self.candidate))
        self.assertTrue(self.errors())

    def test_reference_only_does_not_allow_missing_registered_historical_file(self):
        shutil.rmtree(self.root/self.legacy/'v0.2')
        self.assertTrue(self.errors())

    def test_history_mapping_must_preserve_exact_registered_version(self):
        self.candidate['previous_versions'][0]['path'] = (self.canonical/'v0.1').as_posix()
        self.assertTrue(self.errors())

    def test_cannot_invent_previous_version_or_document_started_state(self):
        self.candidate['previous_versions'].append({'version':'v0.0','path':(self.legacy/'v0.0').as_posix()})
        self.assertTrue(self.errors())
        self.candidate['previous_versions'].pop()
        doc = self.root/'governance/proposals.md'
        doc.write_text(doc.read_text(encoding='utf-8').replace('候选，未启动','已启动'), encoding='utf-8')
        self.assertTrue(self.errors())

    def test_candidate_case_alias_is_not_unarchived(self):
        shutil.rmtree(self.root/self.canonical/'v0.3')
        self.write(self.canonical/'V0.3/proposal.md', self.body)
        self.assertTrue(self.errors())

    def test_candidate_symlink_is_not_archive(self):
        body = self.root/self.canonical/'v0.3/proposal.md'
        body.unlink()
        try:
            body.symlink_to(self.root/self.legacy/'v0.1/proposal.md')
        except (OSError, NotImplementedError):
            self.skipTest('host does not permit symlinks')
        self.assertTrue(self.errors())


class DirectoryMigrationPolicyTest(unittest.TestCase):
    def test_registry_one_authority_and_canonical_document(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = root/'engineering/governance_registry.json'
            new = root/'governance/governance_registry.json'
            old.parent.mkdir(); new.parent.mkdir()
            old.write_text('{}')
            self.assertEqual(g.load_registry(root), {})
            new.write_text('{}')
            with self.assertRaises(ValueError):
                g.load_registry(root)
            old.unlink()
            self.assertEqual(g.load_registry(root), {})
            try:
                old.symlink_to(new)
            except (OSError, NotImplementedError):
                pass  # Windows hosts without developer-mode symlink permission.
            else:
                with self.assertRaises(ValueError):
                    g.load_registry(root)
                old.unlink()
                old.symlink_to(root/'nonexistent')
                with self.assertRaises(ValueError):
                    g.load_registry(root)
                old.unlink()
            old.mkdir()
            with self.assertRaises(ValueError):
                g.load_registry(root)
            old.rmdir()
            self.assertEqual(g.governance_document(root, 'series.md'), root/'docs/governance/series.md')
            (new.parent/'series.md').write_text('# Canonical')
            self.assertEqual(g.governance_document(root, 'series.md'), new.parent/'series.md')

    def test_new_proposal_canonical_location_and_duplicate_legacy_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _copy_legacy_fixture(root)
            data = _legacy_fixture_registry()
            ident = 'R-G2-001'
            legacy = root/'modules/G2/research/proposals'/ident
            canonical = root/'research/G2/proposals'/ident
            self.assertEqual(g.proposal_root(ident, 'G2', root), legacy.relative_to(root))
            folder = canonical/'v0.1'
            folder.mkdir(parents=True)
            (folder/'proposal.md').write_text('# Proposal')
            self.assertEqual(g.proposal_root(ident, 'G2', root), canonical.relative_to(root))
            data['proposals'].append({'id': ident,'series':'G2','status':'candidate',
                'versions':['v0.1'],'version':'v0.1','path':folder.relative_to(root).as_posix()})
            with (root/'docs/governance/proposals.md').open('a',encoding='utf8') as out:
                out.write('\n| R-G2-001 | G2 | v0.1 | 候选 |\n')
            self.assertEqual(g.check_new_proposals(data, root), [])
            (legacy/'v0.1').mkdir(parents=True)
            self.assertTrue(any('未登记或目录归属错误' in e for e in g.check_new_proposals(data, root)))

    def test_digest_binds_same_path_mode_content_addition_deletion(self):
        old = {'a': ('100644','blob','1'*40), 'dir': ('040000','tree','2'*40)}
        new = {'b': ('100644','blob','1'*40), 'dir': ('040000','tree','3'*40)}
        expected = g.directory_migration_digest(old, new)
        self.assertEqual(expected, g.directory_migration_digest(
            {'a': old['a']}, {'b': new['b']}))
        for candidate in ({'b': ('100755','blob','1'*40)}, {'b': ('100644','blob','2'*40)},
                          {'b': new['b'], 'a': old['a']}, {'b': new['b'], 'c': new['b']}):
            self.assertNotEqual(expected, g.directory_migration_digest(old, candidate))

    def test_exact_migration_requires_same_repo_open_governance_route(self):
        proof = dict(pr=170, state='open', changed=['README.md', 'results/a'],
                     same_repository=True, directory_migration_verified=True)
        self.assertTrue(g.valid_branch_path('governance/integration','main', **proof))
        for route in [('CORE/dev','governance/integration'), ('ci/foo','main')]:
            self.assertFalse(g.valid_branch_path(*route, **proof))
        for extra in (dict(same_repository=False), dict(pr=True), dict(state='closed'),
                      dict(directory_migration_verified=False), dict(changed=[])):
            self.assertFalse(g.valid_branch_path('governance/integration','main', **(proof | extra)))

    def test_phase2_migrated_historical_proposal_and_exact_predecessor_roots(self):
        with tempfile.TemporaryDirectory(dir=g.ROOT) as tmp:
            root = Path(tmp)
            _copy_legacy_fixture(root)
            data = _legacy_fixture_registry()
            record = next(row for row in data['proposals'] if row['id'] == 'RP-007')
            old = root / 'proposals/RP-007'
            new = root / 'research/JIRRM/proposals/RP-007'
            new.parent.mkdir(parents=True)
            old.rename(new)
            record['path'] = 'research/JIRRM/proposals/RP-007/v0.3'
            self.assertEqual(g.check_registry(data, root), [])
            shutil.copytree(new, old)
            self.assertIn('历史提案权威目录重复: RP-007', g.check_registry(data, root))
            shutil.rmtree(old)
            for ident, owner in (('R-JR02-001', 'JR'), ('R-RICM-001', 'RICM')):
                proposal = next(row for row in data['proposals'] if row['id'] == ident)
                legacy, canonical = g._proposal_roots(ident, owner)
                (root/canonical).parent.mkdir(parents=True, exist_ok=True)
                (root/legacy).rename(root/canonical)
                proposal['path'] = (canonical/'v0.1').as_posix()
                for candidate in data['prospective_proposals']:
                    if candidate['id'] == ident:
                        for predecessor in candidate['previous_versions']:
                            if predecessor['version'] == 'v0.1':
                                predecessor['path'] = (canonical/'v0.1').as_posix()
            self.assertEqual(g.check_new_proposals(data, root), [])
            # Wrong historical root, or promoting an unarchived historical
            # predecessor to the new authority, is not an exact migration.
            candidate = next(row for row in data['prospective_proposals'] if row['id'] == 'R-JR02-001')
            present, absent = candidate['previous_versions']
            present['path'] = g._proposal_roots('R-JR02-001','JR')[0].joinpath('v0.1').as_posix()
            self.assertTrue(any('前瞻候选历史映射无效' in e for e in g.check_new_proposals(data, root)))
            present['path'] = g._proposal_roots('R-JR02-001','JR')[1].joinpath('v0.1').as_posix()
            absent['path'] = g._proposal_roots('R-JR02-001','JR')[1].joinpath('v0.2').as_posix()
            self.assertTrue(any('前瞻候选历史映射无效' in e for e in g.check_new_proposals(data, root)))

    def test_phase2_uses_separately_pinned_proof_and_never_activates_empty_placeholder(self):
        first, first_delta, second, second_delta = '1'*40, '2'*64, '3'*40, '4'*64
        args = ('root', 'base', 'head', 'merge', 'common', {'x'}, {'x'})
        with patch.object(g, 'DIRECTORY_MIGRATION_ANCHOR', first), \
             patch.object(g, 'DIRECTORY_MIGRATION_DELTA', first_delta), \
             patch.object(g, 'DIRECTORY_MIGRATION_PHASE2_ANCHOR', second), \
             patch.object(g, 'DIRECTORY_MIGRATION_PHASE2_DELTA', second_delta), \
             patch.object(g, 'DIRECTORY_MIGRATION_PHASE3_DELTA', ''), \
             patch.object(g, 'DIRECTORY_MIGRATION_PHASE3_REPAIR_DELTA', ''), \
             patch.object(g, '_directory_migration_matches', side_effect=lambda *a, **kw: kw == {'anchor': second, 'digest': second_delta}) as proof:
            self.assertTrue(g._directory_migration_admitted(*args))
            self.assertEqual(proof.call_count, 2)
            self.assertTrue(g._directory_migration_policy_parent('base', ['base', second, 'policy']))
            self.assertTrue(g._directory_migration_policy_parent('base', ['base', first, 'old-policy']))
            self.assertFalse(g._directory_migration_policy_parent('base', ['base', '0'*40, 'policy']))
            self.assertFalse(g._directory_migration_policy_parent('base', ['base', second]))
        with patch.object(g, 'DIRECTORY_MIGRATION_ANCHOR', ''), \
             patch.object(g, 'DIRECTORY_MIGRATION_DELTA', ''), \
             patch.object(g, 'DIRECTORY_MIGRATION_PHASE2_ANCHOR', ''), \
             patch.object(g, 'DIRECTORY_MIGRATION_PHASE2_DELTA', ''), \
             patch.object(g, 'DIRECTORY_MIGRATION_PHASE3_DELTA', ''), \
             patch.object(g, 'DIRECTORY_MIGRATION_PHASE3_REPAIR_DELTA', ''):
            self.assertFalse(g._directory_migration_admitted(*args))
            self.assertFalse(g._directory_migration_policy_parent('base', ['base', '', 'policy']))

    def test_exact_anchored_proof_pins_full_tree_and_rejects_replay(self):
        from engineering.baseline_anchor import SOURCE
        anchor, policy, base, head, merge = (str(i)*40 for i in range(1,6))
        frozen = {f'research/frozen-{i}': ('100644','blob', 'a'*40) for i in range(331)}
        entry = ('100644','blob','b'*40)
        old = dict(frozen, **{'engineering/baseline_registry.json': entry,
                             'docs/governance.md': entry})
        old.update({p: entry for p in g.DIRECTORY_MIGRATION_POLICY_FILES})
        base_tree = old | {p: ('100644','blob','c'*40) for p in g.DIRECTORY_MIGRATION_POLICY_FILES}
        candidate = base_tree | {'results/a': entry}
        scope = {'results/a'}
        trees = {SOURCE: frozen, anchor: old, base: base_tree, head: candidate, merge: candidate}
        parent_rows = {base: [base,anchor,policy], policy: [policy,anchor], head: [head,base]}
        digest = g.directory_migration_digest(base_tree,candidate)
        def run(**kw):
            args = dict(anchor=anchor, digest=digest)
            args.update(kw)
            with patch.object(g, '_gate_tree', side_effect=lambda root, sha: trees[sha]), \
                 patch.object(g, '_gate_git', side_effect=lambda root,*args: (' '.join(parent_rows[args[-1]])+'\n').encode()):
                return g._directory_migration_matches(None,base,head,merge,base,scope,scope,**args)
        self.assertTrue(run())
        self.assertFalse(run(digest='0'*64))
        self.assertFalse(run(anchor='0'*40))
        parent_rows[head] = [head,base,anchor]
        self.assertFalse(run())
        parent_rows[head] = [head,base]
        # Exact pinned content cannot be accepted with different merge application.
        trees[merge] = candidate | {'extra.txt': entry}
        self.assertFalse(run())
        trees[merge] = candidate
        trees[merge] = trees[head] = candidate | {'research/frozen-0': entry}
        self.assertFalse(run(digest=g.directory_migration_digest(base_tree,trees[merge])))
        trees[merge] = trees[head] = candidate
        parent_rows[base] = [base,anchor]
        self.assertFalse(run())



class Stage3DirectoryMigrationPolicyTest(unittest.TestCase):
    def setUp(self):
        from engineering.baseline_anchor import SOURCE
        self.source = SOURCE
        self.anchor = '1'*40
        self.policy = '2'*40
        self.base = '3'*40
        self.head = '4'*40
        self.merge = '5'*40
        self.frozen = {f'proposals/RP-001/frozen-{i}.md': ('100644','blob', f'{i+100:040x}')
                       for i in range(331)}
        self.entries = [
            {'old_path': p, 'new_path': 'research/IRRM/'+p,
             'mode': obj[0], 'git_blob': obj[2], 'sha256': hashlib.sha256(p.encode()).hexdigest()}
            for p,obj in self.frozen.items()]
        self.raw = json.dumps({'schema': 'm-ria-frozen-path-migration-1',
                               'source_commit': self.source,
                               'pre_migration_main': self.anchor,
                               'entries': self.entries}).encode('utf8')
        self.registry_raw = json.dumps({'source_commit': self.source, 'entries': [
            {'path': row['old_path'], 'sha256': row['sha256']} for row in self.entries]}).encode()
        self.roots = {p: ('040000','tree','a'*40) for p in g.STAGE3_ROOTS}
        registry = {'engineering/baseline_registry.json': ('100644','blob','b'*40)}
        self.before = self.frozen | registry | {
            p: ('100644','blob','c'*40) for p in g.DIRECTORY_MIGRATION_POLICY_FILES
        }
        self.old = self.before | {p: ('100644','blob','d'*40)
                                  for p in g.DIRECTORY_MIGRATION_POLICY_FILES}
        self.after = self.roots | registry | {
            p: self.before[p] for p in g.DIRECTORY_MIGRATION_POLICY_FILES
        } | {r['new_path']: self.frozen[r['old_path']] for r in self.entries} | {
            g.STAGE3_MAP: ('100644','blob','e'*40)
        }
        self.trees = {self.source: self.frozen, self.anchor: self.old,
                      self.base: self.before,self.head: self.after,self.merge: self.after}
        self.parents = {self.base: [self.base,self.anchor,self.policy],
                        self.policy: [self.policy,self.anchor],
                        self.head: [self.head,self.base]}
        self.scope = {p for p in self.before.keys()|self.after.keys()
                      if self.before.get(p)!=self.after.get(p) and
                      (self.before.get(p) or self.after.get(p))[1]!='tree'}

    def run_admission(self, *, digest=None):
        def git(root,*args):
            if args[:2]==('cat-file','blob'):
                return self.registry_raw if args[-1]=='b'*40 else self.raw
            return (' '.join(self.parents[args[-1]])+'\n').encode()
        with patch.object(g,'DIRECTORY_MIGRATION_PHASE3_ANCHOR',self.anchor), \
             patch.object(g,'DIRECTORY_MIGRATION_PHASE3_REPAIR_ANCHOR',self.anchor), \
             patch.object(g,'DIRECTORY_MIGRATION_PHASE3_REPAIR_DELTA',digest or
                          g.directory_migration_digest(self.before,self.after)), \
             patch.object(g,'STAGE3_MAP_SHA256',hashlib.sha256(self.raw).hexdigest()), \
             patch('engineering.baseline_check.EXPECTED_REGISTRY_SHA256',
                   hashlib.sha256(self.registry_raw).hexdigest()), \
             patch.object(g,'_gate_tree',side_effect=lambda root, sha: self.trees[sha]), \
             patch.object(g,'_gate_git',side_effect=git):
            return g._stage3_migration_matches(None,self.base,self.head,self.merge,
                                              self.base,self.scope,self.scope)

    def test_exact_leaf_delta_and_frozen_objects(self):
        self.assertTrue(self.run_admission())
        self.assertFalse(self.run_admission(digest='0'*64))
        self.parents[self.head] = [self.head,self.base,self.anchor]
        self.assertFalse(self.run_admission())
        self.parents[self.head] = [self.head,self.base]
        self.parents[self.base] = [self.base,self.anchor]
        self.assertFalse(self.run_admission())

    def test_reject_old_roots_missing_frozen_and_mode_drift_even_with_new_delta(self):
        original = dict(self.after)
        original_raw = self.raw
        old = next(iter(self.frozen))
        new = 'research/IRRM/'+old
        for change in ('missing','mode','extra-old','root-symlink','map-duplicate','case-collision','wrong-sha','colon','nul'):
            with self.subTest(change=change):
                self.after.clear(); self.after.update(original)
                self.raw = original_raw
                if change=='missing':
                    del self.after[new]
                elif change=='mode':
                    self.after[new]=('100755','blob',self.after[new][2])
                elif change=='extra-old':
                    self.after[old]=self.frozen[old]
                elif change=='root-symlink':
                    self.after['modules']=('120000','blob','f'*40)
                else:
                    doc=json.loads(self.raw)
                    if change=='map-duplicate':
                        doc['entries'][1]['new_path']=doc['entries'][0]['new_path']
                    elif change=='case-collision':
                        doc['entries'][1]['new_path']=doc['entries'][0]['new_path'].upper().replace('RESEARCH','research',1)
                    elif change=='wrong-sha':
                        doc['entries'][1]['sha256']='0'*64
                    elif change=='colon':
                        doc['entries'][1]['new_path']='research/C:/escape'
                    elif change=='nul':
                        doc['entries'][1]['new_path']='research/x\0y'
                    self.raw=json.dumps(doc).encode()
                self.assertFalse(self.run_admission())

    def test_revoked_original_head_and_empty_repair_lock_never_admitted(self):
        with patch.object(g,'DIRECTORY_MIGRATION_PHASE3_REVOKED_HEAD',self.head):
            self.assertFalse(self.run_admission())
        with patch.object(g,'DIRECTORY_MIGRATION_PHASE3_REPAIR_DELTA',''):
            self.assertFalse(g._stage3_migration_matches(
                None,self.base,self.head,self.merge,self.base,self.scope,self.scope))

    def test_normalized_unicode_target_collision(self):
        doc=json.loads(self.raw)
        for i,new in enumerate(('research/IRRM/café.md','research/IRRM/cafe\u0301.md')):
            entry=doc['entries'][i]
            obj=self.after.pop(entry['new_path'])
            entry['new_path']=new
            self.after[new]=obj
        self.raw=json.dumps(doc).encode()
        # Both differently encoded destinations are real distinct Git objects,
        # but collide after portable filesystem normalization.
        self.assertFalse(self.run_admission())

    def test_historical_markdown_only_resolves_known_old_targets(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root/'research/IRRM/proposals/RP-001/a.md'
            source.parent.mkdir(parents=True)
            source.write_text('# A',encoding='utf8')
            target = source.parent/'b.md'
            target.write_text('# B',encoding='utf8')
            previous = {'reviews/STATUS.md': ('100644','blob','a'*40)}
            sources = {source.relative_to(root).as_posix():'proposals/RP-001/a.md'}
            mapping = {'proposals/RP-001/b.md': target.relative_to(root).as_posix()}
            context = (sources, mapping, previous, {})
            with patch.object(g,'_gate_git',return_value=b'# Status'):
                self.assertEqual(g.check_markdown_text(
                    '[B](b.md#b) [Status](../../reviews/STATUS.md#status)',
                    source,root,context), [])
                self.assertTrue(g.check_markdown_text('[bad](../../reviews/STATUS.md#wrong)',
                                                     source,root,context))
                self.assertTrue(g.check_markdown_text('[bad](../../../../escape)',source,root,context))
                self.assertTrue(g.check_markdown_text('[bad](does-not-exist.md)',source,root,context))

    def test_permanent_root_gate_and_map_deletion(self):
        self.assertTrue(g._stage3_roots_match(self.roots))
        self.assertFalse(g._stage3_roots_match(self.roots | {'proposals':('040000','tree','f'*40)}))
        self.assertFalse(g._stage3_roots_match(self.roots | {'proposals':('120000','blob','f'*40)}))
        self.assertFalse(g._stage3_roots_match(self.roots | {'proposals':('100644','blob','f'*40)}))
        with patch.object(g,'_gate_git',return_value=b'previous-map-commit'):
            self.assertTrue(g._stage3_active(None,'HEAD',{}))
            self.assertTrue(g._stage3_tree_errors(None,'HEAD',{}))



class Stage3BranchSyncPolicyTest(unittest.TestCase):
    def setUp(self):
        self.anchor = '1'*40
        self.policy = '2'*40
        self.latest = '3'*40
        self.base = '4'*40
        self.upstream = '5'*40
        self.head = '6'*40
        self.merge = '7'*40
        self.route = ('CORE/stage3-public-sync','CORE/dev')
        self.pr = {'number': 217, 'state':'open','draft':False,
                   'head':{'ref':self.route[0],'sha':self.head},
                   'base':{'ref':self.route[1],'sha':self.base}}
        self.event = {'number':217,'pull_request':self.pr}
        roots = {p: ('040000','tree','a'*40) for p in g.STAGE3_ROOTS}
        self.public = roots | {
            p: ('100644','blob','b'*40) for p in g.JIRRM_BOOTSTRAP_LIVE_PATHS
        } | {g.MQG_LQC_SHADOW_WORKFLOW:('100644','blob','c'*40)}
        self.old_public = self.public | {p:('100644','blob','d'*40)
                                         for p in g.DIRECTORY_MIGRATION_POLICY_FILES}
        self.source = self.public | {'research/IRRM/unique.md':('100644','blob','e'*40)}
        self.old_target = {'proposals/RP-001/old.md':('100644','blob','f'*40)}
        self.trees = {self.anchor:self.old_public,self.latest:self.public,self.base:self.old_target,
                      self.head:self.source,self.merge:self.source}
        self.parents = {self.latest:[self.latest,self.anchor,self.policy],
                        self.policy:[self.policy,self.anchor],self.head:[self.head,self.base,self.latest]}
        self.scope = {p for p in self.old_target.keys()|self.source.keys()
                      if self.old_target.get(p)!=self.source.get(p) and
                      (self.old_target.get(p) or self.source.get(p))[1]!='tree'}
        self.data_lock = g._jirrm_bootstrap_digest(self.source)

    def run_proof(self, *, retain=False, result_lock=None, common=None, scope=None):
        lock=(self.base,self.upstream,result_lock or self.data_lock,retain)
        def fake_git(root,*args):
            if args[0]=='rev-parse':
                return (self.latest+'\n').encode('ascii')
            if args[0]=='merge-base':
                return (self.upstream+'\n').encode('ascii')
            if args[:2]==('cat-file','blob'):
                return b'retained test bytes'
            return (' '.join(self.parents[args[-1]])+'\n').encode('ascii')
        with patch.object(g,'STAGE3_SYNC_ANCHOR',self.anchor), \
             patch.object(g,'STAGE3_SYNC_PUBLIC_DIGEST',g._jirrm_bootstrap_digest(self.public)), \
             patch.object(g,'STAGE3_SYNC_RULES',{(g.STAGE3_SYNC_REPAIRS[self.route][0] if
                                              self.route in g.STAGE3_SYNC_REPAIRS
                                              else self.route):lock}), \
             patch.object(g,'_gate_git',side_effect=fake_git), \
             patch.object(g,'_gate_tree',side_effect=lambda root,ref:self.trees[ref]), \
             patch.object(g,'same_repository_pr',return_value=True), \
             patch.object(g,'_checked_out_pr_changes',return_value=(
                 self.base,self.head,self.merge,common or self.base,self.scope,scope or self.scope)), \
             patch.object(g,'_stage3_frozen_mapping',return_value={}), \
             patch.object(g,'_stage3_branch_map',return_value=({}, {}, {})), \
             patch.object(g,'_stage3_prospective_path_only',return_value=True), \
             patch.object(g,'_jirrm_bootstrap_test_bytes',return_value=b'retained test bytes'), \
             patch.dict(os.environ,{'GITHUB_EVENT_NAME':'pull_request','GITHUB_REPOSITORY':'qingranawa/M-RIA'}):
            return g._stage3_branch_sync_paths(None,self.event)

    def test_route_denied_without_machine_verified_exact_proof(self):
        proof={'pr':217,'state':'open','changed':['research/IRRM/unique.md'],'same_repository':True}
        self.assertFalse(g.valid_branch_path(*self.route,**proof))
        self.assertTrue(g.valid_branch_path(*self.route,**proof,stage3_sync_verified=True))
        self.assertFalse(g.valid_branch_path(*self.route,**(proof|{'same_repository':False}),
                                             stage3_sync_verified=True))

    def test_exact_public_policy_parents_and_candidate_tree(self):
        self.assertEqual(self.run_proof(),sorted(self.scope))
        self.assertEqual(self.run_proof(retain=True),sorted(self.scope))
        self.assertEqual(self.run_proof(result_lock='0'*64),[])
        self.assertEqual(self.run_proof(common='9'*40),[])
        self.assertEqual(self.run_proof(scope={'research/IRRM/unique.md'}),[])
        self.parents[self.head]=[self.head,self.latest,self.base]
        self.assertEqual(self.run_proof(),[])
        self.parents[self.head]=[self.head,self.base,self.latest]
        self.parents[self.latest]=[self.latest,self.anchor]
        self.assertEqual(self.run_proof(),[])
        self.parents[self.latest]=[self.latest,self.anchor,self.policy]
        self.pr['base']['sha']='0'*40
        self.assertEqual(self.run_proof(),[])

    def test_facility_repair_uses_only_new_exact_policy_and_no_legacy_fallback(self):
        old = ('research-validation/stage3-public-sync','research-validation/dev')
        repair = ('research-validation/stage3-public-sync-repair','research-validation/dev')
        self.assertFalse(g._research_validation_legacy_route(*old))
        self.assertFalse(g._research_validation_legacy_route(*repair))
        self.assertTrue(g._research_validation_legacy_route('research-validation/ordinary','research-validation/dev'))
        self.assertTrue(g._research_validation_legacy_route('main','research-validation/dev'))
        self.assertFalse(g._research_validation_legacy_route('CORE/task','CORE/dev'))
        self.route = repair
        self.pr['head']['ref'], self.pr['base']['ref'] = repair
        with patch.object(g,'STAGE3_SYNC_REPAIR_ANCHOR',self.anchor), \
             patch.object(g,'STAGE3_SYNC_REPAIRS',{repair:(old,
                 '403fef192b0c7db24edbfdbec6ff8c6c4ab201c4',self.data_lock)}):
            self.assertEqual(self.run_proof(),sorted(self.scope))
            with patch.object(g,'STAGE3_SYNC_REPAIRS',{repair:(old,'403fef192b0c7db24edbfdbec6ff8c6c4ab201c4','0'*64)}):
                self.assertEqual(self.run_proof(),[])
            self.pr['head']['sha']='403fef192b0c7db24edbfdbec6ff8c6c4ab201c4'
            self.assertEqual(self.run_proof(),[])
            self.pr['head']['sha']=self.head
            self.pr['head']['ref']=old[0]
            self.assertEqual(self.run_proof(),[])
        self.pr['head']['ref']=repair[0]
        self.assertEqual(self.run_proof(),[])  # Correct data, but no effective repair policy.
        proof={'pr':224,'state':'open','changed':self.scope,'same_repository':True}
        self.assertFalse(g.valid_branch_path(*old,**proof,stage3_sync_verified=True))
        self.assertFalse(g.valid_branch_path(*repair,**proof))
        self.assertTrue(g.valid_branch_path(*repair,**proof,stage3_sync_verified=True))

    def test_each_failed_route_is_revoked_and_uses_its_own_repair_lock(self):
        for replacement,(old,failed,digest) in g.STAGE3_SYNC_REPAIRS.items():
            self.assertIn(old,g.STAGE3_SYNC_REVOKED_ROUTES)
            self.assertIn(failed,g.STAGE3_SYNC_REVOKED_HEADS)
            self.assertNotEqual(old,replacement)
            self.assertEqual(old[1],replacement[1])
            self.route = replacement
            self.pr['head']['ref'],self.pr['base']['ref']=replacement
            with patch.object(g,'STAGE3_SYNC_REPAIR_ANCHOR',self.anchor), \
                 patch.object(g,'STAGE3_SYNC_REPAIRS',{replacement:(old,failed,self.data_lock)}):
                self.assertEqual(self.run_proof(),sorted(self.scope))
                self.pr['head']['sha']=failed
                self.assertEqual(self.run_proof(),[])
                self.pr['head']['sha']=self.head
                self.pr['head']['ref']=old[0]
                self.assertEqual(self.run_proof(),[])
                self.pr['head']['ref']=replacement[0]
                with patch.object(g,'STAGE3_SYNC_REPAIRS',{replacement:(old,failed,'0'*64)}):
                    self.assertEqual(self.run_proof(),[])

    def test_facility_cli_keeps_verified_stage3_scope_without_legacy_overwrite(self):
        # Dispatch-only fixture: independently proven scopes enter the real
        # CLI routing and final branch gate; no legacy proof may overwrite it.
        import contextlib, io
        route=('research-validation/stage3-public-sync-repair','research-validation/dev')
        self.pr['head']['ref'],self.pr['base']['ref']=route
        scope={'research/IRRM/unique.md'}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); event_path=root/'event.json'
            event_path.write_text(json.dumps(self.event),encoding='utf-8')
            env=dict(GITHUB_EVENT_NAME='pull_request',GITHUB_REPOSITORY='qingranawa/M-RIA',
                     GITHUB_HEAD_REF=route[0],GITHUB_BASE_REF=route[1],
                     GITHUB_EVENT_PATH=str(event_path),GITHUB_SHA=self.merge)
            with patch.object(sys,'argv',['governance_check']),patch.dict(os.environ,env), \
                 patch.object(g,'ROOT',root),patch.object(g,'same_repository_pr',return_value=True), \
                 patch.object(g.subprocess,'run',return_value=subprocess.CompletedProcess([],0,b'research/IRRM/unique.md\x00',b'')), \
                 patch.object(g,'_checked_out_pr_changes',return_value=(self.base,self.head,self.merge,self.base,scope,scope)), \
                 patch.object(g,'_stage3_branch_sync_paths',return_value=sorted(scope)) as proof, \
                 patch.object(g,'_prospective_non_governance_pr_matches',return_value=True), \
                 patch.object(g,'_research_validation_pr_paths',return_value=[]) as legacy, \
                 patch.object(g,'load_registry',return_value={}),patch.object(g,'check_registry',return_value=[]), \
                 patch.object(g,'_gate_tree',return_value={}),patch.object(g,'_stage3_tree_errors',return_value=[]), \
                 patch.object(g,'_historical_markdown_context',return_value=None),contextlib.redirect_stdout(io.StringIO()):
                self.assertFalse(g.main())
                legacy.assert_not_called()
                proof.return_value=[]  # Failed exact proof cannot fall through.
                self.assertTrue(g.main())
                legacy.assert_not_called()

    def test_reject_nonexact_trial_old_roots_and_policy_drift(self):
        self.trees[self.merge]=self.source|{'extra.md':('100644','blob','f'*40)}
        self.assertEqual(self.run_proof(),[])
        self.trees[self.merge]=self.source
        self.source['proposals']=('120000','blob','f'*40)
        self.assertEqual(self.run_proof(result_lock=g._jirrm_bootstrap_digest(self.source)),[])
        del self.source['proposals']
        self.source['engineering/governance_check.py']=('100644','blob','f'*40)
        self.assertEqual(self.run_proof(),[])
        self.source['engineering/governance_check.py']=self.public['engineering/governance_check.py']
        self.source[g.MQG_LQC_SHADOW_WORKFLOW]=('100644','blob','0'*40)
        self.assertEqual(self.run_proof(result_lock=g._jirrm_bootstrap_digest(self.source)),[])


class Stage3BranchHistoricalPathTest(unittest.TestCase):
    def test_prospective_normalizes_only_known_predecessor_locations(self):
        rows=[{'id':'R-JR02-001','series':'JR','version':'v0.3','status':'candidate',
               'activation_status':'not_started','previous_versions':[{
                   'version':'v0.1','path':'modules/IRRM/extensions/JIRRM/research/proposals/JR02/R-JR02-001/v0.1'}]}]
        historical=(True,json.dumps(rows))
        moved=json.loads(json.dumps(rows))
        path='research/JIRRM/proposals/R-JR02-001/v0.1'
        moved[0]['previous_versions'][0]['path']=path
        tree={path:('040000','tree','x')}
        self.assertEqual(g._stage3_prospective_semantic_field(historical,{}),
                         g._stage3_prospective_semantic_field((True,json.dumps(moved)),tree,current=True))
        with self.assertRaises(ValueError):
            g._stage3_prospective_semantic_field((True,json.dumps(moved)),{},current=True)
        moved[0]['previous_versions'][0]['path']='archives/unknown'
        with self.assertRaises(ValueError):
            g._stage3_prospective_semantic_field((True,json.dumps(moved)),tree,current=True)

    def test_branch_map_integrity_and_only_exact_historical_objects(self):
        owner='IRRM'
        source=g.STAGE3_SYNC_HISTORY_BASES[owner]
        old='modules/IRRM/raw.md'; new='research/IRRM/raw.md'
        name='governance/structure-migration-stage3-sync-IRRM.json'
        before=('100644','blob','1'*40); after=('100644','blob','2'*40)
        source_raw=b'raw'; target_raw=b'adapted'
        row={'old_path':old,'new_path':new,'source_commit':source,'source_mode':before[0],
             'source_git_blob':before[2],'source_sha256':hashlib.sha256(source_raw).hexdigest(),
             'target_mode':before[0],'target_git_blob':before[2],
             'target_sha256':hashlib.sha256(source_raw).hexdigest()}
        doc={'schema':'m-ria-stage3-branch-sync-1','branch':owner+'/dev',
             'source_commit':source,'entries':[row]}
        tree={name:('100644','blob','3'*40),new:before}
        def run(exact=False):
            raw=json.dumps(doc).encode()
            payloads={'1'*40:source_raw,'2'*40:target_raw,'3'*40:raw}
            with patch.object(g,'STAGE3_SYNC_MAP_DIGESTS',{owner:hashlib.sha256(raw).hexdigest()}), \
                 patch.object(g,'_jirrm_ancestor',return_value=True), \
                 patch.object(g,'_gate_tree',return_value={old:before}), \
                 patch.object(g,'_gate_git',side_effect=lambda root,*args:payloads[args[-1]]):
                return g._stage3_branch_map(None,tree,owner,'4'*40,exact_targets=exact)
        self.assertEqual(run(True)[2],{new:old})
        tree[new]=after
        self.assertEqual(run()[2],{})
        with self.assertRaises(ValueError):
            run(True)
        row['target_git_blob']=after[2]
        row['target_sha256']=hashlib.sha256(target_raw).hexdigest()
        self.assertEqual(run(True)[2],{})
        row['source_sha256']='0'*64
        with self.assertRaises(ValueError):
            run(True)


class JirrmRouteTest(unittest.TestCase):
    MODULE = 'research/JIRRM/validation/fixture.py'
    LEGACY = 'modules/IRRM/extensions/JIRRM/docs/legacy.md'
    OTHER = 'research/IRRM/unrelated.md'

    @classmethod
    def setUpClass(cls):
        def build(root):
            fixture = object.__new__(cls)
            fixture.root = root
            fixture.git('init','-q')
            fixture.git('config','user.name','Synthetic fixture')
            fixture.git('config','user.email','fixture@example.invalid')
            fixture.git('config','commit.gpgsign','false')
            fixture.git('config','core.autocrlf','false')
            fixture.git('config','gc.auto','0')
            fixture.git('commit','--allow-empty','-qm','shared')
            cls._template_start = fixture.git('rev-parse','HEAD')
            cls._template_research = fixture.change(cls._template_start, cls.LEGACY, 'legacy\n')
            cls._template_public = fixture.change(cls._template_start, 'docs/approved.md', 'public\n')
            cls._template_approval = fixture.change(cls._template_public, 'governance/decision.md', 'approved\n')
            cls._template_synced = fixture.merged(cls._template_research, cls._template_approval, 'initial sync')
            fixture.git('update-ref','refs/remotes/origin/main', cls._template_approval)
        cls._template_root = _cached_git_fixture('jirrm-route', build)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        _clone_fixture_tree(self._template_root, tmp.name)
        self.root = Path(tmp.name)
        self.start = self._template_start
        self.research = self._template_research
        self.public = self._template_public
        self.approval = self._template_approval
        self.synced = self._template_synced
        self.repo={'full_name':'fixture/test','id':123}

    def git(self,*args):
        return subprocess.run(['git',*args],cwd=self.root,check=True,capture_output=True,
                              text=True,encoding='utf-8',timeout=20).stdout.strip()

    def change(self,parent,path,value=None):
        self.git('checkout','--detach','-q',parent)
        target=self.root/path
        if value is None:
            self.git('rm','--',path)
        else:
            target.parent.mkdir(parents=True,exist_ok=True)
            # Fixture specifies Git blob bytes; keep LF on every platform.
            target.write_bytes(value.encode('utf-8'))
            self.git('add','--',path)
        self.git('commit','-qm','change '+path)
        return self.git('rev-parse','HEAD')

    def merged(self,base,head,message='trial',tree=None):
        tree=tree or self.git('merge-tree','--write-tree',base,head)
        return self.git('commit-tree',tree,'-p',base,'-p',head,'-m',message)

    def event(self,base,head,source,target,merge=None):
        merge=merge or self.merged(base,head)
        self.git('checkout','--detach','-q',merge)
        return {'number':800,'repository':dict(self.repo),'pull_request':{'state':'open','draft':False,
            'base':{'sha':base,'ref':target,'repo':dict(self.repo)},
            'head':{'sha':head,'ref':source,'repo':dict(self.repo)}}},merge

    def evaluate(self,event,merge,**overrides):
        env={'GITHUB_SHA':merge,'GITHUB_REPOSITORY':self.repo['full_name'],'GITHUB_EVENT_NAME':'pull_request'}
        pr=event['pull_request']
        route=g._jirrm_route_kind(pr['head']['ref'],pr['base']['ref'])
        kw={'research_anchor':self.research,'public_anchor':self.public,'governance_anchor':self.approval,
            'cutover_anchor':self.approval if route in {'module','release'} else None}
        with patch.dict(os.environ,env),patch.object(g,'JIRRM_CUTOVER_ANCHOR',None):
            return g._jirrm_pr_paths(self.root,event,**(kw|overrides))

    def test_activation_transition_paths(self):
        proof={'pr':800,'state':'open','changed':[self.MODULE],'same_repository':True,'jirrm_route_verified':True}
        with patch.object(g,'JIRRM_GOVERNANCE_ANCHOR',None):
            self.assertFalse(g.valid_branch_path('JIRRM/task',g.JIRRM_DEV,**proof))
        with patch.object(g,'JIRRM_GOVERNANCE_ANCHOR',self.approval), patch.object(g,'JIRRM_CUTOVER_ANCHOR',None):
            self.assertFalse(g.valid_branch_path('JIRRM/task',g.JIRRM_DEV,**proof))
            self.assertFalse(g.valid_branch_path(g.JIRRM_DEV,'release/v0.0.5',**proof))
        with patch.object(g,'JIRRM_GOVERNANCE_ANCHOR',self.approval), patch.object(g,'JIRRM_CUTOVER_ANCHOR',self.approval):
            for owner in ('JIRRM','JR02'):
                self.assertTrue(g.valid_branch_path(owner+'/task',g.JIRRM_DEV,**proof))
                self.assertFalse(g.valid_branch_path(owner+'/task','main',**proof))
            for changes in ({'jirrm_route_verified':False},{'same_repository':False},{'state':'closed'},
                            {'changed':[]},{'changed':[self.OTHER]},{'pr':True}):
                self.assertFalse(g.valid_branch_path('JIRRM/task',g.JIRRM_DEV,**(proof|changes)))
            self.assertFalse(g.valid_branch_path(g.JIRRM_DEV,'release/v0.0.4',**proof))
            self.assertTrue(g.valid_branch_path(g.JIRRM_DEV,'release/v0.0.5',**proof))

    def test_legacy_narrow_until_cutover(self):
        head=self.change(self.research,self.LEGACY,'correction\n')
        event,merge=self.event(self.research,head,'JR02/old','IRRM/dev')
        self.assertEqual(self.evaluate(event,merge),[self.LEGACY])
        self.assertEqual(self.evaluate(event,merge,cutover_anchor=self.approval),[])
        proof={'pr':800,'state':'open','changed':[self.LEGACY],'same_repository':True,'jirrm_route_verified':True}
        with patch.object(g,'JIRRM_CUTOVER_ANCHOR',None):
            self.assertTrue(g.valid_branch_path('IRRM/JR02-legacy','IRRM/dev',**proof))
            self.assertFalse(g.valid_branch_path('JR02/old','IRRM/dev',**(proof|{'changed':[self.MODULE]})))
        with patch.object(g,'JIRRM_CUTOVER_ANCHOR',self.approval):
            self.assertFalse(g.valid_branch_path('JR02/old','IRRM/dev',**proof))

    def test_prospective_non_governance_history_and_trial_scope(self):
        registry = 'governance/governance_registry.json'
        plain = '{"proposals":[]}'
        approved = '{"proposals":[],"prospective_proposals":[{"status":"candidate"}]}'
        modified = '{"proposals":[],"prospective_proposals":[{"status":"false"}]}'
        root = self.change(self.start,registry,plain)
        public = self.change(root,registry,approved)
        module = self.change(root,self.OTHER,'module task')
        scope={registry:(self.git('rev-parse',root+':'+registry),
                         self.git('rev-parse',public+':'+registry))}
        self.git('update-ref','refs/remotes/origin/main',public)
        def proof(event,merge):
            return g._prospective_non_governance_pr_matches(self.root,event,merge,self.repo['full_name'])
        with patch.object(g,'REVIEWED_PROSPECTIVE_RECORD_BLOBS',scope):
            # Main public synchronization and historical module merge inherit
            # the exact accepted public record rather than creating one.
            event,merge=self.event(module,public,'main','IRRM/dev')
            self.assertTrue(proof(event,merge))
            synced=self.merged(module,public)
            event,merge=self.event(module,synced,'IRRM/sync-public-baseline','IRRM/dev')
            self.assertTrue(proof(event,merge))
            # A later release may carry that already accepted historical merge.
            event,merge=self.event(public,synced,'IRRM/dev','release/v0.0.5')
            self.assertTrue(proof(event,merge))
            ordinary=self.change(synced,registry,'{"proposals":[1],"prospective_proposals":[{"status":"candidate"}]}')
            event,merge=self.event(synced,ordinary,'IRRM/task','IRRM/dev')
            self.assertTrue(proof(event,merge))
            # Single-parent import, mutation, withdrawal, hidden revert and
            # forged trial cannot be laundered through any module/release ref.
            manual=self.change(module,registry,approved)
            bad=self.change(synced,registry,modified)
            delete=self.change(synced,registry,plain)
            hidden=self.change(bad,registry,approved)
            for b,h in ((module,manual),(synced,bad),(synced,delete),(synced,hidden)):
                for route in (('IRRM/task','IRRM/dev'),('IRRM/dev','release/v0.0.5'),
                              ('release/v0.0.5','main')):
                    event,merge=self.event(b,h,*route)
                    self.assertFalse(proof(event,merge),route)
            task=self.change(module,self.LEGACY,'unrelated task')
            forged=self.merged(module,task,'forged',tree=self.git('rev-parse',manual+'^{tree}'))
            event,merge=self.event(module,task,'IRRM/task','IRRM/dev',merge=forged)
            self.assertFalse(proof(event,merge))
            # A public-shaped commit not present in actual main does not
            # confer approval, even when its field has the reviewed bytes.
            self.git('update-ref','refs/remotes/origin/main',root)
            event,merge=self.event(module,public,'main','IRRM/dev')
            self.assertFalse(proof(event,merge))
            self.git('update-ref','refs/remotes/origin/main',public)
            event,merge=self.event(module,public,'main','IRRM/dev')
            event['pull_request']['head']['repo']['id']=999
            self.assertFalse(proof(event,merge))

    def test_prospective_revision_exact_transition_and_public_inheritance(self):
        registry = 'governance/governance_registry.json'
        doc = 'governance/proposals.md'
        first = {'id':'R-JR02-001','version':'v0.3','status':'candidate'}
        revision = {'id':'R-JR02-001','version':'v0.4','status':'candidate',
                    'activation_status':'not_started','candidate_commit':None}
        def field(*rows):
            return json.dumps({'proposals': [], 'prospective_proposals': list(rows)})
        absent = self.change(self.start,registry,'{"proposals":[]}')
        absent = self.change(absent,doc,'historical')
        p1 = self.change(absent,registry,field(first))
        p1 = self.change(p1,doc,'old approved candidate')
        p2 = self.change(p1,registry,field(first,revision))
        p2 = self.change(p2,doc,'old and new approved candidates')
        def scope(before,after):
            return {path:(self.git('rev-parse',before+':'+path),
                          self.git('rev-parse',after+':'+path)) for path in (registry,doc)}
        initial_scope, revision_scope = scope(absent,p1), scope(p1,p2)
        def exact(base,head):
            event,merge=self.event(base,head,'governance/integration','main')
            common,declared,applied=g._trial_merge_changes(self.root,base,head,merge)
            return g._matches_full_only_governance_entries(self.root,base,head,merge,common,declared,applied)
        def inherited(base,head,merge=None):
            event,trial=self.event(base,head,'main','JIRRM/dev',merge=merge)
            return g._prospective_non_governance_pr_matches(self.root,event,trial,self.repo['full_name'])
        with patch.object(g,'REVIEWED_PROSPECTIVE_RECORD_BLOBS',initial_scope), patch.object(
                g,'REVIEWED_PROSPECTIVE_REVISION_BLOBS',revision_scope), patch.object(
                g,'REVIEWED_PROSPECTIVE_REVISION_VERSIONS',(('R-JR02-001','v0.4'),)), patch.object(
                g,'JIRRM_CUTOVER_ANCHOR',p1):
            self.assertTrue(exact(absent,p1))
            self.assertTrue(exact(p1,p2))
            with patch.object(g,'JIRRM_CUTOVER_ANCHOR',None):
                self.assertFalse(exact(p1,p2))
            self.assertFalse(exact(absent,p2))
            with patch.object(g,'REVIEWED_PROSPECTIVE_REVISION_BLOBS',{}):
                self.assertFalse(exact(p1,p2))
            self.git('update-ref','refs/remotes/origin/main',p1)
            stale = self.change(absent,self.OTHER,'stale module')
            self.assertTrue(inherited(stale,p1))
            self.assertFalse(inherited(stale,p2)) # not public yet
            old_synced = self.merged(stale,p1,'actual old sync')
            self.git('update-ref','refs/remotes/origin/main',p2)
            self.assertTrue(inherited(stale,p2)) # actual public ancestors carry both generations
            self.assertTrue(inherited(old_synced,p2))
            self.assertTrue(inherited(stale,self.merged(stale,p2,'actual fresh sync')))
            manual = self.change(old_synced,registry,field(first,revision))
            withdrawn = self.change(p2,registry,field(first))
            hidden = self.change(withdrawn,registry,field(first,revision))
            forged = self.change(p1,registry,field(revision))
            for base,head in ((old_synced,manual),(p2,withdrawn),(p2,hidden),(p1,forged)):
                self.assertFalse(inherited(base,head))
            # Revision predecessor mismatched, or tampered prior rows, may
            # not pass even if a locally patched exact scope matches bytes.
            tampered = self.change(p1,registry,field(dict(first,status='altered'),revision))
            tampered = self.change(tampered,doc,'old and new approved candidates')
            with patch.object(g,'REVIEWED_PROSPECTIVE_REVISION_BLOBS',scope(p1,tampered)):
                self.assertFalse(exact(p1,tampered))
            active = self.change(p1,registry,field(first,dict(revision,activation_status='started')))
            active = self.change(active,doc,'old and new approved candidates')
            with patch.object(g,'REVIEWED_PROSPECTIVE_REVISION_BLOBS',scope(p1,active)):
                self.assertFalse(exact(p1,active))
            old_payload_mutation = self.change(p1,registry,json.dumps({'proposals':[{'fabricated':True}],
                                        'prospective_proposals':[first,revision]}))
            old_payload_mutation = self.change(old_payload_mutation,doc,'old and new approved candidates')
            with patch.object(g,'REVIEWED_PROSPECTIVE_REVISION_BLOBS',scope(p1,old_payload_mutation)):
                self.assertFalse(exact(p1,old_payload_mutation))
            reverted = self.change(p2,registry,field(first))
            reverted = self.change(reverted,doc,'old approved candidate')
            replayed = self.change(reverted,registry,field(first,revision))
            replayed = self.change(replayed,doc,'old and new approved candidates')
            self.assertFalse(exact(reverted,replayed))

    def test_prospective_revision_multiple_exact_ordered_versions(self):
        registry, doc = 'governance/governance_registry.json','governance/proposals.md'
        original_rows = [{'id':'R-IRRM-001','version':'v0.2'},
                         {'id':'R-JR02-001','version':'v0.3'},
                         {'id':'R-RICM-001','version':'v0.3'}]
        expected = (('R-IRRM-001','v0.3'),('R-JR02-001','v0.4'),('R-JR02-001','v0.5'),('R-RICM-001','v0.4'))
        appended = [{'id':ident,'version':version,'status':'candidate',
                     'activation_status':'not_started','candidate_commit':None}
                    for ident,version in expected]
        def field(rows):
            return json.dumps({'proposals':['unchanged'],'prospective_proposals':rows})
        absent = self.change(self.start,registry,'{"proposals":["unchanged"]}')
        absent = self.change(absent,doc,'historical')
        previous = self.change(absent,registry,field(original_rows))
        previous = self.change(previous,doc,'old')
        revision = self.change(previous,registry,field(original_rows+appended))
        revision = self.change(revision,doc,'new')
        def scope(a,b):
            return {p:(self.git('rev-parse',a+':'+p), self.git('rev-parse',b+':'+p))
                    for p in (registry,doc)}
        with patch.object(g,'REVIEWED_PROSPECTIVE_RECORD_BLOBS',scope(absent,previous)), patch.object(
                g,'REVIEWED_PROSPECTIVE_REVISION_VERSIONS',expected), patch.object(g,'JIRRM_CUTOVER_ANCHOR',previous):
            with patch.object(g,'REVIEWED_PROSPECTIVE_REVISION_BLOBS',scope(previous,revision)):
                self.assertEqual(len(g._prospective_approved_chain(self.root,revision)),3)
                self.assertTrue(g._prospective_revision_values(self.root,g.REVIEWED_PROSPECTIVE_REVISION_BLOBS))
                with patch.object(g,'REVIEWED_PROSPECTIVE_REVISION_VERSIONS',()):
                    self.assertFalse(g._prospective_approved_chain(self.root,revision))
            variants = [appended[::-1], appended[:-1], appended+[appended[0]],
                        appended[:-1]+[dict(appended[-1],version='v0.5')],
                        appended[:-1]+[dict(appended[-1],activation_status='started')]]
            for variant in variants:
                bad = self.change(previous,registry,field(original_rows+variant))
                bad = self.change(bad,doc,'new')
                with patch.object(g,'REVIEWED_PROSPECTIVE_REVISION_BLOBS',scope(previous,bad)):
                    self.assertFalse(g._prospective_revision_values(self.root,g.REVIEWED_PROSPECTIVE_REVISION_BLOBS))

    def test_post_stage3_prospective_exact_append_and_history(self):
        registry,doc='governance/governance_registry.json','governance/proposals.md'
        initial_versions=(('R-IRRM-001','v0.2'),('R-JR02-001','v0.3'),('R-RICM-001','v0.3'))
        second_versions=(('R-IRRM-001','v0.3'),('R-JR02-001','v0.4'),
                         ('R-JR02-001','v0.5'),('R-RICM-001','v0.4'))
        third_versions=(('R-IRRM-001','v0.4'),('R-JR02-001','v0.6'),('R-RICM-001','v0.5'))
        def row(ident,version):
            rev=g._PROSPECTIVE_REVISIONS.get((ident,version))
            if rev:
                series,target,legacy_versions,canonical_versions=rev
            else:
                series,target,_,legacy_versions=g._PROSPECTIVE_PROPOSALS[ident]
                canonical_versions=()
            legacy,canonical=g._proposal_roots(ident,series)
            return {'id':ident,'series':series,'version':version,'path':(canonical/version).as_posix(),
                    'target_branch':target,'previous_versions':[
                        {'version':v,'path':(legacy/v).as_posix()} for v in legacy_versions]+[
                        {'version':v,'path':(canonical/v).as_posix()} for v in canonical_versions],
                    'status':'candidate','activation_status':'not_started','candidate_commit':None,
                    'governance_decision':'RES-001.01','proposal_sha256':'1'*64}
        first=[row(*x) for x in initial_versions]
        second=first+[row(*x) for x in second_versions]
        moved=copy.deepcopy(second)
        for r in moved:
            if r['series'] in {'JR','RICM'}:
                legacy,canonical=g._proposal_roots(r['id'],r['series'])
                r['previous_versions'][0]['path']=(canonical/'v0.1').as_posix()
        third=[]
        for key in third_versions:
            r=row(*key);prior=[v for v in moved if v['id']==key[0]][-1]
            r['previous_versions']=[*prior['previous_versions'],{'version':prior['version'],'path':prior['path']}]
            third.append(r)
        def field(rows):
            return json.dumps({'proposals':['unchanged'],'prospective_proposals':rows})
        def two(parent,rows,body,extra=None):
            self.git('checkout','--detach','-q',parent)
            for path,value in [(registry,field(rows)),(doc,body),*(extra or [])]:
                f=self.root/path;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(value.encode())
                self.git('add','--',path)
            self.git('commit','-qm','exact pair')
            return self.git('rev-parse','HEAD')
        def scope(a,b):
            return {p:(self.git('rev-parse',a+':'+p),self.git('rev-parse',b+':'+p)) for p in (registry,doc)}
        absent=self.change(self.start,registry,'{"proposals":["unchanged"]}')
        absent=self.change(absent,doc,'absent')
        p1=two(absent,first,'first')
        p2=two(p1,second,'second')
        extra=[((g._proposal_roots(ident,series)[1]/'v0.1/proposal.md').as_posix(),'historical') for ident,series in (
            ('R-JR02-001','JR'),('R-RICM-001','RICM'))]
        p3=two(p2,moved,'stage3',extra)
        final=two(p3,moved+third,'third')
        initial,revision,repair=scope(absent,p1),scope(p1,p2),scope(p3,final)
        stage3={p:pair[0] for p,pair in repair.items()}
        def match(base,head):
            event,merge=self.event(base,head,'governance/integration','main')
            common,declared,applied=g._trial_merge_changes(self.root,base,head,merge)
            return g._matches_full_only_governance_entries(self.root,base,head,merge,common,declared,applied)
        with patch.object(g,'REVIEWED_PROSPECTIVE_RECORD_BLOBS',initial),patch.object(
                g,'REVIEWED_PROSPECTIVE_REVISION_BLOBS',revision),patch.object(
                g,'REVIEWED_PROSPECTIVE_REVISION_VERSIONS',second_versions),patch.object(
                g,'PROSPECTIVE_STAGE3_ANCHOR',p3),patch.object(g,'PROSPECTIVE_STAGE3_BLOBS',stage3),patch.object(
                g,'REVIEWED_PROSPECTIVE_PATH_REPAIR_BLOBS',repair),patch.object(g,'JIRRM_CUTOVER_ANCHOR',p1):
            self.assertEqual(len(g._prospective_approved_chain(self.root,p1)),2)
            self.assertEqual(len(g._prospective_approved_chain(self.root,p2)),3)
            self.assertEqual(len(g._prospective_approved_chain(self.root,p3)),4)
            self.assertEqual(len(g._prospective_approved_chain(self.root,final)),5)
            self.assertTrue(match(p3,final))
            self.assertFalse(match(p2,final))
            # A post-stage3 module can retain an already archived
            # predecessor that main has not archived. The new append follows
            # this exact old row; any unrelated field or old-row edit fails.
            local=copy.deepcopy(moved)
            local_tree=g._gate_tree(self.root,p3).copy()
            public_tree=g._gate_tree(self.root,p3)
            for r in local:
                if r['id']=='R-IRRM-001':
                    root=g._proposal_roots(r['id'],r['series'])[1]
                    r['previous_versions'][0]['path']=(root/'v0.1').as_posix()
                    local_tree[(root/'v0.1').as_posix()]=('040000','tree','0'*40)
            local_new=copy.deepcopy(third)
            prior=[r for r in local if r['id']=='R-IRRM-001'][-1]
            local_new[0]['previous_versions']=[*prior['previous_versions'],
                {'version':prior['version'],'path':prior['path']}]
            old_payload={'proposals':['module-history'],'prospective_proposals':local}
            pub_payload={'proposals':['public-history'],'prospective_proposals':moved+third}
            result={'proposals':['module-history'],'prospective_proposals':local+local_new}
            self.assertTrue(g._p0_prospective_sync_payload(old_payload,pub_payload,result,local_tree,public_tree))
            for mutate in (
                lambda r:r.update(proposals=['public-history']),
                lambda r:r['prospective_proposals'][0].update(status='changed'),
                lambda r:r['prospective_proposals'][7].update(activation_status='started'),
                lambda r:r['prospective_proposals'][7]['previous_versions'][0].update(path=third[0]['previous_versions'][0]['path']),
                lambda r:r['prospective_proposals'][8].update(proposal_sha256='2'*64),
                lambda r:r['prospective_proposals'].pop(),
            ):
                bad=copy.deepcopy(result); mutate(bad)
                self.assertFalse(g._p0_prospective_sync_payload(old_payload,pub_payload,bad,local_tree,public_tree))
            for rows in (
                [*moved, *third[::-1]],
                [*moved, *third[:-1]],
                [*moved,dict(third[0],activation_status='started'),*third[1:]],
                [*moved,dict(third[0],candidate_commit='f'*40),*third[1:]],
                [*moved,dict(third[0],previous_versions=third[0]['previous_versions'][:-1]),*third[1:]],
                [*moved,dict(third[0],target_branch='ENG/dev'),*third[1:]],
                [dict(moved[0],proposal_sha256='2'*64),*moved[1:],*third],
            ):
                forged=two(p3,rows,'third')
                with patch.object(g,'REVIEWED_PROSPECTIVE_PATH_REPAIR_BLOBS',scope(p3,forged)):
                    self.assertFalse(match(p3,forged))
            # Migration anchoring rejects semantic changes and arbitrary
            # predecessor paths even if a locally patched blob is presented.
            for mutate in (
                lambda rows:rows[0].update(status='altered'),
                lambda rows:rows[0]['previous_versions'][0].update(path='archives/guess'),
            ):
                wrong=copy.deepcopy(moved);mutate(wrong)
                bad=two(p2,wrong,'stage3',extra)
                forged=two(bad,wrong+third,'third')
                badscope=scope(bad,forged)
                with patch.object(g,'PROSPECTIVE_STAGE3_ANCHOR',bad),patch.object(
                        g,'PROSPECTIVE_STAGE3_BLOBS',{p:x[0] for p,x in badscope.items()}),patch.object(
                        g,'REVIEWED_PROSPECTIVE_PATH_REPAIR_BLOBS',badscope):
                    try:
                        result=match(bad,forged)
                    except ValueError:
                        result=False
                    self.assertFalse(result)
            stale=self.change(p3,self.OTHER,'stale')
            self.git('update-ref','refs/remotes/origin/main',final)
            event,trial=self.event(stale,final,'main','IRRM/dev')
            self.assertTrue(g._prospective_non_governance_pr_matches(self.root,event,trial,self.repo['full_name']))
            # Stale branches predating Stage3 may still inherit the exact
            # approved field via a true public-parent merge and later flow
            # back into public history; this is not a withdrawal.
            legacy=self.change(p1,self.OTHER,'pre-stage3 stale branch')
            fresh=self.merged(legacy,final,'legitimate stale public sync')
            returned=self.merged(final,fresh,'legitimate return to public')
            self.git('update-ref','refs/remotes/origin/main',final)
            legal,legal_trial=self.event(legacy,fresh,'main','IRRM/dev')
            self.assertTrue(g._prospective_non_governance_pr_matches(self.root,legal,legal_trial,self.repo['full_name']))
            self.assertEqual(len(g._prospective_approved_chain(self.root,returned)),5)
            # Unrelated public history must not expire an immutable
            # registration after 100 ordinary commits. The path-specific
            # history limit still protects actual registry changes.
            later=returned
            for i in range(105):
                later=self.change(later,self.OTHER,f'ordinary independent change {i}')
            self.assertEqual(len(g._prospective_approved_chain(self.root,later)),5)
            # A source-side copy of the exact reviewed pair followed by
            # a true merge is not its actual public registration commit.
            copied=self.change(p3,registry,field(moved+third))
            copied=self.change(copied,doc,'third')
            returned_copy=self.merged(final,copied,'unauthorized duplicate source')
            self.assertFalse(g._prospective_approved_chain(self.root,returned_copy))
            bad_legacy=two(legacy,[dict(first[0],status='forged'),*first[1:]],'first')
            bad_return=self.merged(final,bad_legacy,'forged stale parent',tree=self.git('rev-parse',final+'^{tree}'))
            self.assertFalse(g._prospective_approved_chain(self.root,bad_return))
            manual=two(stale,moved+third,'third')
            event,trial=self.event(stale,manual,'IRRM/task','IRRM/dev')
            self.assertFalse(g._prospective_non_governance_pr_matches(self.root,event,trial,self.repo['full_name']))
            reverted=two(final,moved,'stage3')
            self.assertFalse(g._prospective_approved_chain(self.root,reverted))
            replayed=two(reverted,moved+third,'third')
            self.assertFalse(g._prospective_approved_chain(self.root,replayed))
            self.assertFalse(match(reverted,replayed))
            staged=self.change(p3,registry,field(moved+third))
            staged=self.change(staged,doc,'third')
            self.assertFalse(match(p3,staged))

    def test_source_identity_and_real_ancestors(self):
        head=self.change(self.synced,self.MODULE,'fixture\n')
        event,merge=self.event(self.synced,head,'JIRRM/task',g.JIRRM_DEV)
        self.assertEqual(self.evaluate(event,merge),[self.MODULE])
        for kind in ('draft','closed','fork','wrong-owner','missing-number'):
            bad=copy.deepcopy(event); pr=bad['pull_request']
            if kind=='draft': pr['draft']=True
            elif kind=='closed': pr['state']='closed'
            elif kind=='fork': pr['head']['repo']['id']=456
            elif kind=='wrong-owner': pr['head']['ref']='IRRM/task'
            else: bad.pop('number')
            self.assertEqual(self.evaluate(bad,merge),[])
        self.assertEqual(self.evaluate(event,merge,governance_anchor=False),[])
        unsynced=self.change(self.research,self.MODULE,'unsynced\n')
        event,merge=self.event(self.research,unsynced,'JIRRM/task',g.JIRRM_DEV)
        self.assertEqual(self.evaluate(event,merge),[])

    def test_initial_sync_and_latest_main_exact(self):
        event,merge=self.event(self.research,self.approval,'main',g.JIRRM_DEV)
        self.assertEqual(self.evaluate(event,merge),['docs/approved.md','governance/decision.md'])
        event,merge=self.event(self.start,self.approval,'main',g.JIRRM_DEV)
        self.assertEqual(self.evaluate(event,merge),[])
        latest=self.change(self.approval,'docs/approved.md')
        self.git('update-ref','refs/remotes/origin/main',latest)
        event,merge=self.event(self.synced,latest,'main',g.JIRRM_DEV)
        self.assertEqual(self.evaluate(event,merge),['docs/approved.md'])
        self.git('update-ref','refs/remotes/origin/main',self.approval)
        self.assertEqual(self.evaluate(event,merge),[])

    def test_bootstrap_exact_first_base_current_public_and_retained_tests(self):
        testpath = 'engineering/governance_test.py'
        checker = 'engineering/governance_check.py'
        document = 'governance/branch-management.md'
        marker = "if __name__ " + "== '__main__':\n    pass\n"
        retained = 'class ' + 'MQGNamingProfileTest:\n    pass\n\n'
        historical = self.change(self.research, testpath, retained + marker)
        public = self.change(self.approval, testpath, '# public tests\n' + marker)
        public = self.change(public, checker, '# approved checker\n')
        public = self.change(public, document, '# approved route\n')
        self.git('update-ref','refs/remotes/origin/main',public)
        resolved = self.change(public,self.LEGACY,'legacy\n')
        resolved = self.change(resolved,testpath,'# public tests\n'+retained+marker)
        tree = self.git('rev-parse', resolved+'^{tree}')
        head = self.merged(historical,public,'bootstrap fixture',tree=tree)
        event,merge=self.event(historical,head,g.JIRRM_BOOTSTRAP_BRANCH,g.JIRRM_DEV)
        pd=g._jirrm_bootstrap_digest(g._gate_tree(self.root,public))
        rd=g._jirrm_bootstrap_digest(g._gate_tree(self.root,head))
        with patch.object(g,'JIRRM_BOOTSTRAP_PUBLIC_DIGEST',pd),patch.object(g,'JIRRM_BOOTSTRAP_RESULT_DIGEST',rd):
            kw={'research_anchor':historical,'governance_anchor':self.approval}
            self.assertTrue(self.evaluate(event,merge,**kw))
            self.assertEqual(self.evaluate(event,merge,**(kw|{'governance_anchor':False})),[])
            self.assertEqual(self.evaluate(event,merge,**(kw|{'cutover_anchor':self.approval})),[])
            for path,value in ((checker,'# modified checker\n'),(document,'# modified route\n'),
                               (testpath,'# omitted historical test\n'+marker),(self.OTHER,'invented data\n')):
                mutated=self.change(resolved,path,value)
                badhead=self.merged(historical,public,tree=self.git('rev-parse',mutated+'^{tree}'))
                bad,badmerge=self.event(historical,badhead,g.JIRRM_BOOTSTRAP_BRANCH,g.JIRRM_DEV)
                self.assertEqual(self.evaluate(bad,badmerge,**kw),[],path)
            extra=self.change(head,self.MODULE,'extra task\n')
            bad,badmerge=self.event(historical,extra,g.JIRRM_BOOTSTRAP_BRANCH,g.JIRRM_DEV)
            self.assertEqual(self.evaluate(bad,badmerge,**kw),[])
            forged=self.merged(historical,head,'forged trial',tree=self.git('rev-parse',public+'^{tree}'))
            bad,badmerge=self.event(historical,head,g.JIRRM_BOOTSTRAP_BRANCH,g.JIRRM_DEV,merge=forged)
            self.assertEqual(self.evaluate(bad,badmerge,**kw),[])
            updated=self.change(public,self.OTHER,'different latest main\n')
            self.git('update-ref','refs/remotes/origin/main',updated)
            self.git('checkout','--detach','-q',merge)
            self.assertEqual(self.evaluate(event,merge,**kw),[])

    def test_retained_test_public_sync_exact_reconstruction_only(self):
        test = 'engineering/governance_test.py'
        marker = "if __name__ " + "== '__main__':\n    pass\n"
        retained = 'class ' + 'MQGNamingProfileTest:\n    pass\n\n'
        stable = '\n# stable one\n# stable two\n# stable three\n\n'
        historical = self.change(self.research,test,retained+marker)
        public = self.change(self.approval,test,'# public tests original\n'+stable+marker)
        resolved = self.change(public,self.LEGACY,'legacy\n')
        resolved = self.change(resolved,test,'# public tests original\n'+stable+retained+marker)
        target = self.merged(historical,public,tree=self.git('rev-parse',resolved+'^{tree}'))
        record = self.change(public,'governance/cutover.md','real cutover fixture\n')
        latest = self.change(record,test,'# public tests revised\n'+stable+marker)
        self.git('update-ref','refs/remotes/origin/main',latest)
        kw = {'research_anchor':historical,'governance_anchor':self.approval,'cutover_anchor':record}
        event,trial = self.event(target,latest,'main',g.JIRRM_DEV)
        self.assertEqual(self.evaluate(event,trial,**kw),[test,'governance/cutover.md'])
        self.assertEqual(self.evaluate(event,trial,**(kw|{'cutover_anchor':False})),[])
        self.assertEqual(self.evaluate(event,trial,**(kw|{'governance_anchor':False})),[])
        # Reconstructed historic class survives the exact clean Git merge.
        self.assertEqual(self.git('show',trial+':'+test),
                         ('# public tests revised\n'+stable+retained+marker).rstrip())
        forged_tree = self.git('rev-parse',self.change(trial,test,'# public tests revised\n'+stable+marker)+'^{tree}')
        forged = self.merged(target,latest,tree=forged_tree)
        bad,badtrial = self.event(target,latest,'main',g.JIRRM_DEV,merge=forged)
        self.assertEqual(self.evaluate(bad,badtrial,**kw),[])
        modified = self.change(target,test,'# public tests original\n'+stable+retained.replace('pass','print(1)')+marker)
        bad,badtrial = self.event(modified,latest,'main',g.JIRRM_DEV)
        self.assertEqual(self.evaluate(bad,badtrial,**kw),[])
        extra = self.change(target,test,'# public tests original\n'+stable+retained+'class Extra:\n    pass\n\n'+marker)
        bad,badtrial = self.event(extra,latest,'main',g.JIRRM_DEV)
        self.assertEqual(self.evaluate(bad,badtrial,**kw),[])
        # Even if the candidate trial retains the correct class, other
        # source/trial differences are not accepted.
        forged_tree = self.git('rev-parse',self.change(trial,'governance/cutover.md','tampered\n')+'^{tree}')
        forged = self.merged(target,latest,tree=forged_tree)
        bad,badtrial = self.event(target,latest,'main',g.JIRRM_DEV,merge=forged)
        self.assertEqual(self.evaluate(bad,badtrial,**kw),[])
        # A legitimate later exact upgrade also preserves the same class.
        synced = self.merged(target,latest,'actual first sync fixture')
        newer = self.change(latest,test,'# public tests further revised\n'+stable+marker)
        self.git('update-ref','refs/remotes/origin/main',newer)
        good,goodtrial = self.event(synced,newer,'main',g.JIRRM_DEV)
        self.assertEqual(self.evaluate(good,goodtrial,**kw),[test])
        # Stale source, repeated use and non-main route all fail.
        self.git('checkout','--detach','-q',trial)
        self.assertEqual(self.evaluate(event,trial,**kw),[])
        self.git('update-ref','refs/remotes/origin/main',latest)
        repeated,repeatedtrial = self.event(synced,latest,'main',g.JIRRM_DEV)
        self.assertEqual(self.evaluate(repeated,repeatedtrial,**kw),[])
        self.git('update-ref','refs/remotes/origin/main',newer)
        bad,badtrial = self.event(synced,newer,'JIRRM/task',g.JIRRM_DEV)
        self.assertEqual(self.evaluate(bad,badtrial,**kw),[])
        # Criss-cross shared parents cannot establish a unique common base.
        left=self.change(latest,'docs/left.md','left')
        right=self.change(latest,'docs/right.md','right')
        first=self.merged(left,right,'criss one')
        second=self.merged(right,left,'criss two')
        bad,badtrial=self.event(first,second,'main',g.JIRRM_DEV)
        with self.assertRaises(ValueError):
            self.evaluate(bad,badtrial,**kw)

    def test_protected_sync_preserves_exact_registered_fields_and_historic_prefix(self):
        registry,doc='governance/governance_registry.json','governance/proposals.md'
        prior=[{'id':'R-IRRM-001','version':'v0.2'},
               {'id':'R-JR02-001','version':'v0.3'},
               {'id':'R-RICM-001','version':'v0.3'}]
        versions=(('R-IRRM-001','v0.3'),('R-JR02-001','v0.4'),('R-JR02-001','v0.5'),('R-RICM-001','v0.4'))
        appended=[{'id':i,'version':v,'status':'candidate','activation_status':'not_started',
                   'candidate_commit':None} for i,v in versions]
        base_rows=[{'id':'historical-main'}]
        historical_rows=base_rows+[{'id':'historical-jr-retained'}]
        def registry_text(rows,field=None):
            payload={'proposals':rows,'stable':list(range(12))}
            if field is not None:payload['prospective_proposals']=field
            return json.dumps(payload,ensure_ascii=False,indent=2)+'\n'
        prefix='# main historical records\n\n# stable text 1\n# stable text 2\n# stable text 3\n\n'
        target_prefix=prefix.replace('# main historical records','# main plus old JR historical records')
        heading='## 前瞻候选版本登记\n'
        old_suffix=heading+'\nOld rows retained.\n'
        new_suffix=old_suffix+'New exact reviewed candidates.\n'
        absent=self.change(self.approval,registry,registry_text(base_rows))
        absent=self.change(absent,doc,prefix+'# pending registry\n')
        public=self.change(absent,registry,registry_text(base_rows,prior))
        public=self.change(public,doc,prefix+old_suffix)
        local=self.change(public,self.LEGACY,'legacy\n')
        local=self.change(local,registry,registry_text(historical_rows,prior))
        local=self.change(local,doc,target_prefix+old_suffix)
        target=self.merged(self.research,public,tree=self.git('rev-parse',local+'^{tree}'))
        record=self.change(public,'governance/cutover.md','cutover fixture')
        latest=self.change(record,registry,registry_text(base_rows,prior+appended))
        latest=self.change(latest,doc,prefix+new_suffix)
        source=self.merged(target,latest)
        self.git('update-ref','refs/remotes/origin/main',latest)
        self.git('update-ref','refs/remotes/origin/JIRRM/dev',target)
        def scope(a,b):
            return {p:(self.git('rev-parse',a+':'+p),self.git('rev-parse',b+':'+p)) for p in (registry,doc)}
        original_scope,revision_scope=scope(absent,public),scope(public,latest)
        event,trial=self.event(target,source,g.JIRRM_PUBLIC_SYNC_BRANCH,g.JIRRM_DEV)
        env={'GITHUB_SHA':trial,'GITHUB_REPOSITORY':self.repo['full_name'],'GITHUB_EVENT_NAME':'pull_request'}
        with patch.object(g,'REVIEWED_PROSPECTIVE_RECORD_BLOBS',original_scope), patch.object(
                g,'REVIEWED_PROSPECTIVE_REVISION_BLOBS',revision_scope), patch.object(
                g,'REVIEWED_PROSPECTIVE_REVISION_VERSIONS',versions), patch.object(
                g,'JIRRM_CUTOVER_ANCHOR',record), patch.dict(os.environ,env):
            common,declared,applied=g._trial_merge_changes(self.root,target,latest,source)
            self.assertEqual(common,public)
            trees=[g._gate_tree(self.root,x) for x in (common,target,latest,source)]
            self.assertTrue(g._jirrm_retained_prospective_sync(self.root,common,target,latest,source,declared,applied,trees))
            self.assertEqual(set(g._jirrm_pr_paths(self.root,event,research_anchor=self.research,
                                                   public_anchor=self.public,governance_anchor=self.approval)),
                             {doc,registry,'governance/cutover.md'})
            self.assertTrue(g._prospective_non_governance_pr_matches(self.root,event,trial,self.repo['full_name']))
            self.assertEqual(json.loads(self.git('show',source+':'+registry))['proposals'],historical_rows)
            self.assertEqual(self.git('show',source+':'+doc),(target_prefix+new_suffix).rstrip())
            for path,value in (
                (registry,registry_text(base_rows,prior+appended)), # dropped historical payload
                (registry,registry_text(historical_rows,appended)), # dropped old prospective rows
                (doc,prefix+new_suffix), # dropped historical prefix
                (doc,target_prefix+new_suffix+heading), # duplicate title
                (doc,target_prefix+old_suffix)): # stale prior suffix
                forged=self.change(source,path,value)
                forged_trees=trees[:-1]+[g._gate_tree(self.root,forged)]
                self.assertFalse(g._jirrm_retained_prospective_sync(self.root,common,target,latest,forged,
                                                                  declared,applied,forged_trees),path)
            self.assertFalse(g._jirrm_retained_prospective_sync(self.root,common,target,latest,source,
                                                              declared-{doc},applied,trees))
            # The public successor itself must be the exact independently
            # locked pair, not a lookalike with additional document content.
            changed_main=self.change(latest,doc,prefix+new_suffix+'Extra mutation.\n')
            changed_trees=trees[:2]+[g._gate_tree(self.root,changed_main),trees[-1]]
            self.assertFalse(g._jirrm_retained_prospective_sync(self.root,common,target,changed_main,source,
                                                              declared,applied,changed_trees))

    def test_protected_public_sync_merge_exact_current_parents_and_tree(self):
        test = 'engineering/governance_test.py'
        marker = "if __name__ " + "== '__main__':\n    pass\n"
        retained = 'class ' + 'MQGNamingProfileTest:\n    pass\n\n'
        stable = '\n# stable one\n# stable two\n# stable three\n\n'
        historical = self.change(self.research,test,retained+marker)
        public = self.change(self.approval,test,'# public original\n'+stable+marker)
        resolved = self.change(public,self.LEGACY,'legacy\n')
        resolved = self.change(resolved,test,'# public original\n'+stable+retained+marker)
        target = self.merged(historical,public,tree=self.git('rev-parse',resolved+'^{tree}'))
        record = self.change(public,'governance/cutover.md','cutover fixture\n')
        latest = self.change(record,test,'# public revised\n'+stable+marker)
        self.git('update-ref','refs/remotes/origin/main',latest)
        self.git('update-ref','refs/remotes/origin/JIRRM/dev',target)
        source = self.merged(target,latest,'strict sync source')
        event,trial = self.event(target,source,g.JIRRM_PUBLIC_SYNC_BRANCH,g.JIRRM_DEV)
        kw = {'research_anchor':historical,'governance_anchor':self.approval,'cutover_anchor':record}
        expected=[test,'governance/cutover.md']
        self.assertEqual(self.evaluate(event,trial,**kw),expected)
        self.assertEqual(self.evaluate(event,trial,**(kw|{'cutover_anchor':False})),[])
        self.assertEqual(self.evaluate(event,trial,**(kw|{'governance_anchor':False})),[])
        proof=dict(pr=1,state='open',changed=expected,same_repository=True,jirrm_route_verified=True)
        with patch.object(g,'JIRRM_GOVERNANCE_ANCHOR',self.approval), patch.object(g,'JIRRM_CUTOVER_ANCHOR',record):
            self.assertTrue(g.valid_branch_path(g.JIRRM_PUBLIC_SYNC_BRANCH,g.JIRRM_DEV,**proof))
            self.assertFalse(g.valid_branch_path(g.JIRRM_PUBLIC_SYNC_BRANCH,'IRRM/dev',**proof))
            self.assertFalse(g.valid_branch_path('JIRRM/task',g.JIRRM_DEV,**proof))
        # Source reversal, extra source commit or manual source change fail.
        extra = self.change(source,self.MODULE,'new task never part of sync\n')
        reversed_source = self.merged(latest,target,tree=self.git('rev-parse',source+'^{tree}'))
        edited = self.change(source,test,'# public revised\n'+stable+marker)
        manual_source = self.merged(target,latest,tree=self.git('rev-parse',edited+'^{tree}'))
        extra_tree=self.git('rev-parse',extra+'^{tree}')
        extra_merge=self.merged(target,latest,tree=extra_tree)
        for badsrc in (extra,reversed_source,manual_source,extra_merge):
            bad,badtrial=self.event(target,badsrc,g.JIRRM_PUBLIC_SYNC_BRANCH,g.JIRRM_DEV)
            self.assertEqual(self.evaluate(bad,badtrial,**kw),[])
        forged_tree=self.git('rev-parse',self.change(trial,'governance/cutover.md','tamper')+'^{tree}')
        forged=self.merged(target,source,tree=forged_tree)
        bad,badtrial=self.event(target,source,g.JIRRM_PUBLIC_SYNC_BRANCH,g.JIRRM_DEV,merge=forged)
        self.assertEqual(self.evaluate(bad,badtrial,**kw),[])
        # Target changes or source no longer contains latest public main.
        advanced=self.change(target,self.MODULE,'legitimate target update')
        self.git('update-ref','refs/remotes/origin/JIRRM/dev',advanced)
        self.git('checkout','--detach','-q',trial)
        self.assertEqual(self.evaluate(event,trial,**kw),[])
        self.git('update-ref','refs/remotes/origin/JIRRM/dev',target)
        newer=self.change(latest,test,'# public newer\n'+stable+marker)
        self.git('update-ref','refs/remotes/origin/main',newer)
        self.git('checkout','--detach','-q',trial)
        self.assertEqual(self.evaluate(event,trial,**kw),[])
        # A new legitimate source from the current target and latest main
        # continues to work without weakening up-to-date branch protection.
        synced=self.merged(target,source,'accepted sync fixture')
        self.git('update-ref','refs/remotes/origin/JIRRM/dev',synced)
        next_source=self.merged(synced,newer,'second exact sync')
        good,goodtrial=self.event(synced,next_source,g.JIRRM_PUBLIC_SYNC_BRANCH,g.JIRRM_DEV)
        self.assertEqual(self.evaluate(good,goodtrial,**kw),[test])
        stale,staletrial=self.event(synced,source,g.JIRRM_PUBLIC_SYNC_BRANCH,g.JIRRM_DEV)
        self.assertEqual(self.evaluate(stale,staletrial,**kw),[])
        bad,badtrial=self.event(synced,next_source,'JIRRM/task',g.JIRRM_DEV)
        self.assertEqual(self.evaluate(bad,badtrial,**kw),[])
        # No unique common base is a hard failure even if a trial tree can
        # be computed; such a graph cannot be a current-base two-parent sync.
        left=self.change(latest,'docs/left.md','left')
        right=self.change(latest,'docs/right.md','right')
        one=self.merged(left,right,'criss one')
        two=self.merged(right,left,'criss two')
        self.git('update-ref','refs/remotes/origin/JIRRM/dev',one)
        bad,badtrial=self.event(one,two,g.JIRRM_PUBLIC_SYNC_BRANCH,g.JIRRM_DEV)
        with self.assertRaises(ValueError):
            self.evaluate(bad,badtrial,**kw)

    def test_cutover_anchor_requires_actual_synced_ancestry(self):
        head=self.change(self.synced,self.MODULE,'candidate task\n')
        event,merge=self.event(self.synced,head,'JIRRM/task',g.JIRRM_DEV)
        self.assertEqual(self.evaluate(event,merge,cutover_anchor=None),[])
        later=self.change(self.approval,'governance/cutover.md','verified cutover fixture\n')
        self.git('update-ref','refs/remotes/origin/main',later)
        self.git('checkout','--detach','-q',merge)
        self.assertEqual(self.evaluate(event,merge,cutover_anchor=later),[])
        # Public synchronization is the non-circular route to the new anchor.
        event,merge=self.event(self.synced,later,'main',g.JIRRM_DEV)
        self.assertTrue(self.evaluate(event,merge,cutover_anchor=None))
        synced=self.merged(self.synced,later,'sync cutover')
        task=self.change(synced,self.MODULE,'candidate task\n')
        event,merge=self.event(synced,task,'JIRRM/task',g.JIRRM_DEV)
        self.assertEqual(self.evaluate(event,merge,cutover_anchor=later),[self.MODULE])
        event,merge=self.event(self.synced,task,g.JIRRM_DEV,'release/v0.0.5')
        self.assertEqual(self.evaluate(event,merge,cutover_anchor=later),[])
        event,merge=self.event(synced,task,g.JIRRM_DEV,'release/v0.0.5')
        self.assertEqual(self.evaluate(event,merge,cutover_anchor=later),[self.MODULE])

    def test_module_public_sync_explicit_per_module_graph_and_scope(self):
        testpath = 'engineering/governance_test.py'
        checker = 'engineering/governance_check.py'
        document = 'governance/branch-management.md'
        marker = "if __name__ " + "== '__main__':\n    pass\n"
        retained = 'class ' + 'MQGNamingProfileTest:\n    pass\n\n'
        core = ('CORE/sync-public-baseline', 'CORE/dev')
        self.assertEqual(set(g.MODULE_PUBLIC_SYNC_PUBLIC_DIGESTS), {core})
        for route, original_lock in g.MODULE_PUBLIC_SYNC_RULES.items():
            with self.subTest(route=route):
                retain = original_lock[-1]
                historical = self.change(self.research, testpath,
                    (retained if retain else '# old tests\n') + marker)
                public = self.change(self.approval, testpath, '# public tests\n' + marker)
                public = self.change(public, checker, '# approved checker\n')
                public = self.change(public, document, '# approved route\n')
                public = self.change(public, self.MODULE, '# public JIRRM path\n')
                self.git('update-ref','refs/remotes/origin/main',public)
                resolved = self.change(public,self.LEGACY,'legacy\n')
                if retain:
                    resolved = self.change(resolved,testpath,
                        '# public tests\n'+retained+marker)
                head = self.merged(historical,public,'module sync fixture',tree=self.git('rev-parse',resolved+'^{tree}'))
                event,merge=self.event(historical,head,*route)
                pd=g._jirrm_bootstrap_digest(g._gate_tree(self.root,public))
                rd=g._jirrm_bootstrap_digest(g._gate_tree(self.root,head))
                common=self.git('merge-base',historical,public)
                lock=(historical,common,rd,retain)
                def proof(event,merge):
                    env={'GITHUB_SHA':merge,'GITHUB_REPOSITORY':self.repo['full_name'],'GITHUB_EVENT_NAME':'pull_request'}
                    with patch.dict(os.environ,env):
                        return g._module_public_sync_paths(self.root,event)
                route_digests = {route:pd} if route == core else {}
                shared_digest = '0'*64 if route == core else pd
                with patch.object(g,'MODULE_PUBLIC_SYNC_RULES',{route:lock}), \
                     patch.object(g,'MODULE_PUBLIC_SYNC_PUBLIC_ANCHOR',self.approval), \
                     patch.object(g,'MODULE_PUBLIC_SYNC_PUBLIC_DIGEST',shared_digest), \
                     patch.object(g,'MODULE_PUBLIC_SYNC_PUBLIC_DIGESTS',route_digests):
                    paths=proof(event,merge)
                    self.assertIn(self.MODULE,paths)
                    if route == core:
                        # A matching shared digest cannot bypass the CORE-specific lock.
                        with patch.object(g,'MODULE_PUBLIC_SYNC_PUBLIC_DIGEST',pd), \
                             patch.dict(g.MODULE_PUBLIC_SYNC_PUBLIC_DIGESTS,{route:'0'*64}):
                            self.assertEqual(proof(event,merge),[])
                    args={'pr':800,'state':'open','changed':paths,'same_repository':True}
                    self.assertTrue(g.valid_branch_path(*route,**args,module_public_sync_verified=True))
                    self.assertFalse(g.valid_branch_path(*route,**args))
                    self.assertFalse(g.valid_branch_path(route[0].split('/')[0]+'/ordinary',route[1],
                                                        **args,module_public_sync_verified=True))
                    for kind in ('draft','closed','fork','wrong-base','wrong-ref'):
                        bad=copy.deepcopy(event);pr=bad['pull_request']
                        if kind=='draft': pr['draft']=True
                        elif kind=='closed': pr['state']='closed'
                        elif kind=='fork': pr['head']['repo']['id']=456
                        elif kind=='wrong-base': pr['base']['sha']=self.research
                        else: pr['head']['ref']='UNAPPROVED/sync'
                        self.assertEqual(proof(bad,merge),[],kind)
                    with patch.dict(g.MODULE_PUBLIC_SYNC_RULES,{route:(historical,'0'*40,rd,retain)}):
                        self.assertEqual(proof(event,merge),[])
                    with patch.dict(g.MODULE_PUBLIC_SYNC_RULES,{route:(historical,common,'0'*64,retain)}):
                        self.assertEqual(proof(event,merge),[])
                    wrong_test='# altered public/historical test\n'+marker
                    for path,value in ((checker,'# modified checker\n'),(document,'# modified route\n'),
                                       (testpath,wrong_test),(self.MODULE,'invented data\n'),
                                       ('research/UNAPPROVED/extra.py','leaked module\n')):
                        mutated=self.change(resolved,path,value)
                        badhead=self.merged(historical,public,tree=self.git('rev-parse',mutated+'^{tree}'))
                        bad,badmerge=self.event(historical,badhead,*route)
                        self.assertEqual(proof(bad,badmerge),[],path)
                    extra=self.change(head,self.OTHER,'extra task\n')
                    bad,badmerge=self.event(historical,extra,*route)
                    self.assertEqual(proof(bad,badmerge),[])
                    forged=self.merged(historical,head,'forged trial',tree=self.git('rev-parse',public+'^{tree}'))
                    bad,badmerge=self.event(historical,head,*route,merge=forged)
                    self.assertEqual(proof(bad,badmerge),[])
                    updated=self.change(public,self.OTHER,'different latest main\n')
                    self.git('update-ref','refs/remotes/origin/main',updated)
                    self.git('checkout','--detach','-q',merge)
                    self.assertEqual(proof(event,merge),[])

    def test_trial_objects_omission_invention_and_replacement(self):
        head=self.change(self.synced,self.MODULE,'fixture\n')
        extra=self.change(head,self.OTHER,'unrelated\n')
        wrong=self.change(head,self.MODULE,'wrong object\n')
        for variant in (self.synced,extra,wrong):
            forged=self.merged(self.synced,head,'fabricated',tree=self.git('rev-parse',variant+'^{tree}'))
            event,merge=self.event(self.synced,head,'JIRRM/task',g.JIRRM_DEV,merge=forged)
            self.assertEqual(self.evaluate(event,merge),[])

    def test_source_hidden_revert(self):
        outside=self.change(self.synced,self.OTHER,'other module\n')
        reverted=self.change(outside,self.OTHER)
        head=self.change(reverted,self.MODULE,'fixture\n')
        event,merge=self.event(self.synced,head,'JIRRM/task',g.JIRRM_DEV)
        self.assertEqual(self.evaluate(event,merge),[])

    def test_governance_diagnostic_preserves_text_across_console_encodings(self):
        import io
        message = 'PR 目标不匹配：研究路径。'
        for encoding in ('utf-8', 'cp1252', 'ascii'):
            with self.subTest(encoding=encoding):
                buffer = io.BytesIO()
                stream = io.TextIOWrapper(buffer, encoding=encoding, errors='strict', newline='\n')
                with patch.object(sys, 'stdout', stream):
                    g._print_diagnostic(message)
                stream.flush()
                rendered = buffer.getvalue().decode(encoding).rstrip('\n')
                self.assertEqual(rendered, message.encode(encoding, 'backslashreplace').decode(encoding))
                if encoding == 'utf-8':
                    self.assertEqual(rendered, message)
                else:
                    self.assertTrue(rendered.startswith('PR '))
                    self.assertIn(r'\u', rendered)
                stream.detach()

    def test_other_module_owned_path_and_hidden_history(self):
        jr=self.change(self.synced,self.MODULE,'temporarily modified\n')
        revert=self.change(jr,self.MODULE)
        hidden=self.change(revert,self.OTHER,'ordinary module data\n')
        clean=self.change(self.synced,self.OTHER,'ordinary unmodified\n')
        path=self.root/'fixture-event.json'
        for owner in ('CORE','ENG','IRRM','RICM'):
            self.assertFalse(g.valid_branch_path(owner+'/task',owner+'/dev',changed=[self.MODULE]))
            self.assertFalse(g.valid_branch_path(owner+'/task',owner+'/dev',changed=[self.LEGACY]))
            self.assertTrue(g.valid_branch_path(owner+'/task',owner+'/dev',changed=[self.OTHER]))
            self.assertTrue(g.valid_branch_path('main',owner+'/dev',changed=[self.MODULE]))
            for source,expected in ((hidden,True),(clean,False)):
                event,merge=self.event(self.synced,source,owner+'/task',owner+'/dev')
                self.git('update-ref','refs/remotes/origin/'+owner+'/dev',self.synced)
                path.write_text(json.dumps(event),encoding='utf-8')
                env={'GITHUB_SHA':merge,'GITHUB_REPOSITORY':self.repo['full_name'],'GITHUB_EVENT_NAME':'pull_request',
                     'GITHUB_EVENT_PATH':str(path),'GITHUB_HEAD_REF':owner+'/task','GITHUB_BASE_REF':owner+'/dev'}
                with patch.dict(os.environ,env),patch.object(g,'ROOT',self.root), \
                     patch.object(g,'load_registry',return_value={'branch_exceptions':[]}), \
                     patch.object(g,'check_registry',return_value=[]),patch.object(sys,'argv',['governance_check']):
                    self.assertIs(bool(g.main()),expected)
        self.assertTrue(g.valid_branch_path('IRRM/dev','release/v0.0.5',changed=[self.LEGACY]))

    def test_case_aliases_and_reverted_case_history(self):
        aliases=('research/jirrm/validation/fixture.py','Modules/IRRM/extensions/jirrm/docs/legacy.md')
        for alias in aliases:
            self.assertTrue(g._jirrm_touched_path(alias))
            self.assertFalse(g._jirrm_safe_path(alias,g.JIRRM_DIRECTORY))
            # No Windows filesystem case-sensitive assumptions: create
            # synthetic Git blobs at distinct paths by using the index.
            self.git('checkout','--detach','-q',self.synced)
            oid=self.git('rev-parse',self.approval+':docs/approved.md')
            self.git('update-index','--add','--cacheinfo','100644,'+oid+','+alias)
            self.git('commit','-qm','case alias')
            bad=self.git('rev-parse','HEAD')
            self.git('update-index','--force-remove','--',alias)
            self.git('commit','-qm','remove case alias')
            reverted=self.git('rev-parse','HEAD')
            self.assertTrue(g._jirrm_wrong_owner_history(self.root,self.synced,bad))
            self.assertTrue(g._jirrm_wrong_owner_history(self.root,self.synced,reverted))
            for owner in ('CORE','ENG','IRRM','RICM'):
                self.assertFalse(g.valid_branch_path(owner+'/task',owner+'/dev',changed=[alias]))
                self.assertFalse(g.valid_branch_path(owner+'/task',owner+'/dev',
                                                     changed=[self.OTHER],jirrm_wrong_owner=True))

    def test_modes_path_escape_and_reverted_nonplain_edge(self):
        for unsafe in ('research/JIRRM/../IRRM/f','research/JIRRM/a\\b','research/JIRRM//a',
                       'research/JIRRM/a:b','research/JIRRM/'):
            self.assertFalse(g._jirrm_safe_path(unsafe,g.JIRRM_DIRECTORY))
        head=self.change(self.synced,self.MODULE,'ordinary\n')
        oid=self.git('rev-parse',head+':'+self.MODULE)
        self.git('update-index','--cacheinfo','120000,'+oid+','+self.MODULE)
        self.git('commit','-qm','temporary symlink')
        self.git('update-index','--cacheinfo','100644,'+oid+','+self.MODULE)
        self.git('commit','-qm','restore')
        self.assertFalse(g._jirrm_source_history_ok(self.root,self.synced,self.git('rev-parse','HEAD'),g.JIRRM_DIRECTORY))
        self.git('checkout','--detach','-q',self.synced)
        self.git('update-index','--add','--cacheinfo','160000,'+head+','+self.MODULE)
        self.git('commit','-qm','temporary gitlink')
        self.assertFalse(g._jirrm_source_history_ok(self.root,self.synced,self.git('rev-parse','HEAD'),g.JIRRM_DIRECTORY))

    def test_release_requires_shared_history_and_never_locked_release(self):
        head=self.change(self.synced,self.MODULE,'fixture\n')
        event,merge=self.event(self.synced,head,g.JIRRM_DEV,'release/v0.0.4')
        self.assertEqual(self.evaluate(event,merge),[])
        event,merge=self.event(self.approval,head,g.JIRRM_DEV,'release/v0.0.5')
        self.assertEqual(self.evaluate(event,merge),[])

    def test_release_after_module_sync_of_newer_public_history(self):
        module = self.change(self.synced, self.MODULE, 'module validation\n')
        newer = self.change(self.approval, 'docs/newer.md', 'newer public\n')
        release = self.merged(self.synced, newer, 'release public sync')
        source = self.merged(module, newer, 'JIRRM public sync')
        event, merge = self.event(release, source, g.JIRRM_DEV, 'release/v0.0.5')
        self.assertEqual(self.evaluate(event, merge), [self.MODULE])
        # Parent order cannot decide whether already-integrated data is new.
        reversed_source = self.merged(newer, module, 'same public sync, parents reversed')
        event, merge = self.event(release, reversed_source, g.JIRRM_DEV, 'release/v0.0.5')
        self.assertEqual(self.evaluate(event, merge), [self.MODULE])
        # Still reject a public commit absent from the actual release.
        event, merge = self.event(self.synced, source, g.JIRRM_DEV, 'release/v0.0.5')
        self.assertEqual(self.evaluate(event, merge), [])
        # Identical or reverted outside changes in unique module history
        # cannot be made acceptable by later importing the public ancestor.
        alias = self.change(module, 'docs/newer.md', 'newer public\n')
        alias_source = self.merged(alias, newer, 'identical outside source change')
        event, merge = self.event(release, alias_source, g.JIRRM_DEV, 'release/v0.0.5')
        self.assertEqual(self.evaluate(event, merge), [])
        outside = self.change(module, self.OTHER, 'hidden outside change\n')
        restored = self.change(outside, self.OTHER)
        hidden = self.merged(restored, newer, 'hidden outside history')
        event, merge = self.event(release, hidden, g.JIRRM_DEV, 'release/v0.0.5')
        self.assertEqual(self.evaluate(event, merge), [])
        # A hand-edited sync tree is not an exact automatic merge. Restore
        # the added object afterwards so the net release scope looks valid.
        changed = self.change(source, self.OTHER, 'hand-edited sync\n')
        forged = self.merged(module, newer, 'tampered sync',
                             tree=self.git('rev-parse', changed+'^{tree}'))
        undone = self.change(forged, self.OTHER)
        event, merge = self.event(release, undone, g.JIRRM_DEV, 'release/v0.0.5')
        self.assertEqual(self.evaluate(event, merge), [])

    def test_release_distinct_clean_shared_sync_and_source_scope(self):
        release=self.merged(self.research,self.approval,'distinct release sync')
        head=self.change(self.synced,self.MODULE,'fixture\n')
        self.assertEqual(len(self.git('merge-base','--all',release,head).splitlines()),2)
        event,merge=self.event(release,head,g.JIRRM_DEV,'release/v0.0.5')
        self.assertEqual(self.evaluate(event,merge),[self.MODULE])
        bad=self.change(head,self.OTHER,'unrelated scope\n')
        event,merge=self.event(release,bad,g.JIRRM_DEV,'release/v0.0.5')
        self.assertEqual(self.evaluate(event,merge),[])
        wrong=self.change(self.synced,self.OTHER,'illicit shared history\n')
        forged=self.merged(self.research,self.approval,'tampered sync',tree=self.git('rev-parse',wrong+'^{tree}'))
        undo=self.change(forged,self.OTHER)
        head=self.change(undo,self.MODULE,'fixture again\n')
        event,merge=self.event(release,head,g.JIRRM_DEV,'release/v0.0.5')
        self.assertEqual(self.evaluate(event,merge),[])

if __name__ == '__main__':
    unittest.main()
