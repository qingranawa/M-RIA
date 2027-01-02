"""Deterministic runner for all P1a, P1b, P2a, and P2b candidate research outputs (SEED = 20270102)."""
from __future__ import annotations

import json
from pathlib import Path

from .p1a_contract_phi import contract_phi
from .p1b_jirrm_dissent import jirrm_dissent_operators
from .p2a_irrm_weights_semantic_gate import irrm_weight_pareto, semantic_evidence_gate
from .p2b_micro_org_calibration import micro_org_calibration


def main() -> None:
    root = Path(__file__).resolve().parent
    s_p1a = contract_phi.write_outputs(root / "p1a_contract_phi" / "outputs")
    s_p1b = jirrm_dissent_operators.write_outputs(root / "p1b_jirrm_dissent" / "outputs")
    s_p2a_w = irrm_weight_pareto.write_outputs(root / "p2a_irrm_weights_semantic_gate" / "outputs")
    s_p2a_g = semantic_evidence_gate.write_outputs(root / "p2a_irrm_weights_semantic_gate" / "outputs")
    s_p2b = micro_org_calibration.write_outputs(root / "p2b_micro_org_calibration" / "outputs")

    manifest = {
        "seed": 20270102,
        "status": "candidate_research_only_not_formally_accepted",
        "frozen_baseline_modified": False,
        "highlights": {
            "p1a_width_reduction_pct": s_p1a["monte_carlo"]["width_reduction_pct"],
            "p1a_conflict_interception_rate_pct": s_p1a["monte_carlo"]["phi_conflict_interception_rate_pct"],
            "p1b_whistleblower_m7_equal_vs_veto_vs_choquet": next(
                r for r in s_p1b["benchmark_rows"] if r["M"] == 7 and r["regime"] == "lone_whistleblower"
            ),
            "p2a_round4_mislinks_caught": f"{s_p2a_g['round4_mislinks_caught']}/{s_p2a_g['round4_mislinks_total']}",
            "p2a_valid_baselines_false_rejections": s_p2a_g["valid_baselines_false_rejections"],
            "p2a_iri5_pareto_candidates": [
                r["candidate_id"] for r in s_p2a_w["results"]["IRI5"] if r["pareto_nondominated"]
            ],
            "p2b_winkler_calibrated_vs_overconfident": {
                "calibrated": s_p2b["winkler_calibration_comparison"]["calibrated_bounded"]["mean_winkler_score"],
                "overconfident": s_p2b["winkler_calibration_comparison"]["overconfident_narrow"]["mean_winkler_score"],
            },
        },
    }
    (root / "VERIFICATION_MANIFEST.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
