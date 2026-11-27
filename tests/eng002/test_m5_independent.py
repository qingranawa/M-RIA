"""Independent RP-005 v0.4 §2.3, §3.2 and §5 counterexamples."""
import copy
import importlib.util
import json
import pathlib
import tempfile
import shutil
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
DIR = ROOT / 'proposals/RP-005/v0.4'
spec = importlib.util.spec_from_file_location('pilot_audit', DIR / 'pilot.py')
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)

class PilotAudit(unittest.TestCase):
    def test_separate_reference_and_sealed_individuals(self):
        root=DIR/'synthetic'; m=json.loads((root/'manifest.json').read_text()); reg=json.loads((root/'registry.json').read_text())
        # Reference and model panel overlap is rejected before any analysis.
        overlap=copy.deepcopy(m); overlap['reference_reviewers'][0]=overlap['model_reviewers'][0]
        with self.assertRaisesRegex(ValueError, 'separate panels'): p.analyze(overlap,reg,root)
        # Updating only the aggregate reference seal cannot conceal altering an individual vote.
        c=m['cases'][0]; pin=reg['cases'][c['case_id']]
        c['reference'][0]['reason']='changed after individual submission'
        pin['seals']['reference']['sha256']=p.E.digest(c['reference'])
        with self.assertRaisesRegex(ValueError, 'individual submission changed: reference'): p.analyze(m,reg,root)
        # Independent pre-reconciliation gate records have the same separate protection.
        m=json.loads((root/'manifest.json').read_text()); reg=json.loads((root/'registry.json').read_text()); c=m['cases'][0]; pin=reg['cases'][c['case_id']]
        c['sessions']['r1']['gate_reason']='changed after sealing'
        pin['seals']['gate_pre']['sha256']=p.E.digest(p.sealed_parts(c)['gate_pre'])
        with self.assertRaisesRegex(ValueError, 'individual submission changed: gate_pre'): p.analyze(m,reg,root)
        # At the reconciliation timestamp is too late: strict ordering required.
        m=json.loads((root/'manifest.json').read_text()); reg=json.loads((root/'registry.json').read_text()); c=m['cases'][0]; pin=reg['cases'][c['case_id']]
        pin['seals']['gate_pre']['at']=pin['reconcile_started_at']
        with self.assertRaisesRegex(ValueError, 'gate_pre must be sealed before reconciliation'): p.analyze(m,reg,root)

    def test_first_submission_archive_and_log_tamper(self):
        root=DIR/'synthetic'; m=json.loads((root/'manifest.json').read_text()); reg=json.loads((root/'registry.json').read_text())
        c=m['cases'][0]; c['sessions']['r1']['submissions']['old']['seq']=100
        with self.assertRaisesRegex(ValueError,'submission log changed'): p.analyze(m,reg,root)
        m=json.loads((root/'manifest.json').read_text()); c=m['cases'][0]
        with tempfile.TemporaryDirectory() as d:
            local=pathlib.Path(d); shutil.copytree(root,local,dirs_exist_ok=True)
            path=local/c['archive']; archive=json.loads(path.read_text())
            archive['audit'][3]['body']['case']['facts']['C01-0']['value']=2
            path.write_text(json.dumps(archive),encoding='utf-8')
            with self.assertRaises(ValueError): p.analyze(m,reg,local)

    def test_all_incomplete_denominator(self):
        root=DIR/'synthetic'; m=json.loads((root/'manifest.json').read_text()); reg=json.loads((root/'registry.json').read_text())
        m['cases']=[]; reg['cases']={}
        for f in m['flow'].values():
            f.update(status='INCOMPLETE',reason='constructed missing reviewer',missing_reviewers=[m['model_reviewers'][0]])
        reg['flow_hash']=p.E.digest(m['flow'])
        result=p.analyze(m,reg,root); s=result['strata']['CONSTRUCTED']
        self.assertEqual(result['enrolled_count'],10)
        self.assertEqual(result['case_count'],0)
        self.assertEqual(result['flow_counts']['INCOMPLETE'],10)
        self.assertEqual(s['arms']['A']['enrolled_denominator'],10)
        self.assertEqual(s['arms']['A']['eligible_cases'],0)
        self.assertIsNone(s['arms']['A']['individual_agreement_shared_gates']['exact_agreement_known'])
        self.assertEqual(s['paired_transitions']['AB']['unavailable'],10)
        # A supposedly compliant record cannot list a missing reviewer.
        cid=next(iter(m['flow'])); m['flow'][cid]['status']='COMPLIANT'; reg['flow_hash']=p.E.digest(m['flow'])
        with self.assertRaisesRegex(ValueError, 'compliant case missing reviewer'): p.analyze(m,reg,root)

    def test_order_truth_table(self):
        t0='2026-01-01T00:00:00Z'; t1='2026-01-01T00:01:00Z'
        e=lambda t,s: {'at':t,'seq':s}
        for assigned, old, new, expected in [
            ('AB',e(t0,None),e(t1,None),'CONFIRMED'),
            ('BA',e(t0,None),e(t1,None),'ORDER_DEVIATION'),
            ('AB',e(t0,2),e(t1,1),'CONFLICTING_ORDER_EVIDENCE'),
            ('AB',e(t0,None),e(t0,None),'UNCONFIRMED_ORDER'),
            ('BA',e(t0,2),e(t0,1),'CONFIRMED'),
            ('AB',e(t0,1),None,'NOT_APPLICABLE')]:
            with self.subTest(expected=expected, assigned=assigned):
                self.assertEqual(p.order_evidence({'old':old,'new':new},assigned),expected)

    def test_agreement_independent_arithmetic(self):
        # Known pairs: 00, 01, 01, 11; 2 of 4 equal, endpoints
        # have four 0 and four 1. Pe=1/2 and nominal kappa=0.
        from fractions import Fraction
        v=p.pair_stats([[0,0,1],[None,1,1]],ordinal=True)
        self.assertEqual(v['all_pairs'],6)
        self.assertEqual(v['known_pairs'],4)
        self.assertEqual(v['one_U'],2)
        self.assertEqual(v['exact_agreement_known'],Fraction(1,2))
        self.assertEqual(v['case_equal_agreement_known'],Fraction(2,3))
        self.assertEqual(v['pooled_pair_kappa_nominal'],0)
        self.assertEqual(v['quadratic_weighted_pair_kappa'],0)
        self.assertEqual(v['within_one_known'],1)
        self.assertEqual(v['mean_abs_grade_difference'],Fraction(1,2))
        self.assertIsNone(p.pair_stats([[1,1]],ordinal=True)['pooled_pair_kappa_nominal'])
        self.assertIsNone(p.pair_stats([[None,None]],ordinal=True)['quadratic_weighted_pair_kappa'])

    def test_order_eligibility_separate_from_pairing(self):
        root=DIR/'synthetic'; m=json.loads((root/'manifest.json').read_text()); reg=json.loads((root/'registry.json').read_text())
        base=p.analyze(m,reg,root)['strata']['CONSTRUCTED']
        c=m['cases'][0]; session=c['sessions']['r1']
        self.assertEqual(session['archive_order'],'AB')
        for phase in ('old','new'): session['submissions'][phase]['seq']=None
        pin=reg['cases'][c['case_id']]
        pin['submission_log']['sha256']=p.E.digest(p.submission_payload(c))
        revised=p.analyze(m,reg,root)['strata']['CONSTRUCTED']
        self.assertEqual(revised['order_status_counts']['UNCONFIRMED_ORDER'],1)
        self.assertEqual(revised['order_descriptive']['AB']['paired_n'],base['order_descriptive']['AB']['paired_n']-1)
        self.assertEqual(revised['paired_transitions']['AB']['paired_n'],base['paired_transitions']['AB']['paired_n'])
        session['submissions']['old']['seq']=2; session['submissions']['new']['seq']=1
        pin['submission_log']['sha256']=p.E.digest(p.submission_payload(c))
        reversed_order=p.analyze(m,reg,root)['strata']['CONSTRUCTED']
        self.assertEqual(reversed_order['order_status_counts']['ORDER_DEVIATION'],1)
        self.assertEqual(reversed_order['paired_transitions']['AB']['paired_n'],base['paired_transitions']['AB']['paired_n'])

    def test_versioned_cost_correction(self):
        root=DIR/'synthetic'; m=json.loads((root/'manifest.json').read_text()); reg=json.loads((root/'registry.json').read_text())
        c=m['cases'][0]; pin=reg['cases'][c['case_id']]; previous=pin['cost_history'][0]
        revised=copy.deepcopy(previous); revised.update(version=2,previous=previous['sha256'],at='2026-01-02T02:00:00Z',reason='constructed correction')
        revised['payload']['shared']['collect']=11
        revised['sha256']=p.E.digest({k:v for k,v in revised.items() if k!='sha256'})
        pin['cost_history'].append(revised); pin['cost_head']=revised['sha256']; c['minutes_shared']['collect']=11
        result=p.analyze(m,reg,root)
        detail=next(x for x in result['case_details'] if x['case_id']==c['case_id'])
        self.assertEqual(detail['cost_head']['version'],2)
        self.assertEqual(detail['cost_head']['sha256'],revised['sha256'])
        revised['at']=previous['at']; revised['sha256']=p.E.digest({k:v for k,v in revised.items() if k!='sha256'}); pin['cost_head']=revised['sha256']
        with self.assertRaisesRegex(ValueError,'cost revision chronology'): p.analyze(m,reg,root)

    def test_cost_chain_and_a_only(self):
        root=DIR/'synthetic'; m=json.loads((root/'manifest.json').read_text()); reg=json.loads((root/'registry.json').read_text())
        r=p.analyze(m,reg,root); s=r['strata']['CONSTRUCTED']
        self.assertEqual(s['arms']['A']['eligible_cases'],10)
        self.assertEqual(s['arms']['B']['eligible_cases'],9)
        self.assertEqual(s['cost']['new_score']['n'],27)
        self.assertEqual(s['cost']['new_score']['not_executed'],3)
        self.assertEqual(s['cost']['new_score']['sum_known_minutes'],189)
        c=m['cases'][0]; history=reg['cases'][c['case_id']]['cost_history']
        history[0]['reason']='changed without recalculating hash'
        with self.assertRaisesRegex(ValueError, 'cost revision changed'):
            p.analyze(m,reg,root)

    def test_enrollment_and_return(self):
        root=DIR/'synthetic'; m=json.loads((root/'manifest.json').read_text()); reg=json.loads((root/'registry.json').read_text())
        # One withdrawal remains in original frozen allocation, and a second case
        # is returned to M2 after independent P01 review.
        withdrawn=m['cases'].pop(); cid=withdrawn['case_id']; del reg['cases'][cid]
        m['flow'][cid].update(status='WITHDRAWN',reason='audit constructed withdrawal')
        reg['flow_hash']=p.E.digest(m['flow'])
        c=m['cases'][0]; pin=reg['cases'][c['case_id']]
        for v in c['p01_content'][:2]:
            v['verdict']='BINARY_ONLY'
            pin['individual_seals']['p01_content'][v['id']]['sha256']=p.E.digest(v)
        pin['seals']['p01_content']['sha256']=p.E.digest(c['p01_content'])
        result=p.analyze(m,reg,root); s=result['strata']['CONSTRUCTED']
        self.assertEqual(result['enrolled_count'],10)
        self.assertEqual(result['case_count'],9)
        self.assertEqual(result['flow_counts']['WITHDRAWN'],1)
        self.assertEqual(s['arms']['A']['eligible_cases'],9)
        self.assertEqual(s['arms']['B']['enrolled_denominator'],10)
        self.assertEqual(s['arms']['B']['return_M2_excluded_cases'],1)
        self.assertEqual(s['arms']['B']['eligible_cases'],7)
        for arm in 'BCD':
            self.assertEqual(s['arms'][arm]['return_M2_excluded_cases'],1)
            self.assertEqual(s['arms'][arm]['eligible_cases'],7)
        self.assertEqual(s['paired_transitions']['AB']['paired_n'],7)
        self.assertEqual(s['paired_transitions']['AB']['unavailable'],3)
        detail=next(d for d in result['case_details'] if d['case_id']==c['case_id'])
        self.assertTrue(detail['main_eligible']['A'])
        self.assertFalse(detail['main_eligible']['B'])
        self.assertEqual(detail['new_directory_disposition'],'DIAGNOSTIC_ONLY_RETURN_M2')

if __name__=='__main__': unittest.main(verbosity=2)
