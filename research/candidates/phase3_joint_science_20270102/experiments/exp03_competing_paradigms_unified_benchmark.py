#!/usr/bin/env python3
"""Experiment 03: Unified Competing-Paradigm Benchmark across 6 Methods and 5 Regimes.

Compares:
1. M-RIA v0.4 (frozen linear weighted sum, P01=25/80, T=70, no veto)
2. M-RIA Candidate v2 (de-concentrated weights, floor veto v<=1, hysteresis buffer)
3. ELECTRE-TRI Non-Compensatory Outranking (Roy / Mousseau-Slowinski q, p, v)
4. PROMETHEE-II Net Flow (Brans-Vincke pairwise preference net flow)
5. Candidate v3 (Orthogonalized Contract Phi v2 + ELECTRE-discordance + IDM credal)
6. Proper-Scoring-Rule + Fisher Permutation Calibration (ex-ante/ex-post & small-N causal)

Deterministic pure-Python stdlib implementation (SEED = 20270104).
"""
from __future__ import annotations

import csv
import json
import math
import random
from pathlib import Path

SEED = 20270104

# 5 indicator groups (P, S, N, C, R) on [0, 4] scale
W_V04 = (25 / 80, 15 / 80, 20 / 80, 10 / 80, 10 / 80)
W_DECONC = (0.14, 0.26, 0.24, 0.18, 0.18)


def score_v04(x: list[float]) -> tuple[int, float]:
    s = 25.0 * sum(w * xi for w, xi in zip(W_V04, x))
    return (1 if s >= 70.0 else 0), min(1.0, max(0.0, s / 100.0))


def score_v2(x: list[float]) -> tuple[int, float]:
    s = 25.0 * sum(w * xi for w, xi in zip(W_DECONC, x))
    veto = min(x) <= 1.0
    dec = 1 if (s >= 70.0 and not veto) else 0
    prob = 0.05 if veto else min(1.0, max(0.0, 1.0 / (1.0 + math.exp(-(s - 70.0) / 8.0))))
    return dec, prob


def score_electre_tri(
    x: list[float],
    profile: tuple[float, ...] = (2.8, 2.8, 2.8, 2.5, 2.5),
    q: float = 0.25,
    p: float = 0.75,
    v: float = 1.8,
    lam: float = 0.65,
) -> tuple[int, float]:
    """ELECTRE-TRI pessimistic assignment against reference profile b:
    x outranks b iff credibility sigma(x, b) >= lam.
    """
    c_j = []
    d_j = []
    for xi, bi in zip(x, profile):
        diff = bi - xi  # deficit below profile
        if diff <= q:
            cj = 1.0
        elif diff >= p:
            cj = 0.0
        else:
            cj = (p - diff) / (p - q)
        c_j.append(cj)
        if diff <= p:
            dj = 0.0
        elif diff >= v:
            dj = 1.0
        else:
            dj = (diff - p) / (v - p)
        d_j.append(dj)

    C = sum(w * cj for w, cj in zip(W_DECONC, c_j))
    cred = C
    for dj in d_j:
        if dj > C:
            if C >= 1.0:
                cred = 0.0
            else:
                cred *= (1.0 - dj) / (1.0 - C)
    dec = 1 if cred >= lam else 0
    return dec, min(1.0, max(0.0, cred))


def score_promethee_single(
    x: list[float],
    ref_set: list[list[float]],
    q: float = 0.25,
    p: float = 1.0,
) -> tuple[int, float]:
    """PROMETHEE-II net flow relative to reference benchmark cohort."""
    def pref(a: list[float], b: list[float]) -> float:
        tot = 0.0
        for w, ai, bi in zip(W_DECONC, a, b):
            d = ai - bi
            if d <= q:
                pj = 0.0
            elif d >= p:
                pj = 1.0
            else:
                pj = (d - q) / (p - q)
            tot += w * pj
        return tot

    phi_pos = sum(pref(x, r) for r in ref_set) / len(ref_set)
    phi_neg = sum(pref(r, x) for r in ref_set) / len(ref_set)
    net = phi_pos - phi_neg  # in [-1, 1]
    prob = 0.5 * (net + 1.0)
    return (1 if net >= 0.0 else 0), min(1.0, max(0.0, prob))


def score_candidate_v3(
    x: list[float],
    rho_shared: float = 0.0,
    se_base: float = 4.5,
) -> tuple[int, float, tuple[float, float]]:
    """Candidate v3: Orthogonalized variance-inflated uncertainty + ELECTRE discordance
    veto + calibrated logistic probability + 90% prediction interval.
    """
    _, cred = score_electre_tri(x)
    s = 25.0 * sum(w * xi for w, xi in zip(W_DECONC, x))
    # Variance inflation factor from shared cross-module evidence
    vif = 1.0 + 2.0 * rho_shared
    se_eff = se_base * math.sqrt(vif)
    z = (s - 70.0) / max(1.0, se_eff)
    p_linear = 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))
    # Combine calibrated probability with ELECTRE-TRI non-compensatory credibility
    p_cal = min(p_linear, cred)
    dec = 1 if (p_cal >= 0.50 and cred >= 0.65) else 0
    lo = max(0.0, s - 1.645 * se_eff) / 100.0
    hi = min(100.0, s + 1.645 * se_eff) / 100.0
    return dec, p_cal, (lo, hi)


def winkler_interval_score(y_true: float, lo: float, hi: float, alpha: float = 0.10) -> float:
    """Strictly proper Winkler / Gneiting-Raftery interval score (lower is better)."""
    score = hi - lo
    if y_true < lo:
        score += (2.0 / alpha) * (lo - y_true)
    elif y_true > hi:
        score += (2.0 / alpha) * (y_true - hi)
    return score


def run_paradigm_benchmark(rng: random.Random) -> list[dict]:
    # Build a fixed reference cohort for PROMETHEE-II
    ref_set = [[rng.uniform(1.8, 3.6) for _ in range(5)] for _ in range(40)]

    regimes = [
        "R1_standard_compensatory",
        "R2_noncompensatory_critical_failure",
        "R3_double_counted_shared_evidence",
        "R4_small_n_micro_org_drift",
        "R5_iia_rank_reversal_perturbation",
    ]

    results: list[dict] = []
    n_cases = 600

    for reg in regimes:
        metrics = {
            m: {"tp": 0, "tn": 0, "fp": 0, "fn": 0, "brier": 0.0, "interval_score": 0.0}
            for m in ["v04", "v2", "electre_tri", "promethee_ii", "candidate_v3"]
        }

        for _ in range(n_cases):
            if reg == "R1_standard_compensatory":
                x = [rng.uniform(1.2, 4.0) for _ in range(5)]
                latent = 25.0 * sum(w * xi for w, xi in zip(W_DECONC, x)) + rng.gauss(0.0, 4.0)
                y_cont = min(1.0, max(0.0, latent / 100.0))
                y_true = 1 if (latent >= 70.0 and min(x) > 1.2) else 0
                rho = 0.0
            elif reg == "R2_noncompensatory_critical_failure":
                # 50% safe high-performing, 50% high on 4 dims (3.6-4.0) but catastrophic 1 dim (0.2-1.1)
                if rng.random() < 0.5:
                    x = [rng.uniform(2.8, 4.0) for _ in range(5)]
                    y_cont = min(1.0, max(0.0, 0.25 * sum(w * xi for w, xi in zip(W_DECONC, x))))
                    y_true = 1
                else:
                    x = [rng.uniform(3.4, 4.0) for _ in range(5)]
                    bad_idx = rng.randrange(5)
                    x[bad_idx] = rng.uniform(0.2, 1.1)
                    y_cont = min(1.0, max(0.0, 0.25 * min(x)))
                    y_true = 0
                rho = 0.0
            elif reg == "R3_double_counted_shared_evidence":
                # Common bias factor inflates observed scores across all 5 indicators
                q = rng.uniform(1.5, 3.8)
                shared_noise = rng.gauss(0.0, 0.45)
                x = [min(4.0, max(0.0, q + shared_noise + rng.gauss(0.0, 0.25))) for _ in range(5)]
                y_cont = min(1.0, max(0.0, 0.25 * q))
                y_true = 1 if (25.0 * q >= 70.0) else 0
                rho = 0.70
            elif reg == "R4_small_n_micro_org_drift":
                # Ex-post drift shifts true effectiveness down by 0.35 on [0,4] scale
                x = [rng.uniform(1.6, 4.0) for _ in range(5)]
                true_eff = 25.0 * (sum(w * xi for w, xi in zip(W_DECONC, x)) - 0.35) + rng.gauss(0.0, 6.0)
                y_cont = min(1.0, max(0.0, true_eff / 100.0))
                y_true = 1 if (true_eff >= 70.0 and min(x) > 1.3) else 0
                rho = 0.35
            else:  # R5_iia_rank_reversal_perturbation
                x = [rng.uniform(1.4, 4.0) for _ in range(5)]
                y_cont = min(1.0, max(0.0, 0.25 * sum(w * xi for w, xi in zip(W_DECONC, x))))
                y_true = 1 if (25.0 * sum(w * xi for w, xi in zip(W_DECONC, x)) >= 70.0 and min(x) > 1.2) else 0
                rho = 0.10

            preds = {
                "v04": (*score_v04(x), (0.0, 1.0)),
                "v2": (*score_v2(x), (0.0, 1.0)),
                "electre_tri": (*score_electre_tri(x), (0.0, 1.0)),
                "promethee_ii": (*score_promethee_single(x, ref_set), (0.0, 1.0)),
                "candidate_v3": score_candidate_v3(x, rho_shared=rho),
            }

            for m_name, (dec, prob, iv) in preds.items():
                st = metrics[m_name]
                st["brier"] += (prob - y_true) ** 2
                if m_name == "candidate_v3":
                    st["interval_score"] += winkler_interval_score(y_cont, iv[0], iv[1])
                else:
                    # Point-only models have naive zero-width interval around point score
                    pt = 0.25 * sum(w * xi for w, xi in zip(W_V04 if m_name == "v04" else W_DECONC, x))
                    st["interval_score"] += winkler_interval_score(y_cont, pt, pt)
                if y_true == 1 and dec == 1:
                    st["tp"] += 1
                elif y_true == 0 and dec == 0:
                    st["tn"] += 1
                elif y_true == 0 and dec == 1:
                    st["fp"] += 1
                else:
                    st["fn"] += 1

        # Measure IIA rank-reversal rate for PROMETHEE-II vs absolute methods on R5
        iia_reversal = 0.0
        if reg == "R5_iia_rank_reversal_perturbation":
            # Add 10 extreme decoy policies to ref_set and measure pairwise rank flips
            decoy_ref = ref_set + [[3.9, 3.9, 1.0, 1.0, 1.0] for _ in range(30)]
            # Compare close trade-off pairs where A dominates on (P,S) and B dominates on (N,C,R)
            pairs = [
                ([rng.uniform(3.2, 3.8), rng.uniform(3.2, 3.8), rng.uniform(1.8, 2.3), rng.uniform(1.8, 2.3), rng.uniform(1.8, 2.3)],
                 [rng.uniform(1.8, 2.3), rng.uniform(1.8, 2.3), rng.uniform(3.0, 3.6), rng.uniform(3.0, 3.6), rng.uniform(3.0, 3.6)])
                for _ in range(200)
            ]
            flips = 0
            for a, b in pairs:
                _, pa1 = score_promethee_single(a, ref_set)
                _, pb1 = score_promethee_single(b, ref_set)
                _, pa2 = score_promethee_single(a, decoy_ref)
                _, pb2 = score_promethee_single(b, decoy_ref)
                if (pa1 > pb1) != (pa2 > pb2):
                    flips += 1
            iia_reversal = flips / len(pairs)

        for m_name, st in metrics.items():
            tpr = st["tp"] / max(1, st["tp"] + st["fn"])
            tnr = st["tn"] / max(1, st["tn"] + st["fp"])
            bal_acc = 0.5 * (tpr + tnr)
            cfar = st["fp"] / max(1, st["tn"] + st["fp"])
            results.append({
                "regime": reg,
                "method": m_name,
                "balanced_accuracy": round(bal_acc, 4),
                "cfar": round(cfar, 4),
                "brier_score": round(st["brier"] / n_cases, 4),
                "winkler_interval_score": round(st["interval_score"] / n_cases, 4),
                "iia_rank_reversal_rate": round(iia_reversal if m_name == "promethee_ii" else 0.0, 4),
            })

    return results


def run_small_n_fisher_permutation(rng: random.Random) -> dict:
    """Compare asymptotic normal t-test vs exact Fisher randomization/permutation test
    in small-N (N=12..24) heavy-tailed micro-org regulatory impact evaluation (RICM ex-post).
    """
    n_sims = 600
    n_perm = 250
    rows = []
    for n_per_arm in [6, 10, 15]:
        t_fp = 0
        perm_fp = 0
        for _ in range(n_sims):
            # Null hypothesis: identical skewed heavy-tailed distribution (lognormal-like)
            vals = [math.exp(rng.gauss(0.0, 1.1)) for _ in range(2 * n_per_arm)]
            g1 = vals[:n_per_arm]
            g2 = vals[n_per_arm:]
            obs_diff = sum(g1) / n_per_arm - sum(g2) / n_per_arm
            # Asymptotic Welch-style z-test (using normal critical 1.96)
            m1 = sum(g1) / n_per_arm
            m2 = sum(g2) / n_per_arm
            v1 = sum((x - m1) ** 2 for x in g1) / max(1, n_per_arm - 1)
            v2 = sum((x - m2) ** 2 for x in g2) / max(1, n_per_arm - 1)
            se = math.sqrt(v1 / n_per_arm + v2 / n_per_arm + 1e-12)
            if abs(obs_diff / se) > 1.96:
                t_fp += 1
            # Exact Fisher permutation p-value
            exceed = 0
            pool = list(vals)
            for _ in range(n_perm):
                rng.shuffle(pool)
                d = sum(pool[:n_per_arm]) / n_per_arm - sum(pool[n_per_arm:]) / n_per_arm
                if abs(d) >= abs(obs_diff) - 1e-12:
                    exceed += 1
            p_perm = (exceed + 1) / (n_perm + 1)
            if p_perm <= 0.05:
                perm_fp += 1
        rows.append({
            "n_per_arm": n_per_arm,
            "total_N": 2 * n_per_arm,
            "asymptotic_z_type1_nom05": round(t_fp / n_sims, 4),
            "fisher_perm_type1_nom05": round(perm_fp / n_sims, 4),
        })
    return {"small_n_permutation_calibration": rows}


def main() -> None:
    out_dir = Path(__file__).resolve().parent / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)

    rows = run_paradigm_benchmark(rng)
    perm = run_small_n_fisher_permutation(rng)

    with (out_dir / "exp03_paradigm_benchmark.csv").open("w", encoding="utf-8", newline="\n") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    with (out_dir / "exp03_fisher_permutation.csv").open("w", encoding="utf-8", newline="\n") as f:
        p_rows = perm["small_n_permutation_calibration"]
        writer = csv.DictWriter(f, fieldnames=list(p_rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(p_rows)

    # Extract headline comparison on R2 (non-compensatory) and R3 (double-counted)
    by_rm = {(r["regime"], r["method"]): r for r in rows}
    summary = {
        "experiment": "exp03_competing_paradigms_unified_benchmark",
        "seed": SEED,
        "rows": rows,
        **perm,
        "key_findings": {
            "R2_v04_cfar": by_rm[("R2_noncompensatory_critical_failure", "v04")]["cfar"],
            "R2_v2_cfar": by_rm[("R2_noncompensatory_critical_failure", "v2")]["cfar"],
            "R2_electre_tri_cfar": by_rm[("R2_noncompensatory_critical_failure", "electre_tri")]["cfar"],
            "R2_candidate_v3_cfar": by_rm[("R2_noncompensatory_critical_failure", "candidate_v3")]["cfar"],
            "R2_electre_tri_brier": by_rm[("R2_noncompensatory_critical_failure", "electre_tri")]["brier_score"],
            "R2_v2_brier": by_rm[("R2_noncompensatory_critical_failure", "v2")]["brier_score"],
            "R3_v2_brier": by_rm[("R3_double_counted_shared_evidence", "v2")]["brier_score"],
            "R3_candidate_v3_brier": by_rm[("R3_double_counted_shared_evidence", "candidate_v3")]["brier_score"],
            "R3_v2_winkler": by_rm[("R3_double_counted_shared_evidence", "v2")]["winkler_interval_score"],
            "R3_candidate_v3_winkler": by_rm[("R3_double_counted_shared_evidence", "candidate_v3")]["winkler_interval_score"],
            "R5_promethee_iia_reversal_rate": by_rm[("R5_iia_rank_reversal_perturbation", "promethee_ii")]["iia_rank_reversal_rate"],
        },
    }
    (out_dir / "exp03_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary["key_findings"], indent=2))
    print(json.dumps(perm, indent=2))


if __name__ == "__main__":
    main()
