"""Phase 5 Experiment 01: ASCM vs SDID vs Conformal-Time vs Simplex SC & DiD.

Fixed SEED = 20270106, pure Python 3.11+ stdlib only.
Evaluates 6 regimes including convex_hull_failure, small_donor_J4_long_T24,
clean_N12, heavy_tailed_t2, nonstationary_drift, and anticipation_shock_failure.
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
    fit_simplex_sc_weights,
)

SEED = 20270106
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
    if regime == "small_donor_J4_long_T24":
        j_donors, t0, t1 = 4, 20, 4
    else:
        j_donors, t0, t1 = 11, 16, 4
    total_t = t0 + t1

    # Two latent time factors
    f1 = [math.sin(0.35 * t) * 2.0 + 0.15 * t for t in range(total_t)]
    f2 = [math.cos(0.25 * t) * 1.5 for t in range(total_t)]

    # Donor factor loadings and unit fixed effects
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
            else:
                eps = rng.gauss(0.0, 0.6)
            val = alpha_d[j] + lam1[j] * f1[t] + lam2[j] * f2[t] + eps
            if regime == "nonstationary_drift":
                val += 0.12 * (lam1[j] - 1.0) * t
            row.append(val)
        donors_full.append(row)

    # Treated unit
    if regime == "convex_hull_failure":
        # Treated unit lies +13.0 strictly above all donors (100% convex hull violation)
        l1_tr, l2_tr, alpha_tr = 1.15, 0.4, 13.0
    elif regime == "small_donor_J4_long_T24":
        l1_tr, l2_tr, alpha_tr = 1.05, 0.35, 3.0
    elif regime == "anticipation_shock_failure":
        # Extreme factor loading outside donor range + anticipation shock in t0-2, t0-1
        l1_tr, l2_tr, alpha_tr = 2.4, 1.6, 5.0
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
        else:
            eps = rng.gauss(0.0, 0.6)
        val = alpha_tr + l1_tr * f1[t] + l2_tr * f2[t] + eps
        if regime == "nonstationary_drift":
            val += 0.35 * t  # Divergent trend
        if regime == "anticipation_shock_failure" and (t0 - 2 <= t < t0):
            val += 3.0  # Pre-treatment anticipation contamination
        if t >= t0:
            val += tau_true
        tr_full.append(val)

    y_tr_pre, y_tr_post = tr_full[:t0], tr_full[t0:]
    y_d_pre = [r[:t0] for r in donors_full]
    y_d_post = [r[t0:] for r in donors_full]
    return y_tr_pre, y_tr_post, y_d_pre, y_d_post


def _did_estimate(
    y_tr_pre: list[float],
    y_tr_post: list[float],
    y_d_pre: list[list[float]],
    y_d_post: list[list[float]],
) -> tuple[float, float]:
    tr_diff = (sum(y_tr_post) / len(y_tr_post)) - (sum(y_tr_pre) / len(y_tr_pre))
    d_diffs = [
        (sum(y_d_post[j]) / len(y_d_post[j])) - (sum(y_d_pre[j]) / len(y_d_pre[j]))
        for j in range(len(y_d_pre))
    ]
    d_mean = sum(d_diffs) / len(d_diffs)
    tau = tr_diff - d_mean
    # Simple spatial rank p-value for DiD placebo
    abs_tau = abs(tau)
    count_ge = 1 + sum(1 for dd in d_diffs if abs(dd - d_mean) >= abs_tau - 1e-12)
    p_val = count_ge / (len(d_diffs) + 1)
    return tau, p_val


def _spatial_placebo_p(
    y_tr_pre: list[float],
    y_tr_post: list[float],
    y_d_pre: list[list[float]],
    y_d_post: list[list[float]],
) -> tuple[float, float]:
    """Simplex SC estimate + exact spatial placebo p-value (min achievable p = 1/(J+1))."""
    j_count = len(y_d_pre)
    t1 = len(y_tr_post)
    w, _ = fit_simplex_sc_weights(y_tr_pre, y_d_pre, l2_reg=1e-4, max_iter=250, with_intercept=False)
    y_hat_post = [sum(w[j] * y_d_post[j][t] for j in range(j_count)) for t in range(t1)]
    tau_tr = sum(y_tr_post[t] - y_hat_post[t] for t in range(t1)) / t1
    pre_res = [y_tr_pre[t] - sum(w[j] * y_d_pre[j][t] for j in range(j_count)) for t in range(len(y_tr_pre))]
    pre_rms = max(math.sqrt(sum(r * r for r in pre_res) / len(pre_res)), 1e-6)
    ratio_tr = abs(tau_tr) / pre_rms

    # Spatial placebos
    all_pre = [y_tr_pre] + list(y_d_pre)
    all_post = [y_tr_post] + list(y_d_post)
    count_ge = 1
    for p_idx in range(1, j_count + 1):
        others_pre = [all_pre[k] for k in range(j_count + 1) if k != p_idx]
        others_post = [all_post[k] for k in range(j_count + 1) if k != p_idx]
        wp, _ = fit_simplex_sc_weights(all_pre[p_idx], others_pre, l2_reg=1e-4, max_iter=150, with_intercept=False)
        yh = [sum(wp[k] * others_post[k][t] for k in range(j_count)) for t in range(t1)]
        tp = sum(all_post[p_idx][t] - yh[t] for t in range(t1)) / t1
        pr = [all_pre[p_idx][t] - sum(wp[k] * others_pre[k][t] for k in range(j_count)) for t in range(len(y_tr_pre))]
        p_rms = max(math.sqrt(sum(r * r for r in pr) / len(pr)), 1e-6)
        if abs(tp) / p_rms >= ratio_tr - 1e-12:
            count_ge += 1
    return tau_tr, count_ge / (j_count + 1)


def run_experiment() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    regimes = [
        ("convex_hull_failure", 2.5, 40),
        ("small_donor_J4_long_T24", 2.5, 50),
        ("clean_N12", 2.0, 40),
        ("heavy_tailed_t2", 2.5, 40),
        ("nonstationary_drift", 2.5, 40),
        ("anticipation_shock_failure", 2.5, 40),
    ]

    rows = []
    for regime, tau_alt, reps in regimes:
        j_donors = 4 if regime == "small_donor_J4_long_T24" else 11
        t_total = 24 if regime == "small_donor_J4_long_T24" else 20

        # Track stats for each method
        methods = ["Simplex_SC", "Ridge_ASCM", "SDID", "DiD", "Conformal_Time"]
        errs_alt: dict[str, list[float]] = {m: [] for m in methods}
        rej_null: dict[str, int] = {m: 0 for m in methods}
        rej_alt: dict[str, int] = {m: 0 for m in methods}
        ch_viols = 0
        ascm_neg_l1: list[float] = []

        for _ in range(reps):
            # Null draw (tau = 0)
            y_tr_pre0, y_tr_post0, y_d_pre0, y_d_post0 = _generate_panel(rng, regime, 0.0)
            _, p_sc0 = _spatial_placebo_p(y_tr_pre0, y_tr_post0, y_d_pre0, y_d_post0)
            _, p_did0 = _did_estimate(y_tr_pre0, y_tr_post0, y_d_pre0, y_d_post0)
            conf0 = conformal_time_inference(y_tr_pre0, y_tr_post0, y_d_pre0, y_d_post0, alpha=0.05)
            conf_ascm0 = conformal_time_inference(
                y_tr_pre0, y_tr_post0, y_d_pre0, y_d_post0, alpha=0.05, method="ridge_ascm"
            )
            if p_sc0 <= 0.05 + 1e-12:
                rej_null["Simplex_SC"] += 1
            if p_did0 <= 0.05 + 1e-12:
                rej_null["DiD"] += 1
            if conf0.reject_at_005:
                rej_null["Conformal_Time"] += 1
                rej_null["SDID"] += 1  # SDID paired with conformal-time inference
            if conf_ascm0.reject_at_005:
                rej_null["Ridge_ASCM"] += 1

            # Alternative draw (tau = tau_alt)
            y_tr_pre1, y_tr_post1, y_d_pre1, y_d_post1 = _generate_panel(rng, regime, tau_alt)
            tau_sc, p_sc1 = _spatial_placebo_p(y_tr_pre1, y_tr_post1, y_d_pre1, y_d_post1)
            ascm_res = fit_ridge_ascm(y_tr_pre1, y_tr_post1, y_d_pre1, y_d_post1)
            sdid_res = fit_sdid(y_tr_pre1, y_tr_post1, y_d_pre1, y_d_post1)
            tau_did, p_did1 = _did_estimate(y_tr_pre1, y_tr_post1, y_d_pre1, y_d_post1)
            conf1 = conformal_time_inference(y_tr_pre1, y_tr_post1, y_d_pre1, y_d_post1, alpha=0.05)
            conf_ascm1 = conformal_time_inference(
                y_tr_pre1, y_tr_post1, y_d_pre1, y_d_post1, alpha=0.05, method="ridge_ascm"
            )

            if ascm_res.convex_hull_violated:
                ch_viols += 1
            ascm_neg_l1.append(ascm_res.negative_weight_l1)

            errs_alt["Simplex_SC"].append(tau_sc - tau_alt)
            errs_alt["Ridge_ASCM"].append(ascm_res.tau_hat - tau_alt)
            errs_alt["SDID"].append(sdid_res.tau_hat - tau_alt)
            errs_alt["DiD"].append(tau_did - tau_alt)
            errs_alt["Conformal_Time"].append(conf1.tau_hat - tau_alt)

            if p_sc1 <= 0.05 + 1e-12:
                rej_alt["Simplex_SC"] += 1
            if p_did1 <= 0.05 + 1e-12:
                rej_alt["DiD"] += 1
            if conf1.reject_at_005:
                rej_alt["Conformal_Time"] += 1
                rej_alt["SDID"] += 1
            if conf_ascm1.reject_at_005:
                rej_alt["Ridge_ASCM"] += 1

        for m in methods:
            es = errs_alt[m]
            bias = sum(es) / len(es)
            rmse = math.sqrt(sum(e * e for e in es) / len(es))
            rows.append({
                "regime": regime,
                "method": m,
                "j_donors": j_donors,
                "t_total": t_total,
                "tau_alt": tau_alt,
                "replications": reps,
                "bias_alt": round(bias, 4),
                "rmse_alt": round(rmse, 4),
                "type1_error_at_005": round(rej_null[m] / reps, 4),
                "power_at_005": round(rej_alt[m] / reps, 4),
                "convex_hull_violation_rate": round(ch_viols / reps, 4),
                "mean_neg_weight_l1": round(sum(ascm_neg_l1) / len(ascm_neg_l1), 4) if m == "Ridge_ASCM" else 0.0,
            })

    csv_path = OUT_DIR / "exp01_ascm_sdid_conformal.csv"
    with csv_path.open("w", encoding="utf-8", newline="\n") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "experiment": "exp01_ascm_sdid_conformal_benchmark",
        "seed": SEED,
        "rows": rows,
    }
    json_path = OUT_DIR / "exp01_summary.json"
    json_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    res = run_experiment()
    print(f"exp01 done: {len(res['rows'])} rows")
