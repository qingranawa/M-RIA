"""使用临时目录验证基线检查器识别缺失、替换和非法路径。"""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
import baseline_check as checker


class BaselineCheckTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.previous = checker.ROOT, checker.REGISTRY, checker.EXPECTED_REGISTRY_SHA256
        checker.ROOT = self.root
        checker.REGISTRY = self.root / 'registry.json'
        self.path = self.root / 'frozen.txt'
        self.path.write_bytes(b'original')
        self.entry = {'path': 'frozen.txt', 'sha256': hashlib.sha256(b'original').hexdigest()}
        self.write_registry()

    def tearDown(self):
        checker.ROOT, checker.REGISTRY, checker.EXPECTED_REGISTRY_SHA256 = self.previous
        self.temp.cleanup()

    def write_registry(self):
        checker.REGISTRY.write_text(json.dumps({'entries': [self.entry]}), encoding='utf-8')
        checker.EXPECTED_REGISTRY_SHA256 = checker.digest(checker.REGISTRY)

    def test_unchanged_and_new_file(self):
        (self.root / 'new-version.txt').write_text('new', encoding='utf-8')
        self.assertTrue(checker.check()['passed'])

    def test_modified_or_replaced(self):
        self.path.write_bytes(b'changed')
        self.assertFalse(checker.check()['passed'])

    def test_moved_or_deleted(self):
        self.path.rename(self.root / 'moved.txt')
        self.assertFalse(checker.check()['passed'])

    def test_path_escape(self):
        self.entry['path'] = '../outside'
        self.write_registry()
        self.assertFalse(checker.check()['passed'])

    def test_migration_requires_exact_map_and_absent_old_path(self):
        old_map_hash = checker.MAP_SHA256
        manifest = self.root / 'governance/frozen-assets-stage3.json'
        manifest.parent.mkdir()
        relocated = self.root / 'research/frozen.txt'
        relocated.parent.mkdir()
        data = {'schema':'m-ria-frozen-path-migration-1','entries':[
            {'old_path':self.entry['path'], 'new_path':'research/frozen.txt',
             'sha256':self.entry['sha256']}
        ]}
        manifest.write_text(json.dumps(data),encoding='utf8')
        checker.MAP_SHA256 = checker.digest(manifest)
        try:
            self.path.rename(relocated)
            self.assertTrue(checker.check()['passed'])
            self.path.write_bytes(relocated.read_bytes())
            with self.assertRaises(ValueError):
                checker.check()
            self.path.unlink()
            manifest.write_text('{}',encoding='utf8')
            with self.assertRaises(ValueError):
                checker.check()
        finally:
            checker.MAP_SHA256 = old_map_hash

    def test_registry_tampering(self):
        checker.REGISTRY.write_text('{"entries": []}', encoding='utf-8')
        self.assertFalse(checker.check()['passed'])


if __name__ == '__main__':
    unittest.main()
