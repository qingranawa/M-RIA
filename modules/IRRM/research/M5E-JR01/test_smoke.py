"""Portable checks of archive gating; no private archive or real data required."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

SCRIPT = Path(__file__).with_name('synthetic_smoke.py')


class ArchiveGateTest(unittest.TestCase):
    def test_untrusted_archive_is_rejected_before_code_runs(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            marker = root / 'executed'
            archive = root / 'untrusted.zip'
            with zipfile.ZipFile(archive, 'w') as z:
                z.writestr('proposals/RP-007/v0.3-errata/validate_jr01.py',
                           'from pathlib import Path\nPath(%r).write_text("executed")\n' % str(marker))
            for flags in ([], ['-OO']):
                result = subprocess.run([sys.executable, *flags, str(SCRIPT), '--jr-errata-zip', str(archive)],
                                        capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('digest mismatch', result.stderr)
                self.assertFalse(marker.exists())

    def test_missing_archive_argument_is_rejected(self):
        result = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('--jr-errata-zip', result.stderr)


if __name__ == '__main__':
    unittest.main()
