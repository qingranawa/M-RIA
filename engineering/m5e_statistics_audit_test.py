"""Independent boundary and negative tests; synthetic inputs only."""

import unittest
from itertools import product
from decimal import Decimal as D
from fractions import Fraction as Q
from pathlib import Path

import m5e_statistics_audit as m


class ExactBounds(unittest.TestCase):
    def test_zero_event_classwise_checks_minimum_and_previous_count(self):
        for n, alpha in [(59, D(".05")), (72, D(".025"))]:
            self.assertLess(m.upper(0, n, alpha), D(".05"))
            self.assertGreaterEqual(m.upper(0, n - 1, alpha), D(".05"))

    def test_one_error_changes_required_n(self):
        for n, alpha in [(93, D(".05")), (110, D(".025"))]:
            self.assertLess(m.upper(1, n, alpha), D(".05"))
            self.assertGreaterEqual(m.upper(1, n - 1, alpha), D(".05"))

    def test_strict_equality_is_not_a_pass(self):
        # P(0; n=1, p=.5)=.5 equals alpha, but n=2 yields .25.
        self.assertEqual(m.minimum_n(0, Q(1, 2), Q(1, 2)), 2)

    def test_discrete_power_reproduces_and_is_not_monotonic_in_n(self):
        d = m.feasibility(D(".01"))
        self.assertEqual((d["n"], d["errors_allowed"]), (173, 3))
        self.assertGreaterEqual(d["probability_passing"], D(".9"))
        self.assertLess(m.step_probability(3, 174, D(".01")), d["probability_passing"])

    def test_bounds_empty_and_all_events(self):
        self.assertIsNone(m.upper(0, 0, D(".05")))
        self.assertEqual(m.upper(20, 20, D(".05")), D(1))

    def test_invalid_inputs_are_not_coerced(self):
        for args in [(2, 1, D(".05")), (0, 1, D("NaN")), (True, 1, D(".05"))]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                m.upper(*args)
        with self.assertRaises(ValueError):
            m.partially_observed(1, 1, 1, D(".05"))
        with self.assertRaises(ValueError):
            m.feasibility(D("NaN"))

    def test_sensitivity_keeps_inclusive_n_distinct(self):
        r = m.partially_observed(80, 0, 8, D(".025"))
        self.assertEqual((r["observed_n"], r["best_rate"], r["worst_rate"]),
                         (72, Q(0), Q(1, 10)))
        self.assertLess(r["observed_upper"], D(".05"))
        self.assertGreater(r["worst_upper_if_iid"], D(".1"))


class JointRecruitmentYield(unittest.TestCase):
    def test_small_cases_match_exhaustive_enumeration(self):
        q_a, q_e = Q(1, 2), Q(1, 3)
        probabilities = {"A": q_a, "E": q_e, "other": 1 - q_a - q_e}
        for n, need_a, need_e in ((0, 0, 0), (2, 1, 1), (4, 1, 2), (5, 2, 2), (5, 0, 3)):
            with self.subTest(n=n, minima=(need_a, need_e)):
                truth = Q(0)
                for sequence in product(probabilities, repeat=n):
                    if sequence.count("A") >= need_a and sequence.count("E") >= need_e:
                        p = Q(1)
                        for value in sequence:
                            p *= probabilities[value]
                        truth += p
                self.assertEqual(m.joint_class_yield(n, need_a, need_e, q_a, q_e), truth)

    def test_joint_yield_is_not_product_of_marginals(self):
        joint = m.joint_class_yield(2, 1, 1, Q(1, 2), Q(1, 2))
        marginal = 1 - Q(1, 2) ** 2
        self.assertEqual(joint, Q(1, 2))
        self.assertNotEqual(joint, marginal ** 2)

    def test_impossible_inputs_and_one_category_boundaries(self):
        self.assertEqual(m.joint_class_yield(3, 2, 2, Q(1, 2), Q(1, 2)), 0)
        self.assertEqual(m.joint_class_yield(3, 0, 3, Q(0), Q(1)), 1)
        self.assertEqual(m.joint_class_yield(3, 1, 0, Q(0), Q(1)), 0)
        for args in ((True, 0, 0, Q(0), Q(0)), (3, -1, 0, Q(0), Q(0)),
                     (3, 1, 1, Q(8, 9), Q(1, 3)), (3, 1, 1, 0.3, Q(1, 3)),
                     (2001, 1, 1, Q(1, 4), Q(1, 4))):
            with self.subTest(args=args), self.assertRaises(ValueError):
                m.joint_class_yield(*args)

    def test_declared_yield_scenarios_are_assumption_labeled_and_directional(self):
        samples = m.joint_yield_scenarios()
        self.assertEqual(samples["mode"], "ILLUSTRATED_ASSUMPTIONS_NOT_AUTHORIZED")
        for take in (300, 360):
            one, two = [row for row in samples["scenarios"] if row["enrolled"] == take]
            self.assertGreater(Q(one["joint_probability"]), Q(two["joint_probability"]))
        self.assertFalse(samples["enrollment_target_approved"])


class Round4Archive(unittest.TestCase):
    def test_exact_threshold_comparison(self):
        a = {"status": "VALID", "lo": "2239/32", "hi": "2239/32", "T": "70",
             "I": 0, "V08": 0, "V": 0, "G1": "E", "rule": "DR06"}
        b = dict(a, lo="70", hi="70", I=1, V08=1, G1="A", rule="DR09")
        self.assertEqual(m.pair(a, b)["delta"], Q(1, 32))
        self.assertTrue(m.pair(a, b)["threshold_crossed"])
        self.assertIsNone(m.pair(a, dict(b, hi="71")))
        with self.assertRaisesRegex(ValueError, "threshold"):
            m.pair(a, dict(b, T="69"))

    def test_unknown_config_block_and_invalid_are_never_complete_pairs(self):
        base = {"status": "VALID", "lo": "72", "hi": "72", "T": "70",
                "I": 1, "V08": 1, "V": 0, "G1": "A", "rule": "DR09"}
        for other in (dict(base, lo="68"), dict(base, status="CONFIG_PENDING"),
                      dict(base, status="INVALID"), dict(base, G1=None)):
            self.assertIsNone(m.pair(base, other))

    def test_all_round4_derived_recalculations_against_exact_fixture(self):
        r = m.round4_audit(Path(__file__).resolve().parents[1])
        self.assertEqual(r["paired_csv_rows"], 1768)
        self.assertEqual(r["directional_n_by_indicator"]["P01"], 25)
        self.assertEqual(r["directional_n_by_indicator"]["S01"], 26)
        self.assertEqual(r["variant_slot_counts"]["unknown/VALID"], 246)
        self.assertEqual(len(r["saturated_input_perturbations"]), 3)
        self.assertEqual([r["joint_pairs_by_arm"][x]["flips"] for x in m.ARMS], [0, 1, 2, 2])

    def test_public_evidence_counts_never_count_as_eligible(self):
        a = m.r3_audit(Path(__file__).resolve().parents[1])
        self.assertEqual(a["round3_public_leads"], 9)
        self.assertEqual(a["round3_four_arm_admitted"], 0)
        self.assertEqual(a["cell_totals"], {"A": 56, "I": 16, "N": 19, "P": 80})
        self.assertEqual(a["round21_diagnostic"]["by_recheck_status"],
                         {"OPEN": 11, "PARTIAL": 17, "RESOLVED": 1})


if __name__ == "__main__":
    unittest.main()
