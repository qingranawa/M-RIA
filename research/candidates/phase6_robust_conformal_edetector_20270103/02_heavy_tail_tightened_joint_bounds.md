# 02. Heavy-Tail Tightened Joint $(\sigma, \rho)$ Contract $\Phi$ v2 Confidence Bounds

> **Status**: Candidate Scientific Specification & Benchmark (`SEED = 20270107`, pure Python 3.11+ stdlib).

## 1. Motivation: Eliminating Phase 5's `2.21x` Heavy-Tail Width Penalty (Issue #271, Item 2)

In Phase 5 (`exp02`), `HeavyTail_Guarded_Joint` achieved 16/16 cells $\ge 90\%$ coverage under multivariate $t_3$, but at the cost of inflating mean interval width to **`2.2147x`** the true Cauchy–Schwarz bound (already wider than $\sigma_{\text{joint}} = \sqrt{a^\top \Sigma a}$). The root cause was twofold:
1. Paying an $O(K^2)$ Bonferroni union-bound penalty across marginal $\chi^2$ upper bounds for $\sigma_k$ and Fisher-$z$ bounds for $\rho_{jk}$;
2. Falling back to inflated Cauchy–Schwarz multipliers whenever excess kurtosis exceeded `2.5`.

## 2. Phase 6 Projected Tightening Formulations (Full Derivations in `.tex`)

Because Contract $\Phi$ v2 evaluates a 1D linear projection $S_i = a^\top X_i$, estimating the upper confidence bound directly on $\{S_i\}_{i=1}^N$ eliminates the $O(K^2)$ union-bound inflation while preserving a robust marginal Cauchy–Schwarz envelope:

1. **`P6_Catoni_Winsor_Boot`**: Combines Catoni's (2012) M-estimator $\psi(u) = \operatorname{sign}(u)\log(1 + |u| + u^2/2)$ on squared deviations $(S_i - \hat{\mu}_{\text{Huber}})^2$ with a 5%–95% Winsorized studentized pivotal bootstrap and finite-sample Student-$t_{N-1}$ predictive calibration ($t_{N-1, 0.95}/z_{0.95}$), safely capped by a MAD/SD robust Cauchy–Schwarz envelope.
2. **`P6_BCa_Subsampling_Joint`**: Combines Efron's (1987) bias-corrected and accelerated (BCa) bootstrap (capturing finite-sample skewness of $\hat{\sigma}$ via jackknife acceleration $\hat{a}$) with Politis & Romano (1994) subsampling ($b = \max(5, \lfloor 0.6 N \rfloor)$) and $t_{N-1}$ predictive calibration.

## 3. Deterministic Benchmark Results (`exp02`, 48 Cells = 3 Distributions $\times$ 4 $N$ $\times$ 4 $\rho$, 100 reps/cell)

| Distribution | Method | Mean Width / True CS | Width Change vs P5 | Min 90% Cov | Mean 90% Cov | Cells $\ge 90\%$ | $P(\hat{\sigma}_{\text{UCB}} \ge \sigma_{\text{true}})$ |
|---|---|---:|---:|---:|---:|---:|---:|
| `gaussian` | `P5_HeavyTail_Guarded_Joint` | 1.5144 | baseline | 0.9766 | 0.9926 | 16/16 | 0.9988 |
| `gaussian` | `P5_Studentized_Bootstrap` | 1.0572 | -30.2% | 0.9405 | 0.9522 | 16/16 | 0.8794 |
| `gaussian` | `P6_Catoni_Winsor_Boot` | **0.9865** | **-34.9%** | **0.9312** | 0.9465 | **16/16** | 0.8581 |
| `gaussian` | `P6_BCa_Subsampling_Joint` | **0.9791** | **-35.3%** | **0.9377** | 0.9447 | **16/16** | 0.8463 |
| `heavy_tailed_t3` | `P5_HeavyTail_Guarded_Joint` | 2.2147 | baseline | 0.9627 | 0.9816 | 16/16 | 0.9425 |
| `heavy_tailed_t3` | `P5_Studentized_Bootstrap` | 1.7273 | -22.0% | 0.9311 | 0.9466 | 16/16 | 0.6738 |
| `heavy_tailed_t3` | `P6_Catoni_Winsor_Boot` | **0.8952** | **-59.6%** | **0.9113** | 0.9318 | **16/16** | 0.5563 |
| `heavy_tailed_t3` | `P6_BCa_Subsampling_Joint` | **0.9385** | **-57.6%** | **0.9159** | 0.9344 | **16/16** | 0.5944 |
| `adversarial_t2_1` | `P5_HeavyTail_Guarded_Joint` | 1.5473 | baseline | 0.9693 | 0.9803 | 16/16 | 0.5862 |
| `adversarial_t2_1` | `P5_Studentized_Bootstrap` | 1.4065 | -9.1% | 0.9371 | 0.9473 | 16/16 | 0.2813 |
| `adversarial_t2_1` | `P6_Catoni_Winsor_Boot` | **0.4459** | -71.2% | **0.9175** | 0.9275 | **16/16** | **0.0700** |
| `adversarial_t2_1` | `P6_BCa_Subsampling_Joint` | **0.5011** | -67.6% | **0.9186** | 0.9324 | **16/16** | **0.1150** |

## 4. Key Theoretical & Negative Discovery: Predictive Coverage vs Moment Certification under $t_{2.1}$

1. **Primary Goal Achieved**: On `heavy_tailed_t3`, `P6_Catoni_Winsor_Boot` reduces mean width by **59.6%** (`2.2147x -> 0.8952x` CS) and `P6_BCa_Subsampling_Joint` by **57.6%** (`0.9385x` CS) while keeping **16/16 cells $\ge 90\%$** predictive coverage (and reducing Gaussian width by ~35% as well).
2. **Fundamental Negative Boundary under `adversarial_t2_1` ($\nu = 2.1$)**: Although 90% out-of-sample predictive coverage stays $\ge 91.75\%$ across all 16 cells (because unit-variance $t_{2.1}$ concentrates 90% of its probability mass tightly around 0), **second-moment certification $P(\hat{\sigma}_{\text{UCB}} \ge \sigma_{\text{true}})$ collapses to `7.00%` / `11.50%`** (and even Phase 5 drops to `58.62%`).
3. **Governance Implication for Contract $\Phi$ v2**: In $N \le 30$ heavy-tailed regimes with $\nu \to 2^+$, **predictive quantile intervals remain valid, whereas population variance certification is fundamentally unidentifiable**. Downstream M-RIA modules must therefore specify whether they require *predictive interval coverage* (safe with `P6_Catoni_Winsor_Boot`) or *tail-moment / Expected Shortfall risk certification* (which requires $N \gg 30$ or explicit tail-index bounds).
