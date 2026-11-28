"""RP-004 candidate reference engine. Python 3.10+, standard library only.
Human findings and external authenticated identity are trust inputs, not inferred here.
"""
from __future__ import annotations
import json, hashlib, copy, importlib.util, sys, math, re
from pathlib import Path
from fractions import Fraction as Q
from datetime import datetime, timezone
from itertools import product
from uuid import uuid4

ROOT=Path(__file__).resolve().parent

def load_base(pattern, name):
    path=next((ROOT/'baseline').glob(pattern))
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec); sys.modules[name]=mod; spec.loader.exec_module(mod)
    return mod
M1=load_base('*Rev.3*validation.py','frozen_m1')
M3=load_base('*v0.2_M3_validation.py','frozen_m3')
M2=M3.m2
GROUPS=M2.GROUPS; IDS=M3.IDS
OLD_IDS=[f'{g}{i:02}' for g in GROUPS for i in range(1,5)]
NEW_IDS=[s[3:] for s in IDS]
CHECKLISTS=set(NEW_IDS)-{'P01','S01','S02','S03','S04','C02'}

def fail(cond,msg):
    if not cond: raise ValueError(msg)
def nonempty(x): return isinstance(x,str) and bool(x.strip())
def number(x):
    fail(type(x) in (str,int,Q),'exact number required')
    fail(len(str(x))<=128,'numeric input too long')
    if isinstance(x,str):
        import re
        fail(bool(re.fullmatch(r'[+-]?\d{1,64}(?:\.\d{1,64}|/\d{1,64})?',x)), 'use bounded decimal or fraction text')
    n=Q(x); fail(n.numerator.bit_length()<=512 and n.denominator.bit_length()<=512,'numeric resource bound'); return n

def shape(x):
    count=0; budget=1
    def walk(y,d):
        nonlocal count,budget
        count+=1; fail(count<=30000 and d<=20,'input resource bound')
        if isinstance(y,dict):
            for k,v in y.items(): fail(nonempty(k) and len(k)<=256,'invalid key'); walk(v,d+1)
        elif isinstance(y,list):
            for v in y: walk(v,d+1)
        elif type(y) is str:
            fail(len(y)<=16000,'text too long')
            if re.fullmatch(r'[+-]?\d{1,64}(?:\.\d{1,64}|/\d{1,64})?',y):
                try: n=Q(y)
                except ZeroDivisionError: return # field-specific validation rejects invalid numeric input
                budget=math.lcm(budget,abs(n.numerator) or 1,n.denominator); fail(budget.bit_length()<=8192,'numeric diversity resource limit')
        elif type(y) is int: fail(y.bit_length()<=512,'integer too large')
        elif y is None or type(y) is bool: pass
        else: raise ValueError('JSON input only; floats forbidden')
    walk(x,0)

def canonical(x):
    shape(x); return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def digest(x): return hashlib.sha256(canonical(x).encode()).hexdigest()
def parse(s):
    fail(len(s.encode())<=4_000_000,'JSON too large')
    def pairs(p):
        d={}
        for k,v in p: fail(k not in d,'duplicate JSON key'); d[k]=v
        return d
    def bad(_): raise ValueError('non-exact JSON number; use string')
    x=json.loads(s,object_pairs_hook=pairs,parse_float=bad,parse_constant=bad); shape(x); return x

def exact_out(x):
    if isinstance(x,Q): return str(x)
    if isinstance(x,(list,tuple)): return [exact_out(i) for i in x]
    if isinstance(x,dict): return {k:exact_out(v) for k,v in x.items()}
    return x

def utc(s):
    fail(nonempty(s),'timestamp required'); t=datetime.fromisoformat(s.replace('Z','+00:00')); fail(t.tzinfo is not None,'timezone required'); return t.astimezone(timezone.utc)
def tern(x): fail(type(x) is int and x in (-1,0,1),'invalid ternary state'); return x
def binary(x): fail(x is None or type(x) is int and x in (0,1),'invalid binary finding'); return x

def org_id(x):
    fail(isinstance(x,str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,127}',x) is not None,'invalid organization ID')
    return x

def validate_config(c):
    shape(c)
    for k in ('id','version','owner','reason','scope','directory','status'): fail(nonempty(c[k]),'config metadata '+k)
    ids=c['organization_ids']; fail(isinstance(ids,list) and bool(ids),'explicit organization scope required'); [org_id(x) for x in ids]; fail(len(set(ids))==len(ids),'duplicate organization ID')
    fail(c['directory'] in ('old','new') and c['status'] in ('VALID','CONFIG_PENDING'),'config state')
    if c['status']=='CONFIG_PENDING':
        fail(nonempty(c['block_reason']) and nonempty(c['review_path']),'block metadata'); return
    w=c['weights']; fail(set(w)==set(GROUPS),'weight keys'); w={k:number(v) for k,v in w.items()}
    fail(all(v>=0 for v in w.values()) and sum(w.values())>0,'invalid weights')
    fail(0<=number(c['threshold'])<=100,'threshold')
    for k in ('problem','window','population_definition','event_definition','exposure_unit','evidence_policy','scenario','measurement_rationale'):
        fail(nonempty(c[k]),'missing locked design '+k)
    if c['directory']=='new':
        fail(sum(w[k] for k in 'PSNCR')>0,'five-item weights')
        fail(0<=number(c['threshold_star'])<=100,'threshold star')
        fail(set(c['p_conditions'])=={'B','Q2','Q3','Q4'} and all(nonempty(v) for v in c['p_conditions'].values()) and len(set(c['p_conditions'].values()))==4,'P01 conditions')
        fail(c['p_intermediate_justification'].strip()!='','P01 justification')
        for k in ('P01','C02','S03'): M3.ordinal(None,[number(v) for v in c['maps'][k]])
        fail(c['coverage_mode'] in ('event_count','event_ratio','cumulative_ratio','cumulative_count'),'coverage mode')
        fail(c['intensity_mode'] in ('category','continuous'),'intensity mode')
        for k in ('S01','S02','S04')+ (('S03',) if c['intensity_mode']=='continuous' else ()):
            fail(number(c['caps'][k])>0,'invalid cap')
        if c['coverage_mode'].endswith('ratio'): fail(number(c['caps']['S01'])<=1,'ratio cap')
        fail(number(c['frequency_multiplier'])>0,'frequency multiplier')
        fail(set(c['checklists'])==CHECKLISTS,'checklist keys')
        for code,items in c['checklists'].items():
            fail(isinstance(items,dict),'checklist must be keyed')
            for item,weight in items.items(): fail(number(weight)>0,'checklist weight')
        fail(c['e02_mode'] in ('checklist','ratio'),'E02 mode')
        fail(nonempty(c['category_definition']),'category definition')
        fail(c['population_mode'] in ('fixed','per_event'),'population mode'); fail(c['population_mode']=='fixed' or c['coverage_mode']=='event_ratio','per-event population requires event ratio coverage'); fail(set(c['units'])=={'S01','S02','S03','S04'} and all(nonempty(v) for v in c['units'].values()),'severity units');
        fail(c['scenario'] in ('actual','prospective_single'),'unsupported scenario aggregation: requires separate approved implementation')
        if c['scenario']=='prospective_single': fail(c['coverage_mode'].startswith('event_'),'prospective uses conditional single-event coverage')
        fail(set(c['checklist_definitions'])==CHECKLISTS,'checklist definition keys')
        for code,items in c['checklists'].items():
            fail(set(c['checklist_definitions'][code])==set(items) and all(nonempty(x) for x in c['checklist_definitions'][code].values()),'locked checklist criteria '+code)

class Audit:
    def __init__(self): self._rows=[]
    def add(self,kind,actor,at,body):
        utc(at); fail(nonempty(actor),'actor'); fail(not self._rows or utc(at)>=utc(self._rows[-1]['at']),'audit time reversal'); b={'seq':len(self._rows)+1,'kind':kind,'actor':actor,'at':at,'prev':self._rows[-1]['hash'] if self._rows else 'GENESIS','body':exact_out(body)}
        b['hash']=digest(b); self._rows.append(b); return b['hash']
    def export(self): return copy.deepcopy(self._rows)
    @staticmethod
    def verify(rows):
        prev='GENESIS'
        for i,r in enumerate(rows,1):
            if r.get('seq')!=i or r.get('prev')!=prev or r.get('hash')!=digest({k:v for k,v in r.items() if k!='hash'}): return False
            prev=r['hash']
        return True

class Registry:
    """Role registry is provisioned by trusted external organization, not case submitter."""
    def __init__(self,roles,audit): self._roles=copy.deepcopy(roles); self._configs={}; self.audit=audit
    def require(self,actor,role): fail(role in self._roles.get(actor,[]),'actor lacks '+role)
    def register(self,c,actor,at):
        self.require(actor,'config_approver'); utc(at); validate_config(c); key=(c['id'],c['version']); fail(key not in self._configs,'immutable version already exists'); fail(actor!=c['owner'],'owner cannot self-approve in reference policy')
        rec={'content':copy.deepcopy(c),'hash':digest(c),'approved_by':actor,'approved_at':at}; self.audit.add('CONFIG_REGISTER',actor,at,rec); self._configs[key]=rec; return rec['hash']
    def get(self,ref):
        key=(ref['id'],ref['version']); rec=self._configs[key]; fail(ref['hash']==rec['hash'],'config hash mismatch'); return copy.deepcopy(rec)

class Facts:
    def __init__(self,rows,cutoff):
        self.rows=rows; self.cutoff=utc(cutoff)
        for id,r in rows.items():
            fail(r['status'] in ('KNOWN','U'),'fact status'); fail(nonempty(r['reviewer']) and nonempty(r['statement']),'fact metadata'); fail(utc(r['at'])<=self.cutoff,'fact after evidence cutoff')
            if r['status']=='KNOWN': fail(r['value'] is not None and bool(r['evidence']) and all(nonempty(x) for x in r['evidence']),'known fact needs evidence/value')
            else: fail(r['value'] is None and nonempty(r['reason']) and nonempty(r['supplement']),'U needs reason and supplement')
    def get(self,id): return self.rows[id]['value']
    def evidence(self,ids): return sorted({e for id in ids for e in self.rows[id]['evidence']})
    def value(self,record,validate):
        # Validate the submitted primary value before dependencies can mask it.
        fail(isinstance(record,dict) and nonempty(record.get('fact')) and isinstance(record.get('requires',[]),list) and all(nonempty(i) for i in record.get('requires',[])),'fact reference shape')
        ids=[record['fact'],*record.get('requires',[])]; fail(len(set(ids))==len(ids),'duplicate dependency')
        raw=self.get(record['fact'])
        if raw is not None: validate(raw)
        for id in ids: self.get(id)
        return (None if any(self.get(i) is None for i in ids) else raw),ids

def raw_grade(v):
    fail(type(v) is int and 0<=v<=4,'invalid ordinal grade')
def raw_restriction(v):
    fail(type(v) is int and 0<=v<=3,'invalid restriction category')
def raw_nonnegative(v):
    fail(number(v)>=0,'negative raw quantity')
def raw_positive(v):
    fail(number(v)>0,'nonpositive raw quantity')
def raw_population(v):
    fail(type(v) is int and v>0,'population')
def raw_ratio(v):
    fail(0<=number(v)<=1,'ratio outside [0,1]')
def raw_old_score(v):
    fail(0<=number(v)<=4,'old score range')
def raw_gate(name,row,v):
    if name=='FS' and v=='NA': fail(nonempty(row.get('na_reason')),'FS nonapplicability reason')
    else: tern(v)


def measure_new(c,inp,f):
    """Structured human-adjudicated inputs; no NLP/evidence authenticity inference."""
    out={}; logs={}
    def put(code,x,raw,ids,extra=None):
        fail(x is None or 0<=x<=4,'score range'); ids=sorted(set(ids)); logs[code]={'score':x,'raw':raw,'facts':ids,'evidence':f.evidence(ids),'unknown_reason':({'unresolved':{i:{'reason':f.rows[i]['reason'],'supplement':f.rows[i]['supplement']} for i in ids if f.get(i) is None},'statistic_or_grade_undefined':True} if x is None else None),'extra':extra or {}}; out[code]=x
    p=inp['P01']; fail(set(p)==set(c['p_conditions']),'P01 inputs'); labels=('B','Q2','Q3','Q4'); pairs=[f.value(p[k],binary) for k in labels]; raw=[binary(v) for v,_ in pairs]
    # 原始嵌套事实的矛盾必须先于引用依赖导致的 U 检查。
    primary=[f.get(p[k]['fact']) for k in labels]
    M3.normalize_profile(primary[0],primary[1:])
    norm,trace,g=M3.normalize_profile(raw[0],raw[1:]); derived={k:{**v,'premise_fact_ids':sorted({i for name in v['premises'] for i in pairs[labels.index(name)][1]})} for k,v in trace.items()}
    put('P01',M3.ordinal(g,[number(x) for x in c['maps']['P01']]),dict(zip(labels,raw)),sum((ids for _,ids in pairs),[]),{'normalized':dict(zip(labels,norm)),'derived':derived})
    # Ledger fact contains event IDs and coverage references. Coverage fact contains object IDs + intensity/duration references.
    sev=inp['severity']; ids_by={k:[] for k in ('S01','S02','S03','S04')}
    def validate_objects(objects):
        # Even a masked coverage record may contain submitted known child values.
        fail(isinstance(objects,dict),'object list')
        for obj,rec in objects.items():
            if c['intensity_mode']=='continuous': f.value(rec['intensity'],raw_nonnegative)
            else:
                for key,check in [('deprived',binary),('restriction',raw_restriction),('equivalent',binary)]: f.value(rec[key],check)
            f.value(rec['duration'],raw_nonnegative)
    def validate_ledger(ledger):
        fail(isinstance(ledger,dict),'ledger shape')
        # A known single-scenario ledger must be valid before dependency U masks it.
        if c['scenario']=='prospective_single':
            fail(len(ledger)==1,'single prospective scenario required')
        for ref in ledger.values():
            if c['population_mode']=='per_event':
                f.value(ref['population'],raw_population); ref=ref['coverage']
            f.value(ref,validate_objects)
    def read(rec,targets,validate):
        v,ids=f.value(rec,validate)
        for code in targets: ids_by[code]+=ids
        return v
    complete=read(sev['complete'],ids_by,binary); binary(complete)
    ledger=read(sev['ledger'],ids_by,validate_ledger); population=read(sev['population'],['S01'],raw_population) if c['population_mode']=='fixed' else None; exposure=read(sev['exposure'],['S02'],raw_positive)
    # 对已知主事实先核验基数；依赖 U 不得掩盖已确定的矛盾。
    raw_ledger=f.get(sev['ledger']['fact'])
    raw_fixed=f.get(sev['population']['fact']) if c['population_mode']=='fixed' else None
    known_objects=set()
    if raw_ledger is not None:
        for ref in raw_ledger.values():
            raw_pop=raw_fixed
            if c['population_mode']=='per_event':
                raw_pop=f.get(ref['population']['fact']); ref=ref['coverage']
            objects=f.get(ref['fact'])
            if objects is not None:
                fail(raw_pop is None or len(objects)<=raw_pop,'object list')
                known_objects.update(objects)
        if c['population_mode']=='fixed':
            fail(raw_fixed is None or len(known_objects)<=raw_fixed,'cumulative population')
    if population is not None: fail(type(population) is int and population>0,'population')
    if exposure is not None: exposure=number(exposure); fail(exposure>0,'exposure')
    covers=[]; event_ratios=[]; intensities=[]; durations=[]; unique=set(); all_coverage=True
    if ledger is not None:
        fail(isinstance(ledger,dict),'ledger shape')
        for event,ref in ledger.items():
            pop_e=population
            if c['population_mode']=='per_event':
                pop_e=read(ref['population'],['S01'],raw_population); fail(pop_e is None or type(pop_e) is int and pop_e>0,'per-event population'); ref=ref['coverage']
            objects=read(ref,['S01','S03','S04'],validate_objects)
            if objects is None: all_coverage=False; continue
            fail(isinstance(objects,dict) and (pop_e is None or len(objects)<=pop_e),'object list'); covers.append(len(objects)); event_ratios.append(None if pop_e is None else Q(len(objects),pop_e)); unique.update(objects); ts=[]
            for obj,rec in objects.items():
                if c['intensity_mode']=='continuous':
                    h=read(rec['intensity'],['S03'],raw_nonnegative); h=None if h is None else number(h); fail(h is None or h>=0,'negative intensity')
                else:
                    h=M3.category_grade(*[read(rec[k],['S03'],check) for k,check in [('deprived',binary),('restriction',raw_restriction),('equivalent',binary)]])
                t=read(rec['duration'],['S04'],raw_nonnegative); t=None if t is None else number(t); fail(t is None or t>=0,'negative duration'); intensities.append(h); ts.append(t)
            durations.append(max(ts) if ts and all(t is not None for t in ts) else None)
    fail(c['population_mode']=='per_event' or population is None or len(unique)<=population,'cumulative population')
    n=len(ledger) if complete==1 and ledger is not None else None
    forecast=None
    if c['scenario']=='prospective_single':
        forecast=read(sev['forecast_count'],['S02'],raw_nonnegative); forecast=None if forecast is None else number(forecast); fail(forecast is None or forecast>=0,'negative forecast count')
    z1=z2=z3=z4=None; x3=None
    mode=c['coverage_mode']
    if n is not None:
        if exposure is not None:
            numerator=forecast if c['scenario']=='prospective_single' else n
            if numerator is not None: z2=Q(numerator)/exposure*number(c['frequency_multiplier'])
        if all_coverage:
            if mode.startswith('cumulative'): z1=Q(len(unique)) if population is not None else None
            else: z1=M3.mean([Q(x) for x in covers])
            if mode=='event_ratio': z1=M3.mean(event_ratios)
            elif mode=='cumulative_ratio': z1=None if population is None or z1 is None else z1/population
            kwargs={'k':number(c['caps']['S03'])} if c['intensity_mode']=='continuous' else {'values':[number(v) for v in c['maps']['S03']]}
            x3=M3.s03(intensities,mode=c['intensity_mode'],**kwargs); z3=intensities; z4=M3.mean(durations)
    if c['scenario']=='prospective_single' and forecast is not None and exposure is not None: z2=forecast/exposure*number(c['frequency_multiplier'])
    for code,z in [('S01',z1),('S02',z2),('S04',z4)]: put(code,M3.cap(z,number(c['caps'][code])),z,ids_by[code])
    put('S03',x3,z3,ids_by['S03'],{'mode':c['intensity_mode'],'object_event_mean':M3.mean(intensities) if c['intensity_mode']=='continuous' and n is not None and all_coverage else None})
    for code in sorted(CHECKLISTS):
        if code=='E02' and c['e02_mode']=='ratio':
            v,ids=f.value(inp[code],raw_ratio); put(code,M3.unit_ratio(None if v is None else number(v)),v,ids); continue
        rs=inp[code]; items=c['checklists'][code]; fail(set(rs)==set(items),'locked checklist mismatch '+code); rows=[]; ids=[]
        for item,w in items.items():
            v,refs=f.value(rs[item],binary); rows.append((number(w),binary(v))); ids+=refs
        r=M3.ratio(rows); put(code,None if r is None else 4*r,dict(zip(items,[s for _,s in rows])),ids)
    v,ids=f.value(inp['C02'],raw_grade); put('C02',M3.ordinal(v,[number(x) for x in c['maps']['C02']]),v,ids)
    fail(set(out)==set(NEW_IDS),'new directory shape'); return out,logs

def measure_old(inp,f):
    fail(set(inp)==set(OLD_IDS),'old directory shape'); out={}; logs={}
    for code,rec in inp.items():
        v,ids=f.value(rec,raw_old_score); v=None if v is None else number(v); fail(v is None or 0<=v<=4,'old score range'); out[code]=v; logs[code]={'score':v,'facts':ids,'evidence':f.evidence(ids),'unknown_reason':'unresolved dependency' if v is None else None}
    return out,logs

def bounds(scores,weights):
    return M1.interval([[v for k,v in sorted(scores.items()) if k[0]==g] for g in weights],[number(w) for w in weights.values()])

class Permissions:
    """Trusted actor IDs supplied by caller; every grant tied to an explicit requirement."""
    def __init__(self,authorities,registry,audit): self._authorities=copy.deepcopy(authorities); self.registry=registry; self.audit=audit; self._grants={}; self._decisions={}
    @staticmethod
    def validate_req(r):
        for k in ('id','dataset','person','purpose'): fail(nonempty(r[k]),'requirement '+k)
        fail(isinstance(r['fields'],list) and bool(r['fields']) and all(nonempty(v) for v in r['fields']) and len(set(r['fields']))==len(r['fields']),'fields')
        fail(utc(r['start'])<utc(r['end']),'permission interval')
    @staticmethod
    def covers(g,r): return all(g[k]==r[k] for k in ('dataset','person','purpose')) and set(r['fields'])<=set(g['fields']) and utc(g['start'])<=utc(r['start'])<utc(r['end'])<=utc(g['end'])
    def plan(self,grant,actor,at):
        self.validate_req(grant); fail(grant['id'] not in self._grants,'duplicate grant'); fail(actor in self._authorities.get(grant['dataset'],[]),'no dataset authority'); fail(nonempty(grant['basis']),'authority basis required'); fail(grant.get('commitment')=='WILL_GRANT_AT_OR_BEFORE_ISSUANCE','explicit concurrent permission commitment required'); utc(at)
        g={**copy.deepcopy(grant),'authority':actor,'committed_at':at,'signed_at':None,'revoked_at':None}; self.audit.add('GRANT_COMMIT',actor,at,g); self._grants[g['id']]=g
    def sign(self,id,actor,at):
        g=self._grants[id]; fail(actor==g['authority'] and actor in self._authorities.get(g['dataset'],[]),'wrong grant authority'); fail(g['signed_at'] is None and g['revoked_at'] is None and utc(at)>=utc(g['committed_at']) and utc(at)<utc(g['end']),'grant cannot sign'); self.audit.add('GRANT_SIGN',actor,at,{'id':id}); g['signed_at']=at
    def revoke(self,id,actor,at):
        g=self._grants[id]; fail(actor==g['authority'] and g['revoked_at'] is None and utc(at)>=utc(g['signed_at'] or g['committed_at']),'invalid revocation'); self.audit.add('GRANT_REVOKE',actor,at,{'id':id}); g['revoked_at']=at
    def ready(self,requirements,at,*,provisional=False):
        t=utc(at); fail(len({r['id'] for r in requirements})==len(requirements),'duplicate requirement')
        for r in requirements:
            self.validate_req(r)
            g=self._grants.get(r['grant_id']);
            if not g or not self.covers(g,r) or t<utc(g['committed_at']) or t>=utc(r['end']) or (g['revoked_at'] and t>=utc(g['revoked_at'])): return False
            if provisional:
                if g['signed_at'] is not None and utc(g['signed_at'])>t: return False
            elif g['signed_at'] is None or utc(g['signed_at'])>t or not utc(g['start'])<=t<utc(g['end']): return False
        return True
    def _issue(self,session,arm,actor,at):
        self.registry.require(actor,'g1_issuer'); fail(session['authority']==actor,'case issuer mismatch'); fail(utc(at)>=utc(session['evaluated_at']),'issuance before evaluation'); fail(session['mode']=='SIMULATED_ISSUANCE','trial outputs do not authorize'); r=session['results'][arm]; fail(r.get('G1')=='D','not a D proposal'); fail(not any(d['run_hash']==digest(session) and d['arm']==arm for d in self._decisions.values()),'already issued'); req=session['requirements']; fail(self.ready(req,at),'required grants not all effective'); fail(utc(session['start'])<=utc(at)<utc(session['end']),'decision outside period'); fail(session['operational_arm']==arm,'trial arm has no issuance authority'); id=str(uuid4()); d={'id':id,'run_hash':digest(session),'arm':arm,'issuer':actor,'signed_at':at,'start':session['start'],'end':session['end'],'requirements':copy.deepcopy(req),'research_scope':session['research_scope'],'revoked_at':None}; self.audit.add('G1_D_ISSUE',actor,at,d); self._decisions[id]=d; return id
    def revoke_decision(self,id,actor,at):
        d=self._decisions[id]; fail(actor==d['issuer'] and d['revoked_at'] is None and utc(at)>=utc(d['signed_at']),'decision revocation'); self.audit.add('G1_D_REVOKE',actor,at,{'id':id}); d['revoked_at']=at
    def may_read(self,id,request,actor,at):
        t=utc(at); d=self._decisions.get(id); ok=False
        if d and request['person']==actor and utc(d['signed_at'])<=t<utc(d['end']) and t>=utc(d['start']) and not (d['revoked_at'] and t>=utc(d['revoked_at'])) and self.ready(d['requirements'],at):
            # conservative: any necessary grant loss pauses entire original scope
            for r in d['requirements']:
                if all(request[k]==r[k] for k in ('dataset','person','purpose')) and request['fields'] and set(request['fields'])<=set(r['fields']) and utc(r['start'])<=t<utc(r['end']): ok=True; break
        self.audit.add('DATA_ACCESS_CHECK',actor,at,{'decision':id,'request':request,'allowed':ok}); return ok

class Engine:
    def __init__(self,roles,authorities): self.audit=Audit(); self.registry=Registry(roles,self.audit); self.permissions=Permissions(authorities,self.registry,self.audit); self._cases={}; self._runs={}; self._plans={}; self._signed={}; self._last_run={}
    def scoped_config(self,record,kind,at):
        organization=org_id(record['organization_id'])
        rec=self.registry.get(record[kind+'_config'])
        fail(rec['content']['directory']==kind and utc(rec['approved_at'])<=utc(at),'config directory/time')
        fail(organization in rec['content']['organization_ids'],'configuration outside case organization scope')
        return rec
    def freeze_plan(self,plan,actor,at):
        self.registry.require(actor,'case_locker'); shape(plan); utc(at); fail(plan['id'] not in self._plans,'plan already frozen'); fail(utc(plan['cutoff'])<=utc(at),'evidence cutoff in future');
        for kind in ('old','new'):
            self.scoped_config(plan,kind,at)
        fail(isinstance(plan['evidence_manifest'],dict) and all(re.fullmatch(r'[0-9a-f]{64}',v) for v in plan['evidence_manifest'].values()),'evidence manifest hashes'); fail(bool(plan['assignments']) and all(v in ('AB','BA') for v in plan['assignments'].values()),'assignment');
        for reviewer in plan['assignments']: self.registry.require(reviewer,'reviewer')
        self.audit.add('PLAN_FREEZE',actor,at,{'plan':plan,'hash':digest(plan)}); self._plans[plan['id']]={'plan':copy.deepcopy(plan),'at':at}; return digest(plan)
    def lock(self,case,actor,at):
        self.registry.require(actor,'case_locker'); utc(at); shape(case); fail(case['id'] not in self._cases,'locked case ID already exists'); self.registry.require(case['authority'],'g1_issuer'); fail(case['authority']!=case['proposer'],'proposer cannot be sole issuer'); fail(utc(case['cutoff'])<=utc(at),'future evidence cutoff'); fail(utc(case['start'])<utc(case['end']),'case period'); fail(case['operational_arm'] in (None,'A','B','C','D'),'operational arm'); fail(case['operational_arm'] is None or case.get('mode')=='SIMULATED_ISSUANCE','trial arm may not be issued'); Facts(case['facts'],case['cutoff']); fail(nonempty(case['gate_resolution']['reason']) and case['gate_resolution']['actor']==case['authority'],'gate resolution requires responsible issuer and reason'); fail(isinstance(case['dissent'],list),'dissent record');
        plan_record=self._plans[case['id']]; plan=plan_record['plan']; fail(case['plan_hash']==digest(plan),'plan hash mismatch');
        for key in ('id','organization_id','cutoff','old_config','new_config','proposer','authority','start','end','requirements','mode','operational_arm','research_scope'):
            fail(case[key]==plan[key],'locked plan field changed '+key)
        fail({r['id']:r['order'] for r in case['reviewers']}==plan['assignments'],'review assignment changed')
        fail(all(utc(plan_record['at'])<=utc(t)<=utc(at) for r in case['reviewers'] for t in r['times']),'score time outside frozen plan')
        for f in case['facts'].values():
            self.registry.require(f['reviewer'],'reviewer'); fail(set(f['evidence'])<=set(plan['evidence_manifest']),'unfrozen evidence ID')
        for arm in ('old','new'):
            self.scoped_config(case,arm,at)
        fail(len({r['id'] for r in case['requirements']})==len(case['requirements']),'duplicate requirement ID');
        for r in case['requirements']:
            self.permissions.validate_req(r); fail(nonempty(r['grant_id']),'grant link required'); fail(utc(case['start'])<=utc(r['start'])<utc(r['end'])<=utc(case['end']),'requirement outside decision')
        self.audit.add('CASE_LOCK',actor,at,{'case':case,'hash':digest(case)}); self._cases[case['id']]={'case':copy.deepcopy(case),'locked_at':at}; return digest(case)
    def evaluate(self,id,actor,at):
        self.registry.require(actor,'reviewer'); entry=self._cases[id]; fail(utc(at)>=utc(entry['locked_at']),'evaluation before lock'); case=entry['case']; ready=self.permissions.ready(case['requirements'],at,provisional=True)
        out=self._evaluate(case,at,ready); out['input_hash']=digest(case); self.audit.add('EVALUATE',actor,at,out); rid=digest(out); self._runs[rid]=copy.deepcopy(out); self._last_run[id]=rid; return rid,copy.deepcopy(out)
    def _evaluate(self,case,at,ready):
        plan=self._plans[case['id']]['plan']; fail(case['plan_hash']==digest(plan) and case['organization_id']==plan['organization_id'] and all(case[k+'_config']==plan[k+'_config'] for k in ('old','new')),'evaluation scope differs from frozen plan'); f=Facts(case['facts'],case['cutoff']); configs={k:self.scoped_config(case,k,at) for k in ('old','new')}; results={}; logs={}; aggregated={}
        for name in ('H','K','FS','V'):
            expect={'H':6,'K':3,'FS':4,'V':4}[name]; rows=case['gates'][name]; fail(len(rows)==expect,'gate length '+name); vals=[]
            for row in rows:
                v,ids=f.value(row,lambda x:raw_gate(name,row,x))
                if name=='FS' and v=='NA':
                    fail(nonempty(row.get('na_reason')),'FS nonapplicability reason'); vals.append(1)
                else: vals.append(-1 if v is None else tern(v))
            aggregated[name]=vals
        h,k,fs=[M1.aggregate(aggregated[g]) for g in ('H','K','FS')]; pre=aggregated['V']; shared=[int(h==1),int(k!=0),int(aggregated['K'][0]==-1 or aggregated['K'][2]==-1),int(pre[0]==1),int(pre[1]==1),int(ready and pre[2]==1),int(pre[3]==1)]
        scores={}; reviewers=case['reviewers']; fail(bool(reviewers) and len(reviewers)<=30 and len({r['id'] for r in reviewers})==len(reviewers),'reviewer list')
        for reviewer in reviewers:
            self.registry.require(reviewer['id'],'reviewer'); fail(reviewer.get('order') in ('AB','BA'),'scoring order required'); fail(len(reviewer.get('times',[]))==2 and utc(reviewer['times'][0])<=utc(reviewer['times'][1])<=utc(at),'scoring timestamps')
        for name,rec in configs.items():
            c=rec['content']; arms='A' if name=='old' else 'BCD'
            if c['status']=='CONFIG_PENDING':
                for a in arms: results[a]={'status':'CONFIG_PENDING','config':case[name+'_config'],'owner':c['owner'],'reason':c['block_reason'],'review_path':c['review_path'],'registered_by':rec['approved_by']}
                continue
            scores[name]=[]; logs[name]={}
            for reviewer in reviewers:
                s,l=(measure_old(reviewer[name],f) if name=='old' else measure_new(c,reviewer[name],f)); scores[name].append(s); logs[name][reviewer['id']]=l
            for a in arms:
                w=c['weights'] if a in 'AB' else {g:c['weights'][g] for g in 'PSNCR'}
                t=number(c['threshold_star'] if a=='D' else c['threshold']); lo,hi=M1.joint([bounds(s,w) for s in scores[name]]); i=M1.quant(lo,hi,t); v08=int(i!=0); v=M1.aggregate([1 if z else 0 for z in [*shared,v08]]); g=M1.decide(h,k,i,fs,v)
                assert M1.table(h,k,i,fs,v)==[g]
                results[a]={'status':'VALID','bounds':(lo,hi),'T':t,'I':i,'V08':v08,'V':v,'G1':g,'proposed_only':True,'reviewer_bounds':[bounds(s,w) for s in scores[name]],'aux':{x:M1.joint([bounds(s,{x:1}) for s in scores[name]]) for x in 'EF'},'spread':{code:{'delta':M1.spread([s[code] for s in scores[name]])[0],'known':sum(s[code] is not None for s in scores[name]),'unknown':sum(s[code] is None for s in scores[name]),'unknown_ratio':Q(sum(s[code] is None for s in scores[name]),len(scores[name]))} for code in scores[name][0]},'rule': next(rule for rule,cond in [('DR01',h==0 or k==0),('DR02',h==-1),('DR06',h==1 and i==0),('DR03',k==-1 and v==1),('DR04',k==-1),('DR07',i==-1),('DR08',fs!=1),('DR09',True)] if cond)}
        # enforce valid controlled comparison, no silent weight/threshold differences A/B
        if all(c['content']['status']=='VALID' for c in configs.values()):
            a,b=(configs[x]['content'] for x in ('old','new')); fail(all(number(a['weights'][g])==number(b['weights'][g]) for g in GROUPS) and number(a['threshold'])==number(b['threshold']),'A/B must share weights/threshold')
        return exact_out({'case_id':case['id'],'organization_id':case['organization_id'],'evaluated_at':at,'configs':{k:v['hash'] for k,v in configs.items()},'gates':aggregated,'H':h,'K':k,'FS':fs,'V01_V07':shared,'results':results,'measurements':logs,'requirements':case['requirements'],'authority':case['authority'],'start':case['start'],'end':case['end'],'operational_arm':case['operational_arm'],'mode':case.get('mode','TRIAL'),'research_scope':case['research_scope'],'plan_hash':case['plan_hash'],'gate_resolution':case['gate_resolution'],'gate_inputs':case['gates'],'review_order':[{'id':r['id'],'order':r.get('order'),'times':r.get('times')} for r in reviewers],'permission_provisional':ready,'dissent':case['dissent']})
    def replay(self,rid):
        original=self._runs[rid]; case=self._cases[original['case_id']]['case']; out=self._evaluate(case,original['evaluated_at'],original['permission_provisional']); out['input_hash']=digest(case); fail(out==original and digest(out)==rid,'replay mismatch'); return copy.deepcopy(out)
    def _check_issue(self,rid,arm,actor,at):
        r=self._runs[rid]; self.registry.require(actor,'g1_issuer'); fail(r['authority']==actor and r['mode']=='SIMULATED_ISSUANCE' and r['operational_arm']==arm,'not an authorized simulation arm'); fail(utc(at)>=utc(r['evaluated_at']),'issue before evaluation'); fail(not any(x['case_id']==r['case_id'] for x in self._signed.values()),'case already signed'); fail(not any(x['run_hash'] in self._runs and self._runs[x['run_hash']]['case_id']==r['case_id'] for x in self.permissions._decisions.values()),'case already has a D decision'); fail(self._last_run[r['case_id']]==rid,'superseded evaluation'); return r
    def issue_d(self,rid,arm,actor,at):
        r=self._check_issue(rid,arm,actor,at); return self.permissions._issue(r,arm,actor,at)
    def issue_other(self,rid,arm,actor,at,*,conditions=None):
        r=self._check_issue(rid,arm,actor,at); result=r['results'][arm]; g=result.get('G1'); fail(g in ('A','B','C','E'),'not a signable non-D result'); conditions=conditions or []
        if g=='B':
            fail(bool(conditions),'B requires unresolved startup conditions')
            expected={f'FS{i+1:02}' for i,v in enumerate(r['gates']['FS']) if v!=1}; fail({x['id'] for x in conditions}==expected and len(conditions)==len(expected),'B condition IDs mismatch')
            for x in conditions: fail(all(nonempty(x[k]) for k in ('owner','verification')) and utc(x['deadline'])>=utc(at),'B condition details')
        else: fail(not conditions,'B conditions only')
        d={'id':digest({'run':rid,'arm':arm,'at':at}),'case_id':r['case_id'],'run_hash':rid,'arm':arm,'G1':g,'conditions':copy.deepcopy(conditions),'issuer':actor,'at':at,'status':'SIMULATED_SIGNED'}; self.audit.add('G1_OTHER_ISSUE',actor,at,d); self._signed[d['id']]=d; return copy.deepcopy(d)
    def confirm_b(self,decision_id,actor,at,confirmations,unchanged_reason):
        d=self._signed[decision_id]; self.registry.require(actor,'g1_issuer'); fail(d['issuer']==actor and d['G1']=='B' and d['status']=='SIMULATED_SIGNED' and utc(at)>=utc(d['at']),'not pending B'); fail(nonempty(unchanged_reason),'must attest no material change'); expected={x['id']:x for x in d['conditions']}; fail(set(confirmations)==set(expected),'all B conditions must be confirmed');
        for k,v in confirmations.items(): fail(v['satisfied'] is True and nonempty(v['evidence_ref']) and utc(at)<=utc(expected[k]['deadline']),'condition missing, failed, or late');
        body={'id':decision_id,'confirmations':confirmations,'unchanged_reason':unchanged_reason,'G1':'A','status':'SIMULATED_START_CONFIRMED'}; self.audit.add('G1_B_CONFIRM',actor,at,body); d['status']=body['status']; return copy.deepcopy(body)


def baseline_hashes():
    return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((ROOT/'baseline').iterdir()) if p.is_file()}

def export_archive(engine):
    """Export exact audit record; caller must pin returned digest externally to detect truncation/rewrite."""
    archive={'format':'RP004-archive-1','engine_hash':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'baseline_hashes':baseline_hashes(),'audit':engine.audit.export()}
    return archive,digest(archive)

def restore_archive(archive,pinned_digest,roles,authorities):
    fail(digest(archive)==pinned_digest,'archive digest mismatch'); fail(archive['format']=='RP004-archive-1','archive format'); fail(archive['engine_hash']==hashlib.sha256(Path(__file__).read_bytes()).hexdigest() and archive['baseline_hashes']==baseline_hashes(),'engine or baseline version mismatch'); rows=archive['audit']; fail(Audit.verify(rows),'audit chain invalid')
    e=Engine(roles,authorities)
    for row in rows:
        k,a,t,b=(row[x] for x in ('kind','actor','at','body'))
        if k=='CONFIG_REGISTER': e.registry.register(b['content'],a,t)
        elif k=='PLAN_FREEZE': e.freeze_plan(b['plan'],a,t)
        elif k=='CASE_LOCK': e.lock(b['case'],a,t)
        elif k=='EVALUATE':
            rid,out=e.evaluate(b['case_id'],a,t); fail(out==b,'archived result differs from recomputation')
        elif k=='GRANT_COMMIT': e.permissions.plan({k:v for k,v in b.items() if k not in ('authority','committed_at','signed_at','revoked_at')},a,t)
        elif k=='GRANT_SIGN': e.permissions.sign(b['id'],a,t)
        elif k=='GRANT_REVOKE': e.permissions.revoke(b['id'],a,t)
        elif k=='G1_D_ISSUE':
            # Deterministic replay of record ID, not issuance of a new authorization.
            run=e._check_issue(b['run_hash'],b['arm'],a,t); e.registry.require(a,'g1_issuer'); fail(run['mode']=='SIMULATED_ISSUANCE' and run['operational_arm']==b['arm'] and run['authority']==a and run['results'][b['arm']]['G1']=='D','invalid historical issuance'); fail(e.permissions.ready(run['requirements'],t),'historical grant failure'); fail(run['requirements']==b['requirements'] and run['research_scope']==b['research_scope'] and run['start']==b['start'] and run['end']==b['end'] and b['issuer']==a and b['signed_at']==t and b['revoked_at'] is None and utc(run['evaluated_at'])<=utc(t) and utc(b['start'])<=utc(t)<utc(b['end']),'historical issuance scope mismatch'); fail(b['id'] not in e.permissions._decisions and not any(d['run_hash']==b['run_hash'] and d['arm']==b['arm'] for d in e.permissions._decisions.values()),'duplicate historical issuance'); e.audit.add(k,a,t,b); e.permissions._decisions[b['id']]=copy.deepcopy(b)
        elif k=='G1_OTHER_ISSUE': e.issue_other(b['run_hash'],b['arm'],a,t,conditions=b['conditions'])
        elif k=='G1_B_CONFIRM': e.confirm_b(b['id'],a,t,b['confirmations'],b['unchanged_reason'])
        elif k=='G1_D_REVOKE': e.permissions.revoke_decision(b['id'],a,t)
        elif k=='DATA_ACCESS_CHECK': fail(e.permissions.may_read(b['decision'],b['request'],a,t)==b['allowed'],'historical access check mismatch')
        else: raise ValueError('unknown audit event')
        fail(e.audit._rows[-1]==row,'audit replay differs')
    return e


def ricm_interval(dimensions):
    fail(bool(dimensions),'RICM dimensions required')
    for l,u in dimensions: fail(type(l) is int and type(u) is int and 0<=l<=u<=3,'RICM bounds')
    lo=max(l for l,u in dimensions); hi=max(u for l,u in dimensions)
    return {'bounds':[lo,hi],'provisional':lo!=hi,'procedure_level':hi}
