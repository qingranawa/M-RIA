#!/usr/bin/env python3
"""Experiment 02: Small-Panel (M=3..5) Identifiability & Non-Identifiability of
Dawid-Skene EM vs Hierarchical Bayesian DS vs Minimax Robust vs Walley IDM Credal Sets.

Deterministic pure-Python stdlib implementation (SEED = 20270104).
"""
from __future__ import annotations

import csv
import json
import math
import random
from pathlib import Path

SEED = 20270104


def dawid_skene_em(
    votes: list[list[int]],
    laplace: float = 0.5,
    max_iter: int = 40,
    tol: float = 1e-6,
    prior_strength: float = 0.0,
    prior_acc: float = 0.70,
) -> tuple[list[float], list[float]]:
    """Binary Dawid-Skene EM (with optional Bayesian Beta prior on rater accuracy
    when prior_strength > 0). Returns (posterior_p1_per_item, estimated_acc_per_rater).
    """
    n_items = len(votes)
    m_raters = len(votes[0])
    # Initialize from majority vote
    q = [sum(row) / m_raters for row in votes]
    pi = max(0.05, min(0.95, sum(q) / n_items))

    # Confusion matrices: sens[m] = P(v=1|y=1), spec[m] = P(v=0|y=0)
    sens = [0.75] * m_raters
    spec = [0.75] * m_raters

    for _ in range(max_iter):
        # M-step
        pi_new = max(1e-4, min(1.0 - 1e-4, sum(q) / n_items))
        for m in range(m_raters):
            tp = sum(q[i] for i in range(n_items) if votes[i][m] == 1)
            fn = sum(q[i] for i in range(n_items) if votes[i][m] == 0)
            tn = sum(1.0 - q[i] for i in range(n_items) if votes[i][m] == 0)
            fp = sum(1.0 - q[i] for i in range(n_items) if votes[i][m] == 1)
            a_p = prior_strength * prior_acc
            b_p = prior_strength * (1.0 - prior_acc)
            sens[m] = (tp + laplace + a_p) / (tp + fn + 2.0 * laplace + prior_strength)
            spec[m] = (tn + laplace + a_p) / (tn + fp + 2.0 * laplace + prior_strength)

        # E-step
        max_diff = abs(pi_new - pi)
        pi = pi_new
        q_new = []
        for i in range(n_items):
            log_p1 = math.log(pi)
            log_p0 = math.log(1.0 - pi)
            for m in range(m_raters):
                if votes[i][m] == 1:
                    log_p1 += math.log(max(1e-9, sens[m]))
                    log_p0 += math.log(max(1e-9, 1.0 - spec[m]))
                else:
                    log_p1 += math.log(max(1e-9, 1.0 - sens[m]))
                    log_p0 += math.log(max(1e-9, spec[m]))
            m_log = max(log_p1, log_p0)
            p1 = math.exp(log_p1 - m_log)
            p0 = math.exp(log_p0 - m_log)
            qi = p1 / (p1 + p0)
            max_diff = max(max_diff, abs(qi - q[i]))
            q_new.append(qi)
        q = q_new
        if max_diff < tol:
            break

    est_acc = [0.5 * (sens[m] + spec[m]) for m in range(m_raters)]
    return q, est_acc


def walley_idm_decision(row: list[int], s: float = 2.0, rho_cm_upper: float = 0.0) -> tuple[str, float, float]:
    """Walley Imprecise Dirichlet Model (IDM) interval [p_low, p_high] for binary votes,
    with effective sample size deflation m_eff = m / (1 + (m - 1) * rho_cm_upper)
    under possible common-mode rater correlation.
    """
    m = len(row)
    k = sum(row)
    m_eff = m / (1.0 + (m - 1.0) * rho_cm_upper)
    k_eff = (k / m) * m_eff
    p_low = k_eff / (m_eff + s)
    p_high = (k_eff + s) / (m_eff + s)
    if p_low > 0.5:
        return "PASS", p_low, p_high
    if p_high < 0.5:
        return "FAIL", p_low, p_high
    return "INDETERMINATE", p_low, p_high


def generate_panel_dataset(
    rng: random.Random,
    n_items: int,
    m_raters: int,
    regime: str,
) -> tuple[list[int], list[list[int]]]:
    """Generate ground truth y in {0,1} and M-rater votes under 4 regimes:
    - independent_good: independent raters, acc in [0.75, 0.85]
    - majority_adversarial_flip: 2 of 3 (or 3 of 5) raters systematically biased/inverted (acc=0.25)
    - correlated_common_mode_050: independent acc=0.78, but 50% prob of shared common-mode error on bad items
    - small_n_heterogeneous: N=15, M=3, one expert (0.90), two noisy (0.55)
    """
    y = [1 if rng.random() < 0.5 else 0 for _ in range(n_items)]
    votes: list[list[int]] = []

    if regime == "independent_good":
        accs = [0.75 + 0.10 * (m / max(1, m_raters - 1)) for m in range(m_raters)]
        for yi in y:
            votes.append([yi if rng.random() < accs[m] else 1 - yi for m in range(m_raters)])
    elif regime == "majority_adversarial_flip":
        n_bad = (m_raters // 2) + 1
        accs = [0.25 if m < n_bad else 0.85 for m in range(m_raters)]
        for yi in y:
            votes.append([yi if rng.random() < accs[m] else 1 - yi for m in range(m_raters)])
    elif regime == "correlated_common_mode_050":
        # Shared institutional blind spot on y=0 (unsafe policy) with prob 0.45:
        # all raters simultaneously miss the defect and vote 1!
        for yi in y:
            if yi == 0 and rng.random() < 0.45:
                # Common-mode blind spot: all raters vote 1 except independent 0.15 whistleblow
                votes.append([0 if rng.random() < 0.15 else 1 for _ in range(m_raters)])
            else:
                votes.append([yi if rng.random() < 0.80 else 1 - yi for _ in range(m_raters)])
    elif regime == "small_n_heterogeneous":
        accs = [0.90] + [0.55] * (m_raters - 1)
        for yi in y:
            votes.append([yi if rng.random() < accs[m] else 1 - yi for m in range(m_raters)])
    else:
        raise ValueError(regime)
    return y, votes


def evaluate_regime(
    rng: random.Random,
    regime: str,
    m_raters: int,
    n_items: int,
    n_reps: int = 120,
) -> dict:
    # Track metrics for 5 aggregators:
    # 1. v04_majority
    # 2. v2_ds_em (unregularized Dawid-Skene EM, laplace=0.5)
    # 3. v2_ds_em_with_veto (DS-EM + minority dissent veto if >=1 rater votes 0)
    # 4. bayes_ds (Hierarchical Bayesian DS with Beta prior_strength=4.0, prior_acc=0.70)
    # 5. walley_idm (Imprecise Dirichlet Model s=2.0, rho_cm_upper=0.35 -> outputs PASS/FAIL/INDETERMINATE)
    stats = {
        k: {"correct": 0, "total": 0, "fp_catastrophic": 0, "neg_total": 0, "brier": 0.0, "abstain": 0}
        for k in ["v04_majority", "v2_ds_em", "v2_ds_veto", "bayes_ds", "walley_idm"]
    }

    for _ in range(n_reps):
        y, votes = generate_panel_dataset(rng, n_items, m_raters, regime)
        q_ds, _ = dawid_skene_em(votes, laplace=0.5, prior_strength=0.0)
        q_bds, _ = dawid_skene_em(votes, laplace=0.5, prior_strength=4.0, prior_acc=0.70)

        for i, yi in enumerate(y):
            row = votes[i]
            p_maj = sum(row) / m_raters
            pred_maj = 1 if p_maj >= 0.5 else 0
            pred_ds = 1 if q_ds[i] >= 0.5 else 0
            pred_ds_veto = 1 if (q_ds[i] >= 0.5 and all(v == 1 for v in row)) else 0
            pred_bds = 1 if q_bds[i] >= 0.5 else 0
            idm_dec, p_lo, p_hi = walley_idm_decision(row, s=2.0, rho_cm_upper=0.35)
            p_idm_mid = 0.5 * (p_lo + p_hi)

            for name, pred, prob in [
                ("v04_majority", pred_maj, p_maj),
                ("v2_ds_em", pred_ds, q_ds[i]),
                ("v2_ds_veto", pred_ds_veto, q_ds[i] if pred_ds_veto == 1 else 0.0),
                ("bayes_ds", pred_bds, q_bds[i]),
            ]:
                stats[name]["total"] += 1
                stats[name]["brier"] += (prob - yi) ** 2
                if pred == yi:
                    stats[name]["correct"] += 1
                if yi == 0:
                    stats[name]["neg_total"] += 1
                    if pred == 1:
                        stats[name]["fp_catastrophic"] += 1

            # IDM tracks abstention separately; catastrophic FP only when IDM affirmatively says PASS on y=0
            stats["walley_idm"]["total"] += 1
            stats["walley_idm"]["brier"] += (p_idm_mid - yi) ** 2
            if yi == 0:
                stats["walley_idm"]["neg_total"] += 1
                if idm_dec == "PASS":
                    stats["walley_idm"]["fp_catastrophic"] += 1
            if idm_dec == "INDETERMINATE":
                stats["walley_idm"]["abstain"] += 1
            elif (idm_dec == "PASS" and yi == 1) or (idm_dec == "FAIL" and yi == 0):
                stats["walley_idm"]["correct"] += 1

    out = {"regime": regime, "M": m_raters, "N": n_items}
    for name, s in stats.items():
        decided = max(1, s["total"] - s["abstain"])
        out[f"{name}_acc_on_decided"] = round(s["correct"] / decided, 4)
        out[f"{name}_cfar"] = round(s["fp_catastrophic"] / max(1, s["neg_total"]), 4)
        out[f"{name}_brier"] = round(s["brier"] / s["total"], 4)
        if name == "walley_idm":
            out["walley_idm_abstain_rate"] = round(s["abstain"] / s["total"], 4)
    return out


def main() -> None:
    out_dir = Path(__file__).resolve().parent / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)

    configs = [
        ("independent_good", 3, 20),
        ("independent_good", 5, 20),
        ("majority_adversarial_flip", 3, 20),
        ("majority_adversarial_flip", 5, 20),
        ("correlated_common_mode_050", 3, 20),
        ("correlated_common_mode_050", 5, 20),
        ("small_n_heterogeneous", 3, 15),
        ("small_n_heterogeneous", 5, 15),
    ]
    rows = [evaluate_regime(rng, reg, m, n) for reg, m, n in configs]

    with (out_dir / "exp02_small_panel_identifiability.csv").open("w", encoding="utf-8", newline="\n") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "experiment": "exp02_small_panel_identifiability_and_credal",
        "seed": SEED,
        "rows": rows,
        "key_findings": {
            "ds_em_label_flip_acc_M3_adversarial": rows[2]["v2_ds_em_acc_on_decided"],
            "ds_em_cfar_M3_adversarial": rows[2]["v2_ds_em_cfar"],
            "ds_em_cfar_M3_common_mode": rows[4]["v2_ds_em_cfar"],
            "walley_idm_cfar_M3_common_mode": rows[4]["walley_idm_cfar"],
            "walley_idm_abstain_M3_common_mode": rows[4]["walley_idm_abstain_rate"],
            "bayes_ds_brier_small_n_M3": rows[6]["bayes_ds_brier"],
            "v2_ds_em_brier_small_n_M3": rows[6]["v2_ds_em_brier"],
        },
    }
    (out_dir / "exp02_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary["key_findings"], indent=2))


if __name__ == "__main__":
    main()
