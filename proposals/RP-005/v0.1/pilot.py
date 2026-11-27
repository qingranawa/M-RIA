"""RP-005 candidate pilot analysis. Python 3.10+, standard library. No real data included."""
from pathlib import Path
import sys, json, itertools, random, hashlib, statistics, argparse
from collections import Counter
from fractions import Fraction as Q
sys.path.insert(0,str(Path(__file__).resolve().parent/'baseline'))
import irrm_engine as E
from irrm_engine import M1, M3
ARMS='ABCD'; DEC='ABCDE'; GATES={'H':6,'K':3,'FS':4,'V':4}
PHASES=('collect','form','verify','old_score','new_score','reconcile','approval')

def require(cond,msg):
    if not cond: raise ValueError(msg)
def txt(x): return isinstance(x,str) and bool(x.strip())
def ratio(n,d): return None if not d else Q(n,d)
def mean(a): return sum(a,Q(0))/len(a) if a else None
def out(x): return E.exact_out(x)
def read(p): return E.parse(Path(p).read_text(encoding='utf-8'))
def write(p,x): Path(p).write_text(E.canonical(out(x))+'\n',encoding='utf-8')

def assignments(cases,reviewers,seed):
    require(len(set(cases))==len(cases) and len(set(reviewers))==len(reviewers) and len(reviewers)>=3,'unique cases, at least three reviewers'); require(type(seed) is int,'integer seed')
    rng=random.Random(seed); cs=sorted(cases); rs=sorted(reviewers); rng.shuffle(cs); rng.shuffle(rs)
    return {c:{r:('AB' if (i+j)%2==0 else 'BA') for j,r in enumerate(rs)} for i,c in enumerate(cs)}

def pair_stats(rows, *, ordinal=False):
    # One case contributes one row; each unordered reviewer pair equally weighted. U=None, never zero.
    known=[]; both_u=one_u=0; all_pairs=0; marg=Counter(); by_case=[]
    for row in rows:
        local=[]
        for a,b in itertools.combinations(row,2):
            all_pairs+=1
            if a is None and b is None: both_u+=1
            elif a is None or b is None: one_u+=1
            else: known.append((a,b)); local.append((a,b)); marg[a]+=1; marg[b]+=1
        if local: by_case.append(Q(sum(a==b for a,b in local),len(local)))
    n=len(known); p=ratio(sum(a==b for a,b in known),n)
    # Pooled pair-marginal kappa; descriptive, correlated pairs, no naive CI.
    expected=sum((Q(v,2*n)**2 for v in marg.values()),Q(0)) if n else None
    k=None if expected is None or expected==1 else (p-expected)/(1-expected)
    r={'all_pairs':all_pairs,'known_pairs':n,'one_U':one_u,'both_U':both_u,'exact_agreement_known':p,'case_equal_agreement_known':mean(by_case),'pooled_pair_kappa_nominal':k,'known_marginals':dict(sorted((str(k),v) for k,v in marg.items()))}
    if ordinal:
        require(all(type(v) is int and 0<=v<=4 for v in marg),'ordinal grade range')
        r['unordered_grade_pair_counts']={str(a)+':'+str(b):v for (a,b),v in sorted(Counter(tuple(sorted((a,b))) for a,b in known).items())}
        r['within_one_known']=ratio(sum(abs(a-b)<=1 for a,b in known),n)
        r['mean_abs_grade_difference']=mean([Q(abs(a-b)) for a,b in known])
        obs=mean([Q((a-b)**2,16) for a,b in known]); exp=sum((Q(va*vb,(2*n)**2)*Q((a-b)**2,16) for a,va in marg.items() for b,vb in marg.items()),Q(0)) if n else None
        r['quadratic_weighted_pair_kappa']=None if not exp else 1-obs/exp
    return r

def numeric_stats(rows):
    vals=[v for row in rows for v in row]; pairs=[(a,b) for row in rows for a,b in itertools.combinations(row,2) if a is not None and b is not None]; known=[v for v in vals if v is not None]; n=len(known)
    return {'observations':len(vals),'known':n,'U':len(vals)-n,'U_rate':ratio(len(vals)-n,len(vals)),'zero_rate_known':ratio(sum(v==0 for v in known),n),'ceiling_rate_known':ratio(sum(v==4 for v in known),n),'mean_known':mean(known),'known_pairs':len(pairs),'mean_abs_difference':mean([abs(a-b) for a,b in pairs]),'exact_agreement_known':ratio(sum(a==b for a,b in pairs),len(pairs))}

def classify(x): return 'approve' if x in 'AB' else 'reject' if x=='E' else 'pending'
def compare(a,b):
    if a is None or b is None:return 'unavailable'
    if a==b:return 'exact'
    if classify(a)=='approve' and classify(b)=='reject':return 'discordant_approval'
    if classify(a)=='reject' and classify(b)=='approve':return 'discordant_rejection'
    if 'pending' in (classify(a),classify(b)):return 'uncertainty_or_investigation_difference'
    return 'startup_authorization_difference'

def arm_for(r,idx,o):
    if r['status']!='VALID': return None
    lo,hi=map(Q,r['reviewer_bounds'][idx]); t=Q(r['T']); i=M1.quant(lo,hi,t); v08=int(i!=0); v=int(all([*o['V01_V07'],v08])); g=M1.decide(o['H'],o['K'],i,o['FS'],v)
    return {'bounds':[lo,hi],'I':i,'V08':v08,'V':v,'G1':g}

def ref_consensus(votes):
    c=Counter(x['G1'] for x in votes); return next((k for k,v in c.items() if 3*v>=2*len(votes) and v>=2),None) if votes else None

def case_record(entry,root,expected,model_ids,ref_ids,cutoff_registry):
    # externally supplied pin and trust registry are administrative trust inputs; not self-authenticating
    require(entry['kind'] in ('CONSTRUCTED','HISTORICAL','PROSPECTIVE'),'case kind')
    require(txt(entry['case_id']) and txt(entry['stratum']) and txt(entry['source_basis']),'case metadata'); require(type(entry['minutes_shared']) is dict and set(entry['minutes_shared'])==set(PHASES)-{'old_score','new_score'},'shared phase schema')
    def minute(x):
        require(x is None or (type(x) is int and x>=0),'minutes must be nonnegative integer or null'); return x
    for x in entry['minutes_shared'].values(): minute(x)
    pin=cutoff_registry[entry['case_id']]; require(pin['archive_sha256']==entry['archive_sha256'],'archive pin not independently registered'); require(pin['run_hash']==entry['run_hash'],'run not independently registered')
    path=(root/entry['archive']).resolve(); require(path.is_relative_to(root.resolve()),'archive path outside pilot directory')
    trust=pin['trust']; engine=E.restore_archive(read(path),pin['archive_sha256'],trust['roles'],trust['authorities']); o=engine.replay(entry['run_hash']); require(o['case_id']==entry['case_id'] and o['mode']=='TRIAL' and o['operational_arm'] is None,'only non-operational trial runs'); require(not any(r['kind'] in ('G1_D_ISSUE','G1_OTHER_ISSUE','G1_B_CONFIRM') for r in engine.audit.export()),'no issuance in pilot archive')
    c=engine._cases[o['case_id']]['case']; require(c['plan_hash']==pin['plan_hash'],'unregistered plan'); require(E.digest(engine._plans[c['id']]['plan']['evidence_manifest'])==pin['evidence_manifest_hash'],'evidence manifest mismatch')
    require({r['id']:r['order'] for r in o['review_order']}==expected,'assignment mismatch'); require(set(expected)==set(model_ids),'model panel mismatch')
    sessions=entry['sessions']; require(set(sessions)==set(model_ids),'session panel mismatch')
    for r in o['review_order']:
        s=sessions[r['id']]; require(s['actual_order']==r['order'] and s['times']==r['times'],'actual scoring order/times mismatch'); require(s['independent'] is True and s['prior_hidden'] is True and s['iri_hidden'] is True,'blinding deviation: exclude from compliant analysis'); require(set(s['minutes'])=={'old_score','new_score'},'scoring time schema'); [minute(v) for v in s['minutes'].values()]
        require(set(s['gate_pre'])==set(GATES),'independent gate record');
        for g,n in GATES.items(): require(len(s['gate_pre'][g])==n and all(type(v) is int and v in (-1,0,1) for v in s['gate_pre'][g]),'gate values')
        require(txt(s['gate_reason']),'independent gate reason')
    votes=entry['reference']; require(len(votes)==len(ref_ids) and {x['id'] for x in votes}==set(ref_ids),'independent reference panel mismatch')
    for v in votes:
        require(v['G1'] in list(DEC) and txt(v['reason']) and v['blind'] is True and v['cutoff']==c['cutoff'],'reference decision or blindness invalid'); require(bool(v['evidence_ids']) and set(v['evidence_ids'])<=set(engine._plans[c['id']]['plan']['evidence_manifest']),'reference evidence out of frozen pack'); require(E.utc(v['signed_at'])>=E.utc(c['cutoff']),'reference timestamp'); require(v['no_later_outcomes'] is True,'reference hindsight')
    pconf=engine.registry.get(c['new_config'])['content']; ppanel=entry['p01_content']; require(len(ppanel)==len(ref_ids) and {p['id'] for p in ppanel}==set(ref_ids),'content review panel');
    for p in ppanel:
        require(p['verdict'] in ('DISTINGUISHABLE','BINARY_ONLY','INSUFFICIENT') and txt(p['reason']),'P01 content review'); require(p['blind'] is True,'content panel must be score blind')
    require(entry['threshold_star_status']=='UNCALIBRATED','M5 cannot mark D as calibrated');
    return {'entry':entry,'result':o,'case':c,'pconfig':pconf,'reference_consensus':ref_consensus(votes),'individual':{a:{r['id']:arm_for(o['results'][a],i,o) for i,r in enumerate(o['review_order'])} for a in ARMS}}

def analyze(manifest,registry,root):
    require(manifest['schema']=='RP005-pilot-1','schema'); require(manifest['mode'] in ('SYNTHETIC_TOOL_TEST','REAL_PILOT'),'mode'); ids=manifest['model_reviewers']; refs=manifest['reference_reviewers']; require(len(ids)>=3 and len(refs)>=3 and len(set(ids))==len(ids) and len(set(refs))==len(refs) and not set(ids)&set(refs),'separate panels of at least 3')
    cases=manifest['cases']; caseids=[c['case_id'] for c in cases]; require(len(caseids)==len(set(caseids)) and set(caseids)==set(registry),'case registry exact match'); require(manifest['assignments']==assignments(caseids,ids,manifest['seed']),'preassigned schedule mismatch'); require(all(c['kind']=='CONSTRUCTED' for c in cases) if manifest['mode']=='SYNTHETIC_TOOL_TEST' else all(c['kind']!='CONSTRUCTED' for c in cases),'never mix constructed and real')
    records=[case_record(c,root,manifest['assignments'][c['case_id']],ids,refs,registry) for c in cases]; strata={}
    for r in records: strata.setdefault(r['entry']['kind'],[]).append(r)
    return out({'mode':manifest['mode'],'case_count':len(records),'model_panel_n':len(ids),'reference_panel_n':len(refs),'D_status':'UNCALIBRATED_SENSITIVITY_ONLY','strata':{kind:summarize(rs,ids) for kind,rs in strata.items()},'case_details':[{ 'case_id':r['entry']['case_id'],'group':r['entry']['stratum'],'config_hashes':r['result']['configs'],'reference_votes':r['entry']['reference'],'reference_consensus':r['reference_consensus'],'individual':r['individual'],'joint':r['result']['results'],'P01_content':r['entry']['p01_content']} for r in records]})

def summarize(rs,ids):
    armstats={}; transitions={}; measurements={}; gates={}; pgrades=[]; pcounts=Counter(); pflags=[]; pgroup={}; pairs_corr={}
    for d,codes in [('old',E.OLD_IDS),('new',E.NEW_IDS)]:
        valid=[r for r in rs if d in r['result']['measurements']]; measurements[d]={code:numeric_stats([[None if (v:=r['result']['measurements'][d][i][code]['score']) is None else Q(v) for i in ids] for r in valid]) for code in codes}
        measurements[d]['blocked_cases']=len(rs)-len(valid)
        measurements[d]['U_reason_counts']={}
        for code in codes:
            reasons=Counter()
            for r in valid:
                for i in ids:
                    m=r['result']['measurements'][d][i][code]
                    if m['score'] is None:
                        u=m['unknown_reason']; reasons['unresolved_fact_or_dependency' if isinstance(u,str) or (isinstance(u,dict) and u.get('unresolved')) else 'statistic_or_grade_undefined']+=1
            measurements[d]['U_reason_counts'][code]=dict(reasons)
        # descriptive pooled score correlations, pairwise complete, no independence or causal claim
        if d=='new':
            for a,b in itertools.combinations(codes,2):
                xy=[(Q(x),Q(y)) for r in valid for i in ids if (x:=r['result']['measurements'][d][i][a]['score']) is not None and (y:=r['result']['measurements'][d][i][b]['score']) is not None]
                n=len(xy); corr=None
                if n>=3 and len({x for x,y in xy})>1 and len({y for x,y in xy})>1: corr=format(statistics.correlation([float(x) for x,y in xy],[float(y) for x,y in xy]),'.8f')
                pairs_corr[a+':'+b]={'n':n,'pearson_descriptive':corr}
    for r in rs:
        o=r['result']; content=r['entry']['p01_content']; binary_votes=sum(p['verdict']=='BINARY_ONLY' for p in content); group=r['entry']['stratum']; profile=[]
        if 'new' in o['measurements']:
            for i in ids:
                x=o['measurements']['new'][i]['P01']['extra']['normalized']; _,_,g=M3.normalize_profile(x['B'],[x[k] for k in ('Q2','Q3','Q4')]); profile.append(g); pcounts['U' if g is None else str(g)]+=1
            pgrades.append(profile); pgroup.setdefault(group,[]).append(profile)
        if binary_votes>=2 or r['pconfig']['status']=='CONFIG_PENDING': pflags.append({'case':o['case_id'],'action':'RETURN_M2_CONTENT_REVIEW','binary_votes':binary_votes,'config_status':r['pconfig']['status']})
    for g,n in GATES.items():
        gates[g]=[pair_stats([[r['entry']['sessions'][i]['gate_pre'][g][j] for i in ids] for r in rs]) for j in range(n)]
    for a in ARMS:
        valid=[r for r in rs if r['result']['results'][a]['status']=='VALID']; rows=[[r['individual'][a][i]['G1'] for i in ids] for r in valid]; comp=Counter(compare(r['result']['results'][a]['G1'],r['reference_consensus']) for r in valid)
        armstats[a]={'eligible_cases':len(valid),'blocked_cases':len(rs)-len(valid),'joint_decisions':dict(Counter(r['result']['results'][a]['G1'] for r in valid)),'individual_agreement_shared_gates':pair_stats(rows),'reference_comparison':dict(comp),'reference_unresolved':sum(r['reference_consensus'] is None for r in valid),'mean_interval_width':mean([Q(r['result']['results'][a]['bounds'][1])-Q(r['result']['results'][a]['bounds'][0]) for r in valid]),'individual_decision_disagreement_cases':sum(len(set(row))>1 for row in rows)}
    for a,b in ('AB','BC','CD'):
        tab=Counter(); deltas=[]; n=0
        for r in rs:
            x,y=[r['result']['results'][z] for z in (a,b)]
            if x['status']==y['status']=='VALID':
                n+=1; tab[x['G1']+'>'+y['G1']]+=1; deltas.append([Q(y['bounds'][j])-Q(x['bounds'][j]) for j in (0,1)])
        transitions[a+b]={'paired_n':n,'unavailable':len(rs)-n,'decisions':dict(tab),'mean_lower_delta':mean([x[0] for x in deltas]),'mean_upper_delta':mean([x[1] for x in deltas])}
    times={}; order={}
    for phase in PHASES:
        vals=([r['entry']['sessions'][i]['minutes'][phase] for r in rs for i in ids] if phase in ('old_score','new_score') else [r['entry']['minutes_shared'][phase] for r in rs]); known=[v for v in vals if v is not None]; times[phase]={'n':len(vals),'missing':len(vals)-len(known),'median_minutes':None if not known else Q(statistics.median(known)),'sum_known_minutes':sum(known)}
    complete_totals=[]
    for r in rs:
        v=list(r['entry']['minutes_shared'].values())+[r['entry']['sessions'][i]['minutes'][phase] for i in ids for phase in ('old_score','new_score')]
        if all(x is not None for x in v):complete_totals.append(sum(v))
    times['total_person_minutes_complete_cases']={'complete_n':len(complete_totals),'incomplete_n':len(rs)-len(complete_totals),'median':None if not complete_totals else Q(statistics.median(complete_totals))}
    for seq in ('AB','BA'):
        vals=[]; widths=[]
        for r in rs:
            for i in ids:
                if r['entry']['sessions'][i]['actual_order']==seq:
                    x,y=[r['individual'][a][i] for a in 'AB'];
                    if x is not None and y is not None: vals.append(y['bounds'][0]-x['bounds'][0]); widths.append(y['bounds'][1]-x['bounds'][1])
        order[seq]={'paired_n':len(vals),'mean_lower_B_minus_A':mean(vals),'mean_upper_B_minus_A':mean(widths)}
    return {'n':len(rs),'arms':armstats,'paired_transitions':transitions,'measurements':measurements,'P01':{'grade_distribution':dict(pcounts),'agreement':pair_stats(pgrades,ordinal=True),'by_problem_type':{g:pair_stats(p,ordinal=True) for g,p in pgroup.items()},'return_M2_flags':pflags,'status':'NOT_EMPIRICALLY_VALIDATED'},'reference_panel_agreement':pair_stats([[v['G1'] for v in r['entry']['reference']] for r in rs]),'pre_resolution_gate_agreement':gates,'cost':times,'order_descriptive':order,'new_score_correlations':pairs_corr}

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('manifest'); p.add_argument('registry'); p.add_argument('output'); a=p.parse_args(); m=Path(a.manifest); write(a.output,analyze(read(m),read(a.registry),m.parent)); print('Pilot analysis saved; no real validation claim.')
