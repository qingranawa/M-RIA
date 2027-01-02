"""P2a Candidate Module: IRRM Weight De-Concentration Pareto Study.

Scientific Status:
    Candidate theoretical/methodological & computational research
    (理论证明 / 计算验证 / 模拟验证).
    ALL candidate weight vectors are UNCALIBRATED PRE-REGISTRATION CANDIDATES ONLY.
    Frozen M1-M4 weights are read-only references and are NEVER modified or replaced.
"""
from __future__ import annotations

import csv
import json
import random
from fractions import Fraction
from pathlib import Path
from typing import Any

SEED = 20270102
THRESHOLD = 70.0

IRI5_GROUP_MEMBERS: dict[str, tuple[str, ...]] = {
    "P": ("P01",),
    "S": ("S01", "S02", "S03", "S04"),
    "N": ("N01", "N02"),
    "C": ("C01", "C02"),
    "R": ("R01", "R02"),
}

IRI7_GROUP_MEMBERS: dict[str, tuple[str, ...]] = {
    **IRI5_GROUP_MEMBERS,
    "E": ("E01", "E02", "E03", "E04"),
    "F": ("F01", "F02", "F03", "F04"),
}

# Candidate group-level exact rational weights (all sum strictly to 1)
IRI5_CANDIDATES: dict[str, dict[str, Fraction]] = {
    "frozen_baseline_ref": {
        "P": Fraction(25, 80), "S": Fraction(15, 80), "N": Fraction(20, 80),
        "C": Fraction(10, 80), "R": Fraction(10, 80),
    },
    "cand_A_p01_cap_20pct": {
        "P": Fraction(16, 80), "S": Fraction(20, 80), "N": Fraction(20, 80),
        "C": Fraction(12, 80), "R": Fraction(12, 80),
    },
    "cand_B_group_equal": {
        "P": Fraction(1, 5), "S": Fraction(1, 5), "N": Fraction(1, 5),
        "C": Fraction(1, 5), "R": Fraction(1, 5),
    },
    "cand_C_sqrt_size_rational": {
        # Proportional to approx sqrt(|I_g|): 1 : 2 : 1.4 : 1.4 : 1.4 -> sum 7.2 = 36/5
        "P": Fraction(5, 36), "S": Fraction(10, 36), "N": Fraction(7, 36),
        "C": Fraction(7, 36), "R": Fraction(7, 36),
    },
    "cand_D_indicator_uniform": {
        "P": Fraction(1, 11), "S": Fraction(4, 11), "N": Fraction(2, 11),
        "C": Fraction(2, 11), "R": Fraction(2, 11),
    },
}

IRI7_CANDIDATES: dict[str, dict[str, Fraction]] = {
    "frozen_baseline_ref": {
        "P": Fraction(25, 100), "S": Fraction(15, 100), "N": Fraction(20, 100),
        "C": Fraction(10, 100), "R": Fraction(10, 100), "E": Fraction(15, 100), "F": Fraction(5, 100),
    },
    "cand_A_p01_cap_16pct": {
        "P": Fraction(16, 100), "S": Fraction(18, 100), "N": Fraction(18, 100),
        "C": Fraction(12, 100), "R": Fraction(12, 100), "E": Fraction(12, 100), "F": Fraction(12, 100),
    },
    "cand_B_group_equal": {
        "P": Fraction(1, 7), "S": Fraction(1, 7), "N": Fraction(1, 7),
        "C": Fraction(1, 7), "R": Fraction(1, 7), "E": Fraction(1, 7), "F": Fraction(1, 7),
    },
    "cand_C_sqrt_size_rational": {
        # Approx sqrt(|I_g|): 1 : 2 : 1.4 : 1.4 : 1.4 : 2 : 2 -> sum 11.2 = 56/5
        "P": Fraction(5, 56), "S": Fraction(10, 56), "N": Fraction(7, 56),
        "C": Fraction(7, 56), "R": Fraction(7, 56), "E": Fraction(10, 56), "F": Fraction(10, 56),
    },
    "cand_D_indicator_uniform": {
        "P": Fraction(1, 19), "S": Fraction(4, 19), "N": Fraction(2, 19),
        "C": Fraction(2, 19), "R": Fraction(2, 19), "E": Fraction(4, 19), "F": Fraction(4, 19),
    },
}

CONCAVE_RESCALE = (0.0, 1.6, 2.8, 3.6, 4.0)
CONVEX_RESCALE = (0.0, 0.4, 1.2, 2.4, 4.0)


def expand_indicator_weights(
    group_weights: dict[str, Fraction],
    group_members: dict[str, tuple[str, ...]],
) -> dict[str, Fraction]:
    total = sum(group_weights.values(), Fraction(0))
    if total != Fraction(1):
        raise ValueError(f"Group weights must sum strictly to 1, got {total}")
    out: dict[str, Fraction] = {}
    for g, members in group_members.items():
        w_g = group_weights[g]
        w_i = w_g / Fraction(len(members))
        for ind in members:
            out[ind] = w_i
    return out


def exact_concentration_metrics(ind_weights: dict[str, Fraction]) -> dict[str, Any]:
    hhi = sum((w * w for w in ind_weights.values()), Fraction(0))
    n_eff = Fraction(1) / hhi
    p01_w = ind_weights["P01"]
    p01_var_share = (p01_w * p01_w) / hhi
    max_w = max(ind_weights.values())
    min_w = min(ind_weights.values())
    return {
        "n_indicators": len(ind_weights),
        "hhi_exact": str(hhi),
        "hhi": round(float(hhi), 6),
        "n_eff": round(float(n_eff), 4),
        "p01_weight_exact": str(p01_w),
        "p01_var_share_pct": round(100.0 * float(p01_var_share), 2),
        "max_to_min_leverage": round(float(max_w / min_w), 4),
    }


def _sobol_total_pass_t70(
    weights_float: list[float],
    n_base: int = 1024,
    seed: int = SEED,
) -> dict[str, float]:
    """Jansen estimator for total-effect Sobol indices ST_j on I(IRI >= 70)."""
    rng = random.Random(seed)
    d = len(weights_float)
    a_mat = [[rng.randint(0, 4) for _ in range(d)] for _ in range(n_base)]
    b_mat = [[rng.randint(0, 4) for _ in range(d)] for _ in range(n_base)]

    def eval_pass(row: list[int]) -> float:
        s = 25.0 * sum(w * x for w, x in zip(weights_float, row))
        return 1.0 if s >= THRESHOLD else 0.0

    y_a = [eval_pass(r) for r in a_mat]
    y_b = [eval_pass(r) for r in b_mat]
    y_all = y_a + y_b
    mean_y = sum(y_all) / len(y_all)
    var_y = sum((y - mean_y) ** 2 for y in y_all) / len(y_all)
    if var_y <= 1e-12:
        return {"p01_st": 0.0, "max_st": 0.0, "mean_st": 0.0, "st_imbalance_ratio": 1.0}

    st_vals: list[float] = []
    for j in range(d):
        diff_sq = 0.0
        for i in range(n_base):
            row_ab = list(a_mat[i])
            row_ab[j] = b_mat[i][j]
            y_ab = eval_pass(row_ab)
            diff_sq += (y_a[i] - y_ab) ** 2
        st_j = (diff_sq / (2.0 * n_base)) / var_y
        st_vals.append(st_j)

    mean_st = sum(st_vals) / d
    max_st = max(st_vals)
    return {
        "p01_st": round(st_vals[0], 4),
        "max_st": round(max_st, 4),
        "mean_st": round(mean_st, 4),
        "st_imbalance_ratio": round(max_st / mean_st, 4) if mean_st > 0 else 1.0,
    }


def _monotonic_rescaling_flip_rates(
    weights_float: list[float],
    n_samples: int = 10000,
    seed: int = SEED,
) -> dict[str, float]:
    rng = random.Random(seed + 17)
    d = len(weights_float)
    flips_concave = 0
    flips_convex = 0
    base_pass = 0
    for _ in range(n_samples):
        row = [rng.randint(0, 4) for _ in range(d)]
        s0 = 25.0 * sum(w * x for w, x in zip(weights_float, row)) >= THRESHOLD
        sc = 25.0 * sum(w * CONCAVE_RESCALE[x] for w, x in zip(weights_float, row)) >= THRESHOLD
        sv = 25.0 * sum(w * CONVEX_RESCALE[x] for w, x in zip(weights_float, row)) >= THRESHOLD
        if s0:
            base_pass += 1
        if s0 != sc:
            flips_concave += 1
        if s0 != sv:
            flips_convex += 1
    return {
        "base_pass_rate_pct": round(100.0 * base_pass / n_samples, 2),
        "flip_rate_concave_pct": round(100.0 * flips_concave / n_samples, 2),
        "flip_rate_convex_pct": round(100.0 * flips_convex / n_samples, 2),
    }


def mark_pareto_front(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Mark Pareto-nondominated rows minimizing (hhi, p01_var_share_pct, flip_rate_concave_pct)."""
    objs = [(r["hhi"], r["p01_var_share_pct"], r["flip_rate_concave_pct"]) for r in rows]
    for i, r in enumerate(rows):
        dominated = False
        for j, o_j in enumerate(objs):
            if i == j:
                continue
            if all(o_j[k] <= objs[i][k] for k in range(3)) and any(o_j[k] < objs[i][k] for k in range(3)):
                dominated = True
                break
        r["pareto_nondominated"] = not dominated
    return rows


def run_pareto_study(
    n_sobol_base: int = 1024,
    n_flip_samples: int = 10000,
    seed: int = SEED,
) -> dict[str, Any]:
    results: dict[str, list[dict[str, Any]]] = {"IRI5": [], "IRI7": []}
    for model_name, cands, members in (
        ("IRI5", IRI5_CANDIDATES, IRI5_GROUP_MEMBERS),
        ("IRI7", IRI7_CANDIDATES, IRI7_GROUP_MEMBERS),
    ):
        ind_order = [ind for inds in members.values() for ind in inds]
        rows: list[dict[str, Any]] = []
        for cand_name, gw in cands.items():
            iw = expand_indicator_weights(gw, members)
            wf = [float(iw[ind]) for ind in ind_order]
            conc = exact_concentration_metrics(iw)
            sobol = _sobol_total_pass_t70(wf, n_base=n_sobol_base, seed=seed)
            flips = _monotonic_rescaling_flip_rates(wf, n_samples=n_flip_samples, seed=seed)
            rows.append(
                {
                    "model": model_name,
                    "candidate_id": cand_name,
                    "governance_label": (
                        "frozen_M1_M4_read_only_reference"
                        if cand_name == "frozen_baseline_ref"
                        else "uncalibrated_preregistration_candidate_only"
                    ),
                    **conc,
                    **sobol,
                    **flips,
                }
            )
        results[model_name] = mark_pareto_front(rows)
    return {
        "module": "p2a_irrm_weight_pareto",
        "status": "candidate_research_only",
        "verification_type": "计算验证 + 模拟验证",
        "seed": seed,
        "frozen_baseline_modified": False,
        "results": results,
    }


def write_outputs(out_dir: Path | None = None) -> dict[str, Any]:
    out = out_dir or (Path(__file__).resolve().parent / "outputs")
    out.mkdir(parents=True, exist_ok=True)
    summary = run_pareto_study()
    (out / "p2a_weight_pareto_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    all_rows = summary["results"]["IRI5"] + summary["results"]["IRI7"]
    with (out / "p2a_weight_pareto.csv").open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(all_rows[0].keys()))
        w.writeheader()
        w.writerows(all_rows)
    return summary


if __name__ == "__main__":
    print(json.dumps(write_outputs(), ensure_ascii=False, indent=2))
