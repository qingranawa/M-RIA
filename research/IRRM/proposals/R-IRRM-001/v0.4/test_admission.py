"""Engineering fixture tests only; no model, research or real case execution."""
import copy
import json
import sys
import shutil
import tempfile
from pathlib import Path
# The candidate reuses the exact v0.3 matrix without executing it.
sys.path.append(str(Path(__file__).resolve().parent.parent/'v0.3'))
import replay_matrix as m
import importlib.util
import os
import unittest
import admission as a

P=Path(__file__).parent
SPEC=importlib.util.spec_from_file_location('eng_candidate',os.environ['IRRM_SHARED_ENG_CANDIDATE'])
ENG=importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(ENG)
NS=10**9
NOW=1000*NS

def envelope(item):
    origin='FIXTURE ONLY '+item['receipt_id']; raw=json.dumps({'binding':{k:v for k,v in item.items() if k!='sha256'},'original_evidence':origin,'original_evidence_sha256':a.sha(origin.encode())},sort_keys=True).encode(); item['sha256']=a.sha(raw); return raw

def fixture():
    p=(P/'proposal.md').read_bytes(); w=(P/'workplan.json').read_bytes()
    artifacts={}
    record={'batch':a.BATCH,'version':a.VERSION,'scope':a.SCOPE.copy(),'a2':False,'old_balance_transfer':False,'human_cap':0,'external_cap':0,'permission_items':['candidate_math','candidate_constructed_inputs','candidate_sampling_design'],'governance_sha256':a.GOV,'proposal_sha256':a.sha(p),'plan_sha256':a.sha(w),'governance_effective_ns':NOW-20*NS,'protocol_effective_ns':NOW-10*NS,'global_exit_ns':NOW+100*NS,'seats':[{'role':role,'session':'dot-'+role,'lane':'lane-'+role,'reserve':10,'factor_numerator':2,'factor_denominator':1,'start_ns':NOW+NS,'global_exit_ns':NOW+100*NS} for role in a.CAPS], 'receipts':{k:{'issued_ns':NOW,'batch':a.BATCH,'kind':k,'proposal_sha256':a.sha(p),'plan_sha256':a.sha(w),'receipt_id':'pre-'+k,'governance_effective_ns':NOW-20*NS,'protocol_effective_ns':NOW-10*NS} for k in a.PRE}}
    artifacts={k:envelope(v) for k,v in record['receipts'].items()}
    return record,artifacts,p,w

class Fixture(unittest.TestCase):
    def validate(self,r,b,p,w):return a.validate(r,b,ENG,now_ns=NOW,protocol_bytes=p,workplan_bytes=w)
    def test_shape_valid_not_auth(self):
        result=self.validate(*fixture()); self.assertEqual(result['module_status'],'AWAIT_EXTERNAL_VERIFICATION'); self.assertFalse(result['dispatch_authorized']); self.assertFalse(result['authority_signature_verified']); self.assertFalse(result['shared_inventory']['factor_verified'])
    def test_missing_isolation_blocked(self):
        r,b,p,w=fixture(); del r['receipts']['isolation']; del b['isolation']; self.assertEqual(self.validate(r,b,p,w)['module_status'],'BLOCKED_MISSING_EVIDENCE')
    def test_wrong_hash(self):
        r,b,p,w=fixture(); r['receipts']['factor']['sha256']='f'*64
        with self.assertRaises(ValueError):self.validate(r,b,p,w)
    def test_wrong_denominator_plan(self):
        r,b,p,w=fixture(); w=w.replace(b'1650',b'1649'); r['plan_sha256']=a.sha(w)
        with self.assertRaises(ValueError):self.validate(r,b,p,w)
    def test_negative_matrix(self):
        for mutation in [lambda r:r.update(a2=True),lambda r:r.update(old_balance_transfer=True),lambda r:r.update(scope=['real_scoring']),lambda r:r.update(governance_sha256='0'*64),lambda r:r.update(protocol_effective_ns=NOW+NS),lambda r:r.update(governance_effective_ns=NOW+NS),lambda r:r.update(global_exit_ns=NOW),lambda r:r['receipts']['factor'].update(issued_ns=NOW+NS),lambda r:r['seats'][0].update(start_ns=NOW-NS),lambda r:r['seats'][0].update(global_exit_ns=NOW+NS),lambda r:r['seats'][0].update(factor_numerator=0),lambda r:r['seats'][0].update(factor_denominator=0),lambda r:r['seats'][0].update(reserve=5401),lambda r:r['seats'][0].update(session='DOT-other'),lambda r:r['seats'][0].update(session=r['seats'][1]['session']),lambda r:r['seats'][0].update(lane=r['seats'][1]['lane']),lambda r:r['seats'].pop(),lambda r:r.update(human_cap=False),lambda r:r.update(external_cap=1),lambda r:r.update(extra='bad'),lambda r:r['permission_items'].append('A2_case_collection'),lambda r:r['receipts']['input-lock'].update(batch='OLD_BATCH'),lambda r:r['receipts']['authority'].update(kind='protocol')]:
            with self.subTest(mutation=mutation):
                r,b,p,w=fixture(); mutation(r)
                with self.assertRaises(ValueError):self.validate(r,b,p,w)
    def test_future_post_receipt_rejected_pre(self):
        r,b,p,w=fixture(); b['start']=b'fixture'; r['receipts']['start']={'issued_ns':NOW,'sha256':a.sha(b['start'])}
        with self.assertRaises(ValueError):self.validate(r,b,p,w)
    def test_duplicate_and_nonfinite_json(self):
        for raw in (b'{"x":1,"x":2}',b'{"x":NaN}',b'{"x":{"y":1,"y":2}}'):
            with self.assertRaises(ValueError):a.read(raw)
    def test_post_shape_not_actual(self):
        pr,pa,p,w=fixture(); pre=self.validate(pr,pa,p,w); now=NOW+20*NS; output=b'fixture output'; r={'batch':a.BATCH,'allocation_shape_sha256':pre['shared_inventory']['allocation_shape_sha256'],'pre_record_sha256':pre['pre_record_sha256'],'role':'execution','session':'dot-execution','lane':'lane-execution','actual_start_ns':NOW+NS,'actual_end_ns':NOW+2*NS,'input_lock_sha256':pr['receipts']['input-lock']['sha256'],'authority_sha256':pr['receipts']['authority']['sha256'],'protocol_receipt_sha256':pr['receipts']['protocol']['sha256'],'clock_origin_sha256':pr['receipts']['clock-origin']['sha256'],'atomic_reservation_sha256':pr['receipts']['atomic-reservation']['sha256'],'output_sha256':a.sha(output),'receipts':{}}
        common=('batch','allocation_shape_sha256','pre_record_sha256','role','session','lane','input_lock_sha256','authority_sha256','protocol_receipt_sha256','clock_origin_sha256','atomic_reservation_sha256','actual_start_ns')
        dispatch={key:r[key] for key in common}; dispatch.update(kind='actual-dispatch',receipt_id='dispatch-fixture',issued_ns=NOW+NS,latest_exit_ns=NOW+6*NS); dbytes=envelope(dispatch); r['dispatch_receipt']=dispatch
        bound=(*common,'actual_end_ns')
        issuers=['execution']*4+['evidence','mathematics','final']; b={}
        for i,k in enumerate(a.POST_ORDER):
            item={key:r[key] for key in bound}; item.update(kind=k,receipt_id='post-'+k,issued_ns=[NOW+NS,NOW+NS+1,NOW+2*NS,NOW+3*NS,NOW+4*NS,NOW+5*NS,NOW+6*NS][i],sealed_ns=NOW+(i+7)*NS,dispatch_sha256=dispatch['sha256'],issuer_role=issuers[i],issuer_session='dot-'+issuers[i],output_sha256=None if i<3 else r['output_sha256']); r['receipts'][k]=item; b[k]=envelope(item)
        def inspect(row,raw,previous=pr,previous_raw=pa,bytes_=output,dispatch_raw=dbytes):
            return a.inspect_seal(row,raw,previous,previous_raw,ENG,now_ns=now,pre_now_ns=NOW,protocol_bytes=p,workplan_bytes=w,result_bytes=bytes_,dispatch_bytes=dispatch_raw)
        result=inspect(r,b); self.assertEqual(result['charge_shape_conservative_seconds'],2); self.assertFalse(result['actual_usage_verified']); self.assertFalse(result['cross_record_replay_verified'])
        changed_window=copy.deepcopy(r); changed_window['actual_end_ns']=NOW+3*NS
        with self.assertRaisesRegex(ValueError,'POST_RECEIPT_BINDING'):inspect(changed_window,b)
        changed_start=copy.deepcopy(r); changed_start['actual_start_ns']=NOW+NS+1
        with self.assertRaisesRegex(ValueError,'DISPATCH_BINDING'):inspect(changed_start,b)
        for mutation in (lambda x:x.update(actual_end_ns=NOW+3*NS),lambda x:x.update(actual_start_ns=NOW+NS+1),lambda x:x.update(clock_origin_sha256='2'*64),lambda x:x.update(atomic_reservation_sha256='2'*64),lambda x:x.update(actual_end_ns=NOW+200*NS),lambda x:x.update(allocation_shape_sha256='2'*64),lambda x:x.update(input_lock_sha256='2'*64),lambda x:x.update(pre_record_sha256='2'*64),lambda x:x.update(role='mathematics'),lambda x:x.update(session='dot-final'),lambda x:x.update(output_sha256='2'*64)):
            bad=copy.deepcopy(r); mutation(bad)
            with self.assertRaises(ValueError):inspect(bad,b)
        for key,changes in [('start',{'actual_start_ns':NOW+NS+1}),('activity',{'actual_end_ns':NOW+3*NS}),('termination',{'issued_ns':NOW+2*NS+1}),('activity',{'clock_origin_sha256':'3'*64}),('termination',{'dispatch_sha256':'4'*64}),('output',{'sealed_ns':NOW+2*NS}),('output',{'issued_ns':now+NS}),('output',{'issued_ns':NOW+NS}),('output',{'batch':'OLD'}),('output',{'kind':'start'}),('output',{'session':'dot-final'}),('output',{'receipt_id':'pre-authority'}),('output',{'receipt_id':'post-start'}),('output',{'output_sha256':'2'*64}),('output',{'authority_sha256':'2'*64}),('independent-reproduction',{'issuer_role':'evidence','issuer_session':'dot-evidence'}),('sealed-drafts',{'issuer_role':'execution','issuer_session':'dot-execution'})]:
            bad=copy.deepcopy(r); raw=b.copy(); bad['receipts'][key].update(changes); raw[key]=envelope(bad['receipts'][key]);
            with self.subTest(key=key,changes=changes):
                with self.assertRaises(ValueError):inspect(bad,raw)
        bad=copy.deepcopy(r); bad['receipts']['output']['issued_ns']+=1
        with self.assertRaises(ValueError):inspect(bad,b)
        with self.assertRaises(ValueError):inspect(r,b,previous=pre)
        with self.assertRaises(ValueError):inspect(r,b,bytes_=b'wrong')
        with self.assertRaises(ValueError):inspect(r,b,dispatch_raw=b'wrong')
        bad=copy.deepcopy(r); bad['dispatch_receipt']['issued_ns']+=1
        with self.assertRaises(ValueError):inspect(bad,b)
        no_authority=copy.deepcopy(pr); no_authority_raw=pa.copy(); del no_authority['receipts']['authority']; del no_authority_raw['authority']
        with self.assertRaises(ValueError):inspect(r,b,previous=no_authority,previous_raw=no_authority_raw)
        invalid=copy.deepcopy(pr); invalid['seats'][0]['reserve']=5401
        with self.assertRaises(ValueError):inspect(r,b,previous=invalid)
    def test_pre_authority_date_bound_and_ids(self):
        r,b,p,w=fixture(); r['protocol_effective_ns']-=NS
        with self.assertRaises(ValueError):self.validate(r,b,p,w)
        r,b,p,w=fixture(); r['receipts']['factor']['receipt_id']=r['receipts']['authority']['receipt_id']; b['factor']=envelope(r['receipts']['factor'])
        with self.assertRaises(ValueError):self.validate(r,b,p,w)
        r,b,p,w=fixture(); r['receipts']['authority']['issued_ns']-=NS
        with self.assertRaises(ValueError):self.validate(r,b,p,w)
    def test_row_failure_retention_small_fake_functions(self):
        def fail():raise RuntimeError('fixture')
        def invalid():raise ValueError('fixture')
        rows=[m.row_result({'id':'one','expected':'MATCH'},fail),m.row_result({'id':'two','expected':'REJECT'},invalid,expected_invalid=True),m.row_result({'id':'three','expected':1},lambda:1),m.row_result({'id':'four','expected':5},fail)]
        summary=m.matrix_summary(rows,4); self.assertTrue(summary['complete']); self.assertEqual(summary['mismatches'],2); self.assertEqual([x['id'] for x in rows],['one','two','three','four']); self.assertEqual(rows[0]['exception_type'],'RuntimeError'); self.assertFalse(rows[0]['passed']); self.assertTrue(rows[1]['passed']); self.assertEqual(rows[3]['actual'],'ERROR')
        self.assertEqual(m.matrix_summary(rows[:3],4)['mismatches'],2)

    def test_governance_path_only_anchor_tamper(self):
        root=P.parents[4]
        with tempfile.TemporaryDirectory() as d:
            d=Path(d)
            new=d/'research/IRRM/proposals/R-IRRM-001/v0.4'
            old=new.parent/'v0.3'
            shutil.copytree(P,new); shutil.copytree(P.parent/'v0.3',old)
            gov=d/'governance/research-validation.md'; gov.parent.mkdir()
            orig=(root/'governance/research-validation.md').read_bytes(); gov.write_bytes(orig)
            spec=importlib.util.spec_from_file_location('isolated_v04',new/'admission.py')
            mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
            r,b,p,w=fixture()
            def check():
                return mod.validate(r,b,ENG,now_ns=NOW,protocol_bytes=p,workplan_bytes=w)
            self.assertEqual(check()['module_status'],'AWAIT_EXTERNAL_VERIFICATION')
            historic=orig.replace(b'../research/IRRM/proposals/RP-006/v0.2/',b'../proposals/RP-006/v0.2/')
            self.assertEqual(mod.sha(historic),'1a0e82b09e74c655c25daee70e6978c49816cdb9b116c29e64a7068ef4b627a0')
            for changed in (historic, orig.replace(b'../research/IRRM/proposals/RP-006/v0.2/',b'../archives/RP-006/v0.2/'),orig+b'\n'):
                gov.write_bytes(changed)
                with self.assertRaisesRegex(ValueError,'GOVERNANCE_FILE_DRIFT'):check()
            gov.write_bytes(orig)
            for name in mod.PRIOR:
                item=old/name; raw=item.read_bytes();item.write_bytes(raw+b'\n')
                with self.assertRaisesRegex(ValueError,'PREDECESSOR_OBJECT_DRIFT'):check()
                item.write_bytes(raw)
            hidden=old/'proposal.md'; saved=hidden.read_bytes(); hidden.unlink()
            with self.assertRaisesRegex(ValueError,'PREDECESSOR_OBJECT_DRIFT'):check()
            hidden.write_bytes(saved)
            changed=mod.read(w);changed['A1']['tail_checks']=1649
            bad_plan=json.dumps(changed).encode()
            (new/'workplan.json').write_bytes(bad_plan)
            with self.assertRaisesRegex(ValueError,'PREDECESSOR_PLAN_BINDING'):
                mod.validate(r,b,ENG,now_ns=NOW,protocol_bytes=p,workplan_bytes=bad_plan)
            (new/'workplan.json').write_bytes(w)
            self.assertEqual(check()['module_status'],'AWAIT_EXTERNAL_VERIFICATION')
    def test_old_receipt_version_and_scope_rejected(self):
        r,b,p,w=fixture();r['version']='v0.3'
        with self.assertRaisesRegex(ValueError,'SCOPE_OR_OLD_BATCH'):self.validate(r,b,p,w)
        r,b,p,w=fixture();r['governance_sha256']='1a0e82b09e74c655c25daee70e6978c49816cdb9b116c29e64a7068ef4b627a0'
        with self.assertRaisesRegex(ValueError,'DOCUMENT_HASH_MISMATCH'):self.validate(r,b,p,w)
        r,b,p,w=fixture();r['a2']=True
        with self.assertRaisesRegex(ValueError,'SCOPE_OR_OLD_BATCH'):self.validate(r,b,p,w)
        r,b,p,w=fixture();r['receipts']['authority']['proposal_sha256']=a.PRIOR['proposal.md'];b['authority']=envelope(r['receipts']['authority'])
        with self.assertRaisesRegex(ValueError,'RECEIPT_BINDING'):self.validate(r,b,p,w)

if __name__=='__main__':unittest.main()
