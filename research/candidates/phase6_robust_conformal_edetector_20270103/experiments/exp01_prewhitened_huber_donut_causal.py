"""Phase 6 Experiment 01: Pre-Whitened Moving-Block Conformal, Donut-Window Ridge SDID,
and Huber/IRLS-Robust SDID vs Phase 5 Baselines.

Fixed SEED = 20270107, pure Python 3.11+ stdlib only.
Evaluates 6 regimes:
1. clean_N12
2. convex_hull_failure
3. nonstationary_drift (AR(1) phi=0.90 + divergent trends)
4. anticipation_shock_failure (out-of-hull loadings + 2-period pre-treatment anticipation)
5. heavy_tailed_t2 (Student-t_2 errors)
6. extreme_ar98_misspecified_donut (adversarial failure regime: AR(1) phi=0.98 + 4-period anticipation vs L_donut=2)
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
    conformal_time_inference,
    fit_ridge_ascm,
    fit_sdid,
)
from research.candidates.phase6_robust_conformal_edetector_20270103.reference_impl.mria_phase6_methods import (
    fit_donut_sdid_conformal,
    fit_huber_irls_sdid,
    fit_prewhitened_moving_block_conformal,
)

SEED = 20270107
OUT_DIR = Path(__file__).resolve().parent / "outputs"


def _sample_t(rng: random.Random, df: float) -> float:
    z = rng.gauss(0.0, 1.0)
    chi2 = sum(rng.gauss(0.0, 1.0) ** 2 for _ in range(int(df)))
    return z / math.sqrt(max(chi2 / df, 1e-8))


def _generate_panel(
    rng: random.Random,
    regime: str,
    tau_true: float,
) -> tuple[list[float], list[float], list[list[float]], list[list[float]]]:
    j_donors, t0, t1 = 11, 20, 4
    total_t = t0 + t1

    f1 = [math.sin(0.35 * t) * 2.0 + 0.15 * t for t in range(total_t)]
    f2 = [math.cos(0.25 * t) * 1.5 for t in range(total_t)]

    donors_full: list[list[float]] = []
    lam1 = [rng.uniform(0.5, 1.5) for _ in range(j_donors)]
    lam2 = [rng.uniform(-0.5, 1.0) for _ in range(j_donors)]
    alpha_d = [rng.uniform(-1.5, 1.5) for _ in range(j_donors)]

    for j in range(j_donors):
        row = []
        ar_e = 0.0
        for t in range(total_t):
            if regime == "heavy_tailed_t2":
                eps = _sample_t(rng, 2.0) * 0.7
            elif regime == "nonstationary_drift":
                ar_e = 0.90 * ar_e + rng.gauss(0.0, 0.8)
                eps = ar_e
            elif regime == "extreme_ar98_misspecified_donut":
                ar_e = 0.98 * ar_e + rng.gauss(0.0, 0.9)
                eps = ar_e
            else:
                eps = rng.gauss(0.0, 0.6)
            val = alpha_d[j] + lam1[j] * f1[t] + lam2[j] * f2[t] + eps
            if regime in ("nonstationary_drift", "extreme_ar98_misspecified_donut"):
                val += 0.12 * (lam1[j] - 1.0) * t
            row.append(val)
        donors_full.append(row)

    if regime == "convex_hull_failure":
        l1_tr, l2_tr, alpha_tr = 1.15, 0.4, 13.0
    elif regime == "anticipation_shock_failure":
        l1_tr, l2_tr, alpha_tr = 2.4, 1.6, 5.0
    elif regime == "extreme_ar98_misspecified_donut":
        l1_tr, l2_tr, alpha_tr = 1.8, 1.1, 4.0
    else:
        l1_tr, l2_tr, alpha_tr = 1.0, 0.25, 0.2

    tr_full = []
    ar_tr = 0.0
    for t in range(total_t):
        if regime == "heavy_tailed_t2":
            eps = _sample_t(rng, 2.0) * 0.7
        elif regime == "nonstationary_drift":
            ar_tr = 0.90 * ar_tr + rng.gauss(0.0, 0.8)
            eps = ar_tr
        elif regime == "extreme_ar98_misspecified_donut":
            ar_tr = 0.98 * ar_tr + rng.gauss(0.0, 0.9)
            eps = ar_tr
        else:
            eps = rng.gauss(0.0, 0.6)
        val = alpha_tr + l1_tr * f1[t] + l2_tr * f2[t] + eps
        if regime == "nonstationary_drift":
            val += 0.35 * t
        elif regime == "extreme_ar98_misspecified_donut":
            val += 0.45 * t
        if regime == "anticipation_shock_failure" and (t0 - 2 <= t < t0):
            val += 3.0
        elif regime == "extreme_ar98_misspecified_donut" and (t0 - 4 <= t < t0):
            val += 3.5  # 4-period anticipation defeats L_donut=2
        if t >= t0:
            val += tau_true
        tr_full.append(val)

    return (
        tr_full[:t0],
        tr_full[t0:],
        [row[:t0] for row in donors_full],
        [row[t0:] for row in donors_full],
    )


def run_experiment() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    regimes = [
        "clean_N12",
        "convex_hull_failure",
        "nonstationary_drift",
        "anticipation_shock_failure",
        "heavy_tailed_t2",
        "extreme_ar98_misspecified_donut",
    ]
    methods = [
        "P5_Ridge_ASCM",
        "P5_SDID",
        "P5_Conformal_Time",
        "P6_PreWhitened_MB_Conformal",
        "P6_Donut_Ridge_SDID",
        "P6_Huber_IRLS_SDID",
    ]
    reps = 50
    tau_alt = 2.5
    rows = []

    for regime in regimes:
        type1 = {m: 0 for m in methods}
        power = {m: 0 for m in methods}
        errs = {m: [] for m in methods}
        anti_det_null = 0
        anti_det_alt = 0
        phi_hats: list[float] = []

        for _ in range(reps):
            # Null run (tau = 0.0)
            tr_pre, tr_post, d_pre, d_post = _generate_panel(rng, regime, tau_true=0.0)
            ascm0 = fit_ridge_ascm(tr_pre, tr_post, d_pre, d_post)
            sdid0 = fit_sdid(tr_pre, tr_post, d_pre, d_post)
            conf0 = conformal_time_inference(tr_pre, tr_post, d_pre, d_post, alpha=0.05, method="sdid")
            pw0 = fit_prewhitened_moving_block_conformal(tr_pre, tr_post, d_pre, d_post, tau_null=0.0)
            dn0 = fit_donut_sdid_conformal(tr_pre, tr_post, d_pre, d_post, donut_length=2, tau_null=0.0)
            hb0 = fit_huber_irls_sdid(tr_pre, tr_post, d_pre, d_post, tau_null=0.0)

            # Conformal p-value for P5_Ridge_ASCM and P5_SDID using Phase 5 conformal_time_inference
            conf_ascm0 = conformal_time_inference(tr_pre, tr_post, d_pre, d_post, alpha=0.05, method="ridge_ascm")
            if conf_ascm0.p_value <= 0.05:
                type1["P5_Ridge_ASCM"] += 1
            if conf0.p_value <= 0.05:
                type1["P5_SDID"] += 1
                type1["P5_Conformal_Time"] += 1
            if pw0.reject_at_005:
                type1["P6_PreWhitened_MB_Conformal"] += 1
            if dn0.reject_at_005:
                type1["P6_Donut_Ridge_SDID"] += 1
            if hb0.reject_at_005:
                type1["P6_Huber_IRLS_SDID"] += 1
            if dn0.anticipation_detected:
                anti_det_null += 1
            phi_hats.append(pw0.phi_hat)

            # Alt run (tau = tau_alt)
            tr_pre1, tr_post1, d_pre1, d_post1 = _generate_panel(rng, regime, tau_true=tau_alt)
            ascm1 = fit_ridge_ascm(tr_pre1, tr_post1, d_pre1, d_post1)
            sdid1 = fit_sdid(tr_pre1, tr_post1, d_pre1, d_post1)
            conf1 = conformal_time_inference(tr_pre1, tr_post1, d_pre1, d_post1, alpha=0.05, method="sdid")
            conf_ascm1 = conformal_time_inference(tr_pre1, tr_post1, d_pre1, d_post1, alpha=0.05, method="ridge_ascm")
            pw1 = fit_prewhitened_moving_block_conformal(tr_pre1, tr_post1, d_pre1, d_post1, tau_null=0.0)
            dn1 = fit_donut_sdid_conformal(tr_pre1, tr_post1, d_pre1, d_post1, donut_length=2, tau_null=0.0)
            hb1 = fit_huber_irls_sdid(tr_pre1, tr_post1, d_pre1, d_post1, tau_null=0.0)

            if conf_ascm1.p_value <= 0.05:
                power["P5_Ridge_ASCM"] += 1
            if conf1.p_value <= 0.05:
                power["P5_SDID"] += 1
                power["P5_Conformal_Time"] += 1
            if pw1.reject_at_005:
                power["P6_PreWhitened_MB_Conformal"] += 1
            if dn1.reject_at_005:
                power["P6_Donut_Ridge_SDID"] += 1
            if hb1.reject_at_005:
                power["P6_Huber_IRLS_SDID"] += 1
            if dn1.anticipation_detected:
                anti_det_alt += 1

            errs["P5_Ridge_ASCM"].append(ascm1.tau_hat - tau_alt)
            errs["P5_SDID"].append(sdid1.tau_hat - tau_alt)
            errs["P5_Conformal_Time"].append(sdid1.tau_hat - tau_alt)
            errs["P6_PreWhitened_MB_Conformal"].append(pw1.tau_hat - tau_alt)
            errs["P6_Donut_Ridge_SDID"].append(dn1.tau_hat - tau_alt)
            errs["P6_Huber_IRLS_SDID"].append(hb1.tau_hat - tau_alt)

        for m in methods:
            es = errs[m]
            bias = sum(es) / len(es)
            rmse = math.sqrt(sum(e * e for e in es) / len(es))
            rows.append(
                {
                    "regime": regime,
                    "method": m,
                    "replications": reps,
                    "tau_alt": tau_alt,
                    "type1_error_at_005": round(type1[m] / reps, 4),
                    "power_at_005": round(power[m] / reps, 4),
                    "bias_alt": round(bias, 4),
                    "rmse_alt": round(rmse, 4),
                    "anticipation_detection_rate": (
                        round(0.5 * (anti_det_null + anti_det_alt) / reps, 4)
                        if m == "P6_Donut_Ridge_SDID"
                        else None
                    ),
                    "mean_phi_hat": (
                        round(sum(phi_hats) / len(phi_hats), 4)
                        if m == "P6_PreWhitened_MB_Conformal"
                        else None
                    ),
                }
            )

    csv_path = OUT_DIR / "exp01_prewhitened_huber_donut_causal.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "experiment": "exp01_prewhitened_huber_donut_causal",
        "seed": SEED,
        "replications": reps,
        "regimes": regimes,
        "rows": rows,
    }
    json_path = OUT_DIR / "exp01_summary.json"
    json_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    s = run_experiment()
    print(f"exp01 complete: {len(s['rows'])} rows")
