import sys
import datetime,hashlib,json,pathlib,platform,subprocess,tempfile
root=pathlib.Path(__file__).resolve().parent
exe=sys.executable
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(b):return hashlib.sha256(b).hexdigest()
runs=[]
for label,mode in [('ordinary',[]),('OO',['-OO'])]:
    work=tempfile.mkdtemp(prefix='irrm-a1-review-'+label+'-')
    argv=[exe,'-E','-B',*mode,str(root/'independent-reproduce.py')]
    started=now()
    p=subprocess.run(argv,cwd=work,capture_output=True,check=False,timeout=120)
    ended=now()
    stdout=f'independent-{label}.log'; stderr=f'independent-{label}.stderr'
    (root/stdout).write_bytes(p.stdout);(root/stderr).write_bytes(p.stderr)
    summaries=[json.loads(line) for line in p.stdout.splitlines() if b'"count":' in line or b'"result":' in line]
    runs.append({'mode':label,'argv':argv,'cwd':work,'start_utc':started,'end_utc':ended,'exit':p.returncode,'stdout':stdout,'stdout_sha256':sha(p.stdout),'stdout_bytes':len(p.stdout),'stderr':stderr,'stderr_sha256':sha(p.stderr),'stderr_bytes':len(p.stderr),'summaries':summaries})
(root/'independent-run-record.json').write_text(json.dumps({'runs':runs,'python':subprocess.check_output([exe,'--version']).decode().strip(),'platform':platform.platform(),'same_exit':runs[0]['exit']==runs[1]['exit'],'same_stdout':runs[0]['stdout_sha256']==runs[1]['stdout_sha256']},indent=2)+'\n')
