# M-RIA Phase 6 Candidate Scientific Research: Pre-Whitened/Huber/Donut Causal Conformal Inference, Tight Heavy-Tail Contract Phi Bounds & Resettable E-Detector Drift Gate

> **Status**: **CANDIDATE RESEARCH ONLY** — NOT a frozen formal specification. Zero edits to any of the 331 frozen baseline files (`engineering/baseline_registry.json`). Does not freeze empirical parameters (`P3-C01`–`P3-C06`) or claim real micro-organization empirical validation (`GJ-1` / `RES-001.01` remain blocked at 0 real cases and 0 independent human reviewers).

## 1. Scope & Traceability

- **Parent Issue**: [Issue #271](https://github.com/qingran-meow/M-RIA/issues/271)
- **Baseline Branch**: `RICM/dev` (`3008207b67af1342f7f07e9eaf7ffe385defe32c`, post-Phase 5 PR #270)
- **Determinism**: Pure Python 3.11+ standard library only (zero third-party dependencies), fixed `SEED = 20270107`, LF-only line endings, byte-exact SHA-256 manifest (`experiments/EXPERIMENT_MANIFEST.json`).

## 2. Deliverable Map

| File | Purpose |
|---|---|
| [`01_prewhitened_huber_sdid_and_donut_conformal.md`](./01_prewhitened_huber_sdid_and_donut_conformal.md) (+ [`.tex`](./01_prewhitened_huber_sdid_and_donut_conformal.tex)) | AR(1) pre-whitened moving-block conformal inference, donut-window Ridge SDID, Huber/IRLS-robust SDID, and adversarial failure boundaries (`exp01`). |
| [`02_heavy_tail_tightened_joint_bounds.md`](./02_heavy_tail_tightened_joint_bounds.md) (+ [`.tex`](./02_heavy_tail_tightened_joint_bounds.tex)) | Catoni/Huber M-scale + Winsorized studentized bootstrap & BCa/subsampling joint `(sigma, rho)` bounds vs Phase 5 `2.2147x` CS penalty (`exp02`). |
| [`03_resettable_edetector_drift_gate.md`](./03_resettable_edetector_drift_gate.md) | Page-CUSUM & Shiryaev–Roberts resettable e-detectors (Shin et al. 2023) with bounded-cooldown anti-chatter protection (`exp03`). |
| [`04_external_literature_verification_phase6.md`](./04_external_literature_verification_phase6.md) (+ [`.json`](./04_external_literature_verification_phase6.json)) | 15 external references live-verified HTTP 200 via Crossref REST API (including adversarial literature). |
| [`05_candidate_v6_integration_and_diff.md`](./05_candidate_v6_integration_and_diff.md) | Phase 5 -> Phase 6 technical diff and read-only adapter contract `MRIA-PHASE6-READONLY-DIAGNOSTIC/1`. |
| `reference_impl/mria_phase6_methods.py` | Zero-dependency reference implementations of all Phase 6 methods. |
| `reference_impl/mria_phase6_diagnostics.py` | Non-destructive read-only CORE/ENG diagnostic adapter (`MRIA-PHASE6-READONLY-DIAGNOSTIC/1`). |
| `reference_impl/test_mria_phase6.py` & `test_vectors_v6.json` | 7 standard test vectors & unit tests (7/7 passing). |
| `experiments/` | Deterministic benchmarks (`exp01`–`exp03`), runner `run_all_phase6_experiments.py`, CSV/JSON outputs, and SHA-256 `EXPERIMENT_MANIFEST.json`. |

## 3. Headline Scientific Findings (Including Falsification & Negative Boundaries)

1. **Causal Counterfactual & Conformal Recovery (`exp01`, $T_0=20, T_1=4$, 50 reps/regime)**:
   - Under `nonstationary_drift` (AR(1) $\phi=0.90$ + divergent linear trends), `P6_PreWhitened_MB_Conformal` restores Type I error from `0.1800` (`P5_SDID`) to **`0.0600`**, cuts bias by **92.4%** (`+1.7125` to `-0.1300`), and lowers RMSE by **28.4%** (`2.1446` to `1.5360`).
   - Under `heavy_tailed_t2`, `P6_Huber_IRLS_SDID` with symmetric null conformal refitting cuts RMSE by **23.5% vs SDID** (`0.9721` to **`0.7438`**) and **39.3% vs Ridge-ASCM** (`1.2256` to `0.7438`) while maintaining nominal Type I error (`0.0400`) and highest power (`0.4800`).
   - Under `anticipation_shock_failure`, `P6_Donut_Ridge_SDID` detects pre-treatment anticipation at **97.0%** rate with **100%** power, but **falsifies naive out-of-sample donut conformal inference**: without symmetric null refitting across `[clean_pre, post]`, in-sample overfitting inflates Type I error to `0.32–0.60`.
   - Under `extreme_ar98_misspecified_donut` ($\phi=0.98$ + 4-period anticipation vs $L_{\text{donut}}=2$), all estimators fail cleanly (Type I `0.14–0.76`, RMSE `2.20–6.75`), confirming the hard finite-$T_0$ boundary.
2. **Heavy-Tail Joint `(sigma, rho)` Tightening (`exp02`, 48 cells across $N \in \{10,15,20,30\}$, $\rho \in \{0,0.3,0.6,0.85\}$)**:
   - Under `heavy_tailed_t3`, `P6_Catoni_Winsor_Boot` slashes mean width from **`2.2147x` CS** (Phase 5 `HeavyTail_Guarded_Joint`) to **`0.8952x` CS (-59.6%)**, and `P6_BCa_Subsampling_Joint` cuts it to **`0.9385x` CS (-57.6%)**, while both retain **16/16 cells $\ge 90\%$** predictive coverage (min `91.13%` / `91.59%`).
   - **Critical negative boundary under `adversarial_t2_1` ($t_{2.1}$ near-infinite variance)**: while 90% predictive coverage remains $\ge 91.75\%$ (16/16 cells) due to leptokurtic peak concentration, moment-based variance certification $P(\hat{\sigma}_{\text{UCB}} \ge \sigma_{\text{true}})$ collapses to **`7.00%`** / **`11.50%`** (and `58.62%` even for Phase 5).
3. **Resettable E-Detector Online Drift Gate (`exp03`, 6 regimes, 150 reps/regime)**:
   - On `late_abrupt_break` ($t=35$), `P6_PageCUSUM_EDetector` and `P6_SR_EDetector` slash detection delay `ARL1` by **67.3% / 66.9%** (`7.68` -> **`2.51` / `2.54`**), boost Winkler improvement by **+10.4–10.6 pp** (`+44.54%` -> `+54.94% / +55.14%`), and preserve stationary FAR $\le 5\%$ (**`4.00%` / `3.33%`**).
   - **Honest tradeoff boundaries**: on `rapid_oscillation`, faster e-detector reaction produces `4.91–5.13` alerts and negative Winkler improvement (`-15.54% / -16.50%`), confirming `P5_Hysteresis_Deadband_CUSUM` (`+30.57%`) remains superior under rapidly reversing oscillation; on `tiny_stream_N10`, 60-step FAR calibration lowers detection rate to `49.3% / 38.7%` vs `74.0%` for Hysteresis CUSUM.
