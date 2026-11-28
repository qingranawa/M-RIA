"""历史 P01 反例：退出 0 表示成功复现缺陷，不是旧版验收通过。"""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'proposals/RP-004/v0.3'))
import validate as f

e,c=f.make()
for label in ('B','Q2','Q3'): c['facts']['p-'+label]['value']=0
c['facts']['p-Q4']['value']=1
c['reviewers'][0]['new']['P01']['Q4']['requires']=[f.unknown_dependency(c)]
try:
    _,out=f.run(e,c)
except ValueError as exc:
    raise SystemExit('未复现：'+str(exc))
print('v0.3 accepted contradictory primary P01; score:',out['measurements']['new']['r1']['P01']['score'])
print('v0.3 emitted EVALUATE:',any(row['kind']=='EVALUATE' for row in e.audit.export()))
