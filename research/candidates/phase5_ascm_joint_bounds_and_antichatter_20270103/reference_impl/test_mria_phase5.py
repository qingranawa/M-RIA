"""Unit tests for M-RIA Phase 5 Candidate Reference Implementation & Diagnostics."""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path
import random
import unittest

from research.candidates.phase5_ascm_joint_bounds_and_antichatter_20270103.reference_impl.mria_phase5_diagnostics import (
    SCHEMA_VERSION,
    run_phase5_readonly_diagnostics,
)
from research.candidates.phase5_ascm_joint_bounds_and_antichatter_20270103.reference_impl.mria_phase5_methods import (
    AnytimeEProcessDriftGate,
    HysteresisDeadbandCUSUMGate,
    chi2_ppf,
    conformal_time_inference,
    estimate_joint_sigma_rho_bounds,
    fit_ridge_ascm,
    fit_sdid,
    fit_simplex_sc_weights,
    norm_ppf,
    student_t_ppf,
)

VECTORS_PATH = Path(__file__).resolve().parent / "test_vectors_v5.json"


class TestMRIAPhase5(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.vectors = json.loads(VECTORS_PATH.read_text(encoding="utf-8"))["vectors"]
        cls.by_id = {v["id"]: v for v in cls.vectors}

    def test_tv5_01_convex_hull_shift_ascm_vs_sdid(self) -> None:
        v = self.by_id["TV5-01"]
        w_sc, _ = fit_simplex_sc_weights(v["y_treated_pre"], v["y_donors_pre"])
        y_sc_post = [
            sum(w_sc[j] * v["y_donors_post"][j][t] for j in range(len(w_sc)))
            for t in range(len(v["y_treated_post"]))
        ]
        tau_sc = sum(v["y_treated_post"][t] - y_sc_post[t] for t in range(len(y_sc_post))) / len(y_sc_post)
        # Simplex SC must fail badly due to +12 convex-hull shift
        self.assertGreater(abs(tau_sc - v["expected"]["true_tau"]), 10.0)

        ascm = fit_ridge_ascm(v["y_treated_pre"], v["y_treated_post"], v["y_donors_pre"], v["y_donors_post"])
        sdid = fit_sdid(v["y_treated_pre"], v["y_treated_post"], v["y_donors_pre"], v["y_donors_post"])
        self.assertTrue(ascm.convex_hull_violated)
        self.assertAlmostEqual(sum(ascm.weights_ascm), 1.0, places=6)
        self.assertAlmostEqual(sum(sdid.unit_weights), 1.0, places=6)
        self.assertAlmostEqual(sum(sdid.time_weights), 1.0, places=6)
        self.assertLessEqual(abs(sdid.tau_hat - v["expected"]["true_tau"]), v["expected"]["sdid_max_abs_err"])
        self.assertLessEqual(abs(ascm.tau_hat - v["expected"]["true_tau"]), v["expected"]["ascm_max_abs_err"])

    def test_tv5_02_small_donor_conformal_time_power(self) -> None:
        rng = random.Random(20270106)
        t0, t1, j_donors = 20, 4, 4
        f = [math.sin(0.3 * t) * 2.0 for t in range(t0 + t1)]
        donors_pre, donors_post = [], []
        for j in range(j_donors):
            full = [0.5 * j + (0.8 + 0.1 * j) * f[t] + rng.gauss(0.0, 0.4) for t in range(t0 + t1)]
            donors_pre.append(full[:t0])
            donors_post.append(full[t0:])
        tr_full = [3.0 + 1.0 * f[t] + rng.gauss(0.0, 0.4) + (4.0 if t >= t0 else 0.0) for t in range(t0 + t1)]
        res = conformal_time_inference(tr_full[:t0], tr_full[t0:], donors_pre, donors_post, alpha=0.05, compute_ci=True)
        self.assertAlmostEqual(res.min_achievable_p, 1.0 / 24.0, places=6)
        self.assertTrue(res.reject_at_005)
        self.assertLess(res.ci_lower, res.ci_upper)

    def test_tv5_03_joint_sigma_rho_bounds_and_heavy_tail_guard(self) -> None:
        rng = random.Random(20270106)
        normal_samples = [[rng.gauss(0.0, 1.0) for _ in range(3)] for _ in range(15)]
        jb = estimate_joint_sigma_rho_bounds(normal_samples, [1.0, 1.0, 1.0], delta=0.10, seed=20270106)
        self.assertGreaterEqual(jb.joint_chi2_fisherz_std, jb.plugin_sigma_fisherz_std)
        self.assertGreaterEqual(jb.heavy_tail_guarded_std, jb.joint_chi2_fisherz_std)

        # Inject extreme heavy-tail outlier
        ht_samples = [list(row) for row in normal_samples]
        ht_samples[0] = [14.0, 14.0, 14.0]
        jb_ht = estimate_joint_sigma_rho_bounds(ht_samples, [1.0, 1.0, 1.0], delta=0.10, seed=20270106)
        self.assertTrue(jb_ht.heavy_tail_triggered)
        self.assertGreater(jb_ht.heavy_tail_guarded_std, jb_ht.joint_chi2_fisherz_std)

    def test_tv5_04_stationary_safe_drift_gates(self) -> None:
        ep = AnytimeEProcessDriftGate(sigma0=2.0, alpha=0.05)
        hc = HysteresisDeadbandCUSUMGate(sigma0=2.0)
        # Small alternating zero-mean noise
        for t in range(40):
            noise = 0.6 if (t % 2 == 0) else -0.6
            o1 = ep.step(50.0, 50.0 + noise)
            o2 = hc.step(50.0, 50.0 + noise)
            self.assertFalse(o1.alert)
            self.assertFalse(o2.alert)
            self.assertEqual(o1.mode, "STATIONARY_SAFE")
            self.assertEqual(o2.mode, "STATIONARY_SAFE")
            self.assertAlmostEqual(o1.pred_point, 50.0, places=9)
            self.assertAlmostEqual(o2.pred_point, 50.0, places=9)

    def test_tv5_05_rapid_oscillation_conservative_wide(self) -> None:
        hc = HysteresisDeadbandCUSUMGate(sigma0=1.5, cooldown=3)
        modes = set()
        for t in range(48):
            drift = 6.0 if ((t // 4) % 2 == 0) else -6.0
            out = hc.step(10.0, 10.0 + drift)
            modes.add(out.mode)
        self.assertIn("CONSERVATIVE_WIDE", modes)

    def test_tv5_06_readonly_adapter_non_mutation(self) -> None:
        payload = {
            "arms": {
                "baseline": {"score": 52.0, "lower": 48.0, "upper": 56.0, "grade": "B"},
                "intervention": {"score": 58.0, "lower": 54.0, "upper": 62.0, "grade": "A"},
            }
        }
        snapshot = copy.deepcopy(payload)
        v1 = self.by_id["TV5-01"]
        rng = random.Random(20270106)
        samples = [[rng.gauss(0.0, 1.0) for _ in range(3)] for _ in range(12)]
        stream = [(50.0, 50.0 + (0.0 if t < 15 else 5.0)) for t in range(30)]
        rep = run_phase5_readonly_diagnostics(
            payload,
            joint_residual_samples=samples,
            module_weights=[1.0, 1.0, 1.0],
            panel_outcomes={
                "y_treated_pre": v1["y_treated_pre"],
                "y_treated_post": v1["y_treated_post"],
                "y_donors_pre": v1["y_donors_pre"],
                "y_donors_post": v1["y_donors_post"],
            },
            drift_stream=stream,
            drift_sigma0=2.0,
            panel_votes=[1, 1, 1],
        )
        self.assertEqual(payload, snapshot)
        self.assertEqual(rep["schema_version"], SCHEMA_VERSION)
        self.assertTrue(rep["candidate_only"])
        self.assertFalse(rep["frozen_baseline_modified"])
        self.assertIsNotNone(rep["joint_sigma_rho_bounds"])
        self.assertIsNotNone(rep["causal_ascm_sdid_conformal"])
        self.assertIsNotNone(rep["antichatter_drift_gate"])
        self.assertIsNotNone(rep["small_panel_idm_guard"])

    def test_quantile_accuracy(self) -> None:
        self.assertAlmostEqual(norm_ppf(0.95), 1.6448536, places=5)
        self.assertAlmostEqual(chi2_ppf(0.05, 10.0), 3.940299, places=4)
        self.assertAlmostEqual(student_t_ppf(0.95, 10.0), 1.812461, places=4)


if __name__ == "__main__":
    unittest.main()
