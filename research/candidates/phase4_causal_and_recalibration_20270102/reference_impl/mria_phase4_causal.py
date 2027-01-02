"""M-RIA Phase 4 Candidate Reference Implementation (CANDIDATE ONLY — NOT FORMAL SPEC).

Implements three pure-Python stdlib scientific modules for Issue #267:
1. Small-N (N=10..30) Synthetic Control (Abadie 2021) + Exact/MC Fisher Randomization
   Inference (Young 2019) + Rosenbaum (2002) sensitivity bounds, plus DiD, ITS, and
   Hierarchical Bayesian Shrinkage comparators.
2. Small-Sample (N=10..30) Nonparametric Confidence Regions for Cross-Module Error
   Correlation Matrix Sigma (Ledoit-Wolf 2004 shrinkage, Fisher-z UCB, Nonparametric
   Bootstrap UCB, and Contract Phi v2 Cauchy-Schwarz bound).
3. Non-Stationary Inter-Temporal Policy Drift Online Recalibration Protocol
   (Brier 1950, Winkler 1972 / Gneiting-Raftery 2007 strictly proper scoring rules,
   and Page 1954 / Hinkley 1971 two-sided CUSUM drift detector).

Zero third-party dependencies (pure Python 3.11+ stdlib).
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Sequence


# ---------------------------------------------------------------------------
# 1. Small-N Synthetic Control + Fisher Permutation + Rosenbaum Sensitivity
# ---------------------------------------------------------------------------

def project_simplex(v: Sequence[float]) -> list[float]:
    """Exact Euclidean projection onto the probability simplex {w >= 0, sum w = 1}."""
    n = len(v)
    if n == 0:
        raise ValueError("Cannot project empty vector onto simplex")
    u = sorted(v, reverse=True)
    cssv = 0.0
    rho = -1
    for i, val in enumerate(u):
        cssv += val
        if val - (cssv - 1.0) / (i + 1) > 0.0:
            rho = i
    theta = (sum(u[: rho + 1]) - 1.0) / (rho + 1)
    w = [max(x - theta, 0.0) for x in v]
    s = sum(w)
    if s <= 0.0:
        return [1.0 / n] * n
    return [x / s for x in w]


@dataclass(frozen=True)
class SyntheticControlFit:
    weights: tuple[float, ...]
    pre_rmspe: float
    post_rmspe: float
    rmspe_ratio: float
    att_post: float
    convex_hull_violated: bool
    donor_count: int
    pre_periods: int
    post_periods: int


def fit_synthetic_control(
    y_treated: Sequence[float],
    y_donors: Sequence[Sequence[float]],
    t0: int,
    l2_reg: float = 1e-4,
    max_iter: int = 400,
    tol: float = 1e-9,
) -> SyntheticControlFit:
    """Fit simplex-constrained Synthetic Control via accelerated projected gradient.

    y_treated: length T = T0 + T1
    y_donors: J sequences each of length T
    t0: number of pre-treatment periods (0..t0-1 are pre, t0..T-1 are post)
    """
    t_total = len(y_treated)
    j_donors = len(y_donors)
    if j_donors < 1:
        raise ValueError("At least 1 donor unit is required")
    if not (1 <= t0 < t_total):
        raise ValueError("Require 1 <= t0 < len(y_treated)")
    if any(len(d) != t_total for d in y_donors):
        raise ValueError("All donor series must match treated series length")

    # Check convex-hull condition on pre-treatment averages and period-wise range
    treated_pre_mean = sum(y_treated[:t0]) / t0
    donor_pre_means = [sum(d[:t0]) / t0 for d in y_donors]
    hull_violated = (
        treated_pre_mean < min(donor_pre_means) - 1e-9
        or treated_pre_mean > max(donor_pre_means) + 1e-9
    )

    # Precompute Gram matrix G = (1/t0) Y0^T Y0 + l2_reg * I and c = (1/t0) Y0^T y1
    gram = [[0.0] * j_donors for _ in range(j_donors)]
    rhs = [0.0] * j_donors
    inv_t0 = 1.0 / t0
    for i in range(j_donors):
        di = y_donors[i]
        s_rhs = 0.0
        for t in range(t0):
            s_rhs += di[t] * y_treated[t]
        rhs[i] = s_rhs * inv_t0
        for k in range(i, j_donors):
            dk = y_donors[k]
            s_g = 0.0
            for t in range(t0):
                s_g += di[t] * dk[t]
            val = s_g * inv_t0 + (l2_reg if i == k else 0.0)
            gram[i][k] = val
            gram[k][i] = val

    # Estimate Lipschitz constant L = lambda_max(2 * G) via Gershgorin upper bound
    max_row_sum = max(sum(abs(x) for x in row) for row in gram)
    step = 1.0 / max(2.0 * max_row_sum, 1e-9)

    w = [1.0 / j_donors] * j_donors
    y_acc = list(w)
    t_nesterov = 1.0

    for _ in range(max_iter):
        grad = [0.0] * j_donors
        for i in range(j_donors):
            gi = gram[i]
            dot = 0.0
            for k in range(j_donors):
                dot += gi[k] * y_acc[k]
            grad[i] = 2.0 * (dot - rhs[i])
        w_next = project_simplex([y_acc[i] - step * grad[i] for i in range(j_donors)])
        diff = max(abs(w_next[i] - w[i]) for i in range(j_donors))
        t_next = 0.5 * (1.0 + math.sqrt(1.0 + 4.0 * t_nesterov * t_nesterov))
        beta = (t_nesterov - 1.0) / t_next
        y_acc = [w_next[i] + beta * (w_next[i] - w[i]) for i in range(j_donors)]
        w = w_next
        t_nesterov = t_next
        if diff < tol:
            break

    # Compute pre/post residuals and ATT
    pre_sq = 0.0
    for t in range(t0):
        pred = sum(w[j] * y_donors[j][t] for j in range(j_donors))
        err = y_treated[t] - pred
        pre_sq += err * err
    pre_rmspe = math.sqrt(pre_sq / t0)

    t1 = t_total - t0
    post_sq = 0.0
    att_sum = 0.0
    for t in range(t0, t_total):
        pred = sum(w[j] * y_donors[j][t] for j in range(j_donors))
        gap = y_treated[t] - pred
        post_sq += gap * gap
        att_sum += gap
    post_rmspe = math.sqrt(post_sq / t1)
    att_post = att_sum / t1
    rmspe_ratio = post_rmspe / max(pre_rmspe, 1e-9)

    return SyntheticControlFit(
        weights=tuple(round(x, 8) for x in w),
        pre_rmspe=pre_rmspe,
        post_rmspe=post_rmspe,
        rmspe_ratio=rmspe_ratio,
        att_post=att_post,
        convex_hull_violated=hull_violated,
        donor_count=j_donors,
        pre_periods=t0,
        post_periods=t1,
    )


@dataclass(frozen=True)
class PermutationInferenceResult:
    treated_fit: SyntheticControlFit
    p_value_rmspe_ratio: float
    p_value_abs_att: float
    min_achievable_p_value: float
    donor_pool_sufficient_at_005: bool
    placebo_rmspe_ratios: tuple[float, ...]
    warning: str | None


def synthetic_control_permutation_test(
    panel: Sequence[Sequence[float]],
    t0: int,
    treated_idx: int = 0,
    l2_reg: float = 1e-4,
) -> PermutationInferenceResult:
    """Exact in-space Fisher randomization test across all N = J + 1 panel units.

    Implements Abadie, Diamond & Hainmueller (2010) / Abadie (2021) placebo-in-space
    RMSPE ratio test. Enforces explicit resolution floor p_min = 1 / N.
    """
    n_units = len(panel)
    if n_units < 2:
        raise ValueError("Panel must contain at least 2 units (1 treated + >=1 donor)")
    if not (0 <= treated_idx < n_units):
        raise ValueError("treated_idx out of range")

    fits: list[SyntheticControlFit] = []
    for idx in range(n_units):
        donors = [panel[k] for k in range(n_units) if k != idx]
        fits.append(fit_synthetic_control(panel[idx], donors, t0=t0, l2_reg=l2_reg))

    treated_fit = fits[treated_idx]
    ratios = [f.rmspe_ratio for f in fits]
    abs_atts = [abs(f.att_post) for f in fits]

    # Exact randomization p-value: fraction of units with statistic >= treated statistic
    p_ratio = sum(1 for r in ratios if r >= treated_fit.rmspe_ratio - 1e-12) / n_units
    p_att = sum(1 for a in abs_atts if a >= abs(treated_fit.att_post) - 1e-12) / n_units
    p_min = 1.0 / n_units
    sufficient = n_units >= 20  # J >= 19 required for p_min <= 0.05

    warnings: list[str] = []
    if not sufficient:
        warnings.append(
            f"INSUFFICIENT_DONOR_POOL: N={n_units} (J={n_units - 1}) has p_min={p_min:.4f} > 0.05"
        )
    if treated_fit.convex_hull_violated:
        warnings.append("CONVEX_HULL_VIOLATION: treated pre-treatment mean lies outside donor range")

    return PermutationInferenceResult(
        treated_fit=treated_fit,
        p_value_rmspe_ratio=p_ratio,
        p_value_abs_att=p_att,
        min_achievable_p_value=p_min,
        donor_pool_sufficient_at_005=sufficient,
        placebo_rmspe_ratios=tuple(round(r, 6) for r in ratios),
        warning="; ".join(warnings) if warnings else None,
    )


def fisher_sharp_null_test(
    treated_outcomes: Sequence[float],
    control_outcomes: Sequence[float],
    n_perm: int = 2000,
    seed: int = 20270105,
) -> tuple[float, float]:
    """Monte Carlo Fisher randomization test (Young 2019) for difference in means.

    Returns (observed_diff, two_sided_p_value).
    """
    n1 = len(treated_outcomes)
    n0 = len(control_outcomes)
    if n1 < 1 or n0 < 1:
        raise ValueError("Need at least 1 treated and 1 control unit")
    obs = (sum(treated_outcomes) / n1) - (sum(control_outcomes) / n0)
    combined = list(treated_outcomes) + list(control_outcomes)
    total_sum = sum(combined)
    rng = random.Random(seed)
    extreme = 1  # include observed assignment (Phipson & Smyth 2010 exactness)
    for _ in range(n_perm):
        sampled = rng.sample(combined, n1)
        s1 = sum(sampled)
        s0 = total_sum - s1
        diff = (s1 / n1) - (s0 / n0)
        if abs(diff) >= abs(obs) - 1e-12:
            extreme += 1
    return obs, extreme / (n_perm + 1)


@dataclass(frozen=True)
class RosenbaumSensitivityResult:
    gamma: float
    wilcoxon_stat: float
    p_lower: float
    p_upper: float
    critical_gamma_005: float


def _norm_sf(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2.0))


def _rosenbaum_bounds_for_gamma(abs_ranks: Sequence[float], t_obs: float, gamma: float) -> tuple[float, float]:
    """Normal-approximation Rosenbaum (2002, Ch. 4) upper/lower one-sided p-value bounds."""
    p_plus = gamma / (1.0 + gamma)
    p_minus = 1.0 / (1.0 + gamma)
    sum_r = sum(abs_ranks)
    sum_r2 = sum(r * r for r in abs_ranks)
    if sum_r2 <= 0.0:
        return 1.0, 1.0
    var_g = p_plus * (1.0 - p_plus) * sum_r2
    sd_g = math.sqrt(var_g)
    z_upper = (t_obs - p_plus * sum_r) / sd_g
    z_lower = (t_obs - p_minus * sum_r) / sd_g
    return _norm_sf(z_lower), _norm_sf(z_upper)


def rosenbaum_sensitivity_bounds(
    paired_diffs: Sequence[float],
    gamma: float = 1.5,
    alpha: float = 0.05,
) -> RosenbaumSensitivityResult:
    """Rosenbaum (2002) signed-rank sensitivity analysis for hidden confounding odds Gamma >= 1."""
    if gamma < 1.0:
        raise ValueError("Rosenbaum Gamma must be >= 1.0")
    nonzero = [d for d in paired_diffs if abs(d) > 1e-12]
    if not nonzero:
        return RosenbaumSensitivityResult(gamma=gamma, wilcoxon_stat=0.0, p_lower=1.0, p_upper=1.0, critical_gamma_005=1.0)

    # Compute average ranks of |d|
    indexed = sorted(enumerate(nonzero), key=lambda kv: abs(kv[1]))
    ranks = [0.0] * len(nonzero)
    i = 0
    while i < len(indexed):
        j = i
        while j + 1 < len(indexed) and abs(abs(indexed[j + 1][1]) - abs(indexed[i][1])) <= 1e-12:
            j += 1
        avg_rank = 0.5 * (i + 1 + j + 1)
        for k in range(i, j + 1):
            ranks[indexed[k][0]] = avg_rank
        i = j + 1

    # Orient positively for one-sided sensitivity bound
    t_pos = sum(r for d, r in zip(nonzero, ranks) if d > 0.0)
    t_neg = sum(r for d, r in zip(nonzero, ranks) if d < 0.0)
    t_obs = max(t_pos, t_neg)

    p_lo, p_hi = _rosenbaum_bounds_for_gamma(ranks, t_obs, gamma)

    # Bisection for critical Gamma* where p_upper(Gamma*) = alpha
    _, p_hi_1 = _rosenbaum_bounds_for_gamma(ranks, t_obs, 1.0)
    if p_hi_1 >= alpha:
        crit_g = 1.0
    else:
        lo_g, hi_g = 1.0, 50.0
        for _ in range(40):
            mid = 0.5 * (lo_g + hi_g)
            _, pm = _rosenbaum_bounds_for_gamma(ranks, t_obs, mid)
            if pm < alpha:
                lo_g = mid
            else:
                hi_g = mid
        crit_g = round(lo_g, 4)

    return RosenbaumSensitivityResult(
        gamma=gamma,
        wilcoxon_stat=t_obs,
        p_lower=round(p_lo, 6),
        p_upper=round(p_hi, 6),
        critical_gamma_005=crit_g,
    )


# ---------------------------------------------------------------------------
# Causal Comparators for exp01 (DiD, ITS, Hierarchical Bayesian Shrinkage)
# ---------------------------------------------------------------------------

def estimate_did(panel: Sequence[Sequence[float]], t0: int, treated_idx: int = 0) -> tuple[float, float]:
    """Two-group Difference-in-Differences ATT and naive two-sided p-value."""
    n = len(panel)
    y_tr = panel[treated_idx]
    donors = [panel[k] for k in range(n) if k != treated_idx]
    t1 = len(y_tr) - t0
    tr_pre = sum(y_tr[:t0]) / t0
    tr_post = sum(y_tr[t0:]) / t1
    co_diffs = [(sum(d[t0:]) / t1) - (sum(d[:t0]) / t0) for d in donors]
    co_mean = sum(co_diffs) / len(co_diffs)
    tr_diff = tr_post - tr_pre
    att = tr_diff - co_mean
    if len(co_diffs) >= 2:
        var_co = sum((x - co_mean) ** 2 for x in co_diffs) / (len(co_diffs) - 1)
        se = math.sqrt(var_co * (1.0 + 1.0 / len(co_diffs)))
    else:
        se = 1.0
    p_val = 2.0 * _norm_sf(abs(att) / max(se, 1e-9))
    return att, p_val


def estimate_its(y_treated: Sequence[float], t0: int) -> tuple[float, float]:
    """Single-unit Interrupted Time Series (linear pre-trend extrapolation) ATT & p-value."""
    t_total = len(y_treated)
    t1 = t_total - t0
    t_bar = (t0 - 1) / 2.0
    y_bar = sum(y_treated[:t0]) / t0
    s_tt = sum((t - t_bar) ** 2 for t in range(t0))
    slope = sum((t - t_bar) * (y_treated[t] - y_bar) for t in range(t0)) / max(s_tt, 1e-9)
    intercept = y_bar - slope * t_bar
    pre_res = [y_treated[t] - (intercept + slope * t) for t in range(t0)]
    sigma2 = sum(e * e for e in pre_res) / max(t0 - 2, 1)
    gaps = [y_treated[t] - (intercept + slope * t) for t in range(t0, t_total)]
    att = sum(gaps) / t1
    # Forecast error variance of average post gap
    t_post_bar = sum(range(t0, t_total)) / t1
    se = math.sqrt(max(sigma2, 1e-9) * (1.0 / t1 + 1.0 / t0 + ((t_post_bar - t_bar) ** 2) / max(s_tt, 1e-9)))
    p_val = 2.0 * _norm_sf(abs(att) / max(se, 1e-9))
    return att, p_val


def estimate_hierarchical_bayes_shrinkage(
    panel: Sequence[Sequence[float]],
    t0: int,
    treated_idx: int = 0,
    prior_tau0: float = 0.0,
    prior_sd: float = 2.0,
) -> tuple[float, float]:
    """Empirical-Bayes / Hierarchical Normal-Normal shrinkage of DiD ATT."""
    att_did, _ = estimate_did(panel, t0, treated_idx=treated_idx)
    n = len(panel)
    donors = [panel[k] for k in range(n) if k != treated_idx]
    t1 = len(panel[treated_idx]) - t0
    co_diffs = [(sum(d[t0:]) / t1) - (sum(d[:t0]) / t0) for d in donors]
    co_mean = sum(co_diffs) / len(co_diffs)
    var_obs = (
        sum((x - co_mean) ** 2 for x in co_diffs) / max(len(co_diffs) - 1, 1)
    ) * (1.0 + 1.0 / len(co_diffs))
    var_obs = max(var_obs, 1e-6)
    prior_var = prior_sd * prior_sd
    post_var = 1.0 / (1.0 / var_obs + 1.0 / prior_var)
    post_mean = post_var * (att_did / var_obs + prior_tau0 / prior_var)
    p_val = 2.0 * _norm_sf(abs(post_mean) / math.sqrt(post_var))
    return post_mean, p_val


# ---------------------------------------------------------------------------
# 2. Small-Sample Sigma Shrinkage & Confidence Regions (Contract Phi v2)
# ---------------------------------------------------------------------------

def _sample_cov_matrix(obs: Sequence[Sequence[float]]) -> list[list[float]]:
    n = len(obs)
    k = len(obs[0])
    if n < 2:
        raise ValueError("Need at least 2 observations for covariance")
    means = [sum(row[j] for row in obs) / n for j in range(k)]
    cov = [[0.0] * k for _ in range(k)]
    denom = n - 1
    for i in range(k):
        for j in range(i, k):
            s = sum((row[i] - means[i]) * (row[j] - means[j]) for row in obs) / denom
            cov[i][j] = s
            cov[j][i] = s
    return cov


def quad_form(mat: Sequence[Sequence[float]], w: Sequence[float]) -> float:
    k = len(w)
    total = 0.0
    for i in range(k):
        for j in range(k):
            total += w[i] * w[j] * mat[i][j]
    return max(0.0, total)


def ledoit_wolf_shrinkage_cov(obs: Sequence[Sequence[float]]) -> tuple[list[list[float]], float]:
    """Ledoit & Wolf (2004, JMA) optimal linear shrinkage toward mu * I_k.

    Returns (shrunk_cov_matrix, shrinkage_intensity_delta).
    """
    n = len(obs)
    k = len(obs[0])
    means = [sum(row[j] for row in obs) / n for j in range(k)]
    centered = [[row[j] - means[j] for j in range(k)] for row in obs]

    # Sample covariance with 1/n scaling per Ledoit-Wolf (2004) derivation, then rescale
    s_n = [[0.0] * k for _ in range(k)]
    for i in range(k):
        for j in range(k):
            s_n[i][j] = sum(c[i] * c[j] for c in centered) / n

    mu = sum(s_n[i][i] for i in range(k)) / k
    # d^2 = ||S_n - mu I||_F^2 / k
    d2 = 0.0
    for i in range(k):
        for j in range(k):
            target = mu if i == j else 0.0
            diff = s_n[i][j] - target
            d2 += diff * diff
    d2 /= k

    # b_bar^2 = (1 / (n^2 * k)) sum_t ||x_t x_t^T - S_n||_F^2
    b_bar2 = 0.0
    for c in centered:
        acc = 0.0
        for i in range(k):
            for j in range(k):
                diff = c[i] * c[j] - s_n[i][j]
                acc += diff * diff
        b_bar2 += acc
    b_bar2 /= (n * n * k)

    b2 = min(b_bar2, d2)
    delta = (b2 / d2) if d2 > 1e-12 else 1.0
    delta = max(0.0, min(1.0, delta))

    # Apply shrinkage to unbiased S_{n-1} so finite-sample variance is not downward biased
    s_unbiased = _sample_cov_matrix(obs)
    mu_u = sum(s_unbiased[i][i] for i in range(k)) / k
    shrunk = [
        [
            (1.0 - delta) * s_unbiased[i][j] + (delta * mu_u if i == j else 0.0)
            for j in range(k)
        ]
        for i in range(k)
    ]
    return shrunk, delta


def _excess_kurtosis(obs: Sequence[Sequence[float]]) -> float:
    """Maximum sample excess kurtosis across columns (heavy-tail guard)."""
    n = len(obs)
    k = len(obs[0])
    if n < 4:
        return 0.0
    max_kurt = 0.0
    for j in range(k):
        col = [row[j] for row in obs]
        m = sum(col) / n
        m2 = sum((x - m) ** 2 for x in col) / n
        if m2 <= 1e-12:
            continue
        m4 = sum((x - m) ** 4 for x in col) / n
        kurt = (m4 / (m2 * m2)) - 3.0
        if kurt > max_kurt:
            max_kurt = kurt
    return max_kurt


def _norm_ppf(p: float) -> float:
    """Acklam's rational approximation to standard normal quantile (accuracy < 1.15e-9)."""
    if not (0.0 < p < 1.0):
        raise ValueError("p must be in (0, 1)")
    a = (
        -3.969683028665376e01, 2.209460984245205e02, -2.759285104469687e02,
        1.383577518672690e02, -3.066479806614716e01, 2.506628277459239e00,
    )
    b = (
        -5.447609879822406e01, 1.615858368580409e02, -1.556989798598866e02,
        6.680131188771972e01, -1.328068155288572e01,
    )
    c = (
        -7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e00,
        -2.549732539343734e00, 4.374664141464968e00, 2.938163982698783e00,
    )
    d = (
        7.784695709041462e-03, 3.224671290700398e-01,
        2.445134137142996e00, 3.754408661907416e00,
    )
    plow, phigh = 0.02425, 1.0 - 0.02425
    if p < plow:
        q = math.sqrt(-2.0 * math.log(p))
        return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1.0)
    if p <= phigh:
        q = p - 0.5
        r = q * q
        return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q / (((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1.0)
    q = math.sqrt(-2.0 * math.log(1.0 - p))
    return -(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1.0)


@dataclass(frozen=True)
class SigmaConfidenceResult:
    n_obs: int
    std_sample: float
    std_ledoit_wolf: float
    std_fisher_z_ucb: float
    std_bootstrap_ucb: float
    std_cauchy_schwarz: float
    lw_delta: float
    max_excess_kurtosis: float
    recommended_mode: str
    recommended_std: float


def estimate_sigma_confidence_bounds(
    obs: Sequence[Sequence[float]],
    weights: Sequence[float],
    known_sigmas: Sequence[float] | None = None,
    alpha: float = 0.10,
    n_boot: int = 300,
    seed: int = 20270105,
) -> SigmaConfidenceResult:
    """Compare five variance/std estimators for Contract Phi v2 tightening.

    If known_sigmas is provided, isolates correlation-matrix uncertainty (using known
    marginal sigmas with estimated correlations); otherwise uses sample marginal sigmas.
    """
    n = len(obs)
    k = len(weights)
    if n < 4:
        raise ValueError("Require at least N >= 4 paired observations")
    if any(len(row) != k for row in obs):
        raise ValueError("Observation width must equal len(weights)")

    s_mat = _sample_cov_matrix(obs)
    sigmas = (
        list(known_sigmas)
        if known_sigmas is not None
        else [math.sqrt(max(s_mat[i][i], 1e-12)) for i in range(k)]
    )

    # 1. Sample covariance (with known or sample sigmas)
    if known_sigmas is not None:
        r_mat = [
            [
                1.0 if i == j else max(-0.999, min(0.999, s_mat[i][j] / math.sqrt(max(s_mat[i][i] * s_mat[j][j], 1e-12))))
                for j in range(k)
            ]
            for i in range(k)
        ]
        cov_for_sample = [[sigmas[i] * sigmas[j] * r_mat[i][j] for j in range(k)] for i in range(k)]
    else:
        cov_for_sample = s_mat
        r_mat = [
            [
                1.0 if i == j else max(-0.999, min(0.999, s_mat[i][j] / math.sqrt(max(s_mat[i][i] * s_mat[j][j], 1e-12))))
                for j in range(k)
            ]
            for i in range(k)
        ]
    std_sample = math.sqrt(quad_form(cov_for_sample, weights))

    # 2. Ledoit-Wolf shrinkage
    lw_mat, delta = ledoit_wolf_shrinkage_cov(obs)
    if known_sigmas is not None:
        lw_corr = [
            [
                1.0 if i == j else max(-0.999, min(0.999, lw_mat[i][j] / math.sqrt(max(lw_mat[i][i] * lw_mat[j][j], 1e-12))))
                for j in range(k)
            ]
            for i in range(k)
        ]
        lw_eval = [[sigmas[i] * sigmas[j] * lw_corr[i][j] for j in range(k)] for i in range(k)]
        std_lw = math.sqrt(quad_form(lw_eval, weights))
    else:
        std_lw = math.sqrt(quad_form(lw_mat, weights))

    # 3. Fisher-z Bonferroni upper confidence bound on off-diagonal correlations
    n_pairs = max(1, k * (k - 1) // 2)
    z_crit = _norm_ppf(1.0 - alpha / n_pairs)
    se_z = 1.0 / math.sqrt(max(n - 3, 1))
    cov_fz = [[0.0] * k for _ in range(k)]
    for i in range(k):
        for j in range(k):
            if i == j:
                cov_fz[i][j] = sigmas[i] * sigmas[i]
            else:
                r_ij = max(-0.995, min(0.995, r_mat[i][j]))
                r_ucb = math.tanh(math.atanh(r_ij) + z_crit * se_z)
                cov_fz[i][j] = sigmas[i] * sigmas[j] * r_ucb
    std_fz = math.sqrt(quad_form(cov_fz, weights))

    # 4. Nonparametric bootstrap upper (1 - alpha) quantile of joint std
    rng = random.Random(seed)
    boot_stds: list[float] = []
    for _ in range(n_boot):
        sample = [obs[rng.randrange(n)] for _ in range(n)]
        sb = _sample_cov_matrix(sample)
        if known_sigmas is not None:
            rb = [
                [
                    1.0 if i == j else max(-0.999, min(0.999, sb[i][j] / math.sqrt(max(sb[i][i] * sb[j][j], 1e-12))))
                    for j in range(k)
                ]
                for i in range(k)
            ]
            cb = [[sigmas[i] * sigmas[j] * rb[i][j] for j in range(k)] for i in range(k)]
            boot_stds.append(math.sqrt(quad_form(cb, weights)))
        else:
            boot_stds.append(math.sqrt(quad_form(sb, weights)))
    boot_stds.sort()
    q_idx = min(n_boot - 1, int(math.ceil((1.0 - alpha) * n_boot)) - 1)
    # Small-sample Studentized inflation sqrt(n / (n - 1))
    std_boot = boot_stds[q_idx] * math.sqrt(n / (n - 1))

    # 5. Contract Phi v2 worst-case Cauchy-Schwarz bound
    std_cs = sum(w * s for w, s in zip(weights, sigmas))

    # Heavy-tail guard: if excess kurtosis > 2.5 or N < 15, fall back to Cauchy-Schwarz
    kurt = _excess_kurtosis(obs)
    if n < 15 or kurt > 2.5:
        rec_mode = "conservative_cauchy_schwarz_fallback"
        rec_std = std_cs
    else:
        rec_mode = "fisher_z_ucb_tightened"
        rec_std = min(std_fz, std_cs)

    return SigmaConfidenceResult(
        n_obs=n,
        std_sample=round(std_sample, 6),
        std_ledoit_wolf=round(std_lw, 6),
        std_fisher_z_ucb=round(std_fz, 6),
        std_bootstrap_ucb=round(std_boot, 6),
        std_cauchy_schwarz=round(std_cs, 6),
        lw_delta=round(delta, 6),
        max_excess_kurtosis=round(kurt, 6),
        recommended_mode=rec_mode,
        recommended_std=round(rec_std, 6),
    )


# ---------------------------------------------------------------------------
# 3. Online Inter-Temporal Policy Drift Recalibration (CUSUM + Winkler/Brier)
# ---------------------------------------------------------------------------

def brier_score(probs: Sequence[float], outcomes: Sequence[int]) -> float:
    if len(probs) != len(outcomes) or not probs:
        raise ValueError("probs and outcomes must have equal non-zero length")
    return sum((p - y) ** 2 for p, y in zip(probs, outcomes)) / len(probs)


def winkler_interval_score(
    lows: Sequence[float],
    highs: Sequence[float],
    truths: Sequence[float],
    alpha: float = 0.10,
) -> float:
    if not (len(lows) == len(highs) == len(truths)) or not truths:
        raise ValueError("lows, highs, and truths must have equal non-zero length")
    inv_a = 2.0 / alpha
    total = 0.0
    for lo, hi, y in zip(lows, highs, truths):
        width = hi - lo
        pen = 0.0
        if y < lo:
            pen = inv_a * (lo - y)
        elif y > hi:
            pen = inv_a * (y - hi)
        total += width + pen
    return total / len(truths)


@dataclass(frozen=True)
class DriftStepAudit:
    step: int
    raw_pred: float
    recalibrated_pred: float
    realized: float
    residual_raw: float
    cusum_pos: float
    cusum_neg: float
    alert_triggered: bool
    gate_status: str  # "NOMINAL", "WATCH", "DRIFT_ALERT"
    bias_offset: float
    scale_multiplier: float


class OnlineDriftRecalibrator:
    """Auditable Page-Hinkley / two-sided CUSUM drift gate & EWMA recalibrator.

    Links ex-ante IRRM predictions to ex-post RICM realizations under non-stationary
    inter-temporal policy drift.
    """

    def __init__(
        self,
        baseline_sigma: float = 5.0,
        allowance_k: float = 0.5,
        threshold_h: float = 4.0,
        ewma_lambda: float = 0.25,
        window_size: int = 8,
    ) -> None:
        if baseline_sigma <= 0.0 or threshold_h <= 0.0:
            raise ValueError("baseline_sigma and threshold_h must be positive")
        self.baseline_sigma = baseline_sigma
        self.allowance_k = allowance_k
        self.threshold_h = threshold_h
        self.ewma_lambda = ewma_lambda
        self.window_size = window_size

        self.step_count = 0
        self.cusum_pos = 0.0
        self.cusum_neg = 0.0
        self.bias_offset = 0.0
        self.scale_multiplier = 1.0
        self._recent_res: list[float] = []
        self.alert_steps: list[int] = []

    def predict(self, raw_pred: float, raw_half_width: float) -> tuple[float, float, float]:
        """Return (recalibrated_mean, ci_low, ci_high) before seeing ex-post outcome."""
        adj = raw_pred + self.bias_offset
        hw = raw_half_width * self.scale_multiplier
        return adj, adj - hw, adj + hw

    def update(self, raw_pred: float, realized: float) -> DriftStepAudit:
        """Ingest one ex-post RICM realization and update CUSUM + recalibration state."""
        self.step_count += 1
        pred_before = raw_pred + self.bias_offset
        res_raw = realized - raw_pred
        res_post = realized - pred_before
        z = res_post / self.baseline_sigma

        self.cusum_pos = max(0.0, self.cusum_pos + z - self.allowance_k)
        self.cusum_neg = max(0.0, self.cusum_neg - z - self.allowance_k)

        self._recent_res.append(res_raw)
        if len(self._recent_res) > self.window_size:
            self._recent_res.pop(0)

        alert = max(self.cusum_pos, self.cusum_neg) >= self.threshold_h
        if alert:
            self.alert_steps.append(self.step_count)
            # Recalibrate bias offset to recent window mean (fast reset after detected break)
            win_mean = sum(self._recent_res) / len(self._recent_res)
            self.bias_offset = win_mean
            if len(self._recent_res) >= 3:
                win_var = sum((r - win_mean) ** 2 for r in self._recent_res) / (len(self._recent_res) - 1)
                self.scale_multiplier = max(0.85, min(2.5, math.sqrt(win_var) / self.baseline_sigma))
            # Reset CUSUM accumulators post-recalibration
            self.cusum_pos = 0.0
            self.cusum_neg = 0.0
            gate_status = "DRIFT_ALERT"
        else:
            # Gentle damped EWMA tracking only when in WATCH zone (avoid noise-chasing when NOMINAL)
            if max(self.cusum_pos, self.cusum_neg) >= 0.5 * self.threshold_h:
                self.bias_offset = (1.0 - self.ewma_lambda) * self.bias_offset + self.ewma_lambda * res_raw
                gate_status = "WATCH"
            else:
                gate_status = "NOMINAL"

        return DriftStepAudit(
            step=self.step_count,
            raw_pred=round(raw_pred, 6),
            recalibrated_pred=round(pred_before, 6),
            realized=round(realized, 6),
            residual_raw=round(res_raw, 6),
            cusum_pos=round(self.cusum_pos, 6),
            cusum_neg=round(self.cusum_neg, 6),
            alert_triggered=alert,
            gate_status=gate_status,
            bias_offset=round(self.bias_offset, 6),
            scale_multiplier=round(self.scale_multiplier, 6),
        )
