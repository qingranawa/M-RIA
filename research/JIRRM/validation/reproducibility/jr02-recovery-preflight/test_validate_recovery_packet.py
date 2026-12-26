import hashlib
import json
import unittest
from pathlib import Path
from validate_recovery_packet import PacketError, validate_packet

PATH = Path(__file__).with_name("legacy-disposition.json")
RAW = PATH.read_bytes()

def load():
    return json.loads(RAW)

def encoded(d):
    return json.dumps(d, ensure_ascii=False, sort_keys=True).encode()

class CandidateTest(unittest.TestCase):
    def test_01_candidate_without_approval_does_not_start(self):
        out = validate_packet(RAW)
        self.assertTrue(out["structurally_valid"])
        self.assertIsNone(out["legacy_balance_ai_seconds"])
        self.assertFalse(out["new_research_authorized"])
        self.assertFalse(out["candidate_references_complete"])
    def test_02_external_exact_digest(self):
        out = validate_packet(RAW, hashlib.sha256(RAW).hexdigest())
        self.assertTrue(out["external_packet_lock_matched"])
        self.assertFalse(out["new_research_authorized"])
    def test_03_references_cannot_self_authorize(self):
        data = load()
        data["activation"] = {"effective_governance_commit": "a"*40, "effective_budget_decision_commit": "b"*40,
                              "preregistered_input_sha256": "c"*64, "independent_review_route_sha256": "d"*64,
                              "resource_lock_sha256": "e"*64, "new_baseline_opened_utc": "2026-12-27T00:00:00Z"}
        out = validate_packet(encoded(data))
        self.assertTrue(out["candidate_references_complete"])
        self.assertFalse(out["new_research_authorized"])
    def test_04_negative_mutations(self):
        failures = [
           ("legacy", "verified_total_ai_seconds", 0), ("legacy", "verified_remaining_ai_seconds", 0),
           ("legacy", "ceiling_ai_seconds", 7200), ("legacy", "current_status", "retired_unreconciled"),
           ("legacy", "credited_to_new_batch_ai_seconds", 1), ("legacy", "credited_to_new_batch_ai_seconds", False),
           ("legacy", "known_v17_fixture_sha256", "0"*64), ("legacy", "proposal", "R-JR02-001 v0.3"),
           ("prior_limited_batch", "accounted_upper_bound_ai_seconds", 0),
           ("prior_limited_batch", "bound_kind", "actual"), ("prior_limited_batch", "transferable_ai_seconds", 6394),
           ("prior_limited_batch", "status", "scientifically_accepted"),
           ("proposed_new_batch", "batch_id", "JR02-V02-NEW-EVIDENCE-2026-12-25"),
           ("proposed_new_batch", "legacy_credits_ai_seconds", 100),
           ("proposed_new_batch", "prior_batch_credits_ai_seconds", 6394),
           ("proposed_new_batch", "participant_human_research", True),
           ("proposed_new_batch", "reuse_consumed_holdout_as_independent_sample", True),
           ("proposed_new_batch", "scope", "empirical"),
           ("proposed_new_batch", "status", "approved"),
           ("proposed_new_batch", "external_purchases_cny", 1),
           ("activation", "effective_governance_commit", "a"*40),
        ]
        for category, key, invalid in failures:
            with self.subTest(key=key, invalid=invalid):
                data = load()
                data[category][key] = invalid
                with self.assertRaises(PacketError):
                    validate_packet(encoded(data))
    def test_05_evidence_recovery_cannot_be_claimed(self):
        data = load()
        data["legacy"]["evidence"]["v17_fixture"] = "recovered"
        with self.assertRaises(PacketError):
            validate_packet(encoded(data))
    def test_06_incomplete_cover_not_zero(self):
        data = load()
        data["legacy"]["workflows"]["sol_review"] = "verified_zero"
        with self.assertRaises(PacketError):
            validate_packet(encoded(data))
    def test_07_budget_sum_invalid(self):
        data = load()
        data["proposed_new_batch"]["reserved_roles_ai_seconds"]["coordination_and_archive"] += 1
        with self.assertRaises(PacketError):
            validate_packet(encoded(data))
    def test_08_independent_reserve_cannot_be_drained(self):
        data = load()
        data["proposed_new_batch"]["reserved_roles_ai_seconds"]["independent_review_and_replay"] -= 1
        data["proposed_new_batch"]["reserved_roles_ai_seconds"]["implementation_and_replay"] += 1
        with self.assertRaises(PacketError):
            validate_packet(encoded(data))
    def test_09_invalid_external_digest(self):
        with self.assertRaises(PacketError):
            validate_packet(RAW, "0"*64)
    def test_10_duplicate_json_field(self):
        with self.assertRaises(PacketError):
            validate_packet(b'{"schema":"x","schema":"y"}')
    def test_11_unknown_fields(self):
        data = load()
        data["new_research_authorized"] = True
        with self.assertRaises(PacketError):
            validate_packet(encoded(data))
    def test_12_packet_size_limit(self):
        with self.assertRaises(PacketError):
            validate_packet(b" "*65537)
    def test_13_wrong_root_types(self):
        for value in (None, [], True, 7, "candidate"):
            with self.subTest(value=value):
                with self.assertRaises(PacketError):
                    validate_packet(encoded(value))
    def test_14_invalid_datetime_or_digest(self):
        data = load()
        data["activation"] = {"effective_governance_commit": "a"*40, "effective_budget_decision_commit": "b"*40,
                              "preregistered_input_sha256": "c"*64, "independent_review_route_sha256": "d"*64,
                              "resource_lock_sha256": "e"*64, "new_baseline_opened_utc": "2026-99-99T00:00:00Z"}
        with self.assertRaises(PacketError):
            validate_packet(encoded(data))
        data["activation"]["new_baseline_opened_utc"] = "2026-12-26T00:00:00Z"
        data["activation"]["resource_lock_sha256"] = "e"*63
        with self.assertRaises(PacketError):
            validate_packet(encoded(data))
    def test_15_retroactive_opening(self):
        data = load()
        data["activation"] = {"effective_governance_commit": "a"*40, "effective_budget_decision_commit": "b"*40,
                              "preregistered_input_sha256": "c"*64, "independent_review_route_sha256": "d"*64,
                              "resource_lock_sha256": "e"*64, "new_baseline_opened_utc": "2026-12-06T00:00:00Z"}
        with self.assertRaises(PacketError):
            validate_packet(encoded(data))
    def test_16_invalid_nonfinite_json(self):
        with self.assertRaises(PacketError):
            validate_packet(b'{"broken":NaN}')

if __name__ == "__main__":
    unittest.main()
