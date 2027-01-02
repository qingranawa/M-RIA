"""P2b Candidate Module: Micro-Organization Ex-Ante / Ex-Post Impact Calibration Toolkit.

Scientific Status:
    Candidate pre-research methodology & computational toolkit
    (理论证明 / 计算验证 / 模拟验证).
    Explicitly remains within pre-research methodology scope:
      - Does NOT launch RICM-2.
      - Does NOT select a formal RICM aggregation function.
      - Does NOT claim real empirical validation or modify frozen baselines.
"""
from __future__ import annotations

import csv
import json
import math
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SEED = 20270102


def _binom_cdf(k: int, n: int, p: float) -> float:
    """Exact binomial CDF P(X <= k) for X ~ Binomial(n, p)."""
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 1.0 if k >= n else 0.0
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    total = 0.0
    log_p = math.log(p)
    log_q = math.log(1.0 - p)
    lg_n1 = math.lgamma(n + 1)
    for j in range(k + 1):
        log_pmf = lg_n1 - math.lgamma(j + 1) - math.lgamma(n - j + 1) + j * log_p + (n - j) * log_q
        total += math.exp(log_pmf)
    return min(1.0, max(0.0, total))


def clopper_pearson_upper_under_detection(
    k: int,
    n: int,
    q_det: float = 1.0,
    alpha: float = 0.05,
    l0_tolerance: float = 0.05,
) -> dict[str, Any]:
    """Exact one-sided (1 - alpha) Clopper-Pearson upper bound adjusted for detection rate q_det.

    When k == 0, p_obs_upper = 1 - alpha^(1/n) is exact in closed form.
    When k > 0, solves P(Binomial(n, p) <= k) = alpha via 60-step bisection.
    True harm rate upper bound is min(1.0, p_obs_upper / q_det).
    Explicitly guards against the 'zero reports -> KNOWN(L0)' fallacy.
    """
    if n <= 0 or not (0 <= k <= n):
        raise ValueError(f"Invalid (k={k}, n={n})")
    if not (0.0 < q_det <= 1.0):
        raise ValueError(f"q_det must be in (0, 1], got {q_det}")
    if not (0.0 < alpha < 1.0):
        raise ValueError(f"alpha must be in (0, 1), got {alpha}")

    if k == n:
        p_obs_upper = 1.0
    elif k == 0:
        p_obs_upper = 1.0 - (alpha ** (1.0 / n))
    else:
        lo, hi = k / n, 1.0
        for _ in range(60):
            mid = 0.5 * (lo + hi)
            if _binom_cdf(k, n, mid) > alpha:
                lo = mid
            else:
                hi = mid
        p_obs_upper = hi

    p_true_upper = min(1.0, p_obs_upper / q_det)
    known_l0_allowed = (k == 0) and (p_true_upper <= l0_tolerance)
    return {
        "k": k,
        "n": n,
        "q_det": q_det,
        "alpha": alpha,
        "p_obs_upper": round(p_obs_upper, 6),
        "p_true_upper": round(p_true_upper, 6),
        "p_true_upper_pct": round(100.0 * p_true_upper, 2),
        "known_l0_allowed": known_l0_allowed,
        "recommended_ricm_state": "KNOWN(L0)" if known_l0_allowed else "BOUNDED_OR_UNKNOWN_DO_NOT_ENCODE_KNOWN_L0",
    }


def exact_one_sample_binomial_mde(
    n: int,
    p0: float = 0.05,
    alpha: float = 0.05,
    target_power: float = 0.80,
) -> dict[str, Any]:
    """Compute exact minimum detectable upward effect (MDE) for a small-N micro-organization.

    Uses exact one-sided upper-tail binomial test of H0: p <= p0 vs H1: p > p0 at level alpha.
    Finds smallest critical count c such that P(X >= c | p0) <= alpha, then finds smallest
    p1 > p0 such that P(X >= c | p1) >= target_power via bisection.
    """
    if n <= 0 or not (0.0 < p0 < 1.0):
        raise ValueError(f"Invalid n={n}, p0={p0}")
    # Smallest critical value c with P(X >= c | p0) <= alpha
    c_crit = n + 1
    actual_alpha = 0.0
    for c in range(0, n + 1):
        tail = 1.0 - _binom_cdf(c - 1, n, p0) if c > 0 else 1.0
        if tail <= alpha + 1e-12:
            c_crit = c
            actual_alpha = tail
            break

    if c_crit > n:
        return {
            "n": n,
            "p0": p0,
            "alpha": alpha,
            "target_power": target_power,
            "feasible": False,
            "c_crit": None,
            "actual_alpha": 0.0,
            "p1_mde": None,
            "mde_pp": None,
            "relative_multiplier": None,
            "status": "INFEASIBLE",
        }

    # Check if even p1 = 0.9999 achieves target_power
    lo, hi = p0, 1.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        pwr = 1.0 - _binom_cdf(c_crit - 1, n, mid) if c_crit > 0 else 1.0
        if pwr >= target_power:
            hi = mid
        else:
            lo = mid
    p1 = hi
    mde_pp = (p1 - p0) * 100.0
    return {
        "n": n,
        "p0": p0,
        "alpha": alpha,
        "target_power": target_power,
        "feasible": True,
        "c_crit": c_crit,
        "actual_alpha": round(actual_alpha, 6),
        "p1_mde": round(p1, 6),
        "mde_pp": round(mde_pp, 2),
        "relative_multiplier": round(p1 / p0, 2),
        "status": "LOW_POWER_MICRO_ORG" if mde_pp >= 10.0 else "MODERATE_OR_HIGH_POWER",
    }


@dataclass(frozen=True)
class CalibrationRecord:
    """Single ex-ante BOUNDED prediction paired with ex-post noisy realization."""

    comparison_id: str
    baseline_version: str
    lo: float
    hi: float
    realized_y: float


def winkler_score(lo: float, hi: float, y: float, alpha: float = 0.20) -> float:
    """Proper interval scoring rule (Winkler 1972; Gneiting & Raftery 2007)."""
    if hi < lo:
        raise ValueError(f"Invalid interval [{lo}, {hi}]")
    width = hi - lo
    if y < lo:
        return width + (2.0 / alpha) * (lo - y)
    if y > hi:
        return width + (2.0 / alpha) * (y - hi)
    return width


def evaluate_calibration_records(
    records: list[CalibrationRecord],
    alpha: float = 0.20,
) -> dict[str, Any]:
    if not records:
        raise ValueError("At least one CalibrationRecord is required")
    # Verify non-empty comparison_id and baseline_version provenance
    for r in records:
        if not r.comparison_id.strip() or not r.baseline_version.strip():
            raise ValueError("Each CalibrationRecord requires non-empty comparison_id and baseline_version")

    scores = [winkler_score(r.lo, r.hi, r.realized_y, alpha=alpha) for r in records]
    covered = sum(1 for r in records if r.lo <= r.realized_y <= r.hi)
    widths = [r.hi - r.lo for r in records]
    return {
        "n_records": len(records),
        "alpha": alpha,
        "nominal_coverage_pct": round(100.0 * (1.0 - alpha), 2),
        "empirical_coverage_pct": round(100.0 * covered / len(records), 2),
        "mean_width": round(sum(widths) / len(widths), 4),
        "mean_winkler_score": round(sum(scores) / len(scores), 4),
    }


def run_calibration_toolkit(n_sim: int = 10000, seed: int = SEED) -> dict[str, Any]:
    """Generate deterministic zero-reports tables, small-N MDE tables, and Winkler calibration simulation."""
    zero_report_rows = [
        clopper_pearson_upper_under_detection(k=0, n=n, q_det=q, alpha=0.05)
        for n in (20, 50, 100, 200)
        for q in (1.0, 0.50, 0.25)
    ]

    mde_rows = [
        exact_one_sample_binomial_mde(n=n, p0=p0, alpha=0.05, target_power=0.80)
        for p0 in (0.05, 0.10)
        for n in (20, 50, 100, 200, 500, 1000)
    ]

    # Deterministic ex-ante BOUNDED vs noisy ex-post realization simulation
    rng = random.Random(seed)
    calibrated_recs: list[CalibrationRecord] = []
    overconfident_recs: list[CalibrationRecord] = []
    wide_naive_recs: list[CalibrationRecord] = []

    for i in range(n_sim):
        mu = rng.uniform(0.15, 0.85)
        sigma = 0.08
        y = min(1.0, max(0.0, rng.gauss(mu, sigma)))
        cid = f"CMP-{i:05d}"
        ver = "RICM1-PRE-0.1"
        # Calibrated ~80-85% interval (+/- 1.4*sigma)
        calibrated_recs.append(CalibrationRecord(cid, ver, max(0.0, mu - 1.4 * sigma), min(1.0, mu + 1.4 * sigma), y))
        # Overconfident narrow interval (+/- 0.5*sigma)
        overconfident_recs.append(CalibrationRecord(cid, ver, max(0.0, mu - 0.5 * sigma), min(1.0, mu + 0.5 * sigma), y))
        # Uninformative full interval [0, 1]
        wide_naive_recs.append(CalibrationRecord(cid, ver, 0.0, 1.0, y))

    winkler_comparison = {
        "calibrated_bounded": evaluate_calibration_records(calibrated_recs, alpha=0.20),
        "overconfident_narrow": evaluate_calibration_records(overconfident_recs, alpha=0.20),
        "uninformative_full_interval": evaluate_calibration_records(wide_naive_recs, alpha=0.20),
    }

    return {
        "module": "p2b_micro_org_calibration",
        "status": "candidate_preresearch_only_no_ricm2_launch",
        "verification_type": "计算验证 + 模拟验证",
        "seed": seed,
        "zero_reports_table": zero_report_rows,
        "small_n_mde_table": mde_rows,
        "winkler_calibration_comparison": winkler_comparison,
    }


def write_outputs(out_dir: Path | None = None) -> dict[str, Any]:
    out = out_dir or (Path(__file__).resolve().parent / "outputs")
    out.mkdir(parents=True, exist_ok=True)
    summary = run_calibration_toolkit()
    (out / "p2b_micro_org_calibration_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    with (out / "p2b_zero_reports_upper_bounds.csv").open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summary["zero_reports_table"][0].keys()))
        w.writeheader()
        w.writerows(summary["zero_reports_table"])
    with (out / "p2b_small_n_mde_table.csv").open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summary["small_n_mde_table"][0].keys()))
        w.writeheader()
        w.writerows(summary["small_n_mde_table"])
    return summary


if __name__ == "__main__":
    print(json.dumps(write_outputs(), ensure_ascii=False, indent=2))
