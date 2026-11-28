"""ENG-002: Exercise the migration anchor against committed Git tree mutations."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('anchor', ROOT / 'engineering/baseline_anchor.py')
anchor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(anchor)


class AnchorTampering(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.old = anchor.ROOT, anchor.SOURCE
        anchor.ROOT = self.root
        self.git('init', '-q')
        self.git('config', 'user.name', 'Test')
        self.git('config', 'user.email', 'test@example.invalid')
        # 临时仓库的构造提交不依赖本机全局签名密钥或交互代理。
        self.git('config', 'commit.gpgsign', 'false')
        (self.root / 'standards').mkdir()
        (self.root / 'engineering').mkdir()
        self.file = self.root / 'standards/original.txt'
        self.file.write_bytes(b'original\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'migration')
        anchor.SOURCE = self.git('rev-parse', 'HEAD').strip()
        self.registry = self.root / 'engineering/baseline_registry.json'
        self.write_registry(hashlib.sha256(b'original\n').hexdigest())
        self.git('add', '.')
        self.git('commit', '-qm', 'register')

    def tearDown(self):
        anchor.ROOT, anchor.SOURCE = self.old
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(['git', *args], cwd=self.root, check=True, capture_output=True, text=True).stdout

    def write_registry(self, digest):
        self.registry.write_text(json.dumps({'source_commit': anchor.SOURCE, 'entries': [{'path': 'standards/original.txt', 'sha256': digest}]}))

    def commit(self):
        self.git('add', '-A')
        self.git('commit', '-qm', 'mutation')

    def test_original(self):
        self.assertTrue(anchor.check()['passed'])

    def test_modified_and_registry_synchronized(self):
        self.file.write_bytes(b'replacement\n')
        self.write_registry(hashlib.sha256(b'replacement\n').hexdigest())
        self.commit()
        failures = anchor.check()['failures']
        self.assertTrue(any('历史 Git 对象' in f for f in failures), failures)
        self.assertTrue(any('登记摘要' in f for f in failures), failures)

    def test_deleted(self):
        self.file.unlink()
        self.commit()
        self.assertFalse(anchor.check()['passed'])

    @unittest.skipIf(os.name == 'nt', 'POSIX executable mode test')
    def test_executable_mode(self):
        self.file.chmod(0o755)
        self.commit()
        self.assertFalse(anchor.check()['passed'])

    def test_removed_registry_entry(self):
        self.registry.write_text(json.dumps({'source_commit': anchor.SOURCE, 'entries': []}))
        self.assertFalse(anchor.check()['passed'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
