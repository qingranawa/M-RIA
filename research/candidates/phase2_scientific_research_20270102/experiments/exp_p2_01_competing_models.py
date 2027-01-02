"""Experiment P2-01: Unified Competing Models Benchmark (IRRM Core Mechanisms).

Compares current M-RIA IRI5 linear weighted sum against mature competing models across:
  A. Aggregation: Linear (IRI5) vs CES (rho=-1, -0.5) vs Geometric vs Choquet (gamma=1.5)
  B. Decision Paradigm: Compensatory MAUT vs ELECTRE III Veto vs Lexicographic vs Veto-Hybrid
  C. Weighting: Frozen M1-M4 vs Deconcentrated vs Shannon Entropy vs CRITIC vs Minimax-Robust
  D. Uncertainty Propagation: Deterministic Interval [0,4] vs Credal p-box (Beta(1,1) / Beta(2,2))
  E. Evidence-Quality-Conditioned Decision Reliability (measurement error attenuation)

Verification Type: 计算验证 + 模拟验证 (SEED = 20270103).
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from reference_impl.mria_candidate_v2 import (
    SEED,
    IRI5_GROUPS,
    IRI5_DECONCENTRATED_WEIGHTS,
    evaluate_choquet_2additive,
    evaluate_electre_veto,
)

OUT_DIR = Path(__file__).resolve().parent / "outputs"

KEYS = ["P01", "S01", "S02", "S03", "S04", "N01", "N02", "C01", "C02", "R01", "R02"]
FROZEN_W = np.array(
    [25/80, 15/320, 15/320, 15/320, 15/320, 20/160, 20/160, 10/160, 10/160, 10/160, 10/160],
    dtype=float,
)
DECONC_W = np.array([float(IRI5_DECONCENTRATED_WEIGHTS[k]) for k in KEYS], dtype=float)
CRITICAL_IDX = [0, 1, 2, 5, 9]  # P01, S01, S02, N01, R01


def _ces(x_100: np.ndarray, w: np.ndarray, rho: float) -> np.ndarray:
    x_safe = np.maximum(x_100, 1e-6)
    return (np.sum(w * (x_safe ** rho), axis=1)) ** (1.0 / rho)


def _geom(x_100: np.ndarray, w: np.ndarray) -> np.ndarray:
    x_safe = np.maximum(x_100, 1e-3)
    return np.exp(np.sum(w * np.log(x_safe), axis=1))


def _choquet_batch(x_04: np.ndarray, w: np.ndarray, gamma: float = 1.5) -> np.ndarray:
    w_dict = {KEYS[i]: float(w[i]) for i in range(len(KEYS))}
    out = np.empty(x_04.shape[0], dtype=float)
    for idx in range(x_04.shape[0]):
        s_dict = {KEYS[i]: float(x_04[idx, i]) for i in range(len(KEYS))}
        out[idx] = evaluate_choquet_2additive(s_dict, w_dict, gamma=gamma)
    return out


def _entropy_weights(X: np.ndarray) -> np.ndarray:
    P = (X + 1e-9) / np.sum(X + 1e-9, axis=0, keepdims=True)
    n = X.shape[0]
    E = -np.sum(P * np.log(np.maximum(P, 1e-12)), axis=0) / np.log(n)
    d = np.maximum(1.0 - E, 1e-9)
    return d / np.sum(d)


def _critic_weights(X: np.ndarray) -> np.ndarray:
    # Diakoulaki et al. (1995): C_j = sigma_j * sum_k (1 - r_jk)
    std = np.std(X, axis=0)
    corr = np.corrcoef(X, rowvar=False)
    corr = np.nan_to_num(corr, nan=0.0)
    info = std * np.sum(1.0 - corr, axis=1)
    info = np.maximum(info, 1e-9)
    return info / np.sum(info)


def run() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)

    # Synthetic benchmark cases: 6,000 cases with 20% severe single-dimension defect cases
    n_total = 6000
    n_defect = 1200
    n_clean = n_total - n_defect

    # Clean cases: moderately correlated latent quality
    z_clean = rng.normal(0.0, 1.0, size=(n_clean, 1))
    raw_clean = 2.6 + 0.75 * z_clean + rng.normal(0.0, 0.75, size=(n_clean, len(KEYS)))
    X_clean = np.clip(np.rint(raw_clean), 0, 4)

    # Severe single-dimension harm cases: high overall scores (3-4), but 1 critical indicator = 0
    X_def = rng.choice([3.0, 4.0], size=(n_defect, len(KEYS)), p=[0.45, 0.55])
    bad_dims = rng.choice(CRITICAL_IDX, size=n_defect)
    for i in range(n_defect):
        X_def[i, bad_dims[i]] = 0.0

    X = np.vstack([X_clean, X_def])
    is_defect = np.array([0] * n_clean + [1] * n_defect, dtype=int)
    X_100 = X * 25.0

    # --- A. Linear vs Nonlinear Aggregation ---
    s_lin = X_100 @ FROZEN_W
    s_lin_deconc = X_100 @ DECONC_W
    s_ces_m1 = _ces(X_100, DECONC_W, rho=-1.0)
    s_ces_m05 = _ces(X_100, DECONC_W, rho=-0.5)
    s_geom = _geom(X_100, DECONC_W)
    s_choq = _choquet_batch(X, DECONC_W, gamma=1.5)

    # --- B. Compensatory vs Non-Compensatory Outranking ---
    # Reference profile b for ELECTRE III: all indicators = 2.8 (equivalent to 70/100)
    ref_profile = {k: 2.8 for k in KEYS}
    deconc_dict = {KEYS[i]: float(DECONC_W[i]) for i in range(len(KEYS))}
    electre_pass = np.zeros(n_total, dtype=bool)
    for i in range(n_total):
        s_dict = {KEYS[j]: float(X[i, j]) for j in range(len(KEYS))}
        res = evaluate_electre_veto(s_dict, ref_profile, deconc_dict, q_indiff=0.25, p_pref=0.75, v_veto=2.0)
        electre_pass[i] = res["credibility"] >= 0.70

    lex_pass = np.all(X[:, CRITICAL_IDX] >= 2.0, axis=1) & (s_lin_deconc >= 70.0)
    veto_hybrid_pass = np.all(X[:, CRITICAL_IDX] >= 1.0, axis=1) & (s_lin_deconc >= 70.0)

    models_eval = [
        ("IRI5_Linear_Frozen", s_lin >= 70.0, s_lin),
        ("IRI5_Linear_Deconcentrated", s_lin_deconc >= 70.0, s_lin_deconc),
        ("CES_rho_minus0.5", s_ces_m05 >= 70.0, s_ces_m05),
        ("CES_rho_minus1.0", s_ces_m1 >= 70.0, s_ces_m1),
        ("Geometric_CobbDouglas", s_geom >= 70.0, s_geom),
        ("Choquet_Supermodular_g1.5", s_choq >= 70.0, s_choq),
        ("ELECTRE_III_Veto", electre_pass, None),
        ("Lexicographic_Floor2", lex_pass, None),
        ("Veto_Hybrid_Floor1", veto_hybrid_pass, None),
    ]

    agg_rows = []
    for name, pred_pass, scores in models_eval:
        fp_defect = float(np.mean(pred_pass[is_defect == 1]))
        pass_clean = float(np.mean(pred_pass[is_defect == 0]))
        overall_pass = float(np.mean(pred_pass))
        # High-quality clean recall: cases where all indicators >= 3
        hq_mask = (is_defect == 0) & np.all(X >= 3.0, axis=1)
        hq_recall = float(np.mean(pred_pass[hq_mask])) if np.any(hq_mask) else 1.0
        agg_rows.append({
            "model": name,
            "severe_defect_false_pass_rate": round(fp_defect, 6),
            "clean_pass_rate": round(pass_clean, 6),
            "high_quality_recall": round(hq_recall, 6),
            "overall_pass_rate": round(overall_pass, 6),
            "mean_score": round(float(np.mean(scores)), 4) if scores is not None else "",
        })

    # --- C. Weighting Mechanisms Comparison ---
    # Correlated clean dataset (shared factor rho=0.70 on S01-S04)
    z_s = rng.normal(0.0, 1.0, size=(3000, 1))
    X_w = rng.normal(2.2, 0.9, size=(3000, len(KEYS)))
    for j in [1, 2, 3, 4]:
        X_w[:, j] = 2.2 + 0.85 * z_s[:, 0] + 0.52 * rng.normal(0.0, 1.0, size=3000)
    X_w = np.clip(X_w, 0.0, 4.0)

    w_ent = _entropy_weights(X_w)
    w_crit = _critic_weights(X_w)
    # Minimax-robust equal-budget weight (uniform over 11 indicators minimizes worst-case HHI)
    w_minimax = np.full(len(KEYS), 1.0 / len(KEYS))

    weight_rows = []
    for wname, wvec in [
        ("Frozen_M1_M4", FROZEN_W),
        ("Candidate_Deconcentrated", DECONC_W),
        ("Shannon_Entropy", w_ent),
        ("CRITIC_CorrelationAware", w_crit),
        ("Minimax_Uniform", w_minimax),
    ]:
        hhi = float(np.sum(wvec ** 2))
        n_eff = 1.0 / hhi
        s_grp_share = float(np.sum(wvec[1:5]))
        p01_var_share = float((wvec[0] ** 2) / hhi)
        score_var = float(np.var((X_w * 25.0) @ wvec))
        weight_rows.append({
            "weighting": wname,
            "HHI": round(hhi, 6),
            "N_eff": round(n_eff, 4),
            "P01_weight": round(float(wvec[0]), 6),
            "P01_iid_var_share": round(p01_var_share, 6),
            "S_group_total_weight": round(s_grp_share, 6),
            "correlated_score_var": round(score_var, 4),
        })

    # --- D. Deterministic Interval vs Probabilistic Credal p-box ---
    # 2,000 cases with k in {1, 2, 3, 4} unknown indicators (each U=[0,4])
    pbox_rows = []
    for k_u in [1, 2, 3, 4]:
        n_sim = 1500
        det_undecided = 0
        det_widths = []
        pbox_decidable_90 = 0  # P(score >= 70) >= 0.90 or <= 0.10 under Beta(2,2)
        pbox_widths_90 = []
        for _ in range(n_sim):
            base = rng.choice([2.0, 3.0, 4.0], size=len(KEYS), p=[0.2, 0.45, 0.35])
            u_idx = rng.choice(len(KEYS), size=k_u, replace=False)
            lo = base.copy()
            hi = base.copy()
            lo[u_idx] = 0.0
            hi[u_idx] = 4.0
            d_lo = float((lo * 25.0) @ DECONC_W)
            d_hi = float((hi * 25.0) @ DECONC_W)
            det_widths.append(d_hi - d_lo)
            if d_lo < 70.0 <= d_hi:
                det_undecided += 1
            # Beta(2,2) inner draw (400 samples per case)
            b = rng.beta(2.0, 2.0, size=(400, k_u))
            draws = np.repeat(base[None, :], 400, axis=0)
            draws[:, u_idx] = b * 4.0
            sc = (draws * 25.0) @ DECONC_W
            p_pass = float(np.mean(sc >= 70.0))
            if p_pass >= 0.90 or p_pass <= 0.10:
                pbox_decidable_90 += 1
            pbox_widths_90.append(float(np.quantile(sc, 0.95) - np.quantile(sc, 0.05)))
        pbox_rows.append({
            "k_unknown": k_u,
            "det_undecided_rate": round(det_undecided / n_sim, 6),
            "det_mean_width": round(float(np.mean(det_widths)), 4),
            "pbox_decidable_90_rate": round(pbox_decidable_90 / n_sim, 6),
            "pbox_mean_90pct_width": round(float(np.mean(pbox_widths_90)), 4),
        })

    # --- E. Evidence-Quality-Conditioned Decision Reliability ---
    # True latent score T ~ Normal(68, 12^2); observed X = T + eps, eps ~ Normal(0, sigma_e^2)
    eq_rows = []
    n_eq = 20000
    t_true = rng.normal(68.0, 12.0, size=n_eq)
    true_pass = t_true >= 70.0
    for grade, sigma_e in [("E1_Verified_Log", 2.0), ("E2_Structured_Audit", 5.0), ("E3_Expert_Judgment", 9.0), ("E4_Weak_SelfReport", 15.0)]:
        obs = t_true + rng.normal(0.0, sigma_e, size=n_eq)
        rel = (12.0 ** 2) / (12.0 ** 2 + sigma_e ** 2)
        naive_flip = float(np.mean((obs >= 70.0) != true_pass))
        # Empirical-Bayes reliability-shrunk estimator: T_hat = mu + rel * (obs - mu)
        t_eb = 68.0 + rel * (obs - 68.0)
        eb_mse = float(np.mean((t_eb - t_true) ** 2))
        naive_mse = float(np.mean((obs - t_true) ** 2))
        # Risk-aware gray-zone: require |obs - 70| > 1.28 * sigma_e to decide without review
        decided = np.abs(obs - 70.0) > 1.28 * sigma_e
        cond_err = float(np.mean((obs[decided] >= 70.0) != true_pass[decided])) if np.any(decided) else 0.0
        eq_rows.append({
            "evidence_grade": grade,
            "sigma_e": sigma_e,
            "reliability_lambda": round(rel, 6),
            "naive_decision_error": round(naive_flip, 6),
            "naive_mse": round(naive_mse, 4),
            "eb_shrunk_mse": round(eb_mse, 4),
            "gray_zone_deferral_rate": round(1.0 - float(np.mean(decided)), 6),
            "post_deferral_error": round(cond_err, 6),
        })

    # Write CSVs with explicit LF line endings
    def _write_csv(path: Path, rows: list[dict]) -> None:
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)

    _write_csv(OUT_DIR / "exp_p2_01_aggregation_comparison.csv", agg_rows)
    _write_csv(OUT_DIR / "exp_p2_01_weighting_comparison.csv", weight_rows)
    _write_csv(OUT_DIR / "exp_p2_01_pbox_vs_interval.csv", pbox_rows)
    _write_csv(OUT_DIR / "exp_p2_01_evidence_reliability.csv", eq_rows)

    summary = {
        "experiment": "exp_p2_01_competing_models",
        "seed": SEED,
        "verification_type": "计算验证 + 模拟验证",
        "aggregation_comparison": agg_rows,
        "weighting_comparison": weight_rows,
        "pbox_vs_interval": pbox_rows,
        "evidence_reliability": eq_rows,
    }
    (OUT_DIR / "exp_p2_01_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return summary


if __name__ == "__main__":
    res = run()
    print(json.dumps(res, ensure_ascii=False, indent=2))
