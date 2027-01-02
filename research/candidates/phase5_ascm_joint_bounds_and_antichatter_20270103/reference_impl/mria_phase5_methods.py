"""M-RIA Phase 5 Candidate Reference Implementation (Pure Python 3.11+ Stdlib Only).

CANDIDATE ONLY — Does not freeze formal parameters or modify any frozen baseline file.

Implements three Phase 5 scientific modules addressing Issue #269:
1. Causal Counterfactual & Small-Donor Inference:
   - Simplex Synthetic Control (Phase 4 baseline)
   - Ridge-Augmented Synthetic Control (ASCM; Ben-Michael, Feller & Rothstein 2021)
   - Synthetic Difference-in-Differences (SDID; Arkhangelsky et al. 2021)
   - Conformal Inference in Time (Chernozhukov, Wuthrich & Zhu 2021)
2. Joint (sigma, rho) Finite-Sample Confidence Bounds for Contract Phi v2:
   - Plug-in sigma + Fisher-z UCB (Phase 4 baseline under unknown sigma)
   - Simultaneous Chi-Square Variance UCB + Bonferroni Fisher-z UCB
   - Studentized Nonparametric Bootstrap UCB
   - Heavy-Tail Guarded Joint Bound (kurtosis-adaptive df + Cauchy-Schwarz guard)
3. Anti-Chatter, Stationary-Safe Online Drift Gates:
   - Phase 4 Baseline CUSUM + EWMA
   - Anytime-Valid Normal-Mixture E-Process (Ramdas et al. 2023; Grunwald et al. 2024)
   - Hysteresis-Cooldown Deadband CUSUM with Automatic Conservative Wide-Interval Mode
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import random
import statistics
from typing import Any, Sequence


# ---------------------------------------------------------------------------
# Pure-Python Linear Algebra & Probability Helpers
# ---------------------------------------------------------------------------

def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def _mat_transpose(a: Sequence[Sequence[float]]) -> list[list[float]]:
    if not a:
        return []
    rows, cols = len(a), len(a[0])
    return [[a[r][c] for r in range(rows)] for c in range(cols)]


def _mat_mul(a: Sequence[Sequence[float]], b: Sequence[Sequence[float]]) -> list[list[float]]:
    rows = len(a)
    inner = len(b)
    cols = len(b[0]) if inner else 0
    out = [[0.0] * cols for _ in range(rows)]
    for i in range(rows):
        ai = a[i]
        oi = out[i]
        for k in range(inner):
            aik = ai[k]
            if aik != 0.0:
                bk = b[k]
                for j in range(cols):
                    oi[j] += aik * bk[j]
    return out


def _mat_vec(a: Sequence[Sequence[float]], v: Sequence[float]) -> list[float]:
    return [sum(aij * vj for aij, vj in zip(row, v)) for row in a]


def solve_linear_system(a: Sequence[Sequence[float]], b: Sequence[float]) -> list[float]:
    """Solve Ax = b via Gaussian elimination with partial pivoting."""
    n = len(b)
    if n == 0:
        return []
    m = [list(map(float, a[i])) + [float(b[i])] for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[pivot][col]) < 1e-14:
            m[pivot][col] = 1e-14
        if pivot != col:
            m[col], m[pivot] = m[pivot], m[col]
        piv_val = m[col][col]
        for j in range(col, n + 1):
            m[col][j] /= piv_val
        for r in range(n):
            if r != col:
                factor = m[r][col]
                if factor != 0.0:
                    for j in range(col, n + 1):
                        m[r][j] -= factor * m[col][j]
    return [m[i][n] for i in range(n)]


def project_simplex(v: Sequence[float]) -> list[float]:
    """Exact Euclidean projection onto the probability simplex {w >= 0, sum(w) = 1} (Duchi et al. 2008)."""
    n = len(v)
    if n == 0:
        return []
    u = sorted(v, reverse=True)
    cssv = 0.0
    rho = 0
    for i, ui in enumerate(u, start=1):
        cssv += ui
        t = (cssv - 1.0) / i
        if ui - t > 0.0:
            rho = i
    theta = (sum(u[:rho]) - 1.0) / rho
    return [max(x - theta, 0.0) for x in v]


def norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def norm_ppf(p: float) -> float:
    """Acklam-style rational approximation + Newton refinement for standard normal quantile."""
    if p <= 0.0:
        return -math.inf
    if p >= 1.0:
        return math.inf
    if p == 0.5:
        return 0.0
    sign = -1.0 if p < 0.5 else 1.0
    q = p if p < 0.5 else 1.0 - p
    t = math.sqrt(-2.0 * math.log(q))
    c0, c1, c2 = 2.515517, 0.802853, 0.010328
    d1, d2, d3 = 1.432788, 0.189269, 0.001308
    x = t - (c0 + c1 * t + c2 * t * t) / (1.0 + d1 * t + d2 * t * t + d3 * t * t * t)
    x *= sign
    # Two Newton steps for 1e-12 precision
    for _ in range(3):
        err = norm_cdf(x) - p
        pdf = math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)
        if pdf > 1e-15:
            x -= err / pdf
    return x


def _regularized_gamma_p(a: float, x: float) -> float:
    """Lower regularized incomplete gamma P(a, x) via series or continued fraction."""
    if x <= 0.0:
        return 0.0
    gln = math.lgamma(a)
    if x < a + 1.0:
        ap = a
        s = 1.0 / a
        delta = s
        for _ in range(200):
            ap += 1.0
            delta *= x / ap
            s += delta
            if abs(delta) < abs(s) * 1e-12:
                break
        return min(1.0, max(0.0, s * math.exp(-x + a * math.log(x) - gln)))
    # Lentz continued fraction for Q(a, x) = 1 - P(a, x)
    b = x + 1.0 - a
    c = 1.0 / 1e-30
    d = 1.0 / b
    h = d
    for i in range(1, 200):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < 1e-30:
            d = 1e-30
        c = b + an / c
        if abs(c) < 1e-30:
            c = 1e-30
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-12:
            break
    q = math.exp(-x + a * math.log(x) - gln) * h
    return min(1.0, max(0.0, 1.0 - q))


def chi2_ppf(p: float, df: float) -> float:
    """Exact chi-square quantile via Wilson-Hilferty start + bisection/Newton refinement."""
    if df <= 0.0:
        raise ValueError("df must be positive")
    if p <= 0.0:
        return 0.0
    if p >= 1.0:
        return math.inf
    z = norm_ppf(p)
    # Wilson-Hilferty initial guess
    t = 1.0 - 2.0 / (9.0 * df) + z * math.sqrt(2.0 / (9.0 * df))
    x = max(1e-8, df * (t ** 3)) if t > 0.0 else max(1e-6, df * 0.05)
    a = 0.5 * df
    lo, hi = 0.0, max(x * 4.0, df + 12.0 * math.sqrt(2.0 * df) + 20.0)
    while _regularized_gamma_p(a, 0.5 * hi) < p:
        hi *= 2.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        cdf = _regularized_gamma_p(a, 0.5 * mid)
        if abs(cdf - p) < 1e-11:
            return mid
        if cdf < p:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def student_t_ppf(p: float, df: float) -> float:
    """Two-sided/one-sided Student-t quantile via Cornish-Fisher + bisection on incomplete beta."""
    if df <= 0.0:
        raise ValueError("df must be positive")
    if p == 0.5:
        return 0.0
    if p < 0.5:
        return -student_t_ppf(1.0 - p, df)
    if df > 200.0:
        return norm_ppf(p)
    # Incomplete beta I_x(a, b) for Student-t CDF
    def _betacf(a: float, b: float, x: float) -> float:
        qab = a + b
        qap = a + 1.0
        qam = a - 1.0
        c = 1.0
        d = 1.0 - qab * x / qap
        if abs(d) < 1e-30:
            d = 1e-30
        d = 1.0 / d
        h = d
        for m in range(1, 200):
            m2 = 2 * m
            aa = m * (b - m) * x / ((qam + m2) * (a + m2))
            d = 1.0 + aa * d
            if abs(d) < 1e-30:
                d = 1e-30
            c = 1.0 + aa / c
            if abs(c) < 1e-30:
                c = 1e-30
            d = 1.0 / d
            h *= d * c
            aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
            d = 1.0 + aa * d
            if abs(d) < 1e-30:
                d = 1e-30
            c = 1.0 + aa / c
            if abs(c) < 1e-30:
                c = 1e-30
            d = 1.0 / d
            delta = d * c
            h *= delta
            if abs(delta - 1.0) < 1e-12:
                break
        return h

    def _betai(a: float, b: float, x: float) -> float:
        if x <= 0.0:
            return 0.0
        if x >= 1.0:
            return 1.0
        bt = math.exp(
            math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
            + a * math.log(x) + b * math.log(1.0 - x)
        )
        if x < (a + 1.0) / (a + b + 2.0):
            return bt * _betacf(a, b, x) / a
        return 1.0 - bt * _betacf(b, a, 1.0 - x) / b

    def _t_cdf(t_val: float) -> float:
        x = df / (df + t_val * t_val)
        return 1.0 - 0.5 * _betai(0.5 * df, 0.5, x)

    lo, hi = 0.0, max(5.0, norm_ppf(p) * 3.0)
    while _t_cdf(hi) < p:
        hi *= 2.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if _t_cdf(mid) < p:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def winkler_interval_score(y: float, lower: float, upper: float, alpha: float = 0.10) -> float:
    """Strictly proper Winkler (1972) interval score (lower is better)."""
    width = max(0.0, upper - lower)
    if y < lower:
        return width + (2.0 / alpha) * (lower - y)
    if y > upper:
        return width + (2.0 / alpha) * (y - upper)
    return width


# ---------------------------------------------------------------------------
# Module 1: Simplex SC, Ridge-ASCM, SDID & Conformal Inference in Time
# ---------------------------------------------------------------------------

def fit_simplex_sc_weights(
    y_treated_pre: Sequence[float],
    y_donors_pre: Sequence[Sequence[float]],
    l2_reg: float = 1e-4,
    max_iter: int = 400,
    with_intercept: bool = False,
) -> tuple[list[float], float]:
    """Fit simplex weights w in Delta^{J-1} minimizing ||c + Y_0 w - y_1||^2 + l2_reg ||w||^2.

    y_donors_pre has shape (J, T0): J donors, each a length-T0 sequence.
    Returns (weights, intercept).
    """
    j_count = len(y_donors_pre)
    t0 = len(y_treated_pre)
    if j_count == 0 or t0 == 0:
        raise ValueError("Empty panel in fit_simplex_sc_weights")

    # Demean along time if intercept is allowed
    if with_intercept:
        y1_mean = sum(y_treated_pre) / t0
        y1 = [v - y1_mean for v in y_treated_pre]
        d_means = [sum(row) / t0 for row in y_donors_pre]
        y0 = [[v - m for v in row] for row, m in zip(y_donors_pre, d_means)]
    else:
        y1_mean = 0.0
        y1 = list(y_treated_pre)
        d_means = [0.0] * j_count
        y0 = [list(row) for row in y_donors_pre]

    # Gram matrix G = Y0 Y0^T (J x J) and b = Y0 y1 (J)
    gram = [[_dot(y0[i], y0[k]) + (l2_reg if i == k else 0.0) for k in range(j_count)] for i in range(j_count)]
    rhs = [_dot(y0[i], y1) for i in range(j_count)]

    # Lipschitz constant bound via Frobenius norm
    frob = math.sqrt(sum(gram[i][k] ** 2 for i in range(j_count) for k in range(j_count)))
    step = 0.5 / max(frob, 1e-8)

    w = [1.0 / j_count] * j_count
    # Nesterov accelerated projected gradient
    y_acc = list(w)
    for k in range(1, max_iter + 1):
        gw = _mat_vec(gram, y_acc)
        grad = [2.0 * (gw[i] - rhs[i]) for i in range(j_count)]
        w_next = project_simplex([y_acc[i] - step * grad[i] for i in range(j_count)])
        beta = (k - 1.0) / (k + 2.0)
        y_acc = [w_next[i] + beta * (w_next[i] - w[i]) for i in range(j_count)]
        if sum(abs(w_next[i] - w[i]) for i in range(j_count)) < 1e-10:
            w = w_next
            break
        w = w_next

    intercept = (y1_mean - _dot(w, d_means)) if with_intercept else 0.0
    return w, intercept


@dataclass(frozen=True)
class ASCMResult:
    tau_hat: float
    weights_ascm: list[float]
    weights_sc: list[float]
    ridge_lambda: float
    pre_rmse_sc: float
    pre_rmse_ascm: float
    negative_weight_l1: float
    weight_l2_norm: float
    convex_hull_violated: bool
    y_hat_post: list[float]


def fit_ridge_ascm(
    y_treated_pre: Sequence[float],
    y_treated_post: Sequence[float],
    y_donors_pre: Sequence[Sequence[float]],
    y_donors_post: Sequence[Sequence[float]],
    ridge_lambda: float | None = None,
) -> ASCMResult:
    """Ridge-Augmented Synthetic Control (Ben-Michael, Feller & Rothstein 2021).

    Allows negative weights via ridge bias-correction to handle convex-hull violation.
    """
    j_count = len(y_donors_pre)
    t0 = len(y_treated_pre)
    t1 = len(y_treated_post)

    # Check convex hull violation on pre-treatment period average & period-wise envelope
    donor_pre_means = [sum(row) / t0 for row in y_donors_pre]
    tr_pre_mean = sum(y_treated_pre) / t0
    ch_violated = (tr_pre_mean > max(donor_pre_means)) or (tr_pre_mean < min(donor_pre_means))

    w_sc, _ = fit_simplex_sc_weights(y_treated_pre, y_donors_pre, l2_reg=1e-4, with_intercept=False)

    # Center donor pre-treatment matrix X0 (J x T0) across donors
    col_means = [sum(y_donors_pre[j][t] for j in range(j_count)) / j_count for t in range(t0)]
    x0_c = [[y_donors_pre[j][t] - col_means[t] for t in range(t0)] for j in range(j_count)]
    # SC pre-treatment residual: delta = y1_pre - X0^T w_sc (length T0)
    y_sc_pre = [sum(w_sc[j] * y_donors_pre[j][t] for j in range(j_count)) for t in range(t0)]
    delta = [y_treated_pre[t] - y_sc_pre[t] for t in range(t0)]
    pre_rmse_sc = math.sqrt(sum(d * d for d in delta) / t0)

    # X0_c^T X0_c (T0 x T0)
    x0_ct = _mat_transpose(x0_c)
    xtx = _mat_mul(x0_ct, x0_c)
    tr_scale = max(sum(xtx[t][t] for t in range(t0)) / t0, 1e-6)

    def _compute_ascm_weights(lam: float) -> list[float]:
        mat = [
            [xtx[r][c] + (lam if r == c else 0.0) for c in range(t0)]
            for r in range(t0)
        ]
        # Solve (X0_c^T X0_c + lam I) v = delta
        v = solve_linear_system(mat, delta)
        # w_ascm = w_sc + X0_c v
        adj = _mat_vec(x0_c, v)
        return [w_sc[j] + adj[j] for j in range(j_count)]

    if ridge_lambda is None:
        # Leave-one-donor-out CV on donor post-treatment averages to pick ridge lambda
        donor_post_means = [sum(row) / t1 for row in y_donors_post]
        cand_mults = [0.05, 0.2, 0.5, 1.0, 2.5, 6.0, 15.0, 40.0]
        best_lam = tr_scale * 1.0
        best_cv = math.inf
        for mult in cand_mults:
            lam = tr_scale * mult
            # Fast LOO-CV via hat matrix H = X0_c (X0_c^T X0_c + lam I)^{-1} X0_c^T
            mat = [
                [xtx[r][c] + (lam if r == c else 0.0) for c in range(t0)]
                for r in range(t0)
            ]
            y_bar = sum(donor_post_means) / j_count
            y_c = [v - y_bar for v in donor_post_means]
            xty = _mat_vec(x0_ct, y_c)
            beta = solve_linear_system(mat, xty)
            preds = _mat_vec(x0_c, beta)
            # Compute diagonal of hat matrix H_jj = x_j^T (X^T X + lam I)^{-1} x_j
            cv_err = 0.0
            for j in range(j_count):
                inv_xj = solve_linear_system(mat, x0_c[j])
                h_jj = _dot(x0_c[j], inv_xj)
                denom = max(1.0 - h_jj, 0.05)
                r_j = (y_c[j] - preds[j]) / denom
                cv_err += r_j * r_j
            if cv_err < best_cv:
                best_cv = cv_err
                best_lam = lam
        ridge_lambda = best_lam

    w_ascm = _compute_ascm_weights(ridge_lambda)
    y_ascm_pre = [sum(w_ascm[j] * y_donors_pre[j][t] for j in range(j_count)) for t in range(t0)]
    pre_rmse_ascm = math.sqrt(sum((y_treated_pre[t] - y_ascm_pre[t]) ** 2 for t in range(t0)) / t0)
    y_hat_post = [sum(w_ascm[j] * y_donors_post[j][t] for j in range(j_count)) for t in range(t1)]
    tau_hat = sum(y_treated_post[t] - y_hat_post[t] for t in range(t1)) / t1

    neg_l1 = sum(max(0.0, -w) for w in w_ascm)
    l2_norm = math.sqrt(sum(w * w for w in w_ascm))

    return ASCMResult(
        tau_hat=tau_hat,
        weights_ascm=w_ascm,
        weights_sc=w_sc,
        ridge_lambda=ridge_lambda,
        pre_rmse_sc=pre_rmse_sc,
        pre_rmse_ascm=pre_rmse_ascm,
        negative_weight_l1=neg_l1,
        weight_l2_norm=l2_norm,
        convex_hull_violated=ch_violated,
        y_hat_post=y_hat_post,
    )


@dataclass(frozen=True)
class SDIDResult:
    tau_hat: float
    unit_weights: list[float]
    time_weights: list[float]
    unit_intercept: float
    zeta: float


def fit_sdid(
    y_treated_pre: Sequence[float],
    y_treated_post: Sequence[float],
    y_donors_pre: Sequence[Sequence[float]],
    y_donors_post: Sequence[Sequence[float]],
) -> SDIDResult:
    """Synthetic Difference-in-Differences (Arkhangelsky et al. 2021).

    Solves convex-hull additive level shifts via intercept omega_0 + unit weights omega + time weights lambda.
    """
    j_count = len(y_donors_pre)
    t0 = len(y_treated_pre)
    t1 = len(y_treated_post)

    # First-difference noise scale sigma_delta across donor pre-treatment periods
    diffs = [
        y_donors_pre[j][t] - y_donors_pre[j][t - 1]
        for j in range(j_count)
        for t in range(1, t0)
    ]
    sigma_delta = statistics.stdev(diffs) if len(diffs) > 1 else 1.0
    zeta = (1.0 * t1) ** 0.25 * max(sigma_delta, 1e-4)

    # Unit weights omega in Delta^{J-1} with intercept omega_0 and ridge penalty zeta^2 * T0 * ||omega||^2
    omega, omega0 = fit_simplex_sc_weights(
        y_treated_pre,
        y_donors_pre,
        l2_reg=(zeta ** 2) * t0,
        max_iter=400,
        with_intercept=True,
    )

    # Time weights lambda in Delta^{T0-1} matching donor pre-outcomes to donor post-average
    donor_post_avg = [sum(row) / t1 for row in y_donors_post]
    # Transpose donor pre-matrix: T0 rows of length J
    donors_by_time = [[y_donors_pre[j][t] for j in range(j_count)] for t in range(t0)]
    lam_weights, _ = fit_simplex_sc_weights(
        donor_post_avg,
        donors_by_time,
        l2_reg=1e-6 * (sigma_delta ** 2) * j_count,
        max_iter=400,
        with_intercept=True,
    )

    tr_post_avg = sum(y_treated_post) / t1
    tr_pre_weighted = _dot(lam_weights, y_treated_pre)
    donor_diff = [
        donor_post_avg[j] - _dot(lam_weights, y_donors_pre[j])
        for j in range(j_count)
    ]
    tau_hat = (tr_post_avg - tr_pre_weighted) - _dot(omega, donor_diff)

    return SDIDResult(
        tau_hat=tau_hat,
        unit_weights=omega,
        time_weights=lam_weights,
        unit_intercept=omega0,
        zeta=zeta,
    )


@dataclass(frozen=True)
class ConformalTimeResult:
    p_value: float
    min_achievable_p: float
    ci_lower: float
    ci_upper: float
    tau_hat: float
    n_periods: int
    reject_at_005: bool


def conformal_time_inference(
    y_treated_pre: Sequence[float],
    y_treated_post: Sequence[float],
    y_donors_pre: Sequence[Sequence[float]],
    y_donors_post: Sequence[Sequence[float]],
    alpha: float = 0.05,
    method: str = "demeaned_sc",
    compute_ci: bool = False,
) -> ConformalTimeResult:
    """Conformal Inference in Time (Chernozhukov, Wuthrich & Zhu 2021).

    Uses moving-block cyclic permutations over T = T0 + T1 time indices.
    Minimum achievable p-value is 1 / T (resolves the J < 19 spatial placebo floor when T >= 20).
    """
    t0 = len(y_treated_pre)
    t1 = len(y_treated_post)
    total_t = t0 + t1
    j_count = len(y_donors_pre)

    y_donors_full = [list(y_donors_pre[j]) + list(y_donors_post[j]) for j in range(j_count)]

    def _p_value_for_tau0(tau0: float) -> tuple[float, float]:
        y1_adj = list(y_treated_pre) + [v - tau0 for v in y_treated_post]
        if method == "ridge_ascm":
            # Demeaned ridge fit on full adjusted series
            col_means = [sum(y_donors_full[j][t] for j in range(j_count)) / j_count for t in range(total_t)]
            # Fit donor weights w minimizing ||c + Y0^T w - y1_adj||^2 + lam ||w||^2
            y1_m = sum(y1_adj) / total_t
            y1_c = [v - y1_m for v in y1_adj]
            d_m = [sum(row) / total_t for row in y_donors_full]
            y0_c = [[row[t] - d_m[j] for t in range(total_t)] for j, row in enumerate(y_donors_full)]
            gram = [[_dot(y0_c[i], y0_c[k]) for k in range(j_count)] for i in range(j_count)]
            lam = max(sum(gram[i][i] for i in range(j_count)) / max(j_count, 1) * 0.25, 1e-4)
            for i in range(j_count):
                gram[i][i] += lam
            rhs = [_dot(y0_c[i], y1_c) for i in range(j_count)]
            w = solve_linear_system(gram, rhs)
            intercept = y1_m - _dot(w, d_m)
            u = [y1_adj[t] - (intercept + sum(w[j] * y_donors_full[j][t] for j in range(j_count))) for t in range(total_t)]
        else:
            # Demeaned simplex SC fitted on full adjusted series (robust to level shift & small J)
            w, intercept = fit_simplex_sc_weights(
                y1_adj, y_donors_full, l2_reg=1e-3, max_iter=300, with_intercept=True
            )
            u = [y1_adj[t] - (intercept + sum(w[j] * y_donors_full[j][t] for j in range(j_count))) for t in range(total_t)]

        # Block test statistic S(u_post) = |mean(u_post)| (two-sided mean post-treatment residual)
        obs_stat = abs(sum(u[t0:]) / t1)
        count_ge = 0
        for shift in range(total_t):
            # Cyclic moving-block shift
            block_sum = 0.0
            for k in range(t1):
                block_sum += u[(t0 + shift + k) % total_t]
            if abs(block_sum / t1) >= obs_stat - 1e-12:
                count_ge += 1
        return count_ge / total_t, sum(u[t0:]) / t1

    # Point estimate from SDID (or demeaned SC) for centering CI grid
    w_pre, c_pre = fit_simplex_sc_weights(y_treated_pre, y_donors_pre, l2_reg=1e-3, max_iter=300, with_intercept=True)
    y_hat_post = [c_pre + sum(w_pre[j] * y_donors_post[j][t] for j in range(j_count)) for t in range(t1)]
    tau_hat = sum(y_treated_post[t] - y_hat_post[t] for t in range(t1)) / t1

    p_val, _ = _p_value_for_tau0(0.0)

    ci_lo, ci_hi = float("nan"), float("nan")
    if compute_ci:
        pre_res = [y_treated_pre[t] - (c_pre + sum(w_pre[j] * y_donors_pre[j][t] for j in range(j_count))) for t in range(t0)]
        scale = max(math.sqrt(sum(r * r for r in pre_res) / max(t0, 1)), 0.5)
        grid_half = max(6.0 * scale, abs(tau_hat) + 4.0 * scale)
        steps = 41
        accepted = []
        for idx in range(steps):
            cand = tau_hat - grid_half + (2.0 * grid_half) * idx / (steps - 1)
            pv, _ = _p_value_for_tau0(cand)
            if pv > alpha:
                accepted.append(cand)
        if accepted:
            ci_lo, ci_hi = min(accepted), max(accepted)
        else:
            ci_lo, ci_hi = tau_hat, tau_hat

    return ConformalTimeResult(
        p_value=p_val,
        min_achievable_p=1.0 / total_t,
        ci_lower=ci_lo,
        ci_upper=ci_hi,
        tau_hat=tau_hat,
        n_periods=total_t,
        reject_at_005=(p_val <= alpha + 1e-12),
    )


# ---------------------------------------------------------------------------
# Module 2: Joint (sigma, rho) Finite-Sample Confidence Bounds (Contract Phi v2)
# ---------------------------------------------------------------------------

def _sample_mean_sd_kurtosis(xs: Sequence[float]) -> tuple[float, float, float]:
    n = len(xs)
    mean = sum(xs) / n
    m2 = sum((x - mean) ** 2 for x in xs)
    var = m2 / max(n - 1, 1)
    sd = math.sqrt(max(var, 1e-12))
    m4 = sum((x - mean) ** 4 for x in xs) / n
    m2_pop = max(m2 / n, 1e-12)
    excess_kurt = (m4 / (m2_pop * m2_pop)) - 3.0
    return mean, sd, excess_kurt


def _sample_corr(xs: Sequence[float], ys: Sequence[float]) -> float:
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx <= 1e-14 or syy <= 1e-14:
        return 0.0
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    return max(-0.9999, min(0.9999, sxy / math.sqrt(sxx * syy)))


@dataclass(frozen=True)
class JointSigmaRhoBounds:
    n_obs: int
    k_modules: int
    sample_std: float
    cauchy_schwarz_plugin_std: float
    plugin_sigma_fisherz_std: float
    joint_chi2_fisherz_std: float
    studentized_bootstrap_std: float
    heavy_tail_guarded_std: float
    max_excess_kurtosis: float
    effective_df: float
    heavy_tail_triggered: bool


def estimate_joint_sigma_rho_bounds(
    samples: Sequence[Sequence[float]],
    weights: Sequence[float],
    delta: float = 0.10,
    n_boot: int = 200,
    seed: int = 20270106,
) -> JointSigmaRhoBounds:
    """Compute finite-sample joint (sigma, rho) upper confidence bounds for Contract Phi v2.

    samples: N x K matrix of joint module residuals.
    weights: length-K non-negative linear combination weights a_k.
    delta: familywise one-sided upper-bound error budget (default 0.10).
    """
    n_obs = len(samples)
    k_mod = len(weights)
    if n_obs < 4:
        raise ValueError("Need at least N >= 4 observations for joint (sigma, rho) bounds")
    cols = [[samples[i][k] for i in range(n_obs)] for k in range(k_mod)]
    a = [float(w) for w in weights]

    # Sample marginal sds, excess kurtoses, and pairwise correlations
    sig_hat = []
    kurts = []
    for k in range(k_mod):
        _, sd, ek = _sample_mean_sd_kurtosis(cols[k])
        sig_hat.append(sd)
        kurts.append(ek)

    corr_hat = [[1.0 if i == j else 0.0 for j in range(k_mod)] for i in range(k_mod)]
    for i in range(k_mod):
        for j in range(i + 1, k_mod):
            r = _sample_corr(cols[i], cols[j])
            corr_hat[i][j] = r
            corr_hat[j][i] = r

    # Composite series S = a^T X
    comp = [sum(a[k] * samples[i][k] for k in range(k_mod)) for i in range(n_obs)]
    _, comp_sd, comp_ek = _sample_mean_sd_kurtosis(comp)

    # 0. Plug-in Cauchy-Schwarz
    cs_plugin_std = sum(abs(a[k]) * sig_hat[k] for k in range(k_mod))

    # 1. Plug-in sigma + Phase 4 Fisher-z UCB (treats sigma as known)
    n_pairs = max(k_mod * (k_mod - 1) // 2, 1)
    z_pair = norm_ppf(1.0 - delta / n_pairs)
    se_z = 1.0 / math.sqrt(max(n_obs - 3, 1))
    var_plugin_fz = sum((a[k] * sig_hat[k]) ** 2 for k in range(k_mod))
    for i in range(k_mod):
        for j in range(i + 1, k_mod):
            r_ucb = math.tanh(math.atanh(corr_hat[i][j]) + z_pair * se_z)
            var_plugin_fz += 2.0 * a[i] * a[j] * sig_hat[i] * sig_hat[j] * r_ucb
    plugin_fz_std = min(math.sqrt(max(var_plugin_fz, 1e-12)), cs_plugin_std)

    # 2. Simultaneous Chi-Square Variance UCB + Bonferroni Fisher-z UCB
    delta_sig = 0.5 * delta
    delta_rho = 0.5 * delta
    chi2_lo = chi2_ppf(delta_sig / k_mod, float(n_obs - 1))
    sig_ucb_factor = math.sqrt((n_obs - 1.0) / max(chi2_lo, 1e-6))
    sig_ucb = [s * sig_ucb_factor for s in sig_hat]
    z_rho = norm_ppf(1.0 - delta_rho / n_pairs)
    cs_joint_std = sum(abs(a[k]) * sig_ucb[k] for k in range(k_mod))

    var_joint = sum((a[k] * sig_ucb[k]) ** 2 for k in range(k_mod))
    for i in range(k_mod):
        for j in range(i + 1, k_mod):
            r_ucb = math.tanh(math.atanh(corr_hat[i][j]) + z_rho * se_z)
            var_joint += 2.0 * a[i] * a[j] * sig_ucb[i] * sig_ucb[j] * r_ucb
    joint_chi2_fz_std = min(math.sqrt(max(var_joint, 1e-12)), cs_joint_std)

    # 3. Studentized Nonparametric Bootstrap UCB on composite variance V = Var(a^T X)
    rng = random.Random(seed)
    c_mean = sum(comp) / n_obs
    c_var = max(comp_sd * comp_sd, 1e-12)
    sq_devs = [(x - c_mean) ** 2 for x in comp]
    se_var = math.sqrt(max(sum((d - c_var) ** 2 for d in sq_devs) / (n_obs * max(n_obs - 1, 1)), 1e-12))

    t_stats = []
    boot_sds = []
    for _ in range(n_boot):
        idx = [rng.randrange(n_obs) for _ in range(n_obs)]
        bs = [comp[i] for i in idx]
        bm = sum(bs) / n_obs
        bv = sum((x - bm) ** 2 for x in bs) / max(n_obs - 1, 1)
        boot_sds.append(math.sqrt(max(bv, 1e-12)))
        b_sq = [(x - bm) ** 2 for x in bs]
        b_se = math.sqrt(max(sum((d - bv) ** 2 for d in b_sq) / (n_obs * max(n_obs - 1, 1)), 1e-12))
        t_stats.append((bv - c_var) / b_se)
    t_stats.sort()
    boot_sds.sort()
    # Lower delta quantile of studentized T* gives upper bound on true V:
    # V <= V_hat - q_delta(T*) * SE(V_hat)
    q_idx = max(0, min(n_boot - 1, int(math.floor(delta * n_boot))))
    q_lo = t_stats[q_idx]
    var_stud_ucb = max(c_var, c_var - q_lo * se_var)
    # Cap against degenerate explosion while respecting percentile bootstrap floor
    p_hi_idx = max(0, min(n_boot - 1, int(math.ceil((1.0 - delta) * n_boot)) - 1))
    stud_boot_std = max(math.sqrt(var_stud_ucb), boot_sds[p_hi_idx])

    # 4. Heavy-Tail Guarded Joint Bound (kurtosis-adaptive effective df + t-scale inflation)
    max_ek = max(max(kurts), comp_ek)
    heavy_tail_triggered = max_ek > 1.5
    # Satterthwaite/Box kurtosis-adjusted effective df for sample variance:
    # Var(s^2) / sigma^4 = 2/(N-1) + kappa/N => df_eff = 2 / (2/(N-1) + max(0, kappa)/N)
    adj_kurt = max(0.0, max_ek)
    eff_df = max(2.0, 2.0 / (2.0 / (n_obs - 1.0) + adj_kurt / n_obs))
    if heavy_tail_triggered:
        chi2_eff_lo = chi2_ppf(delta_sig / k_mod, eff_df)
        sig_ht_factor = math.sqrt(eff_df / max(chi2_eff_lo, 1e-6))
        # Account for heavier tail quantile ratio t_{eff_df, 0.95} / z_{0.95}
        tail_mult = student_t_ppf(0.95, max(eff_df, 2.5)) / norm_ppf(0.95)
        sig_ht = [s * sig_ht_factor for s in sig_hat]
        cs_ht = sum(abs(a[k]) * sig_ht[k] for k in range(k_mod)) * min(tail_mult, 1.35)
        var_ht = sum((a[k] * sig_ht[k]) ** 2 for k in range(k_mod))
        for i in range(k_mod):
            for j in range(i + 1, k_mod):
                r_ucb = math.tanh(math.atanh(corr_hat[i][j]) + z_rho * se_z)
                var_ht += 2.0 * a[i] * a[j] * sig_ht[i] * sig_ht[j] * r_ucb
        ht_std = min(math.sqrt(max(var_ht, 1e-12)) * min(tail_mult, 1.35), cs_ht)
    else:
        ht_std = joint_chi2_fz_std

    return JointSigmaRhoBounds(
        n_obs=n_obs,
        k_modules=k_mod,
        sample_std=comp_sd,
        cauchy_schwarz_plugin_std=cs_plugin_std,
        plugin_sigma_fisherz_std=plugin_fz_std,
        joint_chi2_fisherz_std=joint_chi2_fz_std,
        studentized_bootstrap_std=stud_boot_std,
        heavy_tail_guarded_std=ht_std,
        max_excess_kurtosis=max_ek,
        effective_df=eff_df,
        heavy_tail_triggered=heavy_tail_triggered,
    )


# ---------------------------------------------------------------------------
# Module 3: Anti-Chatter, Stationary-Safe Online Drift Gates
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DriftStepOutput:
    t: int
    pred_point: float
    lower_90: float
    upper_90: float
    alert: bool
    mode: str
    stat_value: float
    winkler_90: float


class Phase4BaselineDriftGate:
    """Phase 4 baseline two-sided CUSUM + EWMA recalibrator (reproduced for apples-to-apples benchmark)."""

    def __init__(self, sigma0: float, k_ref: float = 0.5, h_thresh: float = 3.5, ewma_lambda: float = 0.25) -> None:
        self.sigma0 = max(sigma0, 1e-6)
        self.k_ref = k_ref
        self.h_thresh = h_thresh
        self.ewma_lambda = ewma_lambda
        self.c_pos = 0.0
        self.c_neg = 0.0
        self.bias_hat = 0.0
        self.scale_hat = self.sigma0
        self.t = 0

    def step(self, y_ex_ante: float, y_ex_post: float) -> DriftStepOutput:
        self.t += 1
        z90 = 1.6448536269514722
        pred = y_ex_ante + self.bias_hat
        lo = pred - z90 * self.scale_hat
        hi = pred + z90 * self.scale_hat
        wink = winkler_interval_score(y_ex_post, lo, hi, alpha=0.10)

        err = y_ex_post - y_ex_ante
        z = (err - self.bias_hat) / max(self.scale_hat, 1e-6)
        self.c_pos = max(0.0, self.c_pos + z - self.k_ref)
        self.c_neg = max(0.0, self.c_neg - z - self.k_ref)
        alert = (self.c_pos > self.h_thresh) or (self.c_neg > self.h_thresh)
        stat = max(self.c_pos, self.c_neg)

        # Phase 4 always updated EWMA continuously (which caused stationary over-tracking)
        self.bias_hat = (1.0 - self.ewma_lambda) * self.bias_hat + self.ewma_lambda * err
        res_sq = (err - self.bias_hat) ** 2
        self.scale_hat = math.sqrt(max(1e-6, (1.0 - 0.15) * (self.scale_hat ** 2) + 0.15 * res_sq))
        if alert:
            self.c_pos = 0.0
            self.c_neg = 0.0

        return DriftStepOutput(
            t=self.t, pred_point=pred, lower_90=lo, upper_90=hi,
            alert=alert, mode="DRIFT_ALERT" if alert else "TRACKING",
            stat_value=stat, winkler_90=wink,
        )


class AnytimeEProcessDriftGate:
    """Anytime-Valid Normal-Mixture E-Process Drift Gate (Ramdas et al. 2023; Grunwald et al. 2024).

    Guarantees P_{H0}(exists t >= 1: E_t >= 1/alpha) <= alpha for ALL horizons T via Ville's inequality.
    Zero recalibration occurs while E_t < 1/alpha (preserving stationary Winkler optimality).
    """

    def __init__(
        self,
        sigma0: float,
        alpha: float = 0.05,
        lambdas: Sequence[float] = (-1.5, -1.0, -0.5, -0.25, 0.25, 0.5, 1.0, 1.5),
        cooldown: int = 6,
        ewma_lambda: float = 0.25,
    ) -> None:
        self.sigma0 = max(sigma0, 1e-6)
        self.alpha = alpha
        self.threshold = 1.0 / alpha
        self.lambdas = list(lambdas)
        self.cooldown = cooldown
        self.ewma_lambda = ewma_lambda
        self.t = 0
        self.since_reset = 0
        self.sum_z = 0.0
        self.bias_hat = 0.0
        self.scale_hat = self.sigma0
        self.active = False
        self.cooldown_left = 0
        self.recent_errs: list[float] = []

    def step(self, y_ex_ante: float, y_ex_post: float) -> DriftStepOutput:
        self.t += 1
        z90 = 1.6448536269514722
        pred = y_ex_ante + (self.bias_hat if self.active else 0.0)
        lo = pred - z90 * self.scale_hat
        hi = pred + z90 * self.scale_hat
        wink = winkler_interval_score(y_ex_post, lo, hi, alpha=0.10)

        err = y_ex_post - y_ex_ante
        self.recent_errs.append(err)
        if len(self.recent_errs) > 10:
            self.recent_errs.pop(0)

        z = (err - (self.bias_hat if self.active else 0.0)) / self.sigma0
        # Clip extreme heavy-tail z for numerical safety in exp()
        z_clip = max(-5.0, min(5.0, z))
        self.since_reset += 1
        self.sum_z += z_clip

        # Mixture e-value: (1/M) sum_m exp(lam_m * S_t - 0.5 * lam_m^2 * t)
        log_terms = [lam * self.sum_z - 0.5 * (lam * lam) * self.since_reset for lam in self.lambdas]
        max_lt = max(log_terms)
        e_val = math.exp(min(max_lt, 50.0)) * (
            sum(math.exp(lt - max_lt) for lt in log_terms) / len(self.lambdas)
        )

        alert = False
        if self.cooldown_left > 0:
            self.cooldown_left -= 1
        elif e_val >= self.threshold:
            alert = True
            self.active = True
            self.cooldown_left = self.cooldown
            # Initialize bias from recent post-break window
            w = self.recent_errs[-min(len(self.recent_errs), 5):]
            self.bias_hat = sum(w) / len(w)
            self.sum_z = 0.0
            self.since_reset = 0

        if self.active and not alert:
            self.bias_hat = (1.0 - self.ewma_lambda) * self.bias_hat + self.ewma_lambda * err
            res_sq = (err - self.bias_hat) ** 2
            self.scale_hat = math.sqrt(max(self.sigma0 * self.sigma0, (1.0 - 0.15) * (self.scale_hat ** 2) + 0.15 * res_sq))

        mode = "DRIFT_ACTIVE" if self.active else "STATIONARY_SAFE"
        return DriftStepOutput(
            t=self.t, pred_point=pred, lower_90=lo, upper_90=hi,
            alert=alert, mode=mode, stat_value=e_val, winkler_90=wink,
        )


class HysteresisDeadbandCUSUMGate:
    """Anti-Chatter Hysteresis-Cooldown + Deadband Shrinkage CUSUM Gate.

    Features:
    1. Two-threshold Schmitt-trigger gate (h_high calibrated for <=5% FWER over T=60; h_low release).
    2. Minimum dwell/cooldown window (eliminates rapid-oscillation chattering).
    3. Deadband soft-thresholding shrinkage (zero bias adjustment in STATIONARY_SAFE mode).
    4. Automatic CONSERVATIVE_WIDE mode when rapid sign-flip oscillation is detected.
    """

    def __init__(
        self,
        sigma0: float,
        k_ref: float = 0.75,
        h_high: float = 4.6,
        h_low: float = 1.5,
        cooldown: int = 6,
        deadband_sigma: float = 0.35,
        ewma_lambda: float = 0.30,
    ) -> None:
        self.sigma0 = max(sigma0, 1e-6)
        self.k_ref = k_ref
        self.h_high = h_high
        self.h_low = h_low
        self.cooldown = cooldown
        self.deadband = deadband_sigma * self.sigma0
        self.ewma_lambda = ewma_lambda

        self.c_pos = 0.0
        self.c_neg = 0.0
        self.mode = "STATIONARY_SAFE"
        self.cooldown_left = 0
        self.bias_hat = 0.0
        self.scale_hat = self.sigma0
        self.t = 0
        self.recent_errs: list[float] = []
        self.alert_directions: list[int] = []

    def _soft_threshold(self, val: float) -> float:
        if abs(val) <= self.deadband:
            return 0.0
        return math.copysign(abs(val) - self.deadband, val)

    def step(self, y_ex_ante: float, y_ex_post: float) -> DriftStepOutput:
        self.t += 1
        z90 = 1.6448536269514722

        if self.mode == "STATIONARY_SAFE":
            eff_bias = 0.0
            eff_scale = self.sigma0
        elif self.mode == "CONSERVATIVE_WIDE":
            # Do not chase rapidly oscillating mean; widen interval empirically
            eff_bias = 0.0
            eff_scale = max(self.scale_hat, self.sigma0)
        else:
            eff_bias = self._soft_threshold(self.bias_hat)
            eff_scale = max(self.scale_hat, self.sigma0)

        pred = y_ex_ante + eff_bias
        lo = pred - z90 * eff_scale
        hi = pred + z90 * eff_scale
        wink = winkler_interval_score(y_ex_post, lo, hi, alpha=0.10)

        err = y_ex_post - y_ex_ante
        self.recent_errs.append(err)
        if len(self.recent_errs) > 12:
            self.recent_errs.pop(0)

        # Evaluate standardized residual against current active reference
        ref_bias = eff_bias if self.mode == "DRIFT_ACTIVE" else 0.0
        denom = eff_scale if self.mode == "CONSERVATIVE_WIDE" else self.sigma0
        z = (err - ref_bias) / denom
        self.c_pos = max(0.0, self.c_pos + z - self.k_ref)
        self.c_neg = max(0.0, self.c_neg - z - self.k_ref)
        stat = max(self.c_pos, self.c_neg)

        alert = False
        if self.cooldown_left > 0:
            self.cooldown_left -= 1
        elif stat > self.h_high:
            alert = True
            direction = 1 if self.c_pos >= self.c_neg else -1
            self.alert_directions.append(direction)
            if len(self.alert_directions) > 4:
                self.alert_directions.pop(0)
            self.cooldown_left = self.cooldown

            # Detect rapid sign-flip oscillation (opposite-sign alerts)
            has_oscillation = (
                len(self.alert_directions) >= 2
                and self.alert_directions[-1] != self.alert_directions[-2]
            )
            if has_oscillation:
                self.mode = "CONSERVATIVE_WIDE"
                self.bias_hat = 0.0
                # Empirical robust scale from recent residuals
                rms = math.sqrt(sum(e * e for e in self.recent_errs) / len(self.recent_errs))
                self.scale_hat = max(self.sigma0, rms)
            else:
                self.mode = "DRIFT_ACTIVE"
                w = self.recent_errs[-min(len(self.recent_errs), 4):]
                self.bias_hat = sum(w) / len(w)
            self.c_pos = 0.0
            self.c_neg = 0.0

        # Mode updates between alerts
        if self.mode == "DRIFT_ACTIVE" and not alert:
            self.bias_hat = (1.0 - self.ewma_lambda) * self.bias_hat + self.ewma_lambda * err
            res_sq = (err - self.bias_hat) ** 2
            self.scale_hat = math.sqrt(max(self.sigma0 * self.sigma0, (1.0 - 0.15) * (self.scale_hat ** 2) + 0.15 * res_sq))
            # Release back to STATIONARY_SAFE if bias shrinks into deadband & CUSUM quiet
            if abs(self.bias_hat) < 0.5 * self.deadband and stat < self.h_low and self.cooldown_left == 0:
                self.mode = "STATIONARY_SAFE"
                self.bias_hat = 0.0
                self.scale_hat = self.sigma0
        elif self.mode == "CONSERVATIVE_WIDE":
            rms = math.sqrt(sum(e * e for e in self.recent_errs) / len(self.recent_errs))
            self.scale_hat = max(self.sigma0, 0.7 * self.scale_hat + 0.3 * rms)

        return DriftStepOutput(
            t=self.t, pred_point=pred, lower_90=lo, upper_90=hi,
            alert=alert, mode=self.mode, stat_value=stat, winkler_90=wink,
        )
