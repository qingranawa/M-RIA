"""Unit & property tests for M-RIA Candidate v3 reference implementation."""
from __future__ import annotations

import json
import math
import unittest
from pathlib import Path

from research.candidates.phase3_joint_science_20270102.reference_impl.mria_candidate_v3 import (
    CANDIDATE_V3_WEIGHTS,
    bernstein_min_sample_size,
    contract_phi_v2_propagate,
    electre_tri_credibility,
    evaluate_candidate_v3,
    walley_idm_aggregate,
)


class TestMriaCandidateV3(unittest.TestCase):
    def test_exact_weights_sum_to_one(self) -> None:
        self.assertEqual(sum(CANDIDATE_V3_WEIGHTS), 1)

    def test_test_vectors_json(self) -> None:
        vec_path = Path(__file__).resolve().parent / "test_vectors_v3.json"
        data = json.loads(vec_path.read_text(encoding="utf-8"))
        for tv in data["vectors"]:
            res = evaluate_candidate_v3(**tv["input"])
            exp = tv["expected"]
            self.assertEqual(res.decision, exp["decision"], msg=f"Failed {tv['id']}")
            if "veto_triggered" in exp:
                self.assertEqual(res.electre.veto_triggered, exp["veto_triggered"], msg=tv["id"])
            if "panel_decision" in exp:
                self.assertIsNotNone(res.panel)
                assert res.panel is not None
                self.assertEqual(res.panel.decision, exp["panel_decision"], msg=tv["id"])
            if exp.get("expect_identifiability_warning"):
                assert res.panel is not None
                self.assertIsNotNone(res.panel.identifiability_warning, msg=tv["id"])
            if "vif" in exp:
                self.assertAlmostEqual(res.phi_v2.variance_inflation_ratio, exp["vif"], places=5)
            if "mode" in exp:
                self.assertEqual(res.phi_v2.mode, exp["mode"])
            if "min_vif" in exp:
                self.assertGreaterEqual(res.phi_v2.variance_inflation_ratio, exp["min_vif"])

    def test_contract_phi_v2_monotonic_in_rho(self) -> None:
        stds = []
        for rho in (0.0, 0.25, 0.50, 0.85, 1.0):
            r = contract_phi_v2_propagate(
                (75.0, 75.0, 75.0),
                (0.45, 0.30, 0.25),
                (6.0, 6.0, 6.0),
                rho_matrix=[[1.0, rho, rho], [rho, 1.0, rho], [rho, rho, 1.0]],
            )
            stds.append(r.std_corrected)
        for a, b in zip(stds, stds[1:]):
            self.assertLessEqual(a, b)
        # Conservative bound equals exact rho=1.0
        cons = contract_phi_v2_propagate((75.0, 75.0, 75.0), (0.45, 0.30, 0.25), (6.0, 6.0, 6.0), None)
        self.assertAlmostEqual(cons.std_corrected, stds[-1], places=5)

    def test_idm_m3_nonidentifiability_theorem(self) -> None:
        # Theorem: for M=3, s=2, rho_cm >= 0.25 -> m_eff <= 2.0 = s -> p_low <= 0.5 even for 3/3 unanimous
        res = walley_idm_aggregate([1, 1, 1], s=2.0, rho_cm_upper=0.25)
        self.assertEqual(res.decision, "INDETERMINATE")
        self.assertLessEqual(res.p_low, 0.5)
        self.assertIsNotNone(res.identifiability_warning)

    def test_electre_boundary_validation(self) -> None:
        with self.assertRaises(ValueError):
            electre_tri_credibility([4.5, 3.0, 3.0, 3.0, 3.0])
        with self.assertRaises(ValueError):
            electre_tri_credibility([3.0, 3.0, 3.0, 3.0, 3.0], q=0.8, p=0.5, v=1.5)

    def test_bernstein_bound_matches_exp01(self) -> None:
        n_req = bernstein_min_sample_size(eps=0.05, delta=0.05, variance=0.0144)
        self.assertEqual(n_req, 92)


if __name__ == "__main__":
    unittest.main()
