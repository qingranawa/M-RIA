"""Synthetic timeout coverage for frozen constructed regression subprocesses."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engineering import regression


SLEEP = [sys.executable, '-c', 'import time,sys; sys.stdout.write("partial-out"); sys.stdout.flush(); time.sleep(5)']
FAST = [sys.executable, '-c', 'print("ok")']


class RegressionTimeoutTests(unittest.TestCase):
    def test_execute_records_successful_short_command(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            completed, record = regression.execute('fast', FAST, regression.ROOT, os.environ.copy(), directory, timeout=10)
            self.assertEqual(completed.returncode, 0)
            self.assertEqual(record['exit_code'], 0)
            self.assertTrue((directory / 'fast.stdout.bin').is_file())
            self.assertIn(b'ok', (directory / 'fast.stdout.bin').read_bytes())

    def test_execute_timeout_captures_partial_output_and_reaps_child(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            with self.assertRaises(regression.RegressionTimeout) as raised:
                regression.execute('hung', SLEEP, regression.ROOT, os.environ.copy(), directory, timeout=0.3)
            error = raised.exception
            self.assertEqual(error.stage, 'hung')
            self.assertEqual(error.timeout, 0.3)
            stdout = (directory / 'hung.stdout.bin').read_bytes()
            self.assertIn(b'partial-out', stdout)
            self.assertTrue((directory / 'hung.stderr.bin').is_file())

    def test_timeout_writes_failed_summary_and_nonzero_exit(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / 'evidence'
            with patch.object(regression.sys, 'argv', ['regression', 'M1', '--out', str(out)]), \
                    patch.object(regression, 'actions_provenance', return_value=None), \
                    patch.object(regression, 'snapshot', return_value={}), \
                    patch.object(regression, 'execute', side_effect=regression.RegressionTimeout('integrity-before', 0.3, b'partial', b'')):
                self.assertEqual(regression.main(), 1)
            summary = json.loads((out / 'summary.json').read_text(encoding='utf-8'))
            self.assertFalse(summary['pass'])
            self.assertEqual(summary['timeout']['stage'], 'integrity-before')
            self.assertEqual(summary['timeout']['seconds'], 0.3)


if __name__ == '__main__':
    unittest.main()
