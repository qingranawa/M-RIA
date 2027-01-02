"""M-RIA Candidate Specification v2 Reference Implementation (CORE/ENG Handoff).

STATUS: CANDIDATE SPECIFICATION (候选规范) — NOT FROZEN, NOT PRODUCTION.
Provides:
  1. Exact rational IRRM interval evaluator (frozen weights & candidate deconcentrated weights)
     with State-Preserving Contract Phi (BOUNDED subintervals, CONFLICT -> K03=-1, within-group NA renorm).
  2. Non-compensatory Veto-Hybrid & ELECTRE-style Discordance Veto evaluator (fixes severe-harm offsetting).
  3. 2-Additive / Power-Deformed Choquet Integral evaluator (penalizes imbalance & uncertainty).
  4. Multi-reviewer aggregation suite (explicitly distinguishing RP-007 JIRRM from RP-001 Ch.8
     equal-weight averaging): Minority-Alert Veto, Kemeny-Young rank aggregation, and Bayesian
     Dawid-Skene latent-class reviewer reliability EM estimator.
  5. Probabilistic credal p-box propagation (replaces worst-case-only U=[0,4] when partial priors exist).
  6. Micro-organization detection-adjusted Clopper-Pearson zero-complaint upper bound.

All deterministic rational paths use fractions.Fraction for exact arithmetic.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from itertools import permutations
import math
from typing import Any, Mapping, Sequence

import numpy as np

SEED = 20270103

# Read-only reference to frozen M1-M4 indicator groups & weights (never mutated)
IRI5_GROUPS: dict[str, tuple[Fraction, tuple[str, ...]]] = {
    "P": (Fraction(25, 80), ("P01",)),
    "S": (Fraction(15, 80), ("S01", "S02", "S03", "S04")),
    "N": (Fraction(20, 80), ("N01", "N02")),
    "C": (Fraction(10, 80), ("C01", "C02")),
    "R": (Fraction(10, 80), ("R01", "R02")),
}

IRI7_GROUPS: dict[str, tuple[Fraction, tuple[str, ...]]] = {
    "P": (Fraction(25, 100), ("P01",)),
    "S": (Fraction(15, 100), ("S01", "S02", "S03", "S04")),
    "N": (Fraction(20, 100), ("N01", "N02")),
    "C": (Fraction(10, 100), ("C01", "C02")),
    "R": (Fraction(10, 100), ("R01", "R02")),
    "E": (Fraction(15, 100), ("E01", "E02", "E03", "E04")),
    "F": (Fraction(5, 100), ("F01", "F02", "F03", "F04")),
}

# Candidate deconcentrated IRI5 weights (preregistered candidate only, reduces P01 variance share
# from 63.69% to ~21.7% and increases N_eff from 6.52 to ~9.85; requires empirical calibration)
IRI5_DECONCENTRATED_WEIGHTS: dict[str, Fraction] = {
    "P01": Fraction(14, 100),
    "S01": Fraction(8, 100),
    "S02": Fraction(8, 100),
    "S03": Fraction(8, 100),
    "S04": Fraction(8, 100),
    "N01": Fraction(11, 100),
    "N02": Fraction(11, 100),
    "C01": Fraction(8, 100),
    "C02": Fraction(8, 100),
    "R01": Fraction(8, 100),
    "R02": Fraction(8, 100),
}

IRI5_INDICATORS: tuple[str, ...] = tuple(
    ind for _, inds in IRI5_GROUPS.values() for ind in inds
)
IRI7_INDICATORS: tuple[str, ...] = tuple(
    ind for _, inds in IRI7_GROUPS.values() for ind in inds
)

DEFAULT_THRESHOLD = Fraction(70, 1)
DEFAULT_BUFFER_DELTA = Fraction(5, 1)  # Hysteresis / gray-zone half-width for cliff mitigation


@dataclass(frozen=True)
class IndicatorInput:
    """State-preserving indicator input under Contract Phi."""
    state: str  # KNOWN | BOUNDED | UNKNOWN | CONFLICT | NA | OUT_OF_SCOPE
    lo: Fraction = Fraction(0, 1)
    hi: Fraction = Fraction(4, 1)

    def __post_init__(self) -> None:
        valid = {"KNOWN", "BOUNDED", "UNKNOWN", "CONFLICT", "NA", "OUT_OF_SCOPE"}
        if self.state not in valid:
            raise ValueError(f"Invalid RICM/Phi state: {self.state}")
        if self.state in {"KNOWN", "BOUNDED"}:
            if not (Fraction(0, 1) <= self.lo <= self.hi <= Fraction(4, 1)):
                raise ValueError(f"Bounds out of [0,4]: [{self.lo}, {self.hi}]")
            if self.state == "KNOWN" and self.lo != self.hi:
                raise ValueError("KNOWN state requires lo == hi")


def _frozen_indicator_weights(mode: str = "IRI5") -> dict[str, Fraction]:
    groups = IRI5_GROUPS if mode == "IRI5" else IRI7_GROUPS
    w: dict[str, Fraction] = {}
    for _, (gw, inds) in groups.items():
        per = gw / len(inds)
        for ind in inds:
            w[ind] = per
    return w


def evaluate_irrm_exact(
    inputs: Mapping[str, IndicatorInput],
    *,
    mode: str = "IRI5",
    threshold: Fraction = DEFAULT_THRESHOLD,
    hard_gates: Mapping[str, int] | None = None,
    use_deconcentrated: bool = False,
) -> dict[str, Any]:
    """Exact rational IRRM evaluation under State-Preserving Contract Phi.

    Note on G1 semantics (aligned with M-RIA RP-001/M1-M4):
        G1-A / G1-B represent research-rationality / research-execution eligibility decisions,
        NOT direct authorization to enact an organizational rule.
    """
    groups = IRI5_GROUPS if mode == "IRI5" else IRI7_GROUPS
    conflicts: list[str] = []
    na_excluded: list[str] = []

    if use_deconcentrated and mode == "IRI5":
        # Renormalize active weights over non-NA indicators
        active_w: dict[str, Fraction] = {}
        for ind, w in IRI5_DECONCENTRATED_WEIGHTS.items():
            item = inputs[ind]
            if item.state in {"NA", "OUT_OF_SCOPE"}:
                na_excluded.append(ind)
            else:
                active_w[ind] = w
        if not active_w:
            raise ValueError("All indicators are NA/OUT_OF_SCOPE")
        total_w = sum(active_w.values(), Fraction(0, 1))
        eff_weights = {k: v / total_w for k, v in active_w.items()}
    else:
        eff_weights = {}
        for gname, (gw, inds) in groups.items():
            active = [i for i in inds if inputs[i].state not in {"NA", "OUT_OF_SCOPE"}]
            for i in inds:
                if inputs[i].state in {"NA", "OUT_OF_SCOPE"}:
                    na_excluded.append(i)
            if not active:
                continue
            per = gw / len(active)
            for i in active:
                eff_weights[i] = per
        total_w = sum(eff_weights.values(), Fraction(0, 1))
        if total_w == 0:
            raise ValueError("No active indicators remain")
        if total_w != Fraction(1, 1):
            eff_weights = {k: v / total_w for k, v in eff_weights.items()}

    lo_sum = Fraction(0, 1)
    hi_sum = Fraction(0, 1)
    for ind, w in eff_weights.items():
        item = inputs[ind]
        if item.state == "CONFLICT":
            conflicts.append(ind)
            lo_i, hi_i = Fraction(0, 1), Fraction(4, 1)
        elif item.state == "UNKNOWN":
            lo_i, hi_i = Fraction(0, 1), Fraction(4, 1)
        else:
            lo_i, hi_i = item.lo, item.hi
        lo_sum += w * (lo_i * Fraction(25, 1))
        hi_sum += w * (hi_i * Fraction(25, 1))

    # Hard gates: H, K, Fs in {-1 (unknown/conflict), 0 (fail), 1 (pass)}
    gates = dict(hard_gates or {"H": 1, "K": 1, "Fs": 1})
    k03_forced = len(conflicts) > 0
    if k03_forced:
        gates["K"] = -1  # Contract Phi mandatory binding: CONFLICT -> K03=-1

    # Interval gate I
    if lo_sum >= threshold:
        gate_i = 1
    elif hi_sum < threshold:
        gate_i = 0
    else:
        gate_i = -1

    # G1 decision (research-rationality gate, NOT rule enactment authorization)
    gate_vals = (gates.get("H", 1), gates.get("K", 1), gates.get("Fs", 1))
    if 0 in gate_vals or gate_i == 0:
        g1 = "E"  # Research gate failed / rejected
    elif -1 in gate_vals or gate_i == -1:
        g1 = "C"  # Undetermined / requires further evidence or conflict resolution
    else:
        g1 = "A"  # Research-rationality threshold met (not rule-enactment authorization)

    return {
        "mode": mode,
        "lo": lo_sum,
        "hi": hi_sum,
        "width": hi_sum - lo_sum,
        "gate_I": gate_i,
        "gates": gates,
        "k03_forced": k03_forced,
        "conflicts": conflicts,
        "na_excluded": na_excluded,
        "G1": g1,
    }


def evaluate_irrm_veto_hybrid(
    inputs: Mapping[str, IndicatorInput],
    *,
    mode: str = "IRI5",
    threshold: Fraction = DEFAULT_THRESHOLD,
    veto_floor: Fraction = Fraction(1, 1),
    critical_indicators: Sequence[str] = ("P01", "S01", "S02", "N01", "R01"),
    buffer_delta: Fraction = DEFAULT_BUFFER_DELTA,
    hard_gates: Mapping[str, int] | None = None,
    use_deconcentrated: bool = True,
) -> dict[str, Any]:
    """Candidate Veto-Hybrid + Hysteresis-Buffer IRRM Evaluator.

    Fixes:
      - Severe single-dimension harm offset by positive indicators (non-compensatory veto if
        any critical indicator has hi < veto_floor, or cautious C if lo < veto_floor <= hi).
      - Cliff jump at T=70 (introduces gray-zone [T - delta, T + delta] mapped to B_REVIEW
        instead of abrupt A <-> E jump under tiny perturbations).
    """
    base = evaluate_irrm_exact(
        inputs,
        mode=mode,
        threshold=threshold,
        hard_gates=hard_gates,
        use_deconcentrated=use_deconcentrated,
    )
    veto_triggered: list[str] = []
    veto_uncertain: list[str] = []
    for ind in critical_indicators:
        if ind not in inputs:
            continue
        item = inputs[ind]
        if item.state in {"NA", "OUT_OF_SCOPE"}:
            continue
        lo_i = Fraction(0, 1) if item.state in {"UNKNOWN", "CONFLICT"} else item.lo
        hi_i = Fraction(4, 1) if item.state in {"UNKNOWN", "CONFLICT"} else item.hi
        if hi_i < veto_floor:
            veto_triggered.append(ind)
        elif lo_i < veto_floor:
            veto_uncertain.append(ind)

    lo_s, hi_s = base["lo"], base["hi"]
    g1_base = base["G1"]
    if veto_triggered or g1_base == "E":
        decision = "E_VETO" if veto_triggered else "E"
    elif base["k03_forced"] or g1_base == "C" or veto_uncertain:
        decision = "C_HOLD"
    elif lo_s >= threshold + buffer_delta:
        decision = "A_CLEAR"
    elif hi_s < threshold - buffer_delta:
        decision = "E"
    else:
        decision = "B_GRAY_ZONE"

    return {
        **base,
        "veto_triggered": veto_triggered,
        "veto_uncertain": veto_uncertain,
        "decision_v2": decision,
    }


def evaluate_choquet_2additive(
    scores: Mapping[str, float],
    weights: Mapping[str, float],
    *,
    gamma: float = 1.5,
) -> float:
    """Power-deformed Choquet integral (pessimistic capacity mu(A) = (sum_{i in A} w_i)^gamma).

    For gamma > 1, mu is supermodular (convex capacity), placing strictly greater marginal
    weight on the lowest-scoring indicators and penalizing severe single-dimension deficits.
    Scores on [0, 4] are scaled to [0, 100].
    """
    items = sorted(((float(scores[k]) * 25.0, float(weights[k])) for k in weights), key=lambda x: x[0])
    total_w = sum(w for _, w in items)
    if total_w <= 0:
        raise ValueError("Weights must sum to positive value")
    items = [(v, w / total_w) for v, w in items]

    # Choquet integral: sum_{k=0}^{n-1} (x_(k) - x_(k-1)) * mu(A_k), x_(-1)=0
    rem_w = 1.0
    prev_x = 0.0
    val = 0.0
    for x, w in items:
        mu = max(0.0, rem_w) ** gamma
        val += (x - prev_x) * mu
        prev_x = x
        rem_w -= w
    return val


def evaluate_electre_veto(
    scores_a: Mapping[str, float],
    scores_b: Mapping[str, float],
    weights: Mapping[str, float],
    *,
    q_indiff: float = 0.25,
    p_pref: float = 0.75,
    v_veto: float = 2.0,
) -> dict[str, float]:
    """ELECTRE III pairwise outranking credibility S(a, b) with discordance veto.

    Scores are on [0, 4]. Returns concordance C(a,b), max discordance D_max, and credibility S(a,b).
    """
    total_w = sum(weights.values())
    conc = 0.0
    discs: list[float] = []
    for k, w in weights.items():
        diff = float(scores_b[k]) - float(scores_a[k])  # positive means b beats a
        if diff <= q_indiff:
            c_j = 1.0
        elif diff >= p_pref:
            c_j = 0.0
        else:
            c_j = (p_pref - diff) / (p_pref - q_indiff)
        conc += (w / total_w) * c_j

        if diff <= p_pref:
            d_j = 0.0
        elif diff >= v_veto:
            d_j = 1.0
        else:
            d_j = (diff - p_pref) / (v_veto - p_pref)
        discs.append(d_j)

    cred = conc
    for d_j in discs:
        if d_j > conc:
            if d_j >= 1.0:
                cred = 0.0
                break
            cred *= (1.0 - d_j) / max(1e-12, 1.0 - conc)
    return {"concordance": conc, "max_discordance": max(discs), "credibility": cred}


def aggregate_reviewers_veto_aware(
    reviewer_intervals: Sequence[tuple[Fraction, Fraction]],
    *,
    threshold: Fraction = DEFAULT_THRESHOLD,
    veto_alert_hi: Fraction = Fraction(50, 1),
    min_dissenters: int = 1,
) -> dict[str, Any]:
    """Minority-Alert Veto-Preserving Multi-Reviewer Aggregation (candidate for RP-001 Ch.8).

    Explicitly distinct from RP-007 JIRRM (J, MRC, INT); addresses the dilution of
    minority critical dissent in RP-001 Ch.8 equal-weight interval averaging.
    """
    m = len(reviewer_intervals)
    if m == 0:
        raise ValueError("Empty reviewer list")
    mean_lo = sum((lo for lo, _ in reviewer_intervals), Fraction(0, 1)) / m
    mean_hi = sum((hi for _, hi in reviewer_intervals), Fraction(0, 1)) / m
    dissenters = [idx for idx, (_, hi) in enumerate(reviewer_intervals) if hi < veto_alert_hi]

    if len(dissenters) >= min_dissenters:
        status = "MINORITY_VETO_HOLD"
    elif mean_lo >= threshold:
        status = "PASS_A"
    elif mean_hi < threshold:
        status = "REJECT_E"
    else:
        status = "UNDETERMINED_C"

    return {
        "n_reviewers": m,
        "equal_weight_lo": mean_lo,
        "equal_weight_hi": mean_hi,
        "dissent_indices": dissenters,
        "status": status,
    }


def fit_dawid_skene(
    ratings: np.ndarray,
    *,
    n_classes: int = 2,
    max_iter: int = 60,
    tol: float = 1e-6,
    laplace: float = 0.5,
) -> dict[str, Any]:
    """Bayesian-smoothed Dawid-Skene (1979) EM estimator for multi-reviewer reliability.

    Parameters
    ----------
    ratings : np.ndarray of shape (N_items, M_reviewers)
        Integer class labels in {0, ..., n_classes-1}, or -1 for missing.
    """
    n_items, n_rev = ratings.shape
    # Initialize posterior T[i, c] by majority vote
    T = np.full((n_items, n_classes), 1.0 / n_classes, dtype=float)
    for i in range(n_items):
        counts = np.zeros(n_classes, dtype=float)
        for j in range(n_rev):
            val = int(ratings[i, j])
            if 0 <= val < n_classes:
                counts[val] += 1.0
        if counts.sum() > 0:
            T[i] = (counts + 0.1) / (counts.sum() + 0.1 * n_classes)

    pi = np.full(n_classes, 1.0 / n_classes, dtype=float)
    theta = np.zeros((n_rev, n_classes, n_classes), dtype=float)

    for _ in range(max_iter):
        # M-step
        pi_new = (T.sum(axis=0) + laplace) / (n_items + laplace * n_classes)
        for j in range(n_rev):
            for c in range(n_classes):
                num = np.full(n_classes, laplace, dtype=float)
                for i in range(n_items):
                    val = int(ratings[i, j])
                    if 0 <= val < n_classes:
                        num[val] += T[i, c]
                theta[j, c] = num / num.sum()

        # E-step
        T_new = np.zeros_like(T)
        for i in range(n_items):
            log_p = np.log(np.maximum(pi_new, 1e-12))
            for j in range(n_rev):
                val = int(ratings[i, j])
                if 0 <= val < n_classes:
                    log_p += np.log(np.maximum(theta[j, :, val], 1e-12))
            log_p -= log_p.max()
            p = np.exp(log_p)
            T_new[i] = p / p.sum()

        if np.max(np.abs(T_new - T)) < tol:
            T = T_new
            pi = pi_new
            break
        T = T_new
        pi = pi_new

    reliability = np.array([np.mean(np.diag(theta[j])) for j in range(n_rev)])
    return {
        "class_priors": pi,
        "confusion_matrices": theta,
        "reviewer_reliability": reliability,
        "posterior": T,
        "predicted_labels": np.argmax(T, axis=1),
    }


def kemeny_young_aggregate(rankings: Sequence[Sequence[int]]) -> tuple[tuple[int, ...], int]:
    """Exact Kemeny-Young rank aggregation minimizing total Kendall-tau distance.

    Each ranking is a permutation of {0, ..., k-1} ordered from best to worst.
    Exact brute-force solver suitable for k <= 7 alternatives.
    """
    if not rankings:
        raise ValueError("Rankings cannot be empty")
    k = len(rankings[0])
    if k > 7:
        raise ValueError("Exact Kemeny-Young solver restricted to k <= 7")

    # Precompute pairwise preference counts: pref[a][b] = # reviewers preferring a over b
    pref = [[0] * k for _ in range(k)]
    for r in rankings:
        pos = {item: idx for idx, item in enumerate(r)}
        for a in range(k):
            for b in range(k):
                if a != b and pos[a] < pos[b]:
                    pref[a][b] += 1

    best_perm: tuple[int, ...] = tuple(range(k))
    best_dist = 10**9
    for perm in permutations(range(k)):
        dist = 0
        for i in range(k):
            for j in range(i + 1, k):
                # perm puts perm[i] ahead of perm[j]; disagreement = pref[perm[j]][perm[i]]
                dist += pref[perm[j]][perm[i]]
        if dist < best_dist:
            best_dist = dist
            best_perm = perm
    return best_perm, best_dist


def compute_pbox_bounds(
    indicator_intervals: Mapping[str, tuple[float, float]],
    weights: Mapping[str, float],
    *,
    threshold: float = 70.0,
    n_mc: int = 4000,
    seed: int = SEED,
) -> dict[str, float]:
    """Credal p-box propagation comparing deterministic worst-case vs Beta(1,1) / Beta(2,2) priors."""
    rng = np.random.default_rng(seed)
    keys = sorted(weights.keys())
    w = np.array([weights[k] for k in keys], dtype=float)
    w = w / w.sum()
    los = np.array([indicator_intervals[k][0] * 25.0 for k in keys], dtype=float)
    his = np.array([indicator_intervals[k][1] * 25.0 for k in keys], dtype=float)

    det_lo = float(np.dot(w, los))
    det_hi = float(np.dot(w, his))

    # Uniform (Beta(1,1)) and unimodal (Beta(2,2)) inside each indicator's interval
    u_unif = rng.uniform(0.0, 1.0, size=(n_mc, len(keys)))
    s_unif = (los + u_unif * (his - los)) @ w

    u_b22 = rng.beta(2.0, 2.0, size=(n_mc, len(keys)))
    s_b22 = (los + u_b22 * (his - los)) @ w

    return {
        "det_lo": det_lo,
        "det_hi": det_hi,
        "det_width": det_hi - det_lo,
        "unif_p05": float(np.quantile(s_unif, 0.05)),
        "unif_p95": float(np.quantile(s_unif, 0.95)),
        "unif_pass_prob": float(np.mean(s_unif >= threshold)),
        "beta22_p05": float(np.quantile(s_b22, 0.05)),
        "beta22_p95": float(np.quantile(s_b22, 0.95)),
        "beta22_pass_prob": float(np.mean(s_b22 >= threshold)),
    }


def compute_detection_adjusted_upper_bound(
    n_members: int,
    q_det: float,
    *,
    alpha: float = 0.05,
) -> float:
    """Clopper-Pearson upper bound on true harm rate when 0 complaints are observed.

    Under Binomial(N, p * q_det) with k = 0 observed complaints:
        (1 - p * q_det)^N >= alpha  ==>  p_upper = min(1.0, (1 - alpha^(1/N)) / q_det).
    """
    if n_members <= 0:
        raise ValueError("n_members must be positive")
    if not (0.0 < q_det <= 1.0):
        raise ValueError("q_det must be in (0, 1]")
    p_obs_upper = 1.0 - (alpha ** (1.0 / n_members))
    return min(1.0, p_obs_upper / q_det)
