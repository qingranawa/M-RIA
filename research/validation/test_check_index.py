import unittest
from research.validation.check_index import check

BASE={"schema_version":"1.0.0","study_id":"fixture","stage":"M5-P","status":"active",
"sources":[{"id":"s1","path":"README.md","kind":"legacy_document"}],
"evidence":[{"id":"e1","source_id":"s1","state":"not_obtained"}],
"cases":[{"id":"c1","admission":"included","calculation_eligible":True,"evidence_ids":["e1"]}],
"experiment":{"arms":["A","B","C","D"],"configuration_blocked":True,"records":[{"case_id":"c1","arm":"A","population":"constructed"}]},
"analysis_plan":{"minimum_n":1,"allowed_arms":["A"]},"statistics":[{"name":"n","value":1,"n":1,"arm":"A"}],
"conclusions":[{"id":"con1","text":"candidate statement","evidence_ids":["e1"],"experiment_case_ids":["c1"]}]}

class IndexTests(unittest.TestCase):
    def test_valid_positive(self): self.assertEqual(check(BASE),[])
    def test_rejects_broken_references_and_ineligible_case(self):
        d={**BASE,"cases":[{**BASE['cases'][0],"admission":"pending","evidence_ids":["missing"]}],"conclusions":[{"id":"x","text":"x","evidence_ids":["absent"],"experiment_case_ids":["absent"]}]}
        e="\n".join(check(d)); self.assertIn("calculation eligible requires included",e); self.assertIn("unknown evidence_id",e); self.assertIn("unknown experiment case_id",e)
    def test_boundary_unknown_and_not_obtained_are_allowed(self): self.assertEqual(check(BASE),[])
    def test_rejects_arm_mismatch_and_preregistration_violation(self):
        d={**BASE,"experiment":{"arms":["A","B","C"],"configuration_blocked":True,"records":[{"case_id":"absent","arm":"Z","population":"human_review"}]},"statistics":[{"name":"n","value":0,"n":0,"arm":"D"}]}
        e="\n".join(check(d)); self.assertIn("exactly A, B, C, D",e); self.assertIn("below preregistered minimum_n",e); self.assertIn("arm not allowed",e)
    def test_report_number_must_match_statistic(self):
        d={**BASE,"report_numbers":{"n":2}}
        self.assertTrue(any("differs from structured statistic" in x for x in check(d)))

    def test_available_evidence_requires_hash(self):
        d={**BASE,"evidence":[{"id":"e1","source_id":"s1","state":"available"}]}
        self.assertTrue(any("requires SHA-256" in x for x in check(d)))

if __name__=='__main__': unittest.main()
