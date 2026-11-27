"""Constructed M4 workflows for arm isolation and G1-B confirmation."""
import copy, json, sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from engineering.engine_input import load_engine
M=load_engine()
EX=ROOT/'proposals/RP-004/v0.3/example'

def fixture():
    archive=json.loads((EX/'archive.json').read_text())
    trust=json.loads((EX/'trust_fixture.json').read_text())
    ev=archive['audit']
    configs=[copy.deepcopy(r['body']['content']) for r in ev if r['kind']=='CONFIG_REGISTER']
    plan=copy.deepcopy(next(r['body']['plan'] for r in ev if r['kind']=='PLAN_FREEZE'))
    case=copy.deepcopy(next(r['body']['case'] for r in ev if r['kind']=='CASE_LOCK'))
    return trust,configs,plan,case

def run(modify=lambda c,p,x:None):
    trust,configs,plan,case=fixture();modify(configs,plan,case)
    e=M.Engine(trust['roles'],trust['authorities'])
    for c in configs:
        e.registry.register(c,'approver','2026-01-01T00:00:00Z')
        ref={'id':c['id'],'version':c['version'],'hash':M.digest(c)}
        plan[c['directory']+'_config']=ref;case[c['directory']+'_config']=ref
    case['plan_hash']=e.freeze_plan(plan,'locker','2026-01-01T00:00:00Z')
    e.lock(case,'locker','2026-01-02T00:00:00Z')
    rid,result=e.evaluate(case['id'],'r1','2026-01-02T00:00:00Z')
    return e,rid,result

class Workflows(unittest.TestCase):
    def test_old_score_affects_A_only(self):
        _,_,base=run()
        def change(c,p,x): x['facts']['old-E01']['value']=0
        _,_,changed=run(change)
        self.assertNotEqual(base['results']['A']['bounds'],changed['results']['A']['bounds'])
        for arm in 'BCD': self.assertEqual(base['results'][arm],changed['results'][arm])
    def test_new_e_excluded_from_five_dimension_index(self):
        _,_,base=run()
        def change(c,p,x): x['facts']['E01-0']['value']=0
        _,_,changed=run(change)
        self.assertEqual(base['results']['A'],changed['results']['A'])
        self.assertNotEqual(base['results']['B']['bounds'],changed['results']['B']['bounds'])
        for arm in 'CD':
            for field in ('bounds','I','G1'):
                self.assertEqual(base['results'][arm][field],changed['results'][arm][field])
            self.assertNotEqual(base['results'][arm]['aux']['E'],changed['results'][arm]['aux']['E'])
    def test_d_threshold_does_not_change_abc(self):
        _,_,base=run()
        def change(c,p,x): next(z for z in c if z['directory']=='new')['threshold_star']='100'
        _,_,changed=run(change)
        for arm in 'ABC': self.assertEqual(base['results'][arm],changed['results'][arm])
        self.assertEqual(base['results']['D']['T'],'69')
        self.assertEqual(changed['results']['D']['T'],'100')
        self.assertEqual(base['results']['D']['bounds'],changed['results']['D']['bounds'])
    def test_reviewers_unknown_and_dissent_preserved(self):
        def change(c,p,x):
            other=copy.deepcopy(x['reviewers'][0]);other['id']='r2';other['order']='BA'
            x['facts']['r2-p01']={**x['facts']['old-P01'],'reviewer':'r2','value':None,'status':'U','reason':'unverified','supplement':'need evidence'}
            other['old']['P01']={'fact':'r2-p01','requires':[]}
            x['reviewers'].append(other);p['assignments']['r2']='BA'
            x['dissent']=[{'reviewer':'r2','text':'K remains unresolved'}]
        _,_,r=run(change)
        spread=r['results']['A']['spread']['P01']
        self.assertEqual(spread['delta'],None)
        self.assertEqual(spread['known'],1);self.assertEqual(spread['unknown'],1)
        self.assertEqual(spread['unknown_ratio'],'1/2')
        self.assertEqual(r['dissent'],[{'reviewer':'r2','text':'K remains unresolved'}])
        self.assertEqual(r['K'],-1)
        self.assertEqual(len(r['results']['A']['reviewer_bounds']),2)
    def test_d_grant_sign_and_revoke(self):
        req={'id':'req','grant_id':'g','dataset':'logs','person':'r1','purpose':'research','fields':['entry'],'start':'2026-01-02T00:00:00Z','end':'2026-01-05T00:00:00Z'}
        def change(c,p,x):
            for obj in (p,x): obj['mode']='SIMULATED_ISSUANCE';obj['operational_arm']='A';obj['requirements']=[copy.deepcopy(req)]
        e,_,_=run(change)
        at='2026-01-02T00:00:00Z'
        grant={k:v for k,v in req.items() if k not in ('id','grant_id')}
        grant.update(id='g',basis='synthetic authority',commitment='WILL_GRANT_AT_OR_BEFORE_ISSUANCE')
        e.permissions.plan(grant,'dataA',at)
        rid,r=e.evaluate('case','r1',at)
        self.assertEqual(r['results']['A']['G1'],'D')
        with self.assertRaises(ValueError): e.issue_d(rid,'A','issuer',at)
        e.permissions.sign('g','dataA',at)
        decision=e.issue_d(rid,'A','issuer',at)
        request={'dataset':'logs','person':'r1','purpose':'research','fields':['entry']}
        self.assertTrue(e.permissions.may_read(decision,request,'r1',at))
        self.assertFalse(e.permissions.may_read(decision,{**request,'fields':['secret']},'r1',at))
        self.assertFalse(e.permissions.may_read(decision,request,'r2',at))
        e.permissions.revoke('g','dataA','2026-01-03T00:00:00Z')
        self.assertFalse(e.permissions.may_read(decision,request,'r1','2026-01-03T00:00:00Z'))
        self.assertFalse(e.permissions.may_read(decision,request,'r1','2026-01-05T00:00:00Z'))
    def test_b_issue_and_confirm(self):
        def change(c,p,x):
            for cfg in c: cfg['threshold']='0'
            x['facts']['K2']['value']=1;x['gates']['K'][2]['requires']=[]
            x['facts']['FS0']['value']=0
            for obj in (p,x): obj['mode']='SIMULATED_ISSUANCE';obj['operational_arm']='A'
        e,rid,res=run(change)
        self.assertEqual(res['results']['A']['G1'],'B')
        at='2026-01-02T00:00:00Z'
        with self.assertRaises((ValueError,KeyError)): e.issue_other(rid,'A','issuer',at)
        cond=[{'id':'FS01','owner':'owner','verification':'verify evidence','deadline':'2026-01-04T00:00:00Z'}]
        decision=e.issue_other(rid,'A','issuer',at,conditions=cond)
        with self.assertRaises((ValueError,KeyError)): e.confirm_b(decision['id'],'issuer',at,{},'unchanged')
        with self.assertRaises((ValueError,KeyError)): e.confirm_b(decision['id'],'issuer',at,{'FS01':{'satisfied':True,'evidence_ref':'EV-X'}},'')
        out=e.confirm_b(decision['id'],'issuer',at,{'FS01':{'satisfied':True,'evidence_ref':'EV-X'}},'unchanged')
        self.assertEqual(out['G1'],'A');self.assertEqual(out['status'],'SIMULATED_START_CONFIRMED')

if __name__=='__main__':unittest.main(verbosity=2)
