"""Unit tests for P2b Micro-Organization Ex-Ante / Ex-Post Calibration Toolkit."""
from __future__ import annotations

import unittest

from .micro_org_calibration import (
    CalibrationRecord,
    clopper_pearson_upper_under_detection,
    evaluate_calibration_records,
    exact_one_sample_binomial_mde,
    run_calibration_toolkit,
    winkler_score,
)


class TestMicroOrgCalibration(unittest.TestCase):
    def test_zero_reports_fallacy_guard(self) -> None:
        # N=50, k=0, q_det=0.25, alpha=0.05 -> p_obs_upper = 1 - 0.05^(1/50) ≈ 0.058155 -> p_true_upper ≈ 23.26%
        r50 = clopper_pearson_upper_under_detection(k=0, n=50, q_det=0.25, alpha=0.05)
        self.assertAlmostEqual(r50["p_true_upper_pct"], 23.26, places=1)
        self.assertFalse(r50["known_l0_allowed"])
        self.assertEqual(r50["recommended_ricm_state"], "BOUNDED_OR_UNKNOWN_DO_NOT_ENCODE_KNOWN_L0")

        # N=20, k=0, q_det=0.25 -> ~55.64%
        r20 = clopper_pearson_upper_under_detection(k=0, n=20, q_det=0.25, alpha=0.05)
        self.assertAlmostEqual(r20["p_true_upper_pct"], 55.64, places=1)
        self.assertFalse(r20["known_l0_allowed"])

    def test_nonzero_k_clopper_pearson_monotone(self) -> None:
        r0 = clopper_pearson_upper_under_detection(k=0, n=50, q_det=1.0)
        r1 = clopper_pearson_upper_under_detection(k=1, n=50, q_det=1.0)
        r2 = clopper_pearson_upper_under_detection(k=2, n=50, q_det=1.0)
        self.assertLess(r0["p_obs_upper"], r1["p_obs_upper"])
        self.assertLess(r1["p_obs_upper"], r2["p_obs_upper"])

    def test_small_n_mde_decreases_with_n(self) -> None:
        m50 = exact_one_sample_binomial_mde(n=50, p0=0.05, alpha=0.05, target_power=0.80)
        m200 = exact_one_sample_binomial_mde(n=200, p0=0.05, alpha=0.05, target_power=0.80)
        m1000 = exact_one_sample_binomial_mde(n=1000, p0=0.05, alpha=0.05, target_power=0.80)
        self.assertTrue(m50["feasible"])
        self.assertGreater(m50["mde_pp"], 10.0)
        self.assertGreater(m50["mde_pp"], m200["mde_pp"])
        self.assertGreater(m200["mde_pp"], m1000["mde_pp"])

    def test_winkler_proper_scoring_and_calibration(self) -> None:
        # Exact inside interval = width; outside adds (2/alpha)*miss
        self.assertAlmostEqual(winkler_score(0.2, 0.5, 0.3, alpha=0.20), 0.3, places=6)
        self.assertAlmostEqual(winkler_score(0.2, 0.5, 0.6, alpha=0.20), 0.3 + 10.0 * 0.1, places=6)

        recs = [
            CalibrationRecord("CMP-1", "v0.1", 0.2, 0.5, 0.3),
            CalibrationRecord("CMP-2", "v0.1", 0.2, 0.5, 0.4),
        ]
        ev = evaluate_calibration_records(recs, alpha=0.20)
        self.assertEqual(ev["empirical_coverage_pct"], 100.0)

    def test_toolkit_calibrated_beats_overconfident_and_naive(self) -> None:
        res = run_calibration_toolkit(n_sim=2000, seed=20270102)
        w = res["winkler_calibration_comparison"]
        self.assertLess(
            w["calibrated_bounded"]["mean_winkler_score"],
            w["overconfident_narrow"]["mean_winkler_score"],
        )
        self.assertLess(
            w["calibrated_bounded"]["mean_winkler_score"],
            w["uninformative_full_interval"]["mean_winkler_score"],
        )


if __name__ == "__main__":
    unittest.main()
