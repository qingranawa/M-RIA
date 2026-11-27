"""Read-only check of the frozen M5-P release. Python 3.10+, stdlib."""
import argparse, hashlib, json, os, platform, subprocess, sys, tempfile, zipfile
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / 'M-RIA-RP-005_v0.4_M5_submission.zip'
EXPECTED = 'bbdb3e3cba7511b7a78c647ed2f21d0b3de95c586f21b8831e5cd0c3a1b74c2f'
REPORT = 'M-RIA-RP-005_v0.4_M5_test_results.txt'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def check(root):
    entries = {}
    for line in (root/'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines():
        h, name = line.split('  ',1)
        p = (root/name).resolve()
        if not p.is_relative_to(root.resolve()) or name in entries or sha(p) != h:
            raise ValueError('Manifest mismatch: '+name)
        entries[name] = h
    return entries

def validation_env():
    # Explicit zero overrides inherited optimization, including in descendant Python processes.
    return {**os.environ, 'PYTHONIOENCODING':'utf-8', 'PYTHONOPTIMIZE':'0'}

def assertion_probe(env):
    # This probe deliberately fails; a successful exit is a failed safety check.
    code = "import sys; print(sys.flags.optimize, flush=True); assert False, 'PREP_ASSERT_PROBE'"
    direct = subprocess.run([sys.executable, '-c', code], env=env, capture_output=True)
    nested_code = (
        "import subprocess, sys; "
        "p=subprocess.run([sys.executable,'-c',sys.argv[1]],capture_output=True); "
        "sys.stdout.buffer.write(p.stdout); sys.stderr.buffer.write(p.stderr); sys.exit(p.returncode)"
    )
    nested = subprocess.run([sys.executable, '-c', nested_code, code], env=env, capture_output=True)
    def result(cp):
        return {'optimization_level':cp.stdout.decode('ascii', errors='replace').strip(),
                'returncode':cp.returncode,
                'assertion_triggered':b'AssertionError: PREP_ASSERT_PROBE' in cp.stderr}
    return {'direct':result(direct), 'descendant':result(nested)}

def main():
    p=argparse.ArgumentParser(); p.add_argument('--out',required=True,type=Path); a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    r={'platform':platform.platform(),'system':platform.system(),'python':sys.version,'utc':datetime.now(timezone.utc).isoformat(),'archive_sha256':sha(ARCHIVE),'status':'FAIL','scope':'constructed regression only; no real trial or human data'}
    env=validation_env()
    r.update(launcher_optimization_level=sys.flags.optimize, inherited_PYTHONOPTIMIZE=os.environ.get('PYTHONOPTIMIZE'), validation_PYTHONOPTIMIZE=env['PYTHONOPTIMIZE'])
    try:
        r['assertion_probe']=assertion_probe(env)
        r['assertions_enabled']=all(x['optimization_level']=='0' and x['returncode']==1 and x['assertion_triggered'] for x in r['assertion_probe'].values())
        if not r['assertions_enabled']: raise ValueError('Validation assertion safety probe failed')
        if r['archive_sha256']!=EXPECTED: raise ValueError('Frozen ZIP digest mismatch')
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            with zipfile.ZipFile(ARCHIVE) as z:
                names=z.namelist()
                if len(set(names))!=len(names) or any(not (root/n).resolve().is_relative_to(root.resolve()) for n in names): raise ValueError('Unsafe ZIP path')
                z.extractall(root)
            top=check(root); base=check(root/'baseline')
            r.update(top_manifest_count=len(top),baseline_manifest_count=len(base))
            if len(top)!=45 or len(base)!=20 or set(names)!=set(top)|{'SHA256SUMS.txt'}: raise ValueError('Unexpected frozen inventory')
            initial={n:sha(root/n) for n in names}
            cp=subprocess.run([sys.executable,str(root/'validate_m5.py')],cwd=root,env=env,capture_output=True)
            (a.out/'stdout.bin').write_bytes(cp.stdout); (a.out/'stderr.bin').write_bytes(cp.stderr)
            r.update(returncode=cp.returncode,stdout_sha256=hashlib.sha256(cp.stdout).hexdigest(),normalized_stdout_matches=cp.stdout.replace(b'\r\n',b'\n')==(root/REPORT).read_bytes(),frozen_files_unchanged=all(sha(root/n)==h for n,h in initial.items()))
            if cp.returncode or not r['normalized_stdout_matches'] or not r['frozen_files_unchanged']: raise ValueError('Frozen regression mismatch')
            r['status']='PASS'
    except Exception as exc:
        r['error']=str(exc)
    r['windows_actual_run_passed']=r['status']=='PASS' and r['system']=='Windows'
    (a.out/'result.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(r,ensure_ascii=False,indent=2)); return int(r['status']!='PASS')
if __name__=='__main__': sys.exit(main())
