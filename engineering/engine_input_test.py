"""用冻结的合成归档验证输入包装器委托参考引擎。"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import engine_input

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / 'proposals/RP-004/v0.3/example'


class EngineInputTest(unittest.TestCase):
    def test_frozen_synthetic_archive(self):
        archive = json.loads((EXAMPLE / 'archive.json').read_text(encoding='utf-8'))
        trust = json.loads((EXAMPLE / 'trust_fixture.json').read_text(encoding='utf-8'))
        rows = archive['audit']
        configs = [{'content': row['body']['content'], 'actor': row['actor'], 'at': row['at']}
                   for row in rows if row['kind'] == 'CONFIG_REGISTER']
        def event(kind, field):
            row = next(x for x in rows if x['kind'] == kind)
            return {'content': row['body'][field], 'actor': row['actor'], 'at': row['at']}
        evaluation = next(x for x in rows if x['kind'] == 'EVALUATE')
        data = {**trust, 'configurations': configs, 'plan': event('PLAN_FREEZE', 'plan'),
                'case': event('CASE_LOCK', 'case'),
                'evaluation': {'actor': evaluation['actor'], 'at': evaluation['at']}}
        actual = engine_input.evaluate(data)
        self.assertEqual(actual['result'], evaluation['body'])
        self.assertEqual(actual['archive'], archive)
        self.assertEqual(actual['archive_sha256'], (EXAMPLE / 'archive.sha256').read_text().strip())
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'input.json'
            destination = Path(directory) / 'output.json'
            source.write_text(json.dumps(data), encoding='utf-8')
            env = dict(os.environ, PYTHONOPTIMIZE='2')
            cmd = [sys.executable, '-m', 'engineering', 'engine', '--input', str(source), '--out', str(destination)]
            run = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(json.loads(destination.read_text(encoding='utf-8')), actual)
            duplicate = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True)
            self.assertNotEqual(duplicate.returncode, 0)
            self.assertEqual(json.loads(destination.read_text(encoding='utf-8')), actual)


if __name__ == '__main__':
    unittest.main()
