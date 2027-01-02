"""Phase 6 Experiment 02: Heavy-Tail Tightened Joint (sigma, rho) Contract Phi v2 Bounds.

Fixed SEED = 20270107, pure Python 3.11+ stdlib only.
Grid: N in {10, 15, 20, 30}, rho in {0.0, 0.3, 0.6, 0.85},
      dist in {gaussian, heavy_tailed_t3, adversarial_t2_1}.
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research.candidates.phase5_ascm_joint_bounds_and_antichatter_20270103.reference_impl.mria_phase5_methods import (
    estimate_joint_sigma_rho_bounds,
)
from research.candidates.phase6_robust_conformal_edetector_20270103.reference_impl.mria_phase6_methods import (
    estimate_tightened_joint_bounds,
)

SEED = 20270107
OUT_DIR = Path(__file__).resolve().parent / "outputs"


def _cholesky_3x3(rho: float) -> list[list[float]]:
    l11 = 1.0
    l21 = rho
    l22 = math.sqrt(max(1.0 - rho * rho, 1e-12))
    l31 = rho
    l32 = (rho - l31 * l21) / l22
    l33 = math.sqrt(max(1.0 - l31 * l31 - l32 * l32, 1e-12))
    return [[l11, 0.0, 0.0], [l21, l22, 0.0], [l31, l32, l33]]


def _sample_chi2_nonint(rng: random.Random, df: float) -> float:
    """Pure-stdlib Gamma(df/2, 2) via Marsaglia-Tsang for df >= 2."""
    shape = 0.5 * df
    return 2.0 * rng.gammavariate(shape, 1.0)


def _draw_obs(rng: random.Random, chol: list[list[float]], dist: str) -> list[float]:
    z = [rng.gauss(0.0, 1.0) for _ in range(3)]
    x = [
        chol[0][0] * z[0],
        chol[1][0] * z[0] + chol[1][1] * z[1],
        chol[2][0] * z[0] + chol[2][1] * z[1] + chol[2][2] * z[2],
    ]
    if dist == "heavy_tailed_t3":
        # Unit marginal variance: Var(t_3) = 3 => divide by sqrt(3) -> sqrt(1/chi2_3)
        chi2_3 = _sample_chi2_nonint(rng, 3.0)
        scale = math.sqrt(1.0 / max(chi2_3, 1e-8))
        return [v * scale for v in x]
    if dist == "adversarial_t2_1":
        # Near-infinite variance: df=2.1, Var(t_2.1) = 2.1 / 0.1 = 21.0 => divide by sqrt(21)
        chi2_21 = _sample_chi2_nonint(rng, 2.1)
        scale = math.sqrt(0.1 / max(chi2_21, 1e-8))
        return [v * scale for v in x]
    return x


def run_experiment() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    weights = [1.0, 1.0, 1.0]
    z90 = 1.6448536269514722
    reps = 100
    n_test = 150

    method_names = [
        "P5_HeavyTail_Guarded_Joint",
        "P5_Studentized_Bootstrap",
        "P6_Catoni_Winsor_Boot",
        "P6_BCa_Subsampling_Joint",
    ]
    rows = []

    for dist in ("gaussian", "heavy_tailed_t3", "adversarial_t2_1"):
        for n_obs in (10, 15, 20, 30):
            for rho in (0.0, 0.3, 0.6, 0.85):
                chol = _cholesky_3x3(rho)
                true_std = math.sqrt(3.0 + 6.0 * rho)
                cs_true_std = 3.0

                cov_hits = {m: 0 for m in method_names}
                ge_true = {m: 0 for m in method_names}
                sum_std = {m: 0.0 for m in method_names}

                for r_idx in range(reps):
                    train = [_draw_obs(rng, chol, dist) for _ in range(n_obs)]
                    p5 = estimate_joint_sigma_rho_bounds(
                        train, weights, delta=0.10, n_boot=100, seed=SEED + r_idx
                    )
                    p6 = estimate_tightened_joint_bounds(
                        train, weights, delta=0.10, n_boot=140, seed=SEED + r_idx
                    )
                    ests = {
                        "P5_HeavyTail_Guarded_Joint": p5.heavy_tail_guarded_std,
                        "P5_Studentized_Bootstrap": p5.studentized_bootstrap_std,
                        "P6_Catoni_Winsor_Boot": p6.catoni_winsor_boot_std,
                        "P6_BCa_Subsampling_Joint": p6.bca_subsampling_std,
                    }
                    test_scores = [sum(_draw_obs(rng, chol, dist)) for _ in range(n_test)]
                    for m, s_est in ests.items():
                        sum_std[m] += s_est
                        if s_est >= true_std:
                            ge_true[m] += 1
                        half_w = z90 * s_est
                        cov_hits[m] += sum(1 for sc in test_scores if abs(sc) <= half_w)

                for m in method_names:
                    mean_s = sum_std[m] / reps
                    rows.append(
                        {
                            "distribution": dist,
                            "n_obs": n_obs,
                            "rho_true": rho,
                            "method": m,
                            "replications": reps,
                            "true_std": round(true_std, 4),
                            "mean_est_std": round(mean_s, 4),
                            "width_ratio_vs_true_cs": round(mean_s / cs_true_std, 4),
                            "prob_std_ge_true": round(ge_true[m] / reps, 4),
                            "empirical_90_coverage": round(cov_hits[m] / (reps * n_test), 4),
                        }
                    )

    # Aggregate summary by (distribution, method)
    agg = {}
    for dist in ("gaussian", "heavy_tailed_t3", "adversarial_t2_1"):
        agg[dist] = {}
        for m in method_names:
            sub = [r for r in rows if r["distribution"] == dist and r["method"] == m]
            agg[dist][m] = {
                "min_coverage": round(min(r["empirical_90_coverage"] for r in sub), 4),
                "mean_coverage": round(sum(r["empirical_90_coverage"] for r in sub) / len(sub), 4),
                "mean_width_vs_cs": round(sum(r["width_ratio_vs_true_cs"] for r in sub) / len(sub), 4),
                "cells_ge_90pct": sum(1 for r in sub if r["empirical_90_coverage"] >= 0.90),
                "total_cells": len(sub),
            }

    csv_path = OUT_DIR / "exp02_heavy_tail_tightened_bounds.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "experiment": "exp02_heavy_tail_tightened_bounds",
        "seed": SEED,
        "replications": reps,
        "aggregate_by_dist": agg,
        "rows": rows,
    }
    json_path = OUT_DIR / "exp02_summary.json"
    json_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    s = run_experiment()
    print(f"exp02 complete: {len(s['rows'])} rows")
    print(json.dumps(s["aggregate_by_dist"], indent=2))
