#!/usr/bin/env python3
"""Experiment 01: IRRM Weight Concentration, GSA (Sobol & Morris), Scale Distortion,
Indicator Correlation, Hard-Gate Counterexamples, and Unknown-Value Phase Transition.
Seed: 20270102. Exact rational arithmetic via fractions.Fraction for IRRM rules.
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

# Frozen RP-002 v0.2 / RP-004 v0.3 structure
GROUPS = [("P", 1), ("S", 4), ("N", 2), ("C", 2), ("R", 2), ("E", 4), ("F", 4)]
W7_NUM = {"P": 25, "S": 15, "N": 20, "C": 10, "R": 10, "E": 15, "F": 5}
W5_NUM = {"P": 25, "S": 15, "N": 20, "C": 10, "R": 10}
INDICATORS = [f"{g}{i:02d}" for g, m in GROUPS for i in range(1, m + 1)]
IRI5_INDICATORS = [f"{g}{i:02d}" for g, m in GROUPS[:5] for i in range(1, m + 1)]


def exact_iri_weights(w_map: dict[str, int]) -> dict[str, Q]:
    total = sum(w_map.values())
    res: dict[str, Q] = {}
    for g, m in GROUPS:
        wg = Q(w_map.get(g, 0), total)
        for i in range(1, m + 1):
            res[f"{g}{i:02d}"] = wg / m  # fraction of 100
    return res


def decide_g1(h: int, k: int, i: int, fs: int, v: int) -> str:
    if h == 0 or k == 0:
        return "E"
    if h == -1:
        return "C"
    if i == 0:
        return "E"
    if k == -1 and v == 1:
        return "D"
    if k == -1:
        return "C"
    if i == -1:
        return "C"
    if fs != 1:
        return "B"
    return "A"


def quant_i(lo: Q, hi: Q, t: Q = Q(70)) -> int:
    if lo >= t:
        return 1
    if hi < t:
        return 0
    return -1


def exact_bounds(scores: dict[str, Q | None], w_map: dict[str, int]) -> tuple[Q, Q]:
    w_ind = exact_iri_weights(w_map)
    lo = sum(w_ind[c] * Q(100, 4) * (scores[c] if scores[c] is not None else Q(0)) for c in INDICATORS)
    hi = sum(w_ind[c] * Q(100, 4) * (scores[c] if scores[c] is not None else Q(4)) for c in INDICATORS)
    return lo, hi


def part_a_weight_concentration() -> dict:
    w5 = exact_iri_weights(W5_NUM)
    w7 = exact_iri_weights(W7_NUM)
    rows = []
    for c in INDICATORS:
        rows.append({
            "indicator": c,
            "group": c[0],
            "iri5_weight_frac": str(w5[c]),
            "iri5_max_contrib": float(w5[c] * 100),
            "iri5_step_per_1pt": float(w5[c] * 25),
            "iri7_weight_frac": str(w7[c]),
            "iri7_max_contrib": float(w7[c] * 100),
            "iri7_step_per_1pt": float(w7[c] * 25),
        })
    hhi5 = sum(v * v for v in w5.values())
    hhi7 = sum(v * v for v in w7.values())
    # Exact analytical Sobol S1 for i.i.d. uniform scores on {0,1,2,3,4}:
    # Var(X_j) is equal for all j, so S1_j = w_j^2 / sum(w_k^2) = w_j^2 / HHI
    s1_exact_iri5 = {c: float((w5[c] * w5[c]) / hhi5) for c in INDICATORS}
    s1_exact_iri7 = {c: float((w7[c] * w7[c]) / hhi7) for c in INDICATORS}

    with open(OUT_DIR / "exp01_weight_concentration.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()) + ["iri5_exact_sobol_S1", "iri7_exact_sobol_S1"], lineterminator="\n")
        writer.writeheader()
        for r in rows:
            c = r["indicator"]
            writer.writerow({**r, "iri5_exact_sobol_S1": round(s1_exact_iri5[c], 6), "iri7_exact_sobol_S1": round(s1_exact_iri7[c], 6)})

    return {
        "indicators": rows,
        "IRI5_HHI": float(hhi5),
        "IRI5_HHI_exact": str(hhi5),
        "IRI5_N_eff": float(Q(1) / hhi5),
        "IRI5_P01_variance_share": s1_exact_iri5["P01"],
        "IRI5_P01_to_S01_leverage_ratio": float(w5["P01"] / w5["S01"]),
        "IRI7_HHI": float(hhi7),
        "IRI7_HHI_exact": str(hhi7),
        "IRI7_N_eff": float(Q(1) / hhi7),
        "IRI7_P01_variance_share": s1_exact_iri7["P01"],
        "IRI7_P01_to_F01_leverage_ratio": float(w7["P01"] / w7["F01"]),
    }


def saltelli_sobol(fn, n_base: int, d: int, rng: np.random.Generator, discrete_levels: int = 5):
    """Jansen (1999) / Saltelli et al. (2010) estimators for S1 and ST."""
    A = rng.integers(0, discrete_levels, size=(n_base, d)).astype(float)
    B = rng.integers(0, discrete_levels, size=(n_base, d)).astype(float)
    fA = fn(A)
    fB = fn(B)
    varY = np.var(np.concatenate([fA, fB]), ddof=1)
    S1 = np.zeros(d)
    ST = np.zeros(d)
    if varY == 0:
        return S1, ST
    for j in range(d):
        AB_j = A.copy()
        AB_j[:, j] = B[:, j]
        fAB_j = fn(AB_j)
        # Saltelli 2010 eq (b) for S1, Jansen 1999 eq (f) for ST
        S1[j] = np.mean(fB * (fAB_j - fA)) / varY
        ST[j] = 0.5 * np.mean((fA - fAB_j) ** 2) / varY
    return S1, ST


def part_b_gsa(rng: np.random.Generator) -> dict:
    w5_vec = np.array([float(exact_iri_weights(W5_NUM)[c] * 25) for c in INDICATORS])
    w7_vec = np.array([float(exact_iri_weights(W7_NUM)[c] * 25) for c in INDICATORS])

    n_base = 8192
    fn_iri5 = lambda X: X @ w5_vec
    fn_iri7 = lambda X: X @ w7_vec
    fn_pass5 = lambda X: ((X @ w5_vec) >= 70.0).astype(float)

    s1_5, st_5 = saltelli_sobol(fn_iri5, n_base, 19, rng)
    s1_7, st_7 = saltelli_sobol(fn_iri7, n_base, 19, rng)
    s1_p5, st_p5 = saltelli_sobol(fn_pass5, n_base, 19, rng)

    # Extended G1-A indicator: 19 indicators + 3 gates (H, K, Fs)
    # Gates drawn with realistic non-trivial pass probs: P(gate=1)=0.8, P(-1)=0.1, P(0)=0.1
    def fn_g1_a(X_ext):
        iri = X_ext[:, :19] @ w5_vec
        # Map 0..4 -> gate=1 if >=1 else 0 (80% pass per gate)
        h_pass = (X_ext[:, 19] >= 1).astype(float)
        k_pass = (X_ext[:, 20] >= 1).astype(float)
        fs_pass = (X_ext[:, 21] >= 1).astype(float)
        return ((iri >= 70.0) & (h_pass == 1) & (k_pass == 1) & (fs_pass == 1)).astype(float)

    s1_g1, st_g1 = saltelli_sobol(fn_g1_a, n_base, 22, rng)

    # Morris elementary effects (r=300 trajectories, delta=1 step on {0,1,2,3,4})
    r_traj = 300
    ee_iri5 = np.zeros((r_traj, 19))
    ee_pass5 = np.zeros((r_traj, 19))
    for t in range(r_traj):
        x = rng.integers(0, 5, size=19).astype(float)
        order = rng.permutation(19)
        y_curr = float(x @ w5_vec)
        p_curr = float(y_curr >= 70.0)
        for j in order:
            step = 1.0 if x[j] == 0 else (-1.0 if x[j] == 4 else (1.0 if rng.random() < 0.5 else -1.0))
            x[j] += step
            y_new = float(x @ w5_vec)
            p_new = float(y_new >= 70.0)
            ee_iri5[t, j] = (y_new - y_curr) / step
            ee_pass5[t, j] = (p_new - p_curr) / step
            y_curr, p_curr = y_new, p_new

    gsa_rows = []
    for idx, c in enumerate(INDICATORS):
        gsa_rows.append({
            "indicator": c,
            "S1_IRI5": round(float(s1_5[idx]), 5),
            "ST_IRI5": round(float(st_5[idx]), 5),
            "S1_IRI7": round(float(s1_7[idx]), 5),
            "ST_IRI7": round(float(st_7[idx]), 5),
            "S1_PassT70": round(float(s1_p5[idx]), 5),
            "ST_PassT70": round(float(st_p5[idx]), 5),
            "Interaction_PassT70": round(float(st_p5[idx] - s1_p5[idx]), 5),
            "Morris_mu_star_PassT70": round(float(np.mean(np.abs(ee_pass5[:, idx]))), 5),
            "Morris_sigma_PassT70": round(float(np.std(ee_pass5[:, idx], ddof=1)), 5),
        })

    with open(OUT_DIR / "exp01_gsa_sobol_morris.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(gsa_rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(gsa_rows)

    gate_names = ["Gate_H", "Gate_K", "Gate_Fs"]
    gate_sobol = {
        gate_names[i]: {
            "S1_G1A": round(float(s1_g1[19 + i]), 5),
            "ST_G1A": round(float(st_g1[19 + i]), 5),
            "interaction": round(float(st_g1[19 + i] - s1_g1[19 + i]), 5),
        }
        for i in range(3)
    }

    return {
        "n_base": n_base,
        "total_evals_per_model": n_base * (19 + 2),
        "sum_S1_PassT70": round(float(np.sum(s1_p5)), 5),
        "sum_ST_PassT70": round(float(np.sum(st_p5)), 5),
        "P01_S1_IRI5_mc": round(float(s1_5[0]), 5),
        "P01_ST_PassT70": round(float(st_p5[0]), 5),
        "P01_S1_G1A": round(float(s1_g1[0]), 5),
        "P01_ST_G1A": round(float(st_g1[0]), 5),
        "gates_G1A_sobol": gate_sobol,
        "top5_ST_PassT70": sorted(gsa_rows, key=lambda r: r["ST_PassT70"], reverse=True)[:5],
    }


def spearman_corr(x: np.ndarray, y: np.ndarray) -> float:
    def rankdata(a):
        order = np.argsort(a, kind="mergesort")
        ranks = np.empty_like(order, dtype=float)
        sorted_a = a[order]
        n = len(a)
        i = 0
        while i < n:
            j = i
            while j + 1 < n and sorted_a[j + 1] == sorted_a[i]:
                j += 1
            avg_rank = 0.5 * (i + j) + 1.0
            ranks[order[i : j + 1]] = avg_rank
            i = j + 1
        return ranks

    rx, ry = rankdata(x), rankdata(y)
    return float(np.corrcoef(rx, ry)[0, 1])


def part_c_scale_distortion(rng: np.random.Generator) -> dict:
    n = 50000
    w5_vec = np.array([float(exact_iri_weights(W5_NUM)[c] * 25) for c in INDICATORS])
    w7_vec = np.array([float(exact_iri_weights(W7_NUM)[c] * 25) for c in INDICATORS])
    X = rng.integers(0, 5, size=(n, 19))

    base5 = X @ w5_vec
    base7 = X @ w7_vec
    base_pass5 = base5 >= 70.0
    base_pass7 = base7 >= 70.0

    scales = {
        "convex": np.array([0.0, 0.4, 1.2, 2.4, 4.0]),
        "concave": np.array([0.0, 1.6, 2.8, 3.6, 4.0]),
        "threshold_compressed": np.array([0.0, 0.5, 1.0, 3.0, 4.0]),
        "asymmetric_high": np.array([0.0, 1.0, 2.0, 3.5, 4.0]),
    }

    # Subsample 3000 cases -> 4,498,500 pairs? Use 50,000 random pairs for exact fast pairwise rank reversal
    p_i = rng.integers(0, n, size=100000)
    p_j = rng.integers(0, n, size=100000)
    valid_pair = p_i != p_j
    p_i, p_j = p_i[valid_pair], p_j[valid_pair]
    diff_base5 = base5[p_i] - base5[p_j]
    strict_base5 = diff_base5 != 0

    results = {}
    for name, lut in scales.items():
        Xt = lut[X]
        s5 = Xt @ w5_vec
        s7 = Xt @ w7_vec
        flip5 = float(np.mean((s5 >= 70.0) != base_pass5))
        flip7 = float(np.mean((s7 >= 70.0) != base_pass7))
        diff_s5 = s5[p_i] - s5[p_j]
        rev_rate5 = float(np.mean((diff_base5[strict_base5] * diff_s5[strict_base5]) < 0))
        results[name] = {
            "mapping": lut.tolist(),
            "IRI5_spearman_rho": round(spearman_corr(base5, s5), 6),
            "IRI5_pairwise_rank_reversal_rate": round(rev_rate5, 6),
            "IRI5_T70_decision_flip_rate": round(flip5, 6),
            "IRI5_pass_rate_base": round(float(np.mean(base_pass5)), 6),
            "IRI5_pass_rate_rescaled": round(float(np.mean(s5 >= 70.0)), 6),
            "IRI7_T70_decision_flip_rate": round(flip7, 6),
            "IRI7_pass_rate_base": round(float(np.mean(base_pass7)), 6),
            "IRI7_pass_rate_rescaled": round(float(np.mean(s7 >= 70.0)), 6),
        }
    return {"n_cases": n, "n_pairs": int(len(p_i)), "scales": results}


def part_d_correlation_double_counting(rng: np.random.Generator) -> dict:
    n = 50000
    w5_vec = np.array([float(exact_iri_weights(W5_NUM)[c] * 25) for c in INDICATORS[:11]])
    # Discretize standard normal into 5 equal-probability bins {0,1,2,3,4}
    # Standard normal quantiles for 0.2, 0.4, 0.6, 0.8:
    cuts = np.array([-0.84162123, -0.25334710, 0.25334710, 0.84162123])

    out = {"within_S_only": {}, "shared_fact_all_PSNCR": {}}
    for rho in [0.0, 0.3, 0.6, 0.85]:
        # Regime 1: correlation only within S01..S04 (indices 1..4)
        cov1 = np.eye(11)
        for a in range(1, 5):
            for b in range(1, 5):
                if a != b:
                    cov1[a, b] = rho
        L1 = np.linalg.cholesky(cov1)
        Z1 = rng.standard_normal((n, 11)) @ L1.T
        X1 = np.digitize(Z1, cuts).astype(float)
        y1 = X1 @ w5_vec
        out["within_S_only"][str(rho)] = {
            "mean_IRI5": round(float(np.mean(y1)), 4),
            "std_IRI5": round(float(np.std(y1, ddof=1)), 4),
            "var_IRI5": round(float(np.var(y1, ddof=1)), 4),
            "pass_rate_T70": round(float(np.mean(y1 >= 70.0)), 6),
        }

        # Regime 2: shared-fact correlation across all 11 PSNCR indicators
        cov2 = np.full((11, 11), rho)
        np.fill_diagonal(cov2, 1.0)
        L2 = np.linalg.cholesky(cov2)
        Z2 = rng.standard_normal((n, 11)) @ L2.T
        X2 = np.digitize(Z2, cuts).astype(float)
        y2 = X2 @ w5_vec
        out["shared_fact_all_PSNCR"][str(rho)] = {
            "mean_IRI5": round(float(np.mean(y2)), 4),
            "std_IRI5": round(float(np.std(y2, ddof=1)), 4),
            "var_IRI5": round(float(np.var(y2, ddof=1)), 4),
            "pass_rate_T70": round(float(np.mean(y2 >= 70.0)), 6),
        }

    # Add variance inflation ratios vs rho=0
    base_v1 = out["within_S_only"]["0.0"]["var_IRI5"]
    base_v2 = out["shared_fact_all_PSNCR"]["0.0"]["var_IRI5"]
    for rho_s in out["within_S_only"]:
        out["within_S_only"][rho_s]["var_inflation_ratio"] = round(out["within_S_only"][rho_s]["var_IRI5"] / base_v1, 4)
        out["shared_fact_all_PSNCR"][rho_s]["var_inflation_ratio"] = round(out["shared_fact_all_PSNCR"][rho_s]["var_IRI5"] / base_v2, 4)
    return {"n_cases": n, **out}


def part_e_counterexamples_and_unknown_phase(rng: np.random.Generator) -> dict:
    # CE-IRRM-01: High IRI5=85.9375 forced to G1-E by K02=0
    s1 = {c: Q(3) for c in INDICATORS}
    s1["P01"] = Q(4)
    s1["N01"] = Q(4)
    lo1, hi1 = exact_bounds(s1, W5_NUM)
    i1 = quant_i(lo1, hi1, Q(70))
    g1_with_k0 = decide_g1(h=1, k=0, i=i1, fs=1, v=0)

    # CE-IRRM-02a: RP-002 §6.4 divergence (IRI5 < 70, IRI7 >= 70)
    s2a = {
        "P01": Q(3), "S01": Q(3), "S02": Q(2), "S03": Q(2), "S04": Q(3),
        "N01": Q(3), "N02": Q(3), "C01": Q(3), "C02": Q(3), "R01": Q(2), "R02": Q(2),
        "E01": Q(4), "E02": Q(3), "E03": Q(3), "E04": Q(3),
        "F01": Q(3), "F02": Q(4), "F03": Q(4), "F04": Q(3),
    }
    lo2a_5, hi2a_5 = exact_bounds(s2a, W5_NUM)
    lo2a_7, hi2a_7 = exact_bounds(s2a, W7_NUM)

    # CE-IRRM-02b: Reverse divergence (IRI5 = 75 >= 70, IRI7 = 65 < 70; low E/F)
    s2b = {c: Q(3) for c in INDICATORS}
    for c in ["E01", "E02", "E03", "E04", "F01", "F02", "F03", "F04"]:
        s2b[c] = Q(1)
    lo2b_5, hi2b_5 = exact_bounds(s2b, W5_NUM)
    lo2b_7, hi2b_7 = exact_bounds(s2b, W7_NUM)

    # CE-IRRM-03: Single U on P01 causes interval width 31.25 and straddles T=70
    s3 = {c: Q(3) for c in INDICATORS}
    s3["P01"] = None
    lo3, hi3 = exact_bounds(s3, W5_NUM)
    i3 = quant_i(lo3, hi3, Q(70))
    g3 = decide_g1(h=1, k=1, i=i3, fs=1, v=0)

    # CE-IRRM-04: U-count phase transition across k=0..11 among IRI5 indicators
    w5_vec = np.array([float(exact_iri_weights(W5_NUM)[c] * 25) for c in IRI5_INDICATORS])
    n_mc = 20000
    phase_rows = []
    for k_u in range(12):
        X = rng.integers(0, 5, size=(n_mc, 11)).astype(float)
        # Randomly choose k_u positions per row to set as U
        if k_u == 0:
            lo = X @ w5_vec
            hi = lo.copy()
        else:
            # Vectorized random k_u mask
            noise = rng.random((n_mc, 11))
            idx_u = np.argsort(noise, axis=1)[:, :k_u]
            mask = np.zeros((n_mc, 11), dtype=bool)
            mask[np.arange(n_mc)[:, None], idx_u] = True
            X_lo = np.where(mask, 0.0, X)
            X_hi = np.where(mask, 4.0, X)
            lo = X_lo @ w5_vec
            hi = X_hi @ w5_vec
        p_pass = float(np.mean(lo >= 70.0))
        p_fail = float(np.mean(hi < 70.0))
        p_undec = float(np.mean((lo < 70.0) & (hi >= 70.0)))
        mean_w = float(np.mean(hi - lo))
        phase_rows.append({
            "k_unknown": k_u,
            "P_I_eq_1_pass": round(p_pass, 5),
            "P_I_eq_0_fail": round(p_fail, 5),
            "P_I_eq_minus1_undecidable": round(p_undec, 5),
            "mean_interval_width": round(mean_w, 4),
        })

    with open(OUT_DIR / "exp01_unknown_phase_transition.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(phase_rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(phase_rows)

    # Exact Clopper-Pearson zero-error cross-check (reproducing repo M5E audit)
    cp_59 = 1.0 - (0.05 ** (1.0 / 59))
    cp_58 = 1.0 - (0.05 ** (1.0 / 58))
    cp_72_bonf = 1.0 - (0.025 ** (1.0 / 72))
    cp_71_bonf = 1.0 - (0.025 ** (1.0 / 71))

    return {
        "CE_IRRM_01_high_score_gate_veto": {
            "IRI5_exact": str(lo1), "IRI5_float": float(lo1), "I": i1, "K": 0, "G1": g1_with_k0
        },
        "CE_IRRM_02a_RP002_divergence": {
            "IRI5_exact": str(lo2a_5), "IRI5_float": float(lo2a_5), "I_IRI5": quant_i(lo2a_5, hi2a_5),
            "IRI7_exact": str(lo2a_7), "IRI7_float": float(lo2a_7), "I_IRI7": quant_i(lo2a_7, hi2a_7),
        },
        "CE_IRRM_02b_reverse_EF_divergence": {
            "IRI5_exact": str(lo2b_5), "IRI5_float": float(lo2b_5), "I_IRI5": quant_i(lo2b_5, hi2b_5),
            "IRI7_exact": str(lo2b_7), "IRI7_float": float(lo2b_7), "I_IRI7": quant_i(lo2b_7, hi2b_7),
        },
        "CE_IRRM_03_single_P01_U": {
            "lo_exact": str(lo3), "hi_exact": str(hi3), "lo": float(lo3), "hi": float(hi3),
            "width": float(hi3 - lo3), "I": i3, "G1": g3,
        },
        "CE_IRRM_04_unknown_phase_transition": phase_rows,
        "clopper_pearson_crosscheck": {
            "N59_alpha005": round(cp_59, 7),
            "N58_alpha005": round(cp_58, 7),
            "N72_bonf_alpha0025": round(cp_72_bonf, 7),
            "N71_bonf_alpha0025": round(cp_71_bonf, 7),
        },
    }


def main():
    rng = np.random.default_rng(SEED)
    summary = {
        "experiment": "exp01_irrm_gsa_and_weights",
        "seed": SEED,
        "validation_type": "理论证明 + 计算验证 + 模拟验证 + 构造案例验证（非真实实证验证）",
        "part_a_weight_concentration": part_a_weight_concentration(),
        "part_b_gsa": part_b_gsa(rng),
        "part_c_scale_distortion": part_c_scale_distortion(rng),
        "part_d_correlation_double_counting": part_d_correlation_double_counting(rng),
        "part_e_counterexamples_and_unknown_phase": part_e_counterexamples_and_unknown_phase(rng),
    }
    out_path = OUT_DIR / "exp01_summary.json"
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[exp01] OK -> {out_path}")
    print(f"  IRI5 HHI={summary['part_a_weight_concentration']['IRI5_HHI']:.5f}, N_eff={summary['part_a_weight_concentration']['IRI5_N_eff']:.3f}, P01 VarShare={summary['part_a_weight_concentration']['IRI5_P01_variance_share']:.4f}")
    print(f"  Scale distortion (convex) IRI5 T70 flip={summary['part_c_scale_distortion']['scales']['convex']['IRI5_T70_decision_flip_rate']:.4f}, rank rev={summary['part_c_scale_distortion']['scales']['convex']['IRI5_pairwise_rank_reversal_rate']:.4f}")
    print(f"  Corr rho=0.85 all-PSNCR var inflation={summary['part_d_correlation_double_counting']['shared_fact_all_PSNCR']['0.85']['var_inflation_ratio']}x, passT70={summary['part_d_correlation_double_counting']['shared_fact_all_PSNCR']['0.85']['pass_rate_T70']:.4f}")


if __name__ == "__main__":
    main()
