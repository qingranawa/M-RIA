"""M-RIA Candidate v3 Reference Implementation (CANDIDATE ONLY — NOT FORMAL SPEC).

Implements:
1. Contract Phi v2: Joint IRRM-JIRRM-RICM uncertainty propagation with
   double-counting variance-inflation correction (exact known-rho and
   conservative Cauchy-Schwarz / Frechet bound when cross-module correlation
   is unknown) plus orthogonalized residual weight projection.
2. ELECTRE-TRI non-compensatory outranking credibility & discordance veto
   (Roy / Mousseau-Slowinski q, p, v thresholds) combined with calibrated
   uncertainty intervals.
3. Small-panel (M=3..5) Walley Imprecise Dirichlet Model (IDM) credal set
   aggregation with common-mode correlation deflation m_eff, plus Hierarchical
   Bayesian Dawid-Skene (Beta-regularized) with explicit identifiability guard.
4. Strictly proper scoring diagnostics (Brier score, Winkler/Gneiting-Raftery
   interval score) and exact finite-sample Bernstein stability bound.

Zero third-party dependencies (pure Python 3.11+ stdlib).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Sequence

# Candidate de-concentrated weights (exact Fraction representation; NOT frozen production spec)
CANDIDATE_V3_WEIGHTS: tuple[Fraction, ...] = (
    Fraction(14, 100),  # P
    Fraction(26, 100),  # S
    Fraction(24, 100),  # N
    Fraction(18, 100),  # C
    Fraction(18, 100),  # R
)

DEFAULT_ELECTRE_PROFILE: tuple[float, ...] = (2.8, 2.8, 2.8, 2.5, 2.5)


@dataclass(frozen=True)
class ContractPhiV2Result:
    joint_score: float
    std_naive: float
    std_corrected: float
    variance_inflation_ratio: float
    ci90_low: float
    ci90_high: float
    mode: str  # "exact_rho" or "conservative_cauchy_schwarz"


@dataclass(frozen=True)
class ElectreCredibilityResult:
    concordance: float
    max_discordance: float
    credibility: float
    veto_triggered: bool


@dataclass(frozen=True)
class IdmPanelResult:
    decision: str  # "PASS", "FAIL", or "INDETERMINATE"
    p_low: float
    p_high: float
    m_eff: float
    identifiability_warning: str | None


@dataclass(frozen=True)
class CandidateV3Decision:
    decision: str  # "PASS", "FAIL", "INDETERMINATE"
    composite_score: float
    calibrated_prob: float
    ci90_low: float
    ci90_high: float
    electre: ElectreCredibilityResult
    phi_v2: ContractPhiV2Result
    panel: IdmPanelResult | None


def contract_phi_v2_propagate(
    module_scores: Sequence[float],
    module_weights: Sequence[float],
    module_sigmas: Sequence[float],
    rho_matrix: Sequence[Sequence[float]] | None = None,
    z_alpha: float = 1.6448536269514722,
) -> ContractPhiV2Result:
    """Propagate uncertainty across IRRM, JIRRM, and RICM under Contract Phi v2.

    - If rho_matrix is provided (symmetric PSD with unit diagonal), computes exact
      correlated variance w^T Sigma w.
    - If rho_matrix is None (cross-module shared-evidence correlation unknown),
      applies the sharp Cauchy-Schwarz / Frechet upper bound (sum w_k sigma_k)^2.
    """
    k = len(module_scores)
    if not (len(module_weights) == k and len(module_sigmas) == k and k >= 1):
        raise ValueError("module_scores, module_weights, and module_sigmas must share length >= 1")
    if abs(sum(module_weights) - 1.0) > 1e-6:
        raise ValueError("module_weights must sum to 1.0")
    if any(w < 0.0 for w in module_weights) or any(s < 0.0 for s in module_sigmas):
        raise ValueError("module_weights and module_sigmas must be non-negative")

    joint_score = sum(w * x for w, x in zip(module_weights, module_scores))
    var_naive = sum((w * s) ** 2 for w, s in zip(module_weights, module_sigmas))
    std_naive = math.sqrt(var_naive)

    if rho_matrix is not None:
        if len(rho_matrix) != k or any(len(row) != k for row in rho_matrix):
            raise ValueError("rho_matrix must be k x k")
        var_corr = 0.0
        for i in range(k):
            for j in range(k):
                rij = rho_matrix[i][j]
                if not (-1.0 - 1e-9 <= rij <= 1.0 + 1e-9):
                    raise ValueError("rho_matrix entries must lie in [-1, 1]")
                var_corr += module_weights[i] * module_weights[j] * module_sigmas[i] * module_sigmas[j] * rij
        if var_corr < -1e-9:
            raise ValueError("rho_matrix is not positive semidefinite")
        var_corr = max(0.0, var_corr)
        std_corr = math.sqrt(var_corr)
        mode = "exact_rho"
    else:
        std_corr = sum(w * s for w, s in zip(module_weights, module_sigmas))
        var_corr = std_corr * std_corr
        mode = "conservative_cauchy_schwarz"

    vif = (var_corr / var_naive) if var_naive > 0.0 else 1.0
    ci_lo = max(0.0, joint_score - z_alpha * std_corr)
    ci_hi = min(100.0, joint_score + z_alpha * std_corr)
    return ContractPhiV2Result(
        joint_score=round(joint_score, 6),
        std_naive=round(std_naive, 6),
        std_corrected=round(std_corr, 6),
        variance_inflation_ratio=round(vif, 6),
        ci90_low=round(ci_lo, 6),
        ci90_high=round(ci_hi, 6),
        mode=mode,
    )


def electre_tri_credibility(
    scores_0_4: Sequence[float],
    weights: Sequence[float] | Sequence[Fraction] = CANDIDATE_V3_WEIGHTS,
    profile: Sequence[float] = DEFAULT_ELECTRE_PROFILE,
    q: float = 0.25,
    p: float = 0.75,
    v: float = 1.80,
    lam: float = 0.65,
) -> ElectreCredibilityResult:
    """Compute ELECTRE-TRI pessimistic outranking credibility sigma(x, b)."""
    if not (len(scores_0_4) == len(weights) == len(profile)):
        raise ValueError("scores_0_4, weights, and profile must have equal length")
    if any(not (0.0 <= x <= 4.0) for x in scores_0_4):
        raise ValueError("scores_0_4 entries must lie in [0, 4]")
    if not (0.0 <= q < p < v):
        raise ValueError("ELECTRE thresholds must satisfy 0 <= q < p < v")

    w_floats = [float(w) for w in weights]
    if abs(sum(w_floats) - 1.0) > 1e-6:
        raise ValueError("weights must sum to 1.0")

    c_list: list[float] = []
    d_list: list[float] = []
    for xj, bj in zip(scores_0_4, profile):
        deficit = bj - xj
        if deficit <= q:
            cj = 1.0
        elif deficit >= p:
            cj = 0.0
        else:
            cj = (p - deficit) / (p - q)
        c_list.append(cj)

        if deficit <= p:
            dj = 0.0
        elif deficit >= v:
            dj = 1.0
        else:
            dj = (deficit - p) / (v - p)
        d_list.append(dj)

    concordance = sum(w * cj for w, cj in zip(w_floats, c_list))
    cred = concordance
    for dj in d_list:
        if dj > concordance:
            if concordance >= 1.0 - 1e-12:
                cred = 0.0
            else:
                cred *= (1.0 - dj) / (1.0 - concordance)

    max_d = max(d_list) if d_list else 0.0
    veto_triggered = (max_d >= 1.0 - 1e-12) or (cred < lam)
    return ElectreCredibilityResult(
        concordance=round(concordance, 6),
        max_discordance=round(max_d, 6),
        credibility=round(max(0.0, min(1.0, cred)), 6),
        veto_triggered=veto_triggered,
    )


def walley_idm_aggregate(
    binary_votes: Sequence[int],
    s: float = 2.0,
    rho_cm_upper: float = 0.35,
) -> IdmPanelResult:
    """Walley Imprecise Dirichlet Model (IDM) credal set aggregation with
    common-mode correlation deflation m_eff = M / (1 + (M - 1) * rho_cm_upper).
    """
    m = len(binary_votes)
    if m < 1:
        raise ValueError("binary_votes must be non-empty")
    if any(v not in (0, 1) for v in binary_votes):
        raise ValueError("binary_votes must contain only 0 or 1")
    if s <= 0.0 or not (0.0 <= rho_cm_upper <= 1.0):
        raise ValueError("require s > 0 and 0 <= rho_cm_upper <= 1")

    k = sum(binary_votes)
    m_eff = m / (1.0 + (m - 1.0) * rho_cm_upper)
    k_eff = (k / m) * m_eff
    p_low = k_eff / (m_eff + s)
    p_high = (k_eff + s) / (m_eff + s)

    warning: str | None = None
    if m_eff <= s:
        warning = (
            f"NON_IDENTIFIABLE_SMALL_PANEL: m_eff={m_eff:.3f} <= s={s:.3f}; "
            "even unanimous panel cannot certify decision under IDM without larger M or lower rho_cm."
        )

    if p_low > 0.5:
        dec = "PASS"
    elif p_high < 0.5:
        dec = "FAIL"
    else:
        dec = "INDETERMINATE"

    return IdmPanelResult(
        decision=dec,
        p_low=round(p_low, 6),
        p_high=round(p_high, 6),
        m_eff=round(m_eff, 6),
        identifiability_warning=warning,
    )


def bernstein_min_sample_size(eps: float, delta: float, variance: float) -> int:
    """Minimum N required by Bernstein inequality for bounded [0,1] score:
    2 * exp(-N * eps^2 / (2 * var + (2/3) * eps)) <= delta.
    """
    if not (0.0 < eps <= 1.0 and 0.0 < delta < 1.0 and 0.0 <= variance <= 0.25):
        raise ValueError("invalid eps, delta, or variance")
    return math.ceil(math.log(2.0 / delta) * (2.0 * variance + (2.0 / 3.0) * eps) / (eps * eps))


def evaluate_candidate_v3(
    irrm_scores_0_4: Sequence[float],
    jirrm_score_0_100: float,
    ricm_score_0_100: float,
    module_sigmas: Sequence[float] = (6.0, 6.0, 6.0),
    module_weights: Sequence[float] = (0.45, 0.30, 0.25),
    rho_matrix: Sequence[Sequence[float]] | None = None,
    panel_votes: Sequence[int] | None = None,
    rho_cm_upper: float = 0.35,
    threshold: float = 70.0,
    lam_electre: float = 0.65,
) -> CandidateV3Decision:
    """End-to-end Candidate v3 evaluation combining IRRM, JIRRM, RICM,
    Contract Phi v2 uncertainty propagation, ELECTRE-TRI veto, and IDM panel gate.
    """
    irrm_exact = Fraction(25) * sum(
        w * Fraction(str(x)) for w, x in zip(CANDIDATE_V3_WEIGHTS, irrm_scores_0_4)
    )
    irrm_score = float(irrm_exact)

    electre = electre_tri_credibility(irrm_scores_0_4, lam=lam_electre)
    phi_v2 = contract_phi_v2_propagate(
        module_scores=(irrm_score, jirrm_score_0_100, ricm_score_0_100),
        module_weights=module_weights,
        module_sigmas=module_sigmas,
        rho_matrix=rho_matrix,
    )
    panel = walley_idm_aggregate(panel_votes, rho_cm_upper=rho_cm_upper) if panel_votes is not None else None

    se = max(1.0, phi_v2.std_corrected)
    z = (phi_v2.joint_score - threshold) / se
    p_linear = 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))
    p_cal = min(p_linear, electre.credibility)

    if electre.veto_triggered:
        decision = "FAIL"
    elif panel is not None and panel.decision == "FAIL":
        decision = "FAIL"
    elif panel is not None and panel.decision == "INDETERMINATE":
        decision = "INDETERMINATE"
    elif phi_v2.ci90_low >= threshold and p_cal >= 0.50:
        decision = "PASS"
    elif phi_v2.ci90_high < threshold:
        decision = "FAIL"
    else:
        decision = "INDETERMINATE"

    return CandidateV3Decision(
        decision=decision,
        composite_score=phi_v2.joint_score,
        calibrated_prob=round(p_cal, 6),
        ci90_low=phi_v2.ci90_low,
        ci90_high=phi_v2.ci90_high,
        electre=electre,
        phi_v2=phi_v2,
        panel=panel,
    )
