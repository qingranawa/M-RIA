"""Independent constructed checks of RP-006 v0.2 §2, §3.1–3.2.

Expected rates and exclusions are derived directly from protocol tables, not the
frozen validation suite. These fixtures do not represent real research data.
"""
import importlib.util
from pathlib import Path
from fractions import Fraction
import copy
import unittest
import tempfile
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('joint_audit', ROOT/'proposals/RP-006/v0.2/joint.py')
J = importlib.util.module_from_spec(spec)
spec.loader.exec_module(J)

class Engine:
    @staticmethod
    def number(x): return Fraction(str(x))
    @staticmethod
    def utc(x): return x
    @staticmethod
    def org_id(x): return x
class Pilot:
    E = Engine
    @staticmethod
    def txt(x): return isinstance(x,str) and bool(x.strip())
    @staticmethod
    def ratio(a,b): return Fraction(a,b) if b else None

class JointChecks(unittest.TestCase):
    def setUp(self):
        self.criteria = {'max_mean_loss':10,'max_relative_approval_rate':Fraction(1,2),'max_relative_rejection_rate':Fraction(1,2),'min_resolved_coverage':Fraction(1,2),'max_pending_on_approve_rate':Fraction(1,2),'max_pending_on_reject_rate':Fraction(1,2)}
    def test_direct_conflicts_and_exact_upper_bound(self):
        # E references: A and E; A/B references: E and B; each conflict rate = 1/2.
        pairs=[('E','A'),('E','E'),('A','E'),('B','B')]
        cases=[{'reference':r,'prediction':{'G1':g}} for r,g in pairs]
        sel={'counts':{'discordant_approval':1,'discordant_rejection':1},'mean_loss':'2','cases':cases}
        cov={'resolved':4,'clusters':4,'approve_reference':2,'reject_reference':2}
        rates,checks=J.validation_checks(Pilot,sel,cov,4,self.criteria,True)
        self.assertEqual(rates['relative_approval_rate'],Fraction(1,2))
        self.assertEqual(rates['relative_rejection_rate'],Fraction(1,2))
        self.assertTrue(all(checks.values()))
    def test_all_pending_never_passes(self):
        for pred in 'CD':
            with self.subTest(pred=pred):
                cases=[{'reference':r,'prediction':{'G1':pred}} for r in ['A','B','E','E']]
                cov={'resolved':4,'clusters':4,'approve_reference':2,'reject_reference':2}
                rates,checks=J.validation_checks(Pilot,{'counts':{},'mean_loss':'1','cases':cases},cov,4,self.criteria,True)
                self.assertEqual((rates['pending_on_approve_rate'],rates['pending_on_reject_rate']),(1,1))
                self.assertFalse(checks['pending_on_approve_rate']); self.assertFalse(checks['pending_on_reject_rate'])
    def test_missing_class_cannot_pass(self):
        cases=[{'reference':'A','prediction':{'G1':'A'}}]
        cov={'resolved':1,'clusters':1,'approve_reference':1,'reject_reference':0}
        rates,checks=J.validation_checks(Pilot,{'counts':{},'mean_loss':'0','cases':cases},cov,1,self.criteria,True)
        self.assertIsNone(rates['relative_approval_rate']); self.assertFalse(checks['relative_approval_rate'])
        self.assertIsNone(rates['pending_on_reject_rate']); self.assertFalse(checks['pending_on_reject_rate'])
    def test_independent_cluster_count(self):
        rows=[({'cluster_id':'same','reference_consensus':'A'},None),({'cluster_id':'same','reference_consensus':'E'},None)]
        counts,ok=J.coverage(rows,{'resolved':2,'clusters':2,'approve_reference':1,'reject_reference':1})
        self.assertEqual(counts['clusters'],1);self.assertFalse(ok)
    def test_preregistered_overlap_rejected(self):
        # valid_plan checks overlap before later plan fields; identical cluster alone is forbidden.
        case=lambda cid,cluster: {'case_id':cid,'cluster_id':cluster,'kind':'CONSTRUCTED','stratum':'x'}
        plan={'schema':'JOINT-M5-M6-2','mode':'SYNTHETIC_TOOL_TEST','study_id':'s','approval_id':'a','custodian':'c','scope_reason':'x','frozen_at':'2026-01-01T00:00:00Z','organization_id':'org','cohorts':{'calibration':[case('one','same')],'validation':[case('two','same')]}}
        with self.assertRaisesRegex(ValueError,'cross-cohort cluster_id leakage'): J.valid_plan(plan,Pilot)
        plan['cohorts']['validation']=[case('one','other')]
        with self.assertRaisesRegex(ValueError,'cross-cohort case_id leakage'): J.valid_plan(plan,Pilot)

class IntegrationChronology(unittest.TestCase):
    def test_early_unblind_and_selected_candidate_change_rejected(self):
        # Synthetic records only. Builder creates data, expected rejection is from §3.2.
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); P=J.boot(root/'frozen')
            sys.path.insert(0, str(ROOT/'proposals/RP-006/v0.2'))
            import validate_joint as V
            import validate_m5 as fx
            for k,v in vars(fx).items():
                if not k.startswith('_') and k not in {'ROOT','main','require','Q','Path','sys','tempfile'}: setattr(V,k,v)
            a, ar=V.fixture_batch(root/'a','a'); b, br=V.fixture_batch(root/'b','b')
            for pin in br['cases'].values(): pin['unblind_at']='2026-01-05T00:00:00Z'
            for f in b['flow'].values(): f['at']='2026-01-05T00:00:00Z'
            br['flow_hash']=P.E.digest(b['flow'])
            config=P.analyze(a,ar,root/'a')['case_details'][0]['config_hashes']['new']
            c={'id':'only','formula':'IRI5','weights':dict(P=25,S=15,N=20,C=10,R=10),'threshold':70}
            p={'schema':'JOINT-M5-M6-2','mode':'SYNTHETIC_TOOL_TEST','study_id':'test','approval_id':'test','custodian':'independent','scope_reason':'test','frozen_at':'2025-12-31T00:00:00Z','organization_id':'org-A','cohorts':{'calibration':a['enrolled'],'validation':b['enrolled']},'minimum':{k:dict(resolved=3,clusters=3,approve_reference=1,reject_reference=1) for k in ('calibration','validation')},'validation_criteria':dict(max_mean_loss=4,max_relative_approval_rate=1,max_relative_rejection_rate=1,min_resolved_coverage='0.5',max_pending_on_approve_rate='0.9',max_pending_on_reject_rate='0.9'),'allowed_new_config_hashes':[config],'loss':dict(exact=0,discordant_approval=4,discordant_rejection=4,uncertainty_or_investigation_difference=1,startup_authorization_difference=1),'candidates':[c]}
            ph=J.canonical_hash(p); cal=J.run_calibration(P,p,ph,a,ar,root/'a',1,'2026-01-03T01:00:00Z'); ch=J.canonical_hash(cal)
            lock={'plan_sha256':ph,'calibration_sha256':ch,'selected':cal['selected'],'custodian':'independent','approval_id':'test','m5_review_id':'review','m5_review':{'id':'review','report_version':1,'calibration_sha256':ch,'reviewed_at':'2026-01-03T02:00:00Z','reviewer':'person'},'validation_access_confirmed':True,'locked_at':'2026-01-04T00:00:00Z'}
            good=J.run_validation(P,p,ph,cal,ch,lock,J.canonical_hash(lock),b,br,root/'b')
            self.assertEqual(good['release_status'],'NOT_AUTHORIZED')
            early=copy.deepcopy(br); next(iter(early['cases'].values()))['unblind_at']='2026-01-04T00:00:00Z'
            with self.assertRaisesRegex(ValueError,'validation unblinded before selection lock'):
                J.run_validation(P,p,ph,cal,ch,lock,J.canonical_hash(lock),b,early,root/'b')
            changed=copy.deepcopy(lock); changed['selected']['threshold']=69
            with self.assertRaisesRegex(ValueError,'selection lock mismatch'):
                J.run_validation(P,p,ph,cal,ch,changed,J.canonical_hash(changed),b,br,root/'b')
            # A modified report is not the exact one the selection lock binds.
            altered_cal=copy.deepcopy(cal); altered_cal['scope']='altered after selection'
            with self.assertRaisesRegex(ValueError,'calibration independent pin mismatch'):
                J.run_validation(P,p,ph,altered_cal,ch,lock,J.canonical_hash(lock),b,br,root/'b')
            # Even if a new digest is supplied, the existing lock still points to the old digest.
            with self.assertRaisesRegex(ValueError,'selection lock mismatch'):
                J.run_validation(P,p,ph,altered_cal,J.canonical_hash(altered_cal),lock,J.canonical_hash(lock),b,br,root/'b')
            # Changed preregistered measurement scope is not the plan linked to the locked report.
            altered_p=copy.deepcopy(p); altered_p['allowed_new_config_hashes'].append('f'*64)
            with self.assertRaises(ValueError):
                J.run_validation(P,altered_p,J.canonical_hash(altered_p),cal,ch,lock,J.canonical_hash(lock),b,br,root/'b')
            # Future report claims to have been completed after its own review.
            future=copy.deepcopy(cal); future['report_completed_at']='2026-01-03T03:00:00Z'
            fh=J.canonical_hash(future); lk=copy.deepcopy(lock); lk['calibration_sha256']=fh; lk['m5_review']['calibration_sha256']=fh
            with self.assertRaisesRegex(ValueError,'selection lock predates report review completion'):
                J.run_validation(P,p,ph,future,fh,lk,J.canonical_hash(lk),b,br,root/'b')
            # Distinguish configuration blocked from a post-score P01 return:
            # fixture case 6 is config-blocked; make case 4 a return after scoring.
            mm=copy.deepcopy(a); rr=copy.deepcopy(ar); ent=mm['cases'][4]
            for vote in ent['p01_content']: vote['verdict']='BINARY_ONLY'
            pin=rr['cases'][ent['case_id']]; pin.update(seals=V.seal(ent),individual_seals=V.individual_seal(ent))
            split=J.run_calibration(P,p,ph,mm,rr,root/'a',1,'2026-01-03T01:00:00Z')
            self.assertEqual(split['excluded']['config_blocked'],1)
            self.assertEqual(split['excluded']['return_M2_excluded'],1)
            self.assertEqual(split['excluded']['reference_unresolved'],1)
            self.assertEqual(split['coverage']['resolved'],7)
            self.assertEqual(sum(split['excluded'].values())+split['coverage']['resolved'],10)
            # Compare multiple preregistered candidates using an independently derived
            # pairwise loss, without trusting their supplied difference tags or totals.
            grid=copy.deepcopy(p)
            grid['candidates']=[c,{'id':'lower','formula':'IRI5','weights':dict(P=10,S=10,N=10,C=10,R=10),'threshold':30},{'id':'higher','formula':'IRI5','weights':dict(P=10,S=20,N=30,C=10,R=10),'threshold':90}]
            gh=J.canonical_hash(grid)
            study=J.run_calibration(P,grid,gh,a,ar,root/'a',1,'2026-01-03T01:00:00Z')
            def independent_loss(pred,ref):
                if pred==ref: return 0
                if pred in 'AB' and ref=='E': return 4
                if pred=='E' and ref in 'AB': return 4
                if pred in 'CD' or ref in 'CD': return 1
                return 1
            totals=[]
            for candidate in study['candidate_results']:
                cases=candidate['metrics']['cases']
                total=sum(independent_loss(x['prediction']['G1'],x['reference']) for x in cases)
                self.assertEqual(Fraction(candidate['metrics']['mean_loss']),Fraction(total,len(cases)))
                totals.append(total)
            self.assertEqual(study['selected']['id'],grid['candidates'][min(range(len(totals)),key=totals.__getitem__)]['id'])
            # Insufficient preregistered case coverage must select no model.
            scarce=copy.deepcopy(grid); scarce['minimum']['calibration']['resolved']=10
            absent=J.run_calibration(P,scarce,J.canonical_hash(scarce),a,ar,root/'a',1,'2026-01-03T01:00:00Z')
            self.assertFalse(absent['minimum_met']); self.assertIsNone(absent['selected'])
            # Each case's pinned validation archive must survive content mutation.
            path=root/'b'/b['cases'][0]['archive']; original=path.read_text(encoding='utf-8'); obj=json.loads(original); obj['audit_mutation']='changed'; path.write_text(json.dumps(obj),encoding='utf-8')
            with self.assertRaises(ValueError):
                J.run_validation(P,p,ph,cal,ch,lock,J.canonical_hash(lock),b,br,root/'b')

if __name__ == '__main__': unittest.main(verbosity=2)
