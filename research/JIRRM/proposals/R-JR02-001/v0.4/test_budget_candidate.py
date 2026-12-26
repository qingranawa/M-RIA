import copy
import json
import tempfile
import unittest
from pathlib import Path
from check_budget_candidate import EXPECTED, validate, read_exact


class BudgetCandidateTest(unittest.TestCase):
    def test_revised_exact_budget(self):
        result = validate(read_exact(Path(__file__).with_name('budget-candidate.json')))
        self.assertEqual(result, {"candidate_structure": "PASS",
                                 "activation_authorized": False, "actual_usage_verified": False})

    def test_negative_drift(self):
        mutations = [
            ("batch_id", "JR02-V03-PROSPECTIVE-2026-12-26-A"),
            ("ceiling_ai_seconds", 8000), ("human_hours_budget", False),
            ("external_procurement_cny_budget", 1), ("status", "started"),
            ("activation_record", {}), ("actual_ai_seconds", 0), ("actual_human_hours", 0),
            ("actual_procurement_cny", 0), ("previous_candidate_sha256", "0" * 64),
            ("reserved_role_maxima_ai_seconds", {"preregistration": 1800,
                "implementation_and_replay": 2400, "independent_review_and_replay": 2400,
                "coordination_and_archive": 600}),
        ]
        for key, value in mutations:
            with self.subTest(key=key):
                obj = copy.deepcopy(EXPECTED); obj[key] = value
                with self.assertRaises(ValueError):
                    validate(obj)

    def test_zero_old_claim_and_transfer_refused(self):
        for scope, field in (("historical", "actual_ai_seconds"),
                             ("historical", "remaining_ai_seconds"),
                             ("previous_closed_batch", "transferable_ai_seconds")):
            with self.subTest(field=field):
                obj = copy.deepcopy(EXPECTED)
                obj[scope][field] = 1 if field == "transferable_ai_seconds" else 0
                with self.assertRaises(ValueError):
                    validate(obj)

    def test_duplicate_key_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'bad.json'
            p.write_text('{"batch_id":"first","batch_id":"second"}',encoding='utf8')
            with self.assertRaises(ValueError):
                read_exact(p)


if __name__ == "__main__":
    unittest.main()
