"""M-RIA Phase 6 Non-Destructive Read-Only CORE/ENG Diagnostic Adapter (CANDIDATE ONLY).

Schema: MRIA-PHASE6-READONLY-DIAGNOSTIC/1
Upgrades MRIA-PHASE5-READONLY-DIAGNOSTIC/1 without breaking backwards compatibility or
mutating any input payload or any of the 331 frozen baseline files.

Bundles:
1. Phase 6 Heavy-Tail Tightened Joint (sigma, rho) Contract Phi v2 bounds
   (Catoni/Huber M-Scale + Winsorized Studentized Bootstrap & BCa/Subsampling);
2. Phase 6 Robust Causal Counterfactual Suite
   (Pre-Whitened Moving-Block Conformal + Donut-Window Ridge SDID + Huber/IRLS SDID);
3. Phase 6 Resettable E-Detector Anti-Chatter Online Drift Gate
   (Page-CUSUM E-Detector & Shiryaev-Roberts E-Detector, Shin et al. 2023);
4. Inherited Phase 3 Walley IDM small-panel identifiability guard.
"""
from __future__ import annotations

import copy
import dataclasses
from typing import Any, Mapping, Sequence

from research.candidates.phase3_joint_science_20270102.reference_impl.mria_candidate_v3 import (
    walley_idm_aggregate,
)
from research.candidates.phase6_robust_conformal_edetector_20270103.reference_impl.mria_phase6_methods import (
    ResettableEDetectorGate,
    estimate_tightened_joint_bounds,
    fit_donut_sdid_conformal,
    fit_huber_irls_sdid,
    fit_prewhitened_moving_block_conformal,
)

SCHEMA_VERSION = "MRIA-PHASE6-READONLY-DIAGNOSTIC/1"
COMPATIBLE_WITH = (
    "MRIA-PHASE5-READONLY-DIAGNOSTIC/1",
    "MRIA-PHASE4-READONLY-DIAGNOSTIC/1",
    "IRRM-FROZEN-EXPLANATION/1",
)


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


def run_phase6_readonly_diagnostics(
    engine_payload: Mapping[str, Any],
    *,
    joint_residual_samples: Sequence[Sequence[float]] | None = None,
    module_weights: Sequence[float] | None = None,
    panel_outcomes: Mapping[str, Any] | None = None,
    drift_stream: Sequence[tuple[float, float]] | None = None,
    panel_votes: Sequence[int] | None = None,
    donut_length: int = 2,
    edetector_variant: str = "page_cusum",
    seed: int = 20270107,
) -> dict[str, Any]:
    """Run non-destructive Phase 6 diagnostics alongside a frozen engine output payload.

    Deep-copies engine_payload immediately so caller objects are never mutated.
    """
    snapshot = copy.deepcopy(dict(engine_payload))
    arms = _extract_arms_readonly(snapshot)

    out: dict[str, Any] = {
        "schema": SCHEMA_VERSION,
        "compatible_with": list(COMPATIBLE_WITH),
        "candidate_only": True,
        "frozen_baseline_modified": False,
        "arms_summary": arms,
        "diagnostics": {},
    }

    if joint_residual_samples is not None and module_weights is not None:
        tb = estimate_tightened_joint_bounds(
            joint_residual_samples, module_weights, delta=0.10, n_boot=160, seed=seed
        )
        out["diagnostics"]["tightened_joint_bounds"] = dataclasses.asdict(tb)

    if panel_outcomes is not None:
        tr_pre = panel_outcomes["treated_pre"]
        tr_post = panel_outcomes["treated_post"]
        d_pre = panel_outcomes["donors_pre"]
        d_post = panel_outcomes["donors_post"]
        pw = fit_prewhitened_moving_block_conformal(tr_pre, tr_post, d_pre, d_post)
        donut = fit_donut_sdid_conformal(tr_pre, tr_post, d_pre, d_post, donut_length=donut_length)
        huber = fit_huber_irls_sdid(tr_pre, tr_post, d_pre, d_post)
        out["diagnostics"]["robust_causal_suite"] = {
            "prewhitened_conformal": dataclasses.asdict(pw),
            "donut_ridge_sdid": dataclasses.asdict(donut),
            "huber_irls_sdid": dataclasses.asdict(huber),
        }

    if drift_stream is not None:
        gate = ResettableEDetectorGate(sigma0=2.0, variant=edetector_variant)
        steps = [gate.update(y_a, y_p) for (y_a, y_p) in drift_stream]
        out["diagnostics"]["resettable_edetector_gate"] = {
            "variant": edetector_variant,
            "n_steps": len(steps),
            "n_alarms": sum(1 for s in steps if s.alarm),
            "final_mode": steps[-1].mode if steps else "STATIONARY",
            "final_bias_hat": steps[-1].bias_hat if steps else 0.0,
            "conservative_wide_steps": sum(1 for s in steps if s.mode == "CONSERVATIVE_WIDE"),
        }

    if panel_votes is not None:
        idm = walley_idm_aggregate(list(panel_votes))
        out["diagnostics"]["small_panel_idm_guard"] = (
            dataclasses.asdict(idm) if dataclasses.is_dataclass(idm) else dict(idm)
        )

    return out
