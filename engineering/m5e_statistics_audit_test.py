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


class ZeroErrorClusterPrecision(unittest.TestCase):
    def test_heterogeneous_extremum_matches_independent_grid_oracle(self):
        calculate = getattr(m, "max_zero_error_probability", None)
        self.assertTrue(callable(calculate), "cluster zero-error calculation unavailable")
        sizes = (4, 2, 1)
        grid = tuple(Q(i, 16) for i in range(17))
        admissible = (
            (1 - qa) * (1 - qb) * (1 - qc) for qa, qb, qc in product(grid, repeat=3)
            if 4 * qa + 2 * qb + qc >= Q(7, 2)
        )
        # The optimum lies on this grid: q=(11/16, 3/8, 0).
        self.assertEqual(max(admissible), Q(25, 128))
        self.assertEqual(calculate(sizes, Q(1, 2)), Q(25, 128))
        self.assertEqual(calculate(tuple(reversed(sizes)), Q(1, 2)), Q(25, 128))

    def test_equal_sizes_reduce_to_one_independent_trial_per_cluster(self):
        self.assertEqual(m.max_zero_error_probability((4,) * 3, Q(1, 2)), Q(1, 8))
        self.assertEqual(m.cluster_zero_error_upper((4,) * 3, Q(1, 8)), Q(1, 2))
        self.assertEqual(m.max_zero_error_probability((1, 3), Q(0)), 1)
        self.assertEqual(m.max_zero_error_probability((1, 3), Q(1)), 0)

    def test_reported_bound_rounds_up_and_does_not_accept_incomplete_input(self):
        alpha = Q(1, 40)
        sizes = (4,) * 18
        upper = m.cluster_zero_error_upper(sizes, alpha)
        self.assertLessEqual(m.max_zero_error_probability(sizes, upper), alpha)
        self.assertGreater(m.max_zero_error_probability(sizes, upper - Q(1, 10**6)), alpha)
        for sizes in ((), (0,), (-1,), (True,), (2.0,), (None,), "trip"):
            with self.subTest(sizes=sizes), self.assertRaises(ValueError):
                m.cluster_zero_error_upper(sizes, alpha)
        for alpha in (0.025, Q(0), Q(1)):
            with self.subTest(alpha=alpha), self.assertRaises(ValueError):
                m.cluster_zero_error_upper((1,), alpha)
        for risk in (0.2, Q(-1), Q(2)):
            with self.subTest(risk=risk), self.assertRaises(ValueError):
                m.max_zero_error_probability((1,), risk)

    def test_equal_case_totals_differ_and_are_planning_only(self):
        report = m.planning_scenarios()["cluster_zero_error_fixture"]
        self.assertEqual(report["mode"], "ILLUSTRATED_ASSUMPTIONS_NOT_AUTHORIZED")
        independent, equal_groups, skewed = report["scenarios"]
        self.assertEqual([r["case_count"] for r in report["scenarios"]], [72, 72, 72])
        self.assertLess(Q(independent["precision_upper"]), Q(1, 20))
        self.assertGreater(Q(equal_groups["precision_upper"]), Q(independent["precision_upper"]))
        self.assertGreater(Q(skewed["precision_upper"]), Q(equal_groups["precision_upper"]))
        self.assertNotIn("passed", report)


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
