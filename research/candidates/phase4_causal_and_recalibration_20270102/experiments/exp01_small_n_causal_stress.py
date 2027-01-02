"""Phase 4 Experiment 01: Small-N Causal Stress-Test Benchmarks (SEED=20270105).

Compares Synthetic Control + Fisher Permutation, DiD, ITS, and Hierarchical
Bayesian Shrinkage across 5 adverse micro-org regimes (pure Python stdlib).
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
    estimate_did,
    estimate_hierarchical_bayes_shrinkage,
    estimate_its,
    synthetic_control_permutation_test,
)

SEED = 20270105
OUT_DIR = Path(__file__).resolve().parent / "outputs"


def _sample_t(rng: random.Random, df: float) -> float:
    """Sample Student-t(df) using normal / sqrt(chi2/df) via stdlib gammavariate."""
    z = rng.gauss(0.0, 1.0)
    chi2 = rng.gammavariate(df / 2.0, 2.0)
    return z / math.sqrt(max(chi2 / df, 1e-12))


def _generate_panel(
    rng: random.Random,
    n_units: int,
    t0: int,
    t1: int,
    tau: float,
    regime: str,
) -> list[list[float]]:
    t_total = t0 + t1
    # Common latent factor with slight time trend
    f_t = [0.25 * t + rng.gauss(0.0, 1.0) for t in range(t_total)]
    if regime == "nonstationary_drift":
        for t in range(t0, t_total):
            dt = t - t0 + 1
            f_t[t] += 0.45 * (dt ** 1.6)

    panel: list[list[float]] = []
    for i in range(n_units):
        if regime == "convex_hull_failure" and i == 0:
            alpha_i = 18.0
            lam_i = 2.8
        else:
            alpha_i = rng.uniform(4.0, 12.0)
            lam_i = rng.uniform(-1.0, 1.0) if i > 0 else rng.uniform(-0.5, 0.5)

        series: list[float] = []
        for t in range(t_total):
            if regime == "heavy_tailed_t2":
                eps = 0.6 * _sample_t(rng, df=2.2)
            else:
                eps = rng.gauss(0.0, 0.8)
            y = alpha_i + lam_i * f_t[t] + eps
            if regime == "nonstationary_drift" and i == 0 and t >= t0:
                # Unit-specific nonlinear drift component challenges ITS/DiD
                y += 0.20 * (t - t0 + 1)
            if i == 0 and t >= t0:
                y += tau
            series.append(y)
        panel.append(series)
    return panel


def run_experiment() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)

    regimes = [
        ("clean_N12", 12, 10, 5, 60),
        ("clean_N20", 20, 10, 5, 60),
        ("clean_N30", 30, 10, 5, 60),
        ("insufficient_donors_J4", 5, 10, 5, 80),
        ("convex_hull_failure", 20, 10, 5, 60),
        ("heavy_tailed_t2", 20, 10, 5, 60),
        ("nonstationary_drift", 20, 10, 5, 60),
    ]

    rows: list[dict] = []
    for regime_name, n_units, t0, t1, n_reps in regimes:
        methods = ("SC_Perm", "DiD", "ITS", "HB_Shrink")
        stats = {
            m: {
                "null_reject": 0,
                "alt_reject": 0,
                "sq_err_alt": 0.0,
                "bias_alt": 0.0,
                "hull_viol": 0,
            }
            for m in methods
        }

        tau_alt = 2.5
        for _ in range(n_reps):
            # Null run (tau = 0)
            p_null = _generate_panel(rng, n_units, t0, t1, 0.0, regime_name)
            sc0 = synthetic_control_permutation_test(p_null, t0=t0, treated_idx=0)
            did0_att, did0_p = estimate_did(p_null, t0=t0, treated_idx=0)
            its0_att, its0_p = estimate_its(p_null[0], t0=t0)
            hb0_att, hb0_p = estimate_hierarchical_bayes_shrinkage(p_null, t0=t0, treated_idx=0)

            if sc0.p_value_rmspe_ratio <= 0.05:
                stats["SC_Perm"]["null_reject"] += 1
            if did0_p <= 0.05:
                stats["DiD"]["null_reject"] += 1
            if its0_p <= 0.05:
                stats["ITS"]["null_reject"] += 1
            if hb0_p <= 0.05:
                stats["HB_Shrink"]["null_reject"] += 1

            # Alternative run (tau = 2.5)
            p_alt = _generate_panel(rng, n_units, t0, t1, tau_alt, regime_name)
            sc1 = synthetic_control_permutation_test(p_alt, t0=t0, treated_idx=0)
            did1_att, did1_p = estimate_did(p_alt, t0=t0, treated_idx=0)
            its1_att, its1_p = estimate_its(p_alt[0], t0=t0)
            hb1_att, hb1_p = estimate_hierarchical_bayes_shrinkage(p_alt, t0=t0, treated_idx=0)

            for m_name, att, pval, hv in (
                ("SC_Perm", sc1.treated_fit.att_post, sc1.p_value_rmspe_ratio, sc1.treated_fit.convex_hull_violated),
                ("DiD", did1_att, did1_p, False),
                ("ITS", its1_att, its1_p, False),
                ("HB_Shrink", hb1_att, hb1_p, False),
            ):
                if pval <= 0.05:
                    stats[m_name]["alt_reject"] += 1
                err = att - tau_alt
                stats[m_name]["sq_err_alt"] += err * err
                stats[m_name]["bias_alt"] += err
                if hv:
                    stats[m_name]["hull_viol"] += 1

        for m_name in methods:
            st = stats[m_name]
            rows.append(
                {
                    "regime": regime_name,
                    "n_units": n_units,
                    "j_donors": n_units - 1,
                    "method": m_name,
                    "replications": n_reps,
                    "type1_error_at_005": round(st["null_reject"] / n_reps, 4),
                    "power_at_005": round(st["alt_reject"] / n_reps, 4),
                    "rmse_alt": round(math.sqrt(st["sq_err_alt"] / n_reps), 4),
                    "bias_alt": round(st["bias_alt"] / n_reps, 4),
                    "convex_hull_violation_rate": round(st["hull_viol"] / n_reps, 4),
                }
            )

    csv_path = OUT_DIR / "exp01_small_n_causal_stress.csv"
    with csv_path.open("w", encoding="utf-8", newline="\n") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "experiment": "exp01_small_n_causal_stress",
        "seed": SEED,
        "tau_alt": 2.5,
        "rows": rows,
    }
    json_path = OUT_DIR / "exp01_summary.json"
    json_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    res = run_experiment()
    print(f"exp01 complete: {len(res['rows'])} rows written.")
