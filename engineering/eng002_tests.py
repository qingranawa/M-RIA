"""逐进程执行 ENG-002 独立测试并保留原始证据。"""
import argparse, hashlib, json, os, platform, subprocess, sys
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent
TESTS=[('historical-sqs','tests/eng002/test_sqs.py'),('historical-p01','tests/eng002/p01_historical_repro.py'),('candidate-sqs','tests/eng002/test_sqs_candidate.py'),('candidate-m4','proposals/RP-004/v0.4/validate.py'),('candidate-m5','proposals/RP-005/v0.5-candidate/validate_m5.py'),('candidate-m6','proposals/RP-006/v0.3-candidate/validate_joint.py'),('candidate-prep','research/PREP-02-candidate/preflight.py'),('candidate-prep-optimized','research/PREP-02-candidate/preflight.py'),('math','tests/eng002/test_math_g1.py'),('workflows','tests/eng002/test_math_workflows.py'),('m5','tests/eng002/test_m5_independent.py'),('m6','tests/eng002/test_joint_independent.py'),('m4-security','tests/eng002_m4_security.py'),('anchor','docs/audits/tests/test_anchor_independent.py')]

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--out',required=True,type=Path); args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=False); results=[]
    env=os.environ.copy(); env['PYTHONOPTIMIZE']='0'; env['PYTHONIOENCODING']='utf-8'
    for name,path in TESTS:
        command=[sys.executable]+(['-OO'] if name=='candidate-prep-optimized' else [])+[str(ROOT/path)]
        if name.startswith('candidate-prep'): command += ['--out',str((args.out/(name+'-detail')).resolve())]
        proc=subprocess.run(command,cwd=ROOT,env=env,capture_output=True)
        (args.out/(name+'.stdout')).write_bytes(proc.stdout); (args.out/(name+'.stderr')).write_bytes(proc.stderr)
        err=proc.stderr.decode('utf-8',errors='replace')
        ok=proc.returncode==0
        if name=='historical-sqs': ok=ok and 'expected failures=3' in err and 'unexpected success' not in err.lower()
        if name=='historical-p01': ok=ok and b'v0.3 accepted contradictory primary P01' in proc.stdout and b'v0.3 emitted EVALUATE: True' in proc.stdout
        if name=='candidate-sqs': ok=ok and 'expected failure' not in err.lower() and 'unexpected success' not in err.lower()
        row={'name':name,'command':command,'exit_code':proc.returncode,'accepted':ok,'stdout_sha256':hashlib.sha256(proc.stdout).hexdigest(),'stderr_sha256':hashlib.sha256(proc.stderr).hexdigest()}; results.append(row)
        print(name, 'PASS' if ok else 'FAIL',flush=True)
    (args.out/'summary.json').write_text(json.dumps({'platform':platform.platform(),'python':sys.version,'results':results},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return 0 if all(x['accepted'] for x in results) else 1
if __name__=='__main__': sys.exit(main())
