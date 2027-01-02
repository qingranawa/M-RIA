"""Phase 6 Experiment 03: Resettable E-Detector Anti-Chatter Online Drift Gate Benchmark.

Fixed SEED = 20270107, pure Python 3.11+ stdlib only.
Compares P5_Anytime_EProcess, P5_Hysteresis_Deadband_CUSUM, P6_PageCUSUM_EDetector,
and P6_SR_EDetector across 6 regimes:
stationary, early_abrupt_break (t=10), late_abrupt_break (t=35), gradual_drift,
rapid_oscillation, and tiny_stream_N10.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research.candidates.phase5_ascm_joint_bounds_and_antichatter_20270103.reference_impl.mria_phase5_methods import (
    AnytimeEProcessDriftGate,
    HysteresisDeadbandCUSUMGate,
    winkler_interval_score,
)
from research.candidates.phase6_robust_conformal_edetector_20270103.reference_impl.mria_phase6_methods import (
    ResettableEDetectorGate,
)

SEED = 20270107
OUT_DIR = Path(__file__).resolve().parent / "outputs"


def _generate_stream(rng: random.Random, regime: str, sigma0: float = 2.0) -> tuple[list[tuple[float, float]], int | None]:
    horizon = 10 if regime == "tiny_stream_N10" else 60
    break_t: int | None = None
    stream: list[tuple[float, float]] = []
    for t in range(1, horizon + 1):
        y_ante = 50.0 + rng.gauss(0.0, 3.0)
        if regime == "stationary":
            drift = 0.0
        elif regime == "early_abrupt_break":
            break_t = 10
            drift = 5.0 if t >= break_t else 0.0
        elif regime == "late_abrupt_break":
            break_t = 35
            drift = 5.0 if t >= break_t else 0.0
        elif regime == "gradual_drift":
            break_t = 16
            drift = 0.18 * max(0, t - 15)
        elif regime == "rapid_oscillation":
            break_t = 5
            block = (t - 1) // 4
            drift = 4.0 if (block % 2 == 0) else -4.0
        elif regime == "tiny_stream_N10":
            break_t = 5
            drift = 3.5 if t >= break_t else 0.0
        else:
            raise ValueError(f"Unknown regime: {regime}")
        y_post = y_ante + drift + rng.gauss(0.0, sigma0)
        stream.append((y_ante, y_post))
    return stream, break_t


def run_experiment() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    sigma0 = 2.0
    z90 = 1.6448536269514722
    reps = 150

    regimes = [
        "stationary",
        "early_abrupt_break",
        "late_abrupt_break",
        "gradual_drift",
        "rapid_oscillation",
        "tiny_stream_N10",
    ]
    gate_names = [
        "P5_Anytime_EProcess",
        "P5_Hysteresis_Deadband_CUSUM",
        "P6_PageCUSUM_EDetector",
        "P6_SR_EDetector",
    ]
    rows = []

    for regime in regimes:
        horizon = 10 if regime == "tiny_stream_N10" else 60
        raw_winks_all = 0.0
        raw_cov_all = 0

        sum_winks = {g: 0.0 for g in gate_names}
        sum_cov = {g: 0 for g in gate_names}
        false_alarm_runs = {g: 0 for g in gate_names}
        total_alerts = {g: 0 for g in gate_names}
        post_break_detected = {g: 0 for g in gate_names}
        delays: dict[str, list[int]] = {g: [] for g in gate_names}
        cons_wide_steps = {g: 0 for g in gate_names}

        for _ in range(reps):
            stream, break_t = _generate_stream(rng, regime, sigma0=sigma0)
            for y_a, y_p in stream:
                lo_r = y_a - z90 * sigma0
                hi_r = y_a + z90 * sigma0
                raw_winks_all += winkler_interval_score(y_p, lo_r, hi_r, alpha=0.10)
                if lo_r <= y_p <= hi_r:
                    raw_cov_all += 1

            gates = {
                "P5_Anytime_EProcess": AnytimeEProcessDriftGate(sigma0=sigma0),
                "P5_Hysteresis_Deadband_CUSUM": HysteresisDeadbandCUSUMGate(sigma0=sigma0),
                "P6_PageCUSUM_EDetector": ResettableEDetectorGate(
                    sigma0=sigma0, variant="page_cusum", threshold=85.0
                ),
                "P6_SR_EDetector": ResettableEDetectorGate(
                    sigma0=sigma0, variant="shiryaev_roberts", threshold=550.0
                ),
            }

            for gname, gate in gates.items():
                run_fa = False
                first_post_alarm: int | None = None
                for t_idx, (y_a, y_p) in enumerate(stream, start=1):
                    if hasattr(gate, "update"):
                        st = gate.update(y_a, y_p)
                        lo_p, hi_p = st.pred_low, st.pred_high
                        is_alarm = bool(st.alarm)
                    else:
                        st = gate.step(y_a, y_p)
                        lo_p, hi_p = st.lower_90, st.upper_90
                        is_alarm = bool(st.alert)
                    sum_winks[gname] += winkler_interval_score(y_p, lo_p, hi_p, alpha=0.10)
                    if lo_p <= y_p <= hi_p:
                        sum_cov[gname] += 1
                    if getattr(st, "mode", "") == "CONSERVATIVE_WIDE":
                        cons_wide_steps[gname] += 1
                    if is_alarm:
                        total_alerts[gname] += 1
                        if break_t is None or t_idx < break_t:
                            run_fa = True
                        elif first_post_alarm is None:
                            first_post_alarm = t_idx - break_t
                if run_fa:
                    false_alarm_runs[gname] += 1
                if break_t is not None and first_post_alarm is not None:
                    post_break_detected[gname] += 1
                    delays[gname].append(first_post_alarm)

        raw_mean_wink = raw_winks_all / (reps * horizon)
        raw_cov_rate = raw_cov_all / (reps * horizon)

        for gname in gate_names:
            mean_w = sum_winks[gname] / (reps * horizon)
            imp_pct = (raw_mean_wink - mean_w) / max(raw_mean_wink, 1e-12) * 100.0
            rows.append(
                {
                    "regime": regime,
                    "gate": gname,
                    "horizon": horizon,
                    "replications": reps,
                    "raw_mean_winkler": round(raw_mean_wink, 4),
                    "raw_90_coverage": round(raw_cov_rate, 4),
                    "mean_winkler": round(mean_w, 4),
                    "winkler_improvement_pct_vs_raw": round(imp_pct, 2),
                    "empirical_90_coverage": round(sum_cov[gname] / (reps * horizon), 4),
                    "pre_break_or_stationary_far": round(false_alarm_runs[gname] / reps, 4),
                    "mean_alerts_per_run": round(total_alerts[gname] / reps, 4),
                    "post_break_detection_rate": (
                        round(post_break_detected[gname] / reps, 4) if regime != "stationary" else None
                    ),
                    "arl1_mean_delay": (
                        round(sum(delays[gname]) / len(delays[gname]), 2) if delays[gname] else None
                    ),
                    "conservative_wide_pct": round(cons_wide_steps[gname] / (reps * horizon) * 100.0, 2),
                }
            )

    csv_path = OUT_DIR / "exp03_resettable_edetector_drift.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "experiment": "exp03_resettable_edetector_drift",
        "seed": SEED,
        "replications": reps,
        "regimes": regimes,
        "rows": rows,
    }
    json_path = OUT_DIR / "exp03_summary.json"
    json_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    s = run_experiment()
    print(f"exp03 complete: {len(s['rows'])} rows")
