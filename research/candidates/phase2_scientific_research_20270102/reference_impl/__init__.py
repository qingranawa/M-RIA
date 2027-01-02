"""M-RIA Phase 2 Candidate Reference Implementation Package (v2-candidate).

Governance Notice:
    CANDIDATE SPECIFICATION ONLY for CORE/ENG review.
    Does NOT modify frozen M1-M4 baselines and does NOT claim formal scientific acceptance.
"""
from .mria_candidate_v2 import (
    SEED,
    IRI5_GROUPS,
    IRI7_GROUPS,
    IRI5_DECONCENTRATED_WEIGHTS,
    evaluate_irrm_exact,
    evaluate_irrm_veto_hybrid,
    evaluate_choquet_2additive,
    evaluate_electre_veto,
    aggregate_reviewers_veto_aware,
    fit_dawid_skene,
    kemeny_young_aggregate,
    compute_pbox_bounds,
    compute_detection_adjusted_upper_bound,
)

__all__ = [
    "SEED",
    "IRI5_GROUPS",
    "IRI7_GROUPS",
    "IRI5_DECONCENTRATED_WEIGHTS",
    "evaluate_irrm_exact",
    "evaluate_irrm_veto_hybrid",
    "evaluate_choquet_2additive",
    "evaluate_electre_veto",
    "aggregate_reviewers_veto_aware",
    "fit_dawid_skene",
    "kemeny_young_aggregate",
    "compute_pbox_bounds",
    "compute_detection_adjusted_upper_bound",
]
