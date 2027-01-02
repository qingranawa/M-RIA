"""Phase 4 Experiment 03: Online Inter-Temporal Policy Drift Recalibration (SEED=20270105).

Benchmarks Page-Hinkley/CUSUM + EWMA recalibration against static ex-ante IRRM
across stationary, gradual drift, abrupt structural break, slow regime switching,
rapid regime oscillation (failure mode), and tiny-stream N=10 regimes.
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
    OnlineDriftRecalibrator,
    brier_score,
    winkler_interval_score,
)

SEED = 20270105
OUT_DIR = Path(__file__).resolve().parent / "outputs"
SIGMA_BASE = 5.0
Z90 = 1.6448536269514722
HALF_WIDTH = Z90 * SIGMA_BASE
THRESHOLD_PASS = 60.0


def _prob_pass(mu: float, sd: float) -> float:
    return 0.5 * math.erfc((THRESHOLD_PASS - mu) / (sd * math.sqrt(2.0)))


def _drift_offset(regime: str, t: int) -> float:
    # t is 1-indexed
    if regime == "stationary":
        return 0.0
    if regime == "gradual_drift":
        return 0.35 * max(0, t - 15)
    if regime == "abrupt_break":
        return 12.0 if t >= 20 else 0.0
    if regime == "regime_switching_slow":
        return 10.0 if ((t - 1) // 20) % 2 == 1 else 0.0
    if regime == "rapid_oscillation_failure":
        return 10.0 if ((t - 1) // 3) % 2 == 1 else -10.0
    if regime == "tiny_stream_N10":
        return 12.0 if t >= 6 else 0.0
    raise ValueError(f"Unknown regime {regime}")


def run_experiment() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    n_reps = 120

    regimes = [
        ("stationary", 60, None),
        ("gradual_drift", 60, 16),
        ("abrupt_break", 60, 20),
        ("regime_switching_slow", 60, 21),
        ("rapid_oscillation_failure", 60, 4),
        ("tiny_stream_N10", 10, 6),
    ]

    rows: list[dict] = []
    for regime_name, horizon, break_t in regimes:
        brier_raw_sum = 0.0
        brier_adj_sum = 0.0
        winkler_raw_sum = 0.0
        winkler_adj_sum = 0.0
        cov_raw_sum = 0.0
        cov_adj_sum = 0.0
        false_alarm_runs = 0
        total_alerts = 0
        delays: list[int] = []
        first_false_alarm_steps: list[int] = []

        for _ in range(n_reps):
            recal = OnlineDriftRecalibrator(
                baseline_sigma=SIGMA_BASE,
                allowance_k=0.5,
                threshold_h=4.0,
                ewma_lambda=0.25,
                window_size=6,
            )
            p_raw_list, p_adj_list, y_bin_list = [], [], []
            lo_raw_list, hi_raw_list, lo_adj_list, hi_adj_list, y_cont_list = [], [], [], [], []

            for t in range(1, horizon + 1):
                raw_pred = 60.0 + rng.gauss(0.0, 4.0)
                drift = _drift_offset(regime_name, t)
                realized = raw_pred + drift + rng.gauss(0.0, SIGMA_BASE)

                adj_pred, lo_a, hi_a = recal.predict(raw_pred, HALF_WIDTH)
                lo_r, hi_r = raw_pred - HALF_WIDTH, raw_pred + HALF_WIDTH

                p_raw_list.append(_prob_pass(raw_pred, SIGMA_BASE))
                p_adj_list.append(_prob_pass(adj_pred, SIGMA_BASE * recal.scale_multiplier))
                y_bin_list.append(1 if realized >= THRESHOLD_PASS else 0)

                lo_raw_list.append(lo_r)
                hi_raw_list.append(hi_r)
                lo_adj_list.append(lo_a)
                hi_adj_list.append(hi_a)
                y_cont_list.append(realized)

                recal.update(raw_pred, realized)

            brier_raw_sum += brier_score(p_raw_list, y_bin_list)
            brier_adj_sum += brier_score(p_adj_list, y_bin_list)
            winkler_raw_sum += winkler_interval_score(lo_raw_list, hi_raw_list, y_cont_list, alpha=0.10)
            winkler_adj_sum += winkler_interval_score(lo_adj_list, hi_adj_list, y_cont_list, alpha=0.10)
            cov_raw_sum += sum(1 for lo, hi, y in zip(lo_raw_list, hi_raw_list, y_cont_list) if lo <= y <= hi) / horizon
            cov_adj_sum += sum(1 for lo, hi, y in zip(lo_adj_list, hi_adj_list, y_cont_list) if lo <= y <= hi) / horizon

            total_alerts += len(recal.alert_steps)
            if break_t is None:
                if recal.alert_steps:
                    false_alarm_runs += 1
                    first_false_alarm_steps.append(recal.alert_steps[0])
            else:
                pre_alerts = [s for s in recal.alert_steps if s < break_t]
                if pre_alerts:
                    false_alarm_runs += 1
                post_alerts = [s for s in recal.alert_steps if s >= break_t]
                if post_alerts:
                    delays.append(post_alerts[0] - break_t)

        w_raw = winkler_raw_sum / n_reps
        w_adj = winkler_adj_sum / n_reps
        b_raw = brier_raw_sum / n_reps
        b_adj = brier_adj_sum / n_reps
        rows.append(
            {
                "regime": regime_name,
                "horizon": horizon,
                "replications": n_reps,
                "mean_alerts_per_run": round(total_alerts / n_reps, 3),
                "false_alarm_run_rate": round(false_alarm_runs / n_reps, 4),
                "detection_rate_post_break": round(len(delays) / n_reps, 4) if break_t is not None else None,
                "mean_detection_delay_arl1": round(sum(delays) / len(delays), 2) if delays else None,
                "brier_raw": round(b_raw, 4),
                "brier_recalibrated": round(b_adj, 4),
                "winkler_raw": round(w_raw, 2),
                "winkler_recalibrated": round(w_adj, 2),
                "winkler_improvement_pct": round((1.0 - w_adj / w_raw) * 100.0, 2),
                "coverage_90_raw": round(cov_raw_sum / n_reps, 4),
                "coverage_90_recalibrated": round(cov_adj_sum / n_reps, 4),
            }
        )

    csv_path = OUT_DIR / "exp03_online_drift_recalibration.csv"
    with csv_path.open("w", encoding="utf-8", newline="\n") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "experiment": "exp03_online_drift_recalibration",
        "seed": SEED,
        "rows": rows,
    }
    json_path = OUT_DIR / "exp03_summary.json"
    json_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    res = run_experiment()
    print(f"exp03 complete: {len(res['rows'])} rows written.")
