# 05. Candidate v6 Integration & Phase 5 -> Phase 6 Technical Diff

> **Status**: Candidate Read-Only Integration Specification (`MRIA-PHASE6-READONLY-DIAGNOSTIC/1`). Zero edits to the 331 frozen baseline files.

## 1. Phase 5 -> Phase 6 Technical Diff

| Module / Capability | Phase 5 Candidate (`phase5_ascm_joint_bounds_and_antichatter_20270103`) | Phase 6 Candidate (`phase6_robust_conformal_edetector_20270103`) | Verified Scientific Delta | Remaining Boundary / Limitation |
|---|---|---|---|---|
| Causal Counterfactual & Conformal | `Ridge_ASCM`, `SDID`, `Conformal_Time` (vulnerable to AR(1) drift, anticipation, $t_2$ outliers) | **`PreWhitened_MB_Conformal`** + **`Donut_Ridge_SDID`** + **`Huber_IRLS_SDID`** | AR(1) $\phi=0.90$ Type I `0.18 -> 0.06`, bias `-92.4%`; $t_2$ RMSE `-23.5%` vs SDID; anticipation detection **97%** | Donut out-of-sample conformal needs null-symmetric refitting; $\phi=0.98$ + misspecified donut defeats all methods |
| Joint $(\sigma, \rho)$ Contract $\Phi$ Bounds | `HeavyTail_Guarded_Joint` (`2.2147x` CS width under $t_3$) | **`Catoni_Winsor_Boot`** + **`BCa_Subsampling_Joint`** | $t_3$ width slashed **-59.6% / -57.6%** (`0.8952x / 0.9385x` CS) with **16/16 cells $\ge 90\%$** cov; Gaussian width **-35%** | Under $t_{2.1}$ near-infinite variance, 90% predictive cov holds ($\ge 91.75\%$) but $P(\hat{\sigma}_{\text{UCB}} \ge \sigma_{\text{true}})$ drops to `7–11.5%` |
| Online Drift Gate | Fixed-origin `Anytime_EProcess` (late-break `ARL1=7.68`) + `Hysteresis_Deadband_CUSUM` | **`PageCUSUM_EDetector`** + **`SR_EDetector`** (Shin et al. 2023) | Late-break `ARL1` slashed **-67.3% / -66.9%** (`2.51 / 2.54`), Winkler `+10.4–10.6 pp`, stationary FAR `3.33%–4.00%` | `rapid_oscillation` still favors deadband hysteresis; `tiny_stream_N10` needs horizon-adaptive $B(H)$ |
| Read-Only Diagnostic Protocol | `MRIA-PHASE5-READONLY-DIAGNOSTIC/1` | **`MRIA-PHASE6-READONLY-DIAGNOSTIC/1`** | Deep-copies input payload; backwards compatible with Phase 5, Phase 4 & `IRRM-FROZEN-EXPLANATION/1` | Read-only diagnostic; zero writeback to frozen engine |

## 2. Read-Only CORE/ENG Adapter Contract (`MRIA-PHASE6-READONLY-DIAGNOSTIC/1`)

- **Entrypoint**: `run_phase6_readonly_diagnostics(engine_payload, ...)` in `reference_impl/mria_phase6_diagnostics.py`.
- **Immutability**: Deep-copies `engine_payload` on entry; emits `"candidate_only": true` and `"frozen_baseline_modified": false` (enforced by unit test `TV6-06`).
- **Diagnostic Sub-blocks**: `tightened_joint_bounds`, `robust_causal_suite`, `resettable_edetector_gate`, and inherited `small_panel_idm_guard`. All optional and zero-dependency (pure Python 3.11+ stdlib).

## 3. External Blockers Honestly Preserved (Never Fabricated)

- **Real Micro-Organization Empirical Validation (`GJ-1` / `RES-001.01` / M5-E)**: Still **0 real micro-organization institutional cases** and **0 independent human reviewers**.
- **Empirically-Only Identifiable Parameters (`P3-C01`–`P3-C06`)**: Must NOT be frozen before real empirical cases and independent double-blind human review are obtained.
- **Issue #250 (`CONTRIBUTING.md` into `main`)**: Still awaits owner-signed push of local bundle to `governance/integration`.
