"""Unit & counterexample tests for M-RIA Phase 4 candidate implementations.

Pure Python 3.11+ stdlib only. Verifies:
1. Simplex projection, Synthetic Control fit, exact Fisher randomization p-value
   resolution floor (J=4 => p_min=0.20), convex-hull violation detection, and
   Rosenbaum (2002) sensitivity bounds.
2. Small-sample Sigma confidence bounds (Ledoit-Wolf shrinkage, Fisher-z UCB,
   Bootstrap UCB, Cauchy-Schwarz fallback when N < 15 or heavy-tailed kurtosis).
3. Online CUSUM/Page-Hinkley drift detection + Winkler/Brier scoring rules.
4. Non-destructive read-only CORE/ENG diagnostic adapter (verifying zero mutation
   of input dicts and compatibility with frozen RP-004 result.json schema).
5. Byte-exact SHA-256 verification of EXPERIMENT_MANIFEST.json.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import random
import unittest
from pathlib import Path

from research.candidates.phase4_causal_and_recalibration_20270102.reference_impl.mria_phase4_causal import (
    OnlineDriftRecalibrator,
    brier_score,
    estimate_sigma_confidence_bounds,
    fisher_sharp_null_test,
    fit_synthetic_control,
    ledoit_wolf_shrinkage_cov,
    project_simplex,
    rosenbaum_sensitivity_bounds,
    synthetic_control_permutation_test,
    winkler_interval_score,
)
from research.candidates.phase4_causal_and_recalibration_20270102.reference_impl.mria_phase4_diagnostics import (
    SCHEMA_VERSION,
    build_readonly_diagnostic_report,
)

PHASE4_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = PHASE4_DIR.parents[2]
VECTORS = json.loads((Path(__file__).resolve().parent / "test_vectors_v4.json").read_text(encoding="utf-8"))


class TestPhase4Causal(unittest.TestCase):
    def test_project_simplex(self) -> None:
        v = VECTORS["vectors"]["simplex_projection"]["input"]
        w = project_simplex(v)
        self.assertAlmostEqual(sum(w), 1.0, places=9)
        self.assertTrue(all(x >= 0.0 for x in w))
        self.assertEqual(w[1], 0.0)

    def test_sc_exact_recovery_noiseless(self) -> None:
        # Treated is exact 0.6*d0 + 0.4*d1 in pre-period, plus tau=+3.0 in post-period
        d0 = [10.0 + 0.5 * t for t in range(15)]
        d1 = [4.0 + 1.2 * t for t in range(15)]
        d2 = [20.0 - 0.3 * t for t in range(15)]
        treated = [0.6 * d0[t] + 0.4 * d1[t] + (3.0 if t >= 10 else 0.0) for t in range(15)]
        fit = fit_synthetic_control(treated, [d0, d1, d2], t0=10, l2_reg=1e-8, max_iter=1500)
        self.assertFalse(fit.convex_hull_violated)
        self.assertLess(fit.pre_rmspe, 1e-2)
        self.assertAlmostEqual(fit.att_post, 3.0, places=2)

    def test_sc_insufficient_donor_resolution_floor(self) -> None:
        rng = random.Random(20270105)
        panel = [[10.0 + 0.2 * t + rng.gauss(0.0, 0.3) for t in range(12)] for _ in range(5)]
        for t in range(8, 12):
            panel[0][t] += 5.0
        res = synthetic_control_permutation_test(panel, t0=8, treated_idx=0)
        self.assertAlmostEqual(res.min_achievable_p_value, 0.2, places=9)
        self.assertFalse(res.donor_pool_sufficient_at_005)
        self.assertGreaterEqual(res.p_value_rmspe_ratio, 0.2)
        self.assertIsNotNone(res.warning)
        self.assertIn("INSUFFICIENT_DONOR_POOL", res.warning or "")

    def test_sc_convex_hull_violation_counterexample(self) -> None:
        donors = [[5.0 + 0.1 * t for t in range(12)], [8.0 + 0.1 * t for t in range(12)]]
        treated = [25.0 + 0.1 * t for t in range(12)]
        fit = fit_synthetic_control(treated, donors, t0=8)
        self.assertTrue(fit.convex_hull_violated)
        self.assertGreater(fit.pre_rmspe, 10.0)

    def test_fisher_sharp_null_and_rosenbaum(self) -> None:
        obs, pval = fisher_sharp_null_test([10.0, 11.0, 12.0, 13.0, 14.0], [1.0, 2.0, 3.0, 4.0, 5.0], n_perm=500, seed=20270105)
        self.assertAlmostEqual(obs, 9.0, places=6)
        self.assertLess(pval, 0.02)

        diffs = VECTORS["vectors"]["rosenbaum_sensitivity"]["paired_diffs"]
        rb = rosenbaum_sensitivity_bounds(diffs, gamma=1.5)
        self.assertLess(rb.p_upper, 0.05)
        self.assertGreater(rb.critical_gamma_005, 1.5)


class TestPhase4SigmaAndDrift(unittest.TestCase):
    def test_sigma_fallback_on_small_n_and_tightening_on_n24(self) -> None:
        rng = random.Random(20270105)
        weights = (0.4, 0.3, 0.3)
        sigmas = (4.0, 4.0, 4.0)
        obs10 = [[rng.gauss(0.0, 4.0) for _ in range(3)] for _ in range(10)]
        res10 = estimate_sigma_confidence_bounds(obs10, weights=weights, known_sigmas=sigmas)
        self.assertEqual(res10.recommended_mode, "conservative_cauchy_schwarz_fallback")
        self.assertAlmostEqual(res10.recommended_std, 4.0, places=6)

        obs24 = [[rng.gauss(0.0, 4.0) for _ in range(3)] for _ in range(24)]
        res24 = estimate_sigma_confidence_bounds(obs24, weights=weights, known_sigmas=sigmas)
        self.assertEqual(res24.recommended_mode, "fisher_z_ucb_tightened")
        self.assertLess(res24.recommended_std, res24.std_cauchy_schwarz)

        lw_mat, delta = ledoit_wolf_shrinkage_cov(obs24)
        self.assertEqual(len(lw_mat), 3)
        self.assertTrue(0.0 <= delta <= 1.0)

    def test_online_drift_detection_and_scoring_rules(self) -> None:
        self.assertAlmostEqual(brier_score([0.8, 0.2], [1, 0]), 0.04, places=9)
        w_inside = winkler_interval_score([40.0], [60.0], [50.0], alpha=0.10)
        w_outside = winkler_interval_score([40.0], [60.0], [65.0], alpha=0.10)
        self.assertAlmostEqual(w_inside, 20.0, places=9)
        self.assertAlmostEqual(w_outside, 120.0, places=9)

        recal = OnlineDriftRecalibrator(baseline_sigma=5.0, allowance_k=0.5, threshold_h=4.0)
        for t in range(1, 30):
            realized = 60.0 + (12.0 if t >= 15 else 0.0)
            recal.update(60.0, realized)
        self.assertTrue(len(recal.alert_steps) >= 1)
        self.assertGreaterEqual(recal.alert_steps[0], 15)
        self.assertGreater(recal.bias_offset, 5.0)


class TestPhase4ReadonlyAdapterAndManifest(unittest.TestCase):
    def test_readonly_adapter_non_destructive_and_rp004_compatible(self) -> None:
        # Load actual frozen RP-004 result.json read-only if present, else synthetic mock
        rp004_result = REPO_ROOT / "research" / "IRRM" / "proposals" / "RP-004" / "v0.3" / "example_output" / "result.json"
        if rp004_result.is_file():
            payload = json.loads(rp004_result.read_text(encoding="utf-8"))
        else:
            payload = {
                "format": "IRRM-FROZEN-EXPLANATION/1",
                "arms": {
                    "A": {"bounds": [0.42, 0.68], "G1": "INDETERMINATE"},
                    "B": {"bounds": [0.45, 0.65], "G1": "INDETERMINATE"},
                },
                "provenance": {"reference": "RP-004 v0.3"},
            }
        before = copy.deepcopy(payload)
        rng = random.Random(20270105)
        hist = [[rng.gauss(0.0, 4.0) for _ in range(3)] for _ in range(20)]
        panel = [[10.0 + 0.2 * t + rng.gauss(0.0, 0.5) for t in range(12)] for _ in range(20)]
        for t in range(8, 12):
            panel[0][t] += 3.0
        stream = [(60.0, 60.0 + (12.0 if t >= 10 else 0.0)) for t in range(18)]

        report = build_readonly_diagnostic_report(
            payload,
            paired_error_history=hist,
            panel_pass_votes=3,
            panel_total_reviewers=3,
            ex_post_panel=panel,
            ex_post_t0=8,
            drift_stream=stream,
        )
        # Strict non-mutation check
        self.assertEqual(payload, before)
        self.assertEqual(report["schema_version"], SCHEMA_VERSION)
        self.assertTrue(report["candidate_only"])
        self.assertFalse(report["formal_acceptance"])
        self.assertFalse(report["modifies_frozen_baseline"])
        # Walley IDM M=3 must emit NON_IDENTIFIABLE_SMALL_PANEL warning
        idm_diag = report["diagnostics"]["walley_idm_panel"]
        self.assertEqual(idm_diag["decision"], "INDETERMINATE")
        self.assertIn("NON_IDENTIFIABLE", idm_diag["identifiability_warning"] or "")
        # Online drift gate must detect the +12 shift
        self.assertGreaterEqual(report["diagnostics"]["online_drift_gate"]["alert_count"], 1)

    def test_experiment_manifest_sha256_integrity(self) -> None:
        exp_dir = PHASE4_DIR / "experiments"
        manifest = json.loads((exp_dir / "EXPERIMENT_MANIFEST.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["seed"], 20270105)
        self.assertTrue(manifest["python_stdlib_only"])
        for rel_path, meta in manifest["artifacts"].items():
            full = exp_dir / rel_path
            self.assertTrue(full.is_file(), f"Missing artifact {rel_path}")
            digest = hashlib.sha256(full.read_bytes()).hexdigest()
            self.assertEqual(digest, meta["sha256"], f"SHA-256 mismatch for {rel_path}")


if __name__ == "__main__":
    unittest.main()
