"""Checks a synthetic drill, never real study data."""
import subprocess
import sys
import unittest
from pathlib import Path


class DrillTest(unittest.TestCase):
    def test_controlled_roles_and_recovery(self):
        script = Path(__file__).with_name('access_recovery_drill.py')
        run = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        for event in ('calibration_read: PASS', 'validation_locked: PASS', 'first_record_hidden: PASS',
                      'validation_after_lock: PASS', 'snapshot_restored: PASS', 'control_unchanged: PASS'):
            self.assertIn(event, run.stdout)
        self.assertIn('APPLICATION_LAYER_ONLY', run.stdout)


if __name__ == '__main__':
    unittest.main()
