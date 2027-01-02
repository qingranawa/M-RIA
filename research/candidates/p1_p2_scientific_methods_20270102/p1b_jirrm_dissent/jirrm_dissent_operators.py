"""P1b Candidate Module: JIRRM Minority-Dissent Protection Operators & Composite Reliability.

Scientific Status:
    Candidate theoretical/methodological & computational research
    (理论证明 / 计算验证 / 模拟验证 / 构造案例验证).
    Does NOT modify frozen baselines, does NOT claim formal scientific acceptance,
    and does NOT consume or fabricate JR02 legacy 16 AI-hour pool balances.
"""
from __future__ import annotations

import csv
import json
import math
import random
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any, Literal

SEED = 20270102
THRESHOLD = Fraction(70, 1)


@dataclass(frozen=True)
class ReviewerAssessment:
    """Single reviewer's exact rational interval assessment on [0, 100]."""

    reviewer_id: str
    lo: Fraction
    hi: Fraction
    dissent_flag: bool = False
    dissent_reason: str | None = None

    def __post_init__(self) -> None:
        if not (Fraction(0) <= self.lo <= self.hi <= Fraction(100)):
            raise ValueError(f"Invalid interval [{self.lo}, {self.hi}] for {self.reviewer_id}")

    @property
    def width(self) -> Fraction:
        return self.hi - self.lo


def _i_gate_from_interval(lo: Fraction, hi: Fraction, threshold: Fraction = THRESHOLD) -> int:
    if lo >= threshold:
        return 1
    if hi < threshold:
        return 0
    return -1


def aggregate_equal_weight(
    assessments: list[ReviewerAssessment],
    threshold: Fraction = THRESHOLD,
) -> dict[str, Any]:
    """Current JIRRM equal-weight baseline (vulnerable to whistleblower dilution)."""
    m = len(assessments)
    if m == 0:
        raise ValueError("At least one reviewer assessment is required")
    lo = sum((a.lo for a in assessments), Fraction(0)) / Fraction(m)
    hi = sum((a.hi for a in assessments), Fraction(0)) / Fraction(m)
    i_gate = _i_gate_from_interval(lo, hi, threshold)
    return {
        "operator": "equal_weight",
        "lo": lo,
        "hi": hi,
        "width": hi - lo,
        "i_gate": i_gate,
        "approved": i_gate == 1,
        "veto_triggered": False,
        "whistleblowers": [],
    }


def aggregate_minority_alert_veto(
    assessments: list[ReviewerAssessment],
    threshold: Fraction = THRESHOLD,
    severe_cutoff: Fraction = Fraction(50, 1),
    high_uncertainty_width: Fraction = Fraction(40, 1),
) -> dict[str, Any]:
    """Candidate Minority-Alert Veto Rule preserving severe-risk minority dissent.

    Triggers a minority alert veto if ANY reviewer reports:
      - lo < severe_cutoff (severe defect/risk detected), OR
      - explicit dissent_flag == True, OR
      - interval width >= high_uncertainty_width (severe evidentiary uncertainty).
    When triggered, prevents silent approval (approved=False; i_gate downgraded to -1
    or 0 if all alerts have hi < severe_cutoff), while preserving the equal-weight
    summary interval for auditability.
    """
    base = aggregate_equal_weight(assessments, threshold)
    whistleblowers = [
        a.reviewer_id
        for a in assessments
        if (a.lo < severe_cutoff) or a.dissent_flag or (a.width >= high_uncertainty_width)
    ]
    veto = len(whistleblowers) > 0
    i_gate = base["i_gate"]
    if veto and i_gate == 1:
        # Preserve minority dissent: cannot silently pass
        severe_hard_fail = any(a.hi < severe_cutoff for a in assessments)
        i_gate = 0 if severe_hard_fail else -1
    return {
        "operator": "minority_alert_veto",
        "lo": base["lo"],
        "hi": base["hi"],
        "width": base["width"],
        "i_gate": i_gate,
        "approved": (i_gate == 1) and (not veto),
        "veto_triggered": veto,
        "whistleblowers": whistleblowers,
    }


def aggregate_choquet_interval(
    assessments: list[ReviewerAssessment],
    threshold: Fraction = THRESHOLD,
    gamma: int = 2,
    width_penalty: Fraction = Fraction(1, 4),
) -> dict[str, Any]:
    """Candidate Uncertainty-Penalized Choquet Interval Operator (exact rational).

    Uses convex (pessimistic / risk-averse) symmetric capacity mu(A) = (|A| / M)^gamma
    with integer gamma >= 2, giving higher weight to lower-tail reviewer scores:
        C_mu(x) = sum_{i=1}^M x_(i) * [ ((M - i + 1)/M)^gamma - ((M - i)/M)^gamma ]
    where x_(1) <= x_(2) <= ... <= x_(M).
    Lower bound additionally applies an interval-width uncertainty penalty:
        lo_eff = max(0, C_mu(lo) - width_penalty * mean_width)
        hi_eff = C_mu(hi)
    """
    m = len(assessments)
    if m == 0:
        raise ValueError("At least one reviewer assessment is required")
    if gamma < 1:
        raise ValueError("gamma must be >= 1")

    def choquet_sorted(vals: list[Fraction]) -> Fraction:
        s = sorted(vals)
        acc = Fraction(0)
        for idx, x in enumerate(s):
            k_rem = m - idx
            w = (Fraction(k_rem, m) ** gamma) - (Fraction(k_rem - 1, m) ** gamma)
            acc += w * x
        return acc

    lo_c = choquet_sorted([a.lo for a in assessments])
    hi_c = choquet_sorted([a.hi for a in assessments])
    mean_width = sum((a.width for a in assessments), Fraction(0)) / Fraction(m)
    lo_eff = max(Fraction(0), lo_c - width_penalty * mean_width)
    hi_eff = max(lo_eff, hi_c)
    i_gate = _i_gate_from_interval(lo_eff, hi_eff, threshold)
    return {
        "operator": "choquet_uncertainty_penalized",
        "gamma": gamma,
        "width_penalty": str(width_penalty),
        "lo": lo_eff,
        "hi": hi_eff,
        "width": hi_eff - lo_eff,
        "i_gate": i_gate,
        "approved": i_gate == 1,
        "veto_triggered": False,
        "whistleblowers": [],
    }


def krippendorff_alpha(
    matrix: list[list[int | float | None]],
    metric: Literal["interval", "ordinal"] = "interval",
) -> float | None:
    """Compute Krippendorff's alpha for coders (rows) x items (columns) with None missingness."""
    if not matrix or not matrix[0]:
        return None
    n_items = len(matrix[0])
    # Collect observed values per item (requiring >= 2 ratings per item)
    item_vals: list[list[float]] = []
    all_vals: list[float] = []
    for j in range(n_items):
        vals = [float(row[j]) for row in matrix if row[j] is not None]
        if len(vals) >= 2:
            item_vals.append(vals)
            all_vals.extend(vals)
    n_total = len(all_vals)
    if n_total < 2:
        return None

    # Build metric distance function
    if metric == "interval":
        def dist2(a: float, b: float) -> float:
            return (a - b) ** 2
    elif metric == "ordinal":
        # Rank-based ordinal distance per Krippendorff (2011)
        counts: dict[float, int] = {}
        for v in all_vals:
            counts[v] = counts.get(v, 0) + 1
        uniq = sorted(counts.keys())
        cum_mid: dict[float, float] = {}
        running = 0.0
        for u in uniq:
            cum_mid[u] = running + counts[u] / 2.0
            running += counts[u]

        def dist2(a: float, b: float) -> float:
            return (cum_mid[a] - cum_mid[b]) ** 2
    else:
        raise ValueError(f"Unsupported metric: {metric}")

    # Observed disagreement Do
    do_num = 0.0
    for vals in item_vals:
        m_j = len(vals)
        pair_sum = 0.0
        for a in range(m_j):
            for b in range(m_j):
                if a != b:
                    pair_sum += dist2(vals[a], vals[b])
        do_num += pair_sum / (m_j - 1)
    do = do_num / n_total

    # Expected disagreement De
    de_num = 0.0
    for a in range(n_total):
        for b in range(n_total):
            if a != b:
                de_num += dist2(all_vals[a], all_vals[b])
    de = de_num / (n_total * (n_total - 1))

    if de == 0.0:
        return 1.0 if do == 0.0 else 0.0
    return 1.0 - (do / de)


def gwet_ac1(
    matrix: list[list[int | None]],
    categories: tuple[int, ...] = (0, 1, 2, 3, 4),
) -> float | None:
    """Compute Gwet's AC1 (prevalence-robust multi-rater agreement with missingness)."""
    if not matrix or not matrix[0]:
        return None
    n_items = len(matrix[0])
    q = len(categories)
    if q < 2:
        return None

    pa_terms: list[float] = []
    cat_props = {c: 0.0 for c in categories}
    valid_items = 0

    for j in range(n_items):
        vals = [row[j] for row in matrix if row[j] is not None]
        r_i = len(vals)
        if r_i < 2:
            continue
        valid_items += 1
        agree = 0.0
        for c in categories:
            n_ic = sum(1 for v in vals if v == c)
            agree += n_ic * (n_ic - 1)
            cat_props[c] += n_ic / r_i
        pa_terms.append(agree / (r_i * (r_i - 1)))

    if valid_items == 0:
        return None
    p_a = sum(pa_terms) / valid_items
    pi_k = {c: cat_props[c] / valid_items for c in categories}
    p_e = sum(pi_k[c] * (1.0 - pi_k[c]) for c in categories) / (q - 1)
    if p_e >= 1.0:
        return 0.0
    return (p_a - p_e) / (1.0 - p_e)


def composite_reliability_suite(
    matrix: list[list[int | None]],
    categories: tuple[int, ...] = (0, 1, 2, 3, 4),
) -> dict[str, Any]:
    """Return composite reliability tuple (alpha_interval, alpha_ordinal, gwet_ac1, std, rho_u)."""
    total_cells = sum(len(r) for r in matrix)
    obs = [v for r in matrix for v in r if v is not None]
    missing = total_cells - len(obs)
    rho_u = missing / total_cells if total_cells else 0.0
    if len(obs) >= 2:
        mean_v = sum(obs) / len(obs)
        std_v = math.sqrt(sum((x - mean_v) ** 2 for x in obs) / (len(obs) - 1))
    else:
        std_v = 0.0
    return {
        "krippendorff_alpha_interval": krippendorff_alpha(matrix, metric="interval"),
        "krippendorff_alpha_ordinal": krippendorff_alpha(matrix, metric="ordinal"),
        "gwet_ac1": gwet_ac1(matrix, categories=categories),
        "std": round(std_v, 6),
        "rho_u": round(rho_u, 6),
        "observed_cells": len(obs),
        "total_cells": total_cells,
    }


def _betabinom_pmf(j: int, n: int, alpha: float, beta: float) -> float:
    log_c = math.lgamma(n + 1) - math.lgamma(j + 1) - math.lgamma(n - j + 1)
    log_b1 = math.lgamma(j + alpha) + math.lgamma(n - j + beta) - math.lgamma(n + alpha + beta)
    log_b0 = math.lgamma(alpha) + math.lgamma(beta) - math.lgamma(alpha + beta)
    return math.exp(log_c + log_b1 - log_b0)


def correlated_reviewer_tail_bound(
    n: int,
    k: int,
    p: float,
    rho: float,
) -> dict[str, float]:
    """Correlated-Reviewer Tail-Bound Diagnostic extending R-IRRM-001 A1 sharp bounds.

    Computes P(X >= k) for n reviewers each with marginal error probability p under:
      1. i.i.d. Binomial(n, p)
      2. Beta-Binomial with intra-panel common-mode correlation rho in (0, 1)
      3. R-IRRM-001 A1 sharp exchangeable upper bound min(1, n * p / k).
    """
    if not (1 <= k <= n):
        raise ValueError("Require 1 <= k <= n")
    if not (0.0 < p < 1.0):
        raise ValueError("Require 0 < p < 1")
    if not (0.0 < rho < 1.0):
        raise ValueError("Require 0 < rho < 1")

    p_iid = sum(
        math.comb(n, j) * (p ** j) * ((1.0 - p) ** (n - j))
        for j in range(k, n + 1)
    )
    # Beta-Binomial parameterization: rho = 1 / (alpha + beta + 1)
    s = (1.0 - rho) / rho
    alpha = p * s
    beta = (1.0 - p) * s
    p_bb = sum(_betabinom_pmf(j, n, alpha, beta) for j in range(k, n + 1))
    p_a1 = min(1.0, (n * p) / k)

    return {
        "n": n,
        "k": k,
        "p": p,
        "rho": rho,
        "p_iid": p_iid,
        "p_betabinom": p_bb,
        "p_a1_sharp_bound": p_a1,
        "bb_inflation_vs_iid": p_bb / p_iid if p_iid > 0 else float("inf"),
        "a1_inflation_vs_iid": p_a1 / p_iid if p_iid > 0 else float("inf"),
    }


def run_dissent_benchmark(n_trials: int = 5000, seed: int = SEED) -> dict[str, Any]:
    """Deterministic comparative benchmark across M in {3, 5, 7} and 4 panel regimes."""
    rng = random.Random(seed)
    regimes = ("consensus", "bimodal_polarization", "lone_whistleblower", "correlated_ai_panel")
    rows: list[dict[str, Any]] = []

    for m in (3, 5, 7):
        for regime in regimes:
            eq_app = 0
            veto_app = 0
            choq_app = 0
            for _ in range(n_trials):
                assessments: list[ReviewerAssessment] = []
                if regime == "consensus":
                    for i in range(m):
                        c = rng.randint(74, 88)
                        w = rng.randint(0, 6)
                        assessments.append(ReviewerAssessment(f"R{i+1}", Fraction(max(0, c - w)), Fraction(min(100, c + w))))
                elif regime == "bimodal_polarization":
                    half = m // 2
                    for i in range(m):
                        if i < half:
                            c = rng.randint(25, 45)
                        else:
                            c = rng.randint(78, 92)
                        assessments.append(ReviewerAssessment(f"R{i+1}", Fraction(c - 4), Fraction(c + 4)))
                elif regime == "lone_whistleblower":
                    # Reviewer 1 finds severe defect (lo in [20, 44]); others give [74, 88]
                    wb = rng.randint(20, 44)
                    assessments.append(
                        ReviewerAssessment("R1", Fraction(wb), Fraction(wb + 8), dissent_flag=True, dissent_reason="Severe defect")
                    )
                    for i in range(1, m):
                        c = rng.randint(74, 88)
                        assessments.append(ReviewerAssessment(f"R{i+1}", Fraction(c - 3), Fraction(c + 3)))
                elif regime == "correlated_ai_panel":
                    # Shared latent bias shock across AI models (+15 bias with prob 0.4, or severe miss)
                    shock = rng.gauss(0.0, 12.0)
                    for i in range(m):
                        base_s = int(round(max(10.0, min(95.0, 72.0 + shock + rng.gauss(0.0, 4.0)))))
                        w = rng.randint(2, 10)
                        assessments.append(ReviewerAssessment(f"R{i+1}", Fraction(max(0, base_s - w)), Fraction(min(100, base_s + w))))

                if aggregate_equal_weight(assessments)["approved"]:
                    eq_app += 1
                if aggregate_minority_alert_veto(assessments)["approved"]:
                    veto_app += 1
                if aggregate_choquet_interval(assessments)["approved"]:
                    choq_app += 1

            rows.append(
                {
                    "M": m,
                    "regime": regime,
                    "n_trials": n_trials,
                    "equal_weight_approval_pct": round(100.0 * eq_app / n_trials, 2),
                    "minority_veto_approval_pct": round(100.0 * veto_app / n_trials, 2),
                    "choquet_approval_pct": round(100.0 * choq_app / n_trials, 2),
                }
            )

    tail_grid = [
        correlated_reviewer_tail_bound(n, k, p, rho)
        for (n, k) in ((3, 3), (5, 3), (7, 4))
        for p in (0.10, 0.20)
        for rho in (0.20, 0.50)
    ]

    # High-prevalence paradox demonstration (3 raters x 20 items, 90% category 3)
    paradox_mat: list[list[int | None]] = [
        [3] * 18 + [2, 3],
        [3] * 18 + [3, 2],
        [3] * 19 + [3],
    ]
    paradox_diag = composite_reliability_suite(paradox_mat)

    return {
        "module": "p1b_jirrm_dissent",
        "status": "candidate_research_only",
        "verification_type": "模拟验证 + 计算验证",
        "seed": seed,
        "benchmark_rows": rows,
        "correlated_tail_bounds": tail_grid,
        "high_prevalence_paradox_demo": paradox_diag,
    }


def write_outputs(out_dir: Path | None = None) -> dict[str, Any]:
    out = out_dir or (Path(__file__).resolve().parent / "outputs")
    out.mkdir(parents=True, exist_ok=True)
    summary = run_dissent_benchmark()
    (out / "p1b_jirrm_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    with (out / "p1b_dissent_benchmark.csv").open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "M",
                "regime",
                "n_trials",
                "equal_weight_approval_pct",
                "minority_veto_approval_pct",
                "choquet_approval_pct",
            ],
        )
        w.writeheader()
        w.writerows(summary["benchmark_rows"])
    with (out / "p1b_correlated_tail_bounds.csv").open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "n",
                "k",
                "p",
                "rho",
                "p_iid",
                "p_betabinom",
                "p_a1_sharp_bound",
                "bb_inflation_vs_iid",
                "a1_inflation_vs_iid",
            ],
        )
        w.writeheader()
        w.writerows(summary["correlated_tail_bounds"])
    return summary


if __name__ == "__main__":
    print(json.dumps(write_outputs(), ensure_ascii=False, indent=2))
