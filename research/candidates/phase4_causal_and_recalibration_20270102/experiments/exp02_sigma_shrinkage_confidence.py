"""Phase 4 Experiment 02: Small-Sample Sigma Shrinkage & Confidence Regions (SEED=20270105).

Benchmarks Sample Covariance, Ledoit-Wolf Shrinkage, Fisher-z UCB, Bootstrap UCB,
Contract Phi v2 Cauchy-Schwarz, and Guarded Tightening across N in {10,15,20,30},
rho in {0.0, 0.3, 0.6, 0.85}, and Gaussian vs Heavy-Tailed t_3 distributions.
"""
from __future__ import annotations

import csv
import json
import math
import random
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research.candidates.phase4_causal_and_recalibration_20270102.reference_impl.mria_phase4_causal import (
    estimate_sigma_confidence_bounds,
    quad_form,
)

SEED = 20270105
OUT_DIR = Path(__file__).resolve().parent / "outputs"
WEIGHTS = (0.40, 0.30, 0.30)
SIGMAS = (4.0, 4.0, 4.0)
Z90 = 1.6448536269514722


def _cholesky_3x3(cov: list[list[float]]) -> list[list[float]]:
    L = [[0.0] * 3 for _ in range(3)]
    for i in range(3):
        for j in range(i + 1):
            s = sum(L[i][k] * L[j][k] for k in range(j))
            if i == j:
                L[i][j] = math.sqrt(max(cov[i][i] - s, 1e-12))
            else:
                L[i][j] = (cov[i][j] - s) / L[j][j]
    return L


def _draw_obs(rng: random.Random, L: list[list[float]], n: int, heavy_tail: bool) -> list[list[float]]:
    rows: list[list[float]] = []
    # For t_3, scale by sqrt((df-2)/df) = sqrt(1/3) so theoretical variance matches Sigma
    t_scale = math.sqrt(1.0 / 3.0)
    for _ in range(n):
        z = [rng.gauss(0.0, 1.0) for _ in range(3)]
        if heavy_tail:
            chi2 = rng.gammavariate(1.5, 2.0)  # df = 3
            mult = t_scale / math.sqrt(max(chi2 / 3.0, 1e-12))
            z = [x * mult for x in z]
        x = [sum(L[i][k] * z[k] for k in range(i + 1)) for i in range(3)]
        rows.append(x)
    return rows


def run_experiment() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    n_reps = 200
    n_eval_draws = 20  # out-of-sample draws per replication for exact predictive coverage

    rows: list[dict] = []
    for dist_name, heavy_tail in (("gaussian", False), ("heavy_tail_t3", True)):
        for n_obs in (10, 15, 20, 30):
            for rho in (0.0, 0.30, 0.60, 0.85):
                cov_true = [
                    [SIGMAS[i] * SIGMAS[j] * (1.0 if i == j else rho) for j in range(3)]
                    for i in range(3)
                ]
                L = _cholesky_3x3(cov_true)
                true_std = math.sqrt(quad_form(cov_true, WEIGHTS))
                cs_std = sum(w * s for w, s in zip(WEIGHTS, SIGMAS))

                methods = (
                    "SampleCov",
                    "LedoitWolf",
                    "FisherZ_UCB",
                    "Bootstrap_UCB",
                    "CauchySchwarz",
                    "Guarded_Rec",
                )
                acc = {m: {"std_sum": 0.0, "ge_true": 0, "covered": 0, "total_eval": 0} for m in methods}

                for rep in range(n_reps):
                    obs = _draw_obs(rng, L, n_obs, heavy_tail)
                    res = estimate_sigma_confidence_bounds(
                        obs,
                        weights=WEIGHTS,
                        known_sigmas=SIGMAS,
                        alpha=0.10,
                        n_boot=120,
                        seed=SEED + rep * 17 + n_obs,
                    )
                    stds = {
                        "SampleCov": res.std_sample,
                        "LedoitWolf": res.std_ledoit_wolf,
                        "FisherZ_UCB": res.std_fisher_z_ucb,
                        "Bootstrap_UCB": res.std_bootstrap_ucb,
                        "CauchySchwarz": res.std_cauchy_schwarz,
                        "Guarded_Rec": res.recommended_std,
                    }
                    # Draw out-of-sample realizations of joint error w^T e_new
                    eval_obs = _draw_obs(rng, L, n_eval_draws, heavy_tail)
                    joint_errs = [abs(sum(WEIGHTS[k] * e[k] for k in range(3))) for e in eval_obs]

                    for m, s_hat in stds.items():
                        acc[m]["std_sum"] += s_hat
                        if s_hat >= true_std - 1e-9:
                            acc[m]["ge_true"] += 1
                        half_w = Z90 * s_hat
                        acc[m]["covered"] += sum(1 for je in joint_errs if je <= half_w)
                        acc[m]["total_eval"] += n_eval_draws

                for m in methods:
                    mean_std = acc[m]["std_sum"] / n_reps
                    rows.append(
                        {
                            "distribution": dist_name,
                            "n_obs": n_obs,
                            "rho_true": rho,
                            "method": m,
                            "true_std": round(true_std, 4),
                            "mean_est_std": round(mean_std, 4),
                            "width_reduction_vs_cs_pct": round((1.0 - mean_std / cs_std) * 100.0, 2),
                            "prob_std_ge_true": round(acc[m]["ge_true"] / n_reps, 4),
                            "empirical_90_coverage": round(acc[m]["covered"] / acc[m]["total_eval"], 4),
                        }
                    )

    csv_path = OUT_DIR / "exp02_sigma_shrinkage_confidence.csv"
    with csv_path.open("w", encoding="utf-8", newline="\n") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "experiment": "exp02_sigma_shrinkage_confidence",
        "seed": SEED,
        "weights": list(WEIGHTS),
        "sigmas": list(SIGMAS),
        "rows": rows,
    }
    json_path = OUT_DIR / "exp02_summary.json"
    json_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    res = run_experiment()
    print(f"exp02 complete: {len(res['rows'])} rows written.")
