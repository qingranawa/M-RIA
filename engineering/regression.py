"""冻结构造回归的证据采集器；不用于真实研究数据。"""
import argparse
import hashlib
import json
import os
import platform
import re
import signal
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / 'research/IRRM/proposals/RP-004/v0.3/baseline'
ADAPTER = ROOT / 'research/IRRM/proposals/RP-005/v0.4/portable_regression.py'
SPECS = {
    'M1': (BASE / 'M-RIA-RP-001_Rev.3_G1_validation.py', BASE / 'M-RIA-RP-001_Rev.3_G1_test_results.txt'),
    'M2': (BASE / 'M-RIA-RP-002_v0.2_M2_validation.py', BASE / 'M-RIA-RP-002_v0.2_M2_test_results.txt'),
    'M3': (BASE / 'M-RIA-RP-003_v0.2_M3_validation.py', BASE / 'M-RIA-RP-003_v0.2_M3_test_results.txt'),
    'M4': (ROOT / 'research/IRRM/proposals/RP-004/v0.3/validate.py', ROOT / 'research/IRRM/proposals/RP-004/v0.3/M-RIA-RP-004_v0.3_M4_test_results.txt'),
    'M5-P': (ROOT / 'research/IRRM/proposals/RP-005/v0.4/validate_m5.py', ROOT / 'research/IRRM/proposals/RP-005/v0.4/M-RIA-RP-005_v0.4_M5_test_results.txt'),
    'RP-006': (ROOT / 'research/IRRM/proposals/RP-006/v0.2/validate_joint.py', ROOT / 'research/IRRM/proposals/RP-006/v0.2/test_results.txt'),
}
ORDER = ['M1', 'M2', 'M3', 'M4', 'M5-P', 'PREP-02', 'RP-006']


def digest(data):
    return hashlib.sha256(data).hexdigest()


def snapshot():
    result = {}
    for directory in ('archives', 'research', 'governance', 'results'):
        for path in (ROOT / directory).rglob('*'):
            if path.is_symlink():
                raise ValueError('历史目录含符号链接：' + str(path))
            if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc':
                result[path.relative_to(ROOT).as_posix()] = digest(path.read_bytes())
    return result


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


class RegressionTimeout(TimeoutError):
    def __init__(self, stage, timeout, stdout, stderr):
        super().__init__(f'{stage} timed out after {timeout}s')
        self.stage = stage
        self.timeout = timeout
        self.stdout = stdout or b''
        self.stderr = stderr or b''


def regression_timeout(timeout=None):
    if timeout is not None:
        return timeout
    raw = os.environ.get('MRIA_REGRESSION_TIMEOUT', '300')
    try:
        value = float(raw)
    except ValueError:
        value = 300
    return value if value > 0 else 300


def _windows_job_handle(proc):
    if os.name != 'nt':
        return None
    try:
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        handle = kernel32.CreateJobObjectW(None, None)
        if not handle:
            return None

        class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ('PerProcessUserTimeLimit', wintypes.LARGE_INTEGER),
                ('PerJobUserTimeLimit', wintypes.LARGE_INTEGER),
                ('LimitFlags', wintypes.DWORD),
                ('MinimumWorkingSetSize', ctypes.c_size_t),
                ('MaximumWorkingSetSize', ctypes.c_size_t),
                ('ActiveProcessLimit', wintypes.DWORD),
                ('Affinity', ctypes.c_size_t),
                ('PriorityClass', wintypes.DWORD),
                ('SchedulingClass', wintypes.DWORD),
            ]

        class IO_COUNTERS(ctypes.Structure):
            _fields_ = [
                ('ReadOperationCount', ctypes.c_ulonglong),
                ('WriteOperationCount', ctypes.c_ulonglong),
                ('OtherOperationCount', ctypes.c_ulonglong),
                ('ReadTransferCount', ctypes.c_ulonglong),
                ('WriteTransferCount', ctypes.c_ulonglong),
                ('OtherTransferCount', ctypes.c_ulonglong),
            ]

        class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ('BasicLimitInformation', JOBOBJECT_BASIC_LIMIT_INFORMATION),
                ('IoInfo', IO_COUNTERS),
                ('ProcessMemoryLimit', ctypes.c_size_t),
                ('JobMemoryLimit', ctypes.c_size_t),
                ('PeakProcessMemoryUsed', ctypes.c_size_t),
                ('PeakJobMemoryUsed', ctypes.c_size_t),
            ]

        info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        kernel32.SetInformationJobObject(handle, 9, ctypes.byref(info), ctypes.sizeof(info))
        if not kernel32.AssignProcessToJobObject(handle, int(proc._handle)):
            kernel32.CloseHandle(handle)
            return None
        return handle
    except (AttributeError, OSError, ValueError):
        return None


def _close_windows_job(handle):
    if not handle:
        return
    try:
        import ctypes
        ctypes.WinDLL('kernel32', use_last_error=True).CloseHandle(handle)
    except (AttributeError, OSError, ValueError):
        pass


def _windows_child_pids(parent_pid):
    # Enumerate direct children without starting PowerShell, which is slow on
    # Windows runners. Orphaned children keep the exited parent's PID.
    try:
        import ctypes
        from ctypes import wintypes

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ('dwSize', wintypes.DWORD),
                ('cntUsage', wintypes.DWORD),
                ('th32ProcessID', wintypes.DWORD),
                ('th32DefaultHeapID', ctypes.c_size_t),
                ('th32ModuleID', wintypes.DWORD),
                ('cntThreads', wintypes.DWORD),
                ('th32ParentProcessID', wintypes.DWORD),
                ('pcPriClassBase', ctypes.c_long),
                ('dwFlags', wintypes.DWORD),
                ('szExeFile', wintypes.WCHAR * 260),
            ]

        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        snapshot = kernel32.CreateToolhelp32Snapshot(0x00000002, 0)  # TH32CS_SNAPPROCESS
        if not snapshot or snapshot == wintypes.HANDLE(-1).value:
            return []
        children = []
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            ok = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
            while ok:
                if entry.th32ParentProcessID == parent_pid and entry.th32ProcessID != parent_pid:
                    children.append(int(entry.th32ProcessID))
                ok = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
        finally:
            kernel32.CloseHandle(snapshot)
        return children
    except (AttributeError, OSError, ValueError):
        return []

def _terminate_windows_tree(proc, job):
    if job:
        try:
            import ctypes
            ctypes.WinDLL('kernel32', use_last_error=True).TerminateJobObject(job, 1)
        except (AttributeError, OSError, ValueError):
            pass
    try:
        killed = subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'],
                                capture_output=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        killed = None
    if killed is None or killed.returncode:
        try:
            for child in _windows_child_pids(proc.pid):
                subprocess.run(['taskkill', '/PID', str(child), '/T', '/F'],
                               capture_output=True, timeout=15)
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
    if proc.poll() is None:
        try:
            proc.kill()
        except OSError:
            pass


def _terminate_process_tree(proc, job=None):
    # Signal the whole group even if the leader has already exited.
    if os.name == 'nt':
        _terminate_windows_tree(proc, job)
    else:
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(proc.pid, sig)
            except OSError:
                if proc.poll() is None:
                    try:
                        proc.send_signal(sig)
                    except OSError:
                        pass
            if sig == signal.SIGTERM:
                try:
                    proc.wait(timeout=0.5)
                except subprocess.TimeoutExpired:
                    pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
        except OSError:
            pass
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass


def _drain_output(proc, timeout=5):
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
        return stdout or b'', stderr or b''
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout or b''
        stderr = exc.stderr or b''
        for pipe in (proc.stdin, proc.stdout, proc.stderr):
            if pipe:
                try:
                    pipe.close()
                except OSError:
                    pass
        try:
            proc.wait(timeout=1)
        except subprocess.TimeoutExpired:
            pass
        return stdout, stderr


def execute(name, cmd, cwd, env, directory, timeout=None):
    timeout = regression_timeout(timeout)
    popen_kw = {'cwd': cwd, 'env': env, 'stdout': subprocess.PIPE, 'stderr': subprocess.PIPE}
    if os.name == 'nt':
        popen_kw['creationflags'] = getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
    else:
        popen_kw['start_new_session'] = True
    proc = subprocess.Popen(cmd, **popen_kw)
    job = _windows_job_handle(proc)
    try:
        try:
            stdout, stderr = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            _terminate_process_tree(proc, job)
            stdout, stderr = _drain_output(proc)
            (directory / (name + '.stdout.bin')).write_bytes(stdout)
            (directory / (name + '.stderr.bin')).write_bytes(stderr)
            raise RegressionTimeout(name, timeout, stdout, stderr)
        (directory / (name + '.stdout.bin')).write_bytes(stdout)
        (directory / (name + '.stderr.bin')).write_bytes(stderr)
        cp = subprocess.CompletedProcess(cmd, proc.returncode, stdout, stderr)
        return cp, {'command': [str(x) for x in cmd], 'cwd': str(cwd), 'exit_code': cp.returncode,
                    'stdout_sha256': digest(cp.stdout), 'stderr_sha256': digest(cp.stderr),
                    'timeout_seconds': timeout}
    finally:
        _close_windows_job(job)


def probe(env, directory):
    code = "import sys; print(sys.flags.optimize, flush=True); assert False, 'ENG_ASSERT_PROBE'"
    nested = ("import subprocess,sys; p=subprocess.run([sys.executable,'-c',sys.argv[1]],capture_output=True); "
              "sys.stdout.buffer.write(p.stdout); sys.stderr.buffer.write(p.stderr); sys.exit(p.returncode)")
    results = {}
    for name, args in [('direct', ['-c', code]), ('descendant', ['-c', nested, code])]:
        cp, record = execute('probe-' + name, [sys.executable, *args], ROOT, env, directory)
        record['pass'] = cp.returncode == 1 and cp.stdout.strip() == b'0' and b'AssertionError: ENG_ASSERT_PROBE' in cp.stderr
        results[name] = record
    return results


def actions_provenance(env):
    """Bind a CI evidence record to the checkout, not to an assumed PR head."""
    if env.get('GITHUB_ACTIONS') != 'true':
        return None

    metadata = {}
    for key, variable, pattern in (
        ('repository', 'GITHUB_REPOSITORY', r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+'),
        ('run_id', 'GITHUB_RUN_ID', r'[1-9][0-9]*'),
        ('run_attempt', 'GITHUB_RUN_ATTEMPT', r'[1-9][0-9]*'),
        ('event', 'GITHUB_EVENT_NAME', r'[a-z][a-z0-9_]*'),
        ('checkout_sha', 'GITHUB_SHA', r'[0-9a-f]{40}'),
    ):
        value = env.get(variable, '')
        if not re.fullmatch(pattern, value):
            raise RuntimeError('Invalid or missing Actions provenance field: ' + variable)
        metadata[key] = value

    try:
        actual = subprocess.check_output(
            ['git', 'rev-parse', '--verify', 'HEAD^{commit}'],
            cwd=ROOT, stderr=subprocess.DEVNULL, encoding='ascii', timeout=15,
        ).strip()
    except (OSError, subprocess.SubprocessError, UnicodeError):
        raise RuntimeError('Could not verify Actions checkout commit') from None
    if actual != metadata['checkout_sha']:
        raise RuntimeError('Actions checkout HEAD does not match GITHUB_SHA')
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('milestone', choices=['all', *ORDER])
    parser.add_argument('--out', required=True, type=Path, help='必须不存在的证据目录')
    args = parser.parse_args()
    out = args.out.resolve()
    if any(out == ROOT / d or out.is_relative_to(ROOT / d) for d in ('archives', 'research', 'governance', 'results')):
        raise ValueError('证据目录不能位于历史材料中')
    out.mkdir(parents=True, exist_ok=False)
    env = {**os.environ, 'PYTHONOPTIMIZE': '0', 'PYTHONIOENCODING': 'utf-8', 'PYTHONDONTWRITEBYTECODE': '1'}
    env.pop('RP005_TEST_CRLF', None)
    report = {'scope': 'constructed verification only; no empirical validation',
              'utc': datetime.now(timezone.utc).isoformat(), 'platform': platform.platform(),
              'system': platform.system(), 'python': sys.version, 'executable': sys.executable,
              'launcher_optimization': sys.flags.optimize, 'inherited_PYTHONOPTIMIZE': os.environ.get('PYTHONOPTIMIZE'),
              'validation_PYTHONOPTIMIZE': env['PYTHONOPTIMIZE'], 'results': {}}
    try:
        provenance = actions_provenance(os.environ)
        if provenance is not None:
            report['actions_provenance'] = provenance
        before = snapshot()
        write_json(out / 'files-before.json', before)
        cp, integrity = execute('integrity-before', [sys.executable, str(ROOT / 'engineering/baseline_check.py')], ROOT, env, out)
        integrity['pass'] = cp.returncode == 0 and json.loads(cp.stdout)['passed'] is True
        report['integrity_before'] = integrity
        if not integrity['pass']:
            raise RuntimeError('冻结基线完整性检查失败，停止回归')
        report['assertion_probes'] = probe(env, out)
        if not all(x['pass'] for x in report['assertion_probes'].values()):
            raise RuntimeError('断言探针失败，停止回归')
        for name in ORDER if args.milestone == 'all' else [args.milestone]:
            if name == 'PREP-02':
                # 另外在启动器 -OO、继承优化变量为 2 的条件下核验保护。
                variants = {}
                for variant in ('normal', 'optimized'):
                    variant_env = dict(env)
                    flags = []
                    if variant == 'optimized':
                        variant_env['PYTHONOPTIMIZE'] = '2'
                        flags = ['-OO']
                    target = out / ('prep-' + variant)
                    cp, rec = execute('prep-' + variant, [sys.executable, *flags, str(ROOT / 'research/PREP-02/preflight.py'), '--out', str(target)], ROOT, variant_env, out)
                    try:
                        detail = json.loads((target / 'result.json').read_text(encoding='utf-8'))
                        rec['detail'] = detail
                        rec['pass'] = (cp.returncode == 0 and detail['status'] == 'PASS' and detail['assertions_enabled'] is True
                                       and detail['validation_PYTHONOPTIMIZE'] == '0' and detail['normalized_stdout_matches'] is True
                                       and detail['frozen_files_unchanged'] is True)
                    except (OSError, ValueError, KeyError):
                        rec['pass'] = False
                    variants[variant] = rec
                report['results'][name] = {'pass': all(v['pass'] for v in variants.values()), 'variants': variants}
            else:
                script, expected = SPECS[name]
                cmd = [sys.executable, str(ADAPTER), str(script)] if name == 'M4' else [sys.executable, str(script)]
                cp, record = execute(name, cmd, script.parent, env, out)
                normalized = cp.stdout.replace(b'\r\n', b'\n')
                expected_bytes = expected.read_bytes().replace(b'\r\n', b'\n')
                record.update(expected_report=str(expected), expected_sha256=digest(expected.read_bytes()),
                              normalized_stdout_matches=normalized == expected_bytes)
                record['pass'] = cp.returncode == 0 and normalized == expected_bytes
                report['results'][name] = record
        after = snapshot()
        write_json(out / 'files-after.json', after)
        report['historical_files_unchanged'] = before == after
        cp, integrity = execute('integrity-after', [sys.executable, str(ROOT / 'engineering/baseline_check.py')], ROOT, env, out)
        integrity['pass'] = cp.returncode == 0 and json.loads(cp.stdout)['passed'] is True
        report['integrity_after'] = integrity
        report['pass'] = integrity['pass'] and report['historical_files_unchanged'] and all(x['pass'] for x in report['results'].values())
    except RegressionTimeout as exc:
        report['pass'] = False
        report['error'] = repr(exc)
        report['timeout'] = {'stage': exc.stage, 'seconds': exc.timeout,
                             'stdout_sha256': digest(exc.stdout), 'stderr_sha256': digest(exc.stderr)}
        (out / (exc.stage + '.stdout.bin')).write_bytes(exc.stdout)
        (out / (exc.stage + '.stderr.bin')).write_bytes(exc.stderr)
    except Exception as exc:
        report['pass'] = False
        report['error'] = repr(exc)
    write_json(out / 'summary.json', report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['pass'] else 1


if __name__ == '__main__':
    sys.exit(main())
