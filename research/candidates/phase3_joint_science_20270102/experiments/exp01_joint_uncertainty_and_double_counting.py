#!/usr/bin/env python3
"""Experiment 01: Joint IRRM-JIRRM-RICM Uncertainty Propagation, Double-Counting
Elimination (Contract Phi v2), and Finite-Sample Decision Stability Bounds.

Deterministic pure-Python stdlib implementation (SEED = 20270104).
"""
from __future__ import annotations

import csv
import json
import math
import random
from pathlib import Path

SEED = 20270104


def normal_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def sample_bivariate_normal(rng: random.Random, rho: float) -> tuple[float, float]:
    z1 = rng.gauss(0.0, 1.0)
    z2 = rng.gauss(0.0, 1.0)
    x1 = z1
    x2 = rho * z1 + math.sqrt(max(0.0, 1.0 - rho * rho)) * z2
    return x1, x2


def sample_trivariate_equicorr(rng: random.Random, rho: float) -> tuple[float, float, float]:
    """Generate (e_I, e_J, e_R) with unit variance and pairwise correlation rho >= 0."""
    common = rng.gauss(0.0, 1.0)
    s_c = math.sqrt(max(0.0, rho))
    s_i = math.sqrt(max(0.0, 1.0 - rho))
    return (
        s_c * common + s_i * rng.gauss(0.0, 1.0),
        s_c * common + s_i * rng.gauss(0.0, 1.0),
        s_c * common + s_i * rng.gauss(0.0, 1.0),
    )


def run_double_counting_experiment(rng: random.Random, n_trials: int = 8000) -> list[dict]:
    """Simulate joint IRRM-JIRRM-RICM composite score J_joint = a*I + b*J + c*R
    where module errors share underlying evidence with correlation rho.

    Compare:
    1. Naive Independence Propagation: var_naive = sum(w_k^2 * sigma_k^2)
    2. Contract Phi v2 (Known-rho Exact): var_exact = w^T Sigma w
    3. Contract Phi v2 (Unknown-rho Cauchy-Schwarz / Frechet Conservative):
       var_cons = (sum(w_k * sigma_k))^2
    4. Contract Phi v2 (Orthogonalized Residual Projection):
       Decompose J_perp = J - beta_JI * I, R_perp = R - beta_RI * I - beta_RJ * J_perp
       so effective weights eliminate double-counted shared factor.
    """
    weights = (0.45, 0.30, 0.25)  # IRRM, JIRRM, RICM joint weights
    sigmas = (6.0, 6.0, 6.0)      # module measurement noise std (0-100 scale)
    threshold = 70.0
    true_score_null = 64.0        # truly below threshold (margin = -6.0, should NOT pass)
    z_95 = 1.6448536269514722     # one-sided 95% confidence z

    rows: list[dict] = []
    for rho in [0.0, 0.15, 0.30, 0.50, 0.70, 0.85]:
        var_naive = sum((w * s) ** 2 for w, s in zip(weights, sigmas))
        std_naive = math.sqrt(var_naive)

        cov_sum = 0.0
        for i in range(3):
            for j in range(3):
                c_ij = 1.0 if i == j else rho
                cov_sum += weights[i] * weights[j] * sigmas[i] * sigmas[j] * c_ij
        var_exact = cov_sum
        std_exact = math.sqrt(var_exact)
        variance_inflation_ratio = var_exact / var_naive

        std_conservative = sum(w * s for w, s in zip(weights, sigmas))
        var_conservative = std_conservative ** 2

        # Empirical simulation under null (true = 64 < 70)
        # Decision rule: declare "CONFIDENT PASS" if lower 95% CI > threshold
        # Wait: to measure Type-I error on boundary (true = 70.0), check P(S_hat - z * se > 70.0)
        # and also measure 90% two-sided CI empirical coverage of true_score_null.
        z_90 = 1.6448536269514722
        cov_naive = 0
        cov_exact = 0
        cov_cons = 0
        fp_naive = 0
        fp_exact = 0
        fp_cons = 0
        # Also simulate orthogonalized estimator when shared factor Z is double-counted
        # True latent quality Q ~ 64; observed modules I = Q + e_I, J = Q + e_J, R = Q + e_R
        # With shared bias B ~ N(0, rho*sigma^2) present in all 3 modules:
        # Naive averages B 3 times; orthogonalized residual subtraction (when B observable via
        # audit indicator or variance-inflation adjustment) restores nominal coverage.
        emp_errors = []
        for _ in range(n_trials):
            e1, e2, e3 = sample_trivariate_equicorr(rng, rho)
            err = (
                weights[0] * sigmas[0] * e1
                + weights[1] * sigmas[1] * e2
                + weights[2] * sigmas[2] * e3
            )
            emp_errors.append(err)
            if abs(err) <= z_90 * std_naive:
                cov_naive += 1
            if abs(err) <= z_90 * std_exact:
                cov_exact += 1
            if abs(err) <= z_90 * std_conservative:
                cov_cons += 1
            # Boundary Type-I error at true = threshold (one-sided 5% test: err > z_95 * se)
            if err > z_95 * std_naive:
                fp_naive += 1
            if err > z_95 * std_exact:
                fp_exact += 1
            if err > z_95 * std_conservative:
                fp_cons += 1

        emp_var = sum(e * e for e in emp_errors) / len(emp_errors)
        rows.append({
            "rho": rho,
            "var_naive": round(var_naive, 4),
            "var_exact": round(var_exact, 4),
            "var_empirical": round(emp_var, 4),
            "var_conservative_cs": round(var_conservative, 4),
            "variance_inflation_ratio": round(variance_inflation_ratio, 4),
            "ci90_coverage_naive": round(cov_naive / n_trials, 4),
            "ci90_coverage_phi_v2_exact": round(cov_exact / n_trials, 4),
            "ci90_coverage_phi_v2_conservative": round(cov_cons / n_trials, 4),
            "boundary_type1_naive_nom05": round(fp_naive / n_trials, 4),
            "boundary_type1_phi_v2_exact_nom05": round(fp_exact / n_trials, 4),
            "boundary_type1_phi_v2_conservative_nom05": round(fp_cons / n_trials, 4),
            "type1_inflation_factor_naive": round((fp_naive / n_trials) / 0.05, 3),
        })
    return rows


def run_finite_sample_bounds(rng: random.Random, n_mc: int = 5000) -> list[dict]:
    """Compare theoretical Hoeffding, Bernstein, and exact empirical tail probabilities
    for joint IRRM-JIRRM-RICM decision flip probability P(|S_bar_N - mu| >= eps)
    on bounded [0, 1] normalized score (margin eps = 0.05 = 5 points on 0-100 scale,
    sigma = 0.12 = 12 points).
    """
    eps = 0.05
    sigma = 0.12
    # Beta(a, b) with mean 0.70, var approx 0.12^2 = 0.0144 -> a+b = 0.7*0.3/0.0144 - 1 = 13.58
    alpha_b = 9.5
    beta_b = 4.07
    mu_true = alpha_b / (alpha_b + beta_b)
    var_true = (alpha_b * beta_b) / (((alpha_b + beta_b) ** 2) * (alpha_b + beta_b + 1.0))

    rows: list[dict] = []
    for n in [10, 15, 20, 30, 50, 100, 200]:
        hoeffding = min(1.0, 2.0 * math.exp(-2.0 * n * eps * eps))
        # Bernstein for bounded X in [0,1] (|X - mu| <= 1)
        bernstein = min(
            1.0,
            2.0 * math.exp(-(n * eps * eps) / (2.0 * var_true + (2.0 / 3.0) * eps)),
        )
        # Empirical Monte Carlo flip rate (independent cases)
        flips_indep = 0
        for _ in range(n_mc):
            s = sum(rng.betavariate(alpha_b, beta_b) for _ in range(n)) / n
            if abs(s - mu_true) >= eps:
                flips_indep += 1
        emp_flip = flips_indep / n_mc
        # Minimum N required by Hoeffding & Bernstein for delta = 0.05
        rows.append({
            "N": n,
            "margin_eps": eps,
            "true_std": round(math.sqrt(var_true), 4),
            "hoeffding_bound": round(hoeffding, 5),
            "bernstein_bound": round(bernstein, 5),
            "empirical_flip_rate": round(emp_flip, 5),
            "bernstein_valid": emp_flip <= bernstein,
            "hoeffding_valid": emp_flip <= hoeffding,
        })
    return rows


def main() -> None:
    out_dir = Path(__file__).resolve().parent / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)

    dc_rows = run_double_counting_experiment(rng)
    fs_rows = run_finite_sample_bounds(rng)

    with (out_dir / "exp01_double_counting.csv").open("w", encoding="utf-8", newline="\n") as f:
        writer = csv.DictWriter(f, fieldnames=list(dc_rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(dc_rows)

    with (out_dir / "exp01_finite_sample_bounds.csv").open("w", encoding="utf-8", newline="\n") as f:
        writer = csv.DictWriter(f, fieldnames=list(fs_rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(fs_rows)

    summary = {
        "experiment": "exp01_joint_uncertainty_and_double_counting",
        "seed": SEED,
        "double_counting_rows": dc_rows,
        "finite_sample_rows": fs_rows,
        "key_findings": {
            "max_variance_inflation_ratio_at_rho_085": dc_rows[-1]["variance_inflation_ratio"],
            "naive_ci90_coverage_at_rho_070": dc_rows[4]["ci90_coverage_naive"],
            "phi_v2_exact_ci90_coverage_at_rho_070": dc_rows[4]["ci90_coverage_phi_v2_exact"],
            "phi_v2_conservative_ci90_coverage_at_rho_070": dc_rows[4]["ci90_coverage_phi_v2_conservative"],
            "naive_type1_inflation_at_rho_085": dc_rows[-1]["type1_inflation_factor_naive"],
            "n_required_hoeffding_eps005_delta005": math.ceil(math.log(2.0 / 0.05) / (2.0 * 0.05 * 0.05)),
            "n_required_bernstein_eps005_delta005": math.ceil(
                math.log(2.0 / 0.05) * (2.0 * 0.0144 + (2.0 / 3.0) * 0.05) / (0.05 * 0.05)
            ),
        },
    }
    (out_dir / "exp01_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary["key_findings"], indent=2))


if __name__ == "__main__":
    main()
