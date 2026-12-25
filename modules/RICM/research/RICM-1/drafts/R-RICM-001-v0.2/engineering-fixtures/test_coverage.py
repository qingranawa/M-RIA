"""Positive, negative, and edge checks for the synthetic RICM accounting prototype."""

import copy
from pathlib import Path
import tempfile
import unittest

from check_coverage import CAP, evaluate, load_json, manifest_sha256


def ref(n):
    return f"{n:064x}"


def reseal(item):
    epo = item["epoch"]
    for pool, proof in item["coverage"].items():
        if proof is not None:
            dispatch = [x for x in item["inventory"] if x["pool"] == pool]
            ids = {x["id"] for x in dispatch}
            proof["inventory_sha256"] = manifest_sha256(epo, f"inventory:{pool}", dispatch)
            proof["settlement_sha256"] = manifest_sha256(epo, f"settlement:{pool}", (r for r in item["rows"] if r["id"] in ids))
    if item["zero_human"]:
        item["zero_human"]["inventory_sha256"] = manifest_sha256(epo, "zero-human-inventory", item["inventory"])
    return item


def sample():
    pools = list(CAP)
    item = {
        "purpose": "synthetic_fixture",
        "epoch": {"start": "2099-01-01T00:00:00Z", "end": "2099-01-01T08:00:00Z", "authority_sha256": ref(1)},
        "inventory": [
            {"id": "example-1", "actor": "synthetic-ai-1", "pool": "execution_ai_s",
             "start": "2099-01-01T00:00:00Z", "end": "2099-01-01T00:01:00Z", "dispatch_sha256": ref(2), "enforced_limit": None},
            {"id": "example-2", "actor": "synthetic-ai-2", "pool": "execution_ai_s",
             "start": "2099-01-01T00:00:00Z", "end": "2099-01-01T00:01:00Z", "dispatch_sha256": ref(3), "enforced_limit": None},
            {"id": "example-3", "actor": "synthetic-ai-review", "pool": "review_ai_s",
             "start": "2099-01-01T00:00:00Z", "end": "2099-01-01T02:00:00Z", "dispatch_sha256": ref(4),
             "enforced_limit": {"reserved_s": 7_200, "precommit_sha256": ref(5)}},
        ],
        "rows": [
            {"id": "example-1", "basis": "measured", "amount": 45, "evidence_sha256": ref(11)},
            {"id": "example-2", "basis": "activity_upper", "amount": 60, "evidence_sha256": ref(12)},
            {"id": "example-3", "basis": "enforced_upper", "amount": 7_200, "evidence_sha256": ref(13)},
        ],
        "coverage": {p: {"inventory_sha256": ref(20+i), "independent_review_sha256": ref(30+i)} for i, p in enumerate(pools)},
        "zero_human": {"policy_sha256": ref(40), "admission_audit_sha256": ref(41), "independent_review_sha256": ref(42)},
        "next_request": dict.fromkeys(CAP, 0),
    }
    return reseal(item)


class CoverageTests(unittest.TestCase):
    def test_distinct_actor_parallel_sum_and_label(self):
        report = evaluate(sample())
        self.assertEqual(report["status"], "SYNTHETIC_ARITHMETIC_ONLY")
        self.assertEqual(report["charges_by_kind"]["execution_ai_s"], {"measured": 45, "upper_charge": 60})
        self.assertEqual(report["synthetic_conservative_space"]["execution_ai_s"], 21_495)
        self.assertEqual(report["synthetic_conservative_space"]["review_ai_s"], 0)
        self.assertFalse(report["approval"])

    def test_complete_inventory_record_order_invariance(self):
        item = sample()
        expected = evaluate(item)
        for key in ("inventory", "rows"):
            item[key].reverse()
        self.assertEqual(evaluate(item), expected)

    def test_same_actor_overlap_even_across_pools(self):
        item = sample()
        item["inventory"][2]["actor"] = item["inventory"][0]["actor"]
        with self.assertRaisesRegex(ValueError, "overlap"):
            evaluate(item)

    def test_same_actor_adjacent_allowed(self):
        item = sample()
        item["inventory"][1].update(actor="synthetic-ai-1", start="2099-01-01T00:01:00Z", end="2099-01-01T00:02:00Z")
        self.assertEqual(evaluate(reseal(item))["synthetic_conservative_space"]["execution_ai_s"], 21_495)

    def test_missing_row_unknown(self):
        item = sample()
        item["rows"].pop(1)
        item["coverage"]["execution_ai_s"] = None
        result = evaluate(item)
        self.assertEqual(result["unresolved_ids"], ["example-2"])
        self.assertIsNone(result["synthetic_conservative_space"])

    def test_unresolved_amount_must_not_be_zero(self):
        item = sample()
        item["rows"][1].update(basis="unresolved", amount=0, evidence_sha256=None)
        with self.assertRaisesRegex(ValueError, "remain null"):
            evaluate(item)
        item["rows"][1]["amount"] = None
        self.assertEqual(evaluate(reseal(item))["status"], "UNKNOWN")

    def test_empty_human_without_separate_zero_evidence_unknown(self):
        item = sample()
        item["zero_human"] = None
        self.assertIn("human_s", evaluate(item)["unclosed_pools"])

    def test_claim_zero_with_human_dispatch_fails(self):
        item = sample()
        item["inventory"].append({**item["inventory"][0], "id": "human-window", "pool": "human_s", "actor": "example-person"})
        with self.assertRaisesRegex(ValueError, "human work dispatched"):
            evaluate(reseal(item))

    def test_coverage_proof_separate_from_review(self):
        item = sample()
        item["coverage"]["execution_ai_s"] = None
        self.assertIsNone(evaluate(item)["synthetic_conservative_space"])
        item["coverage"]["execution_ai_s"] = {"inventory_sha256": ref(2), "settlement_sha256": ref(3), "independent_review_sha256": ref(2)}
        with self.assertRaisesRegex(ValueError, "distinct"):
            evaluate(item)

    def test_evidenced_window_charged_in_full(self):
        item = sample()
        item["rows"][1]["amount"] = 59
        with self.assertRaisesRegex(ValueError, "full"):
            evaluate(item)

    def test_full_review_reserve_cannot_borrow_execution(self):
        item = sample()
        item["next_request"]["review_ai_s"] = 1
        self.assertEqual(evaluate(item)["status"], "REQUEST_EXCEEDS_SPACE")

    def test_over_cap_does_not_appear_as_available(self):
        item = sample()
        item["inventory"][2]["end"] = "2099-01-01T02:00:01Z"
        item["rows"][2]["amount"] = 7_201
        item["inventory"][2]["enforced_limit"]["reserved_s"] = 7_201
        report = evaluate(reseal(item))
        self.assertEqual(report["status"], "OVER_CAP")
        self.assertIsNone(report["synthetic_conservative_space"])

    def test_purchase_zero_cap(self):
        item = sample()
        item["next_request"]["procurement_fen"] = 1
        self.assertEqual(evaluate(item)["limited_pools"], ["procurement_fen"])

    def test_duplicates_and_orphans(self):
        for pair in [(sample()["rows"][0], "duplicate"), (dict(sample()["rows"][0], id="unlisted"), "orphan")]:
            item = sample()
            item["rows"].append(copy.deepcopy(pair[0]))
            with self.assertRaisesRegex(ValueError, pair[1]):
                evaluate(item)

    def test_no_time_from_boolean_or_outside_window(self):
        item = sample()
        item["rows"][0]["amount"] = True
        with self.assertRaisesRegex(ValueError, "integer"):
            evaluate(item)
        item = sample()
        item["inventory"][0]["start"] = "2098-12-31T23:59:59Z"
        with self.assertRaisesRegex(ValueError, "outside"):
            evaluate(item)

    def test_receipt_not_dispatch_and_invented_basis_rejected(self):
        item = sample()
        item["rows"][0]["evidence_sha256"] = item["inventory"][0]["dispatch_sha256"]
        with self.assertRaisesRegex(ValueError, "receipt"):
            evaluate(item)
        item = sample()
        item["rows"][0]["basis"] = "planned_estimate"
        with self.assertRaisesRegex(ValueError, "invalid"):
            evaluate(item)

    def test_no_real_ledger_label(self):
        item = sample()
        self.assertFalse(evaluate(item)["actual_ledger_verified"])
        item["purpose"] = "historical_settlement"
        with self.assertRaisesRegex(ValueError, "only synthetic"):
            evaluate(item)

    def test_sealed_inventory_missing_dispatch_and_receipt(self):
        item = sample()
        item["inventory"].pop(1)
        item["rows"].pop(1)
        with self.assertRaisesRegex(ValueError, "sealed inventory content mismatch"):
            evaluate(item)

    def test_arbitrary_unequal_digest_is_not_a_binding(self):
        item = sample()
        item["coverage"]["execution_ai_s"]["inventory_sha256"] = ref(246)
        with self.assertRaisesRegex(ValueError, "sealed inventory content mismatch"):
            evaluate(item)

    def test_enforced_upper_charges_entire_precommit(self):
        item = sample()
        item["rows"][2]["amount"] = 1
        with self.assertRaisesRegex(ValueError, "entire locked"):
            evaluate(item)

    def test_enforced_upper_needs_distinct_terminal_proof(self):
        item = sample()
        item["rows"][2]["evidence_sha256"] = item["inventory"][2]["enforced_limit"]["precommit_sha256"]
        with self.assertRaisesRegex(ValueError, "not a terminal receipt"):
            evaluate(item)

    def test_zero_human_stale_inventory_ref_rejected(self):
        item = sample()
        item["zero_human"]["inventory_sha256"] = ref(47)
        with self.assertRaisesRegex(ValueError, "zero-human evidence not sealed"):
            evaluate(item)

    def test_unsealed_meter_amount_basis_or_receipt_change(self):
        mutations = ({"amount": 0}, {"basis": "activity_upper", "amount": 60}, {"evidence_sha256": ref(245)})
        for change in mutations:
            item = sample()
            item["rows"][0].update(change)
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "sealed settlement content mismatch"):
                evaluate(item)

    def test_epoch_authority_and_cutoff_bound(self):
        for change in ({"authority_sha256": ref(246)}, {"end": "2099-01-01T08:00:01Z"}):
            item = sample()
            item["epoch"].update(change)
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "sealed inventory content mismatch"):
                evaluate(item)

    def test_same_receipt_must_not_occupy_two_rows(self):
        item = sample()
        item["rows"][1]["evidence_sha256"] = item["rows"][0]["evidence_sha256"]
        with self.assertRaisesRegex(ValueError, "duplicate receipt"):
            evaluate(reseal(item))

    def test_measured_hard_cap_violation_blocks_even_under_pool_cap(self):
        item = sample()
        item["inventory"][0]["end"] = "2099-01-01T00:01:01Z"
        item["inventory"][0]["enforced_limit"] = {"reserved_s": 60, "precommit_sha256": ref(246)}
        item["rows"][0]["amount"] = 61
        report = evaluate(reseal(item))
        self.assertEqual(report["status"], "HARD_CAP_VIOLATION")
        self.assertEqual(report["hard_cap_violations"], ["example-1"])
        self.assertIsNone(report["synthetic_conservative_space"])

    def test_duplicate_json_field(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = Path(directory) / "duplicate.json"
            fixture.write_text('{"proof": 1, "proof": null}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate JSON"):
                load_json(fixture)


if __name__ == "__main__":
    unittest.main()
