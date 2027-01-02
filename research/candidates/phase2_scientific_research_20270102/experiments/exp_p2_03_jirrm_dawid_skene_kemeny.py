"""Experiment P2-03: Multi-Reviewer Aggregation Competition (Equal-Weight vs Median vs Kemeny vs Veto vs Dawid-Skene).

Explicit Governance Distinction (per Codex review of Phase 1):
  - RP-007 JIRRM defines J, MRC, and INT for joint research review.
  - RP-001 Ch. 8 defines equal-weight multi-reviewer interval averaging.
  This experiment evaluates competing multi-reviewer aggregation rules under:
    Part A: Heterogeneous reviewer reliability + adversarial/noisy reviewers (Dawid-Skene EM vs Majority vs Equal-Weight)
    Part B: Whistleblower minority critical dissent (M in {3, 5, 7}: Equal-Weight vs Median vs Minority-Alert Veto)
    Part C: Ordinal policy ranking aggregation (Borda vs Kemeny-Young Condorcet consistency under decoy/strategic clones)

Verification Type: 计算验证 + 模拟验证 (SEED = 20270103).
"""
from __future__ import annotations

import csv
from fractions import Fraction
import json
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from reference_impl.mria_candidate_v2 import (
    SEED,
    aggregate_reviewers_veto_aware,
    fit_dawid_skene,
    kemeny_young_aggregate,
)

OUT_DIR = Path(__file__).resolve().parent / "outputs"


def run() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)

    # --- Part A: Dawid-Skene vs Majority Vote under Heterogeneous & Biased Reviewers ---
    # 7 reviewers: 2 high-skill experts (acc=0.92), 3 noisy reviewers (acc=0.58), 2 rubber-stamp biased reviewers (P(pass)=0.92)
    n_items = 250
    n_trials = 30
    acc_maj_list, acc_ds_list, fn_maj_list, fn_ds_list = [], [], [], []
    est_rel_acc = np.zeros(7, dtype=float)

    for _ in range(n_trials):
        y_true = rng.binomial(1, 0.55, size=n_items)  # 1=Pass, 0=Reject/Defect
        R = np.zeros((n_items, 7), dtype=int)
        # Experts 0,1: high symmetric accuracy 0.92
        for j in [0, 1]:
            flip = rng.random(n_items) > 0.92
            R[:, j] = np.where(flip, 1 - y_true, y_true)
        # Noisy 2,3,4: accuracy 0.58
        for j in [2, 3, 4]:
            flip = rng.random(n_items) > 0.58
            R[:, j] = np.where(flip, 1 - y_true, y_true)
        # Rubber-stamp biased 5,6: always say 1 with prob 0.92 regardless of true defect
        for j in [5, 6]:
            R[:, j] = (rng.random(n_items) < 0.92).astype(int)

        maj_pred = (np.sum(R, axis=1) >= 4).astype(int)
        ds = fit_dawid_skene(R, n_classes=2, max_iter=60, tol=1e-6, laplace=0.5)
        ds_pred = ds["predicted_labels"]
        # Align label permutation if EM flipped classes (check correlation with majority of experts)
        if np.mean(ds_pred == maj_pred) < 0.5:
            ds_pred = 1 - ds_pred

        acc_maj_list.append(float(np.mean(maj_pred == y_true)))
        acc_ds_list.append(float(np.mean(ds_pred == y_true)))
        # False-pass rate on true defect items (y_true == 0)
        def_mask = y_true == 0
        fn_maj_list.append(float(np.mean(maj_pred[def_mask] == 1)))
        fn_ds_list.append(float(np.mean(ds_pred[def_mask] == 1)))
        est_rel_acc += ds["reviewer_reliability"]

    part_a = {
        "n_items_per_trial": n_items,
        "n_trials": n_trials,
        "majority_accuracy": round(float(np.mean(acc_maj_list)), 6),
        "dawid_skene_accuracy": round(float(np.mean(acc_ds_list)), 6),
        "majority_defect_false_pass": round(float(np.mean(fn_maj_list)), 6),
        "dawid_skene_defect_false_pass": round(float(np.mean(fn_ds_list)), 6),
        "mean_estimated_reliability": [round(float(v / n_trials), 4) for v in est_rel_acc],
    }

    # --- Part B: Whistleblower Dissent Dilution (M in {3, 5, 7}) ---
    dissent_rows = []
    n_rep = 3000
    for m in [3, 5, 7]:
        fp_mean = 0
        fp_med = 0
        fp_veto = 0
        for _ in range(n_rep):
            # 1 whistleblower catches severe defect -> [25, 40]; M-1 others miss it -> [74, 88]
            intervals = [(Fraction(int(rng.integers(20, 36)), 1), Fraction(int(rng.integers(36, 48)), 1))]
            for _ in range(m - 1):
                lo_v = int(rng.integers(72, 82))
                hi_v = int(rng.integers(82, 94))
                intervals.append((Fraction(lo_v, 1), Fraction(hi_v, 1)))
            res = aggregate_reviewers_veto_aware(intervals, threshold=Fraction(70, 1), veto_alert_hi=Fraction(50, 1))
            if res["equal_weight_lo"] >= Fraction(70, 1):
                fp_mean += 1
            med_lo = sorted(lo for lo, _ in intervals)[m // 2]
            if med_lo >= Fraction(70, 1):
                fp_med += 1
            if res["status"] == "PASS_A":
                fp_veto += 1
        dissent_rows.append({
            "n_reviewers": m,
            "equal_weight_false_pass_rate": round(fp_mean / n_rep, 6),
            "median_false_pass_rate": round(fp_med / n_rep, 6),
            "minority_veto_false_pass_rate": round(fp_veto / n_rep, 6),
        })

    # --- Part C: Kemeny-Young vs Borda under Condorcet Winner + Clone/Decoy Alternatives ---
    # 5 policies (0=Condorcet Winner, 1=Contender, 2,3,4=Clones of 1).
    # 60% of reviewers rank 0 > 1 > 2 > 3 > 4; 40% rank 1 > 2 > 3 > 4 > 0.
    # Condorcet winner is 0 (beats every other 60%-40%), yet Borda gives 0 score 0.6*4+0.4*0=2.4 vs 1 score 0.6*3+0.4*4=3.4!
    n_k_trials = 200
    kemeny_cw_hits = 0
    borda_cw_hits = 0
    for _ in range(n_k_trials):
        rankings = []
        # 11 reviewers: 7 prefer 0 > 1 > 2 > 3 > 4 (with minor noise among clones), 4 prefer 1 > 2 > 3 > 4 > 0
        for _ in range(7):
            clones = list(rng.permutation([2, 3, 4]))
            rankings.append([0, 1] + clones)
        for _ in range(4):
            clones = list(rng.permutation([2, 3, 4]))
            rankings.append([1] + clones + [0])
        # Borda scores
        borda = np.zeros(5, dtype=float)
        for r in rankings:
            for pos, item in enumerate(r):
                borda[item] += (4 - pos)
        if int(np.argmax(borda)) == 0:
            borda_cw_hits += 1
        k_perm, _ = kemeny_young_aggregate(rankings)
        if k_perm[0] == 0:
            kemeny_cw_hits += 1

    part_c = {
        "n_trials": n_k_trials,
        "borda_condorcet_winner_rate": round(borda_cw_hits / n_k_trials, 6),
        "kemeny_young_condorcet_winner_rate": round(kemeny_cw_hits / n_k_trials, 6),
    }

    with (OUT_DIR / "exp_p2_03_dissent_dilution.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(dissent_rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(dissent_rows)

    summary = {
        "experiment": "exp_p2_03_jirrm_dawid_skene_kemeny",
        "seed": SEED,
        "verification_type": "计算验证 + 模拟验证",
        "part_a_dawid_skene_vs_majority": part_a,
        "part_b_dissent_dilution": dissent_rows,
        "part_c_kemeny_vs_borda": part_c,
    }
    (OUT_DIR / "exp_p2_03_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return summary


if __name__ == "__main__":
    res = run()
    print(json.dumps(res, ensure_ascii=False, indent=2))
