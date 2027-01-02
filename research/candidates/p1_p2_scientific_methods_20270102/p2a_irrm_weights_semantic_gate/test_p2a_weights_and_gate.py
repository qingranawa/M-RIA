"""Unit tests for P2a IRRM Weight De-Concentration Pareto Study & Semantic Evidence Gate."""
from __future__ import annotations

import unittest
from fractions import Fraction

from .irrm_weight_pareto import (
    IRI5_CANDIDATES,
    IRI5_GROUP_MEMBERS,
    IRI7_CANDIDATES,
    IRI7_GROUP_MEMBERS,
    exact_concentration_metrics,
    expand_indicator_weights,
    run_pareto_study,
)
from .semantic_evidence_gate import (
    audit_round4_mislinks,
    validate_case_semantic_binding,
)


class TestP2aWeightsAndSemanticGate(unittest.TestCase):
    def test_frozen_baseline_exact_hhi_matches_theory(self) -> None:
        iw5 = expand_indicator_weights(IRI5_CANDIDATES["frozen_baseline_ref"], IRI5_GROUP_MEMBERS)
        m5 = exact_concentration_metrics(iw5)
        self.assertEqual(m5["hhi_exact"], "157/1024")
        self.assertAlmostEqual(m5["p01_var_share_pct"], 63.69, places=2)

        iw7 = expand_indicator_weights(IRI7_CANDIDATES["frozen_baseline_ref"], IRI7_GROUP_MEMBERS)
        m7 = exact_concentration_metrics(iw7)
        self.assertEqual(m7["hhi_exact"], "167/1600")
        self.assertAlmostEqual(m7["p01_var_share_pct"], 59.88, places=2)

    def test_all_candidates_sum_to_one_and_deconcentrate_p01(self) -> None:
        study = run_pareto_study(n_sobol_base=256, n_flip_samples=2000, seed=20270102)
        self.assertFalse(study["frozen_baseline_modified"])
        for model in ("IRI5", "IRI7"):
            rows = study["results"][model]
            base = next(r for r in rows if r["candidate_id"] == "frozen_baseline_ref")
            for r in rows:
                if r["candidate_id"] != "frozen_baseline_ref":
                    self.assertEqual(r["governance_label"], "uncalibrated_preregistration_candidate_only")
                    self.assertLess(r["p01_var_share_pct"], base["p01_var_share_pct"])
                    self.assertGreater(r["n_eff"], base["n_eff"])

    def test_round4_19_of_19_mislinks_caught_and_zero_false_rejections(self) -> None:
        audit = audit_round4_mislinks()
        self.assertEqual(audit["round4_mislinks_total"], 19)
        self.assertEqual(audit["round4_mislinks_caught"], 19)
        self.assertEqual(audit["round4_catch_rate_pct"], 100.0)
        self.assertEqual(audit["valid_baselines_total"], 13)
        self.assertEqual(audit["valid_baselines_false_rejections"], 0)

    def test_semantic_rules_sem01_to_sem04_explicit_cases(self) -> None:
        # Valid synthetic mini-case
        valid_case = {
            "cutoff_at": "2026-06-01T00:00:00Z",
            "baseline_version": "v0.4-cand",
            "facts": {
                "population": {
                    "status": "KNOWN", "value": 80, "at": "2026-05-10T00:00:00Z",
                    "unit": "persons", "evidence": ["EV-pop"],
                },
                "exposure": {
                    "status": "KNOWN", "value": "1/2", "at": "2026-05-10T00:00:00Z",
                    "unit": "ratio", "evidence": ["EV-exp"],
                },
            },
        }
        valid_docs = {
            "EV-pop": {
                "fact_id": "population", "value": 80, "unit": "persons",
                "fixed_at": "2026-05-01T00:00:00Z", "baseline_version": "v0.4-cand",
            },
            "EV-exp": {
                "fact_id": "exposure", "value": "1/2", "unit": "ratio",
                "fixed_at": "2026-05-01T00:00:00Z", "baseline_version": "v0.4-cand",
            },
        }
        self.assertTrue(validate_case_semantic_binding(valid_case, valid_docs)["passed"])

        # SEM-02: value/unit & denominator mismatch
        bad_val = {
            **valid_case,
            "facts": {
                **valid_case["facts"],
                "exposure": {
                    "status": "KNOWN", "value": "-1/2", "at": "2026-05-10T00:00:00Z",
                    "unit": "hours", "evidence": ["EV-exp"],
                },
            },
        }
        r2 = validate_case_semantic_binding(bad_val, valid_docs)
        self.assertFalse(r2["passed"])
        self.assertIn("SEM-02", r2["rules_triggered"])

        # SEM-03: doc fixed_at post-dates fact.at & cutoff_at
        bad_ts_docs = {
            **valid_docs,
            "EV-pop": {**valid_docs["EV-pop"], "fixed_at": "2026-07-01T00:00:00Z"},
        }
        r3 = validate_case_semantic_binding(valid_case, bad_ts_docs)
        self.assertFalse(r3["passed"])
        self.assertIn("SEM-03", r3["rules_triggered"])

        # SEM-04: undeclared shared evidence across two distinct facts
        dup_case = {
            **valid_case,
            "facts": {
                **valid_case["facts"],
                "S03-0": {
                    "status": "KNOWN", "value": 80, "at": "2026-05-10T00:00:00Z",
                    "evidence": ["EV-pop"],
                },
            },
        }
        r4 = validate_case_semantic_binding(dup_case, valid_docs)
        self.assertFalse(r4["passed"])
        self.assertIn("SEM-04", r4["rules_triggered"])


if __name__ == "__main__":
    unittest.main()
