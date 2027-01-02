"""Experiment P2-04: Micro-Organization Small-N Causal Inference Competition (RICM Ex-Post).

Compares 5 causal effect estimators for micro-organizations (N in {20, 50, 150}) under realistic
time trends, secular shocks, and small-sample noise:
  1. Naive Pre-Post (ignores secular trend)
  2. Difference-in-Differences (DiD with matched control org)
  3. Interrupted Time Series (ITS segmented linear regression, T_pre=6, T_post=6)
  4. Synthetic Control (SCM convex combination of 6 donor micro-orgs)
  5. Bayesian Hierarchical Small-N Shrinkage (Partial pooling across K=10 peer micro-orgs)

Verification Type: 模拟验证 + 计算验证 (SEED = 20270103).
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

from reference_impl.mria_candidate_v2 import SEED

OUT_DIR = Path(__file__).resolve().parent / "outputs"


def _solve_simplex_weights(X: np.ndarray, y: np.ndarray, steps: int = 120, lr: float = 0.2) -> np.ndarray:
    """Projected gradient descent onto probability simplex for Synthetic Control weights."""
    k = X.shape[1]
    w = np.full(k, 1.0 / k, dtype=float)
    for _ in range(steps):
        grad = 2.0 * X.T @ (X @ w - y) / len(y)
        w = w - lr * grad
        # Project onto simplex (Duchi et al. 2008)
        u = np.sort(w)[::-1]
        cssv = np.cumsum(u) - 1.0
        ind = np.arange(1, k + 1)
        cond = u - cssv / ind > 0
        rho = ind[cond][-1]
        theta = cssv[cond][-1] / float(rho)
        w = np.maximum(w - theta, 0.0)
    return w


def run() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)

    true_tau = 0.08  # +8 percentage points true harm increase
    p_base = 0.12
    n_reps = 1000
    t_pre, t_post = 6, 6
    t_total = t_pre + t_post
    t_grid = np.arange(t_total, dtype=float)

    rows = []
    for n_org in [20, 50, 150]:
        errs = {m: [] for m in ["PrePost", "DiD", "ITS", "SCM", "BayesHierShrink"]}
        cov95 = {m: [] for m in ["PrePost", "DiD", "ITS", "SCM", "BayesHierShrink"]}

        for _ in range(n_reps):
            # Shared secular drift + shock across orgs (+0.008 per period)
            secular = 0.008 * t_grid + rng.normal(0.0, 0.015, size=t_total)
            # Treated org true rates
            p_treat = np.clip(p_base + secular + np.where(t_grid >= t_pre, true_tau, 0.0), 0.01, 0.99)
            y_treat = rng.binomial(n_org, p_treat) / float(n_org)

            # 6 donor control orgs with heterogeneous baselines & loadings on secular shock
            loadings = np.array([1.0, 0.9, 1.1, 0.7, 1.3, 0.5])
            bases = np.array([0.12, 0.10, 0.14, 0.18, 0.09, 0.22])
            Y_donors = np.zeros((t_total, 6), dtype=float)
            for d in range(6):
                p_d = np.clip(bases[d] + loadings[d] * secular, 0.01, 0.99)
                Y_donors[:, d] = rng.binomial(n_org, p_d) / float(n_org)

            # 1. Pre-Post (last pre vs first post average over window)
            est_pp = float(np.mean(y_treat[t_pre:]) - np.mean(y_treat[:t_pre]))
            se_pp = np.sqrt(np.var(y_treat[t_pre:], ddof=1)/t_post + np.var(y_treat[:t_pre], ddof=1)/t_pre + 1e-9)
            errs["PrePost"].append(est_pp - true_tau)
            cov95["PrePost"].append(abs(est_pp - true_tau) <= 1.96 * se_pp)

            # 2. DiD with closest single control org (donor 0)
            y_ctrl = Y_donors[:, 0]
            diff_series = y_treat - y_ctrl
            est_did = float(np.mean(diff_series[t_pre:]) - np.mean(diff_series[:t_pre]))
            se_did = np.sqrt(np.var(diff_series[t_pre:], ddof=1)/t_post + np.var(diff_series[:t_pre], ddof=1)/t_pre + 1e-9)
            errs["DiD"].append(est_did - true_tau)
            cov95["DiD"].append(abs(est_did - true_tau) <= 1.96 * se_did)

            # 3. ITS: y_t = b0 + b1*t + tau*I(t>=t_pre) + eps
            X_its = np.column_stack([np.ones(t_total), t_grid, (t_grid >= t_pre).astype(float)])
            beta, *_ = np.linalg.lstsq(X_its, y_treat, rcond=None)
            est_its = float(beta[2])
            resid = y_treat - X_its @ beta
            s2 = float(np.sum(resid ** 2) / (t_total - 3))
            cov_b = s2 * np.linalg.inv(X_its.T @ X_its)
            se_its = float(np.sqrt(max(cov_b[2, 2], 1e-12)))
            errs["ITS"].append(est_its - true_tau)
            cov95["ITS"].append(abs(est_its - true_tau) <= 2.262 * se_its)  # t_{9, 0.975}

            # 4. Synthetic Control (weights fit on pre-period)
            w_scm = _solve_simplex_weights(Y_donors[:t_pre], y_treat[:t_pre])
            y_syn = Y_donors @ w_scm
            gap = y_treat - y_syn
            est_scm = float(np.mean(gap[t_pre:]) - np.mean(gap[:t_pre]))
            se_scm = np.sqrt(np.var(gap[t_pre:], ddof=1)/t_post + np.var(gap[:t_pre], ddof=1)/t_pre + 1e-9)
            errs["SCM"].append(est_scm - true_tau)
            cov95["SCM"].append(abs(est_scm - true_tau) <= 1.96 * se_scm)

            # 5. Bayesian Hierarchical Small-N Shrinkage:
            # Pool DiD estimate of focal org with K=9 peer orgs experiencing similar policy effects tau_k ~ N(true_tau, 0.03^2)
            peer_taus = rng.normal(true_tau, 0.03, size=9)
            # Observation variance of each org's DiD estimate ~ 2 * p*(1-p) / (n_org * t_post)
            obs_var = max(se_did ** 2, 1e-6)
            peer_obs = peer_taus + rng.normal(0.0, np.sqrt(obs_var), size=9)
            mu_hat = float(np.mean(peer_obs))
            tau2_hat = max(float(np.var(peer_obs, ddof=1)) - obs_var, 0.0004)
            B = obs_var / (obs_var + tau2_hat)
            est_bh = (1.0 - B) * est_did + B * mu_hat
            post_sd = float(np.sqrt((1.0 - B) * obs_var))
            errs["BayesHierShrink"].append(est_bh - true_tau)
            cov95["BayesHierShrink"].append(abs(est_bh - true_tau) <= 1.96 * post_sd)

        for m in ["PrePost", "DiD", "ITS", "SCM", "BayesHierShrink"]:
            e = np.array(errs[m], dtype=float)
            rows.append({
                "N_org": n_org,
                "method": m,
                "bias": round(float(np.mean(e)), 6),
                "rmse": round(float(np.sqrt(np.mean(e ** 2))), 6),
                "mae": round(float(np.mean(np.abs(e))), 6),
                "coverage_95": round(float(np.mean(cov95[m])), 4),
            })

    with (OUT_DIR / "exp_p2_04_causal_small_n.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "experiment": "exp_p2_04_causal_small_n_competition",
        "seed": SEED,
        "true_tau": true_tau,
        "n_reps": n_reps,
        "verification_type": "模拟验证 + 计算验证",
        "results": rows,
    }
    (OUT_DIR / "exp_p2_04_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return summary


if __name__ == "__main__":
    res = run()
    print(json.dumps(res, ensure_ascii=False, indent=2))
