"""Synthetic timeout coverage for frozen constructed regression subprocesses."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from engineering import regression


SLEEP = [sys.executable, '-c', 'import time,sys; sys.stdout.write("partial-out"); sys.stdout.flush(); time.sleep(5)']
FAST = [sys.executable, '-c', 'print("ok")']
DESCENDANT = r'''
import subprocess, sys, time
child = subprocess.Popen([sys.executable, "-c",
    "import time,sys; sys.stdout.write('desc-out'); sys.stdout.flush(); "
    "sys.stderr.write('desc-err'); sys.stderr.flush(); time.sleep(8)"])
open(sys.argv[1], "w", encoding="utf-8").write(str(child.pid))
sys.stdout.write("partial-out")
sys.stdout.flush()
sys.stderr.write("partial-err")
sys.stderr.flush()
sys.exit(0)
'''


def _posix_state(pid):
    # Return the one-letter process state ('R', 'S', 'Z', ...), or None if unknown.
    try:
        stat = Path(f'/proc/{pid}/stat').read_text(encoding='utf-8', errors='replace')
    except FileNotFoundError:
        if Path('/proc/self').is_dir():
            raise ProcessLookupError(pid)  # /proc exists, so the process is gone
    except OSError:
        pass
    else:
        # The command name in parentheses may itself contain ')' or spaces.
        fields = stat[stat.rfind(')') + 1:].split()
        return fields[0] if fields else None
    import subprocess
    try:
        listed = subprocess.run(['ps', '-o', 'stat=', '-p', str(pid)],
                                capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    state = listed.stdout.strip()
    if not state:
        raise ProcessLookupError(pid)
    return state[0]


def _windows_pid_alive(pid):
    # On Windows os.kill(pid, 0) terminates the process, so query it read-only.
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ctypes.get_last_error() == 5  # ERROR_ACCESS_DENIED: the process exists
    try:
        exit_code = wintypes.DWORD()
        ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))
        return bool(ok and exit_code.value == 259)  # STILL_ACTIVE
    finally:
        kernel32.CloseHandle(handle)


def _pid_alive(pid):
    if os.name == 'nt':
        return _windows_pid_alive(pid)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    # Signal 0 also succeeds for zombies; a terminated but unreaped
    # descendant (common when PID 1 does not reap orphans) is not alive.
    try:
        if _posix_state(pid) in ('Z', 'X', 'x'):
            return False
    except ProcessLookupError:
        return False
    return True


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

    def test_exited_parent_with_pipe_holding_descendant_times_out_promptly(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            pidfile = directory / 'descendant.pid'
            command = [sys.executable, '-c', DESCENDANT, str(pidfile)]
            started = time.perf_counter()
            with self.assertRaises(regression.RegressionTimeout) as raised:
                regression.execute('orphan', command, regression.ROOT, os.environ.copy(), directory, timeout=0.3)
            elapsed = time.perf_counter() - started
            self.assertLess(elapsed, 2.0, elapsed)
            error = raised.exception
            self.assertEqual(error.stage, 'orphan')
            stdout = (directory / 'orphan.stdout.bin').read_bytes()
            stderr = (directory / 'orphan.stderr.bin').read_bytes()
            self.assertIn(b'partial-out', stdout)
            self.assertTrue(pidfile.is_file())
            pid = int(pidfile.read_text(encoding='utf-8'))
            deadline = time.time() + 1.5
            while time.time() < deadline and _pid_alive(pid):
                time.sleep(0.05)
            self.assertFalse(_pid_alive(pid), pid)
            self.assertTrue(stderr is not None)

    def test_descendant_timeout_writes_failed_summary(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / 'evidence'
            pidfile = Path(temp) / 'descendant.pid'
            command = [sys.executable, '-c', DESCENDANT, str(pidfile)]
            real_execute = regression.execute

            def hung_execute(name, cmd, cwd, env, directory, timeout=None):
                return real_execute(name, command, cwd, env, directory, timeout=0.3)

            started = time.perf_counter()
            with patch.object(regression.sys, 'argv', ['regression', 'M1', '--out', str(out)]), \
                    patch.object(regression, 'actions_provenance', return_value=None), \
                    patch.object(regression, 'snapshot', return_value={}), \
                    patch.object(regression, 'execute', side_effect=hung_execute):
                self.assertEqual(regression.main(), 1)
            self.assertLess(time.perf_counter() - started, 2.5)
            summary = json.loads((out / 'summary.json').read_text(encoding='utf-8'))
            self.assertFalse(summary['pass'])
            self.assertEqual(summary['timeout']['stage'], 'integrity-before')
            self.assertIn(b'partial-out', (out / 'integrity-before.stdout.bin').read_bytes())
            pid = int(pidfile.read_text(encoding='utf-8'))
            self.assertFalse(_pid_alive(pid), pid)


if __name__ == '__main__':
    unittest.main()
