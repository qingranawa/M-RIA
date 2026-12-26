import copy
import itertools
import json
import unittest
from fractions import Fraction
from math import comb
from pathlib import Path

from protocol_check import (InvalidProtocol, validate, lower_tail,
                            upper_failure_count, finite_frame_numeric, unique_keys)


class CandidateContractTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(Path(__file__).with_name("protocol.json").read_bytes())

    def test_candidate_not_active(self):
        r = validate(self.data)
        self.assertEqual(r["structure"], "CANDIDATE_CONTRACT_VERIFIED")
        self.assertEqual(r["science_gate"], "NOT_ASSESSED")
        self.assertEqual(r["activation"], "NOT_ASSESSED")

    def test_existing_gate_cannot_change(self):
        self.data["scope"]["old_gates"]["GJ_1"] = "PASSED"
        with self.assertRaisesRegex(InvalidProtocol, "SCOPE"):
            validate(self.data)

    def test_budget_cannot_fake_use(self):
        self.data["budget"]["actual_ai_seconds"] = 0
        with self.assertRaisesRegex(InvalidProtocol, "FALSE_ACTIVATION"):
            validate(self.data)

    def test_budget_cannot_reallocate(self):
        self.data["budget"]["reservations"]["coordination"] += 1
        self.data["budget"]["reservations"]["research_execution"] -= 1
        with self.assertRaisesRegex(InvalidProtocol, "RESERVATION_SPLIT"):
            validate(self.data)

    def test_cannot_replace_reservation_hard_stop_rule(self):
        self.data["budget"]["reservation_rule"] = "START_PLUS_ROLE_MAX_CAP"
        with self.assertRaisesRegex(InvalidProtocol, "RESERVATION_HARD_STOP_RULE"):
            validate(self.data)

    def test_fake_actual_reservation_rejected(self):
        self.data["budget"]["actual_reservations_sha256"] = "0" * 64
        with self.assertRaisesRegex(InvalidProtocol, "FALSE_ACTIVATION"):
            validate(self.data)

    def test_cannot_set_effective_governance(self):
        self.data["governance"]["state"] = "EFFECTIVE"
        with self.assertRaisesRegex(InvalidProtocol, "GOVERNANCE_PENDING"):
            validate(self.data)

    def test_real_scoring_not_allowed(self):
        self.data["scope"]["real_scoring"] = True
        with self.assertRaisesRegex(InvalidProtocol, "SCOPE"):
            validate(self.data)

    def test_boolean_and_integer_differ(self):
        self.data["scope"]["real_scoring"] = 0
        with self.assertRaisesRegex(InvalidProtocol, "SCOPE"):
            validate(self.data)

    def test_no_personal_data(self):
        self.data["next_observation"]["source"]["personal_data_allowed"] = True
        with self.assertRaisesRegex(InvalidProtocol, "SOURCE_OR_PERMISSION"):
            validate(self.data)

    def test_no_posthoc_selection_or_denominator_change(self):
        self.data["next_observation"]["sampling"]["replacement"] = True
        with self.assertRaisesRegex(InvalidProtocol, "SAMPLING"):
            validate(self.data)

    def test_no_adaptive_cross_case_task(self):
        self.data["next_observation"]["sampling"]["fixed_potential_outcome_contract"] = "ADAPT_AFTER_EACH_CASE"
        with self.assertRaisesRegex(InvalidProtocol, "SAMPLING"):
            validate(self.data)

    def test_no_reference_consensus_truth(self):
        self.data["next_observation"]["reference"]["model_consensus_allowed"] = True
        with self.assertRaisesRegex(InvalidProtocol, "REFERENCE_OR_LOSS"):
            validate(self.data)

    def test_single_missing_reference_cannot_shrink_denominator(self):
        self.data["next_observation"]["reference"]["individual_invalid_reference_retains_denominator"] = False
        with self.assertRaisesRegex(InvalidProtocol, "REFERENCE_OR_LOSS"):
            validate(self.data)

    def test_global_reference_mechanism_failure_cannot_be_ignored(self):
        self.data["next_observation"]["reference"]["global_reference_mechanism_invalid_blocks_confirmation"] = False
        with self.assertRaisesRegex(InvalidProtocol, "REFERENCE_OR_LOSS"):
            validate(self.data)

    def test_threshold_cannot_be_rounded_or_changed(self):
        self.data["next_observation"]["statistics"]["alpha"] = "0.05"
        with self.assertRaisesRegex(InvalidProtocol, "STATISTICAL_CONTRACT"):
            validate(self.data)

    def test_no_fake_empirical_start(self):
        self.data["next_observation"]["actual_started_at"] = "2026-12-26T07:00:00Z"
        with self.assertRaisesRegex(InvalidProtocol, "FALSE_OBSERVATION_START"):
            validate(self.data)

    def test_no_fake_independent_roles(self):
        self.data["next_observation"]["roles"]["final_reviewer_disjoint"] = False
        with self.assertRaisesRegex(InvalidProtocol, "ROLE_ISOLATION"):
            validate(self.data)

    def test_duplicate_json_keys(self):
        with self.assertRaisesRegex(InvalidProtocol, "DUPLICATE_JSON_KEY"):
            json.loads('{"x":1,"x":2}', object_pairs_hook=unique_keys)


class ConstructedArithmeticTests(unittest.TestCase):
    def test_tail_matches_independent_combination_enumeration(self):
        for N in range(1, 8):
            for K in range(N + 1):
                frame = [1] * K + [0] * (N - K)
                for n in range(1, N + 1):
                    counts = [sum(frame[i] for i in sample)
                              for sample in itertools.combinations(range(N), n)]
                    for k in range(n + 1):
                        expected = Fraction(sum(x <= k for x in counts), len(counts))
                        self.assertEqual(lower_tail(N, K, n, k), expected)

    def test_bound_matches_exhaustive_inversion(self):
        for N in range(1, 21):
            for n in range(1, N + 1):
                for k in range(n + 1):
                    expected = max(K for K in range(N + 1)
                                   if lower_tail(N, K, n, k) >= Fraction(1, 20))
                    self.assertEqual(upper_failure_count(N, n, k), expected)

    def test_constructed_small_frame_design_coverage(self):
        # Exact finite-frame undercoverage for all K on small constructed frames.
        for N in range(1, 10):
            for n in range(1, N + 1):
                for K in range(N + 1):
                    p = sum((Fraction(comb(K, k) * comb(N - K, n - k), comb(N, n))
                             for k in range(max(0, n-(N-K)), min(n,K)+1)
                             if upper_failure_count(N, n, k) < K), Fraction(0))
                    self.assertLessEqual(p, Fraction(1, 20))

    def test_census_upper_equals_observed(self):
        for N in (20, 30, 60):
            for k in (0, 1, N):
                self.assertEqual(upper_failure_count(N, N, k), k)

    def test_zero_failure_large_frame_finite_bound_no_rounding(self):
        r = finite_frame_numeric(10000, ["CORRECT"] * 60, 60)
        self.assertLessEqual(Fraction(r["upper_failure_fraction"]), Fraction(1, 20))
        self.assertTrue(r["numeric_conditions_met"])
        self.assertEqual(r["science_gate"], "NOT_ASSESSED")

    def test_every_noncorrect_counts_failure(self):
        outcomes = ["CORRECT"] * 54 + ["WRONG", "ABSTAIN", "REFERENCE_UNRESOLVED",
                                      "MISSING", "REJECTED", "PROTOCOL_INVALID"]
        r = finite_frame_numeric(100, outcomes, 59)
        self.assertEqual((r["n"], r["failures"]), (60, 6))
        self.assertFalse(r["numeric_conditions_met"])

    def test_cannot_drop_selected_failures(self):
        with self.assertRaisesRegex(ValueError, "all fixed sample outcomes"):
            finite_frame_numeric(60, ["CORRECT"] * 59, 59)

    def test_census_boundary_exact(self):
        r = finite_frame_numeric(20, ["CORRECT"] * 19 + ["REFERENCE_UNRESOLVED"], 19)
        self.assertEqual(r["upper_failure_fraction"], "1/20")
        self.assertTrue(r["numeric_conditions_met"])
        self.assertFalse(r["randomization_verified"])
        self.assertFalse(r["fixed_potential_outcomes_verified"])
        self.assertFalse(r["row_reference_binding_verified"])
        self.assertEqual(r["scientific_admission"], "NOT_ASSESSED")
        self.assertFalse(finite_frame_numeric(20, ["CORRECT"] * 18 + ["MISSING"] * 2,
                                             18)["numeric_conditions_met"])

    def test_impossible_reference_count(self):
        with self.assertRaisesRegex(ValueError, "reference count impossible"):
            finite_frame_numeric(20, ["CORRECT"] * 19 + ["REFERENCE_UNRESOLVED"], 20)

    def test_small_frame_no_confirmatory_numeric(self):
        with self.assertRaisesRegex(ValueError, "frame below minimum"):
            finite_frame_numeric(19, ["CORRECT"] * 19, 19)

    def test_illegal_count_and_bool(self):
        for args in ((20, 21, 10, 0), (20, 1, 21, 0), (True, 0, 1, 0), (20, 0, 10, 11)):
            with self.assertRaises(ValueError):
                lower_tail(*args)


if __name__ == "__main__":
    unittest.main()
