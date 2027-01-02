"""Unit & Counterexample Test Suite for M-RIA Candidate Specification v2."""
from __future__ import annotations

from fractions import Fraction
import json
from pathlib import Path
import sys
import unittest
import numpy as np

PKG_ROOT = Path(__file__).resolve().parents[1]
if str(PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(PKG_ROOT))

from reference_impl.mria_candidate_v2 import (
    IndicatorInput,
    IRI5_DECONCENTRATED_WEIGHTS,
    evaluate_irrm_exact,
    evaluate_irrm_veto_hybrid,
    evaluate_choquet_2additive,
    evaluate_electre_veto,
    aggregate_reviewers_veto_aware,
    fit_dawid_skene,
    kemeny_young_aggregate,
    compute_pbox_bounds,
    compute_detection_adjusted_upper_bound,
)

REF_DIR = Path(__file__).resolve().parent


def _parse_inputs(raw: dict) -> dict[str, IndicatorInput]:
    return {
        k: IndicatorInput(v[0], Fraction(v[1]), Fraction(v[2]))
        for k, v in raw.items()
    }


class TestMriaCandidateV2(unittest.TestCase):
    def test_deconcentrated_weights_sum_to_one(self) -> None:
        self.assertEqual(sum(IRI5_DECONCENTRATED_WEIGHTS.values(), Fraction(0, 1)), Fraction(1, 1))

    def test_standard_vectors(self) -> None:
        data = json.loads((REF_DIR / "standard_test_vectors.json").read_text(encoding="utf-8"))
        for vec in data["vectors"]:
            with self.subTest(vec=vec["id"]):
                inp = _parse_inputs(vec["inputs"])
                res_exact = evaluate_irrm_exact(
                    inp,
                    mode=vec["mode"],
                    hard_gates=vec["hard_gates"],
                    use_deconcentrated=vec["use_deconcentrated"],
                )
                res_v2 = evaluate_irrm_veto_hybrid(
                    inp,
                    mode=vec["mode"],
                    hard_gates=vec["hard_gates"],
                    use_deconcentrated=vec["use_deconcentrated"],
                )
                exp = vec["expected"]
                self.assertEqual(res_exact["lo"], Fraction(exp["lo"]))
                self.assertEqual(res_exact["hi"], Fraction(exp["hi"]))
                self.assertEqual(res_exact["gate_I"], exp["gate_I"])
                self.assertEqual(res_exact["G1"], exp["G1"])
                if "k03_forced" in exp:
                    self.assertEqual(res_exact["k03_forced"], exp["k03_forced"])
                self.assertEqual(res_v2["decision_v2"], exp["decision_v2"])

    def test_counterexample_vectors(self) -> None:
        data = json.loads((REF_DIR / "counterexample_vectors.json").read_text(encoding="utf-8"))
        ces = {c["id"]: c for c in data["counterexamples"]}

        # CE-ADV02
        c2 = ces["CE-ADV02-SINGLE-HARM-OFFSET"]
        inp2 = _parse_inputs(c2["inputs"])
        self.assertEqual(evaluate_irrm_exact(inp2)["G1"], c2["expected_frozen_g1"])
        v2 = evaluate_irrm_veto_hybrid(inp2)
        self.assertEqual(v2["decision_v2"], c2["expected_v2_decision"])
        self.assertEqual(v2["veto_triggered"], c2["expected_veto_triggered"])

        # CE-ADV04
        c4 = ces["CE-ADV04-POLARIZED-REVIEWERS"]
        pol = [(Fraction(a), Fraction(b)) for a, b in c4["polarized"]]
        con = [(Fraction(a), Fraction(b)) for a, b in c4["consensus"]]
        self.assertEqual(aggregate_reviewers_veto_aware(pol)["status"], c4["expected_polarized_status"])
        self.assertEqual(aggregate_reviewers_veto_aware(con)["status"], c4["expected_consensus_status"])

        # CE-ADV05
        c5 = ces["CE-ADV05-ZERO-COMPLAINT-FALLACY"]
        ub = compute_detection_adjusted_upper_bound(c5["n_members"], c5["q_det"], alpha=c5["alpha"])
        self.assertGreater(ub, c5["min_upper_bound"])

    def test_choquet_penalizes_imbalance(self) -> None:
        w = {"a": 0.5, "b": 0.5}
        bal = evaluate_choquet_2additive({"a": 2.0, "b": 2.0}, w, gamma=1.5)
        imb = evaluate_choquet_2additive({"a": 0.0, "b": 4.0}, w, gamma=1.5)
        self.assertAlmostEqual(bal, 50.0, places=6)
        self.assertLess(imb, bal)

    def test_electre_veto_blocks_severe_discordance(self) -> None:
        w = {"a": 0.5, "b": 0.5}
        res = evaluate_electre_veto({"a": 4.0, "b": 0.0}, {"a": 3.0, "b": 3.0}, w, v_veto=2.0)
        self.assertEqual(res["max_discordance"], 1.0)
        self.assertEqual(res["credibility"], 0.0)

    def test_kemeny_young_condorcet_consistency(self) -> None:
        # 3 voters: 0>1>2, 0>1>2, 1>2>0 -> Condorcet winner is 0
        perm, dist = kemeny_young_aggregate([[0, 1, 2], [0, 1, 2], [1, 2, 0]])
        self.assertEqual(perm, (0, 1, 2))
        self.assertEqual(dist, 2)

    def test_dawid_skene_recovers_expert_reliability(self) -> None:
        rng = np.random.default_rng(42)
        y = rng.binomial(1, 0.5, size=200)
        R = np.column_stack([
            y,  # perfect expert
            np.where(rng.random(200) > 0.9, 1 - y, y),
            rng.binomial(1, 0.5, size=200),  # pure noise
        ])
        ds = fit_dawid_skene(R, n_classes=2)
        self.assertGreater(ds["reviewer_reliability"][0], 0.90)
        self.assertLess(ds["reviewer_reliability"][2], 0.65)

    def test_pbox_bounds_within_deterministic_envelope(self) -> None:
        intervals = {"a": (1.0, 3.0), "b": (0.0, 4.0)}
        w = {"a": 0.5, "b": 0.5}
        res = compute_pbox_bounds(intervals, w, n_mc=1000)
        self.assertLessEqual(res["det_lo"], res["beta22_p05"])
        self.assertLessEqual(res["beta22_p95"], res["det_hi"])


if __name__ == "__main__":
    unittest.main()
