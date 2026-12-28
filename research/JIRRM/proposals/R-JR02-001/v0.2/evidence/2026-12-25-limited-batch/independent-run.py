import datetime, hashlib,json, pathlib,platform,subprocess,sys,tempfile
root=pathlib.Path(__file__).resolve().parent
exe=sys.executable
def stamp(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(d): return hashlib.sha256(d).hexdigest()
runs=[]
for label,mode in [('ordinary',[]),('OO',['-OO'])]:
    work=tempfile.mkdtemp(prefix='jr02-heldout-'+label+'-')
    argv=[exe,'-E','-B',*mode,str(root/'independent-reproduce.py')]
    started=stamp()
    proc=subprocess.run(argv,cwd=work,check=False,capture_output=True,timeout=120)
    ended=stamp()
    stdout=f'independent-{label}.log'; stderr=f'independent-{label}.stderr'
    (root/stdout).write_bytes(proc.stdout)
    (root/stderr).write_bytes(proc.stderr)
    runs.append({'mode':label,'argv':argv,'cwd':work,'start_utc':started,'end_utc':ended,'exit':proc.returncode,'stdout':stdout,'stdout_sha256':sha(proc.stdout),'stdout_bytes':len(proc.stdout),'stderr':stderr,'stderr_sha256':sha(proc.stderr),'stderr_bytes':len(proc.stderr)})
(root/'independent-run-record.json').write_text(json.dumps({'runs':runs,'python':subprocess.check_output([exe,'--version']).decode().strip(),'platform':platform.platform(),'same_stdout':runs[0]['stdout_sha256']==runs[1]['stdout_sha256'],'same_exit':runs[0]['exit']==runs[1]['exit']},indent=2)+'\n')
