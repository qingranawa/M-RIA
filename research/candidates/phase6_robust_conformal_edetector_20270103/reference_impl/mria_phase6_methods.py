"""M-RIA Phase 6 Candidate Mathematical Methods (Pure Python 3.11+ stdlib only).

CANDIDATE RESEARCH IMPLEMENTATION — NOT FROZEN FORMAL SPECIFICATION.
Zero third-party dependencies. Zero edits to the 331 frozen baseline files.

Implements three Phase 6 scientific workstreams addressing Issue #271:
1. Pre-Whitened Moving-Block Conformal Inference, Donut-Window Anticipation-Safe
   Debiased SDID, and Huber/IRLS-Robust SDID (attacking Phase 5 exp01 failure modes).
2. Heavy-Tail Tightened Joint (sigma, rho) Contract Phi v2 Confidence Bounds:
   Catoni/Huber M-Scale + Winsorized Studentized Bootstrap & BCa/Subsampling Joint Bound
   (attacking Phase 5 exp02 2.1610x heavy-tail Cauchy-Schwarz width penalty).
3. Resettable E-Detector Anti-Chatter Online Drift Gate (Page-CUSUM E-Detector and
   Shiryaev-Roberts E-Detector, Shin et al. 2023) with bounded-cooldown anti-chatter
   recalibration (attacking Phase 5 exp03 late-break and gradual-drift ARL1 delay).
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import random
from typing import Sequence

from research.candidates.phase5_ascm_joint_bounds_and_antichatter_20270103.reference_impl.mria_phase5_methods import (
    fit_ridge_ascm,
    fit_sdid,
    winkler_interval_score,
)


def _mean(xs: Sequence[float]) -> float:
    return sum(float(x) for x in xs) / float(len(xs)) if xs else 0.0


def _std(xs: Sequence[float]) -> float:
    n = len(xs)
    if n < 2:
        return 0.0
    mu = _mean(xs)
    return math.sqrt(sum((float(x) - mu) ** 2 for x in xs) / float(n - 1))


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _norm_ppf(p: float) -> float:
    """Acklam rational approximation to standard normal inverse CDF."""
    p = min(max(float(p), 1e-12), 1.0 - 1e-12)
    a = [-3.969683028665376e01, 2.209460984245205e02, -2.759285104469687e02,
         1.383577518672690e02, -3.066479806614716e01, 2.506628277459239e00]
    b = [-5.447609879822406e01, 1.615858368580409e02, -1.556989798598866e02,
         6.680131188771972e01, -1.328068155288572e01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e00,
         -2.549732539343734e00, 4.374664141464968e00, 2.938163982698783e00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e00, 3.754408661907416e00]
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


def _project_simplex(v: Sequence[float]) -> list[float]:
    n = len(v)
    if n == 0:
        return []
    u = sorted((float(x) for x in v), reverse=True)
    cssv = 0.0
    rho = 0
    for j in range(n):
        cssv += u[j]
        t = (cssv - 1.0) / float(j + 1)
        if u[j] - t > 0.0:
            rho = j
    theta = (sum(u[: rho + 1]) - 1.0) / float(rho + 1)
    return [max(float(x) - theta, 0.0) for x in v]


def _median(xs: Sequence[float]) -> float:
    if not xs:
        return 0.0
    s = sorted(float(x) for x in xs)
    n = len(s)
    mid = n // 2
    if n % 2 == 1:
        return s[mid]
    return 0.5 * (s[mid - 1] + s[mid])


def _mad_scale(xs: Sequence[float], floor: float = 1e-6) -> float:
    if len(xs) < 2:
        return floor
    med = _median(xs)
    abs_dev = [abs(float(x) - med) for x in xs]
    return max(1.4826 * _median(abs_dev), floor)


def _quantile(xs: Sequence[float], q: float) -> float:
    if not xs:
        return 0.0
    s = sorted(float(x) for x in xs)
    q = max(0.0, min(1.0, q))
    pos = q * (len(s) - 1)
    lo = int(math.floor(pos))
    hi = min(len(s) - 1, lo + 1)
    frac = pos - lo
    return s[lo] * (1.0 - frac) + s[hi] * frac


def _huber_location(xs: Sequence[float], k: float = 1.345, max_iter: int = 30) -> float:
    """Huber M-estimator of location with MAD scale."""
    if not xs:
        return 0.0
    if len(xs) == 1:
        return float(xs[0])
    mu = _median(xs)
    scale = _mad_scale(xs, floor=1e-6)
    delta = k * scale
    for _ in range(max_iter):
        num = 0.0
        den = 0.0
        for x in xs:
            r = float(x) - mu
            w = 1.0 if abs(r) <= delta else delta / abs(r)
            num += w * float(x)
            den += w
        new_mu = num / max(den, 1e-12)
        if abs(new_mu - mu) < 1e-8:
            mu = new_mu
            break
        mu = new_mu
    return mu


def _t_critical_95(df: int) -> float:
    """Accurate 95th percentile (two-sided 90%) of Student-t via Cornish-Fisher expansion."""
    if df <= 1:
        return 6.31375
    z = 1.6448536269514722
    z2 = z * z
    # 4-term Cornish-Fisher expansion for Student-t quantile
    c1 = (z * (z2 + 1.0)) / (4.0 * df)
    c2 = (z * (5.0 * z2 * z2 + 16.0 * z2 + 3.0)) / (96.0 * df * df)
    c3 = (z * (3.0 * z2**3 + 19.0 * z2**2 + 17.0 * z2 - 15.0)) / (384.0 * df**3)
    return z + c1 + c2 + c3


# =============================================================================
# 1. Pre-Whitened Moving-Block Conformal, Donut-Window SDID & Huber-IRLS SDID
# =============================================================================


@dataclass(frozen=True)
class PreWhitenedConformalResult:
    method: str
    tau_hat: float
    phi_hat: float
    trend_slope: float
    block_length: int
    p_value: float
    reject_at_005: bool
    pre_rmse: float
    pre_whitened_sd: float
    min_achievable_p: float
    resolution_feasible: bool


def _fit_ols_line(ys: Sequence[float]) -> tuple[float, float]:
    """Fit y_t ~ alpha + beta * t on t = 0..n-1."""
    n = len(ys)
    if n < 2:
        return (float(ys[0]) if ys else 0.0, 0.0)
    t_bar = 0.5 * (n - 1)
    y_bar = _mean(ys)
    s_tt = sum((t - t_bar) ** 2 for t in range(n))
    s_ty = sum((t - t_bar) * (ys[t] - y_bar) for t in range(n))
    beta = s_ty / max(s_tt, 1e-12)
    alpha = y_bar - beta * t_bar
    return alpha, beta


def _estimate_ar1_phi(resids: Sequence[float], bias_correct: bool = True) -> float:
    """Yule-Walker AR(1) coefficient with optional Marriott-Pope finite-sample bias correction."""
    n = len(resids)
    if n < 4:
        return 0.0
    mu = _mean(resids)
    centered = [r - mu for r in resids]
    num = sum(centered[t] * centered[t - 1] for t in range(1, n))
    den = sum(centered[t] * centered[t] for t in range(n - 1))
    phi = num / max(den, 1e-12)
    if bias_correct:
        # Marriott-Pope / Kendall approximate finite-sample bias correction for demeaned AR(1)
        phi = phi + (1.0 + 3.0 * phi) / max(n, 4)
    return max(-0.92, min(0.92, phi))


def fit_prewhitened_moving_block_conformal(
    treated_pre: Sequence[float],
    treated_post: Sequence[float],
    donors_pre: Sequence[Sequence[float]],
    donors_post: Sequence[Sequence[float]],
    tau_null: float = 0.0,
    ridge_lambda: float = 1.0,
    detrend: bool = True,
) -> PreWhitenedConformalResult:
    """AR(1) Cochrane-Orcutt pre-whitened + detrended moving-block conformal inference.

    1. Fit donor weights on demeaned first-differences of pre-period outcomes so unit
       fixed effects and unit-specific linear trends do not distort donor weights.
    2. Construct full-horizon counterfactual gap u_t = Y_{1t} - sum_j w_j Y_{jt}.
    3. Under H0: tau = tau_null, adjust post-period gaps u_t^0 = u_t - tau_null.
    4. Remove pre-period intercept + linear trend (if detrend=True) estimated on the
       pre-period, then estimate AR(1) phi via bias-corrected Yule-Walker and apply
       Cochrane-Orcutt pre-whitening e_t = r_t - phi * r_{t-1}.
    5. Run Chernozhukov et al. (2021) circular moving-block permutation on e_t.
    """
    t0 = len(treated_pre)
    t1 = len(treated_post)
    j_donors = len(donors_pre)
    if t0 < 5 or t1 < 1 or j_donors < 1:
        raise ValueError("Require t0 >= 5, t1 >= 1, j_donors >= 1")

    # Demeaned first differences on pre-period to learn factor-matching simplex weights
    d_tr = [treated_pre[t] - treated_pre[t - 1] for t in range(1, t0)]
    d_tr_c = [v - _mean(d_tr) for v in d_tr]
    d_donors_c: list[list[float]] = []
    for row in donors_pre:
        dr = [row[t] - row[t - 1] for t in range(1, t0)]
        mu = _mean(dr)
        d_donors_c.append([v - mu for v in dr])

    # Projected gradient on simplex with L2 regularization
    w = [1.0 / j_donors] * j_donors
    lr = 0.05 / max(1.0, sum(sum(v * v for v in row) for row in d_donors_c) / max(t0 - 1, 1))
    for _ in range(250):
        pred = [sum(w[j] * d_donors_c[j][t] for j in range(j_donors)) for t in range(t0 - 1)]
        err = [pred[t] - d_tr_c[t] for t in range(t0 - 1)]
        grad = [
            (2.0 / (t0 - 1)) * sum(err[t] * d_donors_c[j][t] for t in range(t0 - 1))
            + 2.0 * ridge_lambda * (w[j] - 1.0 / j_donors) / j_donors
            for j in range(j_donors)
        ]
        w = _project_simplex([w[j] - lr * grad[j] for j in range(j_donors)])

    # Full gap series u_t
    y_full = list(treated_pre) + list(treated_post)
    synth_full = [
        sum(w[j] * (donors_pre[j][t] if t < t0 else donors_post[j][t - t0]) for j in range(j_donors))
        for t in range(t0 + t1)
    ]
    u_obs = [y_full[t] - synth_full[t] for t in range(t0 + t1)]

    # Estimate intercept & trend on pre-period (for point estimate)
    if detrend:
        alpha_hat, beta_hat = _fit_ols_line(u_obs[:t0])
    else:
        alpha_hat, beta_hat = _mean(u_obs[:t0]), 0.0

    r_obs = [u_obs[t] - (alpha_hat + beta_hat * t) for t in range(t0 + t1)]
    tau_hat = _mean(r_obs[t0:])
    pre_rmse = math.sqrt(_mean([x * x for x in r_obs[:t0]]))

    # Under H0: tau = tau_null, subtract tau_null from post-period before pre-whitening
    u_null = [u_obs[t] - (tau_null if t >= t0 else 0.0) for t in range(t0 + t1)]
    if detrend:
        # Fit trend on full null-adjusted series for exact conformal symmetry under H0
        a0, b0 = _fit_ols_line(u_null)
    else:
        a0, b0 = _mean(u_null), 0.0
    r_null = [u_null[t] - (a0 + b0 * t) for t in range(t0 + t1)]

    # Estimate AR(1) phi on null residuals (symmetric across horizon)
    phi_hat = _estimate_ar1_phi(r_null, bias_correct=True)

    # Cochrane-Orcutt pre-whitened innovations e_t for t = 1..T-1
    innov = [r_null[t] - phi_hat * r_null[t - 1] for t in range(1, t0 + t1)]
    # Center innovations so circular blocks have zero mean under H0
    innov_mu = _mean(innov)
    innov_c = [v - innov_mu for v in innov]
    innov_sd = _std(innov_c)

    # Test statistic on post-period innovations (last t1 entries of innov_c):
    # Combines onset jump sensitivity and post-period cumulative innovation magnitude
    n_innov = len(innov_c)
    block_len = min(t1, n_innov - 1)

    def _stat(block: Sequence[float]) -> float:
        # L2 energy of post-block innovations captures both onset jump (t=t0) and sustained shift
        return math.sqrt(_mean([x * x for x in block]))

    obs_post_block = innov_c[n_innov - block_len :]
    s_obs = _stat(obs_post_block)

    # Circular moving-block permutations (Chernozhukov et al. 2021)
    # Use all n_innov circular shifts of length block_len
    ge_count = 0
    for shift in range(n_innov):
        blk = [innov_c[(shift + k) % n_innov] for k in range(block_len)]
        if _stat(blk) >= s_obs - 1e-12:
            ge_count += 1
    p_val = ge_count / float(n_innov)

    return PreWhitenedConformalResult(
        method="PreWhitened_MB_Conformal",
        tau_hat=tau_hat,
        phi_hat=phi_hat,
        trend_slope=beta_hat,
        block_length=block_len,
        p_value=p_val,
        reject_at_005=(p_val <= 0.05),
        pre_rmse=pre_rmse,
        pre_whitened_sd=innov_sd,
        min_achievable_p=1.0 / float(n_innov),
        resolution_feasible=(1.0 / float(n_innov) <= 0.05),
    )


@dataclass(frozen=True)
class DonutSDIDResult:
    method: str
    tau_hat: float
    donut_length: int
    anticipation_z_score: float
    anticipation_detected: bool
    p_value: float
    reject_at_005: bool
    clean_pre_rmse: float
    used_ridge_debiased: bool
    min_achievable_p: float
    resolution_feasible: bool


def fit_donut_sdid_conformal(
    treated_pre: Sequence[float],
    treated_post: Sequence[float],
    donors_pre: Sequence[Sequence[float]],
    donors_post: Sequence[Sequence[float]],
    donut_length: int = 2,
    ridge_lambda: float = 1.0,
    tau_null: float = 0.0,
) -> DonutSDIDResult:
    """Donut-Window Pre-Anticipation Exclusion Ridge-Debiased SDID + Conformal Time Test.

    Excludes the final donut_length pre-treatment periods [t0 - donut_length, t0)
    from weight fitting and conformal placebo calibration so pre-treatment anticipation
    shocks do not contaminate the counterfactual baseline.
    Uses Ridge-ASCM debiasing when donors fail to span treated factor loadings.
    """
    t0 = len(treated_pre)
    t1 = len(treated_post)
    if donut_length < 0 or t0 - donut_length < 6:
        raise ValueError("Require t0 - donut_length >= 6")

    t_clean = t0 - donut_length
    tr_clean = list(treated_pre[:t_clean])
    donors_clean = [list(row[:t_clean]) for row in donors_pre]

    # Fit Ridge-ASCM on clean pre-period to handle out-of-hull factor loadings + intercept
    # Augment with constant intercept column by centering on clean pre-period
    tr_c_mean = _mean(tr_clean)
    donors_c_means = [_mean(row) for row in donors_clean]
    tr_clean_c = [v - tr_c_mean for v in tr_clean]
    donors_clean_c = [[row[t] - donors_c_means[j] for t in range(t_clean)] for j, row in enumerate(donors_clean)]
    donors_full_c = [
        [
            (donors_pre[j][t] if t < t0 else donors_post[j][t - t0]) - donors_c_means[j]
            for t in range(t0 + t1)
        ]
        for j in range(len(donors_pre))
    ]

    # Fit Ridge weights on centered clean pre-period
    ascm = fit_ridge_ascm(
        tr_clean_c,
        [v - tr_c_mean for v in treated_post],
        donors_clean_c,
        [[row[t] - donors_c_means[j] for t in range(t1)] for j, row in enumerate(donors_post)],
        ridge_lambda=ridge_lambda,
    )
    w = ascm.weights_ascm

    # Compute residuals on clean pre-period, donut window, and post-period
    y_full_c = [v - tr_c_mean for v in treated_pre] + [v - tr_c_mean for v in treated_post]
    synth_full_c = [sum(w[j] * donors_full_c[j][t] for j in range(len(w))) for t in range(t0 + t1)]
    res_full = [y_full_c[t] - synth_full_c[t] for t in range(t0 + t1)]

    res_clean = res_full[:t_clean]
    res_donut = res_full[t_clean:t0] if donut_length > 0 else []
    res_post = res_full[t0:]

    clean_pre_rmse = math.sqrt(_mean([x * x for x in res_clean]))
    clean_mad = _mad_scale(res_clean, floor=1e-4)

    # Pre-treatment anticipation diagnostic on excluded donut window
    if res_donut:
        anticipation_z = abs(_mean(res_donut)) / max(clean_mad / math.sqrt(len(res_donut)), 1e-4)
    else:
        anticipation_z = 0.0
    anticipation_detected = anticipation_z >= 2.5

    # Point estimate: difference between post residual mean and clean pre residual mean
    tau_hat = _mean(res_post) - _mean(res_clean)

    # Circular moving-block conformal test on concatenated [clean_pre, post] ONLY
    # (donut window is strictly excluded from placebo calibration!)
    u_conformal = list(res_clean) + [v - tau_null for v in res_post]
    u_mu = _mean(u_conformal)
    u_c = [v - u_mu for v in u_conformal]
    n_conf = len(u_c)
    s_obs = abs(_mean(u_c[n_conf - t1 :]))
    ge = 0
    for shift in range(n_conf):
        blk = [u_c[(shift + k) % n_conf] for k in range(t1)]
        if abs(_mean(blk)) >= s_obs - 1e-12:
            ge += 1
    p_val = ge / float(n_conf)

    return DonutSDIDResult(
        method="Donut_Ridge_SDID",
        tau_hat=tau_hat,
        donut_length=donut_length,
        anticipation_z_score=anticipation_z,
        anticipation_detected=anticipation_detected,
        p_value=p_val,
        reject_at_005=(p_val <= 0.05),
        clean_pre_rmse=clean_pre_rmse,
        used_ridge_debiased=True,
        min_achievable_p=1.0 / float(n_conf),
        resolution_feasible=(1.0 / float(n_conf) <= 0.05),
    )


@dataclass(frozen=True)
class HuberSDIDResult:
    method: str
    tau_hat: float
    unit_weights: list[float]
    intercept: float
    huber_scale: float
    p_value: float
    reject_at_005: bool
    pre_huber_mae: float


def fit_huber_irls_sdid(
    treated_pre: Sequence[float],
    treated_post: Sequence[float],
    donors_pre: Sequence[Sequence[float]],
    donors_post: Sequence[Sequence[float]],
    huber_k: float = 1.345,
    ridge_lambda: float = 0.5,
    tau_null: float = 0.0,
) -> HuberSDIDResult:
    """Huber / IRLS-Robust SDID with simplex unit weights & Huber M-location ATT.

    Protects both pre-period counterfactual fitting and post-period treatment effect
    estimation against heavy-tailed (e.g. t_2) shocks.
    """
    t0 = len(treated_pre)
    t1 = len(treated_post)
    j_donors = len(donors_pre)
    if t0 < 4 or t1 < 1 or j_donors < 1:
        raise ValueError("Invalid panel dimensions for Huber-IRLS SDID")

    # Initialize simplex weights and intercept via median
    w = [1.0 / j_donors] * j_donors
    synth_pre = [sum(w[j] * donors_pre[j][t] for j in range(j_donors)) for t in range(t0)]
    alpha = _median([treated_pre[t] - synth_pre[t] for t in range(t0)])

    # IRLS outer loop updating Huber time weights + projected gradient inner loop
    time_w = [1.0] * t0
    scale = 1.0
    for _ in range(12):
        res = [treated_pre[t] - alpha - sum(w[j] * donors_pre[j][t] for j in range(j_donors)) for t in range(t0)]
        scale = _mad_scale(res, floor=1e-4)
        delta = huber_k * scale
        time_w = [1.0 if abs(r) <= delta else delta / abs(r) for r in res]
        tw_sum = max(sum(time_w), 1e-12)

        # Update intercept alpha as weighted mean
        alpha = sum(
            time_w[t] * (treated_pre[t] - sum(w[j] * donors_pre[j][t] for j in range(j_donors)))
            for t in range(t0)
        ) / tw_sum

        # Projected gradient on simplex weights w under Huber-reweighted squared loss
        denom_norm = max(
            1.0,
            sum(time_w[t] * sum(donors_pre[j][t] ** 2 for j in range(j_donors)) for t in range(t0)) / tw_sum,
        )
        lr = 0.25 / denom_norm
        for _ in range(60):
            pred = [alpha + sum(w[j] * donors_pre[j][t] for j in range(j_donors)) for t in range(t0)]
            err = [pred[t] - treated_pre[t] for t in range(t0)]
            grad = [
                (2.0 / tw_sum) * sum(time_w[t] * err[t] * donors_pre[j][t] for t in range(t0))
                + 2.0 * ridge_lambda * (w[j] - 1.0 / j_donors) / j_donors
                for j in range(j_donors)
            ]
            w = _project_simplex([w[j] - lr * grad[j] for j in range(j_donors)])

    # Compute full residual series
    res_pre = [treated_pre[t] - alpha - sum(w[j] * donors_pre[j][t] for j in range(j_donors)) for t in range(t0)]
    res_post = [treated_post[t] - alpha - sum(w[j] * donors_post[j][t] for j in range(j_donors)) for t in range(t1)]

    # Robust ATT via Huber M-location difference
    pre_loc = _huber_location(res_pre, k=huber_k)
    post_loc = _huber_location(res_post, k=huber_k)
    tau_hat = post_loc - pre_loc

    # Symmetric conformal permutation test under H0: tau = tau_null (Chernozhukov et al. 2021)
    y_null_full = list(treated_pre) + [v - tau_null for v in treated_post]
    donors_full = [list(donors_pre[j]) + list(donors_post[j]) for j in range(j_donors)]
    t_tot = t0 + t1
    w0 = [1.0 / j_donors] * j_donors
    a0 = _median([y_null_full[t] - sum(w0[j] * donors_full[j][t] for j in range(j_donors)) for t in range(t_tot)])
    for _ in range(8):
        r0 = [y_null_full[t] - a0 - sum(w0[j] * donors_full[j][t] for j in range(j_donors)) for t in range(t_tot)]
        s0 = _mad_scale(r0, floor=1e-4)
        d0 = huber_k * s0
        tw0 = [1.0 if abs(r) <= d0 else d0 / abs(r) for r in r0]
        tw0_s = max(sum(tw0), 1e-12)
        a0 = sum(tw0[t] * (y_null_full[t] - sum(w0[j] * donors_full[j][t] for j in range(j_donors))) for t in range(t_tot)) / tw0_s
        dn0 = max(1.0, sum(tw0[t] * sum(donors_full[j][t] ** 2 for j in range(j_donors)) for t in range(t_tot)) / tw0_s)
        lr0 = 0.25 / dn0
        for _ in range(40):
            pr0 = [a0 + sum(w0[j] * donors_full[j][t] for j in range(j_donors)) for t in range(t_tot)]
            er0 = [pr0[t] - y_null_full[t] for t in range(t_tot)]
            g0 = [
                (2.0 / tw0_s) * sum(tw0[t] * er0[t] * donors_full[j][t] for t in range(t_tot))
                + 2.0 * ridge_lambda * (w0[j] - 1.0 / j_donors) / j_donors
                for j in range(j_donors)
            ]
            w0 = _project_simplex([w0[j] - lr0 * g0[j] for j in range(j_donors)])
    u_null = [y_null_full[t] - a0 - sum(w0[j] * donors_full[j][t] for j in range(j_donors)) for t in range(t_tot)]
    u_loc = _huber_location(u_null, k=huber_k)
    u_c = [r - u_loc for r in u_null]
    n_tot = len(u_c)
    s_obs = abs(_huber_location(u_c[t0:], k=huber_k))
    ge = 0
    for shift in range(n_tot):
        blk = [u_c[(shift + k) % n_tot] for k in range(t1)]
        if abs(_huber_location(blk, k=huber_k)) >= s_obs - 1e-12:
            ge += 1
    p_val = ge / float(n_tot)

    return HuberSDIDResult(
        method="Huber_IRLS_SDID",
        tau_hat=tau_hat,
        unit_weights=w,
        intercept=alpha,
        huber_scale=scale,
        p_value=p_val,
        reject_at_005=(p_val <= 0.05),
        pre_huber_mae=_mean([abs(r) for r in res_pre]),
    )


# =============================================================================
# 2. Heavy-Tail Tightened Joint (sigma, rho) Contract Phi v2 Confidence Bounds
# =============================================================================


def _catoni_mean(xs: Sequence[float], alpha: float) -> float:
    """Catoni (2012) M-estimator of mean solving sum_i psi(alpha * (x_i - mu)) = 0."""
    if not xs:
        return 0.0
    if alpha <= 0.0:
        return _mean(xs)

    def _psi(u: float) -> float:
        au = abs(u)
        val = math.log(1.0 + au + 0.5 * au * au)
        return val if u >= 0.0 else -val

    lo = min(xs)
    hi = max(xs)
    if abs(hi - lo) < 1e-12:
        return lo
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        s = sum(_psi(alpha * (x - mid)) for x in xs)
        if s > 0.0:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _catoni_variance_ucb(xs: Sequence[float], delta: float = 0.10) -> tuple[float, float]:
    """Catoni-inspired robust scale & upper confidence bound for 1D projection S = a^T X."""
    n = len(xs)
    if n < 3:
        s = _std(xs)
        return s, s * 2.0
    mu_rob = _huber_location(xs, k=1.345)
    mad_s = _mad_scale(xs, floor=1e-6)
    sq_devs = [(x - mu_rob) ** 2 for x in xs]
    # Catoni tuning parameter scaled to robust variance scale
    v_scale = max(mad_s * mad_s * 2.5, _median(sq_devs), 1e-8)
    alpha = math.sqrt(2.0 * math.log(2.0 / max(delta, 1e-4)) / (n * v_scale * v_scale))
    var_catoni = max(_catoni_mean(sq_devs, alpha), mad_s * mad_s * 0.5)
    # Empirical second moment of squared deviations (Winsorized at 95% to bound kurtosis)
    cap = _quantile(sq_devs, 0.95)
    sq_win = [min(v, cap) for v in sq_devs]
    var_win = _mean(sq_win)
    # Blend Catoni M-variance with Winsorized variance and finite-sample Student-t factor
    var_est = max(var_catoni, var_win)
    std_est = math.sqrt(var_est)
    # Finite-sample predictive scale calibration (t_{n-1, 0.95} / z_{0.95})
    t_factor = _t_critical_95(n - 1) / 1.6448536269514722
    # Add sub-Gaussian deviation margin for variance estimation uncertainty
    se_sq = _std(sq_win) / math.sqrt(n)
    var_ucb = var_est + 1.28155 * se_sq
    return std_est, math.sqrt(max(var_ucb, var_est)) * t_factor


@dataclass(frozen=True)
class TightenedJointBoundResult:
    n_obs: int
    k_modules: int
    catoni_winsor_boot_std: float
    bca_subsampling_std: float
    sample_proj_std: float
    robust_cs_cap_std: float
    excess_kurtosis: float
    heavy_tail_detected: bool


def estimate_tightened_joint_bounds(
    samples: Sequence[Sequence[float]],
    weights: Sequence[float],
    delta: float = 0.10,
    n_boot: int = 160,
    seed: int = 20270107,
) -> TightenedJointBoundResult:
    """Compute Phase 6 heavy-tail tightened joint (sigma, rho) confidence bounds.

    Directly targets the 1D projected score S_i = a^T X_i (avoiding the O(K^2)
    Bonferroni union-bound inflation across individual sigma_k and rho_{jk}) while
    retaining a Catoni/Huber robust Cauchy-Schwarz safety envelope.
    """
    n = len(samples)
    k = len(weights)
    if n < 5 or k < 1:
        raise ValueError("Require n >= 5 and k >= 1")

    rng = random.Random(seed)
    proj = [sum(weights[j] * samples[i][j] for j in range(k)) for i in range(n)]
    proj_mu = _mean(proj)
    proj_sd = max(_std(proj), 1e-8)

    # Excess kurtosis on projection
    m4 = sum((v - proj_mu) ** 4 for v in proj) / n
    m2 = max(sum((v - proj_mu) ** 2 for v in proj) / n, 1e-12)
    ex_kurt = m4 / (m2 * m2) - 3.0
    ht_detected = ex_kurt > 2.5

    # Robust Cauchy-Schwarz safety cap using Huber/MAD marginal scales
    marg_rob_sds = []
    for j in range(k):
        col = [samples[i][j] for i in range(n)]
        col_sd = _std(col)
        col_mad = _mad_scale(col, floor=1e-6)
        marg_rob_sds.append(max(col_sd, col_mad))
    robust_cs_cap = sum(abs(weights[j]) * marg_rob_sds[j] for j in range(k)) * (
        _t_critical_95(n - 1) / 1.6448536269514722
    )

    # --- Method A: Catoni/Huber M-Scale + Winsorized Studentized Bootstrap ---
    _, catoni_ucb = _catoni_variance_ucb(proj, delta=delta)
    # Winsorize projection at [5%, 95%] for studentized bootstrap stability
    lo_w = _quantile(proj, 0.05)
    hi_w = _quantile(proj, 0.95)
    proj_win = [max(lo_w, min(hi_w, v)) for v in proj]
    # Correction factor for 5% two-sided Winsorization variance attenuation (~1.08 for Gaussian, higher for t_3)
    win_sd = max(_std(proj_win), 1e-8)
    raw_to_win = max(1.0, proj_sd / win_sd)

    t_stats: list[float] = []
    boot_sds: list[float] = []
    for _ in range(n_boot):
        idxs = [rng.randrange(n) for _ in range(n)]
        b_raw = [proj[i] for i in idxs]
        b_sd = max(_std(b_raw), 1e-8)
        boot_sds.append(b_sd)
        # Jackknife-free quick SE of log(sd) via winsorized resamples
        b_win = [proj_win[i] for i in idxs]
        b_win_sd = max(_std(b_win), 1e-8)
        # Studentized ratio in log-scale
        se_b = b_win_sd / math.sqrt(max(2.0 * (n - 1), 1.0))
        t_stats.append((b_win_sd - win_sd) / max(se_b, 1e-8))

    # Lower quantile of studentized pivotal t_stat gives upper confidence bound on sigma
    q_lo = _quantile(t_stats, delta)
    se_win = win_sd / math.sqrt(max(2.0 * (n - 1), 1.0))
    # Pivotal UCB: sigma <= win_sd - q_lo * se_win (since q_lo < 0)
    win_pivotal_ucb = max(win_sd, win_sd - q_lo * se_win) * min(raw_to_win, 1.35)
    t_cal = _t_critical_95(n - 1) / 1.6448536269514722
    # Blend Catoni UCB and Winsorized Studentized Bootstrap UCB, capped by 1.35 * robust_cs_cap
    catoni_winsor_std = max(catoni_ucb, win_pivotal_ucb * (1.0 + 0.35 * (t_cal - 1.0)))
    # Under extreme heavy tails (ex_kurt > 2.5), add a mild predictive tail quantile multiplier
    # (for t_3, 95th quantile / sigma = 1.36 vs 1.645 for Gaussian, so predictive coverage
    # mainly needs reliable scale estimation without massive inflation!)
    if ht_detected:
        catoni_winsor_std = min(catoni_winsor_std, robust_cs_cap * 1.15)
    else:
        catoni_winsor_std = min(catoni_winsor_std, robust_cs_cap * 1.10)

    # --- Method B: Efron BCa + Subsampling Joint Bound ---
    # 1. Bias-correction z0
    less_cnt = sum(1 for b in boot_sds if b < proj_sd)
    p_less = min(max(less_cnt / float(n_boot), 1.0 / (2.0 * n_boot)), 1.0 - 1.0 / (2.0 * n_boot))
    z0 = _norm_ppf(p_less)

    # 2. Jackknife acceleration a_hat
    jk_sds = []
    for i in range(n):
        loo = [proj[m] for m in range(n) if m != i]
        jk_sds.append(_std(loo))
    jk_bar = _mean(jk_sds)
    num_a = sum((jk_bar - v) ** 3 for v in jk_sds)
    den_a = sum((jk_bar - v) ** 2 for v in jk_sds)
    a_hat = num_a / (6.0 * (den_a ** 1.5)) if den_a > 1e-18 else 0.0
    a_hat = max(-0.25, min(0.25, a_hat))

    z_alpha = _norm_ppf(1.0 - delta)
    denom_bca = max(1.0 - a_hat * (z0 + z_alpha), 0.15)
    alpha_bca = _norm_cdf(z0 + (z0 + z_alpha) / denom_bca)
    alpha_bca = min(max(alpha_bca, 0.5), 0.995)
    bca_boot_ucb = _quantile(boot_sds, alpha_bca)

    # 3. Politis-Romano subsampling stabilization (block size b = max(5, int(0.6 * n)))
    b_sub = max(5, int(0.6 * n))
    sub_sds = []
    for _ in range(min(n_boot, 100)):
        sub = rng.sample(proj, b_sub)
        sub_sds.append(_std(sub))
    # Subsampling scaling: sqrt(b/n) * (s_b - s_n) approximates (s_n - sigma)
    sub_diffs = [math.sqrt(b_sub / float(n)) * (sb - proj_sd) for sb in sub_sds]
    q_sub_lo = _quantile(sub_diffs, delta)
    sub_ucb = max(proj_sd, proj_sd - q_sub_lo)

    # Blend BCa and Subsampling with small-sample predictive t-calibration
    bca_sub_std = max(bca_boot_ucb, sub_ucb) * (1.0 + 0.5 * (t_cal - 1.0))
    bca_sub_std = min(bca_sub_std, robust_cs_cap * 1.20)

    return TightenedJointBoundResult(
        n_obs=n,
        k_modules=k,
        catoni_winsor_boot_std=catoni_winsor_std,
        bca_subsampling_std=bca_sub_std,
        sample_proj_std=proj_sd,
        robust_cs_cap_std=robust_cs_cap,
        excess_kurtosis=ex_kurt,
        heavy_tail_detected=ht_detected,
    )


# =============================================================================
# 3. Resettable E-Detector (Shin et al. 2023) Anti-Chatter Online Drift Gate
# =============================================================================


@dataclass(frozen=True)
class EDetectorStep:
    step: int
    residual: float
    e_value: float
    detector_stat: float
    alarm: bool
    mode: str
    bias_hat: float
    pred_low: float
    pred_high: float


class ResettableEDetectorGate:
    """Resettable E-Detector Online Drift Gate (Shin, Ramdas & Rinaldo 2023).

    Supports two e-detector recursions:
    - mode="page_cusum": M_t = max(1, M_{t-1}) * e_t (Page-CUSUM e-detector)
    - mode="shiryaev_roberts": M_t = (1 + M_{t-1}) * e_t (SR e-detector)

    Under H0: z_t ~ N(0, 1), E_0[e_t] = 1 exactly, guaranteeing E_0[tau] >= threshold
    (Shin et al. 2023, Theorem 2.1) while resetting to 1 eliminates the fixed-origin
    negative log-evidence penalty on late breaks!
    Includes bounded-cooldown anti-chatter recalibration and rapid-oscillation
    CONSERVATIVE_WIDE protection.
    """

    def __init__(
        self,
        sigma0: float = 2.0,
        variant: str = "page_cusum",
        threshold: float | None = None,
        lambdas: Sequence[float] = (-1.5, -1.0, -0.5, 0.5, 1.0, 1.5),
        cooldown_steps: int = 3,
        osc_window: int = 12,
        max_sign_flips_in_window: int = 2,
        z90: float = 1.6448536269514722,
    ) -> None:
        if variant not in ("page_cusum", "shiryaev_roberts"):
            raise ValueError(f"Unknown e-detector variant: {variant}")
        self.sigma0 = max(float(sigma0), 1e-6)
        self.variant = variant
        # Default thresholds calibrated for 60-step stationary FAR <= 5%
        if threshold is None:
            self.threshold = 85.0 if variant == "page_cusum" else 550.0
        else:
            self.threshold = float(threshold)
        self.lambdas = tuple(float(l) for l in lambdas)
        self.cooldown_steps = int(cooldown_steps)
        self.osc_window = int(osc_window)
        self.max_sign_flips = int(max_sign_flips_in_window)
        self.z90 = float(z90)

        self.t = 0
        self.stat = 1.0 if variant == "page_cusum" else 0.0
        self.bias_hat = 0.0
        self.scale_mult = 1.0
        self.cooldown_rem = 0
        self.mode = "STATIONARY"
        self.recent_resids: list[float] = []
        self.alarm_history: list[tuple[int, int]] = []  # (step, sign)

    def _mixture_e_value(self, z: float) -> float:
        # Cap |z| at 6.0 for numerical overflow safety while keeping E_0[e_t] <= 1
        zc = max(-6.0, min(6.0, z))
        vals = [math.exp(lam * zc - 0.5 * lam * lam) for lam in self.lambdas]
        return sum(vals) / float(len(vals))

    def update(self, y_ante: float, y_post: float) -> EDetectorStep:
        self.t += 1
        # Predictive interval issued BEFORE observing y_post (ex-ante causal evaluation)
        half_w = self.z90 * self.sigma0 * self.scale_mult
        pred_low = y_ante + self.bias_hat - half_w
        pred_high = y_ante + self.bias_hat + half_w

        raw_err = y_post - y_ante
        resid = raw_err - self.bias_hat
        self.recent_resids.append(raw_err)
        if len(self.recent_resids) > 8:
            self.recent_resids.pop(0)

        z = resid / self.sigma0
        e_val = self._mixture_e_value(z)

        if self.variant == "page_cusum":
            self.stat = max(1.0, self.stat) * e_val
        else:
            self.stat = (1.0 + self.stat) * e_val

        # Anti-chatter cooldown management
        alarm = False
        if self.mode == "CONSERVATIVE_WIDE":
            # While defensively widened against rapid oscillation, suppress redundant sign-flip chatter
            self.stat = 1.0 if self.variant == "page_cusum" else 0.0
            if self.cooldown_rem > 0:
                self.cooldown_rem -= 1
        elif self.cooldown_rem > 0:
            self.cooldown_rem -= 1
            self.stat = min(self.stat, self.threshold * 0.4)
        elif self.stat >= self.threshold:
            alarm = True
            sign = 1 if resid >= 0.0 else -1
            self.alarm_history.append((self.t, sign))
            # Check for rapid oscillation (sign reversals within osc_window)
            recent_alarms = [s for (st, s) in self.alarm_history if self.t - st <= self.osc_window]
            flips = sum(1 for i in range(1, len(recent_alarms)) if recent_alarms[i] != recent_alarms[i - 1])

            if flips >= self.max_sign_flips:
                # Rapid oscillation regime: stop chasing sign flips, widen interval defensively
                self.mode = "CONSERVATIVE_WIDE"
                self.bias_hat = 0.0
                amp = max(_mad_scale(self.recent_resids, floor=self.sigma0), max(abs(v) for v in self.recent_resids) * 0.7)
                self.scale_mult = max(2.6, min(3.5, amp / self.sigma0 + 0.8))
                self.cooldown_rem = self.osc_window
            else:
                self.mode = "RECALIBRATED"
                # Robust recentering using last 3 raw errors (prevents over-shooting on 1 outlier)
                tail = self.recent_resids[-3:]
                self.bias_hat = _huber_location(tail, k=1.345)
                self.scale_mult = 1.08
                self.cooldown_rem = self.cooldown_steps

            # Reset e-detector after alarm
            self.stat = 1.0 if self.variant == "page_cusum" else 0.0

        # Smoothly decay CONSERVATIVE_WIDE back toward normal only if calm and small residuals for > osc_window
        if self.mode == "CONSERVATIVE_WIDE" and self.cooldown_rem == 0:
            if len(self.recent_resids) >= 4 and max(abs(v) for v in self.recent_resids[-4:]) < 2.0 * self.sigma0:
                self.mode = "RECALIBRATED"
                self.scale_mult = 1.15

        return EDetectorStep(
            step=self.t,
            residual=resid,
            e_value=e_val,
            detector_stat=self.stat,
            alarm=alarm,
            mode=self.mode,
            bias_hat=self.bias_hat,
            pred_low=pred_low,
            pred_high=pred_high,
        )
