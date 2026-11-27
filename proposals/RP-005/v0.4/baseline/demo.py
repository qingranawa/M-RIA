"""Generate synthetic, fully traceable trial archive; no real data or authorization."""
import argparse
from pathlib import Path
from irrm_engine import canonical, export_archive, restore_archive, digest, parse
from validate import make, run, ROLES, AUTH

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--out',default='example_output'); args=parser.parse_args()
    dest=Path(args.out); dest.mkdir(parents=True,exist_ok=True)
    e,c=make(scope=False,freq=False); rid,result=run(e,c); archive,pin=export_archive(e)
    for name,obj in [('case.json',c),('result.json',result),('archive.json',archive),('trust_fixture.json',{'roles':ROLES,'authorities':AUTH})]:
        (dest/name).write_text(canonical(obj)+'\n',encoding='utf-8')
    (dest/'archive.sha256').write_text(pin+'\n',encoding='ascii')
    restored=restore_archive(parse((dest/'archive.json').read_text()),pin,ROLES,AUTH)
    assert digest(restored.replay(rid))==rid
    print('case:',c['id'],'run:',rid,'archive:',pin)
    print('A/B/C/D:',[(a,v['bounds'],v['G1']) for a,v in result['results'].items()])
