"""候选链构造预检；不替代 PREP-02，不授权实证试评。"""
import argparse, hashlib, json, os, platform, subprocess, sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
M5=ROOT/'proposals/RP-005/v0.5-candidate'
M4=ROOT/'proposals/RP-004/v0.4'
PIN='780f9699a87771d4fe2cb1a8288d6cbee4000603fe1edecc4a0069e0eefb4195'

def sha(data): return hashlib.sha256(data).hexdigest()
def snapshot():
    manifest=(M5/'candidate-manifest.json').read_bytes()
    if sha(manifest)!=PIN: raise ValueError('candidate manifest mismatch')
    for name,expected in json.loads(manifest).items():
        p=M5/name
        if not p.resolve().is_relative_to(M5.resolve()) or p.is_symlink() or sha(p.read_bytes())!=expected: raise ValueError('candidate file mismatch: '+name)
    for name in ('irrm_engine.py','validate.py'):
        if (M4/name).read_bytes()!=(M5/'baseline'/name).read_bytes(): raise ValueError('M4 candidate mismatch: '+name)
    for p in (M4/'baseline').iterdir():
        if p.is_file() and p.read_bytes()!=(M5/'baseline/baseline'/p.name).read_bytes(): raise ValueError('M4 baseline mismatch: '+p.name)
    return sha(manifest)

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--out',required=True,type=Path); args=ap.parse_args(); args.out.mkdir(parents=True,exist_ok=False)
    results=[]; env=os.environ.copy(); env['PYTHONOPTIMIZE']='0'; env['PYTHONIOENCODING']='utf-8'
    try:
        before=snapshot()
        commands=[('probe',[sys.executable,'-c',"import sys; print(sys.flags.optimize); assert False, 'candidate probe'"]),('descendant',[sys.executable,'-c',"import subprocess,sys; p=subprocess.run([sys.executable,'-c',sys.argv[1]],capture_output=True); sys.stdout.buffer.write(p.stdout); sys.stderr.buffer.write(p.stderr); sys.exit(p.returncode)","import sys; print(sys.flags.optimize); assert False, 'candidate probe'"]),('m4',[sys.executable,str(M4/'validate.py')]),('m5',[sys.executable,str(M5/'validate_m5.py')])]
        for name,cmd in commands:
            cp=subprocess.run(cmd,cwd=ROOT,env=env,capture_output=True)
            (args.out/(name+'.stdout')).write_bytes(cp.stdout); (args.out/(name+'.stderr')).write_bytes(cp.stderr)
            ok=(cp.returncode==1 and cp.stdout.strip()==b'0' and b'candidate probe' in cp.stderr) if name in ('probe','descendant') else cp.returncode==0
            results.append({'name':name,'command':cmd,'exit_code':cp.returncode,'pass':ok,'stdout_sha256':sha(cp.stdout),'stderr_sha256':sha(cp.stderr)})
            if not ok: break
        after=snapshot(); passed=before==after and len(results)==4 and all(r['pass'] for r in results)
        report={'status':'PASS' if passed else 'FAIL','platform':platform.platform(),'python':sys.version,'launcher_optimization':sys.flags.optimize,'validation_PYTHONOPTIMIZE':'0','manifest_sha256':before,'results':results,'scope':'constructed only; no real trial or approval'}
    except Exception as exc:
        report={'status':'FAIL','error':str(exc),'results':results,'scope':'constructed only'}
    (args.out/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2)); return 0 if report['status']=='PASS' else 1
if __name__=='__main__': sys.exit(main())
