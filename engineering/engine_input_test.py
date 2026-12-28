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
EXAMPLE = ROOT / 'research/IRRM/proposals/RP-004/v0.3/example'


class EngineInputTest(unittest.TestCase):
    def fixture(self):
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
        return data, archive, evaluation

    def test_frozen_synthetic_archive(self):
        data, archive, evaluation = self.fixture()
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

    def test_external_json_rejected_before_evaluation(self):
        data, _, _ = self.fixture()
        raw = json.dumps(data, ensure_ascii=False)
        # 保留合法值在最后，证明拒绝重复键而非依赖下游字段类型检查。
        actor = json.dumps(data['evaluation']['actor'], ensure_ascii=False)
        evaluation = json.dumps(data['evaluation'], ensure_ascii=False)
        bad_evaluation = evaluation.replace('"actor": ' + actor,
                                            '"actor": "conflicting-actor", "actor": ' + actor, 1)
        self.assertNotEqual(bad_evaluation, evaluation)
        nested = raw.replace(evaluation, bad_evaluation, 1)
        self.assertNotEqual(nested, raw)
        cases = [
            ('duplicate-top', '{"evaluation": null, ' + raw[1:], 'duplicate JSON key'),
            ('duplicate-nested', nested, 'duplicate JSON key'),
            ('float', '{"extra": 1.25, ' + raw[1:], 'non-exact JSON number'),
            ('nan', '{"extra": NaN, ' + raw[1:], 'non-exact JSON number'),
            ('infinity', '{"extra": Infinity, ' + raw[1:], 'non-exact JSON number'),
            ('negative-infinity', '{"extra": -Infinity, ' + raw[1:], 'non-exact JSON number'),
            ('oversize', '{"extra": "' + ('x' * 4000000) + '", ' + raw[1:], 'JSON too large'),
        ]
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'input.json'
            destination = Path(directory) / 'output.json'
            env = dict(os.environ, PYTHONOPTIMIZE='2')
            cmd = [sys.executable, '-m', 'engineering', 'engine', '--input', str(source),
                   '--out', str(destination)]
            for name, invalid, message in cases:
                with self.subTest(name=name):
                    source.write_text(invalid, encoding='utf-8')
                    run = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True)
                    self.assertNotEqual(run.returncode, 0)
                    self.assertIn(message.encode('utf-8'), run.stderr)
                    self.assertFalse(destination.exists(), '非法输入不得生成归档')
                    destination.write_bytes(b'keep-existing')
                    try:
                        run = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True)
                        self.assertNotEqual(run.returncode, 0)
                        self.assertIn(message.encode('utf-8'), run.stderr)
                        self.assertEqual(destination.read_bytes(), b'keep-existing')
                    finally:
                        destination.unlink()


if __name__ == '__main__':
    unittest.main()
