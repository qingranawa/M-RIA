"""Unit tests for P1a State-Preserving Cross-Model Interface Contract Phi."""
from __future__ import annotations

import json
import unittest
from fractions import Fraction
from pathlib import Path

from research.candidates import __name__ as _pkg_check  # noqa: F401
from .contract_phi import (
    IRI5_INDICATORS,
    IRI7_INDICATORS,
    ContractRecord,
    GateInputs,
    build_counterexamples,
    evaluate_contract_phi,
    evaluate_naive_baseline,
    run_monte_carlo_verification,
)


def _all_known(indicators: tuple[str, ...], val: Fraction = Fraction(3)) -> list[ContractRecord]:
    return [
        ContractRecord(ind, "KNOWN", point_value=val, fact_ids=(f"FACT-{ind}",))
        for ind in indicators
    ]


class TestContractPhi(unittest.TestCase):
    def test_exact_all_known_iri5_and_iri7(self) -> None:
        res5 = evaluate_contract_phi(_all_known(IRI5_INDICATORS, Fraction(3)), model="IRI5")
        self.assertEqual(res5.lo, Fraction(75, 1))
        self.assertEqual(res5.hi, Fraction(75, 1))
        self.assertEqual(res5.width, Fraction(0, 1))
        self.assertEqual(res5.i_gate, 1)
        self.assertEqual(res5.g1, "A")

        res7 = evaluate_contract_phi(_all_known(IRI7_INDICATORS, Fraction(2)), model="IRI7")
        self.assertEqual(res7.lo, Fraction(50, 1))
        self.assertEqual(res7.hi, Fraction(50, 1))
        self.assertEqual(res7.i_gate, 0)
        self.assertEqual(res7.g1, "E")

    def test_bounded_preserves_tight_subinterval(self) -> None:
        recs = {r.indicator: r for r in _all_known(IRI5_INDICATORS, Fraction(3))}
        recs["P01"] = ContractRecord("P01", "BOUNDED", bounds=(Fraction(3), Fraction(4)), fact_ids=("FACT-P01",))
        phi = evaluate_contract_phi(list(recs.values()))
        naive = evaluate_naive_baseline(list(recs.values()))
        # P01 weight = 25/80 = 5/16; width on [3,4] is 5/16 * 25 = 125/16 = 7.8125
        self.assertEqual(phi.width, Fraction(125, 16))
        self.assertEqual(naive["width"], Fraction(500, 16))
        self.assertEqual(phi.lo, Fraction(75, 1))
        self.assertEqual(phi.g1, "A")
        self.assertEqual(naive["g1"], "C")

    def test_conflict_forces_k03_minus_one_100pct(self) -> None:
        ce = build_counterexamples()["CE-XMOD-01_conflict_interception"]
        self.assertEqual(ce["naive_g1"], "A")  # Naive silently approves active conflict!
        self.assertEqual(ce["phi_k03"], -1)
        self.assertEqual(ce["phi_g1"], "C")

        # Even if v=1, conflict escalates to D (never A)
        recs = {r.indicator: r for r in _all_known(IRI5_INDICATORS, Fraction(4))}
        recs["S02"] = ContractRecord("S02", "CONFLICT", bounds=(Fraction(2), Fraction(4)), fact_ids=("F-S02",))
        res_v = evaluate_contract_phi(list(recs.values()), gates=GateInputs(v=1))
        self.assertEqual(res_v.k03_effective, -1)
        self.assertEqual(res_v.g1, "D")

    def test_na_within_group_renormalization_and_metadata(self) -> None:
        ce = build_counterexamples()["CE-XMOD-02_na_renormalization"]
        self.assertEqual(ce["phi_g1"], "A")
        self.assertEqual(ce["phi_N_denominator"]["original_denominator"], 2)
        self.assertEqual(ce["phi_N_denominator"]["active_denominator"], 1)
        self.assertTrue(ce["phi_N_denominator"]["renormalized"])
        # Naive fake-zero drops score below Phi
        self.assertLess(Fraction(ce["naive_lo"]), Fraction(ce["phi_lo"]))

    def test_vacuous_group_fails_closed(self) -> None:
        recs = {r.indicator: r for r in _all_known(IRI5_INDICATORS, Fraction(4))}
        recs["C01"] = ContractRecord("C01", "NA", na_reason="N/A 1")
        recs["C02"] = ContractRecord("C02", "OUT_OF_SCOPE", out_of_scope_reason="OOS 2")
        res = evaluate_contract_phi(list(recs.values()))
        self.assertEqual(res.vacuous_groups, ["C"])
        self.assertIsNone(res.lo)
        self.assertEqual(res.i_gate, -1)
        self.assertEqual(res.g1, "C")

    def test_shared_fact_double_counting_blocked(self) -> None:
        ce = build_counterexamples()["CE-XMOD-03_shared_fact_double_counting"]
        self.assertEqual(ce["naive_g1"], "A")
        self.assertTrue(ce["phi_provenance_blocked"])
        self.assertEqual(ce["phi_g1"], "C")
        self.assertTrue(ce["violations"][0]["cross_group_sr_duplication"])

    def test_schema_file_valid_json(self) -> None:
        schema_path = Path(__file__).resolve().parent / "ricm_irrm_contract_phi.schema.json"
        schema = json.loads(schema_path.read_text(encoding="utf8"))
        self.assertEqual(schema["properties"]["schema_version"]["const"], "mria-contract-phi-candidate-v0.1")

    def test_monte_carlo_deterministic_improvement(self) -> None:
        mc = run_monte_carlo_verification(n_trials=2000, seed=20270102)
        self.assertEqual(mc["phi_conflict_interception_rate_pct"], 100.0)
        self.assertGreater(mc["width_reduction_pct"], 25.0)
        self.assertLess(mc["phi_undecided_rate_pct"], mc["naive_undecided_rate_pct"])


if __name__ == "__main__":
    unittest.main()
