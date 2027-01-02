"""M-RIA Phase 5 Non-Destructive Read-Only CORE/ENG Diagnostic Adapter (CANDIDATE ONLY).

Schema: MRIA-PHASE5-READONLY-DIAGNOSTIC/1
Upgrades MRIA-PHASE4-READONLY-DIAGNOSTIC/1 without breaking backwards compatibility or
mutating any input payload or any of the 331 frozen baseline files.

Bundles:
1. Phase 5 Joint (sigma, rho) Finite-Sample Contract Phi v2 bounds (with heavy-tail guard);
2. Phase 5 Causal Counterfactual Suite (Ridge-ASCM + SDID + Conformal Inference in Time);
3. Phase 5 Anti-Chatter Online Drift Gate (Anytime-Valid E-Process + Hysteresis-Cooldown CUSUM);
4. Inherited Phase 3 Walley IDM small-panel identifiability guard.
"""
from __future__ import annotations

import copy
import dataclasses
from typing import Any, Mapping, Sequence

from research.candidates.phase3_joint_science_20270102.reference_impl.mria_candidate_v3 import (
    walley_idm_aggregate,
)
from research.candidates.phase5_ascm_joint_bounds_and_antichatter_20270103.reference_impl.mria_phase5_methods import (
    AnytimeEProcessDriftGate,
    HysteresisDeadbandCUSUMGate,
    conformal_time_inference,
    estimate_joint_sigma_rho_bounds,
    fit_ridge_ascm,
    fit_sdid,
)

SCHEMA_VERSION = "MRIA-PHASE5-READONLY-DIAGNOSTIC/1"
COMPATIBLE_WITH = ("MRIA-PHASE4-READONLY-DIAGNOSTIC/1", "IRRM-FROZEN-EXPLANATION/1")


def _extract_arms_readonly(engine_payload: Mapping[str, Any]) -> dict[str, dict[str, float | str | None]]:
    arms_src = engine_payload.get("arms") or engine_payload.get("results")
    if not isinstance(arms_src, Mapping) or not arms_src:
        raise ValueError("engine_payload must contain non-empty 'arms' or 'results' mapping")
    extracted: dict[str, dict[str, float | str | None]] = {}
    for arm_name, row in arms_src.items():
        if not isinstance(row, Mapping):
            continue
        mid = row.get("score") if row.get("score") is not None else row.get("midpoint")
        lo = row.get("lower") if row.get("lower") is not None else row.get("interval_low")
        hi = row.get("upper") if row.get("upper") is not None else row.get("interval_high")
        if mid is None and lo is not None and hi is not None:
            mid = 0.5 * (float(lo) + float(hi))
        sigma = None
        if lo is not None and hi is not None:
            sigma = max(0.0, (float(hi) - float(lo)) / (2.0 * 1.6448536269514722))
        extracted[str(arm_name)] = {
            "midpoint": float(mid) if mid is not None else None,
            "lower": float(lo) if lo is not None else None,
            "upper": float(hi) if hi is not None else None,
            "implied_sigma": sigma,
            "grade": str(row.get("grade")) if row.get("grade") is not None else None,
        }
    return extracted


def run_phase5_readonly_diagnostics(
    engine_payload: Mapping[str, Any],
    *,
    joint_residual_samples: Sequence[Sequence[float]] | None = None,
    module_weights: Sequence[float] | None = None,
    panel_outcomes: Mapping[str, Any] | None = None,
    drift_stream: Sequence[tuple[float, float]] | None = None,
    drift_sigma0: float | None = None,
    panel_votes: Sequence[int] | None = None,
    seed: int = 20270106,
) -> dict[str, Any]:
    """Run non-destructive Phase 5 scientific diagnostics on frozen engine outputs.

    Input mappings are deep-copied before inspection; caller objects are never mutated.
    """
    payload_copy = copy.deepcopy(engine_payload)
    arms = _extract_arms_readonly(payload_copy)

    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "compatible_with": list(COMPATIBLE_WITH),
        "candidate_only": True,
        "frozen_baseline_modified": False,
        "arm_summary": arms,
        "joint_sigma_rho_bounds": None,
        "causal_ascm_sdid_conformal": None,
        "antichatter_drift_gate": None,
        "small_panel_idm_guard": None,
    }

    if joint_residual_samples is not None and module_weights is not None:
        jb = estimate_joint_sigma_rho_bounds(
            joint_residual_samples, module_weights, delta=0.10, n_boot=200, seed=seed
        )
        report["joint_sigma_rho_bounds"] = {
            "n_obs": jb.n_obs,
            "k_modules": jb.k_modules,
            "sample_std": round(jb.sample_std, 6),
            "plugin_sigma_fisherz_std": round(jb.plugin_sigma_fisherz_std, 6),
            "joint_chi2_fisherz_std": round(jb.joint_chi2_fisherz_std, 6),
            "studentized_bootstrap_std": round(jb.studentized_bootstrap_std, 6),
            "heavy_tail_guarded_std": round(jb.heavy_tail_guarded_std, 6),
            "max_excess_kurtosis": round(jb.max_excess_kurtosis, 4),
            "effective_df": round(jb.effective_df, 3),
            "heavy_tail_triggered": jb.heavy_tail_triggered,
            "recommended_std": round(jb.heavy_tail_guarded_std, 6),
        }

    if panel_outcomes is not None:
        y_tr_pre = panel_outcomes["y_treated_pre"]
        y_tr_post = panel_outcomes["y_treated_post"]
        y_d_pre = panel_outcomes["y_donors_pre"]
        y_d_post = panel_outcomes["y_donors_post"]
        ascm = fit_ridge_ascm(y_tr_pre, y_tr_post, y_d_pre, y_d_post)
        sdid = fit_sdid(y_tr_pre, y_tr_post, y_d_pre, y_d_post)
        conf = conformal_time_inference(y_tr_pre, y_tr_post, y_d_pre, y_d_post, alpha=0.05, compute_ci=True)
        report["causal_ascm_sdid_conformal"] = {
            "ascm_tau_hat": round(ascm.tau_hat, 6),
            "ascm_ridge_lambda": round(ascm.ridge_lambda, 6),
            "ascm_pre_rmse_sc": round(ascm.pre_rmse_sc, 6),
            "ascm_pre_rmse_ascm": round(ascm.pre_rmse_ascm, 6),
            "ascm_negative_weight_l1": round(ascm.negative_weight_l1, 6),
            "convex_hull_violated": ascm.convex_hull_violated,
            "sdid_tau_hat": round(sdid.tau_hat, 6),
            "sdid_unit_intercept": round(sdid.unit_intercept, 6),
            "conformal_time_p_value": round(conf.p_value, 6),
            "conformal_min_p": round(conf.min_achievable_p, 6),
            "conformal_ci_95": [round(conf.ci_lower, 6), round(conf.ci_upper, 6)],
            "conformal_reject_005": conf.reject_at_005,
        }

    if drift_stream is not None and len(drift_stream) > 0:
        sig0 = float(drift_sigma0) if drift_sigma0 is not None else 1.0
        ep_gate = AnytimeEProcessDriftGate(sigma0=sig0)
        hc_gate = HysteresisDeadbandCUSUMGate(sigma0=sig0)
        ep_alerts = 0
        hc_alerts = 0
        ep_winks = []
        hc_winks = []
        last_ep = None
        last_hc = None
        for y_ante, y_post in drift_stream:
            last_ep = ep_gate.step(float(y_ante), float(y_post))
            last_hc = hc_gate.step(float(y_ante), float(y_post))
            if last_ep.alert:
                ep_alerts += 1
            if last_hc.alert:
                hc_alerts += 1
            ep_winks.append(last_ep.winkler_90)
            hc_winks.append(last_hc.winkler_90)
        report["antichatter_drift_gate"] = {
            "n_steps": len(drift_stream),
            "eprocess_alerts": ep_alerts,
            "eprocess_final_mode": last_ep.mode if last_ep else "STATIONARY_SAFE",
            "eprocess_mean_winkler90": round(sum(ep_winks) / len(ep_winks), 4),
            "hysteresis_alerts": hc_alerts,
            "hysteresis_final_mode": last_hc.mode if last_hc else "STATIONARY_SAFE",
            "hysteresis_mean_winkler90": round(sum(hc_winks) / len(hc_winks), 4),
        }

    if panel_votes is not None:
        idm = walley_idm_aggregate([int(v) for v in panel_votes])
        report["small_panel_idm_guard"] = dataclasses.asdict(idm) if dataclasses.is_dataclass(idm) else idm

    return report
