"""Phase 5 Experiment 02: Joint (sigma, rho) Finite-Sample Confidence Bounds for Contract Phi v2.

Fixed SEED = 20270106, pure Python 3.11+ stdlib only.
Grid: N in {10, 15, 20, 30}, rho in {0.0, 0.3, 0.6, 0.85}, dist in {gaussian, heavy_tailed_t3}.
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

SEED = 20270106
OUT_DIR = Path(__file__).resolve().parent / "outputs"


def _cholesky_3x3(rho: float) -> list[list[float]]:
    l11 = 1.0
    l21 = rho
    l22 = math.sqrt(max(1.0 - rho * rho, 1e-12))
    l31 = rho
    l32 = (rho - l31 * l21) / l22
    l33 = math.sqrt(max(1.0 - l31 * l31 - l32 * l32, 1e-12))
    return [
        [l11, 0.0, 0.0],
        [l21, l22, 0.0],
        [l31, l32, l33],
    ]


def _draw_obs(rng: random.Random, chol: list[list[float]], dist: str) -> list[float]:
    z = [rng.gauss(0.0, 1.0) for _ in range(3)]
    x = [
        chol[0][0] * z[0],
        chol[1][0] * z[0] + chol[1][1] * z[1],
        chol[2][0] * z[0] + chol[2][1] * z[1] + chol[2][2] * z[2],
    ]
    if dist == "heavy_tailed_t3":
        # Multivariate t_3 scaled to unit marginal variance: Var(t_3) = 3 => divide by sqrt(3)
        chi2_3 = sum(rng.gauss(0.0, 1.0) ** 2 for _ in range(3))
        scale = math.sqrt(1.0 / max(chi2_3, 1e-8))
        return [v * scale for v in x]
    return x


def run_experiment() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    weights = [1.0, 1.0, 1.0]
    z90 = 1.6448536269514722
    reps = 100
    n_test = 150

    rows = []
    for dist in ("gaussian", "heavy_tailed_t3"):
        for n_obs in (10, 15, 20, 30):
            for rho in (0.0, 0.3, 0.6, 0.85):
                chol = _cholesky_3x3(rho)
                true_var = 3.0 + 6.0 * rho
                true_std = math.sqrt(true_var)
                cs_true_std = 3.0  # sum(a_k * sigma_k) = 3.0

                method_names = [
                    "SampleCov_Plugin",
                    "PluginSigma_FisherZ",
                    "Joint_Chi2_FisherZ",
                    "Studentized_Bootstrap",
                    "HeavyTail_Guarded_Joint",
                    "CauchySchwarz_Plugin",
                ]
                cov_hits = {m: 0 for m in method_names}
                ge_true = {m: 0 for m in method_names}
                sum_std = {m: 0.0 for m in method_names}
                ht_triggers = 0

                for r_idx in range(reps):
                    train = [_draw_obs(rng, chol, dist) for _ in range(n_obs)]
                    jb = estimate_joint_sigma_rho_bounds(
                        train, weights, delta=0.10, n_boot=120, seed=SEED + r_idx
                    )
                    if jb.heavy_tail_triggered:
                        ht_triggers += 1

                    train_comp = [sum(row) for row in train]
                    c_mean = sum(train_comp) / n_obs

                    # Fresh test composite draws
                    test_comp = [sum(_draw_obs(rng, chol, dist)) for _ in range(n_test)]

                    est_map = {
                        "SampleCov_Plugin": jb.sample_std,
                        "PluginSigma_FisherZ": jb.plugin_sigma_fisherz_std,
                        "Joint_Chi2_FisherZ": jb.joint_chi2_fisherz_std,
                        "Studentized_Bootstrap": jb.studentized_bootstrap_std,
                        "HeavyTail_Guarded_Joint": jb.heavy_tail_guarded_std,
                        "CauchySchwarz_Plugin": jb.cauchy_schwarz_plugin_std,
                    }

                    for m, est_sd in est_map.items():
                        sum_std[m] += est_sd
                        if est_sd >= true_std:
                            ge_true[m] += 1
                        half = z90 * est_sd
                        hits = sum(1 for y in test_comp if abs(y - c_mean) <= half)
                        cov_hits[m] += hits

                for m in method_names:
                    mean_sd = sum_std[m] / reps
                    rows.append({
                        "distribution": dist,
                        "n_obs": n_obs,
                        "rho_true": rho,
                        "method": m,
                        "replications": reps,
                        "true_std": round(true_std, 4),
                        "mean_est_std": round(mean_sd, 4),
                        "empirical_90_coverage": round(cov_hits[m] / (reps * n_test), 4),
                        "prob_std_ge_true": round(ge_true[m] / reps, 4),
                        "width_ratio_vs_true_cs": round(mean_sd / cs_true_std, 4),
                        "heavy_tail_trigger_rate": round(ht_triggers / reps, 4) if m == "HeavyTail_Guarded_Joint" else None,
                    })

    csv_path = OUT_DIR / "exp02_joint_sigma_rho_bounds.csv"
    with csv_path.open("w", encoding="utf-8", newline="\n") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "experiment": "exp02_joint_sigma_rho_bounds",
        "seed": SEED,
        "rows": rows,
    }
    json_path = OUT_DIR / "exp02_summary.json"
    json_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    res = run_experiment()
    print(f"exp02 done: {len(res['rows'])} rows")
