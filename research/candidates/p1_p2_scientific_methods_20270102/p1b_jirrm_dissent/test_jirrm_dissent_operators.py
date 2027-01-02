"""Unit tests for P1b JIRRM Minority-Dissent Protection & Composite Reliability."""
from __future__ import annotations

import unittest
from fractions import Fraction

from .jirrm_dissent_operators import (
    ReviewerAssessment,
    aggregate_choquet_interval,
    aggregate_equal_weight,
    aggregate_minority_alert_veto,
    composite_reliability_suite,
    correlated_reviewer_tail_bound,
    gwet_ac1,
    krippendorff_alpha,
    run_dissent_benchmark,
)


class TestJirrmDissentOperators(unittest.TestCase):
    def test_lone_whistleblower_dilution_vs_protection(self) -> None:
        # 1 whistleblower sees severe defect [30, 38], 6 others give [80, 84]
        panel = [ReviewerAssessment("R1", Fraction(30), Fraction(38), dissent_flag=True)] + [
            ReviewerAssessment(f"R{i}", Fraction(80), Fraction(84)) for i in range(2, 8)
        ]
        eq = aggregate_equal_weight(panel)
        veto = aggregate_minority_alert_veto(panel)
        choq = aggregate_choquet_interval(panel)

        # Equal weight gets diluted: (30 + 6*80)/7 = 510/7 = 72.857 >= 70 -> falsely approves!
        self.assertEqual(eq["lo"], Fraction(510, 7))
        self.assertTrue(eq["approved"])

        # Minority-Alert Veto blocks silent approval
        self.assertTrue(veto["veto_triggered"])
        self.assertFalse(veto["approved"])
        self.assertEqual(veto["whistleblowers"], ["R1"])

        # Choquet pessimistic capacity weights R1 heavily: (7/7)^2 - (6/7)^2 = 13/49
        self.assertLess(choq["lo"], Fraction(70))
        self.assertFalse(choq["approved"])

    def test_consensus_passes_all_operators(self) -> None:
        panel = [ReviewerAssessment(f"R{i}", Fraction(78), Fraction(82)) for i in range(1, 6)]
        self.assertTrue(aggregate_equal_weight(panel)["approved"])
        self.assertTrue(aggregate_minority_alert_veto(panel)["approved"])
        self.assertTrue(aggregate_choquet_interval(panel)["approved"])

    def test_composite_reliability_high_prevalence_paradox(self) -> None:
        mat = [
            [3] * 18 + [2, 3],
            [3] * 18 + [3, 2],
            [3] * 19 + [3],
        ]
        res = composite_reliability_suite(mat)
        # Krippendorff alpha drops near/below 0 under high prevalence, while Gwet AC1 stays high
        self.assertLess(res["krippendorff_alpha_interval"], 0.1)
        self.assertGreater(res["gwet_ac1"], 0.75)
        self.assertEqual(res["rho_u"], 0.0)

    def test_missingness_handled_in_alpha_and_ac1(self) -> None:
        mat = [
            [1, 2, 3, None, 4],
            [1, 2, 3, 4, None],
            [1, 2, None, 4, 4],
        ]
        res = composite_reliability_suite(mat)
        self.assertAlmostEqual(res["krippendorff_alpha_interval"], 1.0, places=6)
        self.assertAlmostEqual(res["krippendorff_alpha_ordinal"], 1.0, places=6)
        self.assertAlmostEqual(res["gwet_ac1"], 1.0, places=6)
        self.assertAlmostEqual(res["rho_u"], 3 / 15, places=6)

    def test_correlated_reviewer_tail_bound_matches_a1(self) -> None:
        # n=5, k=3, p=0.10, rho=0.50 -> i.i.d. = 0.00856, A1 = 5*0.1/3 = 1/6
        tb = correlated_reviewer_tail_bound(n=5, k=3, p=0.10, rho=0.50)
        self.assertAlmostEqual(tb["p_iid"], 0.00856, places=5)
        self.assertAlmostEqual(tb["p_a1_sharp_bound"], 1 / 6, places=6)
        self.assertGreater(tb["bb_inflation_vs_iid"], 9.0)
        self.assertLessEqual(tb["p_betabinom"], tb["p_a1_sharp_bound"])

    def test_benchmark_deterministic(self) -> None:
        b = run_dissent_benchmark(n_trials=300, seed=20270102)
        wb_rows = [r for r in b["benchmark_rows"] if r["regime"] == "lone_whistleblower"]
        for r in wb_rows:
            self.assertEqual(r["minority_veto_approval_pct"], 0.0)
            self.assertLess(r["choquet_approval_pct"], r["equal_weight_approval_pct"])


if __name__ == "__main__":
    unittest.main()
