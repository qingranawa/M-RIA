"""M5-only adapter; frozen source and expected reports remain byte-identical.
Run frozen M4 validation with newline normalization at subprocess boundaries.
Only CRLF is normalized; other bytes and errors remain significant.
"""
import sys, subprocess, runpy, os
from pathlib import Path

def lf(raw):
    return raw.replace(b'\r\n', b'\n') if isinstance(raw,bytes) else raw

def run_frozen(path, *, simulate_crlf=False):
    env={**os.environ,'PYTHONIOENCODING':'utf-8'}
    if simulate_crlf: env['RP005_TEST_CRLF']='1'
    else: env.pop('RP005_TEST_CRLF',None)
    return lf(subprocess.check_output([sys.executable,str(Path(__file__).resolve()),str(Path(path).resolve())],cwd=Path(path).parent,env=env))

if __name__=='__main__':
    target=Path(sys.argv[1]).resolve(); sys.argv=[str(target),*sys.argv[2:]]; sys.path.insert(0,str(target.parent))
    original=subprocess.check_output
    def normalized(*args,**kwargs):
        raw=original(*args,**kwargs)
        # Test-only simulation of Windows byte-stream translation at the nested boundary.
        if os.environ.get('RP005_TEST_CRLF')=='1' and isinstance(raw,bytes):
            raw=lf(raw).replace(b'\n',b'\r\n')
        return lf(raw)
    subprocess.check_output=normalized
    sys.stdout.reconfigure(newline='\n',encoding='utf-8')
    runpy.run_path(str(target),run_name='__main__')
