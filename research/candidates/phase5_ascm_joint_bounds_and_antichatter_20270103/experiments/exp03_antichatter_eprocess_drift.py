"""Phase 5 Experiment 03: Anti-Chatter, Stationary-Safe Online Drift Gate Benchmark.

Fixed SEED = 20270106, pure Python 3.11+ stdlib only.
Compares Raw_Unrecalibrated, Phase4_CUSUM_EWMA, Anytime_EProcess, and Hysteresis_Deadband_CUSUM
across stationary, abrupt_break, gradual_drift, rapid_oscillation, and tiny_stream_N10.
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
    Phase4BaselineDriftGate,
    winkler_interval_score,
)

SEED = 20270106
OUT_DIR = Path(__file__).resolve().parent / "outputs"


def _generate_stream(rng: random.Random, regime: str, sigma0: float = 2.0) -> tuple[list[tuple[float, float]], int | None]:
    horizon = 10 if regime == "tiny_stream_N10" else 60
    break_t: int | None = None
    stream: list[tuple[float, float]] = []
    for t in range(1, horizon + 1):
        y_ante = 50.0 + rng.gauss(0.0, 3.0)
        if regime == "stationary":
            drift = 0.0
        elif regime == "abrupt_break":
            break_t = 25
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
    reps = 120

    regimes = [
        "stationary",
        "abrupt_break",
        "gradual_drift",
        "rapid_oscillation",
        "tiny_stream_N10",
    ]
    rows = []

    for regime in regimes:
        horizon = 10 if regime == "tiny_stream_N10" else 60
        raw_winks_all = 0.0
        raw_cov_all = 0

        gate_names = ["Phase4_CUSUM_EWMA", "Anytime_EProcess", "Hysteresis_Deadband_CUSUM"]
        sum_winks = {g: 0.0 for g in gate_names}
        sum_cov = {g: 0 for g in gate_names}
        false_alarm_runs = {g: 0 for g in gate_names}
        total_alerts = {g: 0 for g in gate_names}
        post_break_detected = {g: 0 for g in gate_names}
        delays: dict[str, list[int]] = {g: [] for g in gate_names}
        cons_wide_steps = {g: 0 for g in gate_names}

        for _ in range(reps):
            stream, break_t = _generate_stream(rng, regime, sigma0=sigma0)
            for y_ante, y_post in stream:
                lo = y_ante - z90 * sigma0
                hi = y_ante + z90 * sigma0
                raw_winks_all += winkler_interval_score(y_post, lo, hi, alpha=0.10)
                if lo <= y_post <= hi:
                    raw_cov_all += 1

            gates = {
                "Phase4_CUSUM_EWMA": Phase4BaselineDriftGate(sigma0=sigma0),
                "Anytime_EProcess": AnytimeEProcessDriftGate(sigma0=sigma0, alpha=0.05, cooldown=6),
                "Hysteresis_Deadband_CUSUM": HysteresisDeadbandCUSUMGate(sigma0=sigma0, cooldown=6),
            }

            for gname, gate in gates.items():
                had_pre_alarm = False
                first_post_delay: int | None = None
                for idx, (y_ante, y_post) in enumerate(stream, start=1):
                    out = gate.step(y_ante, y_post)
                    sum_winks[gname] += out.winkler_90
                    if out.lower_90 <= y_post <= out.upper_90:
                        sum_cov[gname] += 1
                    if out.mode == "CONSERVATIVE_WIDE":
                        cons_wide_steps[gname] += 1
                    if out.alert:
                        total_alerts[gname] += 1
                        if break_t is None or idx < break_t:
                            had_pre_alarm = True
                        elif first_post_delay is None:
                            first_post_delay = idx - break_t
                if had_pre_alarm:
                    false_alarm_runs[gname] += 1
                if first_post_delay is not None:
                    post_break_detected[gname] += 1
                    delays[gname].append(first_post_delay)

        raw_mean_wink = raw_winks_all / (reps * horizon)
        raw_cov = raw_cov_all / (reps * horizon)

        rows.append({
            "regime": regime,
            "method": "Raw_Unrecalibrated",
            "horizon": horizon,
            "replications": reps,
            "mean_winkler_90": round(raw_mean_wink, 4),
            "winkler_improvement_vs_raw_pct": 0.0,
            "coverage_90": round(raw_cov, 4),
            "false_alarm_run_rate": 0.0,
            "mean_alerts_per_run": 0.0,
            "detection_rate_post_break": None,
            "mean_detection_delay_arl1": None,
            "conservative_wide_step_rate": 0.0,
        })

        for gname in gate_names:
            mw = sum_winks[gname] / (reps * horizon)
            imp = 100.0 * (raw_mean_wink - mw) / max(raw_mean_wink, 1e-12)
            rows.append({
                "regime": regime,
                "method": gname,
                "horizon": horizon,
                "replications": reps,
                "mean_winkler_90": round(mw, 4),
                "winkler_improvement_vs_raw_pct": round(imp, 2),
                "coverage_90": round(sum_cov[gname] / (reps * horizon), 4),
                "false_alarm_run_rate": round(false_alarm_runs[gname] / reps, 4),
                "mean_alerts_per_run": round(total_alerts[gname] / reps, 3),
                "detection_rate_post_break": None if regime == "stationary" else round(post_break_detected[gname] / reps, 4),
                "mean_detection_delay_arl1": None if not delays[gname] else round(sum(delays[gname]) / len(delays[gname]), 2),
                "conservative_wide_step_rate": round(cons_wide_steps[gname] / (reps * horizon), 4),
            })

    csv_path = OUT_DIR / "exp03_antichatter_eprocess_drift.csv"
    with csv_path.open("w", encoding="utf-8", newline="\n") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "experiment": "exp03_antichatter_eprocess_drift",
        "seed": SEED,
        "rows": rows,
    }
    json_path = OUT_DIR / "exp03_summary.json"
    json_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    res = run_experiment()
    print(f"exp03 done: {len(res['rows'])} rows")
