"""M-RIA Phase 4 Non-Destructive Read-Only CORE/ENG Diagnostic Adapter (CANDIDATE ONLY).

Consumes standard frozen engine outputs (e.g. engineering/v003_irrm.py
IRRM-FROZEN-EXPLANATION/1 payloads or RP-004 result.json payloads) in strict
read-only mode without mutating inputs or touching any of the 331 frozen baseline files.

Emits a canonical JSON-serializable diagnostic report bundling:
1. Contract Phi v2 VIF + small-sample Sigma-shrinkage interval tightening;
2. Walley IDM small-panel NON_IDENTIFIABLE_SMALL_PANEL alert (from Phase 3);
3. Synthetic Control + Fisher permutation ex-post causal summary (when donor panel exists);
4. Online CUSUM / Winkler drift gate status (when ex-ante/ex-post stream exists).
"""
from __future__ import annotations

import copy
from typing import Any, Mapping, Sequence

from research.candidates.phase3_joint_science_20270102.reference_impl.mria_candidate_v3 import (
    contract_phi_v2_propagate,
    walley_idm_aggregate,
)
from research.candidates.phase4_causal_and_recalibration_20270102.reference_impl.mria_phase4_causal import (
    OnlineDriftRecalibrator,
    estimate_sigma_confidence_bounds,
    synthetic_control_permutation_test,
    winkler_interval_score,
)

SCHEMA_VERSION = "MRIA-PHASE4-READONLY-DIAGNOSTIC/1"


def _extract_arm_midpoints_and_sigmas(
    engine_payload: Mapping[str, Any],
) -> dict[str, dict[str, float | str | None]]:
    """Extract read-only arm summary from v003_irrm or RP-004 payload."""
    arms_src = engine_payload.get("arms") or engine_payload.get("results")
    if not isinstance(arms_src, Mapping) or not arms_src:
        raise ValueError("engine_payload must contain non-empty 'arms' or 'results' mapping")
    extracted: dict[str, dict[str, float | str | None]] = {}
    for arm_name, row in arms_src.items():
        if not isinstance(row, Mapping):
            continue
        bounds = row.get("bounds")
        lo: float | None = None
        hi: float | None = None
        mid: float | None = None
        half_width: float | None = None
        if isinstance(bounds, (list, tuple)) and len(bounds) == 2:
            lo = float(bounds[0])
            hi = float(bounds[1])
            mid = 0.5 * (lo + hi)
            half_width = 0.5 * (hi - lo)
        extracted[str(arm_name)] = {
            "bounds_low": lo,
            "bounds_high": hi,
            "midpoint": mid,
            "half_width": half_width,
            "G1": row.get("G1"),
        }
    return extracted


def build_readonly_diagnostic_report(
    engine_payload: Mapping[str, Any],
    *,
    module_scores: Sequence[float] | None = None,
    module_weights: Sequence[float] = (0.40, 0.30, 0.30),
    module_sigmas: Sequence[float] = (4.0, 4.0, 4.0),
    paired_error_history: Sequence[Sequence[float]] | None = None,
    panel_pass_votes: int | None = None,
    panel_total_reviewers: int | None = None,
    panel_common_mode_rho: float = 0.30,
    ex_post_panel: Sequence[Sequence[float]] | None = None,
    ex_post_t0: int | None = None,
    drift_stream: Sequence[tuple[float, float]] | None = None,
    drift_half_width: float = 8.0,
) -> dict[str, Any]:
    """Produce a non-destructive read-only diagnostic report from a CORE/ENG output."""
    # Defensive read-only snapshot so caller objects are never mutated
    payload_ro = copy.deepcopy(engine_payload)
    arm_summaries = _extract_arm_midpoints_and_sigmas(payload_ro)

    # Default module scores from engine arm A midpoint (scaled to 0..100 if in 0..1)
    if module_scores is None:
        ref_arm = arm_summaries.get("A") or next(iter(arm_summaries.values()))
        mid_val = ref_arm["midpoint"]
        if mid_val is None:
            mid_val = 50.0
        elif 0.0 <= mid_val <= 1.0:
            mid_val = mid_val * 100.0
        module_scores = (mid_val, mid_val, mid_val)

    # 1. Contract Phi v2 + optional Sigma-shrinkage tightening
    phi_cs = contract_phi_v2_propagate(
        module_scores=module_scores,
        module_weights=module_weights,
        module_sigmas=module_sigmas,
        rho_matrix=None,
    )
    sigma_diag: dict[str, Any] = {
        "contract_phi_v2_mode": phi_cs.mode,
        "joint_score": phi_cs.joint_score,
        "std_naive": phi_cs.std_naive,
        "std_cauchy_schwarz": phi_cs.std_corrected,
        "variance_inflation_ratio": phi_cs.variance_inflation_ratio,
        "ci90_cauchy_schwarz": [phi_cs.ci90_low, phi_cs.ci90_high],
        "shrinkage_tightening": None,
    }
    if paired_error_history is not None and len(paired_error_history) >= 4:
        sc = estimate_sigma_confidence_bounds(
            paired_error_history,
            weights=module_weights,
            known_sigmas=module_sigmas,
        )
        z90 = 1.6448536269514722
        tight_lo = max(0.0, round(phi_cs.joint_score - z90 * sc.recommended_std, 6))
        tight_hi = min(100.0, round(phi_cs.joint_score + z90 * sc.recommended_std, 6))
        sigma_diag["shrinkage_tightening"] = {
            "n_obs": sc.n_obs,
            "recommended_mode": sc.recommended_mode,
            "recommended_std": sc.recommended_std,
            "std_fisher_z_ucb": sc.std_fisher_z_ucb,
            "std_bootstrap_ucb": sc.std_bootstrap_ucb,
            "std_ledoit_wolf": sc.std_ledoit_wolf,
            "lw_delta": sc.lw_delta,
            "max_excess_kurtosis": sc.max_excess_kurtosis,
            "ci90_tightened": [tight_lo, tight_hi],
            "width_reduction_ratio": round(
                1.0 - (sc.recommended_std / max(phi_cs.std_corrected, 1e-9)), 6
            ),
        }

    # 2. Walley IDM small-panel identifiability alert
    if panel_pass_votes is not None and panel_total_reviewers is not None:
        if not (0 <= panel_pass_votes <= panel_total_reviewers and panel_total_reviewers >= 1):
            raise ValueError("Invalid panel_pass_votes / panel_total_reviewers")
        votes = [1] * panel_pass_votes + [0] * (panel_total_reviewers - panel_pass_votes)
        idm = walley_idm_aggregate(
            binary_votes=votes,
            s=2.0,
            rho_cm_upper=panel_common_mode_rho,
        )
        panel_diag: dict[str, Any] = {
            "status": "EVALUATED",
            "decision": idm.decision,
            "p_low": idm.p_low,
            "p_high": idm.p_high,
            "m_eff": idm.m_eff,
            "identifiability_warning": idm.identifiability_warning,
        }
    else:
        panel_diag = {
            "status": "UNAVAILABLE_NO_PANEL_VOTES",
            "identifiability_warning": None,
        }

    # 3. Ex-post Synthetic Control + Fisher Permutation summary
    if ex_post_panel is not None and ex_post_t0 is not None:
        perm = synthetic_control_permutation_test(ex_post_panel, t0=ex_post_t0, treated_idx=0)
        causal_diag: dict[str, Any] = {
            "status": "EVALUATED",
            "att_post": round(perm.treated_fit.att_post, 6),
            "pre_rmspe": round(perm.treated_fit.pre_rmspe, 6),
            "post_rmspe": round(perm.treated_fit.post_rmspe, 6),
            "rmspe_ratio": round(perm.treated_fit.rmspe_ratio, 6),
            "p_value_rmspe_ratio": round(perm.p_value_rmspe_ratio, 6),
            "min_achievable_p_value": round(perm.min_achievable_p_value, 6),
            "donor_pool_sufficient_at_005": perm.donor_pool_sufficient_at_005,
            "convex_hull_violated": perm.treated_fit.convex_hull_violated,
            "warning": perm.warning,
        }
    else:
        causal_diag = {
            "status": "UNAVAILABLE_NO_EX_POST_PANEL",
            "warning": None,
        }

    # 4. Online CUSUM / Winkler drift gate
    if drift_stream is not None and len(drift_stream) > 0:
        recal = OnlineDriftRecalibrator()
        lows_raw, highs_raw, lows_adj, highs_adj, truths = [], [], [], [], []
        last_audit = None
        for raw_p, y_obs in drift_stream:
            adj_p, lo_a, hi_a = recal.predict(raw_p, drift_half_width)
            lows_raw.append(raw_p - drift_half_width)
            highs_raw.append(raw_p + drift_half_width)
            lows_adj.append(lo_a)
            highs_adj.append(hi_a)
            truths.append(y_obs)
            last_audit = recal.update(raw_p, y_obs)
        assert last_audit is not None
        drift_diag: dict[str, Any] = {
            "status": "EVALUATED",
            "steps_evaluated": len(drift_stream),
            "latest_gate_status": last_audit.gate_status,
            "alert_count": len(recal.alert_steps),
            "alert_steps": list(recal.alert_steps),
            "current_bias_offset": last_audit.bias_offset,
            "current_scale_multiplier": last_audit.scale_multiplier,
            "winkler_score_raw": round(winkler_interval_score(lows_raw, highs_raw, truths), 6),
            "winkler_score_recalibrated": round(winkler_interval_score(lows_adj, highs_adj, truths), 6),
        }
    else:
        drift_diag = {
            "status": "UNAVAILABLE_NO_EX_POST_STREAM",
            "latest_gate_status": "UNAVAILABLE",
        }

    return {
        "schema_version": SCHEMA_VERSION,
        "candidate_only": True,
        "formal_acceptance": False,
        "modifies_frozen_baseline": False,
        "source_format": payload_ro.get("format") or "RP-004/RAW",
        "source_provenance": payload_ro.get("provenance"),
        "frozen_arms_summary": arm_summaries,
        "diagnostics": {
            "contract_phi_v2_and_sigma": sigma_diag,
            "walley_idm_panel": panel_diag,
            "ex_post_synthetic_control": causal_diag,
            "online_drift_gate": drift_diag,
        },
    }
