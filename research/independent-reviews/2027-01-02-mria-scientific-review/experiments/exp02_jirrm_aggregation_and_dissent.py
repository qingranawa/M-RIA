#!/usr/bin/env python3
"""Experiment 02: Multi-Reviewer Joint Aggregation, Minority-Opinion Dilution,

Scope note (erratum 2027-01-02): the equal-weight reviewer interval average tested
here is the multi-reviewer joint interval of RP-001 Rev.3 section 8.4, and Delta is
the section 8.3 disagreement range. RP-007 v0.3 JIRRM evaluates joint schemes of
research activities (J = sum w_i X_i / sum w_i, MRC, INT) and is not defined as an
average of reviewers. Results here do not establish defects in RP-007 JIRRM.
Historical identifiers (file name, CE-JIRRM-*) are kept for traceability.
Inter-Rater Reliability Metrics (Delta vs Krippendorff alpha, Gwet AC1, ICC(2,1)),
and Correlated-Reviewer Error Bounds (extending R-IRRM-001 A1 sharp bounds).
Seed: 20270102.
"""
from __future__ import annotations
import csv
import json
import math
from fractions import Fraction as Q
from pathlib import Path
import numpy as np

SEED = 20270102
OUT_DIR = Path(__file__).resolve().parent / "outputs"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def part_a_minority_dilution_counterexamples() -> dict:
    # CE-JIRRM-01: 4 reviewers give [78,78], 1 dissenter gives [45,45]
    iv1 = [(Q(78), Q(78))] * 4 + [(Q(45), Q(45))]
    lo1 = sum(a for a, _ in iv1) / len(iv1)
    hi1 = sum(b for _, b in iv1) / len(iv1)

    # CE-JIRRM-02: 4 reviewers give [80,80], 1 gives U on P01 -> [48.75, 80]
    iv2 = [(Q(80), Q(80))] * 4 + [(Q(195, 4), Q(80))]
    lo2 = sum(a for a, _ in iv2) / len(iv2)
    hi2 = sum(b for _, b in iv2) / len(iv2)

    return {
        "CE_JIRRM_01_minority_veto_diluted": {
            "reviewer_intervals": [[float(a), float(b)] for a, b in iv1],
            "joint_lo_exact": str(lo1), "joint_hi_exact": str(hi1),
            "joint_lo": float(lo1), "joint_hi": float(hi1),
            "I_at_T70": 1 if lo1 >= 70 else (0 if hi1 < 70 else -1),
            "note": "1 of 5 reviewers scores 45 (far below 70), yet equal-weight average yields 71.4 >= 70 (I=1).",
        },
        "CE_JIRRM_02_single_P01_U_masked": {
            "reviewer_intervals": [[float(a), float(b)] for a, b in iv2],
            "joint_lo_exact": str(lo2), "joint_hi_exact": str(hi2),
            "joint_lo": float(lo2), "joint_hi": float(hi2),
            "I_at_T70": 1 if lo2 >= 70 else (0 if hi2 < 70 else -1),
            "note": "1 of 5 reviewers marks P01=U (interval [48.75, 80]), yet equal-weight average yields L=73.75 >= 70 (I=1).",
        },
    }


def eval_rules_batch(L: np.ndarray, U: np.ndarray, T: float = 70.0) -> dict[str, dict]:
    """L, U have shape (N, M)."""
    # 1. Equal-weight mean interval (current RP-001 §8.4)
    mL, mU = np.mean(L, axis=1), np.mean(U, axis=1)
    # 2. Median interval
    medL, medU = np.median(L, axis=1), np.median(U, axis=1)
    # 3. Conservative envelope
    envL, envU = np.min(L, axis=1), np.max(U, axis=1)
    # 4. Minority-alert / veto-preserving (downgrade to I=-1 if any reviewer has U_a < T or spread >= 25)
    any_fail = np.any(U < T, axis=1)
    high_spread = (np.max(L, axis=1) - np.min(L, axis=1)) >= 25.0
    veto_flag = any_fail | high_spread
    # 5. Uncertainty-penalized weighted average (weights = 1/(1 + width/25), plus caution shift on lower bound)
    w = 1.0 / (1.0 + (U - L) / 25.0)
    w = w / np.sum(w, axis=1, keepdims=True)
    # Lower bound uses Choquet-like downward tilt: 0.7*weighted_mean + 0.3*min(L)
    chL = 0.7 * np.sum(w * L, axis=1) + 0.3 * np.min(L, axis=1)
    chU = np.sum(w * U, axis=1)

    def summarize(lo, hi, force_undec=None):
        i_pass = lo >= T
        i_fail = hi < T
        i_undec = (~i_pass) & (~i_fail)
        if force_undec is not None:
            i_pass = i_pass & (~force_undec)
            i_undec = i_undec | (force_undec & (~i_fail))
        return {
            "pass_rate": round(float(np.mean(i_pass)), 5),
            "fail_rate": round(float(np.mean(i_fail)), 5),
            "undec_rate": round(float(np.mean(i_undec)), 5),
        }

    return {
        "equal_weight_mean": summarize(mL, mU),
        "median_interval": summarize(medL, medU),
        "conservative_envelope": summarize(envL, envU),
        "minority_alert_veto": summarize(mL, mU, force_undec=veto_flag),
        "uncertainty_penalized_choquet": summarize(chL, chU),
    }


def part_b_aggregation_comparison(rng: np.random.Generator) -> dict:
    n = 20000
    out = {}
    for M in [3, 5, 7]:
        # Regime 1: Honest noisy panel around true score ~ N(72, 10), noise ~ N(0, 6), 15% reviewer U-width ~ U(8, 25)
        true_s = np.clip(rng.normal(72.0, 10.0, size=(n, 1)), 0, 100)
        obs = np.clip(true_s + rng.normal(0.0, 6.0, size=(n, M)), 0, 100)
        has_u = rng.random((n, M)) < 0.15
        half_w = np.where(has_u, rng.uniform(4.0, 15.0, size=(n, M)), 0.0)
        L1 = np.clip(obs - half_w, 0, 100)
        U1 = np.clip(obs + half_w, 0, 100)

        # Regime 2: 1 minority dissenter spots severe flaw (scores ~ N(42, 6)), others miss it (~ N(77, 4))
        obs2 = np.clip(rng.normal(77.0, 4.0, size=(n, M)), 0, 100)
        obs2[:, 0] = np.clip(rng.normal(42.0, 6.0, size=n), 0, 100)
        L2, U2 = obs2.copy(), obs2.copy()

        # Regime 3: 1 strategic/biased inflator (scores 98) on a mediocre case (others ~ N(65, 4))
        obs3 = np.clip(rng.normal(65.0, 4.0, size=(n, M)), 0, 100)
        obs3[:, 0] = 98.0
        L3, U3 = obs3.copy(), obs3.copy()

        out[f"M={M}"] = {
            "honest_noisy_with_U": eval_rules_batch(L1, U1),
            "minority_dissent_severe_flaw": eval_rules_batch(L2, U2),
            "strategic_outlier_inflator": eval_rules_batch(L3, U3),
        }
    return {"n_panels": n, "results": out}


def krippendorff_alpha_interval(data: list[list[float | None]]) -> float:
    """data: list of units (items), each a list of rater values (None = missing)."""
    # Pairable values per unit
    units = [[v for v in row if v is not None] for row in data]
    units = [u for u in units if len(u) >= 2]
    all_vals = [v for u in units for v in u]
    n_total = len(all_vals)
    if n_total < 2:
        return float("nan")
    # Observed disagreement Do
    do_num = 0.0
    for u in units:
        m = len(u)
        for i in range(m):
            for j in range(m):
                if i != j:
                    do_num += ((u[i] - u[j]) ** 2) / (m - 1)
    Do = do_num / n_total
    # Expected disagreement De
    arr = np.array(all_vals, dtype=float)
    # sum_{i != j} (v_i - v_j)^2 / (n_total * (n_total - 1)) = 2 * var(ddof=1)
    De = 2.0 * float(np.var(arr, ddof=1))
    if De == 0:
        return 1.0 if Do == 0 else 0.0
    return 1.0 - Do / De


def gwet_ac1_nominal(matrix: np.ndarray, q_categories: int = 5) -> float:
    """Gwet's AC1 for nominal ratings: shape (n_items, n_raters)."""
    n_items, n_raters = matrix.shape
    pa_list = []
    pi_k = np.zeros(q_categories)
    for r in range(n_items):
        counts = np.bincount(matrix[r], minlength=q_categories)
        pi_k += counts / (n_items * n_raters)
        pa_list.append(np.sum(counts * (counts - 1)) / (n_raters * (n_raters - 1)))
    pa = float(np.mean(pa_list))
    pe = float(np.sum(pi_k * (1.0 - pi_k)) / (q_categories - 1))
    if pe >= 1.0:
        return 0.0
    return (pa - pe) / (1.0 - pe)


def icc_2_1(matrix: np.ndarray) -> float:
    """Shrout & Fleiss (1979) ICC(2,1) two-way random, single measures, absolute agreement."""
    n, k = matrix.shape
    X = matrix.astype(float)
    grand = np.mean(X)
    row_means = np.mean(X, axis=1, keepdims=True)
    col_means = np.mean(X, axis=0, keepdims=True)
    msr = k * np.sum((row_means - grand) ** 2) / (n - 1)
    msc = n * np.sum((col_means - grand) ** 2) / (k - 1)
    mse = np.sum((X - row_means - col_means + grand) ** 2) / ((n - 1) * (k - 1))
    denom = msr + (k - 1) * mse + k * (msc - mse) / n
    if denom == 0:
        return 1.0
    return float((msr - mse) / denom)


def part_c_reliability_metrics(rng: np.random.Generator) -> dict:
    # Single-item profile comparison where Delta = 4 is identical
    single_profiles = {
        "bimodal_polarization": [0, 0, 0, 4, 4, 4],
        "lone_outlier_low": [4, 4, 4, 4, 4, 0],
        "uniform_spread": [0, 1, 2, 2, 3, 4],
        "high_missingness_two_known": [0, 4, None, None, None, None],
    }
    single_out = {}
    for name, vals in single_profiles.items():
        known = [v for v in vals if v is not None]
        delta = max(known) - min(known) if len(known) >= 2 else None
        rho_u = (len(vals) - len(known)) / len(vals)
        std = float(np.std(known, ddof=1)) if len(known) >= 2 else None
        single_out[name] = {
            "ratings": vals,
            "Delta_max_minus_min": delta,
            "rho_U": round(rho_u, 4),
            "sample_std_known": round(std, 4) if std is not None else None,
        }

    # Multi-item (30 cases x 6 raters) comparison across 3 regimes
    n_items, n_raters = 30, 6
    # Regime A: Strong agreement with rare noise
    base = rng.integers(0, 5, size=(n_items, 1))
    M_agree = np.clip(base + rng.choice([-1, 0, 0, 0, 0, 1], size=(n_items, n_raters)), 0, 4)
    # Regime B: Bimodal polarization (half raters +1/-1, half opposite) -> high Delta, poor alpha/ICC
    M_polar = np.zeros((n_items, n_raters), dtype=int)
    for i in range(n_items):
        M_polar[i, :3] = 0 if i % 2 == 0 else 1
        M_polar[i, 3:] = 4 if i % 2 == 0 else 3
    # Regime C: High prevalence paradox (almost all raters give 3, 10% give 4) -> Gwet AC1 robust vs alpha/ICC drop
    M_paradox = np.full((n_items, n_raters), 3, dtype=int)
    flip_mask = rng.random((n_items, n_raters)) < 0.08
    M_paradox[flip_mask] = 4

    multi_out = {}
    for name, mat in [("strong_agreement", M_agree), ("bimodal_polarization", M_polar), ("high_prevalence_paradox", M_paradox)]:
        mean_delta = float(np.mean(np.max(mat, axis=1) - np.min(mat, axis=1)))
        alpha = krippendorff_alpha_interval(mat.tolist())
        ac1 = gwet_ac1_nominal(mat, 5)
        icc = icc_2_1(mat)
        multi_out[name] = {
            "mean_Delta": round(mean_delta, 4),
            "Krippendorff_alpha_interval": round(alpha, 4),
            "Gwet_AC1": round(ac1, 4),
            "ICC_2_1": round(icc, 4),
        }
    return {"single_item_profiles_identical_Delta4": single_out, "multi_item_30x6_regimes": multi_out}


def a1_sharp_bounds(n: int, k: int, p: Q) -> tuple[Q, Q]:
    lo = max(Q(0), (n * p - k + 1) / (n - k + 1))
    hi = min(Q(1), (n * p) / k)
    return lo, hi


def binomial_tail(n: int, k: int, p: float) -> float:
    return sum(math.comb(n, j) * (p ** j) * ((1.0 - p) ** (n - j)) for j in range(k, n + 1))


def beta_binomial_tail(n: int, k: int, p: float, rho: float) -> float:
    """Beta-Binomial with marginal mean p and intraclass correlation rho in (0,1)."""
    if rho <= 0:
        return binomial_tail(n, k, p)
    s = (1.0 - rho) / rho  # alpha + beta
    a = p * s
    b = (1.0 - p) * s
    # P(N = j) = C(n,j) * B(j+a, n-j+b) / B(a, b) via lgamma
    log_b_ab = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    prob = 0.0
    for j in range(k, n + 1):
        log_p = math.lgamma(n + 1) - math.lgamma(j + 1) - math.lgamma(n - j + 1) + math.lgamma(j + a) + math.lgamma(n - j + b) - math.lgamma(n + a + b) - log_b_ab
        prob += math.exp(log_p)
    return prob


def part_d_correlated_error_bounds() -> dict:
    rows = []
    for n in [3, 5, 7]:
        k_maj = n // 2 + 1
        for k_label, k in [("majority", k_maj), ("unanimous", n)]:
            for p_str in ["0.05", "0.10", "0.15", "0.20"]:
                p_q = Q(p_str)
                p_f = float(p_q)
                lo_q, hi_q = a1_sharp_bounds(n, k, p_q)
                p_iid = binomial_tail(n, k, p_f)
                p_r01 = beta_binomial_tail(n, k, p_f, 0.1)
                p_r03 = beta_binomial_tail(n, k, p_f, 0.3)
                p_r05 = beta_binomial_tail(n, k, p_f, 0.5)
                p_r07 = beta_binomial_tail(n, k, p_f, 0.7)
                rows.append({
                    "n": n, "k_type": k_label, "k": k, "marginal_p": p_f,
                    "A1_sharp_lo": round(float(lo_q), 6),
                    "A1_sharp_hi": round(float(hi_q), 6),
                    "iid_binomial": round(p_iid, 6),
                    "betabin_rho0.1": round(p_r01, 6),
                    "betabin_rho0.3": round(p_r03, 6),
                    "betabin_rho0.5": round(p_r05, 6),
                    "betabin_rho0.7": round(p_r07, 6),
                    "inflation_rho0.5_vs_iid": round(p_r05 / p_iid, 2) if p_iid > 0 else None,
                    "inflation_A1hi_vs_iid": round(float(hi_q) / p_iid, 2) if p_iid > 0 else None,
                })

    with open(OUT_DIR / "exp02_correlated_reviewer_bounds.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    return {"rows": rows}


def main():
    rng = np.random.default_rng(SEED)
    summary = {
        "experiment": "exp02_jirrm_aggregation_and_dissent",
        "seed": SEED,
        "validation_type": "理论证明 + 计算验证 + 模拟验证 + 构造案例验证（非真实实证验证）",
        "part_a_minority_dilution": part_a_minority_dilution_counterexamples(),
        "part_b_aggregation_comparison": part_b_aggregation_comparison(rng),
        "part_c_reliability_metrics": part_c_reliability_metrics(rng),
        "part_d_correlated_error_bounds": part_d_correlated_error_bounds(),
    }
    out_path = OUT_DIR / "exp02_summary.json"
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[exp02] OK -> {out_path}")
    m5 = summary["part_b_aggregation_comparison"]["results"]["M=5"]["minority_dissent_severe_flaw"]
    print(f"  M=5 minority dissent pass rate: equal_weight={m5['equal_weight_mean']['pass_rate']}, veto_rule={m5['minority_alert_veto']['pass_rate']}")
    r5 = [r for r in summary["part_d_correlated_error_bounds"]["rows"] if r["n"] == 5 and r["k_type"] == "majority" and r["marginal_p"] == 0.1][0]
    print(f"  n=5 majority error (p=0.10): iid={r5['iid_binomial']}, rho=0.5={r5['betabin_rho0.5']} ({r5['inflation_rho0.5_vs_iid']}x), A1_hi={r5['A1_sharp_hi']} ({r5['inflation_A1hi_vs_iid']}x)")


if __name__ == "__main__":
    main()
