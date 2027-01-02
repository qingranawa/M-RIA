"""Unit tests for M-RIA Phase 6 Candidate Methods, Diagnostics Adapter & Experiment Manifest.

Pure Python 3.11+ stdlib unittest. Zero edits to frozen baseline files.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
from pathlib import Path
import random
import unittest

from research.candidates.phase5_ascm_joint_bounds_and_antichatter_20270103.reference_impl.mria_phase5_methods import (
    estimate_joint_sigma_rho_bounds,
    fit_sdid,
)
from research.candidates.phase6_robust_conformal_edetector_20270103.reference_impl.mria_phase6_diagnostics import (
    SCHEMA_VERSION,
    run_phase6_readonly_diagnostics,
)
from research.candidates.phase6_robust_conformal_edetector_20270103.reference_impl.mria_phase6_methods import (
    ResettableEDetectorGate,
    estimate_tightened_joint_bounds,
    fit_donut_sdid_conformal,
    fit_huber_irls_sdid,
    fit_prewhitened_moving_block_conformal,
)

BASE_DIR = Path(__file__).resolve().parents[1]


def _make_clean_panel(seed: int, t0: int = 20, t1: int = 4, tau: float = 2.5, anti_shock: float = 0.0, outlier: float = 0.0):
    rng = random.Random(seed)
    j_donors = 8
    tot = t0 + t1
    f1 = [math.sin(0.3 * t) * 2.0 + 0.1 * t for t in range(tot)]
    donors_full = []
    for _ in range(j_donors):
        lam = rng.uniform(0.7, 1.3)
        a = rng.uniform(-1.0, 1.0)
        donors_full.append([a + lam * f1[t] + rng.gauss(0.0, 0.3) for t in range(tot)])
    tr_full = [0.5 + 1.0 * f1[t] + rng.gauss(0.0, 0.3) for t in range(tot)]
    if anti_shock != 0.0:
        tr_full[t0 - 2] += anti_shock
        tr_full[t0 - 1] += anti_shock
    if outlier != 0.0:
        tr_full[t0 // 2] += outlier
    for t in range(t0, tot):
        tr_full[t] += tau
    return (
        tr_full[:t0],
        tr_full[t0:],
        [r[:t0] for r in donors_full],
        [r[t0:] for r in donors_full],
    )


class TestMRIAPhase6(unittest.TestCase):
    def test_tv6_01_prewhitened_resolution_gate(self) -> None:
        tr_pre_s, tr_post_s, d_pre_s, d_post_s = _make_clean_panel(20270107, t0=14, t1=4, tau=0.0)
        res_s = fit_prewhitened_moving_block_conformal(tr_pre_s, tr_post_s, d_pre_s, d_post_s)
        self.assertFalse(res_s.resolution_feasible)
        self.assertGreater(res_s.min_achievable_p, 0.05)

        tr_pre_l, tr_post_l, d_pre_l, d_post_l = _make_clean_panel(20270107, t0=20, t1=4, tau=0.0)
        res_l = fit_prewhitened_moving_block_conformal(tr_pre_l, tr_post_l, d_pre_l, d_post_l)
        self.assertTrue(res_l.resolution_feasible)
        self.assertLessEqual(res_l.min_achievable_p, 0.05)

    def test_tv6_02_donut_anticipation_detection(self) -> None:
        tr_pre, tr_post, d_pre, d_post = _make_clean_panel(20270108, t0=20, t1=4, tau=2.5, anti_shock=4.0)
        res = fit_donut_sdid_conformal(tr_pre, tr_post, d_pre, d_post, donut_length=2)
        self.assertTrue(res.anticipation_detected)
        self.assertGreater(res.anticipation_z_score, 2.5)
        self.assertAlmostEqual(res.tau_hat, 2.5, delta=1.0)

    def test_tv6_03_huber_irls_sdid_outlier_robustness(self) -> None:
        tr_pre, tr_post, d_pre, d_post = _make_clean_panel(20270109, t0=20, t1=4, tau=2.0, outlier=30.0)
        hb = fit_huber_irls_sdid(tr_pre, tr_post, d_pre, d_post)
        sdid = fit_sdid(tr_pre, tr_post, d_pre, d_post)
        self.assertLess(abs(hb.tau_hat - 2.0), abs(sdid.tau_hat - 2.0) + 0.5)
        self.assertLess(abs(hb.tau_hat - 2.0), 1.0)
        self.assertAlmostEqual(sum(hb.unit_weights), 1.0, places=6)

    def test_tv6_04_tightened_joint_bounds_heavy_tail(self) -> None:
        rng = random.Random(20270110)
        samples = []
        for _ in range(20):
            chi2_3 = sum(rng.gauss(0.0, 1.0) ** 2 for _ in range(3))
            sc = math.sqrt(1.0 / max(chi2_3, 1e-8))
            z = [rng.gauss(0.0, 1.0) * sc for _ in range(3)]
            samples.append(z)
        weights = [1.0, 1.0, 1.0]
        p5 = estimate_joint_sigma_rho_bounds(samples, weights, delta=0.10, n_boot=100, seed=20270107)
        p6 = estimate_tightened_joint_bounds(samples, weights, delta=0.10, n_boot=140, seed=20270107)
        self.assertGreater(p6.catoni_winsor_boot_std, 0.0)
        self.assertGreater(p6.bca_subsampling_std, 0.0)
        self.assertLess(p6.catoni_winsor_boot_std, p5.heavy_tail_guarded_std)
        self.assertLess(p6.bca_subsampling_std, p5.heavy_tail_guarded_std)

    def test_tv6_05_resettable_edetector_late_break(self) -> None:
        rng = random.Random(20270111)
        gate = ResettableEDetectorGate(sigma0=2.0, variant="page_cusum", threshold=85.0)
        for _ in range(30):
            st = gate.update(50.0, 50.0 + rng.gauss(0.0, 0.5))
            self.assertGreaterEqual(st.detector_stat, 0.0)
        detected_delay = None
        for d in range(1, 10):
            st = gate.update(50.0, 55.0 + rng.gauss(0.0, 0.5))
            if st.alarm and detected_delay is None:
                detected_delay = d
        self.assertIsNotNone(detected_delay)
        self.assertLessEqual(detected_delay, 5)

    def test_tv6_06_readonly_diagnostics_zero_mutation(self) -> None:
        payload = {
            "schema": "IRRM-FROZEN-EXPLANATION/1",
            "arms": {
                "baseline": {"score": 52.0, "lower": 48.0, "upper": 56.0, "grade": "B"},
                "intervention": {"score": 58.0, "lower": 54.0, "upper": 62.0, "grade": "A"},
            },
        }
        snapshot = copy.deepcopy(payload)
        tr_pre, tr_post, d_pre, d_post = _make_clean_panel(20270112, t0=20, t1=4, tau=2.0)
        rng = random.Random(20270112)
        joint_samples = [[rng.gauss(0.0, 1.0) for _ in range(3)] for _ in range(15)]
        stream = [(50.0, 50.0 + (4.0 if t >= 8 else 0.0)) for t in range(12)]
        out = run_phase6_readonly_diagnostics(
            payload,
            joint_residual_samples=joint_samples,
            module_weights=[1.0, 1.0, 1.0],
            panel_outcomes={
                "treated_pre": tr_pre,
                "treated_post": tr_post,
                "donors_pre": d_pre,
                "donors_post": d_post,
            },
            drift_stream=stream,
            panel_votes=[1, 1, 0],
        )
        self.assertEqual(payload, snapshot)
        self.assertEqual(out["schema"], SCHEMA_VERSION)
        self.assertTrue(out["candidate_only"])
        self.assertFalse(out["frozen_baseline_modified"])
        self.assertIn("tightened_joint_bounds", out["diagnostics"])
        self.assertIn("robust_causal_suite", out["diagnostics"])
        self.assertIn("resettable_edetector_gate", out["diagnostics"])
        self.assertIn("small_panel_idm_guard", out["diagnostics"])

    def test_tv6_07_experiment_manifest_integrity(self) -> None:
        exp_dir = BASE_DIR / "experiments"
        manifest_path = exp_dir / "EXPERIMENT_MANIFEST.json"
        self.assertTrue(manifest_path.is_file())
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["seed"], 20270107)
        self.assertTrue(manifest["stdlib_only"])
        artifacts = manifest["artifacts"]
        self.assertEqual(len(artifacts), 6)
        for rel, meta in artifacts.items():
            p = exp_dir / rel
            self.assertTrue(p.is_file(), f"Missing artifact: {rel}")
            raw = p.read_bytes()
            self.assertEqual(len(raw), meta["bytes"])
            self.assertEqual(hashlib.sha256(raw).hexdigest(), meta["sha256"])


if __name__ == "__main__":
    unittest.main()
