"""Engineering shape/negative controls only; no science, no real receipts."""
import copy,hashlib,importlib.util,json,os,sys,unittest
from pathlib import Path
import check_candidate as c

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
eng=load('eng_candidate',os.environ['JR02_SHARED_ADMISSION']); ledger=load('ledger_candidate',os.environ['JR02_SHARED_LEDGER']); NOW=c.RES_NS+1000*10**9; S=10**9

def wrap(meta):
    origin='FIXTURE ONLY '+meta['receipt_id']; raw=json.dumps({'binding':{k:v for k,v in meta.items() if k!='sha256'},'original_evidence':origin,'original_evidence_sha256':c.sha(origin.encode())},sort_keys=True).encode();meta['sha256']=c.sha(raw);return raw

def fixture():
    r={'batch':c.BATCH,'version':'v0.6','scope':c.SCOPES.copy(),'governance':c.RES,'proposal_sha256':c.PROPOSAL,'plan_sha256':c.PLAN,'manifest_sha256':c.MANIFEST,'old_pool_balance':None,'old_pool_actual':None,'closed_transfer':0,'human_cap':0,'external_cap':0,'allow_jr03':False,'allow_real_data':False,'allow_formal_model':False,'effective_ns':NOW-20*S,'adjudication_ns':NOW-10*S,'global_exit_ns':NOW+100*S,'seats':[dict(role=role,session='FIXTURE-'+role,lane='lane-'+role,reserve=10,factor_numerator=2,factor_denominator=1,start_ns=NOW+S,global_exit_ns=NOW+100*S) for role in c.CAPS],'receipts':{}}
    b={}
    for k in eng.PRE_DISPATCH|c.EXTRA:
        meta=dict(receipt_id='fixture-'+k,kind=k,batch=c.BATCH,effective_ns=r['effective_ns'],adjudication_ns=r['adjudication_ns'],issued_ns=NOW,proposal_sha256=c.PROPOSAL,plan_sha256=c.PLAN,manifest_sha256=c.MANIFEST);r['receipts'][k]=meta;b[k]=wrap(meta)
    return r,b

class Candidate(unittest.TestCase):
    def runcheck(self,r,b):return c._inspect_shape(r,b,eng,ledger,now_ns=NOW)
    def test_fixed_inputs_and_preserved_candidates(self):
        out=c.verify_candidate(c.ROOT.parents[4])
        self.assertEqual(out['input_count'],65)
        self.assertFalse(out['dispatch_authorized'])
        with self.assertRaises(ValueError):
            c.read(b'{"x":1,"x":2}')
    def test_actual_new_entry_and_old_version_rejected(self):
        r,b=fixture()
        result=c.inspect(r,b,eng,ledger,now_ns=NOW)
        self.assertFalse(result['dispatch_authorized'])
        self.assertEqual(result['dual_objects']['fixed_originals_verified'],65)
        r['version']='v0.5'
        with self.assertRaises(ValueError):
            c._inspect_shape(r,b,eng,ledger,now_ns=NOW)
        r,b=fixture()
        r['manifest_sha256']='9fd09cff4d63f3b6f198930f304bee23ad1796a0201696e6f19032b9c123312f'
        with self.assertRaises(ValueError):
            c._inspect_shape(r,b,eng,ledger,now_ns=NOW)
    def test_shape_not_permission(self):
        out=self.runcheck(*fixture());self.assertEqual(out['status'],'AWAIT_EXTERNAL_VERIFICATION');self.assertFalse(out['dispatch_authorized']);self.assertIsNone(out['actual_usage']);self.assertFalse(out['science_started']);self.assertFalse(out['shared_inventory']['factor_verified']);self.assertFalse(out['shared_inventory']['atomic_reservation_performed'])
    def test_missing_module_and_shared_receipts(self):
        r,b=fixture();del r['receipts']['historical-disposition'];del b['historical-disposition'];self.assertEqual(self.runcheck(r,b)['status'],'BLOCKED_MODULE_EVIDENCE')
        r,b=fixture();del r['receipts']['isolation'];del b['isolation'];self.assertEqual(self.runcheck(r,b)['status'],'BLOCKED_MISSING_EVIDENCE')
    def test_negative_scope_role_time_budget(self):
        muts=[lambda r:r.update(batch='JR02-V03-PROSPECTIVE-2026-12-26-A'),lambda r:r.update(allow_jr03=True),lambda r:r.update(allow_real_data=True),lambda r:r.update(allow_formal_model=True),lambda r:r.update(old_pool_balance=0),lambda r:r.update(old_pool_actual=0),lambda r:r.update(closed_transfer=6394),lambda r:r.update(human_cap=False),lambda r:r.update(external_cap=1),lambda r:r.update(scope=['real_scoring']),lambda r:r.update(proposal_sha256='0'*64),lambda r:r.update(plan_sha256='1'*64),lambda r:r.update(manifest_sha256='2'*64),lambda r:r.update(effective_ns=c.RES_NS-1),lambda r:r.update(adjudication_ns=NOW+S),lambda r:r.update(global_exit_ns=NOW),lambda r:r['seats'][0].update(start_ns=NOW-S),lambda r:r['seats'][0].update(global_exit_ns=NOW+S),lambda r:r['seats'][0].update(factor_numerator=0),lambda r:r['seats'][0].update(factor_denominator=0),lambda r:r['seats'][0].update(reserve=7201),lambda r:r['seats'][0].update(session=r['seats'][1]['session'].lower()),lambda r:r['seats'][0].update(lane=r['seats'][1]['lane']),lambda r:r['seats'].pop()]
        for mutate in muts:
            r,b=fixture();mutate(r)
            with self.assertRaises(ValueError):self.runcheck(r,b)
    def test_raw_receipt_bound_and_replay(self):
        for key,changes in [('factor',{'issued_ns':NOW+S}),('factor',{'batch':'OLD'}),('route-protection',{'effective_ns':NOW}),('factor',{'receipt_id':'fixture-authority'}),('input-lock',{'manifest_sha256':'0'*64})]:
            r,b=fixture();r['receipts'][key].update(changes);b[key]=wrap(r['receipts'][key])
            with self.assertRaises(ValueError):self.runcheck(r,b)
        r,b=fixture();r['receipts']['factor']['issued_ns']-=1
        with self.assertRaises(ValueError):self.runcheck(r,b)
        r,b=fixture();b['factor']=b'wrong'
        with self.assertRaises(ValueError):self.runcheck(r,b)
    def test_post_receipts_and_duplicates_rejected(self):
        r,b=fixture();r['receipts']['start']={};b['start']=b'fixture'
        with self.assertRaises(ValueError):self.runcheck(r,b)
        for raw in (b'{"x":1,"x":2}',b'{"x":NaN}',b'{"x":{"y":1,"y":2}}'):
            with self.assertRaises(ValueError):c.read(raw)

if __name__=='__main__':unittest.main()
