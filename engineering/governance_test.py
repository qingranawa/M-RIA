"""治理检查的可执行正常及负向用例。"""
import copy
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
        self.assertEqual(self.errors(data), [])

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
        good = [('CORE/001-governance-and-layout','main'), ('JR01/001-test','IRRM/dev'),
                ('IRRM/M6','IRRM/dev'), ('IRRM/dev','release/v1.2.3'),
                ('release/v1.2.3','main'), ('main','IRRM/dev')]
        for head, base in good:
            self.assertTrue(g.valid_branch_path(head, base), (head, base))
        for head, base in [('JR01/001-test','main'), ('IRRM/M6','G2/dev'),
                           ('IRRM/dev','main'), ('foo/','IRRM/dev')]:
            self.assertFalse(g.valid_branch_path(head, base), (head, base))

    def test_historical_mapping_must_match(self):
        data = copy.deepcopy(self.data)
        data['proposals'][-1]['mapping'] = 'R-JR02-001'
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


if __name__ == '__main__':
    unittest.main()
