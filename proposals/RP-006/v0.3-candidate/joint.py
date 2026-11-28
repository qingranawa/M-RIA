"""M5/M6 joint candidate research workflow. Not an operational G1 engine."""
from pathlib import Path
from fractions import Fraction as Q
from collections import Counter
import argparse, hashlib, json, os, sys, tempfile, zipfile

ROOT=Path(__file__).resolve().parent
PREP=ROOT/'M-RIA_M5-E_PREP-02.zip'
PREP_SHA='f9e3e1186f7856fa60d0275bb23ef629ead0dbd2f9e7be1e2ce5cf59ad47e496'
BASE_SHA='bbdb3e3cba7511b7a78c647ed2f21d0b3de95c586f21b8831e5cd0c3a1b74c2f'
BASE_NAME='M-RIA-RP-005_v0.4_M5_submission.zip'

def require(ok,msg):
    if not ok: raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def boot(path):
    # 候选链仅装载同仓库候选 M5 与候选 M4；旧归档仍需冻结链处理。
    require(sys.flags.optimize==0,'run without -O/-OO; PYTHONOPTIMIZE=0')
    candidate=ROOT.parent.parent/'RP-005'/'v0.5-candidate'
    manifest=(candidate/'candidate-manifest.json').read_bytes()
    require(sha(manifest)=='780f9699a87771d4fe2cb1a8288d6cbee4000603fe1edecc4a0069e0eefb4195','candidate manifest mismatch')
    for name,expected in json.loads(manifest).items():
        p=candidate/name
        require(p.resolve().is_relative_to(candidate.resolve()) and p.is_file() and not p.is_symlink() and sha(p.read_bytes())==expected,'candidate file mismatch: '+name)
    sys.path.insert(0,str(candidate))
    import pilot
    return pilot

def valid_plan(p,P):
    E=P.E; require(p['schema']=='JOINT-M5-M6-2' and p['mode'] in ('SYNTHETIC_TOOL_TEST','REAL_PILOT'),'plan schema/mode')
    require(P.txt(p['study_id']) and P.txt(p['approval_id']) and P.txt(p['custodian']) and P.txt(p['scope_reason']),'plan governance'); E.utc(p['frozen_at']); E.org_id(p['organization_id'])
    for g in ('calibration','validation'):
        x=p['cohorts'][g]; require(isinstance(x,list) and len(x)>0,'nonempty cohort'); require(all(set(r)=={'case_id','cluster_id','kind','stratum'} and all(P.txt(v) for v in r.values()) for r in x),'enrollment fields'); require(len({r['case_id'] for r in x})==len(x),'duplicate case ID')
        require(all(r['kind'] in (('CONSTRUCTED',) if p['mode']=='SYNTHETIC_TOOL_TEST' else ('HISTORICAL','PROSPECTIVE')) for r in x),'cohort kind')
    a,b=(p['cohorts'][k] for k in ('calibration','validation'))
    for key in ('case_id','cluster_id'): require(not {r[key] for r in a}&{r[key] for r in b},'cross-cohort '+key+' leakage')
    for k in ('calibration','validation'):
        n=p['minimum'][k]; require(set(n)=={'resolved','clusters','approve_reference','reject_reference'} and all(type(v) is int and v>=1 for v in n.values()),'positive preregistered minimum'); require(n['resolved']<=len(p['cohorts'][k]),'minimum exceeds enrollment')
    require(p['mode']!='REAL_PILOT' or len(a)>=10,'real M5 calibration cohort enrollment below 10')
    criteria=p['validation_criteria']; require(set(criteria)=={'max_mean_loss','max_relative_approval_rate','max_relative_rejection_rate','min_resolved_coverage','max_pending_on_approve_rate','max_pending_on_reject_rate'},'preregistered validation criteria'); require(E.number(criteria['max_mean_loss'])>=0 and all(0<=E.number(criteria[k])<=1 for k in ('max_relative_approval_rate','max_relative_rejection_rate','min_resolved_coverage')),'invalid validation criteria')
    require(all(0<=E.number(criteria[k])<1 for k in ('max_pending_on_approve_rate','max_pending_on_reject_rate')),'pending rates require preregistered ceilings strictly below 1')
    require(isinstance(p['allowed_new_config_hashes'],list) and bool(p['allowed_new_config_hashes']) and len(set(p['allowed_new_config_hashes']))==len(p['allowed_new_config_hashes']),'configuration list'); require(all(isinstance(x,str) and len(x)==64 and all(c in '0123456789abcdef' for c in x) for x in p['allowed_new_config_hashes']),'configuration digest')
    keys={'exact','discordant_approval','discordant_rejection','uncertainty_or_investigation_difference','startup_authorization_difference'}
    require(set(p['loss'])==keys,'complete loss policy'); loss={k:E.number(v) for k,v in p['loss'].items()}; require(loss['exact']==0 and all(v>0 for k,v in loss.items() if k!='exact'),'positive non-match losses')
    candidates=p['candidates']; require(isinstance(candidates,list) and 1<=len(candidates)<=40,'bounded candidate grid'); require(len({c['id'] for c in candidates})==len(candidates) and all(P.txt(c['id']) for c in candidates),'unique candidate IDs')
    for c in candidates:
        require(set(c)=={'id','formula','weights','threshold'} and c['formula'] in ('IRI5','IRI7'),'candidate schema'); gs='PSNCR' if c['formula']=='IRI5' else 'PSNCREF'; require(set(c['weights'])==set(gs),'candidate weights'); w=[E.number(v) for v in c['weights'].values()]; require(all(v>0 for v in w),'positive weights for research candidates'); require(0<=E.number(c['threshold'])<=100,'threshold range')
    return loss

def canonical_hash(obj): return sha(json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8'))
def pin(obj,h,P,label): require(canonical_hash(obj)==h,label+' independent pin mismatch')

def collect(P,p,phase,manifest,registry,root):
    E=P.E; require(manifest['mode']==p['mode'],'study mode mismatch'); require(sorted(manifest['enrolled'],key=lambda r:r['case_id'])==sorted(p['cohorts'][phase],key=lambda r:r['case_id']),'cohort roster changed'); require(E.utc(p['frozen_at'])<=E.utc(registry['allocation_frozen_at']),'plan after allocation freeze')
    require(p['custodian'] not in manifest['model_reviewers']+manifest['reference_reviewers'],'custodian cannot score')
    report=P.analyze(manifest,registry,root); rows=[]; excluded=Counter({'config_blocked':0,'return_M2_excluded':0,'reference_unresolved':0}); detail={r['case_id']:r for r in report['case_details']}
    for ent in manifest['cases']:
        cid=ent['case_id']; d=detail[cid]; r=P.case_record(ent,root,manifest['assignments'][cid],manifest['model_reviewers'],manifest['reference_reviewers'],registry['cases'],registry['allocation_frozen_at']); o=r['result']; require(o['organization_id']==p['organization_id'],'organization mismatch')
        if not d['main_eligible']['C']:
            if d['joint']['C']['status']!='VALID': excluded['config_blocked']+=1
            else:
                require(d['new_directory_disposition']=='DIAGNOSTIC_ONLY_RETURN_M2','unexpected exclusion')
                excluded['return_M2_excluded']+=1
            continue
        require(o['configs']['new'] in p['allowed_new_config_hashes'],'unapproved measurement config for calibration')
        if d['reference_consensus'] is None:
            excluded['reference_unresolved']+=1; continue
        rows.append((d,o))
    excluded['not_in_compliant_set']=report['enrolled_count']-report['case_count']
    require(sum(excluded.values())+len(rows)==report['enrolled_count'],'exclusion partition mismatch')
    return report,rows,dict(excluded)

def predict(P,o,c):
    E=P.E; m1=P.M1; w={k:E.number(v) for k,v in c['weights'].items()}; t=E.number(c['threshold']); scores=[{k:None if v['score'] is None else E.number(v['score']) for k,v in row.items()} for row in o['measurements']['new'].values()]; require(bool(scores),'missing new scores')
    lo,hi=m1.joint([E.bounds(s,w) for s in scores]); i=m1.quant(lo,hi,t); v08=int(i!=0); v=int(all([*o['V01_V07'],v08])); g=m1.decide(o['H'],o['K'],i,o['FS'],v)
    require(m1.table(o['H'],o['K'],i,o['FS'],v)==[g],'decision rule mismatch')
    return {'bounds':[lo,hi],'I':i,'V08':v08,'V':v,'G1':g}

def metrics(P,rows,loss,c=None):
    counts=Counter(); transitions=Counter(); details=[]; total=Q(0)
    for d,o in rows:
        pred=o['results']['C'] if c is None else predict(P,o,c); ref=d['reference_consensus']; tag=P.compare(pred['G1'],ref); counts[tag]+=1; transitions[pred['G1']+'>'+ref]+=1; total+=loss[tag]; details.append({'case_id':d['case_id'],'cluster_id':d['cluster_id'],'stratum':d['group'],'reference':ref,'prediction':{k:pred[k] for k in ('bounds','I','V08','V','G1')},'difference':tag})
    n=len(rows); return P.out({'n':n,'loss_total':total,'mean_loss':None if not n else total/n,'counts':dict(counts),'decision_to_reference':dict(transitions),'cases':details})

def coverage(rows,minimum):
    counts={'resolved':len(rows),'clusters':len({d['cluster_id'] for d,o in rows}),'approve_reference':sum(d['reference_consensus'] in ('A','B') for d,o in rows),'reject_reference':sum(d['reference_consensus']=='E' for d,o in rows)}
    return counts,all(counts[k]>=v for k,v in minimum.items())

def run_calibration(P,p,plan_hash,m,r,root,report_version,report_completed_at):
    pin(p,plan_hash,P,'plan'); loss=valid_plan(p,P); report,rows,excluded=collect(P,p,'calibration',m,r,root); cov,ok=coverage(rows,p['minimum']['calibration']); table=[{'id':c['id'],'metrics':metrics(P,rows,loss,c)} for c in p['candidates']]; winner=min(range(len(table)),key=lambda j:(Q(table[j]['metrics']['mean_loss']),j)) if ok else None
    require(type(report_version) is int and report_version>=1,'positive calibration report version')
    E=P.E; completed=E.utc(report_completed_at)
    flow_times=[v['unblind_at'] for v in r['cases'].values()]+[v['at'] for v in m['flow'].values()]
    latest_flow=max(flow_times,key=E.utc)
    cost_heads={d['case_id']:d['cost_head'] for d in report['case_details']}
    latest_cost=max((v['at'] for v in cost_heads.values()),key=E.utc,default=None)
    require(completed>=E.utc(latest_flow) and (latest_cost is None or completed>=E.utc(latest_cost)),'calibration report predates included input')
    return {'schema':'JOINT-CALIBRATION-2','report_version':report_version,'report_completed_at':report_completed_at,'latest_calibration_cost_registration':latest_cost,'cost_heads':cost_heads,'mode':p['mode'],'plan_sha256':plan_hash,'manifest_sha256':report['manifest_sha256'],'registry_sha256':report['registry_sha256'],'coverage':cov,'excluded':excluded,'minimum_met':ok,'latest_calibration_unblind':latest_flow,'candidate_results':table,'baseline_C':metrics(P,rows,loss),'selected':None if winner is None else p['candidates'][winner],'M5_report':report,'scope':'candidate research; no operational decision or release authorization'}

def validation_checks(P,selected,cov,n,c,ok):
    # Keep C and D separate in individual case records and transition matrix.
    E=P.E; ct=selected['counts']; cases=selected['cases']
    pending_approve=sum(x['reference'] in ('A','B') and x['prediction']['G1'] in ('C','D') for x in cases)
    pending_reject=sum(x['reference']=='E' and x['prediction']['G1'] in ('C','D') for x in cases)
    rates={'relative_approval_rate':P.ratio(ct.get('discordant_approval',0),cov['reject_reference']),'relative_rejection_rate':P.ratio(ct.get('discordant_rejection',0),cov['approve_reference']),'resolved_coverage':P.ratio(cov['resolved'],n),'pending_on_approve_rate':P.ratio(pending_approve,cov['approve_reference']),'pending_on_reject_rate':P.ratio(pending_reject,cov['reject_reference'])}
    checks={'minimum_met':ok,'mean_loss':selected['mean_loss'] is not None and Q(selected['mean_loss'])<=E.number(c['max_mean_loss']),'resolved_coverage':rates['resolved_coverage'] is not None and rates['resolved_coverage']>=E.number(c['min_resolved_coverage'])}
    for k in ('relative_approval_rate','relative_rejection_rate','pending_on_approve_rate','pending_on_reject_rate'):
        checks[k]=rates[k] is not None and rates[k]<=E.number(c['max_'+k])
    return rates,checks

def run_validation(P,p,plan_hash,cal,cal_hash,lock,lock_hash,m,r,root):
    pin(p,plan_hash,P,'plan'); loss=valid_plan(p,P); pin(cal,cal_hash,P,'calibration'); pin(lock,lock_hash,P,'selection lock'); require(cal['schema']=='JOINT-CALIBRATION-2' and cal['mode']==p['mode'] and cal['plan_sha256']==plan_hash and cal['minimum_met'] is True,'no eligible calibration selection'); require(cal['selected'] in p['candidates'],'candidate not preregistered'); require(lock['plan_sha256']==plan_hash and lock['calibration_sha256']==cal_hash and lock['selected']==cal['selected'] and lock['custodian']==p['custodian'] and P.txt(lock['approval_id']) and P.txt(lock['m5_review_id']) and lock['validation_access_confirmed'] is True,'selection lock mismatch');
    E=P.E; require(type(cal['report_version']) is int and cal['report_version']>=1,'invalid calibration report version')
    review=lock['m5_review']; require(set(review)=={'id','report_version','calibration_sha256','reviewed_at','reviewer'} and review['id']==lock['m5_review_id'] and review['calibration_sha256']==cal_hash and type(review['report_version']) is int and review['report_version']==cal['report_version'] and P.txt(review['reviewer']),'M5 review not bound to exact calibration report')
    completed=E.utc(cal['report_completed_at']); reviewed=E.utc(review['reviewed_at']); locked=E.utc(lock['locked_at'])
    # Recheck the cost heads that the frozen M5 report actually used, including excluded cases.
    heads={d['case_id']:d['cost_head'] for d in cal['M5_report']['case_details']}
    require(heads==cal['cost_heads'],'calibration cost head mismatch')
    latest_cost=max((v['at'] for v in heads.values()),key=E.utc,default=None)
    require(latest_cost==cal['latest_calibration_cost_registration'],'calibration cost timestamp mismatch')
    require(cal['latest_calibration_unblind'] is not None and completed>=E.utc(cal['latest_calibration_unblind']) and completed>=E.utc(p['frozen_at']) and (latest_cost is None or completed>=E.utc(latest_cost)),'calibration report predates included input')
    require(reviewed>=completed and locked>reviewed,'selection lock predates report review completion')
    require(all(E.utc(pinr['unblind_at'])>locked for pinr in r['cases'].values()),'validation unblinded before selection lock')
    report,rows,excluded=collect(P,p,'validation',m,r,root); cov,ok=coverage(rows,p['minimum']['validation']); selected=metrics(P,rows,loss,lock['selected']); baseline=metrics(P,rows,loss)
    rates,checks=validation_checks(P,selected,cov,report['enrolled_count'],p['validation_criteria'],ok)
    return {'schema':'JOINT-VALIDATION-2','mode':p['mode'],'plan_sha256':plan_hash,'calibration_sha256':cal_hash,'selection_lock_sha256':lock_hash,'coverage':cov,'excluded':excluded,'minimum_met':ok,'selected':lock['selected'],'selected_metrics':selected,'baseline_C':baseline,'validation_rates':P.out(rates),'preregistered_checks':checks,'numeric_criteria_met':all(checks.values()),'M5_report':report,'release_status':'NOT_AUTHORIZED','scope':'independent cohort descriptive results; review validity, uncertainty, cost and governance before any release'}

def main():
    a=argparse.ArgumentParser(); a.add_argument('phase',choices=['calibration','validation']); a.add_argument('--plan',type=Path,required=True); a.add_argument('--plan-sha256',required=True); a.add_argument('--manifest',type=Path,required=True); a.add_argument('--registry',type=Path,required=True); a.add_argument('--out',type=Path,required=True); a.add_argument('--report-version',type=int); a.add_argument('--report-completed-at'); a.add_argument('--calibration',type=Path); a.add_argument('--calibration-sha256'); a.add_argument('--lock',type=Path); a.add_argument('--lock-sha256'); x=a.parse_args(); require(not x.out.exists(),'output exists')
    with tempfile.TemporaryDirectory() as d:
        P=boot(Path(d)); p=P.read(x.plan); m=P.read(x.manifest); r=P.read(x.registry)
        if x.phase=='calibration':
            require(x.report_version is not None and x.report_completed_at is not None,'calibration report version and completion time required'); out=run_calibration(P,p,x.plan_sha256,m,r,x.manifest.parent,x.report_version,x.report_completed_at)
        else:
            require(all([x.calibration,x.calibration_sha256,x.lock,x.lock_sha256]),'validation requires externally registered selection lock and calibration digest'); out=run_validation(P,p,x.plan_sha256,json.loads(x.calibration.read_text(encoding='utf-8')),x.calibration_sha256,P.read(x.lock),x.lock_sha256,m,r,x.manifest.parent)
        # M5 report can exceed engine canonical input resource bound; output only, never use unvalidated floats.
        x.out.write_text(json.dumps(out,ensure_ascii=False,sort_keys=True,indent=2)+'\n',encoding='utf-8',newline='\n')
        print(x.out)
if __name__=='__main__': main()
